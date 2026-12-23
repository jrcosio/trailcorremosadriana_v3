"""Feature 022 · US1: campañas y artículos en el panel (T009; FR-001 a FR-006 y FR-044)."""

import pytest

from app.services import campanas
from app.services.errores import Conflicto
from tests.conftest import crear_cliente, escribir, escribir_cuenta, preparar_rutas
from tests.corredores import admin_de
from tests.encargos import (
    CONDICIONES,
    FOTO,
    PANEL_ARTICULOS,
    PANEL_CAMPANAS,
    TALLAS,
    Puesto,
    cuerpo_articulo,
    cuerpo_campana,
    en,
)
from tests.test_ventajas_concurrencia import _a_la_vez, _uno_solo


def _crear(p: Puesto, **cambios):
    return p.en_panel("POST", PANEL_CAMPANAS, **cuerpo_campana(**cambios))


def _editar(p: Puesto, id_: int, version: int = 1, **cambios):
    return p.en_panel("PATCH", f"{PANEL_CAMPANAS}/{id_}", version=version, **cambios)


def _abrir(p: Puesto, id_: int, version: int = 1):
    return p.en_panel("POST", f"{PANEL_CAMPANAS}/{id_}/abrir", version=version)


def _borrar(p: Puesto, ruta: str, version: int = 1):
    return escribir(p.panel, "DELETE", ruta, params={"version": version})


def _articulo(p: Puesto, campana_id: int, **cambios):
    return p.en_panel(
        "POST", f"{PANEL_CAMPANAS}/{campana_id}/articulos", **cuerpo_articulo(**cambios)
    )


def _cambiar_articulo(p: Puesto, articulo: dict, **cambios):
    datos = {k: v for k, v in articulo.items() if k not in ("id", "pedidos")}
    return p.en_panel("PATCH", f"{PANEL_ARTICULOS}/{articulo['id']}", **{**datos, **cambios})


def _error(r) -> tuple[int, str]:
    return r.status_code, r.json()["error"]


# ── Campañas ─────────────────────────────────────────────────────────────────────────────────


def test_solo_con_el_titulo_queda_en_borrador(puesto):
    r = puesto.en_panel("POST", PANEL_CAMPANAS, titulo="  Pulseras de prueba ")
    assert r.status_code == 201, r.text
    c = r.json()
    assert (c["titulo"], c["situacion"], c["situacion_texto"], c["version"]) == (
        "Pulseras de prueba",
        "borrador",
        "Borrador",
        1,
    )
    assert (c["inicio"], c["fin"], c["condiciones"], c["fabricacion"]) == (None, None, "", False)
    assert (c["articulos"], c["tabla_unidades"], c["unidades"]) == ([], [], 0)
    assert c["falta"] == [*campanas.OBLIGATORIOS.values(), campanas.UN_ARTICULO]
    # Completa, también: abrirla es siempre otra decisión (FR-002).
    completa = _crear(puesto).json()
    assert completa["situacion"] == "borrador"
    assert completa["falta"] == [campanas.UN_ARTICULO]
    assert (completa["inicio"], completa["fin"]) == (
        "2099-03-01T09:00:00.000Z",
        "2099-03-31T21:59:00.000Z",
    )
    listado = puesto.panel.get(PANEL_CAMPANAS).json()
    assert [f["id"] for f in listado["campanas"]] == [completa["id"], c["id"]]
    assert listado["total"] == 2


