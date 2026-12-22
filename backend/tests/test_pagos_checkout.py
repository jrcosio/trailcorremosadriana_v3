"""Feature 015 · US1: elegir la modalidad e iniciar el pago en Stripe (T028, research R5 y R15).

Con la pasarela simulada (`tests/pasarela_simulada.py`). El servidor registra el pago pendiente con
el importe del plan antes de abrir la sesión; el navegador solo envía la modalidad y la renovación;
un fallo de Stripe deja el pago recuperable sin abrir dos cobros. Los parámetros fijos de la sesión
(pago único, solo tarjeta, idioma y metadatos repetidos en el cobro) los comprueba
`test_pagos_pasarela.py` sobre el SDK de Stripe.
"""

import threading
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.pagos.pasarela import OperacionRechazada, PasarelaCaida
from app.services import pagos as servicio
from app.services.errores import Conflicto
from tests.conftest import (
    CORREO_CUENTA,
    ORIGEN,
    cliente_pagos,
    conceder,
    consultar,
    crear_cliente,
    crear_cuenta,
    entrar_cuenta,
    escribir_cuenta,
    pago_pendiente,
    plan_con_precio,
    preparar_rutas,
)
from tests.pasarela_simulada import CLAVE_PRUEBAS, SECRETO_AVISOS_PRUEBAS, PasarelaSimulada

CHECKOUT = "/api/area/yo/checkout"
MEMBRESIA = "/api/area/yo/membresia"
CUOTA = {"plan": "base", "renovacion": "manual"}
INDISPONIBLE = (
    "El alta en línea está temporalmente indisponible. La asociación puede registrar tu cuota "
    "a mano."
)
PAGO_ABIERTO = "Tienes un pago sin terminar. Continúalo o anúlalo antes de empezar otro."
NO_SE_PUDO = "No se ha podido iniciar el pago. Inténtalo de nuevo."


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
    return crear_cuenta(base)


@pytest.fixture
def corredor(base, cuenta, pasarela):
    with cliente_pagos(base, pasarela, ip="203.0.113.60") as c:
        assert entrar_cuenta(c).status_code == 200
        yield c


def iniciar(c, datos=None):
    return escribir_cuenta(c, "POST", CHECKOUT, json=CUOTA if datos is None else datos)


def filas_pagos(url: str) -> list[dict]:
    return [dict(f._mapping) for f in consultar(url, "SELECT * FROM pagos ORDER BY id")]


def auditorias(url: str, accion: str) -> list[tuple]:
    return [
        tuple(f)
        for f in consultar(
            url,
            "SELECT actor_tipo, actor_id, entidad_id, datos FROM auditoria "
            "WHERE accion = :a ORDER BY id",
            a=accion,
        )
    ]


def plan_id(url: str, codigo: str = "base") -> int:
    return consultar(url, "SELECT id FROM planes_socio WHERE codigo = :c", c=codigo)[0][0]


# ── Inicio correcto ──────────────────────────────────────────────────────────────────────


def test_inicio_correcto_registra_el_pago_y_devuelve_solo_su_id_y_la_pagina(
    base, cuenta, corredor, pasarela
):
    r = iniciar(corredor)
    assert r.status_code == 201, r.text
    cuerpo = r.json()
    # FR-012: solo el pago local y la página de Stripe.
    assert set(cuerpo) == {"pago_id", "checkout_url"}
    [pago] = filas_pagos(base)
    [sesion] = pasarela.sesiones.values()
    assert cuerpo == {"pago_id": pago["id"], "checkout_url": sesion.url}
    assert sesion.url.startswith("https://")
    # FR-008: importe y precio del plan, EUR, alta, renovación manual y el modo de Stripe.
    esperado = {
        "cuenta_id": cuenta,
        "plan_id": plan_id(base),
        "finalidad": "cuota_alta",
        "renovacion": "manual",
        "importe_centimos": 2000,
        "moneda": "EUR",
        "estado": "pendiente",
        "modo_real": False,
        "stripe_price_id": "price_pruebasbase",
        "stripe_checkout_id": sesion.id,
        "checkout_url": sesion.url,
        "socio_id": None,
        "cobrado_centimos": None,
        "pagado_en": None,
    }
    assert {k: pago[k] for k in esperado} == esperado
    assert pago["checkout_expira_en"] == sesion.expira_en
    assert pago["clave_idempotencia"].startswith("pago-")
    # La auditoría: la cuenta inicia el pago, sin datos personales.
    assert auditorias(base, "pago.iniciado") == [
        (
            "cuenta",
            cuenta,
            str(pago["id"]),
            {
                "plan": "base",
                "finalidad": "cuota_alta",
                "renovacion": "manual",
                "importe_centimos": 2000,
            },
        )
    ]


