"""Envíos masivos de correo: lo que hace la administración (feature 024, research R3 y R9 a R17).

Aquí se redacta, se cuenta, se confirma y se para. Quien los hace salir es `salida_envios`, en el
servicio de correo: «Enviar» solo deja el envío programado para ahora mismo (R3).

Orden de bloqueo: publicación → envío → correos. Las operaciones no hacen `commit`.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import ColumnElement, delete, func, select, update
from sqlalchemy.orm import Session, defer

from app.core.config import Settings
from app.correo import ejemplos, plantillas
from app.models import Administrador, Correo, Cuenta, Envio, PlanSocio, Publicacion
from app.models.envios import AUDIENCIAS_DE_SOCIOS
from app.services import ajustes_area, audiencias, auditoria, baja, correo, horario
from app.services.audiencias import Audiencia, Recuento
from app.services.cuentas import enlace
from app.services.errores import Conflicto, NoEncontrado
from app.services.fechas import a_iso
from app.services.membresia import DatoInvalido, ahora_utc, con_bloqueo, sumar_meses
from app.services.quedadas import nombre_completo

ENTIDAD = "envio"
PLANTILLA = "envio"
LIMITE_MAX = 100
# Por qué no salió lo que esperaba cuando se detuvo; los demás motivos, en `audiencias`.
DETENIDO = "detenido"
MESES_MAXIMO = 12

ESTADOS_TEXTO = {
    "borrador": "Borrador",
    "programado": "Programado",
    "enviando": "Enviando",
    "enviado": "Enviado",
    "detenido": "Detenido",
    "cancelado": "Cancelado",
}

NO_EXISTE = "El envío no existe."
YA_ESTA = "Este envío ha cambiado: ahora está «{estado}». Recarga la página."
SOLO_A_SOCIOS = (
    "Revisa el campo «destinatarios»: la información a los socios solo puede ir a los socios "
    "vigentes o a los de una modalidad."
)
SIN_MODALIDAD = "Revisa el campo «modalidad»: elige cuál."
SOBRA_MODALIDAD = "Revisa el campo «modalidad»: solo hace falta para escribir a los de una."
NO_PUBLICADA = "Revisa el campo «publicación enlazada»: elige una que esté publicada."
FECHA_PASADA = "Revisa el campo «fecha y hora»: tiene que ser posterior a este momento."
FECHA_LEJANA = "Revisa el campo «fecha y hora»: como máximo, dentro de un año."
NADIE = "Ahora no lo recibiría nadie. Revisa a quién va."
CAMBIA_EL_NUMERO = "El número ha cambiado: ahora lo {recibirian}. Revísalo y confírmalo otra vez."
SIN_TEXTO_DE_PRUEBA = "Escribe el texto y guárdalo antes de mandar una prueba."
SIN_FALLIDOS = "No hay ningún correo fallido que reintentar."


@dataclass(frozen=True)
class Falta:
    """Algo que impide enviarlo. `aviso`, si puede pasar cuando ya estaba programado (FR-026)."""

    texto: str
    aviso: str | None = None


EL_TEXTO = Falta("Escribe el texto.")
LA_AUTORIZACION = Falta(
    "La información a los socios está desactivada. Se activa en «Ajustes del área», cuando la "
    "asociación haya confirmado que puede escribir a todos sus socios.",
    "informacion_desactivada",
)
LA_PUBLICACION = Falta(
    "La publicación enlazada no está publicada. Elige otra o quítala.",
    "publicacion_no_disponible",
)
ES_PARA_SOCIOS = Falta(
    "La publicación enlazada es solo para socios y este envío llega a más gente. Elige otra, "
    "quítala o cambia los destinatarios.",
    "publicacion_no_disponible",
)
AVISOS_TEXTO = {
    "informacion_desactivada": "No se ha enviado: la información a los socios estaba desactivada a "
    "la hora de salir.",
    "publicacion_no_disponible": "No se ha enviado: la publicación que enlazaba ya no está "
    "disponible.",
}


@dataclass(frozen=True)
class Cifras:
    """Contadas de sus correos cada vez: no se guarda ninguna que pueda desajustarse (R1)."""

    enviados: int = 0
    pendientes: int = 0
    fallidos: int = 0
    # Por motivo, en su orden.
    omitidos: tuple[tuple[str, int], ...] = ()

    @property
    def total_omitidos(self) -> int:
        return sum(n for _, n in self.omitidos)

    @property
    def destinatarios(self) -> int:
        return self.enviados + self.pendientes + self.fallidos + self.total_omitidos


@dataclass(frozen=True)
class Fila:
    envio: Envio
    modalidad: str | None
    cifras: Cifras
    # Cuándo empezará a salir, o seguirá, si ahora está esperando.
    sale_en: datetime | None


@dataclass(frozen=True)
class Ficha(Fila):
    publicacion: Publicacion | None = None
    falta: Sequence[str] = ()
    # Nulo si ese administrador ya no existe.
    autor: str | None = None


@dataclass(frozen=True)
class Prevision:
    """Lo que se lee antes de confirmar (R10)."""

    recuento: Recuento
    sale_en: datetime
    espera: bool
    # Cuándo seguirían los que no quepan antes de las 21:00, ni siquiera al ritmo máximo (P44).
    sigue_en: datetime | None = None


# ── Qué se escribe (R8, R11 y R12) ───────────────────────────────────────────────────────────


def audiencia_de(e: Envio) -> Audiencia:
    return Audiencia(e.categoria, e.audiencia, e.plan_id)


def _enlazable(p: Publicacion | None, audiencia: str) -> bool:
    """Una reservada a los socios solo se enlaza si todos los que lo reciben la pueden abrir."""
    return (
        p is not None
        and p.estado == "publicada"
        and (p.audiencia == "cuentas" or audiencia in AUDIENCIAS_DE_SOCIOS)
    )


def _publicacion(db: Session, e: Envio) -> Publicacion | None:
    if e.publicacion_id is None:
        return None
    return db.get(Publicacion, e.publicacion_id, populate_existing=True)


def lo_que_falta(db: Session, e: Envio) -> list[Falta]:
    """Todo lo que impide enviarlo ahora. También se mira al empezar (R4 y R11)."""
    falta = []
    if not e.cuerpo:
        falta.append(EL_TEXTO)
    if e.categoria == "informacion" and not ajustes_area.leer(db).informacion_a_socios:
        falta.append(LA_AUTORIZACION)
    p = _publicacion(db, e)
    if p is not None and not _enlazable(p, e.audiencia):
        falta.append(ES_PARA_SOCIOS if p.estado == "publicada" else LA_PUBLICACION)
    return falta


def datos_del_correo(
    db: Session, s: Settings, e: Envio, nombre: str, codigo_de_baja: str
) -> dict[str, Any]:
    """Lo que necesita la plantilla para una persona; lo mismo en la prueba y en la vista previa.

    Una publicación que ya no se puede enlazar no sale: título y enlace van juntos (R8).
    """
    p = _publicacion(db, e)
    publicacion = None
    if p is not None and _enlazable(p, e.audiencia):
        publicacion = {"titulo": p.titulo, "url": enlace(s, f"asociacion/{p.id}")}
    return {
        "nombre": nombre,
        "asunto": e.asunto,
        "cuerpo": e.cuerpo,
        "categoria": e.categoria,
        "publicacion": publicacion,
        "area": enlace(s, ""),
        "baja": baja.enlace(s, codigo_de_baja),
    }


def _de_ejemplo(db: Session, s: Settings, e: Envio) -> dict[str, Any]:
    return datos_del_correo(db, s, e, ejemplos.COMUNES["nombre"], baja.CODIGO_DE_PRUEBA)


def vista_previa(
    db: Session, s: Settings, envio_id: int
) -> tuple[str, list[plantillas.Bloque], list[plantillas.Bloque]]:
    return plantillas.componer(PLANTILLA, _de_ejemplo(db, s, _obtener(db, envio_id)))


# ── Redactar (US1, US2 y FR-019) ─────────────────────────────────────────────────────────────


def auditar(
    db: Session, e: Envio | int, accion: str, admin_id: int | None = None, **datos: Any
) -> None:
    """Sin autor, lo ha hecho el servicio de correo. Nunca lleva el texto ni direcciones."""
    auditoria.registrar(
        db,
        "sistema" if admin_id is None else "administrador",
        admin_id,
        f"envio.{accion}",
        ENTIDAD,
        e if isinstance(e, int) else e.id,
        datos=datos,
    )


def _obtener(db: Session, envio_id: int) -> Envio:
    e = db.get(Envio, envio_id)
    if e is None:
        raise NoEncontrado(NO_EXISTE)
    return e


def _para_cambiar(db: Session, envio_id: int, version: int, estado: str) -> Envio:
    """Lo bloquea. Si ya no está en ese estado lo dice, que ayuda más que «ha cambiado»."""
    e = db.scalar(con_bloqueo(select(Envio).where(Envio.id == envio_id)))
    if e is None:
        raise NoEncontrado(NO_EXISTE)
    if e.estado != estado:
        raise Conflicto(YA_ESTA.format(estado=ESTADOS_TEXTO[e.estado]))
    if e.version != version:
        raise Conflicto()
    return e


def _bloquear_publicacion(db: Session, publicacion_id: int | None) -> Publicacion | None:
    """Antes que el envío: quien la borra bloquea primero la publicación y luego sus envíos."""
    if publicacion_id is None:
        return None
    return db.scalar(
        select(Publicacion)
        .where(Publicacion.id == publicacion_id)
        .with_for_update(read=True, key_share=True)
        .execution_options(populate_existing=True)
    )


def _comprobar_destino(db: Session, categoria: str, audiencia: str, plan_id: int | None) -> None:
    if categoria == "informacion" and audiencia not in AUDIENCIAS_DE_SOCIOS:
        raise DatoInvalido(SOLO_A_SOCIOS)
    if audiencia != "modalidad" and plan_id is not None:
        raise DatoInvalido(SOBRA_MODALIDAD)
    if audiencia == "modalidad" and (plan_id is None or db.get(PlanSocio, plan_id) is None):
        raise DatoInvalido(SIN_MODALIDAD)


def _exigir_publicada(p: Publicacion | None) -> None:
    if p is None or p.estado != "publicada":
        raise DatoInvalido(NO_PUBLICADA)


def crear(db: Session, datos: dict[str, Any], admin_id: int) -> int:
    """Siempre en borrador (FR-001)."""
    if datos["publicacion_id"] is not None:
        _exigir_publicada(_bloquear_publicacion(db, datos["publicacion_id"]))
    _comprobar_destino(db, datos["categoria"], datos["audiencia"], datos["plan_id"])
    e = Envio(**datos, autor_id=admin_id)
    db.add(e)
    db.flush()
    auditar(db, e, "creado", admin_id)
    db.flush()
    return e.id


def editar(db: Session, envio_id: int, version: int, datos: dict[str, Any], admin_id: int) -> None:
    """Cambia los campos que llegan de un borrador (FR-017)."""
    p = _bloquear_publicacion(db, datos.get("publicacion_id"))
    e = _para_cambiar(db, envio_id, version, "borrador")
    if datos.get("audiencia", "modalidad") != "modalidad":
        # Al dejar de escribir a una modalidad, la que hubiera ya no pinta nada.
        datos = {"plan_id": None, **datos}
    cambios = {c: v for c, v in datos.items() if getattr(e, c) != v}
    if not cambios:
        return
    if cambios.get("publicacion_id") is not None:
        _exigir_publicada(p)
    _comprobar_destino(
        db,
        cambios.get("categoria", e.categoria),
        cambios.get("audiencia", e.audiencia),
        cambios.get("plan_id", e.plan_id),
    )
    for campo, valor in cambios.items():
        setattr(e, campo, valor)
    e.aviso = None
    e.version += 1
    auditar(db, e, "editado", admin_id, campos=sorted(cambios))
    db.flush()


def borrar(db: Session, envio_id: int, version: int, admin_id: int) -> None:
    """Solo un borrador, que no tiene correos (FR-005)."""
    e = _para_cambiar(db, envio_id, version, "borrador")
    # El asunto, porque después ya no hay dónde mirar cuál era.
    auditar(db, e, "borrado", admin_id, asunto=e.asunto)
    db.execute(delete(Envio).where(Envio.id == e.id))


def duplicar(db: Session, envio_id: int, admin_id: int) -> int:
    """Un borrador con el mismo contenido y a la misma gente, sin fecha ni recuentos (FR-019)."""
    original = _obtener(db, envio_id)
    # Si la borran a la vez, la copia nace sin ella.
    p = _bloquear_publicacion(db, original.publicacion_id)
    copia = Envio(
        asunto=original.asunto,
        cuerpo=original.cuerpo,
        categoria=original.categoria,
        audiencia=original.audiencia,
        plan_id=original.plan_id,
        publicacion_id=None if p is None else p.id,
        autor_id=admin_id,
    )
    db.add(copia)
    db.flush()
    auditar(db, copia, "duplicado", admin_id, de=original.id)
    db.flush()
    return copia.id


def probar(db: Session, s: Settings, envio_id: int, direccion: str, admin_id: int) -> None:
    """Un correo de los demás: sale al momento y no cuenta en el envío (FR-006, R17)."""
    e = _obtener(db, envio_id)
    if e.estado not in ("borrador", "programado"):
        raise Conflicto(YA_ESTA.format(estado=ESTADOS_TEXTO[e.estado]))
    if not e.cuerpo:
        raise Conflicto(SIN_TEXTO_DE_PRUEBA)
    correo.encolar(db, direccion, PLANTILLA, {**_de_ejemplo(db, s, e), "prueba": True})
    auditar(db, e, "probado", admin_id)
    db.flush()


# ── Confirmar (US2, US3 y R10) ───────────────────────────────────────────────────────────────


def _comprobar_fecha(cuando: datetime, ahora: datetime) -> None:
    if cuando <= ahora:
        raise DatoInvalido(FECHA_PASADA)
    if cuando > sumar_meses(ahora, MESES_MAXIMO):
        raise DatoInvalido(FECHA_LEJANA)


def _sigue_en(sale_en: datetime, destinatarios: int, por_minuto: int) -> datetime | None:
    cierre = horario.cierre(sale_en)
    caben = (cierre - sale_en).total_seconds() / 60 * por_minuto
    return horario.siguiente_apertura(cierre) if destinatarios > caben else None


def prever(
    db: Session,
    s: Settings,
    a: Audiencia,
    cuando: datetime | None = None,
    ahora: datetime | None = None,
) -> Prevision:
    """A cuántas personas llegaría ahora mismo y cuándo empezaría a salir (FR-012, FR-020)."""
    ahora = ahora or ahora_utc()
    _comprobar_destino(db, a.categoria, a.grupo, a.plan_id)
    if cuando is not None:
        _comprobar_fecha(cuando, ahora)
    pedido = cuando or ahora
    sale_en = horario.siguiente_apertura(pedido)
    recuento = audiencias.contar(db, a, ahora)
    sigue_en = _sigue_en(sale_en, recuento.destinatarios, s.correo_max_por_minuto)
    return Prevision(recuento, sale_en, sale_en != pedido, sigue_en)


def _confirmar_numero(db: Session, e: Envio, visto: int, ahora: datetime) -> None:
    """Se confirma el número que se ha leído, venga de la pantalla o no (FR-013, FR-014)."""
    hay = audiencias.contar(db, audiencia_de(e), ahora).destinatarios
    if hay == 0:
        raise Conflicto(NADIE)
    if hay != visto:
        recibirian = "recibiría 1 persona" if hay == 1 else f"recibirían {hay} personas"
        raise Conflicto(CAMBIA_EL_NUMERO.format(recibirian=recibirian))


def programar(
    db: Session,
    envio_id: int,
    version: int,
    destinatarios: int,
    admin_id: int,
    cuando: datetime | None = None,
    ahora: datetime | None = None,
) -> None:
    """Para `cuando` o, si no se dice, para ahora mismo: es el mismo camino (R3)."""
    ahora = ahora or ahora_utc()
    if cuando is not None:
        _comprobar_fecha(cuando, ahora)
    e = _para_cambiar(db, envio_id, version, "borrador")
    falta = lo_que_falta(db, e)
    if falta:
        raise Conflicto(" ".join(f.texto for f in falta))
    _confirmar_numero(db, e, destinatarios, ahora)
    e.estado = "programado"
    e.programado_para = cuando or ahora
    e.aviso = None
    e.version += 1
    auditar(
        db, e, "programado", admin_id, para=a_iso(e.programado_para), destinatarios=destinatarios
    )
    db.flush()


def a_borrador(db: Session, envio_id: int, version: int, admin_id: int) -> None:
    """Para poder editarlo; no sale hasta que se programe otra vez (FR-017)."""
    e = _para_cambiar(db, envio_id, version, "programado")
    devolver(e)
    auditar(db, e, "devuelto", admin_id)
    db.flush()


def devolver(e: Envio, aviso: str | None = None) -> None:
    e.estado = "borrador"
    e.programado_para = None
    e.aviso = aviso
    e.version += 1


def sin_publicacion(db: Session, publicacion_id: int, admin_id: int) -> None:
    """Se va a borrar una publicación: lo que no ha empezado a salir espera a que alguien lo vea."""
    afectados = db.scalars(
        con_bloqueo(
            select(Envio)
            .where(
                Envio.publicacion_id == publicacion_id,
                Envio.estado.in_(("borrador", "programado")),
            )
            .order_by(Envio.id)
        )
    ).all()
    for e in afectados:
        e.publicacion_id = None
        accion = "devuelto" if e.estado == "programado" else "editado"
        devolver(e, LA_PUBLICACION.aviso)
        auditar(db, e, accion, admin_id, campos=["publicacion_id"])
    db.flush()


def cancelar(
    db: Session, envio_id: int, version: int, admin_id: int, ahora: datetime | None = None
) -> None:
    """Contra el servicio de correo gana quien lo bloquea antes (FR-018, R9)."""
    e = _para_cambiar(db, envio_id, version, "programado")
    e.estado = "cancelado"
    e.terminado_en = ahora or ahora_utc()
    e.version += 1
    auditar(db, e, "cancelado", admin_id)
    db.flush()


# ── Mientras sale y después (US8 y US9) ──────────────────────────────────────────────────────


def parar(e: Envio, ahora: datetime) -> None:
    e.estado = "detenido"
    e.terminado_en = ahora
    e.version += 1


def detener(
    db: Session, envio_id: int, version: int, admin_id: int, ahora: datetime | None = None
) -> None:
    """Desde aquí no empieza a salir ninguno más. El que se esté entregando, acaba (FR-027)."""
    e = _para_cambiar(db, envio_id, version, "enviando")
    parar(e, ahora or ahora_utc())
    db.flush()
    omitidos = db.execute(
        update(Correo)
        .where(Correo.envio_id == e.id, Correo.estado == "pendiente")
        .values(estado="cancelado", motivo_omision=DETENIDO)
    ).rowcount
    auditar(db, e, "detenido", admin_id, omitidos=omitidos)
    db.flush()


def reintentar(
    db: Session, envio_id: int, version: int, admin_id: int, ahora: datetime | None = None
) -> None:
    """Solo los fallidos de uno terminado; al salir se comprueban otra vez (FR-034, R9)."""
    ahora = ahora or ahora_utc()
    e = _para_cambiar(db, envio_id, version, "enviado")
    if LA_AUTORIZACION in lo_que_falta(db, e):
        raise Conflicto(LA_AUTORIZACION.texto)
    cuantos = db.execute(
        update(Correo)
        .where(Correo.envio_id == e.id, Correo.estado == "fallido")
        .values(estado="pendiente", intentos=0, disponible_en=ahora, ultimo_error=None)
    ).rowcount
    if not cuantos:
        raise Conflicto(SIN_FALLIDOS)
    e.estado = "enviando"
    e.terminado_en = None
    e.version += 1
    auditar(db, e, "reintentado", admin_id, correos=cuantos)
    db.flush()


# ── Panel (FR-033 y FR-034) ──────────────────────────────────────────────────────────────────


_CIFRA = {
    "pendiente": "pendientes",
    "enviando": "pendientes",
    "enviado": "enviados",
    "fallido": "fallidos",
}
_ORDEN_MOTIVOS = (*audiencias.MOTIVOS, DETENIDO)


def _cifras(db: Session, ids: Sequence[int]) -> dict[int, Cifras]:
    filas = db.execute(
        select(Correo.envio_id, Correo.estado, Correo.motivo_omision, func.count())
        .where(Correo.envio_id.in_(ids))
        .group_by(Correo.envio_id, Correo.estado, Correo.motivo_omision)
    ).all()
    por_envio: dict[int, tuple[dict[str, int], dict[str, int]]] = {}
    for envio_id, estado, motivo, n in filas:
        cifras, omitidos = por_envio.setdefault(envio_id, ({}, {}))
        if motivo is not None:
            omitidos[motivo] = n
        else:
            cifras[_CIFRA[estado]] = cifras.get(_CIFRA[estado], 0) + n
    return {
        i: Cifras(**c, omitidos=tuple((m, o[m]) for m in _ORDEN_MOTIVOS if m in o))
        for i, (c, o) in por_envio.items()
    }


def _sale_en(e: Envio, ahora: datetime) -> datetime | None:
    if e.estado == "programado":
        return horario.siguiente_apertura(e.programado_para)
    if e.estado == "enviando" and not horario.abierto(ahora):
        return horario.siguiente_apertura(ahora)
    return None


def listar(
    db: Session,
    *,
    q: str | None = None,
    estado: str | None = None,
    categoria: str | None = None,
    limite: int = 25,
    desplazamiento: int = 0,
    ahora: datetime | None = None,
) -> tuple[list[Fila], int]:
    """Los que cumplen todos los filtros, de más reciente a más antiguo, y cuántos son."""
    ahora = ahora or ahora_utc()
    condiciones: list[ColumnElement[bool]] = []
    if estado is not None:
        condiciones.append(Envio.estado == estado)
    if categoria is not None:
        condiciones.append(Envio.categoria == categoria)
    texto = (q or "").strip().lower()
    if texto:
        condiciones.append(func.lower(Envio.asunto).contains(texto, autoescape=True))
    filas = db.execute(
        select(Envio, PlanSocio.nombre)
        .outerjoin(PlanSocio, PlanSocio.id == Envio.plan_id)
        .options(defer(Envio.cuerpo))
        .where(*condiciones)
        .order_by(Envio.id.desc())
        .limit(limite)
        .offset(desplazamiento)
    ).all()
    total = db.scalar(select(func.count()).select_from(Envio).where(*condiciones)) or 0
    cifras = _cifras(db, [e.id for e, _ in filas])
    return [Fila(e, m, cifras.get(e.id, Cifras()), _sale_en(e, ahora)) for e, m in filas], total


def ficha(db: Session, envio_id: int, ahora: datetime | None = None) -> Ficha:
    e = _obtener(db, envio_id)
    return Ficha(
        envio=e,
        modalidad=db.scalar(select(PlanSocio.nombre).where(PlanSocio.id == e.plan_id)),
        cifras=_cifras(db, [e.id]).get(e.id, Cifras()),
        sale_en=_sale_en(e, ahora or ahora_utc()),
        publicacion=_publicacion(db, e),
        falta=[f.texto for f in lo_que_falta(db, e)] if e.estado == "borrador" else [],
        autor=db.scalar(select(Administrador.usuario).where(Administrador.id == e.autor_id)),
    )


def fallidos(
    db: Session, envio_id: int, limite: int, desplazamiento: int
) -> tuple[list[tuple[int | None, str, str]], int]:
    """Cuenta, nombre y error de cada uno: su dirección no sale de la ficha de la cuenta."""
    _obtener(db, envio_id)
    condiciones = (Correo.envio_id == envio_id, Correo.estado == "fallido")
    filas = db.execute(
        select(Correo.cuenta_id, Cuenta.nombre, Cuenta.apellidos, Correo.ultimo_error)
        .outerjoin(Cuenta, Cuenta.id == Correo.cuenta_id)
        .where(*condiciones)
        .order_by(Correo.id)
        .limit(limite)
        .offset(desplazamiento)
    ).all()
    total = db.scalar(select(func.count()).select_from(Correo).where(*condiciones)) or 0
    return [
        (cuenta_id, nombre_completo(nombre or "", apellidos or ""), error or "")
        for cuenta_id, nombre, apellidos, error in filas
    ], total
