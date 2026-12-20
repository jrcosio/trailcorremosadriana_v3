# 015 · `pagos-stripe` — Cuota con pago único en Stripe

| | |
|---|---|
| Entrega | 1 · Cuenta y membresía |
| Depende de | 014 |
| Láminas | [03 · Cuotas](../imagen_mockup/03-cuotas.png), [09 · Gestión de socios](../imagen_mockup/09-gestion.png) («Cuotas y pagos») |
| Origen | Funcional §3 «Alta, renovación y justificantes»; técnica §4.5, §4.6, §6.1–§6.3, §7, §9.3, §10.2 (checkout, pagos, webhook), §12, §15 |
| Lectura obligatoria | [BASE_COMUN.md](../BASE_COMUN.md); ficha [014](014-membresia-carnet.md) §5 y §6 |

## 1. Resumen y valor

Un corredor verificado se hace socio o renueva pagando su cuota anual con tarjeta en la página
alojada por Stripe. La web nunca ve datos de tarjeta y solo el backend, tras verificar el cobro
por un webhook firmado, concede la anualidad. Es la primera vez que la aplicación maneja dinero:
el peso está en la idempotencia, en las validaciones y en no activar nada por error.

Solo **renovación manual** (pago único). La suscripción automática es la 016.

## 2. Alcance

Incluye:

- `pagos`, `eventos_stripe` e `incidencias_pago`; referencia al Customer de Stripe en `cuentas`.
- Interfaz `Pasarela` con implementación Stripe (SDK oficial) y doble para pruebas.
- Checkout en modo `payment`, webhook `POST /api/stripe/webhook`, procesamiento idempotente y
  concesión de la anualidad mediante `conceder_anualidad` de la 014.
- Pantallas: **Mi membresía** (elegir modalidad, ver concepto, total, periodicidad y condiciones
  antes de salir), **Resultado del pago** («Verificando el pago») y **Mis pagos** con recibo.
- Correos de confirmación de alta y de renovación.
- Estado controlado «El alta está temporalmente indisponible» sin credenciales o sin precios.
- Panel: **Cuotas y pagos** (lista, filtros, detalle, exportar CSV), **incidencias** y
  comprobación de los identificadores de Price al guardar un plan.
- Orden de operador para revisar pagos pendientes antiguos (base de la conciliación de la 016).

Fuera de alcance:

- Suscripciones, `invoice.*`, Customer Portal, cambio de modo, reembolsos y disputas → 016.
- Recordatorios → 017. Pedidos de artículos → 022 (reutiliza esta pasarela).
- Aportaciones voluntarias: reservadas, sin implementar.
- Ejecutar reembolsos desde el panel: no.

## 3. Actores

Corredor verificado, socio, antiguo socio, Stripe (webhook) y administración.

## 4. Historias candidatas

| US | Prioridad | Historia | Prueba independiente |
|---|---|---|---|
| US1 | P1 | Como corredor verificado elijo Base o Colaborador, veo concepto, total, periodicidad y condiciones, y voy a pagar a Stripe. | El importe y el Price salen del servidor; el navegador solo envía plan y modo. |
| US2 | P1 | Como sistema, al recibir el cobro confirmado concedo la anualidad una sola vez, asigno el número de socio y envío la confirmación. | Reenviar el mismo evento diez veces, o en paralelo, deja un pago, una anualidad y un correo. |
| US3 | P1 | Como corredor que vuelve de Stripe veo «Verificando el pago» hasta que el backend confirma, con salida a Mis pagos. | Una URL de éxito falsificada no activa nada. Cerrar la pestaña y volver permite retomar la consulta. |
| US4 | P1 | Como socio renuevo antes de caducar sin perder días, o tras caducar desde hoy. | Las fechas cumplen las reglas de la 014. |
| US5 | P2 | Como corredor consulto mis pagos y descargo el recibo disponible, también cuando ya no soy socio. | Un pago de otra cuenta responde 404. |
| US6 | P2 | Como corredor que abandona o cuyo pago falla veo el estado conocido y puedo reintentar cuando el intento anterior se resuelva. | Un Checkout cancelado, expirado o rechazado no concede nada y queda registrado. |
| US7 | P2 | Como administrador reviso cuotas y pagos con filtros, veo incidencias y exporto. | El historial se ve completo aunque el socio haya caducado. |
| US8 | P2 | Como sistema, si el importe, la moneda, el plan o el titular no coinciden, no activo nada y abro una incidencia. | La incidencia aparece en el panel con el motivo. |
| US9 | P3 | Como operador despliego sin credenciales de Stripe y la web lo indica sin errores ni altas ficticias. | Con `PAGOS_ACTIVOS` apagado, Mi membresía muestra la indisponibilidad y el alta manual sigue funcionando. |