@pytest.mark.parametrize(
    ("campo", "valor", "etiqueta"),
    [
        ("titulo", "ab", "título"),
        ("titulo", "x" * 121, "título"),
        ("titulo", None, "título"),
        ("descripcion", "x" * 2001, "descripción"),
        ("inicio", "mañana", "inicio del plazo"),
        ("fin", "2099-13-01T10:00", "fin del plazo"),
        ("fin", "2099-03-01T10:00", "fin del plazo"),  # el mismo instante que el inicio
        ("recogida", "x" * 301, "lugar y modo de recogida"),
        ("recogida_fechas", "x" * 301, "fechas de recogida"),
        ("condiciones", "x" * 5001, "condiciones"),
        ("fabricacion", "sí", "encarga fabricación"),
        ("estado", "abierta", "estado"),
    ],
)
def test_limites_de_la_campana(puesto, campo, valor, etiqueta):
    """Al crear y al editar se rechaza lo mismo, nombrando el campo que se ve."""
    r = _crear(puesto, **{campo: valor})
    assert r.status_code == 400 and f"«{etiqueta}»" in r.json()["error"], r.text
    assert puesto.contar("campanas") == 0
    c = _crear(puesto).json()
    r = _editar(puesto, c["id"], **{campo: valor})
    assert r.status_code == 400 and f"«{etiqueta}»" in r.json()["error"], r.text
    assert puesto.ficha(c["id"]) == c


def test_los_limites_exactos_se_admiten(puesto):
    largos = {
        "titulo": "x" * 120,
        "descripcion": "d" * 2000,
        "recogida": "r" * 300,
        "recogida_fechas": "f" * 300,
        "condiciones": "c" * 5000,
    }
    c = _crear(puesto, **largos).json()
    assert {k: c[k] for k in largos} == largos


def test_abrir_dice_todo_lo_que_falta(puesto):
    c = puesto.en_panel("POST", PANEL_CAMPANAS, titulo="Vacía").json()
    codigo, mensaje = _error(_abrir(puesto, c["id"]))
    assert codigo == 409
    for falta in (*campanas.OBLIGATORIOS.values(), campanas.UN_ARTICULO):
        assert falta in mensaje
    assert puesto.ficha(c["id"])["situacion"] == "borrador"


@pytest.mark.parametrize(
    ("campo", "vacio", "falta"),
    [
        *((c, None if c in ("inicio", "fin") else "", t) for c, t in campanas.OBLIGATORIOS.items()),
        ("fin", "2020-02-01T10:00", campanas.FIN_PASADO),
    ],
)
def test_abrir_sin_un_dato(puesto, campo, vacio, falta):
    c = _crear(puesto, **{"inicio": "2020-01-01T10:00", campo: vacio}).json()
    assert _articulo(puesto, c["id"]).status_code == 201
    assert puesto.ficha(c["id"])["falta"] == [falta]
    assert _error(_abrir(puesto, c["id"])) == (409, f"Antes de abrir la campaña falta: {falta}.")


def test_abrir_exige_un_articulo_que_se_ofrezca(puesto):
    c = _crear(puesto).json()
    assert _error(_abrir(puesto, c["id"]))[0] == 409
    a = _articulo(puesto, c["id"], se_ofrece=False).json()
    assert puesto.ficha(c["id"])["falta"] == [campanas.UN_ARTICULO]
    assert _error(_abrir(puesto, c["id"]))[0] == 409
    assert _cambiar_articulo(puesto, a, se_ofrece=True).status_code == 200
    r = _abrir(puesto, c["id"])
    assert r.status_code == 200, r.text
    # El plazo empieza en 2099: abierta, pero programada.
    assert (r.json()["situacion"], r.json()["version"], r.json()["falta"]) == ("programada", 2, [])
    assert _error(_abrir(puesto, c["id"], 2)) == (409, campanas.YA_ABIERTA)


def test_una_abierta_no_se_queda_sin_sus_datos(puesto):
    c = puesto.campana()
    puesto.articulo(c)
    for campo, texto in campanas.OBLIGATORIOS.items():
        vacio = None if campo in ("inicio", "fin") else ""
        codigo, mensaje = _error(_editar(puesto, c, **{campo: vacio}))
        assert codigo == 400 and texto in mensaje
    codigo, mensaje = _error(_editar(puesto, c, condiciones="  ", recogida="\n"))
    assert codigo == 400
    assert mensaje.endswith("sin el lugar y modo de recogida ni las condiciones.")
    # Cambiar el plazo vale desde ese momento, también adelantarlo a algo ya pasado.
    puesto.cambiar("campanas", c, inicio=en(-900))
    r = _editar(puesto, c, fin="2025-01-01T10:00")
    assert (r.status_code, r.json()["situacion"]) == (200, "terminada")
    r = _editar(puesto, c, 2, fin="2099-01-01T10:00", titulo="Alargada")
    assert (r.json()["situacion"], r.json()["titulo"]) == ("abierta", "Alargada")


