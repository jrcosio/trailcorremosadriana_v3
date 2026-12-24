"""Feature 025 · US6: la contratación de la cuota, cerrada (T010; FR-022, SC-006, research R4)."""

import pytest

from app.services import conciliacion, pagos
from tests.automatica import CHECKOUT, MANUAL, MEMBRESIA, Caso, ajustes
from tests.conftest import cliente_pagos, crear_admin, entrar, escribir_cuenta
from tests.test_admin_socios import alta, cortesia
from tests.test_modulos import poner

CERRADA = {"error": pagos.PAGOS_NO_DISPONIBLES}


@pytest.fixture
def cerrar(caso: Caso):
    return lambda: poner(caso.base, "cuota", "cerrado")


def _empezado(caso: Caso) -> tuple[int, str]:
    """Un pago manual sin terminar: su número y su sesión de Stripe."""
    r = caso.contratar(renovacion="manual", acepta_renovacion=None)
    assert r.status_code == 201, r.text
    return r.json()["pago_id"], caso.ultima_sesion()


@pytest.mark.parametrize("datos", [{}, MANUAL])
def test_no_empieza_ningun_pago_ni_se_llama_a_stripe(caso: Caso, cerrar, datos):
    cerrar()
    antes = len(caso.pasarela.llamadas)
    r = caso.post(CHECKOUT, **datos) if datos else caso.contratar()
    assert (r.status_code, r.json()) == (409, CERRADA)
    assert caso.pagos() == [] and caso.suscripciones() == []
    assert len(caso.pasarela.llamadas) == antes
    # Ninguna modalidad se ofrece, ni en Mi membresía ni en el inicio.
    d = caso.membresia()
    assert (d["pagos_disponibles"], d["motivo_no_disponible"]) == (False, CERRADA["error"])
    planes = caso.persona.get("/api/area/planes").json()["planes"]
    assert planes and not any(p["contratable"] for p in planes)


def test_un_pago_empezado_se_puede_terminar(caso: Caso, cerrar):
    pago, sesion = _empezado(caso)
    cerrar()
    abierto = caso.membresia()["pago_abierto"]
    assert abierto["id"] == pago and abierto["checkout_url"]  # «Continuar el pago»
    # Intentar otra modalidad no cierra el que estaba abierto.
    assert caso.contratar(plan="colaborador").status_code == 409
    assert caso.pagos()[0]["estado"] == "pendiente"
    caso.avisar_sesion(caso.pasarela.completar(sesion))
    assert caso.pagos()[0]["estado"] == "pagado"
    assert len(caso.anualidades()) == 1
    assert caso.membresia()["membresia"]["estado"] == "activa"


def test_un_pago_empezado_se_puede_anular(caso: Caso, cerrar):
    pago, _ = _empezado(caso)
    cerrar()
    r = escribir_cuenta(caso.persona, "POST", f"/api/area/yo/pagos/{pago}/anular")
    assert r.status_code == 200, r.text
    assert caso.pagos()[0]["estado"] == "cancelado"


def test_un_cobro_sin_aviso_lo_recupera_la_conciliacion(caso: Caso, cerrar):
    _, sesion = _empezado(caso)
    cerrar()
    caso.pasarela.completar(sesion)
    conciliacion.conciliar(caso.fabrica(), caso.pasarela, ajustes(), 0)
    assert caso.pagos()[0]["estado"] == "pagado" and len(caso.anualidades()) == 1


def test_la_renovacion_contratada_se_sigue_cobrando_y_se_puede_desactivar(caso: Caso, cerrar):
    sus = caso.activar()
    cerrar()
    caso.renovar(sus)
    assert len(caso.anualidades()) == 2
    assert "desactivar" in caso.bloque()["acciones"]
    r = caso.cambiar("manual")
    assert r.status_code == 200, r.text
    assert caso.bloque()["estado"] == "desactivada"
    # Volver a activarla es contratar: ni se ofrece ni se admite.
    assert "reanudar" not in caso.bloque()["acciones"]
    r = caso.cambiar("automatica")
    assert (r.status_code, r.json()) == (409, CERRADA)
    poner(caso.base, "cuota", "abierto")
    assert "reanudar" in caso.bloque()["acciones"]
    assert caso.cambiar("automatica").status_code == 200


def test_la_administracion_sigue_dando_de_alta(caso: Caso, cerrar):
    cerrar()
    crear_admin(caso.base)
    with cliente_pagos(caso.base, caso.pasarela, ip="203.0.113.80") as admin:
        entrar(admin)
        r = alta(admin, caso.cuenta, cortesia())
        assert r.status_code == 201, r.text
    assert caso.persona.get(MEMBRESIA).json()["membresia"]["estado"] == "activa"
