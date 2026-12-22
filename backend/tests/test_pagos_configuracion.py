"""Feature 015 · Configuración de los pagos en línea (research R3, R14, FR-047–FR-051).

Las credenciales de estas pruebas son ficticias: solo tienen el prefijo de las de Stripe. US9
(T085): el estado de los pagos en el panel, el precio único comprobado en Stripe al guardar el
plan y el área sin pagos configurados.
"""

from contextlib import contextmanager

import pytest
from pydantic import SecretStr, ValidationError

from app.core.config import Settings
from app.pagos.pasarela import OperacionRechazada, PasarelaCaida
from app.services.errores import CONFLICTO_VERSION
from tests.conftest import (
    cliente_pagos,
    consultar,
    crear_admin,
    crear_cliente,
    crear_cuenta,
    entrar,
    entrar_cuenta,
    escribir,
    escribir_cuenta,
    plan_con_precio,
)
from tests.pasarela_simulada import CLAVE_PRUEBAS, SECRETO_AVISOS_PRUEBAS, PasarelaSimulada
from tests.test_pagos_webhook import CLIENTE_STRIPE, abrir_pago, cobro, contar, enviar, filas

URL = "postgresql+psycopg://trail:clave@127.0.0.1:1/trail"
PRODUCCION = {
    "database_url": URL,
    "entorno": "produccion",
    "public_origin": "https://xn--trailpeasagra-okb.com",
    "area_activa": "si",
    "correo_transporte": "smtp",
    "smtp_host": "smtp.example.test",
    "correo_remitente": "Trail Peñasagra <no-responder@example.test>",
    "condiciones_version": "2027-01",
    "carnet_secreto": "c" * 32,
}
CLAVE = "sk_test_clave_ficticia_que_no_se_imprime"
SECRETO = "whsec_secreto_ficticio_que_no_se_imprime"


# --- T006: validador de producción (FR-051) ----------------------------------------------------


@pytest.mark.parametrize(
    ("clave", "secreto", "nombrada"),
    [
        ("", SECRETO, "STRIPE_SECRET_KEY"),
        ("pk_test_publicable", SECRETO, "STRIPE_SECRET_KEY"),
        ("clave_sin_prefijo", SECRETO, "STRIPE_SECRET_KEY"),
        (CLAVE, "", "STRIPE_WEBHOOK_SECRET"),
        (CLAVE, "secreto_sin_prefijo", "STRIPE_WEBHOOK_SECRET"),
    ],
)
def test_produccion_con_pagos_activos_exige_credenciales_con_formato(clave, secreto, nombrada):
    with pytest.raises(ValidationError) as error:
        Settings(
            **PRODUCCION,
            pagos_activos="si",
            stripe_secret_key=clave,
            stripe_webhook_secret=secreto,
        )
    texto = str(error.value)
    assert nombrada in texto
    # El mensaje nombra solo las variables, nunca sus valores (FR-051, FR-053).
    for valor in (clave, secreto):
        assert not valor or valor not in texto


@pytest.mark.parametrize("clave", [CLAVE, "rk_test_restringida_ficticia", "sk_live_x", "rk_live_x"])
def test_produccion_con_credenciales_con_formato_arranca(clave):
    s = Settings(
        **PRODUCCION, pagos_activos="si", stripe_secret_key=clave, stripe_webhook_secret=SECRETO
    )
    assert s.pagos_disponibles


def test_produccion_con_pagos_apagados_no_exige_credenciales():
    s = Settings(**PRODUCCION)
    assert s.pagos_activos == "no"
    assert s.estado_pagos == "desactivados"
    assert not s.pagos_disponibles


def test_produccion_con_area_apagada_no_exige_credenciales_aunque_pida_pagos():
    ajustes = {**PRODUCCION, "area_activa": "no"}
    s = Settings(**ajustes, pagos_activos="si")
    assert not s.pagos_disponibles


def test_fuera_de_produccion_arranca_sin_credenciales():
    s = Settings(database_url=URL, area_activa="si", pagos_activos="si")
    assert s.estado_pagos == "sin_configurar"
    assert not s.pagos_disponibles


