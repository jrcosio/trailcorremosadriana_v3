"""Empresas colaboradoras del área y sus ventajas (feature 018).

El estado de una ventaja se decide en un único sitio, `estado_sql`: lo usan los listados del panel,
los recuentos, la vista previa y el directorio del socio, así que el panel nunca dice «Visible» de
algo que el socio no recibe (research R3). No se guarda: cambia solo con el reloj.

Orden de bloqueo: colaborador de la web (`entidades`) → ficha → ventaja (R2). Como en `membresia`,
las operaciones no hacen `commit`: lo hace la ruta.
"""

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from itertools import groupby
from typing import Any

from sqlalchemy import ColumnElement, Select, case, collate, exists, func, literal, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Entidad, FichaColaborador, PlanSocio, Ventaja
from app.services import auditoria, membresia
from app.services.errores import Conflicto, NoEncontrado
from app.services.fechas import inicio_de_dia
from app.services.horario import dia_peninsular
from app.services.membresia import DatoInvalido, con_bloqueo

LIMITE_MAX = 100
DISPONIBLES_MAX = 100
ORDEN_MAX = 9999
COLABORADOR = "colaborador"

ESTADOS_TEXTO = {
    "borrador": "Borrador",
    "programada": "Programada",
    "visible": "Visible",
    "oculta": "No se ve",
    "caducada": "Caducada",
}
ESTADOS_EMPRESA_TEXTO = {
    "habilitada": "Habilitada",
    "deshabilitada": "Sin habilitar",
    "archivada": "Archivada",
}
TIPOS_TEXTO = {
    "porcentaje": "Descuento porcentual",
    "importe": "Descuento fijo",
    "regalo": "Regalo",
    "condicion": "Condición especial",
}

EMPRESA_NO_EXISTE = "La empresa no existe."
COLABORADOR_NO_EXISTE = "El colaborador no existe."
VENTAJA_NO_EXISTE = "La ventaja no existe."
YA_TIENE_FICHA = "Ese colaborador ya está en el área. Búscalo en «Empresas y ventajas»."
HABILITAR_ARCHIVADA = "La empresa está archivada. Recupérala antes de habilitarla."
CREAR_EN_ARCHIVADA = "La empresa está archivada. Recupérala antes de añadirle ventajas."
FECHAS_AL_REVES = "Revisa el campo «último día»: no puede ser anterior al primero."
MODALIDAD_NO_VALIDA = "Revisa el campo «modalidad»."

# Campo de la API → columna. Los de la web viven en `entidades` y llevan su propia versión (R2).
CAMPOS_WEB = {"nombre": "nombre", "logo": "logo", "web": "web", "publicada_web": "publicada"}
CAMPOS_FICHA = {
    "descripcion": "descripcion",
    "direccion": "direccion",
    "correo": "contacto_correo",
    "telefono": "contacto_telefono",
    "orden": "orden",
}
CAMPOS_VENTAJA = (
    "titulo",
    "descripcion",
    "tipo_beneficio",
    "valor",
    "condiciones",
    "codigo",
    "ambito",
    "imagen",
    "orden",
)


@dataclass(frozen=True)
class FilaEmpresa:
    ficha: FichaColaborador
    entidad: Entidad
    total: int
    visibles: int

    @property
    def estado(self) -> str:
        if self.ficha.archivada_en is not None:
            return "archivada"
        return "habilitada" if self.ficha.habilitada else "deshabilitada"


@dataclass(frozen=True)
class FilaVentaja:
    ventaja: Ventaja
    ficha: FichaColaborador
    entidad: Entidad
    plan: PlanSocio | None
    estado: str

    @property
    def desde(self) -> date:
        return dia_peninsular(self.ventaja.inicio)

    @property
    def hasta(self) -> date | None:
        """El último día en que vale: `fin` es la medianoche con la que termina (R4)."""
        fin = self.ventaja.fin
        return dia_peninsular(fin - timedelta(microseconds=1)) if fin else None

    @property
    def motivo(self) -> str | None:
        """Por qué no se ve ahora; nulo si se ve (FR-015)."""
        if self.estado == "borrador":
            return "Aún no está publicada."
        if self.estado == "caducada" and self.hasta:
            return f"Terminó el {self.hasta:%d/%m/%Y}."
        if self.estado == "programada":
            return f"Empieza el {self.desde:%d/%m/%Y}."
        if self.estado == "oculta":
            archivada = self.ficha.archivada_en is not None
            situacion = "está archivada" if archivada else "no está habilitada en el área"
            return f"La empresa {situacion}."
        return None


