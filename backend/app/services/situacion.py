"""Lo que se lee de la base que una copia va a sustituir (feature 025, US5; research R14).

La copia no sabe a quién se le cortó el acceso después de hacerla: una baja, una suspensión, una
contraseña que se cambió porque la tenía otra persona. Se mira en la base que se deja, que está en
el mismo servidor. Con SQL y mirando antes qué tablas hay: puede ser de una versión anterior al
área, o estar vacía en un servidor nuevo.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlalchemy import Connection, Row, inspect, text


@dataclass(frozen=True)
class Socio:
    # `None`: no estaba suspendido.
    motivo_suspension: str | None
    carnet_id: int | None


@dataclass(frozen=True)
class Persona:
    id: int
    creado_en: datetime
    estado: str
    motivo_suspension: str | None
    comunicaciones: bool
    listados: bool
    hash_password: str = field(repr=False)
    socio: Socio | None = None
    # `None`: no consta, porque esa versión no tenía organizadores.
    organiza: bool | None = None
    motivo_revocacion: str | None = None


@dataclass(frozen=True)
class DelPanel:
    id: int
    creado_en: datetime
    activo: bool
    hash_password: str = field(repr=False)


@dataclass(frozen=True)
class Situacion:
    cuentas: Sequence[Persona] = ()
    administradores: Sequence[DelPanel] = ()
    ultimo_socio: int = 0
    # Los envíos que seguían programados: número, versión y hora.
    programados: frozenset[tuple[int, int, datetime]] = frozenset()
    # Lo que hizo la administración después de la copia: acción y número de lo que cambió.
    hechas: Sequence[tuple[str, str]] = ()


def leer(db: Connection, ultima_auditoria: int) -> Situacion:
    """`ultima_auditoria` es la de la copia: lo posterior es lo que se pierde al restaurarla."""
    tablas = set(inspect(db).get_table_names())

    def filas(tabla: str, sql: str, **p: Any) -> Sequence[Row]:
        return db.execute(text(sql), p).all() if tabla in tablas else ()

    socios = {
        f.cuenta_id: Socio(f.motivo_suspension, f.carnet_id)
        for f in filas(
            "socios",
            "SELECT s.cuenta_id, s.motivo_suspension, c.id AS carnet_id FROM socios s"
            " LEFT JOIN carnets c ON c.socio_id = s.id AND c.revocado_en IS NULL",
        )
    }
    con_organizadores = "designaciones_organizador" in tablas
    # La última de cada cuenta: con una vigente, su motivo es nulo.
    designaciones = {
        f.cuenta_id: f.motivo
        for f in filas(
            "designaciones_organizador",
            "SELECT DISTINCT ON (cuenta_id) cuenta_id, motivo FROM designaciones_organizador"
            " ORDER BY cuenta_id, revocada_en IS NULL DESC, id DESC",
        )
    }
    return Situacion(
        cuentas=[
            Persona(
                f.id,
                f.creado_en,
                f.estado,
                f.motivo_suspension,
                f.acepta_comunicaciones,
                f.visible_en_listados,
                f.hash_password,
                socio=socios.get(f.id),
                organiza=(f.id in designaciones and designaciones[f.id] is None)
                if con_organizadores
                else None,
                motivo_revocacion=designaciones.get(f.id),
            )
            for f in filas(
                "cuentas",
                "SELECT id, creado_en, estado, motivo_suspension, acepta_comunicaciones,"
                " visible_en_listados, hash_password FROM cuentas ORDER BY id",
            )
        ],
        administradores=[
            DelPanel(f.id, f.creado_en, f.activo, f.hash_password)
            for f in filas(
                "administradores",
                "SELECT id, creado_en, activo, hash_password FROM administradores ORDER BY id",
            )
        ],
        ultimo_socio=sum(
            f.valor
            for f in filas("contadores", "SELECT valor FROM contadores WHERE nombre = 'socios'")
        ),
        programados=frozenset(
            (f.id, f.version, f.programado_para)
            for f in filas(
                "envios",
                "SELECT id, version, programado_para FROM envios WHERE estado = 'programado'",
            )
        ),
        hechas=[
            (f.accion, f.entidad_id)
            for f in filas(
                "auditoria",
                "SELECT accion, entidad_id FROM auditoria"
                " WHERE id > :ultima AND actor_tipo = 'administrador' ORDER BY id",
                ultima=ultima_auditoria,
            )
        ],
    )
