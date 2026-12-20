"""Feature 013 · Conmutador del área, campo `area` del panel y configuración de producción."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from tests.conftest import crear_cliente

URL = "postgresql+psycopg://trail:clave@127.0.0.1:1/trail"
PRODUCCION = {
    "database_url": URL,
    "entorno": "produccion",
    "public_origin": "https://xn--trailpeasagra-okb.com",
}
CORREO_COMPLETO = {
    "correo_transporte": "smtp",
    "smtp_host": "smtp.example.test",
    "smtp_password": "secreto-que-no-se-imprime",
    "correo_remitente": "Trail Peñasagra <no-responder@example.test>",
    "condiciones_version": "2027-01",
}


@pytest.mark.parametrize(("valor", "esperado"), [("si", True), ("no", False)])
def test_session_del_panel_informa_del_area(valor, esperado):
    with crear_cliente(URL, area_activa=valor) as c:
        assert c.get("/api/session").json()["area"] is esperado


def test_produccion_con_area_apagada_no_exige_correo():
    assert Settings(**PRODUCCION).area_encendida is False


@pytest.mark.parametrize("falta", ["smtp_host", "correo_remitente", "condiciones_version"])
def test_produccion_con_area_encendida_exige_correo_y_condiciones(falta):
    ajustes = {**PRODUCCION, **CORREO_COMPLETO, "area_activa": "si"}
    ajustes[falta] = ""
    with pytest.raises(ValidationError) as error:
        Settings(**ajustes)
    texto = str(error.value)
    assert "AREA_ACTIVA=si" in texto
    # El error no muestra los valores de la configuración (contraseñas incluidas).
    assert "secreto-que-no-se-imprime" not in texto and URL not in texto


def test_produccion_con_todo_configurado_arranca():
    s = Settings(**PRODUCCION, **CORREO_COMPLETO, area_activa="si")
    assert s.area_encendida
