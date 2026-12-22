"""Feature 016 · US8 y US9: resincronizar un socio y conciliar (T055 y T058, research R18)."""

from datetime import UTC, datetime, timedelta

import pytest

from app import cli
from app.pagos.pasarela import PasarelaCaida
from app.services import conciliacion
from tests.automatica import CHECKOUT, MANUAL, Caso, ajustes
from tests.conftest import (
    cliente_pagos,
    conceder,
    consultar,
    crear_admin,
    crear_cliente,
    entrar,
    escribir,
)


@pytest.fixture
def admin(caso: Caso):
    crear_admin(caso.base)
    with cliente_pagos(caso.base, caso.pasarela, ip="203.0.113.80") as c:
        entrar(c)
        yield c


def _resincronizar(caso: Caso, admin):
    return escribir(
        admin, "POST", f"/api/admin/area/socios/{caso.socio()['id']}/resincronizar", json={}
    )


def _conciliar(caso: Caso, horas: float = 24, **kw):
    return conciliacion.conciliar(caso.fabrica(), caso.pasarela, ajustes(), horas, **kw)


# ── Resincronizar (US8) ──────────────────────────────────────────────────────────────────


def test_recupera_lo_que_no_llego_y_lo_cuenta(caso: Caso, admin):
    sus = caso.activar()
    caso.renovar(sus, avisar=False)
    primero = caso.pagos()[0]["stripe_payment_intent_id"]
    caso.pasarela.reembolsar(primero, 500)
    r = _resincronizar(caso, admin)
    assert r.status_code == 200, r.text
    cambios = r.json()["cambios"]
    texto = "\n".join(cambios)
    assert "Nuevo pago n.º 2 de 20,00" in texto
    assert "Anualidad concedida del" in texto
    assert "constan devueltos 5,00" in texto
    assert "«Pagado» a «Reembolsado en parte»" in texto
    assert "Próximo cargo:" in texto
    assert "Se ha abierto una incidencia: «Reembolso»." in cambios
    assert len(r.json()["socio"]["anualidades"]) == 2
    assert r.json()["socio"]["suscripcion"]["estado"] == "activa"
    # Repetirla sin novedades no cambia nada, pero también consta (FR-047).
    recuento = caso.recuento()
    assert _resincronizar(caso, admin).json()["cambios"] == []
    assert caso.recuento() == recuento
    filas = caso.auditoria("socio.resincronizado")
    assert [f["actor_tipo"] for f in filas] == ["administrador"] * 2
    assert filas[0]["datos"]["cambios"] == cambios and filas[1]["datos"]["cambios"] == []
    assert "@" not in str(filas) and "Ana" not in str(filas)


def test_completa_una_cancelacion_pendiente(caso: Caso, admin):
    sus = caso.activar()
    consultar(
        caso.base,
        "UPDATE suscripciones SET situacion = 'terminada', motivo_fin = 'suspension', "
        "desactivada_en = now(), cancelacion_pendiente = true",
    )
    assert (
        "Se ha completado en Stripe la cancelación que estaba pendiente."
        in (_resincronizar(caso, admin).json()["cambios"])
    )
    assert caso.pasarela.suscripciones[sus].cancelada


def test_ve_una_suscripcion_contratada_fuera(caso: Caso, admin):
    from dataclasses import replace

    sus = caso.activar()
    caso.pasarela.suscripciones["sub_fuera"] = replace(
        caso.pasarela.suscripciones[sus], id="sub_fuera", metadatos={}
    )
    cambios = _resincronizar(caso, admin).json()["cambios"]
    assert cambios == ["Se ha abierto una incidencia: «Suscripción por revisar»."]


def test_errores_de_resincronizar(caso: Caso, admin):
    caso.activar()
    caso.pasarela.fallar("listar_suscripciones", PasarelaCaida("sin respuesta"))
    r = _resincronizar(caso, admin)
    assert r.status_code == 503 and "Stripe no responde" in r.json()["error"]
    r = escribir(admin, "POST", "/api/admin/area/socios/99999/resincronizar", json={})
    assert r.status_code == 404
    # Sin pagos configurados, 409.
    with crear_cliente(caso.base, ip="203.0.113.81") as otro:
        entrar(otro)
        assert _resincronizar(caso, otro).status_code == 409
    # Solo la administración (FR-051).
    ruta = f"/api/admin/area/socios/{caso.socio()['id']}/resincronizar"
    assert caso.post(ruta).status_code == 401


