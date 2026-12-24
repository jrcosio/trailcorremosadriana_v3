"""US7 · Lo que se guarda de una persona, en un archivo para ella (FR-028 a FR-030, SC-008)."""

import io
import json
import time

import pytest

from app import cli
from app.correo.plantillas import PLANTILLAS
from app.services import mis_datos
from app.services.inventario import CON_DATOS
from tests.conftest import (
    PASSWORD_CUENTA,
    conceder,
    consultar,
    crear_cliente,
    crear_cuenta,
    entrar_cuenta,
    escribir_cuenta,
)
from tests.personas import Persona, dos_personas

DATOS = "/api/area/yo/datos"


def descargas(url: str) -> list[tuple]:
    return [
        tuple(f)
        for f in consultar(
            url,
            "SELECT actor_tipo, actor_id, entidad, entidad_id, motivo, datos FROM auditoria "
            "WHERE accion = 'cuenta.datos_descargados' ORDER BY id",
        )
    ]


@pytest.fixture
def personas(puesto, tmp_path) -> tuple[Persona, Persona]:
    return dos_personas(puesto, tmp_path)


def test_el_archivo_tiene_lo_suyo_y_nada_de_nadie_mas(personas, puesto):
    z, b = personas
    r = z.c.get(DATOS)
    assert r.status_code == 200, r.text
    d = r.json()

    assert (
        d["cuenta"].items()
        >= {
            "nombre": "Zoraida",
            "apellidos": "Quintanilla Bermejo",
            "correo": "zoraida@example.test",
            "correo_nuevo_sin_confirmar": "nuevo-zoraida@example.test",
            "telefono": "+34 612 345 678",
            "talla_camiseta": "M",
            "talla_sudadera": "L",
            "acepta_novedades": True,
            "visible_en_listados": True,
            "condiciones_version": "pendiente",
            "estado": "activa",
        }.items()
    )
    [(numero,)] = consultar(puesto.base, "SELECT numero FROM socios WHERE cuenta_id = :c", c=z.id)
    assert d["membresia"]["numero"] == numero
    assert d["membresia"]["renovacion"] == "automatica"
    assert [(a["origen"], a["importe_euros"]) for a in d["membresia"]["anualidades"]] == [
        ("manual", 20.0),
        ("manual", 20.0),
        ("stripe", 20.0),
    ]
    assert [a["revocada_en"] is None for a in d["membresia"]["anualidades"]] == [True, False, True]
    assert len(d["membresia"]["carnets"]) == 1
    assert [(p["finalidad"], p["importe_euros"], p["estado"]) for p in d["pagos"]] == [
        ("cuota_renovacion", 20.0, "pagado"),
        ("pedido_articulo", 15.0, "pagado"),
    ]
    assert [(s["importe_euros"], s["desactivada_en"]) for s in d["renovaciones"]] == [(20.0, None)]
    assert [a["importe_euros"] for a in d["aceptaciones"]] == [20.0]
    assert {a["tipo"] for a in d["avisos"]} == {"renovacion"}
    asuntos = {c["asunto"] for c in d["correos"]}
    assert asuntos >= {"Novedades adiaroz", "Confirma tu correo nuevo", "Pedido confirmado"}
    [solicitud, _] = d["pasaporte"]["solicitudes"]
    assert (solicitud["dorsal"], solicitud["comentario"]) == (
        "101",
        "Comentario privado de zoraida",
    )
    assert [(a["pregunta"], a["respuesta"]) for a in solicitud["aclaraciones"]] == [
        ("Pregunta a zoraida", "Respuesta de zoraida")
    ]
    assert [(p["edicion"], p["dorsal"]) for p in d["pasaporte"]["participaciones"]] == [
        (2025, "102")
    ]
    assert [q["titulo"] for q in d["quedadas"]["organizadas"]] == [
        "Salida pasada adiaroz",
        "Salida proxima adiaroz",
    ]
    assert {q["quedada"] for q in d["quedadas"]["inscripciones"]} == {
        "Salida pasada atreb",
        "Salida proxima atreb",
        "Salida de la asociación",
        "Salida sin plaza",
    }
    assert [x["hasta"] is None for x in d["designaciones"]] == [False, True]
    assert [x["titulo"] for x in d["rutas"]] == ["Ruta adiaroz"]
    assert [(p["articulo"], p["precio_euros"]) for p in d["pedidos"]] == [
        ("Sudadera adiaroz", 15.0),
        ("Pulsera adiaroz", 0.0),
        ("Gorra ficticia", 0.0),
    ]
    assert [a["nombre"] for a in d["archivos"]] == [
        "vuelta-zoraida.gpx",
        "ruta-zoraida.gpx",
        "suelto-zoraida.gpx",
    ]
    assert d["sesiones"] and all(s["inicio"] for s in d["sesiones"])
    acciones = {(a["accion"], a["quien"]) for a in d["actividad"]}
    assert ("anualidad.revocada", "la administración") in acciones
    assert any(quien == "tú" for _, quien in acciones)

    # Berta aparece solo donde se apuntó a sus quedadas: su nombre y lo suyo, en ningún sitio.
    texto = r.text.lower()
    for ajeno in [*b.suyos, *b.internos, "Pulsera atreb", "Ruta atreb"]:
        assert ajeno.lower() not in texto, ajeno
    # Ni notas internas ni motivos de la administración.
    for interno in z.internos:
        assert interno.lower() not in texto, interno


