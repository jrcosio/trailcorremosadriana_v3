"""Feature 013 · Enlaces de un solo uso (R5): verificación y reenvío (US2, FR-007–FR-009,
SC-002) y recuperación de la contraseña (US4, R8). El cambio de correo (US6) amplía este archivo.
"""

import statistics
import time

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api import area_cuenta
from app.services import sesiones_cuenta
from tests.conftest import (
    CORREO_CUENTA,
    consultar,
    correos_encolados,
    crear_cliente,
    crear_cuenta,
    entrar_cuenta,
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


# --- US4 (T057): recuperar la contraseña (R8, FR-016–FR-018) ---------------------------------

SOLICITAR = "/api/area/password/solicitar"
RESTABLECER = "/api/area/password/restablecer"
RECUPERAR = {
    "ok": True,
    "mensaje": "Si hay una cuenta con esa dirección, te hemos enviado un enlace para elegir una "
    "contraseña nueva.",
}
NUEVA = "otra frase nueva y larga"


def token_restablecer(url: str) -> str:
    return token_de(correos_encolados(url, "restablecer")[-1])


def solicitar(c, correo: str = CORREO_CUENTA):
    return c.post(SOLICITAR, json={"correo": correo})


@pytest.mark.parametrize("estado", ["activa", "suspendida", "baja", None])
def test_la_peticion_responde_igual_y_solo_la_cuenta_activa_recibe(base_migrada, estado):
    if estado:
        crear_cuenta(base_migrada, estado=estado)
    with crear_cliente(base_migrada) as c:
        r = solicitar(c, "  ANA@example.test ")
    assert (r.status_code, r.json()) == (200, RECUPERAR)
    enviados = correos_encolados(base_migrada, "restablecer")
    assert len(enviados) == (1 if estado == "activa" else 0)
    if enviados:
        assert enviados[0]["destinatario"] == CORREO_CUENTA
        assert "/area-penasagra/recuperar?token=" in enviados[0]["datos"]["enlace"]
        [(horas,)] = consultar(
            base_migrada,
            "SELECT extract(epoch FROM expira_en - creado_en) / 3600 FROM tokens_cuenta "
            "WHERE proposito = 'restablecer'",
        )
        assert round(float(horas), 2) == 1


def test_restablecer_cambia_la_contrasena_y_cierra_todas_las_sesiones(base_migrada):
    cuenta_id = crear_cuenta(base_migrada, verificada=False)
    with crear_cliente(base_migrada) as otro, crear_cliente(base_migrada, ip="198.51.100.50") as c:
        assert entrar_cuenta(otro).status_code == 200
        assert entrar_cuenta(c).status_code == 200
        solicitar(c)
        token = token_restablecer(base_migrada)
        r = c.post(RESTABLECER, json={"token": token, "password": NUEVA})
        assert (r.status_code, r.json()) == (200, {"ok": True})
        # Las dos sesiones abiertas antes dejan de valer, también la del navegador que cambia.
        assert otro.get("/api/area/yo").status_code == 401
        assert c.get("/api/area/yo").status_code == 401
        assert entrar_cuenta(c).status_code == 401
        assert entrar_cuenta(c, password=NUEVA).status_code == 200
        # El enlace no se puede volver a usar.
        r = c.post(RESTABLECER, json={"token": token, "password": "una tercera frase larga"})
        assert (r.status_code, r.json()) == (400, {"error": USADO})
    assert verificada(base_migrada, CORREO_CUENTA)
    [(cambiada,)] = consultar(base_migrada, "SELECT password_cambiada_en FROM cuentas")
    assert cambiada is not None
    [aviso] = correos_encolados(base_migrada, "password_cambiada")
    assert aviso["destinatario"] == CORREO_CUENTA and aviso["cuenta_id"] == cuenta_id
    acciones = [f.accion for f in consultar(base_migrada, "SELECT accion FROM auditoria")]
    assert acciones == ["cuenta.password_restablecida"]


def test_un_enlace_caducado_no_cambia_nada(base_migrada):
    crear_cuenta(base_migrada)
    with crear_cliente(base_migrada) as c:
        solicitar(c)
        token = token_restablecer(base_migrada)
        consultar(base_migrada, "UPDATE tokens_cuenta SET expira_en = now() - interval '1 second'")
        r = c.post(RESTABLECER, json={"token": token, "password": NUEVA})
        assert (r.status_code, r.json()) == (400, {"error": CADUCADO})
        assert entrar_cuenta(c).status_code == 200
    assert not correos_encolados(base_migrada, "password_cambiada")


def test_con_dos_peticiones_solo_vale_el_ultimo_enlace(base_migrada):
    crear_cuenta(base_migrada)
    with crear_cliente(base_migrada) as c:
        solicitar(c)
        primero = token_restablecer(base_migrada)
        solicitar(c)
        segundo = token_restablecer(base_migrada)
        r = c.post(RESTABLECER, json={"token": primero, "password": NUEVA})
        assert (r.status_code, r.json()) == (400, {"error": INVALIDO})
        assert c.post(RESTABLECER, json={"token": segundo, "password": NUEVA}).status_code == 200


@pytest.mark.parametrize(
    ("password", "mensaje"),
    [
        ("corta", "La contraseña debe tener al menos 10 caracteres."),
        ("x" * 129, "La contraseña no puede superar 128 caracteres."),
        (CORREO_CUENTA.upper(), "La contraseña no puede ser igual al correo."),
    ],
)
def test_la_contrasena_nueva_cumple_p20_sin_gastar_el_enlace(base_migrada, password, mensaje):
    crear_cuenta(base_migrada)
    with crear_cliente(base_migrada) as c:
        solicitar(c)
        token = token_restablecer(base_migrada)
        r = c.post(RESTABLECER, json={"token": token, "password": password})
        assert (r.status_code, r.json()) == (400, {"error": mensaje})
        # El enlace sigue sirviendo para un segundo intento con una contraseña válida.
        assert c.post(RESTABLECER, json={"token": token, "password": NUEVA}).status_code == 200


def test_el_enlace_es_de_la_cuenta_aunque_cambie_su_correo(base_migrada):
    crear_cuenta(base_migrada)
    with crear_cliente(base_migrada) as c:
        solicitar(c)
        token = token_restablecer(base_migrada)
        consultar(base_migrada, "UPDATE cuentas SET correo = 'ana.nueva@example.test'")
        assert c.post(RESTABLECER, json={"token": token, "password": NUEVA}).status_code == 200
        assert entrar_cuenta(c, correo="ana.nueva@example.test", password=NUEVA).status_code == 200


@pytest.mark.parametrize("estado", ["suspendida", "baja"])
def test_el_enlace_no_sirve_si_la_cuenta_deja_de_estar_activa(base_migrada, estado):
    crear_cuenta(base_migrada)
    with crear_cliente(base_migrada) as c:
        solicitar(c)
        token = token_restablecer(base_migrada)
        consultar(
            base_migrada,
            "UPDATE cuentas SET estado = :e, suspendida_en = "
            "CASE WHEN CAST(:e AS varchar) = 'suspendida' THEN now() END",
            e=estado,
        )
        r = c.post(RESTABLECER, json={"token": token, "password": NUEVA})
    assert (r.status_code, r.json()) == (400, {"error": INVALIDO})


def test_la_peticion_exige_un_correo_valido_y_comparte_los_limites_de_envio(base_migrada):
    with crear_cliente(base_migrada, ip="198.51.100.51") as c:
        r = solicitar(c, "no-es-un-correo")
        assert (r.status_code, r.json()) == (400, {"error": "Revisa el campo «correo»."})
        for _ in range(3):
            assert c.post(REENVIAR, json={"correo": "mismo@example.test"}).status_code == 200
        for _ in range(2):
            assert solicitar(c, "mismo@example.test").status_code == 200
        r = solicitar(c, "mismo@example.test")
        assert r.status_code == 429 and int(r.headers["Retry-After"]) > 0


def test_los_enlaces_no_validos_cuentan_en_el_limite_de_verificacion(base_migrada):
    with crear_cliente(base_migrada, ip="198.51.100.52") as c:
        for _ in range(15):
            assert c.post(VERIFICAR, json={"token": "x" * 43}).status_code == 400
        for _ in range(15):
            r = c.post(RESTABLECER, json={"token": "x" * 43, "password": NUEVA})
            assert r.status_code == 400
        r = c.post(RESTABLECER, json={"token": "x" * 43, "password": NUEVA})
        assert r.status_code == 429


def test_tiempos_iguales_en_la_peticion(base_migrada, monkeypatch):
    """SC-002: 20 peticiones a cuentas existentes y 20 a inexistentes, diferencia media < 100 ms."""
    monkeypatch.setattr(area_cuenta, "ENVIOS_IP_MAX", 1000)
    for i in range(20):
        crear_cuenta(base_migrada, correo=f"existe{i}@example.test")
    with crear_cliente(base_migrada) as c:
        solicitar(c, "calentamiento@example.test")

        def medir(correo: str) -> float:
            inicio = time.perf_counter()
            assert solicitar(c, correo).status_code == 200
            return time.perf_counter() - inicio

        existentes, inexistentes = [], []
        for i in range(20):
            existentes.append(medir(f"existe{i}@example.test"))
            inexistentes.append(medir(f"nadie{i}@example.test"))
    diferencia = abs(statistics.mean(existentes) - statistics.mean(inexistentes))
    assert diferencia < 0.1, f"{diferencia * 1000:.1f} ms"
