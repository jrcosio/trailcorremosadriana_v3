"""Feature 022 · US8 y US10: pedidos en el panel (T025 y T031; FR-023, FR-029 a FR-032 y FR-040)."""

import pytest

from app.services import campanas, pedidos
from tests.conftest import consultar, correos_encolados, crear_cliente, escribir, escribir_cuenta
from tests.corredores import admin_de
from tests.encargos import (
    CONDICIONES,
    FECHAS,
    PANEL_CAMPANAS,
    PANEL_PEDIDOS,
    PEDIDOS,
    RECOGIDA,
    TALLAS,
    ajustes,
    cuerpo_articulo,
)
from tests.test_ventajas_concurrencia import _a_la_vez, _uno_solo

RESUMEN = "/api/admin/area/resumen"
PANEL_PAGOS = "/api/admin/area/pagos"


def _error(r) -> tuple[int, str]:
    return r.status_code, r.json()["error"]


def _avanzar(p, campana_id: int, estado: str, articulo_id: int | None = None):
    datos = {"estado": estado, **({"articulo_id": articulo_id} if articulo_id else {})}
    return p.en_panel("POST", f"{PANEL_CAMPANAS}/{campana_id}/avanzar", **datos)


def _listar(p, **params) -> tuple[list[int], int]:
    r = p.panel.get(PANEL_PEDIDOS, params=params)
    assert r.status_code == 200, r.text
    return [f["id"] for f in r.json()["pedidos"]], r.json()["total"]


def _poner(p, pedido_id: int, estado: str) -> None:
    p.cambiar("pedidos", pedido_id, estado_logistico=estado, entregado_en="2026-01-01")


# ── Pasos ────────────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("fabricacion", [True, False])
def test_cada_paso_valido_y_cada_uno_que_no(puesto, fabricacion):
    """FR-029: nada se salta, ni la entrega se registra sin haber estado disponible (US8.1)."""
    puesto.socio()
    n = puesto.pedido("ana", puesto.articulo(puesto.campana(fabricacion=fabricacion)))
    validos = {
        "reservado": ["en_produccion", "disponible"] if fabricacion else ["disponible"],
        "en_produccion": ["disponible"],
        "disponible": ["entregado"],
        "entregado": ["disponible"],
    }
    for desde, hacia in validos.items():
        _poner(puesto, n, desde)
        ficha = puesto.panel.get(f"{PANEL_PEDIDOS}/{n}").json()
        assert [s["estado"] for s in ficha["siguientes"]] == hacia
        assert [s["exige_motivo"] for s in ficha["siguientes"]] == [desde == "entregado"] * len(
            hacia
        )
        for estado in ("en_produccion", "disponible", "entregado"):
            _poner(puesto, n, desde)
            r = puesto.paso(n, estado, motivo="Motivo de prueba")
            if estado in hacia:
                assert (r.status_code, r.json()["estado"]) == (200, estado)
            else:
                assert _error(r) == (409, pedidos.PASO_NO_VALIDO), (desde, estado)
    assert puesto.paso(n, "reservado").status_code == 400


def test_solo_se_prepara_lo_confirmado(puesto):
    puesto.socio()
    c = puesto.campana()
    sin_pagar = puesto.pedido("ana", puesto.articulo(c, precio=900))
    anulado = puesto.pedido("ana", puesto.articulo(c))
    puesto.anular("ana", anulado)
    for n in (sin_pagar, anulado):
        assert _error(puesto.paso(n, "disponible")) == (409, pedidos.PASO_NO_VALIDO)
        assert puesto.panel.get(f"{PANEL_PEDIDOS}/{n}").json()["siguientes"] == []
    assert _avanzar(puesto, c, "disponible").json() == {"cambiados": 0}


