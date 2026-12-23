"""Feature 022 · US6: cerrar la campaña y encargar (T021; FR-024 a FR-028 y SC-004)."""

import csv
import io

import pytest

from app.pagos.pasarela import PasarelaCaida
from app.services import campanas, pedidos
from tests.conftest import consultar, escribir, preparar_rutas
from tests.corredores import admin_de
from tests.encargos import PANEL_CAMPANAS, TALLAS, ajustes, en
from tests.test_ventajas_concurrencia import _a_la_vez, _uno_solo


def _error(r) -> tuple[int, str]:
    return r.status_code, r.json()["error"]


def _fichero(puesto, campana_id: int) -> list[list[str]]:
    r = puesto.panel.get(f"{PANEL_CAMPANAS}/{campana_id}/exportar")
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "text/csv; charset=utf-8"
    assert f"encargo-campana-{campana_id}.csv" in r.headers["content-disposition"]
    texto = r.content.decode("utf-8")
    assert texto.startswith("\ufeff") and texto.endswith("\r\n")
    return list(csv.reader(io.StringIO(texto[1:]), delimiter=";"))


CABECERA = ["Artículo", "Variante", "Unidades del corte", "Ajustes posteriores", "Total"]


def test_el_fichero_coincide_con_lo_confirmado(puesto):
    """SC-004: regalos, compras, anulados, devueltos, caducados y pagos a medias."""
    c = puesto.campana()
    regalo = puesto.articulo(c, "Pulsera ficticia", orden=1)
    compra = puesto.articulo(c, "Sudadera ficticia", precio=2500, variantes=TALLAS, orden=0)
    otra = puesto.articulo(puesto.campana(titulo="Otra"), "De otra campaña")
    for nombre in ("ana", "eva", "leo", "noa", "sol"):
        puesto.socio(nombre)
        puesto.pedido(nombre, otra)
    for nombre in ("ana", "eva", "leo"):
        puesto.pedido(nombre, regalo)
    puesto.anular("leo", puesto.mis_pedidos("leo")[0]["id"])
    puesto.comprado("ana", compra, variante="M")
    puesto.comprado("eva", compra, variante="S")
    puesto.devolver(puesto.comprado("leo", compra, variante="M"), 2500)
    puesto.caducar(puesto.pedido("noa", compra, variante="L"))
    a_medias = puesto.pedido("sol", compra, variante="M")
    cobrado = puesto.pedido("noa", compra, variante="M")
    puesto.completar(cobrado)  # ha pagado y el aviso no ha llegado (US6.3)

    ficha = puesto.ficha(c)
    assert (ficha["unidades"], ficha["pendientes_pago"], ficha["cobros_en_revision"]) == (4, 2, 0)
    r = puesto.cerrar(c)
    assert r.status_code == 200, r.text
    ficha = r.json()
    assert (ficha["situacion"], ficha["pendientes_pago"], ficha["cerrada_por"]) == (
        "cerrada",
        0,
        "admin",
    )
    assert puesto.fila(cobrado)["estado_economico"] == "confirmado"
    assert puesto.fila(a_medias)["estado_economico"] == "cancelado"
    assert puesto.pasarela.sesiones[puesto.sesion(a_medias)].estado == "expired"
    assert _fichero(puesto, c) == [
        CABECERA,
        ["Sudadera ficticia", "S", "1", "0", "1"],
        ["Sudadera ficticia", "M", "2", "0", "2"],
        ["Pulsera ficticia", "", "2", "0", "2"],
    ]
    # Lo que se ve en el panel es lo mismo que se descarga.
    assert [[u["unidades"], u["corte"], u["ajustes"]] for u in ficha["tabla_unidades"]] == [
        [1, 1, 0],
        [2, 2, 0],
        [2, 2, 0],
    ]
    assert puesto.acciones("campana.") == [
        ("campana.cerrada", "administrador", {"unidades": 5, "pagos_terminados": 2}),
        ("campana.exportada", "administrador", {"filas": 3}),
    ]
    # La otra campaña ni se ha tocado.
    assert consultar(
        puesto.base,
        "SELECT count(*) FROM pedidos WHERE articulo_id = :a AND en_corte IS NULL",
        a=otra,
    ) == [(5,)]


