"""Feature 018 · US4: lo que se retira deja de verse en la siguiente consulta (T027; SC-002)."""

from datetime import date, datetime, timedelta

import pytest

from app.api.deps_area import SIN_MEMBRESIA
from app.services import ventajas
from app.services.fechas import inicio_de_dia
from tests.avisador import madrid
from tests.conftest import (
    consultar,
    crear_admin,
    crear_cliente,
    entrar,
    entrar_cuenta,
    escribir,
    socio_vigente,
)
from tests.escaparate import CODIGO, CONDICIONES, empresa, ventaja

AHORA = madrid(2026, 6, 15, 12)
ULTIMO_DIA = date(2026, 6, 20)
SEGUNDO = timedelta(seconds=1)
PANEL = "/api/admin/area"


@pytest.fixture
def reloj(monkeypatch):
    """Instante con el que se miran la membresía y las fechas; `reloj(otro)` lo cambia."""

    def poner(cuando: datetime) -> None:
        monkeypatch.setattr(ventajas.membresia, "ahora_utc", lambda: cuando)

    poner(AHORA)
    return poner


@pytest.fixture
def escena(base_migrada, reloj):
    """Un socio, el panel, una empresa y su ventaja visible, recién consultada."""
    crear_admin(base_migrada)
    socio = socio_vigente(base_migrada, ahora=AHORA)
    ficha = empresa(base_migrada)
    v = ventaja(base_migrada, ficha, hasta=ULTIMO_DIA, codigo=CODIGO)
    with (
        crear_cliente(base_migrada, ip="203.0.113.21") as area,
        crear_cliente(base_migrada) as panel,
    ):
        assert entrar_cuenta(area).status_code == 200
        assert entrar(panel).status_code == 200
        assert _ve(area) == [v]
        yield {"area": area, "panel": panel, "empresa": ficha, "ventaja": v, "socio": socio}


def _ve(area) -> list[int]:
    r = area.get("/api/area/yo/ventajas")
    assert r.status_code == 200, r.text
    return [v["id"] for e in r.json()["empresas"] for v in e["ventajas"]]


def _cambiar(panel, ruta: str, **cambios) -> dict:
    actual = panel.get(f"{PANEL}/{ruta}").json()
    r = escribir(panel, "PATCH", f"{PANEL}/{ruta}", json={"version": actual["version"], **cambios})
    assert r.status_code == 200, r.text
    return r.json()


def test_despublicar_y_volver_a_publicar(escena):
    ruta = f"ventajas/{escena['ventaja']}"
    assert _cambiar(escena["panel"], ruta, publicada=False)["estado"] == "borrador"
    assert _ve(escena["area"]) == []
    assert _cambiar(escena["panel"], ruta, publicada=True)["estado"] == "visible"
    assert _ve(escena["area"]) == [escena["ventaja"]]


def test_deshabilitar_la_empresa_y_volver_a_habilitarla(escena):
    ruta = f"empresas/{escena['empresa']}"
    assert _cambiar(escena["panel"], ruta, habilitada=False)["ventajas_visibles"] == 0
    assert _ve(escena["area"]) == []
    assert _cambiar(escena["panel"], ruta, habilitada=True)["ventajas_visibles"] == 1
    assert _ve(escena["area"]) == [escena["ventaja"]]