## 5. Reglas de negocio

Creación del Checkout (técnica §6.2):

1. Sesión con correo verificado; el plan está visible, admite renovación manual y tiene importe
   y Price válidos. Si no, 409 con mensaje.
2. No existe otro Checkout abierto ni una operación incompatible para esa cuenta. Se bloquea la
   fila de la cuenta para decidirlo.
3. Se crea el `pago` local en `pendiente` y después la sesión de Stripe, con **clave de
   idempotencia estable** para la misma operación lógica y metadatos mínimos (identificador del
   pago local y finalidad; sin correo ni nombre).
4. Se guardan las referencias y se devuelve `pago_id` y `checkout_url`.
5. La finalidad es `cuota_alta` si nunca fue socio y `cuota_renovacion` en otro caso.

Confirmación:

- **Regla de seguridad**: ni la URL de éxito, ni un parámetro, ni un botón, ni una captura del
  recibo conceden una membresía. Solo el webhook verificado o una consulta del backend a Stripe.
- El webhook lee el cuerpo **en bruto** antes de deserializar y verifica `Stripe-Signature` con
  el secreto del entorno. Firma inválida → 400 y nada más.
- Validaciones antes de conceder: entorno (pruebas o real) coherente, pago local existente y de
  esa cuenta, importe y moneda esperados, plan y finalidad correctos, estado realmente pagado.
  Cualquier discrepancia → sin activación, incidencia abierta.
- En una transacción: bloquear el pago, comprobar si ya se aplicó, marcarlo `pagado`, conceder la
  anualidad, encolar el correo y marcar el evento como procesado. Si la transacción falla, el
  evento queda sin procesar y se responde error para que Stripe reintente.
- Idempotencia doble: por `stripe_event_id` y por restricciones únicas de negocio (sesión,
  PaymentIntent, relación anualidad–pago). Eventos distintos pueden referirse al mismo pago.
- Orden: un fallo antiguo no convierte un pago confirmado en impagado. Ante la duda se consulta
  el estado actual en Stripe.

Eventos de esta feature:

| Evento | Comportamiento |
|---|---|
| `checkout.session.completed` | Pago único: verificar el cobro y aplicar la cuota. |
| `checkout.session.async_payment_succeeded` / `_failed` | Solo si se habilitan métodos diferidos: confirmar o registrar el fallo. |
| `checkout.session.expired` | Marcar el pendiente como `expirado`; nunca invalida un pago confirmado. |

Retorno del navegador: «Verificando el pago», consulta a `GET /yo/pagos/{id}` con un límite
razonable de intentos, y siempre un enlace a Mis pagos y al perfil. El retorno cancelado no
activa nada.

Recibos: se ofrece el justificante que Stripe facilite. No se llama «factura» a un justificante
sin comprobar su naturaleza.

Contabilidad: cuotas, compras de artículos y aportaciones se cuentan **por separado**. El panel
muestra importe bruto de cuotas confirmadas, reembolsos y neto de reembolsos, sin confundirlo con
el saldo liquidado por Stripe. Las anualidades manuales (P15) van en su propia línea.

## 6. Modelo de datos (propuesta)

`pagos` — `id` (BigInt), `cuenta_id` (FK `RESTRICT`), `socio_id` (anulable), `plan_id`
(anulable), `finalidad`, `renovacion`, `importe_centimos`, `moneda`, `reembolsado_centimos`,
`estado`, `proveedor` (`stripe`), `stripe_checkout_id`, `stripe_payment_intent_id`,
`stripe_invoice_id` (únicos cuando no son nulos), `clave_idempotencia` (única), `pagado_en`,
`motivo_fallo` (resumido y seguro), `url_recibo`, fechas. Índices por cuenta, estado y fecha.

