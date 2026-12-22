"""Feature 019 · US4: historial, puesto de categoría, estadísticas y marcas (T025)."""

import time
from itertools import product

import pytest

from app.services import clasificaciones, pasaporte
from tests.conftest import consultar, crear_cliente, crear_cuenta, entrar_cuenta
from tests.corredores import (
    CLASE,
    CORREDORES,
    abrir,
    clasificar,
    en_sesion,
    fila_de,
    prueba,
    vincular,
)

RUTA = "/api/area/yo/pasaporte"


@pytest.fixture
def base(base_importada):
    clasificar(base_importada)
    abrir(base_importada)
    return base_importada


@pytest.fixture
def ana(base) -> int:
    return crear_cuenta(base)


@pytest.fixture
def cliente_ana(base, ana):
    with crear_cliente(base, ip="203.0.113.20") as c:
        assert entrar_cuenta(c).status_code == 200
        yield c


def _edicion(url: str, cuenta: int, anio: int, fila: tuple, km: float = 27, desnivel: int = 1700):
    """Una edición con esta única fila, vinculada a la cuenta."""
    prueba(url, anio, km=km, desnivel=desnivel)
    clase = clasificar(url, [fila], anio=anio)
    return vincular(url, cuenta, fila[0], clase)


def _fila(tiempo: str, puesto: int | None = 1, estado: str = "Finalizado", categoria="Senior"):
    return ("1", "Ana Ficticia Peña", puesto, tiempo, categoria, "F", estado)


# ── Participaciones (FR-024 a FR-027) ────────────────────────────────────────────────────────


@pytest.mark.parametrize("dorsal", [c[0] for c in CORREDORES])
def test_cada_dato_es_el_de_la_clasificacion_publica(base, ana, cliente_ana, dorsal):
    vinculo = vincular(base, ana, dorsal)
    [p] = cliente_ana.get(RUTA).json()["participaciones"]
    publica = cliente_ana.get(f"/api/clasificaciones/{CLASE}/participantes").json()["rows"]
    [oficial] = [r for r in publica if r["bib"] == dorsal]
    assert p["id"] == vinculo
    assert (p["anio"], p["prueba"], p["km"], p["desnivel"]) == (2026, "Trail Peñasagra", 27, 1700)
    assert (p["dorsal"], p["tiempo"], p["puesto"], p["categoria"], p["estado"]) == (
        oficial["bib"],
        oficial["time"],
        oficial["position"],
        oficial["category"],
        oficial["status"],
    )
    # Los datos de otra persona no viajan: ni el nombre oficial, que ya está en la clasificación.
    assert "nombre" not in p


@pytest.mark.parametrize(
    ("dorsal", "puesto_categoria"),
    [("101", 1), ("102", 1), ("A7", 1), ("104", 1), ("105", 3), ("106", None), ("107", None)],
)
def test_puesto_de_categoria(base, ana, cliente_ana, dorsal, puesto_categoria):
    """Con empates, como el podio (P12): dos primeras y la siguiente, tercera."""
    vincular(base, ana, dorsal)
    [p] = cliente_ana.get(RUTA).json()["participaciones"]
    assert p["puesto_categoria"] == puesto_categoria


def _independiente(filas: list) -> dict[int, int | None]:
    """El puesto calculado en Python, sin usar la consulta que se comprueba."""
    con_sexo = any(f.sexo for f in filas)
    puestos: dict[int, int | None] = {}
    for f in filas:
        if f.posicion is None or not f.categoria or (con_sexo and not f.sexo):
            puestos[f.id] = None
            continue
        grupo = [
            o.posicion
            for o in filas
            if o.posicion is not None and (o.categoria, o.sexo) == (f.categoria, f.sexo)
        ]
        puestos[f.id] = 1 + sum(1 for p in grupo if p < f.posicion)
    return puestos


