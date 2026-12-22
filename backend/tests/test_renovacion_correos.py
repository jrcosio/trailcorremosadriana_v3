"""Feature 016: los correos de la renovación automática (T015, research R21, FR-017, FR-027)."""

import re

import pytest

from app.correo import plantillas

AREA = "https://ejemplo.test/area-penasagra"
COMUN = {
    "nombre": "Ana",
    "modalidad": "Base",
    "importe_centimos": 2000,
    "membresia": f"{AREA}/membresia",
}
# 23:30 UTC del 31 de diciembre: en hora peninsular ya es 1 de enero.
FIN = "2027-12-31T23:30:00Z"
DATOS = {
    "renovacion_activada": {**COMUN, "proximo_cargo": FIN},
    "renovacion_cancelada": {**COMUN, "motivo": "persona", "hasta": FIN},
    "cuota_cambiada": {
        **COMUN,
        "importe_anterior_centimos": 2000,
        "importe_centimos": 2500,
        "hasta": FIN,
    },
    "cobro_fallido": {**COMUN, "proximo_intento": FIN},
}


def _correo(plantilla: str, **cambios) -> plantillas.Mensaje:
    return plantillas.renderizar(plantilla, "a@example.test", {**DATOS[plantilla], **cambios})


@pytest.mark.parametrize("plantilla", DATOS)
def test_enlaces_solo_al_area_y_sin_datos_de_stripe(plantilla):
    m = _correo(plantilla)
    enlaces = re.findall(r"https?://[^\s\"<]+", m.texto + m.html)
    assert enlaces and all(e.startswith(AREA) for e in enlaces)
    for ausente in ("Stripe", "stripe", "sub_", "cus_", "in_", "pi_"):
        assert ausente not in m.texto and ausente not in m.html
    assert "Hola, Ana:" in m.texto
    assert "01/01/2028" in m.texto and "31/12/2027" not in m.texto
    hostil = _correo(plantilla, nombre="<b>Ana</b>")
    assert "<b>Ana</b>" not in hostil.html


def test_activada_dice_importe_fecha_y_que_hoy_no_se_cobra():
    m = _correo("renovacion_activada")
    assert m.asunto == "Has activado la renovación automática de tu cuota"
    for texto in ("Hoy no se ha cobrado nada", "cargo anual: 20,00 €", "Próximo cargo: 01/01/2028"):
        assert texto in m.texto


@pytest.mark.parametrize("motivo", plantillas.DESACTIVADA_POR)
def test_desactivada_dice_el_motivo_y_que_se_conserva(motivo):
    m = _correo("renovacion_cancelada", motivo=motivo)
    assert plantillas.DESACTIVADA_POR[motivo] in m.texto
    assert "No se te hará ningún cargo más" in m.texto and "se conserva" in m.texto
    # A quien está suspendido no se le invita a renovar: no podría.
    assert ("renovar cuando quieras" in m.texto) == (motivo != "suspension")


def test_desactivada_sin_anualidad_ni_motivo_conocido():
    m = _correo("renovacion_cancelada", motivo="otro", hasta=None)
    assert plantillas.DESACTIVADA in m.texto and "se conserva" not in m.texto


def test_la_cuota_cambia_y_hay_que_aceptarla_como_la_primera_vez():
    m = _correo("cuota_cambiada")
    assert "pasa de 20,00 € a 25,00 €" in m.texto
    assert "sin que aceptes el importe nuevo" in m.texto and "como la primera vez" in m.texto


def test_el_cobro_fallido_dice_cuando_se_reintenta():
    assert "Se volverá a intentar el 01/01/2028" in _correo("cobro_fallido").texto
    assert "No hay más intentos" in _correo("cobro_fallido", proximo_intento=None).texto


@pytest.mark.parametrize("plantilla", ["cuota_alta", "cuota_renovacion"])
def test_la_confirmacion_anuncia_el_proximo_cargo_solo_si_lo_hay(plantilla):
    datos = {
        "nombre": "Ana",
        "numero": "0042",
        "modalidad": "Base",
        "hasta": FIN,
        "importe_centimos": 2000,
        "carnet": f"{AREA}",
        "pagos": f"{AREA}/pagos",
        "membresia": f"{AREA}/membresia",
        "proximo_cargo": FIN,
        "proximo_importe_centimos": 2000,
    }
    m = plantillas.renderizar(plantilla, "a@example.test", datos)
    assert "El próximo cargo será de 20,00 €, el 01/01/2028" in m.texto
    assert f"{AREA}/membresia" in m.texto
    m = plantillas.renderizar(plantilla, "a@example.test", {**datos, "proximo_cargo": None})
    assert "próximo cargo" not in m.texto
