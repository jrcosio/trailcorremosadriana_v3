"""Feature 014 · US10: crear la cuenta de una persona e invitarla (decisión P22, research R12).

El panel crea la cuenta activa, sin verificar, sin contraseña y sin condiciones, y envía un
enlace de un solo uso de 7 días. Hasta que la persona lo abre, fija su contraseña (P20) y acepta
las condiciones, la cuenta no puede entrar: el acceso falla como con un correo inexistente, y
recuperar la contraseña, registrarse o pedir de nuevo la confirmación reenvían la invitación con
la respuesta uniforme de siempre (FR-042–FR-046).
"""

import statistics
import time
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.api import area_cuenta
from app.correo.plantillas import renderizar
from app.services import cuentas
from app.services.fechas import a_iso
from tests.conftest import (
    CORREO_CUENTA,
    consultar,
    correos_encolados,
    crear_admin,
    crear_cliente,
    crear_cuenta,
    entrar,
    entrar_cuenta,
    escribir,
    escribir_cuenta,
    token_de,
)

BASE = "/api/admin/area"
INVITAR = f"{BASE}/cuentas/invitar"
ACEPTAR = "/api/area/invitacion/aceptar"
CORREO = "rosa@example.test"
CLAVE = "una-clave-de-rosa"
PERSONA = {"nombre": "Rosa", "apellidos": "Gómez Cuesta", "correo": CORREO}


@pytest.fixture
def base(base_migrada: str) -> str:
    """Una base con un administrador y la cuenta verificada de Ana."""
    crear_admin(base_migrada)
    crear_cuenta(base_migrada)
    return base_migrada


@pytest.fixture
def admin(base: str) -> Iterator[TestClient]:
    with crear_cliente(base) as c:
        assert entrar(c).status_code == 200
        yield c


def invitar(admin: TestClient, **cambios):
    return escribir(admin, "POST", INVITAR, json={**PERSONA, **cambios})


def invitada(admin: TestClient) -> int:
    r = invitar(admin)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def invitaciones(base: str) -> list[dict]:
    return correos_encolados(base, "invitacion")


def ultimo_token(base: str) -> str:
    return token_de(invitaciones(base)[-1])


def aceptar(cliente: TestClient, token: str, **cambios):
    datos = {"token": token, "password": CLAVE, "acepta_condiciones": True, **cambios}
    return cliente.post(ACEPTAR, json=datos)


def fila_cuenta(base: str, correo: str = CORREO) -> dict:
    filas = consultar(
        base,
        "SELECT id, estado, hash_password, nombre, apellidos, correo_verificado_en, "
        "condiciones_version, condiciones_aceptadas_en, invitada_en, invitada_por, version "
        "FROM cuentas WHERE correo = :c",
        c=correo,
    )
    return dict(filas[0]._mapping)


def acciones(base: str, accion: str) -> list[tuple]:
    return [
        tuple(f)
        for f in consultar(
            base,
            "SELECT actor_tipo, actor_id, entidad_id, datos FROM auditoria WHERE accion = :a "
            "ORDER BY id",
            a=accion,
        )
    ]


# ── Invitar (FR-042) ──────────────────────────────────────────────────────────────────────


