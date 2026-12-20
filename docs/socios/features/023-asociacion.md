# 023 · `asociacion` — Boletín, documentos y transparencia

| | |
|---|---|
| Entrega | 5 · Asociación |
| Depende de | 014 (audiencia de socios) y 020 (archivos privados) |
| Láminas | [08 · Asociación](../imagen_mockup/08-asociacion.png), [11 · Operaciones](../imagen_mockup/11-operaciones.png) («Publicaciones») |
| Origen | Funcional §3 «Asociación y transparencia», §4 (entrega 5); técnica §1 (noticias y `/media` públicos), §4.11 (contenido de asociación, archivo privado), §10.2 (`association`, `files`), §12 |
| Lectura obligatoria | [BASE_COMUN.md](../BASE_COMUN.md); ficha [020](020-quedadas.md) §5 «Archivos privados» |

## 1. Resumen y valor

El socio sabe qué hace la asociación y en qué se gasta el dinero: lee el boletín interno,
descarga estatutos, actas, convocatorias y memorias, y ve el destino de las aportaciones de cada
ejercicio. Un editor publica todo desde el panel con borrador, vista previa y retirada, y un
documento retirado deja de ser accesible al instante.

## 2. Alcance

Incluye:

- `publicaciones` de tres tipos: entrada del **boletín**, **documento** oficial y **resumen
  económico** por ejercicio, con sus `partidas_ejercicio`.
- Estados borrador, publicada y retirada; audiencia; adjunto privado opcional.
- Sección Asociación del área: impacto por ejercicio, boletín y documentación, con filtro por
  ejercicio.
- Panel: **Publicaciones** (lista, editor, vista previa, publicar, retirar).

Fuera de alcance:

- Las noticias públicas de la web (`/noticias`) y la sección pública de solidaridad
  (`/solidaridad`): no cambian. Esta última sigue siendo el destino abierto de «Corremos por
  Adriana».
- Enviar el boletín por correo → 024.
- Contabilidad, presupuestos y conexión con los pagos del área: los importes los teclea un
  editor a partir de la memoria aprobada.
- Comentarios, votaciones y asambleas en línea.

## 3. Actores

Socio vigente, corredor verificado (solo lo que su audiencia permita) y administración (editor).

## 4. Historias candidatas

| US | Prioridad | Historia | Prueba independiente |
|---|---|---|---|
| US1 | P1 | Como editor creo una publicación con título, fecha, tipo, ejercicio, audiencia y adjunto opcional, la guardo en borrador y la previsualizo. | El borrador no aparece en ninguna respuesta del área. |
| US2 | P1 | Como editor publico y retiro. | Publicar la hace visible a su audiencia; retirar corta el acceso al detalle y al adjunto de inmediato. |
| US3 | P1 | Como socio consulto estatutos, actas, convocatorias y memorias según mi audiencia y descargo el documento. | El enlace copiado en otra sesión, o probado contra `/media`, no descarga. |
| US4 | P1 | Como socio leo las entradas del boletín interno. | Lista por fecha descendente; cada entrada se abre con su contenido. |
| US5 | P2 | Como socio veo, por ejercicio, el destino de las aportaciones, con importes solo cuando han sido aprobados. | Un ejercicio sin memoria publicada muestra «Pendiente de publicación». |
| US6 | P2 | Como editor preparo el resumen económico de un ejercicio con sus conceptos e importes. | Los importes no se ven hasta publicar; se guardan en céntimos. |
| US7 | P2 | Como corredor que no es socio no veo lo reservado a socios. | Listado, detalle y archivo aplican el mismo filtro. |
| US8 | P3 | Como editor corrijo una publicación ya publicada con control de versión. | Dos ediciones simultáneas → 409. |

## 5. Reglas de negocio

- Tipos: `boletin`, `documento` (con categoría: estatutos, acta, convocatoria, memoria u otro) y
  `resumen_economico`.
- Audiencia: **socios** por defecto. Ampliarla a cuentas verificadas es una decisión explícita
  de publicación. No hay audiencia pública en esta sección.