def _comparar_puestos(url: str) -> int:
    """La consulta frente al cálculo independiente y al podio público; devuelve cuántas filas."""
    from sqlalchemy import select

    from app.models import Clasificacion, Resultado

    def comparar(db):
        total = 0
        for c in db.scalars(select(Clasificacion)):
            filas = list(db.scalars(select(Resultado).where(Resultado.clasificacion_id == c.id)))
            suyos = {
                i: p
                for i, p in db.execute(
                    select(Resultado.id, clasificaciones.puesto_categoria_sql()).where(
                        Resultado.clasificacion_id == c.id
                    )
                )
            }
            assert suyos == _independiente(filas), c.identificador
            dorsal_id = {f.dorsal: f.id for f in filas}
            for grupo in {(f.categoria, f.sexo) for f in filas if f.categoria}:
                publica = clasificaciones.consultar(db, c.identificador, "", *grupo, 1)
                for r in publica["rows"]:
                    if r["podium"] is not None:
                        assert suyos[dorsal_id[r["bib"]]] == r["podium"], (c.identificador, r)
            total += len(filas)
        return total

    return en_sesion(url, comparar)


def test_puesto_de_categoria_en_tres_clasificaciones(base):
    """Con sexo, sin sexo y con huecos: igual que un cálculo aparte y que el podio (SC-006)."""
    categorias = ("Senior", "Veterana", "Máster", "")
    muchas = [
        (
            str(i),
            f"Persona ficticia {i}",
            None if i % 11 == 0 else i - (i % 5 == 0),
            f"0{1 + i // 60}:{i % 60:02}:00",
            categorias[i % 4],
            ("F", "M", "")[i % 3] if i % 7 else "",
            "Retirado" if i % 11 == 0 else "",
        )
        for i in range(1, 90)
    ]
    clasificar(base, muchas, slug="speed-14k")
    clasificar(base, [(*f[:5], "", f[6]) for f in muchas], slug="familiar-7k")
    assert _comparar_puestos(base) == 7 + 89 * 2


@pytest.mark.parametrize(
    ("puesto", "estado", "terminada"),
    [
        (1, "", True),
        (1, "Finalizado", True),
        (1, "FINISHER", True),
        (1, "Descalificada", False),
        (1, "DSQ", False),
        (1, " no  clasificado ", False),
        (1, "Descalificado (art. 7)", False),
        (1, "DNF km 20", False),
        (1, "D.N.F.", False),
        (1, "NP", False),
        (1, "No finalizó", False),
        (1, "Fuera de tiempo", False),
        (1, "Finalizado - descalificada", False),
        (1, "Finalizado en categoría popular", True),
        (1, "Retransmisión", True),
        (None, "", False),
        (None, "Finalizado", False),
        (None, "Retirado", False),
        (None, "DNF", False),
    ],
)
def test_terminada_solo_con_puesto_y_sin_estado_en_contra(puesto, estado, terminada):
    assert pasaporte.terminada(puesto, estado) is terminada


@pytest.mark.parametrize(
    ("tiempo", "segundos"),
    [
        ("02:30:00", 9000),
        ("1:02:03", 3723),
        ("10:00:00", 36000),
        ("", None),
        ("58:12", None),
        ("2h30", None),
        ("02:60:00", None),
        ("02:30:00.5", None),
    ],
)
def test_solo_se_interpreta_un_tiempo_claro(tiempo, segundos):
    assert pasaporte.segundos(tiempo) == segundos


@pytest.mark.parametrize(
    ("fila", "km", "ritmo"),
    [
        (_fila("02:15:00"), 27, 300.0),
        (_fila("02:15:00"), 0, None),
        (_fila("2h15"), 27, None),
        (_fila("", None, "Retirado"), 27, None),
        (_fila("02:15:00", 1, "Descalificado"), 27, None),
        (_fila("00:00:00"), 27, None),
    ],
)
def test_ritmo_solo_con_tiempo_y_distancia_fiables(base, ana, cliente_ana, fila, km, ritmo):
    _edicion(base, ana, 2024, fila, km=km)
    [p] = cliente_ana.get(RUTA).json()["participaciones"]
    assert p["ritmo"] == ritmo
    assert p["km"] == (km or None)


