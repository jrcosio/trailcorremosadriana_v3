"""Feature 024 · US1 y FR-019: redactar, cambiar, duplicar y probar (T014)."""

import pytest

from app.services import envios
from app.services.errores import Conflicto
from tests import publicado
from tests.conftest import (
    consultar,
    correos_encolados,
    crear_admin,
    crear_cliente,
    entrar,
    escribir,
)
from tests.corredores import admin_de
from tests.oficina import (
    PANEL,
    acciones,
    alta,
    cambiar,
    confirmar,
    cuerpo,
    hacer,
    panel,
    persona,
    plan,
    ver,
)
from tests.test_ventajas_concurrencia import _a_la_vez


def revisa(campo: str) -> str:
    return f"Revisa el campo «{campo}»"


@pytest.fixture
def base(base_con_admin):
    return base_con_admin


@pytest.fixture
def c(base):
    with panel(base) as cliente:
        yield cliente


# ── Alta ─────────────────────────────────────────────────────────────────────────────────────


def test_basta_con_el_asunto(c, base):
    """FR-001 y FR-002: en borrador, de novedades, a los socios, y nadie recibe nada."""
    e = escribir(c, "POST", PANEL, json={"asunto": "  Solo un asunto  "}).json()
    assert (e["asunto"], e["cuerpo"], e["estado"], e["version"]) == (
        "Solo un asunto",
        "",
        "borrador",
        1,
    )
    assert (e["categoria"], e["audiencia"], e["plan_id"]) == ("novedades", "socios", None)
    assert e["falta"] == ["Escribe el texto."]
    assert (e["autor"], e["publicacion"], e["aviso"], e["sale_en"]) == ("admin", None, None, None)
    assert set(e["cifras"].values()) == {0} and e["omitidos"] == []
    assert correos_encolados(base) == []
    assert acciones(base) == [("administrador", "envio.creado", {})]


def test_alta_completa(c, base):
    colaborador = plan(base, "colaborador")
    p = publicado.publicacion(base, audiencia="cuentas")
    e = alta(
        c,
        cuerpo="Uno\r\ndos\r\n\r\ntres  ",
        audiencia="modalidad",
        plan_id=colaborador,
        publicacion_id=p,
    )
    assert e["cuerpo"] == "Uno\ndos\n\ntres"
    assert (e["audiencia"], e["plan_id"], e["modalidad"]) == (
        "modalidad",
        colaborador,
        "Colaborador",
    )
    assert e["publicacion"] == {
        "id": p,
        "titulo": "Entrada inventada",
        "audiencia": "cuentas",
        "estado": "publicada",
    }
    assert e["falta"] == [] and ver(c, e) == e


@pytest.mark.parametrize(
    ("campo", "valor", "etiqueta"),
    [
        ("asunto", "ab", "asunto"),
        ("asunto", "a" * 151, "asunto"),
        ("asunto", "Uno\ndos", "asunto"),
        ("asunto", "   ", "asunto"),
        ("asunto", None, "asunto"),
        ("cuerpo", "a" * 10_001, "texto"),
        ("cuerpo", "Uno\x00", "texto"),
        ("cuerpo", 3, "texto"),
        ("categoria", "publicidad", "tipo de envío"),
        ("audiencia", "inscritos", "destinatarios"),
        ("plan_id", 0, "modalidad"),
        ("plan_id", "1", "modalidad"),
        ("plan_id", 2**31, "modalidad"),
        ("publicacion_id", True, "publicación enlazada"),
        ("publicacion_id", 99, "publicación enlazada"),
    ],
)
def test_lo_que_no_vale_dice_que_campo_es(c, base, campo, valor, etiqueta):
    """FR-002: igual al crear y al editar, y sin guardar nada."""
    r = escribir(c, "POST", PANEL, json=cuerpo(**{campo: valor}))
    assert r.status_code == 400 and r.json()["error"].startswith(revisa(etiqueta)), r.text
    e = alta(c)
    r = cambiar(c, e, **{campo: valor})
    assert r.status_code == 400 and r.json()["error"].startswith(revisa(etiqueta)), r.text
    assert ver(c, e) == e


def test_los_limites_valen(c):
    e = alta(c, asunto="a" * 150, cuerpo="ñ" * 10_000)
    assert len(e["asunto"]) == 150 and len(e["cuerpo"]) == 10_000
    assert alta(c, asunto="abc")["asunto"] == "abc"


@pytest.mark.parametrize("campo", ["estado", "programado_para", "destinatarios", "correos", "id"])
def test_no_se_puede_poner_nada_mas(c, campo):
    """FR-007: tampoco direcciones ni listas."""
    r = escribir(c, "POST", PANEL, json=cuerpo(**{campo: "x"}))
    assert r.status_code == 400


