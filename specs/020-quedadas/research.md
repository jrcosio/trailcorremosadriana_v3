# Research: Feature 020 · Quedadas: entrenamientos, inscripción y archivos privados

Decisiones técnicas, con su motivo y lo que se descartó. Parte de los archivos (003), las cuentas (013), la
membresía (014), la cola de correo (013 y 017) y el patrón de listado y ficha del panel (014–019).

## R1 · Un prefijo reservado en el mismo almacenamiento

- **Decisión**: los archivos privados se guardan con la clave `privado/<32 hex>.<ext>`, en el mismo volumen
  (`/data/media/privado/`) y en el mismo *bucket*. `storage/local.py` amplía su validación a
  `^(privado/)?[0-9a-f]{32}\.(…)$` y crea la carpeta al guardar. `storage/s3.py` no cambia.
- **Motivo**: `/media` solo sirve claves planas que estén en `archivos`, y una clave privada no cumple ninguna de
  las dos cosas. Al estar en el mismo volumen, `backup.sh` y `restore.sh` los incluyen sin tocar producción
  (FR-047), y no hay otra variable que configurar.
- **Descartado**: `PRIVADO_DIR` con volumen propio (la ficha lo daba como ejemplo): otra variable, otro volumen y
  otra copia que alguien puede olvidar, sin ganar aislamiento, porque quien sirve es la misma API.

## R2 · Registro aparte y permiso por el recurso padre

- **Decisión**: `archivos_privados` guarda metadatos y `(recurso_tipo, recurso_id)`. `services/archivos_privados.py`
  no sabe de quedadas: valida, guarda, adjunta, suelta y limpia. Quién puede leer lo decide una función por tipo
  de recurso, registrada en `api/area_archivos.py` (`{"quedada": quedadas.puede_descargar}`). Sin función o sin
  recurso, 404.
- **Motivo**: FR-042. La 021 y la 023 añaden la suya sin tocar el servicio ni la ruta.
- **Doble enlace**: `quedadas.gpx_id` es la referencia; `recurso_id`, el permiso. Se escriben en la misma
  transacción, y para leer se exige que coincidan.

## R3 · Sustituir un track lo borra

- **Decisión**: al sustituirlo o quitarlo, el archivo se suelta (`recurso_id` a nulo) en la transacción y, tras el
  `commit`, se borra: primero el objeto y luego la fila. Si el almacenamiento falla, queda la fila suelta para la
  limpieza del operador; la edición ya está guardada y no falla.
- **Motivo**: quien quita un track que empieza en su casa espera que desaparezca. Borrar antes el objeto es lo
  contrario de `archivos.borrar_huerfanos`, y a propósito: así nunca queda un objeto sin fila que lo recuerde.
- **Limpieza**: `python -m app.cli limpiar-privados [--horas 24] [--borrar]`, con la confirmación «BORRAR». Cada
  archivo se bloquea y se vuelve a comprobar antes de borrarlo, por si alguien lo adjunta a la vez (FR-046).

## R4 · Una sola regla de visibilidad

- **Decisión**: `quedadas.quien(db, cuenta_id, ahora)` resuelve una vez por petición si la persona es socia
  vigente y si es organizadora. `visible_sql(quien)` es la única condición que decide qué quedadas existen para
  ella: por audiencia, por organizarla o por tener una plaza confirmada. La agenda y la ficha usan la misma.
- **Lo que se entrega** depende del motivo: nombres y track, solo por audiencia o por organizarla (FR-008).

## R5 · Quién es organizador

- **Decisión**: hay designación sin revocar **y** la cuenta está activa. `designaciones.vigente` en Python y
  `designaciones.vigente_sql` en consultas. `deps_area.requiere_organizador` (403) solo guarda la creación y la
  subida; lo demás comprueba en el servicio que la quedada sea suya y responde 404.
- **Motivo**: FR-003, FR-004 y FR-019. Una cuenta suspendida no puede entrar, así que sus quedadas necesitan al
  panel.

## R6 · Apuntarse: la fila de la quedada manda

- **Decisión**: `apuntar` bloquea la cuenta con `FOR KEY SHARE`, después la quedada con `FOR UPDATE`, y solo
  entonces toma la hora y cuenta las plazas confirmadas. Un único `commit`. El recuento nunca se guarda: se cuenta.
- **Motivo**: FR-013 y FR-015. La hora se toma **con el bloqueo**: quien esperó en la cola no entra con la hora de
  llegada. Contar evita un contador que pueda desviarse; con decenas de plazas y un índice parcial no cuesta nada.