def test_las_condiciones_llevan_su_propia_version(puesto):
    c = _crear(puesto).json()

    def versiones() -> tuple[int, int]:
        from tests.conftest import consultar

        return tuple(consultar(puesto.base, "SELECT version, condiciones_version FROM campanas")[0])

    assert _editar(puesto, c["id"], 1, titulo="Otro título").json()["version"] == 2
    assert versiones() == (2, 1)
    assert _editar(puesto, c["id"], 2, condiciones="Otras.").json()["condiciones"] == "Otras."
    assert versiones() == (3, 2)
    # Guardar sin cambios no gasta versión ni deja rastro.
    antes = puesto.acciones("campana.")
    assert _editar(puesto, c["id"], 3, condiciones="Otras.").json()["version"] == 3
    assert (versiones(), puesto.acciones("campana.")) == ((3, 2), antes)


def test_una_cerrada_solo_cambia_la_recogida(puesto):
    c = puesto.campana(estado="cerrada")
    a = puesto.articulo(c)
    for cambio in ({"titulo": "Otra"}, {"fin": "2099-01-01T10:00"}, {"condiciones": "Otras"}):
        assert _error(_editar(puesto, c, **cambio)) == (409, campanas.CERRADA)
    r = _editar(puesto, c, recogida="Otro local inventado", recogida_fechas="En mayo")
    assert (r.status_code, r.json()["recogida"]) == (200, "Otro local inventado")
    assert _error(_editar(puesto, c, 2, recogida=""))[0] == 400
    ficha = puesto.ficha(c)["articulos"][0]
    assert _error(_articulo(puesto, c)) == (409, campanas.ARTICULOS_CERRADOS)
    assert _error(_cambiar_articulo(puesto, ficha, nombre="Otro")) == (
        409,
        campanas.ARTICULOS_CERRADOS,
    )
    assert _error(_borrar(puesto, f"{PANEL_ARTICULOS}/{a}")) == (409, campanas.ARTICULOS_CERRADOS)
    assert _error(_abrir(puesto, c, 2)) == (409, campanas.YA_ABIERTA)


def test_solo_se_borra_un_borrador(puesto):
    borrador = _crear(puesto).json()["id"]
    _articulo(puesto, borrador)
    assert _error(_borrar(puesto, f"{PANEL_CAMPANAS}/{borrador}", 2))[0] == 409
    assert _borrar(puesto, f"{PANEL_CAMPANAS}/{borrador}").status_code == 204
    assert (puesto.contar("campanas"), puesto.contar("articulos")) == (0, 0)
    for estado in ("abierta", "cerrada"):
        c = puesto.campana(estado=estado)
        assert _error(_borrar(puesto, f"{PANEL_CAMPANAS}/{c}")) == (409, campanas.SOLO_BORRADOR)
    r = _borrar(puesto, f"{PANEL_CAMPANAS}/999")
    assert _error(r) == (404, campanas.NO_EXISTE)


def test_filtro_y_paginas_del_listado(puesto):
    ids = {
        e: puesto.campana(estado=e, titulo=f"Es {e}") for e in ("borrador", "abierta", "cerrada")
    }

    def listar(**params):
        d = puesto.panel.get(PANEL_CAMPANAS, params=params).json()
        return [f["id"] for f in d["campanas"]], d["total"]

    assert listar() == ([ids["cerrada"], ids["abierta"], ids["borrador"]], 3)
    for estado, id_ in ids.items():
        assert listar(estado=estado) == ([id_], 1)
    assert listar(limite=1, desplazamiento=1) == ([ids["abierta"]], 3)
    for malo in ({"estado": "terminada"}, {"limite": 101}, {"desplazamiento": -1}):
        assert puesto.panel.get(PANEL_CAMPANAS, params=malo).status_code == 400, malo


