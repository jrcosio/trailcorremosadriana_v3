"""Feature 017 · US7: ajustes y plantillas del panel (FR-032–FR-036; T048)."""

import re

import pytest

from app.correo import ejemplos, plantillas
from tests.avisador import madrid
from tests.conftest import (
    conceder,
    crear_admin,
    crear_cliente,
    crear_cuenta,
    entrar,
    escribir,
)

RUTA = "/api/admin/area/ajustes"
DIAS = "Revisa el campo «días de aviso»"


@pytest.fixture
def admin(base_migrada):
    crear_admin(base_migrada)
    with crear_cliente(base_migrada) as c:
        assert entrar(c).status_code == 200
        yield c


def _cambiar(c, **cambios):
    cambios.setdefault("version", c.get(RUTA).json()["version"])
    return escribir(c, "PATCH", RUTA, json=cambios)


def test_los_ajustes_del_principio(admin):
    a = admin.get(RUTA).json()
    assert a.pop("actualizado_en")
    assert a == {
        "dias_aviso": [30, 7, 1],
        "aviso_caducidad": True,
        "horas_alerta": 3,
        "horario": {"desde": "9:00", "hasta": "21:00"},
        # Feature 019 (FR-001): el Pasaporte nace cerrado.
        "pasaporte_acceso": "cerrado",
        # Feature 024 (FR-010, P43): nadie escribe a todos los socios hasta que se autorice.
        "informacion_a_socios": False,
        # Feature 025: `base_migrada` abre los módulos; cómo nacen, en `test_modulos_migracion.py`.
        "registro_estado": "abierto",
        "cuota_estado": "abierto",
        "ventajas_estado": "abierto",
        "entrenamientos_estado": "abierto",
        "articulos_estado": "abierto",
        "asociacion_estado": "abierto",
        "pasaporte_en_pausa": False,
        "version": 1,
    }


def test_guardar_ordena_sube_la_version_y_audita_solo_lo_que_cambia(admin, avisador):
    r = _cambiar(admin, dias_aviso=[3, 15], aviso_caducidad=True)
    assert r.status_code == 200, r.text
    assert (r.json()["dias_aviso"], r.json()["version"]) == ([15, 3], 2)
    assert admin.get(RUTA).json() == r.json()
    [fila] = avisador.filas("SELECT * FROM auditoria WHERE accion = 'ajustes.modificados'")
    assert (fila["entidad"], fila["entidad_id"]) == ("ajustes_area", "1")
    assert fila["datos"] == {"cambios": {"dias_aviso": [[30, 7, 1], [15, 3]]}}
    # Sin cambios, ni versión ni auditoría.
    assert _cambiar(admin, dias_aviso=[15, 3]).json()["version"] == 2
    assert len(avisador.filas("SELECT 1 FROM auditoria WHERE accion = 'ajustes.modificados'")) == 1


def test_sin_dias_no_hay_recordatorios(admin):
    assert _cambiar(admin, dias_aviso=[]).json()["dias_aviso"] == []


@pytest.mark.parametrize(
    "dias", [[0], [91], [-1], [7, 7], [1, 2, 3, 4, 5, 6], [1.5], ["7"], [True], [None], None, "7"]
)
def test_dias_no_validos(admin, dias):
    r = _cambiar(admin, dias_aviso=dias)
    assert r.status_code == 400 and r.json()["error"].startswith(DIAS), r.text
    assert admin.get(RUTA).json()["version"] == 1


@pytest.mark.parametrize("dias", [[1, 90], [1, 2, 3, 4, 5]])
def test_dias_en_el_limite(admin, dias):
    assert _cambiar(admin, dias_aviso=dias).status_code == 200


@pytest.mark.parametrize("horas", [1, 73, 2.5, "3", None, True])
def test_horas_no_validas(admin, horas):
    r = _cambiar(admin, horas_alerta=horas)
    assert r.status_code == 400 and "«horas para la alerta»" in r.json()["error"]


@pytest.mark.parametrize("horas", [2, 72])
def test_horas_en_el_limite(admin, horas):
    assert _cambiar(admin, horas_alerta=horas).json()["horas_alerta"] == horas