def test_el_fichero_no_lleva_datos_de_nadie(puesto):
    puesto.socio()
    c = puesto.campana()
    puesto.pedido("ana", puesto.articulo(c))
    puesto.cerrar(c)
    r = puesto.panel.get(f"{PANEL_CAMPANAS}/{c}/exportar")
    for dato in ("ana", "@", "peñasagra", "prueba"):
        assert dato not in r.text.lower()


def test_solo_se_exporta_con_el_corte_hecho(puesto):
    for estado in ("borrador", "abierta"):
        c = puesto.campana(estado=estado)
        r = puesto.panel.get(f"{PANEL_CAMPANAS}/{c}/exportar")
        assert _error(r) == (409, campanas.SIN_CORTE)
    assert puesto.panel.get(f"{PANEL_CAMPANAS}/999/exportar").status_code == 404
    assert puesto.acciones("campana.exportada") == []


def test_una_campana_sin_pedidos_se_cierra(puesto):
    c = puesto.campana()
    puesto.articulo(c)
    assert puesto.cerrar(c).status_code == 200
    assert _fichero(puesto, c) == [CABECERA]


def test_ninguna_celda_es_una_formula(puesto):
    puesto.socio()
    c = puesto.campana()
    nombres = ["=1+1", "+34 600", "-Oferta", "@todos"]
    for n, nombre in enumerate(nombres):
        puesto.pedido(
            "ana", puesto.articulo(c, nombre, variantes=[nombre], orden=n), variante=nombre
        )
    puesto.cerrar(c)
    filas = _fichero(puesto, c)[1:]
    assert [f[0] for f in filas] == [f"'{n}" for n in nombres]
    assert all(f[1].startswith("'") for f in filas)


def test_solo_regalos_y_los_pagos_apagados(puesto):
    """US6.6: sin pagos pendientes no hace falta la pasarela."""
    puesto.socio()
    c = puesto.campana()
    puesto.pedido("ana", puesto.articulo(c))
    from tests.conftest import cliente_pagos, entrar

    with cliente_pagos(puesto.base, puesto.pasarela, pagos_activos="no") as panel:
        entrar(panel)
        ruta = f"{PANEL_CAMPANAS}/{c}/cerrar"
        assert escribir(panel, "POST", ruta, json={"version": 1}).status_code == 200
    assert puesto.pasarela.llamadas == []
    assert _fichero(puesto, c)[1:] == [["Pulsera ficticia", "", "1", "0", "1"]]


def test_con_stripe_caido_no_se_cierra(puesto):
    """US6.5: y al volver, se cierra."""
    puesto.socio("ana")
    puesto.socio("eva")
    c = puesto.campana()
    a = puesto.articulo(c, "Sudadera ficticia", precio=2500)
    puesto.completar(puesto.pedido("ana", a))
    puesto.pedido("eva", a)
    puesto.pasarela.fallar("caducar_sesion", PasarelaCaida("sin respuesta"))
    assert _error(puesto.cerrar(c)) == (503, campanas.CIERRE_SIN_COMPROBAR)
    assert (puesto.ficha(c)["situacion"], puesto.ficha(c)["pendientes_pago"]) == ("abierta", 2)
    # Falla al segundo: lo ya comprobado del primero es correcto y se queda.
    puesto.pasarela._fallos["caducar_sesion"] = []
    llamadas = len(puesto.pasarela.llamadas_a("caducar_sesion"))

    original = puesto.pasarela.caducar_sesion

    def a_la_segunda(sesion_id):
        if len(puesto.pasarela.llamadas_a("caducar_sesion")) > llamadas:
            raise PasarelaCaida("sin respuesta")
        return original(sesion_id)

    puesto.pasarela.caducar_sesion = a_la_segunda
    assert puesto.cerrar(c).status_code == 503
    assert puesto.estados() == [("confirmado", "reservado"), ("pendiente_pago", None)]
    assert puesto.ficha(c)["situacion"] == "abierta"
    puesto.pasarela.caducar_sesion = original
    assert puesto.cerrar(c).status_code == 200
    assert puesto.estados() == [("confirmado", "reservado"), ("cancelado", None)]
    assert _fichero(puesto, c)[1:] == [["Sudadera ficticia", "", "1", "0", "1"]]


