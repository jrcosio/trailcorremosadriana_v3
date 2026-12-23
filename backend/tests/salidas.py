"""Organizadores, quedadas y plazas ficticias para las pruebas de la feature 020.

Las personas, los lugares y los recorridos son inventados: nada de esto es contenido real (FR-051).
Las quedadas se crean con el servicio de verdad; lo que ya ha pasado se consigue moviendo su fecha.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi.testclient import TestClient

from app.schemas.area_quedadas import QuedadaEntrada
from app.services import quedadas
from app.services.auditoria import Actor
from app.services.fechas import hora_peninsular
from tests.conftest import (
    GPX,
    consultar,
    crear_cliente,
    crear_cuenta,
    csrf,
    csrf_cuenta,
    entrar_cuenta,
    socio_vigente,
)
from tests.corredores import admin_de, en_sesion

ORG = "olga@example.test"
QUEDADAS = "/api/area/quedadas"
PANEL = "/api/admin/area/quedadas"


def en_dias(dias: float) -> str:
    """Dentro de esos días, como lo envía el formulario."""
    return hora_peninsular(datetime.now(UTC) + timedelta(days=dias))


def cuerpo(**cambios: Any) -> dict[str, Any]:
    return {
        "titulo": "Vuelta ficticia",
        "descripcion": "Una salida inventada.",
        "inicio": en_dias(10),
        "limite_inscripcion": None,
        "punto_encuentro": "Plaza inventada",
        "responsable": "Olga Ficticia",
        "recorrido": "De un sitio a otro y vuelta.",
        "distancia_km": 12.5,
        "desnivel_m": 640,
        "dificultad": "media",
        "ritmo": "Tranquilo",
        "recomendaciones": "Agua y frontal.",
        "aforo": 5,
        "audiencia": "socios",
        "gpx_id": None,
        "ruta_id": None,
        **cambios,
    }


def designar(url: str, cuenta_id: int) -> int:
    return consultar(
        url,
        "INSERT INTO designaciones_organizador (cuenta_id) VALUES (:c) RETURNING id",
        c=cuenta_id,
    )[0][0]


def organizador(url: str, correo: str = ORG, **kw: Any) -> int:
    """Una cuenta designada que no es socia."""
    cuenta_id = crear_cuenta(url, correo, nombre="Olga", apellidos="Ficticia Ruiz", **kw)
    designar(url, cuenta_id)
    return cuenta_id


def socio(url: str, correo: str, nombre: str = "Ana", apellidos: str = "Prueba Vega") -> int:
    return socio_vigente(url, correo, nombre=nombre, apellidos=apellidos)["cuenta_id"]


def caducar(url: str, cuenta_id: int) -> None:
    """Deja de ser socio: su cuota terminó ayer."""
    consultar(
        url,
        "UPDATE anualidades SET inicio = now() - interval '1 year', fin = now() - interval '1 day'"
        " WHERE socio_id = (SELECT id FROM socios WHERE cuenta_id = :c)",
        c=cuenta_id,
    )


def quedada(url: str, organizador_id: int | None = None, **cambios: Any) -> int:
    """Publicada por esa cuenta o, sin ella, por el panel."""
    actor = (
        Actor("administrador", admin_de(url))
        if organizador_id is None
        else Actor("cuenta", organizador_id)
    )
    datos = QuedadaEntrada(**cuerpo(**cambios)).datos()
    return en_sesion(url, lambda db: quedadas.crear(db, actor, datos).id)


def mover(url: str, quedada_id: int, inicio: str = "now() - interval '1 hour'") -> None:
    """Cambia la salida a una expresión SQL; por defecto, hace una hora."""
    consultar(
        url,
        f"UPDATE quedadas SET inicio = {inicio}, limite_inscripcion = NULL WHERE id = :q",  # noqa: S608
        q=quedada_id,
    )


def con_plaza(url: str, quedada_id: int, cuenta_id: int, estado: str = "confirmada") -> int:
    return consultar(
        url,
        "INSERT INTO inscripciones_quedada (quedada_id, cuenta_id, estado, cancelada_en) "
        "SELECT :q, :c, e, CASE WHEN e = 'cancelada' THEN now() END "
        "FROM CAST(:e AS text) e RETURNING id",
        q=quedada_id,
        c=cuenta_id,
        e=estado,
    )[0][0]


def confirmadas(url: str, quedada_id: int) -> int:
    return consultar(
        url,
        "SELECT count(*) FROM inscripciones_quedada WHERE quedada_id = :q "
        "AND estado = 'confirmada'",
        q=quedada_id,
    )[0][0]


def acciones(url: str) -> list[tuple]:
    """Acción, actor, motivo y datos de cada registro de esta feature, por orden."""
    return [
        tuple(f)
        for f in consultar(
            url,
            "SELECT accion, actor_tipo, motivo, datos FROM auditoria WHERE accion LIKE 'quedada.%' "
            "OR accion LIKE 'organizador.%' ORDER BY id",
        )
    ]


@contextmanager
def sesion(url: str, correo: str, **ajustes: Any) -> Iterator[TestClient]:
    with crear_cliente(url, **ajustes) as c:
        r = entrar_cuenta(c, correo)
        assert r.status_code == 200, r.text
        yield c


def subir_track(
    cliente: TestClient,
    datos: bytes = GPX,
    nombre: str = "vuelta.gpx",
    panel: bool = False,
    para: str | None = None,
):
    ruta = "/api/admin/area/archivos" if panel else "/api/area/archivos"
    ruta += f"?para={para}" if para else ""
    token = csrf(cliente) if panel else csrf_cuenta(cliente)
    return cliente.post(
        ruta,
        files={"file": (nombre, datos, "application/octet-stream")},
        headers={"X-CSRF-Token": token},
    )
