"""Feature 013 · Perfil del corredor (US5, R9, FR-019–FR-020), cambio de correo y de contraseña
(US6, R10 y R11, FR-021–FR-024). La baja (US9) amplía este archivo.
"""

import threading
import time

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.services import cuentas
from app.services.errores import Conflicto
from tests.conftest import (
    CORREO_CUENTA,
    PASSWORD_CUENTA,
    consultar,
    correos_encolados,
    crear_cliente,
    crear_cuenta,
    entrar_cuenta,
    escribir_cuenta,
    token_de,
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


# --- US6 (T071): cambio de correo y de contraseña (R10, R11, FR-021–FR-024) -------------------

CORREO = "/api/area/yo/correo"
PASSWORD_URL = "/api/area/yo/password"
VERIFICAR = "/api/area/correo/verificar"
NUEVO = "ana.nueva@example.test"
CAMBIO = {
    "ok": True,
    "mensaje": "Si la dirección está disponible, te hemos enviado un enlace para confirmarla. "
    "El correo de tu cuenta no cambia hasta que lo abras.",
}


def pedir_cambio(c, correo_nuevo: str = NUEVO, password: str = PASSWORD_CUENTA):
    return escribir_cuenta(
        c, "POST", CORREO, json={"correo_nuevo": correo_nuevo, "password": password}
    )


def correo_actual(url: str) -> str:
    return consultar(url, "SELECT correo FROM cuentas ORDER BY id LIMIT 1")[0].correo


def test_pedir_el_cambio_envia_el_enlace_a_la_nueva_y_avisa_a_la_antigua(
    cliente_cuenta, base_con_cuenta
):
    r = pedir_cambio(cliente_cuenta, "  ANA.Nueva@example.test ")
    assert (r.status_code, r.json()) == (200, CAMBIO)
    assert correo_actual(base_con_cuenta) == CORREO_CUENTA
    [enlace] = correos_encolados(base_con_cuenta, "cambiar_correo")
    assert enlace["destinatario"] == NUEVO
    assert "/area-penasagra/verificacion?token=" in enlace["datos"]["enlace"]
    [aviso] = correos_encolados(base_con_cuenta, "aviso_cambio_correo")
    assert aviso["destinatario"] == CORREO_CUENTA and aviso["datos"]["correo_nuevo"] == NUEVO
    [(horas, dato)] = consultar(
        base_con_cuenta,
        "SELECT extract(epoch FROM expira_en - creado_en) / 3600, dato FROM tokens_cuenta "
        "WHERE proposito = 'cambiar_correo'",
    )
    assert (round(float(horas)), dato) == (24, NUEVO)


def test_al_confirmar_el_correo_es_el_nuevo_y_queda_verificado(cliente_cuenta, base_con_cuenta):
    pedir_cambio(cliente_cuenta)
    token = token_de(correos_encolados(base_con_cuenta, "cambiar_correo")[-1])
    r = cliente_cuenta.post(VERIFICAR, json={"token": token})
    assert (r.status_code, r.json()) == (200, {"resultado": "correo_cambiado"})
    assert correo_actual(base_con_cuenta) == NUEVO
    yo = cliente_cuenta.get("/api/area/yo").json()
    assert (yo["correo"], yo["verificada"]) == (NUEVO, True)
    [fila] = consultar(base_con_cuenta, "SELECT accion, datos FROM auditoria")
    assert (fila.accion, fila.datos) == ("cuenta.correo_cambiado", {})
    with crear_cliente(base_con_cuenta, ip="198.51.100.60") as otro:
        assert entrar_cuenta(otro).status_code == 401
        assert entrar_cuenta(otro, correo=NUEVO).status_code == 200


def test_si_otra_cuenta_tomo_la_direccion_entre_medias_409_sin_cambios(
    cliente_cuenta, base_con_cuenta
):
    pedir_cambio(cliente_cuenta)
    token = token_de(correos_encolados(base_con_cuenta, "cambiar_correo")[-1])
    crear_cuenta(base_con_cuenta, correo=NUEVO, nombre="Otra")
    r = cliente_cuenta.post(VERIFICAR, json={"token": token})
    assert (r.status_code, r.json()) == (409, {"error": "Esa dirección ya la usa otra cuenta."})
    assert correo_actual(base_con_cuenta) == CORREO_CUENTA
    # El enlace queda gastado.
    r = cliente_cuenta.post(VERIFICAR, json={"token": token})
    assert r.json() == {"error": "Este enlace ya se ha usado."}


def test_una_direccion_ocupada_da_la_misma_respuesta_y_no_recibe_nada(
    cliente_cuenta, base_con_cuenta
):
    crear_cuenta(base_con_cuenta, correo=NUEVO, nombre="Otra")
    r = pedir_cambio(cliente_cuenta)
    assert (r.status_code, r.json()) == (200, CAMBIO)
    assert not correos_encolados(base_con_cuenta, "cambiar_correo")
    assert not consultar(base_con_cuenta, "SELECT 1 FROM tokens_cuenta")


def test_contrasena_incorrecta_no_encola_nada_y_al_noveno_fallo_429(
    cliente_cuenta, base_con_cuenta
):
    r = pedir_cambio(cliente_cuenta, password="otra contraseña larga")
    assert (r.status_code, r.json()) == (400, {"error": "La contraseña no es correcta."})
    assert not correos_encolados(base_con_cuenta)
    for _ in range(4):
        assert pedir_cambio(cliente_cuenta, password="otra contraseña larga").status_code == 400
    # Los fallos del cambio de contraseña cuentan en el mismo límite de la cuenta.
    for _ in range(3):
        r = escribir_cuenta(
            cliente_cuenta,
            "POST",
            PASSWORD_URL,
            json={"actual": "otra contraseña larga", "nueva": "una frase nueva larga"},
        )
        assert r.status_code == 400
    r = pedir_cambio(cliente_cuenta)
    assert r.status_code == 429 and int(r.headers["Retry-After"]) > 0
    assert not correos_encolados(base_con_cuenta)


def test_el_cambio_de_correo_cuenta_en_los_limites_de_envio(cliente_cuenta, base_con_cuenta):
    for _ in range(5):
        assert pedir_cambio(cliente_cuenta).status_code == 200
    r = pedir_cambio(cliente_cuenta)
    assert r.status_code == 429 and int(r.headers["Retry-After"]) > 0
    assert len(correos_encolados(base_con_cuenta, "cambiar_correo")) == 5
    # Los fallos de contraseña no gastan el límite de envíos de la dirección.
    with crear_cliente(base_con_cuenta, ip="198.51.100.62") as otro:
        crear_cuenta(base_con_cuenta, correo="otra@example.test", nombre="Otra")
        entrar_cuenta(otro, correo="otra@example.test")
        for _ in range(3):
            r = pedir_cambio(otro, "libre@example.test", password="otra contraseña larga")
            assert r.status_code == 400
        for _ in range(5):
            assert pedir_cambio(otro, "libre@example.test").status_code == 200


@pytest.mark.parametrize(
    ("correo_nuevo", "mensaje"),
    [
        ("no-es-correo", "Revisa el campo «correo nuevo»."),
        (CORREO_CUENTA.upper(), "El correo nuevo es igual al actual."),
    ],
)
def test_correo_nuevo_no_valido_o_igual_400(cliente_cuenta, base_con_cuenta, correo_nuevo, mensaje):
    r = pedir_cambio(cliente_cuenta, correo_nuevo)
    assert (r.status_code, r.json()) == (400, {"error": mensaje})
    assert not correos_encolados(base_con_cuenta)


def test_solo_vale_el_ultimo_enlace_de_cambio(cliente_cuenta, base_con_cuenta):
    pedir_cambio(cliente_cuenta, "primera@example.test")
    primero = token_de(correos_encolados(base_con_cuenta, "cambiar_correo")[-1])
    pedir_cambio(cliente_cuenta, "segunda@example.test")
    segundo = token_de(correos_encolados(base_con_cuenta, "cambiar_correo")[-1])
    r = cliente_cuenta.post(VERIFICAR, json={"token": primero})
    assert (r.status_code, r.json()) == (400, {"error": "El enlace no es válido. Pide uno nuevo."})
    assert cliente_cuenta.post(VERIFICAR, json={"token": segundo}).status_code == 200
    assert correo_actual(base_con_cuenta) == "segunda@example.test"


def test_una_cuenta_sin_verificar_puede_corregir_su_correo(base_migrada):
    crear_cuenta(base_migrada, verificada=False)
    with crear_cliente(base_migrada) as c:
        entrar_cuenta(c)
        assert pedir_cambio(c).status_code == 200
        # La dirección antigua no estaba confirmada: puede ser de otra persona, no se le avisa.
        assert not correos_encolados(base_migrada, "aviso_cambio_correo")
        token = token_de(correos_encolados(base_migrada, "cambiar_correo")[-1])
        assert c.post(VERIFICAR, json={"token": token}).json() == {"resultado": "correo_cambiado"}
        yo = c.get("/api/area/yo").json()
    assert (yo["correo"], yo["verificada"]) == (NUEVO, True)


def test_cambiar_la_contrasena_cierra_las_demas_sesiones_y_conserva_esta(base_con_cuenta):
    with (
        crear_cliente(base_con_cuenta) as otra,
        crear_cliente(base_con_cuenta, ip="198.51.100.61") as c,
    ):
        assert entrar_cuenta(otra).status_code == 200
        assert entrar_cuenta(c).status_code == 200
        r = escribir_cuenta(
            c,
            "POST",
            PASSWORD_URL,
            json={"actual": PASSWORD_CUENTA, "nueva": "una frase nueva larga"},
        )
        assert (r.status_code, r.json()) == (200, {"ok": True})
        assert c.get("/api/area/yo").status_code == 200
        assert otra.get("/api/area/yo").status_code == 401
        assert entrar_cuenta(otra).status_code == 401
        assert entrar_cuenta(otra, password="una frase nueva larga").status_code == 200
    [aviso] = correos_encolados(base_con_cuenta, "password_cambiada")
    assert aviso["destinatario"] == CORREO_CUENTA
    acciones = [f.accion for f in consultar(base_con_cuenta, "SELECT accion FROM auditoria")]
    assert acciones == ["cuenta.password_cambiada"]


@pytest.mark.parametrize(
    ("actual", "nueva", "mensaje"),
    [
        ("otra contraseña larga", "una frase nueva larga", "La contraseña actual no es correcta."),
        ("", "una frase nueva larga", "La contraseña actual no es correcta."),
        (PASSWORD_CUENTA, "corta", "La contraseña debe tener al menos 10 caracteres."),
        (PASSWORD_CUENTA, CORREO_CUENTA, "La contraseña no puede ser igual al correo."),
    ],
)
def test_cambiar_la_contrasena_valida_la_actual_y_la_nueva(
    cliente_cuenta, base_con_cuenta, actual, nueva, mensaje
):
    r = escribir_cuenta(
        cliente_cuenta, "POST", PASSWORD_URL, json={"actual": actual, "nueva": nueva}
    )
    assert (r.status_code, r.json()) == (400, {"error": mensaje})
    assert not correos_encolados(base_con_cuenta)


def test_una_cuenta_sin_verificar_no_cambia_la_contrasena(base_migrada):
    crear_cuenta(base_migrada, verificada=False)
    with crear_cliente(base_migrada) as c:
        entrar_cuenta(c)
        r = escribir_cuenta(
            c,
            "POST",
            PASSWORD_URL,
            json={"actual": PASSWORD_CUENTA, "nueva": "una frase nueva larga"},
        )
    assert (r.status_code, r.json()) == (403, {"error": "Confirma tu correo para continuar."})


@pytest.mark.parametrize("ruta", [CORREO, PASSWORD_URL])
def test_las_dos_acciones_exigen_csrf(cliente_cuenta, ruta):
    assert cliente_cuenta.post(ruta, json={}).status_code == 403
