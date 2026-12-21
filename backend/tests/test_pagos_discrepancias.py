"""Feature 015 · US8: un cobro que no coincide no activa nada y abre su incidencia (T080, SC-006).

Cada caso llega como un aviso firmado de verdad (`firmar_aviso`) con el doble de la pasarela. El
dinero se registra siempre (FR-023, FR-040); la anualidad, solo si todo coincide y la cuenta está
activa (FR-016, FR-017 y FR-024). Una incidencia abierta por pago y tipo, aunque el aviso se
repita o llegue con otro identificador (FR-017, FR-019).
"""

from datetime import UTC, datetime

import pytest
from pydantic import SecretStr
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.pagos.pasarela import PasarelaCaida
from app.services import membresia as servicio_membresia
from app.services import pagos as servicio_pagos
from app.services.errores import Conflicto
from tests.conftest import (
    PASSWORD_CUENTA,
    aviso_sesion,
    cliente_pagos,
    conceder,
    consultar,
    crear_cuenta,
    entrar_cuenta,
    escribir_cuenta,
    plan_con_precio,
)
from tests.pasarela_simulada import PasarelaSimulada
from tests.test_pagos_webhook import (
    CLIENTE_STRIPE,
    COMPLETADA,
    abrir_pago,
    cobro,
    contar,
    enviar,
    eventos,
    filas,
    pago,
    resumen,
)

EN_REVISION = "Pagado · en revisión"
REVISADO = "Pagado · revisado por la asociación"
NADA_CONCEDIDO = {"socios": 0, "anualidades": 0, "carnets": 0, "correos": 0}


@pytest.fixture
def pasarela() -> PasarelaSimulada:
    p = PasarelaSimulada()
    p.precio("price_pruebasbase", 2000)
    p.precio("price_pruebascolaborador", 3500)
    return p


@pytest.fixture
def base(base_migrada: str) -> str:
    plan_con_precio(base_migrada, "base", 2000)
    plan_con_precio(base_migrada, "colaborador", 3500)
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
def stripe(base, pasarela):
    """Cliente sin sesión de nadie: así llega Stripe."""
    with cliente_pagos(base, pasarela, ip="203.0.113.140") as c:
        yield c


@pytest.fixture
def corredor(base, cuenta, pasarela):
    with cliente_pagos(base, pasarela, ip="203.0.113.141") as c:
        assert entrar_cuenta(c).status_code == 200
        yield c


def incidencias(base) -> list[dict]:
    return filas(base, "SELECT * FROM incidencias_pago ORDER BY id")


def auditadas(base, accion: str) -> list[dict]:
    return [
        f["datos"]
        for f in filas(base, "SELECT datos FROM auditoria WHERE accion = :a ORDER BY id", a=accion)
    ]


def sin_conceder(base) -> dict:
    r = resumen(base)
    return {k: r[k] for k in NADA_CONCEDIDO}


def metadatos(pasarela, cs, **cambios) -> dict:
    return {**pasarela.sesiones[cs].metadatos, **cambios}


# ── Cada comprobación de FR-016 (US8.1 y US8.2) ───────────────────────────────────────────


def _importe(p, cs, cuenta):
    return {"importe_centimos": 1500}, "importe", 2000, 1500


def _moneda(p, cs, cuenta):
    return {"moneda": "usd"}, "moneda", "eur", "usd"


def _plan(p, cs, cuenta):
    return {"metadatos": metadatos(p, cs, plan="colaborador")}, "plan", "base", "colaborador"


def _finalidad(p, cs, cuenta):
    cambio = {"metadatos": metadatos(p, cs, finalidad="cuota_renovacion")}
    return cambio, "finalidad", "cuota_alta", "cuota_renovacion"


