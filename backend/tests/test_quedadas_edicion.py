"""Feature 020 · US2 y US9: crear y editar quedadas (T016 y T041; FR-019 a FR-027)."""

from datetime import UTC, datetime, timedelta

import pytest

from app.services.fechas import a_iso
from app.storage.local import AlmacenamientoLocal
from tests.conftest import GPX, consultar, correos_encolados, escribir_cuenta
from tests.salidas import (
    ORG,
    QUEDADAS,
    acciones,
    con_plaza,
    confirmadas,
    cuerpo,
    en_dias,
    mover,
    organizador,
    quedada,
    sesion,
    socio,
    subir_track,
)
from tests.test_archivos_privados import OTRO_GPX, _Averiado, _privados

TRACK_MALO = {"error": "Revisa el campo «track GPX»: vuelve a elegir el archivo."}


@pytest.fixture
def base(base_con_admin):
    organizador(base_con_admin)
    return base_con_admin


@pytest.fixture
def olga(base, tmp_path):
    with sesion(base, ORG, media_dir=str(tmp_path)) as c:
        yield c


def _crear(c, **cambios):
    return escribir_cuenta(c, "POST", QUEDADAS, json=cuerpo(**cambios))


def _editar(c, ficha: dict, **cambios):
    """El formulario entero con lo que hay y lo que cambia, como lo envía la pantalla."""
    from app.services.fechas import hora_peninsular

    def hora(iso):
        return hora_peninsular(datetime.fromisoformat(iso)) if iso else None

    datos = {k: ficha[k] for k in cuerpo() if k not in ("gpx_id", "ruta_id")} | {
        "inicio": hora(ficha["inicio"]),
        "limite_inscripcion": hora(ficha["limite_inscripcion"]),
        "gpx_id": ficha["gpx"]["id"] if ficha["gpx"] else None,
        "ruta_id": ficha["ruta"]["id"] if ficha["ruta"] else None,
        "version": ficha["version"],
    }
    return escribir_cuenta(c, "PATCH", f"{QUEDADAS}/{ficha['id']}", json={**datos, **cambios})


# ── Crear (US2) ──────────────────────────────────────────────────────────────────────────────


def test_crear_con_todo(olga, base):
    track = subir_track(olga).json()
    r = _crear(olga, gpx_id=track["id"], limite_inscripcion=en_dias(9), audiencia="cuentas")
    assert r.status_code == 201, r.text
    f = r.json()
    esperado = cuerpo(audiencia="cuentas")
    for campo in set(esperado) - {"inicio", "limite_inscripcion", "gpx_id", "ruta_id"}:
        assert f[campo] == esperado[campo], campo
    assert (f["organizo"], f["editable"], f["version"], f["gpx"]) == (True, True, 1, track)
    assert (f["inscritos"], f["situacion"], f["motivo_cancelacion"]) == (0, "abierta", None)
    # Su organizadora no es socia: la ve y la edita, pero no ocupa plaza ni puede apuntarse.
    assert (f["apuntado"], f["puede_apuntarse"], f["motivo_no"]) == (False, False, "solo_socios")
    assert olga.get(QUEDADAS).json()["elementos"][0]["id"] == f["id"]
    assert acciones(base) == [("quedada.creada", "cuenta", None, {})]
    assert consultar(base, "SELECT count(*) FROM correos") == [(0,)]


def test_crear_con_lo_minimo(olga):
    datos = cuerpo()
    for opcional in (
        "descripcion",
        "limite_inscripcion",
        "recomendaciones",
        "aforo",
        "audiencia",
        "gpx_id",
        "ruta_id",
    ):
        del datos[opcional]
    r = escribir_cuenta(olga, "POST", QUEDADAS, json=datos)
    assert r.status_code == 201, r.text
    f = r.json()
    assert (f["audiencia"], f["aforo"], f["limite_inscripcion"], f["gpx"]) == (
        "socios",
        None,
        None,
        None,
    )
    assert (f["descripcion"], f["recomendaciones"]) == ("", "")