def test_invitar_crea_la_cuenta_pendiente_y_le_envia_un_enlace_de_7_dias(base, admin):
    antes = datetime.now(UTC)
    r = invitar(admin, nombre="  Rosa ", correo="  Rosa@Example.TEST ")
    assert r.status_code == 201, r.text
    ficha = r.json()
    assert ficha["correo"] == CORREO and ficha["nombre"] == "Rosa"
    assert ficha["estado"] == "activa" and ficha["verificada"] is False
    assert ficha["invitacion_pendiente"] is True and ficha["invitada_por"] == "admin"
    assert ficha["invitada_en"] is not None
    assert ficha["condiciones_version"] is None and ficha["condiciones_aceptadas_en"] is None
    assert ficha["membresia"]["estado"] == "sin_membresia"
    assert "hash_password" not in ficha
    fila = fila_cuenta(base)
    assert fila["hash_password"] == cuentas.HASH_INVITADA
    assert fila["invitada_por"] is not None and fila["correo_verificado_en"] is None
    # El correo: plantilla `invitacion`, con el enlace a la pantalla y la caducidad a 7 días.
    (correo,) = invitaciones(base)
    assert correo["destinatario"] == CORREO and correo["cuenta_id"] == ficha["id"]
    assert correo["datos"]["enlace"].startswith(
        "http://localhost:8080/area-penasagra/invitacion?token="
    )
    caduca = datetime.fromisoformat(correo["datos"]["caduca"])
    assert timedelta(days=7) <= caduca - antes <= timedelta(days=7, minutes=1)
    (token,) = consultar(
        base, "SELECT proposito FROM tokens_cuenta WHERE cuenta_id = :c", c=ficha["id"]
    )
    assert token.proposito == "invitacion"
    assert acciones(base, "cuenta.invitada") == [("administrador", 1, str(ficha["id"]), {})]


def test_el_listado_de_cuentas_senala_la_invitacion_pendiente(base, admin):
    cuenta_id = invitada(admin)
    filas = {f["id"]: f for f in admin.get(f"{BASE}/cuentas").json()["elementos"]}
    assert filas[cuenta_id]["invitacion_pendiente"] is True
    otra = next(f for i, f in filas.items() if i != cuenta_id)
    assert otra["invitacion_pendiente"] is False


@pytest.mark.parametrize("correo", [CORREO_CUENTA, " ANA@example.test "])
def test_un_correo_con_cuenta_da_409_con_su_id_y_no_crea_otra(base, admin, correo):
    ana = consultar(base, "SELECT id FROM cuentas WHERE correo = :c", c=CORREO_CUENTA)[0][0]
    r = invitar(admin, correo=correo)
    assert (r.status_code, r.json()) == (
        409,
        {"error": "Ya existe una cuenta con ese correo.", "cuenta_id": ana},
    )
    assert consultar(base, "SELECT count(*) FROM cuentas")[0][0] == 1
    assert invitaciones(base) == [] and acciones(base, "cuenta.invitada") == []


@pytest.mark.parametrize(
    ("cambios", "campo"),
    [
        ({"nombre": "   "}, "nombre"),
        ({"nombre": "x" * 81}, "nombre"),
        ({"apellidos": ""}, "apellidos"),
        ({"apellidos": "x" * 121}, "apellidos"),
        ({"correo": "no-es-un-correo"}, "correo"),
        ({"correo": "x" * 401}, "correo"),
        ({"password": "no-se-acepta"}, "contraseña"),
    ],
    ids=[
        "nombre-vacio",
        "nombre-largo",
        "apellidos",
        "apellidos-largos",
        "correo",
        "correo-largo",
        "campo-de-mas",
    ],
)
def test_un_dato_no_valido_da_400_nombrando_el_campo(base, admin, cambios, campo):
    r = invitar(admin, **cambios)
    assert (r.status_code, r.json()) == (400, {"error": f"Revisa el campo «{campo}»."})
    assert consultar(base, "SELECT count(*) FROM cuentas")[0][0] == 1


def test_invitar_exige_la_escritura_del_panel(base, admin):
    r = admin.post(INVITAR, json=PERSONA)
    assert r.status_code == 403
    with crear_cliente(base) as corredor:
        assert entrar_cuenta(corredor).status_code == 200
        r = escribir_cuenta(corredor, "POST", INVITAR, json=PERSONA)
        assert r.status_code == 401
    assert consultar(base, "SELECT count(*) FROM cuentas")[0][0] == 1


# ── Antes de aceptar (FR-044) ─────────────────────────────────────────────────────────────


def test_la_cuenta_invitada_no_puede_entrar_con_ninguna_contrasena(base, admin):
    invitada(admin)
    with crear_cliente(base, ip="198.51.100.70") as c:
        for clave in (CLAVE, "!", cuentas.HASH_INVITADA * 10):
            r = entrar_cuenta(c, correo=CORREO, password=clave)
            assert (r.status_code, r.json()) == (401, {"error": cuentas.CREDENCIALES_INCORRECTAS})
        assert "penasagra_socio" not in c.cookies


