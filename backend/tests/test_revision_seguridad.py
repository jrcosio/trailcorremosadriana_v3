"""Feature 025 · US3: lo que encontró la revisión de seguridad independiente (T035; SC-003).

Cada prueba reproduce uno de los hallazgos con la API o el servicio de verdad.
"""

import re
import traceback
from types import SimpleNamespace

import pytest
from sqlalchemy import event, text
from sqlalchemy.exc import OperationalError, SQLAlchemyError

from app.api import area_cuenta
from app.api import sesion as sesion_panel
from app.api.deps import ip_cliente
from app.core.db import crear_engine
from app.correo.plantillas import renderizar
from app.services import administradores, cuentas
from tests.conftest import (
    PASSWORD_CUENTA,
    consultar,
    correos_encolados,
    crear_cliente,
    crear_cuenta,
    entrar,
    entrar_cuenta,
    escribir,
    escribir_cuenta,
    token_de,
)
from tests.corredores import en_sesion

VICTIMA = "victima@example.test"
ATACANTE = "atacante@example.test"
NUEVA = "otra frase bastante larga"
VERIFICAR = "/api/area/correo/verificar"
CORREO = "/api/area/yo/correo"
SOLICITAR = "/api/area/password/solicitar"
RESTABLECER = "/api/area/password/restablecer"
REENVIAR = "/api/area/correo/reenviar"
CUENTAS = "/api/area/cuentas"
INVALIDO = {"error": "El enlace no es válido. Pide uno nuevo."}
ENGANOSO = "tu cuenta caduca hoy, entra en malo.example"


def alta(**cambios):
    return {
        "nombre": "Lucía",
        "apellidos": "Gómez",
        "correo": VICTIMA,
        "password": PASSWORD_CUENTA,
        "acepta_condiciones": True,
        **cambios,
    }


def ultimo(url: str, plantilla: str) -> dict:
    return correos_encolados(url, plantilla)[-1]


def correo_de(url: str, cuenta_id: int) -> str:
    return consultar(url, "SELECT correo FROM cuentas WHERE id = :i", i=cuenta_id)[0][0]


def pedir_cambio(c, nuevo: str = ATACANTE) -> str:
    """El atacante, con la contraseña que conoce: el enlace que le llega."""
    r = escribir_cuenta(
        c, "POST", CORREO, json={"correo_nuevo": nuevo, "password": PASSWORD_CUENTA}
    )
    assert r.status_code == 200, r.text
    return token_de(ultimo(c.app.state.settings.database_url, "cambiar_correo"))


@pytest.fixture
def c(base_migrada):
    with crear_cliente(base_migrada, ip="203.0.113.90") as cliente:
        yield cliente


# ── 1. Un enlace pedido antes no sobrevive a una contraseña nueva ────────────────────────────


def test_quien_registro_el_correo_de_otra_persona_no_se_queda_con_su_cuenta(base_migrada, c):
    with crear_cliente(base_migrada, ip="203.0.113.91") as atacante:
        assert atacante.post(CUENTAS, json=alta()).status_code == 201
        assert entrar_cuenta(atacante, VICTIMA).status_code == 200
        enlace = pedir_cambio(atacante)
        # La víctima recupera la cuenta que ya existe con su correo.
        assert c.post(SOLICITAR, json={"correo": VICTIMA}).status_code == 200
        token = token_de(ultimo(base_migrada, "restablecer"))
        assert c.post(RESTABLECER, json={"token": token, "password": NUEVA}).status_code == 200
        r = atacante.post(VERIFICAR, json={"token": enlace})
    assert (r.status_code, r.json()) == (400, INVALIDO)
    assert entrar_cuenta(c, VICTIMA, NUEVA).status_code == 200
    assert entrar_cuenta(c, ATACANTE, NUEVA).status_code == 401