# ── Artículos ────────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("cambios", "etiqueta"),
    [
        ({"nombre": "ab"}, "nombre del artículo"),
        ({"nombre": "x" * 121}, "nombre del artículo"),
        ({"foto": ""}, "foto"),
        ({"foto": "https://example.test/a.png"}, "foto"),
        ({"foto": "/media/" + "a" * 32 + ".pdf"}, "foto"),
        ({"descripcion": "x" * 1001}, "descripción"),
        ({"modalidad": "sorteo"}, "modalidad"),
        ({"precio_centimos": 1}, "precio"),
        ({"modalidad": "de_pago", "precio_centimos": 0}, "precio"),
        ({"modalidad": "de_pago", "precio_centimos": 49}, "precio"),
        ({"modalidad": "de_pago", "precio_centimos": 1_000_000}, "precio"),
        ({"modalidad": "de_pago", "precio_centimos": 12.5}, "precio"),
        ({"modalidad": "de_pago", "precio_centimos": "1200"}, "precio"),
        ({"variantes": ["S", "s"]}, "variantes"),
        ({"variantes": ["S", " "]}, "variantes"),
        ({"variantes": ["x" * 41]}, "variantes"),
        ({"variantes": [f"Talla {n}" for n in range(31)]}, "variantes"),
        ({"orden": -1}, "orden"),
        ({"orden": 10_000}, "orden"),
    ],
)
def test_limites_del_articulo(puesto, cambios, etiqueta):
    c = puesto.campana(estado="borrador")
    r = _articulo(puesto, c, **cambios)
    assert r.status_code == 400 and f"«{etiqueta}»" in r.json()["error"], r.text
    assert puesto.contar("articulos") == 0


def test_un_campo_que_no_existe_se_rechaza(puesto):
    c = puesto.campana(estado="borrador")
    assert _error(_articulo(puesto, c, unidades=5)) == (400, "Datos no válidos.")
    assert _error(_crear(puesto, unidades=5)) == (400, "Datos no válidos.")
    assert (puesto.contar("campanas"), puesto.contar("articulos")) == (1, 0)


def test_los_precios_y_variantes_que_si_valen(puesto):
    c = puesto.campana(estado="borrador")
    for precio in (50, 999_999):
        r = _articulo(puesto, c, modalidad="de_pago", precio_centimos=precio)
        assert (r.status_code, r.json()["precio_centimos"]) == (201, precio)
    r = _articulo(puesto, c, variantes=[" S ", "M", "x" * 40, *(f"T{n}" for n in range(27))])
    assert (r.status_code, r.json()["variantes"][:2], len(r.json()["variantes"])) == (
        201,
        ["S", "M"],
        30,
    )
    # Sin decir el orden, cada uno va detrás del anterior.
    assert [a["orden"] for a in puesto.ficha(c)["articulos"]] == [0, 1, 2]


def test_editar_exige_el_articulo_entero(puesto):
    c = puesto.campana(estado="borrador")
    a = _articulo(puesto, c, variantes=TALLAS).json()
    for campo in ("nombre", "descripcion", "variantes", "orden", "se_ofrece", "version"):
        datos = {k: v for k, v in a.items() if k not in ("id", "pedidos", campo)}
        r = puesto.en_panel("PATCH", f"{PANEL_ARTICULOS}/{a['id']}", **datos)
        assert r.status_code == 400, campo
    r = _cambiar_articulo(puesto, a, modalidad="de_pago", precio_centimos=1500, orden=4)
    assert r.json() == {
        **a,
        "modalidad": "de_pago",
        "precio_centimos": 1500,
        "orden": 4,
        "version": 2,
    }
    assert _error(_cambiar_articulo(puesto, a, nombre="Tarde"))[0] == 409
    assert _cambiar_articulo(puesto, r.json()).json()["version"] == 2


