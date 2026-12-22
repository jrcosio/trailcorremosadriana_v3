"""Feature 015 · US6: revisión de pagos pendientes antiguos, `revisar-pagos` (T065, research R12).

Recorre los pagos pendientes o procesando con más de `--horas` y los confirma, los da por
caducados o por fallidos según su estado real en Stripe, con las mismas reglas que el aviso
(FR-036, US6.8). Completa además el recibo que falte en los cobros de los últimos 30 días (R10).
Cada pago va en su propia transacción: un fallo de Stripe deja ese pago como estaba y sigue.
Lanzarla dos veces no cambia nada más.
"""

import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import SecretStr
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings
from app.pagos.pasarela import SESION_CADUCADA, PasarelaCaida
from app.services import pagos
from tests.conftest import (
    CORREO_CUENTA,
    ORIGEN,
    consultar,
    correos_encolados,
    crear_cuenta,
    pago_pendiente,
    plan_con_precio,
)
from tests.pasarela_simulada import CLAVE_PRUEBAS, SECRETO_AVISOS_PRUEBAS, PasarelaSimulada

RECIBO = "https://pay.stripe.com/receipts/prueba/revision"


@pytest.fixture
def pasarela() -> PasarelaSimulada:
    return PasarelaSimulada()


@pytest.fixture
def base(base_migrada: str) -> str:
    plan_con_precio(base_migrada, "base", 2000)
    return base_migrada


@pytest.fixture
def ajustes(base) -> Settings:
    return Settings(
        database_url=base,
        public_origin=ORIGEN,
        area_activa="si",
        pagos_activos="si",
        stripe_secret_key=SecretStr(CLAVE_PRUEBAS),
        stripe_webhook_secret=SecretStr(SECRETO_AVISOS_PRUEBAS),
    )


@pytest.fixture
def fabrica(base):
    engine = create_engine(base)
    yield sessionmaker(bind=engine, expire_on_commit=False)
    engine.dispose()


def sembrar(base, pasarela, n, horas, *, sesion=True, **kw) -> tuple[int, int, str | None]:
    """Una cuenta con su cliente de Stripe y un pago de cuota creado hace `horas`."""
    cuenta = crear_cuenta(base, correo=CORREO_CUENTA if n == 0 else f"revision{n}@example.test")
    cliente = f"cus_test_revision{n}"
    consultar(base, "UPDATE cuentas SET stripe_customer_id = :c WHERE id = :i", c=cliente, i=cuenta)
    pago_id, cs = pago_pendiente(base, cuenta, con_sesion=sesion, **kw)
    consultar(
        base,
        "UPDATE pagos SET creado_en = now() - make_interval(mins => :m) WHERE id = :i",
        m=int(horas * 60),
        i=pago_id,
    )
    if cs:
        pasarela.anadir_sesion(
            cs,
            importe_centimos=kw.get("importe", 2000),
            cliente=cliente,
            referencia=str(pago_id),
            metadatos={
                "pago_id": str(pago_id),
                "cuenta_id": str(cuenta),
                "finalidad": kw.get("finalidad", "cuota_alta"),
                "plan": "base",
            },
        )
    return pago_id, cuenta, cs


def pago(base, pago_id) -> dict:
    return dict(consultar(base, "SELECT * FROM pagos WHERE id = :i", i=pago_id)[0]._mapping)


def contar(base, sql, **p) -> int:
    return consultar(base, f"SELECT count(*) FROM {sql}", **p)[0][0]


def proceso(base) -> dict | None:
    filas = consultar(base, "SELECT * FROM procesos WHERE nombre = 'revisar-pagos'")
    return dict(filas[0]._mapping) if filas else None


