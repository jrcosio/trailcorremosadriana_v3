# Feature Specification: Renovación automática, portal de facturación y conciliación

**Feature Branch**: `016-renovacion-automatica`

**Created**: 2026-12-22

**Status**: Draft

**Input**: User description: "Feature 016 «renovacion-automatica»: suscripción anual, portal de
facturación y conciliación. El socio puede elegir que su cuota se renueve automáticamente cada año
mediante Stripe, siempre con su aceptación expresa del importe, la periodicidad y las condiciones;
nunca hay cobros recurrentes sin ese consentimiento. Cada anualidad se concede únicamente cuando se
confirma la factura de esa anualidad, con el periodo realmente facturado; una actualización de la
suscripción no concede nada, y una misma factura no produce dos pagos ni dos anualidades. El socio
ve su modalidad de renovación, la fecha del próximo cargo y cuándo termina su periodo, y puede
actualizar su método de pago y sus datos de facturación, y desactivar la siguiente renovación
conservando el acceso hasta el fin de lo ya pagado. Puede cambiar entre renovación manual y
automática sin que se cobre dos veces el mismo periodo. Si el cobro de una renovación falla, se
registra la incidencia, se le avisa y su vigencia no se amplía, pero conserva el periodo anterior
aún válido; si después se confirma el pago, se concede la nueva anualidad. La ficha distingue
desactivar la renovación, suspender beneficios y tramitar la baja de la cuenta. La administración
ve reembolsos y disputas con su importe e incidencia; la política aprobada por la asociación
determina cualquier revocación. Puede resincronizar un socio con Stripe y dispone de una
conciliación ejecutable que revisa operaciones pendientes y discrepancias sin duplicar nada. No
puede fabricar pagos ni reembolsar desde el panel. Decisiones del propietario en esta sesión:
suspender la membresía desactiva la siguiente renovación (P28); si cambia la cuota, se desactiva la
renovación de quienes aceptaron el importe anterior, se les avisa y renuevan como si fuera la
primera vez (P29); un reembolso total revoca la anualidad, el parcial y la disputa solo abren
incidencia (P30). Detalle: docs/socios/features/016-renovacion-automatica.md y
docs/socios/BASE_COMUN.md."

Documentos de origen: [ficha de la feature](../../docs/socios/features/016-renovacion-automatica.md),
[base común del área](../../docs/socios/BASE_COMUN.md), [roadmap del área](../../docs/socios/ROADMAP.md),
la [feature 014](../014-membresia-carnet/spec.md) (planes, anualidades, suspensión y revocación) y la
[feature 015](../015-pagos-stripe/spec.md) (pagos, avisos de Stripe e incidencias), que esta amplía.
Láminas de referencia (ilustran el recorrido, no el diseño):
[03 · Cuotas](../../docs/socios/imagen_mockup/03-cuotas.png) y
[12 · Editores](../../docs/socios/imagen_mockup/12-editores.png) («Editar plan»).

## Clarifications

### Session 2026-12-22

Decisiones de producto preguntadas al propietario antes de especificar. Se registran como P28–P30 en
`docs/referencia/DISCREPANCIAS.md`.

- Q: ¿Qué pasa con la renovación automática de un socio al que se le suspende la membresía? → A: se
  desactiva. Conserva lo pagado, no se le cobra otro año y, al reactivarlo, decide él si vuelve a
  aceptarla (P28; FR-034, US10).
- Q: Si la asociación cambia el importe de la cuota, ¿qué ocurre con quien aceptó la renovación
  automática por el importe anterior? → A: se le avisa de que la cuota ha cambiado y renueva él
  mismo, como si fuera la primera vez. Su renovación automática queda desactivada (P29; FR-035,
  US10).
- Q: Cuando se reembolsa una cuota en Stripe, ¿se retira la anualidad? → A: si se reembolsa todo, la
  anualidad se revoca al momento. Un reembolso parcial o una disputa solo abren una incidencia (P30;
  FR-041–FR-043, US7).

Cerradas con la recomendación de la ficha, sin pregunta porque no son de producto o porque la ficha
ya las resuelve (ROADMAP §3.4). Se recogen en «Assumptions»:

- con una anualidad pagada por delante, la renovación automática empieza el día en que esta termina,
  sin cobrar nada hoy (FR-008), siempre que la validación en modo de pruebas lo confirme;
- el cambio de modalidad (Base ↔ Colaborador) con la renovación automática activa no se habilita
  (FR-031);
- la conciliación se ejecuta a mano; la 017 la programará (FR-050).

Precisiones de esta sesión, deducidas sin pregunta:

- lo que desactiva **la persona** se puede deshacer mientras no termine el periodo; lo que desactiva
  **la asociación o el sistema** es definitivo y exige volver a contratar y aceptar (FR-024, FR-036);
- la baja de la cuenta no se completa si no se ha podido cancelar antes la renovación, para que
  nadie reciba un cargo después de irse (FR-037);
- la suspensión de la cuenta (013) y la revocación de la anualidad vigente o futura (014) también
  desactivan la renovación, por el mismo motivo que P28 y P30 (FR-034).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Contratar la cuota con renovación automática (Priority: P1)

Como corredor con el correo verificado, elijo que mi cuota se renueve sola cada año, veo cuánto y
cuándo se me cobrará y lo acepto expresamente antes de ir a la página de Stripe.

**Why this priority**: es la puerta de la feature. Sin una aceptación expresa y registrada, cualquier
cargo futuro sería un cobro no consentido.

**Independent Test**: con un plan que admite las dos renovaciones, elegir «Automática», comprobar que
no se puede continuar sin marcar la aceptación, marcarla y llegar a la página de Stripe. En la base
quedan el importe, la periodicidad, las condiciones y la fecha aceptados.

**Acceptance Scenarios**:

