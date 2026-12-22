"""Feature 016 · US7: reembolsos y disputas (T052, research R16, P30, FR-040–FR-045)."""

import random
from datetime import date, timedelta

import pytest

from app.pagos.pasarela import CobroPasarela
from app.services.economia import estado_de
from tests.automatica import CHECKOUT, MANUAL, Caso
from tests.conftest import cliente_pagos, consultar, crear_admin, entrar


@pytest.fixture
def admin(caso: Caso):
    crear_admin(caso.base)
    with cliente_pagos(caso.base, caso.pasarela, ip="203.0.113.80") as c:
        entrar(c)
        yield c


def _pagar_unico(caso: Caso) -> str:
    assert caso.post(CHECKOUT, **MANUAL).status_code == 201
    cs = caso.ultima_sesion()
    caso.avisar_sesion(caso.pasarela.completar(cs))
    return caso.pasarela.cobrar_unico(cs)


def _pagar_automatico(caso: Caso) -> str:
    caso.activar()
    return caso.pagos()[-1]["stripe_payment_intent_id"]


@pytest.mark.parametrize("pagar", [_pagar_unico, _pagar_automatico])
def test_un_reembolso_parcial_solo_abre_una_incidencia(caso: Caso, pagar):
    intento = pagar(caso)
    caso.pasarela.reembolsar(intento, 500)
    for tipo in ("charge.refunded", "refund.updated", "charge.refunded"):
        caso.avisar_cobro(intento, tipo)
    [pago] = caso.pagos()
    assert (pago["estado"], pago["reembolsado_centimos"]) == ("reembolsado_parcial", 500)
    assert caso.anualidades()[0]["revocada_en"] is None
    [incidencia] = caso.incidencias()
    assert incidencia["tipo"] == "reembolso" and "5,00" in incidencia["detalle"]
    assert len(caso.auditoria("pago.reembolsado")) == 1
    assert caso.membresia()["membresia"]["estado"] == "activa"
    # Un segundo reembolso no se suma dos veces ni abre otra incidencia: actualiza la que hay.
    caso.pasarela.reembolsar(intento, 700)
    caso.avisar_cobro(intento)
    assert caso.pagos()[0]["reembolsado_centimos"] == 1200
    [incidencia] = caso.incidencias()
    assert "12,00" in incidencia["detalle"] and incidencia["version"] == 2


def test_un_reembolso_total_revoca_y_desactiva(caso: Caso):
    intento = _pagar_automatico(caso)
    [sus] = caso.pasarela.suscripciones
    caso.pasarela.reembolsar(intento, 500)
    caso.avisar_cobro(intento)
    caso.pasarela.reembolsar(intento, 1500)  # acumulado: ya es el total (FR-041)
    caso.avisar_cobro(intento)
    assert caso.pagos()[0]["estado"] == "reembolsado"
    [anualidad] = caso.anualidades()
    assert anualidad["revocada_en"] is not None and anualidad["revocada_por"] is None
    assert "Reembolso total" in anualidad["motivo_revocacion"]
    s = caso.suscripcion()
    assert (s["situacion"], s["motivo_fin"], s["cancelacion_pendiente"]) == (
        "terminada",
        "reembolso",
        False,
    )
    assert caso.pasarela.suscripciones[sus].cancelada
    # Solo tenía esa anualidad: con ella revocada no es socio (regla de la 014).
    assert caso.membresia()["membresia"]["estado"] == "sin_membresia"
    [fila] = caso.auditoria("anualidad.revocada")
    assert fila["actor_tipo"] == "sistema"
    recuento = caso.recuento()
    caso.avisar_cobro(intento)
    assert caso.recuento() == recuento and len(caso.auditoria("anualidad.revocada")) == 1


def test_reembolsar_un_ano_ya_terminado_no_toca_la_renovacion(caso: Caso):
    sus = caso.activar()
    caso.renovar(sus)
    consultar(
        caso.base,
        "UPDATE anualidades SET inicio = inicio - interval '3 years', "
        "fin = fin - interval '3 years' WHERE id = (SELECT min(id) FROM anualidades)",
    )
    intento = caso.pagos()[0]["stripe_payment_intent_id"]
    caso.pasarela.reembolsar(intento, 2000)
    caso.avisar_cobro(intento)
    vieja, nueva = caso.anualidades()
    assert vieja["revocada_en"] is not None and nueva["revocada_en"] is None
    assert caso.suscripcion()["situacion"] == "vigente"


