"""Feature 015 · US2: conceder la anualidad una sola vez al confirmarse el cobro (T038, R6–R8).

Los avisos se firman de verdad con el secreto de pruebas (`firmar_aviso`) y la verificación usa el
SDK de Stripe a través del doble (`tests/pasarela_simulada.py`). El webhook no exige sesión,
Origin ni CSRF; la autenticidad la da la firma sobre el cuerpo en bruto (FR-014).
"""

import threading
import time
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import SecretStr

from app.services import correo as servicio_correo
from app.services.membresia import sumar_meses
from tests.conftest import (
    ORIGEN,
    aviso_sesion,
    cliente_pagos,
    consultar,
    crear_cliente,
    crear_cuenta,
    firmar_aviso,
    pago_pendiente,
    plan_con_precio,
    preparar_rutas,
)
from tests.pasarela_simulada import CLAVE_PRUEBAS, SECRETO_AVISOS_PRUEBAS, PasarelaSimulada

WEBHOOK = "/api/stripe/webhook"
COMPLETADA = "checkout.session.completed"
CADUCADA = "checkout.session.expired"
CLIENTE_STRIPE = "cus_test_webhook"


@pytest.fixture
def pasarela() -> PasarelaSimulada:
    return PasarelaSimulada()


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
    with cliente_pagos(base, pasarela, ip="203.0.113.70") as c:
        yield c


def abrir_pago(base, cuenta, pasarela, plan="base", importe=2000, **kw) -> tuple[int, str]:
    """Pago pendiente con su sesión abierta en el doble, como lo deja `POST /yo/checkout`."""
    finalidad = kw.pop("finalidad", "cuota_alta")
    pago_id, cs = pago_pendiente(
        base, cuenta, plan=plan, importe=importe, finalidad=finalidad, **kw
    )
    pasarela.anadir_sesion(
        cs,
        importe_centimos=importe,
        cliente=CLIENTE_STRIPE,
        referencia=str(pago_id),
        metadatos={
            "pago_id": str(pago_id),
            "cuenta_id": str(cuenta),
            "finalidad": finalidad,
            "plan": plan,
        },
    )
    return pago_id, cs


def cobro(pasarela, cs, *, id=None, **campos) -> bytes:
    """Cuerpo del aviso de cobro completado tras pagar en Stripe."""
    return aviso_sesion(COMPLETADA, pasarela.completar(cs, **campos), id=id)


def enviar(c, cuerpo: bytes, firma: str | None = None, **cabeceras):
    cabeceras = {"Content-Type": "application/json", **cabeceras}
    if firma is not False:
        cabeceras["Stripe-Signature"] = firma or firmar_aviso(cuerpo)
    return c.post(WEBHOOK, content=cuerpo, headers=cabeceras)


def pago(base, pago_id) -> dict:
    return dict(consultar(base, "SELECT * FROM pagos WHERE id = :i", i=pago_id)[0]._mapping)


def filas(base, sql, **p) -> list[dict]:
    return [dict(f._mapping) for f in consultar(base, sql, **p)]


def contar(base, tabla) -> int:
    return consultar(base, f"SELECT count(*) FROM {tabla}")[0][0]


def eventos(base) -> list[dict]:
    return filas(base, "SELECT * FROM eventos_stripe ORDER BY id")


def resumen(base) -> dict:
    """Lo que no debe duplicarse nunca (SC-003)."""
    return {
        t: contar(base, t)
        for t in ("socios", "anualidades", "carnets", "correos", "incidencias_pago")
    }


# ── Alta ──────────────────────────────────────────────────────────────────────────────────


