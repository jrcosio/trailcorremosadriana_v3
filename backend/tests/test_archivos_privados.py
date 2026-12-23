"""Feature 020 · US5: tracks privados, su permiso y su limpieza (T007, T016, T028 y T029)."""

import io
import uuid
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app import cli
from app.services import archivos_privados
from app.services.auditoria import Actor
from app.services.membresia import DatoInvalido
from app.storage import AlmacenamientoNoDisponible, crear_almacenamiento
from app.storage.local import AlmacenamientoLocal
from tests.caminos import camino, montes
from tests.conftest import (
    GPX,
    JPEG,
    PDF,
    consultar,
    crear_cliente,
    crear_cuenta,
    entrar,
    entrar_cuenta,
    escribir,
    escribir_cuenta,
    subir,
)
from tests.corredores import en_sesion
from tests.salidas import (
    ORG,
    PANEL,
    QUEDADAS,
    caducar,
    con_plaza,
    cuerpo,
    organizador,
    quedada,
    sesion,
    socio,
    subir_track,
)
from tests.test_almacenamiento_s3 import _ajustes_s3, bucket  # noqa: F401

GPX_MALO = {"error": "El track debe ser un archivo GPX válido."}
OTRO_GPX = GPX.replace(b"Ruta", b"Otra ruta")


@pytest.fixture
def disco(tmp_path) -> str:
    return str(tmp_path)


def _privados(carpeta: str) -> list[Path]:
    return [p for p in Path(carpeta, "privado").rglob("*") if p.is_file()]


def _con_track(url: str, disco: str, **cambios) -> tuple[int, int]:
    """Olga sube un track y publica con él. Devuelve la quedada y el archivo."""
    with sesion(url, ORG, media_dir=disco) as c:
        archivo = subir_track(c).json()["id"]
        r = escribir_cuenta(c, "POST", QUEDADAS, json=cuerpo(gpx_id=archivo, **cambios))
        assert r.status_code == 201, r.text
        return r.json()["id"], archivo


def _suelto(url: str, almacen, cuenta_id: int, datos: bytes = GPX) -> int:
    return en_sesion(
        url,
        lambda db: (
            archivos_privados.subir(
                db, almacen, datos, "ruta.gpx", "quedada", Actor("cuenta", cuenta_id)
            ).id
        ),
    )


def _baja(url: str, disco: str, correo: str | None, archivo: int, metodo: str = "GET") -> int:
    with crear_cliente(url, media_dir=disco) as c:
        if correo:
            assert entrar_cuenta(c, correo).status_code == 200
        return c.request(metodo, f"/api/area/archivos/{archivo}").status_code


# ── Servicio ─────────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("donde", ["local", "s3"])
def test_ciclo_completo_en_los_dos_almacenamientos(base_con_admin, disco, bucket, donde):  # noqa: F811
    from app.core.config import Settings

    olga = organizador(base_con_admin)
    ajustes = _ajustes_s3(bucket) if donde == "s3" else {"media_dir": disco}
    almacen = crear_almacenamiento(Settings(database_url=base_con_admin, **ajustes))
    archivo = _suelto(base_con_admin, almacen, olga)
    [(clave, tipo, tamano, nombre, recurso)] = consultar(
        base_con_admin,
        "SELECT clave, tipo, tamano, nombre_original, recurso_id FROM archivos_privados",
    )
    assert clave.startswith("privado/") and clave.endswith(".gpx") and len(clave) == 44
    assert (tipo, tamano, nombre, recurso) == ("application/gpx+xml", len(GPX), "ruta.gpx", None)
    assert almacen.leer(clave) == GPX
    assert en_sesion(base_con_admin, lambda db: archivos_privados.borrar(db, almacen, archivo))
    assert almacen.leer(clave) is None
    assert consultar(base_con_admin, "SELECT count(*) FROM archivos_privados") == [(0,)]


