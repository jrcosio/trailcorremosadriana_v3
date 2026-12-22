"""Feature 018 · La regla de visibilidad (FR-015, FR-016; research R3 a R5; T008 y T023)."""

from collections.abc import Iterator
from datetime import date, timedelta
from itertools import product

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.services import ventajas
from app.services.fechas import inicio_de_dia
from tests.avisador import madrid
from tests.escaparate import archivar, empresa, ventaja

AHORA = madrid(2026, 6, 15, 12)
SEGUNDO = timedelta(seconds=1)

EMPRESAS = ("deshabilitada", "habilitada", "archivada")
PUBLICADA = (False, True)
VIGENCIAS = {
    "antes": {"desde": date(2026, 6, 16), "hasta": date(2026, 6, 20)},
    "durante": {"desde": date(2026, 6, 10), "hasta": date(2026, 6, 20)},
    "despues": {"desde": date(2026, 6, 1), "hasta": date(2026, 6, 14)},
    "sin_ultimo_dia": {"desde": date(2026, 6, 1), "hasta": None},
}


@pytest.fixture
def db(base_migrada: str) -> Iterator[Session]:
    engine = create_engine(base_migrada)
    with Session(engine) as sesion:
        yield sesion
    engine.dispose()


def _empresa(url: str, estado: str, nombre: str) -> int:
    ficha = empresa(url, nombre, habilitada=estado == "habilitada")
    if estado == "archivada":
        archivar(url, ficha, AHORA)
    return ficha


def _estado_esperado(estado_empresa: str, publicada: bool, vigencia: str) -> str:
    """La regla de la spec escrita aparte, sin mirar el servicio."""
    if not publicada:
        return "borrador"
    if vigencia in ("antes", "despues"):
        return {"antes": "programada", "despues": "caducada"}[vigencia]
    return "visible" if estado_empresa == "habilitada" else "oculta"


def test_estado_de_las_24_combinaciones(base_migrada, db):
    esperado = {}
    for estado_empresa in EMPRESAS:
        ficha = _empresa(base_migrada, estado_empresa, f"Ficticia {estado_empresa}")
        for publicada, vigencia in product(PUBLICADA, VIGENCIAS):
            v = ventaja(base_migrada, ficha, publicada=publicada, **VIGENCIAS[vigencia])
            esperado[v] = _estado_esperado(estado_empresa, publicada, vigencia)
    assert len(esperado) == 24
    filas, total = ventajas.listar_ventajas(db, AHORA, limite=100)
    assert total == 24
    assert {f.ventaja.id: f.estado for f in filas} == esperado
    # Solo lo que no se ve lleva un motivo.
    assert all((f.motivo is None) == (f.estado == "visible") for f in filas)
    # Cada filtro devuelve las suyas, y los recuentos por empresa coinciden.
    for estado in ventajas.ESTADOS_TEXTO:
        suyas, n = ventajas.listar_ventajas(db, AHORA, estado=estado, limite=100)
        assert {f.ventaja.id for f in suyas} == {i for i, e in esperado.items() if e == estado}
        assert n == len(suyas)
    empresas, _ = ventajas.listar_empresas(db, AHORA, estado="todas")
    assert {e.estado: (e.total, e.visibles) for e in empresas} == {
        "deshabilitada": (8, 0),
        "habilitada": (8, 2),
        "archivada": (8, 0),
    }


def test_motivos(base_migrada, db):
    visible = empresa(base_migrada, "Ficticia visible")
    oculta = empresa(base_migrada, "Ficticia oculta", habilitada=False)
    archivada = empresa(base_migrada, "Ficticia archivada")
    archivar(base_migrada, archivada, AHORA)
    casos = {
        ventaja(base_migrada, visible, publicada=False): "Aún no está publicada.",
        ventaja(base_migrada, visible, **VIGENCIAS["antes"]): "Empieza el 16/06/2026.",
        ventaja(base_migrada, visible, **VIGENCIAS["despues"]): "Terminó el 14/06/2026.",
        ventaja(base_migrada, oculta): "La empresa no está habilitada en el área.",
        ventaja(base_migrada, archivada): "La empresa está archivada.",
        ventaja(base_migrada, visible): None,
    }
    for identificador, motivo in casos.items():
        assert ventajas.obtener_ventaja(db, identificador, AHORA).motivo == motivo


@pytest.mark.parametrize(
    "dia", [date(2026, 6, 15), date(2026, 3, 29), date(2026, 10, 25), date(2026, 12, 31)]
)
def test_instante_exacto_de_una_ventaja_de_un_solo_dia(base_migrada, db, dia):
    """De las 00:00 de ese día a las 00:00 del siguiente, también al cambiar la hora."""
    v = ventaja(base_migrada, empresa(base_migrada), desde=dia, hasta=dia)
    abre, cierra = inicio_de_dia(dia), inicio_de_dia(dia + timedelta(days=1))
    for ahora, estado in (
        (abre - SEGUNDO, "programada"),
        (abre, "visible"),
        (cierra - SEGUNDO, "visible"),
        (cierra, "caducada"),
    ):
        fila = ventajas.obtener_ventaja(db, v, ahora)
        assert (fila.estado, fila.desde, fila.hasta) == (estado, dia, dia), ahora
