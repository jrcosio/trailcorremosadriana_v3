"""Rutas ficticias de la biblioteca para las pruebas de la feature 021.

Los lugares y los recorridos son inventados. Las rutas se crean con el servicio de verdad.
"""

from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from app.schemas.area_rutas import RutaEntrada
from app.services import rutas
from app.services.auditoria import Actor
from tests.caminos import camino, montes
from tests.conftest import consultar, escribir, escribir_cuenta
from tests.corredores import admin_de, en_sesion
from tests.salidas import ORG, sesion, subir_track

RUTAS = "/api/area/rutas"
PANEL_RUTAS = "/api/admin/area/rutas"
WIKILOC = "https://es.wikiloc.com/rutas-senderismo/ficticia-1"
# 12,4 km y 630 m: tres montes de 210 m.
TRACK = camino(12.4, montes(3, 210, 12.4))
OTRO_TRACK = camino(5, montes(1, 100, 5))


def cuerpo_ruta(**cambios: Any) -> dict[str, Any]:
    return {
        "titulo": "Ruta ficticia",
        "descripcion": "Sube por el hayedo inventado y baja por la pista.",
        "punto_salida": "Fuente inventada",
        "distancia_km": 12.4,
        "desnivel_m": 630,
        "dificultad": "media",
        "wikiloc_url": None,
        "gpx_id": None,
        **cambios,
    }


def ruta(url: str, autor_id: int | None = None, **cambios: Any) -> int:
    """Publicada por esa cuenta designada o, sin ella, por el panel."""
    actor = Actor("administrador", admin_de(url)) if autor_id is None else Actor("cuenta", autor_id)
    datos = RutaEntrada(**cuerpo_ruta(**cambios)).datos()
    return en_sesion(url, lambda db: rutas.crear(db, actor, datos).id)


def ruta_con_track(
    url: str, disco: str | Path, datos: bytes = TRACK, correo: str = ORG, **cambios: Any
) -> dict[str, Any]:
    """Quien organiza sube un track y publica la ruta: su ficha."""
    with sesion(url, correo, media_dir=str(disco)) as c:
        archivo = subir_track(c, datos, para="ruta").json()["id"]
        r = crear(c, gpx_id=archivo, **cambios)
        assert r.status_code == 201, r.text
        return r.json()


def crear(c: TestClient, **cambios: Any):
    return escribir_cuenta(c, "POST", RUTAS, json=cuerpo_ruta(**cambios))


def formulario(ficha: dict[str, Any], **cambios: Any) -> dict[str, Any]:
    """El formulario entero con lo que hay y lo que cambia, como lo envía la pantalla."""
    datos = {k: ficha[k] for k in cuerpo_ruta() if k != "gpx_id"}
    gpx = ficha["gpx"]["id"] if ficha["gpx"] else None
    return {**datos, "gpx_id": gpx, "version": ficha["version"], **cambios}


def editar(c: TestClient, ficha: dict[str, Any], panel: bool = False, **cambios: Any):
    base, enviar = (PANEL_RUTAS, escribir) if panel else (RUTAS, escribir_cuenta)
    return enviar(c, "PATCH", f"{base}/{ficha['id']}", json=formulario(ficha, **cambios))


def ordenar(c: TestClient, ruta_id: int, accion: str, version: int, panel: bool = False):
    """`retirar` o `publicar`."""
    base, enviar = (PANEL_RUTAS, escribir) if panel else (RUTAS, escribir_cuenta)
    return enviar(c, "POST", f"{base}/{ruta_id}/{accion}", json={"version": version})


def estado(url: str, ruta_id: int, valor: str) -> None:
    """La retira o la publica por debajo, sin pasar por la API."""
    consultar(
        url,
        "UPDATE rutas SET estado = :e, version = version + 1 WHERE id = :r",
        e=valor,
        r=ruta_id,
    )


def acciones_ruta(url: str) -> list[tuple]:
    return [
        tuple(f)
        for f in consultar(
            url,
            "SELECT accion, actor_tipo, motivo, datos FROM auditoria "
            "WHERE accion LIKE 'ruta.%' ORDER BY id",
        )
    ]
