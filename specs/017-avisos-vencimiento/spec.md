# Feature Specification: Avisos de vencimiento y proceso periódico

**Feature Branch**: `017-avisos-vencimiento`

**Created**: 2026-12-22

**Status**: Draft

**Input**: User description: "Feature 017 «avisos-vencimiento»: recordatorios automáticos y proceso
periódico del área. La asociación necesita que los avisos de la cuota salgan solos. El sistema envía
por correo: la confirmación de alta y de renovación; un recordatorio 30, 7 y 1 día antes del fin del
periodo (días configurables), que para la renovación manual enlaza a Mi perfil para renovar y para la
automática informa de la fecha de cobro prevista y de cómo gestionarla, sin afirmar nunca que el cargo
se ha hecho; el aviso de membresía caducada al llegar el vencimiento sin una anualidad posterior; el
aviso de cobro automático fallido con un acceso seguro para resolverlo; y el de renovación automática
cancelada, indicando hasta cuándo sigue activo. Cada aviso se envía una sola vez por periodo y tipo
aunque el proceso se ejecute cada hora. Antes de enviar se vuelve a comprobar la situación: quien ya ha
renovado no recibe un aviso de caducidad. Si el proceso estuvo caído, al volver se envían solo los
avisos que siguen teniendo sentido, no todos los atrasados a la vez. Los avisos sobreviven a reinicios
y despliegues. El proceso se ejecuta de forma periódica y supervisada: queda registrada su última
ejecución correcta y el panel alerta si se retrasa. El administrador ve la cola y los envíos fallidos,
puede reintentarlos, reenviar un aviso a un socio, configurar los días de aviso, revisar las plantillas
y consultar en el resumen del área los socios próximos a caducar, los pagos pendientes o con incidencia
y la salud del proceso. Decisiones del propietario en esta sesión: los avisos salen 30, 7 y 1 día antes
y al caducar (P31); los recordatorios y el aviso de caducidad salen solo de 9:00 a 21:00, hora
peninsular (P32). Detalle: docs/socios/features/017-avisos-vencimiento.md y docs/socios/BASE_COMUN.md."

Documentos de origen: [ficha de la feature](../../docs/socios/features/017-avisos-vencimiento.md),
[base común del área](../../docs/socios/BASE_COMUN.md), [roadmap del área](../../docs/socios/ROADMAP.md),
la [feature 013](../013-area-cuentas/spec.md) (cola de correo), la
[014](../014-membresia-carnet/spec.md) (anualidades y alta manual), la
[015](../015-pagos-stripe/spec.md) (confirmaciones de pago) y la
[016](../016-renovacion-automatica/spec.md) (renovación automática y conciliación), que esta amplía.
Láminas de referencia (ilustran el recorrido, no el diseño):
[09 · Gestión de socios](../../docs/socios/imagen_mockup/09-gestion.png) y
[10 · Configuración](../../docs/socios/imagen_mockup/10-configuracion.png).

## Clarifications

### Session 2026-12-22

Decisiones de producto preguntadas al propietario antes de especificar. Se registran como P31 y P32 en
`docs/referencia/DISCREPANCIAS.md`.

- Q: ¿Qué días se avisa del fin de la cuota o del próximo cargo? → A: 30, 7 y 1 día antes, y un aviso al
  caducar. Se podrán cambiar desde el panel (P31; FR-001, FR-007, FR-034).
- Q: ¿A qué horas pueden salir los recordatorios y el aviso de caducidad? → A: de 9:00 a 21:00, hora
  peninsular. Lo que toque fuera de esa franja espera a las 9:00 siguientes. Las confirmaciones y los
  cobros fallidos salen al momento (P32; FR-008).

Cerradas con la recomendación de la ficha (ROADMAP §3.4) y recogidas en «Assumptions»:

- el panel alerta tras 3 horas sin una ejecución correcta, y ese umbral es configurable (FR-038);
- un socio suspendido no recibe recordatorios de renovación (FR-006);
- las plantillas se consultan con datos de ejemplo y no se editan (FR-036).

Precisiones de esta sesión, deducidas sin pregunta:

- los «días antes» son días de calendario en hora peninsular: «1 día antes» es la víspera, no las 24
  horas previas a la hora exacta en que se pagó (FR-002);
- con la renovación automática, Stripe cobra alrededor de una hora después del fin del periodo. En ese
  rato, y mientras se reintenta el cobro, no se dice a nadie que su membresía ha caducado (FR-007);
- el aviso de caducidad no se envía si la membresía terminó hace más de 30 días: volver a activarlo en
  los ajustes no debe escribir a todos los antiguos socios (FR-007);
