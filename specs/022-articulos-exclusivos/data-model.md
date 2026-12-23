# Data Model: Feature 022 · Artículos exclusivos

Migración `0020_articulos` sobre `0019_rutas`: tres tablas nuevas. No cambia ninguna tabla ni fila existente (`pagos` ya admite la
finalidad `pedido_articulo` desde la 015) y no siembra nada (FR-045). `downgrade` borra las tres; los pagos de pedidos, si los hay,
se conservan.

## `campanas`

| Columna | Tipo | Reglas |
|---|---|---|
| `id` | Integer, identidad | PK |
| `titulo` | String(120) | No vacío |
| `descripcion` | String(2000) | `''` por defecto |
| `inicio`, `fin` | timestamptz, nulos | `CHECK inicio < fin` si están los dos |
| `recogida` | String(300) | Lugar y modo; `''` por defecto |
| `recogida_fechas` | String(300) | Texto libre; `''` por defecto |
| `condiciones` | Text | Hasta 5.000 caracteres; `''` por defecto |
| `condiciones_version` | Integer | Desde 1; sube cada vez que cambia `condiciones` |
| `fabricacion` | Boolean | `false` por defecto |
| `estado` | String(10) | `CHECK IN ('borrador', 'abierta', 'cerrada')`, por defecto `borrador` |
| `cerrada_en` | timestamptz, nulo | `CHECK (estado = 'cerrada') = (cerrada_en IS NOT NULL)` |
| `cerrada_por` | FK `administradores`, `SET NULL` | |
| `version` | Integer | Desde 1 |
| `creado_en`, `actualizado_en` | timestamptz | |

`CHECK` de campaña completa: en `borrador` o con `inicio`, `fin`, `descripcion`, `recogida`, `recogida_fechas` y `condiciones`.

## `articulos`

| Columna | Tipo | Reglas |
|---|---|---|
| `id` | Integer, identidad | PK |
| `campana_id` | FK `campanas`, `CASCADE` | Con índice. Solo se borra una campaña en borrador |
| `nombre` | String(120) | No vacío |
| `foto` | String(200) | `/media/<clave>.(jpg\|png\|webp)` |
| `descripcion` | String(1000) | `''` por defecto |
| `modalidad` | String(10) | `CHECK IN ('gratis', 'de_pago')` |
| `precio_centimos` | Integer | `CHECK`: 0 si es gratis; de 50 a 999.999 si es de pago |
| `variantes` | String(40)[] | `{}` por defecto; 30 como máximo, en orden |
| `orden` | Integer | `>= 0` |
| `se_ofrece` | Boolean | `true` por defecto |
| `version` | Integer | Desde 1 |
| `creado_en`, `actualizado_en` | timestamptz | |

## `pedidos`

| Columna | Tipo | Reglas |
|---|---|---|
| `id` | BigInteger, identidad | PK. Es el número que se ve (FR-017) |
| `cuenta_id` | FK `cuentas`, `RESTRICT` | |
| `articulo_id` | FK `articulos`, `RESTRICT` | |
| `articulo_nombre` | String(120) | Copia (FR-014) |
| `variante` | String(40), nulo | Copia |
| `modalidad` | String(10) | Copia; mismo `CHECK` |
| `precio_centimos` | Integer | Copia; mismo `CHECK` |
| `condiciones` | Text | Copia del texto aceptado; no vacío |
| `estado_economico` | String(15) | `CHECK IN ('pendiente_pago', 'confirmado', 'expirado', 'cancelado')`; un regalo, solo confirmado o cancelado |
| `estado_logistico` | String(15), nulo | `CHECK IN ('reservado', 'en_produccion', 'disponible', 'entregado')`; existe si y solo si está confirmado |
| `en_corte` | Boolean, nulo | Nulo hasta el cierre (R9) |
| `pago_id` | FK `pagos`, `RESTRICT`, nulo | Único. `CHECK (modalidad = 'gratis') = (pago_id IS NULL)` |
| `confirmado_en`, `disponible_en`, `entregado_en`, `cancelado_en` | timestamptz, nulos | `CHECK` confirmado con `confirmado_en` y entregado con `entregado_en`. `cancelado_en` también al caducar |
| `version` | Integer | Desde 1 |
| `creado_en`, `actualizado_en` | timestamptz | |

Índices: `uq_pedidos_vivo` único `(cuenta_id, articulo_id)` donde `estado_economico IN ('pendiente_pago', 'confirmado')`;
`(cuenta_id, creado_en DESC, id DESC)`; `(articulo_id, estado_economico)`.

## Transiciones

