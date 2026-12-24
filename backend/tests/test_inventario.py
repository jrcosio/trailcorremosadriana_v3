"""Feature 025 · US10: el inventario de datos personales está completo (FR-033; T015)."""

import pytest

from app.models import Base
from app.services.inventario import CON_DATOS, SIN_DATOS

TABLAS = set(Base.metadata.tables)
# Las secciones del archivo de datos propios (data-model.md, R8).
SECCIONES = {
    "cuenta",
    "membresia",
    "pagos",
    "renovaciones",
    "aceptaciones",
    "avisos",
    "correos",
    "pasaporte",
    "quedadas",
    "designaciones",
    "rutas",
    "pedidos",
    "archivos",
    "sesiones",
    "actividad",
}


def test_cada_tabla_tiene_su_entrada_y_ninguna_sobra():
    assert set(CON_DATOS) | set(SIN_DATOS) == TABLAS
    assert not set(CON_DATOS) & set(SIN_DATOS)


@pytest.mark.parametrize("tabla", sorted(CON_DATOS))
def test_cada_entrada_lo_dice_todo(tabla):
    d = CON_DATOS[tabla]
    for texto in (d.guarda, d.para, d.plazo, d.baja, *([d.fuera] if d.fuera else [])):
        assert texto.strip() and texto.endswith(".")
    # Sale en una sección del archivo de datos propios o se dice por qué no.
    assert (d.archivo is None) != (d.fuera is None)
    assert d.archivo is None or d.archivo in SECCIONES


def test_todas_las_secciones_del_archivo_salen_de_alguna_tabla():
    assert {d.archivo for d in CON_DATOS.values()} - {None} == SECCIONES


def test_lo_que_apunta_a_una_cuenta_es_un_dato_personal():
    """Una tabla con una cuenta no se puede declarar «sin datos» por descuido."""
    for nombre, tabla in Base.metadata.tables.items():
        if any(fk.column.table.name == "cuentas" for fk in tabla.foreign_keys):
            assert nombre in CON_DATOS, nombre