# --- T006: propiedades derivadas (research R3) -------------------------------------------------


@pytest.mark.parametrize(
    ("ajustes", "configurados", "disponibles", "real", "estado"),
    [
        ({}, False, False, False, "desactivados"),
        ({"pagos_activos": "si"}, False, False, False, "sin_configurar"),
        (
            {"pagos_activos": "si", "stripe_secret_key": CLAVE},
            False,
            False,
            False,
            "sin_configurar",
        ),
        (
            {"pagos_activos": "si", "stripe_secret_key": CLAVE, "stripe_webhook_secret": SECRETO},
            True,
            True,
            False,
            "activos_pruebas",
        ),
        (
            {
                "pagos_activos": "si",
                "stripe_secret_key": "rk_live_x",
                "stripe_webhook_secret": SECRETO,
            },
            True,
            True,
            True,
            "activos_reales",
        ),
        (
            {"pagos_activos": "no", "stripe_secret_key": CLAVE, "stripe_webhook_secret": SECRETO},
            True,
            False,
            False,
            "desactivados",
        ),
        (
            {
                "area_activa": "no",
                "pagos_activos": "si",
                "stripe_secret_key": CLAVE,
                "stripe_webhook_secret": SECRETO,
            },
            True,
            False,
            False,
            "activos_pruebas",
        ),
    ],
)
def test_estado_de_los_pagos(ajustes, configurados, disponibles, real, estado):
    s = Settings(database_url=URL, **{"area_activa": "si", **ajustes})
    assert s.pagos_configurados is configurados
    assert s.pagos_disponibles is disponibles
    assert s.stripe_modo_real is real
    assert s.estado_pagos == estado


def test_las_credenciales_no_se_imprimen():
    s = Settings(
        database_url=URL, pagos_activos="si", stripe_secret_key=CLAVE, stripe_webhook_secret=SECRETO
    )
    for texto in (repr(s), str(s), str(s.model_dump()), s.model_dump_json()):
        assert CLAVE not in texto
        assert SECRETO not in texto
    assert s.stripe_secret_key.get_secret_value() == CLAVE


# ═══ US9: funcionar sin configuración y precio único comprobado (T085, FR-048–FR-050) ═══════

CONFIGURACION = "/api/admin/area/pagos/configuracion"
PLANES = "/api/admin/area/planes"
INDISPONIBLE = "El alta en línea está temporalmente indisponible."
SIN_IMPORTE = "Importe pendiente de aprobación."
SIN_AUTOMATICA = "Esta modalidad no admite la renovación automática."


@pytest.fixture
def base(base_migrada: str) -> str:
    crear_admin(base_migrada)
    return base_migrada


@pytest.fixture
def pasarela() -> PasarelaSimulada:
    p = PasarelaSimulada()
    p.precio("price_pruebasbase", 2000)
    p.precio("price_nuevo2500", 2500)
    return p


@contextmanager
def admin(base: str, pasarela: PasarelaSimulada | None = None, **ajustes):
    """Panel con los ajustes dados; con `pasarela`, los pagos configurados y el doble."""
    ip = ajustes.pop("ip", "203.0.113.150")
    c = cliente_pagos(base, pasarela, ip=ip, **ajustes) if pasarela is not None else None
    with c or crear_cliente(base, ip=ip, **ajustes) as cliente:
        assert entrar(cliente).status_code == 200
        yield cliente


def plan(base: str, codigo: str = "base") -> dict:
    [fila] = consultar(base, "SELECT * FROM planes_socio WHERE codigo = :c", c=codigo)
    return dict(fila._mapping)


def guardar(c, base: str, codigo: str = "base", **cambios):
    version = cambios.pop("version", None) or plan(base, codigo)["version"]
    return escribir(
        c,
        "PATCH",
        f"{PLANES}/{plan(base, codigo)['id']}",
        json={
            **cambios,
            "version": version,
        },
    )


