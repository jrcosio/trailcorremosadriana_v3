"""Feature 013 · Cola de correo (FR-040–FR-043, research R13–R15) contra PostgreSQL real."""

import io
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app import cli
from app.correo import plantillas
from app.correo.transporte import (
    ErrorPermanente,
    ErrorTemporal,
    TransporteMemoria,
    TransporteNinguno,
)
from app.models import Correo
from app.services import correo
from tests.conftest import consultar

AREA = "http://localhost:8080/area-penasagra"
DATOS = {
    "verificar_correo": {
        "nombre": "Ana",
        "enlace": f"{AREA}/verificacion?token=abc",
        "caduca": "2026-12-22T17:30:00+00:00",
        "area": AREA,
    },
    "ya_tienes_cuenta": {
        "nombre": "Ana",
        "acceso": f"{AREA}/acceso",
        "recuperar": f"{AREA}/recuperar",
        "area": AREA,
    },
    "restablecer": {
        "nombre": "Ana",
        "enlace": f"{AREA}/recuperar?token=abc",
        "caduca": "2026-12-20T18:30:00+00:00",
        "area": AREA,
    },
    "cambiar_correo": {
        "nombre": "Ana",
        "enlace": f"{AREA}/verificacion?token=abc",
        "caduca": "2026-12-21T17:30:00+00:00",
        "area": AREA,
    },
    "aviso_cambio_correo": {
        "nombre": "Ana",
        "correo_nuevo": "n***@example.test",
        "fecha": "2026-12-20T17:30:00+00:00",
        "recuperar": f"{AREA}/recuperar",
        "area": AREA,
    },
    "password_cambiada": {
        "nombre": "Ana",
        "fecha": "2026-12-20T17:30:00+00:00",
        "recuperar": f"{AREA}/recuperar",
        "area": AREA,
    },
    "prueba": {"fecha": "2026-12-20T17:30:00+00:00", "area": AREA},
}


@pytest.fixture
def fabrica(base_migrada: str) -> Iterator[sessionmaker[Session]]:
    engine = create_engine(base_migrada)
    yield sessionmaker(bind=engine, expire_on_commit=False)
    engine.dispose()


def _encolar(fabrica, *destinatarios: str, plantilla: str = "verificar_correo") -> None:
    with fabrica() as db:
        for d in destinatarios:
            correo.encolar(db, d, plantilla, DATOS[plantilla])
        db.commit()


def _filas(fabrica) -> list[Correo]:
    with fabrica() as db:
        return list(db.scalars(select(Correo).order_by(Correo.id)).all())


def _proceso(url: str):
    return consultar(
        url, "SELECT ultimo_intento_en, ultimo_exito_en, ultimo_error, detalle FROM procesos"
    )


def test_rollback_no_deja_correos(fabrica):
    with fabrica() as db:
        correo.encolar(db, "a@example.test", "prueba", DATOS["prueba"])
        db.rollback()
    assert _filas(fabrica) == []


def test_plantilla_desconocida_no_se_encola(fabrica):
    with fabrica() as db, pytest.raises(ValueError):
        correo.encolar(db, "a@example.test", "inventada", {})


def test_envia_una_vez_vacia_datos_y_registra_proceso(fabrica, base_migrada):
    _encolar(fabrica, "a@example.test")
    t = TransporteMemoria()
    r = correo.procesar_lote(fabrica, t)
    assert (r.enviados, r.reprogramados, r.fallidos) == (1, 0, 0)
    [m] = t.enviados
    assert m.destinatario == "a@example.test"
    assert "token=abc" in m.texto and "token=abc" in m.html
    [fila] = _filas(fabrica)
    assert fila.estado == "enviado" and fila.enviado_en is not None
    assert fila.datos == {} and fila.intentos == 1 and fila.reclamado_hasta is None
    [(intento, exito, error, detalle)] = _proceso(base_migrada)
    assert intento and exito and error is None
    assert detalle["enviados"] == 1 and detalle["ultimo_envio_en"]

    # Lo enviado no se reenvía.
    assert correo.procesar_lote(fabrica, t).total == 0
    assert len(t.enviados) == 1


def test_skip_locked_dos_conexiones_no_toman_la_misma_fila(fabrica):
    _encolar(fabrica, "bloqueado@example.test", "libre@example.test")
    primera = _filas(fabrica)[0].id
    with fabrica() as otra:
        # Otra conexión tiene la primera fila bloqueada (como otro worker a mitad de reclamo).
        otra.execute(select(Correo).where(Correo.id == primera).with_for_update())
        t = TransporteMemoria()
        r = correo.procesar_lote(fabrica, t)
        assert r.enviados == 1
        assert [m.destinatario for m in t.enviados] == ["libre@example.test"]
        otra.rollback()
    t2 = TransporteMemoria()
    correo.procesar_lote(fabrica, t2)
    assert [m.destinatario for m in t2.enviados] == ["bloqueado@example.test"]


def test_reclama_de_nuevo_al_vencer_el_plazo(fabrica, base_migrada):
    _encolar(fabrica, "caido@example.test", "vigente@example.test")
    consultar(
        base_migrada,
        "UPDATE correos SET estado = 'enviando', intentos = 1, reclamado_hasta = "
        "CASE WHEN destinatario = 'caido@example.test' THEN now() - interval '1 minute' "
        "ELSE now() + interval '4 minutes' END",
    )
    t = TransporteMemoria()
    correo.procesar_lote(fabrica, t)
    assert [m.destinatario for m in t.enviados] == ["caido@example.test"]
    caido, vigente = _filas(fabrica)
    assert caido.estado == "enviado" and caido.intentos == 2
    assert vigente.estado == "enviando"


