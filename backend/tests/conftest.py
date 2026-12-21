"""Infraestructura de pruebas contra PostgreSQL real.

Cada prueba que lo necesita recibe una base de datos temporal (`trail_test_<id>`) creada en el
servidor PostgreSQL de Compose y eliminada al terminar. Nunca se usa SQLite.
"""

import tempfile
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from alembic import command
from app.core.config import Settings, get_settings
from app.main import create_app

RAIZ = Path(__file__).resolve().parents[1]
URL_BASE = get_settings().database_url


def _engine_admin():
    url = make_url(URL_BASE).set(database="postgres")
    return create_engine(url, isolation_level="AUTOCOMMIT")


def aplicar_migraciones(database_url: str, revision: str = "head") -> None:
    cfg = Config(str(RAIZ / "alembic.ini"))
    cfg.attributes["database_url"] = database_url
    command.upgrade(cfg, revision)


@pytest.fixture
def base_temporal() -> Iterator[str]:
    """URL de una base de datos PostgreSQL vacía y exclusiva de la prueba."""
    nombre = f"trail_test_{uuid.uuid4().hex[:12]}"
    engine = _engine_admin()
    with engine.connect() as conn:
        conn.execute(text(f'CREATE DATABASE "{nombre}"'))
    yield make_url(URL_BASE).set(database=nombre).render_as_string(hide_password=False)
    with engine.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{nombre}" WITH (FORCE)'))
    engine.dispose()


@pytest.fixture
def base_migrada(base_temporal: str) -> str:
    aplicar_migraciones(base_temporal)
    return base_temporal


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
