"""Feature 024 · US2, US3 y US10: contar, confirmar, programar y echarse atrás (T015)."""

from datetime import datetime, timedelta

import pytest

from app.core.config import Settings
from app.services import audiencias, envios
from app.services.audiencias import Audiencia
from app.services.fechas import MADRID, a_iso, hora_peninsular
from app.services.membresia import DatoInvalido, ahora_utc
from tests.avisador import madrid
from tests.conftest import consultar, correos_encolados
from tests.corredores import en_sesion
from tests.oficina import (
    acciones,
    alta,
    cambiar,
    confirmar,
    hacer,
    panel,
    permitir_informacion,
    persona,
    recuento,
    ver,
)


@pytest.fixture
def base(base_con_admin):
    persona(base_con_admin, "ana@example.test")
    persona(base_con_admin, "bea@example.test")
    persona(base_con_admin, "sin@example.test", acepta=False)
    return base_con_admin


@pytest.fixture
def c(base):
    with panel(base) as cliente:
        yield cliente


MANANA = hora_peninsular(ahora_utc() + timedelta(days=1))


# ── El recuento (FR-012, FR-020) ─────────────────────────────────────────────────────────────


def test_a_cuantas_personas_y_cuantas_no(c):
    r = recuento(c).json()
    assert r["destinatarios"] == 2
    assert r["excluidos"] == [{"motivo": "sin_consentimiento", "cuantos": 1}]
    assert recuento(c, categoria="informacion").json()["destinatarios"] == 3
    assert recuento(c, audiencia="antiguos").json()["destinatarios"] == 0


@pytest.mark.parametrize(
    ("filtros", "error"),
    [
        ({"audiencia": "modalidad"}, envios.SIN_MODALIDAD),
        ({"audiencia": "modalidad", "plan_id": 99}, envios.SIN_MODALIDAD),
        ({"plan_id": 1}, envios.SOBRA_MODALIDAD),
        ({"categoria": "informacion", "audiencia": "cuentas"}, envios.SOLO_A_SOCIOS),
        ({"cuando": "2020-01-01T10:00"}, envios.FECHA_PASADA),
        ({"cuando": "2099-01-01T10:00"}, envios.FECHA_LEJANA),
        ({"cuando": "mañana"}, "Revisa el campo «fecha y hora»."),
        ({"cuando": "2030-01-01T10:00Z"}, "Revisa el campo «fecha y hora»."),
        ({"categoria": "x"}, "Revisa el campo «tipo de envío»."),
        ({"audiencia": "x"}, "Revisa el campo «destinatarios»."),
    ],
)
def test_un_recuento_que_no_se_puede_pedir(c, filtros, error):
    r = recuento(c, **filtros)
    assert (r.status_code, r.json()["error"]) == (400, error)


AHORA = madrid(2027, 6, 15, 12)


def prever(base: str, a: Audiencia, cuando=None, ahora=AHORA, por_minuto: int = 30):
    s = Settings(database_url=base, correo_max_por_minuto=por_minuto)
    return en_sesion(base, lambda db: envios.prever(db, s, a, cuando, ahora))


@pytest.mark.parametrize(
    ("ahora", "cuando", "sale", "espera"),
    [
        (madrid(2027, 6, 15, 9), None, madrid(2027, 6, 15, 9), False),
        (madrid(2027, 6, 15, 20, 59), None, madrid(2027, 6, 15, 20, 59), False),
        (madrid(2027, 6, 15, 21), None, madrid(2027, 6, 16, 9), True),
        (madrid(2027, 6, 15, 23), None, madrid(2027, 6, 16, 9), True),
        (madrid(2027, 6, 15, 0), None, madrid(2027, 6, 15, 9), True),
        (madrid(2027, 6, 15, 8, 59), None, madrid(2027, 6, 15, 9), True),
        (AHORA, madrid(2027, 6, 16, 10), madrid(2027, 6, 16, 10), False),
        (AHORA, madrid(2027, 6, 16, 22), madrid(2027, 6, 17, 9), True),
        # Los cambios de hora: las 9:00 son siempre las peninsulares.
        (AHORA, madrid(2027, 10, 30, 23), madrid(2027, 10, 31, 9), True),
        (AHORA, madrid(2028, 3, 25, 23), madrid(2028, 3, 26, 9), True),
    ],
)
def test_cuando_empezaria_a_salir(base, ahora, cuando, sale, espera):
    a = Audiencia("novedades", "socios")
    p = prever(base, a, cuando, ahora)
    assert (p.sale_en, p.espera) == (sale, espera)


