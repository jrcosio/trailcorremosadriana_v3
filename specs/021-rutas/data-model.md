# Data Model: Feature 021 · Biblioteca de rutas

Migración `0019_rutas` sobre `0018_quedadas`: una tabla nueva y dos columnas anulables en tablas del área. No cambia
ninguna fila existente ni siembra nada (FR-033). `downgrade` suelta antes los archivos de tipo `ruta` (`recurso_id` a
nulo), para que `limpiar-privados` borre también sus objetos, y quita las columnas y la tabla. El `CHECK` de
`recurso_tipo` ya admite `ruta` desde la 020.

## `rutas`

| Columna | Tipo | Reglas |
|---|---|---|
| `id` | Integer, identidad | PK |
| `autor_cuenta_id` | FK `cuentas`, `SET NULL` | Con índice. Nulo: la creó el panel |
| `autor_admin_id` | FK `administradores`, `SET NULL` | `CHECK` no los dos a la vez |
| `titulo` | String(120) | No vacío |
| `descripcion` | String(1000) | No vacío |
| `punto_salida` | String(200) | No vacío |
| `distancia_km` | Numeric(5, 2) | `CHECK > 0 AND <= 300` |
| `desnivel_m` | Integer | `CHECK 0..20000` |
| `dificultad` | String(10) | `CHECK IN ('baja', 'media', 'alta')` |
| `wikiloc_url` | String(300), nulo | `CHECK wikiloc_url ~* '^https://([a-z0-9-]+\.)*wikiloc\.com([/?#]\|$)'` |
| `gpx_id` | FK `archivos_privados`, `SET NULL` | Único |
| `estado` | String(10) | `CHECK IN ('publicada', 'retirada')`, por defecto `publicada` |
| `version` | Integer | Desde 1 |
| `creado_en`, `actualizado_en` | timestamptz | |

## `quedadas.ruta_id`

FK `rutas`, `SET NULL`, nulo, con índice. Es de dónde partió la quedada, no de dónde salen sus datos (FR-018).

## `archivos_privados.analisis`

JSONB, nulo. Solo en los de tipo `ruta`; nulo también si no se pudo calcular nada.

```text
{
  "distancia_km": 12.4 | null,
  "desnivel_m": 640 | null,
  "perfil": null | {"minima": 212, "maxima": 1034, "puntos": [[0, 212], [0.06, 215], …]}   # [km, m], 2 a 200
}
```

`perfil` y `desnivel_m` exigen `distancia_km`. No cambia nunca: un track distinto es otro archivo.

## Transiciones

```text
Ruta:     (nada) ──guardar──► publicada ⇄ retirada     (editar, en las dos)
Archivo:  suelto ──guardar la ruta──► adjunto ──sustituir o quitar──► borrado
Copia:    track de la ruta ──copiar──► suelto, de tipo «quedada» ──guardar la quedada──► adjunto
```

## Valores derivados

| Valor | Regla |
|---|---|
| Puede consultar | Socio vigente u organizador vigente (R2) |
| Ve una ruta | Puede consultar y está publicada, o es su autor con designación vigente |
| `autor` | «Ana V.» si `autor_cuenta_id` apunta a una cuenta con `visible_en_listados`; si no, «Organización» |
| `editable` | Es su autor con designación vigente. En el panel, siempre |
| `tiene_track` | `gpx_id` no nulo |
| Próximas quedadas | `ruta_id` = la ruta, publicadas, con salida posterior a ahora y visibles para esa persona (020, `visible_sql`) |
| `quedada.ruta` | `{id, titulo, disponible}`; `disponible` es estar publicada (R7) |

## Validación de la entrada

Textos recortados, sin caracteres de control; los de una línea, sin saltos. Errores 400 con el nombre del campo que ve
la persona.

| Campo | Etiqueta | Límites |
|---|---|---|
| `titulo` | título | 3–120, una línea |
| `descripcion` | descripción del recorrido | 3–1.000 |
| `punto_salida` | punto de salida | 3–200, una línea |
| `distancia_km` | distancia | 0,01–300, hasta dos decimales |
| `desnivel_m` | desnivel | Entero, 0–20.000 |
| `dificultad` | dificultad | `baja`, `media`, `alta` |
| `wikiloc_url` | enlace a Wikiloc | Hasta 300; la expresión de R6 o vacío |
| `gpx_id` | track GPX | Suelto, de tipo `ruta` y subido por quien guarda, o el que ya tiene la ruta |
| `ruta_id` (quedada) | ruta de la biblioteca | De una ruta publicada, la que ya tenía o nulo |
