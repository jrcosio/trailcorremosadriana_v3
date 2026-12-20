"""Feature 013 · US1: crear una cuenta gratuita (FR-001–FR-006, R4, R23, SC-002)."""

import statistics
import threading
import time
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.seguridad import huella
from app.services import cuentas
from tests.conftest import (
    ORIGEN,
    PASSWORD,
    consultar,
    correos_encolados,
    crear_admin,
    crear_cliente,
    crear_cuenta,
    entrar,
    token_de,
)

RUTA = "/api/area/cuentas"
MENSAJE = "Revisa tu correo: te hemos enviado un enlace para confirmar la dirección."
DEMASIADOS = "Demasiados intentos. Espera unos minutos antes de volver a intentarlo."


def alta(**cambios) -> dict:
    datos = {
        "nombre": "Lucía",
        "apellidos": "Gómez Peñasagra",
        "correo": "lucia@example.test",
        "password": "una frase bastante larga",
        "acepta_condiciones": True,
    }
    return {**datos, **cambios}


def cuentas_con(url: str, correo: str):
    return consultar(
        url,
        "SELECT id, correo, nombre, apellidos, hash_password, correo_verificado_en, "
        "condiciones_version, acepta_comunicaciones, visible_en_listados, estado "
        "FROM cuentas WHERE correo = :correo",
        correo=correo,
    )


def test_alta_crea_cuenta_sin_verificar_y_encola_el_enlace(base_migrada):
    with crear_cliente(base_migrada) as c:
        r = c.post(RUTA, json=alta(correo="  Lucia@Example.TEST ", nombre="  Lucía "))
    assert r.status_code == 201, r.text
    assert r.json() == {"ok": True, "mensaje": MENSAJE}
    [cuenta] = cuentas_con(base_migrada, "lucia@example.test")
    assert cuenta.nombre == "Lucía"
    assert cuenta.correo_verificado_en is None
    assert cuenta.condiciones_version == "pendiente"
    assert cuenta.acepta_comunicaciones is False and cuenta.visible_en_listados is False
    assert cuenta.hash_password.startswith("$argon2id$")
    [fila] = correos_encolados(base_migrada, "verificar_correo")
    assert fila["destinatario"] == "lucia@example.test" and fila["cuenta_id"] == cuenta.id
    assert fila["datos"]["enlace"].startswith(f"{ORIGEN}/area-penasagra/verificacion?token=")
    token = token_de(fila)
    [enlace] = consultar(
        base_migrada,
        "SELECT proposito, expira_en, usado_en FROM tokens_cuenta WHERE token_hash = :h",
        h=huella(token),
    )
    assert enlace.proposito == "verificar_correo" and enlace.usado_en is None
    vigencia = enlace.expira_en - datetime.now(UTC)
    assert timedelta(hours=47, minutes=59) < vigencia <= timedelta(hours=48)
    # La base guarda la huella, nunca el token.
    assert not consultar(base_migrada, "SELECT 1 FROM tokens_cuenta WHERE token_hash = :t", t=token)
    [accion] = consultar(base_migrada, "SELECT actor_tipo, accion, entidad_id FROM auditoria")
    assert tuple(accion) == ("cuenta", "cuenta.creada", str(cuenta.id))


def test_condiciones_con_version_configurada(base_migrada):
    with crear_cliente(base_migrada, condiciones_version="2027-01") as c:
        assert c.post(RUTA, json=alta()).status_code == 201
    [cuenta] = cuentas_con(base_migrada, "lucia@example.test")
    assert cuenta.condiciones_version == "2027-01"


def test_correo_existente_responde_igual_y_avisa_sin_cambiar_nada(base_migrada):
    cuenta_id = crear_cuenta(base_migrada, correo="lucia@example.test")
    [antes] = cuentas_con(base_migrada, "lucia@example.test")
    with crear_cliente(base_migrada) as c:
        r = c.post(RUTA, json=alta(correo="LUCIA@example.test", nombre="Otra"))
    assert r.status_code == 201
    assert r.json() == {"ok": True, "mensaje": MENSAJE}
    [despues] = cuentas_con(base_migrada, "lucia@example.test")
    assert despues.hash_password == antes.hash_password and despues.nombre == antes.nombre
    assert not correos_encolados(base_migrada, "verificar_correo")
    [aviso] = correos_encolados(base_migrada, "ya_tienes_cuenta")
    assert aviso["cuenta_id"] == cuenta_id
    assert aviso["datos"]["acceso"] == f"{ORIGEN}/area-penasagra/acceso"
    assert aviso["datos"]["recuperar"] == f"{ORIGEN}/area-penasagra/recuperar"
    assert not consultar(base_migrada, "SELECT 1 FROM auditoria")


@pytest.mark.parametrize(
    ("cambios", "mensaje"),
    [
        ({"password": "a" * 9}, "La contraseña debe tener al menos 10 caracteres."),
        ({"password": "a" * 129}, "La contraseña no puede superar 128 caracteres."),
        ({"password": " Lucia@Example.test"}, "La contraseña no puede ser igual al correo."),
        ({"acepta_condiciones": False}, "Debes aceptar las condiciones del área."),
        ({"correo": "lucia@example"}, "Revisa el campo «correo»."),
        ({"nombre": "   "}, "Revisa el campo «nombre»."),
        ({"apellidos": "A" * 121}, "Revisa el campo «apellidos»."),
        ({"password": "a" * 1025}, "Revisa el campo «contraseña»."),
        ({"acepta_condiciones": None}, "Revisa el campo «aceptación de las condiciones»."),
    ],
)
def test_validacion_400_con_el_campo(base_migrada, cambios, mensaje):
    with crear_cliente(base_migrada) as c:
        r = c.post(RUTA, json=alta(**cambios))
    assert r.status_code == 400
    assert r.json() == {"error": mensaje}
    assert not consultar(base_migrada, "SELECT 1 FROM cuentas")
    assert not correos_encolados(base_migrada)


