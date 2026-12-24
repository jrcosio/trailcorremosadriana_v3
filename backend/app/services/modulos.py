"""Los módulos del área: abiertos, en pausa o cerrados (feature 025 · US6, P46; research R1 a R4).

El estado vive en `ajustes_area` y se lee en cada petición, así que un cambio vale desde la
siguiente (SC-006). Aquí solo se sabe de estados y de textos: quién puede hacer qué dentro de un
módulo abierto lo sigue decidiendo cada servicio.
"""

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import AjustesArea
from app.services import ajustes_area

ABIERTO, PAUSA, CERRADO = "abierto", "pausa", "cerrado"


@dataclass(frozen=True)
class Modulo:
    titulo: str
    # Lo que se dice a quien llega con el módulo cerrado, y a quien intenta algo nuevo en pausa.
    cerrado: str
    pausa: str = ""


MODULOS = {
    "registro": Modulo("Cuentas nuevas", "Ahora mismo no se pueden crear cuentas nuevas."),
    # Cerrada, vale lo que ya se dice con la pasarela apagada: `pagos.PAGOS_NO_DISPONIBLES` (R4).
    "cuota": Modulo("Contratación de la cuota", ""),
    "ventajas": Modulo(
        "Ventajas", "Las ventajas para los socios estarán disponibles próximamente."
    ),
    "pasaporte": Modulo(
        "Pasaporte",
        "El Pasaporte estará disponible próximamente.",
        "El Pasaporte está en pausa: por ahora no se pueden enviar solicitudes ni respuestas.",
    ),
    "entrenamientos": Modulo(
        "Entrenamientos",
        "Los entrenamientos estarán disponibles próximamente.",
        "Los entrenamientos están en pausa: por ahora nadie puede apuntarse, crear ni cambiar "
        "nada. Sí puedes cancelar tu plaza.",
    ),
    "articulos": Modulo(
        "Artículos exclusivos",
        "Los artículos exclusivos estarán disponibles próximamente.",
        "Los artículos exclusivos están en pausa: por ahora no se pueden hacer pedidos.",
    ),
    "asociacion": Modulo(
        "Asociación", "La sección de la asociación estará disponible próximamente."
    ),
}

# Escrituras del corredor que no dependen de ningún módulo (FR-027). Una ruta nueva tiene que estar
# en un *router* con módulo o aquí; si no, `tests/test_modulos.py` falla.
#
# Lo que alguien puede hacer siempre para dejar de participar (FR-021).
SALIDAS = frozenset(
    {
        "POST /api/area/quedadas/{quedada_id}/cancelar",
        "DELETE /api/area/quedadas/{quedada_id}/yo",
        "POST /api/area/rutas/{ruta_id}/retirar",
        "POST /api/area/yo/pedidos/{pedido_id}/anular",
        "POST /api/area/yo/pagos/{pago_id}/anular",
        "POST /api/area/yo/renovacion/descartar",
        "POST /api/area/yo/baja",
        "POST /api/area/comunicaciones/baja",
        "POST /api/area/comunicaciones/baja/un-clic",
    }
)
# La propia cuenta, y lo que mantiene en marcha lo ya contratado.
SIEMPRE = frozenset(
    {
        "POST /api/area/sesion",
        "POST /api/area/sesion/cerrar",
        "POST /api/area/correo/verificar",
        "POST /api/area/correo/reenviar",
        "POST /api/area/password/solicitar",
        "POST /api/area/password/restablecer",
        "POST /api/area/invitacion/aceptar",
        "PATCH /api/area/yo/perfil",
        "POST /api/area/yo/correo",
        "POST /api/area/yo/password",
        # Cambiar la tarjeta de una renovación que ya existe.
        "POST /api/area/yo/portal",
    }
)
# Las rutas que lo comprueban por su cuenta, con el módulo que miran (R3).
PROPIAS = {
    "POST /api/area/cuentas": "registro",
    "POST /api/area/yo/checkout": "cuota",
    "POST /api/area/yo/renovacion": "cuota",
    "POST /api/area/archivos": "entrenamientos",
    "POST /api/area/yo/vinculos": "pasaporte",
    "POST /api/area/yo/vinculos/{solicitud_id}/respuesta": "pasaporte",
}
# Lecturas de un *router* con módulo que valen también cerrado (FR-024).
LECTURAS = frozenset({"GET /api/area/yo/pedidos"})


def _pasaporte(a: AjustesArea) -> str:
    """Su acceso ya decía si está cerrado y para quién (019); la pausa va aparte."""
    if a.pasaporte_acceso == CERRADO:
        return CERRADO
    return PAUSA if a.pasaporte_en_pausa else ABIERTO


def estados(db: Session) -> dict[str, str]:
    """El estado de los siete, para la sesión del corredor y el panel."""
    a = ajustes_area.leer(db)
    return {
        "registro": a.registro_estado,
        "cuota": a.cuota_estado,
        "ventajas": a.ventajas_estado,
        "pasaporte": _pasaporte(a),
        "entrenamientos": a.entrenamientos_estado,
        "articulos": a.articulos_estado,
        "asociacion": a.asociacion_estado,
    }


def estado(db: Session, clave: str) -> str:
    return estados(db)[clave]


def impedimento(db: Session, clave: str, *, escribir: bool = False) -> str | None:
    """Por qué no se puede leer o, con `escribir`, hacer algo nuevo; `None` si se puede."""
    actual = estado(db, clave)
    if actual == CERRADO:
        return MODULOS[clave].cerrado
    return MODULOS[clave].pausa if escribir and actual == PAUSA else None


def ajustes_de_cuota(db: Session, s: Settings) -> Settings:
    """Los ajustes para ofrecer o iniciar una cuota (FR-022, R4).

    Con la contratación cerrada son los de la pasarela apagada, que ya tiene decidido y probado qué
    sigue: avisos de Stripe, conciliación, renovaciones, consultar y anular. Solo para la cuota:
    un pedido usa los ajustes de siempre.
    """
    if estado(db, "cuota") == ABIERTO:
        return s
    return s.model_copy(update={"pagos_activos": "no"})
