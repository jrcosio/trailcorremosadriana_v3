# Research: Feature 019 · Pasaporte: vinculación revisada, historial y diploma

Decisiones técnicas, con su motivo y lo que se descartó. Parte de las clasificaciones (006), las cuentas (013),
la membresía (014), los ajustes del área (017) y el patrón de listado y ficha del panel (014–018).

## R1 · El expediente apunta a la prueba de una edición, no a la clasificación

- **Decisión**: `solicitudes_vinculo` y `vinculos_resultado` llevan `carrera_edicion_id` (FK a
  `carreras_edicion`, `SET NULL`) en lugar del `clasificacion_id` de la ficha, más una copia del año y del
  nombre de la prueba.
- **Motivo**: hay como mucho una clasificación por prueba y edición. Si se borra y se vuelve a subir es otra
  fila de `clasificaciones`: con `clasificacion_id` a nulo, la vinculación en revisión no sabría contra qué
  confirmarse (FR-037). La prueba de la edición es lo que permanece.
- **Prueba borrada**: queda a nulo y el expediente conserva año y nombre; solo se puede rechazar o retirar.
- **Descartado**: guardar las dos claves (una copia que sincronizar) y buscar por el identificador de texto (el
  administrador lo puede elegir distinto al volver a subirla).

## R2 · Tres tablas

- **Decisión**: `solicitudes_vinculo` (expediente), `aclaraciones_vinculo` (preguntas y respuestas) y
  `vinculos_resultado` (adjudicación, una por solicitud).
- **Motivo**: la ficha propone `nota_revisor` y `respuesta` en la solicitud, que solo guardan la última ronda.
  FR-015 y US8 piden la conversación entera.
- **Retirar** borra la vinculación y deja la solicitud `rechazada` con su motivo. La fila queda libre sin un
  estado más, y el expediente sigue.
- **Descartado**: `JSONB` con la conversación (sin restricciones ni autor referenciado).

## R3 · Garantías en la base

- **Decisión**: índices únicos parciales en `vinculos_resultado`: `(resultado_id) WHERE resultado_id IS NOT
  NULL`, una fila de una sola cuenta; y `(cuenta_id, carrera_edicion_id)`, una vinculación viva por prueba. En
  `solicitudes_vinculo`: `(cuenta_id, carrera_edicion_id) WHERE estado IN ('pendiente',
  'requiere_informacion')`.
- **Diferencia**: la ficha limita la segunda a las vigentes. Se extiende a las que están en revisión: hasta
  que se resuelvan, no tiene sentido pedir otra (FR-008).
- **CHECK** `en_revision_sin_fila`: una vinculación en revisión no retiene ninguna fila. Así otra cuenta puede
  recibirla si el dorsal ahora es suyo.

## R4 · Dónde se invalida

- **Decisión**: `services/vinculos.py:invalidar(db, clasificacion, causa)` pone `en_revision`, vacía
  `resultado_id` y anota `en_revision_desde` en las vinculaciones que apuntan a filas de esa clasificación. Lo
  llaman, dentro de su transacción y con la clasificación ya bloqueada:
  - `_sustituir`, antes de borrar las filas (cubre `guardar` con CSV y `importar_directo`);
  - `guardar`, si cambia la prueba o la edición sin CSV nuevo;
  - `borrar`.
- **Motivo**: FR-036. Es el único sitio por el que pasan el panel y el operador (`app.cli`). Se busca por
  `resultado_id`, no por la prueba, así que alcanza justo a quien apuntaba a esas filas.
- **Área apagada**: no se mira `AREA_ACTIVA`. Una clasificación corregida con el área apagada dejaría si no
  vinculaciones hacia filas borradas.
- **Auditoría**: una fila `vinculos.en_revision` del sistema con el identificador, la causa y cuántas, solo si
  hay alguna.
- **Descartado**: un disparador de PostgreSQL (la lógica quedaría en dos sitios y no sabría la causa) y dejar
  que actúe solo `SET NULL` (perdería el estado y la fecha).

## R5 · Despublicar no invalida

- **Decisión**: la publicación se evalúa al leer. Nada cambia en la vinculación.
- **Motivo**: FR-040. Los datos son los mismos: exigir otra revisión sería trabajo sin riesgo que cubrir.

