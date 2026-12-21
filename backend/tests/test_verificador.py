"""Feature 014 · Verificador público del carnet (US3, FR-024–FR-030, SC-004, research R9 y R10).

Sin sesión. Un carnet vigente da «activo» con el titular abreviado (P24) y la vigencia; cualquier
otro caso da exactamente el mismo `{"resultado": "no_activo"}`, con las mismas cabeceras y en un
tiempo parecido, y cuenta en el límite por IP (30 cada 15 minutos). Los códigos mal formados dan
404 y también cuentan.
"""

import secrets
import statistics
import time
from collections.abc import Callable, Iterator
from contextlib import ExitStack
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.models import Socio
from app.services import carnets, membresia
from app.services.fechas import a_iso
from tests.conftest import (
    CORREO_CUENTA,
    PASSWORD_CUENTA,
    conceder,
    consultar,
    crear_admin,
    crear_cliente,
    crear_cuenta,
    entrar,
    entrar_cuenta,
    escribir,
    escribir_cuenta,
    secreto_de_pruebas,
    socio_vigente,
    token_carnet,
)

RUTA = "/api/area/verificar/"
NO_ACTIVO = {"resultado": "no_activo"}
NO_ENCONTRADO = {"error": "No encontrado."}
CABECERAS = {
    "x-robots-tag": "noindex",
    "referrer-policy": "no-referrer",
    "cache-control": "no-store",
}
# Cabeceras que pueden variar entre dos respuestas idénticas.
VARIABLES = {"date"}


@pytest.fixture
def clientes(base_migrada: str) -> Iterator[Callable[..., TestClient]]:
    """Abre clientes sin sesión, cada uno con su IP, y los cierra al terminar."""
    with ExitStack() as pila:

        def abrir(ip: str = "198.51.100.10", **ajustes) -> TestClient:
            return pila.enter_context(crear_cliente(base_migrada, ip=ip, **ajustes))

        yield abrir


def token_inventado() -> str:
    return secrets.token_urlsafe(32)[:43]


def cabeceras_fijas(r) -> dict[str, str]:
    return {k: v for k, v in r.headers.items() if k not in VARIABLES}


def regenerar(base: str, socio_id: int) -> None:
    """Regenera el carnet como lo hará el panel (US6), con la clave de pruebas."""
    engine = create_engine(base)
    with Session(engine) as db:
        socio = db.get(Socio, socio_id)
        carnets.regenerar(db, socio, secreto_de_pruebas(base), "sistema", None, causa="panel")
        db.commit()
    engine.dispose()


def casos_no_activos(base: str) -> dict[str, str]:
    """Un token de cada caso no activo (FR-026): siete cuentas distintas."""
    tokens: dict[str, str] = {}

    s = socio_vigente(
        base, correo="caducada@example.test", ahora=datetime.now(UTC) - timedelta(400)
    )
    tokens["membresía caducada"] = token_carnet(base, s["socio_id"])

    s = socio_vigente(base, correo="suspendida@example.test")
    consultar(
        base,
        "UPDATE socios SET suspendido_en = now(), motivo_suspension = 'Prueba' WHERE id = :s",
        s=s["socio_id"],
    )
    tokens["membresía suspendida"] = token_carnet(base, s["socio_id"])

    s = socio_vigente(base, correo="regenerado@example.test")
    anterior = token_carnet(base, s["socio_id"])
    regenerar(base, s["socio_id"])
    tokens["carnet regenerado"] = anterior

    s = socio_vigente(base, correo="revocado@example.test")
    tokens["carnet revocado"] = token_carnet(base, s["socio_id"])
    consultar(base, "UPDATE carnets SET revocado_en = now() WHERE socio_id = :s", s=s["socio_id"])

    s = socio_vigente(base, correo="cuenta-suspendida@example.test")
    tokens["cuenta suspendida"] = token_carnet(base, s["socio_id"])
    consultar(
        base,
        "UPDATE cuentas SET estado = 'suspendida', suspendida_en = now() WHERE id = :c",
        c=s["cuenta_id"],
    )

    s = socio_vigente(base, correo="baja@example.test")
    tokens["cuenta dada de baja"] = token_carnet(base, s["socio_id"])
    consultar(
        base,
        "UPDATE cuentas SET estado = 'baja', baja_en = now(), nombre = '', apellidos = '', "
        "correo = 'baja-' || id || '@baja.invalid' WHERE id = :c",
        c=s["cuenta_id"],
    )

    tokens["token desconocido"] = token_inventado()
    return tokens


