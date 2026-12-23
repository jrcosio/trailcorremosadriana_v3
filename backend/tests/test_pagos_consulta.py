"""Feature 015 · US3: volver de Stripe y consultar el estado del pago (T045, research R10).

`GET /api/area/yo/pagos/{id}` devuelve el estado confirmado por el servidor. Si el pago sigue
abierto, puede preguntar a Stripe (como mucho cada 5 s por pago) y aplicar el cobro con las mismas
reglas que el aviso; la petición en sí, sus parámetros o el retorno de Stripe no activan nada
(FR-013, SC-004). El recibo se pide después de responder.
"""

import threading
from datetime import UTC, datetime, timedelta

import pytest

from app.models import Pago
from app.pagos.pasarela import PasarelaCaida
from app.services.membresia import sumar_meses
from app.services.pagos import estado_en_palabras
from tests.conftest import (
    CORREO_CUENTA,
    aviso_sesion,
    cliente_pagos,
    conceder,
    consultar,
    crear_admin,
    crear_cliente,
    crear_cuenta,
    entrar,
    entrar_cuenta,
    pago_pendiente,
    plan_con_precio,
    preparar_rutas,
)
from tests.pasarela_simulada import PasarelaSimulada
from tests.test_pagos_webhook import CLIENTE_STRIPE, COMPLETADA, abrir_pago, enviar

RESULTADO = "/api/area/yo/pagos/{}"
CLAVES = {
    "id",
    "finalidad",
    "concepto",
    "plan",
    "renovacion",  # feature 016
    "importe_centimos",
    "reembolsado_centimos",
    "moneda",
    "estado",
    "estado_texto",
    "abierto",
    "en_revision",
    "creado_en",
    "pagado_en",
    "url_recibo",
    "checkout_url",
    "membresia",
    "pedido",  # feature 022: nulo en una cuota
}


@pytest.fixture
def pasarela() -> PasarelaSimulada:
    return PasarelaSimulada()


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
    with cliente_pagos(base, pasarela, ip="203.0.113.90") as c:
        assert entrar_cuenta(c).status_code == 200
        yield c


def ver(c, pago_id, consulta: str = ""):
    return c.get(RESULTADO.format(pago_id) + consulta)


def estado(base, pago_id) -> str:
    return consultar(base, "SELECT estado FROM pagos WHERE id = :i", i=pago_id)[0][0]


def contar(base, tabla) -> int:
    return consultar(base, f"SELECT count(*) FROM {tabla}")[0][0]


def atrasar_consulta(base, pago_id, segundos=6):
    """Simula que la última consulta a Stripe fue hace `segundos`."""
    consultar(
        base,
        "UPDATE pagos SET consultado_en = now() - make_interval(secs => :s) WHERE id = :i",
        s=segundos,
        i=pago_id,
    )


# ── Acceso (FR-028) ───────────────────────────────────────────────────────────────────────


def test_un_pago_ajeno_o_inexistente_da_el_mismo_404(base, cuenta, pasarela, corredor):
    otra = crear_cuenta(base, correo="otra@example.test")
    ajeno, _ = abrir_pago(base, otra, pasarela)
    for pago_id in (ajeno, ajeno + 1000):
        r = ver(corredor, pago_id)
        assert (r.status_code, r.json()) == (404, {"error": "No encontramos ese pago."})
    # Ni siquiera se pregunta a Stripe por el pago ajeno.
    assert pasarela.llamadas_a("obtener_sesion") == []
    assert estado(base, ajeno) == "pendiente"


@pytest.mark.parametrize("valor", ["abc", "0", "-1", str(2**63)])
def test_un_identificador_no_valido_da_400(corredor, valor):
    r = corredor.get(f"/api/area/yo/pagos/{valor}")
    assert (r.status_code, r.json()) == (400, {"error": "Datos no válidos."})


def test_sin_sesion_401_y_con_la_cookie_del_panel_tambien(base, cuenta, pasarela):
    pago_id, _ = abrir_pago(base, cuenta, pasarela)
    with cliente_pagos(base, pasarela) as c:
        assert ver(c, pago_id).status_code == 401
    with crear_cliente(base) as c:
        crear_admin(base)
        assert entrar(c).status_code == 200
        assert ver(c, pago_id).status_code == 401