## R6 · Orden de bloqueo

- **Decisión**: cuenta → clasificación → solicitud → vinculación.
  - Solicitar bloquea la cuenta: serializa el máximo de abiertas y se ordena con la baja.
  - Aprobar y confirmar bloquean la cuenta, la clasificación y la solicitud, y releen la fila elegida después.
  - Sustituir o borrar solo bloquean la clasificación y las vinculaciones.
- **Motivo**: insertar una vinculación necesita la cuenta (clave foránea). Con otro orden, aprobar y dar de baja
  a la vez acabarían en interbloqueo. Bloquear la clasificación hace que una aprobación simultánea a una
  importación encuentre la fila nueva o no encuentre la elegida, nunca una a medias.
- **Se anota en** `BASE_COMUN` §6.

## R7 · Terminada

- **Decisión**: `terminada` = tiene puesto **y** su estado no lo contradice. Se amplía la lista de
  `csv_clasificaciones.NO_CLASIFICADO` con «sin salida», «fuera de control», «no finalizado», «cuarentena» y
  parecidos; se busca la palabra entera en cualquier parte del estado («Descalificado (art. 7)», «DNF km 20»),
  sin tildes, puntos ni mayúsculas.
- **Motivo**: FR-027. El puesto oficial es la señal fiable; el estado es texto libre del CSV («Finalizado»,
  «Retirado», «Sin salida», «Cuarentena» en 2026). Una lista de estados válidos dejaría fuera un «Finisher» o
  un estado vacío.
- **Dónde**: `services/pasaporte.py`, en Python. Son unas pocas participaciones por cuenta.

## R8 · Puesto de categoría

- **Decisión**: `clasificaciones.puesto_categoria_sql(fila)`, junto a `_podio`: 1 + cuántas filas de la misma
  clasificación, categoría y sexo tienen un puesto menor. Nulo si no hay puesto o categoría, o si la
  clasificación distingue sexos y la fila no lo tiene.
- **Motivo**: es `RANK()`, la política de P12, pero para una fila: no obliga a ordenar la clasificación entera
  por cada participación. Las dos reglas viven juntas y una prueba compara la nueva con el podio público y con
  un cálculo independiente (SC-006).
- **Descartado**: llamar a `_podio` (solo da los tres primeros).

## R9 · Ritmo, marcas y sumas

- **Ritmo**: solo con `HH:MM:SS` (o `H:MM:SS`), distancia mayor que cero y prueba terminada. La API da los
  segundos por kilómetro sin redondear y la pantalla los redondea.
- **Un tiempo a cero** («00:00:00», falló el chip) es un tiempo que falta: raya en la tabla, fuera de las marcas
  y omitido en el diploma.
- **Cero es desconocido**: `carreras_edicion.km` y `desnivel` no admiten nulo y su valor inicial es 0. El
  desnivel de una prueba de montaña nunca es cero.
- **Marcas**: se agrupa por `carrera_id` y `km`. Un grupo se muestra con dos o más participaciones terminadas y
  tiempo interpretable. La diferencia es con la edición anterior **del grupo**.
- **Sumas**: solo lo conocido, con cuántas pruebas quedan fuera. Sin ningún dato, nulo (raya), no cero.
- **Se calcula en** el servidor (`services/pasaporte.py`): la regla no se repite en el navegador.

## R10 · Quién puede usar el Pasaporte

- **Decisión**: columna `ajustes_area.pasaporte_acceso` (`cerrado`, `cuentas` o `socios`), por defecto
  `cerrado`. `pasaporte.acceso(db, cuenta_id)` devuelve si puede consultar y si puede solicitar.
  - `socios`: consulta quien tiene o ha tenido una anualidad sin revocar (`membresia.estado` `activa`,
    `caducada` o `suspendida`; `pendiente` es quien aún no ha pagado la primera); solicita y responde quien la
    tiene vigente.
- **Motivo**: la ficha §13 lo lleva a `ajustes_area` si la 017 existe, y existe. El valor inicial, en la spec
  («Clarifications»).
- **`GET /yo/pasaporte`** responde 200 con `acceso` y sin nada más cuando no se puede consultar, para que la
  pantalla explique por qué. Las demás rutas responden 403.
