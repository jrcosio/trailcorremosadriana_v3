"""Feature 016 · US3: desactivar la siguiente renovación y volver a activarla (T029, R9–R13)."""

import threading
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from app.pagos.pasarela import PasarelaCaida
from app.services import membresia
from tests.automatica import CHECKOUT, MANUAL, RENOVACION, Caso
from tests.conftest import (
    cliente_pagos,
    consultar,
    crear_cuenta,
    entrar_cuenta,
    escribir_cuenta,
    preparar_rutas,
)

HA_CAMBIADO = "Tu renovación ha cambiado mientras tanto. Revisa cómo está ahora."


def test_desactivar_conserva_lo_pagado_y_avisa(caso: Caso):
    sus = caso.activar()
    antes = caso.anualidades()
    r = caso.cambiar("manual")
    assert r.status_code == 200, r.text
    bloque = r.json()
    assert (bloque["estado"], bloque["modo"], bloque["motivo"]) == (
        "desactivada",
        "manual",
        "persona",
    )
    assert bloque["proximo_cargo_en"] is None and bloque["acciones"] == ["metodo_pago", "reanudar"]
    # Al final del periodo, no al instante (FR-022).
    assert caso.pasarela.llamadas_a("cambiar_cancelacion") == [
        {"suscripcion_id": sus, "cancelar": True}
    ]
    assert caso.pasarela.llamadas_a("cancelar_suscripcion") == []
    assert caso.anualidades() == antes
    assert caso.membresia()["membresia"]["estado"] == "activa"
    assert caso.socio()["renovacion"] == "manual"
    assert caso.correos() == ["cuota_alta", "renovacion_cancelada"]
    [fila] = caso.auditoria("renovacion.desactivada")
    assert (fila["actor_tipo"], fila["actor_id"]) == ("cuenta", caso.cuenta)
    # El aviso de Stripe que llega después no repite nada.
    recuento = caso.recuento()
    caso.avisar_objeto("customer.subscription.updated", sus)
    assert caso.recuento() == recuento
    # Al terminar el periodo, Stripe la cancela: sigue siendo decisión de la persona.
    caso.pasarela.cambiar_suscripcion(sus, estado="canceled")
    caso.avisar_objeto("customer.subscription.deleted", sus)
    s = caso.suscripcion()
    assert (s["situacion"], s["motivo_fin"], s["cancelacion_pendiente"]) == (
        "terminada",
        "persona",
        False,
    )
    assert caso.recuento() == recuento


def test_volver_a_activarla_no_cobra_y_guarda_otra_aceptacion(caso: Caso):
    caso.activar()
    fin = caso.anualidades()[0]["fin"]
    caso.cambiar("manual")
    r = caso.cambiar("automatica")
    assert r.status_code == 200, r.text
    assert r.json()["estado"] == "activa"
    assert r.json()["proximo_cargo_en"] == membresia.a_iso(fin)
    s = caso.suscripcion()
    assert (s["cancelar_al_final"], s["motivo_fin"], s["desactivada_en"]) == (False, None, None)
    aceptaciones = caso.filas("SELECT origen FROM aceptaciones_renovacion")
    assert [a["origen"] for a in aceptaciones] == ["web", "web"]
    assert len(caso.pagos()) == 1 and caso.socio()["renovacion"] == "automatica"
    assert caso.correos() == ["cuota_alta", "renovacion_cancelada", "renovacion_activada"]
    assert len(caso.auditoria("renovacion.reanudada")) == 1


def test_volver_a_activarla_exige_la_casilla(caso: Caso):
    caso.activar()
    caso.cambiar("manual")
    version = caso.bloque()["version"]
    for datos in ({}, {"acepta_renovacion": False}):
        r = caso.post(RENOVACION, modo="automatica", version=version, **datos)
        assert r.status_code == 400 and "aceptación" in r.json()["error"]
    r = caso.post(RENOVACION, modo="manual", version=version, acepta_renovacion=True)
    assert r.status_code == 400
    assert caso.bloque()["estado"] == "desactivada"


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE planes_socio SET importe_centimos = 2500 WHERE codigo = 'base'",
        "UPDATE planes_socio SET renovacion_automatica = false WHERE codigo = 'base'",
        "UPDATE suscripciones SET periodo_fin = now() + interval '50 minutes'",
        "UPDATE suscripciones SET motivo_fin = 'stripe'",
    ],
)
def test_lo_que_ya_no_se_puede_reanudar(caso: Caso, sql):
    caso.activar()
    caso.cambiar("manual")
    consultar(caso.base, sql)
    bloque = caso.bloque()
    assert "reanudar" not in bloque["acciones"]
    r = caso.cambiar("automatica", bloque["version"])
    assert r.status_code == 409 and "Contrátala de nuevo" in r.json()["error"]
    assert caso.suscripcion()["cancelar_al_final"] is True