def test_con_el_area_apagada_no_existe(base, cuenta, pasarela):
    pago_id, _ = abrir_pago(base, cuenta, pasarela)
    with cliente_pagos(base, pasarela, area_activa="no") as c:
        assert ver(c, pago_id).status_code == 404


# ── Consulta a Stripe con límite (FR-029) ─────────────────────────────────────────────────


def test_pendiente_abierto_en_stripe_sigue_pendiente(base, cuenta, pasarela, corredor):
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    r = ver(corredor, pago_id)
    assert r.status_code == 200
    cuerpo = r.json()
    # Esquema propio, sin la entidad ni referencias internas (FR-054).
    assert set(cuerpo) == CLAVES
    assert cuerpo["estado"] == "pendiente" and cuerpo["estado_texto"] == "Pendiente de pago"
    assert cuerpo["abierto"] is True and cuerpo["membresia"] is None
    assert cuerpo["checkout_url"] == f"https://checkout.stripe.com/c/pay/{cs}"
    assert pasarela.llamadas_a("obtener_sesion") == [{"sesion_id": cs, "con_recibo": False}]


def test_como_mucho_una_consulta_a_stripe_cada_cinco_segundos(base, cuenta, pasarela, corredor):
    pago_id, _ = abrir_pago(base, cuenta, pasarela)
    for _ in range(5):
        assert ver(corredor, pago_id).status_code == 200
    assert len(pasarela.llamadas_a("obtener_sesion")) == 1
    atrasar_consulta(base, pago_id)
    assert ver(corredor, pago_id).status_code == 200
    assert len(pasarela.llamadas_a("obtener_sesion")) == 2


def test_varias_pestanas_a_la_vez_hacen_una_sola_consulta(base, cuenta, pasarela):
    pago_id, _ = abrir_pago(base, cuenta, pasarela)
    clientes = [cliente_pagos(base, pasarela, ip=f"203.0.113.{100 + n}") for n in range(5)]
    for c in clientes:
        c.__enter__()
        assert entrar_cuenta(c).status_code == 200
        preparar_rutas(c, "GET", RESULTADO.format(999999), 404)
    barrera = threading.Barrier(5)
    codigos: list[int] = []

    def consultar_a_la_vez(c):
        barrera.wait()
        codigos.append(ver(c, pago_id).status_code)

    hilos = [threading.Thread(target=consultar_a_la_vez, args=(c,)) for c in clientes]
    try:
        for h in hilos:
            h.start()
        for h in hilos:
            h.join(timeout=60)
    finally:
        for c in clientes:
            c.__exit__(None, None, None)
    assert codigos == [200] * 5
    assert len(pasarela.llamadas_a("obtener_sesion")) == 1


def test_cobrado_en_stripe_la_consulta_aplica_el_cobro_y_pide_el_recibo(
    base, cuenta, pasarela, corredor
):
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    pasarela.completar(cs, url_recibo="https://pay.stripe.com/receipts/prueba/consulta")
    r = ver(corredor, pago_id)
    assert r.status_code == 200
    cuerpo = r.json()
    assert cuerpo["estado"] == "pagado" and cuerpo["estado_texto"] == "Pagado"
    assert cuerpo["abierto"] is False and cuerpo["checkout_url"] is None
    assert cuerpo["membresia"]["numero"] == 1
    assert cuerpo["membresia"]["vigente_hasta"].endswith("Z")
    # Con las mismas reglas que el aviso: anualidad «stripe», correo y auditoría del sistema.
    assert contar(base, "anualidades") == 1 and contar(base, "correos") == 1
    assert consultar(base, "SELECT origen, pago_id FROM anualidades") == [("stripe", pago_id)]
    # El recibo se pide después de responder, con su propia consulta a Stripe.
    assert pasarela.llamadas_a("obtener_sesion")[-1] == {"sesion_id": cs, "con_recibo": True}
    assert consultar(base, "SELECT url_recibo FROM pagos WHERE id = :i", i=pago_id) == [
        ("https://pay.stripe.com/receipts/prueba/consulta",)
    ]
    r = ver(corredor, pago_id)
    assert r.json()["url_recibo"] == "https://pay.stripe.com/receipts/prueba/consulta"
    # Ya cobrado y con recibo, no se vuelve a preguntar a Stripe.
    llamadas = len(pasarela.llamadas_a("obtener_sesion"))
    atrasar_consulta(base, pago_id)
    assert ver(corredor, pago_id).status_code == 200
    assert len(pasarela.llamadas_a("obtener_sesion")) == llamadas