- una cuota registrada a mano o de cortesía (P15) también se confirma por correo, con un texto que nunca
  habla de un pago en línea (FR-013).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Recordatorio con renovación manual (Priority: P1)

Como socio con renovación manual, recibo un correo 30, 7 y 1 día antes de que termine mi cuota, con la
fecha y un enlace para renovar.

**Why this priority**: es el motivo de la feature. Hoy nadie avisa y la asociación persigue las
renovaciones una a una.

**Independent Test**: con una anualidad que termina dentro de 30 días, ejecutar el proceso cada hora con
el reloj adelantado hasta el vencimiento y comprobar que salen tres recordatorios, uno por cada día
configurado, y ninguno repetido.

**Acceptance Scenarios**:

1. **Given** un socio activo cuya cuota termina dentro de 30 días de calendario, **When** el proceso se
   ejecuta a partir de las 9:00, **Then** recibe un correo con su nombre, la modalidad, la fecha en que
   termina y un enlace a Mi membresía para renovar.
2. **Given** ese aviso ya creado, **When** el proceso se ejecuta otra vez, aunque sea a la vez desde dos
   sitios, **Then** no se crea ningún otro del mismo día de aviso.
3. **Given** que toca un recordatorio y son las 7:00 o las 22:00, **When** el proceso se ejecuta,
   **Then** no sale nada hasta las 9:00 siguientes.
4. **Given** una anualidad registrada a mano o de cortesía, **When** se acerca su fin, **Then** recibe
   los mismos recordatorios que una pagada en línea.
5. **Given** un socio suspendido, o una cuenta suspendida o de baja, **When** toca un recordatorio,
   **Then** no se crea.
6. **Given** el enlace del correo, **When** alguien lo abre sin sesión, **Then** tiene que entrar en su
   cuenta; el enlace no identifica a nadie ni autoriza ningún pago.

---

### User Story 2 - Aviso del próximo cargo con renovación automática (Priority: P1)

Como socio con renovación automática, recibo un aviso antes de cada cargo, con la fecha y el importe
previstos y cómo cambiar la tarjeta o desactivarla.

**Why this priority**: nadie debe encontrarse un cargo anual sin aviso. La 016 recomienda no abrir la
renovación automática en producción hasta que exista.

**Independent Test**: con una renovación automática activa cuyo cargo está a 7 días, ejecutar el proceso
y comprobar que el correo dice el importe y la fecha previstos, que hoy no se ha cobrado nada y dónde
gestionarla.

**Acceptance Scenarios**:

1. **Given** una renovación automática activa, **When** faltan 30, 7 o 1 día para el próximo cargo,
   **Then** el socio recibe el aviso de próximo cargo y no el de vencimiento.
2. **Given** ese aviso, **When** lo lee, **Then** dice que el cargo está **previsto** para esa fecha, que
   aún no se ha cobrado nada, el importe que aceptó y cómo cambiar la tarjeta o desactivarla en Mi
   membresía. Nunca afirma que el cargo se haya hecho.
3. **Given** una renovación que la persona o el sistema ha desactivado, **When** toca un recordatorio,
   **Then** recibe el de renovación manual, porque su cuota terminará sin renovarse.
4. **Given** un cobro que ya ha fallado o que se está haciendo, **When** el proceso se ejecuta, **Then**
   no se envía ningún aviso de próximo cargo.

---

### User Story 3 - No avisar de lo que ya no procede (Priority: P1)

Como socio que ya ha renovado, no recibo recordatorios ni avisos de caducidad del periodo anterior.

**Why this priority**: un aviso falso («tu cuota ha caducado» a quien acaba de pagar) genera desconfianza
y mensajes a la asociación.

**Independent Test**: crear un recordatorio, renovar antes de que salga de la cola y comprobar que no se
envía y que queda como omitido, con su motivo.

**Acceptance Scenarios**:

1. **Given** un socio con otra anualidad ya pagada a continuación, **When** se acerca el fin de la
   actual, **Then** no se crea ningún recordatorio de ese fin.
2. **Given** un recordatorio en la cola, **When** el socio renueva antes de que salga, **Then** no se
   envía y queda «Omitido» con el motivo «Ya había renovado».
3. **Given** un recordatorio en la cola, **When** antes de salir se suspende al socio, se revoca la
   anualidad o la cuenta se da de baja, **Then** no se envía y queda omitido con ese motivo.
4. **Given** un aviso de próximo cargo en la cola, **When** la renovación se desactiva antes de que
   salga, **Then** no se envía.
5. **Given** un correo que falló por un problema pasajero, **When** se vuelve a intentar, **Then** la
   situación se comprueba de nuevo antes de cada intento.

---

### User Story 4 - Aviso de membresía caducada (Priority: P1)