def test_cambiar_la_contrasena_anula_un_cambio_de_correo_pedido_antes(base_migrada, c):
    cuenta = crear_cuenta(base_migrada, VICTIMA)
    with crear_cliente(base_migrada, ip="203.0.113.91") as atacante:
        assert entrar_cuenta(atacante, VICTIMA).status_code == 200
        enlace = pedir_cambio(atacante)
        assert entrar_cuenta(c, VICTIMA).status_code == 200
        datos = {"actual": PASSWORD_CUENTA, "nueva": NUEVA}
        assert escribir_cuenta(c, "POST", "/api/area/yo/password", json=datos).status_code == 200
        r = atacante.post(VERIFICAR, json={"token": enlace})
    assert (r.status_code, r.json()) == (400, INVALIDO)
    assert correo_de(base_migrada, cuenta) == VICTIMA


def test_suspender_anula_los_enlaces_aunque_despues_se_reactive(base_con_admin, c):
    cuenta = crear_cuenta(base_con_admin, VICTIMA)
    assert entrar_cuenta(c, VICTIMA).status_code == 200
    enlace = pedir_cambio(c)
    with crear_cliente(base_con_admin, ip="203.0.113.91") as panel:
        entrar(panel)
        for accion in ("suspender", "reactivar"):
            ficha = panel.get(f"/api/admin/area/cuentas/{cuenta}").json()
            r = escribir(
                panel,
                "POST",
                f"/api/admin/area/cuentas/{cuenta}/{accion}",
                json={"motivo": "Un motivo", "version": ficha["version"]},
            )
            assert r.status_code == 200, r.text
    assert c.post(VERIFICAR, json={"token": enlace}).json() == INVALIDO
    assert correo_de(base_con_admin, cuenta) == VICTIMA


def test_al_cambiar_de_correo_el_buzon_antiguo_ya_no_recupera_la_cuenta(base_migrada, c):
    crear_cuenta(base_migrada, VICTIMA)
    assert c.post(SOLICITAR, json={"correo": VICTIMA}).status_code == 200
    antiguo = token_de(ultimo(base_migrada, "restablecer"))
    assert entrar_cuenta(c, VICTIMA).status_code == 200
    enlace = pedir_cambio(c, "nueva@example.test")
    assert c.post(VERIFICAR, json={"token": enlace}).json() == {"resultado": "correo_cambiado"}
    r = c.post(RESTABLECER, json={"token": antiguo, "password": NUEVA})
    assert (r.status_code, r.json()) == (400, INVALIDO)


# ── 3. La asociación no envía a nadie el texto que escribe un desconocido ────────────────────


def texto_de(fila: dict) -> str:
    mensaje = renderizar(fila["plantilla"], fila["destinatario"], fila["datos"])
    return f"{mensaje.asunto}\n{mensaje.texto}\n{mensaje.html}"


def test_el_nombre_no_llega_a_una_direccion_sin_confirmar(base_migrada, c):
    assert c.post(CUENTAS, json=alta(nombre=ENGANOSO)).status_code == 201
    assert c.post(CUENTAS, json=alta(nombre="Otra")).status_code == 201
    assert c.post(SOLICITAR, json={"correo": VICTIMA}).status_code == 200
    assert entrar_cuenta(c, VICTIMA).status_code == 200
    pedir_cambio(c)
    filas = correos_encolados(base_migrada)
    assert [f["plantilla"] for f in filas] == [
        "verificar_correo",
        "ya_tienes_cuenta",
        "restablecer",
        "cambiar_correo",
    ]
    for fila in filas:
        assert "malo.example" not in texto_de(fila), fila["plantilla"]
        assert "Hola:" in texto_de(fila)


def test_con_el_correo_confirmado_el_saludo_lleva_el_nombre(base_migrada, c):
    crear_cuenta(base_migrada, VICTIMA, nombre="Lucía")
    assert c.post(SOLICITAR, json={"correo": VICTIMA}).status_code == 200
    assert "Hola, Lucía:" in texto_de(ultimo(base_migrada, "restablecer"))