def test_la_sesion_lleva_la_clave_los_metadatos_y_el_retorno_sin_datos_personales(
    base, cuenta, corredor, pasarela
):
    pago_id = iniciar(corredor).json()["pago_id"]
    [pago] = filas_pagos(base)
    resultado = f"{ORIGEN}/area-penasagra/pagos/resultado?pago={pago_id}"
    [cliente] = pasarela.llamadas_a("crear_cliente")
    # El cliente de Stripe solo lleva el identificador de la cuenta (FR-009, SC-011).
    assert cliente == {
        "clave_idempotencia": f"cuenta-{cuenta}-cliente",
        "metadatos": {"cuenta_id": str(cuenta)},
    }
    [cus] = pasarela.clientes
    assert pasarela.llamadas_a("crear_sesion") == [
        {
            "precio": "price_pruebasbase",
            "cliente": cus,
            "referencia": str(pago_id),
            "metadatos": {
                "pago_id": str(pago_id),
                "cuenta_id": str(cuenta),
                "finalidad": "cuota_alta",
                "plan": "base",
            },
            "url_exito": resultado,
            "url_cancelacion": f"{resultado}&cancelado=1",
            "clave_idempotencia": pago["clave_idempotencia"],
        }
    ]
    assert consultar(base, "SELECT stripe_customer_id FROM cuentas")[0][0] == cus
    texto = repr(pasarela.llamadas)
    for personal in (CORREO_CUENTA, "Ana", "Prueba Peñasagra"):
        assert personal not in texto


def test_un_socio_que_renueva_paga_una_renovacion_con_el_importe_de_su_modalidad(
    base, cuenta, corredor, pasarela
):
    conceder(base, cuenta, ahora=datetime.now(UTC) - timedelta(days=400))  # caducada
    r = iniciar(corredor, {"plan": "colaborador", "renovacion": "manual"})
    assert r.status_code == 201, r.text
    [pago] = filas_pagos(base)
    assert (pago["finalidad"], pago["importe_centimos"], pago["stripe_price_id"]) == (
        "cuota_renovacion",
        3500,
        "price_pruebascolaborador",
    )
    assert pasarela.llamadas_a("crear_sesion")[0]["metadatos"]["finalidad"] == "cuota_renovacion"


# ── Entrada: solo la modalidad y la renovación (FR-003, SC-004) ──────────────────────────


@pytest.mark.parametrize(
    ("datos", "etiqueta"),
    [
        ({**CUOTA, "importe_centimos": 1}, "importe"),
        ({**CUOTA, "importe": 1}, "importe"),
        ({**CUOTA, "cuenta_id": 999}, "cuenta"),
        ({**CUOTA, "finalidad": "cuota_renovacion"}, "concepto"),
        ({**CUOTA, "estado": "pagado"}, "estado"),
        ({**CUOTA, "descuento": 50}, "descuento"),
        ({"plan": "oro", "renovacion": "manual"}, "modalidad"),
        ({"renovacion": "manual"}, "modalidad"),
        ({"plan": "base", "renovacion": "mensual"}, "renovación"),
        ({"plan": "base"}, "renovación"),
    ],
)
def test_cualquier_otro_campo_o_valor_da_400_con_su_nombre_y_no_crea_nada(
    base, corredor, pasarela, datos, etiqueta
):
    r = iniciar(corredor, datos)
    assert (r.status_code, r.json()) == (400, {"error": f"Revisa el campo «{etiqueta}»."})
    assert filas_pagos(base) == []
    assert pasarela.llamadas == []


