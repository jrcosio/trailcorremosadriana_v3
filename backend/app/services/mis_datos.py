"""El archivo con lo que se guarda de una persona, para ella (feature 025, US7; research R8).

Una función pequeña por sección. Qué sale y qué no, y por qué, está en `inventario.py`. Cada
consulta nombra sus columnas: una nueva no sale hasta que alguien lo decide. No se guarda copia.
"""

import json
from collections.abc import Callable, Sequence
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import ColumnElement, Select, and_, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import (
    AceptacionRenovacion,
    AclaracionVinculo,
    Anualidad,
    ArchivoPrivado,
    Auditoria,
    Aviso,
    Carnet,
    Correo,
    Cuenta,
    DesignacionOrganizador,
    Envio,
    InscripcionQuedada,
    Pago,
    Pedido,
    PlanSocio,
    Quedada,
    Ruta,
    SesionCuenta,
    Socio,
    SolicitudVinculo,
    Suscripcion,
    TokenCuenta,
    VinculoResultado,
)
from app.services import auditoria
from app.services.fechas import a_iso

NOMBRE_ARCHIVO = "mis-datos-penasagra.json"

CONTIENE = [
    "Tu cuenta: nombre, correo, teléfono, tallas, preferencias y condiciones aceptadas.",
    "Tu membresía: número de socio, cuotas y carnets emitidos.",
    "Tus pagos, tus renovaciones automáticas y lo que aceptaste al activarlas.",
    "Los avisos y los correos que te hemos enviado: cuáles y cuándo. Su texto no se guarda.",
    "Tu Pasaporte: solicitudes, aclaraciones y resultados que son tuyos.",
    "Las quedadas que organizas y a las que te has apuntado, y las rutas que has creado.",
    "Tus pedidos de artículos.",
    "Los archivos que has subido, con su dirección para descargarlos desde tu sesión.",
    "Cuándo has entrado y qué has hecho, y lo que se ha hecho en tu cuenta.",
]
NO_CONTIENE = [
    "Tu contraseña, los enlaces de los correos y el código de tu carnet: son claves.",
    "Los datos de tu tarjeta: los tiene Stripe; aquí no se guardan.",
    "Datos de otras personas, como quién va a una quedada tuya.",
    "Las notas internas de la administración.",
]

# Qué correo fue. No es su asunto exacto: muchos llevan una fecha o un nombre, y se olvidan al
# enviarlo.
CORREOS = {
    "verificar_correo": "Confirma tu correo",
    "ya_tienes_cuenta": "Ya tienes una cuenta",
    "restablecer": "Recuperar la contraseña",
    "cambiar_correo": "Confirma tu correo nuevo",
    "aviso_cambio_correo": "Aviso del cambio de correo",
    "password_cambiada": "Tu contraseña ha cambiado",
    "invitacion": "Invitación al área",
    "cuota_alta": "Alta de la cuota",
    "cuota_renovacion": "Renovación de la cuota",
    "renovacion_activada": "Renovación automática activada",
    "renovacion_cancelada": "Renovación automática desactivada",
    "cuota_cambiada": "Cambio del importe de la cuota",
    "cobro_fallido": "No se ha podido cobrar la cuota",
    "cuota_registrada": "Cuota registrada",
    "vencimiento": "Tu cuota vence pronto",
    "proximo_cargo": "Próximo cargo de la cuota",
    "caducada": "Tu cuota ha caducado",
    "quedada_cancelada": "Quedada cancelada",
    "pedido_confirmado": "Pedido confirmado",
    "pedido_disponible": "Pedido listo para recoger",
    "prueba": "Correo de prueba",
}


def _valor(valor: Any) -> Any:
    if isinstance(valor, datetime):
        return a_iso(valor)
    if isinstance(valor, date):
        return valor.isoformat()
    if isinstance(valor, Decimal):
        return float(valor)
    return valor