def test_tiempos_iguales_con_un_correo_inexistente(base, admin):
    """FR-044: 20 accesos de cada tipo, diferencia media inferior a 100 ms (como FR-009)."""
    invitada(admin)
    with crear_cliente(base, area_acceso_max_intentos=1000) as c:
        entrar_cuenta(c, correo="calentamiento@example.test")

        def medir(correo: str, i: int) -> float:
            inicio = time.perf_counter()
            assert entrar_cuenta(c, correo=correo, password=f"clave-{i}-larga").status_code == 401
            return time.perf_counter() - inicio

        inexistente, pendiente = [], []
        for i in range(20):
            inexistente.append(medir(f"nadie{i}@example.test", i))
            pendiente.append(medir(CORREO, i))
    diferencia = abs(statistics.mean(inexistente) - statistics.mean(pendiente))
    assert diferencia < 0.1, f"{diferencia * 1000:.1f} ms"


def _registro(c: TestClient):
    datos = {**PERSONA, "password": "otra-clave-larga", "acepta_condiciones": True}
    return c.post("/api/area/cuentas", json=datos)


FLUJOS_PUBLICOS = [
    (
        "recuperar",
        lambda c: c.post("/api/area/password/solicitar", json={"correo": CORREO}),
        200,
        cuentas.MENSAJE_RECUPERAR,
    ),
    ("registro", _registro, 201, cuentas.MENSAJE_REGISTRO),
    (
        "reenvio",
        lambda c: c.post("/api/area/correo/reenviar", json={"correo": CORREO}),
        200,
        cuentas.MENSAJE_REENVIO,
    ),
]


@pytest.mark.parametrize(
    ("causa", "pedir", "codigo", "mensaje"), FLUJOS_PUBLICOS, ids=[f[0] for f in FLUJOS_PUBLICOS]
)
def test_los_formularios_publicos_reenvian_la_invitacion_con_la_respuesta_de_siempre(
    base, admin, causa, pedir, codigo, mensaje
):
    cuenta_id = invitada(admin)
    anterior = ultimo_token(base)
    antes = fila_cuenta(base)
    with crear_cliente(base, ip="198.51.100.71") as c:
        r = pedir(c)
        assert (r.status_code, r.json()) == (codigo, {"ok": True, "mensaje": mensaje})
        # Solo la invitación: ni «ya tienes cuenta», ni restablecer, ni confirmar el correo.
        plantillas = [f["plantilla"] for f in correos_encolados(base)]
        assert plantillas == ["invitacion", "invitacion"]
        assert fila_cuenta(base) == antes
        assert acciones(base, "cuenta.invitacion_reenviada") == [
            ("sistema", None, str(cuenta_id), {"causa": causa})
        ]
        # El enlace anterior deja de valer; el nuevo sirve.
        r = aceptar(c, anterior)
        assert (r.status_code, r.json()) == (400, {"error": cuentas.ENLACE_NO_VALIDO})
        assert aceptar(c, ultimo_token(base)).status_code == 200


def test_una_invitada_suspendida_no_recibe_nada_por_los_formularios_publicos(base, admin):
    cuenta_id = invitada(admin)
    r = escribir(
        admin,
        "POST",
        f"{BASE}/cuentas/{cuenta_id}/suspender",
        json={"motivo": "Correo equivocado", "version": 1},
    )
    assert r.status_code == 200
    with crear_cliente(base, ip="198.51.100.72") as c:
        for _, pedir, codigo, mensaje in FLUJOS_PUBLICOS:
            r = pedir(c)
            assert (r.status_code, r.json()) == (codigo, {"ok": True, "mensaje": mensaje})
    assert len(correos_encolados(base)) == 1


# ── Reenviar desde el panel (FR-045) ──────────────────────────────────────────────────────


