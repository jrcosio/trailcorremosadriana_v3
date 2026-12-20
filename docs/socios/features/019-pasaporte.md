# 019 · `pasaporte` — Vinculación revisada, historial y diploma

| | |
|---|---|
| Entrega | 2 · Pasaporte |
| Depende de | 013 (no necesita la membresía: puede adelantarse) |
| Láminas | [05 · Pasaporte](../imagen_mockup/05-pasaporte.png), [11 · Operaciones](../imagen_mockup/11-operaciones.png) («Vinculaciones») |
| Origen | Funcional §1 (Pasaporte gratuito), §3 «Pasaporte y diplomas», §4 (entrega 2); técnica §1 (fila de clasificaciones), §2, §4.10, §9.7, §10.2 (corredor y admin de `claims`), §12 |
| Lectura obligatoria | [BASE_COMUN.md](../BASE_COMUN.md) §11; `backend/app/services/clasificaciones.py` y `backend/app/models/clasificaciones.py` |

## 1. Resumen y valor

Quien corrió el Trail puede reunir sus resultados oficiales en un historial propio, con sus
estadísticas y un diploma en PDF por cada prueba terminada. Es la entrada natural al área desde
las clasificaciones y funciona con la cuenta gratuita.

El reto es de integridad: las clasificaciones públicas no identifican personas y se sustituyen
enteras al reimportar un CSV. Un resultado solo puede ser de una cuenta, tras una revisión
humana, y debe sobrevivir —o quedar en revisión— cuando cambia el CSV.

## 2. Alcance

Incluye:

- `solicitudes_vinculo` y `vinculos_resultado`.
- Solicitud desde el Pasaporte: edición, prueba, dorsal y comentario privado.
- Revisión en el panel: aprobar (eligiendo la fila oficial), pedir aclaración o rechazar, con
  motivo; conflicto ante doble adjudicación o solicitud ya resuelta.
- **Reimportación**: al sustituir o retirar una clasificación, los vínculos afectados pasan a
  revisión en la misma transacción; el revisor confirma la fila nueva antes de que vuelvan a
  contar.
- Historial y estadísticas; diploma PDF generado y autorizado en cada descarga.
- Acceso desde las clasificaciones públicas al Pasaporte.
- Panel: **Vinculaciones** y aviso en **Clasificaciones**.

Fuera de alcance:

- Resultados de otras carreras o subidos por el corredor.
- Insignias y logros: decisión posterior de la asociación.
- Guardar documentos de evidencia: la evidencia la coteja el revisor con los listados de la
  organización, fuera de la aplicación.
- Edición del diploma desde el panel.

## 3. Actores

Corredor verificado (socio o no), administración (revisor).

## 4. Historias candidatas

| US | Prioridad | Historia | Prueba independiente |
|---|---|---|---|
| US1 | P1 | Como corredor verificado elijo edición, prueba y dorsal, añado información privada y solicito la revisión. | La solicitud queda `pendiente` y la veo en mi Pasaporte con el siguiente paso. |
| US2 | P1 | Como revisor veo la solicitud junto a la fila oficial candidata, la contrasto con la evidencia de organización y la apruebo, pido aclaración o la rechazo con motivo. | Aprobar crea el vínculo; el solicitante ve el nuevo estado. |
| US3 | P1 | Como sistema impido que un resultado se atribuya a dos cuentas. | Aprobar una segunda solicitud sobre la misma fila responde 409; dos aprobaciones simultáneas dejan una. |
| US4 | P1 | Como corredor veo mis participaciones verificadas con año, prueba, dorsal, tiempo y puesto oficiales, y mis estadísticas. | Los datos coinciden con la clasificación publicada; lo ausente se muestra con raya. |
| US5 | P1 | Como corredor descargo el diploma PDF de una prueba terminada. | El enlace copiado en otra sesión no descarga; con el vínculo en revisión se deniega. |
| US6 | P1 | Como sistema, al sustituir o retirar un CSV, dejo en revisión los vínculos afectados y los saco del cómputo hasta nueva aprobación. | Reimportar: el expediente se conserva, el resultado desaparece de las estadísticas y el diploma se deniega. |
| US7 | P2 | Como revisor confirmo, tras una reimportación, la fila nueva que corresponde a cada vínculo en revisión. | Se propone la fila del mismo dorsal mostrando las diferencias; si el dorsal ahora es de otra persona, se puede rechazar. |
| US8 | P2 | Como corredor respondo a una petición de aclaración. | La solicitud vuelve a `pendiente` con mi respuesta. |
| US9 | P3 | Como visitante de las clasificaciones veo cómo llevar mi resultado al Pasaporte. | El enlace lleva al registro o al Pasaporte; la tabla pública no cambia. |