- **Orden de las comprobaciones**: existe para esa persona (404) → ya apuntada (situación actual) → cancelada →
  ya salió → plazo → queda plaza (409) → es socia (403). Así repetir la orden nunca da error (FR-014), tampoco a
  quien dejó de ser socio, y el motivo es siempre el mismo que enseña la ficha: primero la situación de la quedada
  (R8), que es igual para todos, y después lo que depende de la persona.
- **Por eso** la ruta no usa `requiere_socio`, como decía la ficha: la comprobación vive en el servicio.

## R7 · Orden de bloqueo

- **Decisión**: cuenta → quedada → inscripción o archivo.
  - Apuntarse y cancelar la plaza: `FOR KEY SHARE` de la propia cuenta y `FOR UPDATE` de la quedada.
  - Editar y cancelar la quedada: `FOR KEY SHARE` de la cuenta de su organizador, y la quedada.
  - La baja ya tiene su cuenta con `FOR UPDATE`; cambia el responsable de sus quedadas y sus inscripciones.
- **Motivo**: insertar un correo o una inscripción toma `FOR KEY SHARE` de la cuenta por la clave foránea. Con
  `FOR UPDATE` en el alta, alguien que cancela su plaza mientras se cancela la quedada acabaría en interbloqueo.
  Con `KEY SHARE`, solo la baja espera, y quien la hace no puede ser a la vez quien tiene la quedada.
- **La baja no bloquea las quedadas donde solo está inscrita**: liberar plazas nunca puede superar el aforo.
- **Se anota en** `BASE_COMUN` §6.

## R8 · Situaciones derivadas

- **Decisión**: `situacion` ∈ `cancelada`, `realizada`, `cerrada`, `completa`, `abierta`, en ese orden de
  prioridad. `realizada` si `ahora >= inicio`; `cerrada` si `ahora >= coalesce(limite_inscripcion, inicio)`;
  `completa` si hay aforo y no quedan plazas. Para la persona, `motivo_no` es esa situación o `solo_socios`.
- **Motivo**: la base común ya dice que se derivan. Un proceso que las guarde llegaría tarde.
- **Frontera**: intervalos semiabiertos, como las anualidades (014). En el instante exacto del límite ya no se
  admite.

## R9 · Editar con el formulario entero; cancelar, aparte

- **Decisión**: `PATCH` recibe todos los campos y `version`. Cancelar es `POST …/cancelar` con `motivo` y
  `version`.
- **Diferencia**: la ficha cancela por `PATCH`. Son dos operaciones con reglas, confirmación, auditoría y
  consecuencias distintas; juntas, un `motivo` de más cancelaría una quedada. Sigue el patrón de `suspender` y
  `revocar`.

## R10 · Fechas

- **Decisión**: el formulario envía `AAAA-MM-DDTHH:MM` sin zona, que `services/fechas.py:a_instante` interpreta en
  hora peninsular. La API devuelve ISO UTC y el navegador lo pinta en Europe/Madrid. Se rechaza una fecha con zona y
  un año fuera de 2000–2100, como en las ventajas (018): a medio escribir, «0027» es una fecha válida y, como límite,
  se guardaba y dejaba la ficha en blanco.
- **Motivo**: es lo que hace la fecha del evento (004). Quien organiza desde otra zona horaria escribe la hora a la
  que hay que estar en Cosío.

## R11 · Nombres con consentimiento

- **Decisión**: `GET …/inscritos` lee `cuentas.visible_en_listados` en la misma consulta que cuenta las plazas y
  devuelve los nombres con `carnets.titular` («Javier L.», P24), por orden de inscripción, y `sin_nombre`.
- **Motivo**: FR-029 y FR-031. El filtro va en SQL: lo que no se puede ver no llega a salir de la base. Retirar el
  consentimiento vale desde la siguiente consulta.
- **Páginas** de 100, como el resto de listados.

## R12 · El correo de cancelación

- **Decisión**: `cancelar` encola en su transacción una plantilla `quedada_cancelada` por plaza confirmada, con
  clave única `quedada:<id>:cancelada:<cuenta>`. No pasa por `avisos`, que es de la cuota, ni por la franja de 9 a
  21 h (P32), que es de los recordatorios: una cancelación de última hora tiene que salir ya.
- **A quién**: a las cuentas que no están de baja. Una cuenta suspendida también: puede tener previsto ir.
- **Motivo**: FR-034 y SC-006. La cola ya reintenta y sobrevive a reinicios.

