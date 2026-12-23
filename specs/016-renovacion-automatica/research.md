# Research: Feature 016 · Renovación automática, portal y conciliación

Decisiones técnicas del plan. Cada una cita su origen: la ficha
(`docs/socios/features/016-renovacion-automatica.md`), la base común, la constitución, la spec
(FR/SC) o una decisión del propietario (P28–P30). Parten de la 015
(`specs/015-pagos-stripe/research.md`), que no se repite.

Lo marcado **(comprobado)** se probó el 2026-12-22 en el entorno de pruebas de Stripe de la
asociación, con la API `2026-12-16.endive`, relojes de prueba y la página de Checkout real.

## R1. Tabla propia `suscripciones`, en lugar de columnas en `socios`

- **Decisión**: una fila por contrato de renovación automática. `socios.renovacion` queda como
  preferencia derivada, que el servicio mantiene al día para el listado y los filtros.
- **Razón**: quien contrata por primera vez no tiene fila en `socios` hasta que se le concede la
  anualidad, y la aceptación se guarda antes (FR-004). Además, cada contrato conserva su importe, su
  motivo de fin y su identificador, también tras contratar otro.
- **Alternativa descartada**: las cinco columnas en `socios` de la ficha §6. No admiten el caso
  anterior ni el historial. `anualidades.stripe_invoice_id` tampoco se añade: la cadena única
  factura → pago → anualidad ya lo garantiza. Se actualiza BASE_COMUN §3.

## R2. Las aceptaciones, en su propia tabla de solo inserción

- **Decisión**: `aceptaciones_renovacion` guarda importe, moneda, periodicidad, modalidad, versión de
  las condiciones, fecha y origen (`web` o `portal`), unida a su suscripción.
- **Razón**: FR-004 exige conservar cada aceptación. Volver a activar una renovación es otra
  aceptación sobre la misma suscripción.

## R3. Contratar sin anualidad por delante: el recorrido de la 015

- **Decisión**: `POST /yo/checkout` con `renovacion: "automatica"` crea la suscripción local
  `pendiente`, su aceptación y el pago pendiente, y abre una sesión `mode=subscription`. Continuar,
  anular, «Verificando el pago», caducidad y revisión son los de la 015.
- **(comprobado)** En la sesión completada, `payment_intent` es nulo y vienen `subscription` e
  `invoice`; el cobro está en `invoice.payments`.
- **Consecuencia**: `aplicar_cobro` solo trata sesiones `mode=payment`. Una de suscripción solo
  vincula (FR-010); el dinero se aplica desde la factura (R6).

## R4. Contratar con anualidad pagada: ciclo anclado al fin

- **Decisión**: sin pago local, con `subscription_data.billing_cycle_anchor = fin` (redondeado al
  segundo siguiente), `proration_behavior=none` y el texto «Hoy no se cobra nada…» junto al botón.
- **(comprobado)**:
  - la página dice «0,00 € vencimiento hoy. Luego 10,00 € al año a partir del…»;
  - la sesión acaba con `no_payment_required`, sin factura, y la suscripción queda `active`;
  - al llegar el ancla, la primera factura cubre de `fin` a un año después, con una sola línea y sin
    prorrateo;
  - Stripe rechaza un ancla a más de un periodo («cannot be later than next natural billing date»).
- **Límites** (FR-008): se rechaza si faltan menos de 48 horas, porque una sesión puede estar abierta
  24 y no debe completarse pasado el fin; y si el fin está a más de un año, diciendo desde cuándo se
  podrá.
- **Alternativa descartada**: `trial_end`. También funciona y llega a dos años, pero la página dice
  «Prueba… 199 días gratis», que no es verdad (ese tiempo está pagado), deja una factura de 0 € y da
  la sesión por `paid` con importe 0. FR-015 protege igualmente de esas facturas.

## R5. Cada aviso se aplica con el estado actual del objeto

- **Decisión**: ante un aviso de factura, suscripción, cobro, reembolso o disputa, el servidor pide a
  Stripe el objeto con la API fijada, **fuera de la transacción**, y aplica lo recibido. Del aviso
  solo usa el tipo y los identificadores.
- **Razón** (FR-016): el orden de llegada no está garantizado, el aviso usa la versión de API del
  endpoint y `invoice.paid` no trae el PaymentIntent. Un estado actual es correcto en cualquier orden.
