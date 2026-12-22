"""Feature 016 · US6: cambiar de modo sin pagar dos veces (T039, research R4 y FR-030–FR-032)."""

import threading
from datetime import UTC, datetime, timedelta

import pytest

from app.pagos.pasarela import PasarelaCaida
from app.services.fechas import a_iso
from tests.automatica import AUTOMATICA, CHECKOUT, MANUAL, Caso
from tests.conftest import (
    cliente_pagos,
    conceder,
    consultar,
    crear_admin,
    crear_cliente,
    entrar,
    entrar_cuenta,
    escribir,
    escribir_cuenta,
    pago_pendiente,
    preparar_rutas,
)

DESCARTAR = "/api/area/yo/renovacion/descartar"


def _con_anualidad(caso: Caso, fin: datetime, origen: str = "cortesia") -> datetime:
    """Una anualidad que termina justo ahí."""
    conceder(caso.base, caso.cuenta)
    consultar(
        caso.base,
        "UPDATE anualidades SET inicio = CAST(:f AS timestamptz) - interval '1 year', fin = :f",
        f=fin,
    )
    if origen == "stripe":
        pago_id, _ = pago_pendiente(
            caso.base, caso.cuenta, estado="pagado", cobrado_centimos=2000, pagado_en=fin
        )
        consultar(
            caso.base,
            "UPDATE anualidades SET origen = 'stripe', motivo = NULL, medio = NULL, "
            "registrada_por = NULL, pago_id = :p, importe_centimos = 2000",
            p=pago_id,
        )
    return caso.anualidades()[0]["fin"]


def _en(dias: float) -> datetime:
    return (datetime.now(UTC) + timedelta(days=dias)).replace(microsecond=0)


# ── Activarla con la cuota ya pagada (R4) ────────────────────────────────────────────────


@pytest.mark.parametrize("origen", ["cortesia", "stripe"])
def test_empieza_en_el_fin_exacto_sin_cobrar_hoy(caso: Caso, origen):
    fin = _con_anualidad(caso, _en(100), origen)
    pagos_antes = len(caso.pagos())
    d = caso.membresia()["automatica"]
    assert (d["disponible"], d["primer_cargo_en"]) == (True, a_iso(fin))
    r = caso.contratar()
    assert r.status_code == 201, r.text
    assert r.json()["pago_id"] is None
    assert len(caso.pagos()) == pagos_antes  # hoy no se cobra: no hay pago que registrar
    [llamada] = caso.pasarela.llamadas_a("crear_sesion_suscripcion")
    assert llamada["primer_cargo_en"] == fin
    assert "Hoy no se cobra nada" in llamada["aviso"] and "20,00" in llamada["aviso"]
    assert "pago_id" not in llamada["metadatos"]
    assert caso.bloque()["estado"] == "sin_terminar"

    sesion = caso.pasarela.completar_suscripcion(caso.ultima_sesion())
    caso.avisar_sesion(sesion)
    bloque = caso.bloque()
    assert (bloque["estado"], bloque["proximo_cargo_en"]) == ("activa", a_iso(fin))
    assert caso.correos()[-1] == "renovacion_activada"
    assert len(caso.anualidades()) == 1 and len(caso.pagos()) == pagos_antes
    # Repetir el aviso no reenvía el correo.
    recuento = caso.recuento()
    caso.avisar_objeto("customer.subscription.updated", sesion.suscripcion)
    assert caso.recuento() == recuento

    # Y al llegar el día, el cargo concede un año contiguo.
    caso.renovar(sesion.suscripcion)
    primera, segunda = caso.anualidades()
    assert segunda["inicio"] == primera["fin"] == fin


def test_un_fin_con_milisegundos_no_deja_huecos(caso: Caso):
    fin = _con_anualidad(caso, _en(100) + timedelta(milliseconds=437))
    caso.contratar()
    sesion = caso.pasarela.completar_suscripcion(caso.ultima_sesion())
    caso.avisar_sesion(sesion)
    assert caso.bloque()["estado"] == "activa"
    caso.renovar(sesion.suscripcion)
    assert caso.anualidades()[1]["inicio"] == fin


