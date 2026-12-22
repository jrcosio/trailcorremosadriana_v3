"""Feature 015 · US7: cuotas, pagos e incidencias en el panel (FR-041–FR-046, R16, R22, SC-007).

Cada filtro del listado da el mismo total y las mismas filas que un recuento independiente de la
base; la ficha no lleva secretos ni datos de tarjeta; la exportación es un CSV seguro y
auditado; resolver una incidencia no cambia el pago; cada indicador del resumen enlaza a un
listado con el mismo total. No existe ninguna ruta que cree, cambie o borre un pago (FR-045).
"""

import csv
import io
import json
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.services.errores import CONFLICTO_VERSION
from app.services.fechas import MADRID, a_iso
from tests.conftest import (
    conceder,
    consultar,
    crear_admin,
    crear_cliente,
    crear_cuenta,
    entrar,
    entrar_cuenta,
    escribir,
    pago_pendiente,
    plan_con_precio,
)

BASE = "/api/admin/area"
PAGOS = f"{BASE}/pagos"
EXPORTAR = f"{PAGOS}/exportar"
INCIDENCIAS = f"{BASE}/incidencias"
RESUMEN = f"{BASE}/resumen"
SIN_SESION = {"error": "Sesión no válida o caducada."}
ANTIGUO = datetime(2026, 1, 10, 10, tzinfo=UTC)
NOTA = "Revisado con el extracto del banco"


@pytest.fixture
def base(base_migrada: str) -> str:
    crear_admin(base_migrada)
    plan_con_precio(base_migrada, "base", 2000)
    plan_con_precio(base_migrada, "colaborador", 5000)
    return base_migrada


@pytest.fixture
def admin(base: str) -> Iterator[TestClient]:
    with crear_cliente(base) as c:
        assert entrar(c).status_code == 200
        yield c


def incidencia(base: str, pago_id: int | None, tipo: str, *, cuenta_id=None, **kw) -> int:
    """Una incidencia por SQL; con `resuelta`, ya resuelta por el administrador."""
    resuelta = kw.pop("resuelta", False)
    columnas = {
        "pago_id": pago_id,
        "cuenta_id": cuenta_id,
        "tipo": tipo,
        "detalle": f"Incidencia de prueba ({tipo})",
        "datos": json.dumps(kw.pop("datos", {"esperado": 2000, "recibido": 1500})),
        "estado": "resuelta" if resuelta else "abierta",
        "nota_resolucion": NOTA if resuelta else None,
        "resuelta_en": datetime.now(UTC) if resuelta else None,
        **kw,
    }
    nombres = ", ".join(columnas)
    valores = ", ".join(f"CAST(:{c} AS jsonb)" if c == "datos" else f":{c}" for c in columnas)
    sql = f"INSERT INTO incidencias_pago ({nombres}) VALUES ({valores}) RETURNING id"
    [(i,)] = consultar(base, sql, **columnas)
    if resuelta:
        consultar(
            base,
            "UPDATE incidencias_pago SET resuelta_por = (SELECT id FROM administradores LIMIT 1)"
            " WHERE id = :i",
            i=i,
        )
    return i


def cobrado(ahora: datetime, centimos: int = 2000, **kw) -> dict:
    """Columnas de un pago cobrado (la CHECK exige la fecha y lo cobrado)."""
    return {"pagado_en": ahora, "cobrado_centimos": centimos, "creado_en": ahora, **kw}


