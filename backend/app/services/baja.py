"""Dejar de recibir las novedades desde un correo, sin iniciar sesión (feature 024, R13 a R16).

El código del enlace es `<cuenta>.<HMAC-SHA256(CARNET_SECRETO, "baja:<cuenta>")>`. No caduca, no
se guarda y solo sirve para esto: ni abre la cuenta ni vale como carnet, que se deriva con otro
prefijo. La firma se comprueba antes de mirar la base, así que un código inventado no dice si la
cuenta existe (FR-029).
"""

import base64
import hashlib
import hmac
import re
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import Cuenta
from app.services import auditoria
from app.services.errores import NoEncontrado
from app.services.membresia import ahora_utc, con_bloqueo

# El de los correos de prueba: lleva a la página, que explica que no hace nada (R17).
CODIGO_DE_PRUEBA = "prueba"
ENLACE_NO_VALIDO = "Este enlace no es válido."
_FORMA = re.compile(r"([1-9][0-9]{0,8})\.([A-Za-z0-9_-]{43})")


@dataclass(frozen=True)
class Estado:
    """Lo que puede saber quien tiene el enlace: no hay por qué enseñarle la dirección."""

    # Enmascarada; nula si la cuenta ya se dio de baja de la web.
    correo: str | None
    recibe: bool


def _firma(secreto: str, cuenta_id: int) -> str:
    firma = hmac.new(secreto.encode(), f"baja:{cuenta_id}".encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(firma).rstrip(b"=").decode("ascii")


def codigo(s: Settings, cuenta_id: int) -> str:
    return f"{cuenta_id}.{_firma(s.secreto_carnet, cuenta_id)}"


def enlace(s: Settings, codigo_: str) -> str:
    """La página en la que se confirma."""
    return f"{s.origen_publico}/area-penasagra/comunicaciones/baja?token={codigo_}"


def enlace_un_clic(s: Settings, codigo_: str) -> str:
    """El de la cabecera `List-Unsubscribe`, al que llama el programa de correo (R14)."""
    return f"{s.origen_publico}/api/area/comunicaciones/baja/un-clic?token={codigo_}"


def _cuenta_de(s: Settings, codigo_: str) -> int:
    partes = _FORMA.fullmatch(codigo_)
    if partes is None:
        raise NoEncontrado(ENLACE_NO_VALIDO)
    cuenta_id = int(partes[1])
    if not hmac.compare_digest(_firma(s.secreto_carnet, cuenta_id), partes[2]):
        raise NoEncontrado(ENLACE_NO_VALIDO)
    return cuenta_id


def enmascarar(correo: str) -> str:
    """`ana@ejemplo.com` → `a***@e***.com`: basta para reconocer la propia."""
    usuario, _, dominio = correo.rpartition("@")
    nombre, _, final = dominio.rpartition(".")
    return f"{usuario[:1]}***@{nombre[:1]}***.{final}"


def _estado(cuenta: Cuenta | None) -> Estado:
    if cuenta is None or cuenta.estado == "baja":
        return Estado(None, False)
    return Estado(enmascarar(cuenta.correo), cuenta.acepta_comunicaciones)


def ver(db: Session, s: Settings, codigo_: str) -> Estado:
    """De qué cuenta es el enlace. No cambia nada: los antivirus abren los enlaces (FR-030)."""
    return _estado(db.get(Cuenta, _cuenta_de(s, codigo_)))


def dar(db: Session, s: Settings, codigo_: str) -> Estado:
    """Desmarca la casilla del perfil (FR-031). Repetirlo no cambia nada. Sin `commit`.

    Sube `version` como el perfil: una pestaña abierta desde antes no vuelve a marcarla al guardar.
    """
    cuenta_id = _cuenta_de(s, codigo_)
    cuenta = db.scalar(con_bloqueo(select(Cuenta).where(Cuenta.id == cuenta_id)))
    if cuenta is not None and cuenta.estado != "baja" and cuenta.acepta_comunicaciones:
        cuenta.acepta_comunicaciones = False
        cuenta.acepta_comunicaciones_en = ahora_utc()
        cuenta.version += 1
        auditoria.registrar(
            db,
            "cuenta",
            cuenta.id,
            "cuenta.consentimiento",
            "cuenta",
            cuenta.id,
            datos={"consentimiento": "comunicaciones", "valor": False, "origen": "enlace"},
        )
        db.flush()
    return _estado(cuenta)
