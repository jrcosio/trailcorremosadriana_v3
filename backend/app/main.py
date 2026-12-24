"""Aplicación FastAPI de Trail Peñasagra."""

import re
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import HTTPException, RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DataError, OperationalError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.formparsers import MultiPartException

from app.api import (
    admin_albumes,
    admin_area_avisos,
    admin_area_campanas,
    admin_area_cuentas,
    admin_area_envios,
    admin_area_pagos,
    admin_area_pedidos,
    admin_area_planes,
    admin_area_publicaciones,
    admin_area_quedadas,
    admin_area_rutas,
    admin_area_socios,
    admin_area_ventajas,
    admin_area_vinculos,
    admin_carreras,
    admin_clasificaciones,
    admin_contacto,
    admin_entidades,
    admin_evento,
    admin_inscripciones,
    admin_noticias,
    admin_reglamento,
    archivos,
    area_archivos,
    area_articulos,
    area_asociacion,
    area_baja,
    area_cuenta,
    area_membresia,
    area_pagos,
    area_pasaporte,
    area_quedadas,
    area_rutas,
    area_ventajas,
    area_verificar,
    clasificaciones,
    contenido,
    media,
    meta,
    salud,
    sesion,
    stripe_webhook,
)
from app.core import registros
from app.core.config import Settings, get_settings
from app.core.db import crear_engine
from app.services.contenido import cargar_contenido
from app.services.errores import Conflicto, NoEncontrado
from app.storage import AlmacenamientoNoDisponible, crear_almacenamiento

GENERICOS = {
    (404, "Not Found"): "No encontrado.",
    (405, "Method Not Allowed"): "Método no permitido.",
}