def _titular_cuenta(p, cs, cuenta):
    esperado = {"cuenta_id": cuenta, "cliente": CLIENTE_STRIPE}
    recibido = {"cuenta_id": "999999", "cliente": CLIENTE_STRIPE}
    return {"metadatos": metadatos(p, cs, cuenta_id="999999")}, "titular", esperado, recibido


def _titular_cliente(p, cs, cuenta):
    esperado = {"cuenta_id": cuenta, "cliente": CLIENTE_STRIPE}
    recibido = {"cuenta_id": str(cuenta), "cliente": "cus_test_otra_persona"}
    return {"cliente": "cus_test_otra_persona"}, "titular", esperado, recibido


CASOS = {
    "importe": _importe,
    "moneda": _moneda,
    "plan": _plan,
    "finalidad": _finalidad,
    "titular_cuenta": _titular_cuenta,
    "titular_cliente": _titular_cliente,
}


def _comprobar_en_revision(base, pago_id, cs, tipo, esperado, recibido, cobrado):
    """El dinero queda registrado, nada concedido y una sola incidencia del tipo (FR-017)."""
    p = pago(base, pago_id)
    assert p["estado"] == "pagado" and p["cobrado_centimos"] == cobrado
    assert p["pagado_en"] is not None and p["stripe_payment_intent_id"].startswith("pi_test_")
    assert p["socio_id"] is None
    assert sin_conceder(base) == NADA_CONCEDIDO
    [incidencia] = incidencias(base)
    assert (incidencia["tipo"], incidencia["estado"]) == (tipo, "abierta")
    assert (incidencia["pago_id"], incidencia["cuenta_id"]) == (pago_id, p["cuenta_id"])
    assert incidencia["datos"] == {"esperado": esperado, "recibido": recibido, "sesion": cs}
    assert incidencia["detalle"] == servicio_pagos.DETALLES_INCIDENCIA[tipo]
    assert incidencia["evento_id"] == eventos(base)[0]["id"]
    assert auditadas(base, "incidencia.abierta") == [{"tipo": tipo, "pago_id": pago_id}]
    assert auditadas(base, "pago.confirmado") == [{"incidencias": [tipo], "en_revision": True}]


@pytest.mark.parametrize("caso", list(CASOS))
def test_cada_discrepancia_registra_el_cobro_sin_conceder_nada(
    base, cuenta, pasarela, stripe, caso
):
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    campos, tipo, esperado, recibido = CASOS[caso](pasarela, cs, cuenta)
    cuerpo = cobro(pasarela, cs, id=f"evt_test_{caso}", **campos)
    r = enviar(stripe, cuerpo)
    assert (r.status_code, r.json()) == (200, {"recibido": True})
    cobrado = campos.get("importe_centimos", 2000)
    _comprobar_en_revision(base, pago_id, cs, tipo, esperado, recibido, cobrado)
    [evento] = eventos(base)
    assert (evento["estado"], evento["pago_id"]) == ("procesado", pago_id)

    # El mismo aviso repetido y el mismo cobro con otro identificador no abren nada más.
    assert enviar(stripe, cuerpo).status_code == 200
    otro = aviso_sesion(COMPLETADA, pasarela.sesiones[cs], id=f"evt_test_{caso}_bis")
    assert enviar(stripe, otro).status_code == 200
    _comprobar_en_revision(base, pago_id, cs, tipo, esperado, recibido, cobrado)
    assert [(e["estado"], e["intentos"]) for e in eventos(base)] == [("procesado", 1)] * 2


def test_una_operacion_distinta_de_la_registrada(base, cuenta, pasarela, stripe):
    # US8.2: el pago apunta a otra sesión de Stripe; los metadatos, a este pago.
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    consultar(
        base, "UPDATE pagos SET stripe_checkout_id = 'cs_test_registrada' WHERE id = :i", i=pago_id
    )
    assert enviar(stripe, cobro(pasarela, cs, id="evt_test_sesion")).status_code == 200
    _comprobar_en_revision(base, pago_id, cs, "sesion", "cs_test_registrada", cs, 2000)
    # La operación registrada no se sustituye por la recibida.
    assert pago(base, pago_id)["stripe_checkout_id"] == "cs_test_registrada"


