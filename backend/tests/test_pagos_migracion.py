"""Feature 015 · Migración 0013: subida y bajada sobre una base poblada y restricciones (T010).

La base es la última garantía contra duplicados aunque la lógica falle (research R4).
"""

import pytest
from alembic.config import Config
from sqlalchemy.exc import IntegrityError

from alembic import command
from tests.conftest import RAIZ, aplicar_migraciones, consultar, crear_admin, importar_datos

NUEVAS = {"pagos", "eventos_stripe", "incidencias_pago"}


def _tablas(url: str) -> set[str]:
    filas = consultar(url, "SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
    return {f[0] for f in filas}


def _cuenta(url: str, correo: str, **valores) -> int:
    fila = {
        "correo": correo,
        "hash_password": "x",
        "nombre": "Ana",
        "apellidos": "Prueba",
        "condiciones_version": "2027-01",
        **valores,
    }
    columnas = ", ".join(fila)
    marcas = ", ".join(f":{c}" for c in fila)
    sql = f"INSERT INTO cuentas ({columnas}) VALUES ({marcas}) RETURNING id"  # noqa: S608
    return consultar(url, sql, **fila)[0][0]


def _bajar(url: str, revision: str) -> None:
    cfg = Config(str(RAIZ / "alembic.ini"))
    cfg.attributes["database_url"] = url
    command.downgrade(cfg, revision)


def _socio_con_anualidad(url: str, cuenta: int) -> None:
    [(plan,)] = consultar(url, "SELECT id FROM planes_socio WHERE codigo = 'base'")
    [(socio,)] = consultar(
        url,
        "INSERT INTO socios (cuenta_id, numero, plan_id) VALUES (:c, 1, :p) RETURNING id",
        c=cuenta,
        p=plan,
    )
    consultar(
        url,
        "INSERT INTO anualidades (socio_id, plan_id, inicio, fin, origen, importe_centimos, "
        "motivo) VALUES (:s, :p, '2027-01-01T00:00:00Z', '2028-01-01T00:00:00Z', 'cortesia', 0, "
        "'Alta de prueba')",
        s=socio,
        p=plan,
    )


TABLAS_ANTERIORES = ("ediciones", "cuentas", "socios", "anualidades", "planes_socio", "carnets")


def test_sube_y_baja_sobre_base_poblada_sin_tocar_los_datos(base_temporal):
    aplicar_migraciones(base_temporal, "0012_membresia")
    importar_datos(base_temporal)
    ana = _cuenta(base_temporal, "ana@example.test")
    _cuenta(base_temporal, "luis@example.test")
    _socio_con_anualidad(base_temporal, ana)
    antes = {
        t: consultar(base_temporal, f"SELECT * FROM {t} ORDER BY 1") for t in TABLAS_ANTERIORES
    }  # noqa: S608
    existentes = _tablas(base_temporal)

    aplicar_migraciones(base_temporal)
    assert NUEVAS <= _tablas(base_temporal)
    for tabla, filas in antes.items():
        despues = consultar(base_temporal, f"SELECT * FROM {tabla} ORDER BY 1")  # noqa: S608
        # `cuentas` gana una columna al final, nula; lo demás no cambia.
        assert [f[: len(filas[0])] if filas else f for f in despues] == filas, tabla
    assert consultar(base_temporal, "SELECT DISTINCT stripe_customer_id FROM cuentas") == [(None,)]

    _bajar(base_temporal, "0012_membresia")
    assert _tablas(base_temporal) == existentes
    for tabla, filas in antes.items():
        assert consultar(base_temporal, f"SELECT * FROM {tabla} ORDER BY 1") == filas, tabla  # noqa: S608
    columnas = consultar(
        base_temporal,
        "SELECT column_name FROM information_schema.columns WHERE table_name = 'cuentas'",
    )
    assert ("stripe_customer_id",) not in columnas

    aplicar_migraciones(base_temporal)
    assert NUEVAS <= _tablas(base_temporal)


# --- Restricciones -----------------------------------------------------------------------------


@pytest.fixture
def base_pagos(base_migrada):
    """Base con un administrador, dos cuentas y el plan base."""
    crear_admin(base_migrada)
    cuenta = _cuenta(base_migrada, "ana@example.test")
    otra = _cuenta(base_migrada, "luis@example.test")
    [(plan,)] = consultar(base_migrada, "SELECT id FROM planes_socio WHERE codigo = 'base'")
    return {"url": base_migrada, "cuenta": cuenta, "otra": otra, "plan": plan, "n": [0]}


def _pago(b: dict, **valores) -> int:
    b["n"][0] += 1
    fila = {
        "cuenta_id": b["cuenta"],
        "plan_id": b["plan"],
        "finalidad": "cuota_alta",
        "renovacion": "manual",
        "importe_centimos": 2000,
        "modo_real": False,
        "clave_idempotencia": f"pago-prueba-{b['n'][0]}",
        **valores,
    }
    columnas = ", ".join(fila)
    marcas = ", ".join(f":{c}" for c in fila)
    sql = f"INSERT INTO pagos ({columnas}) VALUES ({marcas}) RETURNING id"  # noqa: S608
    return consultar(b["url"], sql, **fila)[0][0]


def test_un_solo_pago_de_cuota_abierto_por_cuenta(base_pagos):
    b = base_pagos
    _pago(b)  # pendiente
    with pytest.raises(IntegrityError) as error:
        _pago(b)
    assert "uq_pagos_cuota_abierta" in str(error.value)
    with pytest.raises(IntegrityError):
        _pago(b, estado="procesando", finalidad="cuota_renovacion")
    # Otra cuenta sí puede; y un pedido de artículos no cuenta como cuota (022).
    _pago(b, cuenta_id=b["otra"])
    _pago(b, finalidad="pedido_articulo", plan_id=None, renovacion=None)


@pytest.mark.parametrize("estado", ["cancelado", "expirado", "fallido", "pagado"])
def test_un_pago_cerrado_no_impide_otro(base_pagos, estado):
    b = base_pagos
    extra = (
        {"pagado_en": "2027-01-01T00:00:00Z", "cobrado_centimos": 2000}
        if estado == "pagado"
        else {}
    )
    _pago(b, estado=estado, **extra)
    _pago(b)


@pytest.mark.parametrize(
    "valores",
    [
        {"plan_id": None},  # cuota sin plan
        {"renovacion": None},  # cuota sin renovación
        {"renovacion": "anual"},
        {"importe_centimos": 0},
        {"importe_centimos": 100_000_001},
        {"moneda": "USD"},
        {"proveedor": "paypal"},
        {"estado": "regalado"},
        {"finalidad": "aportacion"},  # reservada, aún no admitida
        {"estado": "pagado"},  # sin pagado_en ni cobrado
        {"estado": "pagado", "pagado_en": "2027-01-01T00:00:00Z"},  # sin cobrado
        {"cobrado_centimos": -1},
        {"reembolsado_centimos": -1},
        {"reembolsado_centimos": 1},  # más que lo cobrado (nada)
        {"cobrado_centimos": 2000, "reembolsado_centimos": 2001},
        {"checkout_url": "http://checkout.stripe.com/c/pay/cs_test"},
        {"url_recibo": "javascript:alert(1)"},
    ],
)
def test_pagos_rechaza_valores_no_validos(base_pagos, valores):
    with pytest.raises(IntegrityError):
        _pago(base_pagos, **valores)


@pytest.mark.parametrize(
    "columna",
    ["stripe_checkout_id", "stripe_payment_intent_id", "stripe_invoice_id", "clave_idempotencia"],
)
def test_referencias_de_stripe_unicas(base_pagos, columna):
    b = base_pagos
    _pago(b, estado="cancelado", **{columna: "repetida"})
    with pytest.raises(IntegrityError):
        _pago(b, estado="cancelado", **{columna: "repetida"})


def test_eventos_unicos_y_con_fecha_al_procesarse(base_pagos):
    b = base_pagos
    insertar = (
        "INSERT INTO eventos_stripe (stripe_event_id, tipo, modo_real, estado, procesado_en) "
        "VALUES (:e, 'checkout.session.completed', false, :estado, :proc)"
    )
    consultar(b["url"], insertar, e="evt_1", estado="recibido", proc=None)
    with pytest.raises(IntegrityError):
        consultar(b["url"], insertar, e="evt_1", estado="recibido", proc=None)
    for estado in ("procesado", "ignorado"):
        with pytest.raises(IntegrityError):
            consultar(b["url"], insertar, e=f"evt_{estado}", estado=estado, proc=None)
    with pytest.raises(IntegrityError):
        consultar(b["url"], insertar, e="evt_x", estado="perdido", proc=None)
    consultar(b["url"], insertar, e="evt_2", estado="procesado", proc="2027-01-01T00:00:00Z")


def test_una_incidencia_abierta_por_pago_y_tipo(base_pagos):
    b = base_pagos
    pago = _pago(b)
    insertar = (
        "INSERT INTO incidencias_pago (pago_id, cuenta_id, tipo, detalle, estado, "
        "nota_resolucion, resuelta_en) VALUES (:p, :c, :t, 'Importe distinto', :e, :n, :r)"
    )
    datos = {"p": pago, "c": b["cuenta"], "t": "importe", "e": "abierta", "n": None, "r": None}
    consultar(b["url"], insertar, **datos)
    with pytest.raises(IntegrityError) as error:
        consultar(b["url"], insertar, **datos)
    assert "uq_incidencias_pago_abierta" in str(error.value)
    # Otro tipo del mismo pago, sí; y una igual si la primera está resuelta.
    consultar(b["url"], insertar, **{**datos, "t": "moneda"})
    consultar(
        b["url"],
        insertar,
        **{**datos, "e": "resuelta", "n": "Revisado", "r": "2027-01-01T00:00:00Z"},
    )
    # Sin pago (aviso desconocido) no hay límite.
    consultar(b["url"], insertar, **{**datos, "p": None, "t": "pago_desconocido"})
    consultar(b["url"], insertar, **{**datos, "p": None, "t": "pago_desconocido"})
    with pytest.raises(IntegrityError):  # resuelta sin nota
        consultar(b["url"], insertar, **{**datos, "t": "plan", "e": "resuelta", "r": "2027-01-01"})
    with pytest.raises(IntegrityError):  # tipo desconocido
        consultar(b["url"], insertar, **{**datos, "t": "otro"})
    with pytest.raises(IntegrityError):  # nota demasiado corta
        consultar(
            b["url"],
            insertar,
            **{**datos, "t": "plan", "e": "resuelta", "n": " a ", "r": "2027-01-01"},
        )


def test_cliente_de_stripe_unico_y_anualidad_con_pago_real(base_pagos):
    b = base_pagos
    consultar(
        b["url"], "UPDATE cuentas SET stripe_customer_id = 'cus_1' WHERE id = :c", c=b["cuenta"]
    )
    with pytest.raises(IntegrityError):
        consultar(
            b["url"], "UPDATE cuentas SET stripe_customer_id = 'cus_1' WHERE id = :c", c=b["otra"]
        )
    [(socio,)] = consultar(
        b["url"],
        "INSERT INTO socios (cuenta_id, numero, plan_id) VALUES (:c, 1, :p) RETURNING id",
        c=b["cuenta"],
        p=b["plan"],
    )
    anualidad = (
        "INSERT INTO anualidades (socio_id, plan_id, inicio, fin, origen, importe_centimos, "
        "pago_id) VALUES (:s, :p, '2027-01-01T00:00:00Z', '2028-01-01T00:00:00Z', 'stripe', 2000, "
        ":pago)"
    )
    with pytest.raises(IntegrityError) as error:  # un pago que no existe (FR-026)
        consultar(b["url"], anualidad, s=socio, p=b["plan"], pago=999_999)
    assert "fk_anualidades_pago_id_pagos" in str(error.value)
    pago = _pago(b, estado="pagado", pagado_en="2027-01-01T00:00:00Z", cobrado_centimos=2000)
    consultar(b["url"], anualidad, s=socio, p=b["plan"], pago=pago)
    # Un pago con anualidad no se puede borrar (nunca se borran, BASE_COMUN §6).
    with pytest.raises(IntegrityError):
        consultar(b["url"], "DELETE FROM pagos WHERE id = :p", p=pago)
