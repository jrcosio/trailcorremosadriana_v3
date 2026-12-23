"""Feature 023 · US3, US4, US5 y US7: la sección de un ejercicio (T015; SC-005 y SC-007)."""

import time
from datetime import UTC, datetime

import pytest

from app.services import publicaciones
from tests.conftest import consultar, crear_cuenta
from tests.corredores import en_sesion
from tests.publicado import PANEL, SECCION, panel, publicacion
from tests.salidas import sesion, socio

ANA = "ana@example.test"
CUENTA = "cuenta@example.test"
ESTE = datetime.now(UTC).astimezone(publicaciones.MADRID).year


@pytest.fixture
def url(base_con_admin):
    socio(base_con_admin, ANA)
    crear_cuenta(base_con_admin, CUENTA)
    return base_con_admin


@pytest.fixture
def ana(url):
    with sesion(url, ANA) as c:
        yield c


def _ver(c, **q) -> dict:
    r = c.get(SECCION, params=q)
    assert r.status_code == 200, r.text
    return r.json()


def _ids(pagina: dict) -> list[int]:
    return [p["id"] for p in pagina["elementos"]]


# ── Ejercicios (FR-022) ──────────────────────────────────────────────────────────────────────


def test_vacia(ana):
    vacia = {"elementos": [], "total": 0}
    assert _ver(ana) == {
        "es_socio": True,
        "ejercicios": [ESTE],
        "ejercicio": ESTE,
        "resumen": None,
        "boletin": vacia,
        "documentos": vacia,
    }


def test_se_ofrecen_el_año_en_curso_y_los_que_tienen_algo(url, ana):
    publicacion(url, ejercicio=2021)
    publicacion(url, "documento", ejercicio=2023)
    publicacion(url, "documento", ejercicio=None)
    publicacion(url, "boletin", "borrador", ejercicio=2022)
    publicacion(url, "resumen_economico", "retirada", ejercicio=2020)
    s = _ver(ana)
    # Por defecto, el más reciente con contenido, aunque no sea el año en curso.
    assert (s["ejercicios"], s["ejercicio"]) == ([ESTE, 2023, 2021], 2023)
    assert _ver(ana, ejercicio=2021)["ejercicio"] == 2021
    assert _ver(ana, ejercicio=ESTE)["ejercicio"] == ESTE
    # Uno que no se ofrece es como no pedirlo, y no dice por qué.
    for otro in (2022, 2020, 2050):
        assert _ver(ana, ejercicio=otro) == s


def test_un_ejercicio_que_no_puede_ser(ana):
    for malo in ("1999", "2101", "abc", "2026.5"):
        r = ana.get(SECCION, params={"ejercicio": malo})
        assert (r.status_code, r.json()) == (400, {"error": "Revisa el campo «ejercicio»."})


@pytest.mark.parametrize(
    "instante, anio",
    [
        (datetime(2027, 12, 31, 22, 59, tzinfo=UTC), 2027),
        (datetime(2027, 12, 31, 23, 0, tzinfo=UTC), 2028),
    ],
)
def test_el_año_cambia_a_medianoche_en_madrid(url, instante, anio):
    ana = consultar(url, "SELECT id FROM cuentas WHERE correo = :c", c=ANA)[0][0]
    s = en_sesion(url, lambda db: publicaciones.seccion(db, ana, None, instante))
    assert (list(s.ejercicios), s.ejercicio) == ([anio], anio)


# ── Boletín y documentos (FR-023) ────────────────────────────────────────────────────────────


def test_por_fecha_y_por_partes(url, ana):
    entradas = [
        publicacion(url, ejercicio=2026, fecha=f"2026-01-{10 + n // 2:02}") for n in range(23)
    ]
    publicacion(url, ejercicio=2025)
    al_reves = entradas[::-1]
    s = _ver(ana)["boletin"]
    assert (_ids(s), s["total"]) == (al_reves[:10], 23)
    q = {"tipo": "boletin", "ejercicio": 2026}
    vistas = _ids(s)
    while len(vistas) < s["total"]:
        r = ana.get(f"{SECCION}/publicaciones", params={**q, "desplazamiento": len(vistas)})
        assert r.json()["total"] == 23
        vistas += _ids(r.json())
    assert vistas == al_reves
    r = ana.get(f"{SECCION}/publicaciones", params={**q, "desplazamiento": 23}).json()
    assert r == {"elementos": [], "total": 23}