- **Descartado**: variable de entorno (obliga a desplegar para abrirlo).

## R11 · Solicitar

- **Decisión**: `POST /yo/vinculos` recibe `clasificacion` (el identificador público, como pide la ficha),
  `dorsal` y `comentario`. Comprueba, por este orden y con la cuenta bloqueada: acceso, clasificación publicada
  y no solidaria, dorsal existente, vinculación viva, solicitud abierta y máximo de abiertas (10).
- **Dorsal**: se compara como el índice único de `resultados`, `lower(dorsal)`, tras recortar. Se guarda el de
  la clasificación.
- **Límite**: 10 envíos por hora y cuenta (`area:vinculo:<cuenta>`), que cuentan también las respuestas y los
  intentos con un dorsal inexistente. Se registra antes de validar, en su propia transacción.
- **No revelar** (FR-007): la respuesta es la misma tenga o no dueño la fila.

## R12 · Decidir

- **Decisión**: `PATCH /vinculos/{id}` con `decision`: `aprobar`, `pedir_aclaracion` o `rechazar`. `version` es
  la de la solicitud. `evidencia: true` es obligatorio al aprobar y al confirmar, y se comprueba en el
  servidor.
- **Doble adjudicación**: con la clasificación bloqueada se comprueba antes, para nombrar la cuenta que la
  tiene. El índice único queda como última barrera y también responde 409.
- **Fila inexistente**: si la fila elegida ya no está en esa clasificación, 409 y no 404: significa que se ha
  importado otra vez con la ficha abierta.
- **Motivo de rechazo y pregunta**: se guardan en su columna, no en la auditoría. `auditoria.motivo` lo ve
  cualquier administrador en un listado general, y aquí puede llevar datos de otras personas (FR-023).
- **El dorsal tampoco va a la auditoría**: el registro sobrevive a la baja, y un dorsal lleva a un nombre
  publicado.

## R13 · Confirmar y retirar

- **Decisión**: rutas propias sobre la vinculación, como la ficha: `/vinculos-resultado/{id}/confirmar` y
  `/retirar`, con la `version` de la vinculación.
- **Confirmar** renueva la copia contrastada, quién y cuándo, y la fecha de importación.
- **Retirar** vale también para una vigente (FR-022). La ficha solo lo preveía tras una reimportación.

## R14 · Diploma

- **Librería**: `reportlab` 5.2 (BSD). 18 MB instalada con Pillow, sin dependencias del sistema. `fpdf2` 2.9
  (LGPL) ocupa 30 MB por `fonttools`.
- **Tipografías**: Barlow Condensed y Manrope, las aprobadas, en TTF. Se descomprimen una vez desde los WOFF2
  de `frontend/public/fonts` (sin pérdida) y se guardan en `backend/app/recursos/diploma/` con sus licencias
  OFL. Cubren 525 y 678 caracteres: todo el latín, y Manrope, además, griego y cirílico. El nombre va en
  Barlow; si le falta un carácter, en Manrope; y si tampoco está, se escribe su letra base.
- **Se dibuja con** `canvas`, sin plantillas ni marcado: un nombre con `<` se escribe tal cual.
- **Nombre largo**: baja el cuerpo hasta un mínimo y, si no cabe, pasa a dos líneas. Con 200 caracteres
  (el máximo de la base) sigue cabiendo.
- **Logotipo**: el oficial de la cabecera, convertido una vez a PNG.
- **Sin firmas ni cargos** (FR-033). La plantilla oficial de una edición se añadirá cuando exista; no se deja
  un mecanismo sin usar.
- **Descartado**: HTML a PDF (necesita un navegador o bibliotecas del sistema), y generarlo en el navegador
  (cualquiera podría cambiar los datos sin que el servidor autorizara nada).

## R15 · Ruta del diploma

- **Decisión**: `GET /api/area/yo/participaciones/{id}/diploma`, con el identificador de la **vinculación**.
- **Diferencia**: la ficha usa el del resultado. Ese cambia en cada importación; el de la vinculación es
  estable y, de paso, no expone el de la fila.