def test_un_campo_raro_no_se_refleja_en_el_error(base, corredor):
    r = iniciar(corredor, {**CUOTA, "<script>": 1})
    assert (r.status_code, r.json()) == (400, {"error": "Datos no válidos."})


def test_sin_sesion_sin_verificar_sin_origin_o_sin_csrf(base, pasarela):
    crear_cuenta(base)
    crear_cuenta(base, correo="sinverificar@example.test", verificada=False)
    with cliente_pagos(base, pasarela, ip="203.0.113.61") as c:
        assert iniciar(c).status_code == 401
        assert entrar_cuenta(c).status_code == 200
        assert c.post(CHECKOUT, json=CUOTA).status_code == 403  # sin CSRF
        otro_origen = {"Origin": "https://otro.example"}
        r = escribir_cuenta(c, "POST", CHECKOUT, json=CUOTA, headers=otro_origen)
        assert r.status_code == 403
    with cliente_pagos(base, pasarela, ip="203.0.113.62") as c:
        assert entrar_cuenta(c, correo="sinverificar@example.test").status_code == 200
        r = iniciar(c)
        assert (r.status_code, r.json()) == (403, {"error": "Confirma tu correo para continuar."})
    assert filas_pagos(base) == []
    assert pasarela.llamadas == []


# ── 409 por estado, en el orden de data-model «Validación» ─────────────────────────────


def test_sin_pagos_disponibles(base, cuenta, pasarela):
    # Sin credenciales (la pasarela no existe) y con los pagos desactivados.
    with crear_cliente(base, ip="203.0.113.63") as c:
        assert entrar_cuenta(c).status_code == 200
        r = iniciar(c)
        assert (r.status_code, r.json()) == (409, {"error": INDISPONIBLE})
    with cliente_pagos(base, pasarela, ip="203.0.113.64", pagos_activos="no") as c:
        assert entrar_cuenta(c).status_code == 200
        r = iniciar(c)
        assert (r.status_code, r.json()) == (409, {"error": INDISPONIBLE})
    assert filas_pagos(base) == []
    assert pasarela.llamadas == []


def _ajustes(url: str) -> Settings:
    from pydantic import SecretStr

    return Settings(
        database_url=url,
        public_origin=ORIGEN,
        area_activa="si",
        pagos_activos="si",
        stripe_secret_key=SecretStr(CLAVE_PRUEBAS),
        stripe_webhook_secret=SecretStr(SECRETO_AVISOS_PRUEBAS),
    )


def test_cuenta_no_activa(base, cuenta, pasarela):
    # La sesión de una cuenta suspendida deja de valer (401); el servicio lo comprueba igual.
    consultar(
        base,
        "UPDATE cuentas SET estado = 'suspendida', suspendida_en = now() WHERE id = :c",
        c=cuenta,
    )
    engine = create_engine(base)
    with Session(engine) as db, pytest.raises(Conflicto) as error:
        servicio.iniciar(db, cuenta, "base", "manual", pasarela, _ajustes(base))
    engine.dispose()
    assert error.value.mensaje == "La cuenta no está activa."
    assert filas_pagos(base) == []


def _suspender(url: str, cuenta: int) -> None:
    consultar(
        url,
        "UPDATE socios SET suspendido_en = now(), motivo_suspension = 'Uso indebido' "
        "WHERE cuenta_id = :c",
        c=cuenta,
    )