def test_el_aviso_de_cobro_marca_el_pago_y_concede_la_anualidad(base, cuenta, pasarela, stripe):
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    antes = datetime.now(UTC)
    r = enviar(stripe, cobro(pasarela, cs, id="evt_test_alta"))
    assert (r.status_code, r.json()) == (200, {"recibido": True})

    p = pago(base, pago_id)
    assert p["estado"] == "pagado" and p["cobrado_centimos"] == 2000
    assert p["stripe_payment_intent_id"] == f"pi_test_{cs.rsplit('_', 1)[-1]}"
    assert antes - timedelta(seconds=1) <= p["pagado_en"] <= datetime.now(UTC)
    # US2.1: número de socio siguiente, anualidad de doce meses desde la confirmación y carnet.
    [socio] = filas(base, "SELECT * FROM socios")
    assert socio["cuenta_id"] == cuenta and socio["numero"] == 1
    assert p["socio_id"] == socio["id"]
    [anualidad] = filas(base, "SELECT * FROM anualidades")
    assert anualidad["origen"] == "stripe" and anualidad["pago_id"] == pago_id
    assert anualidad["importe_centimos"] == 2000 and anualidad["medio"] is None
    assert abs(anualidad["inicio"] - p["pagado_en"]) < timedelta(seconds=1)
    assert anualidad["fin"] == sumar_meses(anualidad["inicio"], 12)
    assert contar(base, "carnets") == 1
    # FR-025: un correo de alta, con su clave única y sin referencias de Stripe.
    [mensaje] = filas(base, "SELECT * FROM correos")
    assert mensaje["plantilla"] == "cuota_alta"
    [aviso] = filas(base, "SELECT * FROM avisos")
    assert aviso["clave"] == f"anualidad-{anualidad['id']}-confirmacion"
    assert (aviso["tipo"], aviso["correo_id"], aviso["pago_id"]) == ("alta", mensaje["id"], pago_id)
    assert mensaje["cuenta_id"] == cuenta
    assert mensaje["datos"]["numero"] == "0001"
    assert mensaje["datos"]["importe_centimos"] == 2000
    assert mensaje["datos"]["pagos"] == f"{ORIGEN}/area-penasagra/pagos"
    assert "cs_" not in str(mensaje["datos"]) and "pi_" not in str(mensaje["datos"])
    # Auditoría del sistema, sin secretos ni datos de tarjeta.
    [(actor, datos)] = consultar(
        base,
        "SELECT actor_tipo, datos FROM auditoria WHERE accion = 'pago.confirmado'",
    )
    assert actor == "sistema"
    assert datos == {"anualidad_id": anualidad["id"], "en_revision": False}
    assert consultar(
        base, "SELECT actor_tipo FROM auditoria WHERE accion = 'anualidad.registrada'"
    ) == [("sistema",)]
    # FR-015: el aviso, una vez, procesado y enlazado a su pago.
    [evento] = eventos(base)
    assert evento["stripe_event_id"] == "evt_test_alta"
    assert evento["tipo"] == COMPLETADA and evento["objeto_id"] == cs
    assert (evento["estado"], evento["intentos"], evento["pago_id"]) == ("procesado", 1, pago_id)
    assert evento["procesado_en"] is not None and evento["ultimo_error"] is None
    assert contar(base, "incidencias_pago") == 0


def test_el_registro_del_aviso_solo_guarda_lo_minimo(base, cuenta, pasarela, stripe):
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    assert enviar(stripe, cobro(pasarela, cs)).status_code == 200
    columnas = {
        f[0]
        for f in consultar(
            base,
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_name = 'eventos_stripe'",
        )
    }
    # Sin el cuerpo, la firma ni datos del medio de pago (FR-015).
    assert columnas == {
        "id",
        "stripe_event_id",
        "tipo",
        "objeto_id",
        "pago_id",
        "modo_real",
        "estado",
        "intentos",
        "ultimo_error",
        "recibido_en",
        "procesado_en",
    }
    [evento] = eventos(base)
    assert evento["modo_real"] is False


# ── Una sola vez (SC-003, FR-019) ─────────────────────────────────────────────────────────


def test_diez_avisos_iguales_en_serie_aplican_el_cobro_una_vez(base, cuenta, pasarela, stripe):
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    cuerpo = cobro(pasarela, cs, id="evt_test_serie")
    for _ in range(10):
        r = enviar(stripe, cuerpo)
        assert (r.status_code, r.json()) == (200, {"recibido": True})
    assert pago(base, pago_id)["estado"] == "pagado"
    assert resumen(base) == {
        "socios": 1,
        "anualidades": 1,
        "carnets": 1,
        "correos": 1,
        "incidencias_pago": 0,
    }
    [evento] = eventos(base)
    assert (evento["estado"], evento["intentos"]) == ("procesado", 1)