def test_archivar_y_recuperar(base_migrada, escena):
    """FR-008: no se pierde nada, vuelve sin habilitar y la web no cambia."""
    panel, ruta = escena["panel"], f"empresas/{escena['empresa']}"
    _cambiar(panel, ruta, publicada_web=True, version_web=1)
    archivada = _cambiar(panel, ruta, archivada=True)
    assert (archivada["estado"], archivada["publicada_web"]) == ("archivada", True)
    assert archivada["archivada_en"] == "2026-06-15T10:00:00.000Z"
    assert _ve(escena["area"]) == []
    assert panel.get(f"{PANEL}/ventajas/{escena['ventaja']}").json()["estado"] == "oculta"

    # Habilitarla sin recuperarla no vale, ni aunque se pida a la vez que se archiva.
    for cambios in ({"habilitada": True}, {"habilitada": True, "archivada": True}):
        r = escribir(
            panel, "PATCH", f"{PANEL}/{ruta}", json={"version": archivada["version"], **cambios}
        )
        assert (r.status_code, r.json()["error"]) == (409, ventajas.HABILITAR_ARCHIVADA)

    recuperada = _cambiar(panel, ruta, archivada=False)
    assert (recuperada["estado"], recuperada["ventajas_total"]) == ("deshabilitada", 1)
    assert (recuperada["archivada_en"], recuperada["publicada_web"]) == (None, True)
    assert _ve(escena["area"]) == []
    _cambiar(panel, ruta, habilitada=True)
    assert _ve(escena["area"]) == [escena["ventaja"]]
    acciones = consultar(
        base_migrada, "SELECT accion FROM auditoria WHERE accion LIKE 'empresa.%' ORDER BY id"
    )
    assert [a for (a,) in acciones] == [
        "empresa.actualizada",
        "empresa.archivada",
        "empresa.recuperada",
        "empresa.habilitada",
    ]


def test_recuperar_y_habilitar_a_la_vez(escena):
    """Es una sola petición y las dos cosas se piden de forma explícita."""
    ruta = f"empresas/{escena['empresa']}"
    _cambiar(escena["panel"], ruta, archivada=True)
    r = escribir(
        escena["panel"],
        "PATCH",
        f"{PANEL}/{ruta}",
        json={"version": 2, "archivada": False, "habilitada": True},
    )
    # Recuperar deja siempre sin habilitar: se rechaza en vez de ignorar la mitad (R9).
    assert (r.status_code, r.json()["error"]) == (409, ventajas.HABILITAR_ARCHIVADA)


def test_caduca_al_acabar_su_ultimo_dia(escena, reloj):
    fin = inicio_de_dia(ULTIMO_DIA + timedelta(days=1))
    reloj(fin - SEGUNDO)
    assert _ve(escena["area"]) == [escena["ventaja"]]
    reloj(fin)
    assert _ve(escena["area"]) == []


@pytest.mark.parametrize("dia", [date(2027, 3, 28), date(2026, 10, 25)])
def test_un_solo_dia_con_cambio_de_hora(base_migrada, escena, reloj, dia):
    unica = ventaja(base_migrada, escena["empresa"], desde=dia, hasta=dia)
    abre, cierra = inicio_de_dia(dia), inicio_de_dia(dia + timedelta(days=1))
    for cuando, visible in (
        (abre - SEGUNDO, False),
        (abre, True),
        (cierra - SEGUNDO, True),
        (cierra, False),
    ):
        reloj(cuando)
        assert (unica in _ve(escena["area"])) is visible, cuando


def test_cambia_la_modalidad_que_la_puede_usar(escena):
    ruta = f"ventajas/{escena['ventaja']}"
    _cambiar(escena["panel"], ruta, modalidad="colaborador")
    assert _ve(escena["area"]) == []
    _cambiar(escena["panel"], ruta, modalidad="base")
    assert _ve(escena["area"]) == [escena["ventaja"]]


def _denegado(area) -> None:
    r = area.get("/api/area/yo/ventajas")
    assert (r.status_code, r.json()) == (403, {"error": SIN_MEMBRESIA})
    assert CODIGO not in r.text and CONDICIONES[:10] not in r.text


def test_la_cuota_vence_con_la_sesion_abierta(escena, reloj):
    reloj(escena["socio"]["fin"] - SEGUNDO)
    assert escena["area"].get("/api/area/yo/ventajas").status_code == 200
    reloj(escena["socio"]["fin"])
    _denegado(escena["area"])


def test_la_membresia_se_suspende_con_la_sesion_abierta(base_migrada, escena):
    consultar(base_migrada, "UPDATE socios SET suspendido_en = now(), motivo_suspension = 'Prueba'")
    _denegado(escena["area"])