def test_reintenta_con_espera_creciente_y_falla_al_sexto(fabrica, base_migrada):
    _encolar(fabrica, "a@example.test")
    t = TransporteMemoria(fallos=[ErrorTemporal("SMTPServerDisconnected")] * 6)
    futuro = datetime.now(UTC) + timedelta(days=1)
    for intento, espera in enumerate(correo.ESPERAS, start=1):
        antes = datetime.now(UTC)
        r = correo.procesar_lote(fabrica, t, ahora=futuro)
        assert r.reprogramados == 1
        [fila] = _filas(fabrica)
        assert fila.estado == "pendiente" and fila.intentos == intento
        assert antes + espera - timedelta(seconds=5) <= fila.disponible_en
        assert fila.disponible_en <= datetime.now(UTC) + espera
        assert fila.datos != {}  # aún se puede reenviar
    r = correo.procesar_lote(fabrica, t, ahora=futuro)
    assert r.fallidos == 1
    [fila] = _filas(fabrica)
    assert fila.estado == "fallido" and fila.intentos == correo.MAX_INTENTOS
    assert fila.datos == {} and "SMTPServerDisconnected" in fila.ultimo_error
    [(_, exito, error, detalle)] = _proceso(base_migrada)
    assert exito is None and "SMTPServerDisconnected" in error
    assert detalle["fallidos"] == 1


def test_error_permanente_falla_sin_reintentar(fabrica):
    _encolar(fabrica, "rechazado@example.test")
    t = TransporteMemoria(fallos=[ErrorPermanente("SMTPRecipientsRefused (código 550)")])
    assert correo.procesar_lote(fabrica, t).fallidos == 1
    [fila] = _filas(fabrica)
    assert fila.estado == "fallido" and fila.intentos == 1 and fila.datos == {}
    assert "rechazado@example.test" not in fila.ultimo_error


def test_transporte_ninguno_deja_la_cola_pendiente(fabrica, base_migrada):
    _encolar(fabrica, "a@example.test")
    assert correo.procesar_lote(fabrica, TransporteNinguno()).total == 0
    [fila] = _filas(fabrica)
    assert fila.estado == "pendiente" and fila.intentos == 0
    [(_, _, error, _)] = _proceso(base_migrada)
    assert error == correo.TRANSPORTE_DESACTIVADO


def test_clave_unica_no_duplica(fabrica):
    for _ in range(2):
        with fabrica() as db:
            correo.encolar(db, "a@example.test", "prueba", DATOS["prueba"], clave_unica="x:1")
            db.commit()
    assert len(_filas(fabrica)) == 1


def test_cancelar_de_cuenta_quita_direccion_y_datos(fabrica, base_migrada):
    from tests.conftest import crear_cuenta

    cuenta_id = crear_cuenta(base_migrada)
    with fabrica() as db:
        correo.encolar(db, "ana@example.test", "prueba", DATOS["prueba"], cuenta_id=cuenta_id)
        correo.encolar(db, "ana@example.test", "prueba", DATOS["prueba"], cuenta_id=cuenta_id)
        db.commit()
    correo.procesar_lote(fabrica, TransporteMemoria(), limite=1)
    with fabrica() as db:
        assert correo.cancelar_de_cuenta(db, cuenta_id, "baja@baja.invalid") == 1
        db.commit()
    enviado, cancelado = _filas(fabrica)
    assert enviado.estado == "enviado" and cancelado.estado == "cancelado"
    assert {enviado.destinatario, cancelado.destinatario} == {"baja@baja.invalid"}
    assert cancelado.datos == {}


def test_plantillas_texto_html_escape_y_hora_peninsular():
    for nombre, datos in DATOS.items():
        m = plantillas.renderizar(nombre, "a@example.test", datos)
        assert m.asunto and m.texto and m.html.startswith("<!DOCTYPE html>")
        assert "Trail Peñasagra" in m.texto and AREA in m.texto
        if "nombre" in datos:
            assert "Hola, Ana:" in m.texto
    # 17:30 UTC del 20 de diciembre son las 18:30 en hora peninsular (invierno).
    m = plantillas.renderizar("password_cambiada", "a@example.test", DATOS["password_cambiada"])
    assert "20/12/2026 a las 18:30" in m.texto
    hostil = {**DATOS["verificar_correo"], "nombre": "<b>Ana</b>", "enlace": f"{AREA}?a=1&b=2"}
    m = plantillas.renderizar("verificar_correo", "a@example.test", hostil)
    assert "&lt;b&gt;Ana&lt;/b&gt;" in m.html and "<b>Ana</b>" not in m.html
    assert "a=1&amp;b=2" in m.html
    with pytest.raises(KeyError):
        plantillas.renderizar("verificar_correo", "a@example.test", {"nombre": "Ana"})


def test_orden_procesar_correos_sin_direcciones_en_la_salida(fabrica, base_migrada):
    _encolar(fabrica, "a@example.test", "b@example.test")
    salida = io.StringIO()
    t = TransporteMemoria()
    codigo = cli.main(["procesar-correos"], database_url=base_migrada, salida=salida, transporte=t)
    assert codigo == cli.OK
    assert "2 enviados" in salida.getvalue()
    assert "@" not in salida.getvalue() and "token" not in salida.getvalue()
    assert len(t.enviados) == 2
