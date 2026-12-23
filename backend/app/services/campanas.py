"""Campañas y artículos exclusivos: edición, catálogo, unidades y cierre (feature 022, research.md).

Qué se puede pedir lo decide `ofrecido_sql` y nada más: lo usan el catálogo, la ficha y la petición,
con la hora de ese momento y sin ningún proceso programado (R16).

Orden de bloqueo: cuenta → pago → campaña → pedido (R7). Editar una campaña o sus artículos y
cerrarla la bloquean entera; pedir y confirmar, con `FOR SHARE`. Las operaciones no hacen `commit`,
salvo `cerrar`, que habla con Stripe entre transacciones (R8).
"""

import csv
import io
import logging
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlalchemy import ColumnElement, and_, delete, func, select, update
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import Administrador, Articulo, Campana, Pago, Pedido
from app.models.articulos import ESTADOS_LOGISTICOS, ESTADOS_VIVOS
from app.pagos.pasarela import ErrorPasarela, Pasarela
from app.services import auditoria, membresia, pagos
from app.services.errores import Conflicto, NoEncontrado
from app.services.membresia import DatoInvalido, ahora_utc, con_bloqueo

registro = logging.getLogger(__name__)

LIMITE_MAX = 100
ARTICULOS_MAX = 50
ORDEN_MAX = 9999
# Vueltas del cierre: en cada una se resuelven los pagos que han aparecido entre medias (R8).
VUELTAS = 3

NO_EXISTE = "La campaña no existe."
ARTICULO_NO_EXISTE = "El artículo no existe."
YA_NO_SE_OFRECE = "Este artículo no existe o ya no se puede pedir."
CERRADA = "La campaña está cerrada: solo se puede cambiar la recogida."
ARTICULOS_CERRADOS = "La campaña está cerrada: sus artículos ya no se pueden cambiar."
YA_ABIERTA = "La campaña ya se ha abierto. Recarga la página."
SOLO_BORRADOR = "Solo se puede borrar una campaña en borrador."
NO_ABIERTA = "Solo se puede cerrar una campaña abierta. Recarga la página."
FALTA_PARA_ABRIR = "Antes de abrir la campaña falta: {falta}."
FALTA_EN_ABIERTA = "Una campaña que ya se ha abierto no puede quedarse sin {falta}."
FIN_ANTERIOR = "Revisa el campo «fin del plazo»: tiene que ser posterior al inicio."
DEMASIADOS = f"Una campaña admite {ARTICULOS_MAX} artículos como máximo."
CON_PEDIDOS = "Este artículo tiene pedidos y no se puede borrar. Puedes dejar de ofrecerlo."
ULTIMO_OFRECIDO = (
    "Una campaña abierta necesita al menos un artículo que se ofrezca. Añade otro antes o "
    "cierra la campaña."
)
EN_REVISION = (
    "Hay cobros en revisión en esta campaña. Admite el pedido o devuelve el dinero antes de "
    "cerrarla."
)
SIGUEN_ABIERTOS = (
    "Stripe todavía está procesando algún pago de esta campaña. Espera unos minutos y vuelve a "
    "intentarlo."
)
CIERRE_SIN_COMPROBAR = (
    "No se han podido comprobar en Stripe los pagos sin terminar. La campaña sigue abierta: "
    "inténtalo de nuevo."
)
SIN_CORTE = "El fichero se puede descargar cuando la campaña esté cerrada."

SITUACIONES_TEXTO = {
    "borrador": "Borrador",
    "programada": "Programada",
    "abierta": "Abierta",
    "terminada": "Plazo terminado",
    "cerrada": "Cerrada",
}
# Lo que tiene que estar para abrirla, en el orden del formulario (FR-003).
OBLIGATORIOS = {
    "descripcion": "la descripción",
    "inicio": "el inicio del plazo",
    "fin": "el fin del plazo",
    "recogida": "el lugar y modo de recogida",
    "recogida_fechas": "las fechas de recogida",
    "condiciones": "las condiciones",
}
UN_ARTICULO = "al menos un artículo que se ofrezca"
FIN_PASADO = "un fin del plazo que no haya pasado"
EDITABLES_CERRADA = frozenset({"recogida", "recogida_fechas"})
CAMPOS_ARTICULO = (
    "nombre",
    "foto",
    "descripcion",
    "modalidad",
    "precio_centimos",
    "variantes",
    "orden",
    "se_ofrece",
)
COLUMNAS_CSV = ("Artículo", "Variante", "Unidades del corte", "Ajustes posteriores", "Total")


