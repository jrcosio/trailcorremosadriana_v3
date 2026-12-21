"""Feature 015 · Convergencia (T105): el bloqueo de un pago relee la fila.

Las sesiones de la API no caducan los objetos al confirmar (`expire_on_commit=False`). Si una
petición ya tiene el pago cargado y otra lo cambia mientras Stripe responde, el `SELECT … FOR
UPDATE` tiene que devolverlo con su estado nuevo; si no, se decidiría con el de antes (FR-011,
FR-019, research R5 y R7). Estas pruebas provocan ese cruce sin depender de los tiempos: la
primera llamada al doble lanza antes otra petición completa, con su propia conexión, y espera a
que termine.
"""

import threading
from collections.abc import Callable

import pytest

from tests.conftest import (
    aviso_sesion,
    cliente_pagos,
    consultar,
    crear_cuenta,
    entrar_cuenta,
    escribir_cuenta,
    plan_con_precio,
)
from tests.pasarela_simulada import PasarelaSimulada
from tests.test_pagos_webhook import CLIENTE_STRIPE, COMPLETADA, abrir_pago, enviar

RESULTADO = "/api/area/yo/pagos/{}"
ANULAR = "/api/area/yo/pagos/{}/anular"
CHECKOUT = "/api/area/yo/checkout"
YA_NO_ABIERTO = {"error": "Este pago ya no está abierto."}


@pytest.fixture
def pasarela() -> PasarelaSimulada:
    p = PasarelaSimulada()
    p.precio("price_pruebasbase", 2000)
    p.precio("price_pruebascolaborador", 3000)
    return p


@pytest.fixture
def base(base_migrada: str) -> str:
    plan_con_precio(base_migrada, "base", 2000)
    plan_con_precio(base_migrada, "colaborador", 3000)
    return base_migrada


@pytest.fixture
def cuenta(base: str) -> int:
    cuenta_id = crear_cuenta(base)
    consultar(
        base,
        "UPDATE cuentas SET stripe_customer_id = :c WHERE id = :i",
        c=CLIENTE_STRIPE,
        i=cuenta_id,
    )
    return cuenta_id


def antes_de(pasarela: PasarelaSimulada, metodo: str, accion: Callable[[], None]) -> None:
    """La primera llamada a `metodo` del doble ejecuta antes `accion` en otro hilo, entera."""
    original = getattr(pasarela, metodo)
    hecho: list[bool] = []

    def envoltura(*args, **kw):
        if not hecho:
            hecho.append(True)
            hilo = threading.Thread(target=accion)
            hilo.start()
            hilo.join(timeout=60)
            assert not hilo.is_alive(), "la petición cruzada no terminó"
        return original(*args, **kw)

    setattr(pasarela, metodo, envoltura)


def contar(base: str, tabla: str) -> int:
    return consultar(base, f"SELECT count(*) FROM {tabla}")[0][0]


def acciones(base: str, pago_id: int) -> list[str]:
    filas = consultar(
        base,
        "SELECT accion FROM auditoria WHERE entidad = 'pago' AND entidad_id = :i ORDER BY id",
        i=str(pago_id),
    )
    return [f[0] for f in filas]


def test_la_consulta_no_vuelve_a_aplicar_el_cobro_que_el_aviso_aplico_mientras_tanto(
    base, cuenta, pasarela
):
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    cuerpo = aviso_sesion(COMPLETADA, pasarela.completar(cs), id="evt_test_t105_consulta")
    codigos: dict[str, int] = {}
    with (
        cliente_pagos(base, pasarela, ip="203.0.113.150") as stripe,
        cliente_pagos(base, pasarela, ip="203.0.113.151") as corredor,
    ):
        assert entrar_cuenta(corredor).status_code == 200
        # Stripe ya avisó del cobro cuando la consulta le pregunta por la sesión.
        antes_de(
            pasarela,
            "obtener_sesion",
            lambda: codigos.__setitem__("aviso", enviar(stripe, cuerpo).status_code),
        )
        r = corredor.get(RESULTADO.format(pago_id))
    assert codigos == {"aviso": 200}
    assert r.status_code == 200, r.text
    assert (r.json()["estado"], r.json()["membresia"]["numero"]) == ("pagado", 1)
    assert contar(base, "anualidades") == 1 and contar(base, "correos") == 1
    assert contar(base, "incidencias_pago") == 0
    assert acciones(base, pago_id).count("pago.confirmado") == 1


