"""Feature 025 · US3: quién puede usar cada operación (T033; FR-008 a FR-011; research R12).

`CORREDOR` dice, para cada operación del área, a qué personas responde. Las demás reciben 401 si no
tienen sesión y 403 si la tienen. Una operación que no esté en ninguna tabla hace fallar la prueba.
Aquí solo se mira si se pasa la puerta: lo que hace cada operación tiene sus propias pruebas.
"""

import re
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from app.api.deps import CSRF_INVALIDO, ORIGEN_PROHIBIDO
from app.api.deps_area import area_activa
from app.main import app
from tests.biblioteca import crear as crear_ruta
from tests.biblioteca import cuerpo_ruta
from tests.conftest import (
    base_nueva,
    conceder,
    consultar,
    crear_admin,
    crear_cuenta,
    csrf,
    csrf_cuenta,
    escribir_cuenta,
    preparar,
)
from tests.corredores import abrir
from tests.encargos import Puesto
from tests.personas import Persona, dos_personas
from tests.publicado import publicacion, subir_pdf
from tests.salidas import QUEDADAS, caducar, cuerpo, designar, subir_track

# ── Las personas ─────────────────────────────────────────────────────────────────────────────

SIN_SESION = {"nadie", "panel", "cuenta_suspendida"}
SIN_CUOTA = {"sin_cuota", "caducada", "membresia_suspendida", "ya_no_organiza"}
CONFIRMADA = {*SIN_CUOTA, "socia", "organizadora"}
CUENTA = {*CONFIRMADA, "sin_confirmar"}
SOCIA = {"socia"}
ORGANIZA = {"organizadora"}  # sin cuota: organizar no hace socia a nadie
GRUPO = SOCIA | ORGANIZA
CUALQUIERA = SIN_SESION | CUENTA

# ── Las operaciones ──────────────────────────────────────────────────────────────────────────

