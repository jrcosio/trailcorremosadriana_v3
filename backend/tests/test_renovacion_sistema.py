"""Feature 016 · US10: dejar de cobrar cuando cambia la situación (T048, P28, P29, R9–R11)."""

import pytest

from app.pagos.pasarela import PasarelaCaida
from app.services.fechas import a_iso
from tests.automatica import Caso
from tests.conftest import (
    PASSWORD_CUENTA,
    cliente_pagos,
    conceder,
    consultar,
    crear_admin,
    entrar,
    entrar_cuenta,
    escribir,
    escribir_cuenta,
)

BAJA = "/api/area/yo/baja"


@pytest.fixture
def admin(caso: Caso):
    crear_admin(caso.base)
    with cliente_pagos(caso.base, caso.pasarela, ip="203.0.113.80") as c:
        entrar(c)
        yield c


def _ficha(caso: Caso, admin) -> dict:
    r = admin.get(f"/api/admin/area/socios/{caso.socio()['id']}")
    assert r.status_code == 200, r.text
    return r.json()


def _suspender_membresia(caso: Caso, admin):
    socio = caso.socio()
    return escribir(
        admin,
        "POST",
        f"/api/admin/area/socios/{socio['id']}/suspender",
        json={"motivo": "Motivo de prueba", "version": socio["version"]},
    )


def _suspender_cuenta(caso: Caso, admin):
    [c] = caso.filas("SELECT version FROM cuentas")
    return escribir(
        admin,
        "POST",
        f"/api/admin/area/cuentas/{caso.cuenta}/suspender",
        json={"motivo": "Motivo de prueba", "version": c["version"]},
    )


def _revocar(caso: Caso, admin):
    return escribir(
        admin,
        "POST",
        f"/api/admin/area/anualidades/{caso.anualidades()[-1]['id']}/revocar",
        json={"motivo": "Motivo de prueba"},
    )


def _cambiar_cuota(caso: Caso, admin, importe: int | None = 2500, **campos):
    if importe is None:  # solo se puede quitar el importe quitando también sus precios
        campos = {"stripe_price_unico": None, "stripe_price_recurrente": None, **campos}
    else:
        caso.pasarela.precio("price_nuevo", importe)
        caso.pasarela.precio_anual("price_nuevoanual", importe)
        campos = {
            "stripe_price_unico": "price_nuevo",
            "stripe_price_recurrente": "price_nuevoanual",
            **campos,
        }
    [p] = caso.filas("SELECT id, version FROM planes_socio WHERE codigo = 'base'")
    return escribir(
        admin,
        "PATCH",
        f"/api/admin/area/planes/{p['id']}",
        json={"importe_centimos": importe, "version": p["version"], **campos},
    )


@pytest.mark.parametrize(
    ("accion", "motivo", "avisa"),
    [
        (_suspender_membresia, "suspension", True),
        (_suspender_cuenta, "cuenta_suspendida", False),  # la cuenta ya no está activa
        (_revocar, "revocacion", True),
        (_cambiar_cuota, "cambio_cuota", True),
    ],
)
def test_ningun_cargo_futuro(caso: Caso, admin, accion, motivo, avisa):
    sus = caso.activar()
    r = accion(caso, admin)
    assert r.status_code == 200, r.text
    # Se cancela en Stripe, no al final del periodo: no puede reanudarse desde el portal (R9).
    assert caso.pasarela.suscripciones[sus].cancelada
    s = caso.suscripcion()
    assert (s["situacion"], s["motivo_fin"], s["cancelacion_pendiente"]) == (
        "terminada",
        motivo,
        False,
    )
    assert caso.socio()["renovacion"] == "manual"
    plantillas = caso.correos()[1:]
    esperada = "cuota_cambiada" if motivo == "cambio_cuota" else "renovacion_cancelada"
    assert plantillas == ([esperada] if avisa else [])
    [fila] = caso.auditoria("renovacion.desactivada")
    assert (fila["actor_tipo"], fila["datos"]["causa"]) == ("sistema", motivo)
    # Lo pagado se conserva, salvo lo que se revoca.
    assert [a["revocada_en"] is None for a in caso.anualidades()] == [motivo != "revocacion"]


