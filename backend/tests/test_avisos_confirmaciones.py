"""Feature 017 · US10: toda cuota se confirma por correo y consta como aviso (FR-013; T035)."""

import pytest

from app.services import avisos, correo
from tests.conftest import (
    conceder,
    consultar,
    crear_admin,
    crear_cliente,
    crear_cuenta,
    entrar,
    escribir,
)

BASE = "/api/admin/area"
MANUAL = {
    "plan": "base",
    "origen": "manual",
    "medio": "efectivo",
    "importe_centimos": 2000,
    "motivo": "Cuota de la asamblea",
    "cobrado_el": None,
    "inicio_previsto": None,
}
CORTESIA = {
    "plan": "colaborador",
    "origen": "cortesia",
    "importe_centimos": 0,
    "motivo": "Voluntaria de la organización",
    "inicio_previsto": None,
}
# Nada de esto puede salir en una cuota que registra la asociación (P15).
DE_PAGO_EN_LINEA = ("Hemos recibido el pago", "Mis pagos", "/pagos", "Stripe", "tarjeta")


@pytest.fixture
def panel(base_migrada, avisador):
    """El panel, una cuenta y el `worker` con el reloj en la mano."""
    crear_admin(base_migrada)
    avisador.cuenta = crear_cuenta(base_migrada)
    with crear_cliente(base_migrada) as c:
        assert entrar(c).status_code == 200
        avisador.registrar = lambda datos, cuenta=avisador.cuenta: escribir(
            c, "POST", f"{BASE}/cuentas/{cuenta}/anualidades", json=datos
        )
        avisador.panel = c
        yield avisador


def _enviado(a, ahora=None):
    from datetime import UTC, datetime

    a.enviar(ahora or datetime.now(UTC))
    return a.transporte.enviados[-1]


@pytest.mark.parametrize(
    ("medio", "texto"),
    [
        ("efectivo", "Importe: 20,00 € en efectivo"),
        ("bizum", "Importe: 20,00 € por Bizum"),
        ("transferencia", "Importe: 20,00 € por transferencia"),
    ],
)
def test_la_cuota_manual_dice_el_importe_el_medio_y_quien_la_registro(panel, medio, texto):
    assert panel.registrar({**MANUAL, "medio": medio}).status_code == 201
    [a] = panel.avisos()
    [anualidad] = panel.filas("SELECT id FROM anualidades")
    assert a["clave"] == f"anualidad-{anualidad['id']}-confirmacion"
    assert (a["tipo"], a["estado"], a["pago_id"]) == ("alta", "pendiente", None)
    m = _enviado(panel)
    assert m.asunto == "Ya eres socio de la Asociación Peñasagra"
    assert "La Asociación Peñasagra ha registrado tu alta como socio." in m.texto
    for esperado in (texto, "Número de socio: 0001", "Modalidad: Base", "Vigencia: del "):
        assert esperado in m.texto
    for ausente in DE_PAGO_EN_LINEA:
        assert ausente not in m.texto and ausente not in m.html
    assert panel.avisos()[0]["estado"] == "enviado"


def test_la_segunda_cuota_es_una_renovacion(panel):
    [primera] = panel.registrar(MANUAL).json()["anualidades"]
    r = panel.registrar({**MANUAL, "inicio_previsto": primera["fin"]})
    assert r.status_code == 201, r.text
    assert [a["tipo"] for a in panel.avisos()] == ["alta", "renovacion"]
    _enviado(panel)
    [m] = [m for m in panel.transporte.enviados if m.asunto == "Hemos renovado tu cuota"]
    assert "ha registrado la renovación de tu cuota anual" in m.texto


def test_la_cortesia_no_lleva_importe(panel):
    assert panel.registrar(CORTESIA).status_code == 201
    m = _enviado(panel)
    assert "Es una cortesía de la asociación: no tienes que pagar nada." in m.texto
    assert "€" not in m.texto and "Importe" not in m.texto and "Modalidad: Colaborador" in m.texto
    for ausente in DE_PAGO_EN_LINEA:
        assert ausente not in m.texto