CORREDOR: dict[str, set[str]] = {
    # Para entrar, o para lo que llega por un enlace del correo.
    "GET /api/area/sesion": CUALQUIERA,
    "POST /api/area/sesion": CUALQUIERA,
    "POST /api/area/sesion/cerrar": CUALQUIERA,
    "POST /api/area/cuentas": CUALQUIERA,
    "POST /api/area/correo/verificar": CUALQUIERA,
    "POST /api/area/correo/reenviar": CUALQUIERA,
    "POST /api/area/password/solicitar": CUALQUIERA,
    "POST /api/area/password/restablecer": CUALQUIERA,
    "POST /api/area/invitacion/aceptar": CUALQUIERA,
    "GET /api/area/verificar/{token}": CUALQUIERA,
    "GET /api/area/comunicaciones/baja": CUALQUIERA,
    "POST /api/area/comunicaciones/baja": CUALQUIERA,
    "GET /api/area/comunicaciones/baja/un-clic": CUALQUIERA,
    "POST /api/area/comunicaciones/baja/un-clic": CUALQUIERA,
    "POST /api/stripe/webhook": CUALQUIERA,
    # La propia cuenta. Lo que sirve para dejar de pagar o irse no pide confirmar el correo.
    "GET /api/area/yo": CUENTA,
    "GET /api/area/yo/datos": CUENTA,
    "POST /api/area/yo/correo": CUENTA,
    "POST /api/area/yo/baja": CUENTA,
    "PATCH /api/area/yo/perfil": CONFIRMADA,
    "POST /api/area/yo/password": CONFIRMADA,
    # La cuota.
    "GET /api/area/planes": CUENTA,
    "GET /api/area/yo/membresia": CUENTA,
    "GET /api/area/yo/pagos": CUENTA,
    "GET /api/area/yo/pagos/{pago_id}": CUENTA,
    "POST /api/area/yo/pagos/{pago_id}/anular": CUENTA,
    "POST /api/area/yo/renovacion": CUENTA,
    "POST /api/area/yo/renovacion/descartar": CUENTA,
    "POST /api/area/yo/portal": CUENTA,
    "POST /api/area/yo/checkout": CONFIRMADA,
    "GET /api/area/yo/carnet": SOCIA,
    "GET /api/area/yo/ventajas": SOCIA,
    # El Pasaporte, abierto a todas las cuentas; solo para socios, en `test_pasaporte_acceso.py`.
    "GET /api/area/pasaporte/opciones": CONFIRMADA,
    "GET /api/area/yo/pasaporte": CONFIRMADA,
    "GET /api/area/yo/vinculos": CONFIRMADA,
    "POST /api/area/yo/vinculos": CONFIRMADA,
    "POST /api/area/yo/vinculos/{solicitud_id}/respuesta": CONFIRMADA,
    "GET /api/area/yo/participaciones/{vinculo_id}/diploma": CONFIRMADA,
    # Entrenamientos.
    "GET /api/area/quedadas": CONFIRMADA,
    "GET /api/area/quedadas/{quedada_id}": CONFIRMADA,
    "GET /api/area/quedadas/{quedada_id}/inscritos": CONFIRMADA,
    "GET /api/area/quedadas/{quedada_id}/participantes": CONFIRMADA,
    "PUT /api/area/quedadas/{quedada_id}/yo": SOCIA,
    "DELETE /api/area/quedadas/{quedada_id}/yo": CONFIRMADA,
    "POST /api/area/quedadas": ORGANIZA,
    "PATCH /api/area/quedadas/{quedada_id}": CONFIRMADA,
    "POST /api/area/quedadas/{quedada_id}/cancelar": CONFIRMADA,
    "GET /api/area/rutas": GRUPO,
    "GET /api/area/rutas/{ruta_id}": GRUPO,
    "POST /api/area/rutas": ORGANIZA,
    "PATCH /api/area/rutas/{ruta_id}": CONFIRMADA,
    "POST /api/area/rutas/{ruta_id}/retirar": CONFIRMADA,
    "POST /api/area/rutas/{ruta_id}/publicar": CONFIRMADA,
    "POST /api/area/rutas/{ruta_id}/copiar-track": ORGANIZA,
    "POST /api/area/archivos": ORGANIZA,
    "GET /api/area/archivos/{archivo_id}": CONFIRMADA,
    "HEAD /api/area/archivos/{archivo_id}": CONFIRMADA,
    # Artículos exclusivos.
    "GET /api/area/campanas": SOCIA,
    "GET /api/area/articulos/{articulo_id}": SOCIA,
    "GET /api/area/yo/pedidos": CUENTA,
    "POST /api/area/yo/pedidos": SOCIA,
    "POST /api/area/yo/pedidos/{pedido_id}/anular": CUENTA,
    # La asociación.
    "GET /api/area/asociacion": CONFIRMADA,
    "GET /api/area/asociacion/publicaciones": CONFIRMADA,
    "GET /api/area/asociacion/{publicacion_id}": CONFIRMADA,
}
# De la web y el panel anteriores al área: están aquí para que ninguna operación quede sin mirar.
WEB = {
    "GET /api/health",
    "GET /api/ready",
    "GET /api/content",
    "GET /api/meta",
    "GET /api/clasificaciones/{identificador}/participantes",
    "GET /api/session",
    "POST /api/login",
    "POST /api/logout",
    "GET /media/{clave}",
    "HEAD /media/{clave}",
    "GET /media/{resto:path}",
}
# Llegan de Stripe o de un programa de correo, con su firma o su código y sin mirar la sesión.
SIN_ORIGEN = {
    "POST /api/stripe/webhook",
    "POST /api/area/comunicaciones/baja",
    "POST /api/area/comunicaciones/baja/un-clic",
}
# Una lectura que responde 404 a quien no es dueña de lo que pide.
SOLO_LO_SUYO = {
    "GET /api/area/yo/pagos/{pago_id}",
    "GET /api/area/yo/participaciones/{vinculo_id}/diploma",
    "GET /api/area/quedadas/{quedada_id}/participantes",
}
INEXISTENTE = 2_000_000_000


def _operaciones() -> Iterator[tuple[str, APIRoute]]:
    for incluida in app.routes:
        origen = getattr(incluida, "original_router", None)
        for r in origen.routes if origen else [incluida]:
            if isinstance(r, APIRoute):
                yield from ((f"{metodo} {r.path}", r) for metodo in r.methods)


OPERACIONES = dict(_operaciones())
PANEL = {o for o in OPERACIONES if o.split()[1].startswith(("/api/admin/", "/api/upload"))}


def _escribe(operacion: str) -> bool:
    return operacion.split()[0] not in ("GET", "HEAD")


