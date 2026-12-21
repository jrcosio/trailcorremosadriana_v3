# Data Model: Feature 015 · Cuota anual con pago único en Stripe

Migración `backend/alembic/versions/0013_pagos.py` sobre `0012_membresia`. Crea tres tablas y
amplía dos de features anteriores sin modificar datos:

- `cuentas`: columna `stripe_customer_id`;
- `anualidades`: clave ajena `pago_id → pagos.id`. La columna, su unicidad y la CHECK
  `origen_coherente` ya existen desde la 0012.

El `downgrade` es completo: quita la clave ajena, la columna y las tres tablas. No hay datos que
transformar.

Convenciones (BASE_COMUN §6):

- claves `Identity()`, `BigInteger` en las tres tablas nuevas, que crecen;
- nombres de restricciones con la convención de `models/base.py` (`ck_<tabla>_<nombre>`,
  `uq_<tabla>_<columna>`, `fk_…`, `ix_…`);
- fechas `DateTime(timezone=True)` en columnas `*_en`, instantes UTC;
- dinero en céntimos enteros con `moneda`;
- `version` entera con `server_default="1"` en lo editable (incidencias).

Modelos: `models/pagos.py` (`Pago`, `EventoStripe`, `IncidenciaPago`), registrados en
`models/__init__.py`. La columna nueva de la cuenta, en `models/cuentas.py`; la clave ajena, en
`models/membresia.py`.

## `pagos`

Una operación de cobro de una cuenta. **Nunca se borra** (BASE_COMUN §6).

| Columna | Tipo | Nulo | Reglas |
|---|---|---|---|
| `id` | BigInteger, identidad | no | PK |
| `cuenta_id` | Integer | no | FK `cuentas.id` `RESTRICT`; índice con `creado_en` |
| `socio_id` | Integer | sí | FK `socios.id` `RESTRICT`. Se rellena al conceder la anualidad |
| `plan_id` | Integer | sí | FK `planes_socio.id` `RESTRICT`. Obligatorio en las cuotas (CHECK) |
| `finalidad` | String(20) | no | CHECK `cuota_alta`, `cuota_renovacion`, `pedido_articulo` (`aportacion` reservada, BASE_COMUN §3) |
| `renovacion` | String(10) | sí | CHECK `manual`, `automatica`. Obligatoria en las cuotas; en la 015, siempre `manual` |
| `importe_centimos` | Integer | no | CHECK `> 0` y `≤ 100000000`. El importe **esperado**, copiado del plan al iniciar |
| `moneda` | String(3) | no | `server_default 'EUR'`; CHECK `= 'EUR'` |
| `cobrado_centimos` | Integer | sí | CHECK `≥ 0`. Lo que Stripe dice haber cobrado (`amount_total`) |
| `reembolsado_centimos` | Integer | no | `server_default 0`; CHECK `≥ 0`. Siempre 0 en la 015 (016) |
| `estado` | String(20) | no | `server_default 'pendiente'`; CHECK con los nueve estados de BASE_COMUN §3 |
| `proveedor` | String(10) | no | `server_default 'stripe'`; CHECK `= 'stripe'` |
| `modo_real` | Boolean | no | Entorno de Stripe al iniciar (`stripe_modo_real`, research R3) |
| `stripe_price_id` | String(100) | sí | Precio de pago único usado al iniciar |
| `stripe_checkout_id` | String(255) | sí | Único (`uq_pagos_stripe_checkout_id`). `cs_…` |
| `checkout_url` | Text | sí | Página de Stripe para «Continuar el pago». CHECK `LIKE 'https://%'` |
| `checkout_expira_en` | DateTime | sí | `expires_at` de la sesión |
| `stripe_payment_intent_id` | String(255) | sí | Único. `pi_…` |
| `stripe_invoice_id` | String(255) | sí | Único. Sin uso hasta la 016 |
| `clave_idempotencia` | String(100) | no | Única. `pago-<uuid>`, generada al insertar (research R5) |
| `pagado_en` | DateTime | sí | Instante de la confirmación |
| `motivo_fallo` | String(300) | sí | Resumido y sin secretos |
| `url_recibo` | Text | sí | `receipt_url` del cobro. CHECK `LIKE 'https://%'` |
| `consultado_en` | DateTime | sí | Última consulta a Stripe desde la página de resultado (research R10) |
| `creado_en`, `actualizado_en` | DateTime | no | `server_default now()`; `actualizado_en` con `onupdate` |

