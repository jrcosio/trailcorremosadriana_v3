"""US2 · Disponibilidad: base accesible y esquema en la última versión de Alembic."""

import time

import pytest

from tests.conftest import aplicar_migraciones, consultar, crear_cliente


def test_disponible_con_esquema_aplicado(cliente):
    r = cliente.get("/api/ready")
    assert r.status_code == 200
    assert r.json() == {"estado": "disponible"}


def test_no_disponible_con_migraciones_pendientes(base_temporal):
    with crear_cliente(base_temporal) as c:
        r = c.get("/api/ready")
    assert r.status_code == 503
    assert r.json() == {"estado": "no_disponible", "motivo": "migraciones_pendientes"}


def test_no_disponible_con_una_revision_anterior_conocida(base_temporal):
    aplicar_migraciones(base_temporal, "0022_envios")
    with crear_cliente(base_temporal) as c:
        assert c.get("/api/ready").json()["motivo"] == "migraciones_pendientes"


@pytest.mark.parametrize("revision", ["0024_de_una_version_posterior", "0099_otra"])
def test_disponible_con_una_base_mas_nueva_que_el_codigo(base_migrada, revision):
    """Feature 025 (R15): tras volver a la versión anterior, la web sigue en marcha."""
    consultar(base_migrada, "UPDATE alembic_version SET version_num = :r", r=revision)
    with crear_cliente(base_migrada) as c:
        r = c.get("/api/ready")
    assert (r.status_code, r.json()) == (200, {"estado": "disponible"})


def test_no_disponible_con_base_inaccesible_sin_exponer_detalles():
    url = "postgresql+psycopg://trail:clave_secreta@127.0.0.1:1/trail"
    with crear_cliente(url) as c:
        r = c.get("/api/ready")
    assert r.status_code == 503
    assert r.json() == {"estado": "no_disponible", "motivo": "base_de_datos_inaccesible"}
    assert "clave_secreta" not in r.text
    assert "127.0.0.1" not in r.text


def test_base_que_no_responde_se_detecta_en_menos_de_5_segundos():
    # Dirección no enrutable: la conexión no se rechaza, expira por timeout (3 s por defecto).
    url = "postgresql+psycopg://trail:clave@10.255.255.1:5432/trail"
    with crear_cliente(url) as c:
        inicio = time.monotonic()
        r = c.get("/api/ready")
        duracion = time.monotonic() - inicio
    assert r.status_code == 503
    assert r.json()["motivo"] == "base_de_datos_inaccesible"
    assert duracion < 5, f"La disponibilidad tardó {duracion:.1f} s"
