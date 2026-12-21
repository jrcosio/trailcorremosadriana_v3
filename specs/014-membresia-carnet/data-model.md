# Data Model: Feature 014 · Planes, anualidades, carnet y verificador

Migración `backend/alembic/versions/0012_membresia.py` sobre `0011_area_cuentas`. Crea cinco
tablas y la extensión `btree_gist`, y amplía dos tablas de la 013 sin modificar datos:

- `tokens_cuenta`: el CHECK de propósito admite `invitacion`;
- `cuentas`: dos columnas nuevas y las condiciones pasan a admitir nulo (R12).

El `downgrade` es completo:

- borra las cinco tablas y las columnas nuevas;
- restaura el CHECK de propósito, tras borrar los tokens `invitacion`;
- restaura `NOT NULL` en las condiciones, tras suspender las invitaciones pendientes (R12).

`btree_gist` no se borra.

Convenciones (BASE_COMUN §6):

- claves `Identity()`;
- nombres de restricciones con la convención de `models/base.py` (`ck_<tabla>_<nombre>`,
  `uq_<tabla>_<columna>`, `fk_…`);
- fechas `DateTime(timezone=True)` en columnas `*_en`, instantes UTC;
- dinero en `importe_centimos` entero con `moneda`;
- `version` entera con `server_default="1"`.

Modelos: `models/membresia.py` (`PlanSocio`, `Socio`, `Anualidad`, `Carnet`, `Contador`),
registrados en `models/__init__.py`. Las columnas nuevas de la cuenta, en `models/cuentas.py`.

## `planes_socio`

| Columna | Tipo | Nulo | Por defecto | Notas |
|---|---|---|---|---|
| `id` | Integer, Identity | no | — | PK |
| `codigo` | String(20) | no | — | Único. `CHECK IN ('base','colaborador')` |
| `nombre` | String(60) | no | — | `CHECK (length(btrim(nombre)) > 0)` |
| `descripcion` | String(1000) | no | `''` | |
| `importe_centimos` | Integer | sí | — | Nulo = «Importe pendiente de aprobación». `CHECK (importe_centimos IS NULL OR importe_centimos > 0)` |
| `moneda` | String(3) | no | `'EUR'` | `CHECK (moneda = 'EUR')` |
| `visible` | Boolean | no | `true` | |
| `renovacion_manual` | Boolean | no | `true` | Disponibilidad |
| `renovacion_automatica` | Boolean | no | `false` | Disponibilidad; no editable hasta la 016 |
| `stripe_price_unico` | String(100) | sí | — | Lo usa la 015; no editable en la 014 |
| `stripe_price_recurrente` | String(100) | sí | — | Lo usa la 016; no editable en la 014 |
| `version` | Integer | no | `1` | Concurrencia del editor |
| `creado_en` | DateTime tz | no | `now()` | |
| `actualizado_en` | DateTime tz | no | `now()` | `onupdate` |

**Siembra** (en la migración):

| `codigo` | `nombre` | `descripcion` | `importe_centimos` | `visible` | `renovacion_manual` | `renovacion_automatica` |
|---|---|---|---|---|---|---|
| `base` | Base | `''` | nulo | sí | sí | no |
| `colaborador` | Colaborador | `''` | nulo | sí | sí | no |

No hay alta ni borrado de planes (FR-037). Cambiar el importe no toca las anualidades (FR-039).

## `socios`

| Columna | Tipo | Nulo | Por defecto | Notas |
|---|---|---|---|---|
| `id` | Integer, Identity | no | — | PK |
| `cuenta_id` | Integer | no | — | FK `cuentas.id` `ON DELETE RESTRICT`, **única** |
| `numero` | Integer | no | — | **Único**, `CHECK (numero > 0)`. Nunca se actualiza (P16) |
| `plan_id` | Integer | no | — | FK `planes_socio.id` `RESTRICT`. Modalidad de la última anualidad concedida (para renovar) |
| `renovacion` | String(10) | no | `'manual'` | `CHECK IN ('manual','automatica')`; la 016 la cambia |
| `suspendido_en` | DateTime tz | sí | — | Suspensión de la **membresía** |
| `motivo_suspension` | String(500) | sí | — | |
| `version` | Integer | no | `1` | Suspender y reactivar |
| `creado_en` | DateTime tz | no | `now()` | Alta inicial (primera anualidad) |
| `actualizado_en` | DateTime tz | no | `now()` | `onupdate` |

Restricciones adicionales:

- `CHECK ((suspendido_en IS NULL) = (motivo_suspension IS NULL))`.

Índices: únicos en `cuenta_id` y `numero`; `ix_socios_creado_en` para los filtros de alta.

Un socio nunca se borra (`RESTRICT` desde la cuenta, que tampoco se borra: la baja la
anonimiza). La 016 añadirá los campos de suscripción.

Transiciones de la suspensión de la membresía (independientes de la cuenta):