def test_deshacer_una_entrega_exige_motivo_y_no_repite_el_correo(puesto):
    """US8.4 y FR-031."""
    puesto.socio()
    n = puesto.pedido("ana", puesto.articulo(puesto.campana()))
    puesto.paso(n, "disponible")
    disponible_en = puesto.fila(n)["disponible_en"]
    puesto.paso(n, "entregado")
    assert puesto.fila(n)["entregado_en"] is not None
    for malo in (None, "", "ab", "x" * 501):
        r = puesto.paso(n, "disponible", motivo=malo)
        assert r.status_code == 400 and "motivo" in r.json()["error"], malo
    r = puesto.paso(n, "disponible", motivo="Se lo llevó otra persona")
    assert (r.status_code, r.json()["estado"]) == (200, "disponible")
    fila = puesto.fila(n)
    assert (fila["entregado_en"], fila["disponible_en"]) == (None, disponible_en)
    [correo] = correos_encolados(puesto.base, "pedido_disponible")
    assert (correo["datos"]["recogida"], correo["datos"]["recogida_fechas"]) == (RECOGIDA, FECHAS)
    # El socio lo ve como disponible, no como entregado.
    [p] = puesto.mis_pedidos("ana")
    assert [x["actual"] for x in p["pasos"]] == [False, True, False]


def test_el_historial_dice_quien_cuando_y_por_que(puesto):
    """US8.6."""
    puesto.socio()
    n = puesto.pedido("ana", puesto.articulo(puesto.campana()))
    puesto.paso(n, "disponible")
    puesto.paso(n, "entregado")
    puesto.paso(n, "disponible", motivo="Era de otra persona")
    ficha = puesto.panel.get(f"{PANEL_PEDIDOS}/{n}").json()
    assert [(h["accion"], h["motivo"]) for h in ficha["historial"]] == [
        ("pedido.estado", "Era de otra persona"),
        ("pedido.estado", None),
        ("pedido.estado", None),
        ("pedido.solicitado", None),
    ]
    assert ficha["historial"][0]["datos"] == {"antes": "entregado", "estado": "disponible"}
    assert all(h["creado_en"] for h in ficha["historial"])
    assert "admin" in str(ficha["historial"][0])


# ── A la vez, para muchos (FR-030, SC-009) ───────────────────────────────────────────────────


def test_cien_de_una_vez_y_un_correo_por_persona(puesto):
    cuentas = puesto.socios_sin_sesion(50)
    c = puesto.campana()
    dos = [puesto.articulo(c), puesto.articulo(c, "Vaso ficticio")]
    consultar(
        puesto.base,
        "INSERT INTO pedidos (cuenta_id, articulo_id, articulo_nombre, modalidad, precio_centimos,"
        " condiciones, estado_economico, estado_logistico, confirmado_en) "
        "SELECT k.id, a.id, a.nombre, 'gratis', 0, :t, 'confirmado', 'reservado', now() "
        "FROM cuentas k CROSS JOIN articulos a WHERE k.id = ANY(:c)",
        c=cuentas,
        t=CONDICIONES,
    )
    otro = puesto.articulo(puesto.campana(), "De otra campaña")
    puesto.socio()
    aparte = puesto.pedido("ana", otro)
    [(primero,)] = consultar(puesto.base, "SELECT min(id) FROM pedidos")
    puesto.paso(primero, "disponible")
    assert _avanzar(puesto, c, "disponible").json() == {"cambiados": 99}
    assert len(correos_encolados(puesto.base, "pedido_disponible")) == 100
    # Repetirlo no cambia nada ni escribe a nadie.
    assert _avanzar(puesto, c, "disponible").json() == {"cambiados": 0}
    assert len(correos_encolados(puesto.base, "pedido_disponible")) == 100
    assert puesto.fila(aparte)["estado_logistico"] == "reservado"
    assert len(puesto.acciones("pedido.estado")) == 100
    unidades = puesto.ficha(c)["tabla_unidades"]
    assert [(u["articulo_id"], u["por_estado"]["disponible"]) for u in unidades] == [
        (a, 50) for a in dos
    ]


