"""Feature 017 · US1: recordatorios con renovación manual (FR-001–FR-006, FR-010, FR-022; T014)."""

import io
import threading

import pytest

from app import cli
from app.models import Cuenta, Socio
from app.services import avisos, membresia
from tests.avisador import DIA, HORA, madrid
from tests.conftest import (
    conceder,
    consultar,
    crear_admin,
    crear_cuenta,
    pago_pendiente,
    socio_vigente,
)

# La anualidad termina el 10 de marzo de 2028 a las 18:30 peninsulares.
INICIO = madrid(2027, 3, 10, 18, 30)
FIN = madrid(2028, 3, 10, 18, 30)


@pytest.fixture
def a(avisador):
    avisador.socio = socio_vigente(avisador.base, ahora=INICIO)
    assert avisador.socio["fin"] == FIN
    return avisador


def test_tres_recordatorios_cada_uno_en_su_dia(a):
    """SC-001, hasta el fin: hora a hora desde 31 días antes."""
    salidas = a.recorrer(FIN - 31 * DIA, FIN - HORA)
    assert [momento for momento, _ in salidas] == [
        madrid(2028, 2, 9, 9, 30),
        madrid(2028, 3, 3, 9, 30),
        madrid(2028, 3, 9, 9, 30),
    ]
    assert {asunto for _, asunto in salidas} == {"Tu cuota de socio termina el 10/03/2028"}
    assert a.resumen() == [("vencimiento", d, "enviado", None) for d in (30, 7, 1)]
    assert {m.destinatario for m in a.transporte.enviados} == {"ana@example.test"}
    assert [x["debido_en"] for x in a.avisos()] == [
        madrid(2028, 2, 9, 9),
        madrid(2028, 3, 3, 9),
        madrid(2028, 3, 9, 9),
    ]


def test_veinte_ejecuciones_seguidas_no_repiten(a):
    ahora = madrid(2028, 3, 3, 12)
    assert sum(a.lote(ahora).creados for _ in range(20)) == 1
    assert len([x for x in a.avisos() if x["estado"] == "pendiente"]) == 1


def test_diez_pares_a_la_vez_no_repiten(a):
    """SC-002: la garantía es de la base, no del proceso."""
    a.configurar(dias_aviso=[7])
    for n in range(9):
        socio_vigente(a.base, correo=f"socio{n}@example.test", ahora=INICIO)
    ahora = madrid(2028, 3, 3, 12)
    creados, errores = [], []
    for _ in range(10):
        salida = threading.Barrier(2)

        def pasada(salida=salida):
            salida.wait()
            r = a.lote(ahora)
            creados.append(r.creados)
            errores.append(r.errores)

        hilos = [threading.Thread(target=pasada) for _ in range(2)]
        for h in hilos:
            h.start()
        for h in hilos:
            h.join()
    assert (sum(creados), sum(errores)) == (10, 0)
    assert a.enviar(ahora).enviados == 10
    assert len({m.destinatario for m in a.transporte.enviados}) == 10


@pytest.mark.parametrize("hora", [0, 7, 8, 21, 22])
def test_fuera_del_horario_no_se_crea_nada(a, hora):
    r = a.lote(madrid(2028, 3, 3, hora, 59 if hora == 8 else 0))
    assert (r.revisados, r.creados) == (0, 0)
    assert a.hora(madrid(2028, 3, 4, 9)) == 1


@pytest.mark.parametrize("origen", ["manual", "cortesia"])
def test_las_registradas_por_la_asociacion_avisan_igual(avisador, origen):
    crear_admin(avisador.base)
    socio_vigente(avisador.base, origen=origen, ahora=INICIO)
    assert avisador.hora(madrid(2028, 3, 3, 12)) == 1


@pytest.mark.parametrize(
    ("sql", "motivo"),
    [
        ("UPDATE socios SET suspendido_en = now(), motivo_suspension = 'Prueba'", "socio"),
        ("UPDATE cuentas SET estado = 'suspendida', suspendida_en = now()", "suspendida"),
        ("UPDATE cuentas SET estado = 'baja', baja_en = now()", "baja"),
    ],
)
def test_a_quien_no_se_le_avisa(a, sql, motivo):
    consultar(a.base, sql)
    for dia in (3, 9, 12):
        assert a.lote(madrid(2028, 3, dia, 12)).creados == 0, motivo
    assert a.avisos() == []


