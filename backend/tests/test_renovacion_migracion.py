"""Feature 016 · Migración 0014: subida y bajada sobre una base poblada y restricciones (T008)."""

import pytest
from sqlalchemy.exc import IntegrityError

from tests.conftest import aplicar_migraciones, consultar, crear_admin, importar_datos
from tests.test_pagos_migracion import _bajar, _cuenta, _socio_con_anualidad, _tablas

NUEVAS = {"suscripciones", "aceptaciones_renovacion"}
ANTERIORES = ("cuentas", "socios", "anualidades", "planes_socio", "pagos", "incidencias_pago")


def _insertar(url: str, tabla: str, **fila) -> int:
    columnas = ", ".join(fila)
    marcas = ", ".join(f":{c}" for c in fila)
    sql = f"INSERT INTO {tabla} ({columnas}) VALUES ({marcas}) RETURNING id"  # noqa: S608
    return consultar(url, sql, **fila)[0][0]


def test_sube_y_baja_sobre_base_poblada_sin_tocar_los_datos(base_temporal):
    url = base_temporal
    aplicar_migraciones(url, "0013_pagos")
    importar_datos(url)
    ana = _cuenta(url, "ana@example.test")
    _socio_con_anualidad(url, ana)
    [(plan,)] = consultar(url, "SELECT id FROM planes_socio WHERE codigo = 'base'")
    pago = _insertar(
        url,
        "pagos",
        cuenta_id=ana,
        plan_id=plan,
        finalidad="cuota_alta",
        renovacion="manual",
        importe_centimos=2000,
        modo_real=False,
        clave_idempotencia="pago-anterior",
    )
    _insertar(url, "incidencias_pago", pago_id=pago, tipo="importe", detalle="Anterior")
    antes = {t: consultar(url, f"SELECT * FROM {t} ORDER BY 1") for t in ANTERIORES}  # noqa: S608
    existentes = _tablas(url)

    aplicar_migraciones(url, "0014_suscripciones")
    assert _tablas(url) - existentes == NUEVAS
    for tabla, filas in antes.items():
        despues = consultar(url, f"SELECT * FROM {tabla} ORDER BY 1")  # noqa: S608
        assert [f[: len(filas[0])] for f in despues] == filas, tabla
    # Una incidencia de un tipo nuevo sobrevive a la bajada: el historial no se borra.
    _insertar(url, "incidencias_pago", pago_id=pago, tipo="reembolso", detalle="Nueva")

    _bajar(url, "0013_pagos")
    assert _tablas(url) == existentes
    assert consultar(url, "SELECT * FROM pagos ORDER BY 1") == antes["pagos"]
    assert consultar(url, "SELECT count(*) FROM incidencias_pago") == [(2,)]
    with pytest.raises(IntegrityError):
        _insertar(url, "incidencias_pago", pago_id=pago, tipo="disputa", detalle="No existe")

    aplicar_migraciones(url)
    assert NUEVAS <= _tablas(url)


@pytest.fixture
def base(base_migrada):
    crear_admin(base_migrada)
    [(plan,)] = consultar(base_migrada, "SELECT id FROM planes_socio WHERE codigo = 'base'")
    return {
        "url": base_migrada,
        "cuenta": _cuenta(base_migrada, "ana@example.test"),
        "otra": _cuenta(base_migrada, "luis@example.test"),
        "plan": plan,
        "n": [0],
    }


def _suscripcion(b: dict, **valores) -> int:
    b["n"][0] += 1
    fila = {
        "cuenta_id": b["cuenta"],
        "plan_id": b["plan"],
        "importe_centimos": 2000,
        "stripe_price_id": "price_pruebas",
        "modo_real": False,
        "clave_idempotencia": f"suscripcion-prueba-{b['n'][0]}",
        **valores,
    }
    return _insertar(b["url"], "suscripciones", **fila)


FIN = {"motivo_fin": "persona", "desactivada_en": "2027-01-01T00:00:00Z"}


def test_una_vigente_y_una_pendiente_por_cuenta(base):
    _suscripcion(base)
    _suscripcion(base, situacion="vigente", stripe_subscription_id="sub_1")
    with pytest.raises(IntegrityError, match="uq_suscripciones_pendiente"):
        _suscripcion(base)
    with pytest.raises(IntegrityError, match="uq_suscripciones_vigente"):
        _suscripcion(base, situacion="vigente", stripe_subscription_id="sub_2")
    # Las que ya acabaron no cuentan, ni las de otra cuenta.
    _suscripcion(base, situacion="descartada")
    _suscripcion(base, situacion="terminada", **FIN)
    _suscripcion(base, cuenta_id=base["otra"])


@pytest.mark.parametrize(
    "valores",
    [
        {"situacion": "otra"},
        {"importe_centimos": 0},
        {"moneda": "USD"},
        {"checkout_url": "http://ejemplo.test"},
        {"situacion": "vigente"},  # sin vincular
        {"situacion": "terminada"},  # sin motivo
        {"situacion": "terminada", "motivo_fin": "persona"},  # sin fecha
        {"situacion": "terminada", **FIN, "motivo_fin": "otro"},
        {"situacion": "vigente", "stripe_subscription_id": "sub_1", "cancelar_al_final": True},
        {"cancelacion_pendiente": True},  # solo con una terminada
    ],
)
def test_la_base_rechaza_suscripciones_incoherentes(base, valores):
    with pytest.raises(IntegrityError):
        _suscripcion(base, **valores)


@pytest.mark.parametrize("columna", ["stripe_subscription_id", "stripe_checkout_id"])
def test_referencias_de_stripe_unicas(base, columna):
    _suscripcion(base, situacion="descartada", **{columna: "repetida"})
    with pytest.raises(IntegrityError):
        _suscripcion(base, situacion="descartada", cuenta_id=base["otra"], **{columna: "repetida"})


@pytest.mark.parametrize(
    "valores",
    [{"origen": "panel"}, {"periodicidad": "mensual"}, {"importe_centimos": 0}, {"moneda": "USD"}],
)
def test_la_base_rechaza_aceptaciones_incoherentes(base, valores):
    s = _suscripcion(base)
    fila = {
        "cuenta_id": base["cuenta"],
        "suscripcion_id": s,
        "plan_id": base["plan"],
        "importe_centimos": 2000,
        "condiciones_version": "2027-01",
    }
    _insertar(base["url"], "aceptaciones_renovacion", **fila)
    with pytest.raises(IntegrityError):
        _insertar(base["url"], "aceptaciones_renovacion", **{**fila, **valores})


def test_un_cargo_automatico_exige_su_suscripcion_y_una_factura_es_un_pago(base):
    s = _suscripcion(base)
    fila = {
        "cuenta_id": base["cuenta"],
        "plan_id": base["plan"],
        "finalidad": "cuota_renovacion",
        "renovacion": "automatica",
        "importe_centimos": 2000,
        "modo_real": False,
        "estado": "fallido",
    }
    with pytest.raises(IntegrityError, match="automatica_con_suscripcion"):
        _insertar(base["url"], "pagos", **fila, clave_idempotencia="a")
    con_factura = {**fila, "suscripcion_id": s, "stripe_invoice_id": "in_1"}
    _insertar(base["url"], "pagos", **con_factura, clave_idempotencia="b")
    with pytest.raises(IntegrityError, match="stripe_invoice_id"):
        _insertar(base["url"], "pagos", **con_factura, clave_idempotencia="c")