def consultas_de_precio(pasarela: PasarelaSimulada) -> list[str]:
    return [a["precio_id"] for a in pasarela.llamadas_a("obtener_precio")]


# ── GET /pagos/configuracion (FR-050) ─────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("ajustes", "con_pasarela", "estado"),
    [
        ({}, False, "desactivados"),
        ({"pagos_activos": "si"}, False, "sin_configurar"),
        ({}, True, "activos_pruebas"),
        ({"stripe_secret_key": SecretStr("sk_live_pruebas_015")}, True, "activos_reales"),
    ],
)
def test_la_configuracion_dice_el_estado_sin_secretos(base, ajustes, con_pasarela, estado):
    plan_con_precio(base, "base", 2000)
    pasarela = PasarelaSimulada() if con_pasarela else None
    with admin(base, pasarela, **ajustes) as c:
        r = c.get(CONFIGURACION)
    assert r.status_code == 200, r.text
    d = r.json()
    assert set(d) == {"estado_pagos", "planes"} and d["estado_pagos"] == estado
    disponibles = estado.startswith("activos")
    assert d["planes"] == [
        {
            "codigo": "base",
            "nombre": "Base",
            "importe_centimos": 2000,
            "stripe_price_unico": "price_pruebasbase",
            "contratable": disponibles,
            "motivo_no_contratable": None if disponibles else INDISPONIBLE,
            # Feature 016: la automática se activa aparte, con su precio recurrente.
            "stripe_price_recurrente": None,
            "contratable_automatica": False,
            "motivo_no_contratable_automatica": SIN_AUTOMATICA,
        },
        {
            "codigo": "colaborador",
            "nombre": "Colaborador",
            "importe_centimos": None,
            "stripe_price_unico": None,
            "contratable": False,
            "motivo_no_contratable": SIN_IMPORTE,
            "stripe_price_recurrente": None,
            "contratable_automatica": False,
            "motivo_no_contratable_automatica": SIN_IMPORTE,
        },
    ]
    # Ni la clave, ni el secreto de los avisos, ni sus prefijos (FR-050, FR-053).
    for secreto in (CLAVE_PRUEBAS, SECRETO_AVISOS_PRUEBAS, "sk_live_pruebas_015", "sk_", "whsec_"):
        assert secreto not in r.text


def test_la_configuracion_exige_sesion_del_panel_y_el_area(base):
    with crear_cliente(base, ip="203.0.113.151") as c:
        assert c.get(CONFIGURACION).status_code == 401
    with crear_cliente(base, ip="203.0.113.152", area_activa="no") as c:
        assert c.get(CONFIGURACION).status_code == 404


# ── PATCH del plan con el precio único (R14, FR-049) ──────────────────────────────────────


@pytest.mark.parametrize(
    ("precio", "mensaje"),
    [
        ({"activo": False}, "El precio está archivado en Stripe."),
        ({"tipo": "recurring"}, "Es un precio recurrente: aquí va uno de pago único."),
        ({"moneda": "usd"}, "El precio no está en euros."),
        ({"modo_real": True}, "El precio es del modo real y los pagos están en modo de pruebas."),
        ({"importe": 2500}, "El precio cobra 25,00 € y el plan, 20,00 €."),
        ({"importe": None}, "El precio no tiene un importe fijo."),
    ],
)
def test_cada_comprobacion_del_precio_da_409_sin_guardar(base, pasarela, precio, mensaje):
    plan_con_precio(base, "base", 2000, price="price_pruebasbase")
    pasarela.precio("price_otro", **{"importe": 2000, **precio})
    antes = plan(base)
    with admin(base, pasarela) as c:
        r = guardar(c, base, stripe_price_unico="price_otro")
    assert (r.status_code, r.json()) == (409, {"error": mensaje})
    assert plan(base) == antes
    assert consultas_de_precio(pasarela) == ["price_otro"]
    assert auditorias_plan(base) == []