@pytest.mark.parametrize("accion", [_suspender_membresia, _suspender_cuenta, _revocar])
def test_si_stripe_falla_la_accion_se_hace_y_queda_pendiente(caso: Caso, admin, accion):
    sus = caso.activar()
    caso.pasarela.fallar("cancelar_suscripcion", PasarelaCaida("sin respuesta"))
    assert accion(caso, admin).status_code == 200
    s = caso.suscripcion()
    assert s["cancelacion_pendiente"] is True and "sin respuesta" in s["ultimo_error"]
    assert _ficha(caso, admin)["suscripcion"]["cancelacion_pendiente"] is True
    assert not caso.pasarela.suscripciones[sus].cancelada
    # El siguiente aviso de cualquier cosa lo completa (FR-038).
    caso.avisar_objeto("customer.subscription.updated", sus)
    assert caso.pasarela.suscripciones[sus].cancelada
    s = caso.suscripcion()
    assert (s["cancelacion_pendiente"], s["ultimo_error"]) == (False, None)
    assert _ficha(caso, admin)["suscripcion"]["cancelacion_pendiente"] is False
    assert len(caso.auditoria("renovacion.cancelada_en_stripe")) == 1


def test_reactivar_no_vuelve_a_activar_la_renovacion(caso: Caso, admin):
    caso.activar()
    _suspender_membresia(caso, admin)
    socio = caso.socio()
    r = escribir(
        admin,
        "POST",
        f"/api/admin/area/socios/{socio['id']}/reactivar",
        json={"motivo": "Motivo de prueba", "version": socio["version"]},
    )
    assert r.status_code == 200, r.text
    bloque = caso.bloque()
    assert (bloque["estado"], bloque["motivo"]) == ("desactivada", "suspension")
    # Tampoco puede reanudarla la persona: tiene que contratar y aceptar de nuevo (FR-036).
    assert "reanudar" not in bloque["acciones"]
    assert caso.cambiar("automatica", bloque["version"]).status_code == 409


def test_suspender_tambien_termina_la_que_ya_habia_detenido_la_persona(caso: Caso, admin):
    sus = caso.activar()
    caso.cambiar("manual")
    _suspender_membresia(caso, admin)
    assert caso.pasarela.suscripciones[sus].cancelada
    assert caso.suscripcion()["motivo_fin"] == "suspension"
    # Ya sabía que no se renovaría: no recibe otro correo.
    assert caso.correos() == ["cuota_alta", "renovacion_cancelada"]


def test_revocar_una_anualidad_pasada_no_toca_la_renovacion(caso: Caso, admin):
    sus = caso.activar()
    caso.renovar(sus)
    consultar(
        caso.base,
        "UPDATE anualidades SET inicio = inicio - interval '3 years', "
        "fin = fin - interval '3 years' WHERE id = (SELECT min(id) FROM anualidades)",
    )
    vieja = caso.anualidades()[0]
    r = escribir(
        admin,
        "POST",
        f"/api/admin/area/anualidades/{vieja['id']}/revocar",
        json={"motivo": "Motivo de prueba"},
    )
    assert r.status_code == 200
    assert caso.suscripcion()["situacion"] == "vigente"


# ── La cuota (P29, FR-035) ───────────────────────────────────────────────────────────────


def test_el_editor_dice_a_cuantos_afecta(caso: Caso, admin):
    caso.activar()
    planes = admin.get("/api/admin/area/planes").json()["planes"]
    assert [p["renovaciones_activas"] for p in planes] == [1, 0]
    r = _cambiar_cuota(caso, admin)
    assert r.json()["renovaciones_activas"] == 0