def test_el_inicio_sabe_del_pago_abierto_tambien_al_renovar(base, cuenta, pasarela, corredor):
    """FR-030: `GET /yo` lleva el pago sin terminar para «Consultar el estado», sea alta o
    renovación; sin sesión de Stripe aún no hay nada que consultar."""

    def membresia() -> dict:
        return corredor.get("/api/area/yo").json()["membresia"]

    assert membresia()["pago_abierto_id"] is None
    sin_sesion, _ = pago_pendiente(base, cuenta, con_sesion=False)
    assert (membresia()["estado"], membresia()["pago_abierto_id"]) == ("sin_membresia", None)
    consultar(base, "UPDATE pagos SET estado = 'fallido' WHERE id = :i", i=sin_sesion)
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    assert (membresia()["estado"], membresia()["pago_abierto_id"]) == ("pendiente", pago_id)
    pasarela.completar(cs)
    assert ver(corredor, pago_id).json()["estado"] == "pagado"
    assert (membresia()["estado"], membresia()["pago_abierto_id"]) == ("activa", None)
    # Una renovación anticipada en curso: sigue activa y el inicio la ofrece igual.
    renovacion, _ = abrir_pago(base, cuenta, pasarela, finalidad="cuota_renovacion")
    assert (membresia()["estado"], membresia()["pago_abierto_id"]) == ("activa", renovacion)
    # Mi membresía cuenta lo mismo en su bloque de membresía.
    mia = corredor.get("/api/area/yo/membresia").json()
    assert mia["membresia"]["pago_abierto_id"] == mia["pago_abierto"]["id"] == renovacion


def test_si_el_recibo_falla_lo_completa_la_siguiente_consulta(
    base, cuenta, pasarela, corredor, stripe
):
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    # El aviso aplica el cobro y su petición del recibo falla.
    pasarela.fallar("obtener_sesion", PasarelaCaida("Stripe no responde"))
    assert enviar(stripe, aviso_sesion(COMPLETADA, pasarela.completar(cs))).status_code == 200
    assert estado(base, pago_id) == "pagado"
    assert consultar(base, "SELECT url_recibo FROM pagos WHERE id = :i", i=pago_id) == [(None,)]
    r = ver(corredor, pago_id)
    assert r.status_code == 200 and r.json()["estado_texto"] == "Pagado"
    assert consultar(base, "SELECT url_recibo FROM pagos WHERE id = :i", i=pago_id)[0][
        0
    ].startswith("https://pay.stripe.com/receipts/")


def test_un_recibo_que_no_es_https_no_se_guarda(base, cuenta, pasarela, corredor):
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    pasarela.completar(cs, url_recibo="http://pay.stripe.com/receipts/inseguro")
    assert ver(corredor, pago_id).json()["estado"] == "pagado"
    assert consultar(base, "SELECT url_recibo FROM pagos WHERE id = :i", i=pago_id) == [(None,)]


def test_caducado_en_stripe_la_consulta_lo_marca_caducado(base, cuenta, pasarela, corredor):
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    pasarela.caducar(cs)
    cuerpo = ver(corredor, pago_id).json()
    assert (cuerpo["estado"], cuerpo["estado_texto"]) == ("expirado", "Caducado")
    assert consultar(base, "SELECT datos FROM auditoria WHERE accion = 'pago.caducado'") == [
        ({"origen": "consulta"},)
    ]
    assert contar(base, "anualidades") == 0