@pytest.mark.parametrize(
    ("dias", "disponible", "texto"),
    [
        (1.9, False, "ya no da tiempo"),
        (2.1, True, None),
        (364, True, None),
        (380, False, "Podrás activar la renovación automática a partir"),
    ],
)
def test_los_margenes_de_48_horas_y_un_ano(caso: Caso, dias, disponible, texto):
    _con_anualidad(caso, _en(dias))
    d = caso.membresia()["automatica"]
    assert d["disponible"] is disponible
    r = caso.contratar()
    if disponible:
        assert d["motivo"] is None and r.status_code == 201
    else:
        assert texto in d["motivo"]
        assert (r.status_code, r.json()["error"]) == (409, d["motivo"])
        assert caso.suscripciones() == [] and caso.pasarela.llamadas == []


def test_tras_un_pago_manual_se_activa_para_el_ano_siguiente(caso: Caso):
    """Recién pagada la cuota, el fin está a un año justo: cabe en el margen de Stripe."""
    caso.post(CHECKOUT, **MANUAL)
    caso.avisar_sesion(caso.pasarela.completar(caso.ultima_sesion()))
    assert len(caso.anualidades()) == 1
    r = caso.contratar()
    assert r.status_code == 201, r.text
    assert r.json()["pago_id"] is None


# ── La activación sin terminar ───────────────────────────────────────────────────────────


def test_continuar_y_descartar(caso: Caso):
    _con_anualidad(caso, _en(100))
    url = caso.contratar().json()["checkout_url"]
    bloque = caso.bloque()
    assert (bloque["checkout_url"], bloque["acciones"]) == (url, ["continuar", "descartar"])
    r = caso.post(DESCARTAR)
    assert (r.status_code, r.json()["estado"]) == (200, "ninguna")
    assert caso.pasarela.sesiones[caso.ultima_sesion()].estado == "expired"
    assert caso.suscripcion()["situacion"] == "descartada"
    assert caso.post(DESCARTAR).status_code == 409


def test_descartar_una_que_ya_se_termino_la_activa(caso: Caso):
    _con_anualidad(caso, _en(100))
    caso.contratar()
    caso.pasarela.completar_suscripcion(caso.ultima_sesion())
    assert caso.post(DESCARTAR).status_code == 409
    assert caso.bloque()["estado"] == "activa"


def test_descartar_sin_respuesta_de_stripe(caso: Caso):
    _con_anualidad(caso, _en(100))
    caso.contratar()
    caso.pasarela.fallar("caducar_sesion", PasarelaCaida("sin respuesta"))
    assert caso.post(DESCARTAR).status_code == 503
    assert caso.bloque()["estado"] == "sin_terminar"


def test_empezar_otra_operacion_cierra_antes_la_activacion(caso: Caso):
    _con_anualidad(caso, _en(100))
    caso.contratar()
    primera = caso.ultima_sesion()
    assert caso.contratar(plan="colaborador").status_code == 201
    assert caso.pasarela.sesiones[primera].estado == "expired"
    assert [s["situacion"] for s in caso.suscripciones()] == ["descartada", "pendiente"]
    # Si Stripe no la cierra, no se empieza otra.
    caso.pasarela.fallar("caducar_sesion", PasarelaCaida("sin respuesta"))
    assert caso.contratar().status_code == 503
    assert [s["situacion"] for s in caso.suscripciones()] == ["descartada", "pendiente"]


def test_una_peticion_rechazada_no_cierra_la_activacion(caso: Caso):
    _con_anualidad(caso, _en(100))
    caso.contratar()
    consultar(caso.base, "UPDATE planes_socio SET visible = false WHERE codigo = 'colaborador'")
    assert caso.contratar(plan="colaborador").status_code == 409
    assert caso.bloque()["estado"] == "sin_terminar"
    assert caso.pasarela.llamadas_a("caducar_sesion") == []


def test_una_activacion_caducada_se_descarta_sola(caso: Caso):
    _con_anualidad(caso, _en(100))
    caso.contratar()
    caso.avisar_sesion(caso.pasarela.caducar(caso.ultima_sesion()), "checkout.session.expired")
    assert caso.suscripcion()["situacion"] == "descartada"
    assert caso.bloque()["estado"] == "ninguna"


