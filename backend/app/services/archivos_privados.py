"""Archivos reservados: guardar, adjuntar a su recurso, soltar y limpiar (feature 020, R2 y R3).

No sabe de quedadas ni de publicaciones. Quién puede leer lo decide el recurso del que cuelga cada
archivo, en `api/area_archivos.py`; aquí solo se garantiza que un archivo es de quien lo subió, que
se adjunta una vez y que el almacenamiento y la base no se contradicen.

Al borrar va primero el objeto y luego la fila, al revés que en `archivos`: así nunca queda un
objeto que nadie recuerde.
"""

import hashlib
import logging
import uuid
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ArchivoPrivado
from app.services import analisis_gpx, fotos
from app.services.archivos import EXTENSIONES, ArchivoRechazado, detectar_tipo, sanear_nombre
from app.services.auditoria import Actor
from app.services.membresia import DatoInvalido, ahora_utc, con_bloqueo
from app.storage import Almacenamiento, AlmacenamientoNoDisponible

registro = logging.getLogger(__name__)

PREFIJO = "privado/"
GPX = "application/gpx+xml"
PDF = "application/pdf"
JPEG = "image/jpeg"
SOLO_GPX = ((GPX,), "El track debe ser un archivo GPX válido.")
FOTO = "foto"
# Para qué se puede subir, qué se admite y qué se dice si no lo es.
ADMITIDOS = {
    "quedada": SOLO_GPX,
    "ruta": SOLO_GPX,
    "publicacion": ((PDF,), "El archivo debe ser un PDF."),
    FOTO: ((JPEG, "image/png", "image/webp"), "La foto debe ser una imagen JPG, PNG o WebP."),
}
# De qué cuelga lo que no se llama igual que su recurso (023, R2).
RECURSO = {FOTO: "publicacion"}
# Lo que se calcula una vez, al subirlo, y se guarda con el archivo (021, R4).
ANALISIS: dict[str, Callable[[bytes], dict[str, Any] | None]] = {"ruta": analisis_gpx.analizar}
# Por su contenido: cada hueco de un formulario espera uno solo.
NO_ADJUNTABLE = {
    GPX: "Revisa el campo «track GPX»: vuelve a elegir el archivo.",
    PDF: "Revisa el campo «archivo PDF»: vuelve a elegir el archivo.",
    JPEG: "Revisa el campo «foto»: vuelve a elegirla.",
}


def subir(
    db: Session,
    almacenamiento: Almacenamiento,
    datos: bytes,
    nombre: str | None,
    para: str,
    actor: Actor,
) -> ArchivoPrivado:
    """Valida el contenido y lo guarda suelto: hasta adjuntarlo, nadie puede descargarlo."""
    tipos, mensaje = ADMITIDOS[para]
    tipo = detectar_tipo(datos)
    if tipo not in tipos:
        raise ArchivoRechazado(mensaje)
    recurso_tipo = RECURSO.get(para, para)
    if para == FOTO:
        # Se guarda rehecha y sin nombre: el de un móvil dice cuándo se hizo (023, R3).
        foto = fotos.preparar(datos)
        medidas = {"ancho": foto.ancho, "alto": foto.alto}
        return _guardar(db, almacenamiento, foto.datos, JPEG, None, recurso_tipo, actor, medidas)
    analizar = ANALISIS.get(para)
    analisis = analizar(datos) if analizar else None
    return _guardar(
        db, almacenamiento, datos, tipo, sanear_nombre(nombre), recurso_tipo, actor, analisis
    )


def copiar(
    db: Session,
    almacenamiento: Almacenamiento,
    origen: ArchivoPrivado,
    recurso_tipo: str,
    actor: Actor,
) -> ArchivoPrivado | None:
    """Otro archivo con el mismo contenido, suelto y de quien lo pide; nulo si falta el objeto.

    A partir de aquí no comparten nada: borrar uno no toca el otro (021, R1).
    """
    datos = almacenamiento.leer(origen.clave)
    if datos is None:
        return None
    return _guardar(
        db, almacenamiento, datos, origen.tipo, origen.nombre_original, recurso_tipo, actor
    )


