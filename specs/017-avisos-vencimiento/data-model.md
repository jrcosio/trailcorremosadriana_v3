# Data model: Feature 017 · Avisos de vencimiento y proceso periódico

Migración `0015_avisos` sobre `0014_suscripciones`: dos tablas nuevas y ninguna columna en las existentes.
Aditiva y con `downgrade` completo. Decisiones en [research.md](research.md).

## `avisos` (nueva, R1–R3)

| Columna | Tipo | Notas |
|---|---|---|
| `id` | bigint, PK | |
| `cuenta_id` | FK `cuentas`, `RESTRICT` | a quién se escribe |
| `tipo` | varchar(25) | ver «Tipos» |
| `dias` | smallint, nulo | días de aviso; en un reenvío, los que faltan. Solo en los recordatorios |
| `anualidad_id` | FK `anualidades`, `RESTRICT`, nulo | |
| `pago_id` | FK `pagos`, `RESTRICT`, nulo | |
| `suscripcion_id` | FK `suscripciones`, `RESTRICT`, nulo | |
| `clave` | varchar(120), única, nula | identidad de negocio (R2) |
| `reenvio` | bool, `false` | pedido desde el panel |
| `debido_en` | timestamptz | cuándo tocaba |
| `estado` | varchar(10), `pendiente` | `pendiente`, `enviado`, `fallido`, `omitido` |
| `motivo_omision` | varchar(25), nulo | ver «Motivos» |
| `correo_id` | FK `correos`, `SET NULL`, única, nula | nulo si nunca llegó a la cola |
| `creado_en` | timestamptz | |
| `resuelto_en` | timestamptz, nulo | cuándo se envió, falló u omitió |

Restricciones:

- `estado_valido`, `tipo_valido` y `motivo_valido`, con las listas cerradas de abajo;
- `omision_completa`: `(estado = 'omitido') = (motivo_omision IS NOT NULL)`;
- `resolucion_completa`: `(estado = 'pendiente') = (resuelto_en IS NULL)`;
- `clave_o_reenvio`: `reenvio = (clave IS NULL)`;
- `dias_en_recordatorio`: `(tipo IN ('vencimiento', 'proximo_cargo')) = (dias IS NOT NULL)`, con
  `dias BETWEEN 0 AND 366`;
- `referencia_presente`: al menos una de `anualidad_id`, `pago_id` y `suscripcion_id`.

Índices: `(estado, debido_en, id)`, `cuenta_id` y `anualidad_id`.

### Tipos

| `tipo` | Texto en el panel | Plantilla | Se comprueba antes de enviar | Horario |
|---|---|---|---|---|
| `alta` | Confirmación de alta | `cuota_alta` o `cuota_registrada` | solo la cuenta | no |
| `renovacion` | Confirmación de renovación | `cuota_renovacion` o `cuota_registrada` | solo la cuenta | no |
| `vencimiento` | Fin de la cuota | `vencimiento` | sí | sí |
| `proximo_cargo` | Próximo cargo | `proximo_cargo` | sí | sí |
| `caducada` | Membresía caducada | `caducada` | sí | sí |
| `cobro_fallido` | Cobro fallido | `cobro_fallido` | sí | no |
| `renovacion_activada` | Renovación automática activada | `renovacion_activada` | solo la cuenta | no |
| `renovacion_desactivada` | Renovación automática desactivada | `renovacion_cancelada` | solo la cuenta | no |
| `cuota_cambiada` | Cambio de cuota | `cuota_cambiada` | solo la cuenta | no |

Un reenvío se comprueba igual, pero sale a cualquier hora.

### Estados

```text
crear ─→ pendiente ─→ enviado
   │         ├─→ fallido ─→ (reintentar) ─→ pendiente
   │         │        └──→ (reintentar, ya no procede) ─→ omitido
   │         └─→ omitido
   └─→ omitido   (atrasado: nunca llegó a la cola)

omitido ─→ pendiente   (solo los de fecha, si vuelven a proceder; misma fila y misma clave)
```

`enviado` es final. `omitido` también, salvo en los recordatorios y el aviso de caducidad (research R6).

### Motivos de omisión

| `motivo_omision` | Texto |
|---|---|
| `renovada` | Ya había renovado |
| `renovacion_desactivada` | La renovación automática se desactivó |
| `renovacion_activada` | Activó la renovación automática |
| `suspendido` | La membresía estaba suspendida |
| `cuenta_no_activa` | La cuenta ya no estaba activa |
| `anualidad_revocada` | La anualidad se revocó |
| `cobro_resuelto` | El cobro ya se había resuelto |
| `pago_en_revision` | Tenía un pago en revisión |
| `atrasado` | Atrasado: ya tocaba otro más cercano |

## `ajustes_area` (nueva, R14)

| Columna | Tipo | Notas |
|---|---|---|
| `id` | smallint, PK | `CHECK (id = 1)` |
| `dias_aviso` | smallint[] | `{30,7,1}`; de 0 a 5 valores entre 1 y 90, de mayor a menor |
| `aviso_caducidad` | bool, `true` | |
| `horas_alerta` | smallint, 3 | de 2 a 72 |
| `version` | int, 1 | |
| `actualizado_en` | timestamptz | |

La migración inserta la fila con los valores de P31.

## `procesos` (013, sin cambios de esquema)

Fila nueva `avisos`, con `detalle = {revisados, creados, omitidos, errores}`. Un fallo parcial actualiza
`ultimo_intento_en` y `ultimo_error`, no `ultimo_exito_en`.

## `correos` (013, sin cambios de esquema)

Un correo de un aviso omitido queda `cancelado` y sin datos. Uno aplazado sigue `pendiente` con otro
`disponible_en` y sin gastar un intento. Reintentar pone la misma fila a cero.

## Valores derivados

- **Fecha base**: el próximo cargo o `vigente_hasta`; en la caducidad, el mayor de `caducada_en` y el fin de
  la última renovación automática (R4).
- **Toca** el aviso de N días: `ahora ≥ 9:00 de (fecha(base) − N)` y `ahora < base`.
- **Alerta** de un proceso: `ultimo_exito_en` nulo o anterior a `ahora − umbral` (R13).

## Auditoría

| Acción | Entidad | Datos |
|---|---|---|
| `aviso.reintentado` | socio, o cuenta | `aviso_id`, `tipo`, `resultado` |
| `aviso.reenviado` | socio | `aviso_id`, `tipo` |
| `ajustes.modificados` | `ajustes_area`, 1 | valores anteriores y nuevos de lo que cambia |
