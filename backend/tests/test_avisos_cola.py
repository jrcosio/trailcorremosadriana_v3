"""Feature 017 · El aviso acaba como su correo, en la misma transacción (R1, FR-043; T008, T009)."""

import pytest

from app.correo.transporte import ErrorPermanente, ErrorTemporal
from app.models import Cuenta
from app.services import avisos, correo, cuentas
from tests.avisador import DIA, HORA
from tests.conftest import PASSWORD_CUENTA, consultar, socio_vigente


@pytest.fixture
def a7(avisador):
    """Un recordatorio de 7 días en la cola. `ahora`: las 12 h, 7 días antes del fin."""
    socio = socio_vigente(avisador.base)
    ahora = avisos.debido_en(socio["fin"], 7) + 3 * HORA
    avisador.configurar(dias_aviso=[7])
    assert avisador.lote(ahora).creados == 1
    return avisador, socio, ahora


def test_en_la_cola_y_enviado(a7):
    a, socio, ahora = a7
    [aviso] = a.avisos()
    assert (aviso["estado"], aviso["resuelto_en"], aviso["dias"]) == ("pendiente", None, 7)
    assert aviso["cuenta_id"] == socio["cuenta_id"]
    assert aviso["debido_en"] == avisos.debido_en(socio["fin"], 7)
    assert a.enviar(ahora).enviados == 1
    [aviso] = a.avisos()
    assert (aviso["estado"], aviso["resuelto_en"]) == ("enviado", ahora)
    assert a.enviar(ahora + HORA).total == 0


def test_fallo_permanente(a7):
    a, _, ahora = a7
    a.transporte.fallos = [ErrorPermanente("SMTPRecipientsRefused (código 550)")]
    assert a.enviar(ahora).fallidos == 1
    [aviso] = a.avisos()
    assert (aviso["estado"], aviso["resuelto_en"]) == ("fallido", ahora)


def test_un_fallo_pasajero_lo_deja_en_la_cola(a7):
    a, _, ahora = a7
    a.transporte.fallos = [ErrorTemporal("ConnectionRefusedError")]
    assert a.enviar(ahora).reprogramados == 1
    assert a.avisos()[0]["estado"] == "pendiente"
    assert a.enviar(ahora).total == 0  # aún no toca
    assert a.enviar(ahora + correo.ESPERAS[0]).enviados == 1
    assert a.avisos()[0]["estado"] == "enviado"


def test_la_baja_omite_lo_que_quedaba_en_la_cola(a7):
    a, socio, ahora = a7
    a.en_base(
        lambda db: cuentas.dar_de_baja(
            db, db.get_one(Cuenta, socio["cuenta_id"]), PASSWORD_CUENTA, "Me voy"
        )
    )
    assert a.resumen() == [("vencimiento", 7, "omitido", "cuenta_no_activa")]
    assert a.enviar(ahora).total == 0
    [fila] = a.filas("SELECT destinatario, datos, estado FROM correos")
    assert "ana" not in fila["destinatario"]
    assert (fila["datos"], fila["estado"]) == ({}, "cancelado")


def test_si_la_operacion_se_deshace_no_queda_ni_el_aviso_ni_el_correo(avisador):
    socio = socio_vigente(avisador.base)
    with avisador.fabrica() as db:
        cuenta = db.get_one(Cuenta, socio["cuenta_id"])
        creado = avisos.crear(
            db,
            cuenta,
            "vencimiento",
            avisador.ajustes,
            clave="prueba",
            debido=socio["fin"] - DIA,
            ahora=socio["fin"] - DIA,
            dias=1,
            anualidad_id=socio["anualidad_id"],
        )
        assert creado is not None and creado.correo_id is not None
        db.rollback()
    assert avisador.avisos() == []
    assert consultar(avisador.base, "SELECT count(*) FROM correos") == [(0,)]


@pytest.mark.parametrize("estado", ["suspendida", "baja"])
def test_a_una_cuenta_que_no_esta_activa_no_se_le_crea_nada(avisador, estado):
    socio = socio_vigente(avisador.base)
    fecha = "suspendida_en" if estado == "suspendida" else "baja_en"
    consultar(avisador.base, f"UPDATE cuentas SET estado = :e, {fecha} = now()", e=estado)  # noqa: S608

    def crear(db):
        return avisos.crear(
            db,
            db.get_one(Cuenta, socio["cuenta_id"]),
            "vencimiento",
            avisador.ajustes,
            clave="prueba",
            debido=socio["fin"],
            ahora=socio["fin"] - DIA,
            dias=1,
            anualidad_id=socio["anualidad_id"],
        )

    assert avisador.en_base(crear) is None
    assert avisador.avisos() == []
