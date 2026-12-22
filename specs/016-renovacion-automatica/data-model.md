# Data model: Feature 016 · Renovación automática

Migración `0014_suscripciones` sobre `0013_pagos`: dos tablas nuevas, dos columnas en `pagos` y más
tipos de incidencia. Aditiva y con `downgrade` completo. Decisiones en [research.md](research.md).

## `suscripciones` (nueva, R1)

| Columna | Tipo | Notas |
|---|---|---|
| `id` | bigint, PK | |
| `cuenta_id` | FK `cuentas`, `RESTRICT` | |
| `plan_id` | FK `planes_socio`, `RESTRICT` | |
| `situacion` | varchar(12) | `pendiente`, `vigente`, `terminada`, `descartada` |
| `importe_centimos`, `moneda` | int > 0, `EUR` | lo aceptado; no cambia |
| `stripe_price_id` | varchar(100) | precio con el que se contrató |
| `modo_real` | bool | entorno de Stripe |
| `clave_idempotencia` | varchar(100), única | `suscripcion-<uuid>` |
| `primer_cargo_en` | timestamptz, nulo | fin de lo ya pagado (R4); nulo si se cobra al contratar |
| `stripe_checkout_id`, `checkout_url`, `checkout_expira_en` | únicos y https | sesión con la que se contrató |
| `stripe_subscription_id` | varchar(255), única, nula | |
| `estado_stripe` | varchar(30), nulo | texto del proveedor |
| `periodo_fin` | timestamptz, nulo | fin del periodo que da Stripe |
| `cancelar_al_final` | bool, `false` | |
| `proximo_intento_en` | timestamptz, nulo | siguiente intento de un cobro fallido |
| `motivo_fin` | varchar(20), nulo | ver «Motivos» |
| `desactivada_en` | timestamptz, nulo | |
| `cancelacion_pendiente` | bool, `false` | falta confirmarla en Stripe (R9) |
| `ultimo_error` | varchar(300), nulo | del último intento de cancelar, sin secretos |
| `consultado_en` | timestamptz, nulo | reserva de la consulta a Stripe |
| `sincronizada_en` | timestamptz, nulo | cuándo se pidió el último estado aplicado; uno anterior no lo pisa (R5) |
| `version` | int, 1 | R13 |
| `creado_en`, `actualizado_en` | timestamptz | |

Restricciones:

- `uq_suscripciones_vigente`: única por `cuenta_id` donde `situacion = 'vigente'` (FR-006);
- `uq_suscripciones_pendiente`: única por `cuenta_id` donde `situacion = 'pendiente'`;
- índice parcial donde `cancelacion_pendiente`; índice `(situacion, periodo_fin)` para la conciliación;
- `vigente` exige `stripe_subscription_id`; `terminada` exige `motivo_fin` y `desactivada_en`;
- `cancelacion_pendiente` solo con `terminada`;
- `cancelar_al_final` exige `motivo_fin` y `desactivada_en`.

### Situaciones

```text
contratar ─→ pendiente ─→ vigente ─→ (cancelar_al_final) ─→ terminada
                │             └────────────────────────────→ terminada
                └─→ descartada (anulada, caducada o rechazada)
```

- `descartada` → `vigente`: si Stripe confirma después que se completó (el dinero o la tarjeta están) y
  no hay otra vigente.
- `terminada` no vuelve a ningún estado. Reanudar solo afecta a `vigente` con `cancelar_al_final`.

### Motivos

| `motivo_fin` | Quién | Reanudable |
|---|---|---|
| `persona` | la persona, en la web o en el portal | sí, dentro del periodo |
| `suspension`, `cuenta_suspendida` | administración (P28) | no |
| `cambio_cuota` | administración, al cambiar el importe (P29) | no |
| `reembolso`, `revocacion` | reembolso total (P30) o revocación | no |
| `baja` | la persona, al darse de baja | no |
| `impago` | Stripe, tras agotar los intentos | no |
| `sustituida` | el sistema: contrató otra, o la reanudó con otro año pagado | no |
| `duplicada` | el sistema: había otra vigente | no |
| `stripe` | cancelada desde el panel de Stripe | no |