Como antiguo socio, recibo un aviso cuando mi cuota termina sin haber renovado, para saber que mi carnet
ya no vale y cómo volver.

**Why this priority**: cierra el ciclo del recordatorio. Quien no hizo caso a los anteriores necesita
saber que ya no es socio.

**Independent Test**: dejar terminar una anualidad sin otra posterior y comprobar que sale un solo aviso;
con otra posterior, ninguno.

**Acceptance Scenarios**:

1. **Given** una anualidad que termina sin otra posterior válida, **When** el proceso se ejecuta después,
   dentro del horario, **Then** la persona recibe un aviso con la fecha en que terminó, qué conserva y
   cómo renovar.
2. **Given** ese aviso enviado, **When** el proceso sigue ejecutándose, **Then** no se repite.
3. **Given** una anualidad posterior ya pagada, **When** termina la actual, **Then** no se envía.
4. **Given** una renovación automática que se está cobrando o cuyo cobro se está reintentando, **When**
   termina el periodo, **Then** no se envía. Si al final no se cobra, se envía cuando la renovación
   termine.
5. **Given** el aviso de caducidad desactivado en los ajustes, **When** termina una anualidad, **Then** no
   se envía. Al volver a activarlo no se escribe a quien caducó hace más de 30 días.

---

### User Story 5 - Proceso periódico que se recupera solo (Priority: P2)

Como operador, tengo un proceso que se ejecuta cada hora sin intervención y que, tras una caída, envía
solo los avisos que siguen teniendo sentido.

**Why this priority**: sin programación, los avisos dependerían de una persona. Sin una recuperación
prudente, una caída acabaría en una avalancha de correos contradictorios.

**Independent Test**: parar el proceso desde 31 días antes del fin hasta 5 días antes, ejecutarlo una vez
y comprobar que sale solo el aviso de 7 días y que el de 30 queda omitido.

**Acceptance Scenarios**:

1. **Given** el proceso parado mientras pasaban los avisos de 30 y 7 días, **When** vuelve, **Then** cada
   socio recibe como mucho un correo, el más cercano al vencimiento, y los anteriores quedan omitidos con
   el motivo «Atrasado».
2. **Given** el proceso parado hasta después del vencimiento, **When** vuelve, **Then** se envía solo el
   aviso de caducidad.
3. **Given** el envío de correo parado con un recordatorio en la cola, **When** toca el siguiente, **Then**
   el anterior se omite y sale solo el nuevo.
4. **Given** dos ejecuciones a la vez, **When** coinciden, **Then** trabaja una y la otra termina sin
   hacer nada. Si la primera muere a mitad, la siguiente puede trabajar sin intervención.
5. **Given** un fallo con un socio, **When** el proceso continúa, **Then** los demás reciben su aviso, y el
   fallo queda registrado y se reintenta en la ejecución siguiente.
6. **Given** la instalación en el servidor, **When** se despliega con el área encendida, **Then** queda
   programada la ejecución de los avisos cada hora y la de la conciliación con Stripe cada día. Repetir
   el despliegue no las duplica, y con el área apagada se retiran.
7. **Given** un reinicio o un despliegue con avisos en la cola, **When** el servicio vuelve, **Then** no se
   pierde ni se repite ninguno.

---

### User Story 6 - Ver, reintentar y reenviar avisos (Priority: P2)

Como administrador, veo los avisos en cola, los enviados, los fallidos y los omitidos, reintento los
fallidos y reenvío un aviso a un socio.

**Why this priority**: «no me ha llegado» es la consulta más habitual. Sin verlo en el panel no se puede
responder.

**Independent Test**: con un aviso fallido por un rechazo del servidor de correo, verlo en «Fallidos» con
su error, reintentarlo y comprobar que llega. Reenviar otro desde la ficha del socio y comprobar que
queda auditado.

**Acceptance Scenarios**:

1. **Given** el panel, **When** abro «Avisos», **Then** veo las pestañas «En cola», «Fallidos»,
   «Enviados» y «Omitidos» con su total, y puedo filtrar por tipo, socio y fechas.
2. **Given** un aviso, **When** miro su fila, **Then** veo el socio, el tipo, cuándo tocaba, el resultado
   con su fecha y, según el caso, el error del envío, el próximo intento o el motivo de la omisión. No
   veo el contenido del correo.
3. **Given** un aviso fallido, **When** pulso «Reintentar», **Then** vuelve a la cola con los datos
   actuales. Si ya no procede, queda omitido con su motivo y se me dice.
4. **Given** la ficha de un socio, **When** la abro, **Then** veo el histórico de sus avisos con su
   resultado.
