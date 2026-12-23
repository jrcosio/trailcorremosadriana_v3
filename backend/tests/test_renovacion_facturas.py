"""Feature 016 · US2: una factura pagada, un pago y una anualidad (T012 y T025, research R5–R7)."""

import itertools
import threading
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from app.pagos.pasarela import LineaFactura, PasarelaCaida, SuscripcionPasarela
from app.services import membresia
from app.services.errores import Conflicto
from app.services.renovacion import sincronizar_suscripcion
from tests.automatica import Caso, ajustes
from tests.conftest import (
    aviso_objeto,
    aviso_sesion,
    cliente_pagos,
    conceder,
    consultar,
    enviar_aviso,
    pago_pendiente,
)

UNO = {
    "suscripciones": 1,
    "pagos": 1,
    "socios": 1,
    "anualidades": 1,
    "correos": 1,
    "incidencias_pago": 0,
}


def _segundos(instante: datetime) -> datetime:
    return instante.replace(microsecond=0)


# ── La concesión ─────────────────────────────────────────────────────────────────────────


def test_solo_la_factura_pagada_concede(caso: Caso):
    caso.contratar()
    sesion = caso.pasarela.completar_suscripcion(caso.ultima_sesion())
    # Ni el fin de Checkout ni la suscripción activa conceden nada (FR-010).
    caso.avisar_sesion(sesion)
    caso.avisar_objeto("customer.subscription.created", sesion.suscripcion)
    caso.avisar_objeto("customer.subscription.updated", sesion.suscripcion)
    assert caso.anualidades() == [] and caso.pagos()[0]["estado"] == "pendiente"
    assert caso.suscripcion()["situacion"] == "vigente"
    assert caso.correos() == []

    caso.avisar_objeto("invoice.paid", sesion.factura)
    [pago] = caso.pagos()
    [anualidad] = caso.anualidades()
    factura = caso.pasarela.facturas[sesion.factura]
    assert (pago["estado"], pago["cobrado_centimos"], pago["stripe_invoice_id"]) == (
        "pagado",
        2000,
        factura.id,
    )
    assert pago["stripe_payment_intent_id"] == factura.payment_intent
    # Las fechas son las del periodo facturado, no las del aviso (FR-012).
    [linea] = factura.lineas
    assert (anualidad["inicio"], anualidad["fin"]) == (linea.inicio, linea.fin)
    assert (anualidad["origen"], anualidad["pago_id"]) == ("stripe", pago["id"])
    socio = caso.socio()
    assert socio["renovacion"] == "automatica" and pago["socio_id"] == socio["id"]
    # Un solo correo, con el próximo cargo (FR-017).
    [correo] = caso.filas("SELECT * FROM correos")
    assert correo["plantilla"] == "cuota_alta"
    assert correo["datos"]["proximo_importe_centimos"] == 2000
    assert correo["datos"]["proximo_cargo"] == membresia.a_iso(linea.fin)
    assert caso.recuento() == UNO
    # El recibo llega por el cobro, porque la sesión de una suscripción no lo tiene (R17).
    assert pago["url_recibo"].endswith(factura.payment_intent)
    d = caso.membresia()
    assert (d["membresia"]["estado"], d["renovacion"]["estado"]) == ("activa", "activa")
    assert d["renovacion"]["proximo_cargo_en"] == membresia.a_iso(linea.fin)


def _avisos_de_alta(caso: Caso) -> list[bytes]:
    caso.contratar()
    sesion = caso.pasarela.completar_suscripcion(caso.ultima_sesion())
    return [
        aviso_sesion("checkout.session.completed", sesion),
        aviso_objeto("customer.subscription.created", sesion.suscripcion),
        aviso_objeto("customer.subscription.updated", sesion.suscripcion),
        aviso_objeto("invoice.paid", sesion.factura),
    ]


@pytest.mark.parametrize("orden", list(itertools.permutations(range(4))))
def test_en_cualquier_orden_hay_un_solo_resultado(caso: Caso, orden):
    avisos = _avisos_de_alta(caso)
    for i in orden:
        caso.avisar(avisos[i])
    assert caso.recuento() == UNO
    assert caso.pagos()[0]["estado"] == "pagado"