def test_un_documento_sin_ejercicio_sale_con_todos(url, ana):
    estatutos = publicacion(url, "documento", categoria="estatutos", fecha="2010-05-01")
    acta = publicacion(url, "documento", ejercicio=2025, fecha="2025-05-01")
    otra = publicacion(url, "documento", ejercicio=2026)
    assert _ids(_ver(ana, ejercicio=2025)["documentos"]) == [acta, estatutos]
    assert _ids(_ver(ana, ejercicio=2026)["documentos"]) == [otra, estatutos]
    q = {"tipo": "documento", "ejercicio": 2025}
    assert ana.get(f"{SECCION}/publicaciones", params=q).json()["total"] == 2


def test_una_fila_no_lleva_el_texto(url, ana):
    publicacion(url, extracto="Un resumen.", cuerpo="TEXTO LARGO")
    publicacion(url, "documento", categoria="memoria", ejercicio=2026)
    r = ana.get(SECCION)
    assert "TEXTO LARGO" not in r.text
    [entrada] = r.json()["boletin"]["elementos"]
    assert entrada == {
        "id": entrada["id"],
        "tipo": "boletin",
        "categoria": None,
        "titulo": "Entrada inventada",
        "fecha": "2026-03-01",
        "ejercicio": 2026,
        "extracto": "Un resumen.",
        "tiene_texto": True,
        "archivo": None,
    }


@pytest.mark.parametrize(
    "malo, campo",
    [
        ({"tipo": "resumen_economico", "ejercicio": 2026}, "tipo de publicación"),
        ({"ejercicio": 2026}, "tipo de publicación"),
        ({"tipo": "boletin"}, "ejercicio"),
        ({"tipo": "boletin", "ejercicio": 2026, "limite": 101}, "resultados por página"),
    ],
)
def test_pedir_mas_con_un_dato_no_valido(ana, malo, campo):
    r = ana.get(f"{SECCION}/publicaciones", params=malo)
    assert (r.status_code, r.json()) == (400, {"error": f"Revisa el campo «{campo}»."})


# ── Resumen (US5 y SC-005) ───────────────────────────────────────────────────────────────────


def test_el_resumen_al_centimo_y_en_su_orden(url, ana):
    partidas = [("Uno", 1), ("Dos", 999_999_999), ("Tres", 0), ("Cuatro", 33_333)]
    publicacion(
        url,
        "resumen_economico",
        partidas=[{"concepto": c, "importe_centimos": i} for c, i in partidas],
    )
    resumen = _ver(ana)["resumen"]
    assert [(p["concepto"], p["importe_centimos"]) for p in resumen["partidas"]] == partidas
    assert resumen["total_centimos"] == 1_000_033_333
    assert ana.get(f"{SECCION}/{resumen['id']}").json() == resumen


def test_el_resumen_es_el_de_ese_ejercicio_y_el_publicado(url, ana):
    publicacion(url, "resumen_economico", "borrador", ejercicio=2026)
    publicacion(url, "resumen_economico", "retirada", ejercicio=2026)
    viejo = publicacion(url, "resumen_economico", ejercicio=2025)
    publicacion(url, ejercicio=2026)
    assert _ver(ana)["resumen"] is None
    assert _ver(ana, ejercicio=2025)["resumen"]["id"] == viejo


def test_el_resumen_de_socios_no_lo_recibe_una_cuenta(url, ana):
    publicacion(url, "resumen_economico")
    publicacion(url, "resumen_economico", ejercicio=2025, audiencia="cuentas")
    with sesion(url, CUENTA) as c:
        s = _ver(c)
        assert (s["ejercicio"], s["resumen"]["ejercicio"]) == (2025, 2025)
        assert 2026 not in s["ejercicios"] or ESTE == 2026
        assert _ver(c, ejercicio=ESTE)["resumen"] is None
    assert _ver(ana, ejercicio=2026)["resumen"]


# ── Medida (SC-007) ──────────────────────────────────────────────────────────────────────────


def test_con_quinientas_publicaciones(url, ana):
    consultar(
        url,
        "INSERT INTO publicaciones (tipo, categoria, ejercicio, titulo, fecha, cuerpo, estado, "
        "publicada_en) SELECT CASE WHEN n % 2 = 0 THEN 'boletin' ELSE 'documento' END, "
        "CASE WHEN n % 2 = 1 THEN 'acta' END, 2026 - n % 5, 'Inventada ' || n, "
        "DATE '2026-01-01' - n, repeat('Un texto largo. ', 3000), 'publicada', now() "
        "FROM generate_series(1, 500) n",
    )
    with panel(url) as c:
        ultima = _ver(ana)["boletin"]["elementos"][0]["id"]
        for cliente, direccion in (
            (ana, SECCION),
            (ana, f"{SECCION}/{ultima}"),
            (c, f"{PANEL}?limite=100"),
        ):
            inicio = time.perf_counter()
            assert cliente.get(direccion).status_code == 200
            assert time.perf_counter() - inicio < 1, direccion
