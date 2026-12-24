"""Feature 013 · US3: entrar, ver mi cuenta y salir (FR-009–FR-015, R1, R7, P19)."""

import statistics
import time
from http.cookies import SimpleCookie

from argon2 import PasswordHasher

from tests.conftest import (
    CORREO_CUENTA,
    PASSWORD,
    PASSWORD_CUENTA,
    consultar,
    crear_admin,
    crear_cliente,
    crear_cuenta,
    entrar,
    entrar_cuenta,
    escribir_cuenta,
)

# Feature 025 (R5): así los deja `base_migrada`; el Pasaporte nace cerrado (019).
MODULOS = {
    "registro": "abierto",
    "cuota": "abierto",
    "ventajas": "abierto",
    "pasaporte": "cerrado",
    "entrenamientos": "abierto",
    "articulos": "abierto",
    "asociacion": "abierto",
}
INCORRECTAS = {"error": "Correo o contraseña incorrectos."}
SUSPENDIDA = {
    "error": "Tu cuenta está suspendida. Si crees que es un error, escribe a la organización."
}
DEMASIADOS = {"error": "Demasiados intentos. Espera unos minutos antes de volver a intentarlo."}


def atributos(respuesta, nombre: str) -> dict:
    for cabecera in respuesta.headers.get_list("set-cookie"):
        galleta = SimpleCookie()
        galleta.load(cabecera)
        if nombre in galleta:
            m = galleta[nombre]
            return {
                "httponly": bool(m["httponly"]),
                "samesite": m["samesite"].lower(),
                "path": m["path"],
                "max-age": m["max-age"],
                "secure": bool(m["secure"]),
            }
    raise AssertionError(f"Sin Set-Cookie para {nombre}")


def test_entrar_crea_las_dos_cookies_del_corredor(base_migrada):
    crear_cuenta(base_migrada)
    with crear_cliente(base_migrada, cookie_secure=True) as c:
        r = entrar_cuenta(c, correo="  ANA@example.test ")
    assert r.status_code == 200
    assert r.json() == {"ok": True, "cuenta": {"nombre": "Ana", "verificada": True}}
    dias30 = str(30 * 86400)
    assert atributos(r, "penasagra_socio") == {
        "httponly": True,
        "samesite": "strict",
        "path": "/",
        "max-age": dias30,
        "secure": True,
    }
    assert atributos(r, "penasagra_socio_csrf") == {
        "httponly": False,
        "samesite": "strict",
        "path": "/",
        "max-age": dias30,
        "secure": True,
    }
    [(ultimo,)] = consultar(base_migrada, "SELECT ultimo_acceso_en FROM cuentas")
    assert ultimo is not None
    [(expira,)] = consultar(base_migrada, "SELECT expira_en - creada_en FROM sesiones_cuenta")
    assert expira.days == 30


def test_correo_inexistente_y_contrasena_incorrecta_dan_el_mismo_401(base_migrada):
    crear_cuenta(base_migrada)
    with crear_cliente(base_migrada) as c:
        casos = [
            entrar_cuenta(c, correo="nadie@example.test"),
            entrar_cuenta(c, password="otra contraseña larga"),
            entrar_cuenta(c, password=""),
            entrar_cuenta(c, password="x" * 129),
            entrar_cuenta(c, correo=""),
        ]
    assert {(r.status_code, r.text) for r in casos} == {(401, casos[0].text)}
    assert casos[0].json() == INCORRECTAS
    assert not consultar(base_migrada, "SELECT 1 FROM sesiones_cuenta")


