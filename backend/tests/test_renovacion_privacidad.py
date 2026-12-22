"""Feature 016 · Aislamiento y privacidad de la renovación (T063; FR-051 a FR-054, SC-011).

Las rutas nuevas exigen su sesión, su CSRF y su Origin, y no existen con el área apagada. Un
recorrido completo (alta, cobro fallido, reembolso, disputa, desactivación y conciliación) no deja
claves, correos ni nombres en los registros, los metadatos ni la auditoría, y a la persona no le
llega ningún identificador de Stripe.
"""

import logging
import re

import pytest

from app.pagos.pasarela import OperacionRechazada, PasarelaCaida
from app.services import conciliacion
from tests.automatica import CHECKOUT, MEMBRESIA, PORTAL, RENOVACION, Caso, ajustes
from tests.conftest import (
    CORREO_CUENTA,
    cliente_pagos,
    crear_admin,
    entrar,
    escribir,
)
from tests.pasarela_simulada import CLAVE_PRUEBAS, SECRETO_AVISOS_PRUEBAS

DESCARTAR = f"{RENOVACION}/descartar"
RUTAS_CORREDOR = (RENOVACION, DESCARTAR, PORTAL)
SIN_SESION = {"error": "Sesión no válida o caducada."}
IDENTIFICADORES = re.compile(r"\b(?:sub|cus|in|pi|ch|price|evt|dp|re|cs)_[A-Za-z0-9]")


@pytest.fixture
def admin(caso: Caso):
    crear_admin(caso.base)
    with cliente_pagos(caso.base, caso.pasarela, ip="203.0.113.80") as c:
        assert entrar(c).status_code == 200
        yield c


def _resincronizar(caso: Caso) -> str:
    return f"/api/admin/area/socios/{caso.socio()['id']}/resincronizar"


# ── Aislamiento (FR-051, FR-054) ─────────────────────────────────────────────────────────


def test_sin_sesion_o_con_la_del_panel_no_se_entra(caso: Caso, admin):
    caso.activar()
    antes = caso.suscripcion()
    with cliente_pagos(caso.base, caso.pasarela, ip="203.0.113.81") as anonimo:
        for ruta in RUTAS_CORREDOR:
            assert anonimo.post(ruta, json={}).status_code in (401, 403), ruta
        r = anonimo.post(_resincronizar(caso), json={})
        assert r.status_code in (401, 403)
    # La cookie del panel, también copiada en la del corredor, no abre las rutas de la persona.
    admin.cookies.set("penasagra_socio", admin.cookies["penasagra_admin"])
    for ruta in RUTAS_CORREDOR:
        r = escribir(admin, "POST", ruta, json={"modo": "manual", "version": antes["version"]})
        assert (r.status_code, r.json()) == (401, SIN_SESION), ruta
    # Ni la de la persona la del panel.
    caso.persona.cookies.set("penasagra_admin", caso.persona.cookies["penasagra_socio"])
    r = caso.post(_resincronizar(caso))
    assert (r.status_code, r.json()) == (401, SIN_SESION)
    assert caso.suscripcion() == antes


@pytest.mark.parametrize("cabeceras", [{"X-CSRF-Token": "otro"}, {"Origin": "https://otro.test"}])
def test_sin_csrf_o_desde_otro_origen_da_403(caso: Caso, admin, cabeceras):
    caso.activar()
    antes, llamadas = caso.suscripcion(), len(caso.pasarela.llamadas)
    for ruta in RUTAS_CORREDOR:
        r = caso.persona.post(
            ruta,
            json={"modo": "manual", "version": antes["version"]},
            headers={"X-CSRF-Token": caso.persona.cookies["penasagra_socio_csrf"], **cabeceras},
        )
        assert r.status_code == 403, ruta
    r = escribir(admin, "POST", _resincronizar(caso), json={}, headers=cabeceras)
    assert r.status_code == 403
    assert (caso.suscripcion(), len(caso.pasarela.llamadas)) == (antes, llamadas)


def test_con_el_area_apagada_las_rutas_nuevas_no_existen(caso: Caso, admin):
    caso.activar()
    with cliente_pagos(caso.base, caso.pasarela, ip="203.0.113.82", area_activa="no") as c:
        assert entrar(c).status_code == 200
        for ruta in (*RUTAS_CORREDOR, _resincronizar(caso)):
            r = escribir(c, "POST", ruta, json={})
            assert (r.status_code, r.json()) == (404, {"error": "No encontrado."}), ruta


def test_el_contenido_publico_no_dice_nada_de_renovaciones(caso: Caso, admin):
    antes = admin.get("/api/content").json(), admin.get("/api/content?admin=1").json()
    sus = caso.activar()
    caso.renovar(sus, pagada=False)
    assert (
        admin.get("/api/content").json(),
        admin.get("/api/content?admin=1").json(),
    ) == antes


# ── Privacidad (FR-051, FR-052, FR-053, SC-011) ──────────────────────────────────────────


