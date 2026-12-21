"""Feature 014 · Socios en el panel: alta manual o de cortesía (US1, R3, R16, P15, P23).

La primera anualidad crea el socio con el número siguiente y su carnet; las siguientes se
encadenan. Nunca se presenta como un pago en línea. Escrituras con Origin → sesión → CSRF; una
cookie de corredor no abre nada de aquí.
"""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.services.fechas import MADRID
from app.services.membresia import sumar_meses
from tests.conftest import (
    CORREO_CUENTA,
    consultar,
    crear_admin,
    crear_cliente,
    crear_cuenta,
    entrar,
    entrar_cuenta,
    escribir,
)

BASE = "/api/admin/area"
MOTIVO = "Cuota cobrada en la asamblea"
SIN_SESION = {"error": "Sesión no válida o caducada."}
INICIO_CAMBIADO = {
    "error": "La membresía ha cambiado mientras registrabas la anualidad: "
    "revisa la fecha de inicio."
}


@pytest.fixture
def base(base_migrada: str) -> str:
    """Una base con un administrador y la cuenta verificada de Ana."""
    crear_admin(base_migrada)
    crear_cuenta(base_migrada)
    return base_migrada


@pytest.fixture
def admin(base: str) -> Iterator[TestClient]:
    with crear_cliente(base) as c:
        assert entrar(c).status_code == 200
        yield c


def id_de(base: str, correo: str = CORREO_CUENTA) -> int:
    return consultar(base, "SELECT id FROM cuentas WHERE correo = :c", c=correo)[0][0]


def manual(**cambios) -> dict:
    datos = {
        "plan": "base",
        "origen": "manual",
        "medio": "efectivo",
        "importe_centimos": 2000,
        "motivo": MOTIVO,
        "cobrado_el": None,
        "inicio_previsto": None,
    }
    return {**datos, **cambios}


def cortesia(**cambios) -> dict:
    datos = {
        "plan": "colaborador",
        "origen": "cortesia",
        "importe_centimos": 0,
        "motivo": "Voluntaria de la organización",
        "inicio_previsto": None,
    }
    return {**datos, **cambios}


def alta(c: TestClient, cuenta_id: int, datos: dict):
    return escribir(c, "POST", f"{BASE}/cuentas/{cuenta_id}/anualidades", json=datos)


def instante(iso: str) -> datetime:
    return datetime.fromisoformat(iso.replace("Z", "+00:00"))


def auditorias(base: str, accion: str) -> list[dict]:
    filas = consultar(
        base,
        "SELECT actor_tipo, actor_id, entidad, entidad_id, motivo, datos FROM auditoria "
        "WHERE accion = :a ORDER BY id",
        a=accion,
    )
    return [dict(f._mapping) for f in filas]


# ── Alta ───────────────────────────────────────────────────────────────────────────────────


