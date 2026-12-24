"""Feature 024 · US7: solo a quien procede, comprobado justo antes de cada correo (T019)."""

import pytest

from app.services import audiencias
from app.services.audiencias import Audiencia
from tests.conftest import (
    PASSWORD_CUENTA,
    consultar,
    crear_cliente,
    crear_cuenta,
    entrar_cuenta,
    escribir_cuenta,
)
from tests.corredores import en_sesion
from tests.oficina import (
    MEDIODIA,
    Cartero,
    alta,
    caducar,
    confirmar,
    hacer_socio,
    muchas,
    panel,
    permitir_informacion,
    persona,
    plan,
    ver,
)

DEJA_DE_CUMPLIR = {
    "sin_consentimiento": "UPDATE cuentas SET acepta_comunicaciones = false WHERE id = :c",
    "sin_verificar": "UPDATE cuentas SET correo_verificado_en = NULL WHERE id = :c",
    "cuenta_no_activa": "UPDATE cuentas SET estado = 'suspendida', suspendida_en = now() "
    "WHERE id = :c",
}


@pytest.fixture
def c(base_con_admin):
    with panel(base_con_admin) as cliente:
        yield cliente


@pytest.fixture
def cartero(base_con_admin):
    x = Cartero(base_con_admin, correo_max_por_minuto=1)
    yield x
    x.cerrar()


def _omitidos(c, e) -> dict[str, int]:
    return {o["motivo"]: o["cuantos"] for o in ver(c, e)["omitidos"]}


def _siguiente(cartero: Cartero) -> int:
    cartero.pasar(minutes=2)
    return cartero.repartir()


# ── Mientras espera su turno (FR-025, SC-007) ────────────────────────────────────────────────


@pytest.mark.parametrize("motivo", [*DEJA_DE_CUMPLIR, "fuera_de_audiencia"])
def test_quien_deja_de_cumplir_no_lo_recibe(c, base_con_admin, cartero, motivo):
    persona(base_con_admin, "ana@example.test")
    bea = persona(base_con_admin, "bea@example.test")
    persona(base_con_admin, "cris@example.test")
    e = confirmar(c, alta(c)).json()
    assert cartero.repartir() == 1
    if motivo == "fuera_de_audiencia":
        caducar(base_con_admin, bea)
    else:
        consultar(base_con_admin, DEJA_DE_CUMPLIR[motivo], c=bea)
    # Su turno se omite y pasa al siguiente en la misma vuelta.
    assert _siguiente(cartero) == 1
    assert cartero.quienes() == ["ana@example.test", "cris@example.test"]
    f = ver(c, e)
    assert (f["estado"], _omitidos(c, e)) == ("enviado", {motivo: 1})
    assert f["cifras"]["destinatarios"] == 3


def test_cambiar_de_modalidad_tambien_cuenta(c, base_con_admin, cartero):
    persona(base_con_admin, "ana@example.test")
    bea = persona(base_con_admin, "bea@example.test")
    base_id, otra = plan(base_con_admin), plan(base_con_admin, "colaborador")
    e = confirmar(c, alta(c, audiencia="modalidad", plan_id=base_id)).json()
    assert cartero.repartir() == 1
    consultar(
        base_con_admin,
        "UPDATE anualidades SET plan_id = :p FROM socios s "
        "WHERE s.id = socio_id AND s.cuenta_id = :c",
        p=otra,
        c=bea,
    )
    assert _siguiente(cartero) == 0 and _omitidos(c, e) == {"fuera_de_audiencia": 1}


def test_la_informacion_no_mira_la_casilla_pero_si_la_cuota(c, base_con_admin, cartero):
    permitir_informacion(base_con_admin)
    persona(base_con_admin, "ana@example.test")
    bea = persona(base_con_admin, "bea@example.test")
    cris = persona(base_con_admin, "cris@example.test")
    e = confirmar(c, alta(c, categoria="informacion")).json()
    cartero.repartir()
    consultar(base_con_admin, DEJA_DE_CUMPLIR["sin_consentimiento"], c=bea)
    caducar(base_con_admin, cris)
    assert _siguiente(cartero) == 1 and _siguiente(cartero) == 0
    assert cartero.quienes() == ["ana@example.test", "bea@example.test"]
    assert _omitidos(c, e) == {"fuera_de_audiencia": 1}