def poblar(base: str) -> dict:
    """Pagos en todos los estados, de cuentas activas, de una dada de baja y uno de un artículo.

    | pago | cuenta | estado | detalle |
    |---|---|---|---|
    | ana_alta | Ana (socia 0001) | pagado | con anualidad, hace 40 días |
    | ana_renovacion | Ana | pendiente | abierto (con sesión), colaborador |
    | bea_revision | Bea | pagado | 1500 de 2000, sin anualidad, incidencia abierta, enero |
    | bea_fallido | Bea | fallido | sin sesión, enero |
    | carlos_expirado | Carlos | expirado | colaborador |
    | carlos_no_iniciado | Carlos | pendiente | sin sesión: no está abierto |
    | dani_revisado | Dani (baja) | pagado | sin anualidad, incidencia resuelta |
    | dani_anulado | Dani (baja) | cancelado | |
    | elena_reembolsado | Elena | reembolsado | |
    | elena_procesando | Elena | procesando | abierto, renovación |
    | elena_articulo | Elena | expirado | `pedido_articulo`: no es una cuota |
    """
    ahora = datetime.now(UTC)
    ana = crear_cuenta(base, correo="ana@example.test", nombre="Ana", apellidos="Prueba Peñasagra")
    bea = crear_cuenta(base, correo="bea@example.test", nombre="Bea", apellidos="Revisión")
    carlos = crear_cuenta(base, correo="carlos@example.test", nombre="Carlos", apellidos="Caducado")
    dani = crear_cuenta(base, correo="baja-7@baja.invalid", nombre="", apellidos="", estado="baja")
    elena = crear_cuenta(base, correo="elena@example.test", nombre="Elena", apellidos="Reembolso")
    d: dict = {"ana": ana, "bea": bea, "carlos": carlos, "dani": dani, "elena": elena}
    hace = lambda **t: ahora - timedelta(**t)  # noqa: E731

    d["ana_alta"], d["ana_sesion"] = pago_pendiente(
        base,
        ana,
        estado="pagado",
        stripe_payment_intent_id="pi_test_ana",
        url_recibo="https://pay.stripe.com/receipts/ana",
        checkout_expira_en=hace(days=39),
        **cobrado(hace(days=40)),
    )
    socia = conceder(
        base,
        ana,
        origen="stripe",
        importe_centimos=2000,
        pago_id=d["ana_alta"],
        motivo=None,
        ahora=hace(days=40),
    )
    d["ana_socio"], d["ana_numero"], d["ana_anualidad"] = (
        socia["socio_id"],
        socia["numero"],
        socia["anualidad_id"],
    )
    d["ana_renovacion"], _ = pago_pendiente(
        base,
        ana,
        plan="colaborador",
        finalidad="cuota_renovacion",
        importe=5000,
        creado_en=hace(hours=1),
    )
    d["bea_revision"], _ = pago_pendiente(
        base, bea, estado="pagado", **cobrado(ANTIGUO, 1500, stripe_payment_intent_id="pi_test_bea")
    )
    d["bea_incidencia"] = incidencia(base, d["bea_revision"], "importe", cuenta_id=bea)
    d["bea_fallido"], _ = pago_pendiente(
        base,
        bea,
        estado="fallido",
        con_sesion=False,
        motivo_fallo="Stripe no respondió",
        creado_en=ANTIGUO - timedelta(days=1),
    )
    d["carlos_expirado"], _ = pago_pendiente(
        base, carlos, plan="colaborador", importe=5000, estado="expirado", creado_en=hace(days=10)
    )
    d["carlos_no_iniciado"], _ = pago_pendiente(
        base, carlos, con_sesion=False, creado_en=hace(hours=2)
    )
    d["dani_revisado"], _ = pago_pendiente(base, dani, estado="pagado", **cobrado(hace(days=20)))
    d["dani_incidencia"] = incidencia(
        base, d["dani_revisado"], "cuenta_no_activa", cuenta_id=dani, resuelta=True
    )
    d["dani_anulado"], _ = pago_pendiente(base, dani, estado="cancelado", creado_en=hace(days=21))
    d["elena_reembolsado"], _ = pago_pendiente(
        base, elena, estado="reembolsado", reembolsado_centimos=2000, **cobrado(hace(days=5))
    )
    d["elena_procesando"], _ = pago_pendiente(
        base,
        elena,
        plan="colaborador",
        finalidad="cuota_renovacion",
        importe=5000,
        estado="procesando",
        creado_en=hace(minutes=30),
    )
    d["elena_articulo"], _ = pago_pendiente(
        base,
        elena,
        finalidad="pedido_articulo",
        importe=1200,
        estado="expirado",
        creado_en=hace(days=3),
    )
    # Un pago desconocido no tiene pago ni cuenta: solo aparece en «Incidencias».
    d["desconocida"] = incidencia(base, None, "pago_desconocido", datos={"sesion": "cs_test_x"})
    return d


COBRADOS = ("pagado", "reembolsado_parcial", "reembolsado", "disputado")


def recuento_directo(base: str) -> list[dict]:
    """Los pagos con lo que hace falta para filtrar, leídos con SQL propio, sin el servicio."""
    filas = consultar(
        base,
        """
        SELECT p.id, p.cuenta_id, lower(c.nombre || ' ' || c.apellidos || ' ' || c.correo) AS texto,
               s.numero, pl.codigo AS plan, p.finalidad, p.estado, p.stripe_checkout_id,
               p.creado_en, p.pagado_en,
               EXISTS (SELECT 1 FROM anualidades a WHERE a.pago_id = p.id) AS con_anualidad,
               (SELECT count(*) FROM incidencias_pago i
                 WHERE i.pago_id = p.id AND i.estado = 'abierta') AS abiertas,
               (SELECT count(*) FROM incidencias_pago i WHERE i.pago_id = p.id) AS incidencias
          FROM pagos p
          JOIN cuentas c ON c.id = p.cuenta_id
          LEFT JOIN socios s ON s.cuenta_id = p.cuenta_id
          LEFT JOIN planes_socio pl ON pl.id = p.plan_id
        """,
    )
    return [dict(f._mapping) for f in filas]


def _dia(instante: datetime | None) -> date | None:
    return instante.astimezone(MADRID).date() if instante else None


def cumple_estado(p: dict, estado: str) -> bool:
    if estado == "abierto":
        return p["estado"] in ("pendiente", "procesando") and p["stripe_checkout_id"] is not None
    if estado == "cobrado":
        return p["estado"] in COBRADOS
    if estado == "en_revision":
        revisado = p["incidencias"] > 0 and p["abiertas"] == 0
        return p["estado"] == "pagado" and not p["con_anualidad"] and not revisado
    return p["estado"] == estado


def cumple(p: dict, f: dict) -> bool:
    """El significado de cada filtro, escrito aparte del servicio."""
    creado, pagado = _dia(p["creado_en"]), _dia(p["pagado_en"])
    comprobaciones = {
        "desde": lambda v: creado >= date.fromisoformat(v),
        "hasta": lambda v: creado <= date.fromisoformat(v),
        "pagado_desde": lambda v: pagado is not None and pagado >= date.fromisoformat(v),
        "pagado_hasta": lambda v: pagado is not None and pagado <= date.fromisoformat(v),
        "q": lambda v: (
            v.strip().lower() in p["texto"]
            or (v.isdigit() and (int(v) == p["id"] or int(v) == p["numero"]))
        ),
        "cuenta": lambda v: p["cuenta_id"] == v,
        "finalidad": lambda v: (
            p["finalidad"] in ("cuota_alta", "cuota_renovacion")
            if v == "cuota"
            else p["finalidad"] == v
        ),
        "plan": lambda v: p["plan"] == v,
        "estado": lambda v: cumple_estado(p, v),
        "con_incidencia": lambda v: (p["abiertas"] > 0) == v,
    }
    return all(comprobaciones[clave](valor) for clave, valor in f.items())


