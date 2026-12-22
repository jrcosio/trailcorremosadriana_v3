"""Feature 019 · US5: el diploma en PDF y quién puede descargarlo (T030)."""

import io
import time

import pytest
from pypdf import PdfReader

from tests.conftest import consultar, crear_cliente, crear_cuenta, entrar, entrar_cuenta
from tests.corredores import CLASE, abrir, clasificar, prueba, vincular


def _ruta(vinculo: int) -> str:
    return f"/api/area/yo/participaciones/{vinculo}/diploma"


@pytest.fixture
def base(base_importada):
    clasificar(base_importada)
    abrir(base_importada)
    return base_importada


@pytest.fixture
def ana(base) -> int:
    return crear_cuenta(base, nombre="Nombredecuenta", apellidos="Quenosale")


@pytest.fixture
def cliente_ana(base, ana):
    with crear_cliente(base, ip="203.0.113.20") as c:
        assert entrar_cuenta(c).status_code == 200
        yield c


def _texto(pdf: bytes) -> str:
    lector = PdfReader(io.BytesIO(pdf))
    assert len(lector.pages) == 1
    return " ".join(lector.pages[0].extract_text().split())


def _junto(pdf: bytes) -> str:
    """Sin espacios: los rótulos llevan las letras separadas."""
    return _texto(pdf).replace(" ", "")


def test_el_diploma_lleva_los_datos_oficiales(base, ana, cliente_ana):
    r = cliente_ana.get(_ruta(vincular(base, ana, "A7")))
    assert r.status_code == 200 and r.content.startswith(b"%PDF-")
    texto = _texto(r.content)
    for dato in ("Eva Supuesta", "Trail Peñasagra", "27 km", "02:41:33", "3.º"):
        assert dato in texto, texto
    assert "EDICIÓN2026" in _junto(r.content)
    # Ni la cuenta, ni el dorsal, ni firmas o cargos inventados (FR-033).
    for ausente in ("Nombredecuenta", "Quenosale", "ana@example", "A7", "Presidente", "Firma"):
        assert ausente.lower() not in texto.lower()


def test_cabeceras_y_propiedades(base, ana, cliente_ana):
    r = cliente_ana.get(_ruta(vincular(base, ana, "A7")))
    assert r.headers["content-type"] == "application/pdf"
    assert r.headers["cache-control"] == "private, no-store"
    assert r.headers["content-disposition"] == ('attachment; filename="diploma-2026-trail-27k.pdf"')
    assert r.headers["x-content-type-options"] == "nosniff"
    propiedades = PdfReader(io.BytesIO(r.content)).metadata
    assert propiedades.title == "Diploma · Edición 2026"
    assert propiedades.author == "Trail Peñasagra"
    for valor in propiedades.values():
        assert "Eva" not in str(valor) and "ana@" not in str(valor)
    assert b"ana@example.test" not in r.content


def test_se_genera_cada_vez_y_no_se_guarda(base, ana, cliente_ana):
    vinculo = vincular(base, ana, "101")
    archivos = consultar(base, "SELECT count(*) FROM archivos")
    assert "02:30:00" in _texto(cliente_ana.get(_ruta(vinculo)).content)
    assert consultar(base, "SELECT count(*) FROM archivos") == archivos
    # Un cambio en la ficha de la prueba ya sale en la descarga siguiente (FR-035).
    prueba(base, 2026, km=28.45)
    assert "28,45 km" in _texto(cliente_ana.get(_ruta(vinculo)).content)


@pytest.mark.parametrize(
    ("nombre", "sale"),
    [
        ("Íñigo Núñez Güemes", "Íñigo Núñez Güemes"),
        ("Łukasz Żółć Ångström", "Łukasz Żółć Ångström"),
        ("Ελένη Παπαδοπούλου", "Ελένη Παπαδοπούλου"),
        ("Анна Каренина", "Анна Каренина"),
        ("<b>Ana</b> & <i>Peña</i>", "<b>Ana</b> & <i>Peña</i>"),
        ("Ana (la) \\ Peña %PDF", "Ana (la) \\ Peña %PDF"),
        ("山田 Ana", "?? Ana"),
        ("  Ana\t  Peña  ", "Ana Peña"),
    ],
)
def test_cualquier_nombre_sale_entero(base, ana, cliente_ana, nombre, sale):
    clasificar(base, [("1", nombre, 1, "03:00:00", "Senior", "F", "")])
    r = cliente_ana.get(_ruta(vincular(base, ana, "1")))
    assert r.status_code == 200
    assert sale in _texto(r.content)


