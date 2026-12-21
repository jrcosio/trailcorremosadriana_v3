"""Feature 014 · Estado de la membresía en Python y en SQL (T013, research R1, SC-006).

Las filas se insertan por SQL: el ayudante `conceder` usa `conceder_anualidad` (T031).
"""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.services import membresia
from app.services.membresia import sumar_meses
from tests.conftest import consultar, crear_cuenta

AHORA = datetime(2027, 6, 15, 12, 0, tzinfo=UTC)


def _plan(url: str, codigo: str) -> int:
    return consultar(url, "SELECT id FROM planes_socio WHERE codigo = :c", c=codigo)[0][0]


def _socio(url: str, cuenta: int, numero: int, plan: str = "base", suspendido=False) -> int:
    return consultar(
        url,
        "INSERT INTO socios (cuenta_id, numero, plan_id, suspendido_en, motivo_suspension) "
        "VALUES (:c, :n, :p, :s, :m) RETURNING id",
        c=cuenta,
        n=numero,
        p=_plan(url, plan),
        s=AHORA - timedelta(days=1) if suspendido else None,
        m="Uso indebido" if suspendido else None,
    )[0][0]


def _anualidad(
    url: str, socio: int, inicio: datetime, plan="base", origen="cortesia", revocada=False
) -> None:
    consultar(
        url,
        "INSERT INTO anualidades (socio_id, plan_id, inicio, fin, origen, medio, "
        "importe_centimos, motivo, revocada_en, motivo_revocacion) "
        "VALUES (:s, :p, :i, :f, :o, :m, :imp, 'Alta de prueba', :r, :mr)",
        s=socio,
        p=_plan(url, plan),
        i=inicio,
        f=sumar_meses(inicio, 12),
        o=origen,
        m="efectivo" if origen == "manual" else None,
        imp=2000 if origen == "manual" else 0,
        r=inicio if revocada else None,
        mr="Error" if revocada else None,
    )


@pytest.fixture
def casos(base_migrada):
    """Un socio por cada caso de R1; devuelve {nombre: cuenta_id}."""
    url = base_migrada
    hace_6m = AHORA - timedelta(days=180)
    hace_2a = AHORA - timedelta(days=800)
    c = {}
    c["sin_socio"] = crear_cuenta(url, correo="sin@example.test")

    c["activa"] = crear_cuenta(url, correo="activa@example.test")
    s = _socio(url, c["activa"], 1, plan="colaborador")
    _anualidad(url, s, hace_6m, plan="colaborador", origen="manual")

    c["encadenada"] = crear_cuenta(url, correo="cadena@example.test")
    s = _socio(url, c["encadenada"], 2)
    _anualidad(url, s, hace_6m, origen="manual")
    _anualidad(url, s, sumar_meses(hace_6m, 12), plan="colaborador")

    c["caducada"] = crear_cuenta(url, correo="caducada@example.test")
    s = _socio(url, c["caducada"], 3)
    _anualidad(url, s, hace_2a)

    c["suspendida"] = crear_cuenta(url, correo="suspendida@example.test")
    s = _socio(url, c["suspendida"], 4, suspendido=True)
    _anualidad(url, s, hace_6m)

    c["revocadas"] = crear_cuenta(url, correo="revocadas@example.test")
    s = _socio(url, c["revocadas"], 5, plan="colaborador")
    _anualidad(url, s, hace_6m, revocada=True)

    c["hueco"] = crear_cuenta(url, correo="hueco@example.test")
    s = _socio(url, c["hueco"], 6)
    _anualidad(url, s, hace_6m)
    _anualidad(url, s, sumar_meses(hace_6m, 12), revocada=True)
    _anualidad(url, s, sumar_meses(hace_6m, 24), plan="colaborador")

    c["solo_futura"] = crear_cuenta(url, correo="futura@example.test")
    s = _socio(url, c["solo_futura"], 7)
    _anualidad(url, s, hace_6m, revocada=True)
    _anualidad(url, s, sumar_meses(hace_6m, 12))

    c["cuenta_suspendida"] = crear_cuenta(url, correo="csusp@example.test", estado="suspendida")
    s = _socio(url, c["cuenta_suspendida"], 8)
    _anualidad(url, s, hace_6m)
    return url, c


def _estado(url: str, cuenta: int, ahora: datetime = AHORA):
    engine = create_engine(url)
    with Session(engine) as db:
        resultado = membresia.estado(db, cuenta, ahora), membresia.socio_vigente(db, cuenta, ahora)
    engine.dispose()
    return resultado


def test_estados_de_cada_caso(casos):
    url, c = casos
    esperado = {
        "sin_socio": ("sin_membresia", False),
        "activa": ("activa", True),
        "encadenada": ("activa", True),
        "caducada": ("caducada", False),
        "suspendida": ("suspendida", False),
        "revocadas": ("sin_membresia", False),
        "hueco": ("activa", True),
        "solo_futura": ("caducada", False),
        # Conceptos separados (FR-004): la membresía sigue «activa», pero no es socio vigente.
        "cuenta_suspendida": ("activa", False),
    }
    for nombre, (estado, vigente) in esperado.items():
        e, es_vigente = _estado(url, c[nombre])
        assert (e.estado, es_vigente) == (estado, vigente), nombre
    revocadas, _ = _estado(url, c["revocadas"])
    assert revocadas.numero == 5  # conserva su número (US9-AC3)