@pytest.mark.parametrize(
    ("campo", "valor", "etiqueta"),
    [
        ("titulo", "ab", "título"),
        ("titulo", "x" * 121, "título"),
        ("titulo", "Dos\nlíneas", "título"),
        ("titulo", "Con\x00nulo", "título"),
        ("titulo", None, "título"),
        ("inicio", "", "fecha y hora de salida"),
        ("inicio", "2030-02-30T10:00", "fecha y hora de salida"),
        ("inicio", "2030-05-10T10:00Z", "fecha y hora de salida"),
        ("inicio", "2030-05-10T10:00+02:00", "fecha y hora de salida"),
        ("inicio", 1893456000, "fecha y hora de salida"),
        ("inicio", "0001-01-01T00:00", "fecha y hora de salida"),
        ("inicio", "2101-01-01T00:00", "fecha y hora de salida"),
        ("limite_inscripcion", "mañana", "límite de inscripción"),
        ("limite_inscripcion", "0027-05-10T10:00", "límite de inscripción"),
        ("punto_encuentro", "  a ", "punto de encuentro"),
        ("punto_encuentro", "x" * 201, "punto de encuentro"),
        ("responsable", "x", "responsable"),
        ("responsable", "x" * 121, "responsable"),
        ("recorrido", "ab", "recorrido"),
        ("recorrido", "x" * 1001, "recorrido"),
        ("distancia_km", 0, "distancia"),
        ("distancia_km", 300.01, "distancia"),
        ("distancia_km", 1.234, "distancia"),
        ("distancia_km", "12", "distancia"),
        ("distancia_km", True, "distancia"),
        ("desnivel_m", -1, "desnivel"),
        ("desnivel_m", 20001, "desnivel"),
        ("desnivel_m", 1.5, "desnivel"),
        ("dificultad", "extrema", "dificultad"),
        ("ritmo", "x", "ritmo"),
        ("ritmo", "x" * 121, "ritmo"),
        ("descripcion", "x" * 2001, "descripción"),
        ("recomendaciones", "x" * 1001, "recomendaciones"),
        ("aforo", 0, "plazas"),
        ("aforo", 501, "plazas"),
        ("aforo", "5", "plazas"),
        ("audiencia", "todos", "quién puede verla"),
        ("gpx_id", 0, "track GPX"),
        ("gpx_id", 999, "track GPX"),
        ("ruta_id", 0, "ruta de la biblioteca"),
        ("ruta_id", "1", "ruta de la biblioteca"),
        ("ruta_id", 999, "ruta de la biblioteca"),
    ],
)
def test_cada_limite_con_su_etiqueta(olga, base, campo, valor, etiqueta):
    r = _crear(olga, **{campo: valor})
    assert r.status_code == 400, r.text
    assert r.json()["error"].startswith(f"Revisa el campo «{etiqueta}»"), r.json()
    assert consultar(base, "SELECT count(*) FROM quedadas") == [(0,)]


def test_los_extremos_valen_y_los_campos_de_mas_no(olga):
    r = _crear(
        olga,
        titulo="x" * 120,
        distancia_km=0.01,
        desnivel_m=20000,
        aforo=500,
        punto_encuentro="abc",
        recorrido="Uno.\n\nDos.",
    )
    assert r.status_code == 201, r.text
    assert (r.json()["distancia_km"], r.json()["recorrido"]) == (0.01, "Uno.\n\nDos.")
    for campo in ("organizador_id", "estado", "version", "id"):
        assert _crear(olga, **{campo: 1}).status_code == 400, campo


def test_fechas(olga):
    ahora = datetime.now(UTC)
    r = _crear(olga, inicio=en_dias(-0.1))
    assert (r.status_code, r.json()["error"]) == (
        400,
        "Revisa el campo «fecha y hora de salida»: tiene que ser posterior a este momento.",
    )
    r = _crear(olga, inicio=en_dias(2), limite_inscripcion=en_dias(3))
    assert "no puede ser posterior a la salida" in r.json()["error"]
    r = _crear(olga, limite_inscripcion=en_dias(-1))
    assert "tiene que ser posterior a este momento" in r.json()["error"]
    # El límite puede coincidir con la salida.
    salida = en_dias(4)
    f = _crear(olga, inicio=salida, limite_inscripcion=salida).json()
    assert f["inicio"] == f["limite_inscripcion"]
    # Hora peninsular en verano y en invierno, y una que no existe el día del cambio.
    anio = ahora.year + 2
    for local, utc in (
        (f"{anio}-07-10T09:00", f"{anio}-07-10T07:00:00.000Z"),
        (f"{anio}-01-10T09:00", f"{anio}-01-10T08:00:00.000Z"),
    ):
        assert _crear(olga, inicio=local).json()["inicio"] == utc
    marzo = max(d for d in range(25, 32) if datetime(anio, 3, d).weekday() == 6)
    assert (
        _crear(olga, inicio=f"{anio}-03-{marzo}T02:30").json()["inicio"]
        == f"{anio}-03-{marzo}T01:30:00.000Z"
    )


