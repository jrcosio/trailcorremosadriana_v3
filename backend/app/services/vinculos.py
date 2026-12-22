"""Vinculaciones del Pasaporte: solicitudes, decisiones y resultados adjudicados (feature 019).

Solo una decisión humana crea o confirma una vinculación. Cuando una clasificación se sustituye, se
borra o cambia de prueba, `invalidar` deja en revisión las que apuntaban a sus filas, dentro de la
misma transacción (research R4). `services/clasificaciones.py` llama a este módulo, así que aquí no
se importa: lo que necesita las clasificaciones públicas está en `services/pasaporte.py`.

Orden de bloqueo: cuenta → clasificación → solicitud → vinculación (R6). Como en `membresia`, las
operaciones no hacen `commit`: lo hace la ruta.

Los textos que escriben las personas y el dorsal nunca van a la auditoría (FR-023): el registro
sobrevive a la baja de la cuenta, y un dorsal lleva a un nombre publicado.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import ColumnElement, Select, and_, case, delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import (
    AclaracionVinculo,
    Administrador,
    Carrera,
    CarreraEdicion,
    Clasificacion,
    Cuenta,
    Edicion,
    Resultado,
    SolicitudVinculo,
    VinculoResultado,
)
from app.models.pasaporte import ABIERTAS
from app.services import auditoria
from app.services.contenido import es_modalidad_solidaria
from app.services.csv_clasificaciones import texto_busqueda
from app.services.errores import Conflicto, NoEncontrado
from app.services.membresia import DatoInvalido, ahora_utc, con_bloqueo

LIMITE_MAX = 100
ABIERTAS_MAX = 10
FILAS_MAX = 20
TEXTO_MIN = 3

ENTIDAD = "solicitud_vinculo"

SOLICITUD_NO_EXISTE = "La solicitud no existe."
VINCULO_NO_EXISTE = "La vinculación no existe."
PRUEBA_NO_DISPONIBLE = "Revisa el campo «prueba»: su clasificación no está publicada."
DORSAL_NO_ESTA = "Revisa el campo «dorsal»: no está en la clasificación de esa prueba."
YA_PEDIDA = "Ya tienes una solicitud abierta para esa prueba. Mírala en tu Pasaporte."
YA_VINCULADA = "Ya tienes vinculada esa prueba. Mírala en tu Pasaporte."
DEMASIADAS_ABIERTAS = (
    f"Tienes {ABIERTAS_MAX} solicitudes sin resolver. Espera a que la organización las revise."
)
ACLARACION_PEDIDA = "Ya se ha pedido una aclaración. Espera la respuesta o resuelve la solicitud."
YA_NO_ESPERA = "Esta solicitud ha cambiado y ya no espera tu respuesta. Recarga la página."
FALTA_FILA = "Elige la fila de la clasificación que corresponde a esta persona."
FALTA_EVIDENCIA = (
    "Marca que has contrastado la participación con la evidencia de la organización. Coincidir en "
    "nombre, dorsal o club no basta."
)
FALTA_TEXTO = "Escribe el texto para el solicitante, de 3 a 500 caracteres."
YA_RESUELTA = "Esta solicitud ya está resuelta. Recarga la página para ver la decisión."
SIN_CLASIFICACION = "La clasificación de esta prueba no está publicada: no se puede vincular."
FILA_CAMBIADA = (
    "Esa fila ya no está en la clasificación: se ha vuelto a importar. Recarga la página."
)
FILA_OCUPADA = "Ese resultado ya está vinculado a otra cuenta."
NO_ESTA_EN_REVISION = "Esta vinculación ya no está en revisión. Recarga la página."


class CuentaNoActiva(Exception):
    """La cuenta se dio de baja o se suspendió mientras enviaba: la ruta responde 401."""


@dataclass(frozen=True)
class MiSolicitud:
    solicitud: SolicitudVinculo
    aclaraciones: Sequence[AclaracionVinculo]
    en_revision: bool


@dataclass(frozen=True)
class FilaSolicitud:
    solicitud: SolicitudVinculo
    cuenta: Cuenta
    situacion: str
    respondida: bool


@dataclass(frozen=True)
class Fila:
    """Una fila oficial y, si está vinculada, la solicitud y la cuenta que la tienen."""

    resultado: Resultado
    solicitud_id: int | None
    cuenta: str | None


@dataclass(frozen=True)
class Otra:
    id: int
    cuenta: str
    situacion: str


@dataclass(frozen=True)
class FichaSolicitud:
    solicitud: SolicitudVinculo
    cuenta: Cuenta
    situacion: str
    aclaraciones: Sequence[AclaracionVinculo]
    vinculo: VinculoResultado | None
    clasificacion: Clasificacion | None
    candidata: Fila | None
    otras: Sequence[Otra]
    administradores: dict[int, str]


# ── Situación (R20) ──────────────────────────────────────────────────────────────────────────


def situacion_sql() -> ColumnElement[str]:
    """El estado de la solicitud o, aprobada con la vinculación en revisión, `en_revision`.

    Las cinco situaciones no se solapan: los números del resumen suman lo mismo que sus listados.
    """
    return case(
        (
            and_(SolicitudVinculo.estado == "aprobada", VinculoResultado.estado == "en_revision"),
            "en_revision",
        ),
        else_=SolicitudVinculo.estado,
    )


def _con_vinculo(consulta: Select) -> Select:
    return consulta.outerjoin(
        VinculoResultado, VinculoResultado.solicitud_id == SolicitudVinculo.id
    )


def _nombre(cuenta: Cuenta) -> str:
    return f"{cuenta.nombre} {cuenta.apellidos}".strip()


# ── Corredor (US1 y US8) ─────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Opcion:
    clasificacion: str
    anio: int
    prueba: str
    km: float | None
    ya_pedida: bool


def _publicadas() -> Select:
    return (
        select(Clasificacion, CarreraEdicion, Carrera, Edicion)
        .join(CarreraEdicion, CarreraEdicion.id == Clasificacion.carrera_edicion_id)
        .join(Carrera, Carrera.id == CarreraEdicion.carrera_id)
        .join(Edicion, Edicion.id == CarreraEdicion.edicion_id)
        .where(Clasificacion.publicada.is_(True))
    )


def _solidaria(carrera: Carrera) -> bool:
    return es_modalidad_solidaria({"id": carrera.slug, "title": carrera.nombre})


def _pruebas_ocupadas(db: Session, cuenta_id: int) -> set[int | None]:
    """Pruebas de una edición que esta cuenta ya tiene vinculadas o pedidas."""
    vinculadas = select(VinculoResultado.carrera_edicion_id).where(
        VinculoResultado.cuenta_id == cuenta_id
    )
    pedidas = select(SolicitudVinculo.carrera_edicion_id).where(
        SolicitudVinculo.cuenta_id == cuenta_id, SolicitudVinculo.estado.in_(ABIERTAS)
    )
    return set(db.scalars(vinculadas.union(pedidas)))


def opciones(db: Session, cuenta_id: int) -> list[Opcion]:
    """Pruebas con clasificación publicada, de la edición más reciente a la más antigua (FR-005)."""
    ocupadas = _pruebas_ocupadas(db, cuenta_id)
    filas = db.execute(
        _publicadas().order_by(Edicion.anio.desc(), CarreraEdicion.km.desc(), Carrera.id)
    ).all()
    return [
        Opcion(
            c.identificador,
            edicion.anio,
            carrera.nombre,
            float(prueba.km) or None,
            prueba.id in ocupadas,
        )
        for c, prueba, carrera, edicion in filas
        if not _solidaria(carrera)
    ]


def solicitar(
    db: Session, cuenta_id: int, clasificacion: str, dorsal: str, comentario: str
) -> MiSolicitud:
    """Crea la solicitud, pendiente de revisión (FR-005 a FR-008; R11).

    No dice nada si la fila ya es de otra cuenta: eso solo lo ve quien revisa (FR-007).
    """
    cuenta = db.scalar(con_bloqueo(select(Cuenta).where(Cuenta.id == cuenta_id)))
    if cuenta is None or cuenta.estado != "activa":
        raise CuentaNoActiva
    fila = db.execute(_publicadas().where(Clasificacion.identificador == clasificacion)).first()
    if fila is None or _solidaria(fila.Carrera):
        raise DatoInvalido(PRUEBA_NO_DISPONIBLE)
    prueba = fila.CarreraEdicion
    # El mismo criterio que el índice único de `resultados`: sin distinguir mayúsculas.
    oficial = db.scalar(
        select(Resultado.dorsal).where(
            Resultado.clasificacion_id == fila.Clasificacion.id,
            Resultado.dorsal != "",
            func.lower(Resultado.dorsal) == func.lower(dorsal),
        )
    )
    if oficial is None:
        raise DatoInvalido(DORSAL_NO_ESTA)
    if db.scalar(
        select(VinculoResultado.id).where(
            VinculoResultado.cuenta_id == cuenta_id,
            VinculoResultado.carrera_edicion_id == prueba.id,
        )
    ):
        raise Conflicto(YA_VINCULADA)
    abiertas = list(
        db.scalars(
            select(SolicitudVinculo.carrera_edicion_id).where(
                SolicitudVinculo.cuenta_id == cuenta_id, SolicitudVinculo.estado.in_(ABIERTAS)
            )
        )
    )
    if prueba.id in abiertas:
        raise Conflicto(YA_PEDIDA)
    if len(abiertas) >= ABIERTAS_MAX:
        raise Conflicto(DEMASIADAS_ABIERTAS)
    solicitud = SolicitudVinculo(
        cuenta_id=cuenta_id,
        carrera_edicion_id=prueba.id,
        edicion_anio=fila.Edicion.anio,
        prueba=fila.Carrera.nombre,
        dorsal=oficial,
        comentario_privado=comentario,
    )
    db.add(solicitud)
    db.flush()
    db.refresh(solicitud)
    _auditar(db, "cuenta", cuenta_id, "vinculo.solicitado", solicitud)
    return MiSolicitud(solicitud, [], False)


def _aclaraciones(db: Session, ids: Sequence[int]) -> dict[int, list[AclaracionVinculo]]:
    por_solicitud: dict[int, list[AclaracionVinculo]] = {i: [] for i in ids}
    if ids:
        for a in db.scalars(
            select(AclaracionVinculo)
            .where(AclaracionVinculo.solicitud_id.in_(ids))
            .order_by(AclaracionVinculo.id)
        ):
            por_solicitud[a.solicitud_id].append(a)
    return por_solicitud


def mis_solicitudes(
    db: Session, cuenta_id: int, solicitud_id: int | None = None
) -> list[MiSolicitud]:
    """Las de la cuenta: primero las abiertas y, después, las más recientes (FR-010)."""
    consulta = _con_vinculo(select(SolicitudVinculo, situacion_sql())).where(
        SolicitudVinculo.cuenta_id == cuenta_id
    )
    if solicitud_id is not None:
        consulta = consulta.where(SolicitudVinculo.id == solicitud_id)
    filas = db.execute(
        consulta.order_by(
            SolicitudVinculo.estado.in_(ABIERTAS).desc(),
            SolicitudVinculo.creado_en.desc(),
            SolicitudVinculo.id.desc(),
        )
    ).all()
    aclaraciones = _aclaraciones(db, [s.id for s, _ in filas])
    return [
        MiSolicitud(s, aclaraciones[s.id], situacion == "en_revision") for s, situacion in filas
    ]


def por_responder(db: Session, cuenta_id: int) -> int:
    """Cuántas esperan una respuesta del corredor (FR-012)."""
    return (
        db.scalar(
            select(func.count())
            .select_from(SolicitudVinculo)
            .where(
                SolicitudVinculo.cuenta_id == cuenta_id,
                SolicitudVinculo.estado == "requiere_informacion",
            )
        )
        or 0
    )


def responder(
    db: Session, cuenta_id: int, solicitud_id: int, respuesta: str, version: int
) -> MiSolicitud:
    """Contesta a la aclaración y devuelve la solicitud a la cola (US8)."""
    solicitud = db.scalar(
        con_bloqueo(
            select(SolicitudVinculo).where(
                SolicitudVinculo.id == solicitud_id, SolicitudVinculo.cuenta_id == cuenta_id
            )
        )
    )
    if solicitud is None:
        raise NoEncontrado(SOLICITUD_NO_EXISTE)
    if solicitud.version != version or solicitud.estado != "requiere_informacion":
        raise Conflicto(YA_NO_ESPERA)
    db.execute(
        update(AclaracionVinculo)
        .where(
            AclaracionVinculo.solicitud_id == solicitud.id,
            AclaracionVinculo.respondida_en.is_(None),
        )
        .values(respuesta=respuesta, respondida_en=ahora_utc())
    )
    solicitud.estado = "pendiente"
    solicitud.version += 1
    _auditar(db, "cuenta", cuenta_id, "vinculo.respondido", solicitud)
    db.flush()
    return mis_solicitudes(db, cuenta_id, solicitud.id)[0]


def borrar_de_cuenta(db: Session, cuenta_id: int) -> None:
    """Baja de la cuenta: sus solicitudes, con sus aclaraciones y vinculaciones (FR-046).

    Quien llama ya tiene la cuenta bloqueada (R6). Las filas oficiales quedan libres.
    """
    db.execute(delete(SolicitudVinculo).where(SolicitudVinculo.cuenta_id == cuenta_id))


# ── Panel: listado y ficha (US2, FR-014 y FR-015) ────────────────────────────────────────────


def _auditar(
    db: Session,
    actor: str,
    actor_id: int | None,
    accion: str,
    solicitud: SolicitudVinculo,
    **datos: Any,
) -> None:
    datos = {"edicion": solicitud.edicion_anio, "prueba": solicitud.prueba, **datos}
    auditoria.registrar(db, actor, actor_id, accion, ENTIDAD, solicitud.id, datos=datos)


def _condiciones(situacion: str) -> list[ColumnElement[bool]]:
    if situacion == "todas":
        return []
    if situacion == "por_atender":
        return [situacion_sql().in_(("pendiente", "en_revision"))]
    return [situacion_sql() == situacion]


def listar(
    db: Session,
    *,
    situacion: str = "por_atender",
    q: str | None = None,
    limite: int = 25,
    desplazamiento: int = 0,
) -> tuple[list[FilaSolicitud], int]:
    """Página y total. Lo que espera a la administración, lo más antiguo primero (FR-014)."""
    condiciones = _condiciones(situacion)
    if q and q.strip():
        texto = q.strip().lower()
        # La expresión del índice de búsqueda de cuentas (013), para que lo use.
        persona = func.lower(Cuenta.nombre + " " + Cuenta.apellidos + " " + Cuenta.correo)
        condiciones.append(
            or_(
                persona.contains(texto, autoescape=True),
                func.lower(SolicitudVinculo.dorsal) == texto,
            )
        )
    base = _con_vinculo(
        select(SolicitudVinculo).join(Cuenta, Cuenta.id == SolicitudVinculo.cuenta_id)
    ).where(*condiciones)
    total = db.scalar(base.with_only_columns(func.count(), maintain_column_froms=True)) or 0
    respondida = (
        select(AclaracionVinculo.id)
        .where(
            AclaracionVinculo.solicitud_id == SolicitudVinculo.id,
            AclaracionVinculo.respondida_en.is_not(None),
        )
        .exists()
    )
    if situacion in ("por_atender", "pendiente", "en_revision", "requiere_informacion"):
        espera = func.coalesce(VinculoResultado.en_revision_desde, SolicitudVinculo.creado_en)
        orden = (espera.asc(), SolicitudVinculo.id.asc())
    else:
        ultimo = func.coalesce(SolicitudVinculo.resuelta_en, SolicitudVinculo.creado_en)
        orden = (ultimo.desc(), SolicitudVinculo.id.desc())
    filas = db.execute(
        base.with_only_columns(
            SolicitudVinculo, Cuenta, situacion_sql(), respondida, maintain_column_froms=True
        )
        .order_by(*orden)
        .limit(limite)
        .offset(desplazamiento)
    ).all()
    return [FilaSolicitud(s, c, sit, sit == "pendiente" and r) for s, c, sit, r in filas], total


def contar(db: Session, situacion: str) -> int:
    """El total del listado con ese filtro, para el resumen (SC-010)."""
    consulta = _con_vinculo(select(func.count()).select_from(SolicitudVinculo))
    return db.scalar(consulta.where(*_condiciones(situacion))) or 0


def recuento(db: Session) -> tuple[int, dict[str, int]]:
    """Vinculaciones en revisión y vigentes por clasificación, para su aviso (FR-039; R19)."""
    en_revision = db.scalar(
        select(func.count())
        .select_from(VinculoResultado)
        .where(VinculoResultado.estado == "en_revision")
    )
    vigentes = db.execute(
        select(Clasificacion.identificador, func.count())
        .join(Resultado, Resultado.clasificacion_id == Clasificacion.id)
        .join(VinculoResultado, VinculoResultado.resultado_id == Resultado.id)
        .group_by(Clasificacion.identificador)
    ).all()
    return en_revision or 0, {identificador: n for identificador, n in vigentes}


def _filas_de(db: Session, clasificacion_id: int, *condiciones: ColumnElement[bool]) -> list[Fila]:
    consulta = (
        select(Resultado, VinculoResultado.solicitud_id, Cuenta)
        .outerjoin(VinculoResultado, VinculoResultado.resultado_id == Resultado.id)
        .outerjoin(Cuenta, Cuenta.id == VinculoResultado.cuenta_id)
        .where(Resultado.clasificacion_id == clasificacion_id, *condiciones)
        .order_by(Resultado.orden)
        .limit(FILAS_MAX)
    )
    return [Fila(r, s, _nombre(c) if c else None) for r, s, c in db.execute(consulta)]


def _clasificacion_de(db: Session, prueba_id: int | None) -> Clasificacion | None:
    if prueba_id is None:
        return None
    return db.scalar(select(Clasificacion).where(Clasificacion.carrera_edicion_id == prueba_id))


def ficha(db: Session, solicitud_id: int) -> FichaSolicitud:
    """La solicitud con la fila oficial de su dorsal, de quién es y quién más lo pide (FR-015)."""
    fila = db.execute(
        _con_vinculo(
            select(SolicitudVinculo, Cuenta, VinculoResultado, situacion_sql()).join(
                Cuenta, Cuenta.id == SolicitudVinculo.cuenta_id
            )
        ).where(SolicitudVinculo.id == solicitud_id)
    ).first()
    if fila is None:
        raise NoEncontrado(SOLICITUD_NO_EXISTE)
    solicitud, cuenta, vinculo, situacion = fila
    clasificacion = _clasificacion_de(db, solicitud.carrera_edicion_id)
    dorsal = vinculo.dorsal if vinculo else solicitud.dorsal
    candidatas = []
    if clasificacion is not None:
        candidatas = _filas_de(
            db,
            clasificacion.id,
            Resultado.dorsal != "",
            func.lower(Resultado.dorsal) == func.lower(dorsal),
        )
    otras = db.execute(
        _con_vinculo(
            select(SolicitudVinculo.id, Cuenta, situacion_sql()).join(
                Cuenta, Cuenta.id == SolicitudVinculo.cuenta_id
            )
        )
        .where(
            SolicitudVinculo.id != solicitud.id,
            SolicitudVinculo.carrera_edicion_id == solicitud.carrera_edicion_id,
            func.lower(func.coalesce(VinculoResultado.dorsal, SolicitudVinculo.dorsal))
            == func.lower(dorsal),
            SolicitudVinculo.estado != "rechazada",
        )
        .order_by(SolicitudVinculo.id)
    ).all()
    aclaraciones = _aclaraciones(db, [solicitud.id])[solicitud.id]
    quienes = {solicitud.resuelta_por, *(a.pedida_por for a in aclaraciones)}
    if vinculo:
        quienes.add(vinculo.aprobado_por)
    administradores = db.execute(
        select(Administrador.id, Administrador.usuario).where(
            Administrador.id.in_(quienes - {None})
        )
    ).all()
    return FichaSolicitud(
        solicitud=solicitud,
        cuenta=cuenta,
        situacion=situacion,
        aclaraciones=aclaraciones,
        vinculo=vinculo,
        clasificacion=clasificacion,
        candidata=candidatas[0] if candidatas else None,
        otras=[Otra(i, _nombre(c), s) for i, c, s in otras],
        administradores={i: u for i, u in administradores},
    )


def buscar_filas(db: Session, solicitud_id: int, q: str) -> tuple[list[Fila], int]:
    """Otras filas de la misma clasificación, por dorsal, nombre o club (FR-015, FR-038)."""
    solicitud = db.get(SolicitudVinculo, solicitud_id)
    if solicitud is None:
        raise NoEncontrado(SOLICITUD_NO_EXISTE)
    clasificacion = _clasificacion_de(db, solicitud.carrera_edicion_id)
    texto = texto_busqueda(q).strip()
    if clasificacion is None or not texto:
        return [], 0
    contiene = Resultado.busqueda.contains(texto, autoescape=True)
    total = db.scalar(
        select(func.count())
        .select_from(Resultado)
        .where(Resultado.clasificacion_id == clasificacion.id, contiene)
    )
    return _filas_de(db, clasificacion.id, contiene), total or 0


# ── Panel: decisiones (US2, US3 y US7) ───────────────────────────────────────────────────────


def _texto_para_solicitante(texto: str | None) -> str:
    limpio = (texto or "").strip()
    if not TEXTO_MIN <= len(limpio) <= 500:
        raise DatoInvalido(FALTA_TEXTO)
    return limpio


def _exigir_evidencia(resultado_id: int | None, evidencia: bool | None) -> int:
    if resultado_id is None:
        raise DatoInvalido(FALTA_FILA)
    if evidencia is not True:
        raise DatoInvalido(FALTA_EVIDENCIA)
    return resultado_id


def _bloquear_clasificacion(db: Session, prueba_id: int | None) -> Clasificacion:
    """La clasificación publicada de esa prueba, bloqueada: una importación a la vez espera."""
    clasificacion = None
    if prueba_id is not None:
        clasificacion = db.scalar(
            con_bloqueo(
                select(Clasificacion).where(
                    Clasificacion.carrera_edicion_id == prueba_id,
                    Clasificacion.publicada.is_(True),
                )
            )
        )
    if clasificacion is None:
        raise Conflicto(SIN_CLASIFICACION)
    return clasificacion


def _fila_libre(db: Session, clasificacion: Clasificacion, resultado_id: int) -> Resultado:
    """La fila elegida, si sigue en la clasificación y no es de otra cuenta (R12)."""
    resultado = db.scalar(
        select(Resultado)
        .where(Resultado.id == resultado_id, Resultado.clasificacion_id == clasificacion.id)
        .execution_options(populate_existing=True)
    )
    if resultado is None:
        raise Conflicto(FILA_CAMBIADA)
    duena = db.scalar(
        select(Cuenta)
        .join(VinculoResultado, VinculoResultado.cuenta_id == Cuenta.id)
        .where(VinculoResultado.resultado_id == resultado_id)
    )
    if duena is not None:
        raise Conflicto(f"Ese resultado ya está vinculado a la cuenta de {_nombre(duena)}.")
    return resultado


def _contrastado(clasificacion: Clasificacion, r: Resultado, admin_id: int) -> dict[str, Any]:
    """La copia de lo que el revisor tuvo delante, y quién y cuándo (FR-021)."""
    return {
        "resultado_id": r.id,
        "dorsal": r.dorsal,
        "nombre_oficial": r.nombre,
        "tiempo": r.tiempo,
        "posicion": r.posicion,
        "categoria": r.categoria,
        "estado_deportivo": r.estado,
        "importada_en_origen": clasificacion.importada_en,
        "aprobado_por": admin_id,
        "aprobado_en": ahora_utc(),
    }


def _guardar_vinculo(db: Session) -> None:
    try:
        db.flush()
    except IntegrityError as exc:
        # Última barrera: los índices únicos de la tabla (R3).
        raise Conflicto(FILA_OCUPADA) from exc


def _solicitud_abierta(db: Session, solicitud_id: int, version: int) -> SolicitudVinculo:
    solicitud = db.scalar(
        con_bloqueo(select(SolicitudVinculo).where(SolicitudVinculo.id == solicitud_id))
    )
    if solicitud is None:
        raise NoEncontrado(SOLICITUD_NO_EXISTE)
    if solicitud.estado not in ABIERTAS:
        raise Conflicto(YA_RESUELTA)
    if solicitud.version != version:
        raise Conflicto()
    return solicitud


def _resolver(solicitud: SolicitudVinculo, estado: str, admin_id: int, motivo: str | None) -> None:
    solicitud.estado = estado
    solicitud.motivo_resolucion = motivo
    solicitud.resuelta_por = admin_id
    solicitud.resuelta_en = ahora_utc()


def _anotar(solicitud: SolicitudVinculo, nota: str | None) -> None:
    """Sin nota se conserva la que había; una vacía la borra."""
    if nota is not None:
        solicitud.nota_interna = nota.strip() or None


def aprobar(
    db: Session,
    solicitud_id: int,
    version: int,
    admin_id: int,
    resultado_id: int | None,
    evidencia: bool | None,
    nota: str | None,
) -> None:
    """Adjudica la fila elegida tras contrastarla con la evidencia (FR-016, FR-019 a FR-021)."""
    elegida = _exigir_evidencia(resultado_id, evidencia)
    previa = db.execute(
        select(SolicitudVinculo.cuenta_id, SolicitudVinculo.carrera_edicion_id).where(
            SolicitudVinculo.id == solicitud_id
        )
    ).first()
    if previa is None:
        raise NoEncontrado(SOLICITUD_NO_EXISTE)
    db.scalar(con_bloqueo(select(Cuenta).where(Cuenta.id == previa.cuenta_id)))
    # Una resuelta se dice como tal, aunque entretanto se haya retirado su clasificación.
    estado = db.scalar(select(SolicitudVinculo.estado).where(SolicitudVinculo.id == solicitud_id))
    if estado is not None and estado not in ABIERTAS:
        raise Conflicto(YA_RESUELTA)
    clasificacion = _bloquear_clasificacion(db, previa.carrera_edicion_id)
    solicitud = _solicitud_abierta(db, solicitud_id, version)
    resultado = _fila_libre(db, clasificacion, elegida)
    db.add(
        VinculoResultado(
            cuenta_id=solicitud.cuenta_id,
            carrera_edicion_id=solicitud.carrera_edicion_id,
            solicitud_id=solicitud.id,
            **_contrastado(clasificacion, resultado, admin_id),
        )
    )
    _resolver(solicitud, "aprobada", admin_id, None)
    _anotar(solicitud, nota)
    solicitud.version += 1
    _auditar(db, "administrador", admin_id, "vinculo.aprobado", solicitud, evidencia=True)
    _guardar_vinculo(db)


def pedir_aclaracion(
    db: Session, solicitud_id: int, version: int, admin_id: int, texto: str | None, nota: str | None
) -> None:
    pregunta = _texto_para_solicitante(texto)
    solicitud = _solicitud_abierta(db, solicitud_id, version)
    if solicitud.estado != "pendiente":
        raise Conflicto(ACLARACION_PEDIDA)
    db.add(AclaracionVinculo(solicitud_id=solicitud.id, pregunta=pregunta, pedida_por=admin_id))
    solicitud.estado = "requiere_informacion"
    _anotar(solicitud, nota)
    solicitud.version += 1
    _auditar(db, "administrador", admin_id, "vinculo.aclaracion_pedida", solicitud)
    db.flush()


def rechazar(
    db: Session, solicitud_id: int, version: int, admin_id: int, texto: str | None, nota: str | None
) -> None:
    motivo = _texto_para_solicitante(texto)
    solicitud = _solicitud_abierta(db, solicitud_id, version)
    _resolver(solicitud, "rechazada", admin_id, motivo)
    _anotar(solicitud, nota)
    solicitud.version += 1
    _auditar(db, "administrador", admin_id, "vinculo.rechazado", solicitud)
    db.flush()


def _vinculo_previo(db: Session, vinculo_id: int) -> VinculoResultado:
    vinculo = db.get(VinculoResultado, vinculo_id, populate_existing=True)
    if vinculo is None:
        raise NoEncontrado(VINCULO_NO_EXISTE)
    return vinculo


def _bloquear_vinculo(db: Session, vinculo_id: int, version: int) -> VinculoResultado:
    vinculo = db.scalar(
        con_bloqueo(select(VinculoResultado).where(VinculoResultado.id == vinculo_id))
    )
    if vinculo is None:
        raise NoEncontrado(VINCULO_NO_EXISTE)
    if vinculo.version != version:
        raise Conflicto()
    return vinculo


def confirmar(
    db: Session,
    vinculo_id: int,
    version: int,
    admin_id: int,
    resultado_id: int | None,
    evidencia: bool | None,
) -> int:
    """Devuelve al cómputo una vinculación en revisión, con la fila elegida (US7, FR-037).

    La copia contrastada se renueva entera. Devuelve el identificador de la solicitud.
    """
    elegida = _exigir_evidencia(resultado_id, evidencia)
    previo = _vinculo_previo(db, vinculo_id)
    if previo.estado != "en_revision":
        raise Conflicto(NO_ESTA_EN_REVISION)
    clasificacion = _bloquear_clasificacion(db, previo.carrera_edicion_id)
    vinculo = _bloquear_vinculo(db, vinculo_id, version)
    if vinculo.estado != "en_revision":
        raise Conflicto(NO_ESTA_EN_REVISION)
    resultado = _fila_libre(db, clasificacion, elegida)
    for campo, valor in _contrastado(clasificacion, resultado, admin_id).items():
        setattr(vinculo, campo, valor)
    vinculo.estado = "vigente"
    vinculo.en_revision_desde = None
    vinculo.version += 1
    solicitud = db.get_one(SolicitudVinculo, vinculo.solicitud_id)
    _auditar(db, "administrador", admin_id, "vinculo.confirmado", solicitud, evidencia=True)
    _guardar_vinculo(db)
    return solicitud.id


def retirar(db: Session, vinculo_id: int, version: int, admin_id: int, texto: str | None) -> int:
    """Quita la vinculación, vigente o en revisión, y deja la solicitud rechazada (FR-022).

    La fila queda libre y el corredor puede volver a pedirla. Devuelve la solicitud.
    """
    motivo = _texto_para_solicitante(texto)
    previo = _vinculo_previo(db, vinculo_id)
    solicitud = db.scalar(
        con_bloqueo(select(SolicitudVinculo).where(SolicitudVinculo.id == previo.solicitud_id))
    )
    vinculo = _bloquear_vinculo(db, vinculo_id, version)
    if solicitud is None:
        raise NoEncontrado(VINCULO_NO_EXISTE)
    estaba = vinculo.estado
    db.delete(vinculo)
    _resolver(solicitud, "rechazada", admin_id, motivo)
    solicitud.version += 1
    _auditar(db, "administrador", admin_id, "vinculo.retirado", solicitud, estaba=estaba)
    db.flush()
    return solicitud.id


# ── Corrección de clasificaciones (US6, R4) ──────────────────────────────────────────────────


def invalidar(
    db: Session, clasificacion_id: int, identificador: str, causa: str, ahora: datetime
) -> int:
    """Deja en revisión las vinculaciones hacia filas de esta clasificación (FR-036).

    Se llama dentro de la transacción que la sustituye, la borra o la cambia de prueba, con la
    clasificación bloqueada y **antes** de tocar sus filas. No mira si el área está encendida: una
    corrección hecha con ella apagada también cuenta. Devuelve cuántas.
    """
    suyas = select(Resultado.id).where(Resultado.clasificacion_id == clasificacion_id)
    n = db.execute(
        update(VinculoResultado)
        .where(VinculoResultado.resultado_id.in_(suyas))
        .values(
            estado="en_revision",
            resultado_id=None,
            en_revision_desde=ahora,
            version=VinculoResultado.version + 1,
        )
        .execution_options(synchronize_session=False)
    ).rowcount
    if n:
        auditoria.registrar(
            db,
            "sistema",
            None,
            "vinculos.en_revision",
            "clasificacion",
            # `auditoria.entidad_id` admite 40 caracteres; el identificador, hasta 100.
            clasificacion_id,
            datos={"clasificacion": identificador, "causa": causa, "vinculos": n},
        )
    return n