def test_un_reembolso_que_falla_despues_corrige_el_importe_sin_restaurar(caso: Caso):
    intento = _pagar_unico(caso)
    caso.pasarela.reembolsar(intento, 2000)
    caso.avisar_cobro(intento)
    caso.pasarela.reembolsar(intento, -2000)
    caso.avisar_cobro(intento, "refund.failed")
    [pago] = caso.pagos()
    assert (pago["estado"], pago["reembolsado_centimos"]) == ("pagado", 0)
    assert caso.anualidades()[0]["revocada_en"] is not None  # FR-044
    [incidencia] = caso.incidencias()
    assert "no se restaura" in incidencia["detalle"] and incidencia["estado"] == "abierta"


def test_una_disputa_ganada_devuelve_el_estado_anterior(caso: Caso):
    intento = _pagar_automatico(caso)
    caso.pasarela.disputar(intento)
    caso.avisar_cobro(intento, "charge.dispute.created")
    pago = caso.pagos()[0]
    assert (pago["estado"], pago["disputa_estado"]) == ("disputado", "needs_response")
    # Ni la anualidad ni la renovación cambian (FR-043).
    assert caso.anualidades()[0]["revocada_en"] is None
    assert caso.suscripcion()["situacion"] == "vigente"
    assert [i["tipo"] for i in caso.incidencias()] == ["disputa"]
    caso.pasarela.disputar(intento, "won")
    caso.avisar_cobro(intento, "charge.dispute.closed")
    assert caso.pagos()[0]["estado"] == "pagado"
    [incidencia] = caso.incidencias()
    assert "a favor de la asociación" in incidencia["detalle"]


def test_una_disputa_perdida_consta(caso: Caso, admin):
    intento = _pagar_unico(caso)
    caso.pasarela.disputar(intento, "lost")
    caso.avisar_cobro(intento, "charge.dispute.closed")
    [pago] = caso.pagos()
    assert pago["estado"] == "disputado"
    ficha = admin.get(f"/api/admin/area/pagos/{pago['id']}").json()
    assert (ficha["estado_texto"], ficha["disputa"]) == ("Disputa perdida", "Perdida")
    assert caso.anualidades()[0]["revocada_en"] is None


def test_la_ficha_dice_que_la_revoco_el_sistema(caso: Caso, admin):
    """Nadie del panel la revocó: no puede constar «un usuario borrado» (FR-052)."""
    intento = _pagar_unico(caso)
    caso.pasarela.reembolsar(intento, 2000)
    caso.avisar_cobro(intento)
    [socio] = admin.get("/api/admin/area/socios").json()["elementos"]
    [anualidad] = admin.get(f"/api/admin/area/socios/{socio['id']}").json()["anualidades"]
    assert anualidad["revocada_por"] == "el sistema"
    assert anualidad["motivo_revocacion"] == "Reembolso total de la cuota en Stripe."


def test_avisos_repetidos_y_desordenados_dan_el_mismo_resultado(caso: Caso):
    intento = _pagar_unico(caso)
    caso.pasarela.reembolsar(intento, 300)
    caso.pasarela.disputar(intento)
    tipos = [
        "charge.refunded",
        "refund.updated",
        "charge.dispute.created",
        "charge.dispute.updated",
    ]
    azar = random.Random(16)  # noqa: S311 (solo ordena los avisos de la prueba)
    for _ in range(10):
        caso.avisar_cobro(intento, azar.choice(tipos))
    [pago] = caso.pagos()
    # Con un reembolso y una disputa a la vez, prevalece la disputa (FR-040).
    assert (pago["estado"], pago["reembolsado_centimos"]) == ("disputado", 300)
    assert sorted(i["tipo"] for i in caso.incidencias()) == ["disputa", "reembolso"]


@pytest.mark.parametrize(
    ("reembolsado", "disputa", "estado"),
    [
        (0, None, "pagado"),
        (1, None, "reembolsado_parcial"),
        (2000, None, "reembolsado"),
        (2000, "under_review", "disputado"),
        (500, "lost", "disputado"),
        (500, "won", "reembolsado_parcial"),
        (0, "warning_closed", "pagado"),
    ],
)
def test_estado_economico(reembolsado, disputa, estado):
    assert estado_de(2000, reembolsado, disputa) == estado


