# 020 · `quedadas` — Entrenamientos, inscripción y archivos privados

| | |
|---|---|
| Entrega | 3 · Comunidad |
| Depende de | 014 |
| Láminas | [06 · Quedadas](../imagen_mockup/06-quedadas.png), [11 · Operaciones](../imagen_mockup/11-operaciones.png) («Participantes») |
| Origen | Funcional §1 (organizador designado), §3 «Entrenamientos y quedadas», §4 (entrega 3); técnica §1 (archivos privados), §4.1 (designación), §4.11 (quedada, archivo privado), §10.2 (actividades, organizador, `files`), §12 |
| Lectura obligatoria | [BASE_COMUN.md](../BASE_COMUN.md) §7 y §11; `backend/app/storage/`, `backend/app/services/archivos.py`, `backend/app/api/media.py` |

## 1. Resumen y valor

Los socios salen a entrenar juntos todo el año. Un organizador designado publica una quedada
desde el móvil, los socios se apuntan con un toque y, si las plazas son limitadas, la última no
se la llevan dos personas. Esta feature crea además los **archivos privados**, que hoy no
existen: todo lo que se sube se sirve público por `/media`.

## 2. Alcance

Incluye:

- **Archivos privados**: `archivos_privados`, almacenamiento con prefijo reservado (local y S3),
  subida validada y descarga autorizada que revalida el permiso del recurso padre.
- `quedadas`, `inscripciones_quedada` y `designaciones_organizador`.
- Agenda ordenada por próxima salida, ficha, «Me apunto» y «Cancelar mi plaza».
- Editor para el organizador (alta y edición desde el móvil), listado operativo y cancelación
  con motivo.
- Panel: **Quedadas** (todas, con sus inscritos) y **Organizadores** (designar y revocar).

Fuera de alcance:

- Biblioteca de rutas → 021 (aquí la quedada lleva sus propios datos de recorrido y su GPX).
- Calendario personal (exportar a calendario) y avisos generales de cambios: ampliaciones no
  planificadas.
- Lista de espera, valoraciones, chat y compartir en redes.
- Mapa interactivo: la CSP no admite teselas externas.

## 3. Actores

Socio vigente, antiguo socio (solo para cancelar su plaza), organizador designado y
administración.

## 4. Historias candidatas

| US | Prioridad | Historia | Prueba independiente |
|---|---|---|---|
| US1 | P1 | Como administrador designo a un corredor como organizador y puedo revocarlo. | La designación tiene fecha, actor y revocación; no depende de la cuota. |
| US2 | P1 | Como organizador creo una quedada desde el móvil con fecha y hora, punto de encuentro, recorrido, distancia, desnivel, dificultad, ritmo, recomendaciones, aforo y GPX opcional. | A 360 px se completa sin desplazamiento horizontal; aparece en la agenda. |
| US3 | P1 | Como socio veo la agenda por próxima salida y la ficha con inscritos y aforo. | Las quedadas pasadas no aparecen en «Próximas». |
| US4 | P1 | Como socio pulso «Me apunto» y confirmo mi plaza si queda aforo; «Cancelar mi plaza» la libera. | Dos peticiones simultáneas a la última plaza: una confirmada y recuento correcto; cancelar y reintentar recupera el cupo. |
| US5 | P1 | Como socio descargo el GPX; nadie sin permiso puede hacerlo. | El enlace copiado en otra sesión o probado contra `/media` no descarga. |
| US6 | P2 | Como organizador consulto el listado operativo de mi quedada y la cancelo indicando el motivo. | La cancelación conserva el listado, retira el botón de alta y muestra el motivo. |
| US7 | P2 | Como socio veo el recuento de inscritos y solo los nombres de quienes han consentido. | Un inscrito sin consentimiento cuenta pero no aparece por su nombre. |
| US8 | P2 | Como socio, si el plazo terminó, el grupo está completo o la quedada se canceló, la ficha me explica el motivo. | Cada caso muestra su texto y no ofrece el alta. |
| US9 | P2 | Como organizador edito mi quedada; no puedo dejar el aforo por debajo de los inscritos. | Reducirlo por debajo responde 409. |
| US10 | P3 | Como administrador gestiono cualquier quedada y sus inscritos desde el panel. | Las rutas del panel son equivalentes y usan la sesión de administrador. |

## 5. Reglas de negocio

