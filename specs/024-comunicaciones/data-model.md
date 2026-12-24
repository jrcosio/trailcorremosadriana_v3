# Data Model: Feature 024 · Envíos masivos de correo

Migración `0022_envios` sobre `0021_asociacion`: una tabla nueva, tres columnas en `correos` y una en `ajustes_area`. Solo
aditiva: no cambia ninguna fila ni siembra nada (FR-039). `downgrade` cancela y vacía antes los correos de envíos que no han
salido, porque sin sus columnas saldrían como un correo corriente y sin texto. También suelta las claves únicas de todos:
al subir otra vez, los envíos se numeran desde 1 y chocarían con ellas.

## `envios`

| Columna | Tipo | Reglas |
|---|---|---|
| `id` | Integer, identidad | PK |
| `asunto` | String(150) | No vacío |
| `cuerpo` | Text | `CHECK` hasta 10.000 caracteres; por defecto, vacío |
| `categoria` | String(12) | `CHECK IN ('novedades', 'informacion')`, por defecto `novedades` |
| `audiencia` | String(10) | `CHECK IN ('socios', 'modalidad', 'antiguos', 'cuentas')`, por defecto `socios` |
| `plan_id` | FK `planes_socio`, `RESTRICT`, nulo | No nulo solo si `audiencia = 'modalidad'` |
| `publicacion_id` | FK `publicaciones`, `SET NULL`, nulo | Índice |
| `estado` | String(10) | `CHECK IN ('borrador', 'programado', 'enviando', 'enviado', 'detenido', 'cancelado')`, por defecto `borrador` |
| `programado_para` | timestamptz, nulo | Nulo solo en borrador |
| `iniciado_en` | timestamptz, nulo | No nulo solo en `enviando`, `enviado` y `detenido` |
| `terminado_en` | timestamptz, nulo | No nulo solo en `enviado`, `detenido` y `cancelado` |
| `aviso` | String(25), nulo | `CHECK IN ('informacion_desactivada', 'publicacion_no_disponible')` y solo en borrador: por qué volvió |
| `autor_id` | FK `administradores`, `SET NULL` | Quien lo creó |
| `version` | Integer | Desde 1; sube con cada cambio de datos o de estado |
| `creado_en`, `actualizado_en` | timestamptz | |

`CHECK` entre columnas: la información a los socios solo admite `socios` y `modalidad` (FR-009); fuera de borrador, el cuerpo
no está vacío (FR-002).

Índice: `(estado, programado_para)`.

## `correos` (columnas nuevas)

| Columna | Tipo | Reglas |
|---|---|---|
| `envio_id` | FK `envios`, `RESTRICT`, nulo | Un envío con correos no se borra |
| `motivo_omision` | String(20), nulo | `CHECK IN ('cuenta_no_activa', 'sin_verificar', 'fuera_de_audiencia', 'sin_consentimiento', 'detenido')`. No nulo si y solo si es de un envío y está `cancelado` |
| `intentado_en` | timestamptz, nulo | Último intento de entrega de cualquier correo (R6) |

Índices parciales: `(envio_id, estado) WHERE envio_id IS NOT NULL` y `(intentado_en) WHERE intentado_en IS NOT NULL`.

En los de un envío: `plantilla = 'envio'`, `destinatario` y `datos` siempre vacíos (R8) y `clave_unica = 'envio:<envío>:<cuenta>'` (R1).

## `ajustes_area` (columna nueva)

| Columna | Tipo | Reglas |
|---|---|---|
| `informacion_a_socios` | Boolean | Por defecto, `false` (FR-010, P43) |

## Transiciones

```text
(nada) ──crear, duplicar──► borrador ──enviar, programar──► programado ──(worker)──► enviando ──(worker)──► enviado
                              │  ▲                             │   │                    │  ▲                  │
                         borrar  └──── editar, o ya no ────────┘   └─cancelar─►         │  └──── reintentar ──┘
                              ▼        se puede enviar (R4)          cancelado          └─detener─► detenido

Correo de un envío:  pendiente ⇄ enviando ──► enviado | fallido | cancelado (omitido, con su motivo)
                         ▲                                  │
                         └────────── reintentar ────────────┘
```

## Valores derivados

| Valor | Regla |
|---|---|
| Destinatarios | Los `correos` del envío |
| Enviados, fallidos, omitidos | Los suyos en `enviado`, `fallido` y `cancelado` |
| Pendientes | Los suyos en `pendiente` y `enviando` |
| Omitidos por motivo | Agrupados por `motivo_omision` |
| `falta` | Lo que impide enviarlo ahora (R11) |
| `sale_en` | Programado: la primera hora de envío desde `programado_para`. Enviando fuera de horario: las 9:00 siguientes. Si no, nulo |

## Quién recibe (R2)

| | Novedades | Información a los socios |
|---|---|---|
| `socios`: membresía `activa` | Con la casilla | Todos |
| `modalidad`: activa y con ese plan vigente | Con la casilla | Todos |
| `antiguos`: membresía `caducada` | Con la casilla | No se admite |
| `cuentas`: todas | Con la casilla | No se admite |

Siempre, además, cuenta `activa` y correo confirmado. El motivo de quien queda fuera es el primero que se cumple, en este
orden: `cuenta_no_activa`, `sin_verificar`, `fuera_de_audiencia`, `sin_consentimiento`.

## Validación de la entrada

Textos recortados, sin caracteres de control; los de una línea, sin saltos. Errores 400 con el nombre del campo que ve la
persona.

| Campo | Etiqueta | Límites |
|---|---|---|
| `asunto` | asunto | 3–150, una línea |
| `cuerpo` | texto | Hasta 10.000 |
| `categoria` | tipo de envío | Los dos valores |
| `audiencia` | destinatarios | Los cuatro valores |
| `plan_id` | modalidad | Un plan que exista, y solo con `modalidad` |
| `publicacion_id` | publicación enlazada | Una publicada, al elegirla |
| `cuando` | fecha y hora | `AAAA-MM-DDTHH:MM`, en hora peninsular; futura, a un año como máximo |
| `destinatarios` | número de destinatarios | Entero desde 0; tiene que ser el del momento |
| `correo` | dirección de la prueba | Una dirección válida |
