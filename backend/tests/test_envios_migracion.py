"""Feature 024 · Migración 0022: subida y bajada sobre una base poblada y restricciones (T006)."""

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError

from app.models import Base
from tests.conftest import aplicar_migraciones, consultar, importar_datos
from tests.oficina import persona
from tests.test_pagos_migracion import _bajar, _cuenta, _socio_con_anualidad, _tablas

ANTERIORES = ("noticias", "cuentas", "socios", "publicaciones", "ajustes_area", "correos")
PUBLICACION = (
    "INSERT INTO publicaciones (tipo, titulo, fecha) VALUES ('documento', 'Ficticia', '2026-01-02')"
    " RETURNING id"
)
ENVIO = "INSERT INTO envios (asunto) VALUES ('Ficticio') RETURNING id"
CORREO = (
    "INSERT INTO correos (destinatario, plantilla, datos, estado, envio_id, clave_unica)"
    " VALUES ('a@example.test', 'envio', CAST(:datos AS jsonb), :estado, :envio, :clave)"
    " RETURNING id"
)


def _filas(url: str, tabla: str) -> list:
    return consultar(url, f"SELECT * FROM {tabla} ORDER BY 1")  # noqa: S608


def test_sube_y_baja_sobre_base_poblada_sin_tocar_los_datos(base_temporal):
    url = base_temporal
    aplicar_migraciones(url, "0021_asociacion")
    importar_datos(url)
    _socio_con_anualidad(url, _cuenta(url, "ana@example.test"))
    consultar(url, PUBLICACION)
    consultar(
        url,
        "INSERT INTO correos (destinatario, plantilla, estado) VALUES"
        " ('ana@example.test', 'prueba', 'pendiente'), ('ana@example.test', 'prueba', 'cancelado')",
    )
    antes = {t: _filas(url, t) for t in ANTERIORES}
    existentes = _tablas(url)

    aplicar_migraciones(url, "0022_envios")
    assert _tablas(url) - existentes == {"envios"}
    assert _filas(url, "envios") == []  # FR-039
    assert consultar(url, "SELECT informacion_a_socios FROM ajustes_area") == [(False,)]  # P43
    for tabla, filas in antes.items():
        ahora = [f[: len(filas[0])] for f in _filas(url, tabla)] if filas else []
        assert ahora == [tuple(f) for f in filas], tabla

    [(envio,)] = consultar(url, ENVIO)
    for n, estado in enumerate(("pendiente", "enviando", "enviado")):
        consultar(url, CORREO, datos="{}", estado=estado, envio=envio, clave=f"x{n}")
    _bajar(url, "0021_asociacion")
    assert _tablas(url) == existentes
    # Lo que no había salido no puede salir ya: iría sin su texto.
    de_envios = consultar(url, "SELECT estado FROM correos WHERE plantilla = 'envio' ORDER BY id")
    assert de_envios == [("cancelado",), ("cancelado",), ("enviado",)]
    # Subirla otra vez numera los envíos desde 1. Con las claves de los de antes, sus destinatarios
    # se quedarían sin el nuevo sin que nadie lo supiera (`ON CONFLICT DO NOTHING`).
    aplicar_migraciones(url)
    assert "envios" in _tablas(url)
    [(otro,)] = consultar(url, ENVIO)
    assert otro == envio
    for n in range(3):
        consultar(url, CORREO, datos="{}", estado="pendiente", envio=otro, clave=f"x{n}")
    _bajar(url, "0021_asociacion")
    consultar(url, "DELETE FROM correos WHERE plantilla = 'envio'")
    for tabla, filas in antes.items():
        assert _filas(url, tabla) == filas, tabla


def test_los_modelos_y_la_migracion_dicen_lo_mismo(base_migrada):
    motor = create_engine(base_migrada)
    with motor.connect() as conexion:
        diferencias = compare_metadata(MigrationContext.configure(conexion), Base.metadata)
    motor.dispose()
    mias = [
        d
        for d in diferencias
        if any(t in str(d) for t in ("envio", "correos", "ajustes_area", "intentado"))
    ]
    assert mias == []


@pytest.fixture
def base(base_migrada):
    consultar(base_migrada, ENVIO)
    return base_migrada


def test_nace_en_borrador_de_novedades_y_para_socios(base):
    assert consultar(
        base,
        "SELECT estado, categoria, audiencia, cuerpo, version, programado_para, aviso FROM envios",
    ) == [("borrador", "novedades", "socios", "", 1, None, None)]


SALIENDO = "programado_para = now(), cuerpo = 'x', iniciado_en = now()"


