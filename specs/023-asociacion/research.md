# Research: Feature 023 · Boletín, documentos y transparencia

Decisiones técnicas, con su motivo y lo que se descartó. Parte de los archivos privados (020), el patrón de borrador de las
campañas (022) y el de listado y ficha del área.

## R1 · Una sola regla de visibilidad

- **Decisión**: `publicaciones.visible_sql(es_socio)`: `estado = 'publicada'` y `audiencia = 'cuentas'`, o cualquier
  audiencia si es socio vigente (`membresia.socio_vigente`, calculado en la petición). La usan la sección, los ejercicios,
  el resumen, los listados, el detalle y `puede_descargar`.
- **Motivo**: FR-003 y SC-003. Con una regla por pantalla, un cambio en una abriría un hueco en otra.
- **Sin memoria intermedia**: cada petición lee la base, así que retirar vale desde el `commit` (FR-017).

## R2 · Dos archivos por publicación, cada uno para lo suyo

- **Decisión**: `adjunto_id` (PDF) y `foto_id`, únicos, sobre `archivos_privados` con `recurso_tipo = 'publicacion'`, que
  ya admite su `CHECK`. `?para=` gana `publicacion` (PDF) y `foto`. `adjuntar` recibe el tipo de contenido que espera el
  hueco: un PDF no entra como foto ni al revés (FR-031).
- **Permiso**: el archivo cuelga de la publicación **y** la publicación lo tiene en uno de los dos huecos, y es visible
  (R1). Los dos enlaces tienen que coincidir, como en la 020.
- **Descartado**: un `recurso_tipo` nuevo para la foto. Obligaría a cambiar el `CHECK` y una tabla ya en uso, y el permiso es
  el mismo.

## R3 · La foto se rehace al subirla

- **Decisión**: `services/fotos.py:preparar(datos)` con Pillow:
  - solo JPEG, PNG y WebP, comprobado por contenido; de una animación, el primer fotograma;
  - se rechaza por encima de 50 megapíxeles **antes** de descomprimirla;
  - se endereza según su orientación, se reduce a 1.600 px de lado y se pasa a sRGB;
  - se pinta sobre una imagen nueva, blanca, y se guarda como JPEG: no hereda ubicación, comentarios ni perfiles.
- **Se guarda** solo el resultado, sin el nombre del archivo original y con su ancho y su alto en `analisis`, para que la
  página no salte al cargarla.
- **Motivo**: FR-009 y SC-006. Es lo que faltaba para admitir fotos (P37). Borrar metadatos del original deja pasar los que no
  se conozcan; copiar solo los píxeles, no.
- **Pillow** se declara en `pyproject.toml`: ya estaba en la imagen por ReportLab, y usarla sin declararla se rompería el día
  que ReportLab la soltara.
- **Descartado**: hacerlo en el navegador (no se puede exigir) y servirla por `/media` (pública).

## R4 · El PDF no se toca

- **Decisión**: se comprueba su cabecera (`%PDF-`), se guarda y se entrega idéntico, como descarga y con `nosniff`.
- **Motivo**: un acta firmada deja de serlo si se modifica. Limpiar sus metadatos lo haría. Por eso la pantalla pide
  revisarlo (FR-008).

## R5 · Estados y borrado

- **Decisión**: `borrador → publicada ⇄ retirada`. `publicada_en` es la última vez que se publicó; `retirada_en` y
  `motivo_retirada` se vacían al volver a publicarla: la historia completa está en la auditoría.
- **Borrar**: solo borradores y retiradas (409 si está publicada). En una transacción se sueltan sus archivos y se borra la
  fila; después del `commit` se borran los objetos. Si falla el almacenamiento, los recoge `limpiar-privados`.

## R6 · Completa para publicar

- **Decisión**: `lo_que_falta(publicacion, partidas)` devuelve todo lo que falta, en el orden del formulario. La usan
  publicar (409 con la lista) y editar una publicada (400: no puede quedarse incompleta). El panel la recibe en la ficha y lo
  dice antes de pulsar.
- **Motivo**: FR-012 y FR-015 son la misma regla en dos momentos. El patrón es `campanas.lo_que_falta`.

## R7 · Ampliar la audiencia

- **Decisión**: `confirma_audiencia` en publicar y en editar. Hace falta si la publicación va a quedar **visible para todas
  las cuentas y no lo estaba**; sin ella, 400 con su explicación.
- **Motivo**: FR-016 pide una decisión explícita también fuera de la pantalla. Una regla sobre el resultado sirve para los
  dos caminos.
- **Descartado**: guardar quién aprueba cada audiencia: hay un solo nivel de administrador y ya consta en la auditoría.

## R8 · Un resumen publicado por ejercicio

- **Decisión**: índice único parcial `(ejercicio) WHERE tipo = 'resumen_economico' AND estado = 'publicada'`. Antes de
  guardar se busca el otro, para poder decir cuál es; si dos personas coinciden, el índice rechaza a la segunda y se traduce al
  mismo 409.