5. **Given** esa ficha, **When** pulso «Reenviar un aviso», elijo uno de los que proceden ahora y lo
   confirmo, **Then** sale al momento con los datos actuales, queda en el histórico como reenvío y en la
   auditoría con mi usuario. El aviso automático no se altera.
6. **Given** un reenvío del mismo tipo que aún no ha salido, **When** pido otro, **Then** se rechaza y se
   me explica.

---

### User Story 7 - Configurar los días de aviso (Priority: P2)

Como administrador, cambio los días de aviso, activo o desactivo el de caducidad y reviso cómo son los
correos.

**Why this priority**: los días son una decisión de la asociación y no deben exigir un cambio de código.

**Independent Test**: cambiar 30, 7 y 1 por 15 y 3, ejecutar el proceso y comprobar que quien ya recibió
el de 30 no recibe nada hasta el de 15.

**Acceptance Scenarios**:

1. **Given** los ajustes del área, **When** los abro, **Then** veo los días de aviso (30, 7 y 1 al
   principio), si el aviso de caducidad está activo, el horario de envío y las horas para la alerta.
2. **Given** un cambio en los días, **When** lo guardo, **Then** se aplica a los avisos que aún no se han
   creado. Los enviados no se repiten y los que están en cola siguen su curso.
3. **Given** un valor no válido (repetido, cero, más de 90 o más de cinco días), **When** guardo, **Then**
   se rechaza nombrando el campo y no cambia nada.
4. **Given** dos administradores editando a la vez, **When** guarda el segundo, **Then** se le avisa de que
   han cambiado y no se sobrescribe nada.
5. **Given** las plantillas, **When** abro una, **Then** veo su asunto, su texto con datos de ejemplo
   señalados como tales y cuándo se envía. No la puedo editar.

---

### User Story 8 - Salud del proceso en el resumen (Priority: P2)

Como administrador, veo en el resumen del área cuándo se ejecutó bien el proceso por última vez, los
avisos pendientes y fallidos y una alerta si lleva demasiado sin ejecutarse.

**Why this priority**: un proceso que se para en silencio es peor que no tenerlo, porque se confía en él.

**Independent Test**: parar la tarea programada, pasar el umbral y comprobar que aparece la alerta;
ejecutarla y comprobar que desaparece.

**Acceptance Scenarios**:

1. **Given** el proceso al día, **When** abro el resumen, **Then** veo la última ejecución correcta de los
   avisos, del envío de correo y de la conciliación, sin ninguna alerta.
2. **Given** más de 3 horas sin una ejecución correcta de los avisos, o ninguna desde la instalación,
   **When** abro el resumen, **Then** una alerta dice cuál falta, desde cuándo y qué hacer.
3. **Given** esa alerta, **When** el proceso vuelve a terminar bien, **Then** desaparece al recargar.
4. **Given** avisos en cola o fallidos, y pagos sin terminar o fallidos, **When** miro el resumen, **Then**
   cada número enlaza al listado que lo reproduce, con el mismo total.
5. **Given** los pagos en línea sin configurar, **When** abro el resumen, **Then** no hay ninguna alerta de
   conciliación.

---

### User Story 9 - Cobro fallido y renovación desactivada en el histórico (Priority: P3)

Como socio, sigo recibiendo el aviso de cobro fallido y el de renovación desactivada con lo que necesito
para resolverlo, y la asociación ve que se me enviaron.

**Why this priority**: los correos existen desde la 016. Falta que cuenten como avisos, que se comprueben
antes de enviarse y que se puedan reintentar.

**Independent Test**: provocar un cobro fallido, dejar el correo en la cola, cobrar la factura y comprobar
que el correo ya no sale.

**Acceptance Scenarios**:

1. **Given** un cobro automático fallido, **When** se registra, **Then** sale al momento un aviso con el
   importe, el siguiente intento si lo hay y un enlace a Mi membresía, y figura en el histórico del socio.
2. **Given** ese aviso aún en la cola, **When** la factura se cobra, **Then** no se envía.
3. **Given** una renovación desactivada, por la persona o por el sistema, **When** se confirma, **Then**
   sale el aviso con el motivo y la fecha hasta la que sigue activo, y figura en el histórico.
4. **Given** cualquiera de los dos, **When** se abre su enlace, **Then** exige sesión y no cobra ni
   autoriza nada por sí solo.

---

### User Story 10 - Confirmación de toda cuota, también la registrada a mano (Priority: P2)

Como socio, recibo la confirmación de mi cuota tanto si la pago en línea como si la registra la
asociación, y todas quedan en el mismo histórico.

**Why this priority**: quien paga en efectivo no tenía ningún comprobante de que su alta constaba. Un
histórico con huecos no sirve para atender una consulta.

**Independent Test**: registrar desde el panel una anualidad en efectivo y otra de cortesía y comprobar
que cada una genera un correo distinto que no habla de Stripe ni de un pago en línea.