def test_no_lleva_claves_ni_identificadores_de_stripe(personas, puesto):
    z, _ = personas
    texto = z.c.get(DATOS).text
    secretos = [
        *consultar(puesto.base, "SELECT hash_password FROM cuentas"),
        *consultar(puesto.base, "SELECT token_hash FROM sesiones_cuenta"),
        *consultar(puesto.base, "SELECT token_hash FROM tokens_cuenta"),
        *consultar(puesto.base, "SELECT token_hash FROM carnets"),
        *consultar(puesto.base, "SELECT stripe_checkout_id FROM pagos"),
        *consultar(puesto.base, "SELECT stripe_subscription_id FROM suscripciones"),
        *consultar(puesto.base, "SELECT clave FROM archivos_privados"),
        *consultar(puesto.base, "SELECT datos->>'enlace' FROM correos WHERE datos ? 'enlace'"),
    ]
    assert len(secretos) > 15
    for (secreto,) in secretos:
        assert secreto and secreto not in texto
    for prefijo in ("cus_", "sub_", "cs_test", "price_", "$argon2", "token="):
        assert prefijo not in texto, prefijo


def test_el_archivo_dice_que_contiene_y_se_descarga(cliente_cuenta, base_con_cuenta):
    r = cliente_cuenta.get(DATOS)
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/json"
    assert r.headers["cache-control"] == "private, no-store"
    assert r.headers["content-disposition"] == 'attachment; filename="mis-datos-penasagra.json"'
    d = r.json()
    assert list(d)[0] == "acerca_de"
    assert d["acerca_de"]["contiene"] == mis_datos.CONTIENE
    assert d["acerca_de"]["no_contiene"] == mis_datos.NO_CONTIENE
    # Se lee con cualquier editor: con sangría y con sus tildes.
    assert '\n  "cuenta": {' in r.text and "Peñasagra" in r.text
    [(cuenta_id,)] = consultar(base_con_cuenta, "SELECT id FROM cuentas")
    assert descargas(base_con_cuenta) == [
        ("cuenta", cuenta_id, "cuenta", str(cuenta_id), None, {"origen": "perfil"})
    ]


def test_una_cuenta_recien_creada_tiene_todas_las_secciones_vacias(cliente_cuenta):
    d = cliente_cuenta.get(DATOS).json()
    assert d["membresia"] == {"numero": None, "anualidades": [], "carnets": []}
    assert d["pasaporte"] == {"solicitudes": [], "participaciones": []}
    assert d["quedadas"] == {"organizadas": [], "inscripciones": []}
    for vacia in (
        "pagos", "renovaciones", "aceptaciones", "avisos", "correos", "designaciones", "rutas",
        "pedidos", "archivos", "actividad",
    ):  # fmt: skip
        assert d[vacia] == [], vacia
    assert len(d["sesiones"]) == 1


def test_cada_tabla_del_inventario_sale_en_una_seccion_o_dice_por_que_no():
    secciones = {*mis_datos.SECCIONES, "archivos"}
    assert {t.archivo for t in CON_DATOS.values() if t.archivo} == secciones
    assert all(bool(t.archivo) != bool(t.fuera) for t in CON_DATOS.values())


def test_cada_correo_tiene_un_nombre_que_se_entiende():
    """Los de un envío masivo llevan su asunto."""
    assert set(mis_datos.CORREOS) == set(PLANTILLAS) - {"envio"}


# ── Quién puede pedirlos ─────────────────────────────────────────────────────────────────────


def test_sin_confirmar_el_correo_tambien_se_puede(base_migrada):
    crear_cuenta(base_migrada, verificada=False)
    with crear_cliente(base_migrada) as c:
        assert entrar_cuenta(c).status_code == 200
        assert c.get(DATOS).json()["cuenta"]["correo_confirmado_en"] is None


