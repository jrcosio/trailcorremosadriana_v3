"""Clasificaciones, solicitudes y vinculaciones ficticias para las pruebas de la feature 019.

Las personas, los tiempos y las ediciones son inventados: nada de esto es contenido real (FR-048).
Las vinculaciones se crean con los servicios de verdad, no con SQL.
"""

from collections.abc import Callable
from typing import Any

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.services import clasificaciones, vinculos
from tests.conftest import consultar

EVIDENCIA = True
CLASE = "trail-27k-2026"

# Dorsal, nombre, puesto, tiempo, categoría, sexo y estado. Con un empate en el tercer puesto.
CORREDORES: list[tuple[str, str, int | None, str, str, str, str]] = [
    ("101", "Ana Ficticia Peña", 1, "02:30:00", "Senior", "F", "Finalizado"),
    ("102", "Luis Inventado", 2, "02:35:10", "Senior", "M", "Finalizado"),
    ("A7", "Eva Supuesta", 3, "02:41:33", "Veterana", "F", "Finalizado"),
    ("104", "Noa Simulada", 3, "02:41:33", "Veterana", "F", ""),
    ("105", "Iria Imaginada", 5, "02:50:00", "Veterana", "F", "Finalizado"),
    ("106", "Teo Hipotético", None, "", "Senior", "M", "Retirado"),
    ("107", "Mar Irreal", 6, "03:10:00", "", "F", "Finalizado"),
]


def en_sesion[T](url: str, accion: Callable[[Session], T]) -> T:
    """Ejecuta una operación de servicio y la confirma, como hace una ruta."""
    engine = create_engine(url)
    try:
        with Session(engine) as db:
            resultado = accion(db)
            db.commit()
            return resultado
    finally:
        engine.dispose()


def filas(datos: list[tuple] | None = None) -> list[dict[str, Any]]:
    claves = ("bib", "name", "position", "time", "category", "gender", "status")
    return [
        {**dict(zip(claves, d, strict=True)), "club": "Club ficticio"}
        for d in (CORREDORES if datos is None else datos)
    ]


def clasificar(
    url: str,
    datos: list[tuple] | None = None,
    slug: str = "trail-27k",
    anio: int = 2026,
    publicada: bool = True,
) -> str:
    """Importa o sustituye una clasificación, como el operador; devuelve su identificador."""
    en_sesion(
        url,
        lambda db: clasificaciones.importar_directo(
            db, slug, str(anio), f"Ficticia {anio}", "ficticia.csv", filas(datos), publicada, True
        ),
    )
    return f"{slug}-{anio}"


def prueba(url: str, anio: int, slug: str = "trail-27k", km: float = 27, desnivel: int = 1700):
    """La prueba en otra edición (o cambia la distancia de una que ya existe)."""
    consultar(url, "INSERT INTO ediciones (anio) VALUES (:a) ON CONFLICT DO NOTHING", a=anio)
    consultar(
        url,
        "INSERT INTO carreras_edicion (carrera_id, edicion_id, km, desnivel, precio, imagen) "
        "SELECT c.id, e.id, :km, :d, '0 €', '/reused/x.webp' FROM carreras c, ediciones e "
        "WHERE c.slug = :s AND e.anio = :a "
        "ON CONFLICT (carrera_id, edicion_id) DO UPDATE SET km = :km, desnivel = :d",
        a=anio,
        s=slug,
        km=km,
        d=desnivel,
    )


def abrir(url: str, acceso: str = "cuentas") -> None:
    consultar(url, "UPDATE ajustes_area SET pasaporte_acceso = :a", a=acceso)


def pedir(url: str, cuenta_id: int, dorsal: str, clase: str = CLASE, comentario: str = "") -> int:
    """Una solicitud pendiente; devuelve su identificador."""
    return en_sesion(
        url, lambda db: vinculos.solicitar(db, cuenta_id, clase, dorsal, comentario).solicitud.id
    )


def fila_de(url: str, dorsal: str, clase: str = CLASE) -> int:
    [(resultado,)] = consultar(
        url,
        "SELECT r.id FROM resultados r JOIN clasificaciones c ON c.id = r.clasificacion_id "
        "WHERE c.identificador = :c AND r.dorsal = :d",
        c=clase,
        d=dorsal,
    )
    return resultado


def version_de(url: str, solicitud: int) -> int:
    return consultar(url, "SELECT version FROM solicitudes_vinculo WHERE id = :i", i=solicitud)[0][
        0
    ]


def admin_de(url: str) -> int:
    return consultar(url, "SELECT id FROM administradores ORDER BY id")[0][0]


def aprobar(url: str, solicitud: int, dorsal: str, clase: str = CLASE) -> int:
    """Aprueba con la fila de ese dorsal; devuelve la vinculación."""
    fila, version, admin = fila_de(url, dorsal, clase), version_de(url, solicitud), admin_de(url)
    en_sesion(
        url, lambda db: vinculos.aprobar(db, solicitud, version, admin, fila, EVIDENCIA, None)
    )
    [(vinculo,)] = consultar(
        url, "SELECT id FROM vinculos_resultado WHERE solicitud_id = :s", s=solicitud
    )
    return vinculo


def vincular(url: str, cuenta_id: int, dorsal: str, clase: str = CLASE) -> int:
    return aprobar(url, pedir(url, cuenta_id, dorsal, clase), dorsal, clase)


def estados(url: str) -> list[tuple]:
    """Estado, fila y versión de cada vinculación, por orden de alta."""
    return [
        tuple(f)
        for f in consultar(
            url, "SELECT estado, resultado_id, version FROM vinculos_resultado ORDER BY id"
        )
    ]
