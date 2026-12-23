"""Feature 014 · Socios en el panel: alta manual o de cortesía (US1, R3, R16, P15, P23),
listado, ficha y exportación (US5, R15, R22), y suspender, reactivar y regenerar (US6, R6, R8).

La primera anualidad crea el socio con el número siguiente y su carnet; las siguientes se
encadenan. Nunca se presenta como un pago en línea. Escrituras con Origin → sesión → CSRF; una
cookie de corredor no abre nada de aquí.
"""

import csv
import io
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.models import Cuenta, Socio
from app.services import membresia
from app.services.errores import CONFLICTO_VERSION
from app.services.fechas import MADRID, a_iso
from app.services.membresia import sumar_meses
from tests.conftest import (
    CORREO_CUENTA,
    conceder,
    consultar,
    crear_admin,
    crear_cliente,
    crear_cuenta,
    entrar,
    entrar_cuenta,
    escribir,
    token_carnet,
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
        # Feature 015 · US7.9: campo aditivo; una anualidad manual no tiene pago de Stripe.
        "pago_id": None,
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

RUTAS = [
    ("POST", f"{BASE}/cuentas/1/anualidades"),
    ("GET", f"{BASE}/socios/1"),
    # US5: listado y exportación.
    ("GET", f"{BASE}/socios"),
    ("GET", f"{BASE}/socios/exportar"),
    # US6: suspender, reactivar y regenerar el carnet.
    ("POST", f"{BASE}/socios/1/suspender"),
    ("POST", f"{BASE}/socios/1/reactivar"),
    ("POST", f"{BASE}/socios/1/carnet/regenerar"),
    # US9: revocar una anualidad.
    ("POST", f"{BASE}/anualidades/1/revocar"),
]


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


# ── US5 · Listado, filtros, ficha y exportación (FR-031–FR-033, R15, R22, SC-007) ─────────

SOCIOS = f"{BASE}/socios"
EXPORTAR = f"{BASE}/socios/exportar"
ALTA_ANTIGUA = datetime(2026, 1, 15, 10, tzinfo=UTC)


def poblar(base: str) -> dict[str, dict]:
    """Un socio en cada situación del listado, más nombres con comodines y con fórmulas."""
    hace = datetime.now(UTC) - timedelta(days=400)
    gente = {
        "ana": ("Ana", "Prueba Peñasagra", CORREO_CUENTA, {}),
        "bea": ("Bea", "Colaboradora", "bea@example.test", {"plan": "colaborador"}),
        "carla": ("Carla", "Caducada", "carla@example.test", {"ahora": hace, "origen": "manual"}),
        "dora": ("Dora", "Suspendida", "dora@example.test", {}),
        "eva": ("Eva", "Revocada", "eva@example.test", {}),
        "fran": ("Fran", "Cuenta Suspendida", "fran@example.test", {}),
        "gema": ("Gema", "De Baja", "gema@example.test", {}),
        "hugo": ("Hugo", "Caduca Pronto", "hugo@example.test", {"origen": "manual"}),
        "formula": ("=SUMA(1;2)", "+Rara", "-raro@example.test", {}),
        "arroba": ("@Arroba", "\tTab", "arroba@example.test", {}),
        "retorno": ("\rRetorno", "Normal", "retorno@example.test", {}),
        "comodines": ("Por_100%", "Barra\\Invertida", "comodines@example.test", {}),
    }
    datos: dict[str, dict] = {}
    for clave, (nombre, apellidos, correo, kw) in gente.items():
        cuenta_id = (
            id_de(base)
            if correo == CORREO_CUENTA
            else crear_cuenta(base, correo=correo, nombre=nombre, apellidos=apellidos)
        )
        datos[clave] = conceder(base, cuenta_id, **kw)
    consultar(
        base,
        "UPDATE cuentas SET telefono = '600123123', talla_camiseta = 'M' WHERE correo = :c",
        c=CORREO_CUENTA,
    )
    consultar(
        base,
        "UPDATE socios SET renovacion = 'automatica' WHERE id = :s",
        s=datos["bea"]["socio_id"],
    )
    consultar(
        base,
        "UPDATE socios SET suspendido_en = now(), motivo_suspension = 'Prueba' WHERE id = :s",
        s=datos["dora"]["socio_id"],
    )
    consultar(
        base,
        "UPDATE anualidades SET revocada_en = now(), motivo_revocacion = 'Prueba' "
        "WHERE socio_id = :s",
        s=datos["eva"]["socio_id"],
    )
    consultar(
        base,
        "UPDATE cuentas SET estado = 'suspendida', suspendida_en = now() WHERE id = :c",
        c=datos["fran"]["cuenta_id"],
    )
    consultar(
        base,
        "UPDATE cuentas SET estado = 'baja', baja_en = now(), nombre = '', apellidos = '', "
        "correo = 'baja-' || id || '@baja.invalid' WHERE id = :c",
        c=datos["gema"]["cuenta_id"],
    )
    consultar(
        base,
        "UPDATE anualidades SET fin = now() + interval '3 days' WHERE socio_id = :s",
        s=datos["hugo"]["socio_id"],
    )
    consultar(
        base,
        "UPDATE socios SET creado_en = :t WHERE id = :s",
        t=ALTA_ANTIGUA,
        s=datos["carla"]["socio_id"],
    )
    return datos


def recuento_directo(base: str) -> dict[int, dict]:
    """Cada socio calculado en Python con `calcular` (R1), independiente de las consultas SQL."""
    ahora = datetime.now(UTC)
    engine = create_engine(base)
    with Session(engine) as db:
        planes = membresia.planes_por_id(db)
        socios = {}
        for socio in db.scalars(select(Socio)).all():
            cuenta = db.get(Cuenta, socio.cuenta_id)
            anualidades = membresia.anualidades_de(db, socio.id)
            e = membresia.calcular(socio, anualidades, planes, ahora)
            primera = min(anualidades, key=lambda a: a.id) if anualidades else None
            socios[socio.id] = {
                "numero": socio.numero,
                "texto": f"{cuenta.nombre} {cuenta.apellidos} {cuenta.correo}".lower(),
                "estado": e.estado,
                "estado_cuenta": cuenta.estado,
                "plan": e.plan.codigo if e.plan else None,
                "renovacion": socio.renovacion,
                "origen_alta": primera.origen if primera else None,
                "alta": socio.creado_en.astimezone(MADRID).date(),
                "vencimiento": e.vencimiento,
            }
    engine.dispose()
    return socios


def cumple(s: dict, f: dict) -> bool:
    ahora = datetime.now(UTC)
    venc = s["vencimiento"].astimezone(MADRID).date() if s["vencimiento"] else None
    q = f.get("q", "").strip().lower()
    reglas = [
        not q or q in s["texto"] or (q.isdigit() and int(q) == s["numero"]),
        all(
            s[k] == f[k]
            for k in ("estado", "estado_cuenta", "plan", "renovacion", "origen_alta")
            if k in f
        ),
        "alta_desde" not in f or s["alta"] >= date.fromisoformat(f["alta_desde"]),
        "alta_hasta" not in f or s["alta"] <= date.fromisoformat(f["alta_hasta"]),
        "vence_desde" not in f
        or (venc is not None and venc >= date.fromisoformat(f["vence_desde"])),
        "vence_hasta" not in f
        or (venc is not None and venc <= date.fromisoformat(f["vence_hasta"])),
        "caducan_en_dias" not in f
        or (
            s["estado"] == "activa"
            and s["vencimiento"] <= ahora + timedelta(days=f["caducan_en_dias"])
        ),
    ]
    return all(reglas)


def ids_del_listado(admin: TestClient, filtros: dict) -> tuple[int, list[int]]:
    r = admin.get(SOCIOS, params={**filtros, "limite": 100})
    assert r.status_code == 200, (filtros, r.text)
    cuerpo = r.json()
    return cuerpo["total"], [e["id"] for e in cuerpo["elementos"]]


def test_cada_filtro_da_el_mismo_total_que_un_recuento_directo(base, admin):
    datos = poblar(base)
    hoy = datetime.now(MADRID).date()
    directo = recuento_directo(base)
    dia_hugo = directo[datos["hugo"]["socio_id"]]["vencimiento"].astimezone(MADRID).date()
    casos: list[dict] = [
        {},
        *(
            {"estado": e}
            for e in ("sin_membresia", "pendiente", "activa", "caducada", "suspendida")
        ),
        *({"estado_cuenta": e} for e in ("activa", "suspendida", "baja")),
        {"plan": "base"},
        {"plan": "colaborador"},
        {"renovacion": "manual"},
        {"renovacion": "automatica"},
        {"origen_alta": "manual"},
        {"origen_alta": "cortesia"},
        {"origen_alta": "stripe"},
        {"alta_desde": "2026-01-01", "alta_hasta": "2026-01-31"},
        {"alta_desde": hoy.isoformat()},
        {"vence_desde": dia_hugo.isoformat(), "vence_hasta": dia_hugo.isoformat()},
        {"vence_hasta": hoy.isoformat()},
        {"caducan_en_dias": 7},
        {"caducan_en_dias": 366},
        {"estado": "activa", "estado_cuenta": "activa", "caducan_en_dias": 30},
        {"q": "ana"},
        {"q": "EXAMPLE.TEST"},
        {"q": f"{datos['carla']['numero']:04d}"},
        {"q": str(datos["dora"]["numero"])},
        {"q": "peñasagra"},
    ]
    for filtros in casos:
        esperados = sorted(
            (s for s in directo.values() if cumple(s, filtros)), key=lambda s: s["numero"]
        )
        total, ids = ids_del_listado(admin, filtros)
        numeros = [directo[i]["numero"] for i in ids]
        assert total == len(esperados), filtros
        assert numeros == [s["numero"] for s in esperados], filtros
    # Algunos totales a mano, para que el recuento no se valide solo a sí mismo.
    assert ids_del_listado(admin, {"estado": "suspendida"})[1] == [datos["dora"]["socio_id"]]
    assert ids_del_listado(admin, {"estado": "sin_membresia"})[1] == [datos["eva"]["socio_id"]]
    assert ids_del_listado(admin, {"caducan_en_dias": 7})[1] == [datos["hugo"]["socio_id"]]
    assert ids_del_listado(admin, {"estado_cuenta": "baja"})[1] == [datos["gema"]["socio_id"]]
    assert ids_del_listado(admin, {"alta_hasta": "2026-01-31"})[1] == [datos["carla"]["socio_id"]]


@pytest.mark.parametrize(
    ("q", "quien"),
    [("%", "comodines"), ("_", "comodines"), ("\\", "comodines"), ("por_100%", "comodines")],
)
def test_los_comodines_se_buscan_como_texto(base, admin, q, quien):
    datos = poblar(base)
    assert ids_del_listado(admin, {"q": q})[1] == [datos[quien]["socio_id"]]


def test_el_orden_por_numero_es_estable_entre_paginas(base, admin):
    poblar(base)
    vistos = []
    for desplazamiento in range(0, 12, 5):
        r = admin.get(SOCIOS, params={"limite": 5, "desplazamiento": desplazamiento}).json()
        assert (r["total"], r["limite"], r["desplazamiento"]) == (12, 5, desplazamiento)
        vistos += [e["numero"] for e in r["elementos"]]
    assert vistos == list(range(1, 13))


def test_las_filas_del_listado(base, admin):
    datos = poblar(base)
    [fila] = admin.get(SOCIOS, params={"q": "carla"}).json()["elementos"]
    assert fila == {
        "id": datos["carla"]["socio_id"],
        "cuenta_id": datos["carla"]["cuenta_id"],
        "numero": datos["carla"]["numero"],
        "nombre": "Carla",
        "apellidos": "Caducada",
        "correo": "carla@example.test",
        "plan": {"codigo": "base", "nombre": "Base"},
        "estado": "caducada",
        "estado_cuenta": "activa",
        "alta": "2026-01-15T10:00:00.000Z",
        "vencimiento": fila["vencimiento"],
        "renovacion": "manual",
        "origen_alta": "manual",
    }
    assert instante(fila["vencimiento"]) == datos["carla"]["fin"]


@pytest.mark.parametrize(
    ("params", "campo"),
    [
        ({"limite": 101}, "resultados por página"),
        ({"limite": 0}, "resultados por página"),
        ({"desplazamiento": -1}, "página"),
        ({"alta_desde": "2026-02-01", "alta_hasta": "2026-01-31"}, "alta hasta"),
        ({"vence_desde": "2026-02-01", "vence_hasta": "2026-01-31"}, "vencimiento hasta"),
        ({"caducan_en_dias": 0}, "caducan en días"),
        ({"caducan_en_dias": 367}, "caducan en días"),
        ({"estado": "desconocido"}, "estado"),
        ({"estado_cuenta": "borrada"}, "estado de la cuenta"),
        ({"plan": "oro"}, "modalidad"),
        ({"origen_alta": "regalo"}, "origen del alta"),
        ({"alta_desde": "15/01/2026"}, "alta desde"),
        ({"q": "x" * 101}, "búsqueda"),
    ],
)
def test_filtros_no_validos_dan_400(base, admin, params, campo):
    esperado = {"error": f"Revisa el campo «{campo}»."}
    r = admin.get(SOCIOS, params=params)
    assert (r.status_code, r.json()) == (400, esperado)
    if "limite" not in params and "desplazamiento" not in params:
        r = admin.get(EXPORTAR, params=params)
        assert (r.status_code, r.json()) == (400, esperado)
    # Una petición rechazada no deja auditoría de exportación.
    assert auditorias(base, "socios.exportados") == []


def test_la_ficha_muestra_todo_el_historial(base, admin):
    cuenta_id = id_de(base)
    primera = alta(admin, cuenta_id, manual(cobrado_el="2026-12-01")).json()
    segunda = alta(admin, cuenta_id, cortesia(inicio_previsto=primera["inicio_siguiente"])).json()
    revocada = segunda["anualidades"][0]
    admin_id = consultar(base, "SELECT id FROM administradores WHERE usuario = 'admin'")[0][0]
    consultar(
        base,
        "UPDATE anualidades SET revocada_en = now(), motivo_revocacion = 'Registrada por error', "
        "revocada_por = :a WHERE id = :id",
        a=admin_id,
        id=revocada["id"],
    )
    r = admin.get(f"{SOCIOS}/{primera['id']}")
    assert r.status_code == 200, r.text
    ficha = r.json()
    assert [a["id"] for a in ficha["anualidades"]] == [
        revocada["id"],
        primera["anualidades"][0]["id"],
    ]
    anulada, vigente = ficha["anualidades"]
    assert (anulada["revocada_por"], anulada["motivo_revocacion"]) == (
        "admin",
        "Registrada por error",
    )
    assert anulada["revocada_en"] is not None and anulada["vigente"] is False
    assert (anulada["origen"], anulada["registrada_por"]) == ("cortesia", "admin")
    assert (vigente["origen"], vigente["medio"], vigente["cobrado_el"]) == (
        "manual",
        "efectivo",
        "2026-12-01",
    )
    assert vigente["vigente"] is True and vigente["revocada_por"] is None
    # Sin la revocada, la vigencia y la siguiente anualidad vuelven al fin de la primera.
    assert ficha["vigente_hasta"] == ficha["inicio_siguiente"] == vigente["fin"]
    emitido = consultar(base, "SELECT creado_en FROM carnets WHERE socio_id = :s", s=ficha["id"])
    assert ficha["carnet_emitido_en"] == a_iso(emitido[0][0])
    acciones = [a["accion"] for a in ficha["ultimas_acciones"]]
    assert acciones.count("anualidad.registrada") == 2 and "socio.creado" in acciones
    assert all(a["actor"] == "admin" for a in ficha["ultimas_acciones"])


def leer_csv(r) -> list[list[str]]:
    assert r.content.startswith(b"\xef\xbb\xbf"), r.content[:10]
    texto = r.content.decode("utf-8-sig")
    assert texto.endswith("\r\n") and "\n" not in texto.replace("\r\n", "").replace("\r", "")
    return list(csv.reader(io.StringIO(texto, newline=""), delimiter=";"))


def test_la_exportacion_es_un_csv_seguro_para_una_hoja_de_calculo(base, admin):
    datos = poblar(base)
    r = admin.get(EXPORTAR)
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "text/csv; charset=utf-8"
    hoy = datetime.now(MADRID).date().isoformat()
    assert r.headers["content-disposition"] == f'attachment; filename="socios-{hoy}.csv"'
    assert r.headers["cache-control"] == "no-store"
    filas = leer_csv(r)
    assert filas[0] == [
        "Número",
        "Nombre",
        "Apellidos",
        "Correo",
        "Modalidad",
        "Estado de la membresía",
        "Estado de la cuenta",
        "Alta inicial",
        "Vencimiento",
        "Renovación",
        "Origen del alta",
    ]
    assert len(filas) == 13
    por_numero = {f[0]: f for f in filas[1:]}
    ana = por_numero[f"{datos['ana']['numero']:04d}"]
    dia = lambda t: t.astimezone(MADRID).strftime("%d/%m/%Y")  # noqa: E731
    assert ana == [
        f"{datos['ana']['numero']:04d}",
        "Ana",
        "Prueba Peñasagra",
        CORREO_CUENTA,
        "Base",
        "Activa",
        "Activa",
        dia(datetime.now(UTC)),
        dia(datos["ana"]["fin"]),
        "Manual",
        "Cortesía",
    ]
    estados = {f[0]: (f[5], f[6], f[9], f[10]) for f in filas[1:]}
    numero = lambda k: f"{datos[k]['numero']:04d}"  # noqa: E731
    assert estados[numero("bea")] == ("Activa", "Activa", "Automática", "Cortesía")
    assert estados[numero("carla")] == (
        "Caducada",
        "Activa",
        "Manual",
        "Registrada por administración",
    )
    assert estados[numero("dora")][0] == "Suspendida"
    assert estados[numero("eva")][0] == "Sin membresía"
    assert estados[numero("fran")][1] == "Suspendida"
    assert estados[numero("gema")][1] == "Dada de baja"
    assert por_numero[numero("carla")][7] == "15/01/2026"
    assert por_numero[numero("eva")][8] == ""
    # Las celdas que empezarían una fórmula llevan un apóstrofo y se leen como texto.
    formula = por_numero[numero("formula")]
    assert formula[1:4] == ["'=SUMA(1;2)", "'+Rara", "'-raro@example.test"]
    assert por_numero[numero("arroba")][1:3] == ["'@Arroba", "'\tTab"]
    assert por_numero[numero("retorno")][1] == "'\rRetorno"
    # Datos mínimos: ni teléfono ni tallas.
    assert "600123123" not in r.text and ";M;" not in r.text


def test_cada_exportacion_queda_auditada_una_vez_sin_el_texto_buscado(base, admin):
    datos = poblar(base)
    r = admin.get(EXPORTAR, params={"q": "ana", "estado": "activa"})
    assert len(leer_csv(r)) == 2
    r = admin.get(EXPORTAR, params={"q": "nadie-se-llama-asi"})
    assert leer_csv(r) == [leer_csv(r)[0]]
    r = admin.get(EXPORTAR, params={"alta_desde": "2026-01-01", "alta_hasta": "2026-01-31"})
    assert [f[0] for f in leer_csv(r)[1:]] == [f"{datos['carla']['numero']:04d}"]
    admin_id = consultar(base, "SELECT id FROM administradores WHERE usuario = 'admin'")[0][0]
    registros = auditorias(base, "socios.exportados")
    assert [
        (a["actor_tipo"], a["actor_id"], a["entidad"], a["entidad_id"], a["motivo"])
        for a in registros
    ] == [("administrador", admin_id, "exportacion", "socios", None)] * 3
    assert [a["datos"] for a in registros] == [
        {"filtros": {"estado": "activa", "busqueda": True}, "filas": 1},
        {"filtros": {"busqueda": True}, "filas": 0},
        {"filtros": {"alta_desde": "2026-01-01", "alta_hasta": "2026-01-31"}, "filas": 1},
    ]
    assert "ana" not in str(registros) and "nadie" not in str(registros)


# ── US6 · Suspender, reactivar y regenerar el carnet (FR-034, FR-035, R6, R8) ─────────────

VERIFICAR = "/api/area/verificar/"


def accion_socio(admin: TestClient, socio_id: int, que: str, motivo: str = "Impago", **extra):
    return escribir(admin, "POST", f"{SOCIOS}/{socio_id}/{que}", json={"motivo": motivo, **extra})


def resultado(base: str, token: str, ip: str = "198.51.100.60") -> str:
    with crear_cliente(base, ip=ip) as c:
        return c.get(VERIFICAR + token).json()["resultado"]


def estado_en_yo(base: str) -> str:
    with crear_cliente(base, ip="203.0.113.40") as c:
        assert entrar_cuenta(c).status_code == 200
        return c.get("/api/area/yo").json()["membresia"]["estado"]


def fila_socio(base: str, socio_id: int) -> dict:
    return dict(consultar(base, "SELECT * FROM socios WHERE id = :s", s=socio_id)[0]._mapping)


def test_suspender_tiene_efecto_en_la_siguiente_comprobacion(base, admin):
    s = conceder(base, id_de(base))
    token = token_carnet(base, s["socio_id"])
    assert resultado(base, token) == "activo"
    r = accion_socio(admin, s["socio_id"], "suspender", "  Impago de la cuota  ", version=1)
    assert r.status_code == 200, r.text
    ficha = r.json()
    assert (ficha["estado"], ficha["motivo_suspension"], ficha["version"]) == (
        "suspendida",
        "Impago de la cuota",
        2,
    )
    fila = fila_socio(base, s["socio_id"])
    assert fila["suspendido_en"] is not None and fila["motivo_suspension"] == "Impago de la cuota"
    assert ficha["suspendido_en"] == a_iso(fila["suspendido_en"])
    admin_id = consultar(base, "SELECT id FROM administradores WHERE usuario = 'admin'")[0][0]
    [registro] = auditorias(base, "socio.suspendido")
    assert registro == {
        "actor_tipo": "administrador",
        "actor_id": admin_id,
        "entidad": "socio",
        "entidad_id": str(s["socio_id"]),
        "motivo": "Impago de la cuota",
        "datos": {},
    }
    # El verificador y el área del corredor lo ven en la petición siguiente.
    assert resultado(base, token) == "no_activo"
    assert estado_en_yo(base) == "suspendida"


def test_reactivar_vuelve_a_activo_sin_crear_anualidades(base, admin):
    s = conceder(base, id_de(base))
    token = token_carnet(base, s["socio_id"])
    assert accion_socio(admin, s["socio_id"], "suspender", version=1).status_code == 200
    antes = consultar(base, "SELECT id, inicio, fin FROM anualidades ORDER BY id")
    r = accion_socio(admin, s["socio_id"], "reactivar", "Pagado en mano", version=2)
    assert r.status_code == 200, r.text
    ficha = r.json()
    assert (ficha["estado"], ficha["suspendido_en"], ficha["motivo_suspension"]) == (
        "activa",
        None,
        None,
    )
    assert ficha["version"] == 3
    assert consultar(base, "SELECT id, inicio, fin FROM anualidades ORDER BY id") == antes
    [registro] = auditorias(base, "socio.reactivado")
    assert (registro["motivo"], registro["entidad_id"]) == ("Pagado en mano", str(s["socio_id"]))
    assert resultado(base, token) == "activo"
    assert estado_en_yo(base) == "activa"


def test_los_conflictos_no_cambian_nada(base, admin):
    s = conceder(base, id_de(base))
    socio_id = s["socio_id"]
    # Reactivar una membresía que no está suspendida.
    r = accion_socio(admin, socio_id, "reactivar", version=1)
    assert (r.status_code, r.json()) == (409, {"error": "La membresía no está suspendida."})
    assert accion_socio(admin, socio_id, "suspender", version=1).status_code == 200
    antes = fila_socio(base, socio_id)
    # Una versión vieja: otra persona cambió la ficha.
    r = accion_socio(admin, socio_id, "reactivar", version=1)
    assert (r.status_code, r.json()) == (409, {"error": CONFLICTO_VERSION})
    # Suspender una ya suspendida.
    r = accion_socio(admin, socio_id, "suspender", "Otro motivo", version=2)
    assert (r.status_code, r.json()) == (409, {"error": "La membresía ya está suspendida."})
    assert fila_socio(base, socio_id) == antes
    assert len(auditorias(base, "socio.suspendido")) == 1
    assert auditorias(base, "socio.reactivado") == []


def test_regenerar_invalida_el_qr_anterior(base, admin):
    s = conceder(base, id_de(base))
    anterior = token_carnet(base, s["socio_id"])
    [carnet_anterior] = consultar(base, "SELECT id, creado_en FROM carnets")
    r = accion_socio(admin, s["socio_id"], "carnet/regenerar", "Ha perdido el móvil")
    assert r.status_code == 200, r.text
    nuevo = token_carnet(base, s["socio_id"])
    assert nuevo != anterior
    assert resultado(base, anterior) == "no_activo"
    assert resultado(base, nuevo, ip="198.51.100.61") == "activo"
    vigente = consultar(base, "SELECT id, creado_en FROM carnets WHERE revocado_en IS NULL")
    assert [f.id for f in vigente] != [carnet_anterior.id]
    assert r.json()["carnet_emitido_en"] == a_iso(vigente[0].creado_en)
    [registro] = auditorias(base, "carnet.regenerado")
    assert (registro["actor_tipo"], registro["motivo"]) == ("administrador", "Ha perdido el móvil")
    assert registro["datos"] == {
        "carnet_anterior": carnet_anterior.id,
        "carnet_nuevo": vigente[0].id,
        "causa": "panel",
    }
    # La regeneración no toca la membresía ni la versión de la ficha.
    assert r.json()["version"] == 1 and r.json()["estado"] == "activa"


def test_con_la_cuenta_dada_de_baja_no_hay_acciones(base, admin):
    s = conceder(base, id_de(base))
    consultar(
        base,
        "UPDATE cuentas SET estado = 'baja', baja_en = now(), nombre = '', apellidos = '', "
        "correo = 'baja-' || id || '@baja.invalid' WHERE id = :c",
        c=s["cuenta_id"],
    )
    esperado = (409, {"error": "La cuenta está dada de baja."})
    for que, extra in (("carnet/regenerar", {}), ("suspender", {"version": 1})):
        r = accion_socio(admin, s["socio_id"], que, **extra)
        assert (r.status_code, r.json()) == esperado, que
    assert consultar(base, "SELECT count(*) FROM carnets")[0][0] == 1
    assert fila_socio(base, s["socio_id"])["version"] == 1


@pytest.mark.parametrize("motivo", ["ab", "   ab   ", "x" * 501, ""])
@pytest.mark.parametrize(
    ("que", "extra"),
    [("suspender", {"version": 1}), ("reactivar", {"version": 1}), ("carnet/regenerar", {})],
)
def test_un_motivo_de_menos_de_3_o_mas_de_500_caracteres_da_400(base, admin, motivo, que, extra):
    s = conceder(base, id_de(base))
    antes = fila_socio(base, s["socio_id"])
    r = accion_socio(admin, s["socio_id"], que, motivo, **extra)
    assert (r.status_code, r.json()) == (400, {"error": "Revisa el campo «motivo»."})
    assert fila_socio(base, s["socio_id"]) == antes
    assert consultar(base, "SELECT count(*) FROM carnets")[0][0] == 1


def test_sin_version_o_con_campos_de_mas_da_400(base, admin):
    s = conceder(base, id_de(base))
    r = accion_socio(admin, s["socio_id"], "suspender")
    assert (r.status_code, r.json()) == (400, {"error": "Revisa el campo «versión»."})
    r = accion_socio(admin, s["socio_id"], "carnet/regenerar", token="x")
    assert r.status_code == 400


@pytest.mark.parametrize(
    ("que", "extra"),
    [("suspender", {"version": 1}), ("reactivar", {"version": 1}), ("carnet/regenerar", {})],
)
def test_un_socio_que_no_existe_da_404(admin, que, extra):
    r = accion_socio(admin, 999, que, **extra)
    assert (r.status_code, r.json()) == (404, {"error": "El socio no existe."})


def test_las_acciones_sin_csrf_dan_403(base, admin):
    s = conceder(base, id_de(base))
    r = admin.post(f"{SOCIOS}/{s['socio_id']}/suspender", json={"motivo": "Impago", "version": 1})
    assert r.status_code == 403
    assert fila_socio(base, s["socio_id"])["suspendido_en"] is None


# ── Resumen del área (US8, research R15, SC-006) ───────────────────────────────────────────

RESUMEN = f"{BASE}/resumen"
INDICADORES = ("vigentes", "caducan_7", "caducan_30", "caducados", "suspendidos")
FECHAS_AL_REVES = {"error": "La fecha «desde» no puede ser posterior a «hasta»."}


def indicadores(socios: dict) -> dict[str, dict]:
    """Todos los indicadores del bloque, con las altas por origen como `altas.<origen>`."""
    return {
        **{k: socios[k] for k in INDICADORES},
        **{f"altas.{o}": socios["altas"][o] for o in ("stripe", "manual", "cortesia")},
    }


def test_el_resumen_conserva_lo_de_la_013_y_anade_los_socios(base, admin):
    r = admin.get(RESUMEN)
    assert r.status_code == 200, r.text
    cuerpo = r.json()
    # Feature 015 · US7 (FR-046): el bloque `cuotas` es aditivo (test_admin_pagos.py).
    # Feature 017 · US8 (FR-037–FR-039): `avisos` y `procesos` también (test_avisos_resumen.py).
    # Feature 018 · US7 (FR-029): y `ventajas` (test_ventajas_listados.py).
    # Feature 019 (FR-047): y `pasaporte` (test_pasaporte_revision.py).
    # Feature 020 (FR-039): y `quedadas` (test_quedadas_panel.py).
    # Feature 022 (FR-040): y `articulos` (test_articulos_panel.py).
    assert set(cuerpo) == {
        "cuentas",
        "correos",
        "worker",
        "socios",
        "cuotas",
        "avisos",
        "procesos",
        "ventajas",
        "pasaporte",
        "quedadas",
        "articulos",
    }
    assert cuerpo["cuentas"]["total"] == 1
    assert set(cuerpo["socios"]) == {*INDICADORES, "periodo", "altas"}
    assert set(cuerpo["socios"]["altas"]) == {"stripe", "manual", "cortesia"}
    for clave, indicador in indicadores(cuerpo["socios"]).items():
        assert set(indicador) == {"total", "filtro"}, clave
        assert indicador["total"] == 0, clave


def test_cada_indicador_coincide_con_un_recuento_directo_y_con_su_listado(base, admin):
    datos = poblar(base)
    directo = recuento_directo(base)
    socios = admin.get(RESUMEN).json()["socios"]
    hoy = datetime.now(MADRID).date()
    periodo = {"alta_desde": (hoy - timedelta(days=29)).isoformat(), "alta_hasta": hoy.isoformat()}
    vigentes = {"estado": "activa", "estado_cuenta": "activa"}
    assert {k: v["filtro"] for k, v in indicadores(socios).items()} == {
        "vigentes": vigentes,
        "caducan_7": {**vigentes, "caducan_en_dias": 7},
        "caducan_30": {**vigentes, "caducan_en_dias": 30},
        "caducados": {"estado": "caducada"},
        "suspendidos": {"estado": "suspendida"},
        "altas.stripe": {"origen_alta": "stripe", **periodo},
        "altas.manual": {"origen_alta": "manual", **periodo},
        "altas.cortesia": {"origen_alta": "cortesia", **periodo},
    }
    for clave, indicador in indicadores(socios).items():
        esperados = [s for s in directo.values() if cumple(s, indicador["filtro"])]
        total, _ = ids_del_listado(admin, indicador["filtro"])
        assert indicador["total"] == len(esperados) == total, clave
    # Algunos totales a mano: Fran (cuenta suspendida) y Gema (de baja) no son vigentes; Carla
    # se dio de alta hace casi un año y queda fuera del periodo.
    assert socios["vigentes"]["total"] == 7
    assert ids_del_listado(admin, socios["caducan_7"]["filtro"])[1] == [datos["hugo"]["socio_id"]]
    assert ids_del_listado(admin, socios["caducados"]["filtro"])[1] == [datos["carla"]["socio_id"]]
    assert ids_del_listado(admin, socios["suspendidos"]["filtro"])[1] == [datos["dora"]["socio_id"]]
    assert ids_del_listado(admin, socios["altas"]["manual"]["filtro"])[1] == [
        datos["hugo"]["socio_id"]
    ]
    assert socios["altas"]["stripe"]["total"] == 0


def test_el_periodo_por_defecto_son_los_ultimos_30_dias_y_se_puede_elegir_otro(base, admin):
    datos = poblar(base)
    hoy = datetime.now(MADRID).date()
    hace_29 = (hoy - timedelta(days=29)).isoformat()
    assert admin.get(RESUMEN).json()["socios"]["periodo"] == {
        "desde": hace_29,
        "hasta": hoy.isoformat(),
    }
    enero = admin.get(RESUMEN, params={"desde": "2026-01-01", "hasta": "2026-01-31"}).json()
    socios = enero["socios"]
    assert socios["periodo"] == {"desde": "2026-01-01", "hasta": "2026-01-31"}
    # Solo cambian las altas: Carla, manual, entró en enero; los demás, hoy.
    assert socios["altas"]["manual"] == {
        "total": 1,
        "filtro": {"origen_alta": "manual", "alta_desde": "2026-01-01", "alta_hasta": "2026-01-31"},
    }
    assert ids_del_listado(admin, socios["altas"]["manual"]["filtro"])[1] == [
        datos["carla"]["socio_id"]
    ]
    assert socios["altas"]["cortesia"]["total"] == 0
    assert socios["vigentes"]["total"] == 7
    # Con una sola fecha, la otra es la del periodo por defecto.
    solo_desde = admin.get(RESUMEN, params={"desde": "2026-01-01"}).json()["socios"]
    assert solo_desde["periodo"] == {"desde": "2026-01-01", "hasta": hoy.isoformat()}
    assert solo_desde["altas"]["manual"]["total"] == 2
    assert admin.get(RESUMEN, params={"hasta": hoy.isoformat()}).json()["socios"]["periodo"] == {
        "desde": hace_29,
        "hasta": hoy.isoformat(),
    }


@pytest.mark.parametrize(
    ("params", "error"),
    [
        ({"desde": "2026-12-02", "hasta": "2026-12-01"}, FECHAS_AL_REVES),
        ({"desde": "2999-01-01"}, FECHAS_AL_REVES),
        ({"desde": "ayer"}, {"error": "Revisa el campo «desde»."}),
        ({"hasta": "31/12/2026"}, {"error": "Revisa el campo «hasta»."}),
    ],
)
def test_un_periodo_no_valido_da_400(base, admin, params, error):
    r = admin.get(RESUMEN, params=params)
    assert (r.status_code, r.json()) == (400, error)


# ── US9 · Revocar una anualidad (FR-036, research R7) ──────────────────────────────────────

YA_REVOCADA = {"error": "La anualidad ya está revocada."}


def revocar(
    admin: TestClient, anualidad_id: int, motivo: str = "Alta duplicada por error", **extra
):
    return escribir(
        admin,
        "POST",
        f"{BASE}/anualidades/{anualidad_id}/revocar",
        json={"motivo": motivo, **extra},
    )


def fila_anualidad(base: str, anualidad_id: int) -> dict:
    return dict(
        consultar(base, "SELECT * FROM anualidades WHERE id = :a", a=anualidad_id)[0]._mapping
    )


def test_revocar_la_vigente_la_conserva_marcada_y_auditada(base, admin):
    s = conceder(base, id_de(base))
    token = token_carnet(base, s["socio_id"])
    assert resultado(base, token) == "activo"
    r = revocar(admin, s["anualidad_id"])
    assert r.status_code == 200, r.text
    ficha = r.json()
    # La respuesta es la ficha del socio: sin membresía, con su número y el historial completo.
    assert (ficha["id"], ficha["numero"], ficha["estado"]) == (s["socio_id"], 1, "sin_membresia")
    assert ficha["vigente_hasta"] is None
    [anualidad] = ficha["anualidades"]
    assert anualidad["id"] == s["anualidad_id"]
    assert anualidad["vigente"] is False
    assert anualidad["motivo_revocacion"] == "Alta duplicada por error"
    assert anualidad["revocada_por"] == "admin"
    fila = fila_anualidad(base, s["anualidad_id"])
    assert fila["revocada_en"] is not None
    assert anualidad["revocada_en"] == a_iso(fila["revocada_en"])
    assert fila["motivo_revocacion"] == "Alta duplicada por error"
    admin_id = consultar(base, "SELECT id FROM administradores WHERE usuario = 'admin'")[0][0]
    assert fila["revocada_por"] == admin_id
    # Nunca se borra: las fechas, el origen y el importe siguen como estaban.
    assert (fila["inicio"], fila["fin"], fila["origen"]) == (s["inicio"], s["fin"], "cortesia")
    assert consultar(base, "SELECT count(*) FROM anualidades")[0][0] == 1
    [registro] = auditorias(base, "anualidad.revocada")
    assert registro == {
        "actor_tipo": "administrador",
        "actor_id": admin_id,
        "entidad": "socio",
        "entidad_id": str(s["socio_id"]),
        "motivo": "Alta duplicada por error",
        "datos": {"anualidad_id": s["anualidad_id"]},
    }
    assert ficha["ultimas_acciones"][0]["accion"] == "anualidad.revocada"
    # Deja de contar al instante: el verificador y el área ya no la reconocen.
    assert resultado(base, token, ip="198.51.100.61") == "no_activo"
    assert estado_en_yo(base) == "sin_membresia"
    # El socio conserva su número y su carnet (la membresía, no el carnet, es lo que no vale).
    assert fila_socio(base, s["socio_id"])["numero"] == 1
    assert consultar(base, "SELECT count(*) FROM carnets WHERE revocado_en IS NULL")[0][0] == 1


def test_con_una_anterior_ya_terminada_el_socio_queda_caducado(base, admin):
    cuenta_id = id_de(base)
    vieja = conceder(base, cuenta_id, ahora=datetime.now(UTC) - timedelta(days=400))
    nueva = conceder(base, cuenta_id)
    assert nueva["socio_id"] == vieja["socio_id"]
    ficha = revocar(admin, nueva["anualidad_id"]).json()
    assert (ficha["estado"], ficha["numero"]) == ("caducada", vieja["numero"])
    assert [a["revocada_en"] is not None for a in ficha["anualidades"]] == [True, False]


def test_revocar_una_intermedia_corta_la_cadena_y_la_siguiente_empieza_tras_la_vigente(base, admin):
    cuenta_id = id_de(base)
    a = conceder(base, cuenta_id)
    b = conceder(base, cuenta_id)
    c = conceder(base, cuenta_id)
    assert (b["inicio"], c["inicio"]) == (a["fin"], b["fin"])
    antes = admin.get(f"{SOCIOS}/{a['socio_id']}").json()
    assert antes["vigente_hasta"] == a_iso(c["fin"])
    ficha = revocar(admin, b["anualidad_id"]).json()
    # Sin B, la cadena contigua termina con A; C queda suelta y no la alarga.
    assert ficha["estado"] == "activa"
    assert ficha["vigente_hasta"] == a_iso(a["fin"])
    # La siguiente empieza tras el mayor `fin` no revocado (el de C), nunca dentro de B.
    assert ficha["inicio_siguiente"] == a_iso(c["fin"])
    revocar(admin, c["anualidad_id"])
    tras = admin.get(f"{SOCIOS}/{a['socio_id']}").json()
    assert tras["inicio_siguiente"] == a_iso(a["fin"])
    d = conceder(base, cuenta_id)
    assert (d["inicio"], d["numero"]) == (a["fin"], a["numero"])
    assert d["fin"] == sumar_meses(a["fin"], 12)


def test_revocar_la_vigente_con_la_siguiente_sin_empezar(base, admin):
    """Queda sin ninguna terminada: caducada y sin fecha de fin. La ficha se sigue abriendo."""
    cuenta_id = id_de(base)
    a = conceder(base, cuenta_id)
    b = conceder(base, cuenta_id)
    r = revocar(admin, a["anualidad_id"])
    assert r.status_code == 200, r.text
    ficha = admin.get(f"{SOCIOS}/{a['socio_id']}").json()
    assert (ficha["estado"], ficha["vigente_hasta"]) == ("caducada", None)
    assert ficha["inicio_siguiente"] == a_iso(b["fin"])
    assert [x["tipo"] for x in ficha["avisos"]["reenviables"]] == []


def test_todas_revocadas_el_socio_no_tiene_membresia_y_conserva_el_numero(base, admin):
    cuenta_id = id_de(base)
    a = conceder(base, cuenta_id)
    b = conceder(base, cuenta_id)
    for anualidad_id in (b["anualidad_id"], a["anualidad_id"]):
        assert revocar(admin, anualidad_id).status_code == 200
    ficha = admin.get(f"{SOCIOS}/{a['socio_id']}").json()
    assert (ficha["estado"], ficha["numero"], len(ficha["anualidades"])) == ("sin_membresia", 1, 2)
    assert ficha["inicio_siguiente"] is None
    # Una nueva concesión conserva el número y empieza ahora, no tras las revocadas.
    antes = datetime.now(UTC)
    nueva = conceder(base, cuenta_id)
    assert nueva["numero"] == 1
    # Las fechas se guardan al milisegundo (R16): «ahora» puede quedar un instante por debajo.
    assert abs(nueva["inicio"] - antes) < timedelta(seconds=5)
    assert nueva["inicio"] < b["inicio"]


def test_revocar_otra_vez_da_409_sin_cambiar_nada(base, admin):
    s = conceder(base, id_de(base))
    assert revocar(admin, s["anualidad_id"], "Primera revocación").status_code == 200
    antes = fila_anualidad(base, s["anualidad_id"])
    r = revocar(admin, s["anualidad_id"], "Segunda revocación")
    assert (r.status_code, r.json()) == (409, YA_REVOCADA)
    assert fila_anualidad(base, s["anualidad_id"]) == antes
    assert len(auditorias(base, "anualidad.revocada")) == 1


@pytest.mark.parametrize("motivo", ["ab", "   ab   ", "x" * 501, ""])
def test_revocar_con_un_motivo_no_valido_da_400(base, admin, motivo):
    s = conceder(base, id_de(base))
    r = revocar(admin, s["anualidad_id"], motivo)
    assert (r.status_code, r.json()) == (400, {"error": "Revisa el campo «motivo»."})
    assert fila_anualidad(base, s["anualidad_id"])["revocada_en"] is None
    assert auditorias(base, "anualidad.revocada") == []


def test_revocar_con_campos_de_mas_o_sin_csrf_no_cambia_nada(base, admin):
    s = conceder(base, id_de(base))
    assert revocar(admin, s["anualidad_id"], version=1).status_code == 400
    ruta = f"{BASE}/anualidades/{s['anualidad_id']}/revocar"
    assert admin.post(ruta, json={"motivo": "Alta duplicada"}).status_code == 403
    assert fila_anualidad(base, s["anualidad_id"])["revocada_en"] is None


def test_revocar_una_anualidad_que_no_existe_da_404(admin):
    r = revocar(admin, 999)
    assert (r.status_code, r.json()) == (404, {"error": "La anualidad no existe."})


def test_con_la_cuenta_dada_de_baja_no_se_revoca(base, admin):
    s = conceder(base, id_de(base))
    consultar(
        base,
        "UPDATE cuentas SET estado = 'baja', baja_en = now(), nombre = '', apellidos = '', "
        "correo = 'baja-' || id || '@baja.invalid' WHERE id = :c",
        c=s["cuenta_id"],
    )
    r = revocar(admin, s["anualidad_id"])
    assert (r.status_code, r.json()) == (409, {"error": "La cuenta está dada de baja."})
    assert fila_anualidad(base, s["anualidad_id"])["revocada_en"] is None
