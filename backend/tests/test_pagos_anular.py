"""Feature 015 · US6: retomar o anular un pago sin terminar (T064, research R11, decisión P26).

`POST /api/area/yo/pagos/{id}/anular` cierra primero la sesión en Stripe y solo entonces marca el
pago como anulado. Si Stripe dice que ya se cobró, aplica el cobro con las reglas de una sola vez;
si no responde, el pago sigue abierto (FR-034, FR-035). La baja de la cuenta intenta anular su
pago abierto y se completa igualmente (FR-037). La anualidad vigente nunca cambia (US6.9).
"""

from datetime import UTC, datetime

import pytest

from app.pagos.pasarela import (
    SESION_CADUCADA,
    OperacionRechazada,
    PasarelaCaida,
    SesionNoCaducable,
)
from tests.conftest import (
    CORREO_CUENTA,
    PASSWORD_CUENTA,
    cliente_pagos,
    conceder,
    consultar,
    correos_encolados,
    crear_admin,
    crear_cliente,
    crear_cuenta,
    entrar,
    entrar_cuenta,
    escribir_cuenta,
    pago_pendiente,
    plan_con_precio,
)
from tests.pasarela_simulada import PasarelaSimulada
from tests.test_pagos_consulta import CLAVES
from tests.test_pagos_webhook import CLIENTE_STRIPE, abrir_pago, cobro, enviar

ANULAR = "/api/area/yo/pagos/{}/anular"
NO_SE_PUDO_ANULAR = {"error": "No se ha podido anular el pago. Inténtalo de nuevo."}
YA_NO_ABIERTO = {"error": "Este pago ya no está abierto."}


@pytest.fixture
def pasarela() -> PasarelaSimulada:
    p = PasarelaSimulada()
    p.precio("price_pruebasbase", 2000)
    return p


@pytest.fixture
def base(base_migrada: str) -> str:
    plan_con_precio(base_migrada, "base", 2000)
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


@pytest.fixture
def corredor(base, cuenta, pasarela):
    with cliente_pagos(base, pasarela, ip="203.0.113.91") as c:
        assert entrar_cuenta(c).status_code == 200
        yield c


def anular(c, pago_id, **kw):
    return escribir_cuenta(c, "POST", ANULAR.format(pago_id), **kw)


def estado(base, pago_id) -> str:
    return consultar(base, "SELECT estado FROM pagos WHERE id = :i", i=pago_id)[0][0]


def contar(base, tabla) -> int:
    return consultar(base, f"SELECT count(*) FROM {tabla}")[0][0]


def auditoria_de(base, pago_id, accion) -> list[tuple]:
    return [
        tuple(f)
        for f in consultar(
            base,
            "SELECT actor_tipo, actor_id, datos FROM auditoria "
            "WHERE entidad = 'pago' AND entidad_id = :i AND accion = :a ORDER BY id",
            i=str(pago_id),
            a=accion,
        )
    ]


def anualidades(base) -> list[tuple]:
    return [
        tuple(f) for f in consultar(base, "SELECT id, inicio, fin FROM anualidades ORDER BY id")
    ]


# ── Anular (US6.2, FR-034, FR-035, SC-009) ────────────────────────────────────────────────


def test_anular_cierra_la_sesion_en_stripe_y_permite_empezar_otro(base, cuenta, pasarela, corredor):
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    r = anular(corredor, pago_id)
    assert r.status_code == 200
    cuerpo = r.json()
    assert set(cuerpo) == CLAVES
    assert (cuerpo["id"], cuerpo["estado"], cuerpo["estado_texto"]) == (
        pago_id,
        "cancelado",
        "Anulado",
    )
    assert cuerpo["abierto"] is False and cuerpo["membresia"] is None
    assert cuerpo["checkout_url"] is None
    # Primero se cierra en Stripe.
    assert pasarela.llamadas_a("caducar_sesion") == [{"sesion_id": cs}]
    assert pasarela.sesiones[cs].estado == SESION_CADUCADA
    assert auditoria_de(base, pago_id, "pago.anulado") == [
        ("cuenta", cuenta, {"causa": "anulacion"})
    ]
    assert contar(base, "anualidades") == 0 and contar(base, "socios") == 0
    # En el acto se puede empezar otro, con una sesión nueva.
    r = escribir_cuenta(
        corredor, "POST", "/api/area/yo/checkout", json={"plan": "base", "renovacion": "manual"}
    )
    assert r.status_code == 201
    assert r.json()["pago_id"] != pago_id
    assert r.json()["checkout_url"] != f"https://checkout.stripe.com/c/pay/{cs}"