**Acceptance Scenarios**:

1. **Given** un pago en línea confirmado, **When** se concede la anualidad, **Then** el correo es el mismo
   que antes de esta feature y figura en el histórico.
2. **Given** una anualidad registrada a mano, **When** el administrador la guarda, **Then** la persona
   recibe una confirmación con su número, la modalidad, la vigencia, el importe y el medio, que dice que
   la registró la asociación.
3. **Given** una anualidad de cortesía, **When** se guarda, **Then** la confirmación dice que es una
   cortesía, sin importe.
4. **Given** una persona invitada que aún no ha activado su cuenta (P22), **When** se le registra la
   anualidad, **Then** la confirmación le dice que active antes la cuenta con el enlace de su invitación.
5. **Given** el guardado de la anualidad deshecho por un error, **When** falla, **Then** no sale ningún
   correo.

### Edge Cases

- **Renovación anticipada**: con dos anualidades encadenadas, los recordatorios se refieren al fin de la
  última. Si esta se revoca, vuelve a contar el fin de la anterior, y el aviso que se omitió por haber
  renovado sale si todavía toca.
- **Reactivación tras una suspensión**: si faltan 5 días, recibe el aviso de 7 días, que es el más cercano
  de los que ya tocaban, con la fecha real. También si ese aviso ya estaba en la cola y se omitió por la
  suspensión.
- **Activar o desactivar la renovación entre dos avisos**: el siguiente recordatorio es del tipo que
  corresponda. No se manda dos veces el mismo día de aviso solo por haber cambiado de modo.
- **Cambio de los días con avisos ya enviados**: tras el de 7 días, añadir uno de 10 no envía nada; añadir
  uno de 3 sí, cuando toque.
- **Lista de días vacía**: no hay recordatorios y la pantalla lo dice. El aviso de caducidad es aparte.
- **Cambio de hora de marzo y octubre**: las 9:00 y los días de aviso siguen siendo los de la hora
  peninsular.
- **29 de febrero**: el fin de la anualidad es el que fija la 014. El aviso se cuenta desde esa fecha.
- **Fin de la cuota de madrugada**: el aviso de caducidad espera a las 9:00 de ese día.
- **Cuenta sin verificar o invitada**: recibe los avisos de su cuota, porque la asociación registró su
  dirección. Para renovar tendrá que activar o verificar la cuenta.
- **Cambio de correo**: el aviso va a la dirección vigente en el momento de crearlo; al reintentar o
  reenviar, a la actual.
- **Transporte de correo desactivado**: los avisos esperan en la cola. Al volver se aplica la misma regla
  que tras una caída.
- **Baja de la cuenta con avisos en cola**: se omiten y ningún registro conserva la dirección.
- **Pago cobrado pero en revisión** (015): la persona ya ha pagado, aunque falte resolver la incidencia. No
  recibe ni «tu cuota termina» ni «ha caducado».
- **Reembolso total con un aviso en cola** (P30): la anualidad se revoca, y el aviso se omite.
- **Reloj del servidor retrasado o repetido**: la unicidad no depende de la hora de ejecución.
- **Área apagada**: el proceso termina sin crear ni enviar nada, y sin contarse como fallo.

## Requirements *(mandatory)*

### Functional Requirements

**Qué se envía y cuándo**

- **FR-001**: El sistema MUST enviar un recordatorio por cada día de aviso configurado antes del fin de lo
  pagado o del próximo cargo automático. Los días iniciales MUST ser 30, 7 y 1 (P31).
- **FR-002**: Los días MUST contarse como días de calendario en hora peninsular desde la fecha de fin o de
  cargo. El recordatorio MUST poder salir desde las 9:00 de ese día.
- **FR-003**: Con la renovación manual o desactivada, el recordatorio MUST decir la modalidad, la fecha en
  que termina la cuota y que renovar antes no hace perder días, y enlazar a Mi membresía.
- **FR-004**: Con la renovación automática activa, MUST enviarse en su lugar el aviso de próximo cargo, con
  el importe aceptado, la fecha **prevista**, que aún no se ha cobrado nada y cómo cambiar la tarjeta o
  desactivarla. MUST no afirmar que un cargo se ha hecho.
- **FR-005**: Los recordatorios MUST referirse al fin de la última anualidad no revocada y contigua. Con
  otra anualidad ya pagada a continuación, MUST no crearse ninguno de la anterior.
- **FR-006**: MUST no crearse recordatorios ni avisos de caducidad para socios suspendidos, para cuentas
  suspendidas o de baja, ni para quien tenga un pago de cuota cobrado y en revisión (015). Las
  anualidades manuales y de cortesía MUST recibir los mismos que las pagadas en línea.