@pytest.mark.parametrize("donde", ["local", "s3"])
def test_una_copia_no_comparte_nada_con_el_original(base_con_admin, disco, bucket, donde):  # noqa: F811
    """021, R1: es de quien la pide, está suelta y sobrevive al original."""
    from app.core.config import Settings

    url = base_con_admin
    olga, otra = organizador(url), organizador(url, "otra@example.test")
    ajustes = _ajustes_s3(bucket) if donde == "s3" else {"media_dir": disco}
    almacen = crear_almacenamiento(Settings(database_url=url, **ajustes))
    original = _suelto(url, almacen, olga)

    def copiar(db):
        origen = archivos_privados.obtener(db, original)
        copia = archivos_privados.copiar(db, almacen, origen, "ruta", Actor("cuenta", otra))
        return copia and copia.id

    copia = en_sesion(url, copiar)
    filas = consultar(
        url,
        "SELECT id, clave, sha256, tamano, tipo, nombre_original, recurso_tipo, recurso_id, "
        "subido_por_cuenta FROM archivos_privados ORDER BY id",
    )
    assert [f[0] for f in filas] == [original, copia]
    assert filas[0][1] != filas[1][1] and filas[0][2:6] == filas[1][2:6]
    assert filas[1][6:] == ("ruta", None, otra)
    assert en_sesion(url, lambda db: archivos_privados.borrar(db, almacen, original))
    assert almacen.leer(filas[1][1]) == GPX
    # Si el objeto ya no está, no se crea nada.
    almacen.borrar(filas[1][1])
    original = copia
    assert en_sesion(url, copiar) is None
    assert consultar(url, "SELECT count(*) FROM archivos_privados") == [(1,)]


@pytest.mark.parametrize(
    "clave",
    [
        "privado/../secreto.gpx",
        "privado/" + "A" * 32 + ".gpx",
        "privado/privado/" + "a" * 32 + ".gpx",
        "privado//" + "a" * 32 + ".gpx",
        "otro/" + "a" * 32 + ".gpx",
        "/privado/" + "a" * 32 + ".gpx",
        "privado/" + "a" * 32 + ".gpx\n",
    ],
)
def test_el_disco_solo_admite_claves_con_su_forma(disco, clave):
    almacen = AlmacenamientoLocal(disco)
    with pytest.raises(ValueError):
        almacen.guardar(clave, GPX, "application/gpx+xml")
    assert list(Path(disco).rglob("*.gpx*")) == []


def test_adjuntar_solo_lo_propio_y_una_vez(base_con_admin, disco):
    """FR-043: el que ya cuelga de otra quedada, el de otra persona o uno inexistente, no."""
    olga, eva = organizador(base_con_admin), organizador(base_con_admin, "eva@example.test")
    almacen = AlmacenamientoLocal(disco)
    archivo = _suelto(base_con_admin, almacen, olga)
    q = quedada(base_con_admin, olga)

    def adjuntar(archivo_id, actor):
        en_sesion(
            base_con_admin,
            lambda db: archivos_privados.adjuntar(db, archivo_id, "quedada", q, actor),
        )

    # Ni otra cuenta ni una administración con el mismo número.
    for actor in (Actor("cuenta", eva), Actor("administrador", olga)):
        with pytest.raises(DatoInvalido, match="track GPX"):
            adjuntar(archivo, actor)
    adjuntar(archivo, Actor("cuenta", olga))
    for repetido in (archivo, 999):
        with pytest.raises(DatoInvalido, match="track GPX"):
            adjuntar(repetido, Actor("cuenta", olga))
    # Mientras cuelga de una quedada, no se borra.
    assert not en_sesion(base_con_admin, lambda db: archivos_privados.borrar(db, almacen, archivo))
    assert len(_privados(disco)) == 1


class _Averiado(AlmacenamientoLocal):
    def borrar(self, clave: str) -> None:
        raise AlmacenamientoNoDisponible("averiado")