`eventos_stripe` — `stripe_event_id` (único), `tipo`, `objeto_id`, `modo_real` (bool),
`recibido_en`, `procesado_en`, `estado` (`recibido`, `procesado`, `ignorado`, `error`),
`intentos`, `ultimo_error`. Sin la carga completa ni datos de medios de pago.

`incidencias_pago` — `id`, `pago_id` (anulable), `cuenta_id` (anulable), `tipo`, `detalle`,
`estado` (`abierta`, `resuelta`), `resuelta_por`, `resuelta_en`, `creado_en`.

Cambios: `cuentas.stripe_customer_id` (único, anulable); FK `anualidades.pago_id → pagos.id`.

Migración: `0013_pagos`.

## 7. API

| Método y ruta | Acceso | Entrada → salida |
|---|---|---|
| `POST /api/area/yo/checkout` | Verificada, escritura | `plan`, `renovacion: "manual"` → `{pago_id, checkout_url}`; nunca acepta importe, cuenta ni estado |
| `GET /api/area/yo/pagos` | `requiere_cuenta` | Historial paginado |
| `GET /api/area/yo/pagos/{id}` | Propietario | Estado confirmado y, si procede, la anualidad vigente; 404 si es ajeno |
| `POST /api/stripe/webhook` | Firma de Stripe | 2xx tras el commit; error recuperable ante un fallo transitorio |
| `GET /api/admin/area/pagos` | Panel | Filtros por fecha, cuenta, finalidad, plan, estado e incidencia; paginación |
| `GET /api/admin/area/pagos/{id}` | Panel | Detalle con referencias de Stripe útiles para soporte |
| `GET /api/admin/area/pagos/exportar` | Panel, auditado | CSV |
| `GET /api/admin/area/incidencias`, `POST /incidencias/{id}/resolver` | Panel | Lista y cierre con nota |

`GET /api/area/planes` pasa a devolver `contratable` real y el motivo cuando no lo es.

## 8. Pantallas

- `/area-penasagra/membresia`: modalidad, renovación (solo manual por ahora), resumen de
  concepto, total, periodicidad y condiciones, y **Continuar al pago**.
- `/area-penasagra/pagos/resultado`: «Verificando el pago» → confirmado, pendiente o no
  completado.
- `/area-penasagra/pagos`: historial con estado en palabras y **Ver recibo**.
- El inicio muestra «Consultar el estado» cuando hay una operación abierta.
- `/admin/area-penasagra/pagos`, `/pagos/{id}`, `/incidencias`.

Divergencias de las láminas ya resueltas:

- **03**: los verdes y el logotipo no son los de la web. Falta lo que la especificación obliga a
  mostrar antes de salir: concepto, total, periodicidad y condiciones. La opción «Automática» y
  su casilla de aceptación se activan en la 016; aquí no se muestran. «Gestionar renovación» es
  de la 016.
- **09 «Cuotas y pagos»**: el listado lleva además cuenta, número de socio, plan, tipo de
  renovación, importe, fecha de confirmación, importe reembolsado y alertas. «Resincronizar» es
  de la 016.

## 9. Integración con el código existente

- Backend nuevo: `models/pagos.py`, `pagos/pasarela.py` (interfaz), `pagos/stripe.py`,
  `pagos/simulada.py` (solo pruebas), `services/pagos.py`, `api/area_pagos.py`,
  `api/stripe_webhook.py`, `api/admin_area_pagos.py`.
- El webhook se registra **sin** las dependencias de Origin ni de CSRF; el resto de rutas las
  conserva.
- Dependencia nueva: SDK oficial `stripe`, con versión de paquete y de API fijadas tras la prueba
  en modo de pruebas.
- Reutiliza: `services/membresia.conceder_anualidad`, `services/correo.encolar`,
  `services/auditoria.registrar`.
- Frontend: pantallas en `src/area/pantallas/`, panel en `components/admin/area/`.
- Caddy: sin cambios de ruta (el webhook ya cae en `/api/*`); comprobar que no altera el cuerpo.

## 10. Seguridad y privacidad

- Sin números de tarjeta ni CVC en la web: Checkout alojado. La clave publicable no hace falta.
- Secretos solo en variables de entorno; nunca en registros ni en respuestas.
- Metadatos de Stripe sin correo, nombre ni DNI.
- El doble de la pasarela **no se puede activar** fuera de las pruebas: no existe una variable
  que permita hacerse socio sin pagar en un entorno público.