- **FR-007**: Al terminar lo pagado sin una anualidad posterior válida, MUST enviarse un solo aviso de
  membresía caducada con la fecha, qué se conserva y cómo renovar. MUST no enviarse mientras un cargo
  automático se esté haciendo o reintentando, ni si la membresía terminó hace más de 30 días, contados
  desde que terminó la renovación automática si fue después. MUST poder desactivarse.
- **FR-008**: Los recordatorios y el aviso de caducidad MUST salir solo entre las 9:00 y las 21:00, hora
  peninsular (P32); fuera de esa franja MUST esperar a las 9:00 siguientes, también en los reintentos. Las
  confirmaciones, los cobros fallidos, los cambios de la renovación y los reenvíos pedidos desde el panel
  MUST salir al momento.
- **FR-009**: Un cobro automático fallido MUST avisarse una vez por factura, y cada desactivación de la
  renovación, una vez, con los textos de la 016 y la fecha hasta la que se sigue activo.

**Una sola vez y solo si procede**

- **FR-010**: MUST existir como mucho un aviso automático por anualidad, tipo y día de aviso; por pago y
  tipo; y por cada cambio de la renovación. MUST garantizarlo el almacenamiento, también con ejecuciones
  simultáneas.
- **FR-011**: Al crear un recordatorio, MUST elegirse el del día más cercano al fin entre los que ya
  tocaban. Los anteriores que no llegaron a salir MUST quedar omitidos por atrasados, tanto si no se
  crearon como si seguían en la cola. Si ya existe uno igual o más cercano, MUST no crearse ninguno. Lo
  mismo MUST valer para el aviso de caducidad frente a todos los recordatorios.
- **FR-012**: Antes de cada intento de envío, MUST comprobarse de nuevo la situación. Si el aviso ya no
  procede, MUST no enviarse y MUST quedar omitido con el motivo: ya había renovado, renovación
  desactivada, renovación activada, socio suspendido, cuenta no activa, anualidad revocada, cobro
  resuelto, pago en revisión o atrasado. Las confirmaciones y los cambios de la renovación son hechos y no
  caducan, salvo por una cuenta que ya no está activa. Un recordatorio o un aviso de caducidad omitido que
  vuelve a proceder MUST volver a la cola, sin que nadie lo reciba dos veces. Lo que cambie después de esa
  comprobación, con el mensaje ya en manos del servidor de correo, no se puede evitar.
- **FR-013**: Toda anualidad concedida MUST confirmarse con un solo correo, creado en la misma operación:
  la pagada en línea, con el texto de la 015 y la 016; la registrada a mano, con el importe y el medio; y
  la de cortesía, sin importe. Estas dos MUST decir que las registró la asociación y nunca mencionar un
  pago en línea (P15). A una cuenta invitada MUST decírsele que la active antes.
- **FR-014**: Los correos MUST llevar la identidad del Trail Peñasagra, el nombre, las fechas en hora
  peninsular y enlaces solo al área, que exigen sesión. MUST no incluir datos de tarjeta, DNI, referencias
  de Stripe ni enlaces que autoricen un cobro. MUST usar fechas y no «quedan 7 días», que dejaría de ser
  cierto en un reintento.
- **FR-015**: Son comunicaciones del servicio: MUST no depender de la casilla de comunicaciones del
  perfil.
- **FR-016**: Un aviso confirmado como enviado MUST no volver a enviarse. Si el servidor de correo aceptó
  el mensaje pero la confirmación se perdió, puede repetirse: no se promete la entrega exactamente una vez.

**Proceso periódico**

- **FR-017**: Una orden MUST crear los avisos debidos en una pasada, sin cobrar nada, y poder repetirse sin
  crear nada nuevo.
- **FR-018**: La programación MUST tener un único origen, una tarea del servidor: cada hora los avisos y
  una vez al día la conciliación de la 016. La aplicación MUST no llevar ningún planificador dentro.
- **FR-019**: El despliegue MUST instalar las tareas con el área encendida, sin duplicarlas al repetirse y
  sin tocar otras tareas del servidor; retirarlas con el área apagada; y poder desactivarse por
  configuración. La de conciliación MUST instalarse solo con Stripe configurado.
- **FR-020**: Cada orden MUST impedir que otra igual trabaje a la vez. La segunda MUST terminar sin error y
  diciéndolo. Si una ejecución muere, la siguiente MUST poder trabajar sin intervención.
- **FR-021**: Cada ejecución MUST dejar registrados el último intento, el último éxito, el último error y
  un resumen con cuántos avisos se crearon y se omitieron, sin datos personales. Con algún fallo, MUST no
  contar como correcta y MUST salir con un código distinto de cero.