def test_con_los_pagos_desactivados_y_pendientes_no_se_cierra(puesto):
    from app.pagos import obtener_pasarela

    puesto.socio()
    c = puesto.campana()
    puesto.pedido("ana", puesto.articulo(c, precio=2500))
    puesto.panel.app.dependency_overrides[obtener_pasarela] = lambda: None
    assert _error(puesto.cerrar(c)) == (503, campanas.CIERRE_SIN_COMPROBAR)
    assert puesto.ficha(c)["situacion"] == "abierta"


def test_un_pago_que_no_llego_a_abrirse_se_anula_aqui(puesto):
    puesto.socio()
    c = puesto.campana()
    a = puesto.articulo(c, precio=2500)
    puesto.pasarela.fallar("crear_sesion", PasarelaCaida("sin respuesta"))
    puesto.pedir("ana", a)
    assert puesto.cerrar(c).status_code == 200
    assert puesto.estados() == [("cancelado", None)]
    assert puesto.pasarela.llamadas_a("caducar_sesion") == []


def test_uno_que_stripe_sigue_procesando_no_deja_cerrar(puesto):
    puesto.socio()
    c = puesto.campana()
    n = puesto.pedido("ana", puesto.articulo(c, precio=2500))
    puesto.pasarela.completar(puesto.sesion(n), estado_cobro="unpaid")
    assert _error(puesto.cerrar(c)) == (409, campanas.SIGUEN_ABIERTOS)
    assert puesto.ficha(c)["situacion"] == "abierta"


def test_un_cobro_en_revision_hay_que_resolverlo_antes(puesto):
    """US10.5: tanto si ya estaba como si aparece al comprobarlo durante el cierre."""
    puesto.socio()
    c = puesto.campana()
    n = puesto.pedido("ana", puesto.articulo(c, precio=2500))
    puesto.completar(n, importe_centimos=100)
    for _ in range(2):
        assert _error(puesto.cerrar(c)) == (409, campanas.EN_REVISION)
        assert puesto.ficha(c)["cobros_en_revision"] == 1
    assert puesto.gestionar(n, "admitir", motivo="Comprobado en Stripe").status_code == 200
    assert puesto.cerrar(c).status_code == 200
    # Admitido antes del corte: entra en él, sin ajuste.
    assert _fichero(puesto, c)[1:] == [["Pulsera ficticia", "", "1", "0", "1"]]


def test_cerrar_exige_una_abierta_y_su_version(puesto):
    borrador, abierta = puesto.campana(estado="borrador"), puesto.campana()
    assert _error(puesto.cerrar(borrador)) == (409, campanas.NO_ABIERTA)
    assert puesto.cerrar(abierta, version=7).status_code == 409
    assert puesto.cerrar(abierta).status_code == 200
    assert _error(puesto.cerrar(abierta)) == (409, campanas.NO_ABIERTA)
    # Antes del fin del plazo también se puede, y desde entonces no se admite nada.
    puesto.socio()
    a = puesto.articulo(abierta)
    assert _error(puesto.pedir("ana", a)) == (404, campanas.YA_NO_SE_OFRECE)


def test_vencida_no_admite_pedidos_y_se_cierra_igual(puesto):
    puesto.socio()
    c = puesto.campana()
    a, otro = puesto.articulo(c, precio=2500), puesto.articulo(c, "Vaso ficticio")
    n = puesto.pedido("ana", a)
    puesto.cambiar("campanas", c, fin=en(-0.01))
    assert _error(puesto.pedir("ana", otro)) == (404, campanas.YA_NO_SE_OFRECE)
    # Un pago empezado en plazo vale mientras no se cierre.
    puesto.pagar(n)
    assert puesto.fila(n)["estado_economico"] == "confirmado"
    assert puesto.cerrar(c).status_code == 200


# ── Ajustes tras el corte (FR-026) ───────────────────────────────────────────────────────────