```text
no suspendido ──suspender (admin, motivo, version)──▶ suspendido
suspendido ──reactivar (admin, motivo, version)──▶ no suspendido
```

## `anualidades`

| Columna | Tipo | Nulo | Por defecto | Notas |
|---|---|---|---|---|
| `id` | Integer, Identity | no | — | PK |
| `socio_id` | Integer | no | — | FK `socios.id` `RESTRICT`, índice |
| `plan_id` | Integer | no | — | FK `planes_socio.id` `RESTRICT` |
| `inicio` | DateTime tz | no | — | |
| `fin` | DateTime tz | no | — | `inicio + 12 meses` (R2). `CHECK (fin > inicio)` |
| `origen` | String(10) | no | — | `CHECK IN ('stripe','manual','cortesia')` |
| `medio` | String(15) | sí | — | `CHECK IN ('efectivo','bizum','transferencia')` |
| `importe_centimos` | Integer | no | — | Copia del importe cobrado. `CHECK (importe_centimos >= 0)` |
| `moneda` | String(3) | no | `'EUR'` | `CHECK (moneda = 'EUR')` |
| `motivo` | String(500) | sí | — | Obligatorio en `manual` y `cortesia` |
| `cobrado_el` | Date | sí | — | Fecha real del cobro, informativa (P23); solo `manual` |
| `registrada_por` | Integer | sí | — | FK `administradores.id` `SET NULL` |
| `pago_id` | BigInteger | sí | — | **Único**. La FK a `pagos` la añade la 015 |
| `revocada_en` | DateTime tz | sí | — | |
| `motivo_revocacion` | String(500) | sí | — | |
| `revocada_por` | Integer | sí | — | FK `administradores.id` `SET NULL` |
| `creado_en` | DateTime tz | no | `now()` | Momento de la concesión |

Restricciones adicionales:

- `ck_anualidades_origen_coherente`:

  ```sql
  (origen = 'manual'   AND medio IS NOT NULL AND importe_centimos > 0
                        AND motivo IS NOT NULL AND pago_id IS NULL)
  OR (origen = 'cortesia' AND medio IS NULL AND importe_centimos = 0
                        AND motivo IS NOT NULL AND cobrado_el IS NULL AND pago_id IS NULL)
  OR (origen = 'stripe'   AND medio IS NULL AND cobrado_el IS NULL AND pago_id IS NOT NULL)
  ```

- `ck_anualidades_revocacion_completa`:
  `(revocada_en IS NULL) = (motivo_revocacion IS NULL)`.
- `ex_anualidades_sin_solape` (R5):

  ```sql
  EXCLUDE USING gist (socio_id WITH =, tstzrange(inicio, fin, '[)') WITH &&)
    WHERE (revocada_en IS NULL)
  ```

Índices: `ix_anualidades_socio_id`; `ix_anualidades_creado_en`.

Las anualidades no se borran ni se editan; solo se revocan (FR-009):

```text
vigente o futura ──revocar (admin, motivo)──▶ revocada   (final; revocar otra vez → 409)
```

## `carnets`

| Columna | Tipo | Nulo | Por defecto | Notas |
|---|---|---|---|---|
| `id` | Integer, Identity | no | — | PK. Entra en el token: `HMAC(CARNET_SECRETO, "carnet:<id>")` (R8) |
| `socio_id` | Integer | no | — | FK `socios.id` `RESTRICT` |
| `token_hash` | String(64) | no | — | **Único**. SHA-256 del token (`huella`) |
| `creado_en` | DateTime tz | no | `now()` | Fecha de emisión que ve el panel |
| `revocado_en` | DateTime tz | sí | — | |

Índice único parcial `uq_carnets_vigente` en `(socio_id) WHERE revocado_en IS NULL`: como mucho
un carnet vigente por socio (FR-017).

```text
(primera anualidad) ──▶ vigente ──regenerar (admin, motivo) | cambio de secreto (sistema) | baja de la cuenta──▶ revocado
                                     └─ en la misma transacción se crea el vigente nuevo (salvo en la baja)
```

## `contadores`

| Columna | Tipo | Nulo | Por defecto | Notas |
|---|---|---|---|---|
| `nombre` | String(40) | no | — | PK |
| `valor` | Integer | no | `0` | `CHECK (valor >= 0)`. Último número asignado |

Siembra: `('socios', 0)`. Se incrementa con `UPDATE … RETURNING` en la transacción de la
concesión; deshacerla deshace el incremento (R4).

## Cambios en tablas de la 013

### `cuentas`

| Columna | Cambio | Notas |
|---|---|---|
| `invitada_en` | nueva, DateTime tz, nula | Cuándo la creó el panel (P22) |
| `invitada_por` | nueva, Integer, nula | FK `administradores.id` `SET NULL` |
| `condiciones_version` | pasa a admitir nulo | Nulo solo con la invitación pendiente |
| `condiciones_aceptadas_en` | pasa a admitir nulo (conserva `server_default now()`) | Ídem |

Restricciones nuevas:

- `ck_cuentas_condiciones_completas`:
  `(condiciones_version IS NULL) = (condiciones_aceptadas_en IS NULL)`;
- `ck_cuentas_condiciones_o_invitada`:
  `condiciones_aceptadas_en IS NOT NULL OR invitada_en IS NOT NULL`.

**Invitación pendiente** = `condiciones_aceptadas_en IS NULL`. Mientras lo está:

- la cuenta es `activa`, sin verificar y con `hash_password = '!'`, que nunca verifica;
- no puede entrar;
- puede recibir anualidades.

```text
(panel: crear e invitar) ──▶ activa + invitación pendiente ──aceptar (enlace, contraseña, condiciones)──▶ activa + verificada
activa + invitación pendiente ──suspender (admin)──▶ suspendida (el enlace deja de valer)
```

### `tokens_cuenta`

`ck_tokens_cuenta_proposito_valido` pasa a
`proposito IN ('verificar_correo','restablecer','cambiar_correo','invitacion')`. Vigencia de
`invitacion`: **7 días**. Sin `dato`.

## Valores derivados (no se guardan)

| Valor | Regla | Dónde |
|---|---|---|
| Estado de la membresía | R1: `sin_membresia` → `suspendida` → `activa` → `caducada` | `membresia.estado`, `expr_estado` |
| Socio vigente | Estado `activa` y `cuentas.estado = 'activa'` | carnet, verificador, `requiere_socio` |
| `vigente_hasta` | Fin de la cadena contigua que contiene `ahora` (R2) | área, carnet, verificador, ficha |
| `vencimiento` | `vigente_hasta`; o el mayor `fin ≤ ahora` no revocado; o nulo | listado, filtros, CSV |
| `caducada_en` | El mayor `fin ≤ ahora` no revocado, si el estado es `caducada` | «Renovar» |
| Modalidad mostrada | Plan de la anualidad vigente; si no, de la última no revocada; si no, `socios.plan_id` | carnet, ficha, listado |
| `origen_alta` | Origen de la primera anualidad del socio (menor `id`) | listado, resumen |
| `inicio_siguiente` | `max(fin no revocado)` si es posterior a `ahora`; si no, nulo («ahora») | ficha de la cuenta y del socio, alta manual |
| Titular del verificador | `nombre` + inicial en mayúscula del primer carácter alfabético de `apellidos` + «.» (P24) | verificador |
| Número mostrado | Cuatro cifras con ceros a la izquierda; desde 10000, las que tenga | todas las vistas y el CSV |
| Contratable | `visible ∧ importe ∧ stripe_price_unico ∧ pago en línea` (siempre falso en la 014) | `GET /api/area/planes` |

## Validación (servicio y esquemas)

| Campo | Regla | Mensaje |
|---|---|---|
| `plan` | `base` o `colaborador` | «Revisa el campo «modalidad».» |
| `origen` | `manual` o `cortesia` (panel) | «Revisa el campo «origen».» |
| `medio` | `efectivo`, `bizum` o `transferencia` si `manual`; ausente si `cortesia` | «Revisa el campo «medio de pago».» |
| `importe_centimos` (alta) | Entero > 0 si `manual`; 0 si `cortesia` | «Revisa el campo «importe».» |
| `motivo` | 3–500 tras recortar (alta, revocar, suspender, reactivar, regenerar) | «Revisa el campo «motivo».» |
| `cobrado_el` | Fecha `AAAA-MM-DD`, no posterior a hoy en Europe/Madrid; solo `manual` | «Revisa el campo «fecha de cobro».» |
| `inicio_previsto` | Nulo o instante ISO; debe coincidir con `inicio_siguiente` | 409 «La membresía ha cambiado mientras registrabas la anualidad: revisa la fecha de inicio.» |
| `nombre` (plan) | 1–60 tras recortar | «Revisa el campo «nombre».» |
| `descripcion` (plan) | 0–1000 | «Revisa el campo «descripción».» |
| `importe_centimos` (plan) | Nulo o entero de 1 a 100 000 000 | «Revisa el campo «importe».» |
| `visible`, `renovacion_manual` | Booleano | «Revisa el campo «visibilidad».» / «…«renovación manual».» |
| Campos del plan no editables | Rechazados si se envían | «Revisa el campo «…».» |
| `nombre`, `apellidos`, `correo` (invitar) | Las reglas del registro de la 013 | Las de la 013 |
| `password`, `acepta_condiciones` (aceptar) | P20 y `true` | Las de la 013 |
| `version` | Entero ≥ 1 | 409 si no coincide |
| Token del verificador | `^[A-Za-z0-9_-]{43}$` | 404 «No encontrado.» |
| Filtros del listado | `estado`, `estado_cuenta`, `plan`, `renovacion` y `origen_alta` en sus valores; fechas `AAAA-MM-DD` con `desde ≤ hasta`; `caducan_en_dias` 1–366; `q` ≤ 100 | 400 con el campo |
