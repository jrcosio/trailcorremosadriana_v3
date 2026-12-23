"""Feature 021 · US6: distancia, desnivel y perfil de un track (T007, research R3)."""

import time

import pytest

from app.services.analisis_gpx import PUNTOS_PERFIL, analizar
from app.services.archivos import es_gpx
from tests.caminos import GPX_10, GPX_11, camino, gpx, llano, montes, puntos


@pytest.mark.parametrize("ruido", [0, 3])
@pytest.mark.parametrize("cada_m", [2, 10, 50, 100])
@pytest.mark.parametrize(
    ("km", "cuantos", "altura"), [(12.4, 3, 210), (5, 1, 300), (27, 8, 215), (80, 12, 400)]
)
def test_acierta_la_distancia_y_el_desnivel(km, cuantos, altura, cada_m, ruido):
    """SC-005: un 2 % en la distancia y un 10 % en el desnivel, también con ±3 m de ruido."""
    r = analizar(camino(km, montes(cuantos, altura, km), cada_m=cada_m, ruido=ruido))
    assert r["distancia_km"] == pytest.approx(km, rel=0.02)
    assert r["desnivel_m"] == pytest.approx(cuantos * altura, rel=0.10)
    assert r["distancia_km"] == round(r["distancia_km"], 1) and r["desnivel_m"] % 10 == 0


@pytest.mark.parametrize("cada_m", [1, 10, 100])
def test_el_ruido_de_un_llano_no_es_desnivel(cada_m):
    r = analizar(camino(10, llano, cada_m=cada_m, ruido=3))
    assert (r["distancia_km"], r["desnivel_m"]) == (10.0, 0)


def test_una_subida_sin_bajada_y_una_bajada_sin_subida():
    assert analizar(camino(5, lambda x: 100 + 100 * x))["desnivel_m"] == 500
    assert analizar(camino(5, lambda x: 900 - 100 * x))["desnivel_m"] == 0


@pytest.mark.parametrize("espacio", [GPX_11, GPX_10, ""])
def test_vale_cualquier_version_del_formato(espacio):
    r = analizar(gpx(puntos(4, montes(1, 200, 4)), espacio=espacio))
    assert (r["distancia_km"], r["desnivel_m"]) == (4.0, 200)


def test_una_ruta_planificada_tambien():
    r = analizar(gpx(puntos(4, montes(1, 200, 4), nombre="rtept"), ruta=True))
    assert (r["distancia_km"], r["desnivel_m"]) == (4.0, 200)


def test_si_hay_track_la_ruta_planificada_no_se_suma():
    grabado = f"<trk><trkseg>{puntos(3)}</trkseg></trk>"
    planificada = f"<rte>{puntos(9, nombre='rtept')}</rte>"
    datos = f"<gpx{GPX_11}>{planificada}{grabado}</gpx>".encode()
    assert analizar(datos)["distancia_km"] == 3.0


def test_el_salto_entre_dos_tramos_no_cuenta():
    """Ni la distancia que hay en medio ni lo que se subió para llegar."""
    tramos = [puntos(3, lambda _: 200), puntos(2, lambda _: 900, desde_km=20)]
    r = analizar(gpx(tramos))
    assert (r["distancia_km"], r["desnivel_m"]) == (5.0, 0)
    assert r["perfil"]["puntos"][-1][0] == 5.0


def test_una_pausa_del_reloj_no_parte_la_subida():
    """Un tramo nuevo cada 50 m, como con la pausa automática: sigue siendo la misma cuesta."""
    tramos = [
        puntos(0.05, lambda x, n=n: 100 + 100 * (n * 0.05 + x), desde_km=n * 0.05)
        for n in range(80)
    ]
    r = analizar(gpx(tramos))
    assert (r["distancia_km"], r["desnivel_m"]) == (4.0, 400)


@pytest.mark.parametrize(
    "altitud",
    [
        None,
        lambda _: 0,
        lambda x: 300 + 100 * x if x < 2.5 else None,
        lambda _: 12_000,
        lambda _: float("nan"),
    ],
    ids=["sin altitud", "toda a cero", "la mitad", "imposible", "no es un número"],
)
def test_sin_altitud_suficiente_solo_la_distancia(altitud):
    assert analizar(camino(5, altitud)) == {
        "distancia_km": 5.0,
        "desnivel_m": None,
        "perfil": None,
    }