def test_lo_que_cambia_despues_consta_aparte(puesto):
    c = puesto.campana()
    a = puesto.articulo(c, "Sudadera ficticia", precio=2500, variantes=TALLAS)
    regalo = puesto.articulo(c)
    for nombre in ("ana", "eva", "leo"):
        puesto.socio(nombre)
    devuelto = puesto.comprado("ana", a, variante="M")
    puesto.comprado("eva", a, variante="M")
    tarde = puesto.pedido("leo", a, variante="L")
    anulado = puesto.pedido("leo", regalo)
    assert puesto.cerrar(c).status_code == 200
    # Uno menos por la devolución, otro por anular un regalo y uno más admitido.
    puesto.devolver(devuelto, 2500)
    assert puesto.gestionar(anulado, "anular", motivo="Ya no lo quiere").status_code == 200
    puesto.pagar(tarde)
    assert puesto.fila(tarde)["estado_economico"] == "cancelado"
    assert puesto.gestionar(tarde, "admitir", motivo="Queda una de más").status_code == 200
    # Cada uno con su variante; la que ya no cuenta sigue en el fichero, porque se encargó.
    assert _fichero(puesto, c)[1:] == [
        ["Sudadera ficticia", "M", "2", "-1", "1"],
        ["Sudadera ficticia", "L", "0", "1", "1"],
        ["Pulsera ficticia", "", "1", "-1", "0"],
    ]
    ficha = puesto.panel.get(f"/api/admin/area/pedidos/{tarde}").json()
    assert ficha["ajuste"] == pedidos.AJUSTE_ADMITIDO
    ficha = puesto.panel.get(f"/api/admin/area/pedidos/{devuelto}").json()
    assert ficha["ajuste"] == pedidos.AJUSTE_ANULADO


# ── A la vez ─────────────────────────────────────────────────────────────────────────────────


def _cerrar(puesto, c: int, version: int = 1):
    admin = admin_de(puesto.base)
    s = ajustes(puesto.base)
    return lambda db: campanas.cerrar(db, c, version, admin, puesto.pasarela, s)


def test_dos_cierres_a_la_vez(puesto):
    for _ in range(5):
        c = puesto.campana()
        puesto.articulo(c)
        _uno_solo(_a_la_vez(puesto.base, _cerrar(puesto, c), _cerrar(puesto, c)))
        assert consultar(
            puesto.base,
            "SELECT count(*) FROM auditoria WHERE accion = 'campana.cerrada' AND entidad_id = :c",
            c=str(c),
        ) == [(1,)]


@pytest.mark.parametrize("precio", [0, 2500])
def test_pedir_mientras_se_cierra(puesto, precio):
    """Ningún pedido queda confirmado fuera del corte ni pagando en una campaña cerrada."""
    cuentas = puesto.socios_sin_sesion(6)
    s = ajustes(puesto.base)
    for _ in range(6):
        c = puesto.campana()
        a = puesto.articulo(c, precio=precio)
        peticion = pedidos.Peticion(a, None, 1, 1)

        def pedir(cuenta, p=peticion):
            return lambda db: pedidos.pedir(db, cuenta, p, puesto.pasarela, s)

        errores = _a_la_vez(puesto.base, _cerrar(puesto, c), *(pedir(k) for k in cuentas))
        assert errores[0] is None or errores[0].mensaje == campanas.SIGUEN_ABIERTOS, errores
        assert not [e for e in errores if e is not None and not hasattr(e, "mensaje")], errores
        filas = consultar(
            puesto.base,
            "SELECT estado_economico, en_corte, count(*) FROM pedidos WHERE articulo_id = :a "
            "GROUP BY 1, 2",
            a=a,
        )
        if errores[0] is None:
            assert {(e, en_corte) for e, en_corte, _ in filas} <= {
                ("confirmado", True),
                ("cancelado", False),
            }, filas


def test_un_cobro_mientras_se_cierra(puesto):
    """El cobro entra en el corte o abre su incidencia; nunca se pierde ni entra a escondidas."""
    from app.services import pagos

    cuentas = puesto.socios_sin_sesion(1)
    s = ajustes(puesto.base)
    preparar_rutas(puesto.panel, "GET", PANEL_CAMPANAS, 200)
    for _ in range(8):
        c = puesto.campana()
        a = puesto.articulo(c, precio=2500)
        from tests.corredores import en_sesion

        hecho = en_sesion(
            puesto.base,
            lambda db, a=a: pedidos.pedir(
                db, cuentas[0], pedidos.Peticion(a, None, 1, 1), puesto.pasarela, s
            ),
        )
        sesion = puesto.completar(hecho.pedido_id)

        def cobrar(db, sesion=sesion):
            pagos.aplicar_cobro(db, sesion, s)

        assert _a_la_vez(puesto.base, _cerrar(puesto, c), cobrar) == [None, None]
        fila = puesto.fila(hecho.pedido_id)
        assert (fila["estado_economico"], fila["en_corte"]) == ("confirmado", True)
    assert puesto.incidencias() == []