- **FR-022**: Un fallo con un socio MUST no impedir los avisos de los demás ni dejar nada a medias.
- **FR-023**: Los avisos en cola MUST sobrevivir a reinicios, despliegues y caídas de la base o del
  servidor de correo.
- **FR-024**: Con el área apagada, la orden de los avisos MUST terminar bien sin hacer nada y sin contar
  como una ejecución. Lo que ya estaba en la cola MUST seguir la regla de la 013, que no cambia. La
  conciliación MUST seguir como en la 016.

**Avisos en el panel**

- **FR-025**: El panel MUST listar los avisos paginados, con pestañas por resultado (en cola, fallidos,
  enviados y omitidos) y filtros por tipo, socio y fechas, resueltos en el servidor.
- **FR-026**: Cada aviso MUST mostrar el socio, el tipo con el día de aviso, cuándo tocaba, el resultado
  con su fecha, los intentos, el error, el próximo intento o el motivo de la omisión, y si es un reenvío.
  MUST no mostrar el contenido ni la dirección; tampoco dentro del error, que MUST limitarse a la clase de
  fallo y su código.
- **FR-027**: «Reintentar» MUST valer solo para un aviso fallido y volver a crearlo con los datos y la
  dirección actuales. Si ya no procede, MUST quedar omitido con su motivo y decirlo. MUST auditarse. Si dos administradores lo
  reintentan a la vez, el segundo MUST recibir un 409 y salir un solo correo.
- **FR-028**: La ficha del socio MUST mostrar el histórico de sus avisos y «Reenviar un aviso», que MUST
  ofrecer solo los tipos que proceden en ese momento y pedir confirmación. A una cuenta suspendida o de
  baja MUST no poder reenviársele nada.
- **FR-029**: Un reenvío MUST salir con los datos actuales, quedar como reenvío, auditarse con quién lo
  pidió y no alterar la unicidad de los automáticos. Con otro reenvío del mismo tipo en cola para ese
  socio, MUST rechazarse (409), también si los dos se piden a la vez.
- **FR-030**: El histórico MUST incluir también las confirmaciones de alta y renovación, la activación de
  la renovación automática y el cambio de cuota.
- **FR-031**: El panel MUST no permitir redactar un correo ni enviar uno a varias personas (es de la 024).

**Ajustes y plantillas**

- **FR-032**: El panel MUST permitir configurar los días de aviso, activar el aviso de caducidad y fijar
  las horas para la alerta, con control de versión (409 sin sobrescribir) y auditoría de lo que cambia.
- **FR-033**: Los días MUST ser enteros de 1 a 90, sin repetir, cinco como máximo; una lista vacía MUST
  significar «sin recordatorios» y decirlo. Las horas de la alerta MUST ir de 2 a 72. Cada error MUST
  nombrar el campo.
- **FR-034**: Cambiar los días MUST afectar solo a los avisos aún no creados.
- **FR-035**: El horario de envío (P32) MUST mostrarse, sin poder editarse.
- **FR-036**: El panel MUST mostrar cada plantilla de correo con su asunto, su texto con datos de ejemplo
  señalados como tales y cuándo se envía, en solo lectura. Los datos de ejemplo MUST ser fijos, nunca los
  de una persona real.

**Resumen y alerta**

- **FR-037**: El resumen MUST mostrar, para los avisos, el envío de correo y la conciliación, la última
  ejecución correcta y el último error si es posterior.
- **FR-038**: MUST mostrar una alerta por cada proceso sin una ejecución correcta en el plazo: las horas
  configuradas (3 al principio) para los avisos y el correo, y un día más esas horas para la conciliación,
  que MUST no alertar sin Stripe configurado. No haberse ejecutado nunca MUST alertar también. La alerta
  MUST decir desde cuándo y qué hacer.
- **FR-039**: El resumen MUST mostrar los avisos en cola y fallidos y los pagos fallidos del periodo, además
  de lo que ya muestra (socios que caducan en 7 y 30 días, pagos sin terminar e incidencias). Cada número
  MUST enlazar al listado que lo reproduce, con el mismo total.

**Seguridad y transversales**

- **FR-040**: Las rutas nuevas MUST exigir la sesión del panel y, en las escrituras, CSRF y Origin. Una
  cookie de corredor MUST no abrirlas. Con el área apagada MUST responder 404.
- **FR-041**: Reintentar, reenviar y cambiar los ajustes MUST quedar en la auditoría con su autor, sin
  direcciones ni contenido. Los avisos automáticos, enviados u omitidos, constan en el histórico y no en la
  auditoría.
- **FR-042**: Ni los registros ni la salida de las órdenes MUST contener nombres, direcciones ni enlaces.
  Vale también para lo que se busca en el panel, que viaja en la dirección de la petición.