def test_un_articulo_con_pedidos_no_se_borra_y_no_los_cambia(puesto):
    c = puesto.campana()
    a, otro = puesto.articulo(c, variantes=TALLAS), puesto.articulo(c, "Vaso ficticio")
    puesto.socio()
    n = puesto.pedido("ana", a, variante="M")
    ficha = {x["id"]: x for x in puesto.ficha(c)["articulos"]}
    assert (ficha[a]["pedidos"], ficha[otro]["pedidos"]) == (1, 0)
    assert _error(_borrar(puesto, f"{PANEL_ARTICULOS}/{a}")) == (409, campanas.CON_PEDIDOS)
    antes = puesto.fila(n)
    r = _cambiar_articulo(
        puesto,
        ficha[a],
        nombre="Pulsera nueva",
        modalidad="de_pago",
        precio_centimos=900,
        variantes=["Única"],
        se_ofrece=False,
    )
    assert r.status_code == 200, r.text
    assert _editar(puesto, c, condiciones="Otras condiciones.").status_code == 200
    assert puesto.fila(n) == antes
    assert (antes["articulo_nombre"], antes["variante"], antes["condiciones"]) == (
        "Pulsera ficticia",
        "M",
        CONDICIONES,
    )
    # La variante retirada sigue contando en el encargo (R10).
    [u] = puesto.ficha(c)["tabla_unidades"]
    assert (u["variante"], u["unidades"]) == ("M", 1)


def test_una_abierta_no_se_queda_sin_articulos(puesto):
    c = puesto.campana()
    a, b = puesto.articulo(c), puesto.articulo(c, "Vaso ficticio")
    ficha = {x["id"]: x for x in puesto.ficha(c)["articulos"]}
    assert _cambiar_articulo(puesto, ficha[a], se_ofrece=False).status_code == 200
    ultimo = (409, campanas.ULTIMO_OFRECIDO)
    assert _error(_cambiar_articulo(puesto, ficha[b], se_ofrece=False)) == ultimo
    assert _error(_borrar(puesto, f"{PANEL_ARTICULOS}/{b}")) == ultimo
    assert _borrar(puesto, f"{PANEL_ARTICULOS}/{a}", 2).status_code == 204
    # En un borrador no hay esa regla.
    borrador = puesto.campana(estado="borrador")
    solo = puesto.articulo(borrador)
    assert _borrar(puesto, f"{PANEL_ARTICULOS}/{solo}").status_code == 204
    assert _error(_borrar(puesto, f"{PANEL_ARTICULOS}/{solo}")) == (
        404,
        campanas.ARTICULO_NO_EXISTE,
    )


def test_cincuenta_articulos_como_mucho(puesto):
    c = puesto.campana(estado="borrador")
    for n in range(campanas.ARTICULOS_MAX):
        puesto.articulo(c, f"Artículo {n}", orden=n)
    assert _error(_articulo(puesto, c)) == (409, campanas.DEMASIADOS)


# ── A la vez, auditoría y permisos ───────────────────────────────────────────────────────────


def test_dos_ediciones_a_la_vez(puesto):
    admin = admin_de(puesto.base)
    for _ in range(4):
        c = puesto.campana()
        a, b = puesto.articulo(c), puesto.articulo(c, "Vaso ficticio")

        def titulo(texto, c=c):
            return lambda db: campanas.editar(db, c, 1, {"titulo": texto}, admin)

        _uno_solo(_a_la_vez(puesto.base, titulo("Una"), titulo("Otra")))

        # Retirar los dos últimos a la vez: uno se queda (FR-003).
        def quitar(articulo_id):
            return lambda db: campanas.borrar_articulo(db, articulo_id, 1, admin)

        fallos = _a_la_vez(puesto.base, quitar(a), quitar(b))
        _uno_solo(fallos, campanas.ULTIMO_OFRECIDO)
        assert any(isinstance(e, Conflicto) for e in fallos)