def test_varias_discrepancias_abren_una_incidencia_por_tipo(base, cuenta, pasarela, stripe):
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    campos = {"importe_centimos": 3500, "metadatos": metadatos(pasarela, cs, plan="colaborador")}
    cuerpo = cobro(pasarela, cs, id="evt_test_varias", **campos)
    assert enviar(stripe, cuerpo).status_code == 200
    assert enviar(stripe, cuerpo).status_code == 200
    assert [
        (i["tipo"], i["datos"]["esperado"], i["datos"]["recibido"]) for i in incidencias(base)
    ] == [
        ("importe", 2000, 3500),
        ("plan", "base", "colaborador"),
    ]
    assert len(auditadas(base, "incidencia.abierta")) == 2
    assert auditadas(base, "pago.confirmado") == [
        {"incidencias": ["importe", "plan"], "en_revision": True}
    ]
    assert pago(base, pago_id)["cobrado_centimos"] == 3500
    assert sin_conceder(base) == NADA_CONCEDIDO


def test_un_cobro_sin_pago_conocido(base, cuenta, pasarela, stripe):
    # US8.2: ni los metadatos, ni la referencia, ni la sesión llevan a un pago de esta base.
    pasarela.anadir_sesion(
        "cs_test_desconocida",
        cliente=CLIENTE_STRIPE,
        referencia="999999",
        metadatos={"pago_id": "999999", "cuenta_id": str(cuenta), "plan": "base"},
    )
    cuerpo = cobro(pasarela, "cs_test_desconocida", id="evt_test_desconocido")
    for _ in range(2):
        assert enviar(stripe, cuerpo).status_code == 200
    assert contar(base, "pagos") == 0
    assert sin_conceder(base) == NADA_CONCEDIDO
    [incidencia] = incidencias(base)
    assert incidencia["tipo"] == "pago_desconocido"
    assert (incidencia["pago_id"], incidencia["cuenta_id"]) == (None, None)
    assert incidencia["datos"] == {
        "recibido": 2000,
        "sesion": "cs_test_desconocida",
        "payment_intent": "pi_test_desconocida",
    }
    assert auditadas(base, "incidencia.abierta") == [{"tipo": "pago_desconocido", "pago_id": None}]
    [evento] = eventos(base)
    assert (evento["estado"], evento["intentos"], evento["pago_id"]) == ("procesado", 1, None)


def test_una_sesion_sin_pago_conocido_y_sin_cobro_no_abre_nada(base, cuenta, pasarela, stripe):
    pasarela.anadir_sesion("cs_test_sin_cobro", metadatos={"pago_id": "999999"})
    sesion = pasarela.completar("cs_test_sin_cobro", estado_cobro="unpaid")
    assert enviar(stripe, aviso_sesion(COMPLETADA, sesion)).status_code == 200
    assert incidencias(base) == [] and contar(base, "pagos") == 0


# ── Entorno (US8.3) ───────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("clave", "aviso_real", "esperado", "recibido"),
    [
        ("sk_test_pruebas_015", True, "pruebas", "real"),
        ("sk_live_pruebas_015", False, "real", "pruebas"),
    ],
)
def test_un_aviso_del_otro_entorno_no_cambia_nada(
    base, cuenta, pasarela, clave, aviso_real, esperado, recibido
):
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    cuerpo = aviso_sesion(COMPLETADA, pasarela.completar(cs), id="evt_entorno", livemode=aviso_real)
    with cliente_pagos(base, pasarela, ip="203.0.113.142", stripe_secret_key=SecretStr(clave)) as c:
        for _ in range(2):
            assert enviar(c, cuerpo).status_code == 200
    p = pago(base, pago_id)
    assert (p["estado"], p["cobrado_centimos"], p["pagado_en"]) == ("pendiente", None, None)
    assert sin_conceder(base) == NADA_CONCEDIDO
    [incidencia] = incidencias(base)
    assert (incidencia["tipo"], incidencia["pago_id"]) == ("entorno", None)
    assert incidencia["datos"] == {
        "esperado": esperado,
        "recibido": recibido,
        "evento": "evt_entorno",
        "objeto": cs,
    }
    [evento] = eventos(base)
    assert (evento["estado"], evento["intentos"], evento["modo_real"]) == (
        "ignorado",
        1,
        aviso_real,
    )
    assert auditadas(base, "pago.confirmado") == []