def ids_del_listado(admin: TestClient, filtros: dict) -> tuple[int, list[int]]:
    params = {k: str(v).lower() if isinstance(v, bool) else v for k, v in filtros.items()}
    r = admin.get(PAGOS, params={**params, "limite": 100})
    assert r.status_code == 200, (filtros, r.text)
    datos = r.json()
    return datos["total"], [p["id"] for p in datos["pagos"]]


def esperados(directo: list[dict], filtros: dict) -> list[int]:
    elegidos = [p for p in directo if cumple(p, filtros)]
    orden = sorted(elegidos, key=lambda p: (p["creado_en"], p["id"]), reverse=True)
    return [p["id"] for p in orden]


# ── Listado y filtros (FR-041, SC-007) ──────────────────────────────────────────────────────


def test_cada_filtro_da_el_mismo_total_y_las_mismas_filas_que_un_recuento_directo(base, admin):
    d = poblar(base)
    directo = recuento_directo(base)
    hoy = datetime.now(MADRID).date()
    hace_30 = (hoy - timedelta(days=30)).isoformat()
    estados = (
        "pendiente",
        "procesando",
        "pagado",
        "fallido",
        "expirado",
        "cancelado",
        "reembolsado_parcial",
        "reembolsado",
        "disputado",
        "abierto",
        "en_revision",
        "cobrado",
    )
    casos: list[dict] = [
        {},
        *({"estado": e} for e in estados),
        *({"finalidad": f} for f in ("cuota", "cuota_alta", "cuota_renovacion")),
        {"plan": "base"},
        {"plan": "colaborador"},
        {"con_incidencia": True},
        {"con_incidencia": False},
        {"cuenta": d["ana"]},
        {"cuenta": d["dani"]},
        {"desde": "2026-01-01", "hasta": "2026-01-31"},
        {"desde": hace_30},
        {"hasta": hace_30},
        {"pagado_desde": hace_30, "pagado_hasta": hoy.isoformat()},
        {"pagado_hasta": "2026-01-31"},
        {"q": "bea"},
        {"q": "EXAMPLE.TEST"},
        {"q": "peñasagra"},
        {"q": str(d["ana_numero"])},
        {"q": f"{d['ana_numero']:04d}"},
        {"q": str(d["carlos_expirado"])},
        {"q": "%"},
        {"finalidad": "cuota", "estado": "cobrado", "pagado_desde": hace_30},
        {"finalidad": "cuota", "estado": "abierto"},
        {"plan": "colaborador", "estado": "abierto", "q": "elena"},
        {"cuenta": d["bea"], "con_incidencia": True, "estado": "en_revision"},
    ]
    for filtros in casos:
        total, ids = ids_del_listado(admin, filtros)
        assert (total, ids) == (len(esperados(directo, filtros)), esperados(directo, filtros)), (
            filtros
        )
    # Algunos a mano, para que el recuento no se valide solo a sí mismo.
    assert ids_del_listado(admin, {"estado": "abierto"})[1] == [
        d["elena_procesando"],
        d["ana_renovacion"],
    ]
    assert ids_del_listado(admin, {"estado": "en_revision"})[1] == [d["bea_revision"]]
    assert ids_del_listado(admin, {"estado": "cobrado"})[0] == 4
    assert ids_del_listado(admin, {"con_incidencia": True})[1] == [d["bea_revision"]]
    assert d["elena_articulo"] not in ids_del_listado(admin, {"finalidad": "cuota"})[1]
    assert ids_del_listado(admin, {})[0] == 11


def test_el_orden_es_estable_entre_paginas(base, admin):
    poblar(base)
    todos = ids_del_listado(admin, {})[1]
    paginas = []
    for desplazamiento in range(0, 12, 4):
        r = admin.get(PAGOS, params={"limite": 4, "desplazamiento": desplazamiento})
        assert r.json()["total"] == 11
        paginas += [p["id"] for p in r.json()["pagos"]]
    assert paginas == todos
    assert len(admin.get(PAGOS).json()["pagos"]) == 11  # 25 por defecto


def test_las_filas_del_listado(base, admin):
    d = poblar(base)
    [fila] = admin.get(PAGOS, params={"q": "bea", "estado": "pagado"}).json()["pagos"]
    assert fila == {
        "id": d["bea_revision"],
        "persona": {
            "cuenta_id": d["bea"],
            "nombre": "Bea Revisión",
            "numero_socio": None,
            "estado_cuenta": "activa",
        },
        "plan": {"codigo": "base", "nombre": "Base"},
        "finalidad": "cuota_alta",
        "concepto": "Cuota anual de socio · Base · Alta",
        "renovacion": "manual",
        "importe_centimos": 2000,
        "cobrado_centimos": 1500,
        "moneda": "EUR",
        "reembolsado_centimos": 0,
        "estado": "pagado",
        "estado_texto": "Pagado · en revisión",
        "creado_en": a_iso(ANTIGUO),
        "pagado_en": a_iso(ANTIGUO),
        "incidencia_abierta": True,
        "en_revision": True,
        "modo_real": False,
    }
    textos = {p["id"]: p["estado_texto"] for p in admin.get(PAGOS).json()["pagos"]}
    assert textos[d["ana_alta"]] == "Pagado"
    assert textos[d["dani_revisado"]] == "Pagado · revisado por la asociación"
    assert textos[d["carlos_no_iniciado"]] == "No iniciado"
    assert textos[d["ana_renovacion"]] == "Pendiente de pago"
    assert textos[d["dani_anulado"]] == "Anulado"