class CierreSinComprobar(Exception):
    """Stripe no responde: 503 y la campaña sigue abierta (FR-025)."""


@dataclass(frozen=True)
class Fila:
    campana: Campana
    articulos: int
    unidades: int


@dataclass(frozen=True)
class Unidades:
    """Lo pedido de un artículo y una variante (R9)."""

    articulo_id: int
    articulo: str
    variante: str | None
    unidades: int
    # Nulos hasta que se cierra.
    corte: int | None
    ajustes: int | None
    por_estado: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class Ficha:
    campana: Campana
    articulos: Sequence[tuple[Articulo, int]]
    unidades: Sequence[Unidades]
    pendientes_pago: int
    en_revision: int
    falta: Sequence[str]
    cerrada_por: str | None


@dataclass(frozen=True)
class Oferta:
    """Un artículo que se puede pedir ahora y el pedido vivo de quien mira, si lo hay."""

    articulo: Articulo
    campana: Campana
    pedido: Pedido | None
    en_revision: bool
    # Stripe no llegó a abrir su página de pago: se puede volver a pedir (R1).
    por_abrir: bool


# ── Situación y catálogo (R16) ───────────────────────────────────────────────────────────────


def situacion_de(c: Campana, ahora: datetime) -> str:
    if c.estado != "abierta":
        return c.estado
    if c.inicio is not None and ahora < c.inicio:
        return "programada"
    return "terminada" if c.fin is not None and ahora >= c.fin else "abierta"


def en_plazo(c: Campana, ahora: datetime) -> bool:
    return situacion_de(c, ahora) == "abierta"


def ofrecido_sql(ahora: datetime) -> ColumnElement[bool]:
    """Lo que un socio puede pedir ahora. La única regla (FR-008, FR-010, FR-024)."""
    return and_(
        Campana.estado == "abierta",
        Campana.inicio <= ahora,
        Campana.fin > ahora,
        Articulo.se_ofrece,
    )


def _ofertas(db: Session, cuenta_id: int, *condiciones: ColumnElement[bool]) -> list[Oferta]:
    from app.services.pedidos import en_revision_sql  # `pedidos` importa este módulo

    por_abrir = and_(Pago.estado.in_(pagos.ESTADOS_ABIERTOS), Pago.stripe_checkout_id.is_(None))
    filas = db.execute(
        select(Articulo, Campana, Pedido, en_revision_sql(), func.coalesce(por_abrir, False))
        .join(Campana, Campana.id == Articulo.campana_id)
        .outerjoin(
            Pedido,
            and_(
                Pedido.articulo_id == Articulo.id,
                Pedido.cuenta_id == cuenta_id,
                Pedido.estado_economico.in_(ESTADOS_VIVOS),
            ),
        )
        .outerjoin(Pago, Pago.id == Pedido.pago_id)
        .where(*condiciones)
        .order_by(Campana.fin, Campana.id, Articulo.orden, Articulo.id)
        # Pedir la llama con la campaña ya bloqueada: hay que releer lo que otro haya cambiado.
        .execution_options(populate_existing=True)
    ).all()
    return [Oferta(*fila) for fila in filas]


def catalogo(db: Session, cuenta_id: int, ahora: datetime | None = None) -> list[Oferta]:
    """Lo que se ofrece ahora, por el fin del plazo; como mucho hay un pedido vivo por artículo."""
    return _ofertas(db, cuenta_id, ofrecido_sql(ahora or ahora_utc()))


def oferta(db: Session, cuenta_id: int, articulo_id: int, ahora: datetime | None = None) -> Oferta:
    encontradas = _ofertas(
        db, cuenta_id, Articulo.id == articulo_id, ofrecido_sql(ahora or ahora_utc())
    )
    if not encontradas:
        raise NoEncontrado(YA_NO_SE_OFRECE)
    return encontradas[0]


# ── Edición (US1) ────────────────────────────────────────────────────────────────────────────


def _auditar(
    db: Session, admin_id: int | None, entidad: str, accion: str, id_: int, **datos: Any
) -> None:
    auditoria.registrar(
        db, "administrador", admin_id, f"{entidad}.{accion}", entidad, id_, datos=datos
    )