- El administrador no puede marcar «pagado por Stripe», fabricar una confirmación ni editar un
  importe histórico.

## 11. Aceptación

Casos de la técnica §12 que cierra: primer pago manual confirmado; Checkout cancelado, pendiente
o rechazado; retorno de éxito falsificado; webhook sin firma válida; duplicados y eventos
desordenados (parte de pago único); importe o propietario no coincidente; renovación manual
anticipada; acceso a otro pago denegado; credenciales ausentes; panel con totales reales.

Propios: `SameSite=Strict` no rompe el retorno desde Stripe; el webhook responde error si la
transacción falla y el reintento la completa; caída de Stripe al crear el Checkout deja el pago
local en un estado recuperable.

**Validación obligatoria con Stripe en modo de pruebas** (Stripe CLI o sandbox) antes de dar la
feature por terminada. Las pruebas con el doble no la sustituyen. Nunca un cargo real.

## 12. Configuración y operación

- Variables: `PAGOS_ACTIVOS`, `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`. Los Price viven en
  `planes_socio`.
- `docs/desarrollo.md`: cómo reenviar webhooks al entorno local con Stripe CLI.
- `docs/operacion.md`: alta del endpoint del webhook y eventos suscritos.

## 13. Decisiones para `clarify` y datos pendientes

| Decisión | Recomendación |
|---|---|
| Procesar el webhook en línea o por cola | En línea, dentro de la transacción, respondiendo 2xx tras el commit y error ante fallos transitorios. |
| Métodos de pago diferidos | Solo tarjeta al principio; sin métodos asíncronos. |
| Caducidad del Checkout abierto | La de Stripe; el pendiente local se marca `expirado` con el evento o con la revisión de pendientes antiguos. |
| Espera en «Verificando el pago» | Consultas espaciadas durante un máximo aproximado de un minuto y, después, mensaje con enlace a Mis pagos. |

Pendiente de la asociación, **bloquea la prueba real**: cuotas de Base y Colaborador;
identificadores de Price de pago único; clave restringida y secreto del webhook de pruebas, por
canal seguro. Hasta tenerlos se avanza con el doble y se deja la feature a falta de la validación
en modo de pruebas, indicado en el estado del proyecto.

## 14. Texto para `/speckit-specify`

```text
Feature 015 «pagos-stripe»: cuota anual con pago único en Stripe.

Un corredor con el correo verificado elige la modalidad de socio (Base o Colaborador), ve el
concepto, el total, la periodicidad y las condiciones, y paga su cuota anual en la página alojada
por Stripe. La web no maneja datos de tarjeta. Solo el servidor, tras verificar el cobro
confirmado por Stripe, concede la anualidad: ni la página de retorno, ni un parámetro, ni un
botón activan nada. Al volver, la persona ve «Verificando el pago» hasta que el servidor confirma
el resultado, y siempre puede consultar la misma operación desde Mis pagos, aunque cierre la
pestaña o caduque su sesión.

El primer pago confirmado asigna el número de socio y abre una anualidad de doce meses; una
renovación con anualidad vigente conserva el tiempo ya pagado y, tras caducar, el periodo empieza
con el nuevo pago. Un pago abandonado, caducado o rechazado no concede nada y queda registrado
con su estado. Las confirmaciones repetidas, simultáneas o desordenadas no duplican pagos,
anualidades ni correos. Si el importe, la moneda, el plan o el titular no coinciden, no se activa
nada y se abre una incidencia para la administración.

La persona consulta su historial y sus recibos, también cuando ya no es socia. El administrador
revisa cuotas y pagos con filtros, ve las incidencias y exporta, sin poder fabricar un pago ni
editar importes pasados. Cada pago queda registrado. Cuotas, compras y aportaciones se
contabilizan por separado.

Sin credenciales o sin precios configurados, la contratación aparece como temporalmente
indisponible, sin errores y sin altas ficticias. Esta feature cubre solo la renovación manual; la
renovación automática es la siguiente.

Detalle: docs/socios/features/015-pagos-stripe.md y docs/socios/BASE_COMUN.md.
```