def test_la_primera_alta_manual_crea_el_socio_0001_su_carnet_y_doce_meses(base, admin):
    cuenta_id = id_de(base)
    antes = datetime.now(UTC)
    r = alta(admin, cuenta_id, manual(cobrado_el="2026-12-01"))
    despues = datetime.now(UTC)
    assert r.status_code == 201, r.text
    ficha = r.json()
    assert (ficha["numero"], ficha["cuenta_id"], ficha["estado"]) == (1, cuenta_id, "activa")
    assert ficha["plan"] == {"codigo": "base", "nombre": "Base"}
    assert ficha["origen_alta"] == "manual"
    assert ficha["carnet_emitido_en"] is not None
    [anualidad] = ficha["anualidades"]
    inicio, fin = instante(anualidad["inicio"]), instante(anualidad["fin"])
    assert antes - timedelta(milliseconds=1) <= inicio <= despues
    assert fin == sumar_meses(inicio, 12)
    assert ficha["vigente_hasta"] == anualidad["fin"]
    assert anualidad | {"inicio": None, "fin": None, "registrada_en": None, "id": None} == {
        "id": None,
        "plan": {"codigo": "base", "nombre": "Base"},
        "inicio": None,
        "fin": None,
        "origen": "manual",
        "medio": "efectivo",
        "importe_centimos": 2000,
        "moneda": "EUR",
        "motivo": MOTIVO,
        "cobrado_el": "2026-12-01",
        "registrada_por": "admin",
        "registrada_en": None,
        "vigente": True,
        "revocada_en": None,
        "motivo_revocacion": None,
        "revocada_por": None,
    }
    # Un carnet vigente con solo la huella del token; el contador queda en 1.
    assert consultar(base, "SELECT count(*) FROM carnets WHERE revocado_en IS NULL")[0][0] == 1
    assert consultar(base, "SELECT valor FROM contadores WHERE nombre = 'socios'")[0][0] == 1
    # Auditoría: socio creado y anualidad registrada, con el administrador y los datos.
    [creado] = auditorias(base, "socio.creado")
    assert (creado["actor_tipo"], creado["entidad"], creado["entidad_id"]) == (
        "administrador",
        "socio",
        str(ficha["id"]),
    )
    assert creado["datos"] == {"numero": 1, "cuenta_id": cuenta_id}
    [registrada] = auditorias(base, "anualidad.registrada")
    assert registrada["motivo"] == MOTIVO
    assert registrada["datos"] == {
        "anualidad_id": anualidad["id"],
        "plan": "base",
        "origen": "manual",
        "medio": "efectivo",
        "importe_centimos": 2000,
        "inicio": anualidad["inicio"],
        "fin": anualidad["fin"],
        "cobrado_el": "2026-12-01",
    }


def test_la_cortesia_va_sin_importe_ni_medio_y_cambia_la_modalidad(base, admin):
    r = alta(admin, id_de(base), cortesia())
    assert r.status_code == 201, r.text
    ficha = r.json()
    [anualidad] = ficha["anualidades"]
    assert (anualidad["origen"], anualidad["medio"], anualidad["importe_centimos"]) == (
        "cortesia",
        None,
        0,
    )
    assert ficha["plan"]["codigo"] == "colaborador"
    assert ficha["origen_alta"] == "cortesia"


def test_una_renovacion_con_una_vigente_empieza_al_terminar_y_conserva_el_numero(base, admin):
    cuenta_id = id_de(base)
    primera = alta(admin, cuenta_id, manual()).json()
    fin_primera = primera["anualidades"][0]["fin"]
    # La ficha de la cuenta muestra el inicio de la siguiente.
    cuenta = admin.get(f"{BASE}/cuentas/{cuenta_id}").json()
    assert cuenta["membresia"] == {
        "socio_id": primera["id"],
        "numero": 1,
        "estado": "activa",
        "vigente_hasta": fin_primera,
        "inicio_siguiente": fin_primera,
    }
    r = alta(admin, cuenta_id, cortesia(inicio_previsto=fin_primera))
    assert r.status_code == 201, r.text
    ficha = r.json()
    assert ficha["numero"] == 1
    segunda, anterior = ficha["anualidades"]  # de la más reciente a la más antigua
    assert segunda["inicio"] == fin_primera
    assert instante(segunda["fin"]) == sumar_meses(instante(fin_primera), 12)
    assert (segunda["vigente"], anterior["vigente"]) == (False, True)
    # La vigencia se extiende por la cadena contigua; la modalidad mostrada es la vigente.
    assert ficha["vigente_hasta"] == segunda["fin"]
    assert ficha["plan"]["codigo"] == "base"
    assert consultar(base, "SELECT count(*) FROM socios")[0][0] == 1
    assert consultar(base, "SELECT count(*) FROM carnets")[0][0] == 1


