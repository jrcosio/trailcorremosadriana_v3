# Data Model: Feature 013 · Cuentas de corredor

Migración `backend/alembic/versions/0011_area_cuentas.py` sobre `0010_reglamento_contacto`.
Es **solo aditiva**: no toca ninguna tabla existente. El `downgrade` es completo y borra las
seis tablas nuevas. La extensión `pg_trgm` no se borra: puede usarla otra base y no estorba.

Convenciones (BASE_COMUN §6):

- claves `Identity()`, `BigInteger` en las tablas que crecen;
- nombres de restricciones con la convención de `models/base.py`;
- fechas `DateTime(timezone=True)` en columnas `*_en`;
- `version` entera con `server_default="1"`.

Modelos: `models/cuentas.py` (`Cuenta`, `SesionCuenta`, `TokenCuenta`), `models/correo.py`
(`Correo`, `Proceso`) y `models/auditoria.py` (`Auditoria`), registrados en
`models/__init__.py`.

## `cuentas`

| Columna | Tipo | Nulo | Por defecto | Notas |
|---|---|---|---|---|
| `id` | Integer, Identity | no | — | PK |
| `correo` | String(254) | no | — | Único. `CHECK (correo = lower(correo))` y `CHECK (correo = btrim(correo))` |
| `correo_verificado_en` | DateTime tz | sí | — | Nulo = sin verificar |
| `hash_password` | String(255) | no | — | Argon2id; `'!'` tras la baja (nunca verifica) |
| `nombre` | String(80) | no | — | Vacío solo con `estado='baja'` |
| `apellidos` | String(120) | no | — | Vacío solo con `estado='baja'` |
| `telefono` | String(25) | sí | — | Formato laxo (R9) |
| `talla_camiseta` | String(3) | sí | — | `CHECK IN ('XS','S','M','L','XL','XXL')` |
| `talla_sudadera` | String(3) | sí | — | Ídem |
| `acepta_comunicaciones` | Boolean | no | `false` | |
| `acepta_comunicaciones_en` | DateTime tz | sí | — | Fecha del último cambio |
| `visible_en_listados` | Boolean | no | `false` | |
| `visible_en_listados_en` | DateTime tz | sí | — | Fecha del último cambio |
| `condiciones_version` | String(40) | no | — | `'pendiente'` sin textos aprobados (FR-005) |
| `condiciones_aceptadas_en` | DateTime tz | no | `now()` | |
| `estado` | String(12) | no | `'activa'` | `CHECK IN ('activa','suspendida','baja')` |
| `suspendida_en` | DateTime tz | sí | — | |
| `motivo_suspension` | String(500) | sí | — | |
| `baja_en` | DateTime tz | sí | — | |
| `password_cambiada_en` | DateTime tz | no | `now()` | |
| `ultimo_acceso_en` | DateTime tz | sí | — | |
| `version` | Integer | no | `1` | Concurrencia (perfil y acciones del panel) |
| `creado_en` | DateTime tz | no | `now()` | |
| `actualizado_en` | DateTime tz | no | `now()` | `onupdate` |

Restricciones adicionales:

- `CHECK (estado = 'baja' OR (length(btrim(nombre)) > 0 AND length(btrim(apellidos)) > 0))`;
- `CHECK (estado <> 'suspendida' OR suspendida_en IS NOT NULL)`.

Índices:

- único en `correo`;
- `ix_cuentas_creado_en` para el orden de la lista;
- GIN `pg_trgm`: `ix_cuentas_busqueda` sobre
  `lower(nombre || ' ' || apellidos || ' ' || correo) gin_trgm_ops`.

Transiciones de `estado`:

```text
activa ──suspender (admin, motivo)──▶ suspendida ──reactivar (admin, motivo)──▶ activa
activa | suspendida ──baja (la cuenta, contraseña)──▶ baja   (final, sin vuelta)
```

La verificación es independiente del estado: `correo_verificado_en` pasa de nulo a una fecha al
confirmar un enlace `verificar_correo`, `cambiar_correo` o `restablecer`, y nunca vuelve a nulo.

## `sesiones_cuenta`

| Columna | Tipo | Nulo | Notas |
|---|---|---|---|
| `id` | BigInteger, Identity | no | PK |
| `cuenta_id` | Integer | no | FK `cuentas.id` `ON DELETE CASCADE`, índice |
| `token_hash` | String(64) | no | Único (SHA-256 del token) |
| `csrf_hash` | String(64) | no | |
| `creada_en` | DateTime tz | no | `now()` |
| `expira_en` | DateTime tz | no | Índice; `creada_en + 30 días` (P19) |
| `revocada_en` | DateTime tz | sí | |
| `ultimo_uso_en` | DateTime tz | no | `now()`; se actualiza como mucho cada 5 min |

Una sesión es válida si no está revocada, no ha caducado y su cuenta está `activa`. Se borran
las caducadas o revocadas de hace más de 7 días cada vez que alguien entra.

## `tokens_cuenta`