- El filtro de audiencia y de publicación se aplica **igual** al listado, al detalle y al
  fichero.
- Estados: `borrador` → `publicada` → `retirada` (y de vuelta a publicada). Solo `publicada` es
  visible fuera del panel.
- Retirar corta el acceso **inmediatamente**: el enlace anterior al detalle o al adjunto deja de
  funcionar en la siguiente petición.
- El adjunto es un archivo privado (020): su permiso se revalida contra la publicación en cada
  descarga.
- Resumen económico: importes aprobados por concepto, asociados a un ejercicio. **Importes y
  destinos aparecen únicamente después de la aprobación editorial** (la publicación). Sin
  resumen publicado, el ejercicio muestra «Pendiente de publicación».
- Hay como mucho un resumen económico publicado por ejercicio.
- No se inventa ningún importe, concepto ni documento: la sección arranca vacía.
- El gráfico de reparto es un SVG propio con una tabla equivalente accesible; si los importes no
  permiten un reparto con sentido, se muestra solo la tabla.

## 6. Modelo de datos (propuesta)

`publicaciones` — `id`, `tipo`, `categoria` (solo documentos), `ejercicio` (año, anulable),
`titulo`, `fecha`, `extracto`, `cuerpo`, `imagen` (anulable), `audiencia` (`socios`,
`cuentas`), `estado`, `adjunto_id` (FK a `archivos_privados`, `SET NULL`), `publicada_en`,
`retirada_en`, `autor_id` (FK a `administradores`, `SET NULL`), `version`, fechas. Índices
`(estado, tipo, fecha)` y `(ejercicio)`. Índice único parcial `(ejercicio) WHERE tipo =
'resumen_economico' AND estado = 'publicada'`.

`partidas_ejercicio` — `id`, `publicacion_id` (FK `CASCADE`), `concepto`, `importe_centimos`
(`≥ 0`), `orden`. Única `(publicacion_id, orden)`.

Migración: `0021_asociacion` (el número depende del orden real).

## 7. API

| Método y ruta | Acceso | Entrada → salida |
|---|---|---|
| `GET /api/area/asociacion` | Verificada; filtra por audiencia | `ejercicio`, `tipo`, paginación → boletín, documentos y resúmenes visibles; lista de ejercicios |
| `GET /api/area/asociacion/{id}` | Según audiencia | Detalle; 404 si no está publicada o no pertenece a la audiencia |
| `GET /api/area/archivos/{id}` (020) | Según la publicación | Adjunto |
| `GET`, `POST /api/admin/area/publicaciones` | Panel | Lista con filtros; alta en borrador |
| `GET /api/admin/area/publicaciones/{id}`, `PATCH /publicaciones/{id}` | Panel, escritura | Editor + `version`; publicar y retirar (auditado) |
| `GET /api/admin/area/publicaciones/{id}/vista-previa` | Panel | Cómo la verá la audiencia |
| `POST /api/admin/area/archivos` (020) | Panel | Subida del PDF adjunto |

## 8. Pantallas

- `/area-penasagra/asociacion`: selector de ejercicio; «Destino de las aportaciones» con gráfico
  y tabla; «Boletín interno»; «Documentación» con **Descargar**.
- `/area-penasagra/asociacion/{id}`: entrada del boletín o documento.
- `/admin/area-penasagra/publicaciones` y su editor.

Divergencias de las láminas ya resueltas:

- **08**: «Asociación» aparece en el menú principal de la web; en realidad es uno de los cinco
  destinos del área. Los conceptos del gráfico («Organización del evento», «Actividades de la
  asociación», «Comunicación y difusión») y los ejercicios son inventados. La foto de la entrada
  del boletín es opcional. La «Memoria anual» y los «Estatutos» son ejemplos de documento.
- **11 «Publicar contenido»**: faltan fecha, ejercicio, cuerpo, categoría del documento,
  **Guardar borrador**, **Vista previa** y **Retirar**; el editor del resumen económico necesita
  además la tabla de conceptos e importes.

## 9. Integración con el código existente