def test_reactivado_recibe_el_mas_cercano_de_los_que_tocaban(a):
    consultar(a.base, "UPDATE socios SET suspendido_en = now(), motivo_suspension = 'Prueba'")
    a.recorrer(FIN - 31 * DIA, FIN - 6 * DIA)
    consultar(a.base, "UPDATE socios SET suspendido_en = NULL, motivo_suspension = NULL")
    assert a.hora(madrid(2028, 3, 5, 12)) == 1
    assert [x for x in a.resumen() if x[2] == "enviado"] == [("vencimiento", 7, "enviado", None)]
    assert "10/03/2028" in a.transporte.enviados[0].asunto


@pytest.mark.parametrize("estado", ["pagado", "reembolsado"])
def test_con_un_pago_en_revision_no_se_avisa(a, estado):
    """Ha pagado aunque falte la anualidad (015). Uno ya devuelto no cuenta."""
    extra = {"cobrado_centimos": 2000, "pagado_en": INICIO, "stripe_payment_intent_id": "pi_x"}
    if estado == "reembolsado":
        extra["reembolsado_centimos"] = 2000
    pago_pendiente(a.base, a.socio["cuenta_id"], estado=estado, **extra)
    creados = a.lote(madrid(2028, 3, 3, 12)).creados
    assert creados == (0 if estado == "pagado" else 1)


def test_un_pago_en_revision_ya_resuelto_vuelve_a_avisar(a):
    pago, _ = pago_pendiente(
        a.base,
        a.socio["cuenta_id"],
        estado="pagado",
        cobrado_centimos=2000,
        pagado_en=INICIO,
        stripe_payment_intent_id="pi_x",
    )
    consultar(
        a.base,
        "INSERT INTO incidencias_pago (pago_id, tipo, detalle) VALUES (:p, 'importe', 'x')",
        p=pago,
    )
    assert a.lote(madrid(2028, 3, 3, 12)).creados == 0
    crear_admin(a.base)
    consultar(
        a.base,
        "UPDATE incidencias_pago SET estado = 'resuelta', resuelta_en = now(), "
        "nota_resolucion = 'Devuelto'",
    )
    assert a.lote(madrid(2028, 3, 3, 12)).creados == 1


def test_con_otro_anio_pagado_cuenta_el_ultimo_fin(a):
    """Renovación anticipada: nada de la anterior; si la nueva se revoca, vuelve a contar."""
    nueva = conceder(a.base, a.socio["cuenta_id"], ahora=FIN - 60 * DIA)
    assert nueva["inicio"] == FIN
    assert a.recorrer(FIN - 31 * DIA, FIN + 2 * DIA) == []
    assert a.hora(avisos.debido_en(nueva["fin"], 30)) == 1
    assert a.avisos()[0]["anualidad_id"] == nueva["anualidad_id"]


def test_si_se_revoca_la_renovacion_vuelve_a_contar_la_anterior(a):
    nueva = conceder(a.base, a.socio["cuenta_id"], ahora=FIN - 60 * DIA)
    assert a.lote(madrid(2028, 3, 3, 12)).creados == 0
    consultar(
        a.base,
        "UPDATE anualidades SET revocada_en = now(), motivo_revocacion = 'Prueba' WHERE id = :i",
        i=nueva["anualidad_id"],
    )
    assert a.hora(madrid(2028, 3, 3, 12)) == 1
    assert {x["anualidad_id"] for x in a.avisos()} == {a.socio["anualidad_id"]}


def test_fin_el_ultimo_dia_de_febrero(avisador):
    socio = socio_vigente(avisador.base, ahora=madrid(2028, 2, 29, 12))
    assert socio["fin"] == madrid(2029, 2, 28, 12)
    salidas = avisador.recorrer(socio["fin"] - 2 * DIA, socio["fin"] - HORA)
    assert [m for m, _ in salidas][-1] == madrid(2029, 2, 27, 9)


def test_con_el_cambio_de_hora_de_marzo_por_medio(avisador):
    """Del horario de invierno al de verano entre el aviso de 7 días y el fin."""
    avisador.configurar(dias_aviso=[7, 1])
    socio = socio_vigente(avisador.base, ahora=madrid(2027, 3, 30, 10))
    salidas = avisador.recorrer(madrid(2028, 3, 22, 0), socio["fin"] - HORA)
    assert [m for m, _ in salidas] == [madrid(2028, 3, 23, 9), madrid(2028, 3, 29, 9)]


def test_sin_dias_de_aviso_no_hay_recordatorios(a):
    a.configurar(dias_aviso=[])
    assert a.recorrer(FIN - 8 * DIA, FIN - HORA) == []


