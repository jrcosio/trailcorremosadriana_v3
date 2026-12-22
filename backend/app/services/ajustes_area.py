"""Ajustes del área que cambia la asociación (feature 017, research R14)."""

from sqlalchemy.orm import Session

from app.models import AjustesArea


def leer(db: Session) -> AjustesArea:
    """La única fila; la crea la migración."""
    return db.get_one(AjustesArea, 1)