def _filas(db: Session, consulta: Select) -> list[dict[str, Any]]:
    """Cada fila con sus etiquetas. Los importes, que se guardan en céntimos, salen en euros."""
    filas = []
    for fila in db.execute(consulta).mappings():
        limpia = {}
        for clave, valor in fila.items():
            if clave.endswith("_centimos"):
                clave = clave.removesuffix("_centimos") + "_euros"
                valor = None if valor is None else valor / 100
            limpia[clave] = _valor(valor)
        filas.append(limpia)
    return filas


def _cuenta(db: Session, cuenta_id: int) -> dict[str, Any]:
    [cuenta] = _filas(
        db,
        select(
            Cuenta.correo,
            Cuenta.correo_verificado_en.label("correo_confirmado_en"),
            Cuenta.nombre,
            Cuenta.apellidos,
            Cuenta.telefono,
            Cuenta.talla_camiseta,
            Cuenta.talla_sudadera,
            Cuenta.acepta_comunicaciones.label("acepta_novedades"),
            Cuenta.acepta_comunicaciones_en.label("acepta_novedades_cambiado_en"),
            Cuenta.visible_en_listados,
            Cuenta.visible_en_listados_en.label("visible_en_listados_cambiado_en"),
            Cuenta.condiciones_version,
            Cuenta.condiciones_aceptadas_en,
            Cuenta.estado,
            Cuenta.suspendida_en,
            Cuenta.baja_en,
            Cuenta.invitada_en,
            Cuenta.creado_en.label("creada_en"),
            Cuenta.ultimo_acceso_en,
            Cuenta.password_cambiada_en.label("contraseña_cambiada_en"),
        ).where(Cuenta.id == cuenta_id),
    )
    # Lo único suyo que hay en los enlaces: la dirección a la que ha pedido cambiar.
    cuenta["correo_nuevo_sin_confirmar"] = db.scalar(
        select(TokenCuenta.dato)
        .where(
            TokenCuenta.cuenta_id == cuenta_id,
            TokenCuenta.proposito == "cambiar_correo",
            TokenCuenta.usado_en.is_(None),
        )
        .order_by(TokenCuenta.id.desc())
        .limit(1)
    )
    return cuenta


def _membresia(db: Session, cuenta_id: int) -> dict[str, Any]:
    socio = _filas(
        db,
        select(
            Socio.numero,
            PlanSocio.nombre.label("plan"),
            Socio.renovacion,
            Socio.creado_en.label("desde"),
            Socio.suspendido_en,
        )
        .outerjoin(PlanSocio, PlanSocio.id == Socio.plan_id)
        .where(Socio.cuenta_id == cuenta_id),
    )
    del_socio = select(Socio.id).where(Socio.cuenta_id == cuenta_id)
    return {
        **(socio[0] if socio else {"numero": None}),
        "anualidades": _filas(
            db,
            select(
                PlanSocio.nombre.label("plan"),
                Anualidad.inicio,
                Anualidad.fin,
                Anualidad.origen,
                Anualidad.medio,
                Anualidad.importe_centimos,
                Anualidad.moneda,
                Anualidad.cobrado_el,
                Anualidad.creado_en.label("registrada_en"),
                Anualidad.revocada_en,
            )
            .outerjoin(PlanSocio, PlanSocio.id == Anualidad.plan_id)
            .where(Anualidad.socio_id.in_(del_socio))
            .order_by(Anualidad.inicio, Anualidad.id),
        ),
        "carnets": _filas(
            db,
            select(Carnet.creado_en.label("emitido_en"), Carnet.revocado_en.label("anulado_en"))
            .where(Carnet.socio_id.in_(del_socio))
            .order_by(Carnet.id),
        ),
    }


def _pagos(db: Session, cuenta_id: int) -> list[dict[str, Any]]:
    return _filas(
        db,
        select(
            Pago.finalidad,
            PlanSocio.nombre.label("plan"),
            Pago.importe_centimos,
            Pago.moneda,
            Pago.cobrado_centimos,
            Pago.reembolsado_centimos.label("devuelto_centimos"),
            Pago.estado,
            Pago.creado_en,
            Pago.pagado_en,
            Pago.url_recibo.label("recibo"),
        )
        .outerjoin(PlanSocio, PlanSocio.id == Pago.plan_id)
        .where(Pago.cuenta_id == cuenta_id)
        .order_by(Pago.id),
    )