def test_una_cuenta_dada_de_baja_aparece_anonimizada_con_todo_su_historial(base, admin):
    """US7.4: también la que nunca fue socia, con «Ver pagos» (`cuenta`) de su ficha."""
    d = poblar(base)
    pagos = admin.get(PAGOS, params={"cuenta": d["dani"]}).json()["pagos"]
    assert [p["id"] for p in pagos] == [d["dani_revisado"], d["dani_anulado"]]
    for p in pagos:
        assert p["persona"] == {
            "cuenta_id": d["dani"],
            "nombre": "Cuenta dada de baja",
            "numero_socio": None,
            "estado_cuenta": "baja",
        }
    # Ana es socia: su número viaja en cada fila.
    ana = admin.get(PAGOS, params={"cuenta": d["ana"]}).json()["pagos"]
    assert {p["persona"]["numero_socio"] for p in ana} == {d["ana_numero"]}


@pytest.mark.parametrize(
    ("params", "campo"),
    [
        ({"limite": 101}, "resultados por página"),
        ({"limite": 0}, "resultados por página"),
        ({"desplazamiento": -1}, "página"),
        ({"desde": "2026-02-01", "hasta": "2026-01-31"}, "hasta"),
        ({"pagado_desde": "2026-02-01", "pagado_hasta": "2026-01-31"}, "cobrado hasta"),
        ({"desde": "10/01/2026"}, "desde"),
        ({"pagado_hasta": "ayer"}, "cobrado hasta"),
        ({"estado": "regalado"}, "estado"),
        ({"finalidad": "pedido_articulo"}, "concepto"),
        ({"plan": "oro"}, "modalidad"),
        ({"cuenta": 0}, "cuenta"),
        ({"con_incidencia": "quizá"}, "con incidencia"),
        ({"q": "x" * 101}, "búsqueda"),
    ],
)
def test_filtros_no_validos_dan_400_nombrando_el_campo(base, admin, params, campo):
    esperado = {"error": f"Revisa el campo «{campo}»."}
    r = admin.get(PAGOS, params=params)
    assert (r.status_code, r.json()) == (400, esperado)
    if "limite" not in params and "desplazamiento" not in params:
        r = admin.get(EXPORTAR, params=params)
        assert (r.status_code, r.json()) == (400, esperado)
    assert auditorias(base, "pagos.exportados") == []


# ── Ficha del pago (FR-042) ─────────────────────────────────────────────────────────────────


def test_la_ficha_lleva_las_referencias_de_stripe_la_anualidad_y_los_avisos(base, admin):
    d = poblar(base)
    consultar(
        base,
        "INSERT INTO eventos_stripe (stripe_event_id, tipo, objeto_id, pago_id, modo_real, "
        "estado, intentos, procesado_en) VALUES ('evt_test_ana', 'checkout.session.completed', "
        ":s, :p, false, 'procesado', 1, now())",
        s=d["ana_sesion"],
        p=d["ana_alta"],
    )
    r = admin.get(f"{PAGOS}/{d['ana_alta']}")
    assert r.status_code == 200, r.text
    ficha = r.json()
    assert ficha["stripe"]["checkout"] == d["ana_sesion"]
    assert ficha["stripe"]["payment_intent"] == "pi_test_ana"
    assert ficha["stripe"]["precio"] == "price_pruebasbase"
    assert ficha["stripe"]["checkout_expira_en"] is not None
    anualidad = consultar(
        base, "SELECT inicio, fin FROM anualidades WHERE id = :a", a=d["ana_anualidad"]
    )[0]
    assert ficha["anualidad"] == {
        "id": d["ana_anualidad"],
        "socio_id": d["ana_socio"],
        "numero_socio": d["ana_numero"],
        "inicio": a_iso(anualidad.inicio),
        "fin": a_iso(anualidad.fin),
        "revocada_en": None,
    }
    [aviso] = ficha["avisos"]
    assert {k: aviso[k] for k in ("stripe_event_id", "tipo", "estado", "intentos")} == {
        "stripe_event_id": "evt_test_ana",
        "tipo": "checkout.session.completed",
        "estado": "procesado",
        "intentos": 1,
    }
    assert ficha["url_recibo"] == "https://pay.stripe.com/receipts/ana"
    assert (ficha["incidencias"], ficha["en_revision"], ficha["motivo_fallo"]) == ([], False, None)
    assert ficha["estado_texto"] == "Pagado"
    # Sin cliente de Stripe, clave de idempotencia ni datos de tarjeta (FR-042, FR-054).
    texto = r.text
    for prohibido in ("cus_", "clave_idempotencia", "pago-", "card", "tarjeta", "sk_", "whsec"):
        assert prohibido not in texto, prohibido


