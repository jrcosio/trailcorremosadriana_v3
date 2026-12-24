"""Infraestructura de pruebas contra PostgreSQL real.

Cada prueba que lo necesita recibe una base de datos temporal (`trail_test_<id>`) creada en el
servidor PostgreSQL de Compose y eliminada al terminar. Nunca se usa SQLite.
"""

import tempfile
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from alembic import command
from app.core.config import Settings, get_settings
from app.main import create_app
from tests.pasarela_simulada import CLAVE_PRUEBAS, SECRETO_AVISOS_PRUEBAS, PasarelaSimulada

RAIZ = Path(__file__).resolve().parents[1]
URL_BASE = get_settings().database_url


def _engine_admin():
    url = make_url(URL_BASE).set(database="postgres")
    return create_engine(url, isolation_level="AUTOCOMMIT")


def aplicar_migraciones(database_url: str, revision: str = "head") -> None:
    cfg = Config(str(RAIZ / "alembic.ini"))
    cfg.attributes["database_url"] = database_url
    command.upgrade(cfg, revision)


@contextmanager
def base_nueva() -> Iterator[str]:
    """URL de una base de datos PostgreSQL vacía, que se borra al terminar."""
    nombre = f"trail_test_{uuid.uuid4().hex[:12]}"
    engine = _engine_admin()
    with engine.connect() as conn:
        conn.execute(text(f'CREATE DATABASE "{nombre}"'))
    yield make_url(URL_BASE).set(database=nombre).render_as_string(hide_password=False)
    with engine.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{nombre}" WITH (FORCE)'))
    engine.dispose()


@pytest.fixture
def base_temporal() -> Iterator[str]:
    """Una base vacía y exclusiva de la prueba."""
    with base_nueva() as url:
        yield url


# Feature 025 (R6): las pruebas de cada módulo lo dan por abierto. Cómo nacen y qué cambia con cada
# estado lo comprueban `test_modulos_migracion.py` y `test_modulos.py`.
ABRIR_MODULOS = (
    "UPDATE ajustes_area SET entrenamientos_estado = 'abierto', articulos_estado = 'abierto',"
    " asociacion_estado = 'abierto'"
)


def preparar(database_url: str) -> str:
    aplicar_migraciones(database_url)
    consultar(database_url, ABRIR_MODULOS)
    return database_url


@pytest.fixture
def base_migrada(base_temporal: str) -> str:
    return preparar(base_temporal)


ORIGEN = "http://localhost:8080"
PASSWORD = "clave-de-prueba-segura"


def crear_cliente(database_url: str, ip: str = "203.0.113.10", **ajustes) -> TestClient:
    """Cliente de pruebas con Origin permitido por defecto y una IP de cliente concreta."""
    ajustes.setdefault("public_origin", ORIGEN)
    # httpx no envía cookies Secure por HTTP; las pruebas de atributos lo activan explícitamente.
    ajustes.setdefault("cookie_secure", False)
    # Cada cliente usa un almacenamiento local propio salvo que se indique otro.
    ajustes.setdefault("media_dir", tempfile.mkdtemp(prefix="media-pruebas-"))
    # Área Peñasagra (feature 013): encendida, con la cola en memoria (la API solo encola).
    ajustes.setdefault("area_activa", "si")
    ajustes.setdefault("correo_transporte", "memoria")
    app = create_app(Settings(database_url=database_url, **ajustes))
    return TestClient(app, base_url=ORIGEN, client=(ip, 50000), headers={"Origin": ORIGEN})


def crear_admin(database_url: str, usuario: str = "admin", password: str = PASSWORD) -> None:
    """Crea un administrador directamente con el servicio (como haría el comando de operador)."""
    from sqlalchemy.orm import Session

    from app.services import administradores

    engine = create_engine(database_url)
    with Session(engine) as db:
        administradores.crear(db, usuario, password)
    engine.dispose()


def entrar(cliente: TestClient, usuario: str = "admin", password: str = PASSWORD):
    return cliente.post("/api/login", json={"username": usuario, "password": password})


def csrf(cliente: TestClient) -> str:
    return cliente.cookies.get("penasagra_csrf") or ""


