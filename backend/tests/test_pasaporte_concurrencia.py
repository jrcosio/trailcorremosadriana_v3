"""Feature 019 · US3 y US6: dos personas a la vez, con conexiones reales (T022 y T034)."""

import pytest

from app.models import Cuenta
from app.services import clasificaciones, cuentas, vinculos
from app.services.errores import Conflicto, NoEncontrado
from tests.conftest import PASSWORD_CUENTA, consultar, crear_cuenta
from tests.corredores import (
    CLASE,
    abrir,
    admin_de,
    clasificar,
    estados,
    fila_de,
    filas,
    pedir,
    vincular,
)
from tests.test_ventajas_concurrencia import _a_la_vez, _uno_solo

VUELTAS = 6


@pytest.fixture
def base(base_importada):
    clasificar(base_importada)
    abrir(base_importada)
    return base_importada


def _aprobar(solicitud: int, fila: int, admin: int, version: int = 1):
    return lambda db: vinculos.aprobar(db, solicitud, version, admin, fila, True, None)


def _vaciar(url: str) -> None:
    consultar(url, "DELETE FROM solicitudes_vinculo")


def test_la_misma_fila_para_dos_cuentas(base):
    """Nunca acaba en las dos, por muchas veces que se intente a la vez (SC-003)."""
    ana, eva, admin = crear_cuenta(base), crear_cuenta(base, "eva@example.test"), admin_de(base)
    fila = fila_de(base, "101")
    for _ in range(VUELTAS):
        una, otra = pedir(base, ana, "101"), pedir(base, eva, "101")
        errores = _a_la_vez(base, _aprobar(una, fila, admin), _aprobar(otra, fila, admin))
        _uno_solo(errores)
        assert "vinculado" in str(next(e for e in errores if e).mensaje)
        assert estados(base) == [("vigente", fila, 1)]
        assert consultar(base, "SELECT estado FROM solicitudes_vinculo ORDER BY estado") == [
            ("aprobada",),
            ("pendiente",),
        ]
        _vaciar(base)


def test_dos_decisiones_sobre_la_misma_solicitud(base):
    ana, admin = crear_cuenta(base), admin_de(base)
    fila = fila_de(base, "101")
    for _ in range(VUELTAS):
        pedida = pedir(base, ana, "101")
        _uno_solo(
            _a_la_vez(
                base,
                _aprobar(pedida, fila, admin),
                lambda db, s=pedida: vinculos.rechazar(db, s, 1, admin, "No coincide.", None),
            )
        )
        [(estado,)] = consultar(base, "SELECT estado FROM solicitudes_vinculo")
        assert len(estados(base)) == (1 if estado == "aprobada" else 0)
        _vaciar(base)


def test_la_misma_solicitud_dos_veces(base):
    ana = crear_cuenta(base)
    for _ in range(VUELTAS):
        _uno_solo(
            _a_la_vez(base, *[lambda db: vinculos.solicitar(db, ana, CLASE, "101", "")] * 2),
            vinculos.YA_PEDIDA,
        )
        assert consultar(base, "SELECT count(*) FROM solicitudes_vinculo") == [(1,)]
        _vaciar(base)


@pytest.mark.parametrize("vuelta", range(3))
def test_solicitar_y_darse_de_baja(base, vuelta):
    ana = crear_cuenta(base)
    errores = _a_la_vez(
        base,
        lambda db: vinculos.solicitar(db, ana, CLASE, "101", "Texto privado"),
        lambda db: cuentas.dar_de_baja(db, db.get_one(Cuenta, ana), PASSWORD_CUENTA),
    )
    assert errores[1] is None
    assert errores[0] is None or isinstance(errores[0], vinculos.CuentaNoActiva)
    # Gane quien gane, no queda nada suyo (FR-046).
    assert consultar(base, "SELECT count(*) FROM solicitudes_vinculo") == [(0,)]


@pytest.mark.parametrize("vuelta", range(3))
def test_aprobar_y_darse_de_baja(base, vuelta):
    ana, admin = crear_cuenta(base), admin_de(base)
    pedida = pedir(base, ana, "101")
    errores = _a_la_vez(
        base,
        _aprobar(pedida, fila_de(base, "101"), admin),
        lambda db: cuentas.dar_de_baja(db, db.get_one(Cuenta, ana), PASSWORD_CUENTA),
    )
    assert errores[1] is None
    assert errores[0] is None or isinstance(errores[0], NoEncontrado)
    assert estados(base) == []


@pytest.mark.parametrize("vuelta", range(4))
def test_aprobar_e_importar_a_la_vez(base, vuelta):
    """O se aprueba antes y queda en revisión, o la fila ya no está: nunca apunta a otra persona."""
    ana, admin = crear_cuenta(base), admin_de(base)
    pedida = pedir(base, ana, "101")
    nuevas = filas([("101", "Otra Persona Ficticia", 1, "02:20:00", "Senior", "F", "")])
    errores = _a_la_vez(
        base,
        _aprobar(pedida, fila_de(base, "101"), admin),
        lambda db: clasificaciones.importar_directo(
            db, "trail-27k", "2026", "Corregida", "c.csv", nuevas, True, True
        ),
    )
    assert errores[1] is None
    if errores[0] is None:
        assert estados(base) == [("en_revision", None, 2)]
    else:
        assert isinstance(errores[0], Conflicto) and errores[0].mensaje == vinculos.FILA_CAMBIADA
        assert estados(base) == []


@pytest.mark.parametrize("vuelta", range(4))
def test_confirmar_e_importar_a_la_vez(base, vuelta):
    ana, admin = crear_cuenta(base), admin_de(base)
    vinculo = vincular(base, ana, "101")
    clasificar(base)
    fila = fila_de(base, "101")
    errores = _a_la_vez(
        base,
        lambda db: vinculos.confirmar(db, vinculo, 2, admin, fila, True),
        lambda db: clasificaciones.importar_directo(
            db, "trail-27k", "2026", "Corregida", "c.csv", filas(), True, True
        ),
    )
    assert errores[1] is None
    assert errores[0] is None or errores[0].mensaje == vinculos.FILA_CAMBIADA
    assert estados(base) == [("en_revision", None, 2 if errores[0] else 4)]


def test_confirmar_dos_veces_y_retirar_a_la_vez(base):
    ana, admin = crear_cuenta(base), admin_de(base)
    vinculo = vincular(base, ana, "101")
    clasificar(base)
    fila = fila_de(base, "101")
    _uno_solo(
        _a_la_vez(base, *[lambda db: vinculos.confirmar(db, vinculo, 2, admin, fila, True)] * 2)
    )
    assert estados(base) == [("vigente", fila, 3)]
    errores = _a_la_vez(
        base, *[lambda db: vinculos.retirar(db, vinculo, 3, admin, "Se aprobó por error.")] * 2
    )
    assert sum(e is None for e in errores) == 1
    assert isinstance(next(e for e in errores if e), Conflicto | NoEncontrado)
    assert estados(base) == []