- **Motivo**: FR-029. La consulta sola deja pasar a dos a la vez.

## R9 · Conceptos e importes

- **Decisión**: `partidas` viaja entera en cada guardado, y las filas se sustituyen en la transacción de la publicación,
  numeradas por su posición. El total y los porcentajes no se guardan ni se reciben.
- **Entrada**: el panel convierte «1.234,56» a céntimos con texto y enteros, sin coma flotante; la API solo admite enteros.
- **Motivo**: SC-005. Con hasta 30 filas, compararlas una a una no aporta nada y complica el orden.

## R10 · La sección, en una petición

- **Decisión**: `GET /api/area/asociacion?ejercicio=` devuelve los ejercicios, el elegido, su resumen y las diez primeras
  filas del boletín y de los documentos. `GET /api/area/asociacion/publicaciones?tipo=` da las siguientes.
- **Ejercicios**: el año en curso (Europe/Madrid) más los de lo **visible** para esa persona. Uno que no está en la lista se
  trata como si no se hubiera pedido: el más reciente con contenido o, sin él, el año en curso.
- **SC-009**: como todo sale de `visible_sql`, la respuesta de quien no es socio no depende de lo reservado. `es_socio` es lo
  único que cambia el texto (FR-024, FR-025).
- **Descartado**: tres peticiones. Serían tres esperas y tres errores posibles para una pantalla.

## R11 · Fecha y ejercicio

- **Decisión**: `fecha` es un día (`date`), sin hora ni zona: es la del documento. `ejercicio`, un entero de 2000 a 2100. No se
  exige que coincidan: la memoria de 2025 se aprueba en 2026.
- **Orden**: `fecha DESC, id DESC`.

## R12 · Editar

- **Decisión**: el patrón de la 022: el `PATCH` cambia solo los campos que llegan, y un nulo explícito vacía el ejercicio, la
  categoría o un archivo. Con la fila bloqueada y `version` (409). Los archivos sustituidos se borran tras el `commit`.
- **Orden de bloqueo**: publicación → archivo.
- **Lo que no toca**: `tipo` no se admite en la edición. `categoria` solo vale en documentos, `partidas` en resúmenes y
  `foto_id` en el boletín: en los demás, 400.
- **Descripción de la foto**: se comprueba al guardar, también en un borrador: es el momento en que se tiene delante.

## R13 · Vista previa

- **Decisión**: `GET …/publicaciones/{id}/vista-previa` devuelve **la misma salida** que recibe el socio, y el panel la pinta
  con **el mismo componente**, `VistaPublicacion`, que recibe de dónde salen los archivos (`/api/area/archivos/` o
  `/api/admin/area/archivos/`).
- **Motivo**: FR-013. Una vista previa hecha aparte acaba siendo distinta. Lo no guardado no sale: el botón lo dice.

## R14 · El anillo

- **Decisión**: SVG propio, con los conceptos en el orden de la tabla desde las doce y un hueco de 2 px entre ellos. La leyenda
  es la propia tabla: cada fila lleva el color y el **número** que se lee en su tramo.
  - Con más de cinco conceptos con importe, los cinco mayores van aparte y el resto comparte el número 6, en gris.
  - Un tramo de menos del 6 % no lleva número dentro; lo sitúan el orden y la tabla.
  - Con menos de dos conceptos con importe, no hay gráfico (FR-026).
- **Accesible**: el SVG es decorativo (`aria-hidden`), porque la tabla que está al lado dice lo mismo y más.
- **Colores**: `#b64b24`, `#2c6cb5`, `#957000`, `#8d3f94` y `#0c7f59`, con `#66716b` para el resto. Pasan el validador de
  paletas, también donde el anillo se cierra: distancia mínima entre vecinos de 8 con daltonismo y 23 sin él, y al menos 4,5:1
  con el blanco del fondo y del número. El primero es el naranja de la web.
- **Porcentajes**: con un decimal, calculados de los céntimos, y rotulados como aproximados si no suman 100.

## R15 · Rendimiento

- **Decisión**: índices `(estado, tipo, fecha)` y `(ejercicio)`. Los listados no llevan el cuerpo. La foto sale de una
  petición propia, con su sesión.
- Se mide con 500 publicaciones en una base temporal (SC-007).

## R16 · Diferencias con la ficha

| Ficha | Aquí | Motivo |
|---|---|---|
| `imagen` | `foto_id` y `foto_alt` | Es un archivo privado y necesita su descripción |
| Sin campo para el motivo | `motivo_retirada` | La base común pide motivo al retirar y la ficha del panel lo dice |
| `PATCH` publica y retira | `/publicar` y `/retirar` | Como en rutas y campañas: cada una con sus datos |
| «Pendiente de publicación» para todos | Solo para socios | A los demás podría mentirles o revelarles algo (FR-025) |
| Sin borrado en la API | `DELETE` de lo no publicado | Su §13 lo pide como acción aparte |