def test_reenviar_la_invitacion_invalida_el_enlace_anterior_y_audita(base, admin):
    cuenta_id = invitada(admin)
    anterior = ultimo_token(base)
    r = escribir(admin, "POST", f"{BASE}/cuentas/{cuenta_id}/reenviar-invitacion")
    assert r.status_code == 200 and r.json()["invitacion_pendiente"] is True
    assert len(invitaciones(base)) == 2
    assert acciones(base, "cuenta.invitacion_reenviada") == [
        ("administrador", 1, str(cuenta_id), {})
    ]
    with crear_cliente(base, ip="198.51.100.73") as c:
        assert aceptar(c, anterior).json() == {"error": cuentas.ENLACE_NO_VALIDO}
        assert aceptar(c, ultimo_token(base)).status_code == 200


def test_reenviar_la_invitacion_sin_invitacion_pendiente_da_409(base, admin):
    ana = consultar(base, "SELECT id FROM cuentas WHERE correo = :c", c=CORREO_CUENTA)[0][0]
    r = escribir(admin, "POST", f"{BASE}/cuentas/{ana}/reenviar-invitacion")
    assert (r.status_code, r.json()) == (409, {"error": cuentas.SIN_INVITACION})
    r = escribir(admin, "POST", f"{BASE}/cuentas/999999/reenviar-invitacion")
    assert r.status_code == 404
    assert invitaciones(base) == []


def test_reenviar_la_invitacion_de_una_cuenta_suspendida_da_409(base, admin):
    cuenta_id = invitada(admin)
    escribir(
        admin,
        "POST",
        f"{BASE}/cuentas/{cuenta_id}/suspender",
        json={"motivo": "Correo equivocado", "version": 1},
    )
    r = escribir(admin, "POST", f"{BASE}/cuentas/{cuenta_id}/reenviar-invitacion")
    assert (r.status_code, r.json()) == (409, {"error": cuentas.NO_ACTIVA})


def test_reenviar_la_verificacion_de_una_invitada_da_409(base, admin):
    """El botón de la 013 no sirve aquí: la persona necesita la invitación (R12)."""
    cuenta_id = invitada(admin)
    r = escribir(admin, "POST", f"{BASE}/cuentas/{cuenta_id}/reenviar-verificacion")
    assert (r.status_code, r.json()) == (409, {"error": cuentas.INVITACION_PENDIENTE})
    assert [f["plantilla"] for f in correos_encolados(base)] == ["invitacion"]


# ── Anualidad sin esperar (FR-045, US10-7) ────────────────────────────────────────────────


def test_se_registra_la_anualidad_sin_esperar_y_el_carnet_se_ve_al_activar(base, admin):
    cuenta_id = invitada(admin)
    r = escribir(
        admin,
        "POST",
        f"{BASE}/cuentas/{cuenta_id}/anualidades",
        json={
            "plan": "base",
            "origen": "cortesia",
            "importe_centimos": 0,
            "motivo": "Socio de honor",
            "inicio_previsto": None,
        },
    )
    assert r.status_code == 201, r.text
    assert r.json()["numero"] == 1
    with crear_cliente(base, ip="198.51.100.74") as c:
        assert aceptar(c, ultimo_token(base)).status_code == 200
        yo = c.get("/api/area/yo").json()
        assert yo["membresia"]["estado"] == "activa"
        carnet = c.get("/api/area/yo/carnet")
        assert carnet.status_code == 200 and carnet.json()["numero"] == 1


# ── Aceptar (FR-043, FR-046) ──────────────────────────────────────────────────────────────


