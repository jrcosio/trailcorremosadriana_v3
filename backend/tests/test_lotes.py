"""Feature 017 · Una ejecución a la vez y su resultado en `procesos` (FR-020, FR-021; T028)."""

import io
from contextlib import nullcontext

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError

from app import cli
from app.services import avisos, conciliacion, lotes
from tests.avisador import HORA, madrid
from tests.conftest import consultar

AHORA = madrid(2028, 3, 3, 12)


def test_dos_iguales_no_trabajan_a_la_vez_y_dos_distintas_si(avisador):
    otro = create_engine(avisador.base)
    with lotes.turno(avisador.engine, lotes.AVISOS) as primero:
        assert primero
        with lotes.turno(otro, lotes.AVISOS) as segundo:
            assert not segundo
        with lotes.turno(otro, lotes.CONCILIACION) as distinta:
            assert distinta
    with lotes.turno(otro, lotes.AVISOS) as despues:
        assert despues
    otro.dispose()


def test_se_suelta_aunque_el_lote_falle(avisador):
    with pytest.raises(RuntimeError), lotes.turno(avisador.engine, lotes.AVISOS):
        raise RuntimeError
    with lotes.turno(avisador.engine, lotes.AVISOS) as libre:
        assert libre


def test_si_el_proceso_muere_la_siguiente_puede_trabajar(avisador):
    """Como si se matara el proceso: el servidor cierra su conexión y suelta el bloqueo."""
    muerto = create_engine(avisador.base)
    turno = lotes.turno(muerto, lotes.AVISOS)
    assert turno.__enter__()
    consultar(
        avisador.base,
        "SELECT pg_terminate_backend(pid) FROM pg_locks WHERE locktype = 'advisory' "
        "AND database = (SELECT oid FROM pg_database WHERE datname = current_database())",
    )
    with lotes.turno(avisador.engine, lotes.AVISOS) as libre:
        assert libre
    turno.__exit__(None, None, None)  # al «morir» no lanza otro error
    muerto.dispose()


def _ejecutar(a, monkeypatch, hacer) -> tuple[int, str]:
    monkeypatch.setattr(cli, "get_settings", lambda: a.ajustes)
    salida = io.StringIO()
    return hacer(lambda t: print(t, file=salida)), salida.getvalue()


def _avisar(a, monkeypatch, ahora=AHORA):
    return _ejecutar(a, monkeypatch, lambda d: cli._procesar_avisos(a.engine, d, ahora))


def _proceso(a, nombre: str = "avisos") -> dict:
    [p] = a.filas("SELECT * FROM procesos WHERE nombre = :n", n=nombre)
    return p


def test_la_segunda_termina_bien_y_lo_dice(avisador, monkeypatch):
    with lotes.turno(avisador.engine, lotes.AVISOS):
        codigo, texto = _avisar(avisador, monkeypatch)
    assert (codigo, texto) == (0, "Ya hay otra ejecución en marcha.\n")
    assert avisador.filas("SELECT * FROM procesos") == []


def test_la_conciliacion_tambien_se_alterna(avisador, monkeypatch):
    llamadas = []
    monkeypatch.setattr(cli, "pasarela_de", lambda _: None)
    monkeypatch.setattr(
        conciliacion, "conciliar", lambda *_: llamadas.append(1) or conciliacion.Conciliacion()
    )
    conciliar = lambda d: cli._conciliar_pagos(avisador.engine, 24, d)  # noqa: E731
    for ocupado in (True, False):
        reserva = lotes.turno(avisador.engine, lotes.CONCILIACION) if ocupado else nullcontext()
        with reserva:
            codigo, texto = _ejecutar(avisador, monkeypatch, conciliar)
        assert codigo == 0
        assert ("en marcha" in texto) is ocupado
        assert len(llamadas) == (0 if ocupado else 1)


def test_un_fallo_parcial_no_cuenta_como_ejecucion_correcta(avisador, monkeypatch):
    assert _avisar(avisador, monkeypatch)[0] == 0
    fallo = avisos.ResultadoAvisos(revisados=3, creados=1, errores=2, ultimo_error="DataError")
    monkeypatch.setattr(avisos, "procesar", lambda *_: fallo)
    codigo, texto = _avisar(avisador, monkeypatch, AHORA + HORA)
    assert codigo == 1
    assert "2 con error" in texto
    p = _proceso(avisador)
    assert (p["ultimo_exito_en"], p["ultimo_intento_en"]) == (AHORA, AHORA + HORA)
    assert p["ultimo_error"] == "2 operaciones sin completar (DataError)"
    assert p["detalle"] == {"revisados": 3, "creados": 1, "omitidos": 0, "errores": 2}


def test_sin_base_de_datos_lo_dice_y_falla(avisador, monkeypatch):
    def caida(*_):
        raise OperationalError("SELECT 1", {}, Exception("host=db password=secreta"))

    monkeypatch.setattr(avisos, "procesar", caida)
    codigo, texto = _avisar(avisador, monkeypatch)
    assert (codigo, texto) == (1, "La base de datos no está disponible.\n")


def test_el_bloqueo_no_deja_una_transaccion_abierta(avisador):
    """Una transacción abierta durante todo el lote impediría a PostgreSQL limpiar la base."""
    with lotes.turno(avisador.engine, lotes.AVISOS), avisador.engine.connect() as c:
        abiertas = c.scalar(
            text(
                "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() "
                "AND state = 'idle in transaction'"
            )
        )
    assert abiertas == 0
