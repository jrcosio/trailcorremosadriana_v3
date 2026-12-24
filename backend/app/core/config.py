"""Configuración de la API a partir de variables de entorno (ver `.env.example`)."""

from functools import lru_cache
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Clave del carnet solo para desarrollo y pruebas (feature 014, research R21). Fuera de
# producción, si `CARNET_SECRETO` está vacía, los tokens del carnet se derivan de esta constante,
# que está en el repositorio y por eso nunca vale en producción.
SECRETO_CARNET_DESARROLLO = "desarrollo-carnet-no-usar-en-produccion-014"
CARNET_SECRETO_MIN = 32

# Feature 015 (research R3): prefijos que deben tener las credenciales de Stripe en producción.
# La clave puede ser secreta (`sk_`) o restringida (`rk_`, la recomendada en docs/operacion.md).
PREFIJOS_CLAVE_STRIPE = ("sk_", "rk_")
PREFIJOS_CLAVE_STRIPE_REAL = ("sk_live_", "rk_live_")
PREFIJO_SECRETO_AVISOS = "whsec_"


def normalizar_origen(valor: str) -> str:
    """`Esquema://host[:puerto]` en minúsculas, host en *punycode* y sin barra final.

    Los navegadores envían el origen de un dominio con «ñ» en *punycode*
    (`https://xn--trailpeasagra-okb.com`); así coincide aunque la configuración lo escriba con «ñ»
    (feature 012). Vacío si no es válido.
    """
    try:
        partes = urlsplit(valor.strip())
        if partes.scheme not in ("http", "https") or not partes.hostname:
            return ""
        host = partes.hostname.encode("idna").decode("ascii")
        puerto = f":{partes.port}" if partes.port else ""
    except (UnicodeError, ValueError):
        return ""
    return f"{partes.scheme.lower()}://{host}{puerto}"