- `noticias` (`backend/app/models/noticias.py:21`) es el patrón de contenido con borrador y
  publicación, pero es **público**: no se reutiliza la tabla ni `/api/content`. Sí sirven de
  referencia el formato del cuerpo y el editor del panel.
- Reutiliza de la 020: `archivos_privados` y su descarga autorizada; de la 014: `requiere_socio`.
- `/api/content` y `/media`: prueba explícita de que no exponen publicaciones ni adjuntos.
- Backend nuevo: `models/publicaciones.py`, `services/publicaciones.py`,
  `api/area_asociacion.py`, `api/admin_area_publicaciones.py`.
- Frontend: pantallas en `src/area/pantallas/`, componente de gráfico en SVG sin librerías.

## 10. Seguridad y privacidad

- Un acta puede contener datos personales: nunca sale por canales públicos y su descarga exige
  sesión y audiencia.
- Publicar y retirar quedan auditados.
- El PDF se valida con las reglas existentes y se sirve como adjunto con `private, no-store`.

## 11. Aceptación

Caso de la técnica §12 que cierra: archivo privado y audiencia (copiar el enlace en otra sesión o
intentar usar `/media` no descarga el acta; retirarla corta el acceso inmediatamente).

Del recorrido de la entrega 5: guardar un acta privada en borrador → publicar → descargar con
sesión válida → retirar → comprobar que el enlace anterior deja de dar acceso.

Propios: una cuenta no socia no ve lo de audiencia «socios» ni en el listado ni por URL directa;
un ejercicio sin resumen muestra «Pendiente de publicación»; el gráfico tiene alternativa
accesible y axe pasa.

## 12. Configuración y operación

Sin variables ni servicios nuevos.

## 13. Decisiones para `clarify` y datos pendientes

| Decisión | Recomendación |
|---|---|
| Formato del cuerpo | Texto con párrafos, como las noticias actuales; sin HTML libre. |
| ¿Limitar un documento a una modalidad (solo Colaborador)? | No por ahora: audiencias `socios` y `cuentas`. |
| ¿Varios adjuntos por publicación? | Uno; si hacen falta más, varias publicaciones. |
| ¿Se conserva el archivo al retirar? | Sí: retirar no borra; el borrado es una acción aparte y confirmada. |
| Representación del reparto | Gráfico de anillo en SVG con tabla; solo tabla si hay un único concepto. |

Pendiente de la asociación: **persona responsable de revisar adjuntos e importes**, las
**audiencias** de cada tipo de documento y los **documentos e importes reales**. La apertura del
módulo depende de las dos primeras.

## 14. Texto para `/speckit-specify`

```text
Feature 023 «asociacion»: boletín interno, documentación y transparencia de la asociación.

Un editor de la asociación publica desde el panel entradas del boletín, documentos oficiales
(estatutos, actas, convocatorias, memorias) y resúmenes económicos por ejercicio, cada uno con
título, fecha, audiencia y un adjunto opcional. Puede guardar un borrador, previsualizarlo,
publicarlo y retirarlo. Lo reservado tiene audiencia de socios por defecto; ampliarla es una
decisión explícita de publicación.

El socio entra en la sección Asociación del área, elige un ejercicio y consulta el destino de las
aportaciones, el boletín interno y la documentación, y descarga los documentos que su audiencia
permite. Los importes y destinos aparecen únicamente tras la aprobación editorial; si aún no hay
memoria de un ejercicio se indica «Pendiente de publicación». El mismo filtro de audiencia y de
publicación se aplica al listado, al detalle y al fichero.

Los adjuntos son privados: solo se descargan con una sesión válida de la audiencia, el enlace
copiado en otra sesión no sirve, nunca se sirven por el canal público de imágenes, y al retirar
una publicación el enlace anterior deja de dar acceso de inmediato.

Las noticias públicas de la web y la sección pública de solidaridad no cambian: esta última sigue
siendo el destino abierto de «Corremos por Adriana».

Detalle: docs/socios/features/023-asociacion.md y docs/socios/BASE_COMUN.md.
```