def test_track_ajeno_o_ya_usado(olga, base, tmp_path):
    """FR-043. Nada se guarda si el track no vale."""
    mio = subir_track(olga).json()["id"]
    organizador(base, "eva@example.test")
    with sesion(base, "eva@example.test", media_dir=str(tmp_path)) as eva:
        r = _crear(eva, gpx_id=mio)
        assert (r.status_code, r.json()) == (400, TRACK_MALO)
    assert _crear(olga, gpx_id=mio).status_code == 201
    assert _crear(olga, gpx_id=mio).json() == TRACK_MALO
    assert consultar(base, "SELECT count(*) FROM quedadas") == [(1,)]


def test_sin_designacion_no_se_crea(base):
    socio(base, "ana@example.test")
    with sesion(base, "ana@example.test") as c:
        r = _crear(c)
        assert r.status_code == 403 and "designar" in r.json()["error"]


# ── Editar (US9) ─────────────────────────────────────────────────────────────────────────────


def test_editar_conserva_las_plazas_y_no_avisa(olga, base):
    f = _crear(olga).json()
    con_plaza(base, f["id"], socio(base, "ana@example.test"))
    cambios = {
        "titulo": "Otra vuelta",
        "descripcion": "",
        "inicio": en_dias(20),
        "limite_inscripcion": en_dias(19),
        "punto_encuentro": "Otra plaza",
        "responsable": "Otra persona",
        "recorrido": "Otro",
        "distancia_km": 8,
        "desnivel_m": 0,
        "dificultad": "alta",
        "ritmo": "Vivo",
        "recomendaciones": "",
        "aforo": 9,
        "audiencia": "cuentas",
    }
    r = _editar(olga, f, **cambios)
    assert r.status_code == 200, r.text
    for campo in set(cambios) - {"inicio", "limite_inscripcion"}:
        assert r.json()[campo] == cambios[campo], campo
    assert (r.json()["version"], r.json()["inscritos"]) == (2, 1)
    assert correos_encolados(base) == []
    accion, actor, motivo, datos = acciones(base)[-1]
    assert (accion, actor, motivo) == ("quedada.editada", "cuenta", None)
    assert set(datos["campos"]) == set(cambios)
    # Guardar lo mismo no sube la versión ni deja otro registro.
    assert _editar(olga, r.json()).json()["version"] == 2
    assert len(acciones(base)) == 2


def test_el_aforo_no_baja_de_las_plazas(olga, base):
    f = _crear(olga).json()
    for correo in ("ana@example.test", "eva@example.test"):
        con_plaza(base, f["id"], socio(base, correo))
    r = _editar(olga, f, aforo=1)
    assert (r.status_code, r.json()["error"]) == (
        409,
        "Hay 2 personas apuntadas: tiene que haber al menos 2 plazas.",
    )
    f = _editar(olga, f, aforo=2).json()
    assert (f["aforo"], f["situacion"]) == (2, "completa")
    f = _editar(olga, f, aforo=None).json()
    assert (f["aforo"], f["situacion"]) == (None, "abierta")
    assert confirmadas(base, f["id"]) == 2


def test_editar_con_datos_anticuados(olga, base):
    f = _crear(olga).json()
    assert _editar(olga, f, titulo="Primero").status_code == 200
    r = _editar(olga, f, titulo="Segundo")
    assert r.status_code == 409
    assert consultar(base, "SELECT titulo FROM quedadas") == [("Primero",)]
    # Un campo que falta no puede vaciar el dato ni quitar el track.
    datos = cuerpo(version=2)
    del datos["gpx_id"]
    r = escribir_cuenta(olga, "PATCH", f"{QUEDADAS}/{f['id']}", json=datos)
    assert (r.status_code, r.json()) == (400, {"error": "Revisa el campo «track GPX»."})


def test_lo_que_ya_no_se_edita(olga, base):
    f = _crear(olga).json()
    assert _editar(olga, f, inicio=en_dias(-1)).status_code == 400
    mover(base, f["id"])
    assert _editar(olga, f, titulo="Tarde").json() == {"error": "Esta quedada ya ha salido."}
    mover(base, f["id"], "now() + interval '3 days'")
    r = escribir_cuenta(
        olga,
        "POST",
        f"{QUEDADAS}/{f['id']}/cancelar",
        json={"motivo": "Lluvia prevista", "version": 1},
    )
    assert r.json()["editable"] is False
    r = _editar(olga, r.json(), titulo="Tarde")
    assert (r.status_code, r.json()) == (409, {"error": "Esta quedada está cancelada."})


