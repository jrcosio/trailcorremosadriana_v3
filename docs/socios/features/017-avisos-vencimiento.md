# 017 · `avisos-vencimiento` — Recordatorios y proceso periódico

| | |
|---|---|
| Entrega | 1 · Cuenta y membresía |
| Depende de | 016 |
| Láminas | [09 · Gestión de socios](../imagen_mockup/09-gestion.png) (resumen, «Avisos» de la ficha), [10 · Configuración](../imagen_mockup/10-configuracion.png) («Comunicaciones», «Avisos de renovación») |
| Origen | Funcional §3 «Alta, renovación y justificantes» (avisos); técnica §2, §4.9, §8, §9.1, §9.2 «reenviar aviso», §9.4 «días de aviso», §12 |
| Lectura obligatoria | [BASE_COMUN.md](../BASE_COMUN.md) §7; ficha [013](013-area-cuentas.md) §5 (cola de correo) |

## 1. Resumen y valor

La asociación deja de perseguir renovaciones a mano: el sistema avisa antes de que venza la
cuota, cuando vence, cuando falla un cobro y cuando se cancela una renovación, sin repetir
avisos ni enviar uno que ya no procede. Esta feature pone en marcha el **proceso periódico**
supervisado y completa el resumen del panel con la salud del sistema.

## 2. Alcance

Incluye:

- `avisos`: registro de cada comunicación por socio y anualidad, con unicidad de negocio.
- `ajustes_area`: días de aviso configurables (propuesta inicial 30, 7 y 1) y aviso al caducar.
- Orden por lotes `procesar-avisos`: genera los avisos debidos, detecta vencimientos y encola
  los correos. No realiza cobros.
- Programación desde el host: tarea horaria que invoca Compose, instalada por `deploy.sh`;
  ejecución diaria de `conciliar-pagos` (016). Registro del último éxito y alerta de retraso.
- Revalidación justo antes de enviar; recuperación tras una caída sin avalancha.
- Plantillas: próximo vencimiento (manual), próximo cargo (automática), membresía caducada,
  cobro automático fallido, renovación automática cancelada. Las confirmaciones de alta y de
  renovación (015 y 016) pasan a registrarse también como avisos, para tener un único histórico.
- Panel: **Avisos** (cola, enviados, fallidos, reintentar y reenviar), **Ajustes del área**
  (días de aviso, vista de las plantillas) y **Resumen** completo.

Fuera de alcance:

- Redactar y programar envíos a muchos destinatarios → 024.
- Editar el texto de las plantillas desde el panel: solo se revisan; cambiarlas es código.
- Avisos de quedadas, pedidos o publicaciones: cada feature encola los suyos con el servicio de
  correo; los «avisos generales de cambios» de quedadas son una ampliación no planificada.

## 3. Actores

Socio, antiguo socio, sistema (proceso periódico y `worker`) y administración.

## 4. Historias candidatas

| US | Prioridad | Historia | Prueba independiente |
|---|---|---|---|
| US1 | P1 | Como socio con renovación manual recibo un recordatorio 30, 7 y 1 día antes de vencer, con enlace a Mi perfil para renovar. | Con el reloj adelantado, cada aviso sale una vez y solo una, aunque el proceso se ejecute cada hora. |
| US2 | P1 | Como socio con renovación automática recibo el aviso de próximo cargo con la fecha prevista y cómo gestionarlo. | El texto nunca afirma que el cargo ya se ha hecho. |
| US3 | P1 | Como socio que ya ha renovado no recibo avisos de vencimiento ni de caducidad del periodo anterior. | Renovar con un aviso ya encolado lo deja `omitido`. |
| US4 | P1 | Como antiguo socio recibo el aviso de membresía caducada al llegar el vencimiento sin anualidad posterior. | Se envía una vez; con una anualidad posterior pagada no se envía. |
| US5 | P2 | Como operador, tras una caída del proceso de varios días, se envían solo los avisos que siguen teniendo sentido. | Con 30 y 7 días perdidos se envía únicamente el más cercano; los de fechas ya superadas por una renovación se omiten. |
| US6 | P2 | Como administrador veo la cola, los fallidos y el resultado de cada envío, reintento los fallidos y reenvío un aviso a un socio. | Reenviar queda auditado y no rompe la unicidad. |
| US7 | P2 | Como administrador cambio los días de aviso. | El cambio afecta a los avisos aún no generados; los ya enviados no se repiten. |
| US8 | P2 | Como administrador veo en el resumen la última ejecución correcta, los avisos pendientes o fallidos y una alerta si el proceso lleva demasiado sin ejecutarse. | Parar la tarea programada hace aparecer la alerta. |
| US9 | P3 | Como socio recibo el aviso de cobro fallido con un enlace seguro para resolverlo, y el de renovación cancelada con la fecha hasta la que sigo activo. | Los enlaces llevan al área y exigen sesión; ninguno autoriza un cobro por sí solo. |

