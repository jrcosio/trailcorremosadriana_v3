"""Feature 014 · El código del carnet no llega al registro de acceso (T016, research R10)."""

import logging

from app.core import registros
from app.core.registros import OcultarTokens

TOKEN = "AbCdEfGhIjKlMnOpQrStUvWxYz0123456789_-abcde"
assert len(TOKEN) == 43


def _linea(ruta: str) -> str:
    """Línea con el formato del registro de acceso de uvicorn, pasada por el filtro."""
    registro = logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        __file__,
        1,
        '%s - "%s %s HTTP/%s" %d',
        ("203.0.113.5:50000", "GET", ruta, "1.1", 200),
        None,
    )
    assert OcultarTokens().filter(registro) is True
    return registro.getMessage()


def test_oculta_el_token_de_la_api_y_de_la_pagina():
    api = _linea(f"/api/area/verificar/{TOKEN}")
    assert TOKEN not in api
    assert '"GET /api/area/verificar/… HTTP/1.1" 200' in api
    pagina = _linea(f"/verificar/{TOKEN}?x=1")
    assert TOKEN not in pagina and "/verificar/…" in pagina


def test_no_cambia_otras_rutas():
    for ruta in ("/api/area/correo/verificar", "/api/area/yo", "/area-penasagra/verificacion"):
        assert ruta in _linea(ruta)


def test_oculta_lo_que_se_busca_en_el_panel():
    """Feature 017 (FR-042): se busca por nombre o por correo."""
    for ruta in (
        "/api/admin/area/avisos?q=ana%40example.test&estado=fallido",
        "/api/admin/area/socios?estado=activa&q=Ana+Prueba",
    ):
        linea = _linea(ruta)
        assert "ana" not in linea.lower() and "q=…" in linea
        assert "estado=" in linea and '" 200' in linea
    # Solo el parámetro `q`, y no otro que acabe igual.
    assert "faq=1" in _linea("/api/content?faq=1")


def test_el_filtro_se_instala_una_vez_en_el_registro_de_uvicorn():
    acceso = logging.getLogger("uvicorn.access")
    registros.instalar()
    registros.instalar()
    assert sum(isinstance(f, OcultarTokens) for f in acceso.filters) == 1


def test_create_app_lo_instala(tmp_path):
    from app.core.config import Settings
    from app.main import create_app

    acceso = logging.getLogger("uvicorn.access")
    for f in list(acceso.filters):
        acceso.removeFilter(f)
    create_app(
        Settings(database_url="postgresql+psycopg://x:y@127.0.0.1:1/z", media_dir=str(tmp_path))
    )
    assert any(isinstance(f, OcultarTokens) for f in acceso.filters)