1. **Given** una modalidad que admite las dos renovaciones, **When** la persona abre Mi membresía,
   **Then** puede elegir «Manual» o «Automática · cargo anual». La manual aparece elegida y la
   automática es siempre una elección activa.
2. **Given** «Automática» elegida, **When** revisa el resumen, **Then** ve, antes de salir de la web:
   - el importe de cada cargo y que se repite una vez al año hasta que la desactive;
   - la fecha del primer cargo y la del siguiente;
   - que puede desactivarla cuando quiera desde Mi membresía y conserva lo ya pagado;
   - que, si la cuota cambia, no se le cobrará el importe nuevo sin que vuelva a aceptarlo (P29);
   - lo que ya mostraba el resumen de la 015 (concepto, Stripe y condiciones aceptadas).
3. **Given** ese resumen, **When** intenta continuar sin marcar la aceptación, **Then** no puede, y se
   le indica qué falta. La casilla nunca aparece marcada de antemano ni con la renovación manual.
4. **Given** una petición automática sin la aceptación, o con cualquier campo de más, **When** llega
   al servidor, **Then** se rechaza nombrando el campo y no se crea nada.
5. **Given** la aceptación marcada y sin ninguna anualidad pagada por delante, **When** continúa,
   **Then** se registra la aceptación, se crea el pago pendiente y va a la página de Stripe, que cobra
   hoy la primera anualidad.
6. **Given** una operación automática sin terminar, **When** vuelve a la web, **Then** puede
   continuarla o anularla como cualquier pago de la 015. Anularla no deja ninguna renovación activa.
7. **Given** una modalidad que solo admite una de las dos renovaciones, **When** la elige, **Then**
   solo ve esa. Si la automática no está disponible, no aparece y la manual sigue igual que en la 015.
8. **Given** una cuenta con una renovación automática activa, **When** intenta contratar otra, **Then**
   se rechaza y se le remite al bloque Renovación.

---

### User Story 2 - Conceder cada anualidad solo con su factura pagada (Priority: P1)

Como sistema, concedo cada anualidad una sola vez, cuando Stripe confirma que la factura de esa
anualidad está pagada, y con el periodo que facturó.

**Why this priority**: es la única forma legítima de que un cargo recurrente prorrogue la membresía.
Un error aquí regala años o cobra sin darlos.

**Independent Test**: confirmar el primer pago automático con sus avisos en todos los órdenes y
repetidos, y comprobar que quedan un pago, una anualidad y un correo. Enviar solo actualizaciones de
la suscripción y comprobar que no se concede nada.

**Acceptance Scenarios**:

1. **Given** un pago automático pendiente, **When** Stripe confirma la factura pagada, **Then**, en una
   sola operación, el pago pasa a «Pagado», se concede la anualidad con el inicio y el fin que facturó
   Stripe, se asigna el número si es la primera vez, y se envía un correo con la fecha del próximo
   cargo.
2. **Given** una renovación automática activa, **When** llega el año siguiente y Stripe cobra la
   factura, **Then** aparece un pago nuevo de renovación y una anualidad que empieza exactamente donde
   terminaba la anterior.
3. **Given** los avisos de la misma factura repetidos, simultáneos o desordenados (la factura antes
   que el fin del pago, o al revés), **When** llegan, **Then** hay un solo pago, una sola anualidad y
   un solo correo.
4. **Given** una actualización de la suscripción, de cualquier tipo, **When** llega, **Then** se
   actualiza lo que se muestra de la renovación y nunca se concede una anualidad.
5. **Given** una factura con otro importe, otra moneda, otro precio, un prorrateo, varias líneas o un
   periodo que no es de un año, **When** se paga, **Then** no se concede nada, el dinero queda
   registrado como cobrado y en revisión, y se abre una incidencia.
6. **Given** una factura de cero euros (la de una renovación que empieza más adelante), **When** llega,
   **Then** no se registra como pago ni concede nada.
7. **Given** una factura pagada de una cuenta que ya no está activa, **When** llega, **Then** el cobro
   queda registrado, no concede nada y se abre una incidencia.

---

### User Story 3 - Desactivar la siguiente renovación (Priority: P1)

Como socio con renovación automática, la desactivo cuando quiera, sin escribir a la asociación, y
conservo mi membresía hasta el fin de lo pagado.

**Why this priority**: nadie debe aceptar un cargo recurrente que no sepa cómo parar. Es la
contrapartida obligada de US1.

**Independent Test**: con una renovación activa, desactivarla y comprobar que Stripe no vuelve a
cobrar, que el carnet sigue activo hasta el fin y que la pantalla lo dice con la fecha.

**Acceptance Scenarios**:

1. **Given** una renovación activa, **When** el socio abre Mi membresía, **Then** ve el bloque
   Renovación con el modo, el importe y la fecha del próximo cargo, y cuándo termina su periodo.
2. **Given** ese bloque, **When** pulsa «Desactivar la renovación» y lo confirma, **Then** Stripe deja
   de renovar, la pantalla dice «Renovación desactivada» y hasta cuándo es socio, y recibe un correo.
   El carnet, el número y la anualidad no cambian.
3. **Given** una renovación desactivada por el propio socio y todavía dentro del periodo, **When**
   pulsa «Volver a activarla» y acepta de nuevo, **Then** vuelve a estar activa, sin cobro alguno hoy,
   si el importe sigue siendo el mismo.
4. **Given** que Stripe no responde, **When** la desactiva, **Then** no se da por desactivada; se
   explica y se puede reintentar.
5. **Given** dos pestañas o dos pulsaciones a la vez, **When** una activa y otra desactiva, **Then**
   queda un único estado coherente, y la que llega tarde ve que la situación había cambiado.
