"""Cuentas de corredor del Área Peñasagra (feature 013, research R4–R12).

Las operaciones no hacen `commit`: la ruta confirma la transacción, de modo que la cuenta, el
enlace, el correo en cola y la auditoría se guardan juntos o no se guarda nada (FR-040, R16).
"""

import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.seguridad import (
    HASH_FICTICIO,
    hash_password,
    huella,
    huellas_iguales,
    necesita_rehash,
    nuevo_token,
    verificar_password,
)
from app.models import Cuenta, TokenCuenta
from app.services import auditoria, correo, sesiones_cuenta
from app.services.errores import Conflicto
from app.services.fechas import a_iso

PASSWORD_MIN = 10
PASSWORD_MAX = 128
NOMBRE_MAX = 80
APELLIDOS_MAX = 120
CORREO_MAX = 254
CONDICIONES_PENDIENTES = "pendiente"

VIGENCIA_TOKEN = {
    "verificar_correo": timedelta(hours=48),
    "restablecer": timedelta(hours=1),
    "cambiar_correo": timedelta(hours=24),
}
CONSERVAR_TOKENS = timedelta(days=7)

_PATRON_CORREO = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
_PATRON_TELEFONO = re.compile(r"^[0-9+()\-\s.]{6,25}$")
TALLAS = ("XS", "S", "M", "L", "XL", "XXL")
TELEFONO_MIN_CIFRAS = 6

MENSAJE_REGISTRO = "Revisa tu correo: te hemos enviado un enlace para confirmar la dirección."
MENSAJE_REENVIO = (
    "Si hay una cuenta pendiente de confirmar con esa dirección, te hemos enviado un enlace nuevo."
)
DEBES_ACEPTAR = "Debes aceptar las condiciones del área."
MENSAJE_RECUPERAR = (
    "Si hay una cuenta con esa dirección, te hemos enviado un enlace para elegir una contraseña "
    "nueva."
)

ENLACE_NO_VALIDO = "El enlace no es válido. Pide uno nuevo."
ENLACE_USADO = "Este enlace ya se ha usado."
ENLACE_CADUCADO = "Este enlace ha caducado. Pide uno nuevo."
TOKEN_MAX = 128

CREDENCIALES_INCORRECTAS = "Correo o contraseña incorrectos."
CUENTA_SUSPENDIDA = (
    "Tu cuenta está suspendida. Si crees que es un error, escribe a la organización."
)


class DatoInvalido(ValueError):
    """Entrada que no cumple las reglas del área: la ruta responde 400 con este mensaje."""


class EnlaceNoValido(DatoInvalido):
    """Enlace usado, caducado o no válido (R5): 400 sin cambiar nada; cuenta para el límite."""


class CuentaSuspendida(Exception):
    """Contraseña correcta de una cuenta suspendida (R7): 403 con su mensaje y sin sesión."""

    def __init__(self, cuenta_id: int) -> None:
        super().__init__(CUENTA_SUSPENDIDA)
        self.cuenta_id = cuenta_id


def _ahora() -> datetime:
    return datetime.now(UTC)


def revisa(etiqueta: str) -> str:
    return f"Revisa el campo «{etiqueta}»."


# ── Validación (data-model.md «Validación», P20) ───────────────────────────────────────────


def normalizar_correo(valor: str) -> str:
    return valor.strip().lower()


def validar_correo(valor: str) -> str:
    correo_n = normalizar_correo(valor)
    if not 3 <= len(correo_n) <= CORREO_MAX or not _PATRON_CORREO.match(correo_n):
        raise DatoInvalido(revisa("correo"))
    return correo_n


def validar_texto(valor: str, maximo: int, etiqueta: str) -> str:
    texto = valor.strip()
    if not 1 <= len(texto) <= maximo:
        raise DatoInvalido(revisa(etiqueta))
    return texto


def validar_password_corredor(password: str, correo_n: str) -> None:
    """P20: de 10 a 128 caracteres, sin reglas de composición y distinta del correo."""
    if len(password) < PASSWORD_MIN:
        raise DatoInvalido(f"La contraseña debe tener al menos {PASSWORD_MIN} caracteres.")
    if len(password) > PASSWORD_MAX:
        raise DatoInvalido(f"La contraseña no puede superar {PASSWORD_MAX} caracteres.")
    if correo_n and normalizar_correo(password) == correo_n:
        raise DatoInvalido("La contraseña no puede ser igual al correo.")


# ── Enlaces de un solo uso (R5) ───────────────────────────────────────────────────────────