def bloquear(db: Session, campana_id: int, *, compartida: bool = False) -> Campana:
    """La campaña, releída; `compartida` deja pedir a la vez pero no editarla ni cerrarla (R7)."""
    consulta = select(Campana).where(Campana.id == campana_id)
    if compartida:
        consulta = consulta.with_for_update(read=True).execution_options(populate_existing=True)
    else:
        consulta = con_bloqueo(consulta)
    campana = db.scalar(consulta)
    if campana is None:
        raise NoEncontrado(NO_EXISTE)
    return campana


def _para_editar(db: Session, campana_id: int, version: int) -> Campana:
    campana = bloquear(db, campana_id)
    if campana.version != version:
        raise Conflicto()
    return campana


def _comprobar_plazo(inicio: datetime | None, fin: datetime | None) -> None:
    if inicio is not None and fin is not None and fin <= inicio:
        raise DatoInvalido(FIN_ANTERIOR)


def crear(db: Session, datos: dict[str, Any], admin_id: int) -> int:
    """Siempre en borrador, aunque esté completa (FR-002)."""
    _comprobar_plazo(datos.get("inicio"), datos.get("fin"))
    campana = Campana(**datos)
    db.add(campana)
    db.flush()
    _auditar(db, admin_id, "campana", "creada", campana.id)
    return campana.id


def editar(
    db: Session, campana_id: int, version: int, datos: dict[str, Any], admin_id: int
) -> None:
    campana = _para_editar(db, campana_id, version)
    cambios = {c: v for c, v in datos.items() if getattr(campana, c) != v}
    if not cambios:
        return
    if campana.estado == "cerrada" and not cambios.keys() <= EDITABLES_CERRADA:
        raise Conflicto(CERRADA)
    _comprobar_plazo(cambios.get("inicio", campana.inicio), cambios.get("fin", campana.fin))
    if campana.estado != "borrador":
        vacios = [OBLIGATORIOS[c] for c in OBLIGATORIOS if c in cambios and not cambios[c]]
        if vacios:
            raise DatoInvalido(FALTA_EN_ABIERTA.format(falta=_enumerar(vacios, "ni")))
    for campo, valor in cambios.items():
        setattr(campana, campo, valor)
    if "condiciones" in cambios:
        campana.condiciones_version += 1
    campana.version += 1
    _auditar(db, admin_id, "campana", "editada", campana.id, campos=sorted(cambios))
    db.flush()


def _enumerar(cosas: Sequence[str], nexo: str = "y") -> str:
    if len(cosas) < 2:
        return "".join(cosas)
    return f"{', '.join(cosas[:-1])} {nexo} {cosas[-1]}"


def _se_ofrecen(db: Session, campana_id: int, menos: int | None = None) -> bool:
    consulta = select(Articulo.id).where(Articulo.campana_id == campana_id, Articulo.se_ofrece)
    if menos is not None:
        consulta = consulta.where(Articulo.id != menos)
    return db.scalar(consulta.limit(1)) is not None


def lo_que_falta(db: Session, c: Campana, ahora: datetime) -> list[str]:
    """Todo lo que impide abrirla, de una vez (FR-003)."""
    falta = [texto for campo, texto in OBLIGATORIOS.items() if not getattr(c, campo)]
    if c.fin is not None and c.fin <= ahora:
        falta.append(FIN_PASADO)
    if not _se_ofrecen(db, c.id):
        falta.append(UN_ARTICULO)
    return falta


def abrir(
    db: Session, campana_id: int, version: int, admin_id: int, ahora: datetime | None = None
) -> None:
    campana = _para_editar(db, campana_id, version)
    if campana.estado != "borrador":
        raise Conflicto(YA_ABIERTA)
    falta = lo_que_falta(db, campana, ahora or ahora_utc())
    if falta:
        raise Conflicto(FALTA_PARA_ABRIR.format(falta=_enumerar(falta)))
    campana.estado = "abierta"
    campana.version += 1
    _auditar(db, admin_id, "campana", "abierta", campana.id)
    db.flush()


def borrar(db: Session, campana_id: int, version: int, admin_id: int) -> None:
    """Solo un borrador, que nunca ha tenido pedidos. Sus artículos se van con ella."""
    campana = _para_editar(db, campana_id, version)
    if campana.estado != "borrador":
        raise Conflicto(SOLO_BORRADOR)
    db.execute(delete(Campana).where(Campana.id == campana.id))
    _auditar(db, admin_id, "campana", "borrada", campana.id)