def test_solo_los_de_un_articulo_y_solo_los_que_toca(puesto):
    c = puesto.campana(fabricacion=True)
    uno, dos = puesto.articulo(c), puesto.articulo(c, "Vaso ficticio")
    for nombre in ("ana", "eva"):
        puesto.socio(nombre)
        puesto.pedido(nombre, uno)
        puesto.pedido(nombre, dos)
    [a1, a2, e1, e2] = [f[0] for f in consultar(puesto.base, "SELECT id FROM pedidos ORDER BY id")]
    puesto.paso(a1, "disponible")
    assert _avanzar(puesto, c, "en_produccion", uno).json() == {"cambiados": 1}
    assert [puesto.fila(n)["estado_logistico"] for n in (a1, a2, e1, e2)] == [
        "disponible",
        "reservado",
        "en_produccion",
        "reservado",
    ]
    assert _avanzar(puesto, c, "disponible").json() == {"cambiados": 3}
    # Entregar es siempre de uno en uno.
    assert _avanzar(puesto, c, "entregado").status_code == 400
    ajeno = puesto.articulo(puesto.campana())
    assert _error(_avanzar(puesto, c, "disponible", ajeno)) == (404, campanas.ARTICULO_NO_EXISTE)
    assert _error(_avanzar(puesto, 999, "disponible")) == (404, campanas.NO_EXISTE)
    sin = puesto.campana()
    assert _error(_avanzar(puesto, sin, "en_produccion")) == (409, pedidos.NO_FABRICA)


def test_tambien_con_la_campana_cerrada(puesto):
    puesto.socio()
    c = puesto.campana()
    n = puesto.pedido("ana", puesto.articulo(c))
    puesto.cerrar(c)
    assert _avanzar(puesto, c, "disponible").json() == {"cambiados": 1}
    assert puesto.paso(n, "entregado").status_code == 200
    assert puesto.ficha(c)["tabla_unidades"][0]["ajustes"] == 0


# ── Listado y búsqueda (FR-032) ──────────────────────────────────────────────────────────────


def test_los_filtros_se_suman_y_no_se_solapan(puesto):
    c, otra = puesto.campana(), puesto.campana(titulo="Otra")
    a = puesto.articulo(c, "Sudadera ficticia", precio=900, variantes=TALLAS)
    regalo, suelto = puesto.articulo(c), puesto.articulo(otra, "Suelto")
    for nombre in ("ana", "eva", "leo", "noa", "sol"):
        puesto.socio(nombre)
    ids = {
        "pendiente_pago": puesto.pedido("ana", a, variante="M"),
        "expirado": puesto.pedido("eva", a, variante="M"),
        "en_revision": puesto.pedido("leo", a, variante="M"),
        "cancelado": puesto.pedido("noa", regalo),
        "reservado": puesto.comprado("sol", a, variante="S"),
        "en_produccion": puesto.pedido("ana", regalo),
        "disponible": puesto.pedido("eva", regalo),
        "entregado": puesto.pedido("ana", suelto),
    }
    puesto.caducar(ids["expirado"])
    puesto.pagar(ids["en_revision"], importe_centimos=100)
    puesto.anular("noa", ids["cancelado"])
    for estado in ("en_produccion", "disponible", "entregado"):
        _poner(puesto, ids[estado], estado)
    assert _listar(puesto) == (sorted(ids.values(), reverse=True), 8)
    for estado, n in ids.items():
        assert _listar(puesto, estado=estado) == ([n], 1), estado
        fila = puesto.panel.get(PANEL_PEDIDOS, params={"estado": estado}).json()["pedidos"][0]
        assert (fila["estado"], fila["estado_texto"]) == (estado, pedidos.ESTADOS_TEXTO[estado])
    assert set(_listar(puesto, estado="por_entregar")[0]) == {
        ids["reservado"],
        ids["en_produccion"],
        ids["disponible"],
    }
    assert _listar(puesto, campana=otra) == ([ids["entregado"]], 1)
    assert _listar(puesto, articulo=a)[1] == 4
    assert _listar(puesto, cuenta=puesto.cuentas["ana"])[1] == 3
    assert _listar(puesto, campana=c, estado="por_entregar", cuenta=puesto.cuentas["eva"]) == (
        [ids["disponible"]],
        1,
    )
    assert _listar(puesto, limite=3, desplazamiento=6)[1] == 8
    for malo in ({"estado": "x"}, {"q": "x" * 101}, {"campana": 0}, {"limite": 101}):
        assert puesto.panel.get(PANEL_PEDIDOS, params=malo).status_code == 400, malo