# ── Cuenta no activa y membresía suspendida (US8.4, FR-024) ───────────────────────────────


def test_un_cobro_de_una_cuenta_suspendida_despues_de_iniciar(base, cuenta, pasarela, stripe):
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    consultar(
        base,
        "UPDATE cuentas SET estado = 'suspendida', suspendida_en = now() WHERE id = :i",
        i=cuenta,
    )
    cuerpo = cobro(pasarela, cs, id="evt_test_suspendida")
    for _ in range(2):
        assert enviar(stripe, cuerpo).status_code == 200
    _comprobar_en_revision(base, pago_id, cs, "cuenta_no_activa", "activa", "suspendida", 2000)


def test_un_cobro_de_una_cuenta_dada_de_baja_despues_de_iniciar(base, cuenta, pasarela, corredor):
    # Stripe no responde al anular por la baja: el pago sigue abierto y el cobro llega después.
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    pasarela.fallar("caducar_sesion", PasarelaCaida("APIConnectionError: sin red"))
    baja = escribir_cuenta(
        corredor, "POST", "/api/area/yo/baja", json={"password": PASSWORD_CUENTA}
    )
    assert baja.status_code == 200
    assert pago(base, pago_id)["estado"] == "pendiente"
    assert enviar(corredor, cobro(pasarela, cs, id="evt_test_baja")).status_code == 200
    _comprobar_en_revision(base, pago_id, cs, "cuenta_no_activa", "activa", "baja", 2000)


def test_con_la_membresia_suspendida_se_concede_y_sigue_suspendida(
    base, cuenta, pasarela, corredor
):
    # La suspensión es de la membresía, no de la cuenta: el cobro coincide y se aplica.
    previa = conceder(base, cuenta)
    pago_id, cs = abrir_pago(base, cuenta, pasarela, finalidad="cuota_renovacion")
    consultar(
        base,
        "UPDATE socios SET suspendido_en = now(), motivo_suspension = 'Revisión de la junta' "
        "WHERE cuenta_id = :c",
        c=cuenta,
    )
    assert enviar(corredor, cobro(pasarela, cs, id="evt_test_socio_suspendido")).status_code == 200
    [nueva] = filas(base, "SELECT * FROM anualidades WHERE pago_id = :p", p=pago_id)
    assert nueva["inicio"] == previa["fin"] and nueva["origen"] == "stripe"
    assert incidencias(base) == []
    [(suspendido_en,)] = consultar(
        base, "SELECT suspendido_en FROM socios WHERE cuenta_id = :c", c=cuenta
    )
    assert suspendido_en is not None
    assert corredor.get("/api/area/yo/membresia").json()["membresia"]["estado"] == "suspendida"
    assert [c["plantilla"] for c in filas(base, "SELECT plantilla FROM correos")] == [
        "cuota_renovacion"
    ]


# ── Pago cerrado (US8.5, FR-023) ──────────────────────────────────────────────────────────