# Nombres legibles de los campos de los formularios del panel (mensajes de validación).
ETIQUETAS = {
    "title": "nombre",
    "label": "frase corta",
    "color": "color",
    "edition": "edición",
    "km": "distancia",
    "elevation": "desnivel",
    "price": "precio",
    "start": "hora de salida",
    "terrain": "terreno",
    "description": "descripción",
    "aid": "avituallamientos",
    "image": "fotografía",
    "route": "enlace a la ruta",
    "wikiloc": "ID de Wikiloc",
    "gpx": "track GPX",
    "registration": "enlace de inscripción",
    "date": "fecha y hora",
    "version": "versión",
    "registrationsOpen": "inscripciones abiertas",
    "registrationMessage": "mensaje al participante",
    "solidarityRegistration": "enlace de pago del dorsal solidario",
    "csv": "CSV",
    "name": "nombre de la entidad",
    "order": "orden de aparición",
    "url": "álbum externo",
    "photos": "fotografías del álbum",
    "category": "categoría",
    "excerpt": "resumen",
    "body": "contenido de la noticia",
    "mapping": "asignación de columnas",
    "sourceFile": "archivo CSV",
    "raceId": "carrera",
    "year": "edición",
    "regulation": "reglamento",
    "email": "correo de la organización",
    "phone": "teléfono de contacto",
    "instagram": "Instagram",
}
# Mismo campo con otro nombre en el formulario de una sección concreta (prefijo de la ruta).
# Área Peñasagra (feature 013, research R24): formularios del corredor y del panel del área.
ETIQUETAS_AREA = {
    "nombre": "nombre",
    "apellidos": "apellidos",
    "correo": "correo",
    "password": "contraseña",
    "actual": "contraseña actual",
    "nueva": "contraseña nueva",
    "correo_nuevo": "correo nuevo",
    "telefono": "teléfono",
    "talla_camiseta": "talla de camiseta",
    "talla_sudadera": "talla de sudadera",
    "acepta_condiciones": "aceptación de las condiciones",
    "acepta_comunicaciones": "comunicaciones",
    "visible_en_listados": "figurar en listados",
    "motivo": "motivo",
    "token": "enlace",
    "version": "versión",
    "q": "búsqueda",
    "estado": "estado",
    "verificada": "verificación",
    "entidad": "entidad",
    "entidad_id": "identificador",
    "actor_tipo": "actor",
    "limite": "resultados por página",
    "desplazamiento": "página",
    "desde": "desde",
    "hasta": "hasta",
    # Feature 014 · US1 (research R16): alta manual o de cortesía.
    "plan": "modalidad",
    "origen": "origen",
    "medio": "medio de pago",
    "importe_centimos": "importe",
    "cobrado_el": "fecha de cobro",
    "inicio_previsto": "fecha de inicio",
    # Feature 014 · US5 (research R15): filtros del listado de socios.
    "estado_cuenta": "estado de la cuenta",
    "renovacion": "renovación",
    "origen_alta": "origen del alta",
    "alta_desde": "alta desde",
    "alta_hasta": "alta hasta",
    "vence_desde": "vencimiento desde",
    "vence_hasta": "vencimiento hasta",
    "caducan_en_dias": "caducan en días",
    # Feature 014 · US7 (research R14): editor de planes; los cinco últimos no se aceptan.
    "descripcion": "descripción",
    "visible": "visibilidad",
    "renovacion_manual": "renovación manual",
    "codigo": "código",
    "moneda": "moneda",
    "renovacion_automatica": "renovación automática",
    "stripe_price_unico": "referencia de precio único",
    "stripe_price_recurrente": "referencia de precio recurrente",
    # Feature 015 (research R15 y R16): pago de la cuota, listado de pagos e incidencias.
    "importe": "importe",
    # Feature 016: contratar y cambiar la renovación automática.
    "acepta_renovacion": "aceptación de la renovación automática",
    "modo": "renovación",
    "actualizar": "actualizar",
    "cuenta_id": "cuenta",
    "cuenta": "cuenta",
    "finalidad": "concepto",
    "nota": "nota",
    "tipo": "tipo",
    "con_incidencia": "con incidencia",
    "pagado_desde": "cobrado desde",
    "pagado_hasta": "cobrado hasta",
    "admin_desde": "registradas por la administración desde",
    "admin_hasta": "registradas por la administración hasta",
    # Feature 017: listado de avisos y ajustes del área.
    "socio": "socio",
    "dias_aviso": "días de aviso",
    "aviso_caducidad": "aviso de caducidad",
    "horas_alerta": "horas para la alerta",
    "informacion_a_socios": "información a los socios",
    # Feature 019: solicitudes del Pasaporte, su revisión y su ajuste.
    "clasificacion": "prueba",
    "dorsal": "dorsal",
    "comentario": "información para la revisión",
    "respuesta": "respuesta",
    "situacion": "situación",
    "decision": "decisión",
    "resultado_id": "fila de la clasificación",
    "evidencia": "evidencia de la organización",
    "nota_interna": "nota interna",
    "pasaporte_acceso": "acceso al Pasaporte",
    # Feature 025: el estado de cada módulo.
    "registro_estado": "cuentas nuevas",
    "cuota_estado": "contratación de la cuota",
    "ventajas_estado": "ventajas",
    "entrenamientos_estado": "entrenamientos",
    "articulos_estado": "artículos exclusivos",
    "asociacion_estado": "asociación",
    "pasaporte_en_pausa": "Pasaporte en pausa",
    # Feature 020: formulario y listados de las quedadas.
    "titulo": "título",
    "inicio": "fecha y hora de salida",
    "limite_inscripcion": "límite de inscripción",
    "punto_encuentro": "punto de encuentro",
    "responsable": "responsable",
    "recorrido": "recorrido",
    "distancia_km": "distancia",
    "desnivel_m": "desnivel",
    "dificultad": "dificultad",
    "ritmo": "ritmo",
    "recomendaciones": "recomendaciones",
    "aforo": "plazas",
    "audiencia": "quién puede verla",
    "gpx_id": "track GPX",
    "pasadas": "pasadas",
    # Feature 021: la ruta de la biblioteca y, en una quedada, cuál se ha elegido.
    "punto_salida": "punto de salida",
    "wikiloc_url": "enlace a Wikiloc",
    "ruta_id": "ruta de la biblioteca",
    "distancia": "distancia",
    "mias": "mis rutas",
}
ETIQUETAS_ARTICULO = {
    "articulo_id": "artículo",
    "nombre": "nombre del artículo",
    "foto": "foto",
    "modalidad": "modalidad",
    "precio_centimos": "precio",
    "variantes": "variantes",
    "orden": "orden",
    "se_ofrece": "se ofrece",
}
CAMPO_SENCILLO = re.compile(r"[a-z][a-z0-9_]{0,39}")
ETIQUETAS_PUBLICACION = {
    "tipo": "tipo de publicación",
    "titulo": "título",
    "fecha": "fecha",
    "ejercicio": "ejercicio",
    "categoria": "categoría",
    "extracto": "extracto",
    "cuerpo": "texto",
    "adjunto_id": "archivo PDF",
    "foto_id": "foto",
    "foto_alt": "descripción de la foto",
    "partidas": "conceptos",
    "concepto": "concepto",
    "importe_centimos": "importe",
    "confirma_audiencia": "confirmación de la audiencia",
}
ETIQUETAS_POR_RUTA = {
    "/api/admin/entidades/": {"image": "logotipo", "url": "web de la entidad"},
    "/api/area/": ETIQUETAS_AREA,
    "/api/admin/area/": ETIQUETAS_AREA,
    "/api/area/rutas": {"descripcion": "descripción del recorrido"},
    "/api/admin/area/rutas": {"descripcion": "descripción del recorrido"},
    # Feature 018: el contacto es el de la empresa, y el código, el que presenta el socio.
    "/api/admin/area/empresas": {
        "entidad_id": "colaborador",
        "logo": "logotipo",
        "web": "enlace web",
        "publicada_web": "logotipo en la web pública",
        "version_web": "versión",
        "direccion": "dirección",
        "correo": "correo de contacto",
        "telefono": "teléfono de contacto",
        "orden": "orden",
        "habilitada": "habilitada en el área",
        "archivada": "archivada",
    },
    "/api/admin/area/ventajas": {
        "empresa": "empresa",
        "empresa_id": "empresa",
        "titulo": "título",
        "tipo_beneficio": "tipo de beneficio",
        "valor": "beneficio",
        "condiciones": "condiciones",
        "ambito": "dónde se aplica",
        "imagen": "imagen",
        "modalidad": "modalidad",
        "desde": "primer día",
        "hasta": "último día",
        "orden": "orden",
        "publicada": "publicada",
    },
    # Feature 022: campañas, artículos y pedidos.
    "/api/admin/area/campanas": {
        "inicio": "inicio del plazo",
        "fin": "fin del plazo",
        "recogida": "lugar y modo de recogida",
        "recogida_fechas": "fechas de recogida",
        "condiciones": "condiciones",
        "fabricacion": "encarga fabricación",
        **ETIQUETAS_ARTICULO,
    },
    "/api/admin/area/articulos": ETIQUETAS_ARTICULO,
    "/api/admin/area/pedidos": {"campana": "campaña", "articulo": "artículo"},
    "/api/area/yo/pedidos": {
        "articulo_id": "artículo",
        "variante": "variante",
        "condiciones_version": "condiciones",
    },
    # Feature 023: boletín, documentos y resúmenes de la asociación.
    "/api/area/asociacion": ETIQUETAS_PUBLICACION,
    "/api/admin/area/publicaciones": ETIQUETAS_PUBLICACION,
    # Feature 024: envíos masivos de correo.
    "/api/admin/area/envios": {
        "asunto": "asunto",
        "cuerpo": "texto",
        "categoria": "tipo de envío",
        "audiencia": "destinatarios",
        "plan_id": "modalidad",
        "publicacion_id": "publicación enlazada",
        "cuando": "fecha y hora",
        "destinatarios": "número de destinatarios",
        "correo": "dirección de la prueba",
    },
    # Feature 019: ese texto lo lee quien envió la solicitud.
    "/api/admin/area/vinculos": {"motivo": "texto para el solicitante"},
}


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    # Feature 014 (research R10): el código del carnet nunca llega al registro de acceso.
    registros.instalar()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # La semilla se valida al arrancar: si no es válida, el servicio no arranca.
        app.state.contenido = cargar_contenido()
        yield
        app.state.engine.dispose()

    docs = settings.es_desarrollo
    app = FastAPI(
        title="Trail Peñasagra API",
        version="0.1.0",
        docs_url="/api/docs" if docs else None,
        openapi_url="/api/openapi.json" if docs else None,
        redoc_url=None,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.engine = crear_engine(settings.database_url, settings.db_connect_timeout)
    app.state.almacenamiento = crear_almacenamiento(settings)

    @app.middleware("http")
    async def cabeceras_seguras(request: Request, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        return response

    @app.exception_handler(StarletteHTTPException)
    async def error_http(_: Request, exc: HTTPException) -> JSONResponse:
        # Formato de error que ya consume el frontend: {"error": "..."}
        detalle = exc.detail if isinstance(exc.detail, str) else "Error"
        # Errores genéricos de Starlette (frase estándar en inglés) en español (feature 011).
        detalle = GENERICOS.get((exc.status_code, detalle), detalle)
        return JSONResponse({"error": detalle}, status_code=exc.status_code, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def error_validacion(request: Request, exc: RequestValidationError) -> JSONResponse:
        # Mensaje claro con el campo afectado, sin detalles internos del esquema (002 FR-021).
        etiquetas = dict(ETIQUETAS)
        for prefijo, propias in ETIQUETAS_POR_RUTA.items():
            if request.url.path.startswith(prefijo):
                etiquetas.update(propias)
        for error in exc.errors():
            # El último nombre: en una lista, `loc` acaba en la posición («días de aviso», 017).
            nombres = [p for p in error.get("loc", ()) if isinstance(p, str)]
            campo = nombres[-1] if nombres else ""
            if campo in etiquetas:
                return JSONResponse(
                    {"error": f"Revisa el campo «{etiquetas[campo]}»."}, status_code=400
                )
            # Feature 015 · FR-003: en el área, un campo no previsto se nombra aunque no tenga
            # etiqueta (solo si es un nombre corto y sencillo; nunca se refleja otra cosa).
            if (
                error.get("type") == "extra_forbidden"
                and request.url.path.startswith("/api/area/")
                and CAMPO_SENCILLO.fullmatch(campo)
            ):
                return JSONResponse({"error": f"Revisa el campo «{campo}»."}, status_code=400)
        return JSONResponse({"error": "Datos no válidos."}, status_code=400)

    @app.exception_handler(Conflicto)
    async def conflicto(_: Request, exc: Conflicto) -> JSONResponse:
        return JSONResponse({"error": exc.mensaje}, status_code=409)

    @app.exception_handler(NoEncontrado)
    async def no_encontrado(_: Request, exc: NoEncontrado) -> JSONResponse:
        return JSONResponse({"error": exc.mensaje}, status_code=404)

    @app.exception_handler(OperationalError)
    async def base_no_disponible(_: Request, __: OperationalError) -> JSONResponse:
        return JSONResponse(
            {"error": "El servicio no está disponible. Inténtalo más tarde."}, status_code=503
        )

    @app.exception_handler(DataError)
    async def dato_no_admitido(_: Request, __: DataError) -> JSONResponse:
        # El carácter nulo, sobre todo: PostgreSQL no lo guarda (025, revisión de seguridad).
        return JSONResponse(
            {"error": "Revisa los datos: hay algún carácter que no se puede guardar."},
            status_code=400,
        )

    @app.exception_handler(AlmacenamientoNoDisponible)
    async def almacenamiento_no_disponible(
        _: Request, __: AlmacenamientoNoDisponible
    ) -> JSONResponse:
        return JSONResponse(
            {"error": "No se ha podido guardar el archivo. Inténtalo más tarde."}, status_code=503
        )

    @app.exception_handler(MultiPartException)
    async def multipart_no_valido(_: Request, __: MultiPartException) -> JSONResponse:
        return JSONResponse({"error": "Selecciona un archivo."}, status_code=400)

    app.include_router(salud.router)
    app.include_router(contenido.router)
    app.include_router(sesion.router)
    app.include_router(archivos.router)
    app.include_router(media.router)
    app.include_router(meta.router)
    app.include_router(admin_evento.router)
    app.include_router(admin_carreras.router)
    app.include_router(admin_inscripciones.router)
    app.include_router(admin_clasificaciones.router)
    app.include_router(admin_noticias.router)
    app.include_router(admin_albumes.router)
    app.include_router(admin_entidades.router)
    app.include_router(admin_reglamento.router)
    app.include_router(admin_contacto.router)
    app.include_router(clasificaciones.router)
    app.include_router(area_cuenta.router)
    app.include_router(admin_area_cuentas.router)
    # Feature 014 (research R17): membresía, carnet, verificador, socios y planes.
    app.include_router(area_membresia.router)
    app.include_router(area_verificar.router)
    app.include_router(admin_area_socios.router)
    app.include_router(admin_area_planes.router)
    # Feature 015 (research R6, R15 y R16): pagos de la cuota, avisos de Stripe y panel.
    app.include_router(area_pagos.router)
    app.include_router(stripe_webhook.router)
    app.include_router(admin_area_pagos.router)
    # Feature 017: avisos, ajustes y plantillas del panel.
    app.include_router(admin_area_avisos.router)
    # Feature 018: ventajas del socio y empresas y ventajas del panel.
    app.include_router(area_ventajas.router)
    app.include_router(admin_area_ventajas.router)
    app.include_router(area_pasaporte.router)
    app.include_router(admin_area_vinculos.router)
    # Feature 022: artículos exclusivos, campañas y pedidos.
    app.include_router(area_articulos.router)
    app.include_router(admin_area_campanas.router)
    app.include_router(admin_area_pedidos.router)
    # Feature 020: quedadas, organizadores y archivos privados.
    app.include_router(area_quedadas.router)
    app.include_router(area_archivos.router)
    app.include_router(admin_area_quedadas.router)
    # Feature 021: biblioteca de rutas.
    app.include_router(area_rutas.router)
    app.include_router(admin_area_rutas.router)
    # Feature 023: boletín, documentos y transparencia.
    app.include_router(area_asociacion.router)
    app.include_router(admin_area_publicaciones.router)
    app.include_router(admin_area_envios.router)
    # Feature 024: baja de los envíos masivos.
    app.include_router(area_baja.router)
    return app


app = create_app()