Quedada:

- Fecha y hora peninsular (Europe/Madrid), guardada con zona. Límite de inscripción opcional; por
  defecto, la hora de salida.
- Aforo opcional y positivo. Sin aforo, no hay tope.
- Audiencia: **socios** por defecto. Ampliarla a cuentas verificadas es una decisión explícita al
  publicar.
- La ficha muestra: fecha y hora, punto de encuentro, responsable, recorrido, distancia y
  desnivel aproximados, dificultad, ritmo, recomendaciones, inscritos, aforo y GPX si lo hay.
- Estados: `publicada` y `cancelada`. «Completa», «plazo cerrado» y «realizada» se derivan.

Inscripción:

- Una inscripción por pareja cuenta–quedada.
- Para apuntarse: **bloquear la fila de la quedada** y, ya con el bloqueo, comprobar fecha,
  aforo y estado; confirmar en la misma transacción. El último cupo es de una sola persona.
- Apuntarse o cancelar **dos veces** devuelve el estado actual, sin error.
- La respuesta de alta y baja lleva el recuento tras el commit.
- Un antiguo socio no puede apuntarse, pero sí cancelar su propia plaza.
- Reducir el aforo por debajo de los inscritos: 409.

Organización:

- Solo un organizador con designación vigente crea quedadas; solo su propietario (o la
  administración) las gestiona. La designación es expresa e independiente de la cuota.
- El listado operativo (todos los inscritos, con nombre) es para el organizador de esa quedada y
  la administración. El resto de socios ve el recuento y los nombres **con consentimiento**
  (`visible_en_listados` de la 013).
- Cancelar exige motivo; conserva el listado para poder informar a los inscritos y retira el
  alta.
- Revocar una designación no borra las quedadas ya creadas: pasan a gestionarse desde el panel.

Archivos privados:

- Registro **separado** de `archivos`; clave interna con prefijo reservado; metadatos de tipo,
  tamaño, propietario y recurso.
- Validación de contenido con las reglas existentes (bytes mágicos, GPX con `defusedxml`, límite
  de tamaño).
- `GET` y `HEAD` autorizados en FastAPI: se comprueba la sesión y se **revalida el recurso
  padre** (la quedada sigue publicada y el solicitante pertenece a su audiencia).
- Respuesta con `Cache-Control: private, no-store`, `nosniff` y descarga como adjunto.
- Las claves privadas no existen para `/media` ni aparecen en ninguna respuesta de contenido
  público. El limpiador de huérfanos de `archivos` no las toca; los privados tienen el suyo.

## 6. Modelo de datos (propuesta)

`archivos_privados` — `id` (BigInt), `clave` (única, con prefijo), `tipo`, `tamano`, `sha256`,
`nombre_original`, `recurso_tipo` (`quedada`, `ruta`, `publicacion`), `recurso_id` (anulable
hasta asociarlo), `subido_por_cuenta` (FK `SET NULL`), `subido_por_admin` (FK `SET NULL`),
`creado_en`. Índice `(recurso_tipo, recurso_id)`.

`designaciones_organizador` — `id`, `cuenta_id` (FK), `concedida_por`, `concedida_en`,
`revocada_por`, `revocada_en`, `motivo`. Índice único parcial `(cuenta_id) WHERE revocada_en IS
NULL`.

`quedadas` — `id`, `organizador_id` (FK a `cuentas`, `SET NULL`), `responsable` (nombre
visible), `titulo`, `descripcion`, `inicio`, `limite_inscripcion`, `punto_encuentro`,
`recorrido`, `distancia_km`, `desnivel_m`, `dificultad` (`baja`, `media`, `alta`), `ritmo`,
`recomendaciones`, `aforo` (`CHECK aforo > 0` si no es nulo), `gpx_id` (FK a
`archivos_privados`, `SET NULL`), `audiencia`, `estado`, `motivo_cancelacion`, `cancelada_en`,
`version`, fechas. Índice `(inicio)`.

`inscripciones_quedada` — `id` (BigInt), `quedada_id` (FK), `cuenta_id` (FK), `estado`
(`confirmada`, `cancelada`), `creada_en`, `cancelada_en`. Única `(quedada_id, cuenta_id)`.

Migración: `0018_quedadas` (el número depende del orden real).

## 7. API

