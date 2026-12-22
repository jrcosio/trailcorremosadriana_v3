"""Feature 016 · US4: el portal de Stripe y el regreso (T034, research R12 y R14)."""

import logging
from datetime import UTC, datetime, timedelta

import pytest

from app.pagos.pasarela import PasarelaCaida
from tests.automatica import CHECKOUT, MANUAL, PORTAL, Caso
from tests.conftest import cliente_pagos, consultar, crear_cuenta, entrar_cuenta, escribir_cuenta

NO_DISPONIBLE = "Ahora no se puede abrir la gestión del método de pago. Inténtalo más tarde."


@pytest.fixture
def registros(caplog, monkeypatch):
    """Alembic desactiva los registros existentes al migrar: aquí hay que poder leerlos."""
    for nombre, registro in logging.root.manager.loggerDict.items():
        if isinstance(registro, logging.Logger) and nombre.startswith("app"):
            monkeypatch.setattr(registro, "disabled", False)
    caplog.set_level(logging.DEBUG)
    return caplog


def test_abre_el_portal_del_propio_cliente(caso: Caso, registros):
    sus = caso.activar()
    r = caso.post(PORTAL)
    assert r.status_code == 200, r.text
    url = r.json()["portal_url"]
    assert url.startswith("https://billing.stripe.com/")
    [llamada] = caso.pasarela.llamadas_a("abrir_portal")
    assert llamada["cliente"] == caso.pasarela.suscripciones[sus].cliente
    assert llamada["url_vuelta"].endswith("/area-penasagra/membresia?actualizar=1")
    # La dirección da acceso a quien la tenga: ni caché, ni registro, ni base (FR-025).
    assert r.headers["Cache-Control"] == "no-store"
    assert url not in registros.text
    for tabla in ("suscripciones", "pagos", "cuentas", "auditoria"):
        assert url not in str(caso.filas(f"SELECT * FROM {tabla}"))


@pytest.mark.parametrize("opcion", ["cambiar de plan", "pausar", "cancelar al instante"])
def test_un_portal_mal_configurado_no_se_ofrece(caso: Caso, registros, opcion):
    caso.activar()
    caso.pasarela.portal_no_admitido = (opcion,)
    r = caso.post(PORTAL)
    assert (r.status_code, r.json()) == (503, {"error": NO_DISPONIBLE})
    assert opcion in registros.text and "billing.stripe.com" not in registros.text


def test_si_stripe_no_responde(caso: Caso):
    caso.activar()
    caso.pasarela.fallar("abrir_portal", PasarelaCaida("sin respuesta"))
    r = caso.post(PORTAL)
    assert (r.status_code, r.json()) == (503, {"error": NO_DISPONIBLE})


def test_sin_ninguna_renovacion_no_hay_portal(caso: Caso):
    assert caso.post(PORTAL).status_code == 409
    # Un pago único crea el cliente, pero no guarda ninguna tarjeta que gestionar.
    caso.post(CHECKOUT, **MANUAL)
    assert caso.post(PORTAL).status_code == 409
    assert caso.pasarela.llamadas_a("abrir_portal") == []


def test_cada_cuenta_abre_solo_el_suyo(caso: Caso):
    caso.activar()
    crear_cuenta(caso.base, correo="otra@example.test")
    with cliente_pagos(caso.base, caso.pasarela, ip="203.0.113.96") as otra:
        entrar_cuenta(otra, correo="otra@example.test")
        assert escribir_cuenta(otra, "POST", PORTAL).status_code == 409


def test_suspendida_sigue_pudiendo_gestionar_su_tarjeta(caso: Caso):
    caso.activar()
    consultar(
        caso.base,
        "UPDATE socios SET suspendido_en = now(), motivo_suspension = 'Prueba de suspensión'",
    )
    assert "metodo_pago" in caso.bloque()["acciones"]
    assert caso.post(PORTAL).status_code == 200