@pytest.mark.parametrize(
    "correo",
    [
        "victima@example.test(1)",
        "x,victima@example.test",
        "x;victima@example.test",
        "<victima@example.test>",
        '"a"@example.test',
        "victima@[127.0.0.1]",
        "a\\b@example.test",
        "victima@example.test\u200b",
        "vic\u0000tima@example.test",
        "victima@example..test",
        "victima@-example.test",
        "victima@example",
        "victima:x@example.test",
    ],
)
def test_un_correo_con_signos_de_cabecera_no_vale(correo):
    with pytest.raises(cuentas.DatoInvalido):
        cuentas.validar_correo(correo)


@pytest.mark.parametrize(
    "correo",
    [
        "ana@example.test",
        "ana.perez+trail@sub.example-uno.test",
        "o'neil_99@example.test",
        "socio@trailpeñasagra.example",
        "iñaki@example.test",
        "a@b.co",
    ],
)
def test_los_correos_de_siempre_siguen_valiendo(correo):
    assert cuentas.validar_correo(f" {correo.upper()} ") == correo


@pytest.mark.parametrize(
    "malo", ["Ana\nEntra en malo.example", "Ana\u202e", "Ana\u0000", "A\u2028b"]
)
def test_un_nombre_con_caracteres_que_no_se_ven_no_vale(c, malo):
    for campo, etiqueta in (("nombre", "nombre"), ("apellidos", "apellidos")):
        r = c.post(CUENTAS, json=alta(**{campo: malo}))
        assert (r.status_code, r.json()) == (400, {"error": f"Revisa el campo «{etiqueta}»."})


def test_registrar_cuenta_en_el_limite_de_la_direccion(base_migrada):
    """Exista o no la cuenta, y desde cualquier conexión: la respuesta no dice cuál de las dos."""
    crear_cuenta(base_migrada, "existe@example.test")
    for correo in ("existe@example.test", "nueva@example.test"):
        estados = []
        for i in range(6):
            with crear_cliente(base_migrada, ip=f"203.0.113.{100 + i}") as otro:
                estados.append(otro.post(CUENTAS, json=alta(correo=correo)).status_code)
        assert estados == [201] * 5 + [429], correo


# ── 4. Un fallo de la base no escribe los datos ──────────────────────────────────────────────

ENLACE = "https://example.test/recuperar?token=secreto-de-un-solo-uso"


@pytest.mark.parametrize(
    ("sql", "motivo"),
    [
        # Repetida: PostgreSQL añade «Key (correo)=(…) already exists».
        (
            "INSERT INTO cuentas (correo, hash_password, nombre, apellidos, condiciones_version) "
            "VALUES (:d, :e, 'x', 'x', 'x')",
            "cuentas_correo",
        ),
        # Una fila que no cumple una regla: añade la fila entera.
        (
            "INSERT INTO correos (destinatario, plantilla, datos, estado) "
            "VALUES (:d, 'restablecer', jsonb_build_object('enlace', CAST(:e AS text)), 'x')",
            "ck_correos",
        ),
        ("SELECT CAST(:d AS text) || CAST(:e AS text) FROM no_existe", "no_existe"),
    ],
)
def test_el_error_de_la_base_dice_el_motivo_sin_los_datos(base_migrada, sql, motivo):
    crear_cuenta(base_migrada, VICTIMA)
    engine = crear_engine(base_migrada)
    try:
        with pytest.raises(SQLAlchemyError) as error, engine.begin() as con:
            con.execute(text(sql), {"d": VICTIMA, "e": ENLACE})
    finally:
        engine.dispose()
    escrito = "".join(traceback.format_exception(error.value))
    assert motivo in escrito
    assert VICTIMA not in escrito and "secreto-de-un-solo-uso" not in escrito


def test_un_caracter_nulo_es_un_dato_que_revisar(c):
    """Antes era un 500 que cualquiera podía provocar."""
    r = c.post("/api/area/sesion", json={"correo": "a\u0000b@example.test", "password": "x" * 12})
    assert r.status_code == 400
    assert r.json() == {"error": "Revisa los datos: hay algún carácter que no se puede guardar."}


# ── 5. El tiempo de respuesta no dice si existe la cuenta ────────────────────────────────────