def _renovaciones(db: Session, cuenta_id: int) -> list[dict[str, Any]]:
    return _filas(
        db,
        select(
            PlanSocio.nombre.label("plan"),
            Suscripcion.situacion,
            Suscripcion.importe_centimos,
            Suscripcion.moneda,
            Suscripcion.creado_en.label("iniciada_en"),
            Suscripcion.primer_cargo_en,
            Suscripcion.periodo_fin.label("pagado_hasta"),
            Suscripcion.desactivada_en,
        )
        .outerjoin(PlanSocio, PlanSocio.id == Suscripcion.plan_id)
        .where(Suscripcion.cuenta_id == cuenta_id)
        .order_by(Suscripcion.id),
    )


def _aceptaciones(db: Session, cuenta_id: int) -> list[dict[str, Any]]:
    return _filas(
        db,
        select(
            PlanSocio.nombre.label("plan"),
            AceptacionRenovacion.importe_centimos,
            AceptacionRenovacion.moneda,
            AceptacionRenovacion.periodicidad,
            AceptacionRenovacion.condiciones_version,
            AceptacionRenovacion.aceptada_en,
        )
        .outerjoin(PlanSocio, PlanSocio.id == AceptacionRenovacion.plan_id)
        .where(AceptacionRenovacion.cuenta_id == cuenta_id)
        .order_by(AceptacionRenovacion.id),
    )


def _avisos(db: Session, cuenta_id: int) -> list[dict[str, Any]]:
    return _filas(
        db,
        select(
            Aviso.tipo,
            Aviso.dias.label("dias_antes"),
            Aviso.estado,
            Aviso.motivo_omision,
            Aviso.creado_en,
            Aviso.resuelto_en,
        )
        .where(Aviso.cuenta_id == cuenta_id)
        .order_by(Aviso.id),
    )


def _correos(db: Session, cuenta_id: int) -> list[dict[str, Any]]:
    filas = _filas(
        db,
        select(
            Correo.plantilla,
            Envio.asunto,
            Correo.destinatario,
            Correo.estado,
            Correo.creado_en,
            Correo.enviado_en,
        )
        .outerjoin(Envio, Envio.id == Correo.envio_id)
        .where(Correo.cuenta_id == cuenta_id)
        .order_by(Correo.id),
    )
    for f in filas:
        plantilla = f.pop("plantilla")
        f["asunto"] = f["asunto"] or CORREOS.get(plantilla, plantilla)
        f["destinatario"] = f["destinatario"] or None
    return filas


def _pasaporte(db: Session, cuenta_id: int) -> dict[str, Any]:
    solicitudes = _filas(
        db,
        select(
            SolicitudVinculo.id,
            SolicitudVinculo.edicion_anio.label("edicion"),
            SolicitudVinculo.prueba,
            SolicitudVinculo.dorsal,
            SolicitudVinculo.comentario_privado.label("comentario"),
            SolicitudVinculo.estado,
            SolicitudVinculo.motivo_resolucion.label("respuesta"),
            SolicitudVinculo.creado_en.label("enviada_en"),
            SolicitudVinculo.resuelta_en,
        )
        .where(SolicitudVinculo.cuenta_id == cuenta_id)
        .order_by(SolicitudVinculo.id),
    )
    for s in solicitudes:
        s["aclaraciones"] = _filas(
            db,
            select(
                AclaracionVinculo.pregunta,
                AclaracionVinculo.pedida_en,
                AclaracionVinculo.respuesta,
                AclaracionVinculo.respondida_en,
            )
            .where(AclaracionVinculo.solicitud_id == s.pop("id"))
            .order_by(AclaracionVinculo.id),
        )
    participaciones = _filas(
        db,
        select(
            SolicitudVinculo.edicion_anio.label("edicion"),
            SolicitudVinculo.prueba,
            VinculoResultado.dorsal,
            VinculoResultado.nombre_oficial,
            VinculoResultado.categoria,
            VinculoResultado.tiempo,
            VinculoResultado.posicion,
            VinculoResultado.estado_deportivo,
            VinculoResultado.estado,
            VinculoResultado.aprobado_en.label("confirmada_en"),
        )
        .join(SolicitudVinculo, SolicitudVinculo.id == VinculoResultado.solicitud_id)
        .where(VinculoResultado.cuenta_id == cuenta_id)
        .order_by(SolicitudVinculo.edicion_anio, VinculoResultado.id),
    )
    return {"solicitudes": solicitudes, "participaciones": participaciones}