6. **Given** la renovación desactivada, **When** termina el periodo, **Then** la membresía caduca con
   las reglas de la 014, no hay ningún cargo y puede renovar cuando quiera.

---

### User Story 4 - Gestionar el método de pago en el portal (Priority: P1)

Como socio con renovación automática, abro el portal de Stripe para cambiar mi tarjeta o mis datos de
facturación, y al volver veo el estado al día.

**Why this priority**: sin poder cambiar la tarjeta, cada caducidad acabaría en un cobro fallido y en
un mensaje a la asociación. La web nunca maneja la tarjeta.

**Independent Test**: abrir el portal desde Mi membresía, comprobar que solo ofrece lo soportado,
cambiar la tarjeta, volver y comprobar que el bloque refleja el estado real.

**Acceptance Scenarios**:

1. **Given** una renovación automática, **When** el socio pulsa «Gestionar el método de pago», **Then**
   va al portal de Stripe de su propia cuenta y puede volver a Mi membresía.
2. **Given** el portal, **When** lo recorre, **Then** puede cambiar el método de pago y los datos de
   facturación, ver sus facturas y cancelar al final del periodo. No puede cambiar de modalidad, de
   cantidad ni de precio, ni pausar, ni cancelar al instante.
3. **Given** que cancela la renovación desde el portal, **When** vuelve, **Then** Mi membresía la
   muestra desactivada, igual que si lo hubiera hecho en la web.
4. **Given** una cuenta sin renovación automática ni pagos en Stripe, **When** pide el portal, **Then**
   se rechaza. Ninguna petición puede abrir el portal de otra cuenta.
5. **Given** un portal mal configurado, que permite algo no soportado, **When** se pide, **Then** no se
   abre: la persona ve que no está disponible y el operador, el motivo en el registro.

---

### User Story 5 - Avisar si falla el cobro de la renovación (Priority: P2)

Como sistema, si Stripe no puede cobrar la renovación, registro la incidencia, aviso al socio y no
amplío su vigencia. Si después se cobra, concedo la anualidad.

**Why this priority**: las tarjetas caducan. Sin aviso, el socio creería estar al día.

**Independent Test**: simular un cobro rechazado y comprobar que hay una incidencia, un correo y
ninguna anualidad nueva; confirmar después el pago y comprobar que se concede con el periodo de la
factura y que la incidencia se cierra.

**Acceptance Scenarios**:

1. **Given** una renovación activa, **When** Stripe avisa de que el cobro ha fallado, **Then** se abre
   una incidencia, el socio recibe un correo con el importe y cómo cambiar su tarjeta, y la vigencia
   no cambia. El periodo anterior, mientras sea válido, se conserva.
2. **Given** varios intentos fallidos de la misma factura, **When** llegan sus avisos, **Then** no se
   repiten ni el correo ni la incidencia.
3. **Given** un cobro fallido, **When** el socio abre el área, **Then** ve «No hemos podido cobrar tu
   renovación», con el siguiente intento si lo hay y el acceso para cambiar la tarjeta.
4. **Given** ese fallo, **When** después se cobra la misma factura, **Then** se concede la anualidad
   con el periodo facturado, el pago pasa a «Pagado» y la incidencia se cierra sola.
5. **Given** que Stripe agota los intentos, **When** da por terminada la suscripción, **Then** la
   renovación figura desactivada por falta de pago y el socio puede renovar como si empezara.

---

### User Story 6 - Cambiar entre renovación manual y automática sin pagar dos veces (Priority: P2)

Como socio, paso de la renovación manual a la automática, o al revés, sin que se me cobre dos veces
el mismo periodo.

**Why this priority**: la mayoría de los socios llegarán de un pago manual o de un alta de la
asociación. Cobrarles de nuevo un año ya pagado sería el peor error posible.

**Independent Test**: con una anualidad manual vigente, activar la automática y comprobar que hoy no
se cobra nada y que el primer cargo está fijado para el día en que termina. Con la automática activa,
intentar un pago manual y comprobar que se rechaza.

**Acceptance Scenarios**:

1. **Given** una anualidad pagada, vigente o futura, **When** el socio activa la automática, **Then**
   el resumen dice «Hoy no se cobra nada» y la fecha exacta del primer cargo, que es el fin de lo ya
   pagado. Tras aceptarlo y dejar su tarjeta en Stripe, vuelve a Mi membresía y la ve activa.
2. **Given** esa activación, **When** llega la fecha y Stripe cobra, **Then** la anualidad nueva
   empieza exactamente donde terminaba la anterior.
3. **Given** que faltan menos de dos días para que termine lo pagado, **When** intenta activarla,
   **Then** se le explica que podrá hacerlo cuando termine, o renovar ahora con un pago manual.
4. **Given** una renovación automática activa o con un cobro pendiente de resolver, **When** intenta un
   pago manual, o el administrador intenta registrar una anualidad manual, **Then** se rechaza y se
   explica que antes hay que desactivarla.
5. **Given** la renovación desactivada por el socio, **When** paga manualmente, **Then** se acepta: ya
   no habrá cargo automático de ese periodo.
6. **Given** una activación sin terminar en Stripe, **When** el socio empieza otra operación, **Then**
   la activación anterior se cierra antes. Nunca quedan dos renovaciones activas.
7. **Given** un cobro fallido, **When** el socio desactiva la renovación, **Then** Stripe deja de
   intentar ese cobro y puede renovar a mano.

---

### User Story 7 - Reflejar reembolsos y disputas (Priority: P2)

Como administrador, veo en cada pago lo reembolsado y si hay una disputa, con su incidencia. Un
reembolso total retira la anualidad.

**Why this priority**: los reembolsos se hacen en Stripe. Si la aplicación no los reflejara, las
cuentas no cuadrarían y habría socios sin cuota pagada.

