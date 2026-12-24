"""Feature 017 · US8: salud de los procesos y cifras del resumen (FR-037–FR-039; T051)."""

from datetime import UTC, datetime, timedelta

import pytest
from pydantic import SecretStr

from app.correo.transporte import ErrorPermanente
from app.services import lotes
from tests.conftest import (
    conceder,
    consultar,
    crear_admin,
    crear_cliente,
    crear_cuenta,
    entrar,
)

AHORA = datetime(2028, 3, 3, 12, tzinfo=UTC)
HORA = timedelta(hours=1)


def _salud(a, horas=3, ahora=AHORA, stripe=False) -> dict[str, lotes.Salud]:
    ajustes = a.ajustes
    if stripe:
        ajustes = ajustes.model_copy(
            update={"stripe_secret_key": SecretStr("x"), "stripe_webhook_secret": SecretStr("x")}
        )
    return a.en_base(lambda db: {s.nombre: s for s in lotes.salud(db, horas, ajustes, ahora)})


def _ejecutado(a, nombre, cuando, error=None):
    a.en_base(lambda db: lotes.registrar(db, nombre, cuando, {}, error))


def test_sin_haberse_ejecutado_nunca_alertan_los_dos(avisador):
    s = _salud(avisador)
    assert list(s) == ["avisos", "correos", "conciliar-pagos", "limpieza"]
    for nombre in ("avisos", "correos"):
        assert "Todavía no se ha ejecutado bien ninguna vez." in s[nombre].alerta
        assert "Comprueba en el servidor" in s[nombre].alerta
    assert s["conciliar-pagos"].alerta is None  # sin Stripe nadie la programa


@pytest.mark.parametrize("nombre", ["avisos", "correos"])
def test_el_plazo_configurado(avisador, nombre):
    _ejecutado(avisador, nombre, AHORA - 3 * HORA)
    assert _salud(avisador)[nombre].alerta is None
    alerta = _salud(avisador, ahora=AHORA + timedelta(seconds=1))[nombre].alerta
    assert "No se ejecuta bien desde el 03/03/2028 a las 10:00." in alerta
    assert _salud(avisador, horas=5, ahora=AHORA + HORA)[nombre].alerta is None
    _ejecutado(avisador, nombre, AHORA + HORA)
    assert _salud(avisador, ahora=AHORA + HORA)[nombre].alerta is None


def test_la_conciliacion_tiene_un_dia_mas(avisador):
    assert _salud(avisador, stripe=True)["conciliar-pagos"].alerta is not None
    _ejecutado(avisador, "conciliar-pagos", AHORA - 27 * HORA)
    assert _salud(avisador, stripe=True)["conciliar-pagos"].alerta is None
    tarde = AHORA + timedelta(minutes=1)
    assert _salud(avisador, ahora=tarde, stripe=True)["conciliar-pagos"].alerta is not None


def test_el_error_solo_si_es_posterior_al_ultimo_exito(avisador):
    _ejecutado(avisador, "avisos", AHORA - 2 * HORA)
    _ejecutado(avisador, "avisos", AHORA - HORA, "1 operación sin completar")
    s = _salud(avisador)["avisos"]
    assert s.ultimo_error == "1 operación sin completar"
    assert (s.ultimo_exito_en, s.alerta) == (AHORA - 2 * HORA, None)
    _ejecutado(avisador, "avisos", AHORA)
    assert _salud(avisador)["avisos"].ultimo_error is None


# ── El resumen (SC-008) ──────────────────────────────────────────────────────────────────────


@pytest.fixture
def admin(base_migrada):
    crear_admin(base_migrada)
    with crear_cliente(base_migrada) as c:
        assert entrar(c).status_code == 200
        yield c


def _resumen(c) -> dict:
    r = c.get("/api/admin/area/resumen")
    assert r.status_code == 200, r.text
    return r.json()


def test_cada_numero_enlaza_a_un_listado_con_el_mismo_total(admin, avisador):
    ahora = datetime.now(UTC)
    for i in range(3):
        cuenta = crear_cuenta(avisador.base, correo=f"p{i}@example.test")
        conceder(avisador.base, cuenta, ahora=ahora - timedelta(days=360))
    from app.services import avisos, horario

    # A una hora de envío de hoy, sea cual sea la del reloj.
    hoy = horario.apertura(horario.dia_peninsular(ahora)) + HORA
    avisador.configurar(dias_aviso=[60])
    assert avisos.procesar(avisador.fabrica, avisador.ajustes, hoy).creados == 3
    avisador.transporte.fallos = [ErrorPermanente("SMTPRecipientsRefused 550")]
    primero = avisador.filas("SELECT min(id) AS id FROM correos")[0]["id"]
    consultar(
        avisador.base,
        "UPDATE correos SET disponible_en = CASE WHEN id = :i THEN :ya ELSE :luego END",
        i=primero,
        ya=hoy,
        luego=hoy + HORA,
    )
    assert avisador.enviar(hoy).fallidos == 1
    r = _resumen(admin)
    assert (r["avisos"]["en_cola"]["total"], r["avisos"]["fallidos"]["total"]) == (2, 1)
    for cifra in r["avisos"].values():
        listado = admin.get("/api/admin/area/avisos", params=cifra["filtro"]).json()
        assert listado["total"] == cifra["total"] == len(listado["elementos"])


def test_los_pagos_fallidos_del_periodo(caso, avisador):
    crear_admin(caso.base)
    caso.renovar(caso.activar(), pagada=False)
    with crear_cliente(caso.base) as c:
        entrar(c)
        fallidas = _resumen(c)["cuotas"]["fallidas"]
        assert fallidas["total"] == 1 and fallidas["listado"] == "pagos"
        assert c.get("/api/admin/area/pagos", params=fallidas["filtro"]).json()["total"] == 1


def test_el_resumen_dice_como_van_los_procesos(admin, avisador):
    [avisos, correos, conciliacion, limpieza] = _resumen(admin)["procesos"]
    assert avisos["retrasado"] and avisos["titulo"] == "Avisos de la cuota"
    assert correos["titulo"] == "Envío de correo" and not conciliacion["retrasado"]
    # Feature 025 (FR-036): la limpieza también avisa si nadie la ha programado.
    assert limpieza["retrasado"] and limpieza["titulo"] == "Limpieza diaria de datos"
    for nombre in ("avisos", "correos", "limpieza"):
        _ejecutado(avisador, nombre, datetime.now(UTC))
    for p in _resumen(admin)["procesos"]:
        assert (p["retrasado"], p["alerta"], p["ultimo_error"]) == (False, None, None)