def test_la_ficha_de_un_pago_en_revision_muestra_sus_incidencias(base, admin):
    d = poblar(base)
    ficha = admin.get(f"{PAGOS}/{d['bea_revision']}").json()
    assert (ficha["anualidad"], ficha["en_revision"]) == (None, True)
    [inc] = ficha["incidencias"]
    assert {k: inc[k] for k in ("id", "pago_id", "tipo", "tipo_texto", "estado", "version")} == {
        "id": d["bea_incidencia"],
        "pago_id": d["bea_revision"],
        "tipo": "importe",
        "tipo_texto": "Importe distinto",
        "estado": "abierta",
        "version": 1,
    }
    assert inc["datos"] == {"esperado": 2000, "recibido": 1500}
    assert inc["persona"]["nombre"] == "Bea Revisión"
    revisado = admin.get(f"{PAGOS}/{d['dani_revisado']}").json()
    assert revisado["incidencias"][0]["resuelta_por"] == "admin"
    assert revisado["incidencias"][0]["nota_resolucion"] == NOTA
    fallido = admin.get(f"{PAGOS}/{d['bea_fallido']}").json()
    assert (fallido["motivo_fallo"], fallido["stripe"]["checkout"]) == ("Stripe no respondió", None)


def test_una_incidencia_de_titular_no_saca_el_cliente_de_stripe(base, admin):
    # Convergencia T106 (research R15, FR-054): la incidencia lo guarda, la API no lo devuelve.
    d = poblar(base)
    datos = {
        "esperado": {"cuenta_id": 7, "cliente": "cus_test_esperado"},
        "recibido": {"cuenta_id": "999999", "cliente": "cus_test_recibido"},
        "sesion": "cs_test_titular",
    }
    inc_id = incidencia(base, d["bea_revision"], "titular", datos=datos)
    lista = admin.get(INCIDENCIAS)
    ficha = admin.get(f"{PAGOS}/{d['bea_revision']}")
    resuelta = resolver(admin, inc_id, nota=NOTA, version=1)
    for r in (lista, ficha, resuelta):
        assert r.status_code == 200, r.text
        assert "cus_" not in r.text
    [inc] = [i for i in ficha.json()["incidencias"] if i["id"] == inc_id]
    assert inc["datos"] == {
        "esperado": {"cuenta_id": 7},
        "recibido": {"cuenta_id": "999999"},
        "sesion": "cs_test_titular",
    }
    guardado = consultar(base, "SELECT datos FROM incidencias_pago WHERE id = :i", i=inc_id)
    assert guardado[0][0] == datos


@pytest.mark.parametrize("valor", ["abc", "0", str(2**63)])
def test_un_identificador_no_valido_da_400(base, admin, valor):
    r = admin.get(f"{PAGOS}/{valor}")
    assert r.status_code == 400


def test_un_pago_que_no_existe_da_404(base, admin):
    r = admin.get(f"{PAGOS}/999999")
    assert (r.status_code, r.json()) == (404, {"error": "El pago no existe."})


# ── Exportación (FR-043, R22) ───────────────────────────────────────────────────────────────


def leer_csv(r) -> list[list[str]]:
    assert r.content.startswith(b"\xef\xbb\xbf"), r.content[:10]
    texto = r.content.decode("utf-8-sig")
    assert texto.endswith("\r\n")
    return list(csv.reader(io.StringIO(texto, newline=""), delimiter=";"))


def auditorias(base: str, accion: str) -> list[dict]:
    filas = consultar(
        base,
        "SELECT actor_tipo, entidad, entidad_id, datos FROM auditoria WHERE accion = :a "
        "ORDER BY id",
        a=accion,
    )
    return [dict(f._mapping) for f in filas]


def test_la_exportacion_es_un_csv_seguro_y_auditado(base, admin):
    d = poblar(base)
    r = admin.get(EXPORTAR, params={"finalidad": "cuota", "q": "bea"})
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "text/csv; charset=utf-8"
    hoy = datetime.now(MADRID).date().isoformat()
    assert r.headers["content-disposition"] == f'attachment; filename="pagos-{hoy}.csv"'
    assert r.headers["cache-control"] == "no-store"
    filas = leer_csv(r)
    assert filas[0] == [
        "Creado",
        "Cobrado el",
        "Persona",
        "N.º de socio",
        "Modalidad",
        "Concepto",
        "Renovación",
        "Importe esperado (€)",
        "Importe cobrado (€)",
        "Reembolsado (€)",
        "Estado",
        "Incidencia abierta",
        "Referencia de la operación",
    ]
    sesion_bea = consultar(
        base, "SELECT stripe_checkout_id FROM pagos WHERE id = :p", p=d["bea_revision"]
    )[0][0]
    assert filas[1:] == [
        [
            "10/01/2026 11:00",
            "10/01/2026 11:00",
            "Bea Revisión",
            "",
            "Base",
            "Cuota anual de socio · Base · Alta",
            "Manual",
            "20,00",
            "15,00",
            "0,00",
            "Pagado · en revisión",
            "Sí",
            sesion_bea,
        ],
        [
            "09/01/2026 11:00",
            "",
            "Bea Revisión",
            "",
            "Base",
            "Cuota anual de socio · Base · Alta",
            "Manual",
            "20,00",
            "",
            "0,00",
            "No se pudo iniciar",
            "No",
            "",
        ],
    ]
    # Sin correo, cliente de Stripe ni PaymentIntent.
    texto = r.content.decode("utf-8-sig")
    assert "@" not in texto and "cus_" not in texto and "pi_" not in texto
    [registro] = auditorias(base, "pagos.exportados")
    assert registro == {
        "actor_tipo": "administrador",
        "entidad": "exportacion",
        "entidad_id": "pagos",
        "datos": {"filtros": {"finalidad": "cuota", "busqueda": True}, "filas": 2},
    }
    # La búsqueda nunca se guarda: podría ser un nombre o un correo.
    assert "bea" not in json.dumps(registro).lower()