def test_buscar_en_la_mesa_de_recogida(puesto):
    """US8.3: por nombre, correo, número de socio o número de pedido."""
    puesto.socio("ana")
    puesto.socio("eva")
    a = puesto.articulo(puesto.campana())
    de_ana, de_eva = puesto.pedido("ana", a), puesto.pedido("eva", a)
    consultar(
        puesto.base, "UPDATE socios SET numero = 5000 WHERE cuenta_id = :c", c=puesto.cuentas["eva"]
    )
    consultar(puesto.base, "UPDATE cuentas SET apellidos = 'Al 100 %' WHERE nombre = 'Eva'")
    assert _listar(puesto, q=" ANA ")[0] == [de_ana]
    assert _listar(puesto, q="eva@example")[0] == [de_eva]
    assert _listar(puesto, q="5000")[0] == [de_eva]
    assert de_ana in _listar(puesto, q=str(de_ana))[0]
    assert _listar(puesto, q="100 %")[0] == [de_eva]
    assert _listar(puesto, q="_")[0] == []
    assert _listar(puesto, q="nadie") == ([], 0)
    assert _listar(puesto, q="9" * 40) == ([], 0)
    fila = puesto.panel.get(PANEL_PEDIDOS, params={"q": "5000"}).json()["pedidos"][0]
    assert (fila["persona"]["nombre"], fila["persona"]["numero_socio"]) == ("Eva Al 100 %", 5000)


# ── Anular desde el panel (FR-023) ───────────────────────────────────────────────────────────


def test_anular_un_regalo_en_cualquier_momento(puesto):
    puesto.socio()
    c = puesto.campana()
    a, compra = puesto.articulo(c), puesto.articulo(c, "Sudadera ficticia", precio=900)
    n = puesto.pedido("ana", a)
    pagado = puesto.comprado("ana", compra)
    assert puesto.panel.get(f"{PANEL_PEDIDOS}/{pagado}").json()["anulable"] is False
    assert _error(puesto.gestionar(pagado, "anular", motivo="Porque sí")) == (
        409,
        pedidos.NO_ANULABLE,
    )
    puesto.cerrar(c)
    puesto.paso(n, "disponible")
    assert puesto.gestionar(n, "anular", motivo="ab").status_code == 400
    r = puesto.gestionar(n, "anular", motivo="No lo ha recogido")
    assert (r.status_code, r.json()["estado"], r.json()["anulable"]) == (200, "cancelado", False)
    assert puesto.acciones("pedido.anulado") == [
        ("pedido.anulado", "administrador", {"causa": "administracion"})
    ]
    assert puesto.pago(pagado)["estado"] == "pagado"
    assert _error(puesto.gestionar(n, "anular", motivo="Otra vez")) == (409, pedidos.NO_ANULABLE)
    entregado = puesto.pedido("ana", puesto.articulo(puesto.campana()))
    _poner(puesto, entregado, "entregado")
    assert puesto.gestionar(entregado, "anular", motivo="Tarde").status_code == 409


# ── Dos personas y permisos ──────────────────────────────────────────────────────────────────


def test_dos_del_panel_con_el_mismo_pedido(puesto):
    """US8.5: la segunda ve el conflicto, y sin deshacer nada."""
    puesto.socio()
    c = puesto.campana()
    admin, s = admin_de(puesto.base), ajustes(puesto.base)
    n = puesto.pedido("ana", puesto.articulo(c))
    r = puesto.paso(n, "disponible", version=1)
    assert r.status_code == 200
    assert _error(puesto.paso(n, "entregado", version=1))[0] == 409
    assert puesto.fila(n)["estado_logistico"] == "disponible"
    for k in range(4):
        m = puesto.pedido("ana", puesto.articulo(c, f"Artículo {k}"))
        _poner(puesto, m, "disponible")

        def entregar(db, m=m):
            pedidos.cambiar_paso(db, s, admin, m, 1, "entregado")

        def anular(db, m=m):
            pedidos.anular(db, admin, m, 1, "No lo quiere")

        _uno_solo(_a_la_vez(puesto.base, entregar, anular))
    r = puesto.paso(999_999, "disponible", version=1)
    assert _error(r) == (404, pedidos.NO_EXISTE)


