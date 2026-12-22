"""Feature 017 · US6: los avisos en el panel, reintentar y reenviar (FR-025–FR-031; T042)."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest

from app.correo.transporte import ErrorPermanente
from app.services import avisos, avisos_panel
from tests.avisador import DIA, madrid
from tests.conftest import (
    conceder,
    consultar,
    crear_admin,
    crear_cliente,
    crear_cuenta,
    entrar,
    entrar_cuenta,
    escribir,
)

BASE = "/api/admin/area"
FIN = madrid(2028, 3, 10, 0)
# A 7 días del fin, a mediodía.
AHORA = madrid(2028, 3, 3, 12)


@pytest.fixture
def panel(base_migrada, avisador, monkeypatch):
    """Ana, con la cuota a siete días de terminar, y el panel con el reloj en ese momento."""
    crear_admin(base_migrada)
    avisador.cuenta = crear_cuenta(base_migrada, correo="ana@example.test")
    avisador.socio = conceder(base_migrada, avisador.cuenta, ahora=madrid(2027, 3, 10, 0))
    assert avisador.socio["fin"] == FIN
    avisador.ahora = AHORA
    monkeypatch.setattr(avisos_panel.membresia, "ahora_utc", lambda: avisador.ahora)
    with crear_cliente(base_migrada) as c:
        assert entrar(c).status_code == 200
        avisador.cliente = c
        yield avisador


def _fallido(a) -> dict:
    """El recordatorio de 7 días, rechazado por el servidor de correo."""
    a.transporte.fallos = [ErrorPermanente("SMTPRecipientsRefused 550")]
    assert a.lote(AHORA).creados == 1
    assert a.enviar(AHORA).fallidos == 1
    return next(x for x in a.avisos() if x["estado"] == "fallido")


def _listar(a, **filtros) -> dict:
    r = a.cliente.get(f"{BASE}/avisos", params=filtros)
    assert r.status_code == 200, r.text
    return r.json()


def _reintentar(a, aviso_id):
    return escribir(a.cliente, "POST", f"{BASE}/avisos/{aviso_id}/reintentar")


def _reenviar(a, tipo, socio=None):
    socio = socio or a.socio["socio_id"]
    return escribir(a.cliente, "POST", f"{BASE}/socios/{socio}/avisos", json={"tipo": tipo})


def _ficha(a) -> dict:
    return a.cliente.get(f"{BASE}/socios/{a.socio['socio_id']}").json()["avisos"]


def _auditados(a, accion) -> list[dict]:
    return a.filas("SELECT * FROM auditoria WHERE accion = :x ORDER BY id", x=accion)


# ── Permisos (FR-040) ────────────────────────────────────────────────────────────────────────

LECTURAS = ("avisos", "ajustes", "plantillas", "plantillas/vencimiento")
ESCRITURAS = (
    ("POST", "avisos/1/reintentar", None),
    ("POST", "socios/1/avisos", {"tipo": "vencimiento"}),
    ("PATCH", "ajustes", {"version": 1, "horas_alerta": 5}),
)


def test_sin_sesion_o_con_la_de_un_corredor_no_se_abre_nada(panel):
    with crear_cliente(panel.base) as persona:
        for con_sesion in (False, True):
            if con_sesion:
                assert entrar_cuenta(persona, correo="ana@example.test").status_code == 200
            for ruta in LECTURAS:
                assert persona.get(f"{BASE}/{ruta}").status_code == 401, ruta
            for metodo, ruta, cuerpo in ESCRITURAS:
                r = persona.request(metodo, f"{BASE}/{ruta}", json=cuerpo)
                assert r.status_code in (401, 403), ruta


def test_escribir_exige_csrf(panel):
    for metodo, ruta, cuerpo in ESCRITURAS:
        r = panel.cliente.request(metodo, f"{BASE}/{ruta}", json=cuerpo)
        assert r.status_code == 403, ruta
    assert panel.filas("SELECT version FROM ajustes_area") == [{"version": 1}]


def test_con_el_area_apagada_no_existe_nada(base_migrada):
    crear_admin(base_migrada)
    with crear_cliente(base_migrada, area_activa="no") as c:
        entrar(c)
        for ruta in LECTURAS:
            assert c.get(f"{BASE}/{ruta}").status_code == 404
        for metodo, ruta, cuerpo in ESCRITURAS:
            assert escribir(c, metodo, f"{BASE}/{ruta}", json=cuerpo).status_code == 404


# ── Listado (FR-025, FR-026) ─────────────────────────────────────────────────────────────────


def test_un_aviso_dice_que_paso_sin_la_direccion_ni_el_contenido(panel):
    _fallido(panel)
    r = _listar(panel, estado="fallido")
    [a] = r["elementos"]
    assert (a["tipo_texto"], a["dias"], a["estado_texto"]) == ("Fin de la cuota", 7, "Fallido")
    assert a["persona"]["nombre"] == "Ana Prueba Peñasagra"
    assert a["persona"]["numero_socio"] == panel.socio["numero"]
    assert a["persona"]["socio_id"] == panel.socio["socio_id"]
    assert (a["error"], a["intentos"]) == ("Error permanente: SMTPRecipientsRefused 550", 1)
    assert a["debido_en"].startswith("2028-03-03T08:00") and a["resuelto_en"]
    assert a["proximo_intento_en"] is None and a["reenvio"] is False
    texto = panel.cliente.get(f"{BASE}/avisos").text
    for ausente in ("ana@example.test", "/membresia", "termina el", '"datos"', "destinatario"):
        assert ausente not in texto


def test_las_pestanas_llevan_su_total(panel):
    _fallido(panel)
    r = _listar(panel)
    # Al primer aviso le precede el de 30 días, que nunca llegó a crearse.
    assert r["totales"] == {"pendiente": 0, "enviado": 0, "fallido": 1, "omitido": 1}
    assert r["total"] == 2
    [omitido] = _listar(panel, estado="omitido")["elementos"]
    assert omitido["motivo_texto"] == "Atrasado: ya tocaba otro más cercano"
    assert _listar(panel, estado="enviado") == {
        "elementos": [],
        "total": 0,
        "totales": r["totales"],
        "limite": 25,
        "desplazamiento": 0,
    }


@pytest.mark.parametrize(
    ("filtros", "total"),
    [
        ({"q": "prueba peña"}, 2),
        ({"q": "ANA@example.test"}, 2),
        ({"q": "1"}, 2),
        ({"q": "2"}, 0),
        ({"q": "%"}, 0),
        ({"tipo": "vencimiento"}, 2),
        ({"tipo": "caducada"}, 0),
        ({"desde": "2028-03-03"}, 1),
        ({"hasta": "2028-03-02"}, 1),
        ({"desde": "2028-03-03", "hasta": "2028-03-03"}, 1),
        ({"desde": "2028-03-04"}, 0),
    ],
)
def test_filtros(panel, filtros, total):
    _fallido(panel)
    r = _listar(panel, **filtros)
    assert r["total"] == len(r["elementos"]) == sum(r["totales"].values()) == total


def test_filtro_por_socio_y_paginas(panel):
    otra = crear_cuenta(panel.base, correo="luis@example.test", nombre="Luis")
    conceder(panel.base, otra, ahora=madrid(2027, 3, 10, 0))
    assert panel.lote(AHORA).creados == 2
    assert _listar(panel)["total"] == 4
    assert _listar(panel, socio=panel.socio["socio_id"])["total"] == 2
    primera = _listar(panel, limite=3)["elementos"]
    resto = _listar(panel, limite=3, desplazamiento=3)["elementos"]
    assert len({a["id"] for a in primera + resto}) == 4


@pytest.mark.parametrize(
    ("filtros", "campo"),
    [
        ({"estado": "otro"}, "estado"),
        ({"tipo": "otro"}, "tipo"),
        ({"socio": "x"}, "socio"),
        ({"q": "a" * 101}, "búsqueda"),
        ({"limite": 101}, "resultados por página"),
    ],
)
def test_un_filtro_no_valido_nombra_el_campo(panel, filtros, campo):
    r = panel.cliente.get(f"{BASE}/avisos", params=filtros)
    assert (r.status_code, r.json()["error"]) == (400, f"Revisa el campo «{campo}».")


def test_fechas_al_reves(panel):
    r = panel.cliente.get(f"{BASE}/avisos", params={"desde": "2028-03-04", "hasta": "2028-03-03"})
    assert r.status_code == 400


# ── Reintentar (FR-027) ──────────────────────────────────────────────────────────────────────


def test_un_fallido_sale_con_los_datos_y_la_direccion_de_hoy(panel):
    a = _fallido(panel)
    consultar(panel.base, "UPDATE cuentas SET correo = 'nueva@example.test', nombre = 'Anabel'")
    r = _reintentar(panel, a["id"])
    assert r.status_code == 200, r.text
    assert r.json()["aviso"]["estado"] == "pendiente" and r.json()["aviso"]["error"] is None
    assert "saldrá en unos momentos" in r.json()["mensaje"]
    assert panel.enviar(AHORA).enviados == 1
    [m] = panel.transporte.enviados
    assert m.destinatario == "nueva@example.test" and "Hola, Anabel:" in m.texto
    # La misma fila del histórico y el mismo correo, a cero.
    assert len(panel.filas("SELECT 1 FROM correos")) == 1
    [auditado] = _auditados(panel, "aviso.reintentado")
    assert (auditado["entidad"], auditado["entidad_id"]) == ("socio", str(panel.socio["socio_id"]))
    assert auditado["datos"] == {
        "aviso_id": a["id"],
        "tipo": "vencimiento",
        "resultado": "en_cola",
    }


def test_si_ya_renovo_queda_omitido_y_se_dice(panel):
    a = _fallido(panel)
    conceder(panel.base, panel.cuenta, ahora=AHORA)
    r = _reintentar(panel, a["id"])
    assert r.status_code == 200
    assert r.json()["aviso"]["estado"] == "omitido"
    assert r.json()["mensaje"] == ("No se ha enviado porque ya no procede. Ya había renovado.")
    assert panel.enviar(AHORA + DIA).enviados == 0
    assert _auditados(panel, "aviso.reintentado")[0]["datos"]["resultado"] == "renovada"


def test_de_noche_espera_a_las_nueve(panel):
    a = _fallido(panel)
    panel.ahora = madrid(2028, 3, 3, 23)
    assert "a partir de las 9:00" in _reintentar(panel, a["id"]).json()["mensaje"]
    assert panel.enviar(panel.ahora).aplazados == 1
    assert panel.enviar(madrid(2028, 3, 4, 9)).enviados == 1


def test_una_confirmacion_de_una_anualidad_revocada_ya_no_sale(panel):
    panel.en_base(
        lambda db: avisos.confirmar(
            db,
            db.get_one(avisos.Anualidad, panel.socio["anualidad_id"]),
            panel.ajustes,
            AHORA,
        )
    )
    panel.transporte.fallos = [ErrorPermanente("SMTPDataError 554")]
    panel.enviar(datetime.now(UTC))
    [a] = panel.avisos()
    assert a["estado"] == "fallido"
    consultar(panel.base, "UPDATE anualidades SET revocada_en = now(), motivo_revocacion = 'x'")
    assert _reintentar(panel, a["id"]).json()["aviso"]["motivo_texto"] == "La anualidad se revocó"
    # Tampoco queda un correo fallido que nadie puede resolver, ni sus datos.
    correos = panel.cliente.get(f"{BASE}/resumen").json()["correos"]
    assert correos == {"pendientes": 0, "fallidos": 0}


@pytest.mark.parametrize("estado", ["enviado", "pendiente", "omitido"])
def test_solo_se_reintenta_un_fallido(panel, estado):
    """Uno ya enviado no se vuelve a enviar nunca (FR-016)."""
    panel.lote(AHORA)
    if estado == "enviado":
        panel.enviar(AHORA)
    a = next(x for x in panel.avisos() if x["estado"] == estado)
    r = _reintentar(panel, a["id"])
    assert r.status_code == 409 and "ya no está fallido" in r.json()["error"]
    assert next(x for x in panel.avisos() if x["id"] == a["id"]) == a
    assert _auditados(panel, "aviso.reintentado") == []


def test_un_aviso_que_no_existe(panel):
    assert _reintentar(panel, 999).status_code == 404


def test_dos_reintentos_a_la_vez_mandan_un_correo(panel):
    a = _fallido(panel)
    with ThreadPoolExecutor(4) as grupo:
        codigos = sorted(
            r.status_code for r in grupo.map(lambda _: _reintentar(panel, a["id"]), range(4))
        )
    assert codigos == [200, 409, 409, 409]
    assert panel.enviar(AHORA).enviados == 1


# ── Reenviar (FR-028, FR-029) ────────────────────────────────────────────────────────────────


def _tipos(a) -> list[str]:
    return [r["tipo"] for r in _ficha(a)["reenviables"]]


def test_la_ficha_muestra_el_historico_y_lo_que_procede(panel):
    panel.hora(AHORA)
    ficha = _ficha(panel)
    assert ficha["total"] == 2
    assert [(a["dias"], a["estado"]) for a in ficha["ultimos"]] == [
        (7, "enviado"),
        (30, "omitido"),
    ]
    assert ficha["reenviables"] == [
        {"tipo": "vencimiento", "texto": "Fin de la cuota"},
        {"tipo": "alta", "texto": "Confirmación de alta"},
    ]


def test_un_reenvio_sale_a_cualquier_hora_y_no_altera_los_automaticos(panel):
    panel.hora(AHORA)
    antes = panel.avisos()
    panel.ahora = madrid(2028, 3, 6, 23)
    r = _reenviar(panel, "vencimiento")
    assert r.status_code == 201, r.text
    nuevo = r.json()["ultimos"][0]
    # Los días que faltan, no los de ningún ajuste.
    assert (nuevo["reenvio"], nuevo["dias"], nuevo["estado"]) == (True, 4, "pendiente")
    assert panel.enviar(panel.ahora).enviados == 1
    assert panel.avisos()[:2] == antes
    [auditado] = _auditados(panel, "aviso.reenviado")
    assert auditado["actor_tipo"] == "administrador" and auditado["actor_id"] is not None
    assert auditado["datos"] == {"aviso_id": nuevo["id"], "tipo": "vencimiento"}
    # El automático de la víspera sigue saliendo.
    assert panel.hora(madrid(2028, 3, 9, 10)) == 1


def test_con_otro_igual_en_la_cola_se_rechaza(panel):
    assert _reenviar(panel, "vencimiento").status_code == 201
    r = _reenviar(panel, "vencimiento")
    assert r.status_code == 409 and "Ya hay un reenvío" in r.json()["error"]
    assert _reenviar(panel, "alta").status_code == 201  # otro tipo, sí


def test_dos_reenvios_a_la_vez_crean_uno(panel):
    with ThreadPoolExecutor(4) as grupo:
        codigos = sorted(
            r.status_code for r in grupo.map(lambda _: _reenviar(panel, "vencimiento"), range(4))
        )
    assert codigos == [201, 409, 409, 409]
    assert len(panel.avisos()) == len(panel.filas("SELECT 1 FROM correos")) == 1


def test_un_aviso_que_no_procede_no_se_reenvia(panel):
    for tipo in ("caducada", "proximo_cargo", "cobro_fallido", "renovacion_activada"):
        r = _reenviar(panel, tipo)
        assert r.status_code == 409 and "ya no procede" in r.json()["error"], tipo
    assert _reenviar(panel, "otro").json() == {"error": "Revisa el campo «tipo»."}
    assert _reenviar(panel, "vencimiento", socio=999).status_code == 404
    assert panel.avisos() == []


def test_el_alta_sigue_siendo_alta_aunque_haya_otra_despues(panel):
    """Renovó por adelantado y la segunda se revocó: la que vale es la primera."""
    otra = conceder(panel.base, panel.cuenta, ahora=AHORA)
    assert "renovacion" in _tipos(panel) and "alta" not in _tipos(panel)
    consultar(
        panel.base,
        "UPDATE anualidades SET revocada_en = now(), motivo_revocacion = 'Prueba' WHERE id = :i",
        i=otra["anualidad_id"],
    )
    assert _tipos(panel) == ["vencimiento", "alta"]
    assert _reenviar(panel, "alta").status_code == 201


def test_lo_que_procede_cambia_con_el_tiempo(panel):
    panel.ahora = FIN - timedelta(days=120)
    assert _tipos(panel) == ["alta"]
    panel.ahora = FIN - timedelta(days=90)
    assert _tipos(panel) == ["vencimiento", "alta"]
    panel.ahora = FIN + timedelta(days=200)
    assert _tipos(panel) == ["caducada"]
    conceder(panel.base, panel.cuenta, ahora=panel.ahora)
    assert _tipos(panel) == ["renovacion"]


@pytest.mark.parametrize("estado", ["suspendida", "baja"])
def test_a_una_cuenta_que_no_esta_activa_no_se_le_reenvia_nada(panel, estado):
    columna = "suspendida_en" if estado == "suspendida" else "baja_en"
    consultar(panel.base, f"UPDATE cuentas SET estado = '{estado}', {columna} = now()")  # noqa: S608
    assert _tipos(panel) == []
    r = _reenviar(panel, "vencimiento")
    assert r.status_code == 409 and "no está activa" in r.json()["error"]


def test_un_reenvio_tampoco_sale_si_deja_de_proceder(panel):
    assert _reenviar(panel, "vencimiento").status_code == 201
    conceder(panel.base, panel.cuenta, ahora=AHORA)
    assert panel.enviar(AHORA).omitidos == 1
    assert panel.avisos()[0]["motivo_omision"] == "renovada"


def test_lo_de_la_renovacion_automatica(caso, avisador):
    """Solo lo que se le dijo y sigue siendo cierto (research R16)."""
    from app.models import Cuenta

    def tipos():
        return avisador.en_base(
            lambda db: [
                r.tipo
                for r in avisos_panel.reenviables(
                    db, db.get_one(Cuenta, caso.cuenta), datetime.now(UTC)
                )
            ]
        )

    s = caso.activar()
    # La contrató pagando: ningún «hoy no se ha cobrado nada».
    assert tipos() == ["alta"]
    caso.cambiar("manual")
    assert tipos() == ["alta", "renovacion_desactivada"]
    caso.cambiar("automatica")
    assert tipos() == ["alta", "renovacion_activada"]
    caso.renovar(s, pagada=False)
    assert tipos() == ["alta", "cobro_fallido"]
