"""Feature 022 · Migración 0020: subida y bajada sobre una base poblada y restricciones (T006)."""

import pytest
from sqlalchemy.exc import IntegrityError

from tests.conftest import aplicar_migraciones, consultar, importar_datos
from tests.test_pagos_migracion import _bajar, _cuenta, _socio_con_anualidad, _tablas

NUEVAS = {"campanas", "articulos", "pedidos"}
ANTERIORES = ("archivos", "carreras_edicion", "cuentas", "socios", "anualidades", "pagos", "rutas")
PAGO = (
    "INSERT INTO pagos (cuenta_id, finalidad, importe_centimos, modo_real, clave_idempotencia)"
    " VALUES (:c, 'pedido_articulo', 2500, false, :k) RETURNING id"
)
CAMPANA = (
    "INSERT INTO campanas (titulo, descripcion, inicio, fin, recogida, recogida_fechas,"
    " condiciones, estado) VALUES ('Campaña ficticia', 'De prueba', now(),"
    " now() + interval '1 day', 'Local', 'En marzo', 'Condiciones de prueba', 'abierta')"
    " RETURNING id"
)
ARTICULO = (
    "INSERT INTO articulos (campana_id, nombre, foto, modalidad, precio_centimos, variantes)"
    " VALUES (:c, 'Sudadera ficticia', '/media/a.jpg', 'de_pago', 2500, '{S,M}') RETURNING id"
)
PEDIDO = (
    "INSERT INTO pedidos (cuenta_id, articulo_id, articulo_nombre, variante, modalidad,"
    " precio_centimos, condiciones, estado_economico, estado_logistico, pago_id, confirmado_en)"
    " VALUES (:c, :a, 'Sudadera ficticia', 'M', 'de_pago', 2500, 'Condiciones de prueba', :e, :l,"
    " :p, now()) RETURNING id"
)


def _filas(url: str, tabla: str) -> list:
    return consultar(url, f"SELECT * FROM {tabla} ORDER BY 1")  # noqa: S608


def _poblar(url: str, cuenta: int, clave: str = "k1") -> tuple[int, int, int]:
    [(campana,)] = consultar(url, CAMPANA)
    [(articulo,)] = consultar(url, ARTICULO, c=campana)
    [(pago,)] = consultar(url, PAGO, c=cuenta, k=clave)
    datos = {"c": cuenta, "a": articulo, "e": "confirmado", "l": "reservado", "p": pago}
    [(pedido,)] = consultar(url, PEDIDO, **datos)
    return articulo, pago, pedido


def test_sube_y_baja_sobre_base_poblada_sin_tocar_los_datos(base_temporal):
    url = base_temporal
    aplicar_migraciones(url, "0019_rutas")
    importar_datos(url)
    ana = _cuenta(url, "ana@example.test")
    _socio_con_anualidad(url, ana)
    [(antiguo,)] = consultar(url, PAGO, c=ana, k="previo")
    antes = {t: _filas(url, t) for t in ANTERIORES}
    existentes = _tablas(url)

    aplicar_migraciones(url, "0020_articulos")
    assert _tablas(url) - existentes == NUEVAS
    for tabla in NUEVAS:
        assert _filas(url, tabla) == []  # nada sembrado (FR-045)
    for tabla, filas in antes.items():
        assert _filas(url, tabla) == filas, tabla

    _, pago, _ = _poblar(url, ana)
    _bajar(url, "0019_rutas")
    assert _tablas(url) == existentes
    # El pago es historial económico: se queda.
    assert consultar(url, "SELECT id FROM pagos ORDER BY id") == [(antiguo,), (pago,)]
    consultar(url, "DELETE FROM pagos WHERE id = :p", p=pago)
    for tabla, filas in antes.items():
        assert _filas(url, tabla) == filas, tabla
    aplicar_migraciones(url)
    assert _tablas(url) >= NUEVAS


@pytest.fixture
def base(base_migrada):
    _poblar(base_migrada, _cuenta(base_migrada, "ana@example.test"))
    return base_migrada


@pytest.mark.parametrize(
    ("cambio", "restriccion"),
    [
        ("titulo = ''", "titulo_no_vacio"),
        ("estado = 'programada'", "estado_valido"),
        ("fin = inicio", "plazo_valido"),
        ("inicio = NULL", "completa"),
        ("fin = NULL", "completa"),
        ("descripcion = ''", "completa"),
        ("recogida = ''", "completa"),
        ("recogida_fechas = ''", "completa"),
        ("condiciones = ''", "completa"),
        ("estado = 'cerrada'", "cerrada_con_fecha"),
        ("cerrada_en = now()", "cerrada_con_fecha"),
    ],
)
def test_restricciones_de_la_campana(base, cambio, restriccion):
    with pytest.raises(IntegrityError, match=f"ck_campanas_{restriccion}"):
        consultar(base, f"UPDATE campanas SET {cambio}")


