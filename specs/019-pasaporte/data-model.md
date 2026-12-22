# Data model: Feature 019 · Pasaporte

Migración `0017_pasaporte` sobre `0016_ventajas`: tres tablas nuevas y una columna en `ajustes_area`. Aditiva,
sin sembrar nada (FR-048) y con `downgrade` completo. Decisiones en [research.md](research.md).

## `solicitudes_vinculo` (nueva)

| Columna | Tipo | Notas |
|---|---|---|
| `id` | integer, PK | |
| `cuenta_id` | FK `cuentas`, `RESTRICT` | la baja borra antes las solicitudes (R16) |
| `carrera_edicion_id` | FK `carreras_edicion`, `SET NULL`, nulo | R1 |
| `edicion_anio` | integer | copia |
| `prueba` | varchar(150) | copia del nombre |
| `dorsal` | varchar(30) | no vacío; el de la clasificación |
| `comentario_privado` | varchar(1000), `''` | |
| `estado` | varchar(20), `'pendiente'` | `pendiente`, `requiere_informacion`, `aprobada`, `rechazada` |
| `nota_interna` | varchar(500), nulo | solo el panel |
| `motivo_resolucion` | varchar(500), nulo | lo lee el solicitante |
| `resuelta_por` | FK `administradores`, `SET NULL`, nulo | |
| `resuelta_en` | timestamptz, nulo | |
| `version` | integer, `1` | |
| `creado_en`, `actualizado_en` | timestamptz | |

Restricciones: `estado_valido`; `dorsal_no_vacio`; `prueba_no_vacia`; `resuelta_con_fecha` (`resuelta_en` no
nulo si y solo si está aprobada o rechazada); `rechazo_con_motivo`.

Índices: `(estado, creado_en)`; `(cuenta_id)`; `(carrera_edicion_id)`; único parcial `(cuenta_id,
carrera_edicion_id) WHERE estado IN ('pendiente', 'requiere_informacion')`.

## `aclaraciones_vinculo` (nueva, R2)

| Columna | Tipo | Notas |
|---|---|---|
| `id` | integer, PK | orden de la conversación |
| `solicitud_id` | FK `solicitudes_vinculo`, `CASCADE` | |
| `pregunta` | varchar(500) | no vacía |
| `pedida_por` | FK `administradores`, `SET NULL`, nulo | |
| `pedida_en` | timestamptz | |
| `respuesta` | varchar(1000), nulo | no vacía |
| `respondida_en` | timestamptz, nulo | |

Restricciones: `pregunta_no_vacia`; `respuesta_completa` (`respuesta` y `respondida_en`, los dos o ninguno).
Índice único parcial `(solicitud_id) WHERE respondida_en IS NULL`.

## `vinculos_resultado` (nueva)

| Columna | Tipo | Notas |
|---|---|---|
| `id` | integer, PK | el de la participación en la API del corredor (R15) |
| `cuenta_id` | FK `cuentas`, `RESTRICT` | |
| `carrera_edicion_id` | FK `carreras_edicion`, `SET NULL`, nulo | R1 |
| `resultado_id` | bigint, FK `resultados`, `SET NULL`, nulo | nulo en revisión |
| `solicitud_id` | FK `solicitudes_vinculo`, `CASCADE`, única | |
| `estado` | varchar(12), `'vigente'` | `vigente`, `en_revision` |
| `dorsal`, `nombre_oficial`, `tiempo`, `posicion`, `categoria`, `estado_deportivo` | los de `resultados` | copia de lo contrastado |
| `importada_en_origen` | timestamptz | `clasificaciones.importada_en` al aprobar |
| `aprobado_por` | FK `administradores`, `SET NULL`, nulo | |
| `aprobado_en` | timestamptz | |
| `en_revision_desde` | timestamptz, nulo | |
| `version` | integer, `1` | |
| `creado_en`, `actualizado_en` | timestamptz | |

Restricciones: `estado_valido`; `en_revision_sin_fila` (`estado = 'vigente' OR resultado_id IS NULL`);
`en_revision_con_fecha` (`en_revision_desde` no nulo si y solo si está en revisión).

Índices únicos: parcial `(resultado_id) WHERE resultado_id IS NOT NULL`; `(cuenta_id, carrera_edicion_id)`.
Índice `(estado, en_revision_desde)`.

## `ajustes_area` (existente)

`pasaporte_acceso` varchar(10), `'cerrado'`, con `CHECK` en `cerrado`, `cuentas`, `socios`.

## Valores derivados

### Situación de una solicitud en el panel (R20)

`en_revision` si está aprobada y su vinculación está en revisión; si no, su estado. `por_atender` = `pendiente`
o `en_revision`.

### Participación

Vinculación `vigente` con `resultado_id`, y su clasificación publicada. Todo se lee de `resultados`,
`carreras_edicion`, `carreras` y `ediciones` en cada consulta.

| Dato | Regla |
|---|---|
| `terminada` | puesto no nulo y estado que no lo contradice (R7) |
| `km`, `desnivel` | nulo si es 0 |
| `ritmo` | segundos / km, si está terminada, con tiempo `H:MM:SS` y km (R9) |
| `puesto_categoria` | R8 |
| `diploma` | `terminada` |

### En pausa

Las demás vinculaciones: `en_revision`, o `sin_publicar` si la vinculación es vigente y la clasificación no
está publicada. Solo año, prueba y dorsal de la copia (FR-031).

### Resumen (solo terminadas)

Ediciones distintas; pruebas; suma de km y desnivel conocidos (nulo si no se conoce ninguno), con cuántas
pruebas quedan fuera de cada suma.

## Validación

| Campo (API) | Regla | Etiqueta del error |
|---|---|---|
| `clasificacion` | publicada y no solidaria | prueba |
| `dorsal` | 1–30, una línea, existente en ella | dorsal |
| `comentario` | hasta 1.000 | información para la revisión |
| `respuesta` | 1–1.000 | respuesta |
| `decision` | una de las tres | decisión |
| `resultado_id` | entero; de la clasificación de esa prueba | fila de la clasificación |
| `evidencia` | `true` al aprobar y confirmar | evidencia de la organización |
| `motivo` | 3–500 al rechazar, pedir aclaración o retirar | texto para el solicitante |
| `nota_interna` | hasta 500; ausente = se conserva, vacía = se borra | nota interna |
| `pasaporte_acceso` | uno de los tres | acceso al Pasaporte |

Los textos se recortan. El dorsal no admite saltos; ninguno admite otros caracteres de control.

## Transiciones

```text
Solicitud:   (enviar) → pendiente ⇄ requiere_informacion      pedir aclaración / responder
             pendiente | requiere_informacion → aprobada      crea la vinculación vigente
             pendiente | requiere_informacion → rechazada
             aprobada → rechazada                             retirar: borra la vinculación
Vinculación: vigente → en_revision                            sustituir, borrar o reasignar la clasificación
             en_revision → vigente                            confirmar una fila
             vigente | en_revision → (borrada)                retirar, o baja de la cuenta
```

## Tablas existentes

`clasificaciones`, `resultados`, `carreras_edicion` y `cuentas` no cambian de forma.