def test_un_socio_sin_nada_en_stripe(caso: Caso, admin):
    conceder(caso.base, caso.cuenta)
    assert _resincronizar(caso, admin).json()["cambios"] == []
    assert caso.pasarela.llamadas == []


def test_la_ficha_muestra_la_aceptacion(caso: Caso, admin):
    conceder(caso.base, caso.cuenta)
    ruta = f"/api/admin/area/socios/{caso.socio()['id']}"
    assert admin.get(ruta).json()["suscripcion"] is None
    consultar(caso.base, "DELETE FROM anualidades")
    sus = caso.activar()
    s = admin.get(ruta).json()["suscripcion"]
    assert (s["estado"], s["estado_texto"], s["importe_centimos"]) == ("activa", "Activa", 2000)
    assert s["stripe_subscription_id"] == sus and s["condiciones_version"] == "pendiente"
    assert s["aceptada_en"] and s["proximo_cargo_en"] and s["plan"]["codigo"] == "base"
    caso.cambiar("manual")
    s = admin.get(ruta).json()["suscripcion"]
    assert (s["estado"], s["motivo_texto"]) == ("desactivada", "La desactivó la persona.")


# ── Conciliar (US9) ──────────────────────────────────────────────────────────────────────


def _envejecer(caso: Caso) -> None:
    consultar(caso.base, "UPDATE pagos SET creado_en = creado_en - interval '3 days'")
    consultar(caso.base, "UPDATE suscripciones SET creado_en = creado_en - interval '3 days'")


def test_recupera_un_alta_sin_ningun_aviso(caso: Caso):
    caso.activar(avisar=False)
    _envejecer(caso)
    r = _conciliar(caso)
    assert (r.revisados, r.confirmados, r.errores) == (1, 1, 0)
    assert len(caso.anualidades()) == 1 and caso.suscripcion()["situacion"] == "vigente"
    recuento = caso.recuento()
    r = _conciliar(caso)
    assert caso.recuento() == recuento and r.errores == 0


def test_recupera_una_renovacion_vencida(caso: Caso):
    sus = caso.activar(ahora=datetime.now(UTC) - timedelta(days=367))
    caso.renovar(sus, avisar=False)
    assert caso.bloque()["estado"] == "cobrando"
    r = _conciliar(caso)
    assert (r.renovaciones, r.errores) == (1, 0)
    assert len(caso.anualidades()) == 2 and caso.bloque()["estado"] == "activa"


def test_recupera_una_factura_de_una_renovacion_ya_terminada(caso: Caso):
    """Stripe cobró y después se canceló, y ninguno de los dos avisos llegó bien."""
    sus = caso.activar(ahora=datetime.now(UTC) - timedelta(days=367))
    caso.renovar(sus, avisar=False)
    caso.pasarela.cambiar_suscripcion(sus, estado="canceled")
    caso.avisar_objeto("customer.subscription.deleted", sus)
    assert caso.suscripcion()["situacion"] == "terminada" and len(caso.anualidades()) == 1
    assert _conciliar(caso).errores == 0
    assert len(caso.anualidades()) == 2


def test_recupera_activaciones_cancelaciones_y_reembolsos(caso: Caso):
    # Una activación diferida terminada en Stripe sin aviso.
    conceder(caso.base, caso.cuenta)
    consultar(caso.base, "UPDATE anualidades SET fin = now() + interval '100 days'")
    caso.contratar()
    caso.pasarela.completar_suscripcion(caso.ultima_sesion())
    _envejecer(caso)
    r = _conciliar(caso)
    assert (r.activaciones, r.errores) == (1, 0)
    assert caso.bloque()["estado"] == "activa"
    # Un reembolso sin aviso y la cancelación que provoca.
    sus = caso.suscripcion()["stripe_subscription_id"]
    caso.renovar(sus)
    intento = caso.pagos()[-1]["stripe_payment_intent_id"]
    caso.pasarela.reembolsar(intento, 2000)
    r = _conciliar(caso)
    assert (r.cobros, r.cobros_cambiados, r.cancelaciones, r.errores) == (1, 1, 1, 0)
    assert caso.pasarela.suscripciones[sus].cancelada
    assert caso.pagos()[-1]["estado"] == "reembolsado"
    # Otra vuelta no encuentra nada que cambiar.
    recuento = caso.recuento()
    r = _conciliar(caso)
    assert (r.cobros_cambiados, r.cancelaciones, r.errores) == (0, 0, 0)
    assert caso.recuento() == recuento