def test_con_stripe_caido_devuelve_el_estado_guardado(base, cuenta, pasarela, corredor):
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    pasarela.completar(cs)
    pasarela.fallar("obtener_sesion", PasarelaCaida("Stripe no responde"))
    r = ver(corredor, pago_id)
    assert r.status_code == 200 and r.json()["estado"] == "pendiente"
    assert contar(base, "anualidades") == 0
    # Cinco segundos después, la consulta lo aplica.
    atrasar_consulta(base, pago_id)
    assert ver(corredor, pago_id).json()["estado"] == "pagado"


def test_sin_pagos_configurados_devuelve_el_estado_guardado(base, cuenta, pasarela):
    pago_id, _ = abrir_pago(base, cuenta, pasarela)
    with crear_cliente(base, pagos_activos="si") as c:
        assert entrar_cuenta(c, CORREO_CUENTA).status_code == 200
        r = ver(c, pago_id)
    assert r.status_code == 200 and r.json()["estado"] == "pendiente"
    assert pasarela.llamadas == []


# ── Una sola vez (FR-019) ─────────────────────────────────────────────────────────────────


@pytest.fixture
def stripe(base, pasarela):
    with cliente_pagos(base, pasarela, ip="203.0.113.120") as c:
        yield c


def test_la_consulta_y_el_aviso_a_la_vez_conceden_una_sola_anualidad(
    base, cuenta, pasarela, corredor, stripe
):
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    cuerpo = aviso_sesion(COMPLETADA, pasarela.completar(cs), id="evt_test_carrera")
    preparar_rutas(stripe, "POST", "/api/stripe/webhook", 400, content=b"{}")
    preparar_rutas(corredor, "GET", RESULTADO.format(999999), 404)
    barrera = threading.Barrier(2)
    codigos: dict[str, int] = {}

    def por_aviso():
        barrera.wait()
        codigos["aviso"] = enviar(stripe, cuerpo).status_code

    def por_consulta():
        barrera.wait()
        codigos["consulta"] = ver(corredor, pago_id).status_code

    hilos = [threading.Thread(target=por_aviso), threading.Thread(target=por_consulta)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join(timeout=60)
    assert codigos == {"aviso": 200, "consulta": 200}
    assert estado(base, pago_id) == "pagado"
    assert contar(base, "anualidades") == 1 and contar(base, "correos") == 1
    assert contar(base, "socios") == 1 and contar(base, "incidencias_pago") == 0


# ── El retorno no activa nada (SC-004) ────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "consulta",
    ["?cancelado=1", "?estado=pagado", "?pagado=1&session_id=cs_test_falso", "?pago=999"],
)
def test_ningun_parametro_del_retorno_cambia_nada(base, cuenta, pasarela, corredor, consulta):
    pago_id, _ = abrir_pago(base, cuenta, pasarela)
    r = ver(corredor, pago_id, consulta)
    assert r.status_code == 200 and r.json()["estado"] == "pendiente"
    assert estado(base, pago_id) == "pendiente"
    assert contar(base, "anualidades") == 0 and contar(base, "eventos_stripe") == 0


def test_un_pago_no_cobrado_no_se_activa_aunque_la_sesion_este_completa(
    base, cuenta, pasarela, corredor
):
    # Sesión completada sin cobro (P25 lo hace improbable): «Procesando», sin anualidad.
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    pasarela.completar(cs, estado_cobro="unpaid")
    cuerpo = ver(corredor, pago_id).json()
    assert (cuerpo["estado"], cuerpo["estado_texto"]) == ("procesando", "Procesando")
    assert contar(base, "anualidades") == 0


def test_el_aviso_pide_el_recibo_despues_de_responder(base, cuenta, pasarela, stripe):
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    sesion = pasarela.completar(cs, url_recibo="https://pay.stripe.com/receipts/prueba/aviso")
    assert enviar(stripe, aviso_sesion(COMPLETADA, sesion)).status_code == 200
    assert pasarela.llamadas_a("obtener_sesion") == [{"sesion_id": cs, "con_recibo": True}]
    assert consultar(base, "SELECT url_recibo FROM pagos WHERE id = :i", i=pago_id) == [
        ("https://pay.stripe.com/receipts/prueba/aviso",)
    ]
    # Repetido, ya no lo pide.
    assert enviar(stripe, aviso_sesion(COMPLETADA, sesion)).status_code == 200
    assert len(pasarela.llamadas_a("obtener_sesion")) == 1