def test_si_faltan_unas_pocas_altitudes_se_calcula_con_las_demas():
    monte = montes(1, 300, 5)
    r = analizar(camino(5, lambda x: None if 1 < x < 1.3 else monte(x)))
    assert r["desnivel_m"] == 300


def test_el_nivel_del_mar_vale():
    """Cero es una altitud como otra si las demás no lo son."""
    assert analizar(camino(5, lambda x: 20 * x))["desnivel_m"] == 100


def test_los_puntos_imposibles_se_saltan():
    malos = "".join(
        f"<trkpt{atributos}><ele>9999999</ele></trkpt>"
        for atributos in (
            ' lat="91" lon="0"',
            ' lat="43" lon="-181"',
            ' lat="nan" lon="-4.4"',
            ' lat="inf" lon="-4.4"',
            ' lat="" lon=""',
            ' lon="-4.4"',
            "",
        )
    )
    primera, segunda = puntos(2), puntos(2, desde_km=2)
    assert analizar(gpx(primera + malos + segunda))["distancia_km"] == 4.0


@pytest.mark.parametrize(
    "datos",
    [
        gpx(""),
        gpx([]),
        b"<gpx/>",
        gpx('<trkpt lat="43.2" lon="-4.5"/>'),
        gpx('<trkpt lat="43.2" lon="-4.5"><ele>3</ele></trkpt>' * 50),
        gpx('<trkpt lat="999" lon="-4.5"/>' * 3),
    ],
)
def test_sin_recorrido_no_se_propone_nada(datos):
    assert es_gpx(datos) and analizar(datos) is None


def test_lo_que_no_cabe_en_el_formulario_no_se_propone():
    assert analizar(camino(300, cada_m=500))["distancia_km"] == 300.0
    assert analizar(camino(301, cada_m=500)) is None
    alto = analizar(camino(200, montes(30, 700, 200), cada_m=50))
    assert alto["desnivel_m"] is None and alto["perfil"] is not None


@pytest.mark.parametrize("km", [0.2, 1.99, 2, 40])
def test_el_perfil_empieza_y_acaba_con_el_recorrido(km):
    altura = min(150, 75 * km)  # cuestas que existan: un 15 % como mucho
    perfil = analizar(camino(km, montes(2, altura, km)))["perfil"]
    lista = perfil["puntos"]
    assert 2 <= len(lista) <= PUNTOS_PERFIL
    assert lista[0][0] == 0 and lista[-1][0] == pytest.approx(km, abs=0.01)
    assert [x for x, _ in lista] == sorted(x for x, _ in lista)
    altitudes = [m for _, m in lista]
    assert (perfil["minima"], perfil["maxima"]) == (min(altitudes), max(altitudes))
    assert perfil["minima"] == pytest.approx(200, abs=8)
    assert perfil["maxima"] == pytest.approx(200 + altura, abs=8)


def test_el_resultado_no_lleva_coordenadas():
    """FR-027: kilómetros desde el principio y metros, nada que diga dónde es."""
    r = analizar(camino(3, montes(1, 100, 3)))
    assert set(r) == {"distancia_km", "desnivel_m", "perfil"}
    assert set(r["perfil"]) == {"minima", "maxima", "puntos"}
    assert all(0 <= km <= 3 and 190 <= m <= 310 for km, m in r["perfil"]["puntos"])


def test_un_track_de_casi_diez_megas_se_calcula_a_tiempo():
    """SC-006: queda margen de sobra para subirlo y guardarlo."""
    datos = camino(280, montes(20, 500, 280), cada_m=1.7, ruido=3)
    assert 9_500_000 < len(datos) < 10 * 1024 * 1024
    inicio = time.monotonic()
    r = analizar(datos)
    assert time.monotonic() - inicio < 5
    assert r["distancia_km"] == 280.0 and r["desnivel_m"] == pytest.approx(10_000, rel=0.1)