def test_diez_repeticiones_de_cada_aviso_no_duplican_nada(caso: Caso):
    avisos = _avisos_de_alta(caso)
    for _ in range(10):
        for aviso in avisos:
            caso.avisar(aviso)
    # También con identificadores nuevos: Stripe puede emitir otro evento del mismo objeto.
    factura = caso.pagos()[0]["stripe_invoice_id"]
    for _ in range(10):
        caso.avisar_objeto("invoice.paid", factura)
    assert caso.recuento() == UNO


def test_diez_avisos_a_la_vez_no_duplican_nada(caso: Caso):
    caso.contratar()
    sesion = caso.pasarela.completar_suscripcion(caso.ultima_sesion())
    factura = sesion.factura
    clientes = [
        cliente_pagos(caso.base, caso.pasarela, ip=f"203.0.113.{100 + n}") for n in range(10)
    ]
    for c in clientes:
        assert c.post("/api/stripe/webhook", content=b"{}").status_code == 400
    salida = threading.Barrier(10)
    estados = []

    def enviar(c, n):
        tipo = "invoice.paid" if n % 2 else "customer.subscription.updated"
        cuerpo = aviso_objeto(tipo, factura if n % 2 else sesion.suscripcion)
        salida.wait()
        estados.append(enviar_aviso(c, cuerpo).status_code)

    hilos = [threading.Thread(target=enviar, args=(c, n)) for n, c in enumerate(clientes)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    for c in clientes:
        c.close()
    assert estados == [200] * 10
    assert caso.recuento() == UNO


def _sincronizar_con_cruce(
    caso: Caso, tarde: SuscripcionPasarela, primero: SuscripcionPasarela
) -> str | None:
    """Aplica `tarde` y, justo tras su primera lectura de la renovación, otro aviso: `primero`.

    Es el cruce de dos avisos a la vez, pero siempre en el mismo punto. Devuelve la situación de la
    renovación que ha encontrado `tarde`, o `None` si no ha encontrado ninguna.
    """
    engine = create_engine(caso.base)
    cruces = []

    @event.listens_for(engine, "after_cursor_execute")
    def cruzar(conn, cursor, sentencia, *_):
        if not cruces and "FROM suscripciones" in sentencia:
            cruces.append(sentencia)
            caso.en_base(lambda db: sincronizar_suscripcion(db, primero, ajustes()))

    try:
        with Session(engine, expire_on_commit=False) as db:
            s = sincronizar_suscripcion(db, tarde, ajustes())
            situacion = s.situacion if s is not None else None
            db.commit()
    finally:
        engine.dispose()
    assert len(cruces) == 1
    return situacion


def test_un_aviso_que_se_cruza_con_el_que_vincula_no_abre_una_incidencia(caso: Caso):
    caso.contratar()
    sus = caso.pasarela.completar_suscripcion(caso.ultima_sesion()).suscripcion
    primero = caso.pasarela.obtener_suscripcion(sus)
    tarde = caso.pasarela.obtener_suscripcion(sus)
    assert _sincronizar_con_cruce(caso, tarde, primero) == "vigente"
    assert caso.incidencias() == []
    s = caso.suscripcion()
    assert (s["situacion"], s["stripe_subscription_id"]) == ("vigente", sus)
    assert len(caso.auditoria("renovacion.activada")) == 1


def test_un_cruce_no_aplica_a_la_renovacion_el_estado_de_otra_suscripcion(caso: Caso):
    caso.contratar()
    sus = caso.pasarela.completar_suscripcion(caso.ultima_sesion()).suscripcion
    primero = caso.pasarela.obtener_suscripcion(sus)
    # Otra suscripción con los mismos metadatos, que además está cancelada al final del periodo.
    otra = replace(caso.pasarela.obtener_suscripcion(sus), id="sub_otra", cancelar_al_final=True)
    assert _sincronizar_con_cruce(caso, otra, primero) is None
    s = caso.suscripcion()
    assert (s["situacion"], s["stripe_subscription_id"]) == ("vigente", sus)
    assert s["cancelar_al_final"] is False
    [incidencia] = caso.incidencias()
    assert (incidencia["tipo"], incidencia["datos"]["suscripcion"]) == ("suscripcion", "sub_otra")


def test_la_segunda_anualidad_es_contigua_y_tiene_su_propio_pago(caso: Caso):
    sus = caso.activar()
    factura = caso.renovar(sus)
    primera, segunda = caso.anualidades()
    assert segunda["inicio"] == primera["fin"]
    assert segunda["fin"] == factura.lineas[0].fin
    alta, renovacion = caso.pagos()
    assert (renovacion["finalidad"], renovacion["renovacion"]) == ("cuota_renovacion", "automatica")
    assert renovacion["suscripcion_id"] == alta["suscripcion_id"]
    assert renovacion["stripe_checkout_id"] is None
    assert caso.correos() == ["cuota_alta", "cuota_renovacion"]
    # Repetir la primera factura no vuelve a conceder el primer año.
    caso.avisar_objeto("invoice.paid", alta["stripe_invoice_id"])
    assert len(caso.anualidades()) == 2 and caso.incidencias() == []


def test_un_cobro_conseguido_dias_despues_empieza_en_el_periodo_facturado(caso: Caso):
    inicio = _segundos(datetime.now(UTC) - timedelta(days=370))
    sus = caso.activar(ahora=inicio)
    caso.renovar(sus)
    primera, segunda = caso.anualidades()
    assert segunda["inicio"] == primera["fin"] == membresia.sumar_meses(inicio, 12)
    assert caso.membresia()["membresia"]["estado"] == "activa"


# ── Lo que no coincide (FR-011 y FR-014) ─────────────────────────────────────────────────


def _con_linea(factura, **cambios):
    return (replace(factura.lineas[0], **cambios),)


@pytest.mark.parametrize(
    ("alterar", "tipo"),
    [
        (lambda f: {"cobrado_centimos": 1999, "total_centimos": 1999}, "importe"),
        (lambda f: {"moneda": "usd"}, "moneda"),
        (lambda f: {"cliente": "cus_otro"}, "titular"),
        (lambda f: {"lineas": _con_linea(f, precio="price_otro")}, "plan"),
        (lambda f: {"lineas": _con_linea(f, cantidad=2)}, "factura"),
        (lambda f: {"lineas": _con_linea(f, prorrateo=True)}, "factura"),
        (lambda f: {"lineas": f.lineas * 2}, "factura"),
        (lambda f: {"lineas": ()}, "factura"),
        (
            lambda f: {"lineas": _con_linea(f, fin=f.lineas[0].inicio + timedelta(days=364))},
            "factura",
        ),
        (
            lambda f: {"lineas": _con_linea(f, fin=f.lineas[0].inicio + timedelta(days=367))},
            "factura",
        ),
    ],
)
def test_una_factura_que_no_cuadra_registra_el_dinero_sin_conceder(caso: Caso, alterar, tipo):
    caso.contratar()
    sesion = caso.pasarela.completar_suscripcion(caso.ultima_sesion())
    original = caso.pasarela.facturas[sesion.factura]
    caso.pasarela.facturas[original.id] = replace(original, **alterar(original))
    for _ in range(2):
        caso.avisar_objeto("invoice.paid", original.id)
    [pago] = caso.pagos()
    assert pago["estado"] == "pagado" and caso.anualidades() == []
    assert pago["cobrado_centimos"] == caso.pasarela.facturas[original.id].cobrado_centimos
    [incidencia] = caso.incidencias()
    assert (incidencia["tipo"], incidencia["pago_id"]) == (tipo, pago["id"])
    assert {"esperado", "recibido", "factura"} <= set(incidencia["datos"])
    assert caso.correos() == []


@pytest.mark.parametrize("dias", [365, 366])
def test_un_periodo_de_un_ano_bisiesto_o_no_vale(caso: Caso, dias):
    caso.contratar()
    sesion = caso.pasarela.completar_suscripcion(caso.ultima_sesion())
    f = caso.pasarela.facturas[sesion.factura]
    fin = f.lineas[0].inicio + timedelta(days=dias)
    caso.pasarela.facturas[f.id] = replace(f, lineas=_con_linea(f, fin=fin))
    caso.avisar_objeto("invoice.paid", f.id)
    assert caso.anualidades()[0]["fin"] == fin


def test_una_factura_de_cero_euros_no_es_un_pago(caso: Caso):
    sus = caso.activar()
    antes = caso.recuento()
    caso.renovar(sus, total_centimos=0, cobrado_centimos=0, payment_intent=None)
    assert caso.recuento() == antes


def test_un_solape_queda_en_revision(caso: Caso):
    sus = caso.activar()
    inicio = caso.anualidades()[0]["inicio"] + timedelta(days=30)
    linea = LineaFactura("price_anualbase", 1, inicio, membresia.sumar_meses(inicio, 12))
    caso.renovar(sus, lineas=(linea,))
    assert len(caso.anualidades()) == 1 and caso.pagos()[1]["estado"] == "pagado"
    assert [i["tipo"] for i in caso.incidencias()] == ["concesion_fallida"]


def test_a_una_persona_suspendida_se_le_concede_lo_que_ha_pagado(caso: Caso):
    sus = caso.activar()
    factura = caso.renovar(sus, avisar=False)
    consultar(
        caso.base,
        "UPDATE socios SET suspendido_en = now(), motivo_suspension = 'Prueba de suspensión'",
    )
    caso.avisar_objeto("invoice.paid", factura.id)
    assert len(caso.anualidades()) == 2 and caso.incidencias() == []
    # Y la renovación termina: suspendida, no se le cobra otro año (P28).
    s = caso.suscripcion()
    assert (s["situacion"], s["motivo_fin"]) == ("terminada", "suspension")


def test_con_la_cuenta_de_baja_el_cobro_queda_en_revision(caso: Caso):
    sus = caso.activar()
    consultar(caso.base, "UPDATE cuentas SET estado = 'baja', baja_en = now()")
    caso.renovar(sus)
    assert len(caso.anualidades()) == 1
    assert "cuenta_no_activa" in [i["tipo"] for i in caso.incidencias()]
    s = caso.suscripcion()
    assert (s["situacion"], s["motivo_fin"]) == ("terminada", "baja")
    assert caso.pasarela.suscripciones[sus].cancelada


# ── Suscripciones y avisos ajenos ────────────────────────────────────────────────────────


def test_una_suscripcion_ajena_se_ignora(caso: Caso):
    caso.contratar()
    otra = caso.pasarela.completar_suscripcion(caso.ultima_sesion()).suscripcion
    caso.pasarela.cambiar_suscripcion(otra, cliente="cus_ajeno", metadatos={})
    factura = caso.pasarela.suscripciones[otra].ultima_factura
    caso.avisar_objeto("customer.subscription.updated", otra)
    caso.avisar_objeto("invoice.paid", factura)
    assert caso.anualidades() == [] and caso.incidencias() == []
    estados = caso.filas("SELECT estado FROM eventos_stripe")
    assert {e["estado"] for e in estados} == {"ignorado"}


def test_una_suscripcion_de_un_cliente_nuestro_creada_fuera_abre_una_incidencia(caso: Caso):
    sus = caso.activar()
    cliente = caso.pasarela.suscripciones[sus].cliente
    fuera = replace(caso.pasarela.suscripciones[sus], id="sub_fuera", metadatos={})
    caso.pasarela.suscripciones["sub_fuera"] = fuera
    assert fuera.cliente == cliente
    for _ in range(3):
        caso.avisar_objeto("customer.subscription.updated", "sub_fuera")
    [incidencia] = caso.incidencias()
    assert (incidencia["tipo"], incidencia["cuenta_id"]) == ("suscripcion", caso.cuenta)
    assert len(caso.anualidades()) == 1


def test_un_aviso_de_otro_entorno_no_consulta_ni_concede(caso: Caso):
    caso.contratar()
    sesion = caso.pasarela.completar_suscripcion(caso.ultima_sesion())
    caso.pasarela.llamadas.clear()
    caso.avisar(aviso_objeto("invoice.paid", sesion.factura, livemode=True))
    assert caso.pasarela.llamadas_a("obtener_factura") == [] and caso.anualidades() == []


def test_si_stripe_no_responde_el_aviso_se_repite(caso: Caso):
    caso.contratar()
    sesion = caso.pasarela.completar_suscripcion(caso.ultima_sesion())
    aviso = aviso_objeto("invoice.paid", sesion.factura)
    caso.pasarela.fallar("obtener_factura", PasarelaCaida("sin respuesta"))
    caso.avisar(aviso, 500)
    assert caso.anualidades() == [] and caso.pagos()[0]["estado"] == "pendiente"
    caso.avisar(aviso)
    assert caso.recuento() == UNO


# ── Sin avisos: la página de resultado, anular y revisar (FR-013) ────────────────────────


def test_la_pagina_de_resultado_confirma_sin_esperar_al_aviso(caso: Caso):
    pago_id = caso.contratar().json()["pago_id"]
    sesion = caso.pasarela.completar_suscripcion(caso.ultima_sesion())
    r = caso.persona.get(f"/api/area/yo/pagos/{pago_id}")
    assert r.json()["estado"] == "pagado" and r.json()["renovacion"] == "automatica"
    assert r.json()["membresia"]["alta"] is True
    caso.avisar_objeto("invoice.paid", sesion.factura)
    assert caso.recuento() == UNO


def test_anular_algo_ya_pagado_lo_confirma(caso: Caso):
    pago_id = caso.contratar().json()["pago_id"]
    caso.pasarela.completar_suscripcion(caso.ultima_sesion())
    r = caso.post(f"/api/area/yo/pagos/{pago_id}/anular")
    assert (r.status_code, r.json()["estado"]) == (200, "pagado")
    assert caso.recuento() == UNO and caso.suscripcion()["situacion"] == "vigente"


def test_un_pago_dado_por_caducado_que_se_cobro_queda_concedido_con_incidencia(caso: Caso):
    caso.contratar()
    cs = caso.ultima_sesion()
    caso.avisar_sesion(
        replace(caso.pasarela.sesiones[cs], estado="expired"), "checkout.session.expired"
    )
    assert caso.suscripcion()["situacion"] == "descartada"
    sesion = caso.pasarela.completar_suscripcion(cs)
    caso.avisar_objeto("invoice.paid", sesion.factura)
    assert caso.suscripcion()["situacion"] == "vigente"
    assert len(caso.anualidades()) == 1
    assert [i["tipo"] for i in caso.incidencias()] == ["pago_cerrado"]


# ── `conceder_anualidad` con periodo (R7) ────────────────────────────────────────────────


def _conceder_periodo(caso: Caso, inicio: datetime, fin: datetime, origen: str = "stripe"):
    pago_id = None
    if origen == "stripe":
        ya = consultar(
            caso.base,
            "UPDATE pagos SET estado = 'cancelado' WHERE estado = 'pendiente' RETURNING id",
        )
        del ya
        pago_id, _ = pago_pendiente(
            caso.base, caso.cuenta, estado="pagado", cobrado_centimos=2000, pagado_en=inicio
        )
    return caso.en_base(
        lambda db: membresia.conceder_anualidad(
            db,
            caso.cuenta,
            plan="base",
            origen=origen,
            importe_centimos=2000,
            secreto=ajustes().secreto_carnet,
            motivo="Prueba de periodo" if origen == "cortesia" else None,
            pago_id=pago_id,
            periodo=(inicio, fin),
        )
    )


def test_un_periodo_se_ajusta_al_fin_anterior_por_debajo_de_un_segundo(caso: Caso):
    conceder(caso.base, caso.cuenta)
    [previa] = caso.anualidades()
    inicio = previa["fin"] + timedelta(milliseconds=600)
    _conceder_periodo(caso, inicio, membresia.sumar_meses(inicio, 12))
    assert caso.anualidades()[1]["inicio"] == previa["fin"]


def test_un_periodo_con_hueco_se_respeta_y_uno_que_solapa_se_rechaza(caso: Caso):
    conceder(caso.base, caso.cuenta)
    [previa] = caso.anualidades()
    lejos = _segundos(previa["fin"] + timedelta(days=2))
    _conceder_periodo(caso, lejos, membresia.sumar_meses(lejos, 12))
    assert caso.anualidades()[1]["inicio"] == lejos
    solapa = previa["fin"] - timedelta(days=5)
    with pytest.raises(Conflicto):
        _conceder_periodo(caso, solapa, membresia.sumar_meses(solapa, 12))


def test_solo_stripe_trae_su_periodo(caso: Caso):
    ahora = _segundos(datetime.now(UTC))
    with pytest.raises(membresia.DatoInvalido):
        _conceder_periodo(caso, ahora, membresia.sumar_meses(ahora, 12), origen="cortesia")
