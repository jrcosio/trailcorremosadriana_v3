"""Plantillas de los correos del área, en texto plano y HTML (research R15, FR-045).

Cada plantilla recibe los `datos` guardados en la cola (nombre, enlaces y fechas en ISO UTC) y
devuelve el asunto y una lista de bloques. El HTML escapa todo lo que viene de los datos. Las
fechas se muestran en hora peninsular. Ninguna plantilla incluye importes, cuotas ni textos
legales.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from html import escape
from typing import Any

from app.correo.transporte import Mensaje
from app.services.fechas import MADRID

IDENTIDAD = "Trail Peñasagra · Corremos por Adriana"
LUGAR = "Cosío (Rionansa, Cantabria)"


@dataclass(frozen=True)
class Enlace:
    texto: str
    url: str


Bloque = str | Enlace
Plantilla = Callable[[dict[str, Any]], tuple[str, list[Bloque]]]


class PlantillaDesconocida(KeyError):
    pass


def fecha_peninsular(iso: str) -> str:
    """'2026-12-20T17:30:00+00:00' → '20/12/2026 a las 18:30'."""
    instante = datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(MADRID)
    return instante.strftime("%d/%m/%Y a las %H:%M")


def _saludo(d: dict[str, Any]) -> str:
    return f"Hola, {d['nombre']}:" if d.get("nombre") else "Hola:"


def _verificar_correo(d: dict[str, Any]) -> tuple[str, list[Bloque]]:
    return "Confirma tu correo del Área Peñasagra", [
        _saludo(d),
        "Para confirmar tu correo en el Área Peñasagra del Trail Peñasagra, abre este enlace:",
        Enlace("Confirmar mi correo", d["enlace"]),
        f"El enlace solo se puede usar una vez y caduca el {fecha_peninsular(d['caduca'])} "
        "(hora peninsular).",
        "Si no has creado ninguna cuenta, puedes ignorar este mensaje.",
    ]


def _ya_tienes_cuenta(d: dict[str, Any]) -> tuple[str, list[Bloque]]:
    return "Ya tienes una cuenta en el Área Peñasagra", [
        _saludo(d),
        "Alguien, quizá tú, ha intentado crear una cuenta en el Área Peñasagra con este correo. "
        "Ya tienes una, así que no hemos creado otra ni hemos cambiado nada.",
        Enlace("Entrar en el Área Peñasagra", d["acceso"]),
        "Si no recuerdas la contraseña, puedes pedir una nueva:",
        Enlace("Recuperar la contraseña", d["recuperar"]),
        "Si no has sido tú, puedes ignorar este mensaje.",
    ]


def _restablecer(d: dict[str, Any]) -> tuple[str, list[Bloque]]:
    return "Restablece tu contraseña del Área Peñasagra", [
        _saludo(d),
        "Hemos recibido una petición para restablecer la contraseña de tu cuenta del Área "
        "Peñasagra. Para elegir una nueva, abre este enlace:",
        Enlace("Elegir una contraseña nueva", d["enlace"]),
        f"El enlace solo se puede usar una vez y caduca el {fecha_peninsular(d['caduca'])} "
        "(hora peninsular). Al cambiar la contraseña se cerrarán todas tus sesiones abiertas.",
        "Si no lo has pedido tú, ignora este mensaje: tu contraseña no cambia.",
    ]


def _cambiar_correo(d: dict[str, Any]) -> tuple[str, list[Bloque]]:
    return "Confirma tu nuevo correo del Área Peñasagra", [
        _saludo(d),
        "Has pedido usar esta dirección en tu cuenta del Área Peñasagra. Para confirmarla, abre "
        "este enlace:",
        Enlace("Confirmar mi nuevo correo", d["enlace"]),
        f"El enlace solo se puede usar una vez y caduca el {fecha_peninsular(d['caduca'])} "
        "(hora peninsular). Hasta que lo abras, tu cuenta sigue usando la dirección anterior.",
        "Si no lo has pedido tú, ignora este mensaje.",
    ]


def _aviso_cambio_correo(d: dict[str, Any]) -> tuple[str, list[Bloque]]:
    return "Se ha pedido cambiar el correo de tu cuenta", [
        _saludo(d),
        f"El {fecha_peninsular(d['fecha'])} (hora peninsular) se pidió cambiar el correo de tu "
        f"cuenta del Área Peñasagra a {d['correo_nuevo']}. El cambio solo se hará si se confirma "
        "desde esa dirección.",
        "Si no has sido tú, cambia tu contraseña cuanto antes:",
        Enlace("Recuperar la contraseña", d["recuperar"]),
    ]


def _password_cambiada(d: dict[str, Any]) -> tuple[str, list[Bloque]]:
    return "Tu contraseña del Área Peñasagra ha cambiado", [
        _saludo(d),
        f"La contraseña de tu cuenta del Área Peñasagra cambió el {fecha_peninsular(d['fecha'])} "
        "(hora peninsular).",
        "Si no has sido tú, recupera el acceso cuanto antes:",
        Enlace("Recuperar la contraseña", d["recuperar"]),
    ]


def _invitacion(d: dict[str, Any]) -> tuple[str, list[Bloque]]:
    """Feature 014 · US10 (decisión P22, research R12): cuenta creada desde el panel."""
    return "Activa tu cuenta del Área Peñasagra", [
        _saludo(d),
        "La Asociación Peñasagra ha creado una cuenta a tu nombre en el Área Peñasagra del Trail "
        "Peñasagra. Para activarla, elige tu contraseña y acepta las condiciones del área en este "
        "enlace:",
        Enlace("Activar mi cuenta", d["enlace"]),
        f"El enlace solo se puede usar una vez y caduca el {fecha_peninsular(d['caduca'])} "
        "(hora peninsular). Si caduca, escribe esta dirección de correo en esta página y te "
        "llegará otro:",
        Enlace("Pedir un enlace nuevo", d["recuperar"]),
        "Si no esperabas este mensaje, puedes ignorarlo: nadie puede entrar en la cuenta sin "
        "abrir este enlace.",
    ]


def _prueba(d: dict[str, Any]) -> tuple[str, list[Bloque]]:
    return "Correo de prueba del Trail Peñasagra", [
        "Hola:",
        f"Este es un correo de prueba enviado el {fecha_peninsular(d['fecha'])} (hora peninsular) "
        "para comprobar el envío de correo del Área Peñasagra.",
    ]


PLANTILLAS: dict[str, Plantilla] = {
    "verificar_correo": _verificar_correo,
    "ya_tienes_cuenta": _ya_tienes_cuenta,
    "restablecer": _restablecer,
    "cambiar_correo": _cambiar_correo,
    "aviso_cambio_correo": _aviso_cambio_correo,
    "password_cambiada": _password_cambiada,
    "invitacion": _invitacion,
    "prueba": _prueba,
}


def _pie(d: dict[str, Any]) -> list[Bloque]:
    pie: list[Bloque] = [f"{IDENTIDAD} · {LUGAR}"]
    if d.get("area"):
        pie.append(Enlace("Área Peñasagra", d["area"]))
    return pie


def _texto(bloques: list[Bloque], pie: list[Bloque]) -> str:
    def linea(b: Bloque) -> str:
        return f"{b.texto}: {b.url}" if isinstance(b, Enlace) else b

    return "\n\n".join(map(linea, bloques)) + "\n\n--\n" + "\n".join(map(linea, pie)) + "\n"


def _html(asunto: str, bloques: list[Bloque], pie: list[Bloque]) -> str:
    def parrafo(b: Bloque, estilo: str = "") -> str:
        if isinstance(b, Enlace):
            url = escape(b.url, quote=True)
            return (
                f'<p{estilo}><a href="{url}" style="color:#b4441d;font-weight:bold">'
                f'{escape(b.texto)}</a><br><span style="font-size:12px;color:#555">{url}</span>'
                "</p>"
            )
        return f"<p{estilo}>{escape(b)}</p>"

    cuerpo = "\n".join(parrafo(b) for b in bloques)
    pie_html = "\n".join(parrafo(b, ' style="font-size:12px;color:#555"') for b in pie)
    return (
        '<!DOCTYPE html>\n<html lang="es">\n<head><meta charset="utf-8">'
        f"<title>{escape(asunto)}</title></head>\n"
        '<body style="font-family:Arial,Helvetica,sans-serif;color:#172e28;line-height:1.5">\n'
        '<p style="font-weight:bold;letter-spacing:.04em">TRAIL PEÑASAGRA</p>\n'
        f"{cuerpo}\n<hr>\n{pie_html}\n</body>\n</html>\n"
    )


def renderizar(plantilla: str, destinatario: str, datos: dict[str, Any]) -> Mensaje:
    """Construye el mensaje. `PlantillaDesconocida` o `KeyError` si faltan datos."""
    try:
        funcion = PLANTILLAS[plantilla]
    except KeyError:
        raise PlantillaDesconocida(plantilla) from None
    asunto, bloques = funcion(datos)
    pie = _pie(datos)
    return Mensaje(destinatario, asunto, _texto(bloques, pie), _html(asunto, bloques, pie))
