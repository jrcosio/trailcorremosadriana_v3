"""Cuentas de corredor del Área Peñasagra (feature 013, research R4–R12).

Las operaciones no hacen `commit`: la ruta confirma la transacción, de modo que la cuenta, el
enlace, el correo en cola y la auditoría se guardan juntos o no se guarda nada (FR-040, R16).
"""

import re
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, func, null, or_, select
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
from app.services.errores import Conflicto, NoEncontrado
from app.services.fechas import a_iso
from app.services.inventario import RASTRO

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
    # Feature 014 (P22, research R12): la persona invitada puede no mirar el correo a diario.
    "invitacion": timedelta(days=7),
}

# Sin los signos que en una cabecera son un comentario, un nombre o varias direcciones: con ellos,
# «ana@example.test(1)» sería otra cuenta con el mismo buzón (025, revisión de seguridad).
_ETIQUETA = r"[^\W_](?:[^\W_]|-)*"
_PATRON_CORREO = re.compile(rf"[\w.!#$%&'*+/=?^`{{|}}~-]+@{_ETIQUETA}(?:\.{_ETIQUETA})+")
# Los que no se ven, los que cambian el sentido del texto y los saltos de línea.
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029\u202a-\u202e\u2066-\u2069]")
_PATRON_TELEFONO = re.compile(r"^[0-9+()\-\s.]{6,25}$")
TALLAS = ("XS", "S", "M", "L", "XL", "XXL")
TELEFONO_MIN_CIFRAS = 6

MENSAJE_REGISTRO = "Revisa tu correo: te hemos enviado un enlace para confirmar la dirección."
MENSAJE_REENVIO = (
    "Si hay una cuenta pendiente de confirmar con esa dirección, te hemos enviado un enlace nuevo."
)
DEBES_ACEPTAR = "Debes aceptar las condiciones del área."
MENSAJE_CAMBIO_CORREO = (
    "Si la dirección está disponible, te hemos enviado un enlace para confirmarla. El correo de "
    "tu cuenta no cambia hasta que lo abras."
)
CLAVE_INCORRECTA = "La contraseña no es correcta."
# Hash de una cuenta dada de baja: no tiene el formato de Argon2, así que nunca verifica (R12).
HASH_BAJA = "!"
ACTUAL_INCORRECTA = "La contraseña actual no es correcta."
CORREO_IGUAL = "El correo nuevo es igual al actual."
CORREO_OCUPADO = "Esa dirección ya la usa otra cuenta."
MENSAJE_RECUPERAR = (
    "Si hay una cuenta con esa dirección, te hemos enviado un enlace para elegir una contraseña "
    "nueva."
)

ENLACE_NO_VALIDO = "El enlace no es válido. Pide uno nuevo."
ENLACE_USADO = "Este enlace ya se ha usado."
ENLACE_CADUCADO = "Este enlace ha caducado. Pide uno nuevo."
TOKEN_MAX = 128

CREDENCIALES_INCORRECTAS = "Correo o contraseña incorrectos."

# Feature 014 · US10 (decisión P22, research R12): crear la cuenta desde el panel e invitar.
# Una cuenta invitada no tiene contraseña: el mismo hash que la baja, que nunca verifica.
HASH_INVITADA = "!"
YA_EXISTE_CUENTA = "Ya existe una cuenta con ese correo."
SIN_INVITACION = "La cuenta no tiene una invitación pendiente."
INVITACION_PENDIENTE = "La cuenta tiene una invitación pendiente: reenvía la invitación."
CUENTA_SUSPENDIDA = (
    "Tu cuenta está suspendida. Si crees que es un error, escribe a la organización."
)


class DatoInvalido(ValueError):
    """Entrada que no cumple las reglas del área: la ruta responde 400 con este mensaje."""


class EnlaceNoValido(DatoInvalido):
    """Enlace usado, caducado o no válido (R5): 400 sin cambiar nada; cuenta para el límite."""


class PasswordIncorrecta(DatoInvalido):
    """Contraseña incorrecta en una acción de la cuenta: cuenta en el límite `area:password`."""


class CorreoOcupado(Exception):
    """Al confirmar el cambio, la dirección nueva ya es de otra cuenta (FR-022).

    Feature 014 · US10 (R12): al crear e invitar desde el panel lleva el `id` de la cuenta que ya
    usa el correo, para que el panel enlace a su ficha. Solo el panel lo sabe (FR-042).
    """

    def __init__(self, mensaje: str = CORREO_OCUPADO, cuenta_id: int | None = None) -> None:
        super().__init__(mensaje)
        self.cuenta_id = cuenta_id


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