def test_el_correo_dice_la_cuota_nueva_y_hasta_cuando_es_socio(caso: Caso, admin):
    caso.activar()
    _cambiar_cuota(caso, admin)
    [correo] = caso.filas("SELECT * FROM correos WHERE plantilla = 'cuota_cambiada'")
    datos = correo["datos"]
    assert (datos["importe_anterior_centimos"], datos["importe_centimos"]) == (2000, 2500)
    assert datos["hasta"] == a_iso(caso.anualidades()[0]["fin"])
    assert datos["membresia"].endswith("/area-penasagra/membresia")
    bloque = caso.bloque()
    assert (bloque["estado"], bloque["motivo"]) == ("desactivada", "cambio_cuota")
    # Y renueva como la primera vez: contratando y aceptando el importe nuevo.
    assert caso.contratar().status_code == 201
    assert caso.suscripciones()[-1]["importe_centimos"] == 2500


@pytest.mark.parametrize("campos", [{"nombre": "Base nueva"}, {"visible": False}])
def test_otros_cambios_del_plan_no_afectan(caso: Caso, admin, campos):
    sus = caso.activar()
    [p] = caso.filas("SELECT id, version FROM planes_socio WHERE codigo = 'base'")
    r = escribir(
        admin,
        "PATCH",
        f"/api/admin/area/planes/{p['id']}",
        json={"version": p["version"], **campos},
    )
    assert r.status_code == 200, r.text
    assert not caso.pasarela.suscripciones[sus].cancelada
    # Oculto o sin admitir más altas, se sigue pudiendo desactivar (Edge Cases).
    assert caso.cambiar("manual").status_code == 200


def test_dejar_el_plan_sin_importe_no_desactiva_ninguna(caso: Caso, admin):
    caso.activar()
    r = _cambiar_cuota(caso, admin, None)
    assert r.status_code == 200, r.text
    assert caso.bloque()["estado"] == "activa"
    # Al fijar un importe distinto después, sí.
    assert _cambiar_cuota(caso, admin, 2600).status_code == 200
    assert caso.suscripcion()["motivo_fin"] == "cambio_cuota"


def test_quien_estaba_pagando_con_la_cuota_anterior(caso: Caso, admin):
    """Se le concede lo que aceptó y pagó, y la siguiente se desactiva (Edge Cases)."""
    caso.contratar()
    _cambiar_cuota(caso, admin)
    sesion = caso.pasarela.completar_suscripcion(caso.ultima_sesion())
    caso.avisar_sesion(sesion)
    caso.avisar_objeto("customer.subscription.created", sesion.suscripcion)
    assert caso.suscripcion()["situacion"] == "vigente"  # antes, conceder lo pagado
    caso.avisar_objeto("invoice.paid", sesion.factura)
    [anualidad] = caso.anualidades()
    assert anualidad["importe_centimos"] == 2000 and caso.incidencias() == []
    s = caso.suscripcion()
    assert (s["situacion"], s["motivo_fin"]) == ("terminada", "cambio_cuota")
    assert caso.pasarela.suscripciones[sesion.suscripcion].cancelada
    # El alta no promete un próximo cargo que ya no habrá.
    [alta] = caso.filas("SELECT * FROM correos WHERE plantilla = 'cuota_alta'")
    assert alta["datos"]["proximo_cargo"] is None
    assert caso.correos() == ["cuota_alta", "cuota_cambiada"]


def test_volver_a_la_cuota_anterior_no_reactiva_nada(caso: Caso, admin):
    caso.activar()
    _cambiar_cuota(caso, admin)
    _cambiar_cuota(caso, admin, 2000)
    assert caso.bloque()["estado"] == "desactivada"


# ── La baja (P21, FR-037) ────────────────────────────────────────────────────────────────


def test_la_baja_cancela_antes_los_cargos(caso: Caso):
    sus = caso.activar()
    r = caso.post(BAJA, password=PASSWORD_CUENTA)
    assert r.status_code == 200, r.text
    assert caso.pasarela.suscripciones[sus].cancelada
    s = caso.suscripcion()
    assert (s["situacion"], s["motivo_fin"], s["cancelacion_pendiente"]) == (
        "terminada",
        "baja",
        False,
    )
    assert caso.filas("SELECT estado FROM cuentas")[0]["estado"] == "baja"
    # Se conservan pagos, anualidades y aceptaciones.
    assert len(caso.pagos()) == len(caso.anualidades()) == 1
    assert len(caso.filas("SELECT id FROM aceptaciones_renovacion")) == 1


