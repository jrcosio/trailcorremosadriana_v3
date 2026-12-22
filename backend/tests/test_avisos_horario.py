"""Feature 017 · Horario de envío y días de calendario (P32, research R5; T007)."""

from datetime import date

import pytest

from app.services import horario
from app.services.avisos import debido_en
from tests.avisador import madrid


@pytest.mark.parametrize(
    ("hora", "minuto", "abierto"),
    [(0, 0, False), (8, 59, False), (9, 0, True), (20, 59, True), (21, 0, False), (23, 59, False)],
)
def test_solo_de_nueve_a_veintiuna(hora, minuto, abierto):
    assert horario.abierto(madrid(2027, 7, 1, hora, minuto)) is abierto


def test_fuera_del_horario_espera_a_las_nueve_siguientes():
    assert horario.siguiente_apertura(madrid(2027, 7, 1, 3)) == madrid(2027, 7, 1, 9)
    assert horario.siguiente_apertura(madrid(2027, 7, 1, 22)) == madrid(2027, 7, 2, 9)
    dentro = madrid(2027, 7, 1, 13, 5)
    assert horario.siguiente_apertura(dentro) == dentro


@pytest.mark.parametrize(
    ("dia", "utc"),
    [
        (date(2027, 3, 27), 8),  # la víspera del cambio de marzo
        (date(2027, 3, 28), 7),  # el día en que cambia
        (date(2027, 10, 30), 7),
        (date(2027, 10, 31), 8),
    ],
)
def test_las_nueve_son_las_nueve_tambien_al_cambiar_la_hora(dia, utc):
    assert horario.apertura(dia).hour == utc


def test_los_dias_son_del_calendario_peninsular():
    # Termina a las 0:30 del 10 en hora peninsular, aún 9 en UTC.
    fin = madrid(2027, 7, 10, 0, 30)
    assert debido_en(fin, 1) == madrid(2027, 7, 9, 9)
    assert debido_en(fin, 30) == madrid(2027, 6, 10, 9)
    # La víspera es la víspera aunque falten más o menos de 24 horas.
    assert debido_en(madrid(2027, 7, 10, 23), 1) == madrid(2027, 7, 9, 9)
    assert horario.dias_hasta(madrid(2027, 7, 9, 23), fin) == 1
    assert horario.dias_hasta(madrid(2027, 7, 10, 0), fin) == 0
