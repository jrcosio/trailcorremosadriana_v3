"""Feature 013 · Perfil del corredor (US5, R9, FR-019–FR-021).

El cambio de correo y de contraseña (US6) y la baja (US9) amplían este archivo.
"""

import threading
import time

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.services import cuentas
from app.services.errores import Conflicto
from tests.conftest import (
    consultar,
    crear_cliente,
    crear_cuenta,
    entrar_cuenta,
    escribir_cuenta,
)

PERFIL = "/api/area/yo/perfil"
CONFLICTO = {"error": "Otra persona ha modificado estos datos. Recarga la página antes de guardar."}


def perfil(**cambios) -> dict:
    datos = {
        "nombre": "Ana",
        "apellidos": "Prueba Peñasagra",
        "telefono": "",
        "talla_camiseta": None,
        "talla_sudadera": None,
        "acepta_comunicaciones": False,
        "visible_en_listados": False,
        "version": 1,
    }
    return {**datos, **cambios}


def guardar(c, **cambios):
    return escribir_cuenta(c, "PATCH", PERFIL, json=perfil(**cambios))


def test_guardar_el_perfil_sube_la_version_y_se_ve_al_recargar(cliente_cuenta):
    r = guardar(
        cliente_cuenta,
        nombre="  Ana María ",
        telefono=" +34 600 11 22 33 ",
        talla_camiseta="M",
        talla_sudadera="XL",
    )
    assert r.status_code == 200, r.text
    assert r.json()["perfil"]["version"] == 2
    yo = cliente_cuenta.get("/api/area/yo").json()
    assert yo["nombre"] == "Ana María"
    assert yo["perfil"] == {
        "nombre": "Ana María",
        "apellidos": "Prueba Peñasagra",
        "telefono": "+34 600 11 22 33",
        "talla_camiseta": "M",
        "talla_sudadera": "XL",
        "acepta_comunicaciones": False,
        "acepta_comunicaciones_en": None,
        "visible_en_listados": False,
        "visible_en_listados_en": None,
        "version": 2,
    }
    # Volver a «Sin talla» y sin teléfono.
    r = guardar(cliente_cuenta, version=2)
    assert r.json()["perfil"]["telefono"] == "" and r.json()["perfil"]["talla_camiseta"] is None


def test_una_version_vieja_da_409_sin_sobrescribir(cliente_cuenta, base_con_cuenta):
    assert guardar(cliente_cuenta, telefono="600112233").status_code == 200
    r = guardar(cliente_cuenta, telefono="699999999", version=1)
    assert (r.status_code, r.json()) == (409, CONFLICTO)
    [(telefono, version)] = consultar(base_con_cuenta, "SELECT telefono, version FROM cuentas")
    assert (telefono, version) == ("600112233", 2)


def test_dos_conexiones_a_la_vez_solo_una_guarda(base_con_cuenta):
    """El bloqueo de la fila serializa las dos: la segunda ve la versión nueva y no sobrescribe."""
    [(cuenta_id,)] = consultar(base_con_cuenta, "SELECT id FROM cuentas")
    engine = create_engine(base_con_cuenta)
    primera_bloquea = threading.Event()
    resultados: dict[str, object] = {}

    def primera() -> None:
        with Session(engine) as db:
            cuentas.actualizar_perfil(db, cuenta_id, cuentas.Perfil(**perfil(telefono="600000001")))
            primera_bloquea.set()
            time.sleep(0.5)  # la segunda espera al bloqueo de la fila
            db.commit()
            resultados["primera"] = "guardada"

    def segunda() -> None:
        primera_bloquea.wait(5)
        with Session(engine) as db:
            try:
                cuentas.actualizar_perfil(
                    db, cuenta_id, cuentas.Perfil(**perfil(telefono="600000002"))
                )
                db.commit()
                resultados["segunda"] = "guardada"
            except Conflicto:
                resultados["segunda"] = "conflicto"

    hilos = [threading.Thread(target=primera), threading.Thread(target=segunda)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join(10)
    engine.dispose()
    assert resultados == {"primera": "guardada", "segunda": "conflicto"}
    [(telefono,)] = consultar(base_con_cuenta, "SELECT telefono FROM cuentas")
    assert telefono == "600000001"


def test_los_consentimientos_guardan_su_fecha_y_se_auditan(cliente_cuenta, base_con_cuenta):
    r = guardar(cliente_cuenta, acepta_comunicaciones=True)
    activada = r.json()["perfil"]["acepta_comunicaciones_en"]
    assert activada and r.json()["perfil"]["visible_en_listados_en"] is None
    r = guardar(cliente_cuenta, acepta_comunicaciones=True, visible_en_listados=True, version=2)
    assert r.json()["perfil"]["acepta_comunicaciones_en"] == activada  # sin cambio, sin fecha nueva
    assert r.json()["perfil"]["visible_en_listados_en"]
    r = guardar(cliente_cuenta, visible_en_listados=False, version=3)
    p = r.json()["perfil"]
    assert p["acepta_comunicaciones"] is False and p["acepta_comunicaciones_en"] > activada
    filas = consultar(
        base_con_cuenta,
        "SELECT accion, datos FROM auditoria WHERE accion = 'cuenta.consentimiento'",
    )
    assert [f.datos for f in filas] == [
        {"consentimiento": "comunicaciones", "valor": True},
        {"consentimiento": "listados", "valor": True},
        {"consentimiento": "comunicaciones", "valor": False},
        {"consentimiento": "listados", "valor": False},
    ]


@pytest.mark.parametrize(
    ("cambio", "campo"),
    [
        ({"telefono": "seis-cifras"}, "teléfono"),
        ({"telefono": "12 34"}, "teléfono"),
        ({"telefono": "(600) 1-2"}, "teléfono"),
        ({"telefono": "1" * 26}, "teléfono"),
        ({"talla_camiseta": "XXXL"}, "talla de camiseta"),
        ({"talla_sudadera": "m"}, "talla de sudadera"),
        ({"nombre": "   "}, "nombre"),
        ({"apellidos": "x" * 121}, "apellidos"),
        ({"version": "uno"}, "versión"),
    ],
)
def test_datos_no_validos_dan_400_con_el_campo(cliente_cuenta, base_con_cuenta, cambio, campo):
    r = guardar(cliente_cuenta, **cambio)
    assert (r.status_code, r.json()) == (400, {"error": f"Revisa el campo «{campo}»."})
    [(version,)] = consultar(base_con_cuenta, "SELECT version FROM cuentas")
    assert version == 1


def test_una_cuenta_sin_verificar_no_edita_el_perfil(base_migrada):
    crear_cuenta(base_migrada, verificada=False)
    with crear_cliente(base_migrada) as c:
        entrar_cuenta(c)
        r = guardar(c, telefono="600112233")
    assert (r.status_code, r.json()) == (403, {"error": "Confirma tu correo para continuar."})


def test_guardar_exige_sesion_origin_y_csrf(cliente_cuenta):
    sin_csrf = cliente_cuenta.patch(PERFIL, json=perfil())
    assert sin_csrf.status_code == 403
    otro_origen = escribir_cuenta(
        cliente_cuenta, "PATCH", PERFIL, json=perfil(), headers={"Origin": "https://otra.example"}
    )
    assert otro_origen.status_code == 403
    cliente_cuenta.cookies.delete("penasagra_socio")
    assert guardar(cliente_cuenta).status_code == 401