@pytest.mark.parametrize("cerrado", ["cancelado", "expirado", "fallido"])
def test_un_cobro_de_un_pago_cerrado_se_concede_y_se_revisa(
    base, cuenta, pasarela, stripe, cerrado
):
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    consultar(base, "UPDATE pagos SET estado = :e WHERE id = :i", e=cerrado, i=pago_id)
    cuerpo = cobro(pasarela, cs, id=f"evt_test_{cerrado}")
    for _ in range(2):
        assert enviar(stripe, cuerpo).status_code == 200
    p = pago(base, pago_id)
    assert (p["estado"], p["cobrado_centimos"]) == ("pagado", 2000)
    # El dinero se ha cobrado y todo lo demás coincide: hay anualidad, carnet y un correo.
    [anualidad] = filas(base, "SELECT * FROM anualidades")
    assert anualidad["pago_id"] == pago_id and p["socio_id"] is not None
    assert resumen(base) == {
        "socios": 1,
        "anualidades": 1,
        "carnets": 1,
        "correos": 1,
        "incidencias_pago": 1,
    }
    [incidencia] = incidencias(base)
    assert (incidencia["tipo"], incidencia["pago_id"]) == ("pago_cerrado", pago_id)
    assert incidencia["datos"] == {"esperado": cerrado, "sesion": cs}
    assert auditadas(base, "pago.confirmado") == [
        {"anualidad_id": anualidad["id"], "en_revision": False}
    ]


# ── Concesión fallida (FR-018) ────────────────────────────────────────────────────────────


def test_si_la_anualidad_no_se_puede_conceder_queda_el_cobro_sin_nada_mas(
    base, cuenta, pasarela, stripe, monkeypatch
):
    # Un solape no se arregla repitiendo el aviso: la 014 lo rechaza después de crear el socio,
    # el carnet y la anualidad, y el `SAVEPOINT` lo deshace todo menos el cobro.
    real = servicio_membresia.conceder_anualidad

    def con_solape(*args, **kwargs):
        real(*args, **kwargs)
        raise Conflicto(servicio_membresia.SOLAPE)

    monkeypatch.setattr(servicio_membresia, "conceder_anualidad", con_solape)
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    cuerpo = cobro(pasarela, cs, id="evt_test_solape")
    for _ in range(2):
        r = enviar(stripe, cuerpo)
        assert (r.status_code, r.json()) == (200, {"recibido": True})
    p = pago(base, pago_id)
    assert (p["estado"], p["cobrado_centimos"], p["socio_id"]) == ("pagado", 2000, None)
    assert sin_conceder(base) == NADA_CONCEDIDO
    assert consultar(base, "SELECT valor FROM contadores WHERE nombre = 'socios'") == [(0,)]
    assert auditadas(base, "socio.creado") == [] and auditadas(base, "anualidad.registrada") == []
    [incidencia] = incidencias(base)
    assert incidencia["tipo"] == "concesion_fallida"
    assert incidencia["datos"] == {"motivo": servicio_membresia.SOLAPE, "sesion": cs}
    assert auditadas(base, "pago.confirmado") == [
        {"incidencias": ["concesion_fallida"], "en_revision": True}
    ]
    [evento] = eventos(base)
    assert (evento["estado"], evento["intentos"]) == ("procesado", 1)


# ── Cobro duplicado (FR-019) ──────────────────────────────────────────────────────────────


