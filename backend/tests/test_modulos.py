"""Feature 025 · US6: cada módulo abierto, en pausa o cerrado (T010; FR-018 a FR-027)."""

import re
from collections.abc import Iterator

import pytest
from fastapi.routing import APIRoute

from app.main import app
from app.schemas.area_avisos import AjustesEntrada
from app.services import cuentas, modulos
from tests.biblioteca import RUTAS, crear, ruta, ruta_con_track
from tests.conftest import (
    PASSWORD_CUENTA,
    PDF,
    consultar,
    crear_admin,
    crear_cliente,
    crear_cuenta,
    entrar,
    entrar_cuenta,
    escribir,
    escribir_cuenta,
    socio_vigente,
)
from tests.corredores import CLASE, abrir, clasificar, pedir
from tests.encargos import ARTICULOS, CAMPANAS, PEDIDOS, Puesto
from tests.publicado import SECCION, panel, publicacion, subir_pdf
from tests.salidas import (
    QUEDADAS,
    con_plaza,
    confirmadas,
    cuerpo,
    organizador,
    quedada,
    sesion,
    socio,
    subir_track,
)

INVITAR = "/api/admin/area/cuentas/invitar"
AJUSTES = "/api/admin/area/ajustes"
SESION = "/api/area/sesion"
ANA = "ana@example.test"
# Módulo → columna que lo dice; la del Pasaporte son dos.
COLUMNA = {
    c: f"{c}_estado"
    for c in ("registro", "cuota", "ventajas", "entrenamientos", "articulos", "asociacion")
}


def poner(url: str, clave: str, estado: str) -> None:
    if clave == "pasaporte":
        acceso = "cerrado" if estado == "cerrado" else "cuentas"
        consultar(
            url,
            "UPDATE ajustes_area SET pasaporte_acceso = :a, pasaporte_en_pausa = :p",
            a=acceso,
            p=estado == "pausa",
        )
    else:
        consultar(url, f"UPDATE ajustes_area SET {COLUMNA[clave]} = :e", e=estado)  # noqa: S608


def motivo(clave: str, estado: str) -> dict[str, str]:
    m = modulos.MODULOS[clave]
    return {"error": m.cerrado if estado == "cerrado" else m.pausa}


def test_el_area_reconoce_cada_texto():
    """`esDeModulo` (frontend/src/area/lib/textosModulos.ts) distingue así este rechazo de otros.

    Las dos claves que no pasan por ahí: el registro tiene su página y la cuota, su propio texto."""
    for clave, m in modulos.MODULOS.items():
        if clave in ("registro", "cuota"):
            continue
        assert re.search("disponibles? próximamente", m.cerrado), clave
        assert not m.pausa or "en pausa" in m.pausa, clave


# ── Toda escritura, en su sitio (FR-027) ─────────────────────────────────────────────────────


def _rutas() -> Iterator[APIRoute]:
    for incluida in app.routes:
        origen = getattr(incluida, "original_router", None)
        yield from (r for r in (origen.routes if origen else [incluida]) if isinstance(r, APIRoute))


def _modulo_de(r: APIRoute) -> str | None:
    claves = {getattr(d.call, "modulo", None) for d in r.dependant.dependencies} - {None}
    assert len(claves) <= 1, r.path
    return claves.pop() if claves else None


def _del_corredor() -> dict[str, APIRoute]:
    return {
        f"{metodo} {r.path}": r
        for r in _rutas()
        for metodo in r.methods
        if r.path.startswith("/api/area/")
    }


def test_toda_escritura_del_corredor_esta_clasificada():
    rutas_ = _del_corredor()
    escrituras = {n for n in rutas_ if n.split()[0] not in ("GET", "HEAD")}
    assert len(escrituras) > 30  # el recorrido encuentra las rutas
    con_modulo = {n for n in escrituras if _modulo_de(rutas_[n])}
    declaradas = modulos.SALIDAS | modulos.SIEMPRE | modulos.PROPIAS.keys()
    assert escrituras - con_modulo - declaradas == set()
    # Ni una declarada de más, ni dos veces: sería una excepción que nadie ha pensado.
    assert declaradas <= escrituras
    assert modulos.LECTURAS <= rutas_.keys()
    listas = (modulos.SALIDAS, modulos.SIEMPRE, modulos.PROPIAS.keys())
    assert sum(len(x) for x in listas) == len(declaradas)
    assert con_modulo & (modulos.SIEMPRE | modulos.PROPIAS.keys()) == set()
    assert {_modulo_de(rutas_[n]) for n in con_modulo} | set(modulos.PROPIAS.values()) == (
        modulos.MODULOS.keys() - {"ventajas", "asociacion"}  # solo se leen
    )