def test_anular_no_vuelve_a_aplicar_el_cobro_que_el_aviso_aplico_mientras_tanto(
    base, cuenta, pasarela
):
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    cuerpo = aviso_sesion(COMPLETADA, pasarela.completar(cs), id="evt_test_t105_anular")
    codigos: dict[str, int] = {}
    with (
        cliente_pagos(base, pasarela, ip="203.0.113.152") as stripe,
        cliente_pagos(base, pasarela, ip="203.0.113.153") as corredor,
    ):
        assert entrar_cuenta(corredor).status_code == 200
        # El cobro se confirma justo cuando se pide a Stripe que cierre la sesión.
        antes_de(
            pasarela,
            "caducar_sesion",
            lambda: codigos.__setitem__("aviso", enviar(stripe, cuerpo).status_code),
        )
        r = escribir_cuenta(corredor, "POST", ANULAR.format(pago_id))
    assert codigos == {"aviso": 200}
    assert r.status_code == 200, r.text
    assert r.json()["estado"] == "pagado"
    assert contar(base, "anualidades") == 1 and contar(base, "correos") == 1
    assert contar(base, "incidencias_pago") == 0
    assert acciones(base, pago_id).count("pago.confirmado") == 1
    assert "pago.anulado" not in acciones(base, pago_id)


def test_la_sesion_de_un_pago_sustituido_por_otra_pestana_no_se_guarda_y_se_cierra(
    base, cuenta, pasarela
):
    respuestas = {}
    with (
        cliente_pagos(base, pasarela, ip="203.0.113.154") as pestana1,
        cliente_pagos(base, pasarela, ip="203.0.113.155") as pestana2,
    ):
        assert entrar_cuenta(pestana1).status_code == 200
        assert entrar_cuenta(pestana2).status_code == 200
        # Mientras Stripe crea la sesión del primer pago, la otra pestaña elige otra modalidad:
        # el primero se sustituye (cancelado) y el segundo abre su propia sesión.
        antes_de(
            pasarela,
            "crear_sesion",
            lambda: respuestas.__setitem__(
                "segunda",
                escribir_cuenta(
                    pestana2, "POST", CHECKOUT, json={"plan": "colaborador", "renovacion": "manual"}
                ),
            ),
        )
        primera = escribir_cuenta(
            pestana1, "POST", CHECKOUT, json={"plan": "base", "renovacion": "manual"}
        )
    segunda = respuestas["segunda"]
    assert segunda.status_code == 201, segunda.text
    assert (primera.status_code, primera.json()) == (409, YA_NO_ABIERTO)
    filas = consultar(
        base,
        "SELECT p.id, p.estado, p.stripe_checkout_id, s.codigo FROM pagos p "
        "JOIN planes_socio s ON s.id = p.plan_id ORDER BY p.id",
    )
    (p1, estado1, cs1, plan1), (p2, estado2, cs2, plan2) = filas
    assert (estado1, cs1, plan1) == ("cancelado", None, "base")
    assert (estado2, plan2, segunda.json()["pago_id"]) == ("pendiente", "colaborador", p2)
    # La sesión que Stripe llegó a crear para el primero queda cerrada: no hay dos cobrables.
    [creada] = [s for s in pasarela.sesiones.values() if s.referencia == str(p1)]
    assert pasarela.llamadas_a("caducar_sesion") == [{"sesion_id": creada.id}]
    abiertas = [s for s in pasarela.sesiones.values() if s.estado == "open"]
    assert [s.id for s in abiertas] == [cs2]