def test_membresia_suspendida(base, cuenta, corredor, pasarela):
    conceder(base, cuenta)
    _suspender(base, cuenta)
    r = iniciar(corredor)
    assert (r.status_code, r.json()) == (
        409,
        {"error": "Tu membresía está suspendida. Contacta con la asociación."},
    )
    assert filas_pagos(base) == []


@pytest.mark.parametrize(
    ("sql", "motivo"),
    [
        ("visible = false", "Esta modalidad no está disponible."),
        ("renovacion_manual = false", "Esta modalidad no está disponible."),
        ("importe_centimos = NULL", "Importe pendiente de aprobación."),
        ("stripe_price_unico = NULL", "El alta en línea está temporalmente indisponible."),
    ],
)
def test_plan_no_contratable(base, corredor, pasarela, sql, motivo):
    consultar(base, f"UPDATE planes_socio SET {sql} WHERE codigo = 'base'")
    r = iniciar(corredor)
    assert (r.status_code, r.json()) == (409, {"error": motivo})
    assert filas_pagos(base) == []
    assert pasarela.llamadas == []


def test_anualidad_futura_dice_hasta_cuando_esta_cubierto(base, cuenta, corredor):
    conceder(base, cuenta)
    conceder(base, cuenta)  # encadenada: empieza al terminar la vigente
    fin = consultar(base, "SELECT max(fin) FROM anualidades")[0][0]
    from app.services.fechas import MADRID

    r = iniciar(corredor)
    dia = fin.astimezone(MADRID).strftime("%d/%m/%Y")
    assert (r.status_code, r.json()) == (
        409,
        {"error": f"Ya tienes pagada la cuota hasta el {dia}."},
    )


def test_una_renovacion_con_la_vigente_si_se_puede_pagar(base, cuenta, corredor):
    conceder(base, cuenta)
    assert iniciar(corredor).status_code == 201


def test_pago_abierto(base, cuenta, corredor, pasarela):
    pago_pendiente(base, cuenta)
    r = iniciar(corredor)
    assert (r.status_code, r.json()) == (409, {"error": PAGO_ABIERTO})
    assert len(filas_pagos(base)) == 1
    assert pasarela.llamadas == []


def test_el_orden_de_las_comprobaciones(base, cuenta, corredor):
    conceder(base, cuenta)
    conceder(base, cuenta)
    pago_pendiente(base, cuenta, finalidad="cuota_renovacion")
    consultar(base, "UPDATE planes_socio SET visible = false WHERE codigo = 'base'")
    _suspender(base, cuenta)
    # Suspendida antes que el plan, el plan antes que la anualidad futura, y esta antes que el
    # pago abierto.
    esperados = [
        "Tu membresía está suspendida. Contacta con la asociación.",
        "Esta modalidad no está disponible.",
        "Ya tienes pagada la cuota hasta el",
        PAGO_ABIERTO,
    ]
    for paso, esperado in enumerate(esperados):
        r = iniciar(corredor)
        assert r.status_code == 409 and r.json()["error"].startswith(esperado), (paso, r.text)
        if paso == 0:
            consultar(base, "UPDATE socios SET suspendido_en = NULL, motivo_suspension = NULL")
        elif paso == 1:
            consultar(base, "UPDATE planes_socio SET visible = true")
        elif paso == 2:
            consultar(
                base,
                "UPDATE anualidades SET revocada_en = now(), motivo_revocacion = 'Error' "
                "WHERE inicio > now()",
            )


# ── Fallos de Stripe (FR-011, US1.9) ─────────────────────────────────────────────────────