# ── US4 · Renovar sin perder días (T052, SC-005, research R8) ────────────────────────────────


def confirmar(base, cuenta, pasarela, corredor, finalidad="cuota_renovacion") -> tuple[int, dict]:
    """Abre un pago, lo cobra en el doble y lo confirma con la consulta del resultado."""
    pago_id, cs = abrir_pago(base, cuenta, pasarela, finalidad=finalidad)
    pasarela.completar(cs)
    antes = datetime.now(UTC)
    cuerpo = ver(corredor, pago_id).json()
    despues = datetime.now(UTC)
    assert cuerpo["estado"] == "pagado", cuerpo
    [fila] = filas_de(
        base,
        "SELECT a.inicio, a.fin, a.origen, s.numero FROM anualidades a "
        "JOIN socios s ON s.id = a.socio_id WHERE a.pago_id = :i",
        i=pago_id,
    )
    return pago_id, {**fila, "antes": antes, "despues": despues, "respuesta": cuerpo}


def filas_de(base, sql, **p) -> list[dict]:
    return [dict(f._mapping) for f in consultar(base, sql, **p)]


def plantilla(base, pago_id) -> str:
    [(nombre,)] = consultar(
        base,
        "SELECT c.plantilla FROM correos c JOIN avisos a ON a.correo_id = c.id "
        "WHERE a.pago_id = :p AND a.tipo IN ('alta', 'renovacion')",
        p=pago_id,
    )
    return nombre


def test_un_socio_vigente_renueva_desde_el_fin_exacto_de_su_anualidad(
    base, cuenta, pasarela, corredor
):
    vigente = conceder(base, cuenta)
    pago_id, nueva = confirmar(base, cuenta, pasarela, corredor)
    # 0 s de diferencia con el fin de la vigente, doce meses y el mismo número (US4.1).
    assert nueva["inicio"] == vigente["fin"]
    assert nueva["fin"] == sumar_meses(vigente["fin"], 12)
    assert (nueva["origen"], nueva["numero"]) == ("stripe", vigente["numero"])
    assert plantilla(base, pago_id) == "cuota_renovacion"
    # El resultado muestra el mismo número y la vigencia nueva: el fin de la cadena.
    membresia = nueva["respuesta"]["membresia"]
    assert membresia["numero"] == vigente["numero"]
    assert membresia["vigente_hasta"] == nueva["fin"].isoformat(timespec="milliseconds").replace(
        "+00:00", "Z"
    )
    assert consultar(base, "SELECT count(*) FROM socios")[0][0] == 1


def test_un_socio_caducado_renueva_desde_la_confirmacion(base, cuenta, pasarela, corredor):
    caducada = conceder(base, cuenta, ahora=datetime.now(UTC) - timedelta(days=400))
    assert caducada["fin"] < datetime.now(UTC)
    pago_id, nueva = confirmar(base, cuenta, pasarela, corredor)
    # Empieza en el instante de la confirmación (US4.2), con precisión de milisegundos.
    margen = timedelta(milliseconds=1)
    assert nueva["antes"] - margen <= nueva["inicio"] <= nueva["despues"]
    assert nueva["fin"] == sumar_meses(nueva["inicio"], 12)
    [(pagado_en,)] = consultar(base, "SELECT pagado_en FROM pagos WHERE id = :i", i=pago_id)
    assert abs(nueva["inicio"] - pagado_en) < margen
    assert nueva["numero"] == caducada["numero"]
    assert plantilla(base, pago_id) == "cuota_renovacion"


