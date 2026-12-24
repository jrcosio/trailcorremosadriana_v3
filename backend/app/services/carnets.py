"""Carnet del socio: token derivado, QR y verificador público (feature 014, research R8–R11).

El token es `base64url(HMAC-SHA256(CARNET_SECRETO, "carnet:<id>"))`, 43 caracteres. Depende solo
de la clave y del `id` del carnet, así que el mismo carnet se ve igual en cualquier dispositivo.
En la base solo se guarda su huella (SHA-256). Si la clave cambia, ningún carnet anterior vale
en el verificador y cada uno se regenera la siguiente vez que su socio lo abre.
"""

import base64
import hashlib
import hmac
from dataclasses import dataclass
from datetime import datetime

import segno
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.seguridad import huella, huellas_iguales
from app.models import Carnet, Cuenta, Socio

# `membresia` importa este módulo para emitir el primer carnet: aquí se usa como módulo.
from app.services import auditoria, membresia

LONGITUD_TOKEN = 43
ZONA_TRANQUILA = 4


def derivar_token(secreto: str, carnet_id: int) -> str:
    firma = hmac.new(
        secreto.encode("utf-8"), f"carnet:{carnet_id}".encode("ascii"), hashlib.sha256
    ).digest()
    return base64.urlsafe_b64encode(firma).rstrip(b"=").decode("ascii")


def token_vigente(secreto: str, carnet: Carnet) -> str | None:
    """El token del carnet si coincide con su huella con la clave actual; si no, `None`."""
    token = derivar_token(secreto, carnet.id)
    return token if huellas_iguales(huella(token), carnet.token_hash) else None


def vigente_de(db: Session, socio_id: int, bloquear: bool = False) -> Carnet | None:
    consulta = select(Carnet).where(Carnet.socio_id == socio_id, Carnet.revocado_en.is_(None))
    return db.scalar(consulta.with_for_update() if bloquear else consulta)


def emitir(db: Session, socio_id: int, secreto: str) -> Carnet:
    """Crea el carnet vigente: reserva el `id` para derivar el token y guarda solo su huella."""
    carnet_id = db.scalar(text("SELECT nextval(pg_get_serial_sequence('carnets', 'id'))"))
    carnet = Carnet(
        id=carnet_id, socio_id=socio_id, token_hash=huella(derivar_token(secreto, carnet_id))
    )
    db.add(carnet)
    db.flush()
    return carnet


def revocar_de_socio(db: Session, socio_id: int, ahora: datetime | None = None) -> int | None:
    """Revoca el carnet vigente del socio, si lo hay; devuelve su `id` (baja de la cuenta)."""
    carnet = vigente_de(db, socio_id, bloquear=True)
    if carnet is None:
        return None
    carnet.revocado_en = ahora or membresia.ahora_utc()
    db.flush()
    return carnet.id


def repetir_revocacion(db: Session, socio: Socio, vigente: int | None, causa: str) -> int:
    """El carnet que ya se había sustituido no vuelve a valer con una copia (025, R14).

    No se emite otro: el socio lo recibe al abrir su área.
    """
    carnet = vigente_de(db, socio.id, bloquear=True)
    if carnet is None or carnet.id == vigente:
        return 0
    revocar_de_socio(db, socio.id)
    auditoria.registrar(
        db,
        "sistema",
        None,
        "carnet.revocado",
        "socio",
        socio.id,
        datos={"carnet": carnet.id, "causa": causa},
    )
    return 1


def regenerar(
    db: Session,
    socio: Socio,
    secreto: str,
    actor_tipo: str,
    actor_id: int | None,
    causa: str,
    motivo: str | None = None,
    ahora: datetime | None = None,
) -> Carnet:
    """Revoca el vigente y emite otro en la misma transacción: el QR anterior deja de valer.

    `causa`: `panel` (FR-035) o `secreto` (la clave cambió; actor `sistema`, research R8).
    """
    anterior = revocar_de_socio(db, socio.id, ahora)
    nuevo = emitir(db, socio.id, secreto)
    auditoria.registrar(
        db,
        actor_tipo,
        actor_id,
        "carnet.regenerado",
        "socio",
        socio.id,
        motivo=motivo,
        datos={"carnet_anterior": anterior, "carnet_nuevo": nuevo.id, "causa": causa},
    )
    return nuevo