def enlace(s: Settings, pantalla: str, token: str | None = None) -> str:
    base = f"{s.origen_publico}/area-penasagra"
    ruta = f"{base}/{pantalla}" if pantalla else base
    return f"{ruta}?token={token}" if token else ruta


def emitir_token(
    db: Session, cuenta: Cuenta, proposito: str, dato: str | None = None
) -> tuple[str, datetime]:
    """Crea un enlace nuevo. Los no usados del mismo propósito dejan de valer (R5)."""
    ahora = _ahora()
    db.execute(
        delete(TokenCuenta).where(
            TokenCuenta.cuenta_id == cuenta.id,
            TokenCuenta.proposito == proposito,
            TokenCuenta.usado_en.is_(None),
        )
    )
    db.execute(delete(TokenCuenta).where(TokenCuenta.expira_en < ahora - CONSERVAR_TOKENS))
    token = nuevo_token()
    expira = ahora + VIGENCIA_TOKEN[proposito]
    db.add(
        TokenCuenta(
            cuenta_id=cuenta.id,
            proposito=proposito,
            token_hash=huella(token),
            dato=dato,
            expira_en=expira,
        )
    )
    db.flush()
    return token, expira


def usar_token(db: Session, token: str, propositos: tuple[str, ...]) -> tuple[TokenCuenta, Cuenta]:
    """Consume un enlace de un solo uso (R5): lo bloquea con su cuenta y marca `usado_en`.

    Un token inexistente, sustituido por otro más reciente o de otro propósito no es válido, y
    tampoco el de una cuenta suspendida o dada de baja, sin decir por qué.
    """
    if not token or len(token) > TOKEN_MAX:
        raise EnlaceNoValido(ENLACE_NO_VALIDO)
    buscada = huella(token)
    fila = db.scalar(select(TokenCuenta).where(TokenCuenta.token_hash == buscada).with_for_update())
    if fila is None or fila.proposito not in propositos:
        raise EnlaceNoValido(ENLACE_NO_VALIDO)
    if not huellas_iguales(fila.token_hash, buscada):  # comparación en tiempo constante
        raise EnlaceNoValido(ENLACE_NO_VALIDO)
    cuenta = db.scalar(select(Cuenta).where(Cuenta.id == fila.cuenta_id).with_for_update())
    if fila.usado_en is not None:
        raise EnlaceNoValido(ENLACE_USADO)
    ahora = _ahora()
    if fila.expira_en <= ahora:
        raise EnlaceNoValido(ENLACE_CADUCADO)
    if cuenta is None or cuenta.estado != "activa":
        raise EnlaceNoValido(ENLACE_NO_VALIDO)
    fila.usado_en = ahora
    return fila, cuenta


def encolar_verificacion(db: Session, s: Settings, cuenta: Cuenta) -> None:
    token, expira = emitir_token(db, cuenta, "verificar_correo")
    correo.encolar(
        db,
        cuenta.correo,
        "verificar_correo",
        {
            "nombre": cuenta.nombre,
            "enlace": enlace(s, "verificacion", token),
            "caduca": a_iso(expira),
            "area": enlace(s, ""),
        },
        cuenta_id=cuenta.id,
    )


def _encolar_ya_tienes_cuenta(db: Session, s: Settings, cuenta: Cuenta) -> None:
    correo.encolar(
        db,
        cuenta.correo,
        "ya_tienes_cuenta",
        {
            "nombre": cuenta.nombre,
            "acceso": enlace(s, "acceso"),
            "recuperar": enlace(s, "recuperar"),
            "area": enlace(s, ""),
        },
        cuenta_id=cuenta.id,
    )


# ── Registro (US1, R4) ────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Registro:
    nombre: str
    apellidos: str
    correo: str
    password: str
    acepta_condiciones: bool


def validar_registro(datos: Registro) -> Registro:
    """Devuelve los datos normalizados o lanza `DatoInvalido`; no depende de la base (R4)."""
    correo_n = validar_correo(datos.correo)
    nombre = validar_texto(datos.nombre, NOMBRE_MAX, "nombre")
    apellidos = validar_texto(datos.apellidos, APELLIDOS_MAX, "apellidos")
    validar_password_corredor(datos.password, correo_n)
    if not datos.acepta_condiciones:
        raise DatoInvalido(DEBES_ACEPTAR)
    return Registro(nombre, apellidos, correo_n, datos.password, True)