# ── A quién ──────────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("audiencia", ["antiguos", "cuentas"])
def test_la_informacion_solo_va_a_socios(c, audiencia):
    """FR-009, al crear y por cualquiera de los dos lados al editar."""
    r = escribir(c, "POST", PANEL, json=cuerpo(categoria="informacion", audiencia=audiencia))
    assert r.status_code == 400 and r.json()["error"] == envios.SOLO_A_SOCIOS
    e = alta(c, audiencia=audiencia)
    assert cambiar(c, e, categoria="informacion").json()["error"] == envios.SOLO_A_SOCIOS
    e = alta(c, categoria="informacion")
    assert cambiar(c, e, audiencia=audiencia).json()["error"] == envios.SOLO_A_SOCIOS
    r = cambiar(c, alta(c, audiencia=audiencia), categoria="informacion", audiencia="socios")
    assert r.status_code == 200


def test_la_modalidad_va_con_su_audiencia(c, base):
    base_id = plan(base)
    for datos, error in (
        ({"audiencia": "modalidad"}, envios.SIN_MODALIDAD),
        ({"audiencia": "modalidad", "plan_id": 99}, envios.SIN_MODALIDAD),
        ({"plan_id": base_id}, envios.SOBRA_MODALIDAD),
    ):
        r = escribir(c, "POST", PANEL, json=cuerpo(**datos))
        assert (r.status_code, r.json()["error"]) == (400, error)
    e = alta(c, audiencia="modalidad", plan_id=base_id)
    assert cambiar(c, e, plan_id=None).json()["error"] == envios.SIN_MODALIDAD
    r = cambiar(c, e, audiencia="cuentas", plan_id=base_id)
    assert r.json()["error"] == envios.SOBRA_MODALIDAD
    # Al pasar a otra audiencia, la modalidad se quita sola.
    e = cambiar(c, e, audiencia="cuentas").json()
    assert (e["audiencia"], e["plan_id"], e["modalidad"]) == ("cuentas", None, None)


# ── La publicación enlazada (FR-032) ─────────────────────────────────────────────────────────


@pytest.mark.parametrize("estado", ["borrador", "retirada"])
def test_solo_se_elige_una_publicada(c, base, estado):
    p = publicado.publicacion(base, estado=estado)
    r = escribir(c, "POST", PANEL, json=cuerpo(publicacion_id=p))
    assert (r.status_code, r.json()["error"]) == (400, envios.NO_PUBLICADA)
    r = cambiar(c, alta(c), publicacion_id=p)
    assert (r.status_code, r.json()["error"]) == (400, envios.NO_PUBLICADA)


def test_una_para_socios_en_un_envio_a_mas_gente(c, base):
    """Se guarda, para poder corregirlo, pero dice que falta."""
    p = publicado.publicacion(base, audiencia="socios")
    e = alta(c, audiencia="cuentas", publicacion_id=p)
    assert e["falta"] == [envios.ES_PARA_SOCIOS.texto]
    assert "Entrada inventada" not in c.get(f"{PANEL}/{e['id']}/vista-previa").text
    e = cambiar(c, e, audiencia="socios").json()
    assert e["falta"] == []
    assert "Entrada inventada" in c.get(f"{PANEL}/{e['id']}/vista-previa").text


def test_retirarla_se_nota_y_lo_demas_se_puede_cambiar(c, base):
    p = publicado.publicacion(base)
    e = alta(c, publicacion_id=p)
    f = c.get(f"{publicado.PANEL}/{p}").json()
    assert publicado.hacer(c, f, "retirar", motivo="Una errata").status_code == 200
    e = ver(c, e)
    assert e["falta"] == [envios.LA_PUBLICACION.texto] and e["publicacion"]["estado"] == "retirada"
    # El formulario la vuelve a mandar tal cual.
    r = cambiar(c, e, asunto="Otro asunto", publicacion_id=p)
    assert r.status_code == 200, r.text
    assert cambiar(c, r.json(), publicacion_id=None).json()["falta"] == []


