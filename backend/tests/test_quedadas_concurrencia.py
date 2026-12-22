"""Feature 020 · Dos personas a la vez, con conexiones reales (T024, T033, T041 y T047; SC-003)."""

from dataclasses import replace

import pytest

from app.core.config import Settings
from app.models import Cuenta
from app.schemas.area_quedadas import QuedadaEntrada
from app.services import cuentas, designaciones, quedadas
from app.services.auditoria import Actor
from app.services.errores import Conflicto, NoEncontrado
from tests.conftest import PASSWORD_CUENTA, consultar, crear_cuenta
from tests.corredores import admin_de
from tests.salidas import con_plaza, confirmadas, cuerpo, organizador, quedada, socio
from tests.test_ventajas_concurrencia import _a_la_vez, _uno_solo

VUELTAS = 6
MOTIVO = "Lluvia prevista"


@pytest.fixture
def base(base_con_admin):
    return base_con_admin


def _socios(url: str, cuantos: int) -> list[int]:
    return [socio(url, f"s{n}@example.test") for n in range(cuantos)]


def _apuntar(cuenta: int, q: int):
    return lambda db: quedadas.apuntar(db, cuenta, q)


def _dejar(cuenta: int, q: int):
    return lambda db: quedadas.dejar(db, cuenta, q)


def _cancelar(url: str, actor: Actor, q: int, version: int = 1):
    ajustes = Settings(database_url=url, area_activa="si", correo_transporte="memoria")
    return lambda db: quedadas.cancelar(db, ajustes, actor, q, version, MOTIVO)


def _editar(actor: Actor, q: int, **cambios):
    datos = replace(QuedadaEntrada(**cuerpo()).datos(), **cambios)
    return lambda db: quedadas.editar(db, actor, q, 1, datos)


def _baja(cuenta_id: int):
    return lambda db: cuentas.dar_de_baja(db, db.get_one(Cuenta, cuenta_id), PASSWORD_CUENTA)


def test_la_ultima_plaza_es_de_una_sola_persona(base):
    """SC-003: ocho a la vez por la última, muchas veces: entra una y el resto recibe el motivo."""
    ocho = _socios(base, 8)
    otra = crear_cuenta(base, "ya@example.test")
    for _ in range(VUELTAS):
        q = quedada(base, aforo=2)
        con_plaza(base, q, otra)
        errores = _a_la_vez(base, *(_apuntar(c, q) for c in ocho))
        fallos = [e for e in errores if e]
        assert len(fallos) == 7
        assert {e.mensaje for e in fallos if isinstance(e, Conflicto)} == {quedadas.COMPLETA}
        assert all(isinstance(e, Conflicto) for e in fallos), fallos
        assert confirmadas(base, q) == 2


def test_la_misma_persona_dos_veces_a_la_vez(base):
    [ana] = _socios(base, 1)
    for _ in range(VUELTAS):
        q = quedada(base, aforo=1)
        assert _a_la_vez(base, *[_apuntar(ana, q)] * 3) == [None] * 3
        assert consultar(
            base, "SELECT count(*) FROM inscripciones_quedada WHERE quedada_id = :q", q=q
        ) == [(1,)]


def test_una_plaza_que_se_libera_a_la_vez_que_se_pide(base):
    """El recuento nunca supera el aforo, gane quien gane."""
    ana, eva = _socios(base, 2)
    for _ in range(VUELTAS):
        q = quedada(base, aforo=1)
        con_plaza(base, q, ana)
        errores = _a_la_vez(base, _dejar(ana, q), _apuntar(eva, q))
        assert errores[0] is None
        assert errores[1] is None or errores[1].mensaje == quedadas.COMPLETA
        assert confirmadas(base, q) == (1 if errores[1] is None else 0)


def test_cancelar_a_la_vez_que_se_apuntan_y_se_van(base):
    """Sin interbloqueos (R7) y con un correo por cada plaza que quedó confirmada (SC-006)."""
    cinco = _socios(base, 5)
    olga = organizador(base)
    for _ in range(VUELTAS):
        q = quedada(base, olga)
        for c in cinco[:3]:
            con_plaza(base, q, c)
        errores = _a_la_vez(
            base,
            _cancelar(base, Actor("cuenta", olga), q),
            _dejar(cinco[0], q),
            _dejar(cinco[1], q),
            _apuntar(cinco[3], q),
            _apuntar(cinco[4], q),
        )
        assert errores[0] is None
        assert all(e is None or getattr(e, "mensaje", "") == quedadas.CANCELADA for e in errores)
        avisadas = consultar(
            base,
            "SELECT cuenta_id FROM correos WHERE clave_unica LIKE :c ORDER BY 1",
            c=f"quedada:{q}:cancelada:%",
        )
        assert avisadas == consultar(
            base,
            "SELECT cuenta_id FROM inscripciones_quedada "
            "WHERE quedada_id = :q AND estado = 'confirmada' ORDER BY 1",
            q=q,
        )