def test_sin_nada_que_desactivar(caso: Caso):
    r = caso.post(RENOVACION, modo="manual", version=1)
    assert r.status_code == 409
    caso.activar()
    caso.cambiar("manual")
    assert caso.cambiar("manual").status_code == 409


def test_una_version_antigua_no_cambia_nada(caso: Caso):
    caso.activar()
    version = caso.bloque()["version"]
    assert caso.cambiar("manual", version).status_code == 200
    r = caso.cambiar("manual", version)
    assert (r.status_code, r.json()) == (409, {"error": HA_CAMBIADO})


def test_dos_pestanas_a_la_vez_dejan_un_solo_cambio(caso: Caso):
    caso.activar()
    version = caso.bloque()["version"]
    clientes = [cliente_pagos(caso.base, caso.pasarela, ip=f"203.0.113.{n}") for n in (94, 95)]
    for c in clientes:
        assert entrar_cuenta(c).status_code == 200
        preparar_rutas(c, "GET", "/api/area/yo/membresia", 200)
    salida = threading.Barrier(2)
    estados = []

    def pedir(c):
        salida.wait()
        datos = {"modo": "manual", "version": version}
        estados.append(escribir_cuenta(c, "POST", RENOVACION, json=datos).status_code)

    hilos = [threading.Thread(target=pedir, args=(c,)) for c in clientes]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    assert sorted(estados) == [200, 409]
    assert len(caso.pasarela.llamadas_a("cambiar_cancelacion")) == 1
    assert caso.correos().count("renovacion_cancelada") == 1


def test_si_stripe_no_responde_no_ha_cambiado_nada(caso: Caso):
    caso.activar()
    version = caso.bloque()["version"]
    caso.pasarela.fallar("cambiar_cancelacion", PasarelaCaida("sin respuesta"))
    r = caso.post(RENOVACION, modo="manual", version=version)
    assert r.status_code == 503 and "No ha cambiado nada" in r.json()["error"]
    bloque = caso.bloque()
    assert (bloque["estado"], bloque["version"]) == ("activa", version)
    assert caso.correos() == ["cuota_alta"]
    # «Reintentar» envía la misma versión, desde el mismo diálogo.
    assert caso.post(RENOVACION, modo="manual", version=version).status_code == 200


def test_si_algo_cambio_mientras_stripe_fallaba_reintentar_da_conflicto(caso: Caso, monkeypatch):
    caso.activar()
    version = caso.bloque()["version"]

    def llega_un_aviso_y_falla(*_, **__):
        consultar(caso.base, "UPDATE suscripciones SET version = version + 1")
        raise PasarelaCaida("sin respuesta")

    monkeypatch.setattr(caso.pasarela, "cambiar_cancelacion", llega_un_aviso_y_falla)
    assert caso.post(RENOVACION, modo="manual", version=version).status_code == 503
    assert caso.bloque()["version"] == version + 2
    monkeypatch.undo()
    assert caso.post(RENOVACION, modo="manual", version=version).status_code == 409


def test_mientras_se_cobra_el_ano_nuevo_se_cancela_al_instante(caso: Caso):
    inicio = datetime.now(UTC) - timedelta(days=366, hours=1)
    sus = caso.activar(ahora=inicio)
    bloque = caso.bloque()
    assert (bloque["estado"], bloque["acciones"]) == ("cobrando", ["metodo_pago", "desactivar"])
    assert bloque["proximo_cargo_en"] is None
    r = caso.cambiar("manual")
    assert r.status_code == 200, r.text
    assert caso.pasarela.suscripciones[sus].cancelada
    s = caso.suscripcion()
    assert (s["situacion"], s["motivo_fin"], s["cancelacion_pendiente"]) == (
        "terminada",
        "persona",
        False,
    )
    # Puede contratar otra vez en el acto.
    assert caso.post(CHECKOUT, **MANUAL).status_code == 201