# ── Qué cuenta (SC-004) ──────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("en_revision", "publicada", "termina"), list(product([False, True], repeat=3))
)
def test_solo_cuenta_vigente_publicada_y_terminada(
    base, ana, cliente_ana, en_revision, publicada, termina
):
    dorsal = "101" if termina else "106"
    vinculo = vincular(base, ana, dorsal)
    if en_revision:
        clasificar(base)
    consultar(base, "UPDATE clasificaciones SET publicada = :p", p=publicada)
    datos = cliente_ana.get(RUTA).json()
    cuenta = not en_revision and publicada and termina
    assert datos["resumen"]["pruebas"] == datos["resumen"]["ediciones"] == int(cuenta)
    assert datos["resumen"]["km"] == (27 if cuenta else None)
    diploma = cliente_ana.get(f"/api/area/yo/participaciones/{vinculo}/diploma")
    assert diploma.status_code == (200 if cuenta else 409)
    visible = not en_revision and publicada
    assert len(datos["participaciones"]) == int(visible)
    if visible:
        assert datos["participaciones"][0]["diploma"] is termina
        assert datos["en_pausa"] == []
    else:
        # En pausa, solo lo que ya sabía quien la pidió (FR-031).
        causa = "en_revision" if en_revision else "sin_publicar"
        assert datos["en_pausa"] == [
            {
                "id": vinculo,
                "anio": 2026,
                "prueba": "Trail Peñasagra",
                "dorsal": dorsal,
                "causa": causa,
            }
        ]


def test_sin_vinculaciones(cliente_ana):
    datos = cliente_ana.get(RUTA).json()
    assert datos == {
        "acceso": "cuentas",
        "disponible": True,
        "puede_solicitar": True,
        "resumen": {
            "ediciones": 0,
            "pruebas": 0,
            "km": None,
            "sin_km": 0,
            "desnivel": None,
            "sin_desnivel": 0,
        },
        "participaciones": [],
        "en_pausa": [],
        "marcas": [],
    }


# ── Resumen y marcas (FR-028 y FR-029) ───────────────────────────────────────────────────────


def test_las_sumas_dicen_lo_que_falta(base, ana, cliente_ana):
    _edicion(base, ana, 2022, _fila("03:00:00"), km=26.5, desnivel=1650)
    _edicion(base, ana, 2023, _fila("03:00:00"), km=0, desnivel=0)
    _edicion(base, ana, 2024, _fila("", None, "Retirado"))
    vincular(base, ana, "101")
    otra = clasificar(base, slug="speed-14k")
    vincular(base, ana, "102", otra)
    datos = cliente_ana.get(RUTA).json()
    # Dos pruebas de 2026 son una edición; la retirada no suma y la de cero no se inventa.
    assert datos["resumen"] == {
        "ediciones": 3,
        "pruebas": 4,
        "km": 67.5,
        "sin_km": 1,
        "desnivel": 1650 + 1700 + 800,
        "sin_desnivel": 1,
    }
    assert [(p["anio"], p["km"]) for p in datos["participaciones"]] == [
        (2026, 27),
        (2026, 14),
        (2024, 27),
        (2023, None),
        (2022, 26.5),
    ]


def test_marcas_solo_entre_recorridos_equivalentes(base, ana, cliente_ana):
    _edicion(base, ana, 2021, _fila("02:40:00"), km=25)
    _edicion(base, ana, 2022, _fila("03:00:00"))
    _edicion(base, ana, 2023, _fila("02:50:00"))
    _edicion(base, ana, 2024, _fila("2h55"))
    _edicion(base, ana, 2025, _fila("02:55:30"))
    otra = clasificar(base, slug="speed-14k")
    vincular(base, ana, "101", otra)
    assert cliente_ana.get(RUTA).json()["marcas"] == [
        {
            "prueba": "Trail Peñasagra",
            "km": 27,
            "mejor": {"anio": 2023, "tiempo": "02:50:00"},
            "evolucion": [
                {"anio": 2022, "tiempo": "03:00:00", "diferencia": None},
                {"anio": 2023, "tiempo": "02:50:00", "diferencia": -600},
                {"anio": 2025, "tiempo": "02:55:30", "diferencia": 330},
            ],
        }
    ]


def test_un_tiempo_a_cero_es_un_tiempo_que_falta(base, ana, cliente_ana):
    """El chip falló: ni mejor marca, ni diferencia, ni un «00:00:00» (FR-029 y FR-030)."""
    _edicion(base, ana, 2024, _fila("00:00:00"))
    _edicion(base, ana, 2025, _fila("03:00:00"))
    datos = cliente_ana.get(RUTA).json()
    assert datos["marcas"] == []
    assert [(p["anio"], p["tiempo"], p["ritmo"]) for p in datos["participaciones"]] == [
        (2025, "03:00:00", 400.0),
        (2024, "", None),
    ]
    assert datos["resumen"]["pruebas"] == 2