def test_la_exportacion_neutraliza_las_formulas(base, admin):
    cuenta = crear_cuenta(
        base, correo="formula@example.test", nombre="=HYPERLINK(1)", apellidos="+Prueba"
    )
    pago_pendiente(base, cuenta, con_sesion=False, estado="fallido")
    otra = crear_cuenta(base, correo="arroba@example.test", nombre="@Ana", apellidos="-Menos")
    pago_pendiente(base, otra, con_sesion=False, estado="fallido")
    filas = leer_csv(admin.get(EXPORTAR))
    personas = sorted(f[2] for f in filas[1:])
    assert personas == ["'=HYPERLINK(1) +Prueba", "'@Ana -Menos"]


def test_la_exportacion_sin_filtros_lleva_todos_los_pagos(base, admin):
    poblar(base)
    filas = leer_csv(admin.get(EXPORTAR))
    assert len(filas) == 12
    [registro] = auditorias(base, "pagos.exportados")
    assert registro["datos"] == {"filtros": {}, "filas": 11}


# ── Incidencias (FR-044) ────────────────────────────────────────────────────────────────────


def test_las_incidencias_salen_primero_las_abiertas(base, admin):
    d = poblar(base)
    r = admin.get(INCIDENCIAS)
    assert r.status_code == 200, r.text
    datos = r.json()
    assert datos["total"] == 3
    ids = [i["id"] for i in datos["incidencias"]]
    assert ids == [d["desconocida"], d["bea_incidencia"], d["dani_incidencia"]]
    desconocida = datos["incidencias"][0]
    assert (desconocida["persona"], desconocida["pago_id"]) == (None, None)
    assert desconocida["tipo_texto"] == "Pago desconocido"
    dani = datos["incidencias"][2]
    assert dani["persona"]["nombre"] == "Cuenta dada de baja"
    assert (dani["estado"], dani["resuelta_por"]) == ("resuelta", "admin")
    abiertas = admin.get(INCIDENCIAS, params={"estado": "abierta"}).json()
    assert [i["id"] for i in abiertas["incidencias"]] == ids[:2] and abiertas["total"] == 2
    por_tipo = admin.get(INCIDENCIAS, params={"tipo": "importe"}).json()
    assert [i["id"] for i in por_tipo["incidencias"]] == [d["bea_incidencia"]]
    pagina = admin.get(INCIDENCIAS, params={"limite": 1, "desplazamiento": 1}).json()
    assert (pagina["total"], [i["id"] for i in pagina["incidencias"]]) == (3, [ids[1]])


@pytest.mark.parametrize(
    ("params", "campo"),
    [
        ({"estado": "cerrada"}, "estado"),
        ({"tipo": "otro"}, "tipo"),
        ({"limite": 0}, "resultados por página"),
    ],
)
def test_filtros_de_incidencias_no_validos_dan_400(base, admin, params, campo):
    r = admin.get(INCIDENCIAS, params=params)
    assert (r.status_code, r.json()) == (400, {"error": f"Revisa el campo «{campo}»."})


def resolver(admin: TestClient, incidencia_id: int, **datos):
    return escribir(admin, "POST", f"{INCIDENCIAS}/{incidencia_id}/resolver", json=datos)


def estado_pago(base: str, pago_id: int) -> tuple:
    return tuple(
        consultar(
            base,
            "SELECT estado, cobrado_centimos, actualizado_en FROM pagos WHERE id = :p",
            p=pago_id,
        )[0]
    )


def test_resolver_una_incidencia_no_cambia_el_pago_ni_concede_nada(base, admin):
    d = poblar(base)
    antes = estado_pago(base, d["bea_revision"])
    anualidades = consultar(base, "SELECT count(*) FROM anualidades")[0][0]
    r = resolver(admin, d["bea_incidencia"], nota=f"  {NOTA}  ", version=1)
    assert r.status_code == 200, r.text
    inc = r.json()
    assert (inc["estado"], inc["nota_resolucion"], inc["resuelta_por"], inc["version"]) == (
        "resuelta",
        NOTA,
        "admin",
        2,
    )
    assert inc["resuelta_en"] is not None and inc["persona"]["nombre"] == "Bea Revisión"
    assert estado_pago(base, d["bea_revision"]) == antes
    assert consultar(base, "SELECT count(*) FROM anualidades")[0][0] == anualidades
    [registro] = auditorias(base, "incidencia.resuelta")
    assert registro["entidad"] == "incidencia"
    assert registro["entidad_id"] == str(d["bea_incidencia"])
    assert registro["datos"] == {"tipo": "importe", "pago_id": d["bea_revision"]}
    # Ya revisado: el texto y los filtros derivados cambian, el pago no.
    fila = admin.get(f"{PAGOS}/{d['bea_revision']}").json()
    # US8: deja de estar en revisión también en el valor que colorea la lista y la ficha.
    assert (fila["estado_texto"], fila["incidencia_abierta"], fila["en_revision"]) == (
        "Pagado · revisado por la asociación",
        False,
        False,
    )
    assert d["bea_revision"] not in ids_del_listado(admin, {"estado": "en_revision"})[1]
    # Otra vez: ya está resuelta.
    otra = resolver(admin, d["bea_incidencia"], nota=NOTA, version=2)
    assert (otra.status_code, otra.json()) == (409, {"error": "La incidencia ya está resuelta."})