@dataclass(frozen=True)
class GrupoEmpresa:
    """Una empresa con las ventajas que se enseñan de ella."""

    entidad: Entidad
    ficha: FichaColaborador
    ventajas: list[FilaVentaja]


# ── La regla (R3; FR-015 y FR-016) ───────────────────────────────────────────────────────────


def estado_sql(ahora: datetime) -> ColumnElement[str]:
    """Estado de una ventaja unida a su ficha. El orden de los casos forma parte de la regla."""
    return case(
        (Ventaja.publicada.is_(False), "borrador"),
        (Ventaja.fin <= ahora, "caducada"),
        (Ventaja.inicio > ahora, "programada"),
        (
            or_(FichaColaborador.habilitada.is_(False), FichaColaborador.archivada_en.is_not(None)),
            "oculta",
        ),
        else_="visible",
    )


# FR-022. A igual orden, las empresas van por nombre y las ventajas, por antigüedad.
# La base ordena por códigos («Ñandú» tras «Zeta»): las reglas del español las trae ICU (021, R9).
POR_NOMBRE = collate(Entidad.nombre, "es-x-icu")
ORDEN_EMPRESAS = (FichaColaborador.orden, POR_NOMBRE, FichaColaborador.id)
ORDEN_VENTAJAS = (Ventaja.orden, Ventaja.creado_en, Ventaja.id)


def _de_ventajas(ahora: datetime) -> Select:
    return (
        select(Ventaja, FichaColaborador, Entidad, PlanSocio, estado_sql(ahora))
        .join(FichaColaborador, FichaColaborador.id == Ventaja.ficha_id)
        .join(Entidad, Entidad.id == FichaColaborador.entidad_id)
        .outerjoin(PlanSocio, PlanSocio.id == Ventaja.plan_id)
    )


def _de_empresas(ahora: datetime) -> Select:
    suyas = (
        select(func.count())
        .select_from(Ventaja)
        .where(Ventaja.ficha_id == FichaColaborador.id)
        .correlate(FichaColaborador)
    )
    return select(
        FichaColaborador,
        Entidad,
        suyas.scalar_subquery(),
        suyas.where(estado_sql(ahora) == "visible").scalar_subquery(),
    ).join(Entidad, Entidad.id == FichaColaborador.entidad_id)


def _contiene(columna: ColumnElement[str], q: str) -> ColumnElement[bool]:
    """`%`, `_` y `\\` se buscan como texto, no como comodines."""
    texto = q.strip().lower()[: membresia.BUSQUEDA_MAX]
    escapado = texto.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return func.lower(columna).like(f"%{escapado}%", escape="\\")


# ── Directorio del socio (FR-016, FR-019 y FR-022) ───────────────────────────────────────────


def agrupar(filas: Sequence[FilaVentaja]) -> list[GrupoEmpresa]:
    """Por empresa, en el orden en que llegan."""
    grupos = []
    for _, suyas in groupby(filas, key=lambda f: f.ficha.id):
        lista = list(suyas)
        grupos.append(GrupoEmpresa(lista[0].entidad, lista[0].ficha, lista))
    return grupos


def directorio(db: Session, cuenta_id: int, ahora: datetime) -> list[GrupoEmpresa] | None:
    """Lo que esta persona puede disfrutar en `ahora`; `None` si no es socia vigente (FR-025).

    La modalidad es la de la anualidad vigente, no la elegida para renovar (R5), y se calcula con
    el mismo instante que las fechas.
    """
    if not membresia.socio_vigente(db, cuenta_id, ahora):
        return None
    plan = membresia.estado(db, cuenta_id, ahora).plan
    filas = db.execute(
        _de_ventajas(ahora)
        .where(
            estado_sql(ahora) == "visible",
            or_(Ventaja.plan_id.is_(None), PlanSocio.codigo == (plan.codigo if plan else None)),
        )
        .order_by(*ORDEN_EMPRESAS, *ORDEN_VENTAJAS)
    ).all()
    return agrupar([FilaVentaja(*f) for f in filas])


# ── Empresas ─────────────────────────────────────────────────────────────────────────────────


