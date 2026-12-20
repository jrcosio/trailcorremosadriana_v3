# 016 · `renovacion-automatica` — Suscripción anual, portal y conciliación

| | |
|---|---|
| Entrega | 1 · Cuenta y membresía |
| Depende de | 015 |
| Láminas | [03 · Cuotas](../imagen_mockup/03-cuotas.png) (renovación y «Gestionar renovación»), [12 · Editores](../imagen_mockup/12-editores.png) («Editar plan») |
| Origen | Funcional §3 «Alta, renovación y justificantes»; técnica §4.3, §6.4, §6.5, §7 (facturas, suscripción, reembolsos, reconciliación), §9.2 «resincronizar», §9.4 |
| Lectura obligatoria | [BASE_COMUN.md](../BASE_COMUN.md); fichas [014](014-membresia-carnet.md) §5 y [015](015-pagos-stripe.md) §5 |

## 1. Resumen y valor

El socio puede elegir que su cuota se renueve sola cada año, con su consentimiento expreso, y
gestionarla (método de pago, cancelar la siguiente renovación) sin escribir a la asociación. La
administración gana la conciliación con Stripe y el tratamiento de reembolsos y disputas.

La dificultad está en los cruces: una factura pagada es lo único que concede una anualidad,
cambiar de modo no puede cobrar dos veces el mismo periodo y cancelar no quita lo ya pagado.

## 2. Alcance

Incluye:

- Checkout en modo `subscription` con el Price recurrente y aceptación expresa del cargo futuro.
- Campos de suscripción en `socios`; eventos `invoice.paid`, `invoice.payment_failed` y
  `customer.subscription.created/updated/deleted`.
- Customer Portal de Stripe (método de pago, datos de facturación, cancelar al final del
  periodo), configurado para no permitir cambios de plan ni cobros no soportados.
- Cambio de modo automática → manual y manual → automática sin doble cobro.
- Reembolsos y disputas: actualización del registro económico e incidencia.
- Conciliación: orden `conciliar-pagos` y acción «Resincronizar» en la ficha del socio.
- Baja: la ficha distingue desactivar la renovación, suspender beneficios y tramitar la baja de
  la cuenta.
- Correos: renovación confirmada y renovación automática cancelada (el de cobro fallido lo
  programa la 017; aquí se deja la incidencia y el aviso inmediato).

Fuera de alcance:

- Recordatorios de próximo cargo y de vencimiento → 017.
- Cambio de modalidad (Base ↔ Colaborador) con prorrateo: pendiente de decisión de la
  asociación; no se habilita.
- Reembolsar desde el panel: no. Se hace en Stripe y la aplicación lo refleja.

## 3. Actores

Socio, antiguo socio, Stripe y administración.

## 4. Historias candidatas

| US | Prioridad | Historia | Prueba independiente |
|---|---|---|---|
| US1 | P1 | Como corredor contrato la cuota con renovación automática aceptando expresamente el cargo anual. | Sin marcar la aceptación no se puede continuar; queda registrada con fecha. |
| US2 | P1 | Como sistema concedo cada anualidad solo al confirmarse la factura de esa anualidad, con el periodo que facturó Stripe. | Primer pago automático: factura y suscripción vinculadas y una sola anualidad. Una actualización de suscripción no concede nada. |
| US3 | P1 | Como socio desactivo la siguiente renovación y conservo el acceso hasta el fin de lo pagado. | No hay cargo nuevo; el carnet sigue activo hasta `fin`. |
| US4 | P1 | Como socio abro el portal para actualizar mi método de pago. | El portal solo permite lo soportado; al volver, el estado está sincronizado. |
| US5 | P2 | Como sistema, si el cobro de la renovación falla, registro la incidencia, aviso y no amplío la vigencia. | La anualidad anterior aún válida se conserva; si después se paga, se concede la nueva según la factura. |
| US6 | P2 | Como socio cambio entre renovación manual y automática sin pagar dos veces el mismo periodo. | Con anualidad manual vigente, la automática empieza al terminar esta; con cargo automático pendiente no se admite un pago manual del mismo periodo. |
| US7 | P2 | Como administrador veo un reembolso o una disputa en el pago y su incidencia. | El importe reembolsado se actualiza; la revocación solo ocurre si la política aprobada lo dice. |
| US8 | P2 | Como administrador resincronizo un socio con Stripe y veo qué cambió. | La acción reutiliza la misma lógica idempotente y queda auditada. |
| US9 | P3 | Como operador ejecuto la conciliación y obtengo las discrepancias sin consultar todas las suscripciones. | Repetirla no cambia nada si no hay novedades. |

## 5. Reglas de negocio

Suscripción:

- No se hace ningún cobro recurrente sin consentimiento explícito de importe, periodicidad y
  condiciones.
- Una sola suscripción activa por cuenta. Los cambios se procesan con bloqueo de la fila del
  socio.