def consultar(database_url: str, sql: str, **params):
    engine = create_engine(database_url)
    with engine.begin() as conn:
        resultado = conn.execute(text(sql), params)
        filas = resultado.all() if resultado.returns_rows else []
    engine.dispose()
    return filas


@pytest.fixture
def cliente(base_migrada: str) -> Iterator[TestClient]:
    with crear_cliente(base_migrada) as c:
        yield c


@pytest.fixture
def base_con_admin(base_migrada: str) -> str:
    crear_admin(base_migrada)
    return base_migrada


@pytest.fixture
def cliente_admin(base_con_admin: str) -> Iterator[TestClient]:
    """Cliente con una sesión de administrador ya iniciada."""
    with crear_cliente(base_con_admin) as c:
        r = entrar(c)
        assert r.status_code == 200, r.text
        yield c


# --- Archivos de prueba (bytes mínimos con la firma de cada tipo) ---
JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00" + b"\x00" * 64 + b"\xff\xd9"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + b"\x00" * 64
WEBP = b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"\x00" * 64
PDF = b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n1 0 obj\n<<>>\nendobj\ntrailer<<>>\n%%EOF\n"
GPX = (
    b'<?xml version="1.0" encoding="UTF-8"?>\n'
    b'<gpx version="1.1" creator="prueba" xmlns="http://www.topografix.com/GPX/1/1">'
    b'<trk><name>Ruta</name><trkseg><trkpt lat="43.2" lon="-4.5"/></trkseg></trk></gpx>'
)


def subir(cliente: TestClient, datos: bytes, nombre: str = "archivo.bin", **extra):
    """Sube un archivo con sesión y CSRF del cliente."""
    return cliente.post(
        "/api/upload",
        files={"file": (nombre, datos, "application/octet-stream")},
        headers={"X-CSRF-Token": csrf(cliente)},
        **extra,
    )


def importar_datos(database_url: str) -> None:
    """Importa los datos aprobados (ediciones y pruebas) en la base de pruebas."""
    from sqlalchemy.orm import Session

    from app.services import importacion

    engine = create_engine(database_url)
    with Session(engine) as db:
        importacion.importar(db)
    engine.dispose()


@pytest.fixture
def base_importada(base_con_admin: str) -> str:
    importar_datos(base_con_admin)
    return base_con_admin


@pytest.fixture
def admin_importado(base_importada: str) -> Iterator[TestClient]:
    with crear_cliente(base_importada) as c:
        assert entrar(c).status_code == 200
        yield c


def escribir(cliente: TestClient, metodo: str, ruta: str, **kw):
    """Escritura autenticada con CSRF del cliente."""
    cabeceras = {"X-CSRF-Token": csrf(cliente), **kw.pop("headers", {})}
    return cliente.request(metodo, ruta, headers=cabeceras, **kw)


# --- Área Peñasagra (feature 013, research R25) ---
PASSWORD_CUENTA = "clave-corredor-segura"
CORREO_CUENTA = "ana@example.test"


def crear_cuenta(
    database_url: str,
    correo: str = CORREO_CUENTA,
    password: str = PASSWORD_CUENTA,
    nombre: str = "Ana",
    apellidos: str = "Prueba Peñasagra",
    verificada: bool = True,
    estado: str = "activa",
) -> int:
    """Crea una cuenta de corredor directamente en la base y devuelve su id."""
    from datetime import UTC, datetime

    from sqlalchemy.orm import Session

    from app.core.seguridad import hash_password
    from app.models import Cuenta

    ahora = datetime.now(UTC)
    engine = create_engine(database_url)
    with Session(engine) as db:
        cuenta = Cuenta(
            correo=correo,
            hash_password=hash_password(password),
            nombre=nombre,
            apellidos=apellidos,
            condiciones_version="pendiente",
            correo_verificado_en=ahora if verificada else None,
            estado=estado,
            suspendida_en=ahora if estado == "suspendida" else None,
        )
        db.add(cuenta)
        db.commit()
        cuenta_id = cuenta.id
    engine.dispose()
    return cuenta_id


def entrar_cuenta(
    cliente: TestClient, correo: str = CORREO_CUENTA, password: str = PASSWORD_CUENTA
):
    return cliente.post("/api/area/sesion", json={"correo": correo, "password": password})