def test_la_auditoria_dice_que_cambio_y_no_el_valor(puesto):
    c = _crear(puesto).json()["id"]
    a = _articulo(puesto, c).json()
    _editar(puesto, c, titulo="Secreto del título", condiciones="Secreto de las condiciones")
    _cambiar_articulo(puesto, a, nombre="Secreto del artículo")
    _abrir(puesto, c, 2)
    otra = _crear(puesto).json()["id"]
    sobra = _articulo(puesto, otra).json()["id"]
    _borrar(puesto, f"{PANEL_ARTICULOS}/{sobra}")
    _borrar(puesto, f"{PANEL_CAMPANAS}/{otra}")
    acciones = puesto.acciones("campana.", "articulo.")
    assert acciones == [
        ("campana.creada", "administrador", {}),
        ("articulo.creado", "administrador", {"campana_id": c}),
        ("campana.editada", "administrador", {"campos": ["condiciones", "titulo"]}),
        ("articulo.editado", "administrador", {"campana_id": c, "campos": ["nombre"]}),
        ("campana.abierta", "administrador", {}),
        ("campana.creada", "administrador", {}),
        ("articulo.creado", "administrador", {"campana_id": otra}),
        ("articulo.borrado", "administrador", {"campana_id": otra}),
        ("campana.borrada", "administrador", {}),
    ]
    assert "Secreto" not in str(acciones)


def test_permisos_de_todas_las_rutas(puesto):
    """Sin sesión 401, con la de un socio 401, sin CSRF 403 y con el área apagada 404 (FR-041)."""
    c = puesto.campana()
    a = puesto.articulo(c)
    lecturas = [PANEL_CAMPANAS, f"{PANEL_CAMPANAS}/{c}", f"{PANEL_CAMPANAS}/{c}/exportar"]
    escrituras = [
        ("POST", PANEL_CAMPANAS, cuerpo_campana()),
        ("PATCH", f"{PANEL_CAMPANAS}/{c}", {"version": 1, "titulo": "Otra"}),
        ("DELETE", f"{PANEL_CAMPANAS}/{c}?version=1", None),
        ("POST", f"{PANEL_CAMPANAS}/{c}/abrir", {"version": 1}),
        ("POST", f"{PANEL_CAMPANAS}/{c}/cerrar", {"version": 1}),
        ("POST", f"{PANEL_CAMPANAS}/{c}/avanzar", {"estado": "disponible"}),
        ("POST", f"{PANEL_CAMPANAS}/{c}/articulos", cuerpo_articulo()),
        ("PATCH", f"{PANEL_ARTICULOS}/{a}", {"version": 1}),
        ("DELETE", f"{PANEL_ARTICULOS}/{a}?version=1", None),
    ]
    socio = puesto.socio()
    for ruta in lecturas:
        assert puesto.stripe.get(ruta).status_code == 401, ruta
        assert socio.get(ruta).status_code == 401, ruta
    for metodo, ruta, datos in escrituras:
        assert puesto.stripe.request(metodo, ruta, json=datos).status_code == 401, ruta
        assert escribir_cuenta(socio, metodo, ruta, json=datos).status_code == 401, ruta
        assert puesto.panel.request(metodo, ruta, json=datos).status_code == 403, ruta
        ajeno = {"Origin": "https://otro.example"}
        assert escribir(puesto.panel, metodo, ruta, json=datos, headers=ajeno).status_code == 403
    with crear_cliente(puesto.base, area_activa="no") as apagada:
        for ruta in lecturas:
            assert apagada.get(ruta).status_code == 404, ruta
        for metodo, ruta, datos in escrituras:
            assert apagada.request(metodo, ruta, json=datos).status_code == 404, ruta
    assert puesto.ficha(c)["version"] == 1


def test_la_foto_de_un_articulo_no_se_limpia(puesto):
    """`limpiar-archivos` mira todas las tablas: la foto de un artículo está en uso."""
    from app.services.archivos import claves_referenciadas
    from tests.corredores import en_sesion

    puesto.articulo(puesto.campana(estado="borrador"))
    preparar_rutas(puesto.panel, "GET", PANEL_CAMPANAS, 200)
    assert FOTO.removeprefix("/media/") in en_sesion(puesto.base, claves_referenciadas)