def test_sin_sesion_no(base_con_cuenta):
    with crear_cliente(base_con_cuenta) as c:
        assert c.get(DATOS).status_code == 401
    assert descargas(base_con_cuenta) == []


def test_con_la_sesion_del_panel_tampoco(cliente_admin):
    assert cliente_admin.get(DATOS).status_code == 401


def test_con_el_area_apagada_no_existe(base_con_cuenta):
    with crear_cliente(base_con_cuenta, area_activa="no") as c:
        assert c.get(DATOS).status_code == 404


def test_tras_suspender_o_darse_de_baja_la_sesion_ya_no_vale(cliente_cuenta, base_con_cuenta):
    r = escribir_cuenta(
        cliente_cuenta, "POST", "/api/area/yo/baja", json={"password": PASSWORD_CUENTA}
    )
    assert r.status_code == 200
    assert cliente_cuenta.get(DATOS).status_code == 401


def test_cinco_por_hora(cliente_cuenta, base_con_cuenta):
    assert [cliente_cuenta.get(DATOS).status_code for _ in range(6)] == [200] * 5 + [429]
    assert len(descargas(base_con_cuenta)) == 5


def test_con_mucha_actividad_tarda_menos_de_cinco_segundos(cliente_cuenta, base_con_cuenta):
    """SC-008: diez años de correos y de actividad, mucho más de lo que tendrá nadie."""
    [(cuenta_id,)] = consultar(base_con_cuenta, "SELECT id FROM cuentas")
    conceder(base_con_cuenta, cuenta_id)
    for sql in (
        "INSERT INTO correos (cuenta_id, destinatario, plantilla, estado) "
        "SELECT :c, 'ana@example.test', 'vencimiento', 'enviado' FROM generate_series(1, 5000)",
        "INSERT INTO auditoria (actor_tipo, actor_id, accion, entidad, entidad_id) "
        "SELECT 'cuenta', :c, 'cuenta.perfil', 'cuenta', '0' FROM generate_series(1, 20000)",
        "INSERT INTO auditoria (actor_tipo, actor_id, accion, entidad, entidad_id) "
        "SELECT 'cuenta', :c + 1, 'cuenta.perfil', 'cuenta', '0' FROM generate_series(1, 200000)",
    ):
        consultar(base_con_cuenta, sql, c=cuenta_id)
    inicio = time.monotonic()
    d = cliente_cuenta.get(DATOS).json()
    assert time.monotonic() - inicio < 5
    assert len(d["correos"]) == 5000 and len(d["actividad"]) >= 20000


# ── La orden del servidor (FR-030) ───────────────────────────────────────────────────────────


def exportar(url: str, *args: str) -> tuple[int, str, str]:
    salida, errores = io.StringIO(), io.StringIO()
    codigo = cli.main(["exportar-datos", *args], database_url=url, salida=salida, errores=errores)
    return codigo, salida.getvalue(), errores.getvalue()


def test_la_orden_da_lo_mismo_que_el_perfil(cliente_cuenta, base_con_cuenta):
    [(cuenta_id,)] = consultar(base_con_cuenta, "SELECT id FROM cuentas")
    del_perfil = cliente_cuenta.get(DATOS).json()
    for args in (("--cuenta", str(cuenta_id)), ("--correo", " Ana@Example.test ")):
        codigo, salida, errores = exportar(base_con_cuenta, *args)
        assert codigo == 0, errores
        d = json.loads(salida)
        for datos in (d, del_perfil):
            datos["acerca_de"].pop("generado_en", None)
            datos["actividad"] = []
        assert d == del_perfil
        # Lo que se le dice al operador no se mezcla con el archivo ni lleva datos de nadie.
        assert f"cuenta {cuenta_id}" in errores and "ana" not in errores.lower()
    assert (
        descargas(base_con_cuenta)[1:]
        == [("sistema", None, "cuenta", str(cuenta_id), None, {"origen": "operador"})] * 2
    )


@pytest.mark.parametrize("args", [("--cuenta", "999"), ("--correo", "nadie@example.test")])
def test_la_orden_con_una_cuenta_que_no_existe(base_con_cuenta, args):
    codigo, salida, errores = exportar(base_con_cuenta, *args)
    assert (codigo, salida, errores) == (1, "", "La cuenta no existe.\n")
    assert descargas(base_con_cuenta) == []


@pytest.mark.parametrize("args", [(), ("--cuenta", "1", "--correo", "ana@example.test")])
def test_la_orden_pide_una_cuenta_y_solo_una(base_con_cuenta, args):
    with pytest.raises(SystemExit) as salida:
        exportar(base_con_cuenta, *args)
    assert salida.value.code == 2