def test_aceptar_activa_la_cuenta_confirma_el_correo_y_abre_la_sesion(base, admin):
    cuenta_id = invitada(admin)
    with crear_cliente(base, ip="198.51.100.75", condiciones_version="2026-12") as c:
        r = aceptar(c, ultimo_token(base))
        assert r.status_code == 200, r.text
        assert r.json() == {
            "ok": True,
            "cuenta": {"nombre": "Rosa", "verificada": True},
        }
        assert c.cookies.get("penasagra_socio") and c.cookies.get("penasagra_socio_csrf")
        assert c.get("/api/area/sesion").json()["autenticada"] is True
        yo = c.get("/api/area/yo").json()
        assert yo["correo"] == CORREO and yo["verificada"] is True
    fila = fila_cuenta(base)
    assert fila["hash_password"].startswith("$argon2id$")
    assert fila["condiciones_version"] == "2026-12"
    assert fila["condiciones_aceptadas_en"] is not None
    assert fila["correo_verificado_en"] is not None and fila["version"] == 2
    assert acciones(base, "cuenta.invitacion_aceptada") == [
        ("cuenta", cuenta_id, str(cuenta_id), {})
    ]
    ficha = admin.get(f"{BASE}/cuentas/{cuenta_id}").json()
    assert ficha["invitacion_pendiente"] is False and ficha["invitada_por"] == "admin"
    # Ya entra con su contraseña, y la invitación ya no se puede reenviar.
    with crear_cliente(base, ip="198.51.100.76") as c:
        assert entrar_cuenta(c, correo=CORREO, password=CLAVE).status_code == 200
    r = escribir(admin, "POST", f"{BASE}/cuentas/{cuenta_id}/reenviar-invitacion")
    assert (r.status_code, r.json()) == (409, {"error": cuentas.SIN_INVITACION})


def test_sin_version_de_condiciones_configurada_guarda_pendiente(base, admin):
    invitada(admin)
    with crear_cliente(base, ip="198.51.100.77", condiciones_version="") as c:
        assert aceptar(c, ultimo_token(base)).status_code == 200
    assert fila_cuenta(base)["condiciones_version"] == cuentas.CONDICIONES_PENDIENTES


@pytest.mark.parametrize(
    ("cambios", "error"),
    [
        ({"password": "corta"}, "La contraseña debe tener al menos 10 caracteres."),
        ({"password": "x" * 129}, "La contraseña no puede superar 128 caracteres."),
        ({"password": CORREO.upper()}, "La contraseña no puede ser igual al correo."),
        ({"acepta_condiciones": False}, cuentas.DEBES_ACEPTAR),
    ],
    ids=["corta", "larga", "igual-al-correo", "sin-condiciones"],
)
def test_un_error_de_contrasena_o_de_condiciones_no_consume_el_enlace(base, admin, cambios, error):
    invitada(admin)
    token = ultimo_token(base)
    with crear_cliente(base, ip="198.51.100.78") as c:
        r = aceptar(c, token, **cambios)
        assert (r.status_code, r.json()) == (400, {"error": error})
        assert "penasagra_socio" not in c.cookies
        assert fila_cuenta(base)["condiciones_aceptadas_en"] is None
        assert aceptar(c, token).status_code == 200


@pytest.mark.parametrize(
    ("falta", "campo"),
    [("token", "enlace"), ("password", "contraseña"), ("acepta_condiciones", "condiciones")],
)
def test_un_campo_que_falta_da_400_nombrandolo(base, admin, falta, campo):
    invitada(admin)
    datos = {"token": ultimo_token(base), "password": CLAVE, "acepta_condiciones": True}
    del datos[falta]
    with crear_cliente(base, ip="198.51.100.79") as c:
        r = c.post(ACEPTAR, json=datos)
    assert r.status_code == 400 and campo in r.json()["error"]


def test_un_enlace_usado_caducado_o_de_una_cuenta_suspendida_no_vale(base, admin):
    cuenta_id = invitada(admin)
    token = ultimo_token(base)
    with crear_cliente(base, ip="198.51.100.80") as c:
        assert aceptar(c, token).status_code == 200
        r = aceptar(c, token, password="otra-clave-distinta")
        assert (r.status_code, r.json()) == (400, {"error": cuentas.ENLACE_USADO})
    # Caducado: el enlace de otra invitada, con la caducidad ya pasada.
    otra = invitar(admin, correo="luis@example.test", nombre="Luis").json()["id"]
    consultar(
        base,
        "UPDATE tokens_cuenta SET expira_en = now() - interval '1 second' WHERE cuenta_id = :c",
        c=otra,
    )
    with crear_cliente(base, ip="198.51.100.81") as c:
        r = aceptar(c, ultimo_token(base))
        assert (r.status_code, r.json()) == (400, {"error": cuentas.ENLACE_CADUCADO})
    # De una cuenta suspendida: no vale, sin decir por qué.
    tercera = invitar(admin, correo="eva@example.test", nombre="Eva").json()["id"]
    escribir(
        admin,
        "POST",
        f"{BASE}/cuentas/{tercera}/suspender",
        json={"motivo": "Correo equivocado", "version": 1},
    )
    with crear_cliente(base, ip="198.51.100.82") as c:
        r = aceptar(c, ultimo_token(base))
        assert (r.status_code, r.json()) == (400, {"error": cuentas.ENLACE_NO_VALIDO})
        r = aceptar(c, "x" * 43)
        assert (r.status_code, r.json()) == (400, {"error": cuentas.ENLACE_NO_VALIDO})
    assert cuenta_id != otra != tercera
    assert fila_cuenta(base, "luis@example.test")["condiciones_aceptadas_en"] is None


