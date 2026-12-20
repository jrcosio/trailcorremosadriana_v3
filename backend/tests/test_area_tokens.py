"""Feature 013 · Enlaces de un solo uso (R5): verificación y reenvío (US2, FR-007–FR-009, SC-002).

La recuperación de la contraseña (US4) y el cambio de correo (US6) amplían este archivo.
"""

import statistics
import time

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api import area_cuenta
from app.services import sesiones_cuenta
from tests.conftest import (
    consultar,
    correos_encolados,
    crear_cliente,
    crear_cuenta,
    token_de,
)

VERIFICAR = "/api/area/correo/verificar"
REENVIAR = "/api/area/correo/reenviar"
USADO = "Este enlace ya se ha usado."
CADUCADO = "Este enlace ha caducado. Pide uno nuevo."
INVALIDO = "El enlace no es válido. Pide uno nuevo."
REENVIO = {
    "ok": True,
    "mensaje": "Si hay una cuenta pendiente de confirmar con esa dirección, "
    "te hemos enviado un enlace nuevo.",
}
ALTA = {
    "nombre": "Lucía",
    "apellidos": "Gómez",
    "correo": "lucia@example.test",
    "password": "una frase bastante larga",
    "acepta_condiciones": True,
}


def registrar(c) -> str:
    """Alta por la API; devuelve el token del último enlace de verificación encolado."""
    assert c.post("/api/area/cuentas", json=ALTA).status_code == 201
    return ultimo_token(c.app.state.settings.database_url)


def ultimo_token(url: str) -> str:
    return token_de(correos_encolados(url, "verificar_correo")[-1])


def verificada(url: str, correo: str = "lucia@example.test") -> bool:
    [(valor,)] = consultar(
        url, "SELECT correo_verificado_en IS NOT NULL FROM cuentas WHERE correo = :c", c=correo
    )
    return valor


def sesion_directa(c, url: str, cuenta_id: int) -> None:
    """Sesión de corredor creada en la base (el acceso por la API llega con US3)."""
    engine = create_engine(url)
    with Session(engine) as db:
        token, csrf, _ = sesiones_cuenta.crear(db, cuenta_id, 30)
        db.commit()
    engine.dispose()
    c.cookies.set("penasagra_socio", token)
    c.cookies.set("penasagra_socio_csrf", csrf)


def test_un_enlace_vigente_verifica_una_sola_vez(base_migrada):
    with crear_cliente(base_migrada) as c:
        token = registrar(c)
        assert not verificada(base_migrada)
        r = c.post(VERIFICAR, json={"token": token})
        assert (r.status_code, r.json()) == (200, {"resultado": "verificado"})
        assert verificada(base_migrada)
        r = c.post(VERIFICAR, json={"token": token})
        assert (r.status_code, r.json()) == (400, {"error": USADO})


def test_un_enlace_caducado_no_verifica(base_migrada):
    with crear_cliente(base_migrada) as c:
        token = registrar(c)
        consultar(base_migrada, "UPDATE tokens_cuenta SET expira_en = now() - interval '1 minute'")
        r = c.post(VERIFICAR, json={"token": token})
    assert (r.status_code, r.json()) == (400, {"error": CADUCADO})
    assert not verificada(base_migrada)
    assert consultar(base_migrada, "SELECT usado_en FROM tokens_cuenta")[0].usado_en is None


@pytest.mark.parametrize("cambio", ["manipulado", "vacio", "largo", "otro"])
def test_un_enlace_no_valido_no_da_error_interno(base_migrada, cambio):
    with crear_cliente(base_migrada) as c:
        token = registrar(c)
        enviado = {
            "manipulado": token[:-2] + ("aa" if not token.endswith("aa") else "bb"),
            "vacio": "",
            "largo": "a" * 201,
            "otro": "x" * 43,
        }[cambio]
        r = c.post(VERIFICAR, json={"token": enviado})
    assert (r.status_code, r.json()) == (400, {"error": INVALIDO})
    assert not verificada(base_migrada)


def test_token_ausente_o_desmesurado_400_con_el_campo(base_migrada):
    with crear_cliente(base_migrada) as c:
        assert c.post(VERIFICAR, json={}).json() == {"error": "Revisa el campo «enlace»."}
        r = c.post(VERIFICAR, json={"token": "a" * 5000})
        assert (r.status_code, r.json()) == (400, {"error": "Revisa el campo «enlace»."})


def test_reenviar_invalida_el_enlace_anterior(base_migrada):
    with crear_cliente(base_migrada) as c:
        primero = registrar(c)
        r = c.post(REENVIAR, json={"correo": " Lucia@Example.test "})
        assert (r.status_code, r.json()) == (200, REENVIO)
        segundo = ultimo_token(base_migrada)
        assert segundo != primero
        assert c.post(VERIFICAR, json={"token": primero}).json() == {"error": INVALIDO}
        assert c.post(VERIFICAR, json={"token": segundo}).json() == {"resultado": "verificado"}