- Dos respuestas de Stripe pueden aplicarse en orden inverso al que se pidieron. Cada una lleva el
  instante en que se pidió, y una más antigua que la última aplicada (`sincronizada_en`) se descarta.
  Un cambio pedido por la web lleva el instante en que Stripe responde: así una lectura hecha mientras
  se aplicaba no parece más reciente ni deshace lo que acaba de decidir la persona **(corregido en la
  revisión, T067)**.
- Dos avisos a la vez pueden cruzarse antes de que la renovación esté vinculada. Por eso se busca por su
  identificador **o** por los metadatos en una sola sentencia, que ve una única foto de la base, y al
  obtener el bloqueo se comprueba que no se haya vinculado a otra suscripción. Con dos consultas, un
  aviso podía no encontrarla y abrir una incidencia falsa **(corregido el 2026-12-23, T071 y T072)**.
- Un aviso ya procesado no consulta nada. Si Stripe no responde o rechaza la consulta, 500 y el aviso
  queda en `error` para repetirse.
- Avisos nuevos: `invoice.paid`, `invoice.payment_failed`, `customer.subscription.created`,
  `.updated` y `.deleted`, `charge.refunded`, `refund.updated`, `refund.failed` y
  `charge.dispute.created`, `.updated` y `.closed`.

## R6. `aplicar_factura`: un pago y una anualidad por factura

- **Decisión**, en una transacción y con la cuenta bloqueada:
  1. una factura no pagada o de 0 € no hace nada (FR-015);
  2. busca la suscripción por su identificador o por el metadato `suscripcion_id`, y la vincula si
     aún no lo estaba: la factura puede llegar antes que el fin de Checkout;
  3. busca el pago por la factura; si no, el pago inicial de esa suscripción; si no, crea uno de
     renovación, con clave `factura-<id>`;
  4. si ya está cobrado, termina;
  5. comprueba titular, importe, moneda, precio, una sola línea, cantidad uno, sin prorrateo y un
     periodo de 365 o 366 días (FR-011);
  6. registra el dinero siempre y, si todo coincide, concede con el periodo facturado.
- **(comprobado)** El periodo de servicio está en `lines.data[].period`; el `period_start` de la
  factura es otra cosa. El prorrateo, en `parent.subscription_item_details.proration`.
- Lo garantizan las unicidades de `pagos.stripe_invoice_id`, `pagos.stripe_payment_intent_id`,
  `pagos.clave_idempotencia` y `anualidades.pago_id`.

## R7. `conceder_anualidad` admite el periodo facturado

- **Decisión**: parámetro `periodo=(inicio, fin)`, solo con origen `stripe`. Si el inicio dista menos
  de un segundo del fin de la última anualidad, usa ese fin exacto.
- **Razón**: Stripe trabaja en segundos y las anualidades en milisegundos. Sin el ajuste quedaría un
  hueco de milisegundos y la vigencia encadenada se rompería (SC-003). La restricción de exclusión
  sigue impidiendo solapes.

## R8. Orden de bloqueo: plan → cuenta → suscripción → pago

- **Decisión**: todo lo que toque un pago de cuota bloquea antes la cuenta. Contratar bloquea además
  el plan, en modo compartido y el primero: cambiar la cuota lo bloquea en exclusiva y después las
  cuentas afectadas (R11). En la 015, el aviso
  bloqueaba primero el pago y el inicio, primero la cuenta.
- **Razón**: con avisos simultáneos de factura, suscripción y Checkout, dos órdenes distintos acabarían
  en interbloqueos. PostgreSQL los resuelve cancelando uno, pero a la persona le llegaría un error.

## R9. Lo que desactiva la persona y lo que desactiva la asociación

- **Decisión**:
  - **Persona**: `cancel_at_period_end=true` en Stripe y, al confirmarlo, en la base. Se puede deshacer
    (FR-024). Con un cobro fallido, cancelación inmediata y factura anulada (FR-033).
  - **Asociación o sistema** (P28, P29, revocación, reembolso total): la base marca la suscripción
    `terminada` con su motivo y `cancelacion_pendiente`, en la misma transacción que el hecho. Tras el
    commit se cancela en Stripe de inmediato, sin prorrateo. La anualidad pagada no depende de la
    suscripción, así que no cambia.
- **(comprobado)** Una suscripción cancelada no se reactiva. Su factura abierta queda `open` sin
  reintentos: hay que anularla aparte. Si aún era un borrador, se queda en borrador y no se cobra nunca. Cancelar dos veces da `resource_missing`, que se comprueba
  consultando la suscripción.