def test_caducidad_no_valida_y_horario_fijo(admin):
    assert "«aviso de caducidad»" in _cambiar(admin, aviso_caducidad=None).json()["error"]
    assert _cambiar(admin, horario={"desde": "8:00"}).status_code == 400
    assert admin.get(RUTA).json()["version"] == 1


def test_la_informacion_a_los_socios_se_activa_y_se_audita(admin, avisador):
    """Feature 024 (FR-010)."""
    for valor in (None, "sí", 1):
        r = _cambiar(admin, informacion_a_socios=valor)
        assert r.status_code == 400 and "«información a los socios»" in r.json()["error"]
    assert _cambiar(admin, informacion_a_socios=True).json()["informacion_a_socios"] is True
    [fila] = avisador.filas("SELECT datos FROM auditoria WHERE accion = 'ajustes.modificados'")
    assert fila["datos"] == {"cambios": {"informacion_a_socios": [False, True]}}


def test_dos_personas_a_la_vez(admin):
    assert _cambiar(admin, dias_aviso=[10], version=1).status_code == 200
    r = _cambiar(admin, dias_aviso=[20], horas_alerta=9, version=1)
    assert r.status_code == 409 and "Otra persona" in r.json()["error"]
    a = admin.get(RUTA).json()
    assert (a["dias_aviso"], a["horas_alerta"]) == ([10], 3)


def test_cambiar_los_dias_solo_afecta_a_lo_que_no_se_ha_creado(admin, avisador):
    """US7: tras el de 30, con 15 y 3 no llega nada hasta el de 15."""
    cuenta = crear_cuenta(avisador.base)
    conceder(avisador.base, cuenta, ahora=madrid(2027, 3, 10, 0))  # termina el 10/3/2028
    assert avisador.hora(madrid(2028, 2, 9, 10)) == 1
    _cambiar(admin, dias_aviso=[15, 3])
    salidas = avisador.recorrer(madrid(2028, 2, 9, 11), madrid(2028, 3, 9, 20))
    assert [s.astimezone(avisador_tz()).day for s, _ in salidas] == [24, 7]
    assert [a["dias"] for a in avisador.avisos()] == [30, 15, 3]


def avisador_tz():
    from app.services.fechas import MADRID

    return MADRID


# ── Plantillas (FR-036) ──────────────────────────────────────────────────────────────────────


def test_hay_un_ejemplo_de_cada_correo():
    assert set(ejemplos.EJEMPLOS) == set(plantillas.PLANTILLAS)


@pytest.mark.parametrize("nombre", ejemplos.EJEMPLOS)
def test_cada_plantilla_se_ve_con_datos_inventados(admin, nombre):
    p = admin.get(f"/api/admin/area/plantillas/{nombre}").json()
    assert p["asunto"] and p["titulo"] and p["cuando"] and p["bloques"] and p["pie"]
    # Un párrafo de un envío (feature 024) trae sus partes, cada una texto o enlace.
    bloques, pie = ([q for b in p[c] for q in b.get("partes", [b])] for c in ("bloques", "pie"))
    texto = " ".join(b["texto"] for b in bloques)
    assert "None" not in texto
    for enlace in (b["url"] for b in bloques + pie if "url" in b):
        assert enlace.startswith("https://ejemplo.test/")
    # Ningún importe que parezca una cuota real.
    assert set(re.findall(r"\d+,\d\d €", texto)) <= {"12,34 €", "23,45 €"}


def test_la_lista_y_una_que_no_existe(admin):
    lista = admin.get("/api/admin/area/plantillas").json()["plantillas"]
    assert [p["nombre"] for p in lista] == list(ejemplos.EJEMPLOS)
    assert all(set(p) == {"nombre", "titulo", "cuando", "asunto"} for p in lista)
    assert admin.get("/api/admin/area/plantillas/otra").status_code == 404
    r = escribir(admin, "PATCH", "/api/admin/area/plantillas/vencimiento", json={"asunto": "x"})
    assert r.status_code == 405