**Independent Test**: reembolsar en Stripe una parte y luego el resto de un pago, y comprobar el
importe, el estado, las incidencias y que la anualidad solo se revoca con el reembolso total.

**Acceptance Scenarios**:

1. **Given** un pago cobrado, **When** se reembolsa una parte en Stripe, **Then** el pago pasa a
   «Reembolsado en parte» con el importe, se abre una incidencia y la anualidad no cambia.
2. **Given** un pago cobrado, **When** el reembolso llega al total, de una vez o en partes, **Then** el
   pago pasa a «Reembolsado», su anualidad se revoca al momento con ese motivo y se abre una
   incidencia (P30). Si esa anualidad estaba vigente o por empezar, se desactiva la renovación.
3. **Given** un pago cobrado, **When** el banco abre una disputa, **Then** el pago pasa a «En disputa»
   y se abre una incidencia. La anualidad y la renovación no cambian.
4. **Given** una disputa, **When** se gana, **Then** el pago vuelve a su estado anterior; **When** se
   pierde, **Then** consta como disputa perdida y la administración decide con la revocación de la 014.
5. **Given** los avisos de un mismo reembolso repetidos o desordenados, **When** llegan, **Then** el
   importe es el real de Stripe, sin sumarlo dos veces ni repetir incidencias.
6. **Given** el panel, **When** el administrador busca cómo reembolsar, **Then** no existe esa acción:
   se hace en Stripe y aquí se refleja.
7. **Given** el resumen del área, **When** hay reembolsos en el periodo, **Then** el importe
   reembolsado y el neto cuadran con los pagos.

---

### User Story 8 - Resincronizar un socio con Stripe (Priority: P2)

Como administrador, si dudo de lo que veo en una ficha, la resincronizo con Stripe y veo qué ha
cambiado.

**Why this priority**: es la salida ante un aviso perdido, sin tocar la base ni inventar un pago.

**Independent Test**: con una factura pagada cuyo aviso nunca llegó, pulsar «Resincronizar» y
comprobar que se concede la anualidad, que se listan los cambios y que repetirlo no cambia nada.

**Acceptance Scenarios**:

1. **Given** la ficha de un socio con renovación automática, **When** el administrador la abre,
   **Then** ve su estado, el importe aceptado y cuándo lo aceptó, el próximo cargo y, si está
   desactivada, por qué y desde cuándo.
2. **Given** «Resincronizar», **When** lo pulsa, **Then** se consultan en Stripe la suscripción, sus
   facturas y los pagos de esa cuenta, se aplican con las mismas reglas que los avisos y se muestra la
   lista de cambios, o «Todo estaba al día».
3. **Given** cualquier resincronización, **When** termina, **Then** queda en la auditoría con el
   administrador y lo que cambió.
4. **Given** que Stripe no responde, **When** la pide, **Then** se explica y no queda nada a medias.
5. **Given** la ficha, **When** el administrador consulta las acciones, **Then** distingue desactivar
   la renovación (la persona o el sistema), suspender la membresía y la baja de la cuenta, con el
   efecto de cada una.

---

### User Story 9 - Conciliar con Stripe (Priority: P3)

Como operador, ejecuto la conciliación y obtengo las discrepancias resueltas y las pendientes, sin
revisar todas las suscripciones.

**Why this priority**: recupera lo perdido tras una caída. Con avisos normales no hace falta cada día.

**Independent Test**: con facturas pagadas durante una caída de la recepción de avisos, ejecutar la
conciliación y comprobar que se conceden las anualidades. Repetirla y comprobar que no cambia nada.

**Acceptance Scenarios**:

1. **Given** facturas pagadas, reembolsos o cancelaciones cuyo aviso se perdió, **When** el operador
   ejecuta la conciliación, **Then** se aplican una sola vez y el resumen dice cuántas operaciones se
   han revisado, corregido y dejado pendientes, sin datos personales.
2. **Given** una conciliación recién hecha, **When** se repite sin novedades, **Then** no cambia nada.
3. **Given** cancelaciones ordenadas por la asociación que Stripe no llegó a confirmar, **When** se
   ejecuta, **Then** se completan.
4. **Given** suscripciones sin nada pendiente, **When** se ejecuta, **Then** no se consultan una a una.
5. **Given** la conciliación, **When** se ejecuta, **Then** nunca crea un cobro.

---

### User Story 10 - Dejar de cobrar cuando cambia la situación (Priority: P2)

Como asociación, cuando suspendo a un socio, cambio la cuota o alguien se da de baja, sus cargos
futuros se paran solos y la persona lo sabe.

**Why this priority**: son los casos en que un cobro recurrente dejaría de estar consentido o
justificado (P28, P29).

**Independent Test**: con tres renovaciones activas, suspender una membresía, cambiar el importe del
plan y dar de baja una cuenta; comprobar que Stripe no cobrará ninguna, que las anualidades pagadas
siguen y que quien procede ha recibido su correo.

**Acceptance Scenarios**:

1. **Given** un socio con renovación automática, **When** el administrador suspende su membresía,
   **Then** la renovación se desactiva, lo pagado se conserva y recibe un correo. Al reactivarlo, la
   renovación sigue desactivada hasta que la vuelva a aceptar (P28).
2. **Given** un plan con renovaciones activas, **When** el administrador cambia su importe, **Then** el
   editor le dice antes a cuántos socios afecta. Al guardar, se desactivan las que se aceptaron por
   otro importe y cada persona recibe un correo con el importe nuevo, hasta cuándo es socia y cómo
   renovar (P29).
3. **Given** una de esas personas, **When** renueva, **Then** lo hace como la primera vez: elige la
   renovación y, si quiere la automática, acepta el importe nuevo.