def test_sin_origin_403_y_area_apagada_404(base_migrada):
    with crear_cliente(base_migrada) as c:
        r = c.post(RUTA, json=alta(), headers={"Origin": "https://otra-web.example"})
        assert r.status_code == 403
    with crear_cliente(base_migrada, area_activa="no") as c:
        r = c.post(RUTA, json=alta())
        assert (r.status_code, r.json()) == (404, {"error": "No encontrado."})
    assert not consultar(base_migrada, "SELECT 1 FROM cuentas")


def test_undecimo_intento_desde_la_misma_ip_429(base_migrada):
    with crear_cliente(base_migrada, ip="198.51.100.7") as c:
        for i in range(10):
            # Los intentos no válidos también cuentan (R23).
            datos = alta(correo=f"persona{i}@example.test", password="corta" if i % 2 else None)
            if datos["password"] is None:
                datos["password"] = "una frase bastante larga"
            assert c.post(RUTA, json=datos).status_code in (201, 400)
        r = c.post(RUTA, json=alta(correo="once@example.test"))
    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) > 0
    assert r.json() == {"error": DEMASIADOS}
    assert not cuentas_con(base_migrada, "once@example.test")
    # Otra IP no está afectada.
    with crear_cliente(base_migrada, ip="198.51.100.8") as c:
        assert c.post(RUTA, json=alta(correo="once@example.test")).status_code == 201


def test_acceso_del_panel_no_borra_antes_de_tiempo_el_limite_del_area(base_migrada):
    crear_admin(base_migrada)
    with crear_cliente(base_migrada, ip="198.51.100.9", area_registro_max=2) as c:
        for i in range(2):
            assert c.post(RUTA, json=alta(correo=f"p{i}@example.test")).status_code == 201
        # El contador tiene 20 minutos: fuera de la ventana del panel (15), dentro de la del área.
        consultar(base_migrada, "UPDATE limites_login SET inicio = now() - interval '20 minutes'")
        with crear_cliente(base_migrada, ip="198.51.100.10") as admin:
            assert entrar(admin, password=PASSWORD).status_code == 200
        assert c.post(RUTA, json=alta(correo="p2@example.test")).status_code == 429


def test_la_cuenta_de_corredor_no_entra_en_el_panel(base_migrada):
    with crear_cliente(base_migrada) as c:
        assert c.post(RUTA, json=alta()).status_code == 201
        credenciales = {"username": "lucia@example.test", "password": alta()["password"]}
        r = c.post("/api/login", json=credenciales)
    assert r.status_code == 401
    assert not consultar(base_migrada, "SELECT 1 FROM administradores")


def test_dos_registros_simultaneos_con_el_mismo_correo_crean_una_cuenta(base_migrada):
    """La carrera la resuelve el índice único: la segunda petición se trata como correo ocupado."""
    s = Settings(database_url=base_migrada, public_origin=ORIGEN, area_activa="si")
    datos = cuentas.Registro(**alta(nombre="Lucía", apellidos="Gómez"))
    engine = create_engine(base_migrada)
    primera_insertada = threading.Event()
    resultados: dict[str, object] = {}

    def primera() -> None:
        with Session(engine) as db:
            resultados["primera"] = cuentas.registrar(db, s, datos)
            primera_insertada.set()
            time.sleep(0.5)  # la segunda queda esperando al índice único
            db.commit()

    def segunda() -> None:
        primera_insertada.wait(5)
        with Session(engine) as db:
            resultados["segunda"] = cuentas.registrar(db, s, datos)
            db.commit()

    hilos = [threading.Thread(target=primera), threading.Thread(target=segunda)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join(10)
    engine.dispose()
    assert resultados == {"primera": True, "segunda": False}
    assert len(cuentas_con(base_migrada, "lucia@example.test")) == 1
    assert len(correos_encolados(base_migrada, "verificar_correo")) == 1
    assert len(correos_encolados(base_migrada, "ya_tienes_cuenta")) == 1


def test_tiempos_iguales_con_correo_nuevo_y_existente(base_migrada):
    """SC-002: 20 altas nuevas y 20 con correo existente, diferencia media inferior a 100 ms."""
    for i in range(20):
        crear_cuenta(base_migrada, correo=f"existe{i}@example.test")
    with crear_cliente(base_migrada, area_registro_max=1000) as c:
        c.post(RUTA, json=alta(correo="calentamiento@example.test"))

        def medir(correo: str) -> float:
            inicio = time.perf_counter()
            r = c.post(RUTA, json=alta(correo=correo))
            assert r.status_code == 201
            return time.perf_counter() - inicio

        nuevas, existentes = [], []
        for i in range(20):
            nuevas.append(medir(f"nueva{i}@example.test"))
            existentes.append(medir(f"existe{i}@example.test"))
    diferencia = abs(statistics.mean(nuevas) - statistics.mean(existentes))
    assert diferencia < 0.1, f"{diferencia * 1000:.1f} ms"