# ── Activo (P24) ─────────────────────────────────────────────────────────────────────────


def test_carnet_vigente(base_migrada: str, clientes) -> None:
    s = socio_vigente(base_migrada, nombre="Ana", apellidos="Vega Ruiz")
    fin = consultar(base_migrada, "SELECT fin FROM anualidades WHERE id = :a", a=s["anualidad_id"])
    r = clientes().get(RUTA + token_carnet(base_migrada, s["socio_id"]))
    assert r.status_code == 200, r.text
    assert r.json() == {
        "resultado": "activo",
        "titular": "Ana V.",
        "valido_hasta": a_iso(fin[0][0]),
    }
    for clave, valor in CABECERAS.items():
        assert r.headers[clave] == valor
    # Ni el correo, ni los apellidos completos, ni el número de socio.
    assert CORREO_CUENTA not in r.text
    assert "Vega Ruiz" not in r.text


@pytest.mark.parametrize(
    ("nombre", "apellidos", "titular"),
    [
        ("Ana", "Vega Ruiz", "Ana V."),
        ("Ana", "de la Vega", "Ana D."),
        ("Ana", "'Ñúñez", "Ana Ñ."),
        ("  Ana   María ", "vega", "Ana María V."),
        ("Ana", "", "Ana"),
    ],
)
def test_titular_abreviado(nombre: str, apellidos: str, titular: str) -> None:
    assert carnets.titular(nombre, apellidos) == titular


def test_vigencia_de_una_renovacion_encadenada(base_migrada: str, clientes) -> None:
    s = socio_vigente(base_migrada)
    segunda = conceder(base_migrada, s["cuenta_id"])
    r = clientes().get(RUTA + token_carnet(base_migrada, s["socio_id"]))
    assert r.json()["valido_hasta"] == a_iso(segunda["fin"])


# ── No activo: mismo cuerpo, mismas cabeceras, tiempo parecido (FR-026, SC-004) ─────────


def test_los_casos_no_activos_son_indistinguibles(base_migrada: str, clientes) -> None:
    tokens = casos_no_activos(base_migrada)
    respuestas = {}
    for i, (caso, token) in enumerate(tokens.items()):
        r = clientes(ip=f"198.51.100.{20 + i}").get(RUTA + token)
        assert (r.status_code, r.json()) == (200, NO_ACTIVO), caso
        respuestas[caso] = cabeceras_fijas(r)
    primera = next(iter(respuestas.values()))
    for caso, cabeceras in respuestas.items():
        assert cabeceras == primera, caso
    for clave, valor in CABECERAS.items():
        assert primera[clave] == valor


def test_los_casos_no_activos_tardan_lo_mismo(base_migrada: str, clientes) -> None:
    """SC-004: 20 comprobaciones de cada caso; las medias difieren menos de 100 ms."""
    tokens = casos_no_activos(base_migrada)
    medias = {}
    for i, (caso, token) in enumerate(tokens.items()):
        cliente = clientes(ip=f"198.51.100.{40 + i}")
        cliente.get(RUTA + token)  # calentamiento, fuera de la medida
        tiempos = []
        for _ in range(20):
            inicio = time.perf_counter()
            r = cliente.get(RUTA + token)
            tiempos.append(time.perf_counter() - inicio)
            assert r.json() == NO_ACTIVO
        medias[caso] = statistics.mean(tiempos)
    assert max(medias.values()) - min(medias.values()) < 0.1, medias


# ── Formato, límite, sesión y área apagada ───────────────────────────────────────────────


@pytest.mark.parametrize("token", ["abc", "a" * 42, "a" * 44, "a" * 42 + "+", "a" * 42 + "="])
def test_token_mal_formado_404_con_cabeceras(clientes, token: str) -> None:
    r = clientes().get(RUTA + token)
    assert (r.status_code, r.json()) == (404, NO_ENCONTRADO)
    for clave, valor in CABECERAS.items():
        assert r.headers[clave] == valor


def test_limite_de_comprobaciones_no_activas(base_migrada: str, clientes) -> None:
    s = socio_vigente(base_migrada)
    vigente = token_carnet(base_migrada, s["socio_id"])
    comercio = clientes(ip="198.51.100.60")
    # Los resultados activos no cuentan: un comercio con mucho movimiento no se frena.
    for _ in range(35):
        assert comercio.get(RUTA + vigente).json()["resultado"] == "activo"
    for _ in range(30):
        assert comercio.get(RUTA + token_inventado()).json() == NO_ACTIVO
    r = comercio.get(RUTA + token_inventado())
    assert r.status_code == 429
    assert r.json() == {"error": "Demasiadas comprobaciones. Prueba de nuevo en 15 minutos."}
    assert 0 < int(r.headers["retry-after"]) <= 900
    for clave, valor in CABECERAS.items():
        assert r.headers[clave] == valor
    # Durante el bloqueo, también un carnet vigente da 429; otra IP no se ve afectada.
    assert comercio.get(RUTA + vigente).status_code == 429
    assert clientes(ip="198.51.100.61").get(RUTA + vigente).json()["resultado"] == "activo"