def test_si_no_se_puede_borrar_el_objeto_la_fila_se_queda(
    base_con_admin, disco, caplog, monkeypatch
):
    """Primero el objeto: nunca queda uno que nadie recuerde (R3)."""
    # Al migrar la base de pruebas, alembic desactiva los registros ya creados.
    monkeypatch.setattr(archivos_privados.registro, "disabled", False)
    archivo = _suelto(base_con_admin, AlmacenamientoLocal(disco), organizador(base_con_admin))
    [(clave,)] = consultar(base_con_admin, "SELECT clave FROM archivos_privados")
    with pytest.raises(AlmacenamientoNoDisponible):
        en_sesion(
            base_con_admin, lambda db: archivos_privados.borrar(db, _Averiado(disco), archivo)
        )
    assert consultar(base_con_admin, "SELECT count(*) FROM archivos_privados") == [(1,)]
    en_sesion(
        base_con_admin,
        lambda db: archivos_privados.borrar_sustituido(db, _Averiado(disco), archivo),
    )
    assert str(archivo) in caplog.text and clave not in caplog.text


# ── Subida (FR-041, FR-045) ──────────────────────────────────────────────────────────────────


def test_subida_del_organizador(base_con_admin, disco):
    organizador(base_con_admin)
    with sesion(base_con_admin, ORG, media_dir=disco) as c:
        r = subir_track(c, nombre="../Vuelta al Peña.gpx")
        assert r.status_code == 201, r.text
        assert set(r.json()) == {"id", "nombre", "tamano"}
        assert "/" not in r.json()["nombre"] and r.json()["tamano"] == len(GPX)
        # Suelto, no es de nadie todavía: tampoco lo descarga quien lo subió.
        assert c.get(f"/api/area/archivos/{r.json()['id']}").status_code == 404
    assert len(_privados(disco)) == 1


@pytest.mark.parametrize(
    "datos",
    [
        JPEG,
        PDF,
        b"<html></html>",
        b"<gpx",
        b"",
        b'<!DOCTYPE gpx [<!ENTITY a "b">]><gpx/>',
        b'<?xml version="1.0" encoding="inventada"?><gpx/>',
    ],
)
def test_solo_se_admite_un_gpx(base_con_admin, disco, datos):
    organizador(base_con_admin)
    with sesion(base_con_admin, ORG, media_dir=disco) as c:
        r = subir_track(c, datos)
        assert r.status_code == 400
        if datos:
            assert r.json() == GPX_MALO
    assert _privados(disco) == []


def test_tamano_maximo_y_limite_por_hora(base_con_admin, disco):
    organizador(base_con_admin)
    with sesion(base_con_admin, ORG, media_dir=disco, upload_max_bytes=len(GPX)) as c:
        assert subir_track(c).status_code == 201
        assert subir_track(c, GPX + b" ").status_code == 413
        for _ in range(18):
            assert subir_track(c, b"no").status_code == 400
        r = subir_track(c)
        assert r.status_code == 429 and "Retry-After" in r.headers
    assert len(_privados(disco)) == 1


def test_quien_puede_subir(base_con_admin, disco):
    organizador(base_con_admin)
    socio(base_con_admin, "ana@example.test")
    ficheros = {"file": ("a.gpx", GPX)}
    with sesion(base_con_admin, "ana@example.test", media_dir=disco) as c:
        assert subir_track(c).status_code == 403
        assert c.post("/api/admin/area/archivos", files=ficheros).status_code == 401
    with sesion(base_con_admin, ORG, media_dir=disco) as c:
        assert c.post("/api/area/archivos", files=ficheros).status_code == 403  # sin CSRF
    with crear_cliente(base_con_admin, media_dir=disco) as c:
        assert c.post("/api/area/archivos", files=ficheros).status_code == 401
        entrar(c)
        assert subir_track(c).status_code == 401
        assert subir_track(c, panel=True).status_code == 201
    with crear_cliente(base_con_admin, media_dir=disco, area_activa="no") as c:
        entrar(c)
        assert subir_track(c, panel=True).status_code == 404
    assert len(_privados(disco)) == 1


