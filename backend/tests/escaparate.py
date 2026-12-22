"""Empresas y ventajas ficticias para las pruebas de la feature 018.

Escriben directamente en la base: las pruebas del panel son las que ejercitan sus rutas. Nada de
esto es contenido real de la asociación (FR-035).
"""

from datetime import date, datetime, timedelta

from app.services.fechas import inicio_de_dia
from tests.conftest import consultar

LOGO = "/media/" + "a" * 32 + ".png"
CODIGO = "FICTICIO-10"
CONDICIONES = "Enseñando el carnet.\nNo acumulable."


def _insertar(url: str, tabla: str, **fila) -> int:
    columnas = ", ".join(fila)
    marcas = ", ".join(f":{c}" for c in fila)
    sql = f"INSERT INTO {tabla} ({columnas}) VALUES ({marcas}) RETURNING id"
    return consultar(url, sql, **fila)[0][0]


def colaborador(url: str, nombre: str = "Tienda ficticia", **valores) -> int:
    """Un colaborador de la web (009), sin ficha en el área."""
    slug = valores.pop("slug", nombre.lower().replace(" ", "-"))
    fila = {"tipo": "colaborador", "slug": slug, "nombre": nombre, "logo": LOGO, **valores}
    return _insertar(url, "entidades", **fila)


def empresa(url: str, nombre: str = "Tienda ficticia", **valores) -> int:
    """Una empresa con ficha, habilitada salvo que se diga otra cosa."""
    entidad = colaborador(url, nombre)
    return _insertar(
        url, "fichas_colaborador", **{"entidad_id": entidad, "habilitada": True, **valores}
    )


def ventaja(
    url: str,
    ficha: int,
    titulo: str = "Ventaja ficticia",
    desde: date = date(2026, 1, 1),
    hasta: date | None = None,
    modalidad: str | None = None,
    **valores,
) -> int:
    """Una ventaja publicada y sin último día salvo que se diga otra cosa."""
    plan = None
    if modalidad:
        [(plan,)] = consultar(url, "SELECT id FROM planes_socio WHERE codigo = :c", c=modalidad)
    fila = {
        "ficha_id": ficha,
        "titulo": titulo,
        "tipo_beneficio": "porcentaje",
        "valor": "10 %",
        "condiciones": CONDICIONES,
        "plan_id": plan,
        "inicio": inicio_de_dia(desde),
        "fin": inicio_de_dia(hasta + timedelta(days=1)) if hasta else None,
        "publicada": True,
        **valores,
    }
    return _insertar(url, "ventajas", **fila)


def archivar(url: str, ficha: int, cuando: datetime) -> None:
    consultar(
        url,
        "UPDATE fichas_colaborador SET habilitada = false, archivada_en = :c WHERE id = :i",
        c=cuando,
        i=ficha,
    )
