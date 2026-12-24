"""Plantillas de los correos del área, en texto plano y HTML (research R15, FR-045).

Cada plantilla recibe los `datos` guardados en la cola (nombre, enlaces y fechas en ISO UTC) y
devuelve el asunto y una lista de bloques. El HTML escapa todo lo que viene de los datos. Las
fechas se muestran en hora peninsular. Ninguna plantilla incluye textos legales; solo las de
confirmación de la cuota (feature 015) llevan el importe cobrado, y nunca referencias de Stripe ni
datos de la tarjeta.

La de los envíos masivos (feature 024) es la única cuyo texto escribe la asociación: se muestra tal
cual, sin interpretar marcas, y solo sus direcciones web se pueden pulsar.
"""

import re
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


@dataclass(frozen=True)
class Parrafo:
    """Texto escrito en el panel (feature 024): conserva sus saltos y lleva enlaces intercalados."""

    partes: tuple[str | Enlace, ...]


Bloque = str | Enlace | Parrafo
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


def fecha_corta(iso: str) -> str:
    """'2027-12-21T10:00:00.000Z' → '21/12/2027' (en hora peninsular)."""
    instante = datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(MADRID)
    return instante.strftime("%d/%m/%Y")


def importe_en_euros(centimos: int) -> str:
    """2000 → '20,00 €'; 1234500 → '12.345,00 €' (como `Intl.NumberFormat('es-ES')`)."""
    euros, resto = divmod(int(centimos), 100)
    entero = f"{euros:,}".replace(",", ".") if euros >= 10_000 else str(euros)
    return f"{entero},{resto:02d} €"


def _datos_cuota(d: dict[str, Any]) -> list[Bloque]:
    """Lo común a las dos confirmaciones de la cuota (FR-025, research R19)."""
    return [
        f"Número de socio: {d['numero']}",
        f"Modalidad: {d['modalidad']}",
        f"Vigente hasta: {fecha_corta(d['hasta'])} (hora peninsular)",
        f"Importe pagado: {importe_en_euros(d['importe_centimos'])}",
        "Tu carnet de socio está en el Área Peñasagra:",
        Enlace("Ver mi carnet", d["carnet"]),
        "En Mis pagos tienes el detalle de este pago:",
        Enlace("Ver mis pagos", d["pagos"]),
        *_proximo_cargo(d),
    ]


def _proximo_cargo(d: dict[str, Any]) -> list[Bloque]:
    """Feature 016 (FR-017): solo si la cuota se renueva con un cargo automático."""
    if not d.get("proximo_cargo"):
        return []
    return [
        "Tienes activada la renovación automática. El próximo cargo será de "
        f"{importe_en_euros(d['proximo_importe_centimos'])}, el {fecha_corta(d['proximo_cargo'])} "
        "(hora peninsular). Puedes desactivarla cuando quieras en Mi membresía:",
        Enlace("Ver mi membresía", d["membresia"]),
    ]


def _cuota_alta(d: dict[str, Any]) -> tuple[str, list[Bloque]]:
    """Feature 015 · US2: primer pago confirmado de la cuota."""
    return "Ya eres socio de la Asociación Peñasagra", [
        _saludo(d),
        "Hemos recibido el pago de tu cuota anual: ya eres socio de la Asociación Peñasagra.",
        *_datos_cuota(d),
    ]


def _cuota_renovacion(d: dict[str, Any]) -> tuple[str, list[Bloque]]:
    """Feature 015 · US2 y US4: pago confirmado de la renovación."""
    return "Hemos renovado tu cuota", [
        _saludo(d),
        "Hemos recibido el pago de tu cuota anual y hemos renovado tu membresía de la "
        "Asociación Peñasagra.",
        *_datos_cuota(d),
    ]


# ── Renovación automática (feature 016, research R21). Ningún enlace lleva a Stripe (FR-027). ──