4. **Given** una cuenta con renovación automática, **When** la persona se da de baja, **Then** la baja
   le explica antes la diferencia con desactivar la renovación, cancela primero los cargos futuros y
   después da de baja la cuenta. Los pagos y las anualidades no se borran.
5. **Given** que Stripe no responde durante la baja, **When** la confirma, **Then** la baja no se
   completa y se le pide reintentarlo, para que no quede un cargo futuro sin cuenta.
6. **Given** que Stripe no responde al suspender o al cambiar la cuota, **When** ocurre, **Then** la
   suspensión o el cambio se guardan, la cancelación queda pendiente y visible, y se completa con la
   conciliación o al resincronizar.

---

### Edge Cases

- **Renovación con el periodo recién terminado**: Stripe tarda alrededor de una hora en cobrar la
  factura del año nuevo. Durante ese rato la anualidad anterior ya ha terminado y el área dice que se
  está cobrando la renovación. No se da por vigente un año sin cobrar.
- **Cobro conseguido días después del fin**: la anualidad empieza en el inicio facturado, no el día
  del cobro.
- **Año bisiesto**: el periodo facturado puede ser de 365 o 366 días; los dos son un año.
- **Cambio de cuota con una operación automática abierta en Stripe**: si se completa con el importe
  anterior, se concede la anualidad (se cobró lo aceptado) y la renovación se desactiva con el aviso
  de P29.
- **Cambio de cuota de ida y vuelta**: una renovación ya desactivada por un cambio de importe no se
  reactiva sola aunque la cuota vuelva al valor anterior.
- **Cambio del precio de Stripe sin cambiar el importe**: las renovaciones activas siguen; no ha
  cambiado nada de lo que aceptaron.
- **Plan ocultado, sin renovación automática o con los pagos desactivados**: no se contratan más, pero
  las renovaciones activas siguen y sus avisos se aplican. Desactivarlas y usar el portal sigue siendo
  posible mientras haya credenciales.
- **Reembolso de un pago cuya anualidad ya terminó**: se refleja y se revoca igualmente, sin tocar la
  renovación.
- **Reembolso total anulado por el banco** (falla después): el importe reembolsado vuelve al real y se
  abre una incidencia. La anualidad revocada no se restaura sola.
- **Reembolso de un pago en revisión, sin anualidad**: se refleja; no hay nada que revocar.
- **Reembolso o disputa de un cobro ajeno a la cuota** en la misma cuenta de Stripe: se ignora.
- **Dos suscripciones para la misma cuenta** (creadas fuera de la web): solo una puede ser la vigente;
  la otra se cancela y se abre una incidencia.
- **Suscripción cancelada desde el panel de Stripe por la asociación**: se refleja como desactivada; la
  anualidad pagada no cambia.
- **Aviso de una suscripción desconocida**: no se concede nada. Si el cliente es de una cuenta nuestra,
  se abre una sola incidencia por suscripción; si no lo es, se registra y se ignora, porque la cuenta de
  Stripe puede tener otros cobros.
- **Anualidad que se solapa con otra ya registrada**: el cobro queda registrado, sin anualidad y con
  incidencia.
- **Persona suspendida con una factura pagada en ese momento**: la anualidad se concede, porque el
  dinero está cobrado, y la suspensión sigue.
- **Área apagada**: las rutas nuevas responden 404, como el resto. Al encenderla, la conciliación
  recupera lo perdido.

## Requirements *(mandatory)*

### Functional Requirements

**Contratación y consentimiento**

- **FR-001**: Mi membresía MUST ofrecer, en cada modalidad visible, las renovaciones disponibles: la
  manual (015) y la automática, si el plan la admite, tiene importe y tiene un precio recurrente
  comprobado, y los pagos en línea están disponibles. Son disponibilidades independientes.
- **FR-002**: La manual MUST aparecer elegida de antemano cuando esté disponible. Al elegir la
  automática, la pantalla MUST mostrar antes de salir a Stripe:
  - el concepto y la modalidad;
  - el importe de cada cargo y que se repite cada año hasta que se desactive;
  - la fecha del primer cargo y la del siguiente;
  - cómo desactivarla y que se conserva lo pagado;
  - que un cambio de la cuota exige aceptar de nuevo (P29);
  - que Stripe procesa el cobro y la referencia a las condiciones aceptadas (015).
- **FR-003**: La aceptación MUST ser una casilla propia, sin marcar, visible solo con la automática y
  obligatoria. El servidor MUST exigirla con independencia de la pantalla (400, nombrando el campo).
- **FR-004**: El sistema MUST guardar cada aceptación con su fecha, el importe, la moneda, la
  periodicidad, la modalidad y la versión de las condiciones, unida a su renovación. Una aceptación
  guardada MUST no modificarse; una nueva activación guarda la suya.
- **FR-005**: El navegador MUST enviar solo la modalidad, la renovación y la aceptación. Cualquier otro
  campo MUST rechazarse, como en FR-003 de la 015. El importe y el precio los pone el plan.
- **FR-006**: Contratar la automática MUST exigir lo mismo que un pago de la 015 (sesión, correo
  verificado, cuenta activa, membresía no suspendida, límite por hora). Cada cuenta MUST tener como
  mucho una renovación automática activa y una activación sin terminar, decidido con la cuenta
  bloqueada.
- **FR-007**: Sin anualidad pagada por delante, el primer cargo MUST hacerse al contratar y seguir el
  recorrido de la 015: pago pendiente, «Verificando el pago», continuar y anular. Anularlo MUST no
  dejar ninguna renovación.
- **FR-008**: Con una anualidad vigente o futura no revocada, de cualquier origen (también manual o de
  cortesía), la automática MUST empezar en el fin de la última, sin cobrar nada antes, y la pantalla y
  la página de Stripe MUST decirlo. MUST rechazarse, con la explicación y la alternativa, si faltan
  menos de 48 horas para ese fin o más de un año, que es el máximo de Stripe.