def test_toda_operacion_esta_clasificada():
    assert len(PANEL) > 100  # el recorrido encuentra las rutas
    assert OPERACIONES.keys() - PANEL - WEB == CORREDOR.keys()
    # Lo del área lo es por su puerta, no por su dirección: tampoco cabe en la lista de la web.
    for operacion in WEB:
        puertas = {d.call for d in OPERACIONES[operacion].dependant.dependencies}
        assert area_activa not in puertas, operacion


# ── Cada operación con cada sesión (FR-008) ──────────────────────────────────────────────────


@dataclass
class Mundo:
    puesto: Puesto
    clientes: dict[str, TestClient]
    ids: dict[str, Any]
    cuerpos: dict[str, dict[str, Any]]

    def pedir(self, quien: str, operacion: str, **kw: Any):
        metodo, ruta = operacion.split()
        ruta = re.sub(r"\{(\w+)\}", lambda m: str(self.ids.get(m[1], INEXISTENTE)), ruta)
        if operacion.endswith(("/baja", "/un-clic")) and "comunicaciones" in ruta:
            ruta += "?token=inventado"
        if operacion.endswith("/publicaciones") and quien != "panel":
            ruta += "?tipo=boletin&ejercicio=2026"
        if _escribe(operacion):
            kw.setdefault("json", self.cuerpos.get(operacion, {}))
        c = self.clientes[quien]
        cabeceras = {"X-CSRF-Token": csrf(c) if quien == "panel" else csrf_cuenta(c)}
        cabeceras |= kw.pop("headers", {})
        return c.request(metodo, ruta, headers=cabeceras, follow_redirects=False, **kw)


def suspender(url: str, cuenta_id: int) -> None:
    """Solo la membresía: la cuenta sigue activa."""
    consultar(
        url,
        "UPDATE socios SET suspendido_en = now(), motivo_suspension = 'x' WHERE cuenta_id = :c",
        c=cuenta_id,
    )


@pytest.fixture(scope="module")
def mundo() -> Iterator[Mundo]:
    """Una persona de cada clase y un objeto de cada, a la vista de quien puede verlos."""
    with base_nueva() as url, tempfile.TemporaryDirectory() as disco:
        preparar(url)
        crear_admin(url)
        abrir(url)
        p = Puesto(url)
        for nombre in CUENTA | {"cuenta_suspendida"}:
            p.cuentas[nombre] = crear_cuenta(
                url, f"{nombre}@example.test", verificada=nombre != "sin_confirmar"
            )
            p.clientes[nombre] = p.cliente(nombre, media_dir=disco)
        for nombre in ("socia", "caducada", "membresia_suspendida"):
            conceder(url, p.cuentas[nombre])
        caducar(url, p.cuentas["caducada"])
        suspender(url, p.cuentas["membresia_suspendida"])
        designar(url, p.cuentas["organizadora"])
        antes = designar(url, p.cuentas["ya_no_organiza"])
        consultar(
            url,
            "UPDATE designaciones_organizador SET revocada_en = now(), motivo = 'x' WHERE id = :i",
            i=antes,
        )
        # Tenía la sesión abierta cuando se suspendió.
        consultar(
            url,
            "UPDATE cuentas SET estado = 'suspendida', suspendida_en = now() WHERE id = :c",
            c=p.cuentas["cuenta_suspendida"],
        )
        org = p.clientes["organizadora"]
        track = subir_track(org).json()["id"]
        r = escribir_cuenta(org, "POST", QUEDADAS, json=cuerpo(audiencia="cuentas", gpx_id=track))
        assert r.status_code == 201, r.text
        de_ruta = subir_track(org, para="ruta").json()["id"]
        ruta = crear_ruta(org, gpx_id=de_ruta)
        assert ruta.status_code == 201, ruta.text
        articulo = p.articulo(p.campana())
        nadie = p.cliente("sin_cuota")
        nadie.cookies.clear()
        m = Mundo(
            p,
            {**p.clientes, "nadie": nadie, "panel": p.panel},
            {
                "quedada_id": r.json()["id"],
                "ruta_id": ruta.json()["id"],
                "archivo_id": track,
                "articulo_id": articulo,
                "publicacion_id": publicacion(url, audiencia="cuentas"),
            },
            # Con el cuerpo vacío se quedarían en el 400 sin llegar a la puerta.
            {"POST /api/area/yo/pedidos": p.peticion(articulo)},
        )
        yield m
        p.cerrar_clientes()