# Principio del correo según quién o qué la desactivó (data-model «Motivos»).
DESACTIVADA_POR = {
    "persona": "Has desactivado la renovación automática de tu cuota.",
    "suspension": "Hemos desactivado la renovación automática de tu cuota porque la asociación ha "
    "suspendido tu membresía.",
    "impago": "Hemos desactivado la renovación automática de tu cuota porque no se ha podido "
    "cobrar.",
    "reembolso": "Hemos desactivado la renovación automática de tu cuota porque se te ha devuelto "
    "su importe.",
    "revocacion": "Hemos desactivado la renovación automática de tu cuota porque la asociación ha "
    "anulado la anualidad.",
    "sustituida": "Hemos desactivado la renovación automática de tu cuota porque ya tienes pagado "
    "otro año.",
}
DESACTIVADA = "La renovación automática de tu cuota se ha desactivado."


def _lo_pagado(d: dict[str, Any]) -> list[Bloque]:
    if not d.get("hasta"):
        return []
    return [
        "Lo que ya has pagado se conserva: tu anualidad termina el "
        f"{fecha_corta(d['hasta'])} (hora peninsular)."
    ]


def _renovacion_activada(d: dict[str, Any]) -> tuple[str, list[Bloque]]:
    """Activada, o vuelta a activar, sin ningún cargo en ese momento (FR-017)."""
    return "Has activado la renovación automática de tu cuota", [
        _saludo(d),
        "La renovación automática de tu cuota anual está activa. Hoy no se ha cobrado nada.",
        f"Modalidad: {d['modalidad']}",
        f"Importe de cada cargo anual: {importe_en_euros(d['importe_centimos'])}",
        f"Próximo cargo: {fecha_corta(d['proximo_cargo'])} (hora peninsular)",
        "Puedes desactivarla cuando quieras en Mi membresía. Si lo haces, conservas lo que ya "
        "hayas pagado:",
        Enlace("Ver mi membresía", d["membresia"]),
    ]


def _renovacion_cancelada(d: dict[str, Any]) -> tuple[str, list[Bloque]]:
    motivo = d.get("motivo")
    bloques: list[Bloque] = [
        _saludo(d),
        DESACTIVADA_POR.get(str(motivo), DESACTIVADA),
        "No se te hará ningún cargo más por ella.",
        *_lo_pagado(d),
    ]
    if motivo == "suspension":
        bloques.append("Si tienes cualquier duda, contacta con la asociación.")
    else:
        bloques += [
            "En Mi membresía puedes ver tu situación y renovar cuando quieras:",
            Enlace("Ver mi membresía", d["membresia"]),
        ]
    return "Tu renovación automática está desactivada", bloques


def _cuota_cambiada(d: dict[str, Any]) -> tuple[str, list[Bloque]]:
    """Decisión P29: con otro importe hay que aceptar de nuevo, como la primera vez."""
    antes = importe_en_euros(d["importe_anterior_centimos"])
    return "La cuota de socio ha cambiado", [
        _saludo(d),
        f"La cuota anual de la modalidad {d['modalidad']} pasa de {antes} a "
        f"{importe_en_euros(d['importe_centimos'])}.",
        f"Habías aceptado la renovación automática por {antes}, así que la hemos desactivado: no "
        "se te cobrará nada sin que aceptes el importe nuevo.",
        *_lo_pagado(d),
        "Para seguir siendo socio, renueva en Mi membresía como la primera vez: elige la "
        "modalidad y acepta la cuota nueva.",
        Enlace("Ver mi membresía", d["membresia"]),
    ]


def _cobro_fallido(d: dict[str, Any]) -> tuple[str, list[Bloque]]:
    if d.get("proximo_intento"):
        siguiente = (
            f"Se volverá a intentar el {fecha_corta(d['proximo_intento'])} (hora peninsular)."
        )
    else:
        siguiente = "No hay más intentos de cobro previstos."
    return "No se ha podido cobrar tu cuota de socio", [
        _saludo(d),
        "No se ha podido cobrar la renovación automática de tu cuota anual.",
        f"Modalidad: {d['modalidad']}",
        f"Importe: {importe_en_euros(d['importe_centimos'])}",
        siguiente,
        "Tu membresía no se amplía hasta que se complete el pago. En Mi membresía puedes cambiar "
        "la tarjeta o desactivar la renovación:",
        Enlace("Ver mi membresía", d["membresia"]),
    ]


# ── Avisos de la cuota (feature 017, FR-003, FR-004, FR-007 y FR-014) ─────────────────────────
# Dicen fechas y no «quedan 7 días»: un reintento puede salir más tarde.


MEDIOS = {"efectivo": "en efectivo", "transferencia": "por transferencia", "bizum": "por Bizum"}


