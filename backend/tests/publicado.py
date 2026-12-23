"""Boletines, documentos y resúmenes ficticios para las pruebas de la feature 023.

Los textos, los conceptos y los importes son inventados: nada de esto es contenido real (FR-037).
"""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from fastapi.testclient import TestClient

from app.schemas.area_asociacion import PublicacionNueva
from app.services import publicaciones
from tests.conftest import PDF, consultar, crear_cliente, entrar, escribir
from tests.corredores import admin_de, en_sesion
from tests.salidas import subir_track
from tests.test_fotos import codificar, imagen

PANEL = "/api/admin/area/publicaciones"
SECCION = "/api/area/asociacion"
ARCHIVOS = "/api/area/archivos"
ARCHIVOS_PANEL = "/api/admin/area/archivos"
FOTO = codificar(imagen())
MOTIVO = "Tenía una errata"

# Lo que hace falta para publicar cada tipo, y nada más.
COMPLETAS: dict[str, dict[str, Any]] = {
    "boletin": {"titulo": "Entrada inventada", "ejercicio": 2026, "cuerpo": "Un texto inventado."},
    "documento": {"titulo": "Documento inventado", "categoria": "acta", "cuerpo": "Un acta."},
    "resumen_economico": {
        "titulo": "Cuentas inventadas",
        "ejercicio": 2026,
        "partidas": [
            {"concepto": "Concepto uno", "importe_centimos": 123456},
            {"concepto": "Concepto dos", "importe_centimos": 1},
        ],
    },
}


def entrada(tipo: str = "boletin", **cambios: Any) -> dict[str, Any]:
    return {"tipo": tipo, "fecha": "2026-03-01", **COMPLETAS[tipo], **cambios}


def publicacion(url: str, tipo: str = "boletin", estado: str = "publicada", **cambios: Any) -> int:
    """Creada con el servicio de verdad y llevada a ese estado."""
    admin = admin_de(url)
    datos = PublicacionNueva(**entrada(tipo, **cambios)).datos()

    def preparar(db):
        i = publicaciones.crear(db, datos, admin)
        if estado != "borrador":
            publicaciones.publicar(db, i, 1, admin, confirma_audiencia=True)
        if estado == "retirada":
            publicaciones.retirar(db, i, 2, MOTIVO, admin)
        return i

    return en_sesion(url, preparar)


@contextmanager
def panel(url: str, **ajustes: Any) -> Iterator[TestClient]:
    with crear_cliente(url, **ajustes) as c:
        assert entrar(c).status_code == 200
        yield c


def subir_pdf(c: TestClient, datos: bytes = PDF, nombre: str = "acta.pdf") -> int:
    r = subir_track(c, datos, nombre, panel=True, para="publicacion")
    assert r.status_code == 201, r.text
    return r.json()["id"]


def subir_foto(c: TestClient, datos: bytes = FOTO) -> int:
    r = subir_track(c, datos, "IMG_20260102.jpg", panel=True, para="foto")
    assert r.status_code == 201, r.text
    return r.json()["id"]


def alta(c: TestClient, tipo: str = "boletin", **cambios: Any) -> dict[str, Any]:
    r = escribir(c, "POST", PANEL, json=entrada(tipo, **cambios))
    assert r.status_code == 201, r.text
    return r.json()


def cambiar(c: TestClient, f: dict[str, Any], **cambios: Any):
    return escribir(c, "PATCH", f"{PANEL}/{f['id']}", json={"version": f["version"], **cambios})


def hacer(c: TestClient, f: dict[str, Any], accion: str, **datos: Any):
    return escribir(
        c, "POST", f"{PANEL}/{f['id']}/{accion}", json={"version": f["version"], **datos}
    )


def acciones(url: str) -> list[tuple]:
    """Acción, motivo y datos de cada registro de esta feature, por orden."""
    return [
        tuple(f)
        for f in consultar(
            url,
            "SELECT accion, motivo, datos FROM auditoria WHERE accion LIKE 'publicacion.%' "
            "ORDER BY id",
        )
    ]
