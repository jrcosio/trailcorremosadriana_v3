"""Feature 016 · US5: el cobro fallido de una renovación (T043, research R15 y FR-027–FR-029)."""

from datetime import UTC, datetime, timedelta

from app.services.fechas import a_iso
from tests.automatica import CHECKOUT, MANUAL, Caso
from tests.conftest import cliente_pagos, consultar, crear_admin, entrar


def _caducada(caso: Caso) -> str:
    """Una renovación cuyo periodo terminó ayer."""
    return caso.activar(ahora=datetime.now(UTC) - timedelta(days=367))


def test_un_cobro_fallido_avisa_una_sola_vez(caso: Caso):
    sus = _caducada(caso)
    factura = caso.renovar(sus, pagada=False)
    for _ in range(3):
        caso.avisar_objeto("invoice.payment_failed", factura.id)
        caso.avisar_objeto("customer.subscription.updated", sus)
    assert len(caso.anualidades()) == 1  # ni se amplía ni se recorta
    _, pago = caso.pagos()
    assert (pago["estado"], pago["stripe_invoice_id"], pago["cobrado_centimos"]) == (
        "fallido",
        factura.id,
        None,
    )
    [incidencia] = caso.incidencias()
    assert (incidencia["tipo"], incidencia["pago_id"]) == ("cobro_fallido", pago["id"])
    assert caso.correos() == ["cuota_alta", "cobro_fallido"]
    [correo] = caso.filas("SELECT * FROM correos WHERE plantilla = 'cobro_fallido'")
    assert correo["datos"]["proximo_intento"] and "stripe" not in str(correo["datos"])

    d = caso.membresia()
    bloque = d["renovacion"]
    assert (bloque["estado"], bloque["modo"]) == ("cobro_fallido", "automatica")
    assert bloque["proximo_intento_en"] and bloque["periodo_fin"] is None
    assert bloque["acciones"] == ["metodo_pago", "desactivar"]
    assert d["membresia"]["estado"] == "caducada"
    textos = [p["estado_texto"] for p in caso.persona.get("/api/area/yo/pagos").json()["pagos"]]
    assert textos == ["Cobro fallido", "Pagado"]


def test_si_se_paga_despues_es_el_mismo_pago_y_se_cierra_la_incidencia(caso: Caso):
    sus = _caducada(caso)
    factura = caso.renovar(sus, pagada=False)
    caso.pasarela.pagar_factura(factura.id)
    # En cualquier orden: la suscripción puede llegar antes que la factura.
    caso.avisar_objeto("customer.subscription.updated", sus)
    caso.avisar_objeto("invoice.paid", factura.id)
    primera, segunda = caso.anualidades()
    assert segunda["inicio"] == primera["fin"]
    _, pago = caso.pagos()
    assert (pago["estado"], pago["motivo_fallo"]) == ("pagado", None)
    assert segunda["pago_id"] == pago["id"]
    [incidencia] = caso.incidencias()
    assert (incidencia["estado"], incidencia["resuelta_por"]) == ("resuelta", None)
    assert "Stripe cobró después" in incidencia["nota_resolucion"]
    assert caso.correos() == ["cuota_alta", "cobro_fallido", "cuota_renovacion"]
    assert caso.bloque()["estado"] == "activa"
    # Un aviso de fallo atrasado no deshace nada: se aplica el estado actual (FR-016).
    recuento = caso.recuento()
    caso.avisar_objeto("invoice.payment_failed", factura.id)
    assert caso.recuento() == recuento and caso.pagos()[1]["estado"] == "pagado"


def test_en_el_panel_consta_que_la_cerro_el_sistema(caso: Caso):
    sus = _caducada(caso)
    factura = caso.renovar(sus, pagada=False)
    caso.pasarela.pagar_factura(factura.id)
    caso.avisar_objeto("invoice.paid", factura.id)
    crear_admin(caso.base)
    with cliente_pagos(caso.base, caso.pasarela, ip="203.0.113.81") as panel:
        entrar(panel)
        [incidencia] = panel.get("/api/admin/area/incidencias").json()["incidencias"]
    assert (incidencia["estado"], incidencia["resuelta_por"]) == ("resuelta", "el sistema")


def test_un_segundo_fallo_de_otro_ano_es_otra_incidencia(caso: Caso):
    sus = _caducada(caso)
    primera = caso.renovar(sus, pagada=False)
    caso.pasarela.pagar_factura(primera.id)
    caso.avisar_objeto("invoice.paid", primera.id)
    caso.renovar(sus, pagada=False)
    assert [i["estado"] for i in caso.incidencias()] == ["resuelta", "abierta"]
    assert caso.correos().count("cobro_fallido") == 2