## 5. Reglas de negocio

Vinculación:

- Solo cuentas con el correo verificado. Criterio propuesto: **Pasaporte gratuito** (no exige ser
  socio); la asociación lo valida antes de abrir, y debe poder conmutarse a «solo socios» sin
  tocar código.
- Solo se pueden solicitar clasificaciones **publicadas**.
- Una coincidencia de nombre, dorsal público o club **no basta** por sí sola: la pantalla del
  revisor lo recuerda y exige marcar que se ha contrastado con evidencia de organización.
- Una fila oficial se adjudica a **una** cuenta (índice único parcial). Una cuenta tiene como
  mucho un vínculo vigente por clasificación.
- Estados visibles para el solicitante: pendiente, aprobada, requiere información o rechazada,
  siempre con la indicación del siguiente paso. El comentario privado solo lo ven el solicitante
  y la administración.
- Decidir sobre una solicitud ya resuelta, o con una versión antigua, responde 409.
- El vínculo guarda quién lo aprobó, cuándo, y una **copia mínima** de los datos contrastados
  (dorsal, nombre oficial, tiempo, puesto) con la fecha de importación de origen.

Reimportación (`services/clasificaciones.py`):

- `_sustituir` borra y reinserta las filas de `resultados`, así que sus `id` cambian. La
  referencia del vínculo a la fila es anulable con `SET NULL`: el expediente se conserva.
- En la **misma transacción** de la sustitución o del borrado, los vínculos de esa clasificación
  pasan a `en_revision`.
- La nueva importación puede reutilizar un dorsal para otra persona: nunca se revincula solo.
- Mientras un vínculo está en revisión, o su clasificación no está publicada, **no cuenta** en
  las estadísticas y **no hay diploma**.

Historial y estadísticas:

- Se consulta la carrera de la **edición concreta** (`carreras_edicion`), no la ficha actual.
- Ediciones: número de ediciones distintas con posición oficial y finalización.
- Kilómetros y desnivel: suma de los conocidos por participación finalizada.
- Tabla: año, prueba, dorsal, tiempo y puesto oficiales, y estado deportivo (por ejemplo, un
  abandono aparece como tal).
- Ritmo: solo con tiempo interpretable y distancia conocida; se calcula en segundos por kilómetro
  y se redondea al presentar.
- Puesto de categoría: solo si la categoría tiene un orden inequívoco; se calcula sobre el
  **conjunto publicado completo**, con la política oficial de empates, nunca sobre la página
  visible.
- Mejor marca y evolución: solo entre recorridos **equivalentes**; el grupo comparable por
  edición se define antes de mostrarlas.
- Un dato ausente se representa con raya (—), nunca con cero.

Diploma:

- Requisitos en cada descarga: sesión del titular, vínculo vigente, resultado finalizado y
  clasificación publicada. Si falla alguno, se deniega.
- Contenido: nombre (el de la clasificación oficial), edición, distancia, tiempo y puesto.
  Plantilla oficial de la edición si existe; si no, plantilla institucional común.
- Se genera al vuelo; no se almacena ni se sirve por `/media`. `Cache-Control: private, no-store`.

## 6. Modelo de datos (propuesta)

`solicitudes_vinculo` — `id`, `cuenta_id` (FK), `clasificacion_id` (FK `SET NULL`),
`edicion_anio` y `prueba` (copia para conservar el expediente), `dorsal`, `comentario_privado`,
`estado`, `nota_revisor`, `respuesta`, `motivo_resolucion`, `resuelta_por` (FK a
`administradores`, `SET NULL`), `resuelta_en`, `version`, fechas. Índice `(estado, creado_en)`.

`vinculos_resultado` — `id`, `cuenta_id` (FK), `clasificacion_id` (FK `SET NULL`),
`resultado_id` (FK a `resultados.id`, **`SET NULL`**), `solicitud_id` (FK), `estado` (`vigente`,
`en_revision`), copia contrastada (`dorsal`, `nombre_oficial`, `tiempo`, `posicion`,
`categoria`, `estado_deportivo`), `importada_en_origen`, `aprobado_por`, `aprobado_en`,
`version`, fechas. Índice único parcial `(resultado_id) WHERE resultado_id IS NOT NULL`; índice
único parcial `(cuenta_id, clasificacion_id) WHERE estado = 'vigente'`.