def _pasa(m: Mundo, quien: str, operacion: str, **kw: Any) -> bool:
    """Si pasa la puerta. Quien no pasa recibe siempre el mismo código, y el motivo en español."""
    r = m.pedir(quien, operacion, **kw)
    if r.status_code in (401, 403):
        assert r.status_code == (401 if quien in SIN_SESION else 403), (operacion, quien, r.text)
        assert operacion.startswith("HEAD") or set(r.json()) == {"error"}, operacion
        return False
    assert r.status_code < 500 and r.status_code != 429, (operacion, quien, r.text)
    if not _escribe(operacion) and CORREDOR.get(operacion, CUALQUIERA) != CUALQUIERA:
        vale = {200, 404} if operacion in SOLO_LO_SUYO else {200}
        assert r.status_code in vale, (operacion, quien, r.text)
    return True


@pytest.mark.parametrize("operacion", [o for o in CORREDOR if not o.endswith("/sesion/cerrar")])
def test_solo_pasa_quien_debe(mundo, operacion):
    pasan = {q for q in sorted(CUALQUIERA) if _pasa(mundo, q, operacion)}
    assert pasan == CORREDOR[operacion]


def test_renovar_solo_pide_confirmar_el_correo(mundo):
    """Parar los cargos lo puede hacer cualquier cuenta; volver a activarlos, no (016)."""
    datos = {"modo": "automatica", "acepta_renovacion": True, "version": 1}
    pasan = {q for q in CUALQUIERA if _pasa(mundo, q, "POST /api/area/yo/renovacion", json=datos)}
    assert pasan == CONFIRMADA


@pytest.mark.parametrize("operacion", sorted(PANEL))
def test_el_panel_solo_responde_a_la_administracion(mundo, operacion):
    """Ni sin sesión ni con la del área, tampoco la de quien organiza o es socia."""
    ajenos = Mundo(mundo.puesto, mundo.clientes, {}, {})  # sobre lo que no existe: no cambia nada
    for quien in ("nadie", "socia", "organizadora"):
        r = ajenos.pedir(quien, operacion)
        assert r.status_code == 401, (quien, r.text)
    r = ajenos.pedir("panel", operacion)
    assert r.status_code < 500 and r.status_code not in (401, 403), r.text


# ── Otro origen y sin testigo (FR-009) ───────────────────────────────────────────────────────


@pytest.mark.parametrize("operacion", sorted(o for o in {*CORREDOR, *PANEL} if _escribe(o)))
def test_escribir_exige_el_origen_y_el_testigo(mundo, operacion):
    quien = "panel" if operacion in PANEL else "organizadora"
    if operacion in SIN_ORIGEN:
        r = mundo.pedir(quien, operacion, headers={"Origin": "https://otro.example"})
        assert r.status_code in (400, 404), r.text  # sin la firma o con un código inventado
        return
    for origen in ("https://otro.example", "http://localhost:8080.otro.example", "null", ""):
        r = mundo.pedir(quien, operacion, headers={"Origin": origen})
        assert (r.status_code, r.json()) == (403, {"error": ORIGEN_PROHIBIDO}), origen
    if CORREDOR.get(operacion) == CUALQUIERA and not operacion.endswith(("/reenviar", "/cerrar")):
        return  # no usa la sesión: no hay nada que falsificar
    otro = csrf(mundo.puesto.panel) if quien != "panel" else csrf_cuenta(mundo.clientes["socia"])
    for testigo in ("", "inventado", otro):
        r = mundo.pedir(quien, operacion, headers={"X-CSRF-Token": testigo})
        assert (r.status_code, r.json()) == (403, {"error": CSRF_INVALIDO}), testigo


# ── Lo ajeno, igual que lo que no existe (FR-010) ────────────────────────────────────────────


@dataclass
class Dos:
    puesto: Puesto
    z: Persona
    b: Persona
    carla: TestClient
    # Lo de Zoraida o de la asociación que otra persona no puede ver ni tocar.
    ajeno: dict[str, int]


def _uno(url: str, sql: str, **datos: Any) -> int:
    return consultar(url, sql, **datos)[0][0]