def _quedadas(db: Session, cuenta_id: int) -> dict[str, Any]:
    return {
        "organizadas": _filas(
            db,
            select(
                Quedada.titulo,
                Quedada.descripcion,
                Quedada.responsable,
                Quedada.inicio,
                Quedada.limite_inscripcion,
                Quedada.punto_encuentro,
                Quedada.recorrido,
                Quedada.distancia_km,
                Quedada.desnivel_m,
                Quedada.dificultad,
                Quedada.ritmo,
                Quedada.recomendaciones,
                Quedada.aforo,
                Quedada.audiencia,
                Quedada.estado,
                Quedada.motivo_cancelacion,
                Quedada.cancelada_en,
                Quedada.creado_en.label("creada_en"),
            )
            .where(Quedada.organizador_id == cuenta_id)
            .order_by(Quedada.inicio, Quedada.id),
        ),
        "inscripciones": _filas(
            db,
            select(
                Quedada.titulo.label("quedada"),
                Quedada.inicio,
                InscripcionQuedada.estado,
                InscripcionQuedada.creada_en.label("apuntada_en"),
                InscripcionQuedada.cancelada_en,
            )
            .join(Quedada, Quedada.id == InscripcionQuedada.quedada_id)
            .where(InscripcionQuedada.cuenta_id == cuenta_id)
            .order_by(InscripcionQuedada.id),
        ),
    }


def _designaciones(db: Session, cuenta_id: int) -> list[dict[str, Any]]:
    return _filas(
        db,
        select(
            DesignacionOrganizador.concedida_en.label("desde"),
            DesignacionOrganizador.revocada_en.label("hasta"),
        )
        .where(DesignacionOrganizador.cuenta_id == cuenta_id)
        .order_by(DesignacionOrganizador.id),
    )


def _rutas(db: Session, cuenta_id: int) -> list[dict[str, Any]]:
    return _filas(
        db,
        select(
            Ruta.titulo,
            Ruta.descripcion,
            Ruta.punto_salida,
            Ruta.distancia_km,
            Ruta.desnivel_m,
            Ruta.dificultad,
            Ruta.wikiloc_url.label("wikiloc"),
            Ruta.estado,
            Ruta.creado_en.label("creada_en"),
        )
        .where(Ruta.autor_cuenta_id == cuenta_id)
        .order_by(Ruta.id),
    )


def _pedidos(db: Session, cuenta_id: int) -> list[dict[str, Any]]:
    return _filas(
        db,
        select(
            Pedido.articulo_nombre.label("articulo"),
            Pedido.variante,
            Pedido.modalidad,
            Pedido.precio_centimos,
            Pedido.condiciones.label("condiciones_aceptadas"),
            Pedido.estado_economico,
            Pedido.estado_logistico,
            Pedido.creado_en.label("pedido_en"),
            Pedido.confirmado_en,
            Pedido.disponible_en,
            Pedido.entregado_en,
            Pedido.cancelado_en,
        )
        .where(Pedido.cuenta_id == cuenta_id)
        .order_by(Pedido.id),
    )