def test_un_precio_de_pruebas_con_los_pagos_en_modo_real_da_409(base, pasarela):
    plan_con_precio(base, "base", 2000)
    consultar(base, "UPDATE planes_socio SET stripe_price_unico = NULL")
    with admin(base, pasarela, stripe_secret_key=SecretStr("sk_live_pruebas_015")) as c:
        r = guardar(c, base, stripe_price_unico="price_pruebasbase")
    assert (r.status_code, r.json()) == (
        409,
        {"error": "El precio es del modo de pruebas y los pagos están en modo real."},
    )
    assert plan(base)["stripe_price_unico"] is None


def test_un_precio_que_no_existe_o_que_stripe_no_deja_ver_da_409(base, pasarela):
    plan_con_precio(base, "base", 2000)
    with admin(base, pasarela) as c:
        r = guardar(c, base, stripe_price_unico="price_inexistente")
        assert (r.status_code, r.json()) == (409, {"error": "No existe ese precio en Stripe."})
        pasarela.fallar("obtener_precio", OperacionRechazada("PermissionError: sin permiso"))
        r = guardar(c, base, stripe_price_unico="price_nuevo2500", importe_centimos=2500)
        assert (r.status_code, r.json()) == (
            409,
            {"error": "Stripe ha rechazado la comprobación del precio. Revisa la clave."},
        )
    assert (plan(base)["stripe_price_unico"], plan(base)["importe_centimos"]) == (
        "price_pruebasbase",
        2000,
    )


def test_con_stripe_caido_da_503_y_no_guarda(base, pasarela):
    plan_con_precio(base, "base", 2000)
    pasarela.fallar("obtener_precio", PasarelaCaida("APIConnectionError: sin red"))
    with admin(base, pasarela) as c:
        r = guardar(c, base, stripe_price_unico="price_nuevo2500", importe_centimos=2500)
    assert (r.status_code, r.json()) == (
        503,
        {"error": "No se ha podido comprobar el precio en Stripe. Inténtalo de nuevo."},
    )
    assert (plan(base)["stripe_price_unico"], plan(base)["version"]) == ("price_pruebasbase", 1)


def test_sin_la_clave_no_se_puede_poner_un_precio(base):
    plan_con_precio(base, "base", 2000)
    consultar(base, "UPDATE planes_socio SET stripe_price_unico = NULL")
    # Desactivados y sin configurar: en los dos casos no hay con qué comprobarlo.
    for ajustes in ({}, {"pagos_activos": "si"}):
        with admin(base, **ajustes) as c:
            r = guardar(c, base, stripe_price_unico="price_pruebasbase")
        assert (r.status_code, r.json()) == (
            409,
            {"error": "Sin la clave de Stripe no se puede comprobar el precio."},
        )
    assert plan(base)["stripe_price_unico"] is None


def test_un_precio_sin_importe_en_el_plan_da_409_sin_consultar(base, pasarela):
    with admin(base, pasarela) as c:
        r = guardar(c, base, stripe_price_unico="price_pruebasbase")
        assert (r.status_code, r.json()) == (409, {"error": "Fija antes el importe del plan."})
        # Quitar el importe a un plan con precio, igual.
        plan_con_precio(base, "base", 2000)
        r = guardar(c, base, importe_centimos=None)
        assert (r.status_code, r.json()) == (409, {"error": "Fija antes el importe del plan."})
    assert consultas_de_precio(pasarela) == []


def test_un_precio_bueno_se_guarda_audita_y_deja_contratar(base, pasarela):
    with admin(base, pasarela) as c:
        r = guardar(c, base, importe_centimos=2000, stripe_price_unico="price_pruebasbase")
        assert r.status_code == 200, r.text
        d = r.json()
        assert (d["stripe_price_unico"], d["importe_centimos"], d["version"]) == (
            "price_pruebasbase",
            2000,
            2,
        )
        assert (d["contratable"], d["motivo_no_contratable"]) == (True, None)
        assert c.get(CONFIGURACION).json()["planes"][0]["contratable"] is True
    assert consultas_de_precio(pasarela) == ["price_pruebasbase"]
    [(actor, datos)] = auditorias_plan(base)
    assert actor == "administrador"
    assert datos["cambios"] == {
        "importe_centimos": [None, 2000],
        "stripe_price_unico": [None, "price_pruebasbase"],
    }