| Método y ruta | Acceso | Entrada → salida |
|---|---|---|
| `GET /api/area/quedadas` | Audiencia de la quedada | Agenda paginada por próxima salida; `pasadas=1` para el histórico |
| `GET /api/area/quedadas/{id}` | Audiencia | Ficha con aforo, recuento, mi inscripción y si puedo apuntarme (con el motivo si no) |
| `PUT /api/area/quedadas/{id}/yo` | `requiere_socio`, escritura | → mi estado y recuento; 409 si completa, fuera de plazo o cancelada |
| `DELETE /api/area/quedadas/{id}/yo` | Sesión (también antiguo socio), escritura | → mi estado y recuento |
| `GET /api/area/quedadas/{id}/inscritos` | Audiencia | Recuento y nombres con consentimiento |
| `POST /api/area/quedadas` | `requiere_organizador`, escritura | Alta |
| `PATCH /api/area/quedadas/{id}` | Propietario, escritura | Campos + `version`; cancelar con `motivo` |
| `GET /api/area/quedadas/{id}/participantes` | Propietario | Listado operativo |
| `POST /api/area/archivos` | `requiere_organizador`, escritura | Subida GPX → `{id}` |
| `GET`, `HEAD /api/area/archivos/{id}` | Según el recurso padre | Archivo; 404 si no tiene permiso |
| `GET`, `POST /api/admin/area/quedadas`; `PATCH /quedadas/{id}`; `GET /quedadas/{id}/participantes` | Panel | Equivalentes en el ámbito del panel |
| `GET /api/admin/area/organizadores`; `POST /organizadores`; `POST /organizadores/{id}/revocar` | Panel, escritura, auditado | Designación |
| `POST /api/admin/area/archivos`; `GET /api/admin/area/archivos/{id}` | Panel | Subida y descarga desde el panel |

`GET /api/area/yo` se amplía con `organizador: true|false`.

## 8. Pantallas

- `/area-penasagra/entrenamientos`: «Próximas quedadas» con fecha, título, distancia, desnivel y
  lugar; botón «Organizar quedada» solo para organizadores.
- `/area-penasagra/entrenamientos/{id}`: ficha con datos, **Descargar GPX**, **Me apunto** o
  **Cancelar mi plaza**, e inscritos.
- `/area-penasagra/entrenamientos/nueva` y `/{id}/editar`: editor móvil.
- `/admin/area-penasagra/quedadas`, `/quedadas/{id}` y `/organizadores`.

Divergencias de las láminas ya resueltas:

- **06**: la barra «Quedadas, Organizar, Rutas, Participantes» no existe; se usa la navegación
  del área. Las pestañas «Detalles / Participantes / Ruta» pueden conservarse como secciones de
  la ficha. Los inscritos aparecen abreviados («Javier L.») para todos: en realidad solo se
  muestran los que han consentido; el resto cuenta sin nombre. El icono de compartir se elimina.
  Al editor le faltan responsable, recorrido, distancia, desnivel, dificultad, ritmo,
  recomendaciones, límite de inscripción y GPX. Las fotos de cada quedada no están en la
  especificación (ver §13). «Rutas» es la 021.
- **11 «Participantes»**: es el listado operativo de una quedada; lleva nombre completo, estado
  y fecha de inscripción. La barra lateral lo sitúa en «Inscripciones», que es otra cosa: va en
  «Área Peñasagra · Quedadas».

## 9. Integración con el código existente

- `backend/app/storage/__init__.py` define `Almacenamiento` (`guardar`, `leer`, `borrar`) y
  `main.py:108` crea `app.state.almacenamiento`. `storage/local.py:10` solo admite claves planas
  y `storage/s3.py` no valida la clave. Se añade una segunda instancia o un prefijo reservado
  **dentro del adaptador**, manteniendo la validación de la clave.
- `backend/app/services/archivos.py`: se reutilizan `detectar_tipo` (l. 47), `es_gpx` (l. 35),
  `sanear_nombre` (l. 62) y el límite `upload_max_bytes`. **No** se reutiliza `guardar_subida`
  (escribe en `archivos` con `subido_por` de administrador).
- `backend/app/api/media.py` no se toca; se añade una prueba de que una clave privada da 404.
- `backend/app/api/archivos.py` es el patrón de lectura en bloques con corte por tamaño.
- Caddy: el límite de cuerpo de `/api/upload` (11 MB) se aplica también a las rutas nuevas de
  subida.