def validar_correo(valor: str, etiqueta: str = "correo") -> str:
    correo_n = normalizar_correo(valor)
    if not 3 <= len(correo_n) <= CORREO_MAX or not _PATRON_CORREO.fullmatch(correo_n):
        raise DatoInvalido(revisa(etiqueta))
    return correo_n


def validar_texto(valor: str, maximo: int, etiqueta: str) -> str:
    texto = valor.strip()
    if not 1 <= len(texto) <= maximo or _CONTROL.search(texto):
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
    limpiar_enlaces(db, ahora)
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


def limpiar_enlaces(db: Session, ahora: datetime) -> int:
    """Borra los enlaces caducados o usados hace más de 30 días (P47). Devuelve cuántos."""
    limite = ahora - RASTRO
    borrados = db.execute(
        delete(TokenCuenta).where(
            or_(TokenCuenta.expira_en < limite, TokenCuenta.usado_en < limite)
        )
    )
    return borrados.rowcount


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


def anular_enlaces(db: Session, cuenta_id: int) -> None:
    """Todos los enlaces sin usar de la cuenta dejan de valer (025, revisión de seguridad).

    Al recuperar o cambiar la contraseña, al cambiar el correo y al suspender. Cerrar las sesiones
    no basta: el enlace que cambia el correo no pide sesión, y quien lo hubiera pedido antes con la
    contraseña anterior podría quedarse después con la cuenta.
    """
    db.execute(
        delete(TokenCuenta).where(
            TokenCuenta.cuenta_id == cuenta_id, TokenCuenta.usado_en.is_(None)
        )
    )


def _nombre_en_correo(cuenta: Cuenta) -> str:
    """El nombre, solo si la dirección es de quien lo escribió.

    Sin confirmar, cualquiera ha podido registrarla con otro texto en el nombre, y la asociación se
    lo enviaría a esa persona. Sin nombre, el correo saluda con «Hola:».
    """
    return cuenta.nombre if cuenta.verificada else ""