def test_diez_avisos_iguales_a_la_vez_aplican_el_cobro_una_vez(base, cuenta, pasarela):
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    cuerpo = cobro(pasarela, cs, id="evt_test_paralelo")
    firma = firmar_aviso(cuerpo)
    clientes = [cliente_pagos(base, pasarela, ip=f"203.0.113.{80 + n}") for n in range(10)]
    for c in clientes:
        c.__enter__()
        # Sin firma: 400 y nada registrado (conftest.preparar_rutas).
        preparar_rutas(c, "POST", WEBHOOK, 400, content=b"{}")
    barrera = threading.Barrier(10)
    respuestas: list[int] = []

    def enviar_a_la_vez(c):
        barrera.wait()
        respuestas.append(enviar(c, cuerpo, firma).status_code)

    hilos = [threading.Thread(target=enviar_a_la_vez, args=(c,)) for c in clientes]
    try:
        for h in hilos:
            h.start()
        for h in hilos:
            h.join(timeout=60)
    finally:
        for c in clientes:
            c.__exit__(None, None, None)
    assert respuestas == [200] * 10
    assert pago(base, pago_id)["estado"] == "pagado"
    assert resumen(base)["anualidades"] == 1 and resumen(base)["correos"] == 1
    assert resumen(base)["socios"] == 1
    [evento] = eventos(base)
    assert (evento["estado"], evento["intentos"]) == ("procesado", 1)


def test_avisos_distintos_del_mismo_pago_y_la_caducidad_despues(base, cuenta, pasarela, stripe):
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    sesion = pasarela.completar(cs)
    # El mismo cobro llega con dos identificadores de aviso, y después una caducidad antigua.
    assert enviar(stripe, aviso_sesion(COMPLETADA, sesion, id="evt_test_a")).status_code == 200
    assert enviar(stripe, aviso_sesion(COMPLETADA, sesion, id="evt_test_b")).status_code == 200
    caducada = aviso_sesion(CADUCADA, pasarela.caducar(cs), id="evt_test_c")
    assert enviar(stripe, caducada).status_code == 200
    # US2.3 y US2.6: sigue cobrado, una anualidad y un correo; ningún duplicado.
    assert pago(base, pago_id)["estado"] == "pagado"
    assert resumen(base) == {
        "socios": 1,
        "anualidades": 1,
        "carnets": 1,
        "correos": 1,
        "incidencias_pago": 0,
    }
    assert [(e["stripe_event_id"], e["estado"], e["pago_id"]) for e in eventos(base)] == [
        ("evt_test_a", "procesado", pago_id),
        ("evt_test_b", "procesado", pago_id),
        ("evt_test_c", "procesado", pago_id),
    ]
    assert consultar(base, "SELECT count(*) FROM auditoria WHERE accion = 'pago.caducado'") == [
        (0,)
    ]


def test_un_cobro_de_un_pago_anulado_se_aplica_y_se_revisa(base, cuenta, pasarela, stripe):
    # FR-023, US8.5: la persona lo anuló, pero el cobro llegó a completarse en Stripe.
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    consultar(base, "UPDATE pagos SET estado = 'cancelado' WHERE id = :i", i=pago_id)
    assert enviar(stripe, cobro(pasarela, cs)).status_code == 200
    assert pago(base, pago_id)["estado"] == "pagado"
    assert contar(base, "anualidades") == 1
    [incidencia] = filas(base, "SELECT * FROM incidencias_pago")
    assert (incidencia["tipo"], incidencia["pago_id"], incidencia["cuenta_id"]) == (
        "pago_cerrado",
        pago_id,
        cuenta,
    )
    assert incidencia["datos"]["esperado"] == "cancelado"


# ── Caducidad y tipos no usados (FR-021) ──────────────────────────────────────────────────


def test_la_caducidad_marca_el_pago_abierto_como_caducado(base, cuenta, pasarela, stripe):
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    r = enviar(stripe, aviso_sesion(CADUCADA, pasarela.caducar(cs), id="evt_test_caduca"))
    assert (r.status_code, r.json()) == (200, {"recibido": True})
    assert pago(base, pago_id)["estado"] == "expirado"
    assert resumen(base)["anualidades"] == 0 and resumen(base)["correos"] == 0
    assert consultar(
        base, "SELECT actor_tipo, entidad_id, datos FROM auditoria WHERE accion = 'pago.caducado'"
    ) == [("sistema", str(pago_id), {"origen": "aviso"})]
    [evento] = eventos(base)
    assert (evento["estado"], evento["pago_id"]) == ("procesado", pago_id)


