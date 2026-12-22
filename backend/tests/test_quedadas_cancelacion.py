"""Feature 020 · US6: listado operativo y cancelar una quedada (T033; FR-030, FR-032 a FR-034)."""

import pytest

from app.correo.plantillas import componer
from app.services import correo
from tests.conftest import consultar, correos_encolados, crear_cuenta, escribir_cuenta
from tests.salidas import (
    ORG,
    QUEDADAS,
    acciones,
    con_plaza,
    confirmadas,
    mover,
    organizador,
    quedada,
    sesion,
    socio,
)

MOTIVO = "Aviso de tormenta en la zona"


@pytest.fixture
def olga_id(base_con_admin):
    return organizador(base_con_admin)


@pytest.fixture
def olga(base_con_admin, olga_id):
    with sesion(base_con_admin, ORG) as c:
        yield c


@pytest.fixture
def salida(base_con_admin, olga_id):
    """Dos plazas confirmadas, una de ellas de una cuenta suspendida, y otra cancelada."""
    url = base_con_admin
    q = quedada(url, olga_id)
    con_plaza(url, q, socio(url, "ana@example.test"))
    con_plaza(url, q, socio(url, "eva@example.test", "Eva", "Supuesta"), "cancelada")
    luis = socio(url, "luis@example.test", "Luis", "Inventado Gil")
    con_plaza(url, q, luis)
    consultar(
        url, "UPDATE cuentas SET estado = 'suspendida', suspendida_en = now() WHERE id = :c", c=luis
    )
    return q


def _cancelar(c, q, motivo=MOTIVO, version=1):
    return escribir_cuenta(
        c, "POST", f"{QUEDADAS}/{q}/cancelar", json={"motivo": motivo, "version": version}
    )


def test_listado_operativo(olga, salida):
    """Nombre completo, estado y fechas; nada de correos ni de cuentas (FR-030)."""
    r = olga.get(f"{QUEDADAS}/{salida}/participantes").json()
    assert (r["confirmadas"], r["total"]) == (2, 3)
    assert [(p["nombre"], p["estado"]) for p in r["elementos"]] == [
        ("Ana Prueba Vega", "confirmada"),
        ("Luis Inventado Gil", "confirmada"),
        ("Eva Supuesta", "cancelada"),
    ]
    assert set(r["elementos"][0]) == {"id", "nombre", "estado", "inscrita_en", "cancelada_en"}
    assert "@" not in str(r)
    pagina = olga.get(
        f"{QUEDADAS}/{salida}/participantes", params={"limite": 1, "desplazamiento": 2}
    ).json()
    assert [p["nombre"] for p in pagina["elementos"]] == ["Eva Supuesta"]


def test_el_listado_es_solo_de_quien_organiza(base_con_admin, salida):
    organizador(base_con_admin, "otro@example.test")
    socio(base_con_admin, "mar@example.test")
    for correo_ in ("otro@example.test", "mar@example.test"):
        with sesion(base_con_admin, correo_) as c:
            assert c.get(f"{QUEDADAS}/{salida}/participantes").status_code == 404
            assert _cancelar(c, salida).status_code == 404
    consultar(
        base_con_admin,
        "UPDATE designaciones_organizador SET revocada_en = now(), motivo = 'Fin'",
    )
    with sesion(base_con_admin, ORG) as c:
        assert c.get(f"{QUEDADAS}/{salida}/participantes").status_code == 404
        assert _cancelar(c, salida).status_code == 404