| Columna | Tipo | Nulo | Notas |
|---|---|---|---|
| `id` | BigInteger, Identity | no | PK |
| `cuenta_id` | Integer | no | FK `cuentas.id` `ON DELETE CASCADE` |
| `proposito` | String(20) | no | `CHECK IN ('verificar_correo','restablecer','cambiar_correo')` |
| `token_hash` | String(64) | no | Único |
| `dato` | String(254) | sí | Correo nuevo (`cambiar_correo`); `CHECK (proposito <> 'cambiar_correo' OR dato IS NOT NULL)` |
| `expira_en` | DateTime tz | no | 48 h, 1 h y 24 h según el propósito |
| `usado_en` | DateTime tz | sí | |
| `creado_en` | DateTime tz | no | `now()` |

Índice `(cuenta_id, proposito)`. Al emitir un token se borran los **no usados** del mismo
propósito y la misma cuenta, y los caducados de hace más de 7 días.

## `correos`

| Columna | Tipo | Nulo | Notas |
|---|---|---|---|
| `id` | BigInteger, Identity | no | PK |
| `cuenta_id` | Integer | sí | FK `cuentas.id` `ON DELETE SET NULL`, índice |
| `destinatario` | String(254) | no | |
| `plantilla` | String(40) | no | Nombre del registro de plantillas |
| `datos` | JSONB | no | `'{}'`; vaciado tras enviar, fallar o cancelar |
| `clave_unica` | String(120) | sí | Única (evita duplicados de negocio; nulo permitido varias veces) |
| `estado` | String(10) | no | `'pendiente'`; `CHECK IN ('pendiente','enviando','enviado','fallido','cancelado')` |
| `intentos` | Integer | no | `0`; `CHECK (intentos >= 0)` |
| `disponible_en` | DateTime tz | no | `now()` |
| `reclamado_hasta` | DateTime tz | sí | Plazo de posesión del `worker` (5 min) |
| `enviado_en` | DateTime tz | sí | |
| `ultimo_error` | String(500) | sí | Sin secretos |
| `creado_en` | DateTime tz | no | `now()` |

Índices:

- parcial `ix_correos_pendientes` en `(disponible_en) WHERE estado = 'pendiente'`;
- parcial `ix_correos_enviando` en `(reclamado_hasta) WHERE estado = 'enviando'`.

Estados:

```text
pendiente ──reclamar──▶ enviando ──éxito──▶ enviado
     ▲                     │
     └──error temporal─────┤ (intentos < 6; disponible_en = ahora + espera)
                           └──6 intentos o error permanente──▶ fallido
enviando con reclamado_hasta vencido ──reclamar──▶ enviando (recuperación tras una caída)
pendiente | enviando ──baja de la cuenta──▶ cancelado
```

`cancelado` amplía los estados de la ficha §6 por la baja (R12). No figura en BASE_COMUN §3, que
no fija estados para la cola.

## `procesos`

| Columna | Tipo | Nulo | Notas |
|---|---|---|---|
| `nombre` | String(40) | no | PK (`correos`; la 017 añade las suyas) |
| `ultimo_intento_en` | DateTime tz | sí | |
| `ultimo_exito_en` | DateTime tz | sí | Última vuelta sin errores de transporte |
| `ultimo_error` | String(500) | sí | |
| `detalle` | JSONB | no | `'{}'`; `ultimo_envio_en`, `enviados` y `fallidos` |

## `auditoria`

| Columna | Tipo | Nulo | Notas |
|---|---|---|---|
| `id` | BigInteger, Identity | no | PK |
| `creado_en` | DateTime tz | no | `now()`, índice |
| `actor_tipo` | String(15) | no | `CHECK IN ('administrador','cuenta','sistema')` |
| `actor_id` | Integer | sí | Sin FK: el historial sobrevive a cualquier cambio del actor |
| `accion` | String(60) | no | Por ejemplo, `cuenta.suspendida` |
| `entidad` | String(40) | no | Por ejemplo, `cuenta` |
| `entidad_id` | String(40) | no | |
| `motivo` | String(500) | sí | |
| `datos` | JSONB | no | `'{}'`; mínimos, sin secretos ni correos |

Índice `(entidad, entidad_id)`. No se edita ni se borra desde la aplicación.

## Validación (servicio y esquemas)

| Campo | Regla | Mensaje |
|---|---|---|
| `nombre` | 1–80 tras recortar | «Revisa el campo «nombre».» |
| `apellidos` | 1–120 tras recortar | «Revisa el campo «apellidos».» |
| `correo` | Normalizado, de 3 a 254 caracteres, `local@dominio.tld` sin espacios | «Revisa el campo «correo».» |
| `password` | 10–128 y distinta del correo, sin distinguir mayúsculas (P20) | «La contraseña debe tener al menos 10 caracteres.» / «…no puede superar 128…» / «…no puede ser igual al correo.» |
| `acepta_condiciones` | `true` | «Debes aceptar las condiciones del área.» |
| `telefono` | Vacío o `^[0-9+()\-\s.]{6,25}$` con ≥ 6 cifras | «Revisa el campo «teléfono».» |
| `talla_*` | `XS`, `S`, `M`, `L`, `XL`, `XXL` o nulo | «Revisa el campo «talla de camiseta».» |
| `motivo` (panel) | 3–500 tras recortar | «Revisa el campo «motivo».» |
| `version` | Entero ≥ 1 | 409 si no coincide |
