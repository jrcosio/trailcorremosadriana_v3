"""Cola de correo transaccional en PostgreSQL (feature 013, research R13, FR-040–FR-043).

- `encolar` añade el correo a la transacción en curso, sin `commit` propio: si la operación que
  lo origina se deshace, el correo no existe (FR-040).
- `procesar_lote` lo usa el servicio `worker`. Reclama filas con `FOR UPDATE SKIP LOCKED`, de
  modo que dos procesos nunca toman la misma, y las marca `enviando` con un plazo de posesión.
  Envía fuera de la transacción y deja cada fila `enviado`, reprogramada con espera creciente o
  `fallido`. Si el proceso muere a mitad, las filas vuelven a reclamarse al vencer el plazo.
- Al enviar, fallar o cancelar se vacía `datos`, que puede contener enlaces con token (FR-042).
- Feature 017: si el correo lleva un aviso de la cuota, antes de cada intento se comprueba que sigue
  procediendo, y el aviso acaba igual que su correo, en la misma transacción (research R7).
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, sessionmaker

from app.correo import plantillas
from app.correo.transporte import ErrorPermanente, ErrorTemporal, Transporte
from app.models import Correo, Proceso

PROCESO = "correos"
PLAZO_RECLAMO = timedelta(minutes=5)
# Espera tras el intento n.º 1, 2, 3, 4 y 5; el sexto fallo deja el correo `fallido`.
ESPERAS = (
    timedelta(minutes=1),
    timedelta(minutes=5),
    timedelta(minutes=15),
    timedelta(minutes=60),
    timedelta(hours=4),
)
MAX_INTENTOS = len(ESPERAS) + 1
LOTE = 20
TRANSPORTE_DESACTIVADO = "Transporte de correo desactivado (CORREO_TRANSPORTE=ninguno)."


def _ahora() -> datetime:
    return datetime.now(UTC)


def encolar(
    db: Session,
    destinatario: str,
    plantilla: str,
    datos: dict[str, Any],
    cuenta_id: int | None = None,
    clave_unica: str | None = None,
) -> int | None:
    """Añade el correo a la transacción y devuelve su id; con `clave_unica` repetida no se
    encola otra vez y devuelve `None`."""
    if plantilla not in plantillas.PLANTILLAS:
        raise ValueError(f"Plantilla de correo desconocida: {plantilla}")
    sentencia = insert(Correo).values(
        destinatario=destinatario,
        plantilla=plantilla,
        datos=datos,
        cuenta_id=cuenta_id,
        clave_unica=clave_unica,
    )
    if clave_unica is not None:
        sentencia = sentencia.on_conflict_do_nothing(index_elements=[Correo.clave_unica])
    return db.execute(sentencia.returning(Correo.id)).scalar_one_or_none()


def cancelar_de_cuenta(db: Session, cuenta_id: int, destinatario: str) -> int:
    """Baja (FR-026): los correos aún no enviados se cancelan y pierden dirección y datos."""
    from app.services import avisos  # importa este módulo

    resultado = db.execute(
        update(Correo)
        .where(Correo.cuenta_id == cuenta_id, Correo.estado.in_(("pendiente", "enviando")))
        .values(estado="cancelado", datos={}, reclamado_hasta=None)
    )
    # Ningún correo de la cuenta conserva su dirección ni sus datos, tampoco los ya enviados o
    # fallidos (R12). El `worker` ya vacía `datos` al cerrar cada envío; esto cubre cualquier
    # fila que los conserve.
    db.execute(
        update(Correo)
        .where(Correo.cuenta_id == cuenta_id)
        .values(destinatario=destinatario, datos={})
    )
    avisos.omitir_de_cuenta(db, cuenta_id, _ahora())
    return resultado.rowcount or 0


@dataclass(frozen=True)
class _Reclamado:
    id: int
    destinatario: str
    plantilla: str
    datos: dict[str, Any]
    intentos: int


@dataclass
class ResultadoLote:
    enviados: int = 0
    reprogramados: int = 0
    fallidos: int = 0
    # Feature 017: ya no procedían, o esperan al horario de envío.
    omitidos: int = 0
    aplazados: int = 0

    @property
    def total(self) -> int:
        return self.enviados + self.reprogramados + self.fallidos + self.omitidos + self.aplazados


def _reclamar(db: Session, ahora: datetime, limite: int) -> list[_Reclamado]:
    filas = db.scalars(
        select(Correo)
        .where(
            or_(
                (Correo.estado == "pendiente") & (Correo.disponible_en <= ahora),
                (Correo.estado == "enviando") & (Correo.reclamado_hasta < ahora),
            )
        )
        .order_by(Correo.disponible_en, Correo.id)
        .limit(limite)
        .with_for_update(skip_locked=True)
    ).all()
    reclamados = []
    for fila in filas:
        fila.estado = "enviando"
        fila.reclamado_hasta = ahora + PLAZO_RECLAMO
        fila.intentos += 1
        reclamados.append(
            _Reclamado(fila.id, fila.destinatario, fila.plantilla, dict(fila.datos), fila.intentos)
        )
    db.commit()
    return reclamados


# Cómo acaba el aviso según cómo acaba su correo (feature 017).
_FIN_DEL_AVISO = {"enviado": "enviado", "fallido": "fallido", "cancelado": "omitido"}


def _cerrar(
    db: Session, correo_id: int, ahora: datetime, motivo: str | None = None, **valores: Any
) -> None:
    """Actualiza una fila que sigue `enviando` (una baja intermedia la habrá cancelado)."""
    from app.services import avisos

    cerrado = db.execute(
        update(Correo)
        .where(Correo.id == correo_id, Correo.estado == "enviando")
        .values(reclamado_hasta=None, **valores)
        .returning(Correo.id)
    ).scalar_one_or_none()
    fin = _FIN_DEL_AVISO.get(valores["estado"])
    if cerrado is not None and fin is not None:
        avisos.resolver(db, correo_id, fin, ahora, motivo)
    db.commit()


def _registrar_proceso(
    db: Session, ahora: datetime, resultado: ResultadoLote, error: str | None
) -> None:
    fila = db.get(Proceso, PROCESO, with_for_update=True)
    if fila is None:
        fila = Proceso(nombre=PROCESO, detalle={})
        db.add(fila)
    detalle = dict(fila.detalle or {})
    detalle["enviados"] = int(detalle.get("enviados", 0)) + resultado.enviados
    detalle["fallidos"] = int(detalle.get("fallidos", 0)) + resultado.fallidos
    if resultado.enviados:
        detalle["ultimo_envio_en"] = ahora.isoformat()
    fila.detalle = detalle
    fila.ultimo_intento_en = ahora
    if error is None:
        fila.ultimo_exito_en = ahora
    else:
        fila.ultimo_error = error[:500]
    db.commit()


def procesar_lote(
    fabrica: sessionmaker[Session],
    transporte: Transporte,
    ahora: datetime | None = None,
    limite: int = LOTE,
    reloj: Callable[[], datetime] = _ahora,
) -> ResultadoLote:
    """Envía hasta `limite` correos disponibles y registra la vuelta en `procesos`.

    `ahora` decide qué correos se reclaman; `reloj`, la hora de cada intento.
    """
    from app.services import avisos

    ahora = ahora or reloj()
    resultado = ResultadoLote()
    with fabrica() as db:
        if not transporte.activo:
            _registrar_proceso(db, ahora, resultado, TRANSPORTE_DESACTIVADO)
            return resultado
        reclamados = _reclamar(db, ahora, limite)
        ultimo_error: str | None = None
        for c in reclamados:
            instante = reloj()
            try:
                # En una sesión propia: la del lote conservaría lo leído para el correo anterior.
                with fabrica() as lectura:
                    decision = avisos.antes_de_enviar(lectura, c.id, instante)
                if decision.motivo is not None:
                    _cerrar(db, c.id, instante, decision.motivo, estado="cancelado", datos={})
                    resultado.omitidos += 1
                    continue
                if decision.hasta is not None:
                    # No es un intento: no se ha hablado con el servidor de correo.
                    _cerrar(
                        db,
                        c.id,
                        instante,
                        estado="pendiente",
                        disponible_en=decision.hasta,
                        intentos=c.intentos - 1,
                    )
                    resultado.aplazados += 1
                    continue
                mensaje = plantillas.renderizar(c.plantilla, c.destinatario, c.datos)
                transporte.enviar(mensaje)
            except (KeyError, ValueError, ErrorPermanente) as exc:
                error = f"Error permanente: {type(exc).__name__}"
                if isinstance(exc, ErrorPermanente):
                    error = f"Error permanente: {exc}"
                ultimo_error = error
                _cerrar(db, c.id, reloj(), estado="fallido", datos={}, ultimo_error=error[:500])
                resultado.fallidos += 1
                continue
            except Exception as exc:  # cualquier otro fallo es temporal
                # Solo los errores de los transportes propios traen un texto ya limpio (R14);
                # de cualquier otra excepción se guarda el tipo, porque su texto podría llevar
                # la dirección o el contenido del mensaje (FR-051, US10).
                detalle = str(exc) if isinstance(exc, ErrorTemporal) and str(exc) else ""
                error = f"Error temporal: {detalle or type(exc).__name__}"
                ultimo_error = error
                if c.intentos >= MAX_INTENTOS:
                    _cerrar(
                        db,
                        c.id,
                        reloj(),
                        estado="fallido",
                        datos={},
                        ultimo_error=error[:500],
                    )
                    resultado.fallidos += 1
                else:
                    momento = reloj()
                    _cerrar(
                        db,
                        c.id,
                        momento,
                        estado="pendiente",
                        disponible_en=momento + ESPERAS[c.intentos - 1],
                        ultimo_error=error[:500],
                    )
                    resultado.reprogramados += 1
                continue
            momento = reloj()
            _cerrar(
                db,
                c.id,
                momento,
                estado="enviado",
                enviado_en=momento,
                datos={},
                ultimo_error=None,
            )
            resultado.enviados += 1
        _registrar_proceso(db, ahora, resultado, ultimo_error)
    return resultado


def contar_por_estado(db: Session) -> dict[str, int]:
    filas = db.execute(select(Correo.estado, func.count()).group_by(Correo.estado)).all()
    return {estado: n for estado, n in filas}


def estado_proceso(db: Session) -> Proceso | None:
    return db.get(Proceso, PROCESO)
