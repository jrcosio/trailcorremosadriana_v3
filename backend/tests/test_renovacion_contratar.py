"""Feature 016 · US1: contratar con renovación automática (T018, research R1–R3)."""

import threading

import pytest

from app.pagos.pasarela import OperacionRechazada, PasarelaCaida
from tests.automatica import AUTOMATICA, CHECKOUT, MANUAL, Caso
from tests.conftest import (
    cliente_pagos,
    consultar,
    entrar_cuenta,
    escribir_cuenta,
    preparar_rutas,
)

ACEPTACION = "Revisa el campo «aceptación de la renovación automática»."
NO_ADMITE = "Esta modalidad no admite la renovación automática."


@pytest.mark.parametrize("acepta", [None, False, "true", 1])
def test_sin_la_aceptacion_no_se_crea_nada(caso: Caso, acepta):
    datos = {**AUTOMATICA, "acepta_renovacion": acepta}
    if acepta is None:
        del datos["acepta_renovacion"]
    r = caso.post(CHECKOUT, **datos)
    assert (r.status_code, r.json()) == (400, {"error": ACEPTACION})
    assert caso.suscripciones() == caso.pagos() == [] and caso.pasarela.llamadas == []


def test_la_manual_no_admite_la_casilla(caso: Caso):
    r = caso.post(CHECKOUT, **MANUAL, acepta_renovacion=True)
    assert (r.status_code, r.json()) == (400, {"error": ACEPTACION})
    assert caso.pagos() == []


@pytest.mark.parametrize("campo", ["importe_centimos", "precio", "cuenta_id", "periodicidad"])
def test_no_se_admite_ningun_otro_campo(caso: Caso, campo):
    r = caso.post(CHECKOUT, **AUTOMATICA, **{campo: 1})
    assert r.status_code == 400
    assert caso.pagos() == caso.suscripciones() == []


def test_contratar_guarda_la_aceptacion_y_abre_stripe(caso: Caso):
    r = caso.contratar()
    assert r.status_code == 201, r.text
    [pago] = caso.pagos()
    s = caso.suscripcion()
    assert r.json() == {"pago_id": pago["id"], "checkout_url": s["checkout_url"]}

    # Lo aceptado sale del plan, no del navegador (FR-005).
    assert (s["situacion"], s["importe_centimos"], s["moneda"]) == ("pendiente", 2000, "EUR")
    assert s["stripe_price_id"] == "price_anualbase" and s["primer_cargo_en"] is None
    assert (pago["suscripcion_id"], pago["renovacion"], pago["estado"]) == (
        s["id"],
        "automatica",
        "pendiente",
    )
    assert pago["stripe_price_id"] == "price_anualbase"
    assert pago["stripe_checkout_id"] == s["stripe_checkout_id"]
    [aceptacion] = caso.filas("SELECT * FROM aceptaciones_renovacion")
    esperado = {
        "cuenta_id": caso.cuenta,
        "suscripcion_id": s["id"],
        "plan_id": s["plan_id"],
        "importe_centimos": 2000,
        "moneda": "EUR",
        "periodicidad": "anual",
        "condiciones_version": "pendiente",
        "origen": "web",
    }
    assert {k: aceptacion[k] for k in esperado} == esperado
    [fila] = caso.auditoria("renovacion.aceptada")
    assert (fila["actor_tipo"], fila["actor_id"]) == ("cuenta", caso.cuenta)

    # Solo identificadores internos en Stripe (FR-009).
    [llamada] = caso.pasarela.llamadas_a("crear_sesion_suscripcion")
    assert llamada["metadatos"] == {
        "pago_id": str(pago["id"]),
        "cuenta_id": str(caso.cuenta),
        "finalidad": "cuota_alta",
        "plan": "base",
        "suscripcion_id": str(s["id"]),
    }
    assert llamada["precio"] == "price_anualbase" and llamada["primer_cargo_en"] is None
    assert llamada["url_exito"].endswith(f"/area-penasagra/pagos/resultado?pago={pago['id']}")
    assert "Ana" not in str(caso.pasarela.llamadas) and "@" not in str(caso.pasarela.llamadas)
    # Nada concedido todavía.
    assert caso.anualidades() == [] and caso.correos() == []


def test_mi_membresia_ofrece_las_dos_renovaciones(caso: Caso):
    consultar(
        caso.base, "UPDATE planes_socio SET renovacion_automatica = false WHERE codigo = 'base'"
    )
    d = caso.membresia()
    assert {p["codigo"]: p["renovaciones"] for p in d["planes"]} == {
        "base": ["manual"],
        "colaborador": ["manual", "automatica"],
    }
    assert "price_" not in str(d)
    assert (d["automatica"]["disponible"], d["automatica"]["motivo"]) == (True, None)
    # Primer cargo hoy y el siguiente, dentro de un año (FR-002).
    assert d["automatica"]["primer_cargo_en"] is None and d["automatica"]["siguiente_cargo_en"]
    assert d["renovacion"]["estado"] == "ninguna" and d["renovacion"]["version"] == 0
    r = caso.contratar()
    assert (r.status_code, r.json()["error"]) == (409, NO_ADMITE)