def test_un_pago_sin_sesion_se_anula_sin_llamar_a_stripe(base, cuenta, pasarela, corredor):
    pago_id, _ = pago_pendiente(base, cuenta, con_sesion=False)
    r = anular(corredor, pago_id)
    assert (r.status_code, r.json()["estado"]) == (200, "cancelado")
    assert pasarela.llamadas == []
    assert auditoria_de(base, pago_id, "pago.anulado") == [
        ("cuenta", cuenta, {"causa": "anulacion"})
    ]


def test_si_stripe_ya_lo_habia_cobrado_se_confirma_en_lugar_de_anularse(
    base, cuenta, pasarela, corredor
):
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    pasarela.completar(cs)
    r = anular(corredor, pago_id)
    assert r.status_code == 200
    cuerpo = r.json()
    assert (cuerpo["estado"], cuerpo["estado_texto"]) == ("pagado", "Pagado")
    assert cuerpo["membresia"]["numero"] == 1
    # Cerrar, ver que ya se cobró y, después de responder, pedir el recibo (R10).
    assert pasarela.llamadas == [
        ("caducar_sesion", {"sesion_id": cs}),
        ("obtener_sesion", {"sesion_id": cs, "con_recibo": False}),
        ("obtener_sesion", {"sesion_id": cs, "con_recibo": True}),
    ]
    recibo = consultar(base, "SELECT url_recibo FROM pagos WHERE id = :i", i=pago_id)[0][0]
    assert recibo.startswith("https://pay.stripe.com/receipts/")
    assert auditoria_de(base, pago_id, "pago.anulado") == []
    assert len(auditoria_de(base, pago_id, "pago.confirmado")) == 1
    assert contar(base, "anualidades") == 1
    assert [c["plantilla"] for c in correos_encolados(base, "cuota_alta")] == ["cuota_alta"]
    # Lo que se repita después no cambia nada: el pago ya no está abierto.
    r = anular(corredor, pago_id)
    assert (r.status_code, r.json()) == (409, YA_NO_ABIERTO)
    assert contar(base, "anualidades") == 1


def test_si_stripe_ya_lo_habia_caducado_queda_caducado(base, cuenta, pasarela, corredor):
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    pasarela.caducar(cs)
    r = anular(corredor, pago_id)
    assert (r.status_code, r.json()["estado"], r.json()["estado_texto"]) == (
        200,
        "expirado",
        "Caducado",
    )
    assert auditoria_de(base, pago_id, "pago.caducado") == [
        ("sistema", None, {"origen": "anulacion"})
    ]
    assert auditoria_de(base, pago_id, "pago.anulado") == []


@pytest.mark.parametrize(
    "error",
    [
        PasarelaCaida("APIConnectionError: sin red"),
        OperacionRechazada("AuthenticationError: clave revocada"),
    ],
    ids=["caida", "clave-revocada"],
)
def test_si_stripe_no_lo_cierra_503_sigue_abierto_y_se_puede_reintentar(
    base, cuenta, pasarela, corredor, error
):
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    pasarela.fallar("caducar_sesion", error)
    r = anular(corredor, pago_id)
    assert (r.status_code, r.json()) == (503, NO_SE_PUDO_ANULAR)
    assert estado(base, pago_id) == "pendiente"
    assert auditoria_de(base, pago_id, "pago.anulado") == []
    # Mi membresía sigue ofreciendo el mismo pago.
    abierto = corredor.get("/api/area/yo/membresia").json()["pago_abierto"]
    assert abierto["id"] == pago_id and abierto["checkout_url"].endswith(cs)
    # Reintentar funciona en cuanto Stripe responde.
    r = anular(corredor, pago_id)
    assert (r.status_code, r.json()["estado"]) == (200, "cancelado")