def _cuota_registrada(d: dict[str, Any]) -> tuple[str, list[Bloque]]:
    """La que registra la asociación: ni «pago recibido» ni Mis pagos, donde no figura (P15)."""
    asunto = "Ya eres socio de la Asociación Peñasagra" if d["alta"] else "Hemos renovado tu cuota"
    hecho = "tu alta como socio" if d["alta"] else "la renovación de tu cuota anual"
    if d.get("importe_centimos") is None:
        pagado = "Es una cortesía de la asociación: no tienes que pagar nada."
    else:
        medio = MEDIOS.get(d.get("medio") or "", "")
        pagado = f"Importe: {importe_en_euros(d['importe_centimos'])} {medio}".rstrip()
    bloques: list[Bloque] = [
        _saludo(d),
        f"La Asociación Peñasagra ha registrado {hecho}.",
        f"Número de socio: {d['numero']}",
        f"Modalidad: {d['modalidad']}",
        f"Vigencia: del {fecha_corta(d['desde'])} al {fecha_corta(d['hasta'])} (hora peninsular)",
        pagado,
    ]
    if d.get("activar"):
        return asunto, [
            *bloques,
            "Tu carnet de socio está en el Área Peñasagra, pero aún no has activado tu cuenta. "
            "Actívala antes con el enlace del correo de invitación. Si no lo encuentras o ha "
            "caducado, pide otro con esta misma dirección de correo:",
            Enlace("Pedir un enlace nuevo", d["activar"]),
        ]
    return asunto, [
        *bloques,
        "Tu carnet de socio está en el Área Peñasagra:",
        Enlace("Ver mi carnet", d["carnet"]),
        "La vigencia de tu cuota está en Mi membresía:",
        Enlace("Ver mi membresía", d["membresia"]),
    ]


def _vencimiento(d: dict[str, Any]) -> tuple[str, list[Bloque]]:
    fecha = fecha_corta(d["hasta"])
    return f"Tu cuota de socio termina el {fecha}", [
        _saludo(d),
        f"Tu cuota anual de la Asociación Peñasagra, modalidad {d['modalidad']}, termina el "
        f"{fecha} (hora peninsular) y no se renueva sola.",
        "Si quieres seguir siendo socio, renuévala en Mi membresía. Si lo haces antes de esa fecha "
        "no pierdes ningún día: el año nuevo empieza cuando termina el actual.",
        Enlace("Renovar mi cuota", d["membresia"]),
        "Si acabas de renovarla, no tienes que hacer nada.",
    ]


def _aviso_proximo_cargo(d: dict[str, Any]) -> tuple[str, list[Bloque]]:
    """Un cargo **previsto**: nunca se dice que se haya hecho (FR-004, SC-005)."""
    fecha = fecha_corta(d["proximo_cargo"])
    return f"Próximo cargo de tu cuota de socio: {fecha}", [
        _saludo(d),
        "Tienes activada la renovación automática de tu cuota anual de la Asociación Peñasagra. "
        "Este es el próximo cargo previsto; aún no se ha cobrado nada.",
        f"Modalidad: {d['modalidad']}",
        f"Importe previsto: {importe_en_euros(d['importe_centimos'])}",
        f"Fecha prevista: {fecha} (hora peninsular)",
        "Si quieres seguir igual, no tienes que hacer nada. En Mi membresía puedes cambiar la "
        "tarjeta o desactivar la renovación antes de esa fecha. Si la desactivas, conservas lo que "
        "ya has pagado:",
        Enlace("Ver mi membresía", d["membresia"]),
    ]


def _caducada(d: dict[str, Any]) -> tuple[str, list[Bloque]]:
    return "Tu cuota de socio ha terminado", [
        _saludo(d),
        f"Tu cuota anual de la Asociación Peñasagra, modalidad {d['modalidad']}, terminó el "
        f"{fecha_corta(d['hasta'])} (hora peninsular) y no consta ninguna renovación. Tu carnet de "
        "socio ya no está activo.",
        "Conservas tu cuenta, tu número de socio y el detalle de tus pagos. Si quieres volver, "
        "puedes renovar cuando quieras en Mi membresía:",
        Enlace("Renovar mi cuota", d["membresia"]),
    ]