def test_a_la_persona_no_le_llega_ningun_identificador_de_stripe(caso: Caso):
    respuestas = []

    def leer() -> None:
        respuestas.append(caso.persona.get(MEMBRESIA).text)
        pagos = caso.persona.get("/api/area/yo/pagos")
        respuestas.append(pagos.text)
        for pago in caso.pagos():
            respuestas.append(caso.persona.get(f"/api/area/yo/pagos/{pago['id']}").text)
        respuestas.append(caso.persona.get("/api/area/yo").text)

    # La única excepción es la dirección a la que se le lleva.
    contratada = caso.contratar().json()
    assert contratada.pop("checkout_url").startswith("https://checkout.stripe.com/")
    respuestas.append(str(contratada))
    r = caso.post(f"/api/area/yo/pagos/{contratada['pago_id']}/anular")
    assert r.status_code == 200, r.text
    respuestas.append(r.text)
    sus = caso.activar()
    leer()
    caso.renovar(sus, pagada=False)
    leer()
    respuestas.append(caso.cambiar("manual").text)
    leer()
    portal = caso.post(PORTAL).json()
    assert list(portal) == ["portal_url"]
    texto = "\n".join(respuestas)
    # El recibo es una página de Stripe que la persona abre: tampoco es un identificador nuestro.
    texto = re.sub(r"https://(?:pay|invoice|checkout)\.stripe\.com/[^\"' ]*", "", texto)
    assert not IDENTIFICADORES.findall(texto), IDENTIFICADORES.findall(texto)


def test_un_recorrido_completo_no_deja_claves_correos_ni_nombres(
    caso: Caso, admin, caplog, monkeypatch
):
    # Alembic desactiva los registros existentes al migrar: aquí hay que poder leerlos.
    for nombre, registro in logging.root.manager.loggerDict.items():
        if isinstance(registro, logging.Logger) and nombre.startswith(("app", "stripe")):
            monkeypatch.setattr(registro, "disabled", False)
    caplog.set_level(logging.DEBUG)

    sus = caso.activar()
    # Cobro fallido, y pagado después; otra renovación, devuelta entera y en disputa.
    fallida = caso.renovar(sus, pagada=False)
    caso.pasarela.pagar_factura(fallida.id)
    caso.avisar_objeto("invoice.paid", fallida.id)
    # Stripe repite en sus errores lo que se le envía: no debe acabar en el registro.
    caso.pasarela.fallar("cambiar_cancelacion", PasarelaCaida("sin respuesta"))
    assert caso.cambiar("manual").status_code == 503
    assert caso.cambiar("manual").status_code == 200
    caso.pasarela.fallar("abrir_portal", OperacionRechazada("PermissionError: no permitido"))
    assert caso.post(PORTAL).status_code == 503
    assert escribir(admin, "POST", _resincronizar(caso), json={}).status_code == 200
    intento = caso.pagos()[0]["stripe_payment_intent_id"]
    caso.pasarela.disputar(intento)
    caso.avisar_cobro(intento, "charge.dispute.created")
    caso.pasarela.reembolsar(intento, 2000)
    caso.avisar_cobro(intento)
    conciliacion.conciliar(caso.fabrica(), caso.pasarela, ajustes(), 24)

    registros = "\n".join(
        f"{r.name} {r.getMessage()} {r.args!r} {r.exc_text or ''}"
        for r in caplog.records
        # `httpx` es el cliente de estas pruebas, no la aplicación.
        if not r.name.startswith("httpx")
    )
    assert "app." in registros  # la comprobación no pasa en vacío
    enviado = str(caso.pasarela.llamadas)
    assert "crear_sesion_suscripcion" in enviado and "metadatos" in enviado
    auditoria = str(caso.filas("SELECT accion, entidad, datos FROM auditoria"))
    for accion in ("renovacion.", "pago."):
        assert accion in auditoria, auditoria
    for donde, texto in {
        "registros": registros,
        "Stripe": enviado,
        "auditoría": auditoria,
        "avisos": str(caso.filas("SELECT * FROM eventos_stripe")),
        "incidencias": str(caso.filas("SELECT * FROM incidencias_pago")),
        "suscripciones": str(caso.suscripciones()),
    }.items():
        for dato in (CORREO_CUENTA, "Prueba Peñasagra", CLAVE_PRUEBAS, SECRETO_AVISOS_PRUEBAS):
            assert dato not in texto, (donde, dato)
    for url in ("billing.stripe.com", "checkout.stripe.com"):
        assert url not in registros + auditoria, url


def test_la_aceptacion_queda_con_su_actor_y_sin_datos_personales(caso: Caso):
    caso.activar()
    caso.cambiar("manual")
    caso.cambiar("automatica")
    filas = caso.filas(
        "SELECT accion, actor_tipo, actor_id, datos FROM auditoria "
        "WHERE accion LIKE 'renovacion.%' ORDER BY id"
    )
    assert filas and all(
        (f["actor_tipo"], f["actor_id"]) == ("cuenta", caso.cuenta)
        for f in filas
        if f["actor_tipo"] != "sistema"
    ), filas
    assert CHECKOUT not in str(filas) and CORREO_CUENTA not in str(filas)