def test_cada_modulo_tiene_su_ajuste_y_sus_textos(base_migrada):
    from tests.corredores import en_sesion

    assert en_sesion(base_migrada, modulos.estados).keys() == modulos.MODULOS.keys()
    assert {f"{c}_estado" for c in COLUMNA} < AjustesEntrada.model_fields.keys()
    for clave, m in modulos.MODULOS.items():
        assert (m.cerrado == "") == (clave == "cuota")
        con_pausa = clave in ("pasaporte", "entrenamientos", "articulos")
        assert (m.pausa != "") == con_pausa


# ── Entrenamientos ───────────────────────────────────────────────────────────────────────────


@pytest.fixture
def grupo(base_con_admin):
    """Quien organiza, con una quedada y una ruta suyas, y un socio con plaza en otra."""
    url = base_con_admin
    olga, ana = organizador(url), socio(url, ANA)
    return {
        "url": url,
        "olga": olga,
        "ana": ana,
        "suya": quedada(url, olga),
        "otra": quedada(url),
        "ruta": ruta(url, olga),
    }


def test_entrenamientos_en_pausa_se_lee_y_se_sale_pero_no_se_entra(grupo):
    url, q, r = grupo["url"], grupo["otra"], grupo["ruta"]
    con_plaza(url, q, grupo["ana"])
    poner(url, "entrenamientos", "pausa")
    esperado = motivo("entrenamientos", "pausa")
    with sesion(url, ANA) as c:
        for lectura in (QUEDADAS, f"{QUEDADAS}/{q}", RUTAS, f"{RUTAS}/{r}"):
            assert c.get(lectura).status_code == 200, lectura
        # Cancelar la plaza, sí; volver a apuntarse, no.
        assert escribir_cuenta(c, "DELETE", f"{QUEDADAS}/{q}/yo").status_code == 200
        assert confirmadas(url, q) == 0
        alta = escribir_cuenta(c, "PUT", f"{QUEDADAS}/{q}/yo")
        assert (alta.status_code, alta.json()) == (403, esperado)
    with sesion(url, "olga@example.test") as c:
        intentos = [
            escribir_cuenta(c, "POST", QUEDADAS, json=cuerpo()),
            escribir_cuenta(c, "PATCH", f"{QUEDADAS}/{grupo['suya']}", json=cuerpo(version=1)),
            crear(c),
            escribir_cuenta(c, "PATCH", f"{RUTAS}/{r}", json={"version": 1}),
            escribir_cuenta(c, "POST", f"{RUTAS}/{r}/copiar-track"),
            subir_track(c),
            subir_track(c, para="ruta"),
        ]
        assert [(i.status_code, i.json()) for i in intentos] == [(403, esperado)] * len(intentos)
        # Retirar lo suyo, sí; volver a publicarlo, no.
        fuera = escribir_cuenta(c, "POST", f"{RUTAS}/{r}/retirar", json={"version": 1})
        assert fuera.status_code == 200, fuera.text
        otra_vez = escribir_cuenta(c, "POST", f"{RUTAS}/{r}/publicar", json={"version": 2})
        assert (otra_vez.status_code, otra_vez.json()) == (403, esperado)
        cancelada = escribir_cuenta(
            c,
            "POST",
            f"{QUEDADAS}/{grupo['suya']}/cancelar",
            json={"version": 1, "motivo": "Mal tiempo"},
        )
        assert cancelada.status_code == 200, cancelada.text
    assert consultar(url, "SELECT count(*) FROM quedadas") == [(2,)]
    assert consultar(url, "SELECT count(*) FROM archivos_privados") == [(0,)]


def test_entrenamientos_cerrado_no_entrega_nada_y_se_puede_salir(grupo):
    url, q, r = grupo["url"], grupo["otra"], grupo["ruta"]
    con_plaza(url, q, grupo["ana"])
    poner(url, "entrenamientos", "cerrado")
    for correo in (ANA, "olga@example.test"):
        with sesion(url, correo) as c:
            for lectura in (
                QUEDADAS,
                f"{QUEDADAS}/{q}",
                f"{QUEDADAS}/{q}/inscritos",
                f"{QUEDADAS}/{q}/participantes",
                RUTAS,
                f"{RUTAS}/{r}",
                f"{RUTAS}/999999",
            ):
                respuesta = c.get(lectura)
                assert (respuesta.status_code, respuesta.json()) == (
                    403,
                    motivo("entrenamientos", "cerrado"),
                ), lectura
    with sesion(url, ANA) as c:
        assert escribir_cuenta(c, "DELETE", f"{QUEDADAS}/{q}/yo").status_code == 200
    assert confirmadas(url, q) == 0