@pytest.fixture(scope="module")
def dos(tmp_path_factory) -> Iterator[Dos]:
    with base_nueva() as url:
        preparar(url)
        crear_admin(url)
        p = Puesto(url)
        z, b = dos_personas(p, tmp_path_factory.mktemp("privados"))
        carla = p.cuenta("carla")
        suyo = {
            "pago": "SELECT id FROM pagos WHERE cuenta_id = :c ORDER BY id LIMIT 1",
            "solicitud": "SELECT id FROM solicitudes_vinculo WHERE cuenta_id = :c "
            "ORDER BY id LIMIT 1",
            "vinculo": "SELECT id FROM vinculos_resultado WHERE cuenta_id = :c",
            "ruta": "SELECT id FROM rutas WHERE autor_cuenta_id = :c",
        }
        ajeno = {k: _uno(url, sql, c=z.id) for k, sql in suyo.items()}
        [(track,)] = consultar(url, "SELECT gpx_id FROM rutas WHERE id = :r", r=ajeno["ruta"])
        consultar(
            url,
            "UPDATE rutas SET estado = 'retirada' WHERE id = :r",
            r=ajeno["ruta"],
        )
        borrador = p.articulo(p.campana(estado="borrador"), "Sin anunciar")
        panel_ = p.cliente("carla", media_dir=str(z.disco))
        panel_.post(
            "/api/login", json={"username": "admin", "password": "clave-de-prueba-segura"}
        ).raise_for_status()
        pdf = subir_pdf(panel_)
        ajeno |= {
            "quedada": z.quedadas["proxima"],
            "pedido": z.pedidos["regalo"],
            "track de ruta retirada": track,
            "track suelto": z.suelto,
            "articulo": borrador,
            "publicacion en borrador": publicacion(url, estado="borrador"),
            "publicacion retirada": publicacion(url, estado="retirada"),
            "publicacion de socios": publicacion(url),
            "documento suelto": pdf,
        }
        yield Dos(p, z, b, carla, ajeno)
        p.cerrar_clientes()


V = {"version": 1}
MOTIVO = {"motivo": "Un motivo inventado", "version": 1}
# Operación, qué objeto ajeno, quién lo pide y el cuerpo. Carla no tiene cuota.
AJENO: list[tuple[str, str, str, dict[str, Any] | None]] = [
    ("GET /api/area/yo/pagos/{}", "pago", "berta", None),
    ("POST /api/area/yo/pagos/{}/anular", "pago", "berta", None),
    ("POST /api/area/yo/vinculos/{}/respuesta", "solicitud", "berta", {"respuesta": "Sí", **V}),
    ("GET /api/area/yo/participaciones/{}/diploma", "vinculo", "berta", None),
    ("POST /api/area/yo/pedidos/{}/anular", "pedido", "berta", None),
    ("GET /api/area/articulos/{}", "articulo", "berta", None),
    ("PATCH /api/area/quedadas/{}", "quedada", "berta", {**cuerpo(), **V}),
    ("POST /api/area/quedadas/{}/cancelar", "quedada", "berta", MOTIVO),
    ("GET /api/area/quedadas/{}/participantes", "quedada", "berta", None),
    ("GET /api/area/quedadas/{}", "quedada", "carla", None),
    ("GET /api/area/quedadas/{}/inscritos", "quedada", "carla", None),
    ("PUT /api/area/quedadas/{}/yo", "quedada", "carla", None),
    ("DELETE /api/area/quedadas/{}/yo", "quedada", "carla", None),
    ("GET /api/area/rutas/{}", "ruta", "berta", None),
    ("PATCH /api/area/rutas/{}", "ruta", "berta", {**cuerpo_ruta(), **V}),
    ("POST /api/area/rutas/{}/retirar", "ruta", "berta", V),
    ("POST /api/area/rutas/{}/publicar", "ruta", "berta", V),
    ("POST /api/area/rutas/{}/copiar-track", "ruta", "berta", None),
    *(
        (f"{metodo} /api/area/archivos/{{}}", que, "berta", None)
        for metodo in ("GET", "HEAD")
        for que in ("track de ruta retirada", "track suelto", "documento suelto")
    ),
    ("GET /api/area/asociacion/{}", "publicacion en borrador", "berta", None),
    ("GET /api/area/asociacion/{}", "publicacion retirada", "berta", None),
    ("GET /api/area/asociacion/{}", "publicacion de socios", "carla", None),
]