def test_borrarla_devuelve_a_borrador_lo_que_no_ha_salido(c, base):
    """T013: nadie manda sin saberlo un correo que decía «leed esto» y ya no enlaza nada."""
    persona(base, "ana@example.test")
    p = publicado.publicacion(base)
    borrador = alta(c, publicacion_id=p)
    programado = confirmar(c, alta(c, publicacion_id=p)).json()
    ajeno = alta(c)
    f = publicado.hacer(c, c.get(f"{publicado.PANEL}/{p}").json(), "retirar", motivo="x" * 5).json()
    assert escribir(c, "DELETE", f"{publicado.PANEL}/{p}?version={f['version']}").status_code == 204
    for antes in (borrador, programado):
        e = ver(c, antes)
        assert (e["estado"], e["publicacion"], e["programado_para"]) == ("borrador", None, None)
        assert e["version"] == antes["version"] + 1
        assert e["aviso"] == envios.AVISOS_TEXTO["publicacion_no_disponible"]
    assert ver(c, ajeno) == ajeno
    assert [a[1] for a in acciones(base)[-2:]] == ["envio.editado", "envio.devuelto"]
    # El aviso se va al tocarlo.
    assert cambiar(c, ver(c, borrador), asunto="Otro asunto").json()["aviso"] is None


# ── Edición ──────────────────────────────────────────────────────────────────────────────────


def test_solo_cambia_lo_que_llega(c, base):
    e = alta(c)
    r = cambiar(c, e, asunto="Otro asunto")
    nuevo = r.json()
    assert (nuevo["asunto"], nuevo["cuerpo"], nuevo["version"]) == ("Otro asunto", e["cuerpo"], 2)
    # Sin cambios, ni versión ni auditoría.
    assert cambiar(c, nuevo, asunto="Otro asunto").json()["version"] == 2
    assert acciones(base)[1:] == [("administrador", "envio.editado", {"campos": ["asunto"]})]


def test_una_version_anticuada_no_sobrescribe(c):
    e = alta(c)
    cambiar(c, e, asunto="De la primera persona")
    r = cambiar(c, e, asunto="De la segunda")
    assert r.status_code == 409 and "Otra persona" in r.json()["error"]
    assert ver(c, e)["asunto"] == "De la primera persona"
    assert escribir(c, "DELETE", f"{PANEL}/{e['id']}?version=1").status_code == 409


def test_dos_ediciones_a_la_vez(c, base):
    e, admin = alta(c), admin_de(base)
    errores = _a_la_vez(
        base,
        *(
            lambda db, i=i: envios.editar(db, e["id"], 1, {"asunto": f"N.º {i}"}, admin)
            for i in (1, 2)
        ),
    )
    assert sorted(type(x) for x in errores if x) == [Conflicto]
    assert ver(c, e)["version"] == 2


@pytest.mark.parametrize("estado", ["programado", "enviando", "enviado", "detenido", "cancelado"])
def test_solo_un_borrador_se_edita_y_se_borra(c, base, estado):
    """FR-005 y FR-017, diciendo cómo está ahora."""
    e = alta(c)
    fechas = {
        "programado": "programado_para = now()",
        "enviando": "programado_para = now(), iniciado_en = now()",
        "cancelado": "programado_para = now(), terminado_en = now()",
    }.get(estado, "programado_para = now(), iniciado_en = now(), terminado_en = now()")
    consultar(base, f"UPDATE envios SET estado = '{estado}', {fechas}")
    dice = f"ahora está «{envios.ESTADOS_TEXTO[estado]}»"
    for r in (
        cambiar(c, e, asunto="Otro asunto"),
        escribir(c, "DELETE", f"{PANEL}/{e['id']}?version=1"),
        hacer(c, e, "enviar", destinatarios=1),
    ):
        assert r.status_code == 409 and dice in r.json()["error"], r.text
    assert ver(c, e)["asunto"] == e["asunto"] and ver(c, e)["falta"] == []


def test_borrar_un_borrador(c, base):
    e = alta(c)
    assert escribir(c, "DELETE", f"{PANEL}/{e['id']}?version=1").status_code == 204
    assert c.get(f"{PANEL}/{e['id']}").status_code == 404
    assert acciones(base)[-1] == ("administrador", "envio.borrado", {"asunto": e["asunto"]})


@pytest.mark.parametrize(
    ("metodo", "ruta"),
    [("PATCH", ""), ("POST", "/enviar"), ("POST", "/cancelar"), ("POST", "/detener")]
    + [("POST", "/borrador"), ("POST", "/reintentar"), ("POST", "/duplicar"), ("POST", "/prueba")],
)
def test_uno_que_no_existe(c, metodo, ruta):
    datos = {"version": 1, **({"destinatarios": 1} if ruta == "/enviar" else {})}
    if ruta == "/prueba":
        datos = {"correo": "ana@example.test"}
    r = escribir(c, metodo, f"{PANEL}/99{ruta}", json=datos)
    assert (r.status_code, r.json()["error"]) == (404, envios.NO_EXISTE)


# ── Duplicar (FR-019) ────────────────────────────────────────────────────────────────────────