@pytest.mark.parametrize(
    ("ahora", "cuando", "por_minuto", "sigue"),
    [
        # Son dos personas: a una por minuto hacen falta dos minutos.
        (madrid(2027, 6, 15, 20, 58), None, 1, None),
        (madrid(2027, 6, 15, 20, 59), None, 1, madrid(2027, 6, 16, 9)),
        (madrid(2027, 6, 15, 20, 59), None, 2, None),
        (AHORA, madrid(2027, 6, 20, 20, 59), 1, madrid(2027, 6, 21, 9)),
        # Si ya espera al horario, cuenta desde las 9:00.
        (madrid(2027, 6, 15, 23), None, 1, None),
        # La víspera del cambio de hora: las 9:00 siguientes son las peninsulares.
        (AHORA, madrid(2027, 10, 30, 20, 59), 1, madrid(2027, 10, 31, 9)),
    ],
)
def test_avisa_si_no_salen_todos_antes_de_las_nueve_de_la_noche(
    base, ahora, cuando, por_minuto, sigue
):
    """FR-020 (P44): se dice antes de confirmar, no cuando ya han salido la mitad."""
    a = Audiencia("novedades", "socios")
    assert prever(base, a, cuando, ahora, por_minuto).sigue_en == sigue


def test_el_panel_recibe_cuando_seguiria(base):
    dia = MANANA[:10]
    with panel(base, correo_max_por_minuto=1) as c:
        r = recuento(c, cuando=f"{dia}T20:59").json()
        assert hora_peninsular(datetime.fromisoformat(r["sigue_en"]))[11:] == "09:00"
        assert r["sale_en"] < r["sigue_en"]
        assert recuento(c, cuando=f"{dia}T12:00").json()["sigue_en"] is None


def test_un_ano_justo_vale_y_un_minuto_mas_no(base):
    a = Audiencia("novedades", "socios")
    limite = madrid(2028, 6, 15, 12)
    assert prever(base, a, limite).sale_en == limite
    with pytest.raises(DatoInvalido, match="un año"):
        prever(base, a, limite + timedelta(minutes=1))
    with pytest.raises(DatoInvalido, match="posterior"):
        prever(base, a, AHORA)


# ── Confirmar (FR-013, FR-014) ───────────────────────────────────────────────────────────────


def test_enviar_lo_deja_programado_para_ahora_mismo(c, base):
    antes = ahora_utc()
    r = confirmar(c, alta(c))
    e = r.json()
    assert r.status_code == 200 and (e["estado"], e["version"]) == ("programado", 2)
    [(para,)] = consultar(base, "SELECT programado_para FROM envios")
    assert antes <= para <= ahora_utc()
    # Todavía no ha salido nada: lo hace el servicio de correo (R3).
    assert correos_encolados(base) == []
    actor, accion, datos = acciones(base)[-1]
    assert (actor, accion) == ("administrador", "envio.programado")
    assert datos == {"para": e["programado_para"], "destinatarios": 2}


@pytest.mark.parametrize("accion", ["enviar", "programar"])
def test_hay_que_confirmar_el_numero(c, accion):
    e = alta(c)
    extra = {"cuando": MANANA} if accion == "programar" else {}
    for malo in ({}, {"destinatarios": None}, {"destinatarios": "2"}, {"destinatarios": -1}):
        r = hacer(c, e, accion, **malo, **extra)
        assert r.status_code == 400 and "«número de destinatarios»" in r.json()["error"]
    r = hacer(c, e, accion, destinatarios=3, **extra)
    assert r.status_code == 409 and "ahora lo recibirían 2 personas" in r.json()["error"]
    assert ver(c, e) == e
    assert hacer(c, e, accion, destinatarios=2, **extra).status_code == 200


def test_una_sola_persona_en_singular(c, base):
    consultar(base, "UPDATE cuentas SET acepta_comunicaciones = (correo = 'ana@example.test')")
    r = hacer(c, alta(c), "enviar", destinatarios=2)
    assert "ahora lo recibiría 1 persona." in r.json()["error"]


@pytest.mark.parametrize("visto", [0, 5])
def test_a_nadie_no_se_envia(c, visto):
    r = hacer(c, alta(c, audiencia="antiguos"), "enviar", destinatarios=visto)
    assert (r.status_code, r.json()["error"]) == (409, envios.NADIE)


def test_sin_texto_no_se_envia(c):
    e = alta(c, cuerpo="")
    for accion, extra in (("enviar", {}), ("programar", {"cuando": MANANA})):
        r = hacer(c, e, accion, destinatarios=2, **extra)
        assert (r.status_code, r.json()["error"]) == (409, "Escribe el texto.")