- Cada anualidad se concede **únicamente** con la factura válida de esa anualidad:
  - se valida la suscripción, que la línea elegible corresponde al Price de la cuota y el periodo
    facturado; prorrateos, ajustes u otros conceptos no equivalen a una anualidad;
  - `inicio` y `fin` son los **límites del periodo facturado por Stripe**, comprobando que
    corresponden a un plan anual; no se suman doce meses a la hora de llegada del webhook;
  - una factura gratuita ajena a una cuota no es un pago.
- Una misma factura y su PaymentIntent producen **una** fila de pago y **una** anualidad.

Eventos de esta feature:

| Evento | Comportamiento |
|---|---|
| `checkout.session.completed` (suscripción) | Vincular Customer y suscripción. No concede nada. |
| `invoice.paid` | Validar y conceder la anualidad una sola vez. |
| `invoice.payment_failed` | Incidencia y aviso; la vigencia no se amplía. |
| `customer.subscription.created/updated/deleted` | Sincronizar estado y preferencia de renovación. Nunca conceden anualidades. |
| Reembolso y disputa | Actualizar `reembolsado_centimos` y el estado del pago, abrir incidencia y aplicar la política aprobada. |

Cambio de modo (técnica §6.5):

- **Automática → manual**: cancelar la renovación al fin del periodo, verificar con Stripe y
  conservar el acceso hasta el vencimiento. Mientras haya un cargo automático programado sin
  resolver para un periodo, no se permite un pago manual de ese periodo.
- **Manual → automática**: la suscripción arranca al terminar la anualidad manual ya pagada o en
  la renovación siguiente. Nunca se inicia una suscripción que cobre de inmediato y duplique la
  cuota abonada. Si hace falta programación en Stripe, se valida su compatibilidad y se pide
  consentimiento expreso.
- La pantalla dice sin ambigüedad: fecha del próximo cargo, cuándo termina el periodo y si la
  renovación está desactivada o pendiente de cambio.

Estados que no se confunden: un cobro de renovación pendiente o fallido **no** quita el acceso a
un periodo ya pagado; desactivar la renovación **no** cancela el periodo abonado.

Reembolsos y disputas: la aplicación refleja el hecho económico y abre incidencia. La revocación
de una anualidad la decide la **política aprobada por la asociación**; mientras no exista, no se
revoca automáticamente y la administración decide caso a caso con la revocación de la 014.

Conciliación: revisa pendientes antiguos, facturas, suscripciones y discrepancias; consulta a
Stripe solo lo necesario; reutiliza los mismos servicios idempotentes; no realiza cobros.

Baja de la cuenta (amplía la 013): con una suscripción activa, primero se cancela la renovación;
la baja no borra pagos ni anualidades.

## 6. Modelo de datos (propuesta)

Cambios en `socios`: `stripe_subscription_id` (único, anulable), `estado_suscripcion` (texto del
proveedor, anulable), `cancelar_al_final` (bool), `proximo_cargo_en` (anulable),
`renovacion_aceptada_en`.

Cambios en `anualidades`: `stripe_invoice_id` (único cuando no es nulo).

Cambios en `pagos`: uso de `stripe_invoice_id` y de `reembolsado_centimos`; estados
`reembolsado_parcial`, `reembolsado` y `disputado`.

Migración: `0014_suscripciones`.

## 7. API

| Método y ruta | Acceso | Entrada → salida |
|---|---|---|
| `POST /api/area/yo/checkout` (ampliado) | Verificada, escritura | Acepta `renovacion: "automatica"` con `acepta_renovacion: true` |
| `POST /api/area/yo/portal` | Propietario con Customer válido, escritura | → `{portal_url}` |
| `POST /api/area/yo/renovacion` | Socio, escritura | `modo`, `acepta_renovacion?`, `version` → estado de la renovación; 409 si el cambio duplicaría un cobro |
| `GET /api/area/yo` (ampliado) | `requiere_cuenta` | `renovacion`: modo, próximo cargo, fin de periodo, cancelación o cambio pendientes |
| `POST /api/admin/area/socios/{id}/resincronizar` | Panel, escritura, auditado | → diferencias aplicadas |
| `PATCH /api/admin/area/planes/{id}` (ampliado) | Panel | Price recurrente, comprobado contra Stripe |

## 8. Pantallas

- `/area-penasagra/membresia`: aparece la opción «Automática · cargo anual» con su casilla de
  aceptación; para un socio, el bloque **Renovación** con el modo actual, el próximo cargo o el
  fin de vigencia, y las acciones disponibles (**Gestionar el método de pago**, **Desactivar la
  renovación**, **Activar la renovación automática**).
- `/area-penasagra/perfil`: la baja explica las tres cosas distintas (desactivar renovación,
  baja de cuenta) y lo que conserva cada una.