def test_duplicar_uno_cancelado(c, base):
    persona(base, "ana@example.test", modalidad="colaborador")
    p = publicado.publicacion(base)
    datos = {"audiencia": "modalidad", "plan_id": plan(base, "colaborador"), "publicacion_id": p}
    e = confirmar(c, alta(c, **datos)).json()
    e = hacer(c, e, "cancelar").json()
    r = escribir(c, "POST", f"{PANEL}/{e['id']}/duplicar")
    copia = r.json()
    assert r.status_code == 201 and copia["id"] != e["id"]
    iguales = ("asunto", "cuerpo", "categoria", "audiencia", "plan_id", "publicacion")
    assert {k: copia[k] for k in iguales} == {k: e[k] for k in iguales}
    assert (copia["estado"], copia["version"], copia["programado_para"]) == ("borrador", 1, None)
    assert set(copia["cifras"].values()) == {0}
    assert acciones(base)[-1] == ("administrador", "envio.duplicado", {"de": e["id"]})
    assert ver(c, e) == e


# ── La prueba (FR-006, R17) ──────────────────────────────────────────────────────────────────


def _probar(c, e, correo="Prueba@Example.test "):
    return escribir(c, "POST", f"{PANEL}/{e['id']}/prueba", json={"correo": correo})


def test_una_prueba_llega_solo_a_quien_se_dice(c, base):
    persona(base, "ana@example.test")
    p = publicado.publicacion(base)
    e = alta(c, publicacion_id=p)
    r = _probar(c, e)
    assert (r.status_code, r.json()) == (202, {"ok": True})
    [encolado] = correos_encolados(base)
    assert (encolado["destinatario"], encolado["cuenta_id"]) == ("prueba@example.test", None)
    datos = encolado["datos"]
    assert datos["prueba"] is True and datos["asunto"] == e["asunto"]
    assert datos["baja"].endswith("/area-penasagra/comunicaciones/baja?token=prueba")
    assert datos["publicacion"]["url"].endswith(f"/area-penasagra/asociacion/{p}")
    # Ni el envío ni sus cifras cambian, y la auditoría no dice a qué dirección.
    assert ver(c, e) == e
    assert acciones(base)[-1] == ("administrador", "envio.probado", {})
    assert consultar(base, "SELECT envio_id FROM correos") == [(None,)]


def test_una_prueba_de_informacion_con_el_ajuste_apagado(c):
    """FR-010: se puede redactar y probar."""
    assert _probar(c, alta(c, categoria="informacion")).status_code == 202


@pytest.mark.parametrize("correo", ["", "ana", "ana@", "a@b.test, c@d.test", "a@b.test\nx", None])
def test_la_direccion_de_la_prueba_tiene_que_valer(c, base, correo):
    r = _probar(c, alta(c), correo)
    assert r.status_code == 400
    assert r.json()["error"].startswith(revisa("dirección de la prueba"))
    assert correos_encolados(base) == []


def test_sin_texto_o_ya_en_marcha_no_hay_prueba(c, base):
    r = _probar(c, alta(c, cuerpo=""))
    assert (r.status_code, r.json()["error"]) == (409, envios.SIN_TEXTO_DE_PRUEBA)
    persona(base, "ana@example.test")
    e = confirmar(c, alta(c)).json()
    assert _probar(c, e).status_code == 202
    e = hacer(c, e, "cancelar").json()
    assert "«Cancelado»" in _probar(c, e).json()["error"]


def test_diez_pruebas_por_hora_y_administrador(c, base):
    e = alta(c)
    assert [_probar(c, e).status_code for _ in range(11)] == [202] * 10 + [429]
    assert _probar(c, e).headers["Retry-After"]
    crear_admin(base, "otra")
    with crear_cliente(base) as otra:
        entrar(otra, "otra")
        assert _probar(otra, e).status_code == 202
    consultar(base, "UPDATE limites_login SET inicio = inicio - interval '61 minutes'")
    assert _probar(c, e).status_code == 202


# ── La vista previa (FR-004) ─────────────────────────────────────────────────────────────────


def test_la_vista_previa_es_lo_que_llegara(c, base):
    e = alta(c, cuerpo="Uno, con https://ejemplo.test/a.\n\nDos <b>tal cual</b>")
    v = c.get(f"{PANEL}/{e['id']}/vista-previa").json()
    url = "https://ejemplo.test/a"
    assert v["asunto"] == e["asunto"]
    assert v["bloques"] == [
        {"texto": "Hola, Nombre de ejemplo:"},
        {"partes": [{"texto": "Uno, con "}, {"texto": url, "url": url}, {"texto": "."}]},
        {"partes": [{"texto": "Dos <b>tal cual</b>"}]},
    ]
    assert "novedades" in v["pie"][0]["texto"]
    assert v["pie"][-1]["partes"][0]["texto"] == "Dejar de recibir las novedades"
    assert correos_encolados(base) == []