@pytest.mark.parametrize("estado", ["suspendida", "baja"])
def test_una_cuenta_suspendida_o_dada_de_baja_no_se_verifica(base_migrada, estado):
    with crear_cliente(base_migrada) as c:
        token = registrar(c)
        consultar(
            base_migrada,
            "UPDATE cuentas SET estado = :e, suspendida_en = now(), baja_en = now()",
            e=estado,
        )
        r = c.post(VERIFICAR, json={"token": token})
    assert (r.status_code, r.json()) == (400, {"error": INVALIDO})
    assert not verificada(base_migrada)


def test_un_correo_ya_verificado_responde_ya_verificado(base_migrada):
    with crear_cliente(base_migrada) as c:
        token = registrar(c)
        consultar(base_migrada, "UPDATE cuentas SET correo_verificado_en = now()")
        r = c.post(VERIFICAR, json={"token": token})
    assert (r.status_code, r.json()) == (200, {"resultado": "ya_verificado"})


def test_reenvio_sin_sesion_responde_igual_exista_o_no_la_cuenta(base_migrada):
    crear_cuenta(base_migrada, correo="pendiente@example.test", verificada=False)
    crear_cuenta(base_migrada, correo="verificada@example.test", verificada=True)
    crear_cuenta(
        base_migrada, correo="suspendida@example.test", verificada=False, estado="suspendida"
    )
    with crear_cliente(base_migrada) as c:
        respuestas = {
            correo: c.post(REENVIAR, json={"correo": correo})
            for correo in (
                "pendiente@example.test",
                "verificada@example.test",
                "suspendida@example.test",
                "nadie@example.test",
            )
        }
    assert {(r.status_code, r.text) for r in respuestas.values()} == {
        (200, respuestas["nadie@example.test"].text)
    }
    assert [f["destinatario"] for f in correos_encolados(base_migrada)] == [
        "pendiente@example.test"
    ]


def test_reenvio_sin_sesion_exige_un_correo_valido(base_migrada):
    with crear_cliente(base_migrada) as c:
        for cuerpo in ({}, {"correo": "no-es-un-correo"}):
            r = c.post(REENVIAR, json=cuerpo)
            assert (r.status_code, r.json()) == (400, {"error": "Revisa el campo «correo»."})


def test_reenvio_con_sesion_usa_la_cuenta_de_la_sesion_y_exige_csrf(base_migrada):
    cuenta_id = crear_cuenta(base_migrada, correo="pendiente@example.test", verificada=False)
    with crear_cliente(base_migrada) as c:
        sesion_directa(c, base_migrada, cuenta_id)
        assert c.post(REENVIAR, json={}).status_code == 403
        r = c.post(
            REENVIAR,
            json={"correo": "otra@example.test"},
            headers={"X-CSRF-Token": c.cookies.get("penasagra_socio_csrf")},
        )
        assert (r.status_code, r.json()) == (200, REENVIO)
    [fila] = correos_encolados(base_migrada, "verificar_correo")
    assert fila["destinatario"] == "pendiente@example.test"


def test_limites_de_verificacion_y_de_envios(base_migrada):
    with crear_cliente(base_migrada, ip="198.51.100.30") as c:
        for _ in range(30):
            assert c.post(VERIFICAR, json={"token": "x" * 43}).status_code == 400
        r = c.post(VERIFICAR, json={"token": "x" * 43})
        assert r.status_code == 429 and int(r.headers["Retry-After"]) > 0
    with crear_cliente(base_migrada, ip="198.51.100.31") as c:
        for _ in range(5):
            assert c.post(REENVIAR, json={"correo": "mismo@example.test"}).status_code == 200
        assert c.post(REENVIAR, json={"correo": "mismo@example.test"}).status_code == 429
        # Otro correo desde la misma IP sigue pudiendo (límite por correo).
        assert c.post(REENVIAR, json={"correo": "otro@example.test"}).status_code == 200
    with crear_cliente(base_migrada, ip="198.51.100.32") as c:
        for i in range(20):
            assert c.post(REENVIAR, json={"correo": f"p{i}@example.test"}).status_code == 200
        r = c.post(REENVIAR, json={"correo": "p20@example.test"})
        assert r.status_code == 429 and int(r.headers["Retry-After"]) > 0


def test_tiempos_iguales_en_el_reenvio(base_migrada, monkeypatch):
    """SC-002: 20 reenvíos a cuentas existentes y 20 a inexistentes, diferencia media < 100 ms."""
    monkeypatch.setattr(area_cuenta, "ENVIOS_IP_MAX", 1000)
    for i in range(20):
        crear_cuenta(base_migrada, correo=f"existe{i}@example.test", verificada=False)
    with crear_cliente(base_migrada) as c:
        c.post(REENVIAR, json={"correo": "calentamiento@example.test"})

        def medir(correo: str) -> float:
            inicio = time.perf_counter()
            assert c.post(REENVIAR, json={"correo": correo}).status_code == 200
            return time.perf_counter() - inicio

        existentes, inexistentes = [], []
        for i in range(20):
            existentes.append(medir(f"existe{i}@example.test"))
            inexistentes.append(medir(f"nadie{i}@example.test"))
    diferencia = abs(statistics.mean(existentes) - statistics.mean(inexistentes))
    assert diferencia < 0.1, f"{diferencia * 1000:.1f} ms"