@pytest.mark.parametrize(
    ("cambio", "restriccion"),
    [
        ("asunto = ''", "asunto_no_vacio"),
        ("cuerpo = repeat('a', 10001)", "cuerpo_maximo"),
        ("categoria = 'publicidad'", "categoria_valida"),
        ("audiencia = 'todos'", "audiencia_valida"),
        ("audiencia = 'modalidad'", "modalidad_con_plan"),
        ("plan_id = (SELECT min(id) FROM planes_socio)", "modalidad_con_plan"),
        ("categoria = 'informacion', audiencia = 'antiguos'", "informacion_a_socios"),
        ("categoria = 'informacion', audiencia = 'cuentas'", "informacion_a_socios"),
        ("estado = 'pausado', programado_para = now(), cuerpo = 'x'", "estado_valido"),
        ("estado = 'programado', programado_para = now()", "completo"),
        ("estado = 'programado', cuerpo = 'x'", "programado_con_fecha"),
        ("programado_para = now()", "programado_con_fecha"),
        ("estado = 'enviando', programado_para = now(), cuerpo = 'x'", "iniciado_con_fecha"),
        ("iniciado_en = now()", "iniciado_con_fecha"),
        (f"estado = 'enviado', {SALIENDO}", "terminado_con_fecha"),
        (f"estado = 'detenido', {SALIENDO}", "terminado_con_fecha"),
        ("estado = 'cancelado', programado_para = now(), cuerpo = 'x'", "terminado_con_fecha"),
        ("terminado_en = now()", "terminado_con_fecha"),
        ("aviso = 'otra_cosa'", "aviso_valido"),
        (
            "estado = 'programado', programado_para = now(), cuerpo = 'x',"
            " aviso = 'informacion_desactivada'",
            "aviso_valido",
        ),
    ],
)
def test_restricciones_del_envio(base, cambio, restriccion):
    with pytest.raises(IntegrityError, match=f"ck_envios_{restriccion}"):
        consultar(base, f"UPDATE envios SET {cambio}")


@pytest.mark.parametrize(
    "cambio",
    [
        "categoria = 'informacion'",
        "audiencia = 'modalidad', plan_id = (SELECT min(id) FROM planes_socio)",
        "estado = 'programado', programado_para = now(), cuerpo = 'x'",
        f"estado = 'enviando', {SALIENDO}",
        f"estado = 'enviado', terminado_en = now(), {SALIENDO}",
        f"estado = 'detenido', terminado_en = now(), {SALIENDO}",
        "estado = 'cancelado', programado_para = now(), terminado_en = now(), cuerpo = 'x'",
        "aviso = 'publicacion_no_disponible'",
    ],
)
def test_situaciones_que_si_existen(base, cambio):
    consultar(base, f"UPDATE envios SET {cambio}")


def test_correos_de_un_envio(base):
    [(envio,)] = consultar(base, "SELECT id FROM envios")
    [(uno,)] = consultar(base, CORREO, datos="{}", estado="pendiente", envio=envio, clave="e:1")
    [(otro,)] = consultar(base, CORREO, datos="{}", estado="pendiente", envio=None, clave=None)
    cambiar = "UPDATE correos SET {} WHERE id = :i"
    for i, cambio, restriccion in (
        (uno, "estado = 'cancelado'", "omision_completa"),
        (uno, "motivo_omision = 'detenido'", "omision_completa"),
        (uno, "estado = 'cancelado', motivo_omision = 'porque si'", "motivo_valido"),
        (otro, "estado = 'cancelado', motivo_omision = 'detenido'", "omision_completa"),
    ):
        with pytest.raises(IntegrityError, match=f"ck_correos_{restriccion}"):
            consultar(base, cambiar.format(cambio), i=i)
    consultar(base, cambiar.format("estado = 'cancelado', motivo_omision = 'detenido'"), i=uno)
    consultar(base, cambiar.format("estado = 'cancelado'"), i=otro)
    # La clave única es la garantía de FR-021.
    with pytest.raises(IntegrityError, match="uq_correos_clave_unica"):
        consultar(base, CORREO, datos="{}", estado="pendiente", envio=envio, clave="e:1")
    # Un envío con correos no se borra; una publicación enlazada solo se suelta.
    with pytest.raises(IntegrityError, match="fk_correos_envio_id_envios"):
        consultar(base, "DELETE FROM envios")
    [(publicacion,)] = consultar(base, PUBLICACION)
    consultar(base, "UPDATE envios SET publicacion_id = :p", p=publicacion)
    consultar(base, "DELETE FROM publicaciones")
    assert consultar(base, "SELECT publicacion_id FROM envios") == [(None,)]


def test_las_personas_de_las_pruebas_caben_en_el_esquema(base):
    """Las escribe `oficina.persona` por SQL: que ninguna situación deje de ser posible."""
    for n, situacion in enumerate((None, "activa", "caducada", "suspendida")):
        assert persona(base, f"p{n}@example.test", situacion)