def test_si_stripe_no_responde_al_comprobar_el_cobro_tambien_503(base, cuenta, pasarela, corredor):
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    pasarela.fallar("caducar_sesion", SesionNoCaducable("InvalidRequestError: no está abierta"))
    pasarela.fallar("obtener_sesion", PasarelaCaida("Timeout"))
    r = anular(corredor, pago_id)
    assert (r.status_code, r.json()) == (503, NO_SE_PUDO_ANULAR)
    assert estado(base, pago_id) == "pendiente"


def test_si_stripe_lo_mantiene_abierto_no_se_marca_anulado(base, cuenta, pasarela, corredor):
    # Stripe se niega a caducarla pero la sesión sigue abierta: no se puede dar por anulado.
    pago_id, _ = abrir_pago(base, cuenta, pasarela)
    pasarela.fallar("caducar_sesion", SesionNoCaducable("InvalidRequestError: no se puede"))
    r = anular(corredor, pago_id)
    assert (r.status_code, r.json()) == (503, NO_SE_PUDO_ANULAR)
    assert estado(base, pago_id) == "pendiente"


def test_sin_pagos_configurados_no_se_puede_cerrar_en_stripe(base, cuenta, pasarela):
    pago_id, _ = abrir_pago(base, cuenta, pasarela)
    with crear_cliente(base, ip="203.0.113.92") as c:
        assert entrar_cuenta(c).status_code == 200
        r = anular(c, pago_id)
    assert (r.status_code, r.json()) == (503, NO_SE_PUDO_ANULAR)
    assert estado(base, pago_id) == "pendiente"


# ── Errores de acceso y de estado ─────────────────────────────────────────────────────────


def test_un_pago_ajeno_o_inexistente_da_el_mismo_404(base, cuenta, pasarela, corredor):
    otra = crear_cuenta(base, correo="otra@example.test")
    ajeno, _ = abrir_pago(base, otra, pasarela)
    for pago_id in (ajeno, ajeno + 1000):
        r = anular(corredor, pago_id)
        assert (r.status_code, r.json()) == (404, {"error": "No encontramos ese pago."})
    assert pasarela.llamadas == []
    assert estado(base, ajeno) == "pendiente"


@pytest.mark.parametrize("cerrado", ["expirado", "cancelado", "fallido", "procesando"])
def test_un_pago_que_ya_no_esta_pendiente_da_409(base, cuenta, pasarela, corredor, cerrado):
    pago_id, _ = pago_pendiente(base, cuenta, estado=cerrado)
    r = anular(corredor, pago_id)
    assert (r.status_code, r.json()) == (409, YA_NO_ABIERTO)
    assert estado(base, pago_id) == cerrado
    assert pasarela.llamadas == []


def test_un_pago_cobrado_da_409(base, cuenta, pasarela, corredor):
    pago_id, _ = pago_pendiente(
        base, cuenta, estado="pagado", pagado_en=datetime.now(UTC), cobrado_centimos=2000
    )
    r = anular(corredor, pago_id)
    assert (r.status_code, r.json()) == (409, YA_NO_ABIERTO)


def test_sin_origin_sin_csrf_o_sin_sesion_no_se_anula(base, cuenta, pasarela, corredor):
    pago_id, _ = abrir_pago(base, cuenta, pasarela)
    ruta = ANULAR.format(pago_id)
    assert anular(corredor, pago_id, headers={"Origin": "https://otro.example"}).status_code == 403
    assert corredor.post(ruta).status_code == 403  # sin la cabecera CSRF
    with cliente_pagos(base, pasarela, ip="203.0.113.93") as c:
        assert c.post(ruta).status_code == 401
    # La cookie del panel no sirve en el área.
    with crear_cliente(base, ip="203.0.113.94") as c:
        crear_admin(base)
        assert entrar(c).status_code == 200
        assert c.post(ruta).status_code == 401
    assert estado(base, pago_id) == "pendiente"
    assert pasarela.llamadas == []


