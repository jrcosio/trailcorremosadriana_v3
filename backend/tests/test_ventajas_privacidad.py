"""Feature 018 · US5 y US6: quién no recibe nada, y que la web pública no cambia (T031 y T033)."""

import io
import logging

import pytest

from app import cli
from app.storage.local import AlmacenamientoLocal
from tests.conftest import (
    conceder,
    consultar,
    crear_cliente,
    crear_cuenta,
    entrar,
    entrar_cuenta,
    escribir,
    pago_pendiente,
    socio_vigente,
)
from tests.escaparate import CODIGO, CONDICIONES, colaborador, empresa, ventaja

RUTA = "/api/area/yo/ventajas"
DIRECCION = "Calle Ficticia, 7"
CONTACTO = "contacto@ficticia.test"
RESERVADO = (CODIGO, CONDICIONES.splitlines()[0], DIRECCION, CONTACTO, "Tienda ficticia")


@pytest.fixture
def escaparate(base_con_admin):
    ficha = empresa(base_con_admin, direccion=DIRECCION, contacto_correo=CONTACTO)
    ventaja(base_con_admin, ficha, codigo=CODIGO)
    return base_con_admin


def _sin_datos(texto: str) -> None:
    for dato in RESERVADO:
        assert dato not in texto


# ── Quien no es socio vigente (FR-025, SC-004) ───────────────────────────────────────────────


def _gratuita(url: str) -> None:
    crear_cuenta(url)


def _pago_sin_terminar(url: str) -> None:
    pago_pendiente(url, crear_cuenta(url))


def _caducada(url: str) -> None:
    socio = socio_vigente(url)
    consultar(
        url,
        "UPDATE anualidades SET inicio = inicio - interval '2 years', fin = fin - interval "
        "'2 years' WHERE id = :a",
        a=socio["anualidad_id"],
    )


def _membresia_suspendida(url: str) -> None:
    socio_vigente(url)
    consultar(url, "UPDATE socios SET suspendido_en = now(), motivo_suspension = 'Prueba'")


@pytest.mark.parametrize(
    "preparar", [_gratuita, _pago_sin_terminar, _caducada, _membresia_suspendida]
)
def test_sin_cuota_vigente_se_deniega_sin_datos(escaparate, preparar):
    preparar(escaparate)
    with crear_cliente(escaparate) as c:
        assert entrar_cuenta(c).status_code == 200
        r = c.get(RUTA)
        assert (r.status_code, r.json()) == (403, {"error": "No tienes una membresía activa."})


def test_cuenta_suspendida_con_la_sesion_abierta(escaparate):
    cuenta = crear_cuenta(escaparate)
    conceder(escaparate, cuenta)
    with crear_cliente(escaparate) as c:
        assert entrar_cuenta(c).status_code == 200
        assert CODIGO in c.get(RUTA).text
        consultar(escaparate, "UPDATE cuentas SET estado = 'suspendida', suspendida_en = now()")
        r = c.get(RUTA)
        assert r.status_code == 401
        _sin_datos(r.text)


def test_sin_sesion_o_con_la_del_panel(escaparate):
    with crear_cliente(escaparate) as c:
        anonimo = c.get(RUTA)
        assert entrar(c).status_code == 200
        panel = c.get(RUTA)
    for r in (anonimo, panel):
        assert r.status_code == 401
        _sin_datos(r.text)


def test_con_el_area_apagada_no_existe(escaparate):
    socio_vigente(escaparate)
    with crear_cliente(escaparate) as c:
        assert entrar_cuenta(c).status_code == 200
        cookies = dict(c.cookies)
    with crear_cliente(escaparate, area_activa="no") as c:
        c.cookies.update(cookies)
        r = c.get(RUTA)
        assert r.status_code == 404
        _sin_datos(r.text)


def test_la_respuesta_no_se_guarda_en_ninguna_cache(escaparate):
    socio_vigente(escaparate)
    with crear_cliente(escaparate) as c:
        assert entrar_cuenta(c).status_code == 200
        r = c.get(RUTA)
    assert r.status_code == 200
    assert "no-store" in r.headers["cache-control"]


# ── La web pública (FR-032, SC-005) ──────────────────────────────────────────────────────────


def _publico(c) -> dict[str, dict]:
    rutas = ("/api/content", "/api/content?admin=1")
    return {ruta: c.get(ruta).json() for ruta in rutas}


