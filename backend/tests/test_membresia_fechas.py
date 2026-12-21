"""Feature 014 · Reglas de fechas de las anualidades (T012, research R2, SC-001).

Sin base de datos: `sumar_meses` es una función pura y `calcular` trabaja sobre filas en memoria.
"""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.models import Anualidad, PlanSocio, Socio
from app.services.membresia import calcular, sumar_meses

PLANES = {1: PlanSocio(id=1, codigo="base", nombre="Base")}


def utc(*partes: int) -> datetime:
    return datetime(*partes, tzinfo=UTC)


@pytest.mark.parametrize(
    ("inicio", "meses", "fin"),
    [
        (utc(2027, 1, 31, 10, 30), 12, utc(2028, 1, 31, 10, 30)),
        (utc(2027, 3, 31, 8, 0), 1, utc(2027, 4, 30, 8, 0)),
        (utc(2027, 1, 31, 0, 0), 1, utc(2027, 2, 28, 0, 0)),
        (utc(2028, 1, 31, 0, 0), 1, utc(2028, 2, 29, 0, 0)),  # bisiesto
        (utc(2028, 2, 29, 23, 59, 59), 12, utc(2029, 2, 28, 23, 59, 59)),
        (utc(2027, 12, 15, 6, 0), 12, utc(2028, 12, 15, 6, 0)),
        (utc(2027, 11, 30, 6, 0), 3, utc(2028, 2, 29, 6, 0)),
    ],
)
def test_sumar_meses_ajusta_al_ultimo_dia_del_mes(inicio, meses, fin):
    assert sumar_meses(inicio, meses) == fin


def test_sumar_meses_conserva_la_hora_utc_cerca_del_cambio_de_hora():
    # 28-03-2027 01:30 UTC: media hora después del cambio de hora peninsular.
    inicio = datetime(2027, 3, 28, 1, 30, 0, 123000, tzinfo=UTC)
    fin = sumar_meses(inicio, 12)
    assert fin == datetime(2028, 3, 28, 1, 30, 0, 123000, tzinfo=UTC)
    assert fin.tzinfo is UTC
    # Un instante con otra zona se convierte antes a UTC.
    madrid = inicio.astimezone(ZoneInfo("Europe/Madrid"))
    assert sumar_meses(madrid, 12) == fin


# --- Valores derivados con cadenas de anualidades ----------------------------------------------


def socio() -> Socio:
    return Socio(id=1, cuenta_id=1, numero=42, plan_id=1, renovacion="manual")


def anualidad(id_: int, inicio: datetime, revocada: bool = False) -> Anualidad:
    return Anualidad(
        id=id_,
        socio_id=1,
        plan_id=1,
        inicio=inicio,
        fin=sumar_meses(inicio, 12),
        origen="cortesia",
        importe_centimos=0,
        revocada_en=inicio if revocada else None,
    )


T0 = utc(2027, 1, 31, 10, 0)
T1 = sumar_meses(T0, 12)
T2 = sumar_meses(T1, 12)
T3 = sumar_meses(T2, 12)


def test_cadena_contigua_vigente_hasta_el_final_de_la_cadena():
    filas = [anualidad(1, T0), anualidad(2, T1), anualidad(3, T2)]
    e = calcular(socio(), filas, PLANES, T0 + timedelta(days=10))
    assert (e.estado, e.vigente_hasta, e.vencimiento, e.inicio_siguiente) == (
        "activa",
        T3,
        T3,
        T3,
    )
    assert e.caducada_en is None
    # Al cruzar el fin de la primera sigue activa sin interrupción (US4-AC3).
    assert calcular(socio(), filas, PLANES, T1).estado == "activa"


def test_un_hueco_por_revocacion_corta_la_vigencia():
    filas = [anualidad(1, T0), anualidad(2, T1, revocada=True), anualidad(3, T2)]
    e = calcular(socio(), filas, PLANES, T0 + timedelta(days=10))
    assert (e.estado, e.vigente_hasta, e.vencimiento) == ("activa", T1, T1)
    # La anualidad posterior al hueco no se adelanta y es la que fija el inicio siguiente.
    assert e.inicio_siguiente == T3
    # Dentro del hueco: caducada, desde el fin de la primera.
    hueco = calcular(socio(), filas, PLANES, T1 + timedelta(days=1))
    assert (hueco.estado, hueco.caducada_en, hueco.vigente_hasta, hueco.vencimiento) == (
        "caducada",
        T1,
        None,
        T1,
    )
    assert hueco.inicio_siguiente == T3


def test_anualidad_futura_separada_no_alarga_la_vigente():
    filas = [anualidad(1, T0), anualidad(2, T2)]
    e = calcular(socio(), filas, PLANES, T0)
    assert (e.vigente_hasta, e.inicio_siguiente) == (T1, T3)


def test_limite_exacto_del_fin_y_renovacion_tras_caducar():
    filas = [anualidad(1, T0)]
    antes = calcular(socio(), filas, PLANES, T1 - timedelta(microseconds=1))
    assert (antes.estado, antes.vigente_hasta, antes.inicio_siguiente) == ("activa", T1, T1)
    en_t1 = calcular(socio(), filas, PLANES, T1)
    assert (en_t1.estado, en_t1.caducada_en, en_t1.vencimiento, en_t1.inicio_siguiente) == (
        "caducada",
        T1,
        T1,
        None,  # tras caducar, la siguiente empieza «ahora»
    )


def test_sin_anualidades_no_revocadas_no_hay_fechas():
    e = calcular(socio(), [anualidad(1, T0, revocada=True)], PLANES, T0)
    assert (e.estado, e.vigente_hasta, e.vencimiento, e.caducada_en, e.inicio_siguiente) == (
        "sin_membresia",
        None,
        None,
        None,
        None,
    )
    assert e.numero == 42  # conserva su número (US9-AC3)