@pytest.mark.parametrize("valor", ["abc", "0", str(2**63)])
def test_un_identificador_no_valido_da_400(corredor, valor):
    r = escribir_cuenta(corredor, "POST", f"/api/area/yo/pagos/{valor}/anular")
    assert (r.status_code, r.json()) == (400, {"error": "Datos no válidos."})


def test_con_el_area_apagada_no_existe(base, cuenta, pasarela):
    pago_id, _ = abrir_pago(base, cuenta, pasarela)
    with cliente_pagos(base, pasarela, area_activa="no") as c:
        assert c.post(ANULAR.format(pago_id)).status_code == 404
    assert estado(base, pago_id) == "pendiente"


# ── Baja de la cuenta con un pago abierto (FR-037) ────────────────────────────────────────


def dar_de_baja(c):
    return escribir_cuenta(c, "POST", "/api/area/yo/baja", json={"password": PASSWORD_CUENTA})


def test_la_baja_anula_el_pago_abierto(base, cuenta, pasarela, corredor):
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    assert dar_de_baja(corredor).status_code == 200
    assert consultar(base, "SELECT estado FROM cuentas WHERE id = :i", i=cuenta)[0][0] == "baja"
    assert estado(base, pago_id) == "cancelado"
    assert pasarela.llamadas_a("caducar_sesion") == [{"sesion_id": cs}]
    assert auditoria_de(base, pago_id, "pago.anulado") == [("sistema", None, {"causa": "baja"})]


def test_la_baja_anula_tambien_un_pago_sin_sesion(base, cuenta, pasarela, corredor):
    pago_id, _ = pago_pendiente(base, cuenta, con_sesion=False)
    assert dar_de_baja(corredor).status_code == 200
    assert estado(base, pago_id) == "cancelado"
    assert pasarela.llamadas == []


def test_con_stripe_caido_la_baja_se_completa_y_un_cobro_posterior_abre_incidencia(
    base, cuenta, pasarela, corredor
):
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    pasarela.fallar("caducar_sesion", PasarelaCaida("APIConnectionError: sin red"))
    assert dar_de_baja(corredor).status_code == 200
    assert consultar(base, "SELECT estado FROM cuentas WHERE id = :i", i=cuenta)[0][0] == "baja"
    assert estado(base, pago_id) == "pendiente"
    # La persona había pagado en otra pestaña: el dinero se registra, pero no se concede nada.
    assert enviar(corredor, cobro(pasarela, cs)).status_code == 200
    assert estado(base, pago_id) == "pagado"
    assert contar(base, "anualidades") == 0
    tipos = consultar(base, "SELECT tipo FROM incidencias_pago WHERE pago_id = :i", i=pago_id)
    assert [t for (t,) in tipos] == ["cuenta_no_activa"]


def test_la_baja_sin_pago_abierto_no_llama_a_stripe(base, cuenta, pasarela, corredor):
    assert dar_de_baja(corredor).status_code == 200
    assert pasarela.llamadas == []


# ── La anualidad vigente conserva sus fechas (US6.9) ──────────────────────────────────────


def test_anular_o_darse_de_baja_no_toca_la_anualidad_vigente(base, cuenta, pasarela, corredor):
    vigente = conceder(base, cuenta)
    antes = anualidades(base)
    pago_id, _ = abrir_pago(base, cuenta, pasarela, finalidad="cuota_renovacion")
    assert anular(corredor, pago_id).json()["estado"] == "cancelado"
    otro, _ = abrir_pago(base, cuenta, pasarela, finalidad="cuota_renovacion")
    assert dar_de_baja(corredor).status_code == 200
    assert estado(base, otro) == "cancelado"
    assert anualidades(base) == antes
    assert antes[0][0] == vigente["anualidad_id"]


def test_el_correo_de_la_cuenta_no_se_usa_en_la_anulacion(base, cuenta, pasarela, corredor):
    # Nada de lo que se envía a Stripe al anular lleva datos personales: solo el id de la sesión.
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    anular(corredor, pago_id)
    for _, args in pasarela.llamadas:
        assert CORREO_CUENTA not in str(args) and set(args) <= {"sesion_id", "con_recibo"}
