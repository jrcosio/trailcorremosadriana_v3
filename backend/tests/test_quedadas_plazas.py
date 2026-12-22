"""Feature 020 · US4: apuntarse y cancelar la plaza (T024; FR-012 a FR-018)."""

import pytest

from tests.conftest import consultar, crear_cuenta, escribir_cuenta
from tests.salidas import (
    QUEDADAS,
    acciones,
    caducar,
    con_plaza,
    confirmadas,
    mover,
    organizador,
    quedada,
    sesion,
    socio,
)

ANA = "ana@example.test"
SOLO_SOCIOS = {"error": "Para apuntarte necesitas una membresía activa."}


@pytest.fixture
def ana(base_con_admin):
    return socio(base_con_admin, ANA)


@pytest.fixture
def cliente(base_con_admin, ana):
    with sesion(base_con_admin, ANA) as c:
        yield c


def _yo(c, metodo: str, q: int):
    return escribir_cuenta(c, metodo, f"{QUEDADAS}/{q}/yo")


def test_apuntarse_y_cancelar(cliente, base_con_admin):
    q = quedada(base_con_admin, aforo=2)
    r = _yo(cliente, "PUT", q)
    assert (r.status_code, r.json()) == (
        200,
        {
            "apuntado": True,
            "inscritos": 1,
            "aforo": 2,
            "situacion": "abierta",
            "motivo_no": None,
            "puede_apuntarse": False,
            "puede_cancelar": True,
        },
    )
    assert _yo(cliente, "PUT", q).json() == r.json()  # repetirla no ocupa otra (FR-014)
    assert confirmadas(base_con_admin, q) == 1
    ficha = cliente.get(f"{QUEDADAS}/{q}").json()
    assert {k: ficha[k] for k in r.json()} == r.json()

    r = _yo(cliente, "DELETE", q)
    assert (r.json()["apuntado"], r.json()["inscritos"]) == (False, 0)
    assert r.json()["puede_apuntarse"] is True
    assert _yo(cliente, "DELETE", q).json() == r.json()
    # Volver a apuntarse reutiliza la fila, con la hora de ahora.
    assert _yo(cliente, "PUT", q).json()["inscritos"] == 1
    [(estado, cancelada, nueva)] = consultar(
        base_con_admin,
        "SELECT estado, cancelada_en, creada_en > now() - interval '1 minute' "
        "FROM inscripciones_quedada",
    )
    assert (estado, cancelada, nueva) == ("confirmada", None, True)
    # Ni correos ni auditoría por las plazas (FR-038).
    assert consultar(base_con_admin, "SELECT count(*) FROM correos") == [(0,)]
    assert acciones(base_con_admin) == [("quedada.creada", "administrador", None, {})]


def test_la_ultima_plaza_y_la_siguiente_persona(cliente, base_con_admin):
    q = quedada(base_con_admin, aforo=1)
    r = _yo(cliente, "PUT", q).json()
    assert (r["situacion"], r["motivo_no"], r["puede_cancelar"]) == ("completa", None, True)
    socio(base_con_admin, "eva@example.test")
    with sesion(base_con_admin, "eva@example.test") as eva:
        r = _yo(eva, "PUT", q)
        assert (r.status_code, r.json()["error"]) == (
            409,
            "La quedada está completa: no quedan plazas.",
        )
        _yo(cliente, "DELETE", q)
        assert _yo(eva, "PUT", q).status_code == 200
    assert confirmadas(base_con_admin, q) == 1


def test_sin_aforo_no_hay_limite(cliente, base_con_admin):
    q = quedada(base_con_admin, aforo=None)
    for n in range(3):
        con_plaza(base_con_admin, q, crear_cuenta(base_con_admin, f"c{n}@example.test"))
    r = _yo(cliente, "PUT", q).json()
    assert (r["inscritos"], r["aforo"], r["situacion"]) == (4, None, "abierta")