def _quedada_cancelada(d: dict[str, Any]) -> tuple[str, list[Bloque]]:
    """Feature 020 (FR-034): a cada persona con plaza, con el motivo tal como se escribió."""
    return f"Se ha cancelado la quedada «{d['titulo']}»", [
        _saludo(d),
        f"Se ha cancelado la quedada «{d['titulo']}», prevista para el "
        f"{fecha_peninsular(d['inicio'])} (hora peninsular), en la que tenías plaza.",
        f"Motivo: {d['motivo']}",
        "No tienes que hacer nada. La ficha de la quedada sigue en el Área Peñasagra:",
        Enlace("Ver la quedada", d["quedada"]),
    ]


def _pedido(d: dict[str, Any]) -> str:
    """«Sudadera (Talla M)», tal como se pidió."""
    return f"{d['articulo']} ({d['variante']})" if d.get("variante") else d["articulo"]


def _pedido_confirmado(d: dict[str, Any]) -> tuple[str, list[Bloque]]:
    """Feature 022 (FR-031): un regalo solicitado o una compra ya cobrada."""
    precio = d.get("precio_centimos") or 0
    return f"Tu pedido n.º {d['pedido']} está reservado", [
        _saludo(d),
        f"Hemos reservado tu pedido n.º {d['pedido']}: {_pedido(d)}.",
        f"Importe pagado: {importe_en_euros(precio)}." if precio else "Es gratis.",
        f"Recogida: {d['recogida']}",
        f"Fechas de recogida: {d['recogida_fechas']}",
        "Te escribiremos cuando esté disponible. Puedes seguirlo en Mis pedidos:",
        Enlace("Ver mis pedidos", d["pedidos"]),
    ]


def _pedido_disponible(d: dict[str, Any]) -> tuple[str, list[Bloque]]:
    """Feature 022 (decisión P40): ya se puede ir a por él."""
    return f"Ya puedes recoger tu pedido n.º {d['pedido']}", [
        _saludo(d),
        f"Tu pedido n.º {d['pedido']} ya está disponible para recogida: {_pedido(d)}.",
        f"Recogida: {d['recogida']}",
        f"Fechas de recogida: {d['recogida_fechas']}",
        Enlace("Ver mis pedidos", d["pedidos"]),
    ]


def _prueba(d: dict[str, Any]) -> tuple[str, list[Bloque]]:
    return "Correo de prueba del Trail Peñasagra", [
        "Hola:",
        f"Este es un correo de prueba enviado el {fecha_peninsular(d['fecha'])} (hora peninsular) "
        "para comprobar el envío de correo del Área Peñasagra.",
    ]


# Feature 024 (FR-003, research R12).
_DIRECCION = re.compile(r"(?<!\w)https?://\w[^\s<>\"«»“”]*", re.IGNORECASE)
_PUNTUACION_FINAL = ".,;:!?…'’*_"
_CIERRES = {")": "(", "]": "["}


def _sin_puntuacion_final(url: str) -> str:
    """Lo que cierra la frase no es de la dirección; un paréntesis, solo si se abrió en ella."""
    while url:
        ultimo = url[-1]
        abre = _CIERRES.get(ultimo)
        if ultimo in _PUNTUACION_FINAL or (abre and url.count(ultimo) > url.count(abre)):
            url = url[:-1]
        else:
            break
    return url


def _partes(texto: str) -> tuple[str | Enlace, ...]:
    partes: list[str | Enlace] = []
    desde = 0
    for hallada in _DIRECCION.finditer(texto):
        url = _sin_puntuacion_final(hallada[0])
        if hallada.start() > desde:
            partes.append(texto[desde : hallada.start()])
        partes.append(Enlace(url, url))
        desde = hallada.start() + len(url)
    if desde < len(texto):
        partes.append(texto[desde:])
    return tuple(partes)


def parrafos(texto: str) -> list[Bloque]:
    """Una línea en blanco separa párrafos; los demás saltos se quedan donde están."""
    return [Parrafo(_partes(p)) for p in re.split(r"\n[ \t]*\n\s*", texto.strip()) if p]


def _envio(d: dict[str, Any]) -> tuple[str, list[Bloque]]:
    asunto = f"[Prueba] {d['asunto']}" if d.get("prueba") else d["asunto"]
    bloques: list[Bloque] = [_saludo(d), *parrafos(d["cuerpo"])]
    if d.get("publicacion"):
        bloques.append(Enlace(d["publicacion"]["titulo"], d["publicacion"]["url"]))
    return asunto, bloques