def test_los_codigos_mal_formados_cuentan_en_el_limite(clientes) -> None:
    c = clientes(ip="198.51.100.70")
    for _ in range(30):
        assert c.get(RUTA + "abc").status_code == 404
    assert c.get(RUTA + token_inventado()).status_code == 429


def test_texto_de_la_espera() -> None:
    from app.api.area_verificar import texto_espera

    assert texto_espera(30) == "Demasiadas comprobaciones. Prueba de nuevo en 1 minuto."
    assert texto_espera(61) == "Demasiadas comprobaciones. Prueba de nuevo en 2 minutos."
    assert texto_espera(900) == "Demasiadas comprobaciones. Prueba de nuevo en 15 minutos."


def test_sin_sesion_y_con_cualquier_cookie(base_migrada: str, clientes) -> None:
    s = socio_vigente(base_migrada)
    token = token_carnet(base_migrada, s["socio_id"])
    c = clientes()
    c.cookies.set("penasagra_socio", "cualquier-cosa")
    c.cookies.set("penasagra_sesion", "otra-cosa")
    assert c.get(RUTA + token).json()["resultado"] == "activo"


def test_area_apagada_404_con_cabeceras(base_migrada: str, clientes) -> None:
    s = socio_vigente(base_migrada)
    r = clientes(area_activa="no").get(RUTA + token_carnet(base_migrada, s["socio_id"]))
    assert (r.status_code, r.json()) == (404, NO_ENCONTRADO)
    for clave, valor in CABECERAS.items():
        assert r.headers[clave] == valor


def test_el_contenido_publico_no_lleva_nada_del_area(base_migrada: str, clientes) -> None:
    """BASE_COMUN §10: `/api/content` no expone socios, carnets ni cuentas."""
    s = socio_vigente(base_migrada, nombre="Ana", apellidos="Vega Ruiz")
    token = token_carnet(base_migrada, s["socio_id"])
    texto = clientes().get("/api/content").text
    for dato in (CORREO_CUENTA, "Vega Ruiz", token, "anualidad", "carnet"):
        assert dato not in texto


def test_cuenta_sin_socio_no_tiene_carnet(base_migrada: str, clientes) -> None:
    crear_cuenta(base_migrada)
    assert consultar(base_migrada, "SELECT count(*) FROM carnets")[0][0] == 0
    assert clientes().get(RUTA + token_inventado()).json() == NO_ACTIVO


# ── US4: vencimiento exacto, suspensión y baja (FR-004, FR-047, SC-003, research R1 y R13) ──

UN_MS = timedelta(milliseconds=1)


def verificar_en(base: str, token: str, ahora: datetime) -> carnets.Verificacion:
    """El servicio del verificador en un instante dado, en una sesión propia."""
    engine = create_engine(base)
    with Session(engine) as db:
        resultado = carnets.verificar(db, secreto_de_pruebas(base), token, ahora=ahora)
    engine.dispose()
    return resultado


def estado_en(base: str, cuenta_id: int, ahora: datetime) -> str:
    engine = create_engine(base)
    with Session(engine) as db:
        estado = membresia.estado(db, cuenta_id, ahora).estado
    engine.dispose()
    return estado


def test_el_vencimiento_es_exacto(base_migrada: str) -> None:
    """Activo hasta el instante anterior al fin; en el fin, ya no (periodo `[inicio, fin)`)."""
    s = socio_vigente(base_migrada)
    token = token_carnet(base_migrada, s["socio_id"])
    assert verificar_en(base_migrada, token, s["fin"] - UN_MS).resultado == "activo"
    assert verificar_en(base_migrada, token, s["fin"]) == carnets.NO_ACTIVO
    assert estado_en(base_migrada, s["cuenta_id"], s["fin"] - UN_MS) == "activa"
    assert estado_en(base_migrada, s["cuenta_id"], s["fin"]) == "caducada"


