"""Feature 017 · US2: aviso del próximo cargo con la renovación automática (FR-004; T018)."""

from datetime import UTC, datetime

import pytest

from app.services import avisos, renovacion
from tests.avisador import DIA, HORA
from tests.conftest import conceder, consultar

MEDIODIA = 3 * HORA  # desde las 9:00


@pytest.fixture
def activa(caso, avisador):
    """Una renovación automática activa. `cargo`: cuándo se cobra el año que viene."""
    caso.activar()
    avisador.caso = caso
    avisador.cargo = caso.suscripcion()["periodo_fin"]
    consultar(avisador.base, "DELETE FROM correos")  # los de la contratación
    consultar(avisador.base, "DELETE FROM avisos")
    return avisador


def _a_dias(a, dias: int) -> datetime:
    return avisos.debido_en(a.cargo, dias) + MEDIODIA


def _tipos(a) -> list[tuple]:
    return [(x["tipo"], x["dias"]) for x in a.avisos() if x["estado"] != "omitido"]


def test_antes_de_cada_cargo_y_no_el_de_fin_de_cuota(activa):
    for dias in (30, 7, 1):
        assert activa.hora(_a_dias(activa, dias)) == 1
    assert _tipos(activa) == [("proximo_cargo", d) for d in (30, 7, 1)]
    [m, *_] = activa.transporte.enviados
    assert m.asunto.startswith("Próximo cargo de tu cuota de socio: ")
    assert "Importe previsto: 20,00 €" in m.texto and "aún no se ha cobrado nada" in m.texto
    [aviso, *_] = activa.avisos()
    assert aviso["suscripcion_id"] == activa.caso.suscripcion()["id"]
    assert aviso["anualidad_id"] == activa.caso.anualidades()[0]["id"]


def test_el_importe_es_el_que_acepto_aunque_el_plan_cambie_despues(activa):
    consultar(activa.base, "UPDATE planes_socio SET importe_centimos = 9900 WHERE codigo = 'base'")
    activa.hora(_a_dias(activa, 7))
    assert "20,00 €" in activa.transporte.enviados[0].texto


def test_desactivada_por_la_persona(activa):
    assert activa.caso.cambiar("manual").status_code == 200
    consultar(activa.base, "DELETE FROM correos")
    activa.hora(_a_dias(activa, 7))
    assert _tipos(activa)[-1] == ("vencimiento", 7)
    assert "no se renueva sola" in activa.transporte.enviados[-1].texto


def test_desactivada_por_el_sistema(activa):
    cuenta = activa.caso.cuenta
    activa.en_base(lambda db: renovacion.desactivar_por_sistema(db, cuenta, "cambio_cuota"))
    consultar(activa.base, "DELETE FROM correos")
    activa.hora(_a_dias(activa, 7))
    assert _tipos(activa)[-1] == ("vencimiento", 7)


def test_mientras_se_cobra_no_se_avisa_de_nada(activa):
    """El periodo ha terminado y Stripe aún no ha cobrado: ni próximo cargo ni caducada."""
    activa.hora(_a_dias(activa, 1))
    antes = activa.resumen()
    ahora = activa.cargo
    for _ in range(30):
        assert activa.lote(ahora).creados == 0
        ahora += HORA
    assert activa.resumen() == antes


def test_con_el_cobro_fallido_no_se_avisa_del_proximo(activa):
    activa.caso.renovar(activa.caso.suscripcion()["stripe_subscription_id"], pagada=False)
    antes = len(activa.avisos())
    for momento in (_a_dias(activa, 1), activa.cargo + DIA, activa.cargo + 10 * DIA):
        assert activa.lote(momento).creados == 0
    assert len(activa.avisos()) == antes


def test_sin_fecha_de_cargo_no_se_inventa(activa):
    consultar(activa.base, "UPDATE suscripciones SET periodo_fin = NULL")
    for dias in (30, 7, 1):
        assert activa.lote(_a_dias(activa, dias)).creados == 0


def test_activacion_diferida_avisa_del_primer_cargo(caso, avisador):
    """Con la cuota en curso, el primer cargo es al terminarla (016, R4)."""
    actual = conceder(avisador.base, caso.cuenta, ahora=datetime.now(UTC) - 200 * DIA)
    caso.activar()
    consultar(avisador.base, "DELETE FROM correos")
    antes = len(avisador.avisos())
    avisador.hora(avisos.debido_en(actual["fin"], 7) + MEDIODIA)
    nuevo = [x for x in avisador.avisos()[antes:] if x["estado"] == "enviado"]
    assert [(x["tipo"], x["dias"], x["anualidad_id"]) for x in nuevo] == [
        ("proximo_cargo", 7, actual["anualidad_id"])
    ]


def test_cambiar_de_modo_no_repite_el_dia_de_aviso(activa):
    assert activa.hora(_a_dias(activa, 30)) == 1
    assert activa.caso.cambiar("manual").status_code == 200
    consultar(activa.base, "DELETE FROM correos WHERE plantilla = 'renovacion_cancelada'")
    enviados = len(activa.transporte.enviados)
    # El mismo día no sale otro por ser ahora manual…
    assert activa.hora(_a_dias(activa, 30) + HORA) == 0
    # …y el siguiente ya es del tipo que corresponde.
    assert activa.hora(_a_dias(activa, 7)) == 1
    assert activa.transporte.enviados[enviados].asunto.startswith("Tu cuota de socio termina")


def test_cada_periodo_tiene_sus_avisos(activa):
    activa.hora(_a_dias(activa, 1))
    activa.caso.renovar(activa.caso.suscripcion()["stripe_subscription_id"])
    consultar(activa.base, "DELETE FROM correos")
    siguiente = activa.caso.suscripcion()["periodo_fin"]
    assert siguiente > activa.cargo + 300 * DIA
    enviados = len(activa.transporte.enviados)
    assert activa.lote(_a_dias(activa, 1) + HORA).creados == 0
    activa.hora(avisos.debido_en(siguiente, 30) + MEDIODIA)
    assert len(activa.transporte.enviados) == enviados + 1