Restricciones e índices:

- `ck_pagos_cuota_completa`: `finalidad NOT IN ('cuota_alta','cuota_renovacion') OR (plan_id IS
  NOT NULL AND renovacion IS NOT NULL)`.
- `ck_pagos_cobro_registrado`: `estado NOT IN ('pagado','reembolsado_parcial','reembolsado',
  'disputado') OR (pagado_en IS NOT NULL AND cobrado_centimos IS NOT NULL)`.
- `ck_pagos_reembolso_acotado`: `reembolsado_centimos <= COALESCE(cobrado_centimos, 0)`.
- **`uq_pagos_cuota_abierta`**: índice único parcial sobre `(cuenta_id)` con
  `estado IN ('pendiente','procesando') AND finalidad IN ('cuota_alta','cuota_renovacion')`.
  Como mucho un pago de cuota abierto por cuenta (FR-006, FR-007).
- `ix_pagos_cuenta_id_creado_en` (`cuenta_id`, `creado_en DESC`, `id DESC`): Mis pagos.
- `ix_pagos_estado_creado_en` (`estado`, `creado_en`): listados del panel y revisión de
  pendientes.
- `ix_pagos_pagado_en`: resumen por periodo.

### Estados y transiciones

| Desde | Hacia | Quién | Cuándo |
|---|---|---|---|
| — | `pendiente` | cuenta | Iniciar (research R5) |
| `pendiente` | `pagado` | sistema | Cobro confirmado por aviso, consulta, anulación o revisión (R7) |
| `pendiente` | `procesando` | sistema | Sesión completada sin cobro (`unpaid`); improbable con solo tarjeta (P25) |
| `procesando` | `pagado` | sistema | Cobro confirmado después |
| `pendiente` | `cancelado` | cuenta o sistema | Anulado (P26), sustituido sin sesión o baja de la cuenta (R5, R11) |
| `pendiente`, `procesando` | `expirado` | sistema | Aviso de caducidad, consulta o revisión (R10, R12) |
| `pendiente` | `fallido` | sistema | Stripe rechaza crear la sesión, o sin sesión con 23 h o más (R5, R12) |
| `cancelado`, `expirado`, `fallido` | `pagado` | sistema | Cobro tardío: se aplica y se abre `pago_cerrado` (FR-023) |
| `pagado` | `reembolsado_parcial`, `reembolsado`, `disputado` | sistema | 016 |

Un pago cobrado **nunca** vuelve a un estado sin cobro (FR-020). Todas las transiciones se hacen
con el pago bloqueado (`SELECT … FOR UPDATE`) y comprobando el estado de partida.

### Valores derivados

| Valor | Regla |
|---|---|
| Abierto | `estado IN ('pendiente','procesando')` y `stripe_checkout_id` no nulo (FR-030) |
| Con anualidad | Existe `anualidades.pago_id = pagos.id`, revocada o no |
| En revisión | `estado = 'pagado'`, sin anualidad y con alguna incidencia `abierta` o sin ninguna incidencia (un cobro sin anualidad nunca se presenta como «Pagado»; ajuste de US7) |
| Revisado | `estado = 'pagado'`, sin anualidad y con todas sus incidencias resueltas |
| Concepto | «Cuota anual de socio · {nombre del plan} · Alta» o «… · Renovación» |

Estado en palabras (`ESTADOS_PAGO_TEXTO`, igual en el área y en el panel; BASE_COMUN §3):

| Estado | Texto |
|---|---|
| `pendiente` con sesión | «Pendiente de pago» |
| `pendiente` sin sesión | «No iniciado» |
| `procesando` | «Procesando» |
| `pagado` con anualidad | «Pagado» |
| `pagado` en revisión | «Pagado · en revisión» |
| `pagado` revisado | «Pagado · revisado por la asociación» |
| `fallido` | «No se pudo iniciar» |
| `expirado` | «Caducado» |
| `cancelado` | «Anulado» |
| `reembolsado_parcial` | «Reembolsado en parte» (016) |
| `reembolsado` | «Reembolsado» (016) |
| `disputado` | «En disputa» (016) |

## `eventos_stripe`