- **Durabilidad** (FR-038, constitución VII): la marca es el estado persistente. La completan la propia
  petición, cualquier aviso posterior, «Resincronizar» y `conciliar-pagos`. Cada aviso intenta hasta
  cinco cancelaciones pendientes, en segundo plano: no retrasa la respuesta a Stripe.
- Con una cancelación pendiente no se contrata otra: se completa antes o se responde 503.

- Si el aviso de una cancelación pedida por la persona llega antes que la respuesta de Stripe, el motivo
  se corrige a `persona`. Mientras se cobra el año nuevo, cualquier cancelación anula además la factura
  abierta **(T067)**.

## R10. La baja cancela primero en Stripe

- **Decisión**: comprobar la contraseña y el motivo, cancelar en Stripe, y solo entonces dar de baja.
  Si Stripe falla, 503 y nada cambia (FR-037). Una contratación que no llegó a tener página de Stripe
  se descarta aquí, sin consultarle nada **(T067)**.
- **Razón**: tras la baja la persona ya no puede entrar a desactivar nada, y la programación de la
  conciliación no llega hasta la 017.

## R11. Cambio de importe del plan (P29)

- **Decisión**: `planes.actualizar` desactiva, en la misma transacción, las suscripciones vigentes de
  ese plan aceptadas por otro importe, con un correo cada una; Stripe se cancela después de responder.
  Dejar el plan sin importe no desactiva nada: no hay cuota nueva que aceptar.
- Al vincular o sincronizar se repite la comprobación, para las operaciones que estaban abiertas.
- El panel recibe `renovaciones_activas` en cada plan para avisar antes de guardar.

## R12. Reanudar

- **Decisión**: `POST /yo/renovacion` con `modo: "automatica"` solo reanuda; contratar va siempre por
  `/yo/checkout`. Exige que la desactivara la persona, el mismo importe que el plan, que el plan admita
  la automática, más de una hora de margen, ninguna anualidad más allá del periodo y ningún pago a
  medias, que cobraría el mismo año **(T067)**.
- El portal también ofrece «no cancelar». Si alguien lo hace allí y cumple las mismas condiciones, se
  acepta con origen `portal`; si no, se desactiva por `sustituida`, para no cobrar dos veces. Si
  tenía un pago manual a medias y lo completa después, al conceder ese año termina la renovación por
  el mismo motivo **(T067)**.

## R13. Concurrencia de la renovación

- **Decisión**: `suscripciones.version`. La petición la comprueba y la incrementa antes de llamar a
  Stripe; otra con la versión anterior recibe 409. Después se aplica lo que Stripe devuelve, con la fila
  bloqueada. Si Stripe falla, 503 y la versión vuelve a ser la que era, salvo que un aviso haya
  cambiado algo entretanto: así «Reintentar» vale desde el mismo diálogo **(corregido al verificar en
  navegador, T060)**.
- No se usa `socios.version`, para que un cambio de la persona no provoque conflictos en el panel.

## R14. El portal

- **Decisión**: `billing_portal.sessions.create` con el cliente de la cuenta en sesión, `locale=es`,
  regreso a `/area-penasagra/membresia?actualizar=1` y `expand=configuration`. Si la configuración
  permite cambiar la suscripción, pausarla o cancelarla al instante, no se devuelve la dirección: 503 y
  el motivo en el registro (FR-025).
- **(comprobado)** Stripe usa la configuración por defecto de la cuenta y la devuelve expandida. Se
  prepara una vez y se documenta en `docs/operacion.md`; no necesita ninguna variable.
- **(comprobado)** Al cancelar en el portal, Stripe no pone `cancel_at_period_end`, sino `cancel_at` con
  el fin del periodo. Se leen los dos, y `cancel_at_period_end=false` («Volver a activarla») deshace
  ambos.
- La tarjeta sigue en Stripe cuando la renovación termina: quien tuvo una puede abrir el portal
  siempre, también con la membresía caducada y sin nada más que mostrar en el bloque **(T070)**.

## R15. Cobro fallido

- **Decisión**: con la factura `open` y algún intento, y que no sea la del alta (Checkout ya lo
  resuelve), se crea o localiza el pago en `fallido`, con una incidencia y un correo, una vez por
  factura. Si la factura llega pagada, se aplica R6 y la incidencia se resuelve sola, con
  `resuelta_por` nulo.
- **(comprobado)** La suscripción pasa a `past_due` y su periodo ya es el nuevo, aunque no esté pagado:
  la vigencia sale solo de las anualidades, y también la fecha que se enseña al terminar **(T067)**.
