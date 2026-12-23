"""Feature 022 · US5: una unidad de cada artículo por socio (T015; FR-012, FR-013 y SC-003)."""

import threading

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.services import pedidos
from tests.conftest import consultar
from tests.encargos import CONDICIONES, TALLAS, ajustes
from tests.test_ventajas_concurrencia import _a_la_vez

VEINTE = 20


def _a_la_vez_con_resultado(url: str, cuantas: int, accion):
    """`accion(db)` en tantas conexiones a la vez; los resultados, en cualquier orden."""
    engine = create_engine(url, pool_size=cuantas)
    barrera = threading.Barrier(cuantas)
    hechos: list = []

    def ejecutar() -> None:
        with Session(engine) as db:
            barrera.wait(timeout=30)
            try:
                hechos.append(accion(db))
            except Exception as error:  # noqa: BLE001 - se comprueba en la prueba
                hechos.append(error)

    hilos = [threading.Thread(target=ejecutar) for _ in range(cuantas)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join(timeout=60)
    assert not any(h.is_alive() for h in hilos)
    engine.dispose()
    return hechos


@pytest.mark.parametrize("precio", [0, 2500])
def test_veinte_peticiones_a_la_vez(puesto, precio):
    """SC-003: un pedido, un pago, una página de Stripe y un correo como mucho."""
    puesto.socio()
    cuenta = puesto.cuentas["ana"]
    s = ajustes(puesto.base)
    for vuelta in range(3):
        a = puesto.articulo(puesto.campana(), f"Artículo {vuelta}", precio=precio)
        peticion = pedidos.Peticion(a, None, 1, 1)
        hechos = _a_la_vez_con_resultado(
            puesto.base,
            VEINTE,
            lambda db, p=peticion: pedidos.pedir(db, cuenta, p, puesto.pasarela, s),
        )
        assert [h for h in hechos if isinstance(h, Exception)] == []
        assert len({h.pedido_id for h in hechos}) == 1
        assert [h.creado for h in hechos].count(True) == 1
        assert puesto.contar("pedidos") == vuelta + 1
        if precio:
            [url] = {h.checkout_url for h in hechos}
            assert url.startswith("https://checkout.stripe.com/")
            assert puesto.contar("pagos") == len(puesto.pasarela.sesiones) == vuelta + 1
    assert puesto.contar("correos") == (0 if precio else 3)


def test_repetir_devuelve_el_mismo_pedido(puesto):
    puesto.socio()
    campana = puesto.campana()
    regalo = puesto.articulo(campana, variantes=TALLAS)
    compra = puesto.articulo(campana, "Sudadera ficticia", precio=2500, variantes=TALLAS)
    for a in (regalo, compra):
        primero = puesto.pedir("ana", a, variante="M")
        segundo = puesto.pedir("ana", a, variante="M")
        assert (primero.status_code, segundo.status_code) == (201, 200)
        assert primero.json() == segundo.json()
        r = puesto.pedir("ana", a, variante="L")
        assert (r.status_code, r.json()["error"]) == (409, pedidos.OTRA_VARIANTE)
    # Con la ficha anticuada también: ya lo tiene.
    puesto.cambiar("articulos", regalo, version=5)
    assert puesto.pedir("ana", regalo, variante="M", version=1).status_code == 200
    # Pagado o entregado, sigue siendo su unidad.
    n = consultar(puesto.base, "SELECT id FROM pedidos WHERE articulo_id = :a", a=compra)[0][0]
    puesto.pagar(n)
    r = puesto.pedir("ana", compra, variante="M")
    assert (r.status_code, r.json()["checkout_url"]) == (200, None)
    puesto.paso(n, "disponible")
    puesto.paso(n, "entregado")
    r = puesto.pedir("ana", compra, variante="M")
    assert (r.status_code, r.json()["pedido"]["id"]) == (200, n)
    assert puesto.contar("pedidos") == 2


def test_tras_anular_caducar_o_devolver_se_puede_volver_a_pedir(puesto):
    puesto.socio()
    campana = puesto.campana()
    regalo = puesto.articulo(campana)
    compra = puesto.articulo(campana, "Sudadera ficticia", precio=2500, variantes=TALLAS)
    puesto.anular("ana", puesto.pedido("ana", regalo))
    puesto.pedido("ana", regalo)
    caducado = puesto.pedido("ana", compra, variante="S")
    puesto.caducar(caducado)
    pagado = puesto.comprado("ana", compra, variante="M")
    puesto.devolver(pagado, 2500)
    puesto.comprado("ana", compra, variante="L")
    assert puesto.estados() == [
        ("cancelado", None),
        ("confirmado", "reservado"),
        ("expirado", None),
        ("cancelado", None),
        ("confirmado", "reservado"),
    ]


def test_la_misma_cosa_en_dos_campanas_son_dos_articulos(puesto):
    puesto.socio()
    for _ in range(2):
        puesto.pedido("ana", puesto.articulo(puesto.campana()))
    assert puesto.contar("pedidos") == 2


def test_dos_personas_no_se_estorban(puesto):
    cuentas = puesto.socios_sin_sesion(8)
    a = puesto.articulo(puesto.campana())
    s = ajustes(puesto.base)
    peticion = pedidos.Peticion(a, None, 1, 1)
    errores = _a_la_vez(
        puesto.base, *(lambda db, c=c: pedidos.pedir(db, c, peticion, None, s) for c in cuentas)
    )
    assert errores == [None] * 8
    assert puesto.contar("pedidos") == 8


def test_el_indice_lo_impide_por_si_solo(puesto):
    """La regla no depende solo del bloqueo de la cuenta."""
    puesto.socio()
    a = puesto.articulo(puesto.campana())
    puesto.pedido("ana", a)
    with pytest.raises(IntegrityError, match="uq_pedidos_vivo"):
        consultar(
            puesto.base,
            "INSERT INTO pedidos (cuenta_id, articulo_id, articulo_nombre, modalidad, "
            "precio_centimos, condiciones, estado_economico, estado_logistico, confirmado_en) "
            "VALUES (:c, :a, 'Otra', 'gratis', 0, :t, 'confirmado', 'reservado', now())",
            c=puesto.cuentas["ana"],
            a=a,
            t=CONDICIONES,
        )