def test_el_track_de_una_ruta_se_analiza_al_subirlo(base_con_admin, disco):
    """021, R4 y R5: solo con `para=ruta`; sin decirlo, la respuesta es la de siempre."""
    organizador(base_con_admin)
    datos = camino(12.4, montes(3, 210, 12.4))
    with sesion(base_con_admin, ORG, media_dir=disco) as c:
        normal, de_ruta = subir_track(c, datos), subir_track(c, datos, para="ruta")
        assert subir_track(c, para="quedada").status_code == 201
        assert subir_track(c, para="noticia").status_code == 400
        corto = subir_track(c, para="ruta").json()
    assert set(normal.json()) == {"id", "nombre", "tamano"}
    analisis = de_ruta.json()["analisis"]
    # El suavizado redondea las cimas: unos metros menos de los 630 (SC-005 admite un 10 %).
    assert analisis["distancia_km"] == 12.4 and 600 <= analisis["desnivel_m"] <= 630
    assert corto["analisis"] is None  # un solo punto: vale, pero no hay nada que proponer
    guardados = consultar(
        base_con_admin, "SELECT recurso_tipo, analisis FROM archivos_privados ORDER BY id"
    )
    assert guardados == [
        ("quedada", None),
        ("ruta", analisis),
        ("quedada", None),
        ("ruta", None),
    ]


def test_el_panel_tambien_sube_tracks_de_rutas(cliente_admin, base_con_admin):
    r = subir_track(cliente_admin, camino(5), panel=True, para="ruta")
    assert r.status_code == 201 and r.json()["analisis"]["distancia_km"] == 5.0


def test_un_track_de_ruta_no_sirve_para_una_quedada(base_con_admin, disco):
    organizador(base_con_admin)
    with sesion(base_con_admin, ORG, media_dir=disco) as c:
        archivo = subir_track(c, para="ruta").json()["id"]
        r = escribir_cuenta(c, "POST", QUEDADAS, json=cuerpo(gpx_id=archivo))
    assert (r.status_code, r.json()) == (
        400,
        {"error": archivos_privados.NO_ADJUNTABLE[archivos_privados.GPX]},
    )


# ── Descarga (FR-040, FR-042, FR-044; SC-004) ────────────────────────────────────────────────


def test_descarga_identica_y_sin_dejar_copia(base_con_admin, disco):
    organizador(base_con_admin)
    socio(base_con_admin, "ana@example.test")
    q, archivo = _con_track(base_con_admin, disco)
    with sesion(base_con_admin, "ana@example.test", media_dir=disco) as c:
        assert c.get(f"{QUEDADAS}/{q}").json()["gpx"] == {
            "id": archivo,
            "nombre": "vuelta.gpx",
            "tamano": len(GPX),
        }
        r = c.get(f"/api/area/archivos/{archivo}")
        assert (r.status_code, r.content) == (200, GPX)
        assert r.headers["content-type"].startswith("application/gpx+xml")
        assert r.headers["content-disposition"] == 'attachment; filename="vuelta.gpx"'
        assert r.headers["cache-control"] == "private, no-store"
        assert r.headers["x-content-type-options"] == "nosniff"
        assert "sandbox" in r.headers["content-security-policy"]
        assert "etag" not in r.headers
        cabeza = c.head(f"/api/area/archivos/{archivo}")
        assert (cabeza.status_code, cabeza.content) == (200, b"")
        for cabecera in ("content-type", "content-length", "content-disposition", "cache-control"):
            assert cabeza.headers[cabecera] == r.headers[cabecera]


PERSONAS = {
    "sin_sesion": (401, 401),
    "cuenta": (404, 200),
    "socia": (200, 200),
    "antigua_con_plaza": (404, 200),
    "suspendida": (401, 401),
    "organiza": (200, 200),
    "otro_organizador": (404, 200),
}