def test_el_plazo_cierra_el_alta_pero_no_la_cancelacion(cliente, base_con_admin):
    """Se puede cancelar hasta la salida (FR-016)."""
    q = quedada(base_con_admin)
    _yo(cliente, "PUT", q)
    consultar(base_con_admin, "UPDATE quedadas SET limite_inscripcion = now()")
    assert cliente.get(f"{QUEDADAS}/{q}").json()["puede_cancelar"] is True
    r = _yo(cliente, "DELETE", q)
    assert (r.status_code, r.json()["motivo_no"]) == (200, "cerrada")
    assert _yo(cliente, "PUT", q).status_code == 409


def test_sin_limite_propio_se_admite_hasta_la_salida(cliente, base_con_admin):
    q = quedada(base_con_admin)
    mover(base_con_admin, q, "now() + interval '20 seconds'")
    assert _yo(cliente, "PUT", q).status_code == 200
    mover(base_con_admin, q)
    r = _yo(cliente, "DELETE", q)
    assert (r.status_code, r.json()) == (409, {"error": "Esta quedada ya ha salido."})
    assert _yo(cliente, "PUT", q).json()["apuntado"] is True  # ya la tenía: no es un error
    assert confirmadas(base_con_admin, q) == 1


def test_solo_se_apuntan_los_socios(base_con_admin):
    """También si está abierta a cuentas; organizar tampoco basta (FR-012)."""
    organizador(base_con_admin)
    crear_cuenta(base_con_admin)
    abierta = quedada(base_con_admin, audiencia="cuentas")
    de_socios = quedada(base_con_admin)
    for correo in (ANA, "olga@example.test"):
        with sesion(base_con_admin, correo) as c:
            assert c.get(f"{QUEDADAS}/{abierta}").json()["motivo_no"] == "solo_socios"
            r = _yo(c, "PUT", abierta)
            assert (r.status_code, r.json()) == (403, SOLO_SOCIOS)
            assert _yo(c, "PUT", de_socios).status_code == 404
            assert _yo(c, "DELETE", de_socios).status_code == 404


def test_un_antiguo_socio_cancela_pero_no_vuelve(cliente, base_con_admin, ana):
    """FR-017."""
    q, otra = quedada(base_con_admin), quedada(base_con_admin, audiencia="cuentas")
    for quedada_id in (q, otra):
        _yo(cliente, "PUT", quedada_id)
    caducar(base_con_admin, ana)
    assert _yo(cliente, "PUT", q).json()["apuntado"] is True  # repetir tras caducar
    r = _yo(cliente, "DELETE", q)
    assert (r.status_code, r.json()["apuntado"]) == (200, False)
    # Ya no la ve, pero repetir la orden no da error (FR-014).
    assert _yo(cliente, "DELETE", q).status_code == 200
    assert cliente.get(f"{QUEDADAS}/{q}").status_code == 404
    assert _yo(cliente, "PUT", q).status_code == 404
    _yo(cliente, "DELETE", otra)
    assert _yo(cliente, "PUT", otra).status_code == 403
    assert confirmadas(base_con_admin, q) == confirmadas(base_con_admin, otra) == 0


def test_organizar_no_ocupa_plaza_y_quien_es_socio_puede_apuntarse(base_con_admin):
    from tests.salidas import designar

    luis = socio(base_con_admin, "luis@example.test")
    designar(base_con_admin, luis)
    q = quedada(base_con_admin, luis)
    with sesion(base_con_admin, "luis@example.test") as c:
        assert c.get(f"{QUEDADAS}/{q}").json()["inscritos"] == 0
        assert _yo(c, "PUT", q).json()["inscritos"] == 1


def test_limite_por_hora(cliente, base_con_admin):
    """FR-018: sesenta órdenes por hora entre apuntarse y cancelar."""
    q = quedada(base_con_admin)
    for n in range(60):
        assert _yo(cliente, "DELETE" if n % 2 else "PUT", q).status_code == 200
    r = _yo(cliente, "PUT", q)
    assert r.status_code == 429 and int(r.headers["Retry-After"]) > 0
    assert confirmadas(base_con_admin, q) == 0
    assert cliente.get(f"{QUEDADAS}/{q}").status_code == 200
