# Data Model: Feature 020 · Quedadas y archivos privados

Migración `0018_quedadas` sobre `0017_pasaporte`: cuatro tablas nuevas. No modifica ninguna existente y no siembra
nada (FR-051). `downgrade` las borra en orden inverso.

## `archivos_privados`

| Columna | Tipo | Reglas |
|---|---|---|
| `id` | BigInt, identidad | PK |
| `clave` | String(72) | Única. `CHECK clave ~ '^privado/[0-9a-f]{32}\.(jpg\|png\|webp\|pdf\|gpx)$'` |
| `tipo` | String(64) | `CHECK` con los cinco tipos de `archivos` |
| `tamano` | Integer | `CHECK > 0` |
| `sha256` | String(64) | |
| `nombre_original` | String(255), nulo | Saneado |
| `recurso_tipo` | String(20) | `CHECK IN ('quedada', 'ruta', 'publicacion')` |
| `recurso_id` | Integer, nulo | Nulo hasta adjuntarlo o tras soltarlo |
| `subido_por_cuenta` | FK `cuentas`, `SET NULL` | |
| `subido_por_admin` | FK `administradores`, `SET NULL` | `CHECK` no los dos a la vez |
| `creado_en` | timestamptz | `now()` |

Índice `(recurso_tipo, recurso_id)`. Índice parcial `(creado_en) WHERE recurso_id IS NULL` para la limpieza.

## `designaciones_organizador`

| Columna | Tipo | Reglas |
|---|---|---|
| `id` | Integer, identidad | PK |
| `cuenta_id` | FK `cuentas`, `RESTRICT` | |
| `concedida_por` | FK `administradores`, `SET NULL` | |
| `concedida_en` | timestamptz | `now()` |
| `revocada_por` | FK `administradores`, `SET NULL` | Nulo también si la cerró la baja |
| `revocada_en` | timestamptz, nulo | |
| `motivo` | String(500), nulo | `CHECK (revocada_en IS NULL) = (motivo IS NULL)` |

Índice único parcial `(cuenta_id) WHERE revocada_en IS NULL` (FR-002).

## `quedadas`

| Columna | Tipo | Reglas |
|---|---|---|
| `id` | Integer, identidad | PK |
| `organizador_id` | FK `cuentas`, `SET NULL` | Nulo: la creó el panel. Con índice |
| `responsable` | String(120) | No vacío |
| `titulo` | String(120) | No vacío |
| `descripcion` | String(2000) | `''` por defecto |
| `inicio` | timestamptz | |
| `limite_inscripcion` | timestamptz, nulo | `CHECK <= inicio`. Nulo: vale `inicio` |
| `punto_encuentro` | String(200) | No vacío |
| `recorrido` | String(1000) | No vacío |
| `distancia_km` | Numeric(5, 2) | `CHECK > 0 AND <= 300` |
| `desnivel_m` | Integer | `CHECK 0..20000` |
| `dificultad` | String(10) | `CHECK IN ('baja', 'media', 'alta')` |
| `ritmo` | String(120) | No vacío |
| `recomendaciones` | String(1000) | `''` por defecto |
| `aforo` | Integer, nulo | `CHECK 1..500`. Nulo: sin límite |
| `gpx_id` | FK `archivos_privados`, `SET NULL` | Único |
| `audiencia` | String(10) | `CHECK IN ('socios', 'cuentas')`, por defecto `socios` |
| `estado` | String(10) | `CHECK IN ('publicada', 'cancelada')`, por defecto `publicada` |
| `motivo_cancelacion` | String(500), nulo | |
| `cancelada_en` | timestamptz, nulo | `CHECK (estado = 'cancelada') = (cancelada_en IS NOT NULL)` y lo mismo con el motivo |
| `version` | Integer | Desde 1 |
| `creado_en`, `actualizado_en` | timestamptz | |

Índice `(inicio, id)`.

## `inscripciones_quedada`

| Columna | Tipo | Reglas |
|---|---|---|
| `id` | BigInt, identidad | PK |
| `quedada_id` | FK `quedadas`, `RESTRICT` | |
| `cuenta_id` | FK `cuentas`, `RESTRICT` | Con índice |
| `estado` | String(10) | `CHECK IN ('confirmada', 'cancelada')` |
| `creada_en` | timestamptz | Se renueva al volver a apuntarse |
| `cancelada_en` | timestamptz, nulo | `CHECK (estado = 'cancelada') = (cancelada_en IS NOT NULL)` |

Única `(quedada_id, cuenta_id)`. Índice parcial `(quedada_id) WHERE estado = 'confirmada'`.

## Transiciones

```text
Quedada:      publicada ──cancelar (motivo, antes de salir)──► cancelada   (sin vuelta)
Inscripción:  (nada) ──apuntarse──► confirmada ⇄ cancelada     (mientras la quedada esté publicada y no salga)
Designación:  vigente ──revocar (motivo) o baja──► revocada    (volver a designar crea otra fila)
Archivo:      suelto ──guardar la quedada──► adjunto ──sustituir o quitar──► borrado
```

El aforo solo se comprueba al confirmar una plaza y al editar, siempre con la quedada bloqueada (research R6).

## Valores derivados

| Valor | Regla |
|---|---|
| `inscritos` | Plazas `confirmada` |
| Límite efectivo | `coalesce(limite_inscripcion, inicio)` |
| `situacion` | La primera que se cumpla: `cancelada`, `realizada` (`ahora >= inicio`), `cerrada` (`ahora >= límite efectivo`), `completa` (`inscritos >= aforo`), `abierta` |
| `motivo_no` | Nulo si está apuntada o puede apuntarse; si no, la situación, o `solo_socios` si está abierta y no es socia |
| Organizador vigente | Designación sin revocar y cuenta activa |

## Validación de la entrada

Textos recortados, sin caracteres de control; los de una línea, sin saltos. Fechas `AAAA-MM-DDTHH:MM` en hora
peninsular. Errores 400 con el nombre del campo que ve la persona.

| Campo | Etiqueta | Límites |
|---|---|---|
| `titulo` | título | 3–120, una línea |
| `inicio` | fecha y hora de salida | Año de 2000 a 2100; posterior a ahora al crear y al cambiarla |
| `limite_inscripcion` | límite de inscripción | Año de 2000 a 2100; ≤ salida; posterior a ahora al crear |
| `punto_encuentro` | punto de encuentro | 3–200, una línea |
| `responsable` | responsable | 2–120, una línea |
| `recorrido` | recorrido | 3–1.000 |
| `distancia_km` | distancia | 0,01–300, hasta dos decimales |
| `desnivel_m` | desnivel | Entero, 0–20.000 |
| `dificultad` | dificultad | `baja`, `media`, `alta` |
| `ritmo` | ritmo | 2–120, una línea |
| `descripcion` | descripción | Hasta 2.000 |
| `recomendaciones` | recomendaciones | Hasta 1.000 |
| `aforo` | plazas | Entero 1–500 o nulo |
| `gpx_id` | track GPX | Suelto y subido por quien guarda, o el que ya tiene la quedada |
| `audiencia` | quién puede verla | `socios`, `cuentas` |
| `motivo` | motivo | 3–500 |