Registro mínimo de cada aviso recibido. Sin el cuerpo, la firma ni datos del medio de pago
(FR-015).

| Columna | Tipo | Nulo | Reglas |
|---|---|---|---|
| `id` | BigInteger, identidad | no | PK |
| `stripe_event_id` | String(255) | no | Único (`uq_eventos_stripe_stripe_event_id`). `evt_…` |
| `tipo` | String(100) | no | `checkout.session.completed`… |
| `objeto_id` | String(255) | sí | Identificador del objeto (`cs_…`) |
| `pago_id` | BigInteger | sí | FK `pagos.id` `RESTRICT`; índice |
| `modo_real` | Boolean | no | `livemode` del aviso |
| `estado` | String(12) | no | `server_default 'recibido'`; CHECK `recibido`, `procesado`, `ignorado`, `error` |
| `intentos` | Integer | no | `server_default 0`; CHECK `≥ 0` |
| `ultimo_error` | String(300) | sí | Tipo de excepción y mensaje recortado, sin el cuerpo |
| `recibido_en` | DateTime | no | `server_default now()` |
| `procesado_en` | DateTime | sí | Al pasar a `procesado` o `ignorado` |

- `ck_eventos_stripe_procesado_con_fecha`: `estado NOT IN ('procesado','ignorado') OR
  procesado_en IS NOT NULL`.
- `ix_eventos_stripe_estado_recibido_en`: avisos con error para el operador.

Transiciones: `recibido` → `procesado` | `ignorado` | `error`; `error` → `procesado` | `ignorado`
| `error` (reintentos de Stripe). `procesado` e `ignorado` son finales: un aviso repetido no hace
nada (FR-019).

## `incidencias_pago`

Una discrepancia que la administración debe revisar (US8). Se resuelve con una nota; **resolverla
no cambia el pago ni concede nada** (FR-044).

| Columna | Tipo | Nulo | Reglas |
|---|---|---|---|
| `id` | BigInteger, identidad | no | PK |
| `pago_id` | BigInteger | sí | FK `pagos.id` `RESTRICT`. Nulo si el aviso no corresponde a ningún pago |
| `cuenta_id` | Integer | sí | FK `cuentas.id` `RESTRICT` |
| `evento_id` | BigInteger | sí | FK `eventos_stripe.id` `RESTRICT`. El aviso que la abrió |
| `tipo` | String(20) | no | CHECK con los tipos de abajo |
| `detalle` | String(500) | no | Explicación en español, sin datos personales ni secretos |
| `datos` | JSONB | no | `server_default '{}'`. `esperado` y `recibido`, e identificadores de Stripe |
| `estado` | String(10) | no | `server_default 'abierta'`; CHECK `abierta`, `resuelta` |
| `nota_resolucion` | String(500) | sí | De 3 a 500 caracteres tras recortar |
| `resuelta_por` | Integer | sí | FK `administradores.id` `SET NULL` |
| `resuelta_en` | DateTime | sí | |
| `version` | Integer | no | `server_default 1`; 409 si no coincide |
| `creado_en` | DateTime | no | `server_default now()` |

- `ck_incidencias_pago_resolucion_completa`: `estado = 'abierta' OR (nota_resolucion IS NOT NULL
  AND resuelta_en IS NOT NULL)`.
- `uq_incidencias_pago_abierta`: índice único parcial sobre `(pago_id, tipo)` con
  `estado = 'abierta' AND pago_id IS NOT NULL`. Un aviso repetido no duplica la incidencia; si ya
  hay una abierta igual, no se crea otra.
- `ix_incidencias_pago_estado_creado_en`: listado del panel, primero las abiertas.

Tipos (texto del panel entre paréntesis):

| Tipo | Cuándo (research R7) |
|---|---|
| `importe` | El cobro no coincide con el importe esperado («Importe distinto») |
| `moneda` | No es en euros («Moneda distinta») |
| `plan` | El plan de los metadatos no es el del pago («Modalidad distinta») |
| `finalidad` | La finalidad no coincide («Concepto distinto») |
| `titular` | La cuenta o el cliente de Stripe no coinciden («Titular distinto») |
| `sesion` | La operación de Stripe no es la registrada («Operación distinta») |
| `pago_desconocido` | El aviso no corresponde a ningún pago («Pago desconocido») |
| `entorno` | Aviso del otro entorno de Stripe («Entorno distinto») |
| `cuenta_no_activa` | Cobro de una cuenta suspendida o dada de baja («Cuenta no activa») |
| `pago_cerrado` | Cobro de un pago anulado, caducado o fallido («Cobro de un pago cerrado») |
| `concesion_fallida` | La anualidad no se pudo conceder («Anualidad no concedida») |
| `duplicado` | Segundo cobro para un pago ya cobrado («Cobro duplicado») |

