"""Lo que se hace con una copia restaurada antes de volver a usarla (feature 025, US5; R14).

La copia no sabe qué pasó después de hacerse: qué correos salieron, qué números se dieron, quién se
dio de baja o a quién se le cortó el acceso. Eso último lo dice la base que se sustituye
(`situacion.py`). La lanza `restore.sh` con la web parada. Repetirla no hace daño: no encuentra nada
que cancelar.
"""

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import case, cast, delete, func, select, text, update
from sqlalchemy.dialects.postgresql import REGCLASS
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.models import (
    Administrador,
    Aviso,
    Correo,
    Cuenta,
    Envio,
    Sesion,
    SesionCuenta,
    TokenCuenta,
)
from app.pagos.pasarela import Pasarela
from app.services import (
    administradores,
    auditoria,
    avisos,
    carnets,
    conciliacion,
    cuentas,
    designaciones,
    envios,
    membresia,
    renovacion,
)
from app.services.situacion import Persona, Situacion

CAUSA = "copia_restaurada"

# Su número sale fuera: en Stripe, en el QR del carnet y en el enlace de baja de los correos. Si se
# repitiera, lo que recibió una persona después de la copia valdría para otra.
CON_NUMERO_FUERA = ("cuentas", "carnets", "pagos", "suscripciones", "pedidos")
MARGEN = 10_000


@dataclass
class Resultado:
    correos: int = 0
    detenidos: int = 0
    devueltos: int = 0
    bajas: int = 0
    permisos: int = 0
    # Cuentas y membresías suspendidas, organizadores y usuarios del panel retirados, y carnets
    # sustituidos.
    accesos: int = 0
    claves: int = 0
    sesiones: int = 0
    # `None`: Stripe no está configurado.
    errores_stripe: int | None = None
    errores_avisos: int = 0
    # Las cuentas con las que no se ha podido y el tipo de error. El mensaje puede llevar datos.
    sin_repetir: dict[int, str] = field(default_factory=dict)


def _apartar_numeros(db: Session, ultimo_socio: int) -> None:
    """Los que se dieron después de la copia no se vuelven a dar.

    El de socio no salta, porque lo ve la gente: sigue por donde iba.
    """
    db.execute(
        text("UPDATE contadores SET valor = greatest(valor, :n) WHERE nombre = 'socios'"),
        {"n": ultimo_socio},
    )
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


def _repetir(db: Session, antes: Persona, ajustes: Settings, ahora: datetime) -> Counter[str]:
    """Lo que ya se le había retirado a una cuenta, por ella misma o por la asociación."""
    cuenta = db.get(Cuenta, antes.id, with_for_update=True)
    if cuenta is None or cuenta.creado_en != antes.creado_en or cuenta.estado == "baja":
        return Counter()
    if antes.estado == "baja":
        renovacion.terminar_por_baja(db, cuenta, ajustes, ahora)
        cuentas.repetir_baja(db, cuenta, CAUSA)
        return Counter(bajas=1)
    hecho = Counter(
        permisos=cuentas.retirar_permisos(
            db,
            cuenta,
            comunicaciones=not antes.comunicaciones,
            listados=not antes.listados,
            causa=CAUSA,
        ),
        claves=cuentas.reponer_password(db, cuenta, antes.hash_password, CAUSA),
    )
    if antes.estado == "suspendida":
        hecho["accesos"] += cuentas.repetir_suspension(db, cuenta, antes.motivo_suspension, CAUSA)
    if antes.organiza is False:
        hecho["accesos"] += designaciones.repetir_revocacion(
            db, cuenta.id, antes.motivo_revocacion, CAUSA
        )
    socio = membresia.socio_de_cuenta(db, cuenta.id, bloquear=True) if antes.socio else None
    if socio is not None and antes.socio is not None:
        if antes.socio.motivo_suspension is not None:
            hecho["accesos"] += membresia.repetir_suspension(
                db, socio, antes.socio.motivo_suspension, CAUSA, ahora
            )
        hecho["accesos"] += carnets.repetir_revocacion(db, socio, antes.socio.carnet_id, CAUSA)
    return hecho


def _repetir_en_el_panel(db: Session, antes: Situacion) -> Counter[str]:
    hecho: Counter[str] = Counter()
    for a in antes.administradores:
        admin = db.get(Administrador, a.id, with_for_update=True)
        if admin is not None and admin.creado_en == a.creado_en:
            hecho.update(administradores.repetir_retirada(admin, a.activo, a.hash_password))
    return hecho


def _vaciar_cola(db: Session, r: Resultado, antes: Situacion, ahora: datetime) -> None:
    """Nada de lo que había en la cola sale: pudo salir ya (FR-040).

    Un envío programado para más adelante sigue en pie solo si también lo estaba en la base que se
    deja. Si no, pudo cancelarse o adelantarse después de la copia, y vuelve a borrador.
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
        elif (
            e.programado_para <= ahora
            or (e.id, e.version, e.programado_para) not in antes.programados
        ):
            envios.devolver(e)
            envios.auditar(db, e, "devuelto", causa=CAUSA)
            r.devueltos += 1


def preparar(
    fabrica: sessionmaker[Session],
    ajustes: Settings,
    pasarela: Pasarela | None,
    antes: Situacion,
    ahora: datetime,
) -> Resultado:
    """El orden importa: conciliar y crear los avisos que ya tocaban van antes de vaciar la cola.

    Si fueran después, lo que ya se envió volvería a salir en la hora siguiente.
    """
    r = Resultado()
    with fabrica() as db:
        _apartar_numeros(db, antes.ultimo_socio)
        r.sesiones = _cerrar_sesiones(db, ahora)
        hecho = _repetir_en_el_panel(db, antes)
        db.commit()
    for persona in antes.cuentas:
        with fabrica() as db:
            try:
                suyo = _repetir(db, persona, ajustes, ahora)
                db.commit()
            except Exception as error:
                db.rollback()
                r.sin_repetir[persona.id] = type(error).__name__
                continue
        hecho.update(suyo)
    r.bajas, r.permisos = hecho["bajas"], hecho["permisos"]
    r.accesos, r.claves = hecho["accesos"], hecho["claves"]
    if pasarela is not None:
        r.errores_stripe = conciliacion.conciliar(fabrica, pasarela, ajustes, 0, ahora).errores
    r.errores_avisos = avisos.procesar(fabrica, ajustes, ahora, a_cualquier_hora=True).errores
    with fabrica() as db:
        _vaciar_cola(db, r, antes, ahora)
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
                "accesos": r.accesos,
                "claves": r.claves,
            },
        )
        db.commit()
    return r