def test_cada_pago_antiguo_queda_como_dice_stripe_y_una_segunda_vez_no_cambia_nada(
    base, pasarela, ajustes, fabrica
):
    ahora = datetime.now(UTC)
    cobrado, _, cs_cobrado = sembrar(base, pasarela, 0, 30)
    pasarela.completar(cs_cobrado)
    caducado, _, cs_caducado = sembrar(base, pasarela, 1, 30)
    pasarela.caducar(cs_caducado)
    vencido, _, cs_vencido = sembrar(base, pasarela, 2, 30)
    # Stripe aún la da por abierta aunque ya pasó su `expires_at`.
    pasarela.sesiones[cs_vencido] = replace(
        pasarela.sesiones[cs_vencido], expira_en=ahora - timedelta(hours=1)
    )
    abierto, _, _ = sembrar(base, pasarela, 3, 30)
    sin_sesion, _, _ = sembrar(base, pasarela, 4, 30, sesion=False)
    # Reciente: con --horas 24 no se mira aunque Stripe ya lo haya cobrado.
    reciente, _, cs_reciente = sembrar(base, pasarela, 5, 1)
    pasarela.completar(cs_reciente)
    # Cobros sin recibo: el de hace 3 días se completa; el de hace 40, no.
    sin_recibo, _, cs_sin_recibo = sembrar(
        base,
        pasarela,
        6,
        80,
        estado="pagado",
        pagado_en=ahora - timedelta(days=3),
        cobrado_centimos=2000,
    )
    pasarela.completar(cs_sin_recibo, url_recibo=RECIBO)
    antiguo, _, cs_antiguo = sembrar(
        base,
        pasarela,
        7,
        1000,
        estado="pagado",
        pagado_en=ahora - timedelta(days=40),
        cobrado_centimos=2000,
    )
    pasarela.completar(cs_antiguo)

    r = pagos.revisar_pendientes(fabrica, pasarela, ajustes, 24)

    assert (r.revisados, r.confirmados, r.caducados, r.fallidos, r.sin_cambios) == (5, 1, 2, 1, 1)
    assert (r.recibos, r.errores) == (2, 0)
    # Cobrado en Stripe: confirmado con su anualidad, su correo y su recibo.
    p = pago(base, cobrado)
    assert (p["estado"], p["cobrado_centimos"]) == ("pagado", 2000)
    assert p["url_recibo"].startswith("https://pay.stripe.com/receipts/")
    assert contar(base, "anualidades WHERE pago_id = :i", i=cobrado) == 1
    assert len(correos_encolados(base, "cuota_alta")) == 1
    # Caducado en Stripe, o abierto tras su `expires_at` (se cierra antes en Stripe).
    assert pago(base, caducado)["estado"] == "expirado"
    assert pago(base, vencido)["estado"] == "expirado"
    assert pasarela.sesiones[cs_vencido].estado == SESION_CADUCADA
    assert pasarela.llamadas_a("caducar_sesion") == [{"sesion_id": cs_vencido}]
    origenes = consultar(
        base,
        "SELECT datos->>'origen' FROM auditoria WHERE accion = 'pago.caducado' ORDER BY id",
    )
    assert [o for (o,) in origenes] == ["revision", "revision"]
    # Abierto y vigente en Stripe: sin cambios.
    assert pago(base, abierto)["estado"] == "pendiente"
    # Sin sesión con más de 23 horas: fallido.
    p = pago(base, sin_sesion)
    assert (p["estado"], p["motivo_fallo"]) == ("fallido", "Stripe no abrió el pago en 23 horas")
    # Fuera de la antigüedad pedida o fuera de los 30 días de recibos: intactos.
    assert pago(base, reciente)["estado"] == "pendiente"
    assert pago(base, sin_recibo)["url_recibo"] == RECIBO
    assert pago(base, antiguo)["url_recibo"] is None

    fila = proceso(base)
    assert fila["detalle"] == {
        "revisados": 5,
        "confirmados": 1,
        "caducados": 2,
        "fallidos": 1,
        "sin_cambios": 1,
        "recibos": 2,
        "errores": 0,
    }
    assert fila["ultimo_exito_en"] is not None and fila["ultimo_error"] is None
    # Ningún dato personal en lo que guarda ni en lo que devuelve.
    texto = json.dumps(fila["detalle"]) + repr(r)
    assert "@" not in texto and "cus_" not in texto and "cs_test" not in texto

    # Segunda vez: solo queda el abierto vigente, que sigue igual.
    estados = consultar(base, "SELECT id, estado, url_recibo FROM pagos ORDER BY id")
    auditoria = contar(base, "auditoria")
    correos = contar(base, "correos")
    r = pagos.revisar_pendientes(fabrica, pasarela, ajustes, 24)
    assert (r.revisados, r.sin_cambios, r.confirmados, r.caducados, r.fallidos) == (1, 1, 0, 0, 0)
    assert (r.recibos, r.errores) == (0, 0)
    assert consultar(base, "SELECT id, estado, url_recibo FROM pagos ORDER BY id") == estados
    assert contar(base, "auditoria") == auditoria and contar(base, "correos") == correos
    assert contar(base, "anualidades") == 1