def test_el_track_se_descarga_en_pausa_y_no_con_el_modulo_cerrado(base_con_admin, tmp_path):
    url = base_con_admin
    organizador(url)
    ficha = ruta_con_track(url, tmp_path)
    with sesion(url, "olga@example.test", media_dir=str(tmp_path)) as c:
        archivo = f"/api/area/archivos/{ficha['gpx']['id']}"
        for estado, esperado in (("abierto", 200), ("pausa", 200), ("cerrado", 404)):
            poner(url, "entrenamientos", estado)
            assert c.get(archivo).status_code == esperado
            assert c.head(archivo).status_code == esperado
    # La administración lo descarga siempre (FR-025).
    with panel(url, media_dir=str(tmp_path)) as c:
        assert c.get(archivo.replace("/area/", "/admin/area/")).status_code == 200


# ── Asociación ───────────────────────────────────────────────────────────────────────────────


def test_asociacion_cerrada(base_con_admin, tmp_path):
    url = base_con_admin
    socio(url, ANA)
    with panel(url, media_dir=str(tmp_path)) as c:
        documento = subir_pdf(c, PDF)
    p = publicacion(url, "documento", adjunto_id=documento)
    lecturas = [SECCION, f"{SECCION}/publicaciones?tipo=documento&ejercicio=2026", f"{SECCION}/{p}"]
    with sesion(url, ANA, media_dir=str(tmp_path)) as c:
        archivo = f"/api/area/archivos/{documento}"
        assert [c.get(x).status_code for x in (*lecturas, archivo)] == [200] * 4
        poner(url, "asociacion", "cerrado")
        for lectura in lecturas:
            r = c.get(lectura)
            assert (r.status_code, r.json()) == (403, motivo("asociacion", "cerrado")), lectura
        assert c.get(archivo).status_code == 404
    with panel(url) as c:
        assert c.get(f"/api/admin/area/publicaciones/{p}").status_code == 200


# ── Ventajas ─────────────────────────────────────────────────────────────────────────────────


def test_ventajas_cerradas(base_con_admin):
    from tests.escaparate import empresa, ventaja

    url = base_con_admin
    ventaja(url, empresa(url))
    socio(url, ANA)
    with sesion(url, ANA) as c:
        assert len(c.get("/api/area/yo/ventajas").json()["empresas"]) == 1
        poner(url, "ventajas", "cerrado")
        r = c.get("/api/area/yo/ventajas")
        assert (r.status_code, r.json()) == (403, motivo("ventajas", "cerrado"))
    with panel(url) as c:
        assert c.get("/api/admin/area/empresas").status_code == 200


# ── Pasaporte ────────────────────────────────────────────────────────────────────────────────


def test_pasaporte_en_pausa_se_consulta_y_no_se_solicita_ni_se_responde(base_importada):
    url = base_importada
    clasificar(url)
    abrir(url)
    solicitud = pedir(url, crear_cuenta(url), "101")
    poner(url, "pasaporte", "pausa")
    esperado = (403, motivo("pasaporte", "pausa"))
    with crear_cliente(url) as c:
        entrar_cuenta(c)
        assert c.get("/api/area/yo/pasaporte").json()["acceso"] == "cuentas"
        assert len(c.get("/api/area/yo/vinculos").json()["solicitudes"]) == 1
        datos = {"clasificacion": CLASE, "dorsal": "102"}
        respuesta = {"respuesta": "Con el Club ficticio", "version": 1}
        for r in (
            c.get("/api/area/pasaporte/opciones"),
            escribir_cuenta(c, "POST", "/api/area/yo/vinculos", json=datos),
            escribir_cuenta(
                c, "POST", f"/api/area/yo/vinculos/{solicitud}/respuesta", json=respuesta
            ),
        ):
            assert (r.status_code, r.json()) == esperado
        # Abierto, vuelve a decidir la solicitud: ya tiene una de esa prueba.
        poner(url, "pasaporte", "abierto")
        alta = escribir_cuenta(c, "POST", "/api/area/yo/vinculos", json=datos)
        assert alta.status_code == 409, alta.text


# ── Artículos y pedidos ──────────────────────────────────────────────────────────────────────