def test_una_tarjeta_rechazada_al_contratar_no_es_un_cobro_fallido(caso: Caso):
    """La resuelve la página de Stripe: la suscripción sigue `incomplete`."""
    caso.contratar()
    sesion = caso.pasarela.completar_suscripcion(caso.ultima_sesion(), estado="open", intentos=1)
    caso.pasarela.cambiar_suscripcion(sesion.suscripcion, estado="incomplete")
    caso.avisar_objeto("customer.subscription.created", sesion.suscripcion)
    caso.avisar_objeto("invoice.payment_failed", sesion.factura)
    assert caso.pagos()[0]["estado"] == "pendiente"
    assert caso.incidencias() == [] and caso.correos() == []
    assert caso.suscripcion()["situacion"] == "pendiente"


def test_cuando_stripe_se_rinde_la_renovacion_termina(caso: Caso):
    sus = _caducada(caso)
    factura = caso.renovar(sus, pagada=False)
    caso.pasarela.cambiar_suscripcion(sus, estado="canceled", motivo_cancelacion="payment_failed")
    caso.avisar_objeto("customer.subscription.deleted", sus)
    s = caso.suscripcion()
    assert (s["situacion"], s["motivo_fin"], s["cancelacion_pendiente"]) == (
        "terminada",
        "impago",
        False,
    )
    # La factura abierta se anula: nadie la cobrará después (FR-033).
    assert caso.pasarela.facturas[factura.id].estado == "void"
    bloque = caso.bloque()
    assert (bloque["estado"], bloque["motivo"]) == ("desactivada", "impago")
    assert caso.correos() == ["cuota_alta", "cobro_fallido", "renovacion_cancelada"]
    # Y puede contratar otra vez, de cualquier forma (FR-029).
    assert caso.contratar().status_code == 201


def test_si_stripe_la_deja_sin_pagar_se_cancela(caso: Caso):
    sus = _caducada(caso)
    factura = caso.renovar(sus, pagada=False)
    caso.pasarela.cambiar_suscripcion(sus, estado="unpaid")
    caso.avisar_objeto("customer.subscription.updated", sus)
    assert caso.suscripcion()["motivo_fin"] == "impago"
    assert caso.pasarela.suscripciones[sus].cancelada
    assert caso.pasarela.facturas[factura.id].estado == "void"


def test_desactivar_con_la_factura_abierta_detiene_ese_cobro(caso: Caso):
    sus = _caducada(caso)
    factura = caso.renovar(sus, pagada=False)
    r = caso.cambiar("manual")
    assert r.status_code == 200, r.text
    assert caso.pasarela.suscripciones[sus].cancelada
    assert caso.pasarela.facturas[factura.id].estado == "void"
    s = caso.suscripcion()
    assert (s["situacion"], s["motivo_fin"], s["cancelacion_pendiente"]) == (
        "terminada",
        "persona",
        False,
    )
    assert caso.post(CHECKOUT, **MANUAL).status_code == 201


def test_con_un_cobro_sin_resolver_no_se_paga_de_otra_forma(caso: Caso):
    sus = _caducada(caso)
    caso.renovar(sus, pagada=False)
    r = caso.post(CHECKOUT, **MANUAL)
    assert r.status_code == 409 and "No se ha podido cobrar" in r.json()["error"]
    # También si la persona ya la había detenido antes de que fallara.
    consultar(
        caso.base,
        "UPDATE suscripciones SET cancelar_al_final = true, motivo_fin = 'persona', "
        "desactivada_en = now()",
    )
    assert caso.post(CHECKOUT, **MANUAL).status_code == 409


def test_tras_el_impago_la_fecha_es_la_de_lo_pagado(caso: Caso):
    """El periodo de Stripe ya es el nuevo, que nadie pagó: no es cuando termina nada (R15)."""
    sus = caso.activar()
    pagado = caso.anualidades()[0]["fin"]
    caso.renovar(sus, pagada=False)
    caso.pasarela.cambiar_suscripcion(sus, estado="canceled", motivo_cancelacion="payment_failed")
    caso.avisar_objeto("customer.subscription.deleted", sus)
    assert caso.suscripcion()["periodo_fin"] > pagado
    bloque = caso.bloque()
    assert (bloque["estado"], bloque["periodo_fin"]) == ("desactivada", a_iso(pagado))
    crear_admin(caso.base)
    with cliente_pagos(caso.base, caso.pasarela, ip="203.0.113.80") as admin:
        entrar(admin)
        ficha = admin.get(f"/api/admin/area/socios/{caso.socio()['id']}").json()
    assert ficha["suscripcion"]["periodo_fin"] == a_iso(pagado)