- `unpaid` se trata como fin por impago y se cancela. Se recomienda configurar en Stripe la cancelación
  tras el último reintento.

## R16. Reembolsos y disputas

- **Decisión**: ante cualquier aviso de reembolso se consulta el cobro y se copia su
  `amount_refunded`; nunca se suma. El estado económico se calcula: disputa abierta o perdida →
  `disputado`; todo reembolsado → `reembolsado`; algo → `reembolsado_parcial`; nada → `pagado`.
- **(comprobado)** `amount_refunded` acumula los reembolsos del cobro y la factura sigue `paid`; la disputa
  se lista por su PaymentIntent, también cuando se gana.
- Reembolso total: revocación como sistema y, si la anualidad no había terminado, R9 (P30).
- Una incidencia abierta de reembolso o disputa se actualiza si el hecho cambia, en vez de repetirse.
- Si el cobro es de un cliente nuestro y aún no consta, el aviso del cobro no llegó: se busca la sesión
  o la factura que lo originó y se aplica antes, en la misma transacción. Si no sale de ninguna, es un
  cobro ajeno a la cuota y se ignora. Así no depende de que Stripe repita el aviso.
- `pagos.disputa_estado` guarda el estado que da Stripe; `lost` se lee «Disputa perdida».

## R17. Recibos de las renovaciones

- **Decisión**: `obtener_cobro(payment_intent)` devuelve la página del recibo y también sirve a R16. Los
  pagos únicos siguen como en la 015.

## R18. Conciliación y resincronización

- **Decisión**: `services/conciliacion.py`.
  - `conciliar-pagos [--horas 24]`: incluye `revisar-pagos`, las cancelaciones pendientes, las
    activaciones sin terminar, las suscripciones con el cargo vencido o en estado dudoso, y los
    reembolsos y disputas de los últimos 30 días que no coincidan. Cada operación, en su transacción.
    Resumen en `procesos` y salida distinta de 0 si algo falló, sea de Stripe o inesperado.
  - `resincronizar(socio)`: la suscripción, sus facturas y los cobros de esa cuenta, con las mismas
    funciones. Los cambios se obtienen comparando el estado de antes y el de después.
- **Razón** (FR-049): solo se consulta lo que tiene algo pendiente.

## R19. Precio recurrente del plan

- **Decisión**: `comprobar_precio` valida los dos precios con una tabla de reglas. El recurrente ha de
  ser anual (`interval=year`, `interval_count=1`), activo, en euros, del mismo entorno y por el importe
  del plan. Cambiar el importe exige que los dos precios guardados cuadren.
- `planes.contratable(plan, ajustes, renovacion)` responde por cada modalidad de renovación.

## R20. Una hora entre el periodo y el cobro

- **(comprobado)** A la media hora de empezar el periodo, la factura es un borrador; a las dos horas,
  está pagada. Durante ese rato el estado es `caducada` y el bloque dice que se está cobrando. No se
  adelanta la vigencia: la anualidad solo existe con la factura pagada.

## R21. Correos

- Cuatro plantillas nuevas en el registro de la 013: `renovacion_activada`, `renovacion_cancelada` (con
  el motivo), `cuota_cambiada` y `cobro_fallido`. Las de la 015 añaden el próximo cargo. Todas con
  `clave_unica`.

## R22. Límites y permisos

- `POST /yo/renovacion` y `POST /yo/portal` comparten un límite de 20 por cuenta y hora
  (`area:renovacion`); contratar usa el de 10 de la 015.
- La clave restringida necesita además: escritura en suscripciones, facturas y portal de clientes, y
  lectura de reembolsos y disputas.

## R23. Pruebas

- pytest con el doble ampliado: suscripciones, facturas, cobros, disputas, portal y avisos firmados con
  la forma real de los objetos.
- vitest para textos, resumen y estados.
- `verificar-area-renovacion.mjs`, sin Stripe (estados sembrados por SQL) y con `--stripe` en modo de
  pruebas. Los relojes se crean con Stripe CLI y su cliente se asigna a la cuenta de prueba antes de
  contratar. **(comprobado)** Checkout los admite.
- El doble no puede validar los nombres de los parámetros: se comprueban con el SDK real y un
  transporte HTTP falso, y con el nivel `--stripe` (SC-010).

## R24. Desviaciones respecto a la ficha

- Tabla propia en lugar de columnas (R1) y sin `anualidades.stripe_invoice_id`.
- `POST /yo/renovacion` no contrata: solo desactiva y reanuda (R12).
- US10, que la ficha reparte entre reglas y alcance.