def test_avanzar_todos_mientras_se_anulan_y_se_piden(puesto):
    """Sin interbloqueos (R7) y con un correo solo a quien sigue teniendo su pedido."""
    cuentas = puesto.socios_sin_sesion(6)
    admin, s = admin_de(puesto.base), ajustes(puesto.base)
    for _ in range(5):
        c = puesto.campana()
        a = puesto.articulo(c)
        peticion = pedidos.Peticion(a, None, 1, 1)
        for k in cuentas[:4]:
            assert _a_la_vez(
                puesto.base, lambda db, k=k, p=peticion: pedidos.pedir(db, k, p, None, s)
            ) == [None]
        ids = [
            f[0]
            for f in consultar(
                puesto.base, "SELECT id FROM pedidos WHERE articulo_id = :a ORDER BY id", a=a
            )
        ]
        errores = _a_la_vez(
            puesto.base,
            lambda db, c=c: pedidos.avanzar(db, s, admin, c, "disponible"),
            lambda db, c=c: pedidos.avanzar(db, s, admin, c, "disponible"),
            lambda db, n=ids[0]: pedidos.anular_propio(db, cuentas[0], n),
            lambda db, n=ids[1]: pedidos.anular_propio(db, cuentas[1], n),
            lambda db, p=peticion: pedidos.pedir(db, cuentas[4], p, None, s),
            lambda db, p=peticion: pedidos.pedir(db, cuentas[5], p, None, s),
        )
        assert errores == [None] * 6
        estados = consultar(
            puesto.base,
            "SELECT p.id, p.estado_logistico, (SELECT count(*) FROM correos k "
            "WHERE k.clave_unica = concat('pedido:', p.id, CAST(:d AS text))) "
            "FROM pedidos p WHERE articulo_id = :a",
            a=a,
            d=":disponible",
        )
        for numero, estado, correos in estados:
            if numero not in ids[:2]:
                assert correos == (1 if estado == "disponible" else 0)


def test_permisos_de_todas_las_rutas(puesto):
    socio = puesto.socio()
    a = puesto.articulo(puesto.campana())
    n = puesto.pedido("ana", a)
    lecturas = [PANEL_PEDIDOS, f"{PANEL_PEDIDOS}/{n}"]
    escrituras = [
        ("PATCH", f"{PANEL_PEDIDOS}/{n}", {"estado": "disponible", "version": 1}),
        ("POST", f"{PANEL_PEDIDOS}/{n}/anular", {"motivo": "Prueba", "version": 1}),
        ("POST", f"{PANEL_PEDIDOS}/{n}/admitir", {"motivo": "Prueba", "version": 1}),
    ]
    for ruta in lecturas:
        assert puesto.stripe.get(ruta).status_code == 401
        assert socio.get(ruta).status_code == 401
    for metodo, ruta, datos in escrituras:
        assert puesto.stripe.request(metodo, ruta, json=datos).status_code == 401
        assert escribir_cuenta(socio, metodo, ruta, json=datos).status_code == 401
        assert puesto.panel.request(metodo, ruta, json=datos).status_code == 403
        otro = {"Origin": "https://otro.example"}
        assert escribir(puesto.panel, metodo, ruta, json=datos, headers=otro).status_code == 403
        assert puesto.panel.request(metodo, ruta.replace(str(n), "0"), json=datos).status_code in (
            400,
            403,
        )
    # Y al revés: la sesión del panel no vale en el área.
    assert puesto.panel.get(PEDIDOS).status_code == 401
    assert puesto.panel.get(f"{PANEL_PEDIDOS}/999").status_code == 404
    with crear_cliente(puesto.base, area_activa="no") as apagada:
        for ruta in lecturas:
            assert apagada.get(ruta).status_code == 404
        for metodo, ruta, datos in escrituras:
            assert apagada.request(metodo, ruta, json=datos).status_code == 404
    assert puesto.fila(n)["version"] == 1