def test_un_segundo_cobro_del_mismo_pago_abre_una_incidencia_y_no_concede_otra_vez(
    base, cuenta, pasarela, stripe
):
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    assert enviar(stripe, cobro(pasarela, cs, id="evt_test_primero")).status_code == 200
    primero = pago(base, pago_id)
    # Otra sesión de Stripe que dice ser del mismo pago, cobrada con otra operación.
    pasarela.anadir_sesion(
        "cs_test_segunda",
        cliente=CLIENTE_STRIPE,
        referencia=str(pago_id),
        metadatos=dict(pasarela.sesiones[cs].metadatos),
    )
    segunda = pasarela.completar("cs_test_segunda", payment_intent="pi_test_segundo")
    for evento_id in ("evt_test_segundo", "evt_test_segundo_bis"):
        assert enviar(stripe, aviso_sesion(COMPLETADA, segunda, id=evento_id)).status_code == 200
    assert resumen(base) == {
        "socios": 1,
        "anualidades": 1,
        "carnets": 1,
        "correos": 1,
        "incidencias_pago": 1,
    }
    despues = pago(base, pago_id)
    for campo in ("estado", "cobrado_centimos", "pagado_en", "stripe_payment_intent_id"):
        assert despues[campo] == primero[campo]
    [incidencia] = incidencias(base)
    assert (incidencia["tipo"], incidencia["pago_id"]) == ("duplicado", pago_id)
    assert incidencia["datos"] == {
        "esperado": primero["stripe_payment_intent_id"],
        "recibido": "pi_test_segundo",
        "sesion": "cs_test_segunda",
    }
    assert auditadas(base, "incidencia.abierta") == [{"tipo": "duplicado", "pago_id": pago_id}]
    assert len(auditadas(base, "pago.confirmado")) == 1


# ── Lo que ve la persona con un pago en revisión (US8.6, FR-040) ──────────────────────────


def _resolver(base, incidencia_id: int) -> None:
    engine = create_engine(base)
    with Session(engine) as db:
        servicio_pagos.resolver_incidencia(
            db, incidencia_id, "Revisado con la persona", 1, None, datetime.now(UTC)
        )
        db.commit()
    engine.dispose()


def test_un_pago_en_revision_no_hace_socia_ni_impide_pagar_otra_vez(
    base, cuenta, pasarela, corredor
):
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    assert enviar(corredor, cobro(pasarela, cs, importe_centimos=1500)).status_code == 200

    resultado = corredor.get(f"/api/area/yo/pagos/{pago_id}").json()
    assert (resultado["estado"], resultado["estado_texto"]) == ("pagado", EN_REVISION)
    assert resultado["en_revision"] is True and resultado["membresia"] is None
    assert resultado["abierto"] is False and resultado["checkout_url"] is None
    [fila] = corredor.get("/api/area/yo/pagos").json()["pagos"]
    assert (fila["id"], fila["estado_texto"], fila["en_revision"]) == (pago_id, EN_REVISION, True)
    # Nunca socia por ese pago: ni en Mi membresía ni en el inicio del área.
    mia = corredor.get("/api/area/yo/membresia").json()
    assert mia["membresia"]["estado"] == "sin_membresia" and mia["membresia"]["numero"] is None
    assert mia["bloqueo"] is None and mia["pago_abierto"] is None
    assert mia["finalidad"] == "cuota_alta"
    assert corredor.get("/api/area/yo").json()["membresia"]["estado"] == "sin_membresia"
    # Puede empezar otro pago.
    r = escribir_cuenta(
        corredor, "POST", "/api/area/yo/checkout", json={"plan": "base", "renovacion": "manual"}
    )
    assert r.status_code == 201
    assert r.json()["pago_id"] != pago_id
    assert pago(base, r.json()["pago_id"])["estado"] == "pendiente"

    # Cuando la asociación resuelve la incidencia, el pago se lee como revisado, sin anualidad.
    [incidencia] = incidencias(base)
    _resolver(base, incidencia["id"])
    resultado = corredor.get(f"/api/area/yo/pagos/{pago_id}").json()
    assert resultado["estado_texto"] == REVISADO and resultado["membresia"] is None
    assert resultado["en_revision"] is False
    [fila] = [p for p in corredor.get("/api/area/yo/pagos").json()["pagos"] if p["id"] == pago_id]
    assert (fila["estado_texto"], fila["en_revision"]) == (REVISADO, False)
    # Con el segundo pago abierto queda «pendiente»; socia, todavía no.
    mia = corredor.get("/api/area/yo/membresia").json()["membresia"]
    assert (mia["estado"], mia["numero"]) == ("pendiente", None)
    assert contar(base, "anualidades") == 0
