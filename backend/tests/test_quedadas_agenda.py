"""Feature 020 · US3 y US8: agenda, ficha y motivos (T020 y T039; FR-006 a FR-011)."""

from datetime import timedelta

import pytest

from app.models import Quedada
from app.services.membresia import ahora_utc
from app.services.quedadas import situacion_de
from tests.conftest import consultar, crear_cuenta, escribir_cuenta
from tests.salidas import (
    ORG,
    QUEDADAS,
    caducar,
    con_plaza,
    en_dias,
    mover,
    organizador,
    quedada,
    sesion,
    socio,
)

ANA = "ana@example.test"
NO_EXISTE = {"error": "La quedada no existe."}


def _ids(c, **filtros) -> list[int]:
    r = c.get(QUEDADAS, params=filtros)
    assert r.status_code == 200, r.text
    return [q["id"] for q in r.json()["elementos"]]


def test_proximas_por_cercania_y_pasadas_por_recientes(base_con_admin):
    url = base_con_admin
    socio(url, ANA)
    lejos, cerca, ayer, antes = (quedada(url, inicio=en_dias(d)) for d in (30, 3, 5, 6))
    mover(url, ayer, "now() - interval '1 day'")
    mover(url, antes, "now() - interval '9 days'")
    consultar(
        url,
        "UPDATE quedadas SET estado = 'cancelada', cancelada_en = now(), "
        "motivo_cancelacion = 'Lluvia' WHERE id = :q",
        q=lejos,
    )
    with sesion(url, ANA) as c:
        assert _ids(c) == [cerca, lejos]  # una cancelada sigue en su lista (FR-006)
        assert _ids(c, pasadas=True) == [ayer, antes]
        agenda = c.get(QUEDADAS).json()
        assert [q["situacion"] for q in agenda["elementos"]] == ["abierta", "cancelada"]
        assert (agenda["total"], agenda["socio"], agenda["organizador"]) == (2, True, False)
        assert _ids(c, limite=1) == [cerca] and _ids(c, limite=1, desplazamiento=1) == [lejos]
        for malo in ({"limite": 0}, {"limite": 101}, {"desplazamiento": -1}):
            assert c.get(QUEDADAS, params=malo).status_code == 400
        # A la hora exacta de la salida ya es pasada.
        mover(url, cerca, "now()")
        assert _ids(c) == [lejos] and _ids(c, pasadas=True)[0] == cerca


def test_campos_de_la_agenda(base_con_admin):
    url = base_con_admin
    ana = socio(url, ANA)
    q = quedada(url, organizador(url), aforo=2)
    con_plaza(url, q, ana)
    with sesion(url, ANA) as c:
        [fila] = c.get(QUEDADAS).json()["elementos"]
    assert set(fila) == {
        "id",
        "titulo",
        "inicio",
        "punto_encuentro",
        "distancia_km",
        "desnivel_m",
        "dificultad",
        "inscritos",
        "aforo",
        "situacion",
        "apuntado",
        "organizo",
    }
    assert (fila["inscritos"], fila["apuntado"], fila["organizo"]) == (1, True, False)


def test_que_ve_cada_persona(base_con_admin):
    """FR-007 y FR-008: lo que no puede ver, ni en la agenda ni por su dirección."""
    url = base_con_admin
    olga = organizador(url)
    organizador(url, "otro@example.test")
    socio(url, ANA)
    crear_cuenta(url, "cuenta@example.test")
    antigua = socio(url, "antigua@example.test")
    caducar(url, antigua)
    de_socios = quedada(url, olga, inicio=en_dias(3))
    con_su_plaza = quedada(url, olga, inicio=en_dias(4))
    abierta = quedada(url, olga, inicio=en_dias(5), audiencia="cuentas")
    con_plaza(url, con_su_plaza, antigua)
    todas = [de_socios, con_su_plaza, abierta]
    for correo, visibles in (
        (ANA, todas),
        (ORG, todas),
        ("otro@example.test", [abierta]),
        ("cuenta@example.test", [abierta]),
        ("antigua@example.test", [con_su_plaza, abierta]),
    ):
        with sesion(url, correo) as c:
            assert _ids(c) == visibles, correo
            for q in todas:
                r = c.get(f"{QUEDADAS}/{q}")
                assert r.status_code == (200 if q in visibles else 404), (correo, q)
            assert r.status_code == 200
            assert c.get(f"{QUEDADAS}/999").json() == NO_EXISTE
    # Revocada la designación, deja de ver las suyas.
    consultar(url, "UPDATE designaciones_organizador SET revocada_en = now(), motivo = 'Fin'")
    with sesion(url, ORG) as c:
        assert _ids(c) == [abierta]
        assert c.get(f"{QUEDADAS}/{de_socios}").json() == NO_EXISTE


