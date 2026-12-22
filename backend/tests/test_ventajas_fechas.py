"""Feature 018 · Los días peninsulares como instantes (research R4; T007)."""

from datetime import UTC, date, datetime, timedelta

import pytest

from app.services.fechas import inicio_de_dia
from app.services.horario import dia_peninsular


@pytest.mark.parametrize(
    ("dia", "instante"),
    [
        (date(2026, 1, 15), datetime(2026, 1, 14, 23, tzinfo=UTC)),
        (date(2026, 7, 15), datetime(2026, 7, 14, 22, tzinfo=UTC)),
        # Los dos cambios de hora de 2026: el día empieza con la hora de antes.
        (date(2026, 3, 29), datetime(2026, 3, 28, 23, tzinfo=UTC)),
        (date(2026, 3, 30), datetime(2026, 3, 29, 22, tzinfo=UTC)),
        (date(2026, 10, 25), datetime(2026, 10, 24, 22, tzinfo=UTC)),
        (date(2026, 10, 26), datetime(2026, 10, 25, 23, tzinfo=UTC)),
        # Los límites que admite el editor.
        (date(2000, 1, 1), datetime(1999, 12, 31, 23, tzinfo=UTC)),
        (date(2101, 1, 1), datetime(2100, 12, 31, 23, tzinfo=UTC)),
    ],
)
def test_un_dia_empieza_en_la_medianoche_peninsular(dia, instante):
    assert inicio_de_dia(dia) == instante


@pytest.mark.parametrize(
    ("dia", "horas"),
    [(date(2026, 3, 29), 23), (date(2026, 10, 25), 25), (date(2026, 5, 1), 24)],
)
def test_un_dia_dura_lo_que_dura(dia, horas):
    fin = inicio_de_dia(dia + timedelta(days=1))
    assert fin - inicio_de_dia(dia) == timedelta(hours=horas)
    assert dia_peninsular(inicio_de_dia(dia)) == dia
    assert dia_peninsular(fin - timedelta(microseconds=1)) == dia