- **FR-009**: Solo se MUST admitir tarjeta (P25). Los metadatos enviados a Stripe MUST ser
  identificadores internos, nunca el nombre, el correo ni otro dato personal.

**Concesión por factura**

- **FR-010**: Una anualidad por renovación automática MUST concederse solo cuando Stripe confirma
  pagada la factura de esa anualidad, por un aviso firmado o por una consulta del servidor. El fin del
  pago en la página de Stripe y los avisos de la suscripción MUST no concederla.
- **FR-011**: Antes de conceder, el sistema MUST comprobar:
  - el entorno y que la suscripción es la registrada para esa cuenta y ese cliente;
  - que la factura está pagada y su importe y moneda son los aceptados;
  - que tiene una sola línea, con el precio de la cuota, cantidad uno y sin prorrateo;
  - que el periodo facturado es de un año (365 o 366 días).
- **FR-012**: El inicio y el fin de la anualidad MUST ser los del periodo facturado, no los de la
  llegada del aviso. Una renovación MUST empezar exactamente en el fin de la anterior.
- **FR-013**: Una factura y su cobro MUST producir un solo pago y una sola anualidad, garantizado por
  restricciones únicas, con avisos repetidos, simultáneos o en cualquier orden, y también si coinciden
  con una consulta, una resincronización o la conciliación.
- **FR-014**: Si algo no coincide, MUST registrarse el dinero cobrado, sin anualidad y en revisión, y
  abrirse una incidencia con lo esperado y lo recibido, como en FR-017 de la 015.
- **FR-015**: Una factura de cero euros MUST no registrarse como pago ni conceder nada.
- **FR-016**: Cada aviso de factura, suscripción, cobro o disputa MUST aplicarse según el estado actual
  del objeto en Stripe, no según el orden de llegada. Si Stripe no responde, el aviso MUST responderse
  con error para que lo repita, sin dejar nada a medias.
- **FR-017**: Al conceder la anualidad, MUST enviarse un único correo de alta o de renovación con el
  número, la modalidad, la vigencia, el importe, y la fecha y el importe del próximo cargo. Activar sin
  cobro inmediato, o volver a activarla, MUST confirmarse con un correo con esa fecha y ese importe.
- **FR-018**: Un pago automático MUST figurar en Mis pagos y en «Cuotas y pagos» con «Renovación
  automática», con su recibo cuando exista.

**El bloque Renovación**

- **FR-019**: Mi membresía MUST mostrar a cada socio el bloque Renovación con el modo, y según el caso:
  - activa: importe y fecha del próximo cargo, y fin del periodo;
  - desactivada: que no habrá más cargos, hasta cuándo es socio y el motivo si no fue suyo;
  - con un cobro fallido: el importe, el siguiente intento si lo hay y qué hacer;
  - cobrándose: que se está cobrando la renovación;
  - sin terminar: continuar o descartar la activación.
- **FR-020**: Las acciones disponibles MUST ser solo las que procedan: «Gestionar el método de pago»,
  «Desactivar la renovación», «Volver a activarla» y «Activar la renovación automática».
- **FR-021**: El inicio del área MUST mostrar el próximo cargo o el fin de la vigencia y avisar de un
  cobro fallido.
- **FR-022**: Desactivar MUST pedir confirmación, diciendo hasta cuándo se conserva la membresía, y
  darse por hecho solo cuando Stripe lo confirme. MUST conservar la anualidad, el número y el carnet, y
  enviar un correo.
- **FR-023**: Cada cambio de la renovación MUST llevar la versión que vio la persona. Si ha cambiado
  desde entonces, MUST responder 409 sin aplicar nada y mostrar el estado actual. Cada cuenta MUST tener
  un límite de 20 operaciones por hora entre cambios de la renovación y aperturas del portal (429).
- **FR-024**: Lo que desactivó la propia persona MUST poder deshacerse hasta una hora antes del fin del
  periodo, con una aceptación nueva y sin cobro inmediato, si el importe sigue siendo el del plan y no hay otra
  anualidad pagada por delante ni un pago a medias. En los demás casos MUST contratarse de nuevo.
- **FR-025**: El portal MUST abrirse solo para el cliente de Stripe de la cuenta en sesión y volver a Mi
  membresía. El servidor MUST comprobar la configuración del portal y no abrirlo si permite cambiar de
  plan, de cantidad, pausar o cancelar al instante. MUST estar disponible también con la membresía
  suspendida o caducada. La dirección del portal da acceso a quien la tenga: MUST no guardarse, no
  escribirse en registros y no quedar en ninguna caché.
- **FR-026**: Al volver del portal o de Stripe, Mi membresía MUST mostrar el estado real, aunque el
  aviso no haya llegado, consultando a Stripe como mucho una vez cada pocos segundos por cuenta.

**Cobro fallido**

- **FR-027**: Un cobro fallido de una renovación MUST registrar el pago como fallido, abrir una
  incidencia y enviar un correo, una sola vez por factura, sin ampliar ni reducir ninguna vigencia. Una
  tarjeta rechazada al contratar no lo es: la resuelve la página de Stripe. Los correos sobre cobros
  MUST enlazar solo al área, nunca a Stripe.
- **FR-028**: Si la misma factura se paga después, MUST concederse la anualidad con FR-011–FR-013, el
  mismo pago MUST pasar a pagado y la incidencia MUST cerrarse sola con una nota.
- **FR-029**: Si Stripe agota los intentos, tanto si termina la suscripción como si la deja sin pagar, la
  suscripción MUST cancelarse, si no lo estaba, y la renovación MUST figurar
  desactivada por ese motivo y MUST poder contratarse de nuevo.

**Cambio de modo**