@pytest.mark.parametrize("ruta", [SOLICITAR, REENVIAR])
def test_se_responde_antes_de_mirar_si_existe(base_migrada, ruta):
    """Las mismas consultas hasta responder, con cuenta y sin ella; el correo se encola después."""
    crear_cuenta(base_migrada, VICTIMA, verificada=ruta == SOLICITAR)
    antes_de_responder, consultas = [], []
    with crear_cliente(base_migrada, ip="203.0.113.92") as c:
        event.listen(
            c.app.state.engine,
            "before_cursor_execute",
            lambda _con, _cur, sql, *_: consultas.append(sql),
        )
        original = c.app.router.__class__.__call__

        async def al_responder(self, scope, receive, send):
            async def enviar(mensaje):
                if mensaje["type"] == "http.response.body":
                    antes_de_responder.append(list(consultas))
                await send(mensaje)

            await original(self, scope, receive, enviar)

        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(c.app.router.__class__, "__call__", al_responder)
            for correo in ("nadie@example.test", VICTIMA):
                consultas.clear()
                assert c.post(ruta, json={"correo": correo}).status_code == 200
    sin_cuenta, con_cuenta = antes_de_responder
    assert sin_cuenta == con_cuenta
    assert len(sin_cuenta) >= 4  # cuenta los intentos antes de responder
    assert not any("FROM cuentas" in sql for sql in sin_cuenta)
    assert len(correos_encolados(base_migrada)) == 1


@pytest.mark.parametrize("fallos", [2, 4])
def test_un_corte_de_la_base_despues_de_responder_no_pierde_el_enlace(
    base_migrada, monkeypatch, caplog, fallos
):
    """Ya se ha dicho que el correo va de camino: se espera a que la base vuelva."""
    crear_cuenta(base_migrada, VICTIMA)
    esperas, buena, quedan = [], cuentas.buscar_por_correo, [None] * fallos

    def con_cortes(db, correo):
        if quedan:
            quedan.pop()
            raise OperationalError("SELECT 1", {"correo": correo}, Exception(correo))
        return buena(db, correo)

    monkeypatch.setattr(cuentas, "buscar_por_correo", con_cortes)
    monkeypatch.setattr(area_cuenta.time, "sleep", esperas.append)
    monkeypatch.setattr(area_cuenta.registro, "disabled", False)  # lo apaga Alembic al migrar
    with crear_cliente(base_migrada, ip="203.0.113.93") as c:
        assert c.post(SOLICITAR, json={"correo": VICTIMA}).status_code == 200
    enlaces = correos_encolados(base_migrada, "restablecer")
    if fallos == 2:
        assert (len(enlaces), esperas) == (1, [1, 5])
        assert "no se ha podido encolar" not in caplog.text
    else:
        assert (len(enlaces), esperas) == (0, [1, 5, 15])
        assert "no se ha podido encolar (OperationalError)" in caplog.text
        assert VICTIMA not in caplog.text


# ── Los límites, por red en IPv6 ─────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("direccion", "clave"),
    [
        ("203.0.113.7", "203.0.113.7"),
        ("::ffff:203.0.113.7", "203.0.113.7"),
        ("2001:db8:1:2:aaaa::1", "2001:db8:1:2::/64"),
        ("2001:db8:1:2:bbbb::9", "2001:db8:1:2::/64"),
        ("2001:db8:1:3::1", "2001:db8:1:3::/64"),
        ("testclient", "testclient"),
    ],
)
def test_en_ipv6_se_cuenta_la_red(direccion, clave):
    assert ip_cliente(SimpleNamespace(client=SimpleNamespace(host=direccion))) == clave


# ── 6. Restaurar una copia no devuelve los enlaces ya usados ─────────────────────────────────


def test_restaurar_anula_los_enlaces_que_dan_acceso(base_migrada):
    from datetime import UTC, datetime

    from app.services import restauracion

    cuenta = crear_cuenta(base_migrada, VICTIMA)
    for proposito in ("restablecer", "cambiar_correo", "verificar_correo", "invitacion"):
        en_sesion(
            base_migrada,
            lambda db, p=proposito: cuentas.emitir_token(
                db,
                db.get(cuentas.Cuenta, cuenta),
                p,
                dato=ATACANTE if p == "cambiar_correo" else None,
            ),
        )
    en_sesion(base_migrada, lambda db: restauracion._cerrar_sesiones(db, datetime.now(UTC)))
    quedan = consultar(base_migrada, "SELECT proposito FROM tokens_cuenta ORDER BY 1")
    assert [f[0] for f in quedan] == ["invitacion", "verificar_correo"]