Migración: `0017_pasaporte` (el número depende del orden real).

## 7. API

| Método y ruta | Acceso | Entrada → salida |
|---|---|---|
| `GET /api/area/pasaporte/opciones` | Verificada | Ediciones y pruebas con clasificación publicada |
| `GET /api/area/yo/pasaporte` | Verificada | Resumen (ediciones, pruebas, kilómetros, desnivel) + participaciones |
| `POST /api/area/yo/vinculos` | Verificada, escritura | `clasificacion`, `dorsal`, `comentario` → `{id, estado}` |
| `GET /api/area/yo/vinculos` | Verificada | Mis solicitudes con estado y siguiente paso |
| `POST /api/area/yo/vinculos/{id}/respuesta` | Propietario, escritura | `respuesta`, `version` |
| `GET /api/area/yo/resultados/{id}/diploma` | Titular | PDF; 404 si es ajeno; 409 si no cumple los requisitos |
| `GET /api/admin/area/vinculos` | Panel | Filtro por estado (incluye «en revisión por reimportación»), paginación |
| `GET /api/admin/area/vinculos/{id}` | Panel | Solicitud + filas candidatas de esa clasificación por dorsal |
| `PATCH /api/admin/area/vinculos/{id}` | Panel, escritura, auditado | `decision`, `resultado_id?`, `motivo`, `version` → 409 ante doble adjudicación |
| `POST /api/admin/area/vinculos-resultado/{id}/confirmar`, `/retirar` | Panel, escritura, auditado | Tras una reimportación |

## 8. Pantallas

- `/area-penasagra/pasaporte`: tarjetas de resumen, tabla de participaciones con diploma, mis
  solicitudes y **Vincular una participación**.
- `/area-penasagra/pasaporte/vincular`: edición, prueba, dorsal y comentario privado.
- `/clasificaciones`: enlace discreto al Pasaporte en el aviso final de la página.
- `/admin/area-penasagra/vinculaciones` → ficha de la solicitud; en `/admin/clasificaciones`,
  aviso con el número de vínculos en revisión tras una reimportación.

Divergencias de las láminas ya resueltas:

- **05**: la navegación («Pruebas», «Participantes», «Vincular participación») no existe; se usa
  la del área. Los nombres «VI Trail Peñasagra», «Trail Largo» y «Trail Corto» son inventados:
  las pruebas reales son Trail 27K, Speed 14K y Familiar 7K y las ediciones se nombran por año.
  La tabla lleva año, prueba, **dorsal**, tiempo y puesto, más ritmo y puesto de categoría cuando
  sean fiables; «47 / 156» solo se muestra si el total es el de la clasificación publicada. Falta
  el desnivel acumulado y el bloque de solicitudes con su estado.
- **11 «Vinculaciones»**: faltan «Pedir aclaración», el motivo, la fila oficial candidata y el
  comentario privado. «Evidencia revisada» es una casilla que marca el revisor, no un estado que
  ponga el sistema.

## 9. Integración con el código existente

- **Se toca `backend/app/services/clasificaciones.py`**: `_sustituir` (l. 143), `guardar`
  (l. 151), `importar_directo` (l. 215) y `borrar` (l. 262) llaman, dentro de su transacción, a
  `services/pasaporte.invalidar_por_clasificacion`. Cambiar `publicada` a falso también retira
  los resultados del cómputo (se evalúa al leer).
- `resultados` (`models/clasificaciones.py:58`): `posicion`, `dorsal`, `nombre`, `tiempo`
  (texto), `categoria`, `club`, `sexo`, `estado`. No tiene identificador de persona.
- El cálculo del podio por sexo y categoría (decisión P12) ya existe en el servidor: la política
  de empates del puesto de categoría debe ser la misma.
- Distancia y desnivel salen de `carreras_edicion.km` y `desnivel`.
- Frontend: `components/Results.tsx` (enlace en el `.info-bar`),
  `components/admin/ClassificationManager.tsx` (aviso), pantallas en `src/area/pantallas/`.