def test_stripe_caido_deja_el_pago_recuperable_y_el_reintento_lo_reutiliza(
    base, cuenta, corredor, pasarela
):
    pasarela.fallar("crear_sesion", PasarelaCaida("APIConnectionError: sin conexión"))
    r = iniciar(corredor)
    assert (r.status_code, r.json()) == (503, {"error": NO_SE_PUDO})
    [pago] = filas_pagos(base)
    assert (pago["estado"], pago["stripe_checkout_id"]) == ("pendiente", None)
    # Sin sesión no hay nada que continuar: la membresía no está «pendiente».
    assert corredor.get("/api/area/yo").json()["membresia"]["estado"] == "sin_membresia"
    r = iniciar(corredor)
    assert r.status_code == 201, r.text
    [reutilizado] = filas_pagos(base)
    assert reutilizado["id"] == pago["id"] == r.json()["pago_id"]
    claves = {a["clave_idempotencia"] for a in pasarela.llamadas_a("crear_sesion")}
    assert claves == {pago["clave_idempotencia"]}
    assert len(pasarela.llamadas_a("crear_sesion")) == 2
    assert len(auditorias(base, "pago.iniciado")) == 1


def test_stripe_caido_al_crear_el_cliente(base, cuenta, corredor, pasarela):
    pasarela.fallar("crear_cliente", PasarelaCaida("RateLimitError: demasiadas"))
    assert iniciar(corredor).status_code == 503
    assert consultar(base, "SELECT stripe_customer_id FROM cuentas")[0][0] is None
    assert iniciar(corredor).status_code == 201
    assert len(filas_pagos(base)) == 1


def test_con_otro_plan_el_pago_sin_sesion_se_sustituye(base, cuenta, corredor, pasarela):
    pasarela.fallar("crear_sesion", PasarelaCaida("APIError: 500"))
    assert iniciar(corredor).status_code == 503
    r = iniciar(corredor, {"plan": "colaborador", "renovacion": "manual"})
    assert r.status_code == 201, r.text
    anterior, nuevo = filas_pagos(base)
    assert (anterior["estado"], anterior["motivo_fallo"]) == (
        "cancelado",
        "Sustituido antes de abrir el pago en Stripe",
    )
    assert (nuevo["estado"], nuevo["importe_centimos"], nuevo["id"]) == (
        "pendiente",
        3500,
        r.json()["pago_id"],
    )
    assert auditorias(base, "pago.anulado") == [
        ("cuenta", cuenta, str(anterior["id"]), {"causa": "sustituido"})
    ]


def test_un_pago_sin_sesion_de_23_horas_se_da_por_fallido(base, cuenta, corredor, pasarela):
    viejo, _ = pago_pendiente(
        base, cuenta, con_sesion=False, creado_en=datetime.now(UTC) - timedelta(hours=23)
    )
    r = iniciar(corredor)
    assert r.status_code == 201, r.text
    anterior, nuevo = filas_pagos(base)
    assert anterior["id"] == viejo
    assert (anterior["estado"], anterior["motivo_fallo"]) == (
        "fallido",
        "Stripe no abrió el pago en 23 horas",
    )
    assert nuevo["clave_idempotencia"] != anterior["clave_idempotencia"]
    assert [a[0] for a in auditorias(base, "pago.fallido")] == ["sistema"]


def test_stripe_rechaza_el_pago_queda_fallido_y_se_puede_iniciar_otro(
    base, cuenta, corredor, pasarela
):
    error = OperacionRechazada("InvalidRequestError: No such price: 'price_pruebasbase'")
    pasarela.fallar("crear_sesion", error)
    r = iniciar(corredor)
    assert (r.status_code, r.json()) == (503, {"error": NO_SE_PUDO})
    [pago] = filas_pagos(base)
    assert pago["estado"] == "fallido"
    assert "InvalidRequestError" in pago["motivo_fallo"]
    assert len(pago["motivo_fallo"]) <= 300
    [(actor, _, entidad_id, datos)] = auditorias(base, "pago.fallido")
    assert (actor, entidad_id, datos["motivo"]) == (
        "sistema",
        str(pago["id"]),
        pago["motivo_fallo"],
    )
    r = iniciar(corredor)
    assert r.status_code == 201, r.text
    assert [p["estado"] for p in filas_pagos(base)] == ["fallido", "pendiente"]