def test_todos_los_que_se_dan_de_baja_antes_de_su_correo(c, base_con_admin):
    """SC-007, con la baja de verdad: la del enlace del correo."""
    from app.services import baja

    muchas(base_con_admin, 30)
    e = confirmar(c, alta(c)).json()
    x = Cartero(base_con_admin, correo_max_por_minuto=10)
    assert x.repartir() == 10
    pendientes = x.filas("SELECT cuenta_id FROM correos WHERE estado = 'pendiente' ORDER BY id")
    se_van = [i for (i,) in pendientes[::2]]
    for i in se_van:
        codigo = baja.codigo(x.ajustes, i)
        x.en_base(lambda db, k=codigo: baja.dar(db, x.ajustes, k))
    _siguiente(x)
    direcciones = {
        f"p{n}@example.test"
        for (n,) in x.filas(
            "SELECT substr(correo, 2, position('@' in correo) - 2)::int FROM cuentas "
            "WHERE NOT acepta_comunicaciones"
        )
    }
    assert len(direcciones) == 10 and not direcciones & set(x.quienes())
    assert len(set(x.quienes())) == 20 and _omitidos(c, e) == {"sin_consentimiento": 10}
    x.cerrar()


# ── La dirección y el nombre de ese momento (FR-025) ─────────────────────────────────────────


def test_llega_a_la_direccion_de_ese_momento(c, base_con_admin, cartero):
    persona(base_con_admin, "ana@example.test")
    bea = persona(base_con_admin, "bea@example.test", nombre="Bea")
    confirmar(c, alta(c))
    cartero.repartir()
    consultar(
        base_con_admin,
        "UPDATE cuentas SET correo = 'nueva@example.test', nombre = 'Beatriz' WHERE id = :c",
        c=bea,
    )
    assert _siguiente(cartero) == 1
    assert cartero.enviados[-1].destinatario == "nueva@example.test"
    assert "Hola, Beatriz:" in cartero.enviados[-1].texto


# ── La baja de la web ────────────────────────────────────────────────────────────────────────


def test_darse_de_baja_de_la_web_a_medio_envio(c, base_con_admin, cartero):
    """Lo que esperaba se omite con su motivo, y su dirección no queda en la cola."""
    persona(base_con_admin, "ana@example.test")
    bea = crear_cuenta(base_con_admin, "bea@example.test")
    hacer_socio(base_con_admin, bea)
    consultar(
        base_con_admin,
        "UPDATE cuentas SET acepta_comunicaciones = true, acepta_comunicaciones_en = now(),"
        " correo_verificado_en = now() WHERE id = :c",
        c=bea,
    )
    e = confirmar(c, alta(c)).json()
    assert cartero.repartir() == 1
    with crear_cliente(base_con_admin, ip="203.0.113.77") as suya:
        assert entrar_cuenta(suya, "bea@example.test").status_code == 200
        r = escribir_cuenta(suya, "POST", "/api/area/yo/baja", json={"password": PASSWORD_CUENTA})
        assert r.status_code < 300, r.text
    assert _omitidos(c, e) == {"cuenta_no_activa": 1}
    assert _siguiente(cartero) == 0
    f = ver(c, e)
    assert (f["estado"], f["cifras"]["enviados"], f["cifras"]["omitidos"]) == ("enviado", 1, 1)
    assert cartero.filas("SELECT count(*) FROM correos WHERE destinatario LIKE '%bea%'") == [(0,)]


# ── Una sola regla (SC-003) ──────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("categoria", "grupo"),
    [
        ("novedades", "socios"),
        ("novedades", "modalidad"),
        ("novedades", "antiguos"),
        ("novedades", "cuentas"),
        ("informacion", "socios"),
        ("informacion", "modalidad"),
    ],
)
def test_lo_contado_lo_generado_y_lo_entregado_coinciden(c, base_con_admin, categoria, grupo):
    """Con todas las combinaciones de cuenta, correo, membresía, modalidad y casilla."""
    permitir_informacion(base_con_admin)
    n = 0
    for estado in ("activa", "suspendida"):
        for verificada in (True, False):
            for acepta in (True, False):
                for membresia, modalidad in (
                    (None, "base"),
                    ("activa", "base"),
                    ("activa", "colaborador"),
                    ("caducada", "base"),
                    ("suspendida", "base"),
                ):
                    n += 1
                    persona(
                        base_con_admin,
                        f"p{n}@example.test",
                        membresia,
                        modalidad=modalidad,
                        acepta=acepta,
                        verificada=verificada,
                        estado=estado,
                    )
    plan_id = plan(base_con_admin, "colaborador") if grupo == "modalidad" else None
    e = alta(c, categoria=categoria, audiencia=grupo, plan_id=plan_id)
    a = Audiencia(categoria, grupo, plan_id)
    contados = en_sesion(base_con_admin, lambda db: audiencias.contar(db, a, MEDIODIA))
    assert confirmar(c, e).status_code == 200
    x = Cartero(base_con_admin)
    x.repartir()
    cifras = ver(c, e)["cifras"]
    assert contados.destinatarios > 0
    assert contados.destinatarios == cifras["destinatarios"] == cifras["enviados"]
    assert len(set(x.quienes())) == len(x.quienes()) == contados.destinatarios
    x.cerrar()