@pytest.mark.parametrize("nombre", ["A" * 200, " ".join(["Nombrelargo"] * 16)])
def test_un_nombre_de_doscientos_caracteres_no_se_corta(base, ana, cliente_ana, nombre):
    clasificar(base, [("1", nombre, 1, "03:00:00", "Senior", "F", "")])
    r = cliente_ana.get(_ruta(vincular(base, ana, "1")))
    assert nombre.replace(" ", "") in _junto(r.content)


def test_lo_desconocido_se_omite(base, ana, cliente_ana):
    prueba(base, 2026, km=0)
    junto = _junto(cliente_ana.get(_ruta(vincular(base, ana, "101"))).content)
    assert "DISTANCIA" not in junto and "0km" not in junto and "—" not in junto
    assert "TIEMPOOFICIAL" in junto and "PUESTO" in junto


def test_un_tiempo_a_cero_se_omite(base, ana, cliente_ana):
    clasificar(base, [("1", "Ana Ficticia Peña", 1, "00:00:00", "Senior", "F", "")])
    junto = _junto(cliente_ana.get(_ruta(vincular(base, ana, "1"))).content)
    assert "TIEMPO" not in junto and "00:00" not in junto and "PUESTO" in junto


@pytest.mark.parametrize(
    ("caso", "mensaje"),
    [
        ("en_revision", "La organización está revisando esta participación"),
        ("sin_publicar", "no está publicada en este momento"),
        ("sin_terminar", "Solo hay diploma de las pruebas terminadas"),
    ],
)
def test_no_hay_diploma_y_dice_por_que(base, ana, cliente_ana, caso, mensaje):
    vinculo = vincular(base, ana, "106" if caso == "sin_terminar" else "101")
    if caso == "en_revision":
        clasificar(base)
    elif caso == "sin_publicar":
        consultar(base, "UPDATE clasificaciones SET publicada = false")
    r = cliente_ana.get(_ruta(vinculo))
    assert r.status_code == 409 and mensaje in r.json()["error"]
    assert r.headers["content-type"] == "application/json"


def test_el_de_otra_cuenta_no_existe(base, cliente_ana):
    ajeno = vincular(base, crear_cuenta(base, "eva@example.test"), "101")
    de_otra, inventado = cliente_ana.get(_ruta(ajeno)), cliente_ana.get(_ruta(9999))
    assert de_otra.status_code == inventado.status_code == 404
    assert de_otra.json() == inventado.json() == {"error": "La participación no existe."}


def test_permisos(base, ana):
    ruta = _ruta(vincular(base, ana, "101"))
    crear_cuenta(base, "sin@example.test", verificada=False)
    with crear_cliente(base) as c:
        assert c.get(ruta).status_code == 401
        assert entrar(c).status_code == 200
        assert c.get(ruta).status_code == 401
        entrar_cuenta(c, "sin@example.test")
        assert c.get(ruta).status_code == 403
    with crear_cliente(base, ip="203.0.113.22", area_activa="no") as c:
        assert c.get(ruta).status_code == 404


def test_como_mucho_treinta_descargas_por_hora(base, ana, cliente_ana):
    ruta = _ruta(vincular(base, ana, "101"))
    tiempos = []
    for _ in range(30):
        inicio = time.perf_counter()
        assert cliente_ana.get(ruta).status_code == 200
        tiempos.append(time.perf_counter() - inicio)
    r = cliente_ana.get(ruta)
    assert r.status_code == 429 and "Retry-After" in r.headers
    # SC-009: menos de dos segundos, también la primera, que carga las tipografías.
    assert max(tiempos) < 2, tiempos


def test_el_nombre_del_archivo_es_el_de_la_prueba(base, ana, cliente_ana):
    clase = clasificar(base, slug="familiar-7k")
    r = cliente_ana.get(_ruta(vincular(base, ana, "101", clase)))
    assert 'filename="diploma-2026-familiar-7k.pdf"' in r.headers["content-disposition"]
    assert clase != CLASE