def listar_empresas(
    db: Session,
    ahora: datetime,
    *,
    q: str | None = None,
    estado: str | None = None,
    limite: int = 25,
    desplazamiento: int = 0,
) -> tuple[list[FilaEmpresa], int]:
    """Página de empresas y total. Sin `estado`, todas menos las archivadas (FR-027)."""
    archivada = FichaColaborador.archivada_en.is_not(None)
    condiciones: list[ColumnElement[bool]] = []
    if estado == "archivada":
        condiciones.append(archivada)
    elif estado != "todas":
        condiciones.append(~archivada)
    if estado in ("habilitada", "deshabilitada"):
        condiciones.append(FichaColaborador.habilitada.is_(estado == "habilitada"))
    if q and q.strip():
        condiciones.append(_contiene(Entidad.nombre, q))
    total = db.scalar(
        select(func.count())
        .select_from(FichaColaborador)
        .join(Entidad, Entidad.id == FichaColaborador.entidad_id)
        .where(*condiciones)
    )
    filas = db.execute(
        _de_empresas(ahora)
        .where(*condiciones)
        .order_by(*ORDEN_EMPRESAS)
        .limit(limite)
        .offset(desplazamiento)
    ).all()
    return [FilaEmpresa(*f) for f in filas], total or 0


def obtener_empresa(db: Session, ficha_id: int, ahora: datetime) -> FilaEmpresa:
    fila = db.execute(_de_empresas(ahora).where(FichaColaborador.id == ficha_id)).one_or_none()
    if fila is None:
        raise NoEncontrado(EMPRESA_NO_EXISTE)
    return FilaEmpresa(*fila)


def disponibles(db: Session) -> tuple[list[Entidad], int]:
    """Colaboradores de la web que aún no están en el área; los patrocinadores no se ofrecen."""
    sin_ficha = (
        Entidad.tipo == COLABORADOR,
        ~exists(select(literal(1)).where(FichaColaborador.entidad_id == Entidad.id)),
    )
    total = db.scalar(select(func.count()).select_from(Entidad).where(*sin_ficha))
    filas = db.scalars(
        select(Entidad).where(*sin_ficha).order_by(POR_NOMBRE, Entidad.id).limit(DISPONIBLES_MAX)
    ).all()
    return list(filas), total or 0


def _siguiente_orden(db: Session, consulta: Select, maximo: int) -> int:
    """Al final. El 0 queda libre para poner una delante de todas."""
    return min((db.scalar(consulta) or 0) + 1, maximo)


def _auditar_empresa(
    db: Session, admin_id: int, accion: str, ficha_id: int, datos: dict[str, Any] | None = None
) -> None:
    accion = f"empresa.{accion}"
    auditoria.registrar(db, "administrador", admin_id, accion, "empresa", ficha_id, datos=datos)


def _abrir_ficha(db: Session, entidad: Entidad, admin_id: int, nueva: bool) -> int:
    orden = _siguiente_orden(db, select(func.max(FichaColaborador.orden)), ORDEN_MAX)
    ficha = FichaColaborador(entidad_id=entidad.id, orden=orden)
    db.add(ficha)
    db.flush()
    _auditar_empresa(db, admin_id, "creada", ficha.id, {"colaborador_nuevo": nueva})
    return ficha.id


def anadir_colaborador(db: Session, entidad_id: int, admin_id: int) -> int:
    """Ficha para un colaborador que ya está en la web; no cambia nada en ella (US1.1).

    Con el colaborador bloqueado, un borrado o una segunda alta a la vez esperan su turno (R8).
    """
    entidad = db.scalar(
        con_bloqueo(select(Entidad).where(Entidad.id == entidad_id, Entidad.tipo == COLABORADOR))
    )
    if entidad is None:
        raise NoEncontrado(COLABORADOR_NO_EXISTE)
    if db.scalar(select(FichaColaborador.id).where(FichaColaborador.entidad_id == entidad.id)):
        raise Conflicto(YA_TIENE_FICHA)
    return _abrir_ficha(db, entidad, admin_id, nueva=False)


def _slug(nombre: str) -> str:
    sin_tildes = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", sin_tildes).strip("-")[:80].strip("-") or "empresa"


def crear_colaborador(db: Session, nombre: str, logo: str, web: str, admin_id: int) -> int:
    """Colaborador nuevo, sin publicar en la web, con su ficha (FR-002; R10)."""
    base = _slug(nombre)
    orden = _siguiente_orden(
        db, select(func.max(Entidad.orden)).where(Entidad.tipo == COLABORADOR), 100_000
    )
    usados = set(
        db.scalars(
            select(Entidad.slug).where(
                Entidad.tipo == COLABORADOR, Entidad.slug.startswith(base, autoescape=True)
            )
        )
    )
    numero = 1
    while True:
        slug = base if numero == 1 else f"{base}-{numero}"
        numero += 1
        if slug in usados:
            continue
        entidad = Entidad(tipo=COLABORADOR, slug=slug, nombre=nombre, logo=logo, web=web)
        entidad.orden, entidad.publicada = orden, False
        try:
            with db.begin_nested():
                db.add(entidad)
        except IntegrityError as error:
            if getattr(error.orig, "sqlstate", None) != "23505":
                raise
            # Otra alta con el mismo nombre se ha adelantado: se prueba el siguiente.
            usados.add(slug)
            continue
        return _abrir_ficha(db, entidad, admin_id, nueva=True)