def url_verificador(s: Settings, token: str) -> str:
    """Lo único que codifica el QR (FR-019): la dirección pública del verificador."""
    return f"{s.origen_publico}/verificar/{token}"


def trazado_qr(url: str) -> dict[str, int | str]:
    """Matriz del QR como atributo `d` de un único `<path>` SVG (research R11).

    Corrección M y zona tranquila de 4 módulos. Cada tramo de módulos oscuros de una fila es un
    rectángulo `M x y h n v1 h-n z`: solo `M`, `h`, `v` y `z`, sin marcado ni estilos.
    """
    qr = segno.make(url, error="m", boost_error=False, micro=False)
    partes: list[str] = []
    for y, fila in enumerate(qr.matrix):
        x = 0
        ancho = len(fila)
        while x < ancho:
            if not fila[x]:
                x += 1
                continue
            inicio = x
            while x < ancho and fila[x]:
                x += 1
            largo = x - inicio
            partes.append(f"M{inicio + ZONA_TRANQUILA} {y + ZONA_TRANQUILA}h{largo}v1h-{largo}z")
    return {"tamano": len(qr.matrix) + 2 * ZONA_TRANQUILA, "trazado": "".join(partes)}


def titular(nombre: str, apellidos: str) -> str:
    """Nombre e inicial del primer apellido: «Ana V.» (P24).

    La inicial es el primer carácter alfabético de los apellidos, en mayúscula, sin saltar
    partículas («de la Vega» → «D.»). Sin apellidos, solo el nombre.
    """
    inicial = next((c for c in apellidos if c.isalpha()), "")
    nombre = " ".join(nombre.split())
    return f"{nombre} {inicial.upper()}." if inicial else nombre


@dataclass(frozen=True)
class Verificacion:
    resultado: str  # `activo` o `no_activo`
    titular: str | None = None
    valido_hasta: datetime | None = None


NO_ACTIVO = Verificacion("no_activo")


def verificar(db: Session, secreto: str, token: str, ahora: datetime | None = None) -> Verificacion:
    """Estado **actual** de un carnet (research R9).

    Siempre la misma consulta (carnet → socio → cuenta → estado y vigencia) y siempre un HMAC,
    encuentre o no el carnet, para que el tiempo no distinga un código inexistente de uno
    revocado. Activo solo con carnet vigente, huella de la clave actual, membresía `activa` y
    cuenta `activa` (FR-004, FR-026).
    """
    ahora = ahora or membresia.ahora_utc()
    fila = db.execute(
        select(
            Carnet.id,
            Carnet.token_hash,
            Carnet.revocado_en,
            Cuenta.estado,
            Cuenta.nombre,
            Cuenta.apellidos,
            membresia.expr_estado(ahora),
            membresia.expr_vigente_hasta(ahora),
        )
        .join(Socio, Socio.id == Carnet.socio_id)
        .join(Cuenta, Cuenta.id == Socio.cuenta_id)
        .where(Carnet.token_hash == huella(token))
    ).first()
    esperado = huella(derivar_token(secreto, fila[0] if fila else 0))
    if fila is None:
        huellas_iguales(esperado, huella(token))  # mismo trabajo que con un carnet encontrado
        return NO_ACTIVO
    carnet_id, token_hash, revocado_en, cuenta_estado, nombre, apellidos, estado, hasta = fila
    valido = huellas_iguales(esperado, token_hash)
    if (
        valido
        and revocado_en is None
        and cuenta_estado == "activa"
        and estado == "activa"
        and hasta is not None
    ):
        return Verificacion("activo", titular(nombre, apellidos), hasta)
    return NO_ACTIVO