def test_toda_operacion_con_un_objeto_se_prueba_con_uno_ajeno():
    con_objeto = {re.sub(r"\{\w+\}", "{}", o) for o in CORREDOR if "{" in o}
    # El código de un carnet no es de nadie que lo presente: `test_verificador.py`.
    assert con_objeto - {"GET /api/area/verificar/{}"} == {o for o, *_ in AJENO}


@pytest.mark.parametrize(
    ("operacion", "que", "quien", "datos"), AJENO, ids=[f"{o} · {que}" for o, que, *_ in AJENO]
)
def test_lo_ajeno_responde_como_lo_que_no_existe(dos, operacion, que, quien, datos):
    metodo, ruta = operacion.split()
    c = dos.carla if quien == "carla" else dos.b.c

    def pedir(i: int):
        if metodo in ("GET", "HEAD"):
            return c.request(metodo, ruta.format(i))
        return escribir_cuenta(c, metodo, ruta.format(i), json=datos)

    ajeno, nada = pedir(dos.ajeno[que]), pedir(INEXISTENTE)
    assert ajeno.status_code == 404, ajeno.text
    assert (ajeno.status_code, ajeno.content) == (nada.status_code, nada.content)
    assert ajeno.headers.keys() == nada.headers.keys()


def test_un_objeto_ajeno_dentro_del_formulario(dos):
    """Lo que se cita en el cuerpo tampoco dice si existe."""
    p, c, ajeno = dos.puesto, dos.b.c, dos.ajeno
    pedido = p.peticion(ajeno["articulo"])
    for ruta, datos, campo, que in (
        ("/api/area/quedadas", cuerpo(), "gpx_id", "track suelto"),
        ("/api/area/quedadas", cuerpo(), "gpx_id", "documento suelto"),
        ("/api/area/quedadas", cuerpo(), "ruta_id", "ruta"),
        ("/api/area/rutas", cuerpo_ruta(), "gpx_id", "track de ruta retirada"),
        ("/api/area/yo/pedidos", pedido, "articulo_id", "articulo"),
    ):
        r, nada = (
            escribir_cuenta(c, "POST", ruta, json={**datos, campo: i})
            for i in (ajeno[que], INEXISTENTE)
        )
        assert r.status_code in (400, 404), (que, r.text)
        assert (r.status_code, r.text) == (nada.status_code, nada.text), que


def test_un_archivo_privado_no_sale_por_la_direccion_publica(dos):
    """FR-011: ni con su nombre en el disco, ni tras retirar lo que lo contenía."""
    claves = [f[0] for f in consultar(dos.puesto.base, "SELECT clave FROM archivos_privados")]
    assert len(claves) >= 6
    for c in (dos.b.c, dos.puesto.panel, dos.z.c):
        for clave in claves:
            for ruta in (clave, clave.rsplit("/", 1)[-1], f"privados/{clave}", f"%2e%2e/{clave}"):
                assert c.get(f"/media/{ruta}").status_code == 404, ruta


def test_quitar_el_permiso_corta_la_descarga(dos):
    """FR-011: el mismo enlace deja de valer en cuanto cambia lo que lo permitía."""
    p, z = dos.puesto, dos.z
    q = z.quedadas["proxima"]
    track = _uno(p.base, "SELECT gpx_id FROM quedadas WHERE id = :q", q=q)
    enlace = f"/api/area/archivos/{track}"
    assert dos.b.c.get(enlace).status_code == 200
    assert dos.carla.get(enlace).status_code == 404
    suspender(p.base, dos.b.id)
    try:
        assert dos.b.c.get(enlace).status_code == 404
    finally:
        consultar(
            p.base,
            "UPDATE socios SET suspendido_en = NULL, motivo_suspension = NULL WHERE cuenta_id = :c",
            c=dos.b.id,
        )
    assert dos.b.c.get(enlace).status_code == 200


# ── Al final: cierran la sesión con la que se prueba ─────────────────────────────────────────


def test_cerrar_la_sesion(mundo):
    operacion = "POST /api/area/sesion/cerrar"
    assert {q for q in CUALQUIERA if _pasa(mundo, q, operacion)} == CORREDOR[operacion]
    # Cada quien, la suya: la del panel no es de este ámbito y sigue abierta.
    assert mundo.puesto.panel.get("/api/admin/area/resumen").status_code == 200
    for quien in CUENTA:
        assert mundo.clientes[quien].get("/api/area/yo").status_code == 401