@pytest.fixture
def puesto(base_migrada):
    crear_admin(base_migrada)
    p = Puesto(base_migrada)
    yield p
    p.cerrar_clientes()


@pytest.mark.parametrize("estado", ["pausa", "cerrado"])
def test_mis_pedidos_y_su_anulacion_siguen_con_articulos_sin_abrir(puesto, estado):
    c = puesto.socio("ana")
    camp = puesto.campana()
    regalo, otro = puesto.articulo(camp), puesto.articulo(camp, "Taza ficticia")
    pedido = puesto.pedido("ana", regalo)
    poner(puesto.base, "articulos", estado)
    lee = 200 if estado == "pausa" else 403
    assert c.get(CAMPANAS).status_code == lee
    assert c.get(f"{ARTICULOS}/{otro}").status_code == lee
    nuevo = puesto.pedir("ana", otro)
    assert (nuevo.status_code, nuevo.json()) == (403, motivo("articulos", estado))
    # FR-024: lo ya pedido se consulta, y anular es una salida (FR-021).
    [mio] = puesto.mis_pedidos("ana")
    assert mio["id"] == pedido
    assert puesto.anular("ana", pedido).status_code == 200
    # El panel, igual que siempre (FR-025).
    assert puesto.panel.get("/api/admin/area/pedidos").json()["total"] == 1
    assert puesto.cerrar(camp).status_code == 200


def test_un_pago_de_un_articulo_empezado_termina_con_el_catalogo_cerrado(puesto):
    puesto.socio("ana")
    n = puesto.pedido("ana", puesto.articulo(puesto.campana(), precio=1500))
    poner(puesto.base, "articulos", "cerrado")
    assert puesto.pagar(n).status_code == 200
    assert puesto.fila(n)["estado_economico"] == "confirmado"


def test_comprar_un_articulo_no_depende_de_la_contratacion_de_la_cuota(puesto):
    puesto.socio("ana")
    poner(puesto.base, "cuota", "cerrado")
    puesto.comprado("ana", puesto.articulo(puesto.campana(), precio=1500))


# ── Cuentas nuevas (FR-023) ──────────────────────────────────────────────────────────────────

ALTA = {
    "nombre": "Rosa",
    "apellidos": "Ficticia",
    "correo": "rosa@example.test",
    "password": PASSWORD_CUENTA,
    "acepta_condiciones": True,
}


def test_con_el_registro_cerrado_solo_se_cierra_crear_cuentas(base_con_admin):
    from tests.conftest import correos_encolados, token_de

    url = base_con_admin
    crear_cuenta(url)
    poner(url, "registro", "cerrado")
    with crear_cliente(url) as c:
        r = c.post("/api/area/cuentas", json=ALTA)
        assert (r.status_code, r.json()) == (403, motivo("registro", "cerrado"))
        # Igual para un correo con cuenta: no dice si existe.
        r = c.post("/api/area/cuentas", json={**ALTA, "correo": ANA})
        assert (r.status_code, r.json()) == (403, motivo("registro", "cerrado"))
        assert consultar(url, "SELECT count(*) FROM cuentas") == [(1,)]
        assert consultar(url, "SELECT count(*) FROM correos") == [(0,)]
        r = c.post("/api/area/password/solicitar", json={"correo": ANA})
        assert r.json() == {"ok": True, "mensaje": cuentas.MENSAJE_RECUPERAR}
        assert len(correos_encolados(url)) == 1
        assert entrar_cuenta(c).status_code == 200
    with panel(url) as a:
        invitada = {k: ALTA[k] for k in ("nombre", "apellidos", "correo")}
        assert escribir(a, "POST", INVITAR, json=invitada).status_code == 201
    with crear_cliente(url) as c:
        token = token_de(correos_encolados(url, "invitacion")[-1])
        datos = {"token": token, "password": PASSWORD_CUENTA, "acepta_condiciones": True}
        r = c.post("/api/area/invitacion/aceptar", json=datos)
        assert r.status_code == 200, r.text


# ── Sin sesión, y lo que se ve (FR-020) ──────────────────────────────────────────────────────


