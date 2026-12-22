# Data model: Feature 018 · Empresas colaboradoras y ventajas para socios

Migración `0016_ventajas` sobre `0015_avisos`: dos tablas nuevas y ninguna columna en las existentes.
Aditiva, sin sembrar nada (FR-035) y con `downgrade` completo. Decisiones en [research.md](research.md).

## `fichas_colaborador` (nueva, R1)

| Columna | Tipo | Notas |
|---|---|---|
| `id` | integer, PK | |
| `entidad_id` | FK `entidades`, `RESTRICT`, única | el servicio exige `tipo = 'colaborador'` |
| `descripcion` | varchar(1000), `''` | |
| `direccion` | varchar(200), `''` | |
| `contacto_correo` | varchar(254), nulo | reglas del correo de la 013 |
| `contacto_telefono` | varchar(25), nulo | reglas del teléfono de la 013 |
| `orden` | integer, `0` | en el directorio del área; distinto de `entidades.orden` |
| `habilitada` | bool, `false` | |
| `archivada_en` | timestamptz, nulo | |
| `version` | integer, `1` | |
| `creado_en`, `actualizado_en` | timestamptz | |

Restricciones: `orden_no_negativo` (`orden >= 0`) y `archivada_sin_habilitar`
(`archivada_en IS NULL OR NOT habilitada`).

## `ventajas` (nueva)

| Columna | Tipo | Notas |
|---|---|---|
| `id` | integer, PK | |
| `ficha_id` | FK `fichas_colaborador`, `RESTRICT` | no cambia tras crearla (FR-018) |
| `titulo` | varchar(120) | no vacío |
| `descripcion` | varchar(1000), `''` | |
| `tipo_beneficio` | varchar(10) | `porcentaje`, `importe`, `regalo`, `condicion` |
| `valor` | varchar(80) | no vacío; se muestra tal cual |
| `condiciones` | varchar(2000) | no vacío |
| `codigo` | varchar(60), nulo | reservado; nunca vacío |
| `ambito` | varchar(120), nulo | «Dónde se aplica» |
| `imagen` | varchar(2200), nulo | `/media/<clave>` de una imagen (R7) |
| `plan_id` | FK `planes_socio`, `RESTRICT`, nulo | nulo = todas las modalidades |
| `inicio` | timestamptz | medianoche peninsular del primer día (R4) |
| `fin` | timestamptz, nulo | medianoche siguiente al último día; nulo = no caduca |
| `publicada` | bool, `false` | |
| `orden` | integer, `0` | dentro de su empresa |
| `version` | integer, `1` | |
| `creado_en`, `actualizado_en` | timestamptz | |

Restricciones: `tipo_beneficio_valido`, `titulo_obligatorio`, `valor_obligatorio`,
`condiciones_obligatorias`, `codigo_no_vacio`, `fin_posterior` (`fin > inicio`) y `orden_no_negativo`.

Índice: `(ficha_id, orden)`.

## Valores derivados

### Estado de una ventaja (R3; FR-015)

| Estado | Condición, por este orden | Texto | Motivo en el panel |
|---|---|---|---|
| `borrador` | sin publicar | Borrador | «Aún no está publicada.» |
| `caducada` | `fin <= ahora` | Caducada | «Terminó el {último día}.» |
| `programada` | `inicio > ahora` | Programada | «Empieza el {primer día}.» |
| `oculta` | ficha sin habilitar o archivada | No se ve | «La empresa no está habilitada en el área.» o «La empresa está archivada.» |
| `visible` | en otro caso | Visible | — |

### Estado de una empresa

`archivada` si tiene `archivada_en`; si no, `habilitada` o `deshabilitada`.

### Visible para un socio (FR-016)

`estado = 'visible'` **y** (`plan_id` nulo **o** su código es el de la anualidad vigente). Además, la
petición exige membresía y cuenta activas en ese instante.

### Orden (FR-022)

Empresas: `orden`, nombre sin mayúsculas, `id`. Ventajas: `orden`, `creado_en`, `id`.

## Validación

| Campo (API) | Regla | Etiqueta del error |
|---|---|---|
| `nombre` | 1–150, los de la 009 | nombre |
| `logo` | obligatorio al crear; `/media/` de imagen, `/reused/` o `https://` | logotipo |
| `web` | vacío o `https://` sin credenciales | enlace web |
| `descripcion`, `direccion` | hasta 1.000 y 200 | descripción, dirección |
| `correo`, `telefono` | vacío o las reglas del perfil | correo de contacto, teléfono de contacto |
| `orden` | entero de 0 a 9.999 | orden |
| `titulo`, `valor`, `condiciones` | 1–120, 1–80 y 1–2.000 | título, beneficio, condiciones |
| `codigo`, `ambito` | hasta 60 y 120; vacío = nulo | código, dónde se aplica |
| `tipo_beneficio` | uno de los cuatro | tipo de beneficio |
| `modalidad` | `base`, `colaborador` o nulo | modalidad |
| `desde`, `hasta` | días de 2000 a 2100; `hasta` nulo o `>= desde` | primer día, último día |

Los textos se recortan. Los de una línea no admiten saltos; ninguno admite otros caracteres de control (R17).

## Transiciones

```text
Empresa:  (alta) → deshabilitada ⇄ habilitada
          deshabilitada | habilitada → archivada → (recuperar) → deshabilitada
Ventaja:  (alta) → sin publicar ⇄ publicada        el resto del estado lo dan las fechas y la empresa
```

## Tablas existentes

`entidades`, `planes_socio`, `anualidades` y `socios` no cambian de forma. El área puede crear una entidad de
tipo `colaborador` y cambiar su nombre, logotipo, web y `publicada`, subiendo su `version`.