## Cambios en tablas existentes

### `cuentas` (013)

| Columna | Tipo | Nulo | Reglas |
|---|---|---|---|
| `stripe_customer_id` | String(255) | sí | Único (`uq_cuentas_stripe_customer_id`). `cus_…`, creado la primera vez que paga, sin datos personales en Stripe (research R5) |

La baja de la cuenta (013) **no** borra esta referencia: los pagos y su cliente se conservan
(BASE_COMUN §6).

### `anualidades` (014)

- Nueva `fk_anualidades_pago_id_pagos`: `pago_id → pagos.id`, `RESTRICT`.
- Ya existían: `uq_anualidades_pago_id` (una anualidad por pago) y
  `ck_anualidades_origen_coherente` (`stripe` exige `pago_id`; `manual` y `cortesia` lo
  prohíben). Con la clave ajena, FR-026 queda garantizado por la base.

### `planes_socio` (014)

Sin cambios de esquema. `stripe_price_unico` pasa a ser **editable** desde el panel, con la
comprobación en Stripe (research R14). `stripe_price_recurrente` sigue sin editarse hasta la 016.

## Estado de la membresía (014) con `pendiente`

`membresia.estado()` añade la regla de FR-060 (research R9). `estados_sql` y las expresiones
`expr_*` de la 014 no cambian: recorren `socios`, y una cuenta en `pendiente` no tiene fila allí.

| Orden | Condición | Estado |
|---|---|---|
| 0 | Sin fila en `socios` **y** con un pago de cuota abierto | `pendiente` |
| 1–4 | Las reglas de la 014 (R1) | `sin_membresia`, `suspendida`, `activa`, `caducada` |

## Validación (400 con el nombre del campo, o 409 por estado)

**Iniciar el pago** (`POST /api/area/yo/checkout`):

| Campo | Regla | Respuesta |
|---|---|---|
| `plan` | `base` o `colaborador` | 400 «Revisa el campo «modalidad».» |
| `renovacion` | `manual` | 400 «Revisa el campo «renovación».» |
| Cualquier otro (`importe_centimos`, `cuenta_id`, `finalidad`, `estado`…) | Prohibido | 400 nombrando el campo (FR-003) |

Por estado, en este orden (409 salvo donde se indica):

1. Pagos no disponibles (FR-047): «El alta en línea está temporalmente indisponible. La
   asociación puede registrar tu cuota a mano.».
2. Cuenta no activa: «La cuenta no está activa.».
3. Membresía suspendida (FR-004): «Tu membresía está suspendida. Contacta con la asociación.».
4. Plan no contratable (FR-005): el motivo de `contratable` (research R14).
5. Anualidad futura (FR-006): «Ya tienes pagada la cuota hasta el {dd/mm/aaaa}.».
6. Pago abierto (FR-006): «Tienes un pago sin terminar. Continúalo o anúlalo antes de empezar
   otro.».
7. Límite: 429 con `Retry-After`.

**Plan** (`PATCH /api/admin/area/planes/{id}`): `stripe_price_unico` nulo o
`^price_[A-Za-z0-9]{1,90}$` (400 «referencia de precio único»); las comprobaciones en Stripe dan
409 (research R14).

**Resolver una incidencia**: `nota` de 3 a 500 caracteres tras recortar (400 «nota»); `version`
(409 si no coincide o si ya está resuelta).

**Listados**: `limite` de 1 a 100, `desplazamiento ≥ 0`, `desde ≤ hasta` (400 con la etiqueta).

## Relaciones

```text
cuentas 1 ── n pagos n ── 1 planes_socio
   │            │  └── 0..1 anualidades (pago_id único; origen stripe)
   │            ├── n eventos_stripe
   │            └── n incidencias_pago
   └── 0..1 socios (socio_id del pago, al conceder)
administradores 1 ── n incidencias_pago (resuelta_por)
```
