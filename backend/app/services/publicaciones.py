"""Boletín, documentos y resúmenes económicos de la asociación (feature 023, research.md).

Qué ve cada persona lo decide `visible_sql` y nada más: lo usan la sección, los ejercicios que se
ofrecen, el detalle y la descarga del PDF y de la foto (R1). Se calcula en cada petición, así que
retirar una publicación o perder la cuota corta el acceso en la siguiente, sin ningún proceso.

Orden de bloqueo: publicación → envío → archivo. Las operaciones no hacen `commit`: lo hace la ruta
de la API, que después borra los archivos que han dejado de usarse (R5 y R12).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import ColumnElement, and_, delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, defer

from app.models import Administrador, ArchivoPrivado, PartidaEjercicio, Publicacion
from app.services import archivos_privados, auditoria, envios, membresia
from app.services.auditoria import Actor
from app.services.errores import Conflicto, NoEncontrado
from app.services.fechas import MADRID
from app.services.membresia import DatoInvalido, ahora_utc, con_bloqueo, validar_motivo

LIMITE_MAX = 100
# Las que trae la sección de cada bloque; el resto se piden aparte (R10).
POR_PAGINA = 10
ENTIDAD = "publicacion"
RECURSO = "publicacion"
UNICO_RESUMEN = "uq_publicaciones_resumen_publicado"

NO_EXISTE = "La publicación no existe."
YA_PUBLICADA = "Esta publicación ya está publicada. Recarga la página."
NO_PUBLICADA = "Solo se puede retirar una publicación publicada. Recarga la página."
NO_SE_BORRA = "Una publicación publicada no se puede borrar. Retírala antes."
FALTA_PARA_PUBLICAR = "Antes de publicar falta: {falta}."
FALTA_EN_PUBLICADA = "Está publicada y no puede quedarse sin {falta}. Retírala antes."
SIN_CONFIRMAR = "Confirma que la podrán ver todas las cuentas, también quien no es socio."
YA_HAY_RESUMEN = (
    "Ya hay un resumen publicado de {ejercicio}{cual}. Retíralo antes de publicar otro."
)
FOTO_SIN_DESCRIPCION = "Revisa el campo «descripción de la foto»: la necesita quien no puede verla."

EL_EJERCICIO = "el ejercicio"
EL_TEXTO = "el texto"
LA_CATEGORIA = "la categoría"
ALGO_QUE_LEER = "un archivo PDF o un texto"
UN_CONCEPTO = "al menos un concepto"

# Lo que solo tiene sentido en un tipo, con el nombre que lee quien edita (R12).
DE_UN_TIPO = {
    "categoria": ("documento", "categoría"),
    "foto_id": ("boletin", "foto"),
    "foto_alt": ("boletin", "descripción de la foto"),
    "partidas": ("resumen_economico", "conceptos"),
}
# Qué contenido admite cada hueco (R2).
HUECOS = {"adjunto_id": archivos_privados.PDF, "foto_id": archivos_privados.JPEG}

# Concepto e importe en céntimos, en su orden.
Partidas = Sequence[tuple[str, int]]


@dataclass(frozen=True)
class Fila:
    """En un listado: sin el texto, que puede ser largo."""

    publicacion: Publicacion
    tiene_texto: bool
    adjunto: ArchivoPrivado | None


@dataclass(frozen=True)
class Pagina:
    filas: Sequence[Fila]
    total: int


@dataclass(frozen=True)
class Detalle:
    publicacion: Publicacion
    adjunto: ArchivoPrivado | None
    foto: ArchivoPrivado | None
    partidas: Partidas


@dataclass(frozen=True)
class Seccion:
    es_socio: bool
    ejercicios: Sequence[int]
    ejercicio: int
    resumen: Detalle | None
    boletin: Pagina
    documentos: Pagina


@dataclass(frozen=True)
class FichaPanel:
    detalle: Detalle
    falta: Sequence[str]
    # Nulo si ese administrador ya no existe.
    autor: str | None


# ── Quién ve qué (R1) ────────────────────────────────────────────────────────────────────────


def visible_sql(es_socio: bool) -> ColumnElement[bool]:
    """Qué publicaciones existen para esta persona. La única regla (FR-001 a FR-003)."""
    publicada = Publicacion.estado == "publicada"
    return publicada if es_socio else and_(publicada, Publicacion.audiencia == "cuentas")


def _visible_para(db: Session, cuenta_id: int) -> ColumnElement[bool]:
    return visible_sql(membresia.socio_vigente(db, cuenta_id))


def puede_descargar(db: Session, archivo: ArchivoPrivado, cuenta_id: int) -> bool:
    """Se pregunta en cada descarga (FR-030). Los dos enlaces tienen que coincidir (020, R2)."""
    return (
        db.scalar(
            select(Publicacion.id).where(
                Publicacion.id == archivo.recurso_id,
                or_(Publicacion.adjunto_id == archivo.id, Publicacion.foto_id == archivo.id),
                _visible_para(db, cuenta_id),
            )
        )
        is not None
    )


# ── Sección y detalle (US3 a US5 y US7) ──────────────────────────────────────────────────────


def _del_ejercicio(tipo: str, ejercicio: int) -> ColumnElement[bool]:
    """Los documentos sin ejercicio, como unos estatutos, salen con todos (FR-022)."""
    suyo = Publicacion.ejercicio == ejercicio
    return or_(suyo, Publicacion.ejercicio.is_(None)) if tipo == "documento" else suyo


def _pagina(
    db: Session,
    visible: ColumnElement[bool],
    tipo: str,
    ejercicio: int,
    limite: int,
    desplazamiento: int,
) -> Pagina:
    condiciones = (visible, Publicacion.tipo == tipo, _del_ejercicio(tipo, ejercicio))
    filas = db.execute(
        select(Publicacion, func.length(Publicacion.cuerpo) > 0, ArchivoPrivado)
        .outerjoin(ArchivoPrivado, ArchivoPrivado.id == Publicacion.adjunto_id)
        .options(defer(Publicacion.cuerpo))
        .where(*condiciones)
        .order_by(Publicacion.fecha.desc(), Publicacion.id.desc())
        .limit(limite)
        .offset(desplazamiento)
    ).all()
    total = db.scalar(select(func.count()).select_from(Publicacion).where(*condiciones)) or 0
    return Pagina([Fila(*fila) for fila in filas], total)


def _partidas(db: Session, publicacion_id: int) -> list[tuple[str, int]]:
    filas = db.execute(
        select(PartidaEjercicio.concepto, PartidaEjercicio.importe_centimos)
        .where(PartidaEjercicio.publicacion_id == publicacion_id)
        .order_by(PartidaEjercicio.orden)
    ).all()
    return [(concepto, importe) for concepto, importe in filas]


def _archivo(db: Session, archivo_id: int | None) -> ArchivoPrivado | None:
    return None if archivo_id is None else archivos_privados.obtener(db, archivo_id)


def _detalle(db: Session, p: Publicacion) -> Detalle:
    return Detalle(p, _archivo(db, p.adjunto_id), _archivo(db, p.foto_id), _partidas(db, p.id))


def seccion(
    db: Session, cuenta_id: int, ejercicio: int | None = None, ahora: datetime | None = None
) -> Seccion:
    """Un ejercicio. Si el pedido no está entre los que se ofrecen, el de por defecto (R10).

    Todo sale de lo visible: a quien no es socio, ni el recuento ni la lista de ejercicios le dicen
    que hay algo reservado (SC-009).
    """
    es_socio = membresia.socio_vigente(db, cuenta_id)
    visible = visible_sql(es_socio)
    con_contenido = db.scalars(
        select(Publicacion.ejercicio).where(visible, Publicacion.ejercicio.is_not(None)).distinct()
    ).all()
    en_curso = (ahora or ahora_utc()).astimezone(MADRID).year
    ejercicios = sorted({en_curso, *con_contenido}, reverse=True)
    elegido = ejercicio if ejercicio in ejercicios else max(con_contenido, default=en_curso)
    resumen = db.scalar(
        select(Publicacion).where(
            visible, Publicacion.tipo == "resumen_economico", Publicacion.ejercicio == elegido
        )
    )
    return Seccion(
        es_socio=es_socio,
        ejercicios=ejercicios,
        ejercicio=elegido,
        resumen=_detalle(db, resumen) if resumen else None,
        boletin=_pagina(db, visible, "boletin", elegido, POR_PAGINA, 0),
        documentos=_pagina(db, visible, "documento", elegido, POR_PAGINA, 0),
    )


def listar(
    db: Session, cuenta_id: int, tipo: str, ejercicio: int, limite: int, desplazamiento: int
) -> Pagina:
    """Lo que sigue a lo que ya trajo la sección (FR-023)."""
    return _pagina(db, _visible_para(db, cuenta_id), tipo, ejercicio, limite, desplazamiento)


def ficha(db: Session, cuenta_id: int, publicacion_id: int) -> Detalle:
    p = db.scalar(
        select(Publicacion).where(Publicacion.id == publicacion_id, _visible_para(db, cuenta_id))
    )
    if p is None:
        raise NoEncontrado(NO_EXISTE)
    return _detalle(db, p)


# ── Edición (US1, US6 y US8) ─────────────────────────────────────────────────────────────────


def _auditar(
    db: Session,
    admin_id: int,
    accion: str,
    publicacion_id: int,
    motivo: str | None = None,
    **datos: Any,
) -> None:
    auditoria.registrar(
        db,
        "administrador",
        admin_id,
        f"publicacion.{accion}",
        ENTIDAD,
        publicacion_id,
        motivo,
        datos,
    )


def _comprobar_tipo(tipo: str, datos: dict[str, Any]) -> None:
    for campo, (suyo, etiqueta) in DE_UN_TIPO.items():
        if datos.get(campo) and tipo != suyo:
            raise DatoInvalido(f"Revisa el campo «{etiqueta}»: no es de este tipo de publicación.")


def _para_editar(db: Session, publicacion_id: int, version: int) -> Publicacion:
    p = db.scalar(con_bloqueo(select(Publicacion).where(Publicacion.id == publicacion_id)))
    if p is None:
        raise NoEncontrado(NO_EXISTE)
    if p.version != version:
        raise Conflicto()
    return p


def _poner_partidas(db: Session, publicacion_id: int, partidas: Partidas) -> None:
    """Se sustituyen todas: como mucho son treinta y su orden es su posición (R9)."""
    db.execute(delete(PartidaEjercicio).where(PartidaEjercicio.publicacion_id == publicacion_id))
    db.add_all(
        PartidaEjercicio(
            publicacion_id=publicacion_id, concepto=concepto, importe_centimos=importe, orden=orden
        )
        for orden, (concepto, importe) in enumerate(partidas)
    )


def _poner_archivos(db: Session, p: Publicacion, datos: dict[str, Any], admin_id: int) -> list[int]:
    """Une los nuevos y suelta los anteriores, que devuelve para borrarlos tras confirmar (R12)."""
    sobrantes = []
    for hueco, tipo in HUECOS.items():
        if hueco not in datos or datos[hueco] == getattr(p, hueco):
            continue
        anterior, nuevo = getattr(p, hueco), datos[hueco]
        if nuevo is not None:
            actor = Actor("administrador", admin_id)
            archivos_privados.adjuntar(db, nuevo, RECURSO, p.id, actor, tipo)
        setattr(p, hueco, nuevo)
        if anterior is not None:
            archivos_privados.soltar(db, anterior)
            sobrantes.append(anterior)
    return sobrantes


def _comprobar_foto(foto_id: int | None, foto_alt: str) -> None:
    if foto_id is not None and not foto_alt:
        raise DatoInvalido(FOTO_SIN_DESCRIPCION)


def crear(db: Session, datos: dict[str, Any], admin_id: int, ahora: datetime | None = None) -> int:
    """Siempre en borrador, aunque esté completa (FR-010)."""
    _comprobar_tipo(datos["tipo"], datos)
    _comprobar_foto(datos["foto_id"], datos["foto_alt"])
    propios = {c: v for c, v in datos.items() if c not in HUECOS and c != "partidas"}
    if propios["fecha"] is None:
        propios["fecha"] = (ahora or ahora_utc()).astimezone(MADRID).date()
    p = Publicacion(**propios, autor_id=admin_id)
    db.add(p)
    db.flush()
    _poner_archivos(db, p, datos, admin_id)
    _poner_partidas(db, p.id, datos["partidas"])
    _auditar(db, admin_id, "creada", p.id, tipo=p.tipo)
    db.flush()
    return p.id


def lo_que_falta(p: Publicacion, partidas: Partidas) -> list[str]:
    """Todo lo que impide que esté publicada, en el orden del formulario (FR-012)."""
    falta = []
    if p.tipo == "documento" and p.categoria is None:
        falta.append(LA_CATEGORIA)
    if p.tipo != "documento" and p.ejercicio is None:
        falta.append(EL_EJERCICIO)
    if p.tipo == "boletin" and not p.cuerpo:
        falta.append(EL_TEXTO)
    if p.tipo == "documento" and p.adjunto_id is None and not p.cuerpo:
        falta.append(ALGO_QUE_LEER)
    if p.tipo == "resumen_economico" and not partidas:
        falta.append(UN_CONCEPTO)
    return falta


def _enumerar(cosas: Sequence[str], nexo: str) -> str:
    if len(cosas) < 2:
        return "".join(cosas)
    return f"{', '.join(cosas[:-1])} {nexo} {cosas[-1]}"


def _sin_otro_resumen(db: Session, p: Publicacion) -> None:
    """Dice cuál es el otro. Si dos personas coinciden, decide el índice único (R8)."""
    if p.tipo != "resumen_economico":
        return
    otro = db.scalar(
        select(Publicacion.titulo).where(
            Publicacion.id != p.id,
            Publicacion.tipo == p.tipo,
            Publicacion.estado == "publicada",
            Publicacion.ejercicio == p.ejercicio,
        )
    )
    if otro is not None:
        raise Conflicto(YA_HAY_RESUMEN.format(ejercicio=p.ejercicio, cual=f", «{otro}»"))


def _guardar(db: Session, ejercicio: int | None) -> None:
    try:
        db.flush()
    except IntegrityError as error:
        if UNICO_RESUMEN not in str(error.orig):
            raise
        raise Conflicto(YA_HAY_RESUMEN.format(ejercicio=ejercicio, cual="")) from error


def _para_todas(p: Publicacion) -> bool:
    return p.estado == "publicada" and p.audiencia == "cuentas"


def editar(
    db: Session,
    publicacion_id: int,
    version: int,
    datos: dict[str, Any],
    admin_id: int,
    confirma_audiencia: bool = False,
) -> list[int]:
    """Cambia los campos que llegan. Devuelve los archivos que ya no se usan (R12).

    Publicada, vale desde que se confirma: no puede quedar incompleta ni pasar a verla cualquier
    cuenta sin decirlo (FR-015, FR-016).
    """
    p = _para_editar(db, publicacion_id, version)
    _comprobar_tipo(p.tipo, datos)
    anteriores = _partidas(db, p.id)
    partidas = datos.get("partidas", anteriores)
    cambios = {c for c, v in datos.items() if c != "partidas" and getattr(p, c) != v}
    if partidas != anteriores:
        cambios.add("partidas")
    if not cambios:
        return []
    ya_para_todas = _para_todas(p)
    # Nada se escribe hasta haberlo comprobado todo: si no, lo rechazaría antes la base.
    with db.no_autoflush:
        for campo in cambios - {"partidas", *HUECOS}:
            setattr(p, campo, datos[campo])
        sobrantes = _poner_archivos(db, p, datos, admin_id)
        _comprobar_foto(p.foto_id, p.foto_alt)
        if p.estado == "publicada":
            falta = lo_que_falta(p, partidas)
            if falta:
                raise DatoInvalido(FALTA_EN_PUBLICADA.format(falta=_enumerar(falta, "ni")))
            if _para_todas(p) and not ya_para_todas and not confirma_audiencia:
                raise DatoInvalido(SIN_CONFIRMAR)
            _sin_otro_resumen(db, p)
    p.version += 1
    _guardar(db, p.ejercicio)
    if "partidas" in cambios:
        _poner_partidas(db, p.id, partidas)
    visibilidad = {"audiencia": p.audiencia} if "audiencia" in cambios else {}
    _auditar(db, admin_id, "editada", p.id, campos=sorted(cambios), **visibilidad)
    db.flush()
    return sobrantes


# ── Publicar, retirar y borrar (US2) ─────────────────────────────────────────────────────────


def publicar(
    db: Session,
    publicacion_id: int,
    version: int,
    admin_id: int,
    confirma_audiencia: bool = False,
    ahora: datetime | None = None,
) -> None:
    """La primera vez o tras retirarla. Desde el `commit` la ve su audiencia (FR-012, FR-018)."""
    p = _para_editar(db, publicacion_id, version)
    if p.estado == "publicada":
        raise Conflicto(YA_PUBLICADA)
    falta = lo_que_falta(p, _partidas(db, p.id))
    if falta:
        raise Conflicto(FALTA_PARA_PUBLICAR.format(falta=_enumerar(falta, "y")))
    if p.audiencia == "cuentas" and not confirma_audiencia:
        raise DatoInvalido(SIN_CONFIRMAR)
    _sin_otro_resumen(db, p)
    p.estado = "publicada"
    p.publicada_en = ahora or ahora_utc()
    p.retirada_en = p.motivo_retirada = None
    p.version += 1
    _guardar(db, p.ejercicio)
    _auditar(db, admin_id, "publicada", p.id, audiencia=p.audiencia)
    db.flush()


def retirar(
    db: Session,
    publicacion_id: int,
    version: int,
    motivo: str,
    admin_id: int,
    ahora: datetime | None = None,
) -> None:
    """Deja de existir para todos, con sus archivos, desde la siguiente petición (FR-017)."""
    motivo_n = validar_motivo(motivo)
    p = _para_editar(db, publicacion_id, version)
    if p.estado != "publicada":
        raise Conflicto(NO_PUBLICADA)
    p.estado = "retirada"
    p.retirada_en = ahora or ahora_utc()
    p.motivo_retirada = motivo_n
    p.version += 1
    _auditar(db, admin_id, "retirada", p.id, motivo_n)
    db.flush()


def borrar(db: Session, publicacion_id: int, version: int, admin_id: int) -> list[int]:
    """Un borrador o una retirada. Devuelve sus archivos, ya sueltos (FR-019, R5)."""
    p = _para_editar(db, publicacion_id, version)
    if p.estado == "publicada":
        raise Conflicto(NO_SE_BORRA)
    # Feature 024: los envíos que la enlazaban vuelven a borrador, para que nadie los mande sin ella
    # sin saberlo. Los que ya están saliendo siguen, sin su título ni su enlace.
    envios.sin_publicacion(db, p.id, admin_id)
    archivos = [i for i in (p.adjunto_id, p.foto_id) if i is not None]
    for archivo_id in archivos:
        archivos_privados.soltar(db, archivo_id)
    # El título, porque después ya no hay dónde mirar cuál era.
    _auditar(db, admin_id, "borrada", p.id, tipo=p.tipo, titulo=p.titulo)
    db.execute(delete(Publicacion).where(Publicacion.id == p.id))
    return archivos


# ── Panel (FR-032 y FR-033) ──────────────────────────────────────────────────────────────────


def listar_panel(
    db: Session,
    *,
    q: str | None = None,
    tipo: str | None = None,
    estado: str | None = None,
    ejercicio: int | None = None,
    limite: int = 25,
    desplazamiento: int = 0,
) -> tuple[list[Publicacion], int, list[int]]:
    """Las que cumplen todos los filtros, cuántas son y los ejercicios que hay para filtrar."""
    condiciones: list[ColumnElement[bool]] = []
    if tipo is not None:
        condiciones.append(Publicacion.tipo == tipo)
    if estado is not None:
        condiciones.append(Publicacion.estado == estado)
    if ejercicio is not None:
        condiciones.append(Publicacion.ejercicio == ejercicio)
    texto = (q or "").strip().lower()
    if texto:
        condiciones.append(func.lower(Publicacion.titulo).contains(texto, autoescape=True))
    filas = db.scalars(
        select(Publicacion)
        .options(defer(Publicacion.cuerpo))
        .where(*condiciones)
        .order_by(Publicacion.fecha.desc(), Publicacion.id.desc())
        .limit(limite)
        .offset(desplazamiento)
    ).all()
    total = db.scalar(select(func.count()).select_from(Publicacion).where(*condiciones)) or 0
    ejercicios = db.scalars(
        select(Publicacion.ejercicio)
        .where(Publicacion.ejercicio.is_not(None))
        .distinct()
        .order_by(Publicacion.ejercicio.desc())
    ).all()
    return list(filas), total, list(ejercicios)


def detalle(db: Session, publicacion_id: int) -> Detalle:
    """En cualquier estado y audiencia: la administración y su vista previa (FR-013)."""
    p = db.get(Publicacion, publicacion_id)
    if p is None:
        raise NoEncontrado(NO_EXISTE)
    return _detalle(db, p)


def ficha_panel(db: Session, publicacion_id: int) -> FichaPanel:
    d = detalle(db, publicacion_id)
    autor = db.scalar(
        select(Administrador.usuario).where(Administrador.id == d.publicacion.autor_id)
    )
    return FichaPanel(d, lo_que_falta(d.publicacion, d.partidas), autor)