def test_un_borrador_puede_estar_incompleto(base):
    consultar(base, "INSERT INTO campanas (titulo) VALUES ('Solo el título')")


@pytest.mark.parametrize(
    ("cambio", "restriccion"),
    [
        ("nombre = ''", "nombre_no_vacio"),
        ("foto = 'https://otra.example/a.jpg'", "foto_subida"),
        ("modalidad = 'sorteo'", "modalidad_valida"),
        ("precio_centimos = 0", "precio_valido"),
        ("precio_centimos = 49", "precio_valido"),
        ("precio_centimos = 1000000", "precio_valido"),
        ("modalidad = 'gratis'", "precio_valido"),
        ("variantes = array_fill('x'::varchar, ARRAY[31])", "variantes_validas"),
        ("orden = -1", "orden_no_negativo"),
    ],
)
def test_restricciones_del_articulo(base, cambio, restriccion):
    with pytest.raises(IntegrityError, match=f"ck_articulos_{restriccion}"):
        consultar(base, f"UPDATE articulos SET {cambio}")


@pytest.mark.parametrize("precio", [50, 999_999])
def test_precios_en_el_limite(base, precio):
    consultar(base, "UPDATE articulos SET precio_centimos = :p", p=precio)


@pytest.mark.parametrize(
    ("cambio", "restriccion"),
    [
        ("articulo_nombre = ''", "articulo_no_vacio"),
        ("variante = ''", "variante_no_vacia"),
        ("condiciones = ''", "condiciones_no_vacias"),
        ("modalidad = 'sorteo', precio_centimos = 0", "modalidad_valida|precio_valido"),
        ("precio_centimos = 0", "precio_valido"),
        ("estado_economico = 'devuelto', estado_logistico = NULL", "economico_valido"),
        ("estado_logistico = 'perdido'", "logistico_valido"),
        ("estado_logistico = NULL", "logistico_si_confirmado"),
        ("estado_economico = 'cancelado'", "logistico_si_confirmado"),
        ("pago_id = NULL", "pago_si_de_pago"),
        ("modalidad = 'gratis', precio_centimos = 0", "pago_si_de_pago"),
        (
            "modalidad = 'gratis', precio_centimos = 0, pago_id = NULL,"
            " estado_economico = 'pendiente_pago', estado_logistico = NULL",
            "regalo_sin_espera",
        ),
        ("confirmado_en = NULL", "confirmado_con_fecha"),
        ("estado_logistico = 'entregado'", "entregado_con_fecha"),
    ],
)
def test_restricciones_del_pedido(base, cambio, restriccion):
    with pytest.raises(IntegrityError, match=f"ck_pedidos_({restriccion})"):
        consultar(base, f"UPDATE pedidos SET {cambio}")


def test_un_pedido_vivo_por_socio_y_articulo_y_un_pago_por_pedido(base):
    """La base garantiza P42 y «un pago, un pedido» aunque la lógica falle."""
    [(cuenta, articulo, pago)] = consultar(
        base, "SELECT cuenta_id, articulo_id, pago_id FROM pedidos"
    )
    [(otro,)] = consultar(base, PAGO, c=cuenta, k="k2")
    datos = {"c": cuenta, "a": articulo}
    for economico, logistico in (("confirmado", "reservado"), ("pendiente_pago", None)):
        with pytest.raises(IntegrityError, match="uq_pedidos_vivo"):
            consultar(base, PEDIDO, **datos, e=economico, l=logistico, p=otro)
    with pytest.raises(IntegrityError, match="uq_pedidos_pago_id"):
        consultar(base, PEDIDO, **datos, e="cancelado", l=None, p=pago)
    # Uno anulado o caducado deja sitio, y puede haber varios.
    consultar(base, "UPDATE pedidos SET estado_economico = 'cancelado', estado_logistico = NULL")
    consultar(base, PEDIDO, **datos, e="expirado", l=None, p=otro)
    [(tercero,)] = consultar(base, PAGO, c=cuenta, k="k3")
    consultar(base, PEDIDO, **datos, e="confirmado", l="reservado", p=tercero)


@pytest.mark.parametrize("tabla", ["articulos", "campanas", "pagos"])
def test_nada_de_lo_que_usa_un_pedido_se_puede_borrar(base, tabla):
    with pytest.raises(IntegrityError, match="fk_pedidos_"):
        consultar(base, f"DELETE FROM {tabla}")  # noqa: S608


def test_borrar_un_borrador_se_lleva_sus_articulos(base):
    [(campana,)] = consultar(base, "INSERT INTO campanas (titulo) VALUES ('Borrador') RETURNING id")
    consultar(base, ARTICULO, c=campana)
    consultar(base, "DELETE FROM campanas WHERE id = :c", c=campana)
    assert consultar(base, "SELECT count(*) FROM articulos") == [(1,)]