def test_activa_desde_el_inicio_y_caducada_en_el_fin_exacto(base_migrada):
    url = base_migrada
    cuenta = crear_cuenta(url)
    s = _socio(url, cuenta, 1)
    _anualidad(url, s, AHORA)
    fin = sumar_meses(AHORA, 12)
    assert _estado(url, cuenta, AHORA)[0].estado == "activa"
    assert _estado(url, cuenta, fin - timedelta(microseconds=1))[0].estado == "activa"
    en_fin, vigente = _estado(url, cuenta, fin)
    assert (en_fin.estado, vigente, en_fin.caducada_en) == ("caducada", False, fin)
    assert _estado(url, cuenta, AHORA - timedelta(microseconds=1))[0].estado == "caducada"


def test_cuenta_dada_de_baja_no_es_socio_vigente(base_migrada):
    url = base_migrada
    cuenta = crear_cuenta(url)
    s = _socio(url, cuenta, 1)
    _anualidad(url, s, AHORA - timedelta(days=1))
    assert _estado(url, cuenta)[1] is True
    consultar(url, "UPDATE cuentas SET estado = 'baja' WHERE id = :c", c=cuenta)
    e, vigente = _estado(url, cuenta)
    assert (e.estado, vigente) == ("activa", False)


@pytest.mark.parametrize(
    "instante",
    [
        AHORA,
        AHORA + timedelta(days=200),  # tras el fin de las de hace seis meses
        AHORA - timedelta(days=400),
        AHORA + timedelta(days=800),
    ],
)
def test_el_calculo_en_sql_coincide_con_el_de_python(casos, instante):
    url, c = casos
    engine = create_engine(url)
    with Session(engine) as db:
        sql = membresia.estados_sql(db, instante)
        planes = membresia.planes_por_id(db)
        for nombre, cuenta in c.items():
            socio = membresia.socio_de_cuenta(db, cuenta)
            if socio is None:
                continue
            py = membresia.calcular(socio, membresia.anualidades_de(db, socio.id), planes, instante)
            fila = sql[socio.id]
            assert fila["estado"] == py.estado, nombre
            assert fila["vigente_hasta"] == py.vigente_hasta, nombre
            assert fila["vencimiento"] == py.vencimiento, nombre
            assert fila["caducada_en"] == py.caducada_en, nombre
            assert planes[fila["plan_id"]].codigo == py.plan.codigo, nombre
            primera = min(membresia.anualidades_de(db, socio.id), key=lambda a: a.id)
            assert fila["origen_alta"] == primera.origen, nombre
    engine.dispose()


# ── Feature 015 · Estado «pendiente» (T029, research R9, FR-060) ───────────────────────────


def test_pendiente_solo_sin_socio_y_con_un_pago_de_cuota_abierto(base_migrada):
    from tests.conftest import pago_pendiente

    url = base_migrada
    casos = {
        "con_sesion": ({}, "pendiente"),
        "procesando": ({"estado": "procesando"}, "pendiente"),
        "sin_sesion": ({"con_sesion": False}, "sin_membresia"),
        "cancelado": ({"estado": "cancelado"}, "sin_membresia"),
        "expirado": ({"estado": "expirado"}, "sin_membresia"),
        "fallido": ({"estado": "fallido", "con_sesion": False}, "sin_membresia"),
    }
    for nombre, (kw, esperado) in casos.items():
        cuenta = crear_cuenta(url, correo=f"{nombre.replace('_', '')}@example.test")
        pago_pendiente(url, cuenta, **kw)
        e, vigente = _estado(url, cuenta, datetime.now(UTC))
        assert (e.estado, vigente, e.numero) == (esperado, False, None), nombre


def test_quien_ya_fue_socio_conserva_su_estado_mientras_paga_la_renovacion(base_migrada):
    from tests.conftest import conceder, pago_pendiente

    url = base_migrada
    ahora = datetime.now(UTC)
    activa = crear_cuenta(url, correo="renueva@example.test")
    conceder(url, activa)
    pago_pendiente(url, activa, finalidad="cuota_renovacion")
    caducada = crear_cuenta(url, correo="vuelve@example.test")
    conceder(url, caducada, ahora=ahora - timedelta(days=400))
    pago_pendiente(url, caducada, finalidad="cuota_renovacion")
    ahora = datetime.now(UTC)  # después de conceder: la anualidad de `activa` ya ha empezado
    assert _estado(url, activa, ahora)[0].estado == "activa"
    assert _estado(url, caducada, ahora)[0].estado == "caducada"
    # El cálculo en SQL de la 014 no cambia: recorre `socios`.
    engine = create_engine(url)
    with Session(engine) as db:
        assert {f["estado"] for f in membresia.estados_sql(db, ahora).values()} == {
            "activa",
            "caducada",
        }
    engine.dispose()


def test_el_area_y_la_ficha_del_panel_muestran_pendiente(base_migrada):
    from tests.conftest import (
        crear_admin,
        crear_cliente,
        entrar,
        entrar_cuenta,
        pago_pendiente,
    )

    url = base_migrada
    cuenta = crear_cuenta(url)
    pago_pendiente(url, cuenta)
    crear_admin(url)
    with crear_cliente(url, ip="203.0.113.90") as c:
        assert entrar_cuenta(c).status_code == 200
        assert c.get("/api/area/yo").json()["membresia"]["estado"] == "pendiente"
    with crear_cliente(url, ip="203.0.113.91") as admin:
        assert entrar(admin).status_code == 200
        ficha = admin.get(f"/api/admin/area/cuentas/{cuenta}").json()
        assert ficha["membresia"]["estado"] == "pendiente"