def crear_articulo(db: Session, campana_id: int, datos: dict[str, Any], admin_id: int) -> int:
    campana = bloquear(db, campana_id)
    if campana.estado == "cerrada":
        raise Conflicto(ARTICULOS_CERRADOS)
    cuantos, ultimo = db.execute(
        select(func.count(), func.max(Articulo.orden)).where(Articulo.campana_id == campana_id)
    ).one()
    if cuantos >= ARTICULOS_MAX:
        raise Conflicto(DEMASIADOS)
    if datos.get("orden") is None:
        siguiente = 0 if ultimo is None else min(ultimo + 1, ORDEN_MAX)
        datos = {**datos, "orden": siguiente}
    articulo = Articulo(campana_id=campana_id, **datos)
    db.add(articulo)
    db.flush()
    _auditar(db, admin_id, "articulo", "creado", articulo.id, campana_id=campana_id)
    return articulo.id


def _articulo_para_editar(db: Session, articulo_id: int, version: int) -> tuple[Campana, Articulo]:
    """Antes la campaña: así no puede quedarse sin artículos por dos cambios a la vez (R7)."""
    campana_id = db.scalar(select(Articulo.campana_id).where(Articulo.id == articulo_id))
    if campana_id is None:
        raise NoEncontrado(ARTICULO_NO_EXISTE)
    campana = bloquear(db, campana_id)
    articulo = db.scalar(con_bloqueo(select(Articulo).where(Articulo.id == articulo_id)))
    if articulo is None:
        raise NoEncontrado(ARTICULO_NO_EXISTE)
    if articulo.version != version:
        raise Conflicto()
    if campana.estado == "cerrada":
        raise Conflicto(ARTICULOS_CERRADOS)
    return campana, articulo


def editar_articulo(
    db: Session, articulo_id: int, version: int, datos: dict[str, Any], admin_id: int
) -> None:
    """Los pedidos ya hechos no cambian: llevan su copia (FR-006)."""
    campana, articulo = _articulo_para_editar(db, articulo_id, version)
    cambios = {c: datos[c] for c in CAMPOS_ARTICULO if datos[c] != getattr(articulo, c)}
    if not cambios:
        return
    deja_de_ofrecerse = cambios.get("se_ofrece") is False
    if (
        deja_de_ofrecerse
        and campana.estado == "abierta"
        and not _se_ofrecen(db, campana.id, menos=articulo.id)
    ):
        raise Conflicto(ULTIMO_OFRECIDO)
    for campo, valor in cambios.items():
        setattr(articulo, campo, valor)
    articulo.version += 1
    _auditar(
        db,
        admin_id,
        "articulo",
        "editado",
        articulo.id,
        campana_id=campana.id,
        campos=sorted(cambios),
    )
    db.flush()


def borrar_articulo(db: Session, articulo_id: int, version: int, admin_id: int) -> None:
    campana, articulo = _articulo_para_editar(db, articulo_id, version)
    if db.scalar(select(Pedido.id).where(Pedido.articulo_id == articulo.id).limit(1)):
        raise Conflicto(CON_PEDIDOS)
    if (
        articulo.se_ofrece
        and campana.estado == "abierta"
        and not _se_ofrecen(db, campana.id, menos=articulo.id)
    ):
        raise Conflicto(ULTIMO_OFRECIDO)
    db.execute(delete(Articulo).where(Articulo.id == articulo.id))
    _auditar(db, admin_id, "articulo", "borrado", articulo.id, campana_id=campana.id)


# ── Panel: listado, ficha y unidades (FR-028) ────────────────────────────────────────────────


def listar(
    db: Session, estado: str | None = None, limite: int = 25, desplazamiento: int = 0
) -> tuple[list[Fila], int]:
    condiciones = [Campana.estado == estado] if estado else []
    total = db.scalar(select(func.count()).select_from(Campana).where(*condiciones)) or 0
    articulos = (
        select(func.count())
        .select_from(Articulo)
        .where(Articulo.campana_id == Campana.id)
        .scalar_subquery()
    )
    unidades = (
        select(func.count())
        .select_from(Pedido)
        .join(Articulo, Articulo.id == Pedido.articulo_id)
        .where(Articulo.campana_id == Campana.id, Pedido.estado_economico == "confirmado")
        .scalar_subquery()
    )
    filas = db.execute(
        select(Campana, articulos, unidades)
        .where(*condiciones)
        .order_by(Campana.creado_en.desc(), Campana.id.desc())
        .limit(limite)
        .offset(desplazamiento)
    ).all()
    return [Fila(c, a, u) for c, a, u in filas], total


def _articulos(db: Session, campana_id: int) -> list[Articulo]:
    return list(
        db.scalars(
            select(Articulo)
            .where(Articulo.campana_id == campana_id)
            .order_by(Articulo.orden, Articulo.id)
        )
    )