def test_una_modalidad_solo_automatica(caso: Caso):
    consultar(
        caso.base,
        "UPDATE planes_socio SET renovacion_manual = false, stripe_price_unico = NULL "
        "WHERE codigo = 'base'",
    )
    [base, _] = caso.membresia()["planes"]
    assert (base["renovaciones"], base["contratable"]) == (["automatica"], True)
    assert caso.post(CHECKOUT, **MANUAL).status_code == 409
    assert caso.contratar().status_code == 201


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE cuentas SET estado = 'suspendida', suspendida_en = now()",
        "UPDATE cuentas SET correo_verificado_en = NULL",
    ],
)
def test_exige_lo_mismo_que_un_pago(caso: Caso, sql):
    consultar(caso.base, sql)
    assert caso.contratar().status_code in (401, 403, 409)
    assert caso.suscripciones() == []


def test_otro_intento_igual_continua_la_misma_operacion(caso: Caso):
    caso.pasarela.fallar("crear_sesion_suscripcion", PasarelaCaida("sin respuesta"))
    r = caso.contratar()
    assert r.status_code == 503
    [pago] = caso.pagos()
    assert pago["estado"] == "pendiente"
    assert caso.contratar().status_code == 201
    # El mismo pago, la misma renovación y la misma clave; cada aceptación, su fila (FR-004).
    assert len(caso.pagos()) == len(caso.suscripciones()) == 1
    claves = [x["clave_idempotencia"] for x in caso.pasarela.llamadas_a("crear_sesion_suscripcion")]
    assert len(claves) == 2 and claves[0] == claves[1]
    assert len(caso.filas("SELECT id FROM aceptaciones_renovacion")) == 2


def test_un_rechazo_de_stripe_no_deja_nada_pendiente(caso: Caso):
    caso.pasarela.fallar("crear_sesion_suscripcion", OperacionRechazada("precio archivado"))
    assert caso.contratar().status_code == 503
    assert (caso.pagos()[0]["estado"], caso.suscripcion()["situacion"]) == ("fallido", "descartada")
    assert caso.contratar().status_code == 201
    assert [s["situacion"] for s in caso.suscripciones()] == ["descartada", "pendiente"]


def test_cambiar_de_idea_antes_de_que_stripe_responda(caso: Caso):
    """Un intento sin sesión se sustituye por otro distinto; no quedan dos abiertos."""
    caso.pasarela.fallar("crear_sesion_suscripcion", PasarelaCaida("sin respuesta"))
    caso.contratar()
    assert caso.post(CHECKOUT, **MANUAL).status_code == 201
    assert [(p["estado"], p["renovacion"]) for p in caso.pagos()] == [
        ("cancelado", "automatica"),
        ("pendiente", "manual"),
    ]
    assert caso.suscripcion()["situacion"] == "descartada"


def test_con_un_pago_abierto_no_se_empieza_otro(caso: Caso):
    assert caso.contratar().status_code == 201
    for datos in (AUTOMATICA, MANUAL):
        assert caso.post(CHECKOUT, **datos).status_code == 409
    assert len(caso.pagos()) == 1


def test_anular_no_deja_ninguna_renovacion(caso: Caso):
    pago_id = caso.contratar().json()["pago_id"]
    r = caso.post(f"/api/area/yo/pagos/{pago_id}/anular")
    assert (r.status_code, r.json()["estado"]) == (200, "cancelado")
    assert caso.suscripcion()["situacion"] == "descartada"
    assert caso.bloque()["estado"] == "ninguna"
    assert [f["datos"]["causa"] for f in caso.auditoria("renovacion.descartada")] == ["anulacion"]


def test_una_sesion_caducada_no_deja_ninguna_renovacion(caso: Caso):
    caso.contratar()
    caso.avisar_sesion(caso.pasarela.caducar(caso.ultima_sesion()), "checkout.session.expired")
    assert (caso.pagos()[0]["estado"], caso.suscripcion()["situacion"]) == (
        "expirado",
        "descartada",
    )
    assert caso.contratar().status_code == 201


def test_dos_pestanas_a_la_vez_dejan_una_sola_contratacion(caso: Caso):
    clientes = [cliente_pagos(caso.base, caso.pasarela, ip=f"203.0.113.{n}") for n in (92, 93)]
    for c in clientes:
        assert entrar_cuenta(c).status_code == 200
        preparar_rutas(c, "GET", "/api/area/yo/membresia", 200)
    salida = threading.Barrier(2)
    estados = []

    def pedir(c, datos):
        salida.wait()
        estados.append(escribir_cuenta(c, "POST", CHECKOUT, json=datos).status_code)

    hilos = [
        threading.Thread(target=pedir, args=(c, d))
        for c, d in zip(clientes, (AUTOMATICA, MANUAL), strict=True)
    ]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    assert sorted(estados) == [201, 409]
    abiertos = [p for p in caso.pagos() if p["estado"] == "pendiente"]
    vivas = [s for s in caso.suscripciones() if s["situacion"] == "pendiente"]
    assert len(abiertos) == 1
    assert len(vivas) == (1 if abiertos[0]["renovacion"] == "automatica" else 0)


def test_el_limite_de_inicios_es_el_de_los_pagos(caso: Caso):
    for _ in range(10):
        caso.contratar(plan="colaborador")
    r = caso.contratar()
    assert r.status_code == 429 and int(r.headers["Retry-After"]) > 0


def test_con_el_area_apagada_no_existe(base_migrada):
    from tests.pasarela_simulada import PasarelaSimulada

    with cliente_pagos(base_migrada, PasarelaSimulada(), area_activa="no") as c:
        for ruta in ("checkout", "renovacion", "renovacion/descartar", "portal"):
            assert c.post(f"/api/area/yo/{ruta}", json={}).status_code == 404