def test_con_el_plazo_vencido_se_puede_corregir_lo_demas(olga, base):
    f = _crear(olga, limite_inscripcion=en_dias(5)).json()
    consultar(base, "UPDATE quedadas SET limite_inscripcion = now() - interval '1 hour'")
    f = olga.get(f"{QUEDADAS}/{f['id']}").json()
    assert f["situacion"] == "cerrada"
    f = _editar(olga, f, punto_encuentro="Junto a la fuente").json()
    assert (f["punto_encuentro"], f["situacion"]) == ("Junto a la fuente", "cerrada")
    # Adelantar la salida por delante del límite que ya tenía no vale.
    f = _editar(olga, f, limite_inscripcion=en_dias(8)).json()
    r = _editar(olga, f, inicio=en_dias(2))
    assert "límite de inscripción" in r.json()["error"]


def test_no_se_edita_la_de_otra_persona(olga, base):
    ajena = quedada(base, organizador(base, "eva@example.test"), audiencia="cuentas")
    del_panel = quedada(base, audiencia="cuentas")
    for q in (ajena, del_panel, 999):
        r = escribir_cuenta(olga, "PATCH", f"{QUEDADAS}/{q}", json=cuerpo(version=1))
        assert r.status_code == 404
    f = olga.get(f"{QUEDADAS}/{ajena}").json()
    assert (f["organizo"], f["editable"], f["version"]) == (False, False, None)


def test_sustituir_y_quitar_el_track(olga, base, tmp_path):
    f = _crear(olga, gpx_id=subir_track(olga).json()["id"]).json()
    viejo = f["gpx"]["id"]
    # Conservarlo no lo toca.
    f = _editar(olga, f, titulo="Con el mismo track").json()
    assert f["gpx"]["id"] == viejo
    nuevo = subir_track(olga, OTRO_GPX, "nuevo.gpx").json()["id"]
    f = _editar(olga, f, gpx_id=nuevo).json()
    assert f["gpx"]["id"] == nuevo
    assert olga.get(f"/api/area/archivos/{viejo}").status_code == 404
    assert olga.get(f"/api/area/archivos/{nuevo}").content == OTRO_GPX
    assert [p.read_bytes() for p in _privados(str(tmp_path))] == [OTRO_GPX]
    f = _editar(olga, f, gpx_id=None).json()
    assert f["gpx"] is None and _privados(str(tmp_path)) == []
    assert consultar(base, "SELECT count(*) FROM archivos_privados") == [(0,)]


def test_un_track_ajeno_no_se_lleva_el_que_habia(olga, base, tmp_path):
    f = _crear(olga, gpx_id=subir_track(olga).json()["id"]).json()
    assert _editar(olga, f, titulo="Otro título", gpx_id=999).json() == TRACK_MALO
    ficha = olga.get(f"{QUEDADAS}/{f['id']}").json()
    assert (ficha["titulo"], ficha["gpx"], ficha["version"]) == (f["titulo"], f["gpx"], 1)
    assert olga.get(f"/api/area/archivos/{f['gpx']['id']}").content == GPX


def test_con_el_almacenamiento_averiado_la_edicion_vale(olga, base, tmp_path):
    """El track queda suelto, sin que nadie pueda descargarlo, hasta la limpieza (R3)."""
    f = _crear(olga, gpx_id=subir_track(olga).json()["id"]).json()
    assert isinstance(olga.app.state.almacenamiento, AlmacenamientoLocal)
    olga.app.state.almacenamiento = _Averiado(str(tmp_path))
    r = _editar(olga, f, gpx_id=None)
    assert r.status_code == 200 and r.json()["gpx"] is None
    assert olga.get(f"/api/area/archivos/{f['gpx']['id']}").status_code == 404
    assert consultar(base, "SELECT recurso_id FROM archivos_privados") == [(None,)]


def test_la_hora_guardada_es_la_del_formulario(olga):
    salida = en_dias(30)
    f = _crear(olga, inicio=salida).json()
    exacta = datetime.fromisoformat(f["inicio"])
    assert abs(exacta - (datetime.now(UTC) + timedelta(days=30))) < timedelta(hours=2)
    assert _editar(olga, f).json()["inicio"] == f["inicio"] == a_iso(exacta)