def articulo(db: Session, articulo_id: int) -> tuple[Articulo, int]:
    """Uno, con cuántos pedidos ha tenido: con alguno ya no se puede borrar (FR-006)."""
    fila = db.get(Articulo, articulo_id)
    if fila is None:
        raise NoEncontrado(ARTICULO_NO_EXISTE)
    pedidos = select(func.count()).select_from(Pedido).where(Pedido.articulo_id == articulo_id)
    return fila, db.scalar(pedidos) or 0


def unidades(db: Session, campana: Campana, articulos: Sequence[Articulo]) -> list[Unidades]:
    """Por artículo y variante, en su orden; una variante que ya no se ofrece va al final (R10).

    Solo lo que se ha confirmado o entró en el corte. Una única consulta agrupada (R22).
    """
    confirmado = Pedido.estado_economico == "confirmado"
    filas = db.execute(
        select(
            Pedido.articulo_id,
            Pedido.variante,
            func.count().filter(confirmado).label("unidades"),
            func.count().filter(Pedido.en_corte).label("corte"),
            *(
                func.count().filter(Pedido.estado_logistico == e).label(e)
                for e in ESTADOS_LOGISTICOS
            ),
        )
        .where(Pedido.articulo_id.in_([a.id for a in articulos]))
        .group_by(Pedido.articulo_id, Pedido.variante)
    ).all()
    por_articulo = {a.id: (n, a) for n, a in enumerate(articulos)}

    def posicion(fila: Any) -> tuple:
        n, a = por_articulo[fila.articulo_id]
        if fila.variante in a.variantes:
            return n, 0, a.variantes.index(fila.variante), ""
        return n, 1, 0, fila.variante or ""

    cerrada = campana.estado == "cerrada"
    return [
        Unidades(
            articulo_id=f.articulo_id,
            articulo=por_articulo[f.articulo_id][1].nombre,
            variante=f.variante,
            unidades=f.unidades,
            corte=f.corte if cerrada else None,
            # Todo lo confirmado que no estaba en el corte, menos lo del corte que ya no lo está.
            ajustes=f.unidades - f.corte if cerrada else None,
            por_estado={e: getattr(f, e) for e in ESTADOS_LOGISTICOS},
        )
        for f in sorted(filas, key=posicion)
        if f.unidades or f.corte
    ]


def _pendientes(campana_id: int):
    return (
        select(Pago.id, Pago.stripe_checkout_id)
        .join(Pedido, Pedido.pago_id == Pago.id)
        .join(Articulo, Articulo.id == Pedido.articulo_id)
        .where(
            Articulo.campana_id == campana_id,
            Pedido.estado_economico == "pendiente_pago",
            Pago.estado.in_(pagos.ESTADOS_ABIERTOS),
        )
        .order_by(Pago.id)
    )


def _en_revision(db: Session, campana_id: int) -> int:
    from app.services.pedidos import en_revision_sql

    return (
        db.scalar(
            select(func.count())
            .select_from(Pedido)
            .join(Articulo, Articulo.id == Pedido.articulo_id)
            .join(Pago, Pago.id == Pedido.pago_id)
            .where(Articulo.campana_id == campana_id, en_revision_sql())
        )
        or 0
    )


def ficha(db: Session, campana_id: int, ahora: datetime | None = None) -> Ficha:
    campana = db.get(Campana, campana_id)
    if campana is None:
        raise NoEncontrado(NO_EXISTE)
    articulos = _articulos(db, campana_id)
    recuento = db.execute(
        select(Pedido.articulo_id, func.count())
        .where(Pedido.articulo_id.in_([a.id for a in articulos]))
        .group_by(Pedido.articulo_id)
    )
    con_pedidos = {articulo_id: cuantos for articulo_id, cuantos in recuento}
    borrador = campana.estado == "borrador"
    return Ficha(
        campana=campana,
        articulos=[(a, con_pedidos.get(a.id, 0)) for a in articulos],
        unidades=unidades(db, campana, articulos),
        pendientes_pago=len(db.execute(_pendientes(campana_id)).all()),
        en_revision=_en_revision(db, campana_id),
        falta=lo_que_falta(db, campana, ahora or ahora_utc()) if borrador else [],
        cerrada_por=db.scalar(
            select(Administrador.usuario).where(Administrador.id == campana.cerrada_por)
        ),
    )