def test_desactivar_no_exige_el_correo_verificado(caso: Caso):
    caso.activar()
    consultar(caso.base, "UPDATE cuentas SET correo_verificado_en = NULL")
    assert caso.cambiar("manual").status_code == 200
    assert caso.cambiar("automatica").status_code == 403


def test_el_limite_de_cambios_por_hora(caso: Caso):
    for _ in range(20):
        assert caso.post(RENOVACION, modo="manual", version=1).status_code == 409
    r = caso.post(RENOVACION, modo="manual", version=1)
    assert r.status_code == 429 and int(r.headers["Retry-After"]) > 0
    assert caso.post("/api/area/yo/portal").status_code == 429


def test_sin_sesion_sin_origen_o_sin_csrf(caso: Caso):
    caso.activar()
    datos = {"modo": "manual", "version": 1}
    ajena = {"Origin": "https://ejemplo.test"}
    for ruta in (RENOVACION, f"{RENOVACION}/descartar", "/api/area/yo/portal"):
        assert caso.persona.post(ruta, json=datos, headers=ajena).status_code == 403
        assert caso.stripe.post(ruta, json=datos).status_code == 401  # sin sesión
        assert caso.persona.post(ruta, json=datos).status_code == 403  # sin CSRF
    assert caso.bloque()["estado"] == "activa"


def test_cada_persona_ve_solo_la_suya_y_sin_identificadores(caso: Caso):
    caso.activar()
    texto = caso.persona.get("/api/area/yo").text + caso.persona.get("/api/area/yo/membresia").text
    for prefijo in ("sub_", "cus_", "in_test", "price_", "pi_test"):
        assert prefijo not in texto
    crear_cuenta(caso.base, correo="otra@example.test")
    with cliente_pagos(caso.base, caso.pasarela, ip="203.0.113.96") as otra:
        assert entrar_cuenta(otra, correo="otra@example.test").status_code == 200
        yo = otra.get("/api/area/yo").json()
        assert yo["renovacion"] is None
        r = escribir_cuenta(otra, "POST", RENOVACION, json={"modo": "manual", "version": 1})
        assert r.status_code == 409
    assert caso.bloque()["estado"] == "activa"


def test_el_inicio_del_area_trae_la_renovacion(caso: Caso):
    assert caso.persona.get("/api/area/yo").json()["renovacion"] is None
    caso.activar()
    yo = caso.persona.get("/api/area/yo").json()
    assert yo["renovacion"] == caso.bloque()
    assert set(yo["renovacion"]) == {
        "modo",
        "estado",
        "plan",
        "importe_centimos",
        "proximo_cargo_en",
        "periodo_fin",
        "proximo_intento_en",
        "motivo",
        "motivo_texto",
        "desactivada_en",
        "checkout_url",
        "version",
        "acciones",
    }


@pytest.mark.parametrize("factura", ["open", "draft"])
def test_si_el_aviso_de_la_cancelacion_llega_antes_consta_quien_la_pidio(
    caso: Caso, monkeypatch, factura
):
    """Stripe avisa mientras responde: ni se pierde el motivo ni queda la factura (FR-033)."""
    sus = caso.activar(ahora=datetime.now(UTC) - timedelta(days=366, hours=1))
    abierta = caso.pasarela.renovar(sus, pagada=False)
    caso.pasarela.facturas[abierta.id] = replace(abierta, estado=factura, intentos=0)
    caso.pasarela.cambiar_suscripcion(sus, estado="active")
    assert caso.bloque()["estado"] == "cobrando"
    cancelar = caso.pasarela.cancelar_suscripcion

    def cancela_y_avisa(suscripcion_id):
        estado = cancelar(suscripcion_id)
        monkeypatch.undo()
        caso.avisar_objeto("customer.subscription.deleted", suscripcion_id)
        return estado

    monkeypatch.setattr(caso.pasarela, "cancelar_suscripcion", cancela_y_avisa)
    assert caso.cambiar("manual").status_code == 200
    s = caso.suscripcion()
    assert (s["situacion"], s["motivo_fin"], s["cancelacion_pendiente"]) == (
        "terminada",
        "persona",
        False,
    )
    # Un borrador de una suscripción cancelada no se cobra; la abierta se anula.
    assert caso.pasarela.facturas[abierta.id].estado == ("void" if factura == "open" else "draft")
    assert caso.correos().count("renovacion_cancelada") == 1