def test_un_enlace_de_otro_proposito_no_vale_para_aceptar(base, admin):
    with crear_cliente(base, ip="198.51.100.83") as c:
        assert c.post("/api/area/password/solicitar", json={"correo": CORREO_CUENTA}).status_code
        restablecer = token_de(correos_encolados(base, "restablecer")[-1])
        r = aceptar(c, restablecer)
        assert (r.status_code, r.json()) == (400, {"error": cuentas.ENLACE_NO_VALIDO})


def test_los_enlaces_no_validos_cuentan_en_el_limite_de_verificacion(base):
    with crear_cliente(base, ip="198.51.100.84") as c:
        for _ in range(15):
            assert c.post("/api/area/correo/verificar", json={"token": "x" * 43}).status_code == 400
        for _ in range(area_cuenta.VERIFICAR_MAX - 15):
            assert aceptar(c, "x" * 43).status_code == 400
        r = aceptar(c, "x" * 43)
        assert r.status_code == 429 and int(r.headers["Retry-After"]) > 0


def test_aceptar_exige_el_origen(base, admin):
    invitada(admin)
    with crear_cliente(base, ip="198.51.100.85") as c:
        r = c.post(
            ACEPTAR,
            json={"token": ultimo_token(base), "password": CLAVE, "acepta_condiciones": True},
            headers={"Origin": "https://otro.example"},
        )
        assert r.status_code == 403
    assert fila_cuenta(base)["condiciones_aceptadas_en"] is None


def test_con_el_area_apagada_no_hay_invitaciones(base):
    with crear_cliente(base, area_activa="no") as c:
        assert entrar(c).status_code == 200
        assert escribir(c, "POST", INVITAR, json=PERSONA).status_code == 404
        r = c.post(ACEPTAR, json={"token": "x" * 43, "password": CLAVE, "acepta_condiciones": True})
        assert r.status_code == 404


# ── Plantilla del correo (R12) ────────────────────────────────────────────────────────────


def test_la_plantilla_de_la_invitacion_lleva_el_enlace_y_la_caducidad_peninsular():
    caduca = datetime(2026, 7, 1, 10, 0, tzinfo=UTC)
    mensaje = renderizar(
        "invitacion",
        CORREO,
        {
            "nombre": "Rosa <b>",
            "enlace": "https://xn--trailpeasagra-okb.com/area-penasagra/invitacion?token=abc",
            "caduca": a_iso(caduca),
            "recuperar": "https://xn--trailpeasagra-okb.com/area-penasagra/recuperar",
            "area": "https://xn--trailpeasagra-okb.com/area-penasagra",
        },
    )
    assert mensaje.asunto == "Activa tu cuenta del Área Peñasagra"
    assert "Hola, Rosa <b>:" in mensaje.texto
    assert (
        "Activar mi cuenta: https://xn--trailpeasagra-okb.com/area-penasagra/invitacion?token=abc"
        in mensaje.texto
    )
    assert "01/07/2026 a las 12:00" in mensaje.texto  # hora peninsular de verano
    assert "Pedir un enlace nuevo" in mensaje.texto
    assert "Rosa &lt;b&gt;" in mensaje.html and "Rosa <b>" not in mensaje.html
    assert "€" not in mensaje.texto