def test_a_una_cuenta_invitada_se_le_dice_que_la_active_antes(panel):
    datos = {"nombre": "Luis", "apellidos": "Gómez", "correo": "luis@example.test"}
    r = escribir(panel.panel, "POST", f"{BASE}/cuentas/invitar", json=datos)
    assert r.status_code == 201, r.text
    [luis] = panel.filas("SELECT id FROM cuentas WHERE correo = 'luis@example.test'")
    assert panel.registrar(MANUAL, luis["id"]).status_code == 201
    m = _enviado(panel)
    assert "aún no has activado tu cuenta" in m.texto and "/recuperar" in m.texto
    assert "Ver mi carnet" not in m.texto


@pytest.mark.parametrize("cambios", [{"plan": "otro"}, {"motivo": " "}, {"importe_centimos": -1}])
def test_un_dato_erroneo_no_deja_ni_anualidad_ni_correo(panel, cambios):
    assert panel.registrar({**MANUAL, **cambios}).status_code == 400
    for tabla in ("anualidades", "avisos", "correos"):
        assert panel.filas(f"SELECT 1 FROM {tabla}") == []  # noqa: S608


def test_un_error_al_guardar_lo_deshace_todo(panel, monkeypatch):
    def falla(*_, **__):
        raise RuntimeError("sin base")

    monkeypatch.setattr(correo, "encolar", falla)
    with pytest.raises(RuntimeError):
        panel.registrar(MANUAL)
    for tabla in ("socios", "anualidades", "avisos", "correos"):
        assert panel.filas(f"SELECT 1 FROM {tabla}") == []  # noqa: S608


def test_confirmar_dos_veces_la_misma_anualidad_no_repite(panel):
    from app.models import Anualidad
    from app.services import membresia

    a = conceder(panel.base, panel.cuenta)
    for _ in range(2):
        panel.en_base(
            lambda db: avisos.confirmar(
                db, db.get_one(Anualidad, a["anualidad_id"]), panel.ajustes, membresia.ahora_utc()
            )
        )
    assert len(panel.avisos()) == len(panel.filas("SELECT 1 FROM correos")) == 1


# ── En línea: el mismo correo que en la 015 y la 016 ─────────────────────────────────────────


def test_el_alta_automatica_se_confirma_con_su_proximo_cargo(caso, avisador):
    caso.activar()
    [a] = avisador.avisos()
    [pago] = caso.pagos()
    assert (a["tipo"], a["pago_id"], a["reenvio"]) == ("alta", pago["id"], False)
    m = _enviado(avisador)
    assert m.asunto == "Ya eres socio de la Asociación Peñasagra"
    for texto in (
        "Hemos recibido el pago de tu cuota anual",
        "Importe pagado: 20,00 €",
        "Ver mis pagos",
        "El próximo cargo será de 20,00 €",
    ):
        assert texto in m.texto


def test_un_aviso_repetido_de_stripe_no_repite_la_confirmacion(caso, avisador):
    caso.renovar(caso.activar())
    factura = caso.pagos()[-1]["stripe_invoice_id"]
    for _ in range(3):
        caso.avisar_objeto("invoice.paid", factura)
    assert [a["tipo"] for a in avisador.avisos()] == ["alta", "renovacion"]
    assert caso.correos() == ["cuota_alta", "cuota_renovacion"]


def test_si_la_cuota_cambia_mientras_paga_no_anuncia_un_cargo_que_no_habra(caso, avisador):
    assert caso.contratar().status_code == 201
    consultar(caso.base, "UPDATE planes_socio SET importe_centimos = 2500 WHERE codigo = 'base'")
    sesion = caso.pasarela.completar_suscripcion(caso.ultima_sesion())
    caso.avisar_sesion(sesion)
    caso.avisar_objeto("invoice.paid", sesion.factura)
    assert [a["tipo"] for a in avisador.avisos()] == ["alta", "cuota_cambiada"]
    _enviado(avisador)
    textos = {m.asunto: m.texto for m in avisador.transporte.enviados}
    assert "próximo cargo" not in textos.pop("Ya eres socio de la Asociación Peñasagra")
    [cambio] = textos.values()
    assert "pasa de 20,00 € a 25,00 €" in cambio