def test_la_web_no_cambia_al_dar_de_alta_empresas_y_ventajas(base_importada, admin_importado):
    publicado = colaborador(base_importada, "Colaborador ficticio", publicada=True)
    with crear_cliente(base_importada, ip="203.0.113.30") as visitante:
        antes, antes_panel = _publico(visitante), _publico(admin_importado)
        r = escribir(
            admin_importado, "POST", "/api/admin/area/empresas", json={"entidad_id": publicado}
        )
        assert r.status_code == 201
        ficha = r.json()
        r = escribir(
            admin_importado,
            "PATCH",
            f"/api/admin/area/empresas/{ficha['id']}",
            json={
                "version": 1,
                "habilitada": True,
                "direccion": DIRECCION,
                "correo": CONTACTO,
                "descripcion": "Descripción ficticia",
            },
        )
        assert r.status_code == 200, r.text
        ventaja(base_importada, ficha["id"], codigo=CODIGO)
        assert _publico(visitante) == antes
        assert _publico(admin_importado) == antes_panel


def test_una_empresa_nueva_no_sale_en_la_web(base_importada, admin_importado):
    ficha = empresa(base_importada, direccion=DIRECCION)
    ventaja(base_importada, ficha, codigo=CODIGO)
    with crear_cliente(base_importada, ip="203.0.113.30") as visitante:
        _sin_datos(visitante.get("/api/content").text)
    # El panel la ve en «Colaboradores», con lo que ya enseñaba esa sección y nada más.
    [suya] = [
        e
        for e in admin_importado.get("/api/content?admin=1").json()["data"]["collaborators"]
        if e["name"] == "Tienda ficticia"
    ]
    assert set(suya) == {"id", "name", "image", "url", "order", "published", "version"}
    assert suya["published"] is False


# ── Registros y errores (FR-036) ─────────────────────────────────────────────────────────────


def test_el_codigo_no_llega_a_registros_auditoria_ni_errores(escaparate, caplog):
    caplog.set_level(logging.DEBUG)
    with crear_cliente(escaparate) as c:
        assert entrar(c).status_code == 200
        ruta, otra = "/api/admin/area/ventajas/1", "/api/admin/area/ventajas/9"
        secreto = "NO-DEBE-SALIR"
        guardada = escribir(c, "PATCH", ruta, json={"version": 1, "codigo": secreto})
        assert guardada.json()["codigo"] == secreto
        errores = [
            escribir(c, "PATCH", ruta, json={"version": 1, "codigo": secreto}),
            escribir(c, "PATCH", ruta, json={"version": 2, "codigo": secreto * 10}),
            escribir(c, "PATCH", ruta, json={"version": 2, "codigo": secreto, "titulo": ""}),
            escribir(c, "PATCH", otra, json={"version": 1, "codigo": secreto}),
        ]
    assert [r.status_code for r in errores] == [409, 400, 400, 404]
    auditoria = str(consultar(escaparate, "SELECT accion, datos::text FROM auditoria"))
    assert "ventaja.actualizada" in auditoria
    for texto in (auditoria, caplog.text, *(r.text for r in errores)):
        assert secreto not in texto


# ── Imágenes (FR-033) ────────────────────────────────────────────────────────────────────────


def test_limpiar_archivos_respeta_el_logotipo_y_la_imagen(base_migrada, tmp_path):
    claves = {
        n: letra * 32 + ".png" for n, letra in (("logo", "b"), ("imagen", "c"), ("nada", "d"))
    }
    almacen = AlmacenamientoLocal(str(tmp_path))
    for clave in claves.values():
        almacen.guardar(clave, clave.encode(), "image/png")
        consultar(
            base_migrada,
            "INSERT INTO archivos (clave, tipo, tamano, sha256, creado_en) VALUES "
            f"('{clave}', 'image/png', 42, '{'0' * 64}', now() - interval '3 days')",
        )
    ficha = empresa(base_migrada)
    consultar(base_migrada, "UPDATE entidades SET logo = :l", l=f"/media/{claves['logo']}")
    ventaja(base_migrada, ficha, imagen=f"/media/{claves['imagen']}", publicada=False)
    salida = io.StringIO()
    codigo = cli.main(
        ["limpiar-archivos"],
        database_url=base_migrada,
        entrada=io.StringIO(),
        salida=salida,
        almacenamiento=almacen,
    )
    assert codigo == 0
    assert claves["nada"] in salida.getvalue()
    assert claves["logo"] not in salida.getvalue() and claves["imagen"] not in salida.getvalue()