def csrf_cuenta(cliente: TestClient) -> str:
    return cliente.cookies.get("penasagra_socio_csrf") or ""


def escribir_cuenta(cliente: TestClient, metodo: str, ruta: str, **kw):
    """Escritura del corredor con el CSRF de su cookie."""
    cabeceras = {"X-CSRF-Token": csrf_cuenta(cliente), **kw.pop("headers", {})}
    return cliente.request(metodo, ruta, headers=cabeceras, **kw)


def correos_encolados(database_url: str, plantilla: str | None = None) -> list[dict]:
    """Filas de la cola (más antiguas primero), opcionalmente de una plantilla."""
    filtro = "WHERE plantilla = :plantilla" if plantilla else ""
    filas = consultar(
        database_url,
        "SELECT id, destinatario, plantilla, datos, estado, cuenta_id FROM correos "
        f"{filtro} ORDER BY id",
        plantilla=plantilla,
    )
    return [dict(f._mapping) for f in filas]


def token_de(fila: dict) -> str:
    """Token del enlace guardado en los datos de un correo encolado."""
    from urllib.parse import parse_qs, urlsplit

    return parse_qs(urlsplit(fila["datos"]["enlace"]).query)["token"][0]


@pytest.fixture
def base_con_cuenta(base_migrada: str) -> str:
    crear_cuenta(base_migrada)
    return base_migrada


@pytest.fixture
def cliente_cuenta(base_con_cuenta: str) -> Iterator[TestClient]:
    """Cliente con la sesión de corredor de una cuenta verificada ya iniciada."""
    with crear_cliente(base_con_cuenta, ip="203.0.113.20") as c:
        r = entrar_cuenta(c)
        assert r.status_code == 200, r.text
        yield c


# ── Membresía y carnet (feature 014) ───────────────────────────────────────────────────────


def secreto_de_pruebas(database_url: str) -> str:
    """La clave del carnet que usa `crear_cliente` (la de desarrollo si no hay otra)."""
    return Settings(database_url=database_url).secreto_carnet


def conceder(
    database_url: str,
    cuenta_id: int,
    *,
    plan: str = "base",
    origen: str = "cortesia",
    ahora=None,
    **kw,
) -> dict:
    """Concede una anualidad con `membresia.conceder_anualidad` en una sesión propia.

    Por defecto, de cortesía y sin comprobar el inicio previsto. Devuelve los identificadores
    del socio y de la anualidad, el número y el periodo.
    """
    from sqlalchemy.orm import Session

    from app.services import membresia

    kw.setdefault("motivo", "Anualidad de prueba")
    kw.setdefault("importe_centimos", 0 if origen == "cortesia" else 2000)
    if origen == "manual":
        kw.setdefault("medio", "efectivo")
    kw.setdefault("secreto", secreto_de_pruebas(database_url))
    engine = create_engine(database_url)
    with Session(engine) as db:
        anualidad = membresia.conceder_anualidad(
            db, cuenta_id, plan=plan, origen=origen, ahora=ahora, **kw
        )
        db.commit()
        datos = {
            "cuenta_id": cuenta_id,
            "socio_id": anualidad.socio_id,
            "anualidad_id": anualidad.id,
            "numero": db.scalar(
                text("SELECT numero FROM socios WHERE id = :id"), {"id": anualidad.socio_id}
            ),
            "inicio": anualidad.inicio,
            "fin": anualidad.fin,
        }
    engine.dispose()
    return datos


def socio_vigente(database_url: str, correo: str = CORREO_CUENTA, **kw) -> dict:
    """Crea una cuenta verificada (con `crear_cuenta`) y le concede una anualidad vigente."""
    datos_cuenta = {k: kw.pop(k) for k in ("password", "nombre", "apellidos") if k in kw}
    cuenta_id = crear_cuenta(database_url, correo=correo, **datos_cuenta)
    return conceder(database_url, cuenta_id, **kw)