- **Respuestas**: 404 si no es suya, 409 con el motivo si no cumple los requisitos, 403 si el Pasaporte está
  cerrado, 429 por encima de 30 por hora (`area:diploma:<cuenta>`). `Cache-Control: private, no-store`,
  `attachment` y un nombre sin datos personales: `diploma-2026-trail-27k.pdf`.
- **Pantalla**: el botón lo pide con `fetch` y lo guarda como archivo: un error se lee en su sitio en lugar de
  descargarse.

## R16 · Baja de la cuenta

- **Decisión**: `cuentas.dar_de_baja` borra las solicitudes de la cuenta; aclaraciones y vinculaciones caen en
  cascada.
- **Motivo**: FR-046. La vinculación asocia a la persona con su cuenta: conservarla iría contra la baja (P21).
  El resultado público no es suyo y no cambia.

## R17 · Avisos sin correo

- **Decisión**: `GET /yo` añade `pasaporte: {abierto, por_responder}`; el inicio del área avisa si
  `por_responder > 0`. No hay correos.
- **Motivo**: FR-012 y FR-013. La ficha no los pide, y `services/avisos.py` es solo para la cuota.

## R18 · Acceso desde las clasificaciones

- **Decisión**: `GET /api/area/sesion` añade `pasaporte: bool` (abierto o no), también sin sesión. La página de
  clasificaciones usa `consultarSesion`, que ya hace la cabecera y comparte la petición en curso. El destino
  «Pasaporte» del área pasa a ser un enlace con el mismo dato.
- **Motivo**: FR-041. No añade peticiones y con el área apagada (404) la página queda igual.
- **Enlace**: a `/area-penasagra/pasaporte`. Sin sesión, el área ya lleva al acceso con el destino, y de ahí al
  registro.

## R19 · Aviso en el panel de clasificaciones

- **Decisión**: `GET /api/admin/area/vinculos-resultado` da cuántas vinculaciones hay en revisión y cuántas
  vigentes por clasificación. `ClassificationManager` lo pide solo si `areaActiva`; si falla o no hay ninguna,
  no pinta nada.
- **Motivo**: FR-039. `GET /api/content?admin=1` no recibe datos del área (`BASE_COMUN` §4.2).

## R20 · Listado del panel

- **Decisión**: cada solicitud tiene una **situación**: su estado o, si está aprobada con la vinculación en
  revisión, `en_revision`. Los filtros son las cinco situaciones, `por_atender` (pendientes y en revisión, por
  defecto) y `todas`. Con lo que espera a la administración, lo más antiguo primero; con el resto, lo último.
- **Motivo**: las situaciones no se solapan, así que los números del resumen suman lo mismo que sus listados
  (SC-010).

## R21 · Diferencias con la ficha

| Ficha | Se hace | Por qué |
|---|---|---|
| `clasificacion_id` en las dos tablas | `carrera_edicion_id` | R1 |
| `nota_revisor` y `respuesta` en la solicitud | Tabla de aclaraciones, y `nota_interna` | R2 |
| Una vinculación **vigente** por clasificación | Una, vigente o en revisión | R3 |
| `/yo/resultados/{id}/diploma` | `/yo/participaciones/{id}/diploma` | R15 |
| `retirar` tras una reimportación | También sobre una vigente | R13 |
| Conmutador con dos valores | Tres: también `cerrado` | R10 |
| `invalidar_por_clasificacion` en `services/pasaporte.py` | `invalidar` en `services/vinculos.py` | `clasificaciones` la llama y `pasaporte` usa `clasificaciones`: juntas se importarían en círculo |

## R22 · Pruebas e infraestructura

- **Pruebas**: fixtures `base_importada` y los CSV de prueba. Las de concurrencia, con dos conexiones: dos
  aprobaciones de la misma fila, dos decisiones sobre la misma solicitud, aprobar e importar, y solicitar y
  dar de baja. El PDF se lee con `pypdf` (solo en desarrollo).
- **Rendimiento** (SC-009): 1.000 solicitudes y 500 vinculaciones sembradas en la prueba.
- **Navegador**: `verificar-area-pasaporte.mjs` usa una edición ficticia, con su prueba y su clasificación, y lo
  retira todo.
- **Infraestructura**: dos rutas más en la lista cerrada de Caddy. Ninguna variable, servicio ni tarea nueva.