- `compose.s3.yaml` y las pruebas con moto cubren el prefijo privado.
- `infra/scripts/backup.sh` y `restore.sh` deben incluir los archivos privados (se verifica en
  esta feature y se ensaya en la 025).
- Backend nuevo: `models/quedadas.py`, `models/archivos_privados.py`, `services/quedadas.py`,
  `services/archivos_privados.py`, `api/area_quedadas.py`, `api/area_archivos.py`,
  `api/admin_area_quedadas.py`; `deps_area.requiere_organizador`.

## 10. Seguridad y privacidad

- El permiso de un archivo se decide por su recurso padre **en cada petición**.
- Los nombres de otros socios solo con consentimiento; el teléfono nunca se muestra a otros
  socios.
- Designar y revocar organizadores queda auditado.
- Un organizador no ve ni gestiona quedadas ajenas (404).

## 11. Aceptación

Casos de la técnica §12 que cierra: dos solicitudes para la última plaza; archivo privado y
audiencia (parte del GPX).

Del recorrido de la entrega 3: crear quedada desde móvil → disputar la última plaza → cancelar
inscripción → consultar inscritos autorizados.

Propios: límite exacto del plazo de inscripción; apuntarse dos veces no duplica; restauración de
una copia recupera los GPX privados; con S3, el objeto privado no es accesible por `/media`.

## 12. Configuración y operación

- Directorio o prefijo de archivos privados (por ejemplo, `PRIVADO_DIR` en local; prefijo fijo en
  S3). Volumen de Compose si el directorio es distinto del de `media`.
- Orden de operador para listar y limpiar archivos privados sin recurso.

## 13. Decisiones para `clarify` y datos pendientes

| Decisión | Recomendación |
|---|---|
| ¿Se avisa por correo a los inscritos cuando se cancela una quedada? | Sí, un correo transaccional de cancelación con el motivo; los cambios menores no se notifican. |
| ¿Foto por quedada? | No en esta feature; la 021 puede aportar la de la ruta. |
| ¿Puede el organizador ver el teléfono de los inscritos? | No; solo nombre y apellidos. |
| ¿Hasta cuándo se puede cancelar la plaza? | Hasta la hora de salida. |
| ¿Quedadas en borrador? | No: se publican al guardar; se corrigen editando. |
| ¿Puede un organizador que no es socio apuntarse a quedadas ajenas? | No: apuntarse exige ser socio vigente. |

Pendiente de la asociación: **quiénes serán organizadores** y la **audiencia por defecto** de las
actividades (socios, salvo decisión explícita).

## 14. Texto para `/speckit-specify`

```text
Feature 020 «quedadas»: entrenamientos y quedadas de socios, con archivos privados.

Los socios del Área Peñasagra consultan una agenda de quedadas ordenada por próxima salida. Cada
ficha muestra fecha y hora peninsular, punto de encuentro, responsable, recorrido, distancia y
desnivel aproximados, dificultad, ritmo, recomendaciones, inscritos, aforo y, si existe, un track
GPX descargable. Con «Me apunto» el socio confirma una plaza si queda aforo; ante dos peticiones
simultáneas, la última plaza es de una sola persona. «Cancelar mi plaza» la libera. Si el plazo
terminó, el grupo está completo o la quedada se canceló, la ficha lo explica. Un antiguo socio
conserva la posibilidad de cancelar su plaza.

Un organizador es un corredor designado expresamente por la administración, con independencia de
la cuota. Crea y edita quedadas desde el móvil, consulta el listado operativo de las suyas y
puede cancelarlas indicando el motivo; la cancelación conserva el listado y retira el alta. El
resto de socios ve el recuento de inscritos y solo los nombres de quienes han dado su
consentimiento para figurar en listados. Las actividades son para socios por defecto; ampliar la
audiencia es una decisión explícita. La administración gestiona quedadas, inscritos y
designaciones desde el panel.

Los tracks y demás archivos reservados son privados: solo se descargan con una sesión que tenga
permiso sobre la quedada, el enlace copiado en otra sesión no sirve y nunca se sirven por el
canal público de imágenes de la web.

Calendario personal y avisos generales de cambios quedan como ampliaciones posteriores.

Detalle: docs/socios/features/020-quedadas.md y docs/socios/BASE_COMUN.md.
```
