"""Feature 017 · US9: cobro fallido y cambios de la renovación, en el histórico (T038)."""

from datetime import UTC, datetime

import pytest

from app.services import renovacion
from tests.conftest import consultar


@pytest.fixture
def activa(caso, avisador):
    """Una renovación automática activa, con la confirmación del alta ya fuera."""
    avisador.caso = caso
    avisador.sub = caso.activar()
    consultar(avisador.base, "DELETE FROM avisos")
    consultar(avisador.base, "DELETE FROM correos")
    return avisador


def _ahora() -> datetime:
    return datetime.now(UTC)


def test_un_cobro_fallido_se_avisa_una_vez_por_factura(activa):
    factura = activa.caso.renovar(activa.sub, pagada=False)
    for _ in range(3):
        activa.caso.avisar_objeto("invoice.payment_failed", factura.id)
    [a] = activa.avisos()
    pago = activa.caso.pagos()[-1]
    assert (a["tipo"], a["clave"]) == ("cobro_fallido", f"pago-{pago['id']}-cobro_fallido")
    assert a["suscripcion_id"] == activa.caso.suscripcion()["id"]
    assert activa.enviar(_ahora()).enviados == 1
    [m] = activa.transporte.enviados
    assert "20,00 €" in m.texto and "/area-penasagra/membresia" in m.texto
    assert "stripe" not in m.texto.lower()
    assert activa.avisos()[0]["estado"] == "enviado"


def test_si_se_cobra_antes_de_salir_no_se_envia(activa):
    factura = activa.caso.renovar(activa.sub, pagada=False)
    activa.caso.pasarela.pagar_factura(factura.id)
    activa.caso.avisar_objeto("invoice.paid", factura.id)
    activa.enviar(_ahora())
    assert activa.resumen() == [
        ("cobro_fallido", None, "omitido", "cobro_resuelto"),
        ("renovacion", None, "enviado", None),
    ]
    assert [m.asunto for m in activa.transporte.enviados] == ["Hemos renovado tu cuota"]


def test_si_se_desactiva_antes_de_salir_solo_sale_la_desactivacion(activa):
    activa.caso.renovar(activa.sub, pagada=False)
    activa.en_base(
        lambda db: renovacion.desactivar_por_sistema(db, activa.caso.cuenta, "suspension")
    )
    activa.enviar(_ahora())
    assert activa.resumen() == [
        ("cobro_fallido", None, "omitido", "renovacion_desactivada"),
        ("renovacion_desactivada", None, "enviado", None),
    ]


def test_desactivar_y_volver_a_activar_son_avisos_distintos(activa):
    for modo in ("manual", "automatica", "manual"):
        assert activa.caso.cambiar(modo).status_code == 200
    activa.enviar(_ahora())
    assert [(a["tipo"], a["estado"]) for a in activa.avisos()] == [
        ("renovacion_desactivada", "enviado"),
        ("renovacion_activada", "enviado"),
        ("renovacion_desactivada", "enviado"),
    ]
    assert len({a["clave"] for a in activa.avisos()}) == 3
    asunto = "Has activado la renovación automática de tu cuota"
    [activada] = [m for m in activa.transporte.enviados if m.asunto == asunto]
    primera, _ = [m for m in activa.transporte.enviados if m.asunto != asunto]
    assert "Has desactivado la renovación automática" in primera.texto
    assert "se conserva" in primera.texto and "No se te hará ningún cargo más" in primera.texto
    assert "Hoy no se ha cobrado nada" in activada.texto


@pytest.mark.parametrize("motivo", ["suspension", "impago", "reembolso", "revocacion"])
def test_la_que_desactiva_el_sistema_dice_su_motivo(activa, motivo):
    from app.correo.plantillas import DESACTIVADA_POR

    activa.en_base(lambda db: renovacion.desactivar_por_sistema(db, activa.caso.cuenta, motivo))
    activa.enviar(_ahora())
    [m] = activa.transporte.enviados
    assert DESACTIVADA_POR[motivo] in m.texto


def test_a_una_cuenta_suspendida_no_se_le_escribe(activa):
    consultar(activa.base, "UPDATE cuentas SET estado = 'suspendida', suspendida_en = now()")
    activa.caso.renovar(activa.sub, pagada=False)
    assert activa.avisos() == [] and activa.caso.correos() == []


def test_suspendida_con_el_aviso_en_la_cola(activa):
    activa.caso.renovar(activa.sub, pagada=False)
    consultar(activa.base, "UPDATE cuentas SET estado = 'suspendida', suspendida_en = now()")
    activa.enviar(_ahora())
    assert activa.resumen() == [("cobro_fallido", None, "omitido", "cuenta_no_activa")]
    assert activa.transporte.enviados == []


def test_ya_no_se_usa_la_clave_de_la_cola(activa):
    """Dos garantías de unicidad podrían contradecirse al reintentar (research R2)."""
    activa.caso.renovar(activa.sub, pagada=False)
    assert activa.filas("SELECT 1 FROM correos WHERE clave_unica IS NOT NULL") == []