def test_si_la_vigente_se_revoca_antes_de_confirmar_empieza_en_la_confirmacion(
    base, cuenta, pasarela, corredor
):
    vigente = conceder(base, cuenta)
    pago_id, cs = abrir_pago(base, cuenta, pasarela, finalidad="cuota_renovacion")
    # Entre el inicio del pago y su confirmación, la asociación revoca la vigente (US4.4).
    consultar(
        base,
        "UPDATE anualidades SET revocada_en = now(), motivo_revocacion = 'Prueba' WHERE id = :i",
        i=vigente["anualidad_id"],
    )
    pasarela.completar(cs)
    antes = datetime.now(UTC)
    assert ver(corredor, pago_id).json()["estado"] == "pagado"
    [(inicio, numero)] = consultar(
        base,
        "SELECT a.inicio, s.numero FROM anualidades a JOIN socios s ON s.id = a.socio_id "
        "WHERE a.pago_id = :i",
        i=pago_id,
    )
    assert antes - timedelta(milliseconds=1) <= inicio < vigente["fin"]
    assert numero == vigente["numero"]


def test_un_alta_que_llega_tras_un_alta_manual_es_una_renovacion(base, cuenta, pasarela, corredor):
    # El pago se inició como alta; antes de confirmarse, la asociación registró una anualidad a
    # mano: el pago encadena tras ella y el correo es de renovación (FR-010).
    pago_id, cs = abrir_pago(base, cuenta, pasarela, finalidad="cuota_alta")
    manual = conceder(base, cuenta, origen="manual")
    pasarela.completar(cs)
    cuerpo = ver(corredor, pago_id).json()
    assert cuerpo["estado"] == "pagado"
    # La página dice lo mismo que el correo: renovación (convergencia T109).
    assert (cuerpo["finalidad"], cuerpo["membresia"]["alta"]) == ("cuota_alta", False)
    [(inicio, numero)] = consultar(
        base,
        "SELECT a.inicio, s.numero FROM anualidades a JOIN socios s ON s.id = a.socio_id "
        "WHERE a.pago_id = :i",
        i=pago_id,
    )
    assert (inicio, numero) == (manual["fin"], manual["numero"])
    assert plantilla(base, pago_id) == "cuota_renovacion"
    assert consultar(base, "SELECT finalidad FROM pagos WHERE id = :i", i=pago_id) == [
        ("cuota_alta",)
    ]


def test_el_resultado_de_un_alta_dice_que_es_un_alta(base, cuenta, pasarela, corredor):
    pago_id, cs = abrir_pago(base, cuenta, pasarela, finalidad="cuota_alta")
    pasarela.completar(cs)
    cuerpo = ver(corredor, pago_id).json()
    assert (cuerpo["estado"], cuerpo["membresia"]["numero"], cuerpo["membresia"]["alta"]) == (
        "pagado",
        1,
        True,
    )
    assert plantilla(base, pago_id) == "cuota_alta"


def test_quien_ya_fue_socio_paga_una_renovacion_aunque_no_tenga_ninguna_vigente(
    base, cuenta, corredor
):
    # Con todas sus anualidades revocadas queda sin membresía, pero conserva el número: la
    # operación es una renovación, no un alta (US4.5).
    s = conceder(base, cuenta)
    consultar(
        base,
        "UPDATE anualidades SET revocada_en = now(), motivo_revocacion = 'Prueba' WHERE id = :i",
        i=s["anualidad_id"],
    )
    d = corredor.get("/api/area/yo/membresia").json()
    assert (d["membresia"]["estado"], d["membresia"]["numero"], d["finalidad"]) == (
        "sin_membresia",
        s["numero"],
        "cuota_renovacion",
    )
    assert d["inicio_previsto"] is None


# ── US5 · Mis pagos (T058, FR-038, FR-039) ───────────────────────────────────────────────────

MIS_PAGOS = "/api/area/yo/pagos"
CLAVES_LISTA = CLAVES - {"membresia", "pedido"}