# ── Ventas aparte de las cuotas (FR-040, R21) ────────────────────────────────────────────────


def test_las_ventas_no_se_mezclan_con_las_cuotas(puesto):
    for nombre in ("ana", "eva", "leo"):
        puesto.socio(nombre)
    vacio = puesto.panel.get(RESUMEN).json()
    a = puesto.articulo(puesto.campana(), "Sudadera ficticia", precio=2500, variantes=TALLAS)
    n = puesto.comprado("ana", a, variante="M")
    puesto.devolver(puesto.comprado("eva", a, variante="S"), 500)
    puesto.pedido("leo", a, variante="L")
    r = puesto.panel.get(RESUMEN).json()
    # Las incidencias son una sola lista para toda clase de pagos; lo demás es solo de cuotas.
    assert r["cuotas"].pop("incidencias_abiertas")["total"] == 1
    assert vacio["cuotas"].pop("incidencias_abiertas")["total"] == 0
    assert r["cuotas"] == vacio["cuotas"]
    ventas = r["articulos"]
    assert (ventas["cobrados"]["total"], ventas["cobrados"]["importe_centimos"]) == (2, 5000)
    assert (ventas["reembolsado_centimos"], ventas["neto_centimos"]) == (500, 4500)
    assert ventas["pendientes"]["total"] == 1
    # Cada total abre el listado que lo reproduce.
    for bloque in (ventas["cobrados"], ventas["pendientes"]):
        assert bloque["listado"] == "pagos"
        d = puesto.panel.get(PANEL_PAGOS, params=bloque["filtro"]).json()
        assert d["total"] == bloque["total"]
    solo = puesto.panel.get(PANEL_PAGOS, params={"finalidad": "pedido_articulo"}).json()
    assert [p["concepto"] for p in solo["pagos"]] == [
        "Sudadera ficticia · L",
        "Sudadera ficticia · S",
        "Sudadera ficticia · M",
    ]
    assert puesto.panel.get(PANEL_PAGOS, params={"finalidad": "cuota"}).json()["total"] == 0
    pago_id = puesto.fila(n)["pago_id"]
    ficha = puesto.panel.get(f"{PANEL_PAGOS}/{pago_id}").json()
    assert ficha["pedido"] == {"id": n, "estado_texto": "Reservado"}
    assert (ficha["anualidad"], ficha["plan"]) == (None, None)
    csv = puesto.panel.get(f"{PANEL_PAGOS}/exportar", params={"finalidad": "pedido_articulo"})
    assert "Sudadera ficticia · M" in csv.text
    pedido = puesto.panel.get(f"{PANEL_PEDIDOS}/{n}").json()["pago"]
    assert pedido == {
        "id": pago_id,
        "estado_texto": "Pagado",
        "importe_centimos": 2500,
        "reembolsado_centimos": 0,
    }


def test_un_articulo_creado_en_el_panel_llega_al_socio(puesto):
    """El recorrido entero por la API: crear, abrir, pedir, preparar y entregar."""
    from tests.encargos import cuerpo_campana

    puesto.socio()
    c = puesto.en_panel("POST", PANEL_CAMPANAS, **cuerpo_campana(inicio="2020-01-01T00:00")).json()
    a = puesto.en_panel("POST", f"{PANEL_CAMPANAS}/{c['id']}/articulos", **cuerpo_articulo())
    assert (
        puesto.en_panel("POST", f"{PANEL_CAMPANAS}/{c['id']}/abrir", version=1).status_code == 200
    )
    n = puesto.pedido("ana", a.json()["id"])
    for estado in ("disponible", "entregado"):
        assert puesto.paso(n, estado).status_code == 200
    assert puesto.mis_pedidos("ana")[0]["estado"] == "entregado"