def test_si_stripe_no_lo_confirma_no_hay_baja(caso: Caso):
    caso.activar()
    caso.pasarela.fallar("cancelar_suscripcion", PasarelaCaida("sin respuesta"))
    r = caso.post(BAJA, password=PASSWORD_CUENTA)
    assert r.status_code == 503 and "no hemos dado de baja" in r.json()["error"]
    assert caso.filas("SELECT estado FROM cuentas")[0]["estado"] == "activa"
    assert caso.bloque()["estado"] == "activa"  # sigue con su sesión
    assert caso.post(BAJA, password=PASSWORD_CUENTA).status_code == 200


def test_con_la_contrasena_mal_no_se_cancela_nada(caso: Caso):
    sus = caso.activar()
    assert caso.post(BAJA, password="otra-clave-cualquiera").status_code == 400
    assert not caso.pasarela.suscripciones[sus].cancelada


def test_la_baja_cierra_la_contratacion_a_medias(caso: Caso):
    caso.contratar()
    assert caso.post(BAJA, password=PASSWORD_CUENTA).status_code == 200
    assert caso.pasarela.sesiones[caso.ultima_sesion()].estado == "expired"
    assert caso.pagos()[0]["estado"] == "cancelado"
    assert caso.suscripcion()["situacion"] == "descartada"


def test_la_baja_con_algo_recien_pagado_en_stripe(caso: Caso):
    """Terminó Checkout y pidió la baja antes del aviso: se concede y se cancela."""
    caso.contratar()
    sesion = caso.pasarela.completar_suscripcion(caso.ultima_sesion())
    assert caso.post(BAJA, password=PASSWORD_CUENTA).status_code == 200
    assert caso.pasarela.suscripciones[sesion.suscripcion].cancelada
    assert len(caso.anualidades()) == 1 and caso.pagos()[0]["estado"] == "pagado"


def test_la_baja_con_una_cancelacion_pendiente_tambien_la_completa(caso: Caso, admin):
    sus = caso.activar()
    caso.pasarela.fallar("cancelar_suscripcion", PasarelaCaida("sin respuesta"))
    _suspender_membresia(caso, admin)
    caso.pasarela.fallar("cancelar_suscripcion", PasarelaCaida("sin respuesta"))
    assert caso.post(BAJA, password=PASSWORD_CUENTA).status_code == 503
    assert caso.post(BAJA, password=PASSWORD_CUENTA).status_code == 200
    assert caso.pasarela.suscripciones[sus].cancelada


@pytest.mark.parametrize("con_stripe", [True, False])
def test_la_baja_con_una_contratacion_que_no_llego_a_stripe(caso: Caso, con_stripe):
    """Stripe falló al abrir la página: no hay ningún cargo que cancelar, aunque no haya claves."""
    conceder(caso.base, caso.cuenta)
    consultar(caso.base, "UPDATE anualidades SET fin = now() + interval '90 days'")
    caso.pasarela.fallar("crear_sesion_suscripcion", PasarelaCaida("sin respuesta"))
    assert caso.contratar().status_code == 503
    s = caso.suscripcion()
    assert (s["situacion"], s["stripe_checkout_id"]) == ("pendiente", None)
    pasarela = caso.pasarela if con_stripe else None
    with cliente_pagos(caso.base, pasarela, ip="203.0.113.83") as c:
        assert entrar_cuenta(c).status_code == 200
        r = escribir_cuenta(c, "POST", BAJA, json={"password": PASSWORD_CUENTA})
    assert r.status_code == 200, r.text
    assert caso.suscripcion()["situacion"] == "descartada"
    assert caso.filas("SELECT estado FROM cuentas")[0]["estado"] == "baja"