def test_tras_caducar_la_renovacion_empieza_ahora(base, admin):
    cuenta_id = id_de(base)
    socio = alta(admin, cuenta_id, manual()).json()
    # La anualidad terminó hace un día (se mueve por SQL; nada se recalcula aparte).
    consultar(
        base,
        "UPDATE anualidades SET inicio = now() - interval '366 days', "
        "fin = now() - interval '1 day'",
    )
    ficha = admin.get(f"{BASE}/socios/{socio['id']}").json()
    assert (ficha["estado"], ficha["inicio_siguiente"], ficha["vigente_hasta"]) == (
        "caducada",
        None,
        None,
    )
    antes = datetime.now(UTC) - timedelta(milliseconds=1)
    r = alta(admin, cuenta_id, manual(medio="bizum"))
    assert r.status_code == 201, r.text
    nueva = r.json()["anualidades"][0]
    assert instante(nueva["inicio"]) >= antes
    assert r.json()["estado"] == "activa"


def test_una_fecha_de_cobro_antigua_se_admite_y_no_mueve_el_periodo(base, admin):
    antes = datetime.now(UTC) - timedelta(milliseconds=1)
    r = alta(admin, id_de(base), manual(medio="transferencia", cobrado_el="2020-01-15"))
    assert r.status_code == 201, r.text
    anualidad = r.json()["anualidades"][0]
    assert anualidad["cobrado_el"] == "2020-01-15"
    assert instante(anualidad["inicio"]) >= antes


def test_los_numeros_siguen_el_orden_de_las_altas(base, admin):
    otra = crear_cuenta(base, correo="luis@example.test", nombre="Luis")
    assert alta(admin, id_de(base), manual()).json()["numero"] == 1
    assert alta(admin, otra, cortesia()).json()["numero"] == 2


# ── Validación (400 con el campo) ──────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("datos", "etiqueta"),
    [
        (manual(motivo=""), "motivo"),
        (manual(motivo="  ab  "), "motivo"),
        (manual(motivo="x" * 501), "motivo"),
        (manual(medio=None), "medio de pago"),
        (manual(medio="tarjeta"), "medio de pago"),
        (manual(importe_centimos=0), "importe"),
        (manual(importe_centimos=-100), "importe"),
        (manual(importe_centimos=20.5), "importe"),
        (manual(importe_centimos="veinte"), "importe"),
        (manual(importe_centimos=100_000_001), "importe"),
        (cortesia(importe_centimos=500), "importe"),
        (cortesia(medio="efectivo"), "medio de pago"),
        (cortesia(cobrado_el="2026-12-01"), "fecha de cobro"),
        (manual(origen="stripe"), "origen"),
        (manual(plan="oro"), "modalidad"),
        (manual(cobrado_el="no-es-fecha"), "fecha de cobro"),
        (manual(inicio_previsto="2027-01-01T10:00:00"), "fecha de inicio"),
        ({k: v for k, v in manual().items() if k != "inicio_previsto"}, "fecha de inicio"),
    ],
)
def test_un_dato_no_valido_da_400_nombrando_el_campo(base, admin, datos, etiqueta):
    r = alta(admin, id_de(base), datos)
    assert (r.status_code, r.json()) == (400, {"error": f"Revisa el campo «{etiqueta}»."})
    assert consultar(base, "SELECT count(*) FROM anualidades")[0][0] == 0
    assert consultar(base, "SELECT count(*) FROM socios")[0][0] == 0
    assert consultar(base, "SELECT valor FROM contadores")[0][0] == 0


def test_una_fecha_de_cobro_futura_en_hora_peninsular_da_400(base, admin):
    manana = (datetime.now(MADRID) + timedelta(days=1)).date().isoformat()
    r = alta(admin, id_de(base), manual(cobrado_el=manana))
    assert (r.status_code, r.json()) == (400, {"error": "Revisa el campo «fecha de cobro»."})
    hoy = datetime.now(MADRID).date().isoformat()
    assert alta(admin, id_de(base), manual(cobrado_el=hoy)).status_code == 201


# ── Conflictos (409) ───────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("estado", "mensaje"),
    [("suspendida", "La cuenta está suspendida."), ("baja", "La cuenta está dada de baja.")],
)
def test_una_cuenta_que_no_esta_activa_da_409_con_el_motivo(base, admin, estado, mensaje):
    cuenta_id = crear_cuenta(base, correo="otra@example.test", estado=estado)
    r = alta(admin, cuenta_id, manual())
    assert (r.status_code, r.json()) == (409, {"error": mensaje})
    assert consultar(base, "SELECT count(*) FROM socios")[0][0] == 0