## 5. Reglas de negocio

Calendario:

| Aviso | Cuándo |
|---|---|
| Confirmación de alta | Tras el primer pago confirmado (015) o el alta manual (014). |
| Confirmación de renovación | Tras confirmar una nueva anualidad. |
| Próximo vencimiento (manual) / próximo cargo (automática) | N días antes del fin del periodo o del próximo cargo, con N configurable. |
| Membresía caducada | Al llegar o superar el vencimiento sin una anualidad posterior válida. |
| Cobro automático fallido | Ante la incidencia de cobro. |
| Renovación automática cancelada | Tras confirmar la cancelación, indicando hasta cuándo sigue activo. |

- **Unicidad**: un aviso por anualidad y tipo; para incidencias de pago, por pago y tipo. La
  garantiza la base de datos, no el código.
- **Generación idempotente**: ejecutar el lote dos veces seguidas no crea nada nuevo.
- **Revalidación al enviar**: el `worker` comprueba de nuevo la vigencia antes de enviar un
  recordatorio; si ya no procede, lo marca `omitido`.
- **Sin avalancha**: tras un periodo sin ejecutarse, por cada anualidad se envía como mucho el
  aviso pendiente más relevante; los atrasados se marcan `omitido` con su motivo.
- Las anualidades manuales o de cortesía (P15) reciben los mismos recordatorios que las de pago
  único.
- Los socios suspendidos no reciben recordatorios de renovación.
- Contenido: identidad del Trail Peñasagra, nombre del socio, fechas en Europe/Madrid y acceso al
  área. Sin datos de tarjeta, sin DNI y sin enlaces que autoricen cobros sin autenticación.
- Son comunicaciones **transaccionales**: no dependen de la casilla de comunicaciones del perfil.
- No se promete entrega exactamente una vez por SMTP: se evita el duplicado con la unicidad, el
  estado de envío y el bloqueo de filas.

Proceso periódico:

- Un único origen de programación: una tarea del host que invoca Compose. **No** se arranca un
  planificador dentro de cada proceso de Uvicorn.
- Cada orden registra en `procesos` el intento, el éxito y el error. El resumen alerta si el
  último éxito supera un umbral.
- Las órdenes se protegen con un bloqueo en base de datos para que dos ejecuciones simultáneas
  no trabajen a la vez, con recuperación del bloqueo abandonado.

## 6. Modelo de datos (propuesta)

`avisos` — `id` (BigInt), `socio_id` (FK), `anualidad_id` (anulable), `pago_id` (anulable),
`tipo`, `debido_en`, `estado` (`pendiente`, `enviado`, `fallido`, `omitido`), `motivo_omision`,
`correo_id` (FK a `correos`, anulable), `creado_en`, `resuelto_en`. Índices únicos parciales
`(anualidad_id, tipo)` y `(pago_id, tipo)`. Índice `(estado, debido_en)`.

`ajustes_area` — fila única (`CHECK id = 1`): `dias_aviso` (lista de enteros positivos sin
repetir), `aviso_caducidad` (bool), `horas_alerta_proceso`, `version`, `actualizado_en`.

Migración: `0015_avisos`.

## 7. API

| Método y ruta | Acceso | Entrada → salida |
|---|---|---|
| `GET /api/admin/area/avisos` | Panel | Filtros por estado, tipo, socio y fechas; paginación |
| `POST /api/admin/area/avisos/{id}/reintentar` | Panel, escritura | Vuelve a encolar un fallido |
| `POST /api/admin/area/socios/{id}/avisos` | Panel, escritura, auditado | `tipo` → reenvío de un aviso |
| `GET /api/admin/area/ajustes`, `PATCH /ajustes` | Panel | Días de aviso + `version` |
| `GET /api/admin/area/plantillas`, `GET /plantillas/{nombre}` | Panel | Vista de las plantillas con datos de ejemplo |
| `GET /api/admin/area/resumen` (ampliado) | Panel | Próximos a caducar, pagos pendientes y fallidos, incidencias, última ejecución, avisos pendientes y fallidos |

Sin endpoints nuevos para el corredor: la ficha del socio en el panel y `GET /api/area/yo`
muestran la información de renovación de la 016.

## 8. Pantallas

- `/admin/area-penasagra/avisos`: pestañas «Cola» y «Fallidos», con reintento.
- `/admin/area-penasagra/ajustes`: días de aviso y plantillas en modo lectura.
- `/admin/area-penasagra` (resumen): tarjetas con enlace a su listado filtrado y la alerta del
  proceso.
- Ficha del socio: bloque «Avisos» con el histórico y la acción de reenviar.

Divergencias de las láminas ya resueltas:

- **10 «Comunicaciones»**: la cola y los fallidos son los de esta feature; «Nuevo envío»,
  «Programado» y las audiencias («358 inscritos», «1.245 contactos») son de la 024, y las cifras
  son inventadas: no existe una lista de inscritos en esta web.
- **10 «Avisos de renovación» y «Próximas renovaciones»**: en la lámina son de empresas
  (descartado por P17). Aquí son de **socios** y viven en el resumen y en el listado de socios
  filtrado por vencimiento.
- **09 «Última sincronización»**: es la última ejecución correcta del proceso periódico.

## 9. Integración con el código existente

- Backend nuevo: `models/avisos.py`, `services/avisos.py`, `services/lotes.py` (bloqueo y
  registro de `procesos`), `api/admin_area_avisos.py`; órdenes en `cli.py`.
- Se amplían: `services/correo.py` (gancho de revalidación antes de enviar),
  `services/pagos.py` y `services/renovacion.py` (registrar sus confirmaciones como avisos),
  el recurso `resumen`.
- `deploy.sh` e `infra/scripts/`: instalación de la tarea programada, en bash 3.2, con el mismo
  patrón que la copia diaria; se comprueba con `shellcheck`.
- `docs/operacion.md`: cómo ver, ejecutar a mano y desactivar la tarea; qué hacer ante la alerta.

## 10. Seguridad y privacidad

- Los enlaces de los correos apuntan al área y exigen sesión; no contienen tokens de pago.
- El histórico de avisos muestra el tipo y el resultado, no el cuerpo con datos personales.
- Reenviar y cambiar los días de aviso quedan auditados.

## 11. Aceptación

Casos de la técnica §12 que cierra: recordatorios en las fechas configuradas sin repetirse en
cada ejecución; renovación antes de un aviso encolado; reintentos tras un fallo del `worker`;
recuperación tras una caída del proceso periódico; panel con totales reales (parte de salud).

Propios: dos ejecuciones simultáneas del lote no duplican avisos; cambiar los días de aviso no
reenvía los ya enviados; la alerta de retraso aparece y desaparece correctamente.

## 12. Configuración y operación

- Sin secretos nuevos. Frecuencia de la tarea: cada hora para `procesar-avisos`, diaria para
  `conciliar-pagos`.
- La programación real en la MV la instala `deploy.sh` **cuando el propietario lo pida**; en
  desarrollo las órdenes se lanzan a mano.

## 13. Decisiones para `clarify` y datos pendientes

| Decisión | Recomendación |
|---|---|
| Hora de envío de los recordatorios | Durante el día en Europe/Madrid (por ejemplo, a partir de las 9:00), no a la hora exacta del vencimiento. |
| Umbral de la alerta de retraso | 3 horas sin una ejecución correcta. |
| Avisos a socios suspendidos | No enviar recordatorios de renovación. |
| Vista de plantillas | Solo lectura con datos de ejemplo. |

Pendiente de la asociación: **confirmar los días de aviso** (propuesta 30, 7 y 1, más el aviso
al caducar) antes de activar los envíos a socios, y el **remitente y servicio de correo** de
producción (heredado de la 013).

## 14. Texto para `/speckit-specify`

```text
Feature 017 «avisos-vencimiento»: recordatorios automáticos y proceso periódico del área.

La asociación necesita que los avisos de la cuota salgan solos. El sistema envía por correo: la
confirmación de alta y de renovación; un recordatorio 30, 7 y 1 día antes del fin del periodo
(días configurables), que para la renovación manual enlaza a Mi perfil para renovar y para la
automática informa de la fecha de cobro prevista y de cómo gestionarla, sin afirmar nunca que el
cargo se ha hecho; el aviso de membresía caducada al llegar el vencimiento sin una anualidad
posterior; el aviso de cobro automático fallido con un acceso seguro para resolverlo; y el de
renovación automática cancelada, indicando hasta cuándo sigue activo.

Cada aviso se envía una sola vez por periodo y tipo aunque el proceso se ejecute cada hora. Antes
de enviar se vuelve a comprobar la situación: quien ya ha renovado no recibe un aviso de
caducidad. Si el proceso estuvo caído, al volver se envían solo los avisos que siguen teniendo
sentido, no todos los atrasados a la vez. Los avisos sobreviven a reinicios y despliegues.

El proceso se ejecuta de forma periódica y supervisada: queda registrada su última ejecución
correcta y el panel alerta si se retrasa. El administrador ve la cola y los envíos fallidos,
puede reintentarlos, reenviar un aviso a un socio, configurar los días de aviso, revisar las
plantillas y consultar en el resumen del área los socios próximos a caducar, los pagos pendientes
o con incidencia y la salud del proceso.

Detalle: docs/socios/features/017-avisos-vencimiento.md y docs/socios/BASE_COMUN.md.
```