- `/admin/area-penasagra/socios/{id}`: estado de la suscripción, próximo cargo y
  **Resincronizar**; reembolsos y disputas en el detalle del pago.

Divergencias de las láminas ya resueltas:

- **03**: «Acepto la renovación automática anual» solo aparece al elegir «Automática» y es
  obligatoria. «Gestionar renovación» abre el bloque de renovación, no directamente el portal.
- **12 «Editar plan»**: las dos modalidades de renovación son disponibilidades independientes,
  cada una con su Price.

## 9. Integración con el código existente

- Se amplían `pagos/pasarela.py` y `pagos/stripe.py` (suscripción, portal, consulta de factura y
  suscripción), `services/pagos.py`, `api/stripe_webhook.py`, `services/membresia.py` (concesión
  con periodo facturado) y `cli.py` (`conciliar-pagos`).
- Nuevo: `services/renovacion.py`, `services/conciliacion.py`.
- Configuración del portal en Stripe documentada en `docs/operacion.md` (no es código).

## 10. Seguridad y privacidad

- El portal se abre solo para el Customer de la cuenta en sesión.
- La resincronización nunca «fabrica» un pago: aplica lo que Stripe dice, con la misma
  validación que el webhook.
- El consentimiento de la renovación se guarda con fecha y con el importe y la periodicidad
  mostrados.

## 11. Aceptación

Casos de la técnica §12 que cierra: primer pago automático confirmado; duplicados y eventos
desordenados (parte de facturas y suscripción); renovación automática pagada; cobro automático
fallido; cancelación de renovación; cambio de modo; reembolso y disputa.

Propios: dos cambios de modo simultáneos dejan un único estado coherente; `invoice.paid` antes
que `checkout.session.completed` no pierde la anualidad; la conciliación tras una caída del
webhook recupera las facturas pendientes sin duplicar.

Validación obligatoria con Stripe en modo de pruebas, incluidos los relojes de prueba para
simular la renovación anual.

## 12. Configuración y operación

- Sin variables nuevas: los Price recurrentes viven en `planes_socio`.
- `docs/operacion.md`: eventos suscritos del webhook, configuración del Customer Portal y cómo
  ejecutar la conciliación a mano.
- La ejecución periódica de la conciliación la programa la 017.

## 13. Decisiones para `clarify` y datos pendientes

| Decisión | Recomendación |
|---|---|
| Cómo implementar manual → automática con anualidad vigente | Diferir el inicio de la suscripción al `fin` de la anualidad vigente, validándolo en modo de pruebas; si no es viable, ofrecer el cambio solo en la renovación siguiente. |
| Cambio de modalidad con suscripción activa | No habilitarlo hasta que la asociación lo decida. |
| Reembolso total de una cuota | No revocar automáticamente: incidencia y decisión administrativa. |
| Disputa abierta | No suspender automáticamente: incidencia. |

Pendiente de la asociación: identificadores de **Price recurrente** de cada modalidad; **política
de reembolso, fraude y revocación**; **gestión de cambios de plan y de altas anticipadas
automáticas**; condiciones de baja. Sin la política, las acciones automáticas de revocación
quedan desactivadas.

## 14. Texto para `/speckit-specify`

```text
Feature 016 «renovacion-automatica»: suscripción anual, portal de facturación y conciliación.

El socio puede elegir que su cuota se renueve automáticamente cada año mediante Stripe, siempre
con su aceptación expresa del importe, la periodicidad y las condiciones; nunca hay cobros
recurrentes sin ese consentimiento. Cada anualidad se concede únicamente cuando se confirma la
factura de esa anualidad, con el periodo realmente facturado; una actualización de la suscripción
no concede nada, y una misma factura no produce dos pagos ni dos anualidades.

El socio ve su modalidad de renovación, la fecha del próximo cargo y cuándo termina su periodo, y
puede actualizar su método de pago y sus datos de facturación, y desactivar la siguiente
renovación conservando el acceso hasta el fin de lo ya pagado. Puede cambiar entre renovación
manual y automática sin que se cobre dos veces el mismo periodo. Si el cobro de una renovación
falla, se registra la incidencia, se le avisa y su vigencia no se amplía, pero conserva el periodo
anterior aún válido; si después se confirma el pago, se concede la nueva anualidad. La ficha
distingue desactivar la renovación, suspender beneficios y tramitar la baja de la cuenta.

La administración ve reembolsos y disputas con su importe e incidencia; la política aprobada por
la asociación determina cualquier revocación. Puede resincronizar un socio con Stripe y dispone
de una conciliación ejecutable que revisa operaciones pendientes y discrepancias sin duplicar
nada. No puede fabricar pagos ni reembolsar desde el panel.

Detalle: docs/socios/features/016-renovacion-automatica.md y docs/socios/BASE_COMUN.md.
```