def test_la_renovacion_anticipada_sigue_activa_al_pasar_el_primer_fin(base_migrada: str) -> None:
    s = socio_vigente(base_migrada)
    segunda = conceder(base_migrada, s["cuenta_id"])
    assert segunda["inicio"] == s["fin"]
    token = token_carnet(base_migrada, s["socio_id"])
    for instante in (s["fin"] - UN_MS, s["fin"], s["fin"] + UN_MS):
        v = verificar_en(base_migrada, token, instante)
        assert (v.resultado, v.valido_hasta) == ("activo", segunda["fin"]), instante
    assert verificar_en(base_migrada, token, segunda["fin"]) == carnets.NO_ACTIVO


def test_suspender_la_cuenta_cambia_la_siguiente_comprobacion(base_migrada: str, clientes) -> None:
    """La suspensión de la cuenta (013) se nota en la comprobación siguiente; nada se guarda."""
    s = socio_vigente(base_migrada)
    token = token_carnet(base_migrada, s["socio_id"])
    comercio = clientes()
    assert comercio.get(RUTA + token).json()["resultado"] == "activo"

    crear_admin(base_migrada)
    with crear_cliente(base_migrada) as admin:
        assert entrar(admin).status_code == 200
        ruta = f"/api/admin/area/cuentas/{s['cuenta_id']}"
        r = escribir(admin, "POST", ruta + "/suspender", json={"motivo": "Prueba", "version": 1})
        assert r.status_code == 200, r.text
        assert comercio.get(RUTA + token).json() == NO_ACTIVO

        r = escribir(admin, "POST", ruta + "/reactivar", json={"motivo": "Prueba", "version": 2})
        assert r.status_code == 200, r.text
    # El carnet no se revocó: con la cuenta activa otra vez, vuelve a ser válido.
    assert comercio.get(RUTA + token).json()["resultado"] == "activo"


def test_la_baja_revoca_el_carnet_y_conserva_numero_y_anualidades(
    base_migrada: str, clientes
) -> None:
    s = socio_vigente(base_migrada)
    token = token_carnet(base_migrada, s["socio_id"])
    carnet_id = consultar(
        base_migrada, "SELECT id FROM carnets WHERE socio_id = :s", s=s["socio_id"]
    )[0][0]
    with crear_cliente(base_migrada, ip="203.0.113.30") as c:
        assert entrar_cuenta(c).status_code == 200
        r = escribir_cuenta(c, "POST", "/api/area/yo/baja", json={"password": PASSWORD_CUENTA})
        assert (r.status_code, r.json()) == (200, {"ok": True})

    # El carnet queda revocado en la misma transacción que la baja.
    revocado, baja = consultar(
        base_migrada,
        "SELECT c.revocado_en, u.baja_en FROM carnets c JOIN socios s ON s.id = c.socio_id "
        "JOIN cuentas u ON u.id = s.cuenta_id WHERE c.id = :c",
        c=carnet_id,
    )[0]
    assert revocado is not None and revocado == baja
    auditoria = consultar(
        base_migrada,
        "SELECT actor_tipo, actor_id, entidad, entidad_id, motivo, datos FROM auditoria "
        "WHERE accion = 'carnet.revocado'",
    )
    assert [tuple(f) for f in auditoria] == [
        (
            "cuenta",
            s["cuenta_id"],
            "socio",
            str(s["socio_id"]),
            None,
            {"carnet": carnet_id, "causa": "baja"},
        )
    ]
    # El número y las anualidades se conservan (FR-047).
    assert (
        consultar(base_migrada, "SELECT numero FROM socios WHERE id = :s", s=s["socio_id"])[0][0]
        == s["numero"]
    )
    anualidades = consultar(
        base_migrada,
        "SELECT id, revocada_en FROM anualidades WHERE socio_id = :s",
        s=s["socio_id"],
    )
    assert [tuple(f) for f in anualidades] == [(s["anualidad_id"], None)]
    assert clientes().get(RUTA + token).json() == NO_ACTIVO


def test_la_baja_de_una_cuenta_sin_socio_no_toca_carnets(base_migrada: str) -> None:
    crear_cuenta(base_migrada)
    with crear_cliente(base_migrada, ip="203.0.113.31") as c:
        assert entrar_cuenta(c).status_code == 200
        r = escribir_cuenta(c, "POST", "/api/area/yo/baja", json={"password": PASSWORD_CUENTA})
        assert r.status_code == 200, r.text
    acciones = consultar(base_migrada, "SELECT accion FROM auditoria ORDER BY id")
    assert [f[0] for f in acciones] == ["cuenta.baja"]
