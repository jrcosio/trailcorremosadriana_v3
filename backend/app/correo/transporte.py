"""Transportes de correo (research R14).

- `smtp`: `smtplib` de la biblioteca estándar; vale para Mailpit en desarrollo y para el
  servidor SMTP real en producción.
- `memoria`: guarda los mensajes en una lista (pruebas).
- `ninguno`: no envía; la cola queda pendiente hasta que haya transporte.

Los errores se clasifican en temporales (se reintentan) y permanentes (el correo queda
fallido). Que el servidor rechace las credenciales es temporal: el correo es bueno y saldrá
cuando se corrijan (decisión P33). Su texto nunca incluye direcciones, contraseñas ni el contenido
del mensaje.
"""

import smtplib
import ssl
from dataclasses import dataclass, field
from email.message import EmailMessage
from email.policy import EmailPolicy
from email.utils import formatdate, make_msgid, parseaddr
from typing import Protocol

from app.core.config import Settings


@dataclass(frozen=True)
class Mensaje:
    destinatario: str
    asunto: str
    texto: str
    html: str
    # Las que solo llevan algunos correos: la baja en un clic de las novedades (feature 024, R14).
    cabeceras: tuple[tuple[str, str], ...] = ()


class _PoliticaConBaja(EmailPolicy):
    """Escribe `List-Unsubscribe` en una sola línea (feature 024, R15).

    La política normal pliega a 78 caracteres y, como una dirección no tiene espacios, la codifica
    como `=?utf-8?q?…?=`: ningún programa de correo la reconocería. El estándar admite 998.
    """

    SIN_PARTIR = ("list-unsubscribe",)

    def fold(self, name: str, value: str) -> str:
        if name.lower() in self.SIN_PARTIR:
            return f"{name}: {value}{self.linesep}"
        return super().fold(name, value)

    def fold_binary(self, name: str, value: str) -> bytes:
        if name.lower() in self.SIN_PARTIR:
            return self.fold(name, value).encode("ascii")
        return super().fold_binary(name, value)


_CON_BAJA = _PoliticaConBaja()


class ErrorTemporal(Exception):
    """Fallo pasajero (red, servidor ocupado, 4xx, credenciales): se reintenta con más espera."""


class ErrorPermanente(Exception):
    """Fallo que no se arregla reintentando (dirección rechazada, 5xx): el correo falla."""


class Transporte(Protocol):
    activo: bool

    def enviar(self, mensaje: Mensaje) -> None: ...


@dataclass
class TransporteMemoria:
    """Guarda los mensajes; `fallos` permite simular errores en orden (pruebas)."""

    activo: bool = True
    enviados: list[Mensaje] = field(default_factory=list)
    fallos: list[Exception] = field(default_factory=list)

    def enviar(self, mensaje: Mensaje) -> None:
        if self.fallos:
            raise self.fallos.pop(0)
        self.enviados.append(mensaje)


class TransporteNinguno:
    activo = False

    def enviar(self, mensaje: Mensaje) -> None:  # pragma: no cover - nunca se llama
        raise ErrorTemporal("Transporte de correo desactivado.")


def _codigo(exc: Exception) -> int | None:
    codigo = getattr(exc, "smtp_code", None)
    if isinstance(codigo, int):
        return codigo
    if isinstance(exc, smtplib.SMTPRecipientsRefused):
        codigos = [c for c, _ in exc.recipients.values()]
        return max(codigos) if codigos else None
    return None


class TransporteSmtp:
    activo = True

    def __init__(self, settings: Settings, timeout: float = 20.0) -> None:
        self.host = settings.smtp_host
        self.port = settings.smtp_port
        self.usuario = settings.smtp_usuario
        self.password = settings.smtp_password
        self.seguridad = settings.smtp_seguridad
        self.remitente = settings.correo_remitente
        self.timeout = timeout

    def _construir(self, m: Mensaje) -> EmailMessage:
        # Sin cabeceras propias, el mensaje es el de siempre (feature 024, SC-009).
        msg = EmailMessage(policy=_CON_BAJA) if m.cabeceras else EmailMessage()
        msg["Subject"] = m.asunto
        msg["From"] = self.remitente
        msg["To"] = m.destinatario
        msg["Date"] = formatdate(localtime=False)
        dominio = parseaddr(self.remitente)[1].rpartition("@")[2] or None
        msg["Message-ID"] = make_msgid(domain=dominio)
        msg["Auto-Submitted"] = "auto-generated"
        for nombre, valor in m.cabeceras:
            msg[nombre] = valor
        msg.set_content(m.texto)
        msg.add_alternative(m.html, subtype="html")
        return msg

    def enviar(self, mensaje: Mensaje) -> None:
        msg = self._construir(mensaje)
        contexto = ssl.create_default_context()
        try:
            if self.seguridad == "ssl":
                conexion = smtplib.SMTP_SSL(
                    self.host, self.port, timeout=self.timeout, context=contexto
                )
            else:
                conexion = smtplib.SMTP(self.host, self.port, timeout=self.timeout)
            with conexion as smtp:
                if self.seguridad == "starttls":
                    smtp.starttls(context=contexto)
                if self.usuario:
                    smtp.login(self.usuario, self.password)
                smtp.send_message(msg)
        except (smtplib.SMTPException, OSError) as exc:
            codigo = _codigo(exc)
            texto = f"{type(exc).__name__}" + (f" (código {codigo})" if codigo else "")
            # El 535 es un 5xx, pero no rechaza el correo, sino nuestra contraseña (P33).
            credenciales = isinstance(exc, smtplib.SMTPAuthenticationError)
            if codigo is not None and 500 <= codigo < 600 and not credenciales:
                raise ErrorPermanente(texto) from None
            raise ErrorTemporal(texto) from None


def crear_transporte(settings: Settings) -> Transporte:
    if settings.correo_transporte == "smtp":
        return TransporteSmtp(settings)
    if settings.correo_transporte == "memoria":
        return TransporteMemoria()
    return TransporteNinguno()
