"""Feature 017 · US3: antes de cada intento se comprueba si procede (FR-008, FR-012; T021)."""

from datetime import UTC, datetime

import pytest

from app.correo.transporte import ErrorTemporal
from app.services import avisos, correo, renovacion
from tests.automatica import CHECKOUT, MANUAL
from tests.avisador import DIA, HORA, madrid
from tests.conftest import conceder, consultar, crear_admin, pago_pendiente, socio_vigente

INICIO = madrid(2027, 3, 10, 18, 30)
FIN = madrid(2028, 3, 10, 18, 30)
AHORA = madrid(2028, 3, 3, 12)


@pytest.fixture
def a(avisador):
    """Un recordatorio de 7 días en la cola."""
    avisador.configurar(dias_aviso=[7, 3])
    avisador.socio = socio_vigente(avisador.base, ahora=INICIO)
    assert avisador.lote(AHORA).creados == 1
    return avisador


def _no_sale(a, motivo: str, ahora: datetime = AHORA, posicion: int = -1) -> None:
    enviados = len(a.transporte.enviados)
    r = a.enviar(ahora)
    assert (r.enviados, r.omitidos) == (0, 1)
    assert len(a.transporte.enviados) == enviados
    aviso = a.avisos()[posicion]
    assert (aviso["estado"], aviso["motivo_omision"], aviso["resuelto_en"]) == (
        "omitido",
        motivo,
        ahora,
    )
    [fila] = a.filas("SELECT estado, datos FROM correos WHERE id = :i", i=aviso["correo_id"])
    assert (fila["estado"], fila["datos"]) == ("cancelado", {})


# ── Ya había renovado: las cuatro formas (SC-003) ────────────────────────────────────────────


@pytest.mark.parametrize("origen", ["manual", "cortesia"])
def test_renovada_por_la_asociacion(a, origen):
    crear_admin(a.base)
    conceder(a.base, a.socio["cuenta_id"], origen=origen, ahora=AHORA)
    _no_sale(a, "renovada")


def test_renovada_con_un_pago_en_linea(caso, avisador):
    avisador.configurar(dias_aviso=[7])
    actual = conceder(avisador.base, caso.cuenta, ahora=datetime.now(UTC) - 200 * DIA)
    ahora = avisos.debido_en(actual["fin"], 7) + HORA
    assert avisador.lote(ahora).creados == 1
    assert caso.post(CHECKOUT, **MANUAL).status_code == 201
    caso.avisar_sesion(caso.pasarela.completar(caso.ultima_sesion()))
    assert len(caso.anualidades()) == 2
    consultar(avisador.base, "DELETE FROM correos WHERE plantilla = 'cuota_renovacion'")
    _no_sale(avisador, "renovada", ahora, posicion=0)


def test_renovada_con_el_cargo_automatico(caso, avisador):
    avisador.configurar(dias_aviso=[7])
    s = caso.activar()
    consultar(avisador.base, "DELETE FROM correos")
    consultar(avisador.base, "DELETE FROM avisos")
    ahora = avisos.debido_en(caso.suscripcion()["periodo_fin"], 7) + HORA
    assert avisador.lote(ahora).creados == 1
    caso.renovar(s)
    consultar(avisador.base, "DELETE FROM correos WHERE plantilla = 'cuota_renovacion'")
    _no_sale(avisador, "renovada", ahora, posicion=0)


# ── Los demás motivos ────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("sql", "motivo"),
    [
        (
            "UPDATE socios SET suspendido_en = now(), motivo_suspension = 'Prueba'",
            "suspendido",
        ),
        ("UPDATE cuentas SET estado = 'suspendida', suspendida_en = now()", "cuenta_no_activa"),
        (
            "UPDATE anualidades SET revocada_en = now(), motivo_revocacion = 'Prueba'",
            "anualidad_revocada",
        ),
    ],
)
def test_lo_que_cambia_mientras_espera(a, sql, motivo):
    consultar(a.base, sql)
    _no_sale(a, motivo)