def test_un_cobro_ajeno_a_la_cuota_se_ignora(caso: Caso):
    sus = caso.activar()
    recuento = caso.recuento()
    # Uno de otro cliente y otro del mismo, por algo que no es la cuota (FR-045).
    for intento, cliente in (
        ("pi_ajeno", "cus_ajeno"),
        ("pi_camiseta", caso.pasarela.suscripciones[sus].cliente),
        ("pi_sin_cliente", None),
    ):
        caso.pasarela.cobros[intento] = CobroPasarela(intento, cliente, 1500, 1500)
        caso.avisar_cobro(intento)
    assert caso.recuento() == recuento
    [ultimo] = caso.filas("SELECT estado FROM eventos_stripe ORDER BY id DESC LIMIT 1")
    assert ultimo["estado"] == "ignorado"


@pytest.mark.parametrize("automatica", [True, False])
def test_un_reembolso_que_llega_antes_que_el_cobro(caso: Caso, automatica):
    """Se perdió el aviso del cobro: se aplica primero lo que falta y después el reembolso."""
    if automatica:
        caso.contratar()
        sesion = caso.pasarela.completar_suscripcion(caso.ultima_sesion())
        intento = caso.pasarela.facturas[sesion.factura].payment_intent
    else:
        caso.post(CHECKOUT, **MANUAL)
        caso.pasarela.completar(caso.ultima_sesion())
        intento = caso.pasarela.cobrar_unico(caso.ultima_sesion())
    caso.pasarela.reembolsar(intento, 2000)
    caso.avisar_cobro(intento)
    [pago] = caso.pagos()
    assert (pago["estado"], pago["reembolsado_centimos"]) == ("reembolsado", 2000)
    [anualidad] = caso.anualidades()
    assert anualidad["revocada_en"] is not None


def test_reembolsar_un_pago_en_revision(caso: Caso):
    """Sin anualidad no hay nada que revocar: solo se refleja (Edge Cases)."""
    caso.post(CHECKOUT, **MANUAL)
    cs = caso.ultima_sesion()
    caso.avisar_sesion(caso.pasarela.completar(cs, importe_centimos=1500))
    intento = caso.pasarela.cobrar_unico(cs)
    caso.pasarela.reembolsar(intento, 1500)
    caso.avisar_cobro(intento)
    assert caso.pagos()[0]["estado"] == "reembolsado" and caso.anualidades() == []
    assert {i["tipo"] for i in caso.incidencias()} == {"importe", "reembolso"}


def test_el_neto_resta_los_reembolsos_y_no_las_disputas(caso: Caso, admin):
    sus = caso.activar()
    caso.renovar(sus)
    uno, dos = [p["stripe_payment_intent_id"] for p in caso.pagos()]
    caso.pasarela.reembolsar(uno, 500)
    caso.avisar_cobro(uno)
    caso.pasarela.disputar(dos, "lost")
    caso.avisar_cobro(dos, "charge.dispute.closed")
    hoy = date.today()
    r = admin.get(
        "/api/admin/area/resumen",
        params={"desde": hoy - timedelta(days=2), "hasta": hoy + timedelta(days=2)},
    )
    cuotas = r.json()["cuotas"]
    assert cuotas["cobradas"]["importe_centimos"] == 4000
    assert (cuotas["reembolsado_centimos"], cuotas["neto_centimos"]) == (500, 3500)
    csv = admin.get("/api/admin/area/pagos/exportar").text
    assert "Reembolsado en parte" in csv and "Disputa perdida" in csv


def test_mis_pagos_dice_lo_devuelto(caso: Caso):
    intento = _pagar_unico(caso)
    caso.pasarela.reembolsar(intento, 500)
    caso.avisar_cobro(intento)
    [pago] = caso.persona.get("/api/area/yo/pagos").json()["pagos"]
    assert (pago["estado_texto"], pago["reembolsado_centimos"]) == ("Reembolsado en parte", 500)


def test_el_panel_no_puede_reembolsar_ni_cobrar(caso: Caso):
    """Ninguna ruta de escritura sobre pagos o renovaciones en el panel (FR-045)."""
    from app.main import create_app
    from tests.automatica import ajustes

    rutas = create_app(ajustes(entorno="desarrollo")).openapi()["paths"]
    escrituras = {
        ruta
        for ruta, metodos in rutas.items()
        if ruta.startswith("/api/admin/area/") and set(metodos) - {"get"}
    }
    assert not [r for r in escrituras if "/pagos" in r or "reembols" in r or "renovacion" in r]