def test_quien_descarga_segun_audiencia_y_estado(base_con_admin, disco):
    """SC-004: cada persona con las dos audiencias, publicada, pasada y cancelada."""
    url = base_con_admin
    organizador(url)
    organizador(url, "otro_organizador@example.test")
    crear_cuenta(url, "cuenta@example.test")
    socio(url, "socia@example.test")
    antigua = socio(url, "antigua_con_plaza@example.test")
    caducar(url, antigua)
    socio(url, "suspendida@example.test")
    tracks = [_con_track(url, disco, audiencia=a) for a in ("socios", "cuentas")]
    for q, _ in tracks:
        con_plaza(url, q, antigua)

    clientes = {}
    for persona in PERSONAS:
        clientes[persona] = crear_cliente(url, media_dir=disco)
        if persona != "sin_sesion":
            correo = ORG if persona == "organiza" else f"{persona}@example.test"
            assert entrar_cuenta(clientes[persona], correo).status_code == 200
    consultar(
        url,
        "UPDATE cuentas SET estado = 'suspendida', suspendida_en = now() "
        "WHERE correo = 'suspendida@example.test'",
    )

    def comprobar(cancelada: bool = False) -> None:
        for persona, esperado in PERSONAS.items():
            for (_, archivo), permitido in zip(tracks, esperado, strict=True):
                codigo = 404 if cancelada and permitido == 200 else permitido
                for metodo in ("GET", "HEAD"):
                    r = clientes[persona].request(metodo, f"/api/area/archivos/{archivo}")
                    assert r.status_code == codigo, (persona, archivo, metodo)

    comprobar()
    consultar(url, "UPDATE quedadas SET inicio = now() - interval '1 day'")
    comprobar()
    consultar(
        url,
        "UPDATE quedadas SET estado = 'cancelada', cancelada_en = now(), "
        "motivo_cancelacion = 'Lluvia'",
    )
    comprobar(cancelada=True)


def test_el_permiso_se_mira_en_cada_descarga(base_con_admin, disco):
    organizador(base_con_admin)
    ana = socio(base_con_admin, "ana@example.test")
    q, archivo = _con_track(base_con_admin, disco)
    ruta = f"/api/area/archivos/{archivo}"
    with sesion(base_con_admin, "ana@example.test", media_dir=disco) as c:
        assert c.get(ruta).status_code == 200
        caducar(base_con_admin, ana)
        r = c.get(ruta)
        assert (r.status_code, r.json()) == (404, c.get("/api/area/archivos/999").json())
        assert c.get(ruta, headers={"If-None-Match": "*"}).status_code == 404
    # Los dos enlaces tienen que coincidir: uno solo no basta (R2).
    consultar(base_con_admin, "UPDATE quedadas SET gpx_id = NULL")
    assert _baja(base_con_admin, disco, ORG, archivo) == 404
    consultar(base_con_admin, "UPDATE quedadas SET gpx_id = :a", a=archivo)
    assert _baja(base_con_admin, disco, ORG, archivo) == 200
    consultar(base_con_admin, "DELETE FROM quedadas WHERE id = :q", q=q)
    assert _baja(base_con_admin, disco, ORG, archivo) == 404


def test_objeto_perdido_e_identificadores_raros(base_con_admin, disco):
    organizador(base_con_admin)
    _, archivo = _con_track(base_con_admin, disco)
    [fichero] = _privados(disco)
    fichero.unlink()
    assert _baja(base_con_admin, disco, ORG, archivo) == 404
    with sesion(base_con_admin, ORG, media_dir=disco) as c:
        for raro in ("0", "-1", "abc", str(2**63), "1.5"):
            assert c.get(f"/api/area/archivos/{raro}").status_code in (400, 404), raro


def test_descarga_del_panel(cliente_admin, base_con_admin, disco):
    """La administración descarga el de cualquier quedada, también cancelada (FR-042)."""
    organizador(base_con_admin)
    q, archivo = _con_track(base_con_admin, disco)
    ruta = f"/api/admin/area/archivos/{archivo}"
    with crear_cliente(base_con_admin, media_dir=disco) as c:
        assert c.get(ruta).status_code == 401
        entrar(c)
        assert c.get(ruta).content == GPX
        r = escribir(
            c, "POST", f"{PANEL}/{q}/cancelar", json={"motivo": "Lluvia prevista", "version": 1}
        )
        assert r.status_code == 200, r.text
        assert c.get(ruta).content == GPX
        assert c.get(f"/api/area/archivos/{archivo}").status_code == 401
        suelto = subir_track(c, panel=True).json()["id"]
        assert c.get(f"/api/admin/area/archivos/{suelto}").status_code == 404