def test_un_tipo_no_usado_queda_ignorado_y_se_responde_recibido(base, cuenta, pasarela, stripe):
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    cuerpo = aviso_sesion(
        "checkout.session.async_payment_failed", pasarela.sesiones[cs], id="evt_test_otro"
    )
    r = enviar(stripe, cuerpo)
    assert (r.status_code, r.json()) == (200, {"recibido": True})
    [evento] = eventos(base)
    assert (evento["estado"], evento["intentos"], evento["pago_id"]) == ("ignorado", 1, None)
    assert evento["procesado_en"] is not None
    assert pago(base, pago_id)["estado"] == "pendiente"
    # Repetido, no hace nada más.
    assert enviar(stripe, cuerpo).status_code == 200
    assert eventos(base)[0]["intentos"] == 1


def test_un_aviso_del_otro_entorno_queda_ignorado_con_su_incidencia(base, cuenta, pasarela, stripe):
    # US8.3: con la clave de pruebas llega un aviso del modo real.
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    sesion = pasarela.completar(cs)
    r = enviar(stripe, aviso_sesion(COMPLETADA, sesion, id="evt_live_1", livemode=True))
    assert r.status_code == 200
    assert pago(base, pago_id)["estado"] == "pendiente"
    assert resumen(base)["anualidades"] == 0
    [evento] = eventos(base)
    assert (evento["estado"], evento["modo_real"], evento["pago_id"]) == ("ignorado", True, None)
    [incidencia] = filas(base, "SELECT * FROM incidencias_pago")
    assert incidencia["tipo"] == "entorno" and incidencia["pago_id"] is None
    assert incidencia["datos"]["esperado"] == "pruebas"
    assert incidencia["datos"]["recibido"] == "real"


# ── Firma, tamaño y configuración (FR-014, FR-048, FR-057) ────────────────────────────────


def _sin_efecto(base, pago_id):
    assert eventos(base) == []
    assert contar(base, "incidencias_pago") == 0
    assert pago(base, pago_id)["estado"] == "pendiente"
    assert resumen(base)["anualidades"] == 0


@pytest.mark.parametrize(
    "caso", ["sin_firma", "invalida", "otro_secreto", "cuerpo_alterado", "antigua", "vacia"]
)
def test_un_aviso_sin_firma_valida_da_400_sin_ningun_efecto(base, cuenta, pasarela, stripe, caso):
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    cuerpo = cobro(pasarela, cs)
    if caso == "sin_firma":
        r = enviar(stripe, cuerpo, firma=False)
    elif caso == "invalida":
        r = enviar(stripe, cuerpo, firma=f"t={int(time.time())},v1={'0' * 64}")
    elif caso == "otro_secreto":
        r = enviar(stripe, cuerpo, firma=firmar_aviso(cuerpo, "whsec_otro_secreto"))
    elif caso == "cuerpo_alterado":
        firma = firmar_aviso(cuerpo)
        alterado = cuerpo.replace(b'"amount_total": 2000', b'"amount_total": 1')
        assert alterado != cuerpo
        r = enviar(stripe, alterado, firma=firma)
    elif caso == "antigua":
        # Más de cinco minutos: un aviso capturado no se puede reenviar después.
        r = enviar(stripe, cuerpo, firma=firmar_aviso(cuerpo, t=int(time.time()) - 301))
    else:
        r = enviar(stripe, b"", firma=firmar_aviso(b""))
    assert (r.status_code, r.json()) == (400, {"error": "Firma no válida."})
    _sin_efecto(base, pago_id)


def test_un_cuerpo_de_mas_de_256_kib_da_413_antes_de_verificar(base, cuenta, pasarela, stripe):
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    relleno = "x" * (256 * 1024)
    cuerpo = aviso_sesion(COMPLETADA, pasarela.completar(cs), relleno=relleno)
    assert len(cuerpo) > 256 * 1024
    r = enviar(stripe, cuerpo)
    assert (r.status_code, r.json()) == (413, {"error": "El aviso es demasiado grande."})
    assert pasarela.llamadas_a("verificar_aviso") == []
    _sin_efecto(base, pago_id)


@pytest.mark.parametrize(
    "ajustes",
    [
        {},
        {"stripe_secret_key": SecretStr(CLAVE_PRUEBAS)},
        {"stripe_webhook_secret": SecretStr(SECRETO_AVISOS_PRUEBAS)},
    ],
    ids=["nada", "sin_secreto_de_avisos", "sin_clave"],
)
def test_sin_configuracion_responde_503_para_que_stripe_repita(base, cuenta, pasarela, ajustes):
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    cuerpo = cobro(pasarela, cs)
    # Sin el doble: la dependencia real no tiene con qué construir la pasarela.
    with crear_cliente(base, pagos_activos="si", **ajustes) as c:
        r = enviar(c, cuerpo)
    assert (r.status_code, r.json()) == (503, {"error": "Los pagos no están configurados."})
    _sin_efecto(base, pago_id)