def test_dos_cancelaciones_y_dos_ediciones(base):
    ana, olga = _socios(base, 1)[0], organizador(base)
    organiza, panel = Actor("cuenta", olga), Actor("administrador", admin_de(base))
    for _ in range(VUELTAS):
        q = quedada(base, olga)
        con_plaza(base, q, ana)
        _uno_solo(
            _a_la_vez(base, _editar(organiza, q, titulo="Una"), _editar(panel, q, titulo="Otra"))
        )
        _uno_solo(_a_la_vez(base, _cancelar(base, organiza, q, 2), _cancelar(base, panel, q, 2)))
        assert consultar(
            base,
            "SELECT count(*) FROM correos WHERE clave_unica LIKE :c",
            c=f"quedada:{q}:%",
        ) == [(1,)]


def test_bajar_el_aforo_a_la_vez_que_un_alta(base):
    ana, eva = _socios(base, 2)
    panel = Actor("administrador", admin_de(base))
    for _ in range(VUELTAS):
        q = quedada(base, aforo=2)
        con_plaza(base, q, ana)
        _a_la_vez(base, _editar(panel, q, aforo=1), _apuntar(eva, q))
        [(aforo,)] = consultar(base, "SELECT aforo FROM quedadas WHERE id = :q", q=q)
        assert confirmadas(base, q) <= aforo


def test_baja_a_la_vez_que_un_alta_y_que_una_cancelacion(base):
    """R7: la baja llega antes o después, nunca en medio, y no deja ni plaza ni correo suyos."""
    olga = organizador(base)
    for n in range(VUELTAS):
        ana = socio(base, f"baja{n}@example.test")
        con, sin = quedada(base, olga), quedada(base, olga)
        con_plaza(base, con, ana)
        errores = _a_la_vez(
            base, _baja(ana), _apuntar(ana, sin), _cancelar(base, Actor("cuenta", olga), con)
        )
        assert errores[0] is None and errores[2] is None, errores
        assert errores[1] is None or isinstance(errores[1], quedadas.CuentaNoActiva), errores
        assert confirmadas(base, sin) == 0
        assert consultar(
            base,
            "SELECT count(*) FROM correos WHERE cuenta_id = :c AND estado = 'pendiente'",
            c=ana,
        ) == [(0,)]
        assert consultar(
            base,
            "SELECT count(*) FROM correos WHERE destinatario = :d",
            d=f"baja{n}@example.test",
        ) == [(0,)]


def test_baja_del_organizador_a_la_vez_que_edita_y_que_crea(base):
    """No puede volver a quedar su nombre ni una quedada nueva a su cargo."""
    datos = QuedadaEntrada(**cuerpo()).datos()
    for n in range(VUELTAS):
        olga = organizador(base, f"olga{n}@example.test")
        q = quedada(base, olga)
        actor = Actor("cuenta", olga)
        errores = _a_la_vez(
            base,
            _baja(olga),
            _editar(actor, q, ritmo="Vivo"),
            lambda db, a=actor: quedadas.crear(db, a, datos),
        )
        assert errores[0] is None, errores
        assert errores[1] is None or isinstance(errores[1], NoEncontrado), errores
        assert errores[2] is None or isinstance(errores[2], quedadas.SinDesignacion), errores
        assert consultar(
            base, "SELECT DISTINCT responsable FROM quedadas WHERE organizador_id = :o", o=olga
        ) == [(quedadas.LA_ASOCIACION,)]


def test_revocar_a_la_vez_que_cancela(base):
    [ana], admin = _socios(base, 1), admin_de(base)
    for n in range(VUELTAS):
        olga = organizador(base, f"olga{n}@example.test")
        q = quedada(base, olga)
        con_plaza(base, q, ana)
        [(d,)] = consultar(
            base, "SELECT id FROM designaciones_organizador WHERE cuenta_id = :c", c=olga
        )
        errores = _a_la_vez(
            base,
            lambda db, d=d: designaciones.revocar(db, d, admin, "Fin de la prueba"),
            _cancelar(base, Actor("cuenta", olga), q),
        )
        assert errores[0] is None, errores
        assert errores[1] is None or isinstance(errores[1], NoEncontrado), errores
