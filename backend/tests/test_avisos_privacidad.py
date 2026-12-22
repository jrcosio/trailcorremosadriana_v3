"""Feature 017 · Privacidad de los avisos (T056; FR-026, FR-042, FR-044, SC-011).

Un recorrido completo —crear, fallar, reintentar, enviar, reenviar, buscar y cambiar los ajustes— no
deja direcciones, nombres ni enlaces en los registros, el histórico ni la auditoría. Ni la web
pública ni el área del corredor dicen nada de los avisos. El texto que se busca, fuera del registro
de acceso, está en `test_registros.py`; el área apagada, en `test_avisos_panel.py` y
`test_avisos_recordatorios.py`.
"""

import json
import logging
from threading import Thread

import pytest

from app import cli
from app.correo.transporte import ErrorPermanente
from app.models import Cuenta
from app.services import avisos_panel, cuentas
from tests.avisador import madrid
from tests.conftest import (
    PASSWORD_CUENTA,
    conceder,
    crear_admin,
    crear_cliente,
    crear_cuenta,
    entrar,
    entrar_cuenta,
    escribir,
    socio_vigente,
)

BASE = "/api/admin/area"
CORREO = "ana@example.test"
AHORA = madrid(2028, 3, 3, 12)
# Lo que ninguna búsqueda debe encontrar fuera de la columna de la persona.
PERSONALES = (CORREO, "example.test", "Ana", "Prueba Peñasagra", "http", "token", PASSWORD_CUENTA)


@pytest.fixture
def panel(base_migrada, avisador, monkeypatch):
    """Ana, con la cuota a siete días de terminar, y el panel con el reloj en ese momento."""
    crear_admin(base_migrada)
    cuenta = crear_cuenta(base_migrada, correo=CORREO)
    avisador.socio = conceder(base_migrada, cuenta, ahora=madrid(2027, 3, 10, 0))
    monkeypatch.setattr(avisos_panel.membresia, "ahora_utc", lambda: AHORA)
    with crear_cliente(base_migrada) as c:
        assert entrar(c).status_code == 200
        avisador.cliente = c
        yield avisador


def _recorrido(a) -> list:
    """Todo lo que puede hacerse con un aviso. Devuelve las respuestas del panel."""
    a.transporte.fallos = [ErrorPermanente("SMTPRecipientsRefused 550")]
    assert a.lote(AHORA).creados == 1
    assert a.enviar(AHORA).fallidos == 1
    socio = a.socio["socio_id"]
    respuestas = [a.cliente.get(f"{BASE}/avisos", params={"q": CORREO})]
    aviso = respuestas[0].json()["elementos"][0]["id"]
    respuestas.append(escribir(a.cliente, "POST", f"{BASE}/avisos/{aviso}/reintentar"))
    assert a.enviar(AHORA).enviados == 1
    respuestas.append(
        escribir(a.cliente, "POST", f"{BASE}/socios/{socio}/avisos", json={"tipo": "vencimiento"})
    )
    assert a.enviar(AHORA).enviados == 1
    respuestas.append(
        escribir(a.cliente, "PATCH", f"{BASE}/ajustes", json={"version": 1, "dias_aviso": [15]})
    )
    for r in respuestas:
        assert r.status_code in (200, 201), r.text
    return [r.json() for r in respuestas]


def test_un_recorrido_completo_no_deja_nada_personal(panel, caplog):
    caplog.set_level(logging.DEBUG)
    # Lo que escriben las peticiones de la propia prueba no es un registro de la aplicación.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    _recorrido(panel)
    guardado = {
        "registros": caplog.text,
        "avisos": str(panel.avisos()),
        "auditoría": str(
            panel.filas(
                "SELECT accion, entidad, datos::text FROM auditoria "
                "WHERE accion LIKE 'aviso.%' OR accion LIKE 'ajustes.%'"
            )
        ),
        "procesos": str(panel.filas("SELECT * FROM procesos")),
        # Lo ya enviado no conserva los datos con los que se compuso (feature 013).
        "correos": str(panel.filas("SELECT datos::text, ultimo_error FROM correos")),
    }
    for donde, texto in guardado.items():
        for dato in PERSONALES:
            assert dato not in texto, (donde, dato)


def test_una_baja_a_la_vez_que_la_tarea_no_deja_su_direccion(avisador):
    """FR-043: la tarea espera a que termine la baja y ya no la tiene en cuenta."""
    socio = socio_vigente(avisador.base, ahora=madrid(2027, 3, 10, 18, 30))
    resultado = []
    with avisador.fabrica() as db:
        cuentas.dar_de_baja(db, db.get_one(Cuenta, socio["cuenta_id"]), PASSWORD_CUENTA)
        db.flush()
        tarea = Thread(target=lambda: resultado.append(avisador.lote(madrid(2028, 3, 3, 12))))
        tarea.start()
        tarea.join(1)  # o ya ha terminado, o está esperando a la baja
        db.commit()
    tarea.join(10)
    assert [(r.creados, r.errores) for r in resultado] == [(0, 0)]
    assert avisador.filas("SELECT id FROM correos WHERE destinatario NOT LIKE '%.invalid'") == []
    assert avisador.avisos() == []


def test_el_panel_solo_dice_el_nombre_en_su_columna(panel):
    listado, reintentado, ficha, _ = _recorrido(panel)
    filas = [*listado["elementos"], reintentado["aviso"], *ficha["ultimos"]]
    # Los dos del listado, el reintentado y los tres de la ficha.
    assert len(filas) == 6
    for fila in filas:
        persona = fila.pop("persona")
        assert persona["nombre"] == "Ana Prueba Peñasagra"
        for dato in PERSONALES:
            assert dato not in json.dumps(fila, ensure_ascii=False), dato
        assert CORREO not in str(persona)


def test_la_salida_de_la_orden_solo_lleva_numeros(panel, monkeypatch, capsys):
    monkeypatch.setenv("DATABASE_URL", panel.base)
    monkeypatch.setenv("AREA_ACTIVA", "si")
    cli.get_settings.cache_clear()
    try:
        dicho: list[str] = []
        assert cli._procesar_avisos(panel.engine, dicho.append, AHORA) == 0
    finally:
        cli.get_settings.cache_clear()
    salida = "\n".join(dicho) + "".join(capsys.readouterr())
    assert dicho == ["Avisos: 1 revisados, 1 creados, 1 omitidos, 0 con error."]
    for dato in PERSONALES:
        assert dato not in salida


# ── La web pública y el área del corredor (FR-044) ───────────────────────────────────────────


def test_el_contenido_publico_no_cambia(panel):
    def contenido():
        return [panel.cliente.get(f"/api/content{x}").json() for x in ("", "?admin=1")]

    antes = contenido()
    _recorrido(panel)
    assert contenido() == antes
    assert "dias_aviso" not in str(antes)


def test_a_la_persona_no_se_le_dice_nada_de_los_avisos(panel):
    with crear_cliente(panel.base) as persona:
        assert entrar_cuenta(persona, correo=CORREO).status_code == 200

        def respuestas():
            rutas = ("yo", "yo/membresia", "yo/pagos")
            return {r: persona.get(f"/api/area/{r}") for r in rutas}

        antes = respuestas()
        assert {r.status_code for r in antes.values()} == {200}
        _recorrido(panel)
        for ruta, r in respuestas().items():
            assert r.json() == antes[ruta].json(), ruta
            assert "aviso" not in r.text, ruta