def test_cambiar_el_importe_de_un_plan_con_precio_lo_vuelve_a_comprobar(base, pasarela):
    plan_con_precio(base, "base", 2000)
    with admin(base, pasarela) as c:
        r = guardar(c, base, importe_centimos=2500)
        assert (r.status_code, r.json()) == (
            409,
            {"error": "El precio cobra 20,00 € y el plan, 25,00 €."},
        )
        # Con el precio nuevo a la vez, sí.
        r = guardar(c, base, importe_centimos=2500, stripe_price_unico="price_nuevo2500")
        assert r.status_code == 200, r.text
    assert consultas_de_precio(pasarela) == ["price_pruebasbase", "price_nuevo2500"]
    assert (plan(base)["importe_centimos"], plan(base)["stripe_price_unico"]) == (
        2500,
        "price_nuevo2500",
    )


def test_quitar_el_precio_u_otros_cambios_no_consultan_a_stripe(base, pasarela):
    plan_con_precio(base, "base", 2000)
    with admin(base, pasarela) as c:
        # El mismo precio y el mismo importe otra vez: nada que comprobar.
        assert guardar(c, base, stripe_price_unico="price_pruebasbase").status_code == 200
        assert guardar(c, base, nombre="Base anual", importe_centimos=2000).status_code == 200
        r = guardar(c, base, stripe_price_unico=None)
        assert r.status_code == 200, r.text
        assert (r.json()["contratable"], r.json()["motivo_no_contratable"]) == (False, INDISPONIBLE)
    assert consultas_de_precio(pasarela) == []
    assert [d["cambios"] for _, d in auditorias_plan(base)] == [
        {"nombre": ["Base", "Base anual"]},
        {"stripe_price_unico": ["price_pruebasbase", None]},
    ]


def test_una_version_vieja_da_409_sin_consultar_a_stripe(base, pasarela):
    plan_con_precio(base, "base", 2000)
    with admin(base, pasarela) as c:
        r = guardar(c, base, version=7, importe_centimos=2500, stripe_price_unico="price_nuevo2500")
    assert (r.status_code, r.json()) == (409, {"error": CONFLICTO_VERSION})
    assert consultas_de_precio(pasarela) == []


def test_un_formato_de_precio_no_valido_da_400_sin_consultar(base, pasarela):
    plan_con_precio(base, "base", 2000)
    with admin(base, pasarela) as c:
        for valor in ("prod_123", " price_123", "price_", "price_12-3", "price_" + "a" * 91, 12):
            r = guardar(c, base, stripe_price_unico=valor)
            assert (r.status_code, r.json()) == (
                400,
                {"error": "Revisa el campo «referencia de precio único»."},
            ), valor
    assert consultas_de_precio(pasarela) == []


# ── Un pago abierto conserva su importe aunque el plan cambie (Edge Cases, R14) ───────────


def test_un_pago_abierto_se_cobra_con_su_importe_aunque_el_plan_cambie(base, pasarela):
    plan_con_precio(base, "base", 2000)
    cuenta = crear_cuenta(base)
    consultar(
        base,
        "UPDATE cuentas SET stripe_customer_id = :c WHERE id = :i",
        c=CLIENTE_STRIPE,
        i=cuenta,
    )
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    with admin(base, pasarela) as c:
        r = guardar(c, base, importe_centimos=2500, stripe_price_unico="price_nuevo2500")
        assert r.status_code == 200, r.text
        assert enviar(c, cobro(pasarela, cs)).status_code == 200
    p = filas(base, "SELECT * FROM pagos WHERE id = :i", i=pago_id)[0]
    assert (p["estado"], p["importe_centimos"], p["cobrado_centimos"]) == ("pagado", 2000, 2000)
    assert p["stripe_price_id"] == "price_pruebasbase"
    assert contar(base, "incidencias_pago") == 0
    [anualidad] = filas(base, "SELECT * FROM anualidades")
    assert (anualidad["pago_id"], anualidad["importe_centimos"]) == (pago_id, 2000)