PLANTILLAS: dict[str, Plantilla] = {
    "verificar_correo": _verificar_correo,
    "ya_tienes_cuenta": _ya_tienes_cuenta,
    "restablecer": _restablecer,
    "cambiar_correo": _cambiar_correo,
    "aviso_cambio_correo": _aviso_cambio_correo,
    "password_cambiada": _password_cambiada,
    "invitacion": _invitacion,
    "cuota_alta": _cuota_alta,
    "cuota_renovacion": _cuota_renovacion,
    "renovacion_activada": _renovacion_activada,
    "renovacion_cancelada": _renovacion_cancelada,
    "cuota_cambiada": _cuota_cambiada,
    "cobro_fallido": _cobro_fallido,
    "cuota_registrada": _cuota_registrada,
    "vencimiento": _vencimiento,
    "proximo_cargo": _aviso_proximo_cargo,
    "caducada": _caducada,
    "quedada_cancelada": _quedada_cancelada,
    "pedido_confirmado": _pedido_confirmado,
    "pedido_disponible": _pedido_disponible,
    "envio": _envio,
    "prueba": _prueba,
}


def _pie(d: dict[str, Any]) -> list[Bloque]:
    pie: list[Bloque] = [f"{IDENTIDAD} · {LUGAR}"]
    if d.get("area"):
        pie.append(Enlace("Área Peñasagra", d["area"]))
    return pie


# Por qué llega un envío (feature 024, FR-004). No es un texto legal: ese lo aporta la asociación.
POR_QUE = {
    "novedades": "Recibes este correo porque en tu perfil has aceptado recibir las novedades de la "
    "asociación.",
    "informacion": "Recibes este correo porque tu cuota está vigente: la asociación envía esta "
    "información a todos sus socios.",
}


def _pie_envio(d: dict[str, Any]) -> list[Bloque]:
    """El de siempre, con el motivo y el enlace para dejar las novedades (FR-028)."""
    baja = Parrafo((Enlace("Dejar de recibir las novedades", d["baja"]),))
    return [POR_QUE[d["categoria"]], *_pie(d), baja]


PIES: dict[str, Callable[[dict[str, Any]], list[Bloque]]] = {"envio": _pie_envio}


def _texto(bloques: list[Bloque], pie: list[Bloque]) -> str:
    def linea(b: Bloque) -> str:
        if isinstance(b, Parrafo):
            return "".join(map(linea, b.partes))
        if isinstance(b, Enlace):
            return b.url if b.texto == b.url else f"{b.texto}: {b.url}"
        return b

    return "\n\n".join(map(linea, bloques)) + "\n\n--\n" + "\n".join(map(linea, pie)) + "\n"


def _html(asunto: str, bloques: list[Bloque], pie: list[Bloque]) -> str:
    def parte(p: str | Enlace) -> str:
        if isinstance(p, Enlace):
            return (
                f'<a href="{escape(p.url, quote=True)}" style="color:#b4441d;'
                f'overflow-wrap:anywhere">{escape(p.texto)}</a>'
            )
        return escape(p).replace("\n", "<br>\n")

    def parrafo(b: Bloque, estilo: str = "") -> str:
        if isinstance(b, Parrafo):
            return f"<p{estilo}>{''.join(map(parte, b.partes))}</p>"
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


def componer(plantilla: str, datos: dict[str, Any]) -> tuple[str, list[Bloque], list[Bloque]]:
    """Asunto, bloques y pie. `PlantillaDesconocida`, o `KeyError` si faltan datos."""
    try:
        funcion = PLANTILLAS[plantilla]
    except KeyError:
        raise PlantillaDesconocida(plantilla) from None
    asunto, bloques = funcion(datos)
    return asunto, bloques, PIES.get(plantilla, _pie)(datos)


def renderizar(plantilla: str, destinatario: str, datos: dict[str, Any]) -> Mensaje:
    """Construye el mensaje, en texto y en HTML."""
    asunto, bloques, pie = componer(plantilla, datos)
    return Mensaje(destinatario, asunto, _texto(bloques, pie), _html(asunto, bloques, pie))
