"""Feature 017 · Textos de los avisos (FR-003, FR-004, FR-007, FR-013 y FR-014)."""

import re

import pytest

from app.correo import plantillas

AREA = "https://ejemplo.test/area-penasagra"
COMUNES = {"nombre": "Ana", "membresia": f"{AREA}/membresia", "area": AREA}
DATOS = {
    "vencimiento": {**COMUNES, "modalidad": "Base", "hasta": "2028-03-09T23:30:00.000Z"},
    "proximo_cargo": {
        **COMUNES,
        "modalidad": "Colaborador",
        "importe_centimos": 3500,
        "proximo_cargo": "2028-03-09T23:30:00.000Z",
    },
    "caducada": {**COMUNES, "modalidad": "Base", "hasta": "2028-03-09T23:30:00.000Z"},
    "cuota_registrada": {
        **COMUNES,
        "alta": True,
        "numero": "0042",
        "modalidad": "Base",
        "desde": "2027-03-09T23:30:00.000Z",
        "hasta": "2028-03-09T23:30:00.000Z",
        "importe_centimos": 2000,
        "medio": "efectivo",
        "carnet": AREA,
        "activar": None,
    },
}


def _mensaje(plantilla: str, **cambios):
    return plantillas.renderizar(plantilla, "ana@example.test", {**DATOS[plantilla], **cambios})


@pytest.mark.parametrize("plantilla", DATOS)
def test_lo_comun_a_todos(plantilla):
    m = _mensaje(plantilla)
    for cuerpo in (m.texto, m.html):
        assert "Hola, Ana:" in cuerpo
        assert "Trail Peñasagra" in cuerpo
        # La fecha, en hora peninsular: a las 23:30 UTC ya es el día 10.
        assert "10/03/2028" in cuerpo and "(hora peninsular)" in cuerpo
        # Solo enlaces al área: ni a Stripe ni con un código (FR-014).
        enlaces = set(re.findall(r"https?://[^\s\"<]+", cuerpo))
        assert enlaces == {AREA, f"{AREA}/membresia"}
        # Un reintento puede salir más tarde: fechas, no cuentas atrás.
        assert not re.search(r"quedan? \d+ días?|mañana|\bhoy\b", cuerpo, re.I)
    assert "stripe" not in (m.asunto + m.texto).lower()


def test_el_nombre_se_escapa():
    m = _mensaje("vencimiento", nombre="<b>Ana</b>")
    assert "<b>Ana</b>" not in m.html and "&lt;b&gt;Ana&lt;/b&gt;" in m.html


def test_fin_de_la_cuota():
    m = _mensaje("vencimiento")
    assert m.asunto == "Tu cuota de socio termina el 10/03/2028"
    assert "modalidad Base" in m.texto
    assert "no se renueva sola" in m.texto
    assert "no pierdes ningún día" in m.texto


# Lo que daría el cargo por hecho (SC-005).
DADO_POR_HECHO = (
    r"hemos cobrado|se ha cobrado (?!nada)|se te ha cobrado|cargo realizado|hemos recibido"
    r"|pagad[oa] con éxito|gracias por tu pago"
)


def test_proximo_cargo_previsto_y_nunca_hecho():
    m = _mensaje("proximo_cargo")
    assert m.asunto == "Próximo cargo de tu cuota de socio: 10/03/2028"
    assert "aún no se ha cobrado nada" in m.texto
    assert "Importe previsto: 35,00 €" in m.texto
    assert "Fecha prevista: 10/03/2028" in m.texto
    assert "cambiar la tarjeta o desactivar la renovación" in m.texto
    assert not re.search(DADO_POR_HECHO, m.asunto + m.texto, re.I)


def test_membresia_caducada():
    m = _mensaje("caducada")
    assert m.asunto == "Tu cuota de socio ha terminado"
    assert "terminó el 10/03/2028" in m.texto
    assert "Tu carnet de socio ya no está activo" in m.texto
    assert "Conservas tu cuenta, tu número de socio" in m.texto