- Dependencia nueva: una librería de PDF pura de Python y las tipografías en un formato que
  admita (las de la web están en WOFF2).
- Las pruebas reutilizan las fixtures `base_importada` y los CSV de prueba existentes.

## 10. Seguridad y privacidad

- El comentario privado y la decisión motivada no salen del solicitante y la administración.
- El diploma comprueba titularidad, publicación y vínculo **en cada descarga**.
- La API pública de clasificaciones no cambia ni revela qué filas están vinculadas.
- Toda decisión del revisor queda auditada.
- Límite de solicitudes por cuenta para evitar abuso.

## 11. Aceptación

Casos de la técnica §12 que cierra: usuario registrado sin pago puede consultar su historial
deportivo; histórico, sustitución y retirada de CSV (se mantiene el expediente, desaparece el
resultado del cómputo y se deniega el diploma hasta nueva aprobación).

Del recorrido de la entrega 2: solicitar una fila → revisión → historial y diploma → reimportar
el CSV → comprobar que se impide atribuir el resultado a otra persona.

Propios: decisión concurrente sobre la misma solicitud → una gana y la otra recibe 409; el
diploma de un abandono se deniega; el puesto de categoría coincide con un cálculo independiente.

## 12. Configuración y operación

- Conmutador del criterio de acceso (gratuito o solo socios), por configuración.
- Plantillas de diploma por edición como recurso del repositorio o subido por la organización
  (ver §13).

## 13. Decisiones para `clarify` y datos pendientes

| Decisión | Recomendación |
|---|---|
| Qué es un recorrido «equivalente» para comparar marcas | Misma prueba y misma distancia publicada entre ediciones; si cambia la distancia, no se compara. |
| Política de empates del puesto de categoría | La misma que el podio de la decisión P12. |
| Librería de PDF | Pura de Python, sin dependencias del sistema, para no engordar la imagen. |
| De dónde sale la plantilla del diploma | Plantilla institucional común en el repositorio; la oficial por edición, cuando la asociación la entregue. |
| ¿Una solicitud rechazada se puede volver a presentar? | Sí, con un límite de solicitudes abiertas por cuenta. |
| Dónde va el conmutador «Pasaporte gratuito» | Variable de configuración; pasa a `ajustes_area` si la 017 ya existe. |

Pendiente de la asociación: **confirmar el Pasaporte gratuito**, los **criterios de vinculación**
y las **personas responsables de revisar**, y la **plantilla oficial del diploma**. La apertura
del módulo depende de los dos primeros.

## 14. Texto para `/speckit-specify`

```text
Feature 019 «pasaporte»: vinculación revisada de resultados, historial deportivo y diploma.

Una persona con cuenta y correo verificado (no hace falta ser socia; criterio propuesto que la
asociación confirmará y que debe poder cambiarse a «solo socios») puede reunir sus
participaciones en el Trail Peñasagra. Desde el Pasaporte elige la edición, la prueba y su
dorsal, añade información privada para contrastar su participación y solicita la revisión. Una
persona de la organización coteja la solicitud con evidencia propia, puede pedir una aclaración
y aprueba o rechaza dejando constancia. Coincidir en nombre, dorsal o club no basta por sí solo.
Un resultado solo puede adjudicarse a una cuenta. El solicitante ve si su solicitud está
pendiente, aprobada, requiere información o rechazada, y qué debe hacer.

El historial muestra las participaciones verificadas de clasificaciones publicadas, con año,
prueba, dorsal, tiempo y puesto oficiales y su estado deportivo; el ritmo y el puesto de
categoría, solo cuando se pueden determinar con fiabilidad; lo que falta se muestra con una raya.
Las estadísticas cuentan ediciones distintas terminadas, suman kilómetros y desnivel conocidos y
comparan tiempos solo entre recorridos equivalentes. De cada prueba terminada y vinculada se
puede descargar un diploma en PDF con nombre, edición, distancia, tiempo y puesto.

Cuando la organización corrige o retira una clasificación, las vinculaciones afectadas quedan en
revisión: se conserva el expediente, el resultado deja de contar y el diploma se deniega hasta
que alguien verifica la nueva fila. Un dorsal reutilizado por otra persona nunca se revincula
solo.

El administrador dispone de una sección de vinculaciones y de un aviso en clasificaciones.

Detalle: docs/socios/features/019-pasaporte.md y docs/socios/BASE_COMUN.md.
```