def sembrar_historial(base, cuenta, pasarela, corredor) -> dict[str, int]:
    """Un pago en cada estado, de más antiguo a más reciente, y uno cobrado con recibo."""
    hace = lambda dias: datetime.now(UTC) - timedelta(days=dias)  # noqa: E731
    ids = {}
    for dias, estado in [(9, "fallido"), (8, "expirado"), (7, "cancelado")]:
        ids[estado], _ = pago_pendiente(base, cuenta, estado=estado, creado_en=hace(dias))
    ids["reembolsado"], _ = pago_pendiente(
        base,
        cuenta,
        estado="reembolsado",
        creado_en=hace(6),
        pagado_en=hace(6),
        cobrado_centimos=2000,
        reembolsado_centimos=2000,
    )
    ids["en_revision"], _ = pago_pendiente(
        base, cuenta, estado="pagado", pagado_en=hace(5), creado_en=hace(5), cobrado_centimos=1
    )
    # Cobrado con su recibo, confirmado por la consulta del resultado (más reciente).
    ids["pagado"], cs = abrir_pago(base, cuenta, pasarela)
    consultar(base, "UPDATE pagos SET creado_en = :c WHERE id = :i", c=hace(2), i=ids["pagado"])
    pasarela.completar(cs, url_recibo="https://pay.stripe.com/receipts/prueba/historial")
    assert ver(corredor, ids["pagado"]).json()["estado"] == "pagado"
    ids["pendiente"], _ = abrir_pago(base, cuenta, pasarela, finalidad="cuota_renovacion")
    return ids


def test_mis_pagos_del_mas_reciente_al_mas_antiguo_con_su_estado(base, cuenta, pasarela, corredor):
    ids = sembrar_historial(base, cuenta, pasarela, corredor)
    r = corredor.get(MIS_PAGOS)
    assert r.status_code == 200
    cuerpo = r.json()
    assert set(cuerpo) == {"total", "pagos"} and cuerpo["total"] == 7
    lista = cuerpo["pagos"]
    assert [p["id"] for p in lista] == [
        ids[k]
        for k in [
            "pendiente",
            "pagado",
            "en_revision",
            "reembolsado",
            "cancelado",
            "expirado",
            "fallido",
        ]
    ]
    assert [p["estado_texto"] for p in lista] == [
        "Pendiente de pago",
        "Pagado",
        "Pagado · en revisión",
        "Reembolsado",
        "Anulado",
        "Caducado",
        "No se pudo iniciar",
    ]
    for p in lista:
        assert set(p) == CLAVES_LISTA
        assert p["concepto"].startswith("Cuota anual de socio · Base · ")
    # El recibo solo donde Stripe lo dio; la página de pago solo en el abierto.
    assert [p["url_recibo"] for p in lista if p["url_recibo"]] == [
        "https://pay.stripe.com/receipts/prueba/historial"
    ]
    assert [p["id"] for p in lista if p["checkout_url"]] == [ids["pendiente"]]
    assert lista[2]["en_revision"] is True and lista[1]["en_revision"] is False
    texto = r.text
    for prohibido in ("cus_", "pi_", "cs_test", "clave_idempotencia", "pago-", "price_", "tarjeta"):
        assert prohibido not in texto.replace(lista[0]["checkout_url"], ""), prohibido


def test_mis_pagos_paginados(base, cuenta, pasarela, corredor):
    ids = sembrar_historial(base, cuenta, pasarela, corredor)
    pagina = lambda **q: corredor.get(MIS_PAGOS, params=q).json()  # noqa: E731
    primera, segunda = pagina(limite=3), pagina(limite=3, desplazamiento=3)
    ultima = pagina(limite=3, desplazamiento=6)
    assert [len(x["pagos"]) for x in (primera, segunda, ultima)] == [3, 3, 1]
    assert {x["total"] for x in (primera, segunda, ultima)} == {7}
    vistos = [p["id"] for x in (primera, segunda, ultima) for p in x["pagos"]]
    assert sorted(vistos) == sorted(ids.values()) and len(set(vistos)) == 7
    assert pagina(desplazamiento=50) == {"total": 7, "pagos": []}
    assert len(pagina()["pagos"]) == 7  # 20 por defecto
    assert len(pagina(limite=100)["pagos"]) == 7


