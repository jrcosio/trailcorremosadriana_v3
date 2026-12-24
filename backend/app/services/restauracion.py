"""Lo que se hace con una copia restaurada antes de volver a usarla (feature 025, US5; R14).

La copia no sabe qué pasó después de hacerse: qué correos salieron, qué números se dieron, quién se
dio de baja ni quién retiró un permiso. La lanza `restore.sh` con la web parada. Repetirla no hace
daño: no encuentra nada que cancelar.
"""

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import case, cast, delete, func, select, update
from sqlalchemy.dialects.postgresql import REGCLASS
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.models import Aviso, Correo, Cuenta, Envio, Sesion, SesionCuenta, TokenCuenta
from app.pagos.pasarela import Pasarela
from app.services import auditoria, avisos, conciliacion, cuentas, envios, renovacion

CAUSA = "copia_restaurada"

# Su número sale fuera: en Stripe, en el QR del carnet y en el enlace de baja de los correos. Si se
# repitiera, lo que recibió una persona después de la copia valdría para otra.
CON_NUMERO_FUERA = ("cuentas", "carnets", "pagos", "suscripciones", "pedidos")
MARGEN = 10_000


@dataclass(frozen=True)
class Situacion:
    """Cómo estaba una cuenta justo antes de restaurar. Sin nombre ni dirección."""

    cuenta_id: int
    creado_en: datetime
    baja: bool
    comunicaciones: bool
    listados: bool


@dataclass
class Resultado:
    correos: int = 0
    detenidos: int = 0
    devueltos: int = 0
    bajas: int = 0
    permisos: int = 0
    sesiones: int = 0
    # `None`: Stripe no está configurado.
    errores_stripe: int | None = None
    errores_avisos: int = 0
    # Cuentas cuya baja o permiso no se ha podido repetir.
    # Cuenta y tipo de error. El mensaje no se guarda: puede llevar datos.
    sin_repetir: dict[int, str] = field(default_factory=dict)


def leer_situaciones(lineas: Iterable[str]) -> list[Situacion]:
    """`id|creado_en|baja|comunicaciones|listados`, como las escribe `psql -tA`."""
    leidas = []
    for linea in lineas:
        if not linea.strip():
            continue
        numero, creado, *marcas = linea.strip().split("|")
        if len(marcas) != 3 or not set(marcas) <= {"t", "f"}:
            raise ValueError("línea no válida")
        baja, comunicaciones, listados = (m == "t" for m in marcas)
        leidas.append(
            Situacion(int(numero), datetime.fromisoformat(creado), baja, comunicaciones, listados)
        )
    return leidas


def _apartar_numeros(db: Session) -> None:
    """Los que se dieron después de la copia no se vuelven a dar."""
    for tabla in CON_NUMERO_FUERA:
        secuencia = cast(func.pg_get_serial_sequence(tabla, "id"), REGCLASS)
        db.execute(select(func.setval(secuencia, func.nextval(secuencia) + MARGEN)))


def _cerrar_sesiones(db: Session, ahora: datetime) -> int:
    """Una sesión cerrada después de la copia volvería a valer, y un enlace ya usado también."""
    cerradas = 0
    for modelo in (Sesion, SesionCuenta):
        cerradas += db.execute(
            update(modelo).where(modelo.revocada_en.is_(None)).values(revocada_en=ahora)
        ).rowcount
    # El de confirmar el correo y el de una invitación siguen: solo hacen lo que faltaba por hacer.
    db.execute(
        delete(TokenCuenta).where(
            TokenCuenta.proposito.in_(("restablecer", "cambiar_correo")),
            TokenCuenta.usado_en.is_(None),
        )
    )
    return cerradas


def _repetir(db: Session, antes: Situacion, ajustes: Settings, ahora: datetime) -> tuple[int, int]:
    """Lo que la persona ya había retirado: su cuenta entera o un permiso."""
    cuenta = db.get(Cuenta, antes.cuenta_id, with_for_update=True)
    if cuenta is None or cuenta.creado_en != antes.creado_en or cuenta.estado == "baja":
        return 0, 0
    if antes.baja:
        renovacion.terminar_por_baja(db, cuenta, ajustes, ahora)
        cuentas.repetir_baja(db, cuenta, CAUSA)
        return 1, 0
    return 0, cuentas.retirar_permisos(
        db,
        cuenta,
        comunicaciones=not antes.comunicaciones,
        listados=not antes.listados,
        causa=CAUSA,
    )


def _vaciar_cola(db: Session, r: Resultado, ahora: datetime) -> None:
    """Nada de lo que había en la cola sale: pudo salir ya (FR-040).

    Un programado para más adelante sigue en pie. El que ya debía haber salido vuelve a borrador.
    """
    cancelados = db.execute(
        update(Correo)
        .where(Correo.estado.in_(("pendiente", "enviando")))
        .values(
            estado="cancelado",
            datos={},
            reclamado_hasta=None,
            motivo_omision=case((Correo.envio_id.is_not(None), envios.DETENIDO), else_=None),
        )
        .returning(Correo.envio_id)
    ).scalars()
    por_envio = Counter(cancelados)
    r.correos = por_envio.total()
    db.execute(
        update(Aviso)
        .where(Aviso.estado == "pendiente")
        .values(estado="omitido", motivo_omision=CAUSA, resuelto_en=ahora)
    )
    for e in db.scalars(
        select(Envio).where(Envio.estado.in_(("enviando", "programado"))).order_by(Envio.id)
    ).all():
        if e.estado == "enviando":
            envios.parar(e, ahora)
            envios.auditar(db, e, "detenido", causa=CAUSA, omitidos=por_envio[e.id])
            r.detenidos += 1
        elif e.programado_para <= ahora:
            envios.devolver(e)
            envios.auditar(db, e, "devuelto", causa=CAUSA)
            r.devueltos += 1


def preparar(
    fabrica: sessionmaker[Session],
    ajustes: Settings,
    pasarela: Pasarela | None,
    antes: Iterable[Situacion],
    ahora: datetime,
) -> Resultado:
    """El orden importa: conciliar y crear los avisos que ya tocaban van antes de vaciar la cola.

    Si fueran después, lo que ya se envió volvería a salir en la hora siguiente.
    """
    r = Resultado()
    with fabrica() as db:
        _apartar_numeros(db)
        r.sesiones = _cerrar_sesiones(db, ahora)
        db.commit()
    for situacion in antes:
        with fabrica() as db:
            try:
                bajas, permisos = _repetir(db, situacion, ajustes, ahora)
                db.commit()
            except Exception as error:
                db.rollback()
                r.sin_repetir[situacion.cuenta_id] = type(error).__name__
                continue
        r.bajas += bajas
        r.permisos += permisos
    if pasarela is not None:
        r.errores_stripe = conciliacion.conciliar(fabrica, pasarela, ajustes, 0, ahora).errores
    r.errores_avisos = avisos.procesar(fabrica, ajustes, ahora, a_cualquier_hora=True).errores
    with fabrica() as db:
        _vaciar_cola(db, r, ahora)
        auditoria.registrar(
            db,
            "sistema",
            None,
            "copia.restaurada",
            "copia",
            ahora.date().isoformat(),
            datos={
                "correos": r.correos,
                "envios_detenidos": r.detenidos,
                "envios_devueltos": r.devueltos,
                "bajas": r.bajas,
                "permisos": r.permisos,
            },
        )
        db.commit()
    return r