def test_un_fallo_de_stripe_deja_ese_pago_como_estaba_y_sigue(base, pasarela, ajustes, fabrica):
    primero, _, cs_primero = sembrar(base, pasarela, 0, 30)
    pasarela.completar(cs_primero)
    segundo, _, cs_segundo = sembrar(base, pasarela, 1, 30)
    pasarela.caducar(cs_segundo)
    pasarela.fallar("obtener_sesion", PasarelaCaida("APIConnectionError: sin red"))

    r = pagos.revisar_pendientes(fabrica, pasarela, ajustes, 24)
    assert (r.revisados, r.errores, r.caducados, r.confirmados) == (2, 1, 1, 0)
    assert pago(base, primero)["estado"] == "pendiente"
    assert pago(base, segundo)["estado"] == "expirado"
    fila = proceso(base)
    assert fila["ultimo_error"] == "1 pago sin respuesta de Stripe"
    assert fila["detalle"]["errores"] == 1

    # La siguiente vuelta lo confirma.
    r = pagos.revisar_pendientes(fabrica, pasarela, ajustes, 24)
    assert (r.revisados, r.confirmados, r.errores) == (1, 1, 0)
    assert pago(base, primero)["estado"] == "pagado"
    assert proceso(base)["ultimo_exito_en"] is not None


def test_con_pocas_horas_un_pago_sin_sesion_reciente_no_se_da_por_fallido(
    base, pasarela, ajustes, fabrica
):
    reciente, _, _ = sembrar(base, pasarela, 0, 2, sesion=False)
    pasado, _, _ = sembrar(base, pasarela, 1, 23.5, sesion=False)
    r = pagos.revisar_pendientes(fabrica, pasarela, ajustes, 1)
    assert (r.revisados, r.fallidos, r.sin_cambios) == (2, 1, 1)
    assert pago(base, reciente)["estado"] == "pendiente"
    assert pago(base, pasado)["estado"] == "fallido"
    assert pasarela.llamadas == []


def test_un_cobro_que_no_coincide_queda_en_revision_con_las_mismas_reglas(
    base, pasarela, ajustes, fabrica
):
    pago_id, _, cs = sembrar(base, pasarela, 0, 30)
    pasarela.completar(cs, importe_centimos=1500)
    r = pagos.revisar_pendientes(fabrica, pasarela, ajustes, 24)
    assert r.confirmados == 1
    p = pago(base, pago_id)
    assert (p["estado"], p["cobrado_centimos"]) == ("pagado", 1500)
    assert contar(base, "anualidades") == 0
    tipos = consultar(base, "SELECT tipo FROM incidencias_pago WHERE pago_id = :i", i=pago_id)
    assert [t for (t,) in tipos] == ["importe"]


def test_sin_pagos_que_revisar_deja_constancia_de_la_vuelta(base, pasarela, ajustes, fabrica):
    r = pagos.revisar_pendientes(fabrica, pasarela, ajustes, 24)
    assert (r.revisados, r.recibos, r.errores) == (0, 0, 0)
    assert proceso(base)["ultimo_exito_en"] is not None
    assert pasarela.llamadas == []