## `aceptaciones_renovacion` (nueva, solo inserción, R2)

`id`, `cuenta_id`, `suscripcion_id`, `plan_id`, `importe_centimos`, `moneda`, `periodicidad`
(`anual`), `condiciones_version`, `origen` (`web`, `portal`), `aceptada_en`.

## `pagos` (015)

- `suscripcion_id`: FK a `suscripciones`, nula, con índice.
- `disputa_estado`: varchar(30), nulo. El que da Stripe.
- `sincronizado_en`: timestamptz, nulo. Lo mismo para sus reembolsos y disputas.
- `renovacion = 'automatica'` exige `suscripcion_id`.
- Empiezan a usarse `stripe_invoice_id`, `reembolsado_centimos` y los estados `reembolsado_parcial`,
  `reembolsado` y `disputado`.

## `incidencias_pago` (015)

Tipos nuevos: `factura` (línea, cantidad, prorrateo o periodo no válidos), `cobro_fallido`,
`reembolso`, `disputa` y `suscripcion`. Una incidencia puede quedar resuelta por el sistema
(`resuelta_por` nulo).

## `socios`, `anualidades` y `planes_socio` (014)

Sin columnas nuevas. `socios.renovacion` lo mantiene el servicio: `automatica` si hay una suscripción
vigente sin `cancelar_al_final`. `planes_socio.renovacion_automatica` y `stripe_price_recurrente` pasan
a ser editables.

## Valores derivados

**Estado del bloque Renovación** (`renovacion.estado`), en este orden:

| Estado | Condición |
|---|---|
| `cobro_fallido` | vigente, con `past_due` o `unpaid` |
| `sin_terminar` | `pendiente` sin pago local, con la sesión abierta |
| `desactivada` | vigente con `cancelar_al_final`, o la última es `terminada`, sigue la vigencia que cubría y no ha renovado después de otra forma |
| `cobrando` | vigente y activa, sin ninguna anualidad que cubra este instante; no si el último cargo está en revisión |
| `activa` | vigente en cualquier otro caso |
| `ninguna` | lo demás |

**Reanudable** (R12): vigente, `cancelar_al_final`, motivo `persona`, estado `active`, más de una hora
hasta `periodo_fin`, importe igual al del plan, plan que admite la automática y ninguna anualidad no
revocada que termine después de `periodo_fin`, y ningún pago de cuota abierto.

**Estado económico de un pago cobrado** (R16): disputa abierta o perdida → `disputado`; reembolsado =
cobrado → `reembolsado`; reembolsado > 0 → `reembolsado_parcial`; si no, `pagado`.

**Estado en palabras**, nuevos: «Cobro fallido» (`fallido` con factura) y «Disputa perdida»
(`disputado` con `lost`).

## Validación al contratar

Orden de las comprobaciones, con la cuenta bloqueada:

1. pagos disponibles, cuenta activa y membresía no suspendida (015);
2. sin cancelaciones pendientes en Stripe: se completan antes; si no se puede, 503;
3. sin renovación automática activa ni cobro fallido → 409;
4. modalidad contratable con esa renovación → 409 con el motivo;
5. **manual**: sin anualidad futura (015). **Automática**: aceptación presente (400) y, con anualidad
   por delante, entre 48 horas y un año hasta el fin → 409 con la explicación;
6. sin otro pago abierto → 409 (015). Una activación sin terminar se cierra antes en Stripe.

## Auditoría

`renovacion.aceptada`, `renovacion.activada`, `renovacion.desactivada` (con motivo),
`renovacion.reanudada`, `renovacion.descartada`, `renovacion.cancelada_en_stripe`, `pago.cobro_fallido`, `pago.reembolsado`,
`pago.disputa`, `anualidad.revocada` (sistema), `socio.resincronizado`.