# ── No se paga dos veces (FR-030 y FR-031) ───────────────────────────────────────────────


def test_con_la_automatica_activa_no_se_paga_a_mano_ni_se_cambia_de_modalidad(caso: Caso):
    caso.activar()
    d = caso.membresia()
    assert d["bloqueo"]["motivo"] == "renovacion_automatica"
    for datos in (MANUAL, {**MANUAL, "plan": "colaborador"}, {**AUTOMATICA, "plan": "colaborador"}):
        r = caso.post(CHECKOUT, **datos)
        assert r.status_code == 409 and "renovación automática" in r.json()["error"]
    assert len(caso.pagos()) == 1


def test_el_panel_tampoco_registra_otra_anualidad(caso: Caso):
    caso.activar()
    crear_admin(caso.base)
    alta = {
        "plan": "base",
        "origen": "manual",
        "importe_centimos": 2000,
        "medio": "efectivo",
        "motivo": "Pago en mano",
        "inicio_previsto": a_iso(caso.anualidades()[0]["fin"]),
    }
    with crear_cliente(caso.base, ip="203.0.113.97") as admin:
        entrar(admin)
        ruta = f"/api/admin/area/cuentas/{caso.cuenta}/anualidades"
        r = escribir(admin, "POST", ruta, json=alta)
        assert r.status_code == 409 and "renovación automática" in r.json()["error"]
        assert len(caso.anualidades()) == 1
        assert caso.cambiar("manual").status_code == 200
        r = escribir(admin, "POST", ruta, json=alta)
        assert r.status_code == 201, r.text
    assert len(caso.anualidades()) == 2
    # Con el año siguiente ya pagado de otra forma, no se reanuda (FR-024).
    assert "reanudar" not in caso.bloque()["acciones"]


def test_con_la_renovacion_desactivada_se_contrata_otra_y_la_sustituye(caso: Caso):
    antigua = caso.activar()
    caso.cambiar("manual")
    consultar(
        caso.base,
        "UPDATE anualidades SET inicio = inicio - interval '100 days', "
        "fin = fin - interval '100 days'",
    )
    consultar(caso.base, "UPDATE suscripciones SET periodo_fin = periodo_fin - interval '100 days'")
    r = caso.contratar(plan="colaborador")
    assert r.status_code == 201, r.text
    sesion = caso.pasarela.completar_suscripcion(caso.ultima_sesion())
    caso.avisar_sesion(sesion)
    vieja, nueva = caso.suscripciones()
    assert (vieja["situacion"], vieja["motivo_fin"]) == ("terminada", "sustituida")
    assert (nueva["situacion"], nueva["importe_centimos"]) == ("vigente", 3500)
    # Se cancela en Stripe tras el aviso: nunca dos que cobren.
    assert caso.pasarela.suscripciones[antigua].cancelada
    assert caso.suscripciones()[0]["cancelacion_pendiente"] is False


def test_pagar_a_mano_con_una_activacion_a_medias_deja_una_sola_operacion(caso: Caso):
    """La cuota ya ha terminado; la activación diferida que quedó abierta se cierra antes."""
    _con_anualidad(caso, _en(100))
    caso.contratar()
    consultar(
        caso.base,
        "UPDATE anualidades SET inicio = inicio - interval '200 days', "
        "fin = fin - interval '200 days'",
    )
    assert caso.post(CHECKOUT, **MANUAL).status_code == 201
    assert caso.suscripcion()["situacion"] == "descartada"
    assert [p["renovacion"] for p in caso.pagos()] == ["manual"]


def test_un_pago_manual_abierto_que_se_cobra_despues_de_activar(caso: Caso):
    """Cobrados los dos: la renovación termina, porque ya hay otro año pagado (FR-024, R11)."""
    caso.post(CHECKOUT, **MANUAL)
    manual = caso.ultima_sesion()
    [pago] = caso.pagos()
    consultar(caso.base, "UPDATE pagos SET estado = 'cancelado' WHERE id = :i", i=pago["id"])
    sus = caso.activar()
    caso.avisar_sesion(caso.pasarela.completar(manual))
    assert len(caso.anualidades()) == 2
    caso.avisar_objeto("customer.subscription.updated", sus)
    s = caso.suscripcion()
    assert (s["situacion"], s["motivo_fin"]) == ("terminada", "sustituida")
    assert caso.pasarela.suscripciones[sus].cancelada


