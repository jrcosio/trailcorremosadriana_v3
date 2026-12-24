"""Los correos del área con datos de ejemplo, para verlos en el panel (feature 017, research R15).

Los datos son fijos e inventados a propósito, nunca los de una persona (FR-036). El importe,
12,34 €, no se parece al de ninguna cuota. Una plantilla nueva se añade también aquí: lo comprueba
una prueba.
"""

from dataclasses import dataclass
from typing import Any

from app.correo import plantillas
from app.correo.plantillas import Bloque

AREA = "https://ejemplo.test/area-penasagra"
FECHA = "2030-05-15T10:00:00Z"
FIN = "2031-05-15T10:00:00Z"
IMPORTE = 1234
COMUNES = {
    "nombre": "Nombre de ejemplo",
    "area": AREA,
    "membresia": f"{AREA}/membresia",
    "recuperar": f"{AREA}/recuperar",
    "acceso": f"{AREA}/acceso",
    "enlace": f"{AREA}/enlace-de-un-solo-uso",
    "carnet": AREA,
    "pagos": f"{AREA}/pagos",
    "caduca": FECHA,
    "fecha": FECHA,
    "correo_nuevo": "direccion.nueva@ejemplo.test",
    "numero": "0000",
    "modalidad": "Modalidad de ejemplo",
    "desde": FECHA,
    "hasta": FIN,
    "importe_centimos": IMPORTE,
    "proximo_cargo": FIN,
}
PEDIDO = {
    "pedido": 1,
    "articulo": "Artículo de ejemplo",
    "variante": "Variante de ejemplo",
    "precio_centimos": IMPORTE,
    "recogida": "Lugar de ejemplo.",
    "recogida_fechas": "Fechas de ejemplo.",
    "pedidos": f"{AREA}/pedidos",
}


@dataclass(frozen=True)
class Ejemplo:
    titulo: str
    cuando: str
    datos: dict[str, Any]


def _ejemplo(titulo: str, cuando: str, /, **datos: Any) -> Ejemplo:
    return Ejemplo(titulo, cuando, {**COMUNES, **datos})


EJEMPLOS = {
    "vencimiento": _ejemplo(
        "Fin de la cuota",
        "Los días de aviso configurados antes del fin, si la cuota no se renueva sola. De 9:00 a "
        "21:00.",
    ),
    "proximo_cargo": _ejemplo(
        "Próximo cargo",
        "Los días de aviso configurados antes del cargo, con la renovación automática activada. De "
        "9:00 a 21:00.",
    ),
    "caducada": _ejemplo(
        "Membresía caducada",
        "Al terminar la cuota sin otra posterior, si el aviso está activado. De 9:00 a 21:00.",
    ),
    "cuota_alta": _ejemplo(
        "Confirmación de alta",
        "Al confirmarse el primer pago en línea.",
        proximo_importe_centimos=IMPORTE,
    ),
    "cuota_renovacion": _ejemplo(
        "Confirmación de renovación",
        "Al confirmarse el pago en línea de otro año, también el automático.",
        proximo_importe_centimos=IMPORTE,
    ),
    "cuota_registrada": _ejemplo(
        "Cuota registrada por la asociación",
        "Al registrar en el panel una cuota en efectivo, por Bizum, por transferencia o de "
        "cortesía.",
        alta=True,
        medio="efectivo",
        activar=None,
    ),
    "cobro_fallido": _ejemplo(
        "Cobro fallido",
        "Cuando el cargo automático no se consigue, una vez por cargo.",
        proximo_intento=FECHA,
    ),
    "renovacion_activada": _ejemplo(
        "Renovación automática activada",
        "Al activarla, o volver a activarla, sin un cargo en ese momento.",
    ),
    "renovacion_cancelada": _ejemplo(
        "Renovación automática desactivada",
        "Al desactivarla la persona o el sistema. La primera frase cambia según el motivo.",
        motivo="persona",
    ),
    "cuota_cambiada": _ejemplo(
        "Cambio de cuota",
        "Al cambiar el importe de una modalidad, a quien tenía la renovación automática.",
        importe_anterior_centimos=IMPORTE,
        importe_centimos=2345,
    ),
    "verificar_correo": _ejemplo("Confirmar el correo", "Al crear una cuenta en el área."),
    "ya_tienes_cuenta": _ejemplo(
        "Ya tienes una cuenta", "Al intentar crear otra cuenta con el mismo correo."
    ),
    "restablecer": _ejemplo("Restablecer la contraseña", "Al pedir una contraseña nueva."),
    "password_cambiada": _ejemplo("Contraseña cambiada", "Después de cambiar la contraseña."),
    "cambiar_correo": _ejemplo(
        "Confirmar el correo nuevo", "Al pedir un cambio de correo, a la dirección nueva."
    ),
    "aviso_cambio_correo": _ejemplo(
        "Aviso del cambio de correo", "Al pedir un cambio de correo, a la dirección actual."
    ),
    "invitacion": _ejemplo(
        "Invitación al área", "Al crear desde el panel la cuenta de otra persona."
    ),
    # Feature 020 (FR-034).
    "quedada_cancelada": _ejemplo(
        "Quedada cancelada",
        "Al cancelar una quedada, a cada persona con plaza. A cualquier hora.",
        titulo="Quedada de ejemplo",
        inicio=FECHA,
        motivo="Motivo de ejemplo.",
        quedada=f"{AREA}/entrenamientos/1",
    ),
    # Feature 022 (FR-031, decisión P40).
    "pedido_confirmado": _ejemplo(
        "Pedido confirmado",
        "Al solicitar un artículo gratuito o al confirmarse el cobro de uno de pago.",
        **PEDIDO,
    ),
    "pedido_disponible": _ejemplo(
        "Pedido disponible",
        "Al marcar un pedido como disponible para recogida, una vez por pedido.",
        **PEDIDO,
    ),
    # Feature 024 (FR-004). El texto de cada envío lo escribe la asociación.
    "envio": _ejemplo(
        "Comunicación",
        "Al enviar una comunicación desde el panel, a quien corresponda. De 9:00 a 21:00.",
        asunto="Asunto de ejemplo",
        cuerpo="Primer párrafo de ejemplo.\n\nSegundo párrafo de ejemplo, con una dirección: "
        "https://ejemplo.test/pagina.",
        categoria="novedades",
        publicacion={
            "titulo": "Publicación de ejemplo",
            "url": f"{AREA}/asociacion/1",
        },
        baja=f"{AREA}/comunicaciones/baja?token=prueba",
    ),
    "prueba": _ejemplo("Correo de prueba", "Al comprobar el envío desde el servidor."),
}


def ver(nombre: str) -> tuple[str, list[Bloque], list[Bloque]]:
    """Asunto, bloques y pie de una plantilla con sus datos de ejemplo."""
    return plantillas.componer(nombre, EJEMPLOS[nombre].datos)