- **FR-030**: Mientras haya una renovación automática activa o un cobro automático sin resolver, MUST
  rechazarse (409, con la explicación) un pago manual de la persona y una anualidad manual del panel.
  Con la renovación desactivada, MUST admitirse.
- **FR-031**: Cambiar de modalidad con la renovación automática activa MUST no ofrecerse. Se
  desactiva y se contrata la otra al renovar.
- **FR-032**: Empezar otra operación MUST cerrar antes en Stripe la activación sin terminar. Dos
  operaciones simultáneas MUST dejar un único estado coherente y nunca dos renovaciones activas.
  Reintentar tras un fallo de Stripe MUST reutilizar la misma operación.
- **FR-033**: Cancelar una suscripción con un cobro pendiente, lo pida la persona, la asociación o el
  sistema, MUST detener también ese cobro en Stripe.

**Desactivación por la asociación o el sistema**

- **FR-034**: Suspender la membresía (P28), suspender la cuenta y revocar la anualidad vigente o futura
  MUST desactivar la renovación, conservar lo pagado que no se revoque y avisar por correo si la cuenta
  sigue activa. Reactivar MUST no volver a activarla.
- **FR-035**: Cambiar el importe de un plan MUST desactivar las renovaciones aceptadas por un importe
  distinto y avisar por correo del importe nuevo, de la vigencia y de cómo renovar (P29). El editor MUST
  decir antes de guardar a cuántos socios afecta. Una operación abierta que se complete con el importe
  anterior MUST seguir la misma regla. Dejar el plan sin importe MUST no desactivar ninguna.
- **FR-036**: Una renovación desactivada por la asociación o el sistema MUST no poder reanudarse: exige
  contratar y aceptar de nuevo.
- **FR-037**: La baja de la cuenta MUST cancelar antes la renovación y cerrar la activación sin terminar.
  Si Stripe no lo confirma, MUST no completarse y MUST explicarse (503). MUST conservar pagos,
  anualidades y aceptaciones.
- **FR-038**: Las cancelaciones de FR-034 y FR-035 MUST quedar registradas a la vez que el hecho que las
  causa. Si Stripe no responde, MUST quedar pendientes, visibles en el panel, y completarse con la
  conciliación o la resincronización, sin deshacer el hecho.
- **FR-039**: Mi perfil MUST explicar, antes de la baja, qué hace y qué conserva desactivar la
  renovación y qué dar de baja la cuenta. La ficha del panel MUST distinguir además la suspensión.

**Reembolsos y disputas**

- **FR-040**: El sistema MUST reflejar en cada pago el importe reembolsado real de Stripe y su estado
  («Reembolsado en parte», «Reembolsado», «En disputa» o disputa perdida), sin sumar dos veces un mismo
  reembolso. Con un reembolso y una disputa a la vez, MUST prevalecer la disputa abierta o perdida.
- **FR-041**: Un reembolso total, de una vez o acumulado, MUST revocar la anualidad de ese pago al
  momento, con el motivo, y abrir una incidencia (P30). Si estaba vigente o por empezar, MUST
  desactivar la renovación (FR-034).
- **FR-042**: Un reembolso parcial MUST abrir una incidencia y no cambiar la anualidad (P30).
- **FR-043**: Una disputa MUST abrir una incidencia y no cambiar la anualidad ni la renovación. Al
  ganarse, el pago MUST volver a su estado anterior; al perderse, MUST constar. El neto del resumen
  MUST restar solo los reembolsos, no las disputas, que se ven en sus incidencias.
- **FR-044**: Un reembolso que falla después MUST corregir el importe y abrir una incidencia. MUST no
  restaurar la anualidad.
- **FR-045**: El panel MUST no ofrecer ninguna forma de reembolsar, cobrar ni marcar un pago, ni de
  activar o desactivar por sí sola una renovación: solo como efecto de FR-034 y FR-035. Los
  reembolsos y disputas de cobros ajenos a la cuota MUST ignorarse.

**Panel, resincronización y conciliación**

- **FR-046**: La ficha del socio MUST mostrar el estado de la renovación, el importe y la fecha de la
  aceptación, el próximo cargo, el motivo de la desactivación, si hay una cancelación pendiente en
  Stripe y la referencia de la suscripción, para soporte. «Cuotas y pagos» MUST poder filtrar por renovación.
- **FR-047**: «Resincronizar» MUST consultar en Stripe la suscripción, las facturas, los reembolsos y
  las disputas de esa cuenta, aplicarlos con las mismas reglas y mostrar los cambios. MUST auditarse
  con quién la lanzó y qué cambió. Repetirla sin novedades MUST no cambiar nada.
- **FR-048**: El editor del plan MUST permitir activar la renovación automática y guardar su precio
  recurrente, comprobado en Stripe: activo, anual, en euros, del mismo entorno y por el importe del
  plan. Si algo no cuadra, MUST rechazarse nombrando el problema.
- **FR-049**: Una orden de operador MUST conciliar los pagos pendientes, las cancelaciones pendientes,
  las suscripciones con un cargo vencido o en un estado dudoso, y los reembolsos y disputas de los
  últimos 30 días.
  MUST consultar solo lo necesario, no hacer cobros y dar un resumen sin datos personales.
- **FR-050**: La conciliación MUST poder repetirse o coincidir con avisos sin duplicar nada. Un fallo en
  una operación MUST no impedir las demás y MUST reflejarse en el resumen y en el código de salida. Se
  lanza a mano; la 017 la programará.

**Seguridad y transversales**

- **FR-051**: Las rutas nuevas del corredor y del panel MUST exigir su sesión, CSRF y Origin, y no
  aceptarse la cookie de un ámbito en el otro. Ninguna respuesta MUST incluir identificadores de Stripe
  al corredor, salvo la dirección a la que se le lleva.