```text
Campaña:     borrador ──abrir──► abierta ──cerrar──► cerrada          (borrador ──borrar──► nada)

Económico:   gratis:   (nada) ──solicitar──► confirmado ──anular──► cancelado
             de pago:  (nada) ──reservar──► pendiente_pago ──cobro──► confirmado ──devolución total──► cancelado
                       pendiente_pago ──caduca──► expirado ;  pendiente_pago ──anular o rechazo──► cancelado
                       expirado | cancelado ──cobro tardío (R5) o admitir──► confirmado

Preparación: reservado ──► en_produccion ──► disponible ──► entregado
             reservado ──► disponible ;  entregado ──deshacer, con motivo──► disponible
```

Una devolución total no anula un pedido entregado. Al anularse, `estado_logistico` queda nulo.

## Valores derivados

| Valor | Regla |
|---|---|
| Situación de la campaña | `borrador`; `programada` (abierta y `ahora < inicio`); `abierta`; `terminada` (abierta y `ahora >= fin`); `cerrada` |
| Se ofrece | Campaña abierta, `inicio <= ahora < fin` y `se_ofrece` (R16) |
| Pedido vivo | `pendiente_pago` o `confirmado` |
| En revisión | Cobrado y sin confirmar (R6): `pendiente_pago` con su pago cobrado, que ocupa la unidad hasta que se decide aunque su incidencia ya esté resuelta; o `expirado` o `cancelado` con el pago `pagado` y sin resolver su incidencia |
| Anulable por el socio | Gratuito, confirmado, no entregado y su campaña abierta y en plazo |
| Anulable por el panel | Gratuito, confirmado y no entregado; o `pendiente_pago` o `expirado` con el pago cobrado |
| Admisible | Sin confirmar y con el pago `pagado` o `reembolsado_parcial`. Con otro vivo del mismo artículo se rechaza al intentarlo |
| Por abrir | `pendiente_pago` cuya página de Stripe no llegó a abrirse. Al volver a pedirlo se reutiliza si es lo mismo y no han pasado 23 horas; si no, se cierra y se crea otro |
| Unidades | Pedidos confirmados por artículo y variante |
| Ajustes | Confirmados con `en_corte` falso, menos no confirmados con `en_corte` verdadero |

## Estado en palabras

| Caso | Texto |
|---|---|
| `pendiente_pago` | Pendiente de pago |
| Cobrado sin confirmar | En revisión |
| `reservado`, `en_produccion`, `disponible`, `entregado` | Reservado, En producción, Disponible para recogida, Entregado |
| `expirado` | Caducado |
| `cancelado` | Anulado |

## Validación de la entrada

| Campo | Regla | Etiqueta |
|---|---|---|
| `titulo` | 3 a 120, una línea | título |
| `descripcion` (campaña) | Hasta 2.000 | descripción |
| `inicio`, `fin` | `AAAA-MM-DDTHH:MM`, hora peninsular, o nulo | inicio del plazo, fin del plazo |
| `recogida`, `recogida_fechas` | Hasta 300, varias líneas | lugar y modo de recogida, fechas de recogida |
| `condiciones` | Hasta 5.000 | condiciones |
| `nombre` | 3 a 120, una línea | nombre del artículo |
| `foto` | Imagen subida a la web | foto |
| `descripcion` (artículo) | Hasta 1.000 | descripción |
| `precio_centimos` | 0 si es gratis; 50 a 999.999 si es de pago | precio |
| `variantes` | 30 como máximo, de 1 a 40 caracteres, una línea, sin repetir (sin distinguir mayúsculas) | variantes |
| `variante` (pedido) | Una de las del artículo; nula si no tiene | variante |
| `acepta_condiciones` | `true` | aceptación de las condiciones |
| `motivo` | 3 a 500 | motivo |

## Auditoría

| Acción | Actor | Datos |
|---|---|---|
| `campana.creada`, `.editada`, `.abierta`, `.borrada` | Administración | Campos cambiados, no sus valores |
| `campana.cerrada` | Administración | Unidades del corte y pagos cerrados |
| `campana.exportada` | Administración | Filas |
| `articulo.creado`, `.editado`, `.borrado` | Administración | `campana_id`, campos cambiados |
| `pedido.solicitado` | Cuenta | `articulo_id`, `modalidad` |
| `pedido.confirmado` | Sistema | `pago_id` |
| `pedido.estado` | Administración | `antes`, `estado`, motivo si se deshace |
| `pedido.anulado` | Cuenta, administración o sistema | `causa`: `socio`, `administracion`, `reembolso`, `baja`, `pago` |
| `pedido.expirado` | Sistema | `pago_id` |
| `pedido.admitido` | Administración | Motivo, `ajuste` |

Nunca nombres, correos ni variantes con texto libre de la persona.