def token_carnet(database_url: str, socio_id: int, secreto: str | None = None) -> str:
    """Token del carnet vigente del socio, derivado como lo deriva el servidor (research R8)."""
    from app.services.carnets import derivar_token

    filas = consultar(
        database_url,
        "SELECT id FROM carnets WHERE socio_id = :s AND revocado_en IS NULL",
        s=socio_id,
    )
    return derivar_token(secreto or secreto_de_pruebas(database_url), filas[0].id)


# ── Pagos con Stripe (feature 015, research R2 y R23) ──────────────────────────────────────


def firmar_aviso(cuerpo: bytes, secreto: str = SECRETO_AVISOS_PRUEBAS, t: int | None = None) -> str:
    """Cabecera `Stripe-Signature` como la calcula Stripe.

    `t=…,v1=HMAC-SHA256(secreto, "t.cuerpo")`; con `t` se fija la marca de tiempo.
    """
    import hashlib
    import hmac
    import time

    marca = int(time.time()) if t is None else t
    firma = hmac.new(secreto.encode(), f"{marca}.".encode() + cuerpo, hashlib.sha256).hexdigest()
    return f"t={marca},v1={firma}"


def aviso_sesion(
    tipo: str, sesion, *, id: str | None = None, livemode: bool = False, **campos
) -> bytes:
    """Cuerpo de un evento de Checkout como lo envía Stripe, a partir de una `SesionPago`."""
    import json

    objeto = {
        "id": sesion.id,
        "object": "checkout.session",
        "status": sesion.estado,
        "payment_status": sesion.estado_cobro,
        "amount_total": sesion.importe_centimos,
        "currency": sesion.moneda,
        "customer": sesion.cliente,
        "client_reference_id": sesion.referencia,
        "metadata": dict(sesion.metadatos),
        "livemode": livemode,
        "payment_intent": sesion.payment_intent,
        "expires_at": int(sesion.expira_en.timestamp()) if sesion.expira_en else None,
        "url": sesion.url,
        "mode": sesion.modo,
        "subscription": sesion.suscripcion,
        "invoice": sesion.factura,
    }
    objeto.update(campos)
    evento = {
        "id": id or f"evt_test_{uuid.uuid4().hex[:16]}",
        "object": "event",
        "api_version": "2026-12-16.endive",
        "created": 1_700_000_000,
        "livemode": livemode,
        "type": tipo,
        "data": {"object": objeto},
    }
    return json.dumps(evento).encode()


def cliente_pagos(database_url: str, pasarela: PasarelaSimulada, **ajustes) -> TestClient:
    """Cliente con los pagos activos y configurados, y el doble en lugar de Stripe."""
    from pydantic import SecretStr

    from app.pagos import obtener_pasarela

    ajustes.setdefault("pagos_activos", "si")
    ajustes.setdefault("stripe_secret_key", SecretStr(CLAVE_PRUEBAS))
    ajustes.setdefault("stripe_webhook_secret", SecretStr(SECRETO_AVISOS_PRUEBAS))
    cliente = crear_cliente(database_url, **ajustes)
    cliente.app.dependency_overrides[obtener_pasarela] = lambda: pasarela
    return cliente


def preparar_rutas(cliente: TestClient, metodo: str, ruta: str, esperado: int, **kw) -> None:
    """Una petición sin efectos por la misma ruta, antes de lanzar peticiones a la vez.

    FastAPI prepara cada router incluido en la primera petición que lo recorre. Los routers son
    del módulo y los comparten todas las aplicaciones de las pruebas, así que varias aplicaciones
    nuevas con su primera petición a la vez preparan en paralelo los mismos adaptadores de
    Pydantic, que entonces avisan a veces sin motivo (`UnsupportedFieldAttributeWarning`). En
    producción hay una sola aplicación y cada router lo prepara una vez, con su cerrojo.
    """
    assert cliente.request(metodo, ruta, **kw).status_code == esperado


def plan_con_precio(
    database_url: str,
    codigo: str = "base",
    importe: int = 2000,
    price: str | None = None,
) -> str:
    """Fija el importe y el precio único de un plan por SQL y devuelve el precio."""
    precio = price or f"price_pruebas{codigo}"
    consultar(
        database_url,
        "UPDATE planes_socio SET importe_centimos = :i, stripe_price_unico = :p WHERE codigo = :c",
        i=importe,
        p=precio,
        c=codigo,
    )
    return precio