def _aplicar(fila: Any, columnas: dict[str, tuple[str, Any]]) -> list[str]:
    """Asigna lo que cambia de verdad y devuelve los nombres de los campos, nunca su valor."""
    cambiados = []
    for campo, (columna, valor) in columnas.items():
        if getattr(fila, columna) != valor:
            setattr(fila, columna, valor)
            cambiados.append(campo)
    return cambiados


def actualizar_empresa(
    db: Session,
    ficha_id: int,
    cambios: dict[str, Any],
    version: int,
    version_web: int | None,
    admin_id: int,
    ahora: datetime,
) -> None:
    """Guarda los campos recibidos de la ficha y de la web, o ninguno (FR-007).

    `version_web` se comprueba siempre que llega: quien guarda la ficha ha visto también el nombre
    y el logotipo. Archivar deshabilita; recuperar no vuelve a habilitar (R9).
    """
    entidad_id = db.scalar(
        select(FichaColaborador.entidad_id).where(FichaColaborador.id == ficha_id)
    )
    if entidad_id is None:
        raise NoEncontrado(EMPRESA_NO_EXISTE)
    entidad = db.scalars(con_bloqueo(select(Entidad).where(Entidad.id == entidad_id))).one()
    ficha = db.scalars(
        con_bloqueo(select(FichaColaborador).where(FichaColaborador.id == ficha_id))
    ).one()
    if ficha.version != version or version_web not in (None, entidad.version):
        raise Conflicto()
    archivada = ficha.archivada_en is not None
    if cambios.get("habilitada") and (archivada or cambios.get("archivada")):
        raise Conflicto(HABILITAR_ARCHIVADA)

    de_la_web = _aplicar(
        entidad, {c: (col, cambios[c]) for c, col in CAMPOS_WEB.items() if c in cambios}
    )
    if de_la_web:
        entidad.version += 1
    de_la_ficha = _aplicar(
        ficha, {c: (col, cambios[c]) for c, col in CAMPOS_FICHA.items() if c in cambios}
    )
    accion = None
    if cambios.get("archivada", archivada) != archivada:
        accion = "recuperada" if archivada else "archivada"
        ficha.archivada_en, ficha.habilitada = None if archivada else ahora, False
    elif cambios.get("habilitada", ficha.habilitada) != ficha.habilitada:
        ficha.habilitada = not ficha.habilitada
        accion = "habilitada" if ficha.habilitada else "deshabilitada"
    if de_la_ficha or accion:
        ficha.version += 1

    if campos := de_la_web + de_la_ficha:
        _auditar_empresa(db, admin_id, "actualizada", ficha.id, {"campos": campos})
    if accion:
        _auditar_empresa(db, admin_id, accion, ficha.id)
    db.flush()


# ── Ventajas ─────────────────────────────────────────────────────────────────────────────────


def listar_ventajas(
    db: Session,
    ahora: datetime,
    *,
    empresa: int | None = None,
    estado: str | None = None,
    q: str | None = None,
    limite: int = 25,
    desplazamiento: int = 0,
) -> tuple[list[FilaVentaja], int]:
    """Página de ventajas, en el orden del directorio, y total (FR-026, FR-028)."""
    condiciones: list[ColumnElement[bool]] = []
    if empresa is not None:
        condiciones.append(Ventaja.ficha_id == empresa)
    if estado:
        condiciones.append(estado_sql(ahora) == estado)
    if q and q.strip():
        condiciones.append(or_(_contiene(Ventaja.titulo, q), _contiene(Entidad.nombre, q)))
    consulta = _de_ventajas(ahora).where(*condiciones)
    total = db.scalar(consulta.with_only_columns(func.count()))
    filas = db.execute(
        consulta.order_by(*ORDEN_EMPRESAS, *ORDEN_VENTAJAS).limit(limite).offset(desplazamiento)
    ).all()
    return [FilaVentaja(*f) for f in filas], total or 0