# ── Cierre y encargo (US6, R8 a R10) ─────────────────────────────────────────────────────────


def cerrar(
    db: Session,
    campana_id: int,
    version: int,
    admin_id: int,
    pasarela: Pasarela | None,
    s: Settings,
) -> None:
    """Resuelve los pagos a medias, fija el corte y cierra. Hace `commit`.

    En cada vuelta mira, con la campaña bloqueada, si queda alguien pagando. Si no, cierra en esa
    misma transacción: nadie puede confirmar ni pedir entre medias (R7). Si sí, la suelta, los
    termina en Stripe y vuelve a mirar. `CierreSinComprobar` si Stripe falla: lo ya aplicado es
    correcto y la campaña sigue abierta.
    """
    terminados = 0
    for _ in range(VUELTAS):
        campana = _para_editar(db, campana_id, version)
        if campana.estado != "abierta":
            raise Conflicto(NO_ABIERTA)
        # Antes los pendientes: si uno se cobra con un fallo justo ahora, o sale aquí o ya está
        # en revisión.
        pendientes = db.execute(_pendientes(campana_id)).all()
        if _en_revision(db, campana_id):
            raise Conflicto(EN_REVISION)
        if not pendientes:
            _fijar_corte(db, campana, admin_id, terminados)
            db.commit()
            return
        db.rollback()
        for pago_id, sesion_id in pendientes:
            _terminar_pago(db, pago_id, sesion_id, admin_id, pasarela, s)
        terminados += len(pendientes)
    raise Conflicto(SIGUEN_ABIERTOS)


def _terminar_pago(
    db: Session,
    pago_id: int,
    sesion_id: str | None,
    admin_id: int,
    pasarela: Pasarela | None,
    s: Settings,
) -> None:
    """Cobrado, se aplica; abierto, se cierra su página; sin abrir, se anula aquí."""
    actor = ("administrador", admin_id)
    if sesion_id is None:
        pagos.anular_sin_abrir(db, pago_id, actor, "cierre")
        return
    if pasarela is None:
        raise CierreSinComprobar
    try:
        pagos.cerrar_en_stripe(db, pago_id, sesion_id, pasarela, s, ahora_utc(), actor, "cierre")
    except ErrorPasarela as exc:
        db.rollback()
        registro.warning(
            "Stripe no cerró el pago %s al cerrar una campaña: %s",
            pago_id,
            pagos.resumir_error(exc),
        )
        raise CierreSinComprobar from None


def _fijar_corte(db: Session, campana: Campana, admin_id: int, terminados: int) -> None:
    de_la_campana = select(Articulo.id).where(Articulo.campana_id == campana.id)
    db.execute(
        update(Pedido)
        .where(Pedido.articulo_id.in_(de_la_campana))
        .values(en_corte=Pedido.estado_economico == "confirmado")
        .execution_options(synchronize_session=False)
    )
    cuantas = db.scalar(
        select(func.count())
        .select_from(Pedido)
        .where(Pedido.articulo_id.in_(de_la_campana), Pedido.en_corte)
    )
    campana.estado = "cerrada"
    campana.cerrada_en = ahora_utc()
    campana.cerrada_por = admin_id
    campana.version += 1
    _auditar(
        db,
        admin_id,
        "campana",
        "cerrada",
        campana.id,
        unidades=cuantas,
        pagos_terminados=terminados,
    )
    db.flush()


def exportar(db: Session, campana_id: int, admin_id: int) -> str:
    """Las unidades que hay que encargar, sin un solo dato personal (FR-027, SC-005).

    UTF-8 con BOM, `;` y CRLF, como los demás ficheros del panel. No hace `commit`.
    """
    campana = db.get(Campana, campana_id)
    if campana is None:
        raise NoEncontrado(NO_EXISTE)
    if campana.estado != "cerrada":
        raise Conflicto(SIN_CORTE)
    filas = unidades(db, campana, _articulos(db, campana_id))
    salida = io.StringIO()
    escritor = csv.writer(salida, delimiter=";", lineterminator="\r\n")
    escritor.writerow(COLUMNAS_CSV)
    for f in filas:
        # Los números van como números: un ajuste de «-1» no es una fórmula.
        textos = [membresia.celda_segura(f.articulo), membresia.celda_segura(f.variante or "")]
        escritor.writerow([*textos, f.corte, f.ajustes, f.unidades])
    _auditar(db, admin_id, "campana", "exportada", campana_id, filas=len(filas))
    return "\ufeff" + salida.getvalue()