SUSPENDER = "UPDATE socios SET suspendido_en = now(), motivo_suspension = 'Prueba'"
REACTIVAR = "UPDATE socios SET suspendido_en = NULL, motivo_suspension = NULL"


def test_si_vuelve_a_proceder_sale_una_vez(a):
    """Omitido en la cola por una suspensión: al reactivar, recibe el de 7 días (Edge Cases)."""
    consultar(a.base, SUSPENDER)
    _no_sale(a, "suspendido")
    assert a.lote(AHORA + HORA).creados == 0
    consultar(a.base, REACTIVAR)
    assert [a.hora(AHORA + n * HORA) for n in (2, 3, 4)] == [1, 0, 0]
    [aviso] = [x for x in a.avisos() if x["dias"] == 7]
    assert (aviso["estado"], aviso["motivo_omision"]) == ("enviado", None)
    assert aviso["resuelto_en"] == AHORA + 2 * HORA


def test_si_se_revoca_la_que_lo_habia_omitido_vuelve_a_salir(a):
    crear_admin(a.base)
    nueva = conceder(a.base, a.socio["cuenta_id"], origen="cortesia", ahora=AHORA)
    _no_sale(a, "renovada")
    consultar(
        a.base,
        "UPDATE anualidades SET revocada_en = now(), motivo_revocacion = 'Prueba' WHERE id = :i",
        i=nueva["anualidad_id"],
    )
    assert a.hora(AHORA + HORA) == 1
    assert ("vencimiento", 7, "enviado", None) in a.resumen()


def test_el_de_caducidad_tambien_vuelve(a):
    fin = FIN + 16 * HORA  # las 10:30 del día siguiente
    assert a.lote(fin).creados == 1
    consultar(a.base, SUSPENDER)
    _no_sale(a, "suspendido", fin, posicion=[x["tipo"] for x in a.avisos()].index("caducada"))
    consultar(a.base, REACTIVAR)
    assert [a.hora(fin + n * HORA) for n in (1, 2)] == [1, 0]
    assert ("caducada", None, "enviado", None) in a.resumen()


def test_mientras_no_procede_no_vuelve_a_la_cola(a):
    """Ni correos ni filas nuevas en cada pasada por alguien que sigue suspendido."""
    consultar(a.base, SUSPENDER)
    _no_sale(a, "suspendido")
    antes = (a.avisos(), a.filas("SELECT id, estado FROM correos ORDER BY id"))
    assert [a.hora(AHORA + n * HORA) for n in range(1, 6)] == [0] * 5
    assert (a.avisos(), a.filas("SELECT id, estado FROM correos ORDER BY id")) == antes


def test_pago_en_revision(a):
    pago_pendiente(
        a.base,
        a.socio["cuenta_id"],
        estado="pagado",
        cobrado_centimos=2000,
        pagado_en=AHORA,
        stripe_payment_intent_id="pi_x",
    )
    _no_sale(a, "pago_en_revision")


def test_la_renovacion_se_desactiva_antes_de_que_salga(caso, avisador):
    avisador.configurar(dias_aviso=[7])
    caso.activar()
    ahora = avisos.debido_en(caso.suscripcion()["periodo_fin"], 7) + HORA
    consultar(avisador.base, "DELETE FROM correos")
    consultar(avisador.base, "DELETE FROM avisos")
    assert avisador.lote(ahora).creados == 1
    avisador.en_base(lambda db: renovacion.desactivar_por_sistema(db, caso.cuenta, "cambio_cuota"))
    consultar(avisador.base, "DELETE FROM correos WHERE plantilla <> 'proximo_cargo'")
    _no_sale(avisador, "renovacion_desactivada", ahora, posicion=0)
    # Y en la pasada siguiente sale el que corresponde ahora.
    assert avisador.hora(ahora + HORA) == 1
    assert "no se renueva sola" in avisador.transporte.enviados[0].texto