def test_una_cuenta_sin_verificar_entra_y_yo_lo_dice(base_migrada):
    crear_cuenta(base_migrada, verificada=False)
    with crear_cliente(base_migrada) as c:
        r = entrar_cuenta(c)
        assert r.json()["cuenta"] == {"nombre": "Ana", "verificada": False}
        yo = c.get("/api/area/yo").json()
    assert yo["verificada"] is False
    assert yo["puede"] == {"editar_perfil": False, "cambiar_password": False}
    # Feature 014 (US2): el bloque completo del esquema Membresia, sin socio.
    assert yo["membresia"] == {
        "estado": "sin_membresia",
        "numero": None,
        "plan": None,
        "renovacion": None,
        "vigente_hasta": None,
        "caducada_en": None,
        "pago_abierto_id": None,
    }
    assert yo["correo"] == CORREO_CUENTA
    assert "hash_password" not in str(yo) and "token" not in str(yo)


def test_yo_sigue_el_contrato(cliente_cuenta):
    yo = cliente_cuenta.get("/api/area/yo").json()
    assert set(yo) == {
        "id",
        "nombre",
        "apellidos",
        "correo",
        "verificada",
        "perfil",
        "membresia",
        "renovacion",
        "pasaporte",  # feature 019
        "organizador",  # feature 020
        "tiene_pedidos",  # feature 025
        "puede",
    }
    assert set(yo["perfil"]) == {
        "nombre",
        "apellidos",
        "telefono",
        "talla_camiseta",
        "talla_sudadera",
        "acepta_comunicaciones",
        "acepta_comunicaciones_en",
        "visible_en_listados",
        "visible_en_listados_en",
        "version",
    }
    assert yo["perfil"]["telefono"] == "" and yo["perfil"]["version"] == 1
    assert yo["puede"] == {"editar_perfil": True, "cambiar_password": True}


def test_una_cuenta_suspendida_que_acierta_recibe_403_sin_sesion(base_migrada):
    cuenta_id = crear_cuenta(base_migrada, estado="suspendida")
    with crear_cliente(base_migrada) as c:
        r = entrar_cuenta(c)
        assert (r.status_code, r.json()) == (403, SUSPENDIDA)
        assert "penasagra_socio" not in c.cookies
        # Si no acierta, el mensaje es el genérico: no revela que existe ni que está suspendida.
        assert entrar_cuenta(c, password="otra contraseña larga").json() == INCORRECTAS
    assert not consultar(base_migrada, "SELECT 1 FROM sesiones_cuenta")
    [fila] = consultar(base_migrada, "SELECT actor_tipo, actor_id, accion FROM auditoria")
    assert tuple(fila) == ("cuenta", cuenta_id, "cuenta.acceso_suspendida")


def test_el_noveno_fallo_da_429_y_un_acceso_correcto_no_lo_reinicia(base_migrada):
    crear_cuenta(base_migrada)
    with crear_cliente(base_migrada, ip="198.51.100.40") as c:
        for _ in range(7):
            assert entrar_cuenta(c, password="otra contraseña larga").status_code == 401
        assert entrar_cuenta(c).status_code == 200
        assert entrar_cuenta(c, password="otra contraseña larga").status_code == 401
        r = entrar_cuenta(c)
        assert (r.status_code, r.json()) == (429, DEMASIADOS)
        assert int(r.headers["Retry-After"]) > 0


def test_los_fallos_del_corredor_y_del_panel_no_se_mezclan(base_migrada):
    """FR-014: cada ámbito tiene su contador aunque compartan la IP."""
    crear_admin(base_migrada)
    crear_cuenta(base_migrada)
    with crear_cliente(base_migrada, ip="198.51.100.41") as c:
        for _ in range(8):
            entrar_cuenta(c, password="otra contraseña larga")
        assert entrar_cuenta(c).status_code == 429
        assert entrar(c, password=PASSWORD).status_code == 200
    with crear_cliente(base_migrada, ip="198.51.100.42") as c:
        for _ in range(8):
            entrar(c, password="otra-contraseña-mal")
        assert entrar(c, password=PASSWORD).status_code == 429
        assert entrar_cuenta(c).status_code == 200