def test_con_un_solo_tiempo_no_hay_marca(base, ana, cliente_ana):
    vincular(base, ana, "101")
    _edicion(base, ana, 2024, _fila("02:40:00"), km=25)
    assert cliente_ana.get(RUTA).json()["marcas"] == []


def test_un_cambio_en_la_ficha_de_la_prueba_se_ve_al_momento(base, ana, cliente_ana):
    vincular(base, ana, "101")
    prueba(base, 2026, km=28.4)
    assert cliente_ana.get(RUTA).json()["resumen"]["km"] == 28.4


# ── Volumen (SC-009) ─────────────────────────────────────────────────────────────────────────


def test_con_mil_solicitudes_responde_en_menos_de_un_segundo(base, ana, cliente_ana):
    from tests.conftest import entrar

    clasificar(
        base,
        [
            (str(i), f"Persona ficticia {i}", i, "03:00:00", "Senior", "FM"[i % 2], "")
            for i in range(1, 501)
        ],
    )
    consultar(
        base,
        "INSERT INTO cuentas (correo, hash_password, nombre, apellidos, estado,"
        " condiciones_version, condiciones_aceptadas_en)"
        " SELECT 'p' || n || '@example.test', 'x', 'Persona', 'ficticia ' || n, 'activa',"
        " 'ficticia', now()"
        " FROM generate_series(1, 1000) n",
    )
    consultar(
        base,
        "INSERT INTO solicitudes_vinculo (cuenta_id, carrera_edicion_id, edicion_anio, prueba,"
        " dorsal, estado, resuelta_en, creado_en)"
        " SELECT c.id, k.carrera_edicion_id, 2026, 'Trail Peñasagra', n::text,"
        " CASE WHEN n <= 500 THEN 'aprobada' ELSE 'pendiente' END,"
        " CASE WHEN n <= 500 THEN now() END, now() - n * interval '1 minute'"
        " FROM generate_series(1, 1000) n JOIN cuentas c ON c.correo = 'p' || n || '@example.test'"
        " CROSS JOIN clasificaciones k",
    )
    # La primera es de Ana: su Pasaporte se mide con las 500 vinculaciones en la tabla.
    consultar(
        base,
        "INSERT INTO vinculos_resultado (cuenta_id, carrera_edicion_id, resultado_id, solicitud_id,"
        " dorsal, nombre_oficial, importada_en_origen, aprobado_en)"
        " SELECT CASE WHEN r.dorsal = '1' THEN :ana ELSE s.cuenta_id END, s.carrera_edicion_id,"
        " r.id, s.id, r.dorsal, r.nombre, now(), now()"
        " FROM solicitudes_vinculo s JOIN resultados r ON r.dorsal = s.dorsal"
        " WHERE s.estado = 'aprobada'",
        ana=ana,
    )
    assert consultar(base, "SELECT count(*) FROM vinculos_resultado") == [(500,)]
    with crear_cliente(base) as panel:
        assert entrar(panel).status_code == 200
        medidas = {}
        for nombre, cliente, ruta in (
            ("pasaporte", cliente_ana, RUTA),
            ("listado", panel, "/api/admin/area/vinculos?limite=100"),
            ("búsqueda", panel, "/api/admin/area/vinculos?situacion=todas&q=ficticia"),
            ("resumen", panel, "/api/admin/area/resumen"),
            ("aviso", panel, "/api/admin/area/vinculos-resultado"),
        ):
            cliente.get(ruta)
            inicio = time.perf_counter()
            r = cliente.get(ruta)
            medidas[nombre] = time.perf_counter() - inicio
            assert r.status_code == 200, r.text
        assert panel.get("/api/admin/area/vinculos").json()["total"] == 500
        aviso = panel.get("/api/admin/area/vinculos-resultado").json()
        assert aviso == {"en_revision": 0, "vigentes": {CLASE: 500}}
    assert cliente_ana.get(RUTA).json()["participaciones"][0]["dorsal"] == "1"
    assert max(medidas.values()) < 1, medidas
    assert fila_de(base, "500")