def pago_pendiente(
    database_url: str,
    cuenta_id: int,
    *,
    plan: str = "base",
    con_sesion: bool = True,
    estado: str = "pendiente",
    finalidad: str = "cuota_alta",
    importe: int = 2000,
    **kw,
) -> tuple[int, str | None]:
    """Inserta un pago de cuota por SQL y devuelve su id y su sesión (`cs_…`) si la tiene."""
    sesion = f"cs_test_sembrado_{uuid.uuid4().hex[:12]}" if con_sesion else None
    columnas = {
        "cuenta_id": cuenta_id,
        "finalidad": finalidad,
        "renovacion": "manual",
        "importe_centimos": importe,
        "estado": estado,
        "modo_real": False,
        "stripe_price_id": f"price_pruebas{plan}",
        "stripe_checkout_id": sesion,
        "checkout_url": f"https://checkout.stripe.com/c/pay/{sesion}" if sesion else None,
        "clave_idempotencia": f"pago-{uuid.uuid4().hex}",
        **kw,
    }
    nombres = ", ".join(columnas)
    valores = ", ".join(f":{c}" for c in columnas)
    [(pago_id,)] = consultar(
        database_url,
        f"INSERT INTO pagos (plan_id, {nombres}) "
        f"SELECT id, {valores} FROM planes_socio WHERE codigo = :plan RETURNING id",
        plan=plan,
        **columnas,
    )
    return pago_id, sesion


# ── Renovación automática (feature 016, research R23) ──────────────────────────────────────


def aviso_objeto(
    tipo: str, objeto_id: str, *, id: str | None = None, livemode: bool = False, **campos
) -> bytes:
    """Cuerpo de un aviso de factura, suscripción, reembolso o disputa.

    Solo lleva el tipo y los identificadores: es lo único que se usa de él (research R5).
    """
    import json

    evento = {
        "id": id or f"evt_test_{uuid.uuid4().hex[:16]}",
        "object": "event",
        "api_version": "2026-12-16.endive",
        "created": 1_700_000_000,
        "livemode": livemode,
        "type": tipo,
        "data": {"object": {"id": objeto_id, "object": tipo.rsplit(".", 1)[0], **campos}},
    }
    return json.dumps(evento).encode()


def enviar_aviso(cliente: TestClient, cuerpo: bytes):
    """Entrega un aviso firmado, como Stripe."""
    return cliente.post(
        "/api/stripe/webhook", content=cuerpo, headers={"Stripe-Signature": firmar_aviso(cuerpo)}
    )


def plan_automatico(
    database_url: str,
    pasarela: PasarelaSimulada | None = None,
    codigo: str = "base",
    importe: int = 2000,
) -> str:
    """Deja el plan con sus dos precios y la renovación automática; devuelve el recurrente."""
    unico = plan_con_precio(database_url, codigo, importe)
    precio = f"price_anual{codigo}"
    consultar(
        database_url,
        "UPDATE planes_socio SET renovacion_automatica = true, stripe_price_recurrente = :p "
        "WHERE codigo = :c",
        p=precio,
        c=codigo,
    )
    if pasarela is not None:
        pasarela.precio(unico, importe)
        pasarela.precio_anual(precio, importe)
    return precio


@pytest.fixture
def caso(base_migrada: str):
    """Una persona con sesión, los dos planes con renovación automática y el doble de Stripe."""
    from tests.automatica import Caso

    c = Caso(base_migrada)
    yield c
    c.cerrar()


# ── Avisos de la cuota (feature 017, research R18) ─────────────────────────────────────────


@pytest.fixture
def puesto(base_con_admin: str):
    """Campañas, socios, panel y Stripe simulado de la feature 022 (`tests/encargos.py`)."""
    from tests.encargos import Puesto

    p = Puesto(base_con_admin)
    yield p
    p.cerrar_clientes()


@pytest.fixture
def avisador(base_migrada: str):
    """La tarea de cada hora y el `worker`, con el reloj en la mano."""
    from tests.avisador import Avisador

    a = Avisador(base_migrada)
    yield a
    a.cerrar()