def test_cancelar_avisa_a_cada_plaza_y_conserva_el_listado(olga, base_con_admin, salida):
    r = _cancelar(olga, salida, f"  {MOTIVO} ")
    assert r.status_code == 200, r.text
    f = r.json()
    assert (f["situacion"], f["motivo_cancelacion"], f["version"]) == ("cancelada", MOTIVO, 2)
    assert (f["editable"], f["gpx"], f["inscritos"]) == (False, None, 2)
    correos = correos_encolados(base_con_admin)
    assert [c["destinatario"] for c in correos] == ["ana@example.test", "luis@example.test"]
    assert {c["plantilla"] for c in correos} == {"quedada_cancelada"}
    datos = correos[0]["datos"]
    assert set(datos) == {"nombre", "titulo", "inicio", "motivo", "quedada", "area"}
    assert (datos["nombre"], datos["motivo"]) == ("Ana", MOTIVO)
    assert datos["quedada"].endswith(f"/area-penasagra/entrenamientos/{salida}")
    asunto, bloques, _ = componer("quedada_cancelada", datos)
    assert asunto == "Se ha cancelado la quedada «Vuelta ficticia»"
    assert f"Motivo: {MOTIVO}" in bloques and "hora peninsular" in str(bloques)
    assert acciones(base_con_admin)[-1] == ("quedada.cancelada", "cuenta", MOTIVO, {})
    # El listado sigue ahí y ya nadie entra ni sale.
    assert olga.get(f"{QUEDADAS}/{salida}/participantes").json()["confirmadas"] == 2
    with sesion(base_con_admin, "ana@example.test") as ana:
        ficha = ana.get(f"{QUEDADAS}/{salida}").json()
        assert (ficha["apuntado"], ficha["puede_cancelar"]) == (True, False)
        assert ficha["motivo_cancelacion"] == MOTIVO
        r = escribir_cuenta(ana, "DELETE", f"{QUEDADAS}/{salida}/yo")
        assert (r.status_code, r.json()) == (409, {"error": "Esta quedada está cancelada."})


def test_cancelar_dos_veces_no_repite_los_correos(olga, base_con_admin, salida):
    assert _cancelar(olga, salida).status_code == 200
    for version in (1, 2):
        r = _cancelar(olga, salida, version=version)
        assert (r.status_code, r.json()) == (409, {"error": "Esta quedada está cancelada."})
    assert len(correos_encolados(base_con_admin)) == 2  # SC-006


@pytest.mark.parametrize("motivo", ["", " no ", "x" * 501, None, 5])
def test_cancelar_exige_un_motivo(olga, base_con_admin, salida, motivo):
    r = _cancelar(olga, salida, motivo)
    assert (r.status_code, r.json()) == (400, {"error": "Revisa el campo «motivo»."})
    assert consultar(base_con_admin, "SELECT estado FROM quedadas") == [("publicada",)]
    assert correos_encolados(base_con_admin) == []


def test_ni_con_datos_anticuados_ni_ya_realizada(olga, base_con_admin, salida):
    assert _cancelar(olga, salida, version=9).status_code == 409
    mover(base_con_admin, salida)
    r = _cancelar(olga, salida)
    assert (r.status_code, r.json()) == (409, {"error": "Esta quedada ya ha salido."})
    assert correos_encolados(base_con_admin) == []


def test_si_falla_a_medias_no_queda_nada(olga, base_con_admin, salida, monkeypatch):
    """Los correos van en la misma transacción: o todo o nada (FR-034)."""
    de_verdad, veces = correo.encolar, []

    def falla(*args, **kw):
        veces.append(1)
        if len(veces) == 2:
            raise RuntimeError("averiado")
        return de_verdad(*args, **kw)

    monkeypatch.setattr(correo, "encolar", falla)
    with pytest.raises(RuntimeError):
        _cancelar(olga, salida)
    assert consultar(base_con_admin, "SELECT estado, version FROM quedadas") == [("publicada", 1)]
    assert correos_encolados(base_con_admin) == []
    assert confirmadas(base_con_admin, salida) == 2


def test_sin_nadie_apuntado_no_hay_correos(olga, base_con_admin, olga_id):
    crear_cuenta(base_con_admin, "nadie@example.test")
    q = quedada(base_con_admin, olga_id)
    assert _cancelar(olga, q).status_code == 200
    assert correos_encolados(base_con_admin) == []