def test_resolver_con_otra_version_da_409(base, admin):
    d = poblar(base)
    r = resolver(admin, d["bea_incidencia"], nota=NOTA, version=7)
    assert (r.status_code, r.json()) == (409, {"error": CONFLICTO_VERSION})
    assert auditorias(base, "incidencia.resuelta") == []


@pytest.mark.parametrize("nota", ["", "  ab  ", "x" * 501])
def test_una_nota_fuera_de_3_a_500_caracteres_da_400(base, admin, nota):
    d = poblar(base)
    r = resolver(admin, d["bea_incidencia"], nota=nota, version=1)
    assert (r.status_code, r.json()) == (400, {"error": "Revisa el campo «nota»."})


@pytest.mark.parametrize(
    ("datos", "campo"),
    [
        ({"version": 1}, "nota"),
        ({"nota": NOTA}, "versión"),
        ({"nota": NOTA, "version": 0}, "versión"),
        ({"nota": NOTA, "version": 1, "estado": "abierta"}, "estado"),
    ],
)
def test_un_cuerpo_no_valido_da_400(base, admin, datos, campo):
    d = poblar(base)
    r = resolver(admin, d["bea_incidencia"], **datos)
    assert (r.status_code, r.json()) == (400, {"error": f"Revisa el campo «{campo}»."})


def test_resolver_una_incidencia_que_no_existe_da_404(base, admin):
    r = resolver(admin, 999999, nota=NOTA, version=1)
    assert (r.status_code, r.json()) == (404, {"error": "La incidencia no existe."})


def test_resolver_sin_origin_o_sin_csrf_da_403(base, admin):
    d = poblar(base)
    ruta = f"{INCIDENCIAS}/{d['bea_incidencia']}/resolver"
    assert admin.post(ruta, json={"nota": NOTA, "version": 1}).status_code == 403
    r = escribir(admin, "POST", ruta, json={"nota": NOTA, "version": 1}, headers={"Origin": ""})
    assert r.status_code == 403
    assert auditorias(base, "incidencia.resuelta") == []


# ── Resumen: bloque «Cuotas» (FR-046) ───────────────────────────────────────────────────────


def total_de(admin: TestClient, indicador: dict) -> int:
    ruta = {"pagos": PAGOS, "socios": f"{BASE}/socios", "incidencias": INCIDENCIAS}
    r = admin.get(ruta[indicador["listado"]], params=indicador["filtro"])
    assert r.status_code == 200, r.text
    return r.json()["total"]


def test_cada_indicador_de_cuotas_reproduce_su_total_en_el_listado(base, admin):
    d = poblar(base)
    # Por administración: una manual y una de cortesía en el periodo, y una manual antigua.
    fede = crear_cuenta(base, correo="fede@example.test", nombre="Fede", apellidos="Manual")
    gema = crear_cuenta(base, correo="gema@example.test", nombre="Gema", apellidos="Cortesía")
    hugo = crear_cuenta(base, correo="hugo@example.test", nombre="Hugo", apellidos="Antiguo")
    conceder(base, fede, origen="manual", importe_centimos=2500)
    conceder(base, gema, origen="cortesia")
    antigua = conceder(base, hugo, origen="manual", importe_centimos=2000)
    consultar(
        base,
        "UPDATE anualidades SET creado_en = :c WHERE id = :a",
        c=ANTIGUO,
        a=antigua["anualidad_id"],
    )
    hoy = datetime.now(MADRID).date()
    desde = (hoy - timedelta(days=29)).isoformat()
    r = admin.get(RESUMEN)
    assert r.status_code == 200, r.text
    cuotas = r.json()["cuotas"]
    # Cobradas en los últimos 30 días: la de Dani (pagado) y la reembolsada de Elena; la de
    # Ana es de hace 40 días y la de Bea de enero. El artículo nunca es una cuota.
    assert cuotas["cobradas"] == {
        "total": 2,
        "importe_centimos": 4000,
        "filtro": {
            "finalidad": "cuota",
            "estado": "cobrado",
            "pagado_desde": desde,
            "pagado_hasta": hoy.isoformat(),
        },
        "listado": "pagos",
    }
    assert (cuotas["reembolsado_centimos"], cuotas["neto_centimos"]) == (2000, 2000)
    assert cuotas["por_administracion"] == {
        "total": 2,
        "importe_centimos": 2500,
        "filtro": {"admin_desde": desde, "admin_hasta": hoy.isoformat()},
        "listado": "socios",
    }
    assert cuotas["pendientes"] == {
        "total": 2,
        "filtro": {"finalidad": "cuota", "estado": "abierto"},
        "listado": "pagos",
    }
    assert cuotas["incidencias_abiertas"] == {
        "total": 2,
        "filtro": {"estado": "abierta"},
        "listado": "incidencias",
    }
    assert cuotas["estado_pagos"] == "desactivados"
    for clave in ("cobradas", "por_administracion", "pendientes", "incidencias_abiertas"):
        assert total_de(admin, cuotas[clave]) == cuotas[clave]["total"], clave
    # Con un periodo que incluye enero, también la de Bea y la manual antigua de Hugo.
    enero = admin.get(RESUMEN, params={"desde": "2026-01-01", "hasta": hoy.isoformat()}).json()
    assert enero["cuotas"]["cobradas"]["total"] == 4
    assert enero["cuotas"]["por_administracion"]["total"] == 3
    for clave in ("cobradas", "por_administracion"):
        assert total_de(admin, enero["cuotas"][clave]) == enero["cuotas"][clave]["total"]
    socios = admin.get(f"{BASE}/socios", params={"admin_hasta": "2026-01-31"}).json()
    assert [s["cuenta_id"] for s in socios["elementos"]] == [hugo]
    assert d["ana"] not in [s["cuenta_id"] for s in socios["elementos"]]