@pytest.mark.parametrize(
    ("consulta", "campo"),
    [
        ("limite=0", "resultados por página"),
        ("limite=101", "resultados por página"),
        ("limite=abc", "resultados por página"),
        ("desplazamiento=-1", "página"),
        (f"desplazamiento={2**63}", "página"),
    ],
)
def test_mis_pagos_rechaza_una_paginacion_no_valida(corredor, consulta, campo):
    r = corredor.get(f"{MIS_PAGOS}?{consulta}")
    assert r.status_code == 400
    assert campo in r.json()["error"]


def test_mis_pagos_solo_muestra_los_propios(base, cuenta, pasarela, corredor):
    propio, _ = abrir_pago(base, cuenta, pasarela)
    otra = crear_cuenta(base, correo="otra-lista@example.test")
    pago_pendiente(base, otra, estado="expirado")
    assert [p["id"] for p in corredor.get(MIS_PAGOS).json()["pagos"]] == [propio]


def test_quien_ya_no_es_socio_sigue_viendo_su_historial_y_sus_recibos(
    base, cuenta, pasarela, corredor
):
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    pasarela.completar(cs, url_recibo="https://pay.stripe.com/receipts/prueba/antiguo")
    assert ver(corredor, pago_id).json()["estado"] == "pagado"
    # La anualidad caduca: ya no es socio, pero Mis pagos sigue igual (FR-039).
    consultar(
        base,
        "UPDATE anualidades SET inicio = now() - interval '2 years', "
        "fin = now() - interval '1 year' WHERE pago_id = :i",
        i=pago_id,
    )
    assert corredor.get("/api/area/yo").json()["membresia"]["estado"] == "caducada"
    [pago] = corredor.get(MIS_PAGOS).json()["pagos"]
    assert (pago["id"], pago["estado_texto"], pago["url_recibo"]) == (
        pago_id,
        "Pagado",
        "https://pay.stripe.com/receipts/prueba/antiguo",
    )


def test_mis_pagos_vacio_sin_sesion_y_con_el_area_apagada(base, cuenta, pasarela, corredor):
    assert corredor.get(MIS_PAGOS).json() == {"total": 0, "pagos": []}
    with crear_cliente(base) as c:
        assert c.get(MIS_PAGOS).status_code == 401
    with crear_cliente(base, area_activa="no") as c:
        assert c.get(MIS_PAGOS).status_code == 404


@pytest.mark.parametrize(
    ("estado", "checkout", "con_anualidad", "abiertas", "total", "texto"),
    [
        ("pendiente", "cs_test_x", False, 0, 0, "Pendiente de pago"),
        ("pendiente", None, False, 0, 0, "No iniciado"),
        ("procesando", "cs_test_x", False, 0, 0, "Procesando"),
        ("pagado", "cs_test_x", True, 0, 0, "Pagado"),
        ("pagado", "cs_test_x", False, 1, 1, "Pagado · en revisión"),
        ("pagado", "cs_test_x", False, 0, 0, "Pagado · en revisión"),
        ("pagado", "cs_test_x", False, 0, 2, "Pagado · revisado por la asociación"),
        ("fallido", None, False, 0, 0, "No se pudo iniciar"),
        ("expirado", "cs_test_x", False, 0, 0, "Caducado"),
        ("cancelado", "cs_test_x", False, 0, 0, "Anulado"),
        ("reembolsado_parcial", "cs_test_x", True, 0, 0, "Reembolsado en parte"),
        ("reembolsado", "cs_test_x", True, 0, 0, "Reembolsado"),
        ("disputado", "cs_test_x", True, 0, 0, "En disputa"),
    ],
)
def test_cada_estado_de_data_model_tiene_su_texto(
    estado, checkout, con_anualidad, abiertas, total, texto
):
    # Feature 015 · US5 (T058): la tabla «Estado en palabras» de data-model, caso por caso; el
    # mismo texto sale en Mis pagos y en el panel (BASE_COMUN §3).
    pago = Pago(estado=estado, stripe_checkout_id=checkout)
    assert estado_en_palabras(pago, con_anualidad, abiertas, total) == texto
