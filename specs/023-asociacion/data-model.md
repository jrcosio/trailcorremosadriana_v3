# Data Model: Feature 023 · Boletín, documentos y transparencia

Migración `0021_asociacion` sobre `0020_articulos`: dos tablas nuevas. No cambia ninguna tabla ni fila existente ni siembra
nada (FR-036): el `CHECK` de `archivos_privados.recurso_tipo` ya admite `publicacion` desde la 020. `downgrade` suelta antes
sus archivos (`recurso_id` a nulo), para que `limpiar-privados` borre también los objetos, y quita las tablas.

## `publicaciones`

| Columna | Tipo | Reglas |
|---|---|---|
| `id` | Integer, identidad | PK |
| `tipo` | String(20) | `CHECK IN ('boletin', 'documento', 'resumen_economico')`. No cambia nunca |
| `categoria` | String(20), nulo | `CHECK IN ('estatutos', 'acta', 'convocatoria', 'memoria', 'otro')` y solo si `tipo = 'documento'` |
| `ejercicio` | Integer, nulo | `CHECK 2000..2100` |
| `titulo` | String(200) | No vacío |
| `fecha` | Date | La del contenido (R11) |
| `extracto` | String(500) | Por defecto, vacío |
| `cuerpo` | Text | `CHECK` hasta 50.000 caracteres; por defecto, vacío |
| `foto_id` | FK `archivos_privados`, `SET NULL` | Único. Solo si `tipo = 'boletin'` |
| `foto_alt` | String(200) | Por defecto, vacío |
| `adjunto_id` | FK `archivos_privados`, `SET NULL` | Único |
| `audiencia` | String(10) | `CHECK IN ('socios', 'cuentas')`, por defecto `socios` |
| `estado` | String(10) | `CHECK IN ('borrador', 'publicada', 'retirada')`, por defecto `borrador` |
| `publicada_en` | timestamptz, nulo | Nulo solo en borrador. La última vez que se publicó |
| `retirada_en` | timestamptz, nulo | No nulo solo si está retirada |
| `motivo_retirada` | String(500), nulo | No nulo solo si está retirada |
| `autor_id` | FK `administradores`, `SET NULL` | Quien la creó |
| `version` | Integer | Desde 1 |
| `creado_en`, `actualizado_en` | timestamptz | |

Una publicada cumple además (`CHECK completa`) lo de FR-012 que depende solo de la fila y no de sus archivos ni partidas:
ejercicio y cuerpo en el boletín, categoría en un documento y ejercicio en un resumen.

Índices: `(estado, tipo, fecha)`, `(ejercicio)` y único parcial `(ejercicio) WHERE tipo = 'resumen_economico' AND estado =
'publicada'` (FR-029).

## `partidas_ejercicio`

| Columna | Tipo | Reglas |
|---|---|---|
| `id` | Integer, identidad | PK |
| `publicacion_id` | FK `publicaciones`, `CASCADE` | |
| `concepto` | String(120) | No vacío |
| `importe_centimos` | Integer | `CHECK 0..1.000.000.000` |
| `orden` | Integer | `CHECK >= 0`. Única `(publicacion_id, orden)` |

## `archivos_privados`

Sin cambios de esquema. Los de `recurso_tipo = 'publicacion'` son un PDF o una foto en JPEG. En la foto, `analisis` guarda
`{"ancho": 1600, "alto": 1067}` y `nombre_original` es nulo (R3).

## Transiciones

```text
(nada) ──crear──► borrador ──publicar──► publicada ⇄ retirada      (editar, en los tres)
                     └──────── borrar ◄──────────────────┘
Archivo:  suelto ──guardar──► adjunto ──sustituir, quitar o borrar la publicación──► borrado
```

## Valores derivados

| Valor | Regla |
|---|---|
| Visible | `estado = 'publicada'` y (`audiencia = 'cuentas'` o es socio vigente) (R1) |
| Ejercicios | El año en curso y los de lo visible, de mayor a menor |
| Ejercicio elegido | El pedido, si está en la lista; si no, el mayor con contenido visible; si no, el año en curso |
| Documentos de un ejercicio | Los de ese ejercicio y los que no llevan ninguno |
| `total_centimos` | Suma de las partidas |
| `falta` | Lo de FR-012 que no tiene, en el orden del formulario (R6) |

## Validación de la entrada

Textos recortados, sin caracteres de control; los de una línea, sin saltos. Errores 400 con el nombre del campo que ve la
persona.

| Campo | Etiqueta | Límites |
|---|---|---|
| `tipo` | tipo de publicación | `boletin`, `documento`, `resumen_economico`; solo al crear |
| `titulo` | título | 3–200, una línea |
| `fecha` | fecha | Un día, de 2000 a 2100 |
| `ejercicio` | ejercicio | Entero, 2000–2100, o nulo |
| `categoria` | categoría | Una de las cinco, o nulo; solo en documentos |
| `extracto` | extracto | Hasta 500 |
| `cuerpo` | texto | Hasta 50.000 |
| `audiencia` | quién puede verla | `socios`, `cuentas` |
| `adjunto_id` | archivo PDF | Suelto, PDF, subido para una publicación por quien guarda, o el que ya tiene, o nulo |
| `foto_id` | foto | Igual, con una foto; solo en el boletín |
| `foto_alt` | descripción de la foto | Hasta 200, una línea; obligatoria si hay foto |
| `partidas` | conceptos | Hasta 30; solo en resúmenes |
| `partidas[].concepto` | concepto | 2–120, una línea, sin repetir salvo mayúsculas |
| `partidas[].importe_centimos` | importe | Entero, 0–1.000.000.000 |
| `motivo` | motivo | 3–500 |
| `confirma_audiencia` | — | Verdadero si pasa a verla cualquier cuenta (R7) |