class Settings(BaseSettings):
    # `hide_input_in_errors`: un error de configuración no imprime valores (contraseñas, claves).
    model_config = SettingsConfigDict(env_file=None, extra="ignore", hide_input_in_errors=True)

    database_url: str = "postgresql+psycopg://trail:trail_dev@db:5432/trail"
    public_origin: str = "http://localhost:8080"
    entorno: Literal["desarrollo", "produccion"] = "desarrollo"
    log_level: Literal["debug", "info", "warning", "error"] = "info"
    # Tiempo máximo de conexión a PostgreSQL (segundos); acota /api/ready con la base caída.
    db_connect_timeout: int = 3

    # Administración (feature 002)
    session_hours: int = 8
    cookie_secure: bool = True
    origenes_permitidos: str = ""
    login_max_intentos: int = 8
    login_ventana_minutos: int = 15

    # Archivos (feature 003)
    almacenamiento: Literal["local", "s3"] = "local"
    media_dir: str = "/data/media"
    upload_max_bytes: int = 10_000_000
    s3_endpoint_url: str = ""
    s3_bucket: str = ""
    s3_region: str = "auto"
    s3_access_key_id: str = ""
    s3_secret_access_key: str = ""
    s3_crear_bucket: bool = False

    # Área Peñasagra (feature 013, BASE_COMUN §9). Apagada por defecto: en producción solo se
    # enciende cuando la asociación apruebe su apertura (FR-047).
    area_activa: Literal["si", "no"] = "no"
    area_sesion_dias: int = 30  # caducidad absoluta, sin renovación (decisión P19)
    area_acceso_max_intentos: int = 8
    area_registro_max: int = 10
    area_envios_max: int = 5
    # Correo transaccional (research R14): `ninguno` deja la cola pendiente sin enviar.
    correo_transporte: Literal["smtp", "memoria", "ninguno"] = "ninguno"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_usuario: str = ""
    smtp_password: str = ""
    smtp_seguridad: Literal["starttls", "ssl", "ninguna"] = "starttls"
    correo_remitente: str = ""
    # Feature 024 (FR-024): correos por minuto. Cuentan todos, pero solo esperan los de los envíos
    # masivos. Es el límite del proveedor, o menos.
    correo_max_por_minuto: int = Field(default=30, ge=1, le=600)
    # Versión de las condiciones del área aprobadas por la asociación; vacía = «pendiente» (FR-005).
    condiciones_version: str = ""
    # Feature 014 (research R8 y R21): clave con la que se derivan los códigos de los carnets.
    # Cambiarla deja sin valor al instante todos los QR emitidos; solo ante un compromiso.
    carnet_secreto: str = ""
    # Feature 015 (research R3, FR-047): pagos en línea con Stripe. Apagados por defecto. Las
    # credenciales son `SecretStr` para que nunca se impriman en un `repr`, una traza o un
    # registro (FR-053). Sin ellas el alta en línea queda indisponible, sin errores.
    pagos_activos: Literal["si", "no"] = "no"
    stripe_secret_key: SecretStr = SecretStr("")
    stripe_webhook_secret: SecretStr = SecretStr("")

    @model_validator(mode="after")
    def _area_en_produccion(self) -> "Settings":
        """En producción, el área no se enciende sin correo, condiciones ni clave del carnet.

        Feature 013 (FR-047, research R3) y 014 (FR-051, research R21).
        """
        if self.entorno == "produccion" and self.area_encendida:
            faltan = []
            if self.correo_transporte != "smtp" or not self.smtp_host:
                faltan.append("CORREO_TRANSPORTE=smtp y SMTP_HOST")
            if not self.correo_remitente:
                faltan.append("CORREO_REMITENTE")
            if not self.condiciones_version:
                faltan.append("CONDICIONES_VERSION")
            if len(self.carnet_secreto) < CARNET_SECRETO_MIN:
                # Feature 014 (FR-051): sin ella no se pueden emitir ni verificar carnets.
                faltan.append(f"CARNET_SECRETO de {CARNET_SECRETO_MIN} caracteres o más")
            if self.pagos_activos == "si":
                # Feature 015 (FR-051): el mensaje nombra solo las variables, nunca sus valores.
                if not self.stripe_secret_key.get_secret_value().startswith(PREFIJOS_CLAVE_STRIPE):
                    faltan.append("STRIPE_SECRET_KEY (clave secreta o restringida: sk_… o rk_…)")
                if not self.stripe_webhook_secret.get_secret_value().startswith(
                    PREFIJO_SECRETO_AVISOS
                ):
                    faltan.append("STRIPE_WEBHOOK_SECRET (whsec_…)")
            if faltan:
                raise ValueError(
                    "Con AREA_ACTIVA=si en producción hace falta configurar: "
                    + ", ".join(faltan)
                    + "."
                )
        return self

    @property
    def es_desarrollo(self) -> bool:
        return self.entorno == "desarrollo"

    @property
    def area_encendida(self) -> bool:
        return self.area_activa == "si"

    @property
    def secreto_carnet(self) -> str:
        """La clave configurada o, solo fuera de producción, la de desarrollo (research R21)."""
        if self.carnet_secreto:
            return self.carnet_secreto
        if self.entorno == "produccion":
            # El validador ya impide arrancar así con el área encendida; con ella apagada no se
            # emite ni se verifica ningún carnet, pero nunca se usa la constante del repositorio.
            raise RuntimeError("Falta CARNET_SECRETO.")
        return SECRETO_CARNET_DESARROLLO

    # --- Feature 015 (research R3): estado de los pagos en línea --------------------------------

    @property
    def pagos_configurados(self) -> bool:
        """Hay clave de Stripe y secreto de los avisos (sin comprobar que sean válidos)."""
        return bool(
            self.stripe_secret_key.get_secret_value()
            and self.stripe_webhook_secret.get_secret_value()
        )

    @property
    def pagos_disponibles(self) -> bool:
        """Se pueden iniciar pagos nuevos: área encendida, pagos activados y credenciales."""
        return self.area_encendida and self.pagos_activos == "si" and self.pagos_configurados

    @property
    def stripe_modo_real(self) -> bool:
        """La clave es del modo real de Stripe (`sk_live_`/`rk_live_`); si no, modo de pruebas."""
        return self.stripe_secret_key.get_secret_value().startswith(PREFIJOS_CLAVE_STRIPE_REAL)

    @property
    def estado_pagos(self) -> str:
        """`desactivados`, `sin_configurar`, `activos_pruebas` o `activos_reales` (FR-050)."""
        if self.pagos_activos != "si":
            return "desactivados"
        if not self.pagos_configurados:
            return "sin_configurar"
        return "activos_reales" if self.stripe_modo_real else "activos_pruebas"

    @property
    def origen_publico(self) -> str:
        """`PUBLIC_ORIGIN` normalizado (*punycode*), para URL absolutas y canónicas."""
        return normalizar_origen(self.public_origin) or self.public_origin.rstrip("/")

    @property
    def origenes_validos(self) -> frozenset[str]:
        candidatos = [self.public_origin, *self.origenes_permitidos.split(",")]
        return frozenset(o for o in map(normalizar_origen, candidatos) if o)


@lru_cache
def get_settings() -> Settings:
    return Settings()