def test_la_sesion_caduca_a_los_30_dias_aunque_se_use(cliente_cuenta, base_con_cuenta):
    assert cliente_cuenta.get("/api/area/yo").status_code == 200
    consultar(
        base_con_cuenta,
        "UPDATE sesiones_cuenta SET creada_en = now() - interval '31 days', "
        "expira_en = now() - interval '1 day', ultimo_uso_en = now() - interval '1 day'",
    )
    r = cliente_cuenta.get("/api/area/yo")
    assert (r.status_code, r.json()) == (401, {"error": "Sesión no válida o caducada."})
    assert cliente_cuenta.get("/api/area/sesion").json() == {
        "autenticada": False,
        "condiciones_pendientes": True,
        "modulos": MODULOS,
    }


def test_cerrar_sesion_revoca_y_borra_las_cookies(cliente_cuenta, base_con_cuenta):
    sin_csrf = cliente_cuenta.post("/api/area/sesion/cerrar")
    assert sin_csrf.status_code == 403
    r = escribir_cuenta(cliente_cuenta, "POST", "/api/area/sesion/cerrar")
    assert (r.status_code, r.json()) == (200, {"ok": True})
    borradas = " ".join(r.headers.get_list("set-cookie"))
    assert 'penasagra_socio=""' in borradas and 'penasagra_socio_csrf=""' in borradas
    [(revocada,)] = consultar(base_con_cuenta, "SELECT revocada_en FROM sesiones_cuenta")
    assert revocada is not None
    assert cliente_cuenta.get("/api/area/yo").status_code == 401


def test_estado_de_la_sesion_reemite_el_csrf_si_falta(cliente_cuenta):
    r = cliente_cuenta.get("/api/area/sesion")
    assert r.json() == {
        "autenticada": True,
        "cuenta": {"nombre": "Ana", "verificada": True},
        "condiciones_pendientes": True,
        "modulos": MODULOS,
    }
    assert "set-cookie" not in r.headers
    cliente_cuenta.cookies.delete("penasagra_socio_csrf")
    r = cliente_cuenta.get("/api/area/sesion")
    assert "penasagra_socio_csrf=" in r.headers["set-cookie"]
    assert escribir_cuenta(cliente_cuenta, "POST", "/api/area/sesion/cerrar").status_code == 200


def test_un_hash_antiguo_se_recalcula_al_entrar(base_migrada):
    crear_cuenta(base_migrada)
    antiguo = PasswordHasher(time_cost=1, memory_cost=8192, parallelism=1).hash(PASSWORD_CUENTA)
    consultar(base_migrada, "UPDATE cuentas SET hash_password = :h", h=antiguo)
    with crear_cliente(base_migrada) as c:
        assert entrar_cuenta(c).status_code == 200
    [(nuevo,)] = consultar(base_migrada, "SELECT hash_password FROM cuentas")
    assert nuevo != antiguo and nuevo.startswith("$argon2id$")
    with crear_cliente(base_migrada) as c:
        assert entrar_cuenta(c).status_code == 200


def test_tiempos_iguales_con_correo_inexistente_y_contrasena_incorrecta(base_migrada):
    """FR-009: 20 accesos fallidos de cada tipo, diferencia media inferior a 100 ms."""
    crear_cuenta(base_migrada)
    with crear_cliente(base_migrada, area_acceso_max_intentos=1000) as c:
        entrar_cuenta(c, correo="calentamiento@example.test")

        def medir(**credenciales) -> float:
            inicio = time.perf_counter()
            assert entrar_cuenta(c, **credenciales).status_code == 401
            return time.perf_counter() - inicio

        inexistente, incorrecta = [], []
        for i in range(20):
            inexistente.append(medir(correo=f"nadie{i}@example.test"))
            incorrecta.append(medir(password=f"incorrecta-{i}-larga"))
    diferencia = abs(statistics.mean(inexistente) - statistics.mean(incorrecta))
    assert diferencia < 0.1, f"{diferencia * 1000:.1f} ms"