def test_el_cliente_de_stripe_se_crea_una_vez_por_cuenta(base, cuenta, corredor, pasarela):
    assert iniciar(corredor).status_code == 201
    consultar(base, "UPDATE pagos SET estado = 'expirado'")
    assert iniciar(corredor).status_code == 201
    assert len(pasarela.llamadas_a("crear_cliente")) == 1
    clientes = {a["cliente"] for a in pasarela.llamadas_a("crear_sesion")}
    assert clientes == {consultar(base, "SELECT stripe_customer_id FROM cuentas")[0][0]}


def test_dos_peticiones_a_la_vez_crean_un_solo_pago(base, cuenta, pasarela):
    clientes = [cliente_pagos(base, pasarela, ip=f"203.0.113.{n}") for n in (70, 71)]
    for c in clientes:
        c.__enter__()
        assert entrar_cuenta(c).status_code == 200
        preparar_rutas(c, "GET", "/api/area/yo/membresia", 200)
    barrera = threading.Barrier(2)
    respuestas = []

    def pedir(c) -> None:
        barrera.wait()
        respuestas.append(iniciar(c))

    hilos = [threading.Thread(target=pedir, args=(c,)) for c in clientes]
    try:
        for h in hilos:
            h.start()
        for h in hilos:
            h.join(timeout=60)
    finally:
        for c in clientes:
            c.__exit__(None, None, None)
    codigos = sorted(r.status_code for r in respuestas)
    assert codigos in ([201, 201], [201, 409]), [r.text for r in respuestas]
    [pago] = filas_pagos(base)
    assert {r.json()["pago_id"] for r in respuestas if r.status_code == 201} == {pago["id"]}
    assert len(pasarela.sesiones) == 1


def test_limite_de_diez_inicios_por_hora(base, cuenta):
    with crear_cliente(base, ip="203.0.113.65") as c:
        assert entrar_cuenta(c).status_code == 200
        for _ in range(10):
            assert iniciar(c).status_code == 409
        r = iniciar(c)
        assert r.status_code == 429
        assert int(r.headers["Retry-After"]) > 0


# ── Mi membresía (R15) ───────────────────────────────────────────────────────────────────

CLAVES_MEMBRESIA = {
    "membresia",
    "pagos_disponibles",
    "motivo_no_disponible",
    "bloqueo",
    "planes",
    "pago_abierto",
    "finalidad",
    "inicio_previsto",
    "condiciones",
    "renovacion",  # feature 016
    "automatica",
}


def test_mi_membresia_sin_pagos_configurados(base, cuenta):
    with crear_cliente(base, ip="203.0.113.66") as c:
        assert c.get(MEMBRESIA).status_code == 401
        assert entrar_cuenta(c).status_code == 200
        r = c.get(MEMBRESIA)
    assert r.status_code == 200, r.text
    d = r.json()
    assert set(d) == CLAVES_MEMBRESIA
    assert (d["pagos_disponibles"], d["motivo_no_disponible"]) == (False, INDISPONIBLE)
    assert d["membresia"]["estado"] == "sin_membresia"
    assert [(p["codigo"], p["contratable"], p["motivo_no_contratable"]) for p in d["planes"]] == [
        ("base", False, "El alta en línea está temporalmente indisponible."),
        ("colaborador", False, "El alta en línea está temporalmente indisponible."),
    ]
    assert (d["bloqueo"], d["pago_abierto"], d["finalidad"], d["inicio_previsto"]) == (
        None,
        None,
        "cuota_alta",
        None,
    )
    assert "stripe" not in r.text and "price_" not in r.text