def test_al_dia_no_consulta_ninguna_suscripcion(caso: Caso):
    caso.activar()
    caso.pasarela.llamadas.clear()
    r = _conciliar(caso)
    assert (r.renovaciones, r.errores) == (0, 0)
    assert [nombre for nombre, _ in caso.pasarela.llamadas] == ["cobros_con_cambios"]


def test_un_fallo_no_impide_lo_demas(caso: Caso):
    sus = caso.activar(ahora=datetime.now(UTC) - timedelta(days=367))
    intento = caso.pagos()[0]["stripe_payment_intent_id"]
    caso.renovar(sus, avisar=False)
    caso.pasarela.reembolsar(intento, 500)
    caso.pasarela.fallar("listar_facturas", PasarelaCaida("sin respuesta"))
    r = _conciliar(caso)
    assert r.errores == 1 and r.cobros_cambiados == 1
    [p] = caso.filas("SELECT * FROM procesos WHERE nombre = 'conciliar-pagos'")
    assert "1 operación" in p["ultimo_error"] and p["ultimo_exito_en"] is None
    assert _conciliar(caso).errores == 0
    assert len(caso.anualidades()) == 2
    [p] = caso.filas("SELECT * FROM procesos WHERE nombre = 'conciliar-pagos'")
    assert p["ultimo_exito_en"] is not None


def test_nunca_cobra_ni_reembolsa(caso: Caso):
    caso.post(CHECKOUT, **MANUAL)
    _envejecer(caso)
    antes = len(caso.pasarela.llamadas)
    _conciliar(caso)
    escrituras = {n for n, _ in caso.pasarela.llamadas[antes:]} & {
        "crear_sesion",
        "crear_sesion_suscripcion",
        "crear_cliente",
        "cambiar_cancelacion",
    }
    assert escrituras == set()


def test_la_orden_da_un_resumen_sin_datos_personales(caso: Caso, monkeypatch, capsys):
    caso.activar(avisar=False)
    _envejecer(caso)
    monkeypatch.setattr(cli, "get_settings", lambda: ajustes(database_url=caso.base))
    monkeypatch.setattr(cli, "pasarela_de", lambda _: caso.pasarela)
    assert cli.main(["conciliar-pagos"]) == 0
    salida = capsys.readouterr().out
    assert "Confirmados: 1" in salida and "Errores: 0" in salida
    for dato in ("Ana", "@", "sub_", "cus_", "pi_"):
        assert dato not in salida
    caso.pasarela.fallar("cobros_con_cambios", PasarelaCaida("sin respuesta"))
    assert cli.main(["conciliar-pagos", "--horas", "1"]) == 1
    assert "Errores: 1" in capsys.readouterr().out


@pytest.mark.parametrize("donde", ["obtener_sesion", "cancelar_suscripcion"])
def test_un_error_inesperado_tampoco_impide_lo_demas(caso: Caso, donde):
    """No solo los de Stripe: un dato raro o la base no paran la conciliación (FR-050)."""
    sus = caso.activar(ahora=datetime.now(UTC) - timedelta(days=367))
    intento = caso.pagos()[0]["stripe_payment_intent_id"]
    caso.pasarela.reembolsar(intento, 500)
    if donde == "obtener_sesion":
        consultar(
            caso.base,
            "UPDATE suscripciones SET situacion = 'terminada', "
            "motivo_fin = 'persona', desactivada_en = now()",
        )
        caso.post(CHECKOUT, **MANUAL)
        _envejecer(caso)
    else:
        consultar(
            caso.base,
            "UPDATE suscripciones SET situacion = 'terminada', "
            "motivo_fin = 'suspension', desactivada_en = now(), cancelacion_pendiente = true",
        )
    # La cancelación se reintenta en la misma pasada, tras aplicar la devolución: falla las dos.
    caso.pasarela.fallar(donde, KeyError("lines"), veces=1 if donde == "obtener_sesion" else 2)
    r = _conciliar(caso)
    assert (r.errores, r.cobros_cambiados) == (1, 1)
    [p] = caso.filas("SELECT * FROM procesos WHERE nombre = 'conciliar-pagos'")
    assert "1 operación" in p["ultimo_error"]
    assert _conciliar(caso).errores == 0
    assert donde == "obtener_sesion" or caso.pasarela.suscripciones[sus].cancelada