@pytest.mark.parametrize("donde", ["local", "s3"])
def test_media_no_conoce_los_privados(base_con_admin, disco, bucket, donde):  # noqa: F811
    organizador(base_con_admin)
    ajustes = _ajustes_s3(bucket) if donde == "s3" else {"media_dir": disco}
    with sesion(base_con_admin, ORG, **ajustes) as c:
        assert subir_track(c).status_code == 201
        [(clave,)] = consultar(base_con_admin, "SELECT clave FROM archivos_privados")
        sola = clave.removeprefix("privado/")
        for ruta in (
            clave,
            clave.replace("/", "%2F"),
            clave.replace("/", "%252F"),
            "./" + clave,
            "x/../" + clave,
            "%2e%2e/" + clave,
            sola,
            clave.upper(),
        ):
            for metodo in ("GET", "HEAD"):
                r = c.request(metodo, f"/media/{ruta}")
                # `HEAD` sobre lo que no tiene forma de clave ni siquiera llega a `/media`.
                assert r.status_code in ((404,) if metodo == "GET" else (404, 405)), ruta
                assert GPX not in r.content


# ── Limpiezas (FR-046) ───────────────────────────────────────────────────────────────────────


def _orden(url, almacen, *args, entrada=""):
    salida = io.StringIO()
    codigo = cli.main(
        list(args),
        database_url=url,
        entrada=io.StringIO(entrada),
        salida=salida,
        almacenamiento=almacen,
    )
    return codigo, salida.getvalue()


@pytest.fixture
def limpieza(base_con_admin, disco):
    """Un track en uso y otro suelto, los dos de hace dos días; y uno suelto reciente."""
    olga = organizador(base_con_admin)
    almacen = AlmacenamientoLocal(disco)
    _, en_uso = _con_track(base_con_admin, disco)
    viejo = _suelto(base_con_admin, almacen, olga)
    consultar(base_con_admin, "UPDATE archivos_privados SET creado_en = now() - interval '2 days'")
    reciente = _suelto(base_con_admin, almacen, olga, OTRO_GPX)
    return base_con_admin, almacen, (en_uso, viejo, reciente)


def _ids(url) -> set[int]:
    return {i for (i,) in consultar(url, "SELECT id FROM archivos_privados")}


def test_limpiar_privados(limpieza, disco):
    url, almacen, (en_uso, viejo, reciente) = limpieza
    codigo, texto = _orden(url, almacen, "limpiar-privados")
    assert codigo == 0 and f"1 archivo privados sin usar ({len(GPX)} bytes)." in texto
    assert _ids(url) == {en_uso, viejo, reciente}
    codigo, texto = _orden(url, almacen, "limpiar-privados", "--borrar", entrada="no\n")
    assert codigo == 1 and _ids(url) == {en_uso, viejo, reciente}
    codigo, texto = _orden(url, almacen, "limpiar-privados", "--borrar", entrada="BORRAR\n")
    assert codigo == 0 and "1 archivo eliminado." in texto
    assert _ids(url) == {en_uso, reciente} and len(_privados(disco)) == 2
    assert "No hay archivos" in _orden(url, almacen, "limpiar-privados")[1]


def test_el_que_se_adjunta_entretanto_se_queda(limpieza):
    url, almacen, (en_uso, viejo, reciente) = limpieza
    engine = create_engine(url)
    with Session(engine) as db:
        lista = archivos_privados.huerfanos(db, 24)
        assert [a.id for a in lista] == [viejo]
        db.rollback()
        consultar(url, "UPDATE archivos_privados SET recurso_id = 99 WHERE id = :v", v=viejo)
        assert archivos_privados.borrar_huerfanos(db, almacen, lista) == 0
    engine.dispose()
    assert _ids(url) == {en_uso, viejo, reciente}