def obtener_ventaja(db: Session, ventaja_id: int, ahora: datetime) -> FilaVentaja:
    fila = db.execute(_de_ventajas(ahora).where(Ventaja.id == ventaja_id)).one_or_none()
    if fila is None:
        raise NoEncontrado(VENTAJA_NO_EXISTE)
    return FilaVentaja(*fila)


def _columnas(db: Session, datos: dict[str, Any], actual: Ventaja | None) -> dict[str, tuple]:
    """Campo de la API → (columna, valor), con la modalidad y los días ya convertidos."""
    columnas: dict[str, tuple[str, Any]] = {c: (c, datos[c]) for c in CAMPOS_VENTAJA if c in datos}
    if "modalidad" in datos:
        plan_id = None
        if datos["modalidad"] is not None:
            plan_id = db.scalar(select(PlanSocio.id).where(PlanSocio.codigo == datos["modalidad"]))
            if plan_id is None:
                raise DatoInvalido(MODALIDAD_NO_VALIDA)
        columnas["modalidad"] = ("plan_id", plan_id)
    if "desde" in datos:
        columnas["desde"] = ("inicio", inicio_de_dia(datos["desde"]))
    if "hasta" in datos:
        hasta = datos["hasta"]
        fin = inicio_de_dia(hasta + timedelta(days=1)) if hasta else None
        columnas["hasta"] = ("fin", fin)
    inicio = columnas["desde"][1] if "desde" in columnas else actual and actual.inicio
    fin = columnas["hasta"][1] if "hasta" in columnas else actual and actual.fin
    if inicio and fin and fin <= inicio:
        raise DatoInvalido(FECHAS_AL_REVES)
    return columnas


def crear_ventaja(db: Session, empresa_id: int, datos: dict[str, Any], admin_id: int) -> int:
    """Ventaja en borrador (FR-014). La ficha se bloquea: nadie la archiva entre medias."""
    ficha = db.scalar(
        con_bloqueo(select(FichaColaborador).where(FichaColaborador.id == empresa_id))
    )
    if ficha is None:
        raise NoEncontrado(EMPRESA_NO_EXISTE)
    if ficha.archivada_en is not None:
        raise Conflicto(CREAR_EN_ARCHIVADA)
    ventaja = Ventaja(ficha_id=ficha.id)
    for columna, valor in _columnas(db, datos, None).values():
        setattr(ventaja, columna, valor)
    if "orden" not in datos:
        ventaja.orden = _siguiente_orden(
            db, select(func.max(Ventaja.orden)).where(Ventaja.ficha_id == ficha.id), ORDEN_MAX
        )
    db.add(ventaja)
    db.flush()
    auditoria.registrar(
        db,
        "administrador",
        admin_id,
        "ventaja.creada",
        "ventaja",
        ventaja.id,
        datos={"empresa": ficha.id},
    )
    return ventaja.id


def actualizar_ventaja(
    db: Session, ventaja_id: int, cambios: dict[str, Any], version: int, admin_id: int
) -> None:
    """Guarda los campos recibidos y, si llega, publica o despublica (FR-014, FR-018)."""
    ventaja = db.scalar(con_bloqueo(select(Ventaja).where(Ventaja.id == ventaja_id)))
    if ventaja is None:
        raise NoEncontrado(VENTAJA_NO_EXISTE)
    if ventaja.version != version:
        raise Conflicto()
    acciones = []
    campos = _aplicar(ventaja, _columnas(db, cambios, ventaja))
    if campos:
        acciones.append(("ventaja.actualizada", {"campos": campos}))
    if "publicada" in cambios and cambios["publicada"] != ventaja.publicada:
        ventaja.publicada = cambios["publicada"]
        nombre = "publicada" if ventaja.publicada else "despublicada"
        acciones.append((f"ventaja.{nombre}", {}))
    if acciones:
        ventaja.version += 1
    for accion, datos in acciones:
        auditoria.registrar(
            db,
            "administrador",
            admin_id,
            accion,
            "ventaja",
            ventaja.id,
            datos={"empresa": ventaja.ficha_id, **datos},
        )
    db.flush()


# ── Resumen (FR-029) ─────────────────────────────────────────────────────────────────────────


def resumen(db: Session, ahora: datetime) -> dict[str, int]:
    """Los dos números del resumen; cada uno es el total de su listado (SC-009)."""
    return {
        "empresas_habilitadas": listar_empresas(db, ahora, estado="habilitada", limite=0)[1],
        "visibles": listar_ventajas(db, ahora, estado="visible", limite=0)[1],
    }