## R13 · Subida

- **Decisión**: la lectura en bloques de `api/archivos.py` pasa a una función `leer_subida(request)` que usan las
  tres rutas de subida. `POST /api/area/archivos` y `POST /api/admin/area/archivos` admiten solo GPX
  (`archivos.es_gpx`) y devuelven `{id, nombre, tamano}`. Caddy aplica a las dos el máximo de 11 MB.
- **Motivo**: un solo sitio para el límite y los errores. `/api/upload` no cambia de comportamiento; sus pruebas
  siguen igual.

## R14 · Descarga

- **Decisión**: `GET` y `HEAD /api/area/archivos/{id}` con `Cache-Control: private, no-store`, `nosniff`,
  `Content-Security-Policy: default-src 'none'; sandbox` y `Content-Disposition: attachment` con el nombre
  original en ASCII. Sin `ETag`: una respuesta 304 confirmaría que el archivo existe a quien ya no puede verlo.
- **Panel**: `GET /api/admin/area/archivos/{id}`, con la sesión del panel y sin mirar la audiencia.

## R15 · Baja de la cuenta

- **Decisión**: `quedadas.por_baja` se llama desde `cuentas.dar_de_baja`: cierra la designación, cancela las
  plazas de quedadas publicadas que no han salido y pone «Trail Peñasagra» como responsable de las que organizó.
  `organizador_id` se conserva: apunta a una cuenta ya anonimizada y permite saber que se quedó sin organizador.
- **Listado operativo**: una cuenta de baja aparece como «Cuenta dada de baja».

## R16 · Panel

- **Decisión**: secciones «Quedadas» (listado, ficha, alta y edición) y «Organizadores». Para designar se busca con
  el listado de cuentas que ya existe (`GET /api/admin/area/cuentas?q=…&estado=activa&verificada=true`).
- **Filtro** `situacion`: `proximas`, `pasadas`, `canceladas`, `sin_organizador` y `todas`. Las tres primeras no se
  solapan y suman `todas`. `sin_organizador` son las próximas publicadas cuyo organizador ya no lo es; las creadas
  por el panel no cuentan.
- **Liberar una plaza**: `POST …/participantes/{inscripcion}/liberar` con motivo (FR-037).

## R17 · Rutas del navegador

- **Decisión**: `Area.tsx` reconoce `entrenamientos/{id}` y `entrenamientos/{id}/editar` con un identificador
  numérico. En Caddy, una expresión regular propia admite solo esas formas; cualquier otra da 404 real.
- **Destino de vuelta**: `destinoSeguro` ya admite esas direcciones; se vuelve a la ficha tras acceder.

## R18 · Formulario compartido

- **Decisión**: `area/lib/quedadas.ts` tiene los tipos, los valores iniciales, la validación y el cuerpo que se
  envía; `area/componentes/FormularioQuedada.tsx`, los campos. Lo usan el editor del corredor y el del panel, que
  aportan su cliente, su subida y su marco.
- **Motivo**: son los mismos 16 campos con las mismas reglas. El panel ya reutiliza componentes del área (018).

## R19 · Rendimiento

- **Decisión**: índices `quedadas (inicio, id)`, `inscripciones_quedada (quedada_id) WHERE estado = 'confirmada'`,
  único `(quedada_id, cuenta_id)` e `inscripciones_quedada (cuenta_id)`. Los recuentos de una página se piden en
  una consulta agregada, no por fila.

## R20 · Auditoría

- **Decisión**: `organizador.designado`, `organizador.revocado` (sobre la cuenta), `quedada.creada`,
  `quedada.editada`, `quedada.cancelada` y `quedada.plaza_liberada`, con el actor que sea. Revocar, cancelar y
  liberar llevan su motivo, como las suspensiones. Editar anota qué campos cambiaron, no sus valores.

## R21 · Diferencias con la ficha

| Ficha | Aquí | Por qué |
|---|---|---|
| `PUT …/yo` con `requiere_socio` | La comprueba el servicio | R6: repetir la orden no puede dar error |
| Cancelar por `PATCH` | `POST …/cancelar` | R9 |
| `PRIVADO_DIR` de ejemplo | Prefijo en el mismo volumen | R1 |
| Panel: solo consultar participantes | Además, liberar una plaza | US10 y FR-037 |
| `organizador_id` a nulo en la baja | Se conserva | R15 |
| — | `GET /api/admin/area/quedadas/{id}` y `GET /api/area/quedadas/{id}/inscritos` paginado | Ficha del panel y base común §4.2 |