def test_el_resumen_con_las_fechas_al_reves_da_400(base, admin):
    r = admin.get(RESUMEN, params={"desde": "2026-02-01", "hasta": "2026-01-31"})
    assert r.status_code == 400


def test_registradas_por_la_administracion_al_reves_da_400(base, admin):
    al_reves = {"admin_desde": "2026-02-01", "admin_hasta": "2026-01-31"}
    r = admin.get(f"{BASE}/socios", params=al_reves)
    campo = "registradas por la administración hasta"
    assert (r.status_code, r.json()) == (400, {"error": f"Revisa el campo «{campo}»."})


def test_una_anualidad_revocada_no_cuenta_como_registrada_por_la_administracion(base, admin):
    fede = crear_cuenta(base, correo="fede@example.test", nombre="Fede", apellidos="Manual")
    alta = conceder(base, fede, origen="manual", importe_centimos=2500)
    consultar(
        base,
        "UPDATE anualidades SET revocada_en = now(), motivo_revocacion = 'Error' WHERE id = :a",
        a=alta["anualidad_id"],
    )
    indicador = admin.get(RESUMEN).json()["cuotas"]["por_administracion"]
    assert (indicador["total"], indicador["importe_centimos"]) == (0, 0)


# ── Ficha del socio (US7.9) ─────────────────────────────────────────────────────────────────


def test_la_ficha_del_socio_enlaza_el_pago_de_cada_anualidad(base, admin):
    d = poblar(base)
    ficha = admin.get(f"{BASE}/socios/{d['ana_socio']}").json()
    assert [a["pago_id"] for a in ficha["anualidades"]] == [d["ana_alta"]]
    fede = crear_cuenta(base, correo="fede@example.test", nombre="Fede", apellidos="Manual")
    manual = conceder(base, fede, origen="manual", importe_centimos=2500)
    ficha = admin.get(f"{BASE}/socios/{manual['socio_id']}").json()
    assert [a["pago_id"] for a in ficha["anualidades"]] == [None]


# ── Sin escritura sobre pagos, aislamiento y área apagada (FR-045, FR-055, FR-057) ─────────


# `media.py` declara GET y HEAD con la misma función: ese aviso no es de esta feature.
@pytest.mark.filterwarnings("ignore:Duplicate Operation ID")
def test_el_openapi_no_tiene_ninguna_ruta_que_escriba_un_pago(base, admin):
    rutas = admin.app.openapi()["paths"]
    escrituras = {
        (metodo.upper(), ruta)
        for ruta, operaciones in rutas.items()
        if ruta.startswith((f"{BASE}/pagos", f"{BASE}/incidencias"))
        for metodo in operaciones
        if metodo.lower() in ("post", "put", "patch", "delete")
    }
    assert escrituras == {("POST", f"{BASE}/incidencias/{{incidencia_id}}/resolver")}
    assert {"GET"} == {
        m.upper() for r, ops in rutas.items() if r.startswith(f"{BASE}/pagos") for m in ops
    }


RUTAS_PANEL = [
    ("GET", PAGOS),
    ("GET", EXPORTAR),
    ("GET", f"{PAGOS}/1"),
    ("GET", INCIDENCIAS),
    ("POST", f"{INCIDENCIAS}/1/resolver"),
]


@pytest.mark.parametrize(("metodo", "ruta"), RUTAS_PANEL)
def test_una_cookie_de_corredor_no_abre_el_panel_de_pagos(base, metodo, ruta):
    crear_cuenta(base)
    with crear_cliente(base, ip="203.0.113.31") as corredor:
        assert entrar_cuenta(corredor).status_code == 200
        r = corredor.request(metodo, ruta, json={"nota": NOTA, "version": 1})
    assert (r.status_code, r.json()) == (401, SIN_SESION)


def test_una_cookie_del_panel_no_abre_los_pagos_del_corredor(base, admin):
    for ruta in ("/api/area/yo/pagos", "/api/area/yo/membresia", "/api/area/yo/pagos/1"):
        r = admin.get(ruta)
        assert r.status_code == 401, ruta


@pytest.mark.parametrize(("metodo", "ruta"), RUTAS_PANEL)
def test_sin_sesion_da_401(base, metodo, ruta):
    with crear_cliente(base) as c:
        r = c.request(metodo, ruta) if metodo == "GET" else escribir(c, metodo, ruta, json={})
    assert r.status_code in (401, 403)
    if metodo == "GET":
        assert r.json() == SIN_SESION


@pytest.mark.parametrize(("metodo", "ruta"), RUTAS_PANEL)
def test_con_el_area_apagada_las_rutas_de_pagos_dan_404(base, metodo, ruta):
    with crear_cliente(base, area_activa="no") as c:
        assert entrar(c).status_code == 200
        r = escribir(c, metodo, ruta, json={"nota": NOTA, "version": 1})
    assert r.status_code == 404


def test_api_content_no_lleva_pagos(base, admin):
    poblar(base)
    texto = admin.get("/api/content").text
    for prohibido in ("cs_test", "pi_test", "Pagado", "incidencia"):
        assert prohibido not in texto, prohibido