def test_un_fallo_con_un_socio_no_afecta_a_los_demas(a, monkeypatch):
    otro = socio_vigente(a.base, correo="luis@example.test", ahora=INICIO)
    original = avisos.situacion

    def falla(db, cuenta, ahora):
        if cuenta.id == a.socio["cuenta_id"]:
            raise RuntimeError("ana@example.test no se puede leer")
        return original(db, cuenta, ahora)

    monkeypatch.setattr(avisos, "situacion", falla)
    ahora = madrid(2028, 3, 3, 12)
    r = a.lote(ahora)
    assert (r.revisados, r.creados, r.errores, r.ultimo_error) == (2, 1, 1, "RuntimeError")
    assert {x["cuenta_id"] for x in a.avisos()} == {otro["cuenta_id"]}
    # En la pasada siguiente se recupera sin repetir el del otro.
    monkeypatch.setattr(avisos, "situacion", original)
    assert a.lote(ahora + HORA).creados == 1


def test_cuentas_sin_verificar_invitadas_y_sin_comunicaciones(avisador):
    """La asociación registró su dirección; no es una comunicación comercial (FR-015)."""
    sin_verificar = crear_cuenta(avisador.base, correo="b@example.test", verificada=False)
    invitada = crear_cuenta(avisador.base, correo="c@example.test", verificada=False)
    consultar(
        avisador.base,
        "UPDATE cuentas SET invitada_en = now(), condiciones_aceptadas_en = NULL, "
        "condiciones_version = NULL WHERE id = :i",
        i=invitada,
    )
    for cuenta in (sin_verificar, invitada):
        conceder(avisador.base, cuenta, ahora=INICIO)
    assert consultar(avisador.base, "SELECT DISTINCT acepta_comunicaciones FROM cuentas") == [
        (False,)
    ]
    assert avisador.hora(madrid(2028, 3, 3, 12)) == 2


# ── La orden ─────────────────────────────────────────────────────────────────────────────────


def _orden(a, ahora, monkeypatch, **ajustes) -> tuple[int, str]:
    monkeypatch.setattr(cli, "get_settings", lambda: a.ajustes.model_copy(update=ajustes))
    salida = io.StringIO()
    codigo = cli._procesar_avisos(a.engine, lambda t: print(t, file=salida), ahora)
    return codigo, salida.getvalue()


def test_la_orden_dice_cuantos_y_nada_mas(a, monkeypatch):
    codigo, texto = _orden(a, madrid(2028, 3, 3, 12), monkeypatch)
    assert codigo == 0
    assert texto == "Avisos: 1 revisados, 1 creados, 1 omitidos, 0 con error.\n"
    [p] = a.filas("SELECT * FROM procesos WHERE nombre = 'avisos'")
    assert p["ultimo_exito_en"] == p["ultimo_intento_en"] == madrid(2028, 3, 3, 12)
    assert p["detalle"] == {"revisados": 1, "creados": 1, "omitidos": 1, "errores": 0}


def test_de_noche_tambien_cuenta_como_ejecucion_correcta(a, monkeypatch):
    """Si no, la alerta del panel saltaría cada madrugada."""
    codigo, _ = _orden(a, madrid(2028, 3, 3, 4), monkeypatch)
    assert codigo == 0
    assert a.filas("SELECT ultimo_exito_en FROM procesos WHERE nombre = 'avisos'")


def test_con_el_area_apagada_no_hace_ni_registra_nada(a, monkeypatch):
    codigo, texto = _orden(a, madrid(2028, 3, 3, 12), monkeypatch, area_activa="no")
    assert codigo == 0 and "apagada" in texto
    assert a.avisos() == [] and a.filas("SELECT * FROM procesos") == []


def test_la_orden_esta_en_la_linea_de_ordenes(a, monkeypatch, capsys):
    monkeypatch.setattr(cli, "get_settings", lambda: a.ajustes)
    assert cli.main(["procesar-avisos"], database_url=a.base) == 0
    assert "revisados" in capsys.readouterr().out


def test_que_toca_no_cambia_nada(a):
    """Leer la situación no deja rastro: ni filas ni bloqueos."""
    with a.fabrica() as db:
        s = avisos.situacion(db, db.get_one(Cuenta, a.socio["cuenta_id"]), madrid(2028, 3, 3))
        assert (s.tipo, s.base) == ("vencimiento", FIN)
        assert s.membresia == membresia.estado(db, a.socio["cuenta_id"], madrid(2028, 3, 3))
        assert not db.dirty and not db.new
        assert db.query(Socio).count() == 1