def test_un_inicio_previsto_distinto_da_409_y_un_doble_envio_crea_una_sola(base, admin):
    cuenta_id = id_de(base)
    assert alta(admin, cuenta_id, manual()).status_code == 201
    # El mismo envío otra vez («empezará ahora») ya no coincide: la primera lo cambió.
    r = alta(admin, cuenta_id, manual())
    assert (r.status_code, r.json()) == (409, INICIO_CAMBIADO)
    r = alta(admin, cuenta_id, manual(inicio_previsto="2030-01-01T00:00:00.000Z"))
    assert (r.status_code, r.json()) == (409, INICIO_CAMBIADO)
    assert consultar(base, "SELECT count(*) FROM anualidades")[0][0] == 1
    assert len(auditorias(base, "anualidad.registrada")) == 1


def test_un_inicio_previsto_sin_anualidades_da_409(base, admin):
    r = alta(admin, id_de(base), manual(inicio_previsto="2027-01-01T00:00:00.000Z"))
    assert (r.status_code, r.json()) == (409, INICIO_CAMBIADO)
    assert consultar(base, "SELECT count(*) FROM socios")[0][0] == 0
    assert consultar(base, "SELECT valor FROM contadores")[0][0] == 0


def test_una_cuenta_o_un_socio_que_no_existen_dan_404(admin):
    r = alta(admin, 999, manual())
    assert (r.status_code, r.json()) == (404, {"error": "La cuenta no existe."})
    r = admin.get(f"{BASE}/socios/999")
    assert (r.status_code, r.json()) == (404, {"error": "El socio no existe."})


# ── Ficha de la cuenta (013) ampliada ──────────────────────────────────────────────────────


def test_la_ficha_de_una_cuenta_sin_socio_lo_indica(base, admin):
    ficha = admin.get(f"{BASE}/cuentas/{id_de(base)}").json()
    assert ficha["membresia"] == {
        "socio_id": None,
        "numero": None,
        "estado": "sin_membresia",
        "vigente_hasta": None,
        "inicio_siguiente": None,
    }


def test_la_ficha_del_socio_no_lleva_huellas_ni_tokens(base, admin):
    ficha = alta(admin, id_de(base), manual()).json()
    texto = str(ficha)
    huella = consultar(base, "SELECT token_hash FROM carnets")[0][0]
    assert huella not in texto
    assert "token" not in texto
    assert set(ficha) >= {"telefono", "verificada", "invitacion_pendiente", "version"}


# ── Aislamiento ────────────────────────────────────────────────────────────────────────────

RUTAS = [("POST", f"{BASE}/cuentas/1/anualidades"), ("GET", f"{BASE}/socios/1")]


@pytest.mark.parametrize(("metodo", "ruta"), RUTAS)
def test_una_cookie_de_corredor_no_abre_las_rutas_de_socios(base, metodo, ruta):
    with crear_cliente(base, ip="203.0.113.21") as corredor:
        assert entrar_cuenta(corredor).status_code == 200
        r = corredor.request(metodo, ruta, json=manual())
    assert (r.status_code, r.json()) == (401, SIN_SESION)


def test_el_alta_sin_csrf_o_sin_origin_da_403(base, admin):
    ruta = f"{BASE}/cuentas/{id_de(base)}/anualidades"
    assert admin.post(ruta, json=manual()).status_code == 403
    r = escribir(admin, "POST", ruta, json=manual(), headers={"Origin": ""})
    assert r.status_code == 403
    assert consultar(base, "SELECT count(*) FROM anualidades")[0][0] == 0


@pytest.mark.parametrize(("metodo", "ruta"), RUTAS)
def test_con_el_area_apagada_las_rutas_de_socios_dan_404(base, metodo, ruta):
    with crear_cliente(base, area_activa="no") as c:
        assert entrar(c).status_code == 200
        r = escribir(c, metodo, ruta, json=manual())
    assert r.status_code == 404