def test_limpiar_archivos_no_toca_los_privados(limpieza, disco):
    url, almacen, ids = limpieza
    publico = uuid.uuid4().hex + ".jpg"
    almacen.guardar(publico, JPEG, "image/jpeg")
    consultar(
        url,
        "INSERT INTO archivos (clave, tipo, tamano, sha256, creado_en) VALUES "
        "(:c, 'image/jpeg', 1, '', now() - interval '3 days')",
        c=publico,
    )
    codigo, texto = _orden(url, almacen, "limpiar-archivos", "--borrar", entrada="BORRAR\n")
    assert codigo == 0 and "privado/" not in texto and almacen.leer(publico) is None
    assert _ids(url) == set(ids) and len(_privados(disco)) == 3


def test_la_subida_publica_sigue_igual(cliente_admin):
    r = subir(cliente_admin, GPX, "ruta.gpx")
    assert r.status_code == 200 and r.json()["url"].startswith("/media/")
    assert "privado" not in r.json()["url"]


# ── Documentos y fotos de la asociación (023, R2 y R3) ───────────────────────────────────────


def test_un_pdf_y_una_foto_solo_valen_para_lo_suyo(base_con_admin, disco):
    from tests.test_fotos import codificar, imagen

    foto = codificar(imagen())
    casos = {
        "publicacion": (PDF, "El archivo debe ser un PDF."),
        "foto": (foto, "La foto debe ser una imagen JPG, PNG o WebP."),
        "quedada": (GPX, "El track debe ser un archivo GPX válido."),
        "ruta": (GPX, "El track debe ser un archivo GPX válido."),
    }
    with crear_cliente(base_con_admin, media_dir=disco) as c:
        entrar(c)
        for para, (bueno, mensaje) in casos.items():
            for datos in (PDF, foto, GPX, b"nada", b""):
                r = subir_track(c, datos, "un nombre.bin", panel=True, para=para)
                if datos == bueno:
                    assert r.status_code == 201, r.text
                else:
                    assert r.status_code == 400, (para, datos[:8])
                    assert r.json()["error"] in (mensaje, "Selecciona un archivo.")
        assert subir_track(c, PDF, panel=True, para="otra").status_code == 400
    guardados = consultar(
        base_con_admin,
        "SELECT recurso_tipo, tipo, nombre_original, analisis IS NULL FROM archivos_privados "
        "ORDER BY id",
    )
    assert guardados[:2] == [
        ("publicacion", "application/pdf", "un nombre.bin", True),
        ("publicacion", "image/jpeg", None, False),
    ]


def test_lo_que_responde_cada_subida(base_con_admin, disco):
    """El formulario enseña el nombre del PDF y las medidas de la foto antes de guardar."""
    from tests.test_fotos import codificar, imagen

    with crear_cliente(base_con_admin, media_dir=disco) as c:
        entrar(c)
        pdf = subir_track(c, PDF, "acta.pdf", panel=True, para="publicacion").json()
        foto = subir_track(c, codificar(imagen()), panel=True, para="foto").json()
        assert pdf == {"id": pdf["id"], "nombre": "acta.pdf", "tamano": len(PDF)}
        assert foto.keys() == {"id", "tamano", "ancho", "alto"}
        assert (foto["ancho"], foto["alto"]) == (400, 200)
        # Sueltos, ni la administración los descarga.
        for archivo in (pdf, foto):
            assert c.get(f"/api/admin/area/archivos/{archivo['id']}").status_code == 404


def test_quien_organiza_no_sube_documentos_ni_fotos(base_con_admin, disco):
    organizador(base_con_admin)
    with sesion(base_con_admin, ORG, media_dir=disco) as c:
        for para in ("publicacion", "foto"):
            assert subir_track(c, PDF, "acta.pdf", para=para).status_code == 400
    assert consultar(base_con_admin, "SELECT count(*) FROM archivos_privados") == [(0,)]
    assert _privados(disco) == []