def test_activar_a_la_vez_desde_dos_pestanas(caso: Caso):
    _con_anualidad(caso, _en(100))
    clientes = [cliente_pagos(caso.base, caso.pasarela, ip=f"203.0.113.{n}") for n in (98, 99)]
    for c in clientes:
        assert entrar_cuenta(c).status_code == 200
        preparar_rutas(c, "GET", "/api/area/yo/membresia", 200)
    salida = threading.Barrier(2)
    respuestas = []

    def pedir(c, plan):
        salida.wait()
        datos = {**AUTOMATICA, "plan": plan}
        respuestas.append(escribir_cuenta(c, "POST", CHECKOUT, json=datos).status_code)

    hilos = [
        threading.Thread(target=pedir, args=(c, p))
        for c, p in zip(clientes, ("base", "colaborador"), strict=True)
    ]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    assert set(respuestas) <= {201, 409} and 201 in respuestas
    vivas = [s for s in caso.suscripciones() if s["situacion"] == "pendiente"]
    assert len(vivas) == 1
    abiertas = [s for s in caso.pasarela.sesiones.values() if s.estado == "open"]
    assert [s.id for s in abiertas] == [vivas[0]["stripe_checkout_id"]]


def test_dos_suscripciones_completadas_dejan_una_vigente(caso: Caso):
    """Dos sesiones de Stripe terminadas a la vez: la segunda se cancela, con incidencia."""
    caso.contratar()
    primera = caso.ultima_sesion()
    consultar(caso.base, "UPDATE pagos SET estado = 'cancelado'")
    consultar(caso.base, "UPDATE suscripciones SET situacion = 'descartada'")
    una = caso.activar()
    otra = caso.pasarela.completar_suscripcion(primera)
    caso.avisar_sesion(otra)
    assert {s["situacion"] for s in caso.suscripciones()} == {"vigente", "terminada"}
    assert caso.pasarela.suscripciones[otra.suscripcion].cancelada
    assert not caso.pasarela.suscripciones[una].cancelada
    assert "suscripcion" in [i["tipo"] for i in caso.incidencias()]


def test_con_un_pago_manual_abierto_no_se_reanuda(caso: Caso):
    """Las dos cosas a la vez cobrarían dos veces el mismo año (FR-030)."""
    caso.activar()
    caso.cambiar("manual")
    assert "reanudar" in caso.bloque()["acciones"]
    assert caso.post(CHECKOUT, **MANUAL).status_code == 201
    assert "reanudar" not in caso.bloque()["acciones"]
    antes = caso.suscripcion()
    r = caso.cambiar("automatica")
    assert r.status_code == 409 and "Tienes un pago sin terminar" in r.json()["error"]
    assert caso.suscripcion() == antes


def test_un_pago_manual_que_se_completa_tras_reanudar_detiene_la_renovacion(caso: Caso):
    """Reanudada en el portal, que no sabe del pago abierto: el año que ya pagó manda (R11)."""
    sus = caso.activar()
    caso.cambiar("manual")
    caso.post(CHECKOUT, **MANUAL)
    manual = caso.ultima_sesion()
    caso.pasarela.cambiar_suscripcion(sus, cancelar_al_final=False)
    caso.avisar_objeto("customer.subscription.updated", sus)
    assert caso.bloque()["estado"] == "activa"
    caso.avisar_sesion(caso.pasarela.completar(manual))
    s = caso.suscripcion()
    assert (s["situacion"], s["motivo_fin"], s["cancelacion_pendiente"]) == (
        "terminada",
        "sustituida",
        False,
    )
    assert caso.pasarela.suscripciones[sus].cancelada
    assert len(caso.anualidades()) == 2 and caso.incidencias() == []
