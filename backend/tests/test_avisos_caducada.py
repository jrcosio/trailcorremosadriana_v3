"""Feature 017 · US4: aviso de membresía caducada (FR-007, R8; T025)."""

import pytest

from app.services import renovacion
from tests.avisador import DIA, HORA, madrid
from tests.conftest import conceder, consultar, crear_cuenta, socio_vigente

INICIO = madrid(2027, 3, 10, 18, 30)
FIN = madrid(2028, 3, 10, 18, 30)


@pytest.fixture
def a(avisador):
    avisador.configurar(dias_aviso=[])
    avisador.socio = socio_vigente(avisador.base, ahora=INICIO)
    return avisador


def test_cuatro_correos_en_total_cada_uno_en_su_dia(avisador):
    """SC-001 completo: de 31 días antes a 3 días después."""
    socio_vigente(avisador.base, ahora=INICIO)
    salidas = avisador.recorrer(FIN - 31 * DIA, FIN + 3 * DIA)
    assert [m for m, _ in salidas] == [
        madrid(2028, 2, 9, 9, 30),
        madrid(2028, 3, 3, 9, 30),
        madrid(2028, 3, 9, 9, 30),
        FIN,
    ]
    assert salidas[-1][1] == "Tu cuota de socio ha terminado"
    assert avisador.resumen()[-1] == ("caducada", None, "enviado", None)
    assert "terminó el 10/03/2028" in avisador.transporte.enviados[-1].texto


def test_uno_solo(a):
    assert a.hora(FIN + HORA) == 1
    assert sum(a.hora(FIN + n * 6 * HORA) for n in range(1, 140)) == 0
    [aviso] = a.avisos()
    assert (aviso["anualidad_id"], aviso["debido_en"]) == (a.socio["anualidad_id"], FIN)


def test_con_otra_anualidad_despues_no_se_avisa(a):
    conceder(a.base, a.socio["cuenta_id"], ahora=FIN - DIA)
    assert a.recorrer(FIN - HORA, FIN + 2 * DIA) == []


REVOCAR = "UPDATE anualidades SET revocada_en = now(), motivo_revocacion = 'Prueba' WHERE id = :i"


def test_con_otra_que_aun_no_ha_empezado_tampoco(a):
    """Se revoca la de en medio: queda un hueco, pero hay una anualidad posterior (FR-007)."""
    media = conceder(a.base, a.socio["cuenta_id"], ahora=FIN - DIA)
    conceder(a.base, a.socio["cuenta_id"], ahora=FIN - DIA)
    consultar(a.base, REVOCAR, i=media["anualidad_id"])
    assert a.recorrer(FIN - HORA, FIN + 2 * DIA) == []


def test_en_la_cola_y_con_otra_por_empezar_se_omite(a):
    ahora = FIN + HORA
    assert a.lote(ahora).creados == 1
    media = conceder(a.base, a.socio["cuenta_id"], ahora=ahora)
    conceder(a.base, a.socio["cuenta_id"], ahora=ahora)
    consultar(a.base, REVOCAR, i=media["anualidad_id"])
    assert a.enviar(ahora).omitidos == 1
    assert a.resumen() == [("caducada", None, "omitido", "renovada")]


def test_si_termina_de_madrugada_espera_a_las_nueve(avisador):
    avisador.configurar(dias_aviso=[])
    socio = socio_vigente(avisador.base, ahora=madrid(2027, 5, 4, 2))
    salidas = avisador.recorrer(socio["fin"] - HORA, socio["fin"] + DIA)
    assert [m for m, _ in salidas] == [madrid(2028, 5, 4, 9)]
    assert avisador.avisos()[0]["debido_en"] == madrid(2028, 5, 4, 9)


def test_renovo_antes_de_que_saliera(a):
    a.lote(FIN + HORA)
    conceder(a.base, a.socio["cuenta_id"], ahora=FIN + HORA)
    assert a.enviar(FIN + HORA).omitidos == 1
    assert a.resumen() == [("caducada", None, "omitido", "renovada")]


def test_suspendido_o_sin_haber_sido_socio(a):
    crear_cuenta(a.base, correo="nunca@example.test")
    consultar(a.base, "UPDATE socios SET suspendido_en = now(), motivo_suspension = 'Prueba'")
    assert a.recorrer(FIN, FIN + DIA) == []
    assert a.avisos() == []


@pytest.mark.parametrize(("dias", "sale"), [(29, 1), (31, 0)])
def test_no_se_escribe_a_los_antiguos_socios(a, dias, sale):
    assert a.hora(FIN + dias * DIA) == sale


def test_desactivado_en_los_ajustes(a):
    a.configurar(aviso_caducidad=False)
    assert a.recorrer(FIN, FIN + DIA) == []
    # Al activarlo, solo se avisa a quien terminó hace poco.
    otro = socio_vigente(a.base, correo="luis@example.test", ahora=INICIO + 35 * DIA)
    a.configurar(aviso_caducidad=True)
    assert a.hora(otro["fin"] + HORA) == 1
    assert a.transporte.enviados[0].destinatario == "luis@example.test"


def test_mientras_se_cobra_o_se_reintenta_no_y_despues_si(caso, avisador):
    """La renovación automática termina más tarde que el periodo: el plazo cuenta desde entonces."""
    avisador.configurar(dias_aviso=[])
    s = caso.activar()
    fin = caso.suscripcion()["periodo_fin"]
    consultar(avisador.base, "DELETE FROM correos")
    consultar(avisador.base, "DELETE FROM avisos")
    assert avisador.lote(fin + HORA).creados == 0  # cobrando
    caso.renovar(s, pagada=False)
    consultar(avisador.base, "DELETE FROM correos")
    antes = len(avisador.avisos())
    for dias in (1, 10, 34):
        assert avisador.lote(fin + dias * DIA).creados == 0  # reintentándose
    # A mediodía: `fin` lleva la hora real y, a partir de las 21:00, no se envía nada (P32).
    ultimo = (fin + 35 * DIA).replace(hour=12)
    avisador.en_base(
        lambda db: renovacion.desactivar_por_sistema(db, caso.cuenta, "impago", ahora=ultimo)
    )
    consultar(avisador.base, "DELETE FROM correos")
    assert avisador.hora(ultimo + DIA) == 1
    nuevo = avisador.avisos()[antes:]
    assert [x["tipo"] for x in nuevo if x["estado"] == "enviado"] == ["caducada"]
    # La fecha que se dice es la del fin de la cuota, no la del último intento.
    assert fin.strftime("/%m/%Y") in avisador.transporte.enviados[-1].texto