def test_una_membresia_suspendida_no_abre_las_quedadas_de_socios(base_con_admin):
    url = base_con_admin
    ana = socio(url, ANA)
    quedada(url)
    consultar(
        url,
        "UPDATE socios SET suspendido_en = now(), motivo_suspension = 'Prueba' "
        "WHERE cuenta_id = :c",
        c=ana,
    )
    with sesion(url, ANA) as c:
        assert _ids(c) == []


def test_ficha_de_una_socia(base_con_admin):
    url = base_con_admin
    socio(url, ANA)
    q = quedada(url, organizador(url), limite_inscripcion=en_dias(9))
    with sesion(url, ANA) as c:
        f = c.get(f"{QUEDADAS}/{q}").json()
    assert (f["titulo"], f["responsable"], f["ritmo"]) == (
        "Vuelta ficticia",
        "Olga Ficticia",
        "Tranquilo",
    )
    assert (f["recorrido"], f["recomendaciones"]) == (
        "De un sitio a otro y vuelta.",
        "Agua y frontal.",
    )
    assert f["limite_inscripcion"] < f["inicio"]
    assert (f["puede_apuntarse"], f["puede_cancelar"], f["motivo_no"]) == (True, False, None)
    assert (f["ve_inscritos"], f["organizo"], f["editable"], f["version"]) == (
        True,
        False,
        False,
        None,
    )


def test_quien_solo_tiene_plaza_no_ve_nombres_ni_track(base_con_admin, tmp_path):
    from tests.test_archivos_privados import _con_track

    url = base_con_admin
    organizador(url)
    antigua = socio(url, ANA)
    q, archivo = _con_track(url, str(tmp_path))
    con_plaza(url, q, antigua)
    caducar(url, antigua)
    with sesion(url, ANA, media_dir=str(tmp_path)) as c:
        f = c.get(f"{QUEDADAS}/{q}").json()
        assert (f["ve_inscritos"], f["gpx"]) == (False, None)
        assert (f["apuntado"], f["puede_cancelar"]) == (True, True)
        assert (f["inscritos"], f["punto_encuentro"]) == (1, "Plaza inventada")
        assert c.get(f"{QUEDADAS}/{q}/inscritos").status_code == 404


def test_prioridad_de_las_situaciones():
    """US8 (R8): se explica la primera que se cumpla; las fronteras son semiabiertas (FR-015)."""
    ahora = ahora_utc()
    un = timedelta(microseconds=1)

    def situacion(inicio, limite=None, aforo=None, estado="publicada", inscritos=1):
        q = Quedada(inicio=inicio, limite_inscripcion=limite, aforo=aforo, estado=estado)
        return situacion_de(q, inscritos, ahora)

    luego = ahora + timedelta(days=1)
    assert situacion(ahora, ahora - un, 1, "cancelada") == "cancelada"
    assert situacion(ahora, ahora - un, 1) == "realizada"
    assert situacion(luego, ahora, 1) == "cerrada"
    assert situacion(luego, ahora + un, 1) == "completa"
    assert situacion(luego, ahora + un, 2) == "abierta"
    assert situacion(luego, None, 1) == "completa"
    assert situacion(ahora + un, None, None) == "abierta"


@pytest.mark.parametrize(
    ("cambio", "motivo", "mensaje"),
    [
        (
            "estado = 'cancelada', cancelada_en = now(), motivo_cancelacion = 'Lluvia'",
            "cancelada",
            "Esta quedada está cancelada.",
        ),
        ("inicio = now()", "realizada", "Esta quedada ya ha salido."),
        ("limite_inscripcion = now()", "cerrada", "El plazo para apuntarse ha terminado."),
        ("aforo = 1", "completa", "La quedada está completa: no quedan plazas."),
    ],
)
def test_el_motivo_de_la_ficha_es_el_del_rechazo(base_con_admin, cambio, motivo, mensaje):
    """También para quien no es socio: la quedada no admite a nadie (R6 y R8)."""
    url = base_con_admin
    socio(url, ANA)
    crear_cuenta(url, "cuenta@example.test")
    q = quedada(url, audiencia="cuentas")
    con_plaza(url, q, socio(url, "eva@example.test"))
    consultar(url, f"UPDATE quedadas SET {cambio}")  # noqa: S608
    for correo in (ANA, "cuenta@example.test"):
        with sesion(url, correo) as c:
            f = c.get(f"{QUEDADAS}/{q}").json()
            assert (f["motivo_no"], f["puede_apuntarse"]) == (motivo, False)
            assert f["situacion"] == motivo
            r = escribir_cuenta(c, "PUT", f"{QUEDADAS}/{q}/yo")
            assert (r.status_code, r.json()) == (409, {"error": mensaje})