def _archivos(db: Session, cuenta_id: int, s: Settings) -> list[dict[str, Any]]:
    filas = _filas(
        db,
        select(
            ArchivoPrivado.id,
            ArchivoPrivado.nombre_original.label("nombre"),
            ArchivoPrivado.recurso_tipo.label("de"),
            ArchivoPrivado.tamano.label("bytes"),
            ArchivoPrivado.creado_en.label("subido_en"),
        )
        .where(ArchivoPrivado.subido_por_cuenta == cuenta_id)
        .order_by(ArchivoPrivado.id),
    )
    for f in filas:
        f["descarga"] = f"{s.origen_publico}/api/area/archivos/{f.pop('id')}"
    return filas


def _sesiones(db: Session, cuenta_id: int) -> list[dict[str, Any]]:
    return _filas(
        db,
        select(
            SesionCuenta.creada_en.label("inicio"),
            SesionCuenta.ultimo_uso_en,
            SesionCuenta.expira_en.label("caduca_en"),
            SesionCuenta.revocada_en.label("cerrada_en"),
        )
        .where(SesionCuenta.cuenta_id == cuenta_id)
        .order_by(SesionCuenta.id),
    )


QUIEN = {"administrador": "la administración", "sistema": "el sistema"}


def _actividad(db: Session, cuenta_id: int) -> list[dict[str, Any]]:
    """Lo que hizo la persona y lo que se hizo en su cuenta o en su membresía, sin decir quién de la
    administración ni con qué nota."""
    socio_id = db.scalar(select(Socio.id).where(Socio.cuenta_id == cuenta_id))
    suyo: list[ColumnElement[bool]] = [
        and_(Auditoria.actor_tipo == "cuenta", Auditoria.actor_id == cuenta_id),
        and_(Auditoria.entidad == "cuenta", Auditoria.entidad_id == str(cuenta_id)),
    ]
    if socio_id is not None:
        suyo.append(and_(Auditoria.entidad == "socio", Auditoria.entidad_id == str(socio_id)))
    filas = _filas(
        db,
        select(Auditoria.creado_en.label("fecha"), Auditoria.accion, Auditoria.actor_tipo)
        .where(or_(*suyo))
        .order_by(Auditoria.id),
    )
    for f in filas:
        f["quien"] = QUIEN.get(f.pop("actor_tipo"), "tú")
    return filas


SECCIONES: dict[str, Callable[[Session, int], Any]] = {
    "cuenta": _cuenta,
    "membresia": _membresia,
    "pagos": _pagos,
    "renovaciones": _renovaciones,
    "aceptaciones": _aceptaciones,
    "avisos": _avisos,
    "correos": _correos,
    "pasaporte": _pasaporte,
    "quedadas": _quedadas,
    "designaciones": _designaciones,
    "rutas": _rutas,
    "pedidos": _pedidos,
    "sesiones": _sesiones,
    "actividad": _actividad,
}


def anotar(db: Session, cuenta_id: int, origen: str) -> None:
    """Queda en la auditoría quién se llevó los datos: la persona o el operador (FR-029)."""
    actor = ("cuenta", cuenta_id) if origen == "perfil" else ("sistema", None)
    auditoria.registrar(
        db, *actor, "cuenta.datos_descargados", "cuenta", cuenta_id, datos={"origen": origen}
    )


def en_texto(datos: dict[str, Any]) -> str:
    """Con sangría y con tildes: lo puede leer cualquiera con un editor de texto."""
    return json.dumps(datos, ensure_ascii=False, indent=2) + "\n"


def reunir(db: Session, cuenta_id: int, s: Settings, ahora: datetime) -> dict[str, Any]:
    """Todo lo de esa cuenta. Quien llama ya ha comprobado que existe y que puede pedirlo."""
    acerca: dict[str, str | Sequence[str]] = {
        "que_es": "Lo que el Área Peñasagra guarda de ti. "
        "Las fechas están en hora universal (UTC).",
        "generado_en": a_iso(ahora),
        "contiene": CONTIENE,
        "no_contiene": NO_CONTIENE,
    }
    return {
        "acerca_de": acerca,
        **{nombre: componer(db, cuenta_id) for nombre, componer in SECCIONES.items()},
        "archivos": _archivos(db, cuenta_id, s),
    }