def test_con_una_version_anticuada_no_se_envia(c):
    e = alta(c)
    cambiar(c, e, asunto="Otro asunto")
    r = hacer(c, e, "enviar", destinatarios=2)
    assert r.status_code == 409 and "Otra persona" in r.json()["error"]


# ── Programar (FR-016 a FR-018) ──────────────────────────────────────────────────────────────


def test_programar_en_hora_peninsular(c):
    manana = ahora_utc().astimezone(MADRID) + timedelta(days=30)
    dia = manana.date()
    r = confirmar(c, alta(c), "programar", cuando=f"{dia}T10:30")
    esperado = madrid(dia.year, dia.month, dia.day, 10, 30)
    assert r.json()["programado_para"] == a_iso(esperado) == r.json()["sale_en"]


@pytest.mark.parametrize(
    ("cuando", "error"),
    [
        ("2020-01-01T10:00", envios.FECHA_PASADA),
        ("2099-01-01T10:00", envios.FECHA_LEJANA),
        ("2030-13-01T10:00", "Revisa el campo «fecha y hora»."),
        ("0027-01-01T10:00", "Revisa el campo «fecha y hora»."),
        ("", "Revisa el campo «fecha y hora»."),
        (None, "Revisa el campo «fecha y hora»."),
    ],
)
def test_una_fecha_que_no_vale(c, cuando, error):
    e = alta(c)
    r = hacer(c, e, "programar", destinatarios=2, cuando=cuando)
    assert (r.status_code, r.json()["error"]) == (400, error)
    assert ver(c, e) == e


def test_volver_a_borrador_editar_y_programar_otra_vez(c, base):
    e = confirmar(c, alta(c), "programar", cuando=MANANA).json()
    r = hacer(c, e, "borrador")
    e = r.json()
    assert (e["estado"], e["programado_para"], e["sale_en"]) == ("borrador", None, None)
    e = cambiar(c, e, asunto="Corregido").json()
    assert confirmar(c, e).json()["estado"] == "programado"
    assert [a[1] for a in acciones(base)] == [
        "envio.creado",
        "envio.programado",
        "envio.devuelto",
        "envio.editado",
        "envio.programado",
    ]


def test_cancelar_es_definitivo(c, base):
    e = confirmar(c, alta(c)).json()
    e = hacer(c, e, "cancelar").json()
    assert e["estado"] == "cancelado" and e["terminado_en"]
    for accion in ("borrador", "cancelar", "detener", "reintentar"):
        r = hacer(c, e, accion)
        assert r.status_code == 409 and "«Cancelado»" in r.json()["error"], accion
    assert acciones(base)[-1] == ("administrador", "envio.cancelado", {})


def test_un_borrador_no_se_cancela_ni_se_detiene(c):
    e = alta(c)
    for accion in ("borrador", "cancelar", "detener", "reintentar"):
        r = hacer(c, e, accion)
        assert r.status_code == 409 and "«Borrador»" in r.json()["error"], accion


# ── La información a los socios (US10, FR-010) ───────────────────────────────────────────────


def test_apagada_se_redacta_pero_no_se_envia(c, base):
    e = alta(c, categoria="informacion")
    assert e["falta"] == [envios.LA_AUTORIZACION.texto]
    r = hacer(c, e, "enviar", destinatarios=3)
    assert r.status_code == 409 and "«Ajustes del área»" in r.json()["error"]
    r = hacer(c, e, "programar", destinatarios=3, cuando=MANANA)
    assert (r.status_code, r.json()["error"]) == (409, envios.LA_AUTORIZACION.texto)
    permitir_informacion(base)
    assert ver(c, e)["falta"] == []
    assert hacer(c, e, "enviar", destinatarios=3).status_code == 200


def test_dice_todo_lo_que_falta(c):
    e = alta(c, categoria="informacion", cuerpo="")
    assert e["falta"] == [envios.EL_TEXTO.texto, envios.LA_AUTORIZACION.texto]
    r = hacer(c, e, "enviar", destinatarios=3)
    assert r.json()["error"] == " ".join(e["falta"])


def test_el_numero_que_se_confirma_es_el_de_la_regla(base):
    """SC-003: el recuento del panel y el de `audiencias` son el mismo."""
    a, ahora = Audiencia("novedades", "cuentas"), ahora_utc()
    visto = prever(base, a, None, ahora).recuento
    assert visto == en_sesion(base, lambda db: audiencias.contar(db, a, ahora))