def registrar(db: Session, s: Settings, datos: Registro) -> bool:
    """Alta uniforme (R4). Devuelve `True` si creó la cuenta; la respuesta HTTP no lo revela.

    En las dos ramas se calcula un hash Argon2id, para que el tiempo no delate si el correo
    existía. Un registro simultáneo con el mismo correo lo resuelve el índice único.
    """
    d = validar_registro(datos)
    hash_nuevo = hash_password(d.password)
    existente = db.scalar(select(Cuenta).where(Cuenta.correo == d.correo))
    if existente is None:
        ahora = _ahora()
        cuenta = Cuenta(
            correo=d.correo,
            hash_password=hash_nuevo,
            nombre=d.nombre,
            apellidos=d.apellidos,
            acepta_comunicaciones=False,
            visible_en_listados=False,
            condiciones_version=s.condiciones_version or CONDICIONES_PENDIENTES,
            condiciones_aceptadas_en=ahora,
            password_cambiada_en=ahora,
        )
        try:
            with db.begin_nested():
                db.add(cuenta)
                db.flush()
        except IntegrityError:
            # Otra petición registró el mismo correo a la vez: se trata como correo ocupado.
            existente = db.scalar(select(Cuenta).where(Cuenta.correo == d.correo))
        else:
            encolar_verificacion(db, s, cuenta)
            auditoria.registrar(db, "cuenta", cuenta.id, "cuenta.creada", "cuenta", cuenta.id)
            return True
    if existente is not None and existente.estado != "baja":
        _encolar_ya_tienes_cuenta(db, s, existente)
    return False


# ── Verificación del correo y reenvío (US2, R5 y R6) ─────────────────────────────────────


def verificar_correo(db: Session, token: str) -> str:
    """`verificado` o `ya_verificado`; la 013 · US6 añade `correo_cambiado` (R10)."""
    _, cuenta = usar_token(db, token, ("verificar_correo",))
    if cuenta.correo_verificado_en is not None:
        return "ya_verificado"
    cuenta.correo_verificado_en = _ahora()
    return "verificado"


def reenviar_verificacion(db: Session, s: Settings, cuenta: Cuenta | None) -> bool:
    """Solo una cuenta activa y sin verificar recibe un enlace nuevo; el anterior deja de valer."""
    if cuenta is None or cuenta.estado != "activa" or cuenta.correo_verificado_en is not None:
        return False
    encolar_verificacion(db, s, cuenta)
    return True


def buscar_por_correo(db: Session, correo_n: str) -> Cuenta | None:
    return db.scalar(select(Cuenta).where(Cuenta.correo == correo_n))


# ── Acceso (US3, R7) ──────────────────────────────────────────────────────────────────────


def autenticar(db: Session, correo_recibido: str, password: str) -> Cuenta | None:
    """La cuenta si el correo y la contraseña son correctos; `None` en cualquier otro caso.

    Sin cuenta se verifica contra `HASH_FICTICIO` para igualar el tiempo (FR-009); una
    contraseña vacía o de más de 128 caracteres no calcula el hash. Una cuenta suspendida que
    acierta lanza `CuentaSuspendida`; una sin verificar entra (BASE_COMUN §2).
    """
    correo_n = normalizar_correo(correo_recibido)
    cuenta = buscar_por_correo(db, correo_n) if 0 < len(correo_n) <= CORREO_MAX else None
    if not password or len(password) > PASSWORD_MAX:
        return None
    if cuenta is None or cuenta.estado == "baja":
        verificar_password(HASH_FICTICIO, password)
        return None
    if not verificar_password(cuenta.hash_password, password):
        return None
    if cuenta.estado == "suspendida":
        raise CuentaSuspendida(cuenta.id)
    if necesita_rehash(cuenta.hash_password):
        cuenta.hash_password = hash_password(password)
    cuenta.ultimo_acceso_en = _ahora()
    return cuenta


# ── Recuperación de la contraseña (US4, R8) ──────────────────────────────────────────────


def solicitar_restablecimiento(db: Session, s: Settings, cuenta: Cuenta | None) -> bool:
    """Solo una cuenta activa recibe el enlace (1 h); la respuesta HTTP es siempre la misma."""
    if cuenta is None or cuenta.estado != "activa":
        return False
    token, expira = emitir_token(db, cuenta, "restablecer")
    correo.encolar(
        db,
        cuenta.correo,
        "restablecer",
        {
            "nombre": cuenta.nombre,
            "enlace": enlace(s, "recuperar", token),
            "caduca": a_iso(expira),
            "area": enlace(s, ""),
        },
        cuenta_id=cuenta.id,
    )
    return True