def test_caducada_y_sin_renovacion_sigue_pudiendo_gestionar_su_tarjeta(caso: Caso):
    """Su tarjeta sigue en Stripe aunque ya no haya nada que explicar (convergencia T070)."""
    sus = caso.activar(ahora=datetime.now(UTC) - timedelta(days=367))
    caso.pasarela.cambiar_suscripcion(sus, estado="active")
    assert caso.cambiar("manual").status_code == 200
    d = caso.membresia()
    assert (d["membresia"]["estado"], d["renovacion"]["estado"]) == ("caducada", "ninguna")
    assert d["renovacion"]["acciones"] == ["metodo_pago"]
    assert caso.post(PORTAL).status_code == 200


def test_quien_nunca_la_tuvo_no_ve_el_metodo_de_pago(caso: Caso):
    caso.post(CHECKOUT, **MANUAL)  # crea el cliente en Stripe, sin ninguna tarjeta guardada
    assert caso.bloque()["acciones"] == []


# ── Lo hecho en el portal ────────────────────────────────────────────────────────────────


def _dejar_consultar(caso: Caso) -> None:
    consultar(caso.base, "UPDATE suscripciones SET consultado_en = NULL")


def test_cancelar_en_el_portal_se_ve_al_volver(caso: Caso):
    sus = caso.activar()
    caso.pasarela.cambiar_suscripcion(sus, cancelar_al_final=True)
    # Sin el aviso: al volver se consulta (FR-026).
    assert caso.bloque()["estado"] == "activa"
    bloque = caso.bloque(actualizar=True)
    assert (bloque["estado"], bloque["motivo"]) == ("desactivada", "persona")
    assert "reanudar" in bloque["acciones"]
    assert caso.correos() == ["cuota_alta", "renovacion_cancelada"]
    # El aviso, después, no repite nada.
    recuento = caso.recuento()
    caso.avisar_objeto("customer.subscription.updated", sus)
    assert caso.recuento() == recuento


def test_reanudar_en_el_portal_es_una_aceptacion(caso: Caso):
    sus = caso.activar()
    caso.cambiar("manual")
    caso.pasarela.cambiar_suscripcion(sus, cancelar_al_final=False)
    caso.avisar_objeto("customer.subscription.updated", sus)
    assert caso.bloque()["estado"] == "activa"
    origenes = [a["origen"] for a in caso.filas("SELECT origen FROM aceptaciones_renovacion")]
    assert origenes == ["web", "portal"]


def test_reanudar_en_el_portal_con_la_cuota_cambiada_se_detiene(caso: Caso):
    sus = caso.activar()
    caso.cambiar("manual")
    consultar(caso.base, "UPDATE planes_socio SET importe_centimos = 2500 WHERE codigo = 'base'")
    caso.pasarela.cambiar_suscripcion(sus, cancelar_al_final=False)
    caso.avisar_objeto("customer.subscription.updated", sus)
    s = caso.suscripcion()
    assert (s["situacion"], s["motivo_fin"]) == ("terminada", "cambio_cuota")
    # Los cargos se paran en Stripe tras el aviso.
    assert caso.pasarela.suscripciones[sus].cancelada and s["cancelacion_pendiente"] is False
    assert len(caso.anualidades()) == 1


def test_al_volver_se_consulta_como_mucho_cada_cinco_segundos(caso: Caso):
    caso.activar()
    caso.pasarela.llamadas.clear()
    for _ in range(5):
        caso.bloque(actualizar=True)
    assert len(caso.pasarela.llamadas_a("obtener_suscripcion")) == 1
    _dejar_consultar(caso)
    caso.bloque(actualizar=True)
    assert len(caso.pasarela.llamadas_a("obtener_suscripcion")) == 2


def test_si_stripe_no_responde_al_volver_se_ve_lo_guardado(caso: Caso):
    caso.activar()
    caso.pasarela.fallar("listar_facturas", PasarelaCaida("sin respuesta"))
    assert caso.bloque(actualizar=True)["estado"] == "activa"


def test_al_volver_del_portal_se_aplica_una_factura_pagada_sin_aviso(caso: Caso):
    sus = caso.activar()
    factura = caso.renovar(sus, pagada=False)
    assert caso.bloque()["estado"] == "cobro_fallido"
    caso.pasarela.pagar_factura(factura.id)
    assert caso.bloque(actualizar=True)["estado"] == "activa"
    assert len(caso.anualidades()) == 2