# ── 7. Exportaciones: cada una deja rastro y ninguna abre una fórmula (FR-016) ───────────────


def test_las_exportaciones_son_las_que_tienen_su_prueba():
    """Una descarga nueva del panel falla aquí hasta que se audite y se pruebe como estas.

    Rastro y celdas que empezarían una fórmula: `test_admin_socios`, `test_admin_pagos` y
    `test_articulos_cierre`. La copia de los datos propios: `test_mis_datos`.
    """
    from app.main import app

    rutas = {
        ruta for ruta in app.openapi()["paths"] if re.search(r"exportar|descargar|/datos$", ruta)
    }
    assert rutas == {
        "/api/admin/area/socios/exportar",
        "/api/admin/area/pagos/exportar",
        "/api/admin/area/campanas/{campana_id}/exportar",
        "/api/area/yo/datos",
    }


# ── 8. La contraseña que se cambia mientras se comprueba (revisión de los cambios de la rama) ──


def _mientras_se_comprueba(monkeypatch, modulo, accion):
    """Hace `accion` en otra transacción justo después de dar por buena la contraseña antigua."""
    buena, hecho = modulo.verificar_password, []

    def comprobar(guardada, password):
        r = buena(guardada, password)
        if r and not hecho:
            hecho.append(True)
            accion()
        return r

    monkeypatch.setattr(modulo, "verificar_password", comprobar)


def test_no_se_entra_con_la_contrasena_que_se_acaba_de_cambiar(base_migrada, c, monkeypatch):
    cuenta = crear_cuenta(base_migrada, VICTIMA)

    def recuperar(db):
        token, _ = cuentas.emitir_token(db, db.get(cuentas.Cuenta, cuenta), "restablecer")
        cuentas.restablecer_password(db, c.app.state.settings, token, NUEVA)

    _mientras_se_comprueba(monkeypatch, cuentas, lambda: en_sesion(base_migrada, recuperar))
    assert entrar_cuenta(c, VICTIMA).status_code == 401
    abiertas = "SELECT count(*) FROM sesiones_cuenta WHERE revocada_en IS NULL"
    assert consultar(base_migrada, abiertas)[0][0] == 0
    assert entrar_cuenta(c, VICTIMA, NUEVA).status_code == 200


def test_dos_accesos_a_la_vez_que_recalculan_la_misma_entran(base_migrada, c, monkeypatch):
    cuenta = crear_cuenta(base_migrada, VICTIMA)

    def recalcular(db):
        db.get(cuentas.Cuenta, cuenta).hash_password = cuentas.hash_password(PASSWORD_CUENTA)

    _mientras_se_comprueba(monkeypatch, cuentas, lambda: en_sesion(base_migrada, recalcular))
    assert entrar_cuenta(c, VICTIMA).status_code == 200


@pytest.mark.parametrize("orden", ["restablecer", "desactivar"])
def test_en_el_panel_tampoco(base_con_admin, monkeypatch, orden):
    def accion():
        def hacer(db):
            if orden == "desactivar":
                administradores.desactivar(db, "admin")
            else:
                administradores.restablecer_password(db, "admin", NUEVA)

        en_sesion(base_con_admin, hacer)

    _mientras_se_comprueba(monkeypatch, sesion_panel, accion)
    with crear_cliente(base_con_admin) as cliente:
        assert entrar(cliente).status_code == 401
        abiertas = "SELECT count(*) FROM sesiones WHERE revocada_en IS NULL"
        assert consultar(base_con_admin, abiertas)[0][0] == 0
        assert entrar(cliente, password=NUEVA).status_code == (
            401 if orden == "desactivar" else 200
        )