def _guardar(
    db: Session,
    almacenamiento: Almacenamiento,
    datos: bytes,
    tipo: str,
    nombre: str | None,
    recurso_tipo: str,
    actor: Actor,
    analisis: dict[str, Any] | None = None,
) -> ArchivoPrivado:
    clave = f"{PREFIJO}{uuid.uuid4().hex}.{EXTENSIONES[tipo]}"
    almacenamiento.guardar(clave, datos, tipo)  # AlmacenamientoNoDisponible → 503
    archivo = ArchivoPrivado(
        clave=clave,
        tipo=tipo,
        tamano=len(datos),
        sha256=hashlib.sha256(datos).hexdigest(),
        nombre_original=nombre,
        analisis=analisis,
        recurso_tipo=recurso_tipo,
        subido_por_cuenta=actor.id if actor.tipo == "cuenta" else None,
        subido_por_admin=actor.id if actor.tipo == "administrador" else None,
    )
    db.add(archivo)
    db.commit()
    return archivo


def obtener(db: Session, archivo_id: int) -> ArchivoPrivado | None:
    return db.get(ArchivoPrivado, archivo_id)


def adjuntar(
    db: Session,
    archivo_id: int,
    recurso_tipo: str,
    recurso_id: int,
    actor: Actor,
    tipo: str = GPX,
) -> None:
    """Lo une a su recurso. Solo quien lo subió, una vez y con el bloqueo de la fila (FR-043).

    `tipo` es el contenido que espera ese hueco: un PDF no vale como foto (023, R2).
    """
    archivo = db.scalar(con_bloqueo(select(ArchivoPrivado).where(ArchivoPrivado.id == archivo_id)))
    if (
        archivo is None
        or archivo.recurso_id is not None
        or archivo.recurso_tipo != recurso_tipo
        or archivo.tipo != tipo
    ):
        raise DatoInvalido(NO_ADJUNTABLE[tipo])
    autor = archivo.subido_por_cuenta if actor.tipo == "cuenta" else archivo.subido_por_admin
    if autor != actor.id:
        raise DatoInvalido(NO_ADJUNTABLE[tipo])
    archivo.recurso_id = recurso_id


def soltar(db: Session, archivo_id: int) -> None:
    """Deja de colgar de nada: desde el `commit`, nadie puede descargarlo."""
    archivo = db.scalar(con_bloqueo(select(ArchivoPrivado).where(ArchivoPrivado.id == archivo_id)))
    if archivo is not None:
        archivo.recurso_id = None


def borrar(db: Session, almacenamiento: Almacenamiento, archivo_id: int) -> bool:
    """Borra un archivo suelto. Con la fila bloqueada, por si alguien lo adjunta a la vez."""
    archivo = db.scalar(
        con_bloqueo(
            select(ArchivoPrivado).where(
                ArchivoPrivado.id == archivo_id, ArchivoPrivado.recurso_id.is_(None)
            )
        )
    )
    if archivo is None:
        db.rollback()
        return False
    try:
        almacenamiento.borrar(archivo.clave)
    except AlmacenamientoNoDisponible:
        db.rollback()
        raise
    db.delete(archivo)
    db.commit()
    return True


def borrar_sustituido(db: Session, almacenamiento: Almacenamiento, archivo_id: int) -> None:
    """Tras guardar una edición que sustituye o quita el archivo (R3).

    La edición ya está confirmada: si el almacenamiento falla, no se deshace. El archivo queda
    suelto, sin que nadie pueda descargarlo, hasta la limpieza del operador.
    """
    try:
        borrar(db, almacenamiento, archivo_id)
    except AlmacenamientoNoDisponible:
        registro.warning("No se pudo borrar el archivo privado %s, ya sin uso", archivo_id)


def huerfanos(db: Session, horas: int, ahora: datetime | None = None) -> list[ArchivoPrivado]:
    """Sin recurso y subidos hace más de `horas`: formularios que no se llegaron a guardar."""
    limite = (ahora or ahora_utc()) - timedelta(hours=horas)
    return list(
        db.scalars(
            select(ArchivoPrivado)
            .where(ArchivoPrivado.recurso_id.is_(None), ArchivoPrivado.creado_en < limite)
            .order_by(ArchivoPrivado.creado_en, ArchivoPrivado.id)
        )
    )


def borrar_huerfanos(
    db: Session, almacenamiento: Almacenamiento, archivos: list[ArchivoPrivado]
) -> int:
    """Cuántos se han borrado: el que se haya adjuntado entretanto se queda (FR-046)."""
    return sum(borrar(db, almacenamiento, i) for i in [a.id for a in archivos])