- **FR-052**: Cada aceptación, activación, desactivación, cobro fallido, reembolso, disputa, revocación
  y resincronización MUST quedar en la auditoría con su actor (cuenta, sistema o administrador), sin
  secretos, datos de tarjeta ni correos.
- **FR-053**: Los datos de tarjeta, los secretos y los errores de Stripe MUST tratarse como en la 015
  (FR-053 y FR-054 de esa feature). La aplicación MUST no recibir ni guardar los datos de facturación
  que la persona escribe en el portal.
- **FR-054**: Con el área apagada, las rutas nuevas MUST responder 404. `GET /api/content` MUST no
  incluir nada de renovaciones.
- **FR-055**: Las pantallas nuevas o ampliadas MUST resolver los cinco estados del área, funcionar con
  teclado, cumplir AA, no desbordar a 320, 360, 768, 1024 y 1440 px y usar ortografía española correcta.
- **FR-056**: Las pantallas aprobadas de la web y del panel MUST quedar igual salvo en lo previsto.

### Key Entities

- **Renovación automática (suscripción)**: el acuerdo de cargo anual de una cuenta. Guarda la
  modalidad, el importe, la moneda, la periodicidad y las condiciones aceptadas con su fecha; su
  situación (sin terminar, vigente, terminada o descartada); el estado que indica Stripe; el próximo
  cargo; si se detendrá al final del periodo; y quién la desactivó, por qué y cuándo. No se borra.
- **Pago** (015): gana la relación con su renovación, la factura de Stripe, el importe reembolsado real
  y la situación de una disputa.
- **Anualidad** (014): cuando viene de una factura, su inicio y su fin son los del periodo facturado.
- **Incidencia** (015): gana los tipos de cobro fallido, reembolso, disputa y suscripción.
- **Plan** (014): gana el precio recurrente editable y la disponibilidad de la renovación automática.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: El 100 % de las renovaciones automáticas tienen guardados el importe, la periodicidad,
  las condiciones y la fecha aceptados. Ninguna variante probada sin la aceptación crea una operación.
- **SC-002**: Diez avisos repetidos, en serie y a la vez, y todos los órdenes probados de los avisos de
  una misma factura dejan exactamente un pago, una anualidad y un correo.
- **SC-003**: Tras simular dos renovaciones anuales en modo de pruebas, hay tres anualidades contiguas,
  con cero segundos de hueco o solape.
- **SC-004**: Ningún periodo queda pagado dos veces en ninguno de los cambios de modo probados.
- **SC-005**: Una persona desactiva su renovación en tres pulsaciones como máximo desde el inicio del
  área, y en modo de pruebas no hay ningún cargo en la fecha prevista.
- **SC-006**: Un cobro fallido deja una incidencia y un correo, y cero días más de vigencia. Al pagarse
  después, la anualidad coincide con el periodo facturado.
- **SC-007**: El 100 % de las suspensiones, cambios de cuota y bajas probados dejan cero cargos futuros
  en Stripe, también cuando Stripe falla al primer intento.
- **SC-008**: El reembolso total revoca la anualidad en todos los casos probados; el parcial y la
  disputa, en ninguno. El neto del resumen coincide con un recuento independiente.
- **SC-009**: Tras una caída simulada de la recepción de avisos, una sola conciliación recupera todas
  las anualidades pagadas y repetirla no produce ningún cambio.
- **SC-010**: El recorrido completo funciona con Stripe en modo de pruebas y relojes de prueba: alta
  automática, dos renovaciones, activación diferida, desactivación, cobro fallido y recuperado,
  reembolso parcial y total, y portal, con 0 cargos reales.
- **SC-011**: Ninguna búsqueda en los registros, las respuestas ni los metadatos encuentra claves de
  Stripe, datos de tarjeta, correos ni nombres.
- **SC-012**: Las pantallas nuevas o ampliadas tienen 0 incumplimientos AA y ningún desbordamiento
  horizontal. En las aprobadas, las capturas de antes y después solo cambian en lo previsto.

## Assumptions

- **Precios recurrentes pendientes**: los importes y los precios de producción los fija la asociación.
  Para la validación se usan precios creados en el entorno de pruebas de Stripe con autorización del
  propietario. Nada de eso se escribe en el repositorio. Sin precio recurrente, la automática no se
  ofrece y todo sigue como en la 015.
- **Una hora hasta el cobro**: Stripe crea la factura de renovación al terminar el periodo y la cobra
  alrededor de una hora después. No se concede ningún margen de vigencia sin cobro.
- **Reintentos de cobro**: cuántas veces y durante cuánto tiempo se reintenta un cobro lo configura la
  asociación en Stripe. La aplicación refleja el resultado.
- **Correos de Stripe**: los que envíe Stripe por su cuenta (recibos, tarjeta caducada) dependen de su
  configuración. Esta feature solo garantiza los suyos.
- **Aviso previo al cargo**: el recordatorio antes de cada cargo es de la 017. Se recomienda no abrir la
  renovación automática en producción hasta que exista.
- **Política de reembolso (P30)**: cubre la revocación. Los textos legales de reembolso y desistimiento
  siguen pendientes de la asociación y no se inventan (P27).
- **Incidencias de reembolso**: se abren siempre, también en el total, para que la administración sepa
  qué ha ocurrido y lo cierre con su nota.
- **Suscripciones creadas a mano en Stripe**: no se admiten como altas; se tratan como desconocidas.
- **Clave restringida**: necesita más permisos que en la 015 (suscripciones, facturas y portal, con
  escritura; disputas y reembolsos, solo con lectura). Se documenta en la guía de operación.
- **Validación obligatoria**: la feature no se da por terminada sin el recorrido de SC-010. Los relojes
  de prueba se preparan desde fuera; la aplicación no tiene ningún ajuste ni variable para ellos.