def test_la_renovacion_se_activa_antes_de_que_salga(caso, avisador):
    avisador.configurar(dias_aviso=[7])
    actual = conceder(avisador.base, caso.cuenta, ahora=datetime.now(UTC) - 200 * DIA)
    ahora = avisos.debido_en(actual["fin"], 7) + HORA
    assert avisador.lote(ahora).creados == 1
    caso.activar()
    consultar(avisador.base, "DELETE FROM correos WHERE plantilla <> 'vencimiento'")
    _no_sale(avisador, "renovacion_activada", ahora, posicion=0)


def test_ya_tocaba_otro_mas_cercano(a):
    """El `worker` vuelve antes que la tarea: el atrasado no sale (SC-004)."""
    ahora = madrid(2028, 3, 7, 10)
    _no_sale(a, "atrasado", ahora)
    assert a.hora(ahora) == 1
    assert a.avisos()[-1]["dias"] == 3


def test_la_fecha_ya_ha_pasado(a):
    _no_sale(a, "atrasado", FIN + HORA)


def test_quitar_un_dia_de_los_ajustes_no_retira_lo_que_ya_estaba_en_la_cola(a):
    """FR-034."""
    a.configurar(dias_aviso=[1])
    assert a.enviar(AHORA).enviados == 1


# ── Reintentos y horario ─────────────────────────────────────────────────────────────────────


def test_se_comprueba_en_cada_intento(a):
    a.transporte.fallos = [ErrorTemporal("ConnectionRefusedError")]
    assert a.enviar(AHORA).reprogramados == 1
    conceder(a.base, a.socio["cuenta_id"], ahora=AHORA)
    _no_sale(a, "renovada", AHORA + correo.ESPERAS[0])


def test_fuera_del_horario_espera_sin_gastar_un_intento(a):
    noche = madrid(2028, 3, 3, 21)
    r = a.enviar(noche)
    assert (r.enviados, r.aplazados) == (0, 1)
    [fila] = a.filas("SELECT estado, intentos, disponible_en, reclamado_hasta FROM correos")
    assert (fila["estado"], fila["intentos"], fila["reclamado_hasta"]) == ("pendiente", 0, None)
    assert fila["disponible_en"] == madrid(2028, 3, 4, 9)
    assert a.enviar(madrid(2028, 3, 4, 8, 59)).total == 0
    assert a.enviar(madrid(2028, 3, 4, 9)).enviados == 1


def test_un_reintento_tampoco_sale_de_noche(a):
    a.transporte.fallos = [ErrorTemporal("ConnectionRefusedError")]
    tarde = madrid(2028, 3, 3, 20, 59)
    assert a.enviar(tarde).reprogramados == 1
    assert a.enviar(tarde + correo.ESPERAS[0]).aplazados == 1
    assert a.filas("SELECT intentos FROM correos") == [{"intentos": 1}]
    assert a.enviar(madrid(2028, 3, 4, 9)).enviados == 1


def test_un_correo_sin_aviso_no_cambia(avisador):
    """Los de la cuenta (013) salen a cualquier hora y no se comprueban."""
    avisador.en_base(
        lambda db: correo.encolar(
            db, "ana@example.test", "prueba", {"fecha": "2028-03-03T03:00:00+00:00"}
        )
    )
    assert avisador.enviar(madrid(2028, 3, 3, 3)).enviados == 1


def test_un_lote_con_varios_no_mezcla_situaciones(a):
    """Dos personas en el mismo lote: una ha renovado y la otra no."""
    luis = socio_vigente(a.base, correo="luis@example.test", ahora=INICIO)
    a.lote(AHORA)
    conceder(a.base, a.socio["cuenta_id"], ahora=AHORA)
    r = a.enviar(AHORA)
    assert (r.enviados, r.omitidos) == (1, 1)
    assert a.transporte.enviados[0].destinatario == "luis@example.test"
    assert {(x["cuenta_id"], x["estado"]) for x in a.avisos()} == {
        (a.socio["cuenta_id"], "omitido"),
        (luis["cuenta_id"], "enviado"),
    }