@pytest.mark.parametrize("estado", ["abierto", "cerrado"])
def test_sin_sesion_la_respuesta_no_cambia(base_migrada, estado):
    for clave in ("entrenamientos", "articulos", "asociacion", "ventajas"):
        poner(base_migrada, clave, estado)
    with crear_cliente(base_migrada) as c:
        for lectura in (QUEDADAS, RUTAS, CAMPANAS, PEDIDOS, SECCION, "/api/area/yo/ventajas"):
            r = c.get(lectura)
            assert (r.status_code, r.json()) == (401, {"error": "Sesión no válida o caducada."})
        # Y sin decir el estado del módulo a quien viene de otra web.
        r = c.post(QUEDADAS, json=cuerpo(), headers={"Origin": "https://otra.example"})
        assert r.status_code in (401, 403) and "disponible" not in r.text


def test_la_sesion_dice_el_estado_de_cada_modulo(base_con_admin):
    url = base_con_admin
    socio_vigente(url)
    abiertos = {**dict.fromkeys(modulos.MODULOS, "abierto"), "pasaporte": "cerrado"}
    with crear_cliente(url) as c:
        assert c.get(SESION).json()["modulos"] == abiertos
        entrar_cuenta(c)
        for clave, estado in (
            ("registro", "cerrado"),
            ("cuota", "cerrado"),
            ("ventajas", "cerrado"),
            ("asociacion", "cerrado"),
            ("entrenamientos", "pausa"),
            ("articulos", "pausa"),
            ("pasaporte", "pausa"),
            ("pasaporte", "abierto"),
        ):
            poner(url, clave, estado)
            assert c.get(SESION).json()["modulos"][clave] == estado
    # Con el acceso cerrado, la pausa no lo abre.
    consultar(
        url, "UPDATE ajustes_area SET pasaporte_acceso = 'cerrado', pasaporte_en_pausa = true"
    )
    with crear_cliente(url) as c:
        assert c.get(SESION).json()["modulos"]["pasaporte"] == "cerrado"


# ── El panel los cambia (FR-018, FR-026) ─────────────────────────────────────────────────────


@pytest.mark.parametrize("campo", [*COLUMNA.values(), "pasaporte_en_pausa"])
def test_cambiar_un_estado_lo_audita_y_vale_en_la_peticion_siguiente(base_con_admin, campo):
    nuevo = True if campo == "pasaporte_en_pausa" else "cerrado"
    antes = False if campo == "pasaporte_en_pausa" else "abierto"
    if campo == "pasaporte_en_pausa":
        abrir(base_con_admin)
    with crear_cliente(base_con_admin) as c:
        entrar(c)
        assert c.get(AJUSTES).json()[campo] == antes
        r = escribir(c, "PATCH", AJUSTES, json={campo: nuevo, "version": 1})
        assert r.status_code == 200, r.text
        assert (r.json()[campo], r.json()["version"]) == (nuevo, 2)
        clave = campo.removesuffix("_estado").removesuffix("_en_pausa")
        esperado = "pausa" if campo == "pasaporte_en_pausa" else "cerrado"
        assert c.get(SESION).json()["modulos"][clave] == esperado
        # Con la versión anterior no se guarda nada.
        r = escribir(c, "PATCH", AJUSTES, json={campo: antes, "version": 1})
        assert r.status_code == 409
        assert c.get(AJUSTES).json()[campo] == nuevo
    [(accion, datos)] = consultar(base_con_admin, "SELECT accion, datos FROM auditoria")
    assert (accion, datos) == ("ajustes.modificados", {"cambios": {campo: [antes, nuevo]}})


@pytest.mark.parametrize(
    ("campo", "valor", "nombre"),
    [
        ("registro_estado", "pausa", "cuentas nuevas"),
        ("cuota_estado", "pausa", "contratación de la cuota"),
        ("ventajas_estado", "pausa", "ventajas"),
        ("asociacion_estado", "pausa", "asociación"),
        ("entrenamientos_estado", "", "entrenamientos"),
        ("articulos_estado", "Abierto", "artículos exclusivos"),
        ("articulos_estado", True, "artículos exclusivos"),
        ("entrenamientos_estado", None, "entrenamientos"),
        ("entrenamientos_estado", "x" * 300, "entrenamientos"),
        ("pasaporte_en_pausa", "si", "Pasaporte en pausa"),
        ("pasaporte_en_pausa", 1, "Pasaporte en pausa"),
        ("pasaporte_en_pausa", None, "Pasaporte en pausa"),
    ],
)
def test_un_valor_imposible_se_rechaza_nombrando_el_campo(cliente_admin, campo, valor, nombre):
    r = escribir(cliente_admin, "PATCH", AJUSTES, json={campo: valor, "version": 1})
    assert (r.status_code, r.json()) == (400, {"error": f"Revisa el campo «{nombre}»."})
    assert cliente_admin.get(AJUSTES).json()["version"] == 1