def encolar_verificacion(db: Session, s: Settings, cuenta: Cuenta) -> None:
    token, expira = emitir_token(db, cuenta, "verificar_correo")
    correo.encolar(
        db,
        cuenta.correo,
        "verificar_correo",
        {
            "nombre": _nombre_en_correo(cuenta),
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
            "nombre": _nombre_en_correo(cuenta),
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
        if not existente.invitacion_pendiente:
            _encolar_ya_tienes_cuenta(db, s, existente)
        elif existente.estado == "activa":
            # Feature 014 · US10 (FR-044): la misma respuesta, y a ese correo vuelve la invitación.
            reenviar_invitacion(db, s, existente, causa="registro")
    return False


# ── Verificación del correo y reenvío (US2, R5 y R6) ─────────────────────────────────────


def verificar_correo(db: Session, token: str) -> str:
    """`verificado`, `ya_verificado` o, con un enlace de cambio de correo, `correo_cambiado` (R10).

    Si al confirmar el cambio la dirección ya es de otra cuenta, lanza `CorreoOcupado` con el
    enlace ya gastado: la ruta confirma la transacción y responde 409 sin más cambios.
    """
    fila, cuenta = usar_token(db, token, ("verificar_correo", "cambiar_correo"))
    if fila.proposito == "cambiar_correo":
        _confirmar_cambio_correo(db, cuenta, fila.dato or "")
        return "correo_cambiado"
    if cuenta.correo_verificado_en is not None:
        return "ya_verificado"
    cuenta.correo_verificado_en = _ahora()
    return "verificado"


def reenviar_verificacion(db: Session, s: Settings, cuenta: Cuenta | None) -> bool:
    """Solo una cuenta activa y sin verificar recibe un enlace nuevo; el anterior deja de valer.

    Feature 014 · US10 (FR-044): si la invitación está pendiente, se reenvía la invitación.
    """
    if cuenta is None or cuenta.estado != "activa":
        return False
    if cuenta.invitacion_pendiente:
        reenviar_invitacion(db, s, cuenta, causa="reenvio")
        return True
    if cuenta.correo_verificado_en is not None:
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

    Feature 014 · US10 (FR-044): una cuenta con la invitación pendiente no tiene contraseña y se
    trata como un correo inexistente, con el mismo tiempo y el mismo 401.
    """
    correo_n = normalizar_correo(correo_recibido)
    cuenta = buscar_por_correo(db, correo_n) if 0 < len(correo_n) <= CORREO_MAX else None
    if not password or len(password) > PASSWORD_MAX:
        return None
    if cuenta is None or cuenta.estado == "baja" or cuenta.invitacion_pendiente:
        verificar_password(HASH_FICTICIO, password)
        return None
    comprobada = cuenta.hash_password
    if not verificar_password(comprobada, password):
        return None
    # Feature 025 (R11 y R12): mientras se comprobaba, la limpieza ha podido borrar la cuenta o la
    # persona, darse de baja o cambiar la contraseña, que cierra todas las sesiones: la que se
    # abriera ahora con la antigua se quedaría abierta. Bloqueada, ya no cambia hasta abrirla.
    cuenta = db.scalar(
        select(Cuenta)
        .where(Cuenta.id == cuenta.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if cuenta is None or cuenta.estado == "baja":
        return None
    # Otro acceso a la vez ha podido recalcular la misma: solo entonces se comprueba otra vez.
    if cuenta.hash_password != comprobada and not verificar_password(
        cuenta.hash_password, password
    ):
        return None
    if cuenta.estado == "suspendida":
        raise CuentaSuspendida(cuenta.id)
    if necesita_rehash(cuenta.hash_password):
        cuenta.hash_password = hash_password(password)
    cuenta.ultimo_acceso_en = _ahora()
    return cuenta


# ── Recuperación de la contraseña (US4, R8) ──────────────────────────────────────────────


def solicitar_restablecimiento(db: Session, s: Settings, cuenta: Cuenta | None) -> bool:
    """Solo una cuenta activa recibe el enlace (1 h); la respuesta HTTP es siempre la misma.

    Feature 014 · US10 (FR-044): si la invitación está pendiente, se reenvía la invitación: así
    nadie fija una contraseña sin aceptar las condiciones.
    """
    if cuenta is None or cuenta.estado != "activa":
        return False
    if cuenta.invitacion_pendiente:
        reenviar_invitacion(db, s, cuenta, causa="recuperar")
        return True
    token, expira = emitir_token(db, cuenta, "restablecer")
    correo.encolar(
        db,
        cuenta.correo,
        "restablecer",
        {
            "nombre": _nombre_en_correo(cuenta),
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
    anular_enlaces(db, cuenta.id)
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


# ── Crear cuenta e invitar (feature 014 · US10, decisión P22, research R12) ──────────────


@dataclass(frozen=True)
class Invitacion:
    nombre: str
    apellidos: str
    correo: str


def _encolar_invitacion(db: Session, s: Settings, cuenta: Cuenta) -> None:
    """Enlace de 7 días a `/area-penasagra/invitacion`; los anteriores dejan de valer (R5)."""
    token, expira = emitir_token(db, cuenta, "invitacion")
    correo.encolar(
        db,
        cuenta.correo,
        "invitacion",
        {
            "nombre": cuenta.nombre,
            "enlace": enlace(s, "invitacion", token),
            "caduca": a_iso(expira),
            "recuperar": enlace(s, "recuperar"),
            "area": enlace(s, ""),
        },
        cuenta_id=cuenta.id,
    )


def crear_e_invitar(db: Session, s: Settings, datos: Invitacion, admin_id: int) -> Cuenta:
    """Crea la cuenta activa, sin verificar, sin contraseña y sin condiciones, y la invita.

    Si el correo ya tiene cuenta lanza `CorreoOcupado` con su `id` (FR-042). Un alta simultánea
    con el mismo correo la resuelve el índice único.
    """
    correo_n = validar_correo(datos.correo)
    nombre = validar_texto(datos.nombre, NOMBRE_MAX, "nombre")
    apellidos = validar_texto(datos.apellidos, APELLIDOS_MAX, "apellidos")
    existente = buscar_por_correo(db, correo_n)
    if existente is not None:
        raise CorreoOcupado(YA_EXISTE_CUENTA, existente.id)
    ahora = _ahora()
    cuenta = Cuenta(
        correo=correo_n,
        hash_password=HASH_INVITADA,
        nombre=nombre,
        apellidos=apellidos,
        acepta_comunicaciones=False,
        visible_en_listados=False,
        condiciones_version=None,
        # La columna tiene `now()` por defecto (013): con `None`, SQLAlchemy omitiría el campo y
        # la base anotaría una aceptación que no ha ocurrido. `null()` lo deja nulo de verdad.
        condiciones_aceptadas_en=null(),
        password_cambiada_en=ahora,
        invitada_en=ahora,
        invitada_por=admin_id,
    )
    try:
        with db.begin_nested():
            db.add(cuenta)
            db.flush()
    except IntegrityError:
        existente = buscar_por_correo(db, correo_n)
        raise CorreoOcupado(YA_EXISTE_CUENTA, existente.id if existente else None) from None
    _encolar_invitacion(db, s, cuenta)
    auditoria.registrar(db, "administrador", admin_id, "cuenta.invitada", "cuenta", cuenta.id)
    return cuenta


def reenviar_invitacion(
    db: Session, s: Settings, cuenta: Cuenta, admin_id: int | None = None, causa: str = "panel"
) -> None:
    """Envía un enlace nuevo (el anterior deja de valer) y lo audita (FR-045, FR-046).

    Sin `admin_id`, lo ha provocado un formulario público (registro, recuperar o reenviar) y el
    actor es el sistema, con la causa.
    """
    _encolar_invitacion(db, s, cuenta)
    if admin_id is None:
        auditoria.registrar(
            db,
            "sistema",
            None,
            "cuenta.invitacion_reenviada",
            "cuenta",
            cuenta.id,
            datos={"causa": causa},
        )
    else:
        auditoria.registrar(
            db, "administrador", admin_id, "cuenta.invitacion_reenviada", "cuenta", cuenta.id
        )


def reenviar_invitacion_desde_panel(
    db: Session, s: Settings, cuenta_id: int, admin_id: int
) -> Cuenta:
    """Reenvía la invitación de una cuenta activa con la invitación pendiente; si no, 409."""
    cuenta = obtener_cuenta(db, cuenta_id, bloquear=True)
    if not cuenta.invitacion_pendiente:
        raise Conflicto(SIN_INVITACION)
    if cuenta.estado != "activa":
        raise Conflicto(NO_ACTIVA)
    reenviar_invitacion(db, s, cuenta, admin_id=admin_id)
    return cuenta


def aceptar_invitacion(
    db: Session, s: Settings, token: str, password: str, acepta_condiciones: bool
) -> Cuenta:
    """Activa la cuenta invitada: contraseña P20, condiciones y correo confirmado (FR-043).

    El enlace se comprueba primero; si la contraseña o las condiciones no valen, la ruta deshace
    la transacción y el enlace sigue sirviendo. La ruta abre después la sesión de corredor.
    """
    _, cuenta = usar_token(db, token, ("invitacion",))
    if not cuenta.invitacion_pendiente:
        raise EnlaceNoValido(ENLACE_NO_VALIDO)
    validar_password_corredor(password, cuenta.correo)
    if not acepta_condiciones:
        raise DatoInvalido(DEBES_ACEPTAR)
    ahora = _ahora()
    cuenta.hash_password = hash_password(password)
    cuenta.password_cambiada_en = ahora
    cuenta.condiciones_version = s.condiciones_version or CONDICIONES_PENDIENTES
    cuenta.condiciones_aceptadas_en = ahora
    if cuenta.correo_verificado_en is None:
        cuenta.correo_verificado_en = ahora
    cuenta.ultimo_acceso_en = ahora
    cuenta.version += 1
    auditoria.registrar(db, "cuenta", cuenta.id, "cuenta.invitacion_aceptada", "cuenta", cuenta.id)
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


def retirar_permisos(
    db: Session, cuenta: Cuenta, *, comunicaciones: bool, listados: bool, causa: str
) -> int:
    """Quita los permisos que la persona ya había retirado (025, R14). Devuelve cuántos."""
    quitar = []
    if comunicaciones and cuenta.acepta_comunicaciones:
        cuenta.acepta_comunicaciones, cuenta.acepta_comunicaciones_en = False, _ahora()
        quitar.append("comunicaciones")
    if listados and cuenta.visible_en_listados:
        cuenta.visible_en_listados, cuenta.visible_en_listados_en = False, _ahora()
        quitar.append("listados")
    if quitar:
        cuenta.version += 1
    for consentimiento in quitar:
        auditoria.registrar(
            db,
            "sistema",
            None,
            "cuenta.consentimiento",
            "cuenta",
            cuenta.id,
            datos={"consentimiento": consentimiento, "valor": False, "origen": causa},
        )
    return len(quitar)


def reponer_password(db: Session, cuenta: Cuenta, hash_actual: str, causa: str) -> int:
    """La contraseña que valía hasta ahora (025, R14): la de la copia pudo cambiarse por robada.

    Una invitación sin aceptar no tiene ninguna: la persona la elige al aceptarla otra vez.
    """
    if cuenta.hash_password == hash_actual or cuenta.invitacion_pendiente:
        return 0
    cuenta.hash_password, cuenta.password_cambiada_en = hash_actual, _ahora()
    auditoria.registrar(
        db,
        "sistema",
        None,
        "cuenta.password_cambiada",
        "cuenta",
        cuenta.id,
        datos={"causa": causa},
    )
    return 1


# ── Cambio de correo y de contraseña (US6, R10 y R11) ────────────────────────────────────


def _comprobar_password(cuenta: Cuenta, password: str, mensaje: str) -> None:
    """Contraseña de la propia cuenta para una acción sensible; con más de 128 caracteres, no."""
    if not password or len(password) > PASSWORD_MAX:
        raise PasswordIncorrecta(mensaje)
    if not verificar_password(cuenta.hash_password, password):
        raise PasswordIncorrecta(mensaje)


def solicitar_cambio_correo(
    db: Session, s: Settings, cuenta: Cuenta, correo_nuevo: str, password: str
) -> bool:
    """Pide el cambio de correo (R10), también sin verificar. `True` si se envió el enlace.

    Si la dirección ya es de otra cuenta no se le envía nada (FR-023) y la respuesta HTTP es la
    misma. El aviso a la dirección actual solo sale si estaba verificada: si no, puede ser una
    dirección mal escrita de otra persona.
    """
    nuevo = validar_correo(correo_nuevo, "correo nuevo")
    if nuevo == cuenta.correo:
        raise DatoInvalido(CORREO_IGUAL)
    _comprobar_password(cuenta, password, CLAVE_INCORRECTA)
    ocupado = db.scalar(select(Cuenta.id).where(Cuenta.correo == nuevo)) is not None
    if cuenta.correo_verificado_en is not None:
        correo.encolar(
            db,
            cuenta.correo,
            "aviso_cambio_correo",
            {
                "nombre": cuenta.nombre,
                "fecha": a_iso(_ahora()),
                "correo_nuevo": nuevo,
                "recuperar": enlace(s, "recuperar"),
                "area": enlace(s, ""),
            },
            cuenta_id=cuenta.id,
        )
    if ocupado:
        return False
    token, expira = emitir_token(db, cuenta, "cambiar_correo", dato=nuevo)
    correo.encolar(
        db,
        nuevo,
        "cambiar_correo",
        {
            "nombre": "",  # esta dirección todavía no es de nadie
            "enlace": enlace(s, "verificacion", token),
            "caduca": a_iso(expira),
            "area": enlace(s, ""),
        },
        cuenta_id=cuenta.id,
    )
    return True


def _confirmar_cambio_correo(db: Session, cuenta: Cuenta, nuevo: str) -> None:
    """Sustituye el correo si sigue libre (FR-022); un alta simultánea la para el índice único."""
    otra = db.scalar(select(Cuenta.id).where(Cuenta.correo == nuevo, Cuenta.id != cuenta.id))
    if otra is not None or not nuevo:
        raise CorreoOcupado()
    try:
        with db.begin_nested():
            cuenta.correo = nuevo
            cuenta.correo_verificado_en = _ahora()
            db.flush()
    except IntegrityError:
        raise CorreoOcupado() from None
    anular_enlaces(db, cuenta.id)
    # Sin direcciones en la auditoría: la ficha de la cuenta ya muestra el correo actual.
    auditoria.registrar(db, "cuenta", cuenta.id, "cuenta.correo_cambiado", "cuenta", cuenta.id)


def cambiar_password(
    db: Session, s: Settings, cuenta: Cuenta, sesion_id: int, actual: str, nueva: str
) -> None:
    """Cambia la contraseña (R11): revoca las demás sesiones y conserva la actual."""
    _comprobar_password(cuenta, actual, ACTUAL_INCORRECTA)
    validar_password_corredor(nueva, cuenta.correo)
    ahora = _ahora()
    cuenta.hash_password = hash_password(nueva)
    cuenta.password_cambiada_en = ahora
    sesiones_cuenta.revocar_todas(db, cuenta.id, excepto=sesion_id)
    anular_enlaces(db, cuenta.id)
    auditoria.registrar(db, "cuenta", cuenta.id, "cuenta.password_cambiada", "cuenta", cuenta.id)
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


# ── Baja (US9, R12, decisión P21) ─────────────────────────────────────────────────────────

DOMINIO_BAJA = "baja.invalid"
MOTIVO_BAJA_MAX = 500


def correo_de_baja(cuenta_id: int) -> str:
    """Dirección anonimizada, única y en minúsculas. `.invalid` no recibe correo (RFC 2606)."""
    return f"baja-{cuenta_id}-{secrets.token_hex(8)}@{DOMINIO_BAJA}"


def comprobar_baja(cuenta: Cuenta, password: str, motivo: str | None) -> str:
    """La contraseña y el motivo de una baja, sin cambiar nada. Devuelve el motivo limpio.

    Va aparte porque, entre comprobarla y hacerla, se cancelan en Stripe los cargos futuros
    (feature 016, FR-037).
    """
    _comprobar_password(cuenta, password, CLAVE_INCORRECTA)
    motivo_n = (motivo or "").strip()
    if len(motivo_n) > MOTIVO_BAJA_MAX:
        raise DatoInvalido(revisa("motivo"))
    return motivo_n


def dar_de_baja(db: Session, cuenta: Cuenta, password: str, motivo: str | None = None) -> None:
    """Baja inmediata con la contraseña (P21), también sin verificar (BASE_COMUN §2).

    La fila se conserva anonimizada: sin nombre, apellidos, teléfono ni tallas, con una dirección
    que no existe y una contraseña que nunca verifica. Se revocan sus sesiones, se borran sus
    enlaces y la cola deja de enviarle nada y olvida su dirección (FR-026). El correo original
    queda libre para una cuenta nueva e independiente.

    Feature 014 · US4 (FR-047, research R8 y R13): si la cuenta es de un socio, su carnet vigente
    se revoca en la misma transacción (`carnet.revocado`, causa `baja`). El número y las
    anualidades se conservan.

    Feature 019 (FR-046): se borran sus solicitudes y vinculaciones del Pasaporte, que la unen a un
    nombre publicado. La clasificación no cambia y sus filas quedan libres.

    Feature 020 (FR-050): termina su designación de organizador, libera sus plazas en quedadas
    próximas y deja de constar como responsable de las que organizó.

    Feature 022 (FR-046): se anulan sus regalos sin entregar de campañas sin cerrar.

    Feature 025 (FR-031): tampoco quedan los motivos que la administración escribió sobre ella ni
    los nombres de sus archivos. De lo que escribe solo se conserva el motivo de la baja, que es
    opcional: el formulario avisa de que se guarda sin su nombre.
    """
    motivo_n = comprobar_baja(cuenta, password, motivo)
    _aplicar_baja(db, cuenta, ("cuenta", cuenta.id), motivo_n or None)


def repetir_baja(db: Session, cuenta: Cuenta, causa: str) -> None:
    """Quien ya se dio de baja vuelve a estarlo al restaurar una copia anterior (025, R14)."""
    _aplicar_baja(db, cuenta, ("sistema", None), None, causa=causa)


def _aplicar_baja(
    db: Session,
    cuenta: Cuenta,
    actor: tuple[str, int | None],
    motivo: str | None,
    **datos: Any,
) -> None:
    # Importación local, como en `_revocar_carnet_por_baja`: `vinculos` usa `membresia`.
    from app.services import huella, pedidos, quedadas, vinculos

    ahora = _ahora()
    anonimo = correo_de_baja(cuenta.id)
    cuenta.estado = "baja"
    cuenta.baja_en = ahora
    cuenta.correo = anonimo
    cuenta.hash_password = HASH_BAJA
    cuenta.nombre = ""
    cuenta.apellidos = ""
    cuenta.telefono = None
    cuenta.talla_camiseta = None
    cuenta.talla_sudadera = None
    cuenta.motivo_suspension = None
    # Consentimientos retirados, con la fecha en que dejan de valer.
    cuenta.acepta_comunicaciones = False
    cuenta.acepta_comunicaciones_en = ahora
    cuenta.visible_en_listados = False
    cuenta.visible_en_listados_en = ahora
    cuenta.version += 1
    sesiones_cuenta.revocar_todas(db, cuenta.id)
    db.execute(delete(TokenCuenta).where(TokenCuenta.cuenta_id == cuenta.id))
    correo.cancelar_de_cuenta(db, cuenta.id, anonimo)
    huella.vaciar(db, cuenta.id)
    auditoria.registrar(db, *actor, "cuenta.baja", "cuenta", cuenta.id, motivo=motivo, datos=datos)
    _revocar_carnet_por_baja(db, cuenta.id, ahora)
    vinculos.borrar_de_cuenta(db, cuenta.id)
    quedadas.por_baja(db, cuenta.id, ahora)
    pedidos.por_baja(db, cuenta.id, ahora)


def _revocar_carnet_por_baja(db: Session, cuenta_id: int, ahora: datetime) -> None:
    """Revoca el carnet vigente del socio de la cuenta, si lo hay (feature 014, US4)."""
    # Importación local: `membresia` y `carnets` importan este módulo para el alta (R3).
    from app.services import carnets, membresia

    socio = membresia.socio_de_cuenta(db, cuenta_id, bloquear=True)
    if socio is None:
        return
    carnet_id = carnets.revocar_de_socio(db, socio.id, ahora)
    if carnet_id is not None:
        auditoria.registrar(
            db,
            "cuenta",
            cuenta_id,
            "carnet.revocado",
            "socio",
            socio.id,
            datos={"carnet": carnet_id, "causa": "baja"},
        )


# ── Panel de administración (US8, R17) ────────────────────────────────────────────────────

CUENTA_NO_EXISTE = "La cuenta no existe."
YA_SUSPENDIDA = "La cuenta ya está suspendida."
YA_ACTIVA = "La cuenta ya está activa."
DADA_DE_BAJA = "La cuenta está dada de baja."
YA_VERIFICADA = "La cuenta ya ha confirmado su correo."
NO_ACTIVA = "La cuenta no está activa."
MOTIVO_MIN = 3
MOTIVO_MAX = 500
BUSQUEDA_MAX = 100
ESTADOS = ("activa", "suspendida", "baja")


def _texto_busqueda():
    """La misma expresión que el índice `ix_cuentas_busqueda` (pg_trgm), para que lo use."""
    return func.lower(Cuenta.nombre + " " + Cuenta.apellidos + " " + Cuenta.correo)


def listar_cuentas(
    db: Session,
    *,
    q: str | None = None,
    estado: str | None = None,
    verificada: bool | None = None,
    limite: int = 25,
    desplazamiento: int = 0,
) -> tuple[list[Cuenta], int]:
    """Página de cuentas, de la más reciente a la más antigua, y el total con los filtros."""
    condiciones = []
    texto = (q or "").strip().lower()[:BUSQUEDA_MAX]
    if texto:
        # `%`, `_` y `\` se buscan como texto, no como comodines.
        escapado = texto.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        condiciones.append(_texto_busqueda().like(f"%{escapado}%", escape="\\"))
    if estado:
        condiciones.append(Cuenta.estado == estado)
    if verificada is not None:
        condiciones.append(
            Cuenta.correo_verificado_en.is_not(None)
            if verificada
            else Cuenta.correo_verificado_en.is_(None)
        )
    total = db.scalar(select(func.count()).select_from(Cuenta).where(*condiciones)) or 0
    filas = db.scalars(
        select(Cuenta)
        .where(*condiciones)
        .order_by(Cuenta.creado_en.desc(), Cuenta.id.desc())
        .limit(limite)
        .offset(desplazamiento)
    ).all()
    return list(filas), total


def obtener_cuenta(db: Session, cuenta_id: int, bloquear: bool = False) -> Cuenta:
    consulta = select(Cuenta).where(Cuenta.id == cuenta_id)
    if bloquear:
        # Relee la fila aunque ya esté en la sesión: puede haber cambiado antes del bloqueo.
        consulta = consulta.with_for_update().execution_options(populate_existing=True)
    cuenta = db.scalar(consulta)
    if cuenta is None:
        raise NoEncontrado(CUENTA_NO_EXISTE)
    return cuenta


def validar_motivo(valor: str) -> str:
    motivo = (valor or "").strip()
    if not MOTIVO_MIN <= len(motivo) <= MOTIVO_MAX:
        raise DatoInvalido(revisa("motivo"))
    return motivo


def _accion_panel(db: Session, cuenta_id: int, motivo: str, version: int) -> tuple[Cuenta, str]:
    """Bloquea la fila, valida el motivo y comprueba la versión leída (409 si cambió)."""
    motivo = validar_motivo(motivo)
    cuenta = obtener_cuenta(db, cuenta_id, bloquear=True)
    if cuenta.version != version:
        raise Conflicto()
    if cuenta.estado == "baja":
        raise Conflicto(DADA_DE_BAJA)
    return cuenta, motivo


def suspender(db: Session, cuenta_id: int, admin_id: int, motivo: str, version: int) -> Cuenta:
    """Suspende con motivo y cierra todas las sesiones: la siguiente petición del corredor → 401.

    Desactiva también su renovación automática (feature 016, FR-034).
    """
    cuenta, motivo = _accion_panel(db, cuenta_id, motivo, version)
    if cuenta.estado == "suspendida":
        raise Conflicto(YA_SUSPENDIDA)
    _aplicar_suspension(db, cuenta, ("administrador", admin_id), motivo)
    return cuenta


def repetir_suspension(db: Session, cuenta: Cuenta, motivo: str | None, causa: str) -> int:
    """Quien ya estaba suspendido vuelve a estarlo al restaurar una copia anterior (025, R14)."""
    if cuenta.estado == "suspendida":
        return 0
    _aplicar_suspension(db, cuenta, ("sistema", None), motivo, causa=causa)
    return 1


def _aplicar_suspension(
    db: Session, cuenta: Cuenta, actor: tuple[str, int | None], motivo: str | None, **datos: Any
) -> None:
    from app.services import renovacion  # importa este módulo

    cuenta.estado = "suspendida"
    cuenta.suspendida_en = _ahora()
    cuenta.motivo_suspension = motivo
    cuenta.version += 1
    sesiones_cuenta.revocar_todas(db, cuenta.id)
    anular_enlaces(db, cuenta.id)
    auditoria.registrar(
        db, *actor, "cuenta.suspendida", "cuenta", cuenta.id, motivo=motivo, datos=datos
    )
    db.flush()
    renovacion.desactivar_por_sistema(db, cuenta.id, "cuenta_suspendida")


def reactivar(db: Session, cuenta_id: int, admin_id: int, motivo: str, version: int) -> Cuenta:
    cuenta, motivo = _accion_panel(db, cuenta_id, motivo, version)
    if cuenta.estado == "activa":
        raise Conflicto(YA_ACTIVA)
    cuenta.estado = "activa"
    cuenta.suspendida_en = None
    cuenta.motivo_suspension = None
    cuenta.version += 1
    auditoria.registrar(
        db, "administrador", admin_id, "cuenta.reactivada", "cuenta", cuenta.id, motivo=motivo
    )
    return cuenta


def reenviar_desde_panel(db: Session, s: Settings, cuenta_id: int, admin_id: int) -> None:
    """Reenvía la verificación a una cuenta activa sin verificar; si no, 409 con el motivo."""
    cuenta = obtener_cuenta(db, cuenta_id, bloquear=True)
    if cuenta.estado != "activa":
        raise Conflicto(NO_ACTIVA)
    if cuenta.invitacion_pendiente:
        raise Conflicto(INVITACION_PENDIENTE)
    if cuenta.verificada:
        raise Conflicto(YA_VERIFICADA)
    reenviar_verificacion(db, s, cuenta)
    auditoria.registrar(
        db, "administrador", admin_id, "cuenta.verificacion_reenviada", "cuenta", cuenta.id
    )


def contar_cuentas(db: Session) -> dict[str, int]:
    """Cuentas por estado, el total y las verificadas, para el resumen del área."""
    por_estado = dict(db.execute(select(Cuenta.estado, func.count()).group_by(Cuenta.estado)).all())
    verificadas = (
        db.scalar(
            select(func.count())
            .select_from(Cuenta)
            .where(Cuenta.correo_verificado_en.is_not(None), Cuenta.estado != "baja")
        )
        or 0
    )
    cuentas = {"activas": 0, "suspendidas": 0, "bajas": 0}
    for estado, n in por_estado.items():
        cuentas[{"activa": "activas", "suspendida": "suspendidas", "baja": "bajas"}[estado]] = n
    return {"total": sum(por_estado.values()), "verificadas": verificadas, **cuentas}