- **FR-043**: La baja de una cuenta MUST omitir sus avisos en cola. El histórico MUST no guardar datos
  personales propios.
- **FR-044**: `GET /api/content` y las respuestas del corredor MUST no incluir nada de los avisos.
- **FR-045**: Las pantallas nuevas o ampliadas MUST resolver vacío, carga, error con Reintentar, sesión
  caducada y acceso denegado; funcionar con teclado; cumplir AA; no desbordar a 360, 768, 1024 y 1440 px;
  y usar ortografía española correcta.
- **FR-046**: Las pantallas aprobadas de la web y del panel MUST quedar igual salvo en lo previsto.

### Key Entities

- **Aviso**: una comunicación a una persona sobre su cuota. Guarda el tipo, el día de aviso si es un
  recordatorio, la anualidad, el pago o la renovación a que se refiere, cuándo tocaba, el resultado (en
  cola, enviado, fallido u omitido), el motivo de la omisión y si es un reenvío. No guarda el contenido ni
  la dirección. No se borra.
- **Ajustes del área**: un único registro con los días de aviso, si se avisa al caducar, las horas para la
  alerta y su versión.
- **Proceso** (013): el último intento, éxito y error de cada orden periódica. Gana los avisos.
- **Correo** (013): el mensaje en la cola. Un aviso apunta al correo que lo lleva.
- **Anualidad** (014), **Pago** (015) y **Renovación automática** (016): no cambian; un aviso se refiere a
  ellos.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Con el reloj adelantado hora a hora desde 31 días antes del fin hasta 3 días después, un socio
  que no renueva recibe exactamente cuatro correos (30, 7, 1 y caducidad), cada uno en su día y entre las
  9:00 y las 21:00.
- **SC-002**: Veinte ejecuciones seguidas y diez pares simultáneos no crean ningún aviso repetido.
- **SC-003**: El 100 % de quienes renuevan con un aviso en cola no lo reciben, en todas las formas de
  renovar probadas (en línea, automática, a mano y de cortesía).
- **SC-004**: Tras una caída de cualquier duración probada, ningún socio recibe más de un correo en la
  primera ejecución.
- **SC-005**: Ningún aviso de próximo cargo contiene una frase que dé el cargo por hecho, y ningún socio con
  un cobro en curso recibe el de caducidad.
- **SC-006**: La alerta aparece como tarde un minuto después de pasar el umbral y desaparece en la primera
  recarga tras una ejecución correcta.
- **SC-007**: Desde el resumen, un administrador averigua en menos de un minuto y tres pulsaciones si un
  socio recibió su último aviso y, si no, por qué.
- **SC-008**: Cada número del resumen coincide con el total del listado al que enlaza.
- **SC-009**: Con 1.000 socios y 300 avisos debidos, una ejecución termina en menos de un minuto.
- **SC-010**: Instalar dos veces las tareas programadas deja exactamente una de cada y conserva las demás
  del servidor.
- **SC-011**: Ninguna búsqueda en los registros, las respuestas ni el histórico encuentra direcciones,
  nombres fuera de la columna del socio, enlaces con token ni claves.
- **SC-012**: Las pantallas nuevas o ampliadas tienen 0 incumplimientos AA y ningún desbordamiento
  horizontal. En las aprobadas, las capturas de antes y después solo cambian en lo previsto.

## Assumptions

- **Dónde se renueva**: la ficha habla de «Mi perfil». Desde la 015 se renueva en Mi membresía, y ahí
  enlazan los correos.
- **Pagos en línea sin configurar**: el recordatorio enlaza igual a Mi membresía, que explica cómo está el
  pago en línea. El correo no promete ninguna forma de pago concreta.
- **Umbral de la alerta**: 3 horas, por la recomendación de la ficha. La alerta es del panel; no se envía
  ningún correo a la administración.
- **Historial anterior**: los correos enviados antes de esta feature no se incorporan al histórico. El
  área no está abierta en producción y no hay socios previos (P16).
- **Remitente y servicio de correo de producción**: siguen pendientes de la asociación desde la 013. En
  desarrollo se usa el buzón local.
- **Producción**: las tareas programadas solo se instalan cuando el propietario despliegue. En desarrollo,
  las órdenes se lanzan a mano y el resumen puede mostrar la alerta.
- **Correos de las quedadas, los pedidos y las publicaciones**: los añade cada feature. Los envíos a muchos
  destinatarios son de la 024.
- **Validación con Stripe**: esta feature no cambia ninguna llamada a Stripe; reutiliza la conciliación de
  la 016 sin modificarla. No exige repetir la validación en modo de pruebas.