def restablecer_password(db: Session, s: Settings, token: str, password: str) -> Cuenta:
    """Fija la contraseña nueva con el enlace y cierra **todas** las sesiones de la cuenta (R8).

    El enlace se comprueba antes que la contraseña; si la contraseña no cumple P20, la ruta
    deshace la transacción y el enlace sigue sirviendo. Abrir el enlace demuestra que la
    dirección es de la persona: si no estaba verificada, queda verificada.
    """
    _, cuenta = usar_token(db, token, ("restablecer",))
    validar_password_corredor(password, cuenta.correo)
    ahora = _ahora()
    cuenta.hash_password = hash_password(password)
    cuenta.password_cambiada_en = ahora
    if cuenta.correo_verificado_en is None:
        cuenta.correo_verificado_en = ahora
    sesiones_cuenta.revocar_todas(db, cuenta.id)
    db.execute(
        delete(TokenCuenta).where(
            TokenCuenta.cuenta_id == cuenta.id,
            TokenCuenta.proposito == "restablecer",
            TokenCuenta.usado_en.is_(None),
        )
    )
    auditoria.registrar(
        db, "cuenta", cuenta.id, "cuenta.password_restablecida", "cuenta", cuenta.id
    )
    correo.encolar(
        db,
        cuenta.correo,
        "password_cambiada",
        {
            "nombre": cuenta.nombre,
            "fecha": a_iso(ahora),
            "recuperar": enlace(s, "recuperar"),
            "area": enlace(s, ""),
        },
        cuenta_id=cuenta.id,
    )
    return cuenta


# ── Perfil (US5, R9) ──────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Perfil:
    nombre: str
    apellidos: str
    telefono: str
    talla_camiseta: str | None
    talla_sudadera: str | None
    acepta_comunicaciones: bool
    visible_en_listados: bool
    version: int


def validar_telefono(valor: str) -> str | None:
    """Vacío → sin teléfono; si no, formato laxo con al menos seis cifras (R9)."""
    telefono = valor.strip()
    if not telefono:
        return None
    cifras = sum(c.isdigit() for c in telefono)
    if not _PATRON_TELEFONO.fullmatch(telefono) or cifras < TELEFONO_MIN_CIFRAS:
        raise DatoInvalido(revisa("teléfono"))
    return telefono


def validar_talla(valor: str | None, etiqueta: str) -> str | None:
    if valor is None or valor == "":
        return None
    if valor not in TALLAS:
        raise DatoInvalido(revisa(etiqueta))
    return valor


def actualizar_perfil(db: Session, cuenta_id: int, datos: Perfil) -> Cuenta | None:
    """Guarda el perfil con control de versión (R9); `None` si la cuenta ya no existe.

    La cuenta se bloquea (`FOR UPDATE`): con dos pestañas, la segunda en guardar recibe
    `Conflicto` (409) y no sobrescribe nada. Cada cambio de un consentimiento guarda su fecha,
    al activarlo y al desactivarlo, y queda en la auditoría (sin datos personales).
    """
    nombre = validar_texto(datos.nombre, NOMBRE_MAX, "nombre")
    apellidos = validar_texto(datos.apellidos, APELLIDOS_MAX, "apellidos")
    telefono = validar_telefono(datos.telefono)
    camiseta = validar_talla(datos.talla_camiseta, "talla de camiseta")
    sudadera = validar_talla(datos.talla_sudadera, "talla de sudadera")
    cuenta = db.scalar(select(Cuenta).where(Cuenta.id == cuenta_id).with_for_update())
    if cuenta is None:
        return None
    if cuenta.version != datos.version:
        raise Conflicto()
    ahora = _ahora()
    consentimientos = []
    if datos.acepta_comunicaciones != cuenta.acepta_comunicaciones:
        cuenta.acepta_comunicaciones = datos.acepta_comunicaciones
        cuenta.acepta_comunicaciones_en = ahora
        consentimientos.append(("comunicaciones", datos.acepta_comunicaciones))
    if datos.visible_en_listados != cuenta.visible_en_listados:
        cuenta.visible_en_listados = datos.visible_en_listados
        cuenta.visible_en_listados_en = ahora
        consentimientos.append(("listados", datos.visible_en_listados))
    cuenta.nombre = nombre
    cuenta.apellidos = apellidos
    cuenta.telefono = telefono
    cuenta.talla_camiseta = camiseta
    cuenta.talla_sudadera = sudadera
    cuenta.version += 1
    for consentimiento, valor in consentimientos:
        auditoria.registrar(
            db,
            "cuenta",
            cuenta.id,
            "cuenta.consentimiento",
            "cuenta",
            cuenta.id,
            datos={"consentimiento": consentimiento, "valor": valor},
        )
    db.flush()
    return cuenta