def test_con_los_pagos_desactivados_el_aviso_se_procesa(base, cuenta, pasarela):
    # FR-048: apagar los pagos nuevos no pierde un cobro ya iniciado.
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    with cliente_pagos(base, pasarela, pagos_activos="no") as c:
        assert enviar(c, cobro(pasarela, cs)).status_code == 200
    assert pago(base, pago_id)["estado"] == "pagado"
    assert contar(base, "anualidades") == 1


def test_con_el_area_apagada_el_webhook_no_existe(base, cuenta, pasarela):
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    with cliente_pagos(base, pasarela, area_activa="no") as c:
        assert enviar(c, cobro(pasarela, cs)).status_code == 404
    _sin_efecto(base, pago_id)


def test_el_webhook_no_exige_sesion_origin_ni_csrf(base, cuenta, pasarela):
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    with cliente_pagos(base, pasarela) as c:
        del c.headers["Origin"]
        assert c.cookies.get("penasagra_socio_csrf") is None
        r = enviar(c, cobro(pasarela, cs, id="evt_test_sin_origin"))
        assert r.status_code == 200
        # Un Origin ajeno tampoco importa: manda la firma.
        sesion = pasarela.sesiones[cs]
        r = enviar(
            c,
            aviso_sesion(COMPLETADA, sesion, id="evt_test_otro_origin"),
            Origin="https://otro.example",
        )
        assert r.status_code == 200
    assert pago(base, pago_id)["estado"] == "pagado"


# ── Fallo pasajero a mitad (US2.5, FR-018) ────────────────────────────────────────────────


def test_un_fallo_a_mitad_no_deja_nada_aplicado_y_la_repeticion_lo_completa(
    base, cuenta, pasarela, stripe, monkeypatch
):
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    cuerpo = cobro(pasarela, cs, id="evt_test_fallo")
    contador = consultar(base, "SELECT valor FROM contadores WHERE nombre = 'socios'")
    encolar = servicio_correo.encolar

    def falla(*a, **kw):
        raise RuntimeError("la cola no responde")

    # Tras conceder la anualidad, antes del commit.
    monkeypatch.setattr(servicio_correo, "encolar", falla)
    r = enviar(stripe, cuerpo)
    assert (r.status_code, r.json()) == (500, {"error": "No se ha podido procesar el aviso."})
    assert pago(base, pago_id)["estado"] == "pendiente"
    assert resumen(base) == {
        "socios": 0,
        "anualidades": 0,
        "carnets": 0,
        "correos": 0,
        "incidencias_pago": 0,
    }
    assert consultar(base, "SELECT valor FROM contadores WHERE nombre = 'socios'") == contador
    [evento] = eventos(base)
    assert (evento["estado"], evento["intentos"]) == ("error", 1)
    assert evento["ultimo_error"] == "RuntimeError: la cola no responde"
    assert evento["procesado_en"] is None

    # Stripe lo repite y ya funciona.
    monkeypatch.setattr(servicio_correo, "encolar", encolar)
    r = enviar(stripe, cuerpo)
    assert (r.status_code, r.json()) == (200, {"recibido": True})
    assert pago(base, pago_id)["estado"] == "pagado"
    assert resumen(base)["anualidades"] == 1 and resumen(base)["correos"] == 1
    [evento] = eventos(base)
    assert (evento["estado"], evento["intentos"], evento["ultimo_error"]) == ("procesado", 2, None)


def test_el_error_del_aviso_no_guarda_secretos(base, cuenta, pasarela, stripe, monkeypatch):
    pago_id, cs = abrir_pago(base, cuenta, pasarela)

    def falla(*a, **kw):
        raise RuntimeError(f"fallo con {CLAVE_PRUEBAS} y {SECRETO_AVISOS_PRUEBAS}")

    monkeypatch.setattr(servicio_correo, "encolar", falla)
    assert enviar(stripe, cobro(pasarela, cs)).status_code == 500
    [evento] = eventos(base)
    assert CLAVE_PRUEBAS not in evento["ultimo_error"]
    assert SECRETO_AVISOS_PRUEBAS not in evento["ultimo_error"]
    assert "[oculto]" in evento["ultimo_error"]