def test_mi_membresia_con_pagos_y_un_pago_abierto(base, cuenta, corredor):
    consultar(
        base,
        "UPDATE cuentas SET condiciones_version = '2027-01', "
        "condiciones_aceptadas_en = '2027-01-10T09:00:00Z'",
    )
    d = corredor.get(MEMBRESIA).json()
    assert d["pagos_disponibles"] is True and d["motivo_no_disponible"] is None
    planes = [(p["codigo"], p["importe_centimos"], p["contratable"]) for p in d["planes"]]
    assert planes == [("base", 2000, True), ("colaborador", 3500, True)]
    assert set(d["planes"][0]) == {
        "codigo",
        "nombre",
        "descripcion",
        "importe_centimos",
        "moneda",
        "contratable",
        "motivo_no_contratable",
        "renovaciones",
    }
    assert d["condiciones"] == {"version": "2027-01", "aceptadas_en": "2027-01-10T09:00:00.000Z"}
    pago_id = iniciar(corredor).json()["pago_id"]
    d = corredor.get(MEMBRESIA).json()
    assert d["membresia"]["estado"] == "pendiente"
    abierto = d["pago_abierto"]
    assert (abierto["id"], abierto["estado_texto"], abierto["abierto"]) == (
        pago_id,
        "Pendiente de pago",
        True,
    )
    assert abierto["concepto"] == "Cuota anual de socio · Base · Alta"
    assert abierto["checkout_url"].startswith("https://checkout.stripe.com/")
    assert "clave_idempotencia" not in str(d) and "cus_" not in str(d)


def test_mi_membresia_bloqueos(base, cuenta, corredor):
    conceder(base, cuenta)
    d = corredor.get(MEMBRESIA).json()
    vigente = d["membresia"]["vigente_hasta"]
    # Socio con la vigente: renovación desde su fin, sin bloqueo.
    assert (d["bloqueo"], d["finalidad"], d["inicio_previsto"]) == (
        None,
        "cuota_renovacion",
        vigente,
    )
    conceder(base, cuenta)
    d = corredor.get(MEMBRESIA).json()
    assert d["bloqueo"]["motivo"] == "anualidad_futura"
    assert d["bloqueo"]["texto"].startswith("Ya tienes pagada la cuota hasta el ")
    assert d["bloqueo"]["hasta"] == d["inicio_previsto"]
    _suspender(base, cuenta)
    d = corredor.get(MEMBRESIA).json()
    assert d["bloqueo"] == {
        "motivo": "suspendida",
        "texto": "Tu membresía está suspendida. Contacta con la asociación.",
        "hasta": None,
    }


def test_mi_membresia_sin_verificar(base, pasarela):
    crear_cuenta(base, verificada=False)
    with cliente_pagos(base, pasarela, ip="203.0.113.67") as c:
        assert entrar_cuenta(c).status_code == 200
        d = c.get(MEMBRESIA).json()
    assert d["bloqueo"] == {
        "motivo": "sin_verificar",
        "texto": "Confirma tu correo para poder pagar la cuota.",
        "hasta": None,
    }


def test_el_area_apagada_oculta_las_rutas(base, cuenta, pasarela):
    with cliente_pagos(base, pasarela, ip="203.0.113.68", area_activa="no") as c:
        assert c.get(MEMBRESIA).status_code == 404
        r = escribir_cuenta(c, "POST", CHECKOUT, json=CUOTA)
        assert (r.status_code, r.json()) == (404, {"error": "No encontrado."})


def test_la_cookie_del_panel_no_abre_las_rutas_del_corredor(base, pasarela):
    from tests.conftest import crear_admin, csrf, entrar

    crear_admin(base)
    with cliente_pagos(base, pasarela, ip="203.0.113.69") as c:
        assert entrar(c).status_code == 200
        assert c.get(MEMBRESIA).status_code == 401
        r = c.post(CHECKOUT, json=CUOTA, headers={"X-CSRF-Token": csrf(c)})
        assert r.status_code == 401
    assert filas_pagos(base) == []