# ── Con los pagos desactivados (FR-048, SC-008) ───────────────────────────────────────────


def test_con_los_pagos_desactivados_nada_se_rompe(base, pasarela):
    plan_con_precio(base, "base", 2000)
    cuenta = crear_cuenta(base)
    consultar(
        base,
        "UPDATE cuentas SET stripe_customer_id = :c WHERE id = :i",
        c=CLIENTE_STRIPE,
        i=cuenta,
    )
    # Un pago que se abrió antes de desactivarlos y que se termina de pagar después.
    pago_id, cs = abrir_pago(base, cuenta, pasarela)
    with cliente_pagos(base, pasarela, ip="203.0.113.160", pagos_activos="no") as c:
        assert entrar_cuenta(c).status_code == 200
        d = c.get("/api/area/yo/membresia").json()
        assert d["pagos_disponibles"] is False
        assert d["motivo_no_disponible"].startswith(INDISPONIBLE)
        assert {p["codigo"]: p["contratable"] for p in d["planes"]} == {
            "base": False,
            "colaborador": False,
        }
        r = escribir_cuenta(
            c, "POST", "/api/area/yo/checkout", json={"plan": "colaborador", "renovacion": "manual"}
        )
        assert r.status_code == 409 and r.json()["error"].startswith(INDISPONIBLE)
        # El aviso de Stripe del pago ya abierto se aplica igual (FR-048).
        assert enviar(c, cobro(pasarela, cs)).status_code == 200
    assert filas(base, "SELECT estado FROM pagos WHERE id = :i", i=pago_id) == [
        {"estado": "pagado"}
    ]
    assert contar(base, "pagos") == 1
    assert [a["precio_id"] for a in pasarela.llamadas_a("obtener_precio")] == []
    assert pasarela.llamadas_a("crear_sesion") == []
    # El alta manual de la 014 sigue funcionando para otra persona.
    otra = crear_cuenta(base, correo="otra.persona@example.test")
    with admin(base, pagos_activos="no", ip="203.0.113.161") as c:
        r = escribir(
            c,
            "POST",
            f"/api/admin/area/cuentas/{otra}/anualidades",
            json={
                "plan": "base",
                "origen": "manual",
                "medio": "efectivo",
                "importe_centimos": 2000,
                "motivo": "Cuota pagada en mano en la carrera",
                "cobrado_el": None,
                "inicio_previsto": None,
            },
        )
        assert r.status_code == 201, r.text
    assert contar(base, "anualidades") == 2


def test_sin_ninguna_modalidad_con_precio_el_alta_en_linea_esta_indisponible(base, pasarela):
    # US9.1 (convergencia T108): pagos activos y configurados, pero ningún plan con precio.
    consultar(base, "UPDATE planes_socio SET importe_centimos = 2000, stripe_price_unico = NULL")
    crear_cuenta(base)
    with cliente_pagos(base, pasarela, ip="203.0.113.162") as c:
        assert entrar_cuenta(c).status_code == 200
        d = c.get("/api/area/yo/membresia").json()
        assert (d["pagos_disponibles"], d["motivo_no_disponible"].startswith(INDISPONIBLE)) == (
            False,
            True,
        )
        assert {p["contratable"] for p in d["planes"]} == {False}
        # Con una modalidad con precio vuelve a estar disponible, y la otra dice por qué no.
        plan_con_precio(base, "base", 2000)
        d = c.get("/api/area/yo/membresia").json()
        assert (d["pagos_disponibles"], d["motivo_no_disponible"]) == (True, None)
        motivos = {p["codigo"]: p["motivo_no_contratable"] for p in d["planes"]}
        assert motivos == {"base": None, "colaborador": INDISPONIBLE}


def auditorias_plan(base: str) -> list[tuple]:
    return [
        (f[0], f[1])
        for f in consultar(
            base,
            "SELECT actor_tipo, datos FROM auditoria WHERE accion = 'plan.actualizado' ORDER BY id",
        )
    ]
