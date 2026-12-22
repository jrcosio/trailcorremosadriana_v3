"""Feature 017 · US5: tras una caída, solo lo que sigue teniendo sentido (FR-011, FR-023; T028)."""

import time

import pytest

from app.correo.transporte import TransporteNinguno
from app.services import correo
from tests.avisador import DIA, HORA, Avisador, madrid
from tests.conftest import consultar, socio_vigente

INICIO = madrid(2027, 3, 10, 18, 30)
FIN = madrid(2028, 3, 10, 18, 30)


@pytest.fixture
def a(avisador):
    avisador.socio = socio_vigente(avisador.base, ahora=INICIO)
    return avisador


def _solo_lote(a, desde, hasta) -> None:
    while desde <= hasta:
        a.lote(desde)
        desde += 6 * HORA


def test_tarea_parada_entre_dos_avisos(a):
    """De 31 a 5 días antes: sale el de 7 y el de 30 queda omitido."""
    assert a.hora(FIN - 5 * DIA) == 1
    assert sorted(a.resumen(), key=lambda x: -x[1]) == [
        ("vencimiento", 30, "omitido", "atrasado"),
        ("vencimiento", 7, "enviado", None),
    ]
    # El omitido nunca llegó a la cola, pero consta cuándo tocaba.
    [perdido] = [x for x in a.avisos() if x["dias"] == 30]
    assert perdido["correo_id"] is None
    assert perdido["debido_en"] == madrid(2028, 2, 9, 9)


def test_tarea_parada_hasta_despues_del_fin(a):
    assert a.hora(FIN + 2 * DIA) == 1
    assert a.transporte.enviados[0].asunto == "Tu cuota de socio ha terminado"
    assert sorted(a.resumen(), key=str) == [
        ("caducada", None, "enviado", None),
        *[("vencimiento", d, "omitido", "atrasado") for d in (1, 30, 7)],
    ]


def test_envio_parado_con_un_aviso_en_la_cola(a):
    _solo_lote(a, FIN - 31 * DIA, FIN - 5 * DIA)
    assert a.resumen() == [
        ("vencimiento", 30, "omitido", "atrasado"),
        ("vencimiento", 7, "pendiente", None),
    ]
    assert a.enviar(FIN - 5 * DIA).enviados == 1


def test_transporte_desactivado(a):
    """Los avisos esperan en la cola y al volver se aplica la misma regla."""
    ahora = FIN - 31 * DIA
    while ahora <= FIN - 5 * DIA:
        a.lote(ahora)
        assert correo.procesar_lote(a.fabrica, TransporteNinguno(), ahora).total == 0
        ahora += 6 * HORA
    assert a.enviar(FIN - 5 * DIA).enviados == 1


@pytest.mark.parametrize("primero", ["worker", "tarea"])
def test_todo_parado_y_vuelve_en_cualquier_orden(a, primero):
    a.lote(FIN - 30 * DIA)
    vuelta = FIN - 5 * DIA
    if primero == "worker":
        a.enviar(vuelta)
    a.hora(vuelta)
    assert [m.asunto for m in a.transporte.enviados] == ["Tu cuota de socio termina el 10/03/2028"]
    assert [x[1] for x in a.resumen() if x[2] == "enviado"] == [7]


@pytest.mark.parametrize("dias_parado", [2, 8, 25, 40])
def test_nadie_recibe_mas_de_un_correo_al_volver(avisador, dias_parado):
    """SC-004: varios socios en distintos momentos de su cuota."""
    for n in range(8):
        socio_vigente(avisador.base, correo=f"s{n}@example.test", ahora=INICIO + n * 5 * DIA)
    corte = FIN - 10 * DIA
    _solo_lote(avisador, corte - 25 * DIA, corte)  # la tarea sigue; el correo ya está parado
    vuelta = corte + dias_parado * DIA
    avisador.hora(vuelta)
    destinos = [m.destinatario for m in avisador.transporte.enviados]
    assert len(destinos) == len(set(destinos)) > 0


def test_reinicio_con_un_aviso_a_medio_enviar(a):
    """El `worker` murió con el correo reclamado: al vencer el plazo sale una vez."""
    ahora = FIN - 5 * DIA
    a.lote(ahora)
    consultar(
        a.base,
        "UPDATE correos SET estado = 'enviando', intentos = 1, reclamado_hasta = :h",
        h=ahora + correo.PLAZO_RECLAMO,
    )
    nuevo = Avisador(a.base)
    assert nuevo.hora(ahora + 2 * correo.PLAZO_RECLAMO) == 1
    assert nuevo.hora(ahora + HORA) == 0
    assert [x[1] for x in nuevo.resumen() if x[2] == "enviado"] == [7]
    nuevo.cerrar()


def test_lo_que_se_esta_enviando_no_se_retira(a):
    """El de 30 días ya está en manos del `worker`: la tarea no lo da por omitido."""
    a.lote(FIN - 30 * DIA)
    consultar(a.base, "UPDATE correos SET estado = 'enviando', reclamado_hasta = :h", h=FIN)
    assert a.lote(FIN - 5 * DIA).creados == 1
    assert a.resumen() == [
        ("vencimiento", 30, "pendiente", None),
        ("vencimiento", 7, "pendiente", None),
    ]


def test_cambiar_los_dias_con_avisos_ya_enviados(a):
    """Tras el de 7, añadir uno de 10 no manda ni anota nada; uno de 3, sí, cuando toque."""
    a.hora(FIN - 30 * DIA)
    a.hora(FIN - 6 * DIA)
    antes = a.resumen()
    a.configurar(dias_aviso=[30, 10, 7, 3, 1])
    assert a.hora(FIN - 5 * DIA) == 0
    assert a.resumen() == antes
    assert a.hora(FIN - 3 * DIA) == 1
    assert [x[1] for x in a.resumen()] == [30, 7, 3]


def test_mil_socios_y_trescientos_avisos_en_menos_de_un_minuto(avisador):
    """SC-009. A 300 les toca el de 7 días; al resto le quedan meses."""
    consultar(
        avisador.base,
        "INSERT INTO cuentas (correo, hash_password, nombre, apellidos, condiciones_version, "
        "condiciones_aceptadas_en) SELECT 's' || n || '@example.test', 'x', 'Socio', 'Prueba', "
        "'x', now() FROM generate_series(1, 1000) n",
    )
    consultar(
        avisador.base,
        "INSERT INTO socios (cuenta_id, numero, plan_id) SELECT c.id, c.id, p.id "
        "FROM cuentas c, planes_socio p WHERE p.codigo = 'base'",
    )
    consultar(
        avisador.base,
        "INSERT INTO anualidades (socio_id, plan_id, inicio, fin, origen, importe_centimos, "
        "motivo) SELECT id, plan_id, CAST(:i AS timestamptz) + d, CAST(:f AS timestamptz) + d, "
        "'cortesia', 0, 'Volumen' FROM (SELECT id, plan_id, CASE WHEN numero <= 300 "
        "THEN interval '0' ELSE interval '100 days' END AS d FROM socios) s",
        i=INICIO,
        f=FIN,
    )
    inicio = time.monotonic()
    r = avisador.lote(FIN - 6 * DIA)
    segundos = time.monotonic() - inicio
    assert (r.revisados, r.creados, r.errores) == (300, 300, 0)
    assert segundos < 60
    print(f"300 avisos en {segundos:.1f} s")
