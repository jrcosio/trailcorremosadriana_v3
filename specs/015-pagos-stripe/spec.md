# Feature Specification: Cuota anual con pago único en Stripe

**Feature Branch**: `015-pagos-stripe`

**Created**: 2026-12-21

**Status**: Draft

**Input**: User description: "Feature 015 «pagos-stripe»: cuota anual con pago único en Stripe.
Un corredor con el correo verificado elige la modalidad de socio (Base o Colaborador), ve el
concepto, el total, la periodicidad y las condiciones, y paga su cuota anual en la página alojada
por Stripe. La web no maneja datos de tarjeta. Solo el servidor, tras verificar el cobro
confirmado por Stripe, concede la anualidad: ni la página de retorno, ni un parámetro, ni un
botón activan nada. Al volver, la persona ve «Verificando el pago» hasta que el servidor confirma
el resultado, y siempre puede consultar la misma operación desde Mis pagos, aunque cierre la
pestaña o caduque su sesión. El primer pago confirmado asigna el número de socio y abre una
anualidad de doce meses; una renovación con anualidad vigente conserva el tiempo ya pagado y,
tras caducar, el periodo empieza con el nuevo pago. Un pago abandonado, caducado o rechazado no
concede nada y queda registrado con su estado. Las confirmaciones repetidas, simultáneas o
desordenadas no duplican pagos, anualidades ni correos. Si el importe, la moneda, el plan o el
titular no coinciden, no se activa nada y se abre una incidencia para la administración. La
persona consulta su historial y sus recibos, también cuando ya no es socia. El administrador
revisa cuotas y pagos con filtros, ve las incidencias y exporta, sin poder fabricar un pago ni
editar importes pasados. Cada pago queda registrado. Cuotas, compras y aportaciones se
contabilizan por separado. Sin credenciales o sin precios configurados, la contratación aparece
como temporalmente indisponible, sin errores y sin altas ficticias. Esta feature cubre solo la
renovación manual; la renovación automática es la siguiente. Decisiones del propietario en esta
sesión: solo tarjeta, sin métodos de pago diferidos (P25); un pago sin terminar se puede retomar
(misma página de Stripe) o anular, y anularlo lo cierra en Stripe y permite empezar otro (P26);
antes de salir a Stripe se muestran solo los hechos que el sistema garantiza y la referencia a
las condiciones del área ya aceptadas, sin inventar textos de reembolso (P27). El propietario
configurará una cuenta de Stripe en modo de pruebas para la validación obligatoria. Detalle:
docs/socios/features/015-pagos-stripe.md y docs/socios/BASE_COMUN.md."

Documentos de origen: [ficha de la feature](../../docs/socios/features/015-pagos-stripe.md),
[base común del área](../../docs/socios/BASE_COMUN.md), [roadmap del área](../../docs/socios/ROADMAP.md)
y la [feature 014](../014-membresia-carnet/spec.md), de la que esta parte (planes, anualidades,
número de socio, carnet y su único punto de alta). Láminas de referencia (ilustran el recorrido,
no el diseño): [03 · Cuotas](../../docs/socios/imagen_mockup/03-cuotas.png) y
[09 · Gestión de socios](../../docs/socios/imagen_mockup/09-gestion.png) («Cuotas y pagos»).

## Clarifications

### Session 2026-12-21

Decisiones de producto preguntadas al propietario antes de especificar, con la recomendación de
la ficha. Se registran como P25–P27 en `docs/referencia/DISCREPANCIAS.md`.

- Q: ¿Qué medios de pago se ofrecen en la página de Stripe para pagar la cuota? → A: solo
  tarjeta, sin métodos diferidos (P25; FR-009, FR-021).
- Q: Si alguien empieza a pagar y se va de la página de Stripe sin terminar, ¿qué puede hacer al
  volver? → A: retomarlo (la misma página de Stripe) o anularlo, que lo cierra antes en Stripe y
  permite empezar otro (P26; FR-030, FR-033–FR-035, US6).
- Q: Sin texto legal de la asociación, ¿qué condiciones se muestran antes de ir a Stripe? → A:
  los hechos que el sistema garantiza y la referencia a las condiciones del área ya aceptadas,
  sin textos de reembolso ni de desistimiento (P27; FR-002, US1).

Cerradas con la recomendación de la ficha, sin pregunta porque no son de producto (ROADMAP §3.4).
Se recogen en «Assumptions»:

- los avisos de Stripe se procesan en línea, dentro de una transacción, y se responden como
  recibidos tras el commit; ante un fallo pasajero, error para que Stripe repita;
- la caducidad de la operación de Stripe es la suya por defecto; el pago local se da por caducado
  con su aviso o con la revisión de pendientes antiguos (FR-036);
- «Verificando el pago» consulta de forma espaciada durante un minuto aproximadamente (FR-027).

Precisiones de esta sesión, deducidas sin pregunta:

- el propietario configurará una cuenta de Stripe en modo de pruebas para la validación
  obligatoria (SC-010): la clave, el secreto de los avisos y los precios de pruebas irán en un
  archivo local fuera de Git, nunca en el chat;
- no se puede pagar otra cuota mientras haya una anualidad pagada que aún no ha empezado
  (FR-006): evita cobros dobles por error;
- una membresía suspendida no puede iniciar pagos (FR-004); si se confirma uno iniciado antes, la
  anualidad se concede y la suspensión sigue (casos límite);
- un cobro con discrepancias queda registrado como cobrado y en revisión, sin anualidad, para que
  la contabilidad refleje el dinero recibido y la persona no quede bloqueada (US8, FR-017, FR-040).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Elegir la modalidad y pagar la cuota en Stripe (Priority: P1)

Como corredor con el correo verificado, elijo la modalidad Base o Colaborador, veo antes de salir
el concepto, el total, la periodicidad y las condiciones, y voy a pagar a la página de Stripe.

**Why this priority**: es la vía por la que la mayoría de los socios pagarán su cuota sin pasar
por la asociación. Sin ella, el alta depende solo del registro manual de la 014.

**Independent Test**: con los pagos configurados y un plan con importe y precio, un corredor
verificado abre Mi membresía, elige una modalidad, comprueba el resumen y llega a la página de
Stripe. En la base queda una operación pendiente con el importe del plan, aunque el navegador no
haya enviado ningún importe.

**Acceptance Scenarios**:

1. **Given** un corredor verificado sin membresía y los pagos en línea configurados, **When**
   abre Mi membresía, **Then** ve las modalidades visibles que se pueden contratar, cada una con
   su importe anual, y la renovación manual como única forma de renovar.
2. **Given** una modalidad elegida, **When** revisa el resumen, **Then** ve, antes de salir de la
   web:
   - el concepto («Cuota anual de socio · Base», de alta o de renovación);
   - el total en euros;
   - la periodicidad: pago único que cubre doce meses, sin renovación automática;
   - cuándo empezaría la anualidad (el día en que se confirme el pago, o el día en que termina la
     vigente);
   - que el cobro lo procesa Stripe y la web no ve los datos de la tarjeta;
   - la referencia a las condiciones del área que aceptó (P27).
3. **Given** el resumen, **When** pulsa «Continuar al pago», **Then** el servidor registra la
   operación como pendiente, con el importe del plan en ese momento, y lleva al navegador a la
   página de pago de Stripe. El navegador solo ha enviado la modalidad y la renovación manual.
4. **Given** una petición que intenta fijar el importe, la cuenta, la finalidad o el estado,
   **When** llega al servidor, **Then** se rechaza nombrando el campo y no se crea nada.
5. **Given** una cuenta con el correo sin verificar, **When** intenta iniciar el pago, **Then** no
   se crea nada y se le pide verificar el correo antes.
6. **Given** un plan oculto, sin importe, sin precio de pago único o sin renovación manual,
   **When** se intenta pagar, **Then** se rechaza con el motivo y no se crea nada.
7. **Given** un socio con la membresía suspendida, **When** intenta pagar, **Then** se rechaza
   indicando que contacte con la asociación.
8. **Given** un socio que ya tiene una anualidad futura pagada a continuación de la vigente,
   **When** intenta pagar otra, **Then** se rechaza explicando hasta cuándo está cubierto.
9. **Given** que Stripe no responde al crear el pago, **When** la persona lo intenta, **Then** ve
   «No se ha podido iniciar el pago» con Reintentar. La operación queda en un estado del que se
   puede salir, y reintentar no crea un segundo cobro.

---

### User Story 2 - Conceder la anualidad una sola vez al confirmarse el cobro (Priority: P1)

Como sistema, cuando Stripe me avisa de un cobro confirmado, compruebo que todo coincide, marco el
pago como cobrado, concedo la anualidad (y el número de socio la primera vez) y envío la
confirmación, todo una sola vez.

**Why this priority**: es la única forma legítima de que un pago en línea convierta a alguien en
socio. Un error aquí regala membresías o cobra sin darlas.

**Independent Test**: enviar diez veces el mismo aviso firmado de cobro confirmado, en serie y en
paralelo, y comprobar que quedan un pago cobrado, una anualidad y un correo.

**Acceptance Scenarios**:

1. **Given** un pago pendiente de una cuenta que nunca fue socia, **When** llega el aviso firmado
   de Stripe de que el cobro está confirmado y todo coincide, **Then**, en una sola operación:
   - el pago pasa a «Pagado», con la fecha de confirmación;
   - la cuenta recibe el número de socio siguiente;
   - se abre una anualidad de doce meses desde la confirmación, con origen «Pago en línea» y
     enlazada a ese pago;
   - se crea el carnet;
   - se encola el correo de confirmación del alta;
   - queda en la auditoría.
2. **Given** el mismo aviso, **When** llega diez veces, en serie o a la vez, **Then** hay un solo
   pago cobrado, una sola anualidad y un solo correo; los avisos repetidos se responden como
   recibidos sin hacer nada más.
3. **Given** avisos distintos que se refieren al mismo pago, **When** llegan en cualquier orden,
   **Then** el pago se aplica una sola vez.
4. **Given** un aviso sin firma válida o con el cuerpo alterado, **When** llega, **Then** se
   rechaza y no cambia nada.
5. **Given** un fallo pasajero a mitad del proceso, **When** ocurre, **Then** no queda nada a
   medias, el aviso se responde con error para que Stripe lo repita y la repetición lo completa.
6. **Given** un pago ya cobrado, **When** llega después un aviso de caducidad de esa operación,
   **Then** el pago sigue cobrado y la anualidad intacta.
7. **Given** un aviso de un tipo que esta feature no usa, **When** llega con firma válida,
   **Then** se registra como ignorado y se responde como recibido.

---

### User Story 3 - Volver de Stripe y ver «Verificando el pago» (Priority: P1)

Como corredor que vuelve de la página de Stripe, veo «Verificando el pago» hasta que el servidor
confirma el resultado, y siempre tengo salida a Mis pagos y a mi inicio.

**Why this priority**: es lo que la persona ve justo después de pagar. Si la pantalla mintiera
(dando por hecho un pago que no lo está) o se quedara colgada, la confianza en el pago se pierde.

**Independent Test**: abrir la página de resultado con el identificador de un pago pendiente y
comprobar que muestra «Verificando el pago» sin activar nada. Confirmar el cobro por el servidor y
comprobar que la página pasa a «Pago confirmado» con el número de socio. Abrir la misma página
con el pago de otra cuenta y comprobar que no lo muestra.

**Acceptance Scenarios**:

1. **Given** un pago cuyo cobro Stripe ya ha confirmado, **When** la persona vuelve a la web,
   **Then** pasa de «Verificando el pago» a «Pago confirmado», con su número de socio y el fin de
   la vigencia, y enlaces a su carnet y a Mis pagos.
2. **Given** una dirección de retorno manipulada (otro identificador o un pago no cobrado),
   **When** se abre, **Then** muestra el estado real del pago y no activa nada. Si el pago es de
   otra cuenta, responde como si no existiera.
3. **Given** que el aviso de Stripe aún no ha llegado, **When** la página consulta el estado,
   **Then** el servidor puede preguntar a Stripe por esa operación y, si está cobrada, aplicarla
   con las mismas reglas de una sola vez.
4. **Given** que la confirmación no llega en aproximadamente un minuto, **When** se agota la
   espera, **Then** la página dice que el pago sigue pendiente de confirmar, que se le enviará un
   correo cuando se confirme y que puede consultarlo en Mis pagos.
5. **Given** que la persona cierra la pestaña antes de la confirmación, **When** vuelve otro día,
   **Then** Mis pagos muestra la operación con su estado y, mientras siga abierta, el inicio
   ofrece «Consultar el estado».
6. **Given** que la sesión ha caducado mientras pagaba, **When** vuelve, **Then** se le pide
   entrar y, al hacerlo, vuelve a la consulta de esa misma operación.
7. **Given** que la persona vuelve con «Volver» desde la página de Stripe sin pagar, **When** llega
   a la web, **Then** ve «Pago no completado», sin activar nada, con «Continuar el pago» y
   «Anularlo» (P26).

---

### User Story 4 - Renovar sin perder días (Priority: P1)

Como socio, renuevo antes de caducar sin perder el tiempo ya pagado, o después de caducar a
partir del día del pago.

**Why this priority**: la renovación anual es el pago que se repetirá cada año. Las reglas de
fechas ya están en la 014; aquí se comprueba que el pago en línea las respeta.

**Independent Test**: con un socio vigente hasta una fecha, confirmar un pago de renovación y
comprobar que la anualidad nueva empieza exactamente en esa fecha y que el número no cambia;
repetir con un socio caducado y comprobar que empieza al confirmarse el pago.

**Acceptance Scenarios**:

1. **Given** un socio con la anualidad vigente hasta una fecha, **When** se confirma su pago de
   renovación, **Then** la anualidad nueva empieza exactamente en esa fecha y dura doce meses, el
   número de socio no cambia y recibe el correo de renovación.
2. **Given** un socio caducado, **When** se confirma su pago, **Then** la anualidad nueva empieza
   en el instante de la confirmación.
3. **Given** el resumen previo al pago, **When** lo revisa un socio vigente, **Then** ve la fecha
   en que empezaría la anualidad nueva.
4. **Given** que la situación cambia entre el inicio del pago y su confirmación (por ejemplo, la
   vigente termina o se revoca), **When** se confirma, **Then** las fechas se calculan con las
   reglas de la 014 en el instante de la confirmación.
5. **Given** una cuenta que ya fue socia, **When** paga, **Then** la operación figura como
   renovación, no como alta.

---

### User Story 5 - Consultar mis pagos y mis recibos (Priority: P2)

Como corredor, consulto mis pagos y abro el recibo disponible, también cuando ya no soy socio.

**Why this priority**: es el justificante de lo pagado. No bloquea el alta, pero sin él la
persona depende de la asociación para demostrar su pago.

**Independent Test**: con varios pagos de una cuenta en distintos estados, comprobar que Mis
pagos los muestra todos con su estado en palabras y el enlace al recibo cuando lo hay, y que el
pago de otra cuenta responde como si no existiera.

**Acceptance Scenarios**:

1. **Given** una cuenta con pagos, **When** abre Mis pagos, **Then** los ve del más reciente al
   más antiguo, paginados, con la fecha, el concepto, el importe y el estado en palabras («Pagado»,
   «Pendiente de pago», «Anulado», «Caducado»…).
2. **Given** un pago cobrado con recibo de Stripe, **When** lo consulta, **Then** ve «Ver recibo»,
   que abre el justificante de Stripe. No se le llama «factura».
3. **Given** una persona que ya no es socia, **When** abre Mis pagos, **Then** sigue viendo todo
   su historial y sus recibos.
4. **Given** el pago de otra cuenta, **When** se pide por su identificador, **Then** responde
   como si no existiera.
5. **Given** una cuenta sin pagos, **When** abre Mis pagos, **Then** ve que aún no ha hecho
   ninguno y cómo hacerse socio.

---

### User Story 6 - Retomar o anular un pago sin terminar (Priority: P2)

Como corredor que abandona la página de Stripe, o cuyo pago no se completa, veo el estado
conocido y puedo continuar el mismo pago o anularlo para empezar otro (P26).

**Why this priority**: sin esto, un abandono bloquearía a la persona hasta que Stripe cerrase la
operación (hasta 24 horas), y un reintento a ciegas podría acabar en dos cobros.

**Independent Test**: iniciar un pago, volver sin pagar, comprobar que Mi membresía ofrece
continuarlo o anularlo; anularlo y comprobar que queda «Anulado», que no se ha concedido nada y
que se puede iniciar otro.

**Acceptance Scenarios**:

1. **Given** un pago abierto, **When** la persona abre Mi membresía o su inicio, **Then** ve
   «Tienes un pago sin terminar», con la modalidad y el importe, y los botones «Continuar el
   pago» (la misma página de Stripe) y «Anularlo».
2. **Given** «Anularlo», **When** lo confirma, **Then** la operación se cierra en Stripe, queda
   «Anulada», no se concede nada y puede empezar otra.
3. **Given** que, al anular, Stripe responde que el pago ya se había completado, **When** ocurre,
   **Then** no se anula: se aplica el cobro con las reglas de una sola vez y la persona lo ve
   confirmado.
4. **Given** que Stripe no responde al anular, **When** ocurre, **Then** el pago sigue abierto, se
   explica que no se ha podido anular y se puede reintentar.
5. **Given** un pago abierto, **When** intenta empezar otro, **Then** se le indica que continúe o
   anule el abierto; no se crea un segundo.
6. **Given** un pago que Stripe da por caducado, **When** llega el aviso, **Then** queda
   «Caducado», no se concede nada y la persona puede empezar otro.
7. **Given** una tarjeta rechazada en la página de Stripe, **When** la persona no lo consigue y se
   va, **Then** el pago sigue abierto hasta que lo continúe, lo anule o caduque, y no se concede
   nada.
8. **Given** pagos pendientes antiguos cuyo aviso nunca llegó, **When** el operador lanza la
   revisión de pendientes, **Then** cada uno se confirma o se da por caducado según su estado real
   en Stripe, con las mismas reglas de una sola vez. Lanzarla dos veces no cambia nada más.
9. **Given** cualquiera de estos casos, **When** ocurre, **Then** la anualidad vigente conserva
   sus fechas.

---

### User Story 7 - Revisar cuotas y pagos en el panel (Priority: P2)

Como administrador, reviso todos los pagos con filtros, abro su detalle, veo las incidencias, las
resuelvo con una nota y exporto el filtro, sin poder fabricar un pago ni editar un importe.

**Why this priority**: la asociación necesita cuadrar lo cobrado y atender a quien pregunta por
su pago. Sin vista propia tendría que entrar en Stripe para todo.

**Independent Test**: con pagos en distintos estados, comprobar que cada filtro devuelve el mismo
total que un recuento en la base, que el detalle muestra las referencias de Stripe y la anualidad
concedida, y que una exportación genera un CSV seguro y queda auditada.

**Acceptance Scenarios**:

1. **Given** el panel, **When** el administrador abre «Cuotas y pagos», **Then** ve todos los
   pagos, del más reciente al más antiguo y paginados, con:
   - la persona y su número de socio;
   - la modalidad, el concepto (alta o renovación) y la renovación (manual);
   - el importe esperado y, si difiere, el cobrado, con la moneda;
   - las fechas de creación y de confirmación;
   - el estado en palabras;
   - el importe reembolsado;
   - una alerta si tiene una incidencia abierta.
2. **Given** los filtros (fechas, texto, concepto, modalidad, estado y «con incidencia»), **When**
   se combinan, **Then** el total coincide con los registros reales, filtrados en el servidor.
3. **Given** un pago, **When** abre su detalle, **Then** ve las referencias de Stripe útiles para
   soporte, la anualidad que concedió (si la hay), los avisos de Stripe recibidos (tipo, fecha y
   resultado) y sus incidencias.
4. **Given** una persona caducada o dada de baja, **When** se consultan sus pagos, **Then** el
   historial está completo (en la baja, con el nombre anonimizado).
5. **Given** un filtro, **When** se exporta, **Then** se descarga un CSV del filtro, protegido
   contra fórmulas, y la exportación queda auditada sin el texto buscado.
6. **Given** «Incidencias», **When** el administrador la abre, **Then** ve primero las abiertas,
   con el tipo, el pago, la persona, el detalle y la fecha; puede resolver una con una nota
   obligatoria, que queda auditada. Resolverla no cambia el pago ni concede nada.
7. **Given** cualquier vista del panel, **When** se busca cómo marcar un pago como cobrado, crear
   un pago o cambiar un importe, **Then** no existe esa acción.
8. **Given** el resumen del área, **When** lo consulta, **Then** ve para el periodo:
   - las cuotas cobradas en línea (número e importe bruto);
   - lo reembolsado y el neto;
   - las anualidades registradas por administración, en su propia línea;
   - los pagos pendientes y las incidencias abiertas.

   Cada número enlaza a su listado filtrado. No se confunde con el saldo que liquida Stripe.
9. **Given** la ficha de un socio, **When** muestra una anualidad pagada en línea, **Then** enlaza
   a su pago.

---

### User Story 8 - No activar nada si el cobro no coincide (Priority: P2)

Como sistema, si el importe, la moneda, el plan, la finalidad, el titular o el entorno del cobro
no coinciden con lo esperado, no activo nada y abro una incidencia para la administración.

**Why this priority**: protege de errores de configuración y de manipulaciones. Una anualidad mal
concedida es difícil de deshacer; una incidencia se revisa con calma.

**Independent Test**: enviar un aviso firmado de cobro confirmado con un importe distinto del
esperado y comprobar que no hay anualidad, que el pago queda cobrado y en revisión y que aparece
una incidencia con el motivo, lo esperado y lo recibido.

**Acceptance Scenarios**:

1. **Given** un cobro confirmado cuyo importe o moneda no coinciden con el pago, **When** llega el
   aviso, **Then** no se concede nada, el pago queda registrado como cobrado y en revisión, y se
   abre una incidencia con lo esperado y lo recibido.
2. **Given** un cobro cuyo plan, finalidad, titular o pago local no coinciden, o que no
   corresponde a ningún pago conocido, **When** llega, **Then** pasa lo mismo, con su tipo de
   incidencia.
3. **Given** un aviso del otro entorno (de pruebas en un entorno real, o al revés), **When**
   llega, **Then** se registra como ignorado con una incidencia y no cambia nada.
4. **Given** un cobro confirmado de una cuenta (no de la membresía) suspendida o dada de baja
   después de iniciar el pago, **When** llega, **Then** no se concede la anualidad y se abre una incidencia.
5. **Given** un cobro confirmado de un pago que constaba como anulado o caducado, **When** llega,
   **Then** se aplica si todo lo demás coincide (el dinero se ha cobrado) y se abre una
   incidencia para revisarlo.
6. **Given** un pago en revisión, **When** la persona lo consulta, **Then** ve que está cobrado y
   en revisión por la asociación; nunca que es socia por ese pago. El pago en revisión no le
   impide empezar otro.

---

### User Story 9 - Funcionar sin configuración de pagos (Priority: P3)

Como operador, despliego sin las credenciales de Stripe o con los pagos desactivados, y la web lo
indica sin errores ni altas ficticias.

**Why this priority**: es el estado del área hasta que la asociación facilite cuotas, precios y
credenciales, y después la forma de cerrar las contrataciones ante una incidencia.

**Independent Test**: con los pagos desactivados, comprobar que Mi membresía muestra «El alta
está temporalmente indisponible», que no se puede crear ningún pago y que el alta manual del
panel sigue funcionando.

**Acceptance Scenarios**:

1. **Given** los pagos desactivados, sin credenciales o sin precio en un plan, **When** se abre Mi
   membresía, **Then** muestra que el alta en línea está temporalmente indisponible, sin errores
   ni botón de pago, y explica que la asociación puede registrar la cuota a mano.
2. **Given** ese estado, **When** se intenta crear un pago, **Then** se rechaza con el motivo y no
   se crea nada.
3. **Given** ese estado, **When** el administrador registra una anualidad manual, **Then**
   funciona como en la 014.
4. **Given** el panel, **When** el administrador lo consulta, **Then** ve si los pagos en línea
   están desactivados, sin configurar o activos (en modo de pruebas o real), sin ver ningún
   secreto.
5. **Given** cualquier configuración de un entorno público, **When** se busca cómo activar un
   pago simulado, **Then** no existe: el doble de pruebas solo funciona dentro de las pruebas
   automáticas.
6. **Given** el editor de un plan, **When** el administrador guarda un identificador de precio de
   pago único, **Then** se comprueba en Stripe que existe, está activo, es de pago único, en euros,
   del mismo entorno y por el mismo importe del plan. Si algo no cuadra, no se guarda y se dice
   por qué. Sin credenciales no se puede guardar.
7. **Given** pagos ya iniciados, **When** el operador desactiva los pagos, **Then** no se pueden
   iniciar pagos nuevos, pero los avisos de los iniciados se siguen recibiendo y aplicando.

---

### Edge Cases

- **Dos pulsaciones o dos pestañas en «Continuar al pago» a la vez**: se crea una sola operación;
  la segunda petición recibe la misma o el aviso de pago abierto.
- **Cambio del importe o del precio de un plan con un pago abierto**: el pago abierto se cobra y
  se comprueba con el importe que tenía al iniciarse; los nuevos usan el nuevo.
- **Plan ocultado o sin renovación manual con un pago abierto**: el pago abierto puede terminar y
  concede su anualidad; no se pueden iniciar más.
- **Baja de la cuenta con un pago abierto**: la baja intenta anular el pago en Stripe; si después
  llegara el cobro, no se concede nada y se abre una incidencia.
- **Suspensión de la membresía con un pago abierto**: si se confirma, se concede la anualidad (el
  dinero está cobrado) y la membresía sigue suspendida hasta que se reactive.
- **Aviso de cobro antes que el de creación, o caducidad antes que cobro**: el orden no importa;
  un aviso antiguo nunca deshace un cobro confirmado.
- **Aviso firmado de un pago que no existe en la base**: se registra, se abre una incidencia y se
  responde como recibido.
- **Recibo no disponible todavía**: el pago se muestra sin «Ver recibo» hasta que exista.
- **Pago cobrado y en revisión**: no cuenta como alta ni renovación, sí como dinero recibido.
- **Área apagada**: Mi membresía, Mis pagos, el resultado, las rutas nuevas del panel y la
  recepción de avisos de Stripe responden 404, igual que el resto del área. Stripe repite los
  avisos rechazados durante unos días; al encender el área, los cobros que falten se recuperan con
  la consulta del resultado o con la revisión de pendientes (FR-036).
- **Segundo cobro para un pago ya cobrado** (otra operación de Stripe con el mismo pago local):
  no concede otra anualidad; se abre una incidencia con lo recibido.
- **Cuenta sin verificar con un enlace a Mi membresía**: ve el aviso de verificar el correo, no el
  pago.
- **Persona que vuelve de Stripe en otro navegador o dispositivo**: tras entrar con su cuenta, ve
  el estado de su pago; sin sesión no ve nada del pago.

## Requirements *(mandatory)*

### Functional Requirements

**Contratación**

- **FR-001**: El sistema MUST ofrecer en Mi membresía las modalidades visibles, con renovación
  manual, importe y precio de pago único válidos, con su importe anual en euros.
- **FR-002**: Antes de salir a Stripe, la pantalla MUST mostrar:
  - el concepto (cuota anual de socio, modalidad, alta o renovación);
  - el total en euros;
  - la periodicidad: pago único por doce meses, sin renovación automática;
  - cuándo empezaría la anualidad;
  - que el cobro lo procesa Stripe y la web no ve la tarjeta;
  - la referencia a las condiciones del área aceptadas por la cuenta (versión y fecha).

  No MUST mostrar textos sobre reembolsos ni desistimiento que la asociación no haya facilitado
  (P27).
- **FR-003**: Para iniciar un pago, el navegador MUST enviar solo la modalidad y la renovación
  (`manual`). El servidor MUST rechazar con 400, nombrando el campo, cualquier importe, cuenta,
  finalidad, estado u otro campo no previsto, y MUST tomar el importe y el precio del plan.
- **FR-004**: Iniciar un pago MUST exigir sesión de corredor, correo verificado, cuenta activa,
  membresía no suspendida y los pagos en línea disponibles (FR-047). Si falta algo, MUST rechazarse
  con el motivo y sin crear nada. Cada cuenta MUST poder iniciar como mucho 10 pagos por hora; por
  encima, 429 con el tiempo de espera.
- **FR-005**: El plan elegido MUST estar visible, admitir la renovación manual y tener importe y
  precio de pago único. Si no, MUST rechazarse con el motivo (409).
- **FR-006**: MUST rechazarse un pago nuevo si la cuenta ya tiene otro abierto (FR-030) o si ya
  tiene una anualidad no revocada que aún no ha empezado.
- **FR-007**: La decisión de crear el pago MUST tomarse con la cuenta bloqueada, de modo que dos
  peticiones simultáneas no creen dos pagos.
- **FR-008**: El sistema MUST registrar el pago local como pendiente, con el importe, la moneda, el
  plan y la finalidad, **antes** de crear la operación en Stripe.
- **FR-009**: La operación de Stripe MUST crearse con una clave de idempotencia estable para ese
  pago, en modo de pago único, solo con tarjeta (P25), y con metadatos mínimos, repetidos en el
  cobro: el identificador del pago local, su finalidad, la cuenta y el código de la modalidad
  (para comprobar el plan, FR-016). El cliente de Stripe solo lleva el identificador de la cuenta.
  Nunca el correo, el nombre ni otro dato personal.
- **FR-010**: La finalidad MUST ser «alta» si la cuenta nunca fue socia y «renovación» en otro
  caso. Se fija al iniciar el pago y no cambia. El correo de confirmación MUST corresponder a lo
  que ocurra al confirmarse: de alta si la cuenta pasa entonces a ser socia, de renovación si ya lo
  era.
- **FR-011**: Si Stripe falla al crear la operación, el pago local MUST quedar en un estado del
  que se pueda salir: reintentarlo reutiliza la misma clave de idempotencia y nunca produce dos
  operaciones cobrables. Si Stripe rechaza la petición (por ejemplo, por un precio archivado), el
  pago MUST quedar «No se pudo iniciar» y la persona ve el mismo mensaje. Como Stripe solo recuerda la clave un día, un pago sin operación con 23
  horas o más MUST darse por fallido en lugar de reintentarse.
- **FR-012**: La respuesta al iniciar el pago MUST devolver solo el identificador del pago local
  y la dirección de la página de Stripe.

**Confirmación**

- **FR-013**: Una anualidad por pago en línea MUST concederse solo por un aviso de Stripe con
  firma válida o por una consulta del servidor a Stripe. Ni la dirección de retorno, ni un
  parámetro, ni un botón, ni un recibo la conceden.
- **FR-014**: La recepción de avisos MUST verificar la firma sobre el cuerpo original, antes de
  interpretarlo, con el secreto del entorno. Un aviso sin firma válida, o con una marca de tiempo
  firmada de más de cinco minutos, MUST rechazarse (400) sin ningún otro efecto: ni registro del
  aviso, ni incidencia, ni cambio en el pago. Un cuerpo de más de 256 KiB MUST rechazarse (413)
  antes de verificarlo. Sin el secreto de avisos configurado, MUST no procesarse nada y
  responderse con un error que Stripe repita (503). No MUST exigir sesión, Origin ni CSRF; el
  resto de rutas los conservan.
- **FR-015**: Cada aviso MUST registrarse una sola vez por su identificador, con su tipo, el
  objeto al que se refiere, el entorno, las fechas, el resultado y el número de intentos, sin
  guardar el aviso completo ni datos del medio de pago.
- **FR-016**: Antes de conceder, el sistema MUST comprobar:
  - que el entorno (pruebas o real) coincide con el configurado;
  - que existe el pago local, es de esa cuenta y de ese cliente de Stripe, y que la operación de
    Stripe es la registrada para él;
  - que el importe y la moneda coinciden con el pago;
  - que el plan y la finalidad coinciden;
  - que el cobro está realmente pagado.
- **FR-017**: Si alguna comprobación falla, el sistema MUST no conceder nada y MUST abrir una
  incidencia con el tipo, lo esperado y lo recibido (US8). Como mucho una incidencia abierta por
  pago y tipo: un aviso repetido no la duplica.
- **FR-018**: La aplicación de un cobro MUST hacerse en una sola transacción: bloquear el pago,
  comprobar si ya se aplicó, marcarlo pagado con la fecha, conceder la anualidad mediante el único
  punto de alta de la 014, encolar el correo y marcar el aviso como procesado. Si algo falla por
  una causa pasajera, no MUST quedar nada aplicado y el aviso MUST responderse con error para que
  Stripe lo repita. Si la anualidad no se puede conceder por una regla de la 014 (por ejemplo, un
  solape), el cobro MUST registrarse sin anualidad y con una incidencia, como en FR-017, para que
  el aviso no se repita sin fin.
- **FR-019**: La aplicación MUST ser idempotente por el identificador del aviso y por
  restricciones únicas de negocio: la operación de Stripe, el cobro y la relación anualidad–pago.
  Avisos distintos del mismo pago MUST aplicarlo una sola vez, y también el aviso, la consulta
  del resultado, la anulación y la revisión de pendientes cuando coinciden.
- **FR-020**: Un aviso antiguo de fallo o de caducidad MUST no convertir en impagado un pago
  cobrado. Ante la duda, el sistema MUST consultar el estado actual en Stripe.
- **FR-021**: El sistema MUST tratar estos avisos:
  - cobro completado: verificar y aplicar;
  - operación caducada: marcar el pago como «Caducado» si seguía abierto.

  Cualquier otro tipo MUST registrarse como ignorado y responderse como recibido.
- **FR-022**: La recepción MUST responder como recibido solo después de confirmar la transacción.
- **FR-023**: Un cobro confirmado de un pago local anulado o caducado MUST aplicarse si todo lo
  demás coincide, y MUST abrir una incidencia para revisarlo (US8.5).
- **FR-024**: Si el cobro llega para una cuenta que ya no está activa, MUST registrarse como
  cobrado, sin anualidad, con una incidencia.
- **FR-025**: Tras aplicar un cobro, el sistema MUST encolar un único correo de confirmación, de
  alta o de renovación, con el número de socio, la modalidad, el fin de la vigencia, el importe y
  el enlace a Mis pagos, en la misma transacción.
- **FR-026**: La anualidad concedida MUST llevar el origen «Pago en línea» y el enlace a su pago,
  y la base de datos MUST impedir una anualidad de ese origen sin pago o dos anualidades para un
  mismo pago.

**Retorno y consulta del estado**

- **FR-027**: La página de resultado MUST mostrar «Verificando el pago» y consultar el estado del
  pago de forma espaciada durante aproximadamente un minuto. Después MUST indicar que sigue
  pendiente de confirmar y enlazar a Mis pagos y al inicio.
- **FR-028**: La consulta del estado de un pago MUST devolver el estado confirmado y, si se
  concedió, el número de socio y el fin de la vigencia. Si el pago es de otra cuenta, la
  consulta, la página de resultado y la anulación MUST responder 404, como si no existiera.
- **FR-029**: Si un pago sigue pendiente cuando se consulta, el servidor MAY preguntar a Stripe
  por esa operación, como mucho una vez cada pocos segundos por pago, y aplicarla con FR-016 a
  FR-020.
- **FR-030**: Un pago está «abierto» mientras está pendiente de pago en Stripe. Mientras lo
  esté, el inicio del área MUST ofrecer «Consultar el estado» y Mi membresía, «Continuar el pago»
  y «Anularlo» (P26).
- **FR-031**: Al volver sin sesión, la página MUST pedir el acceso y volver después a la consulta
  del mismo pago. La cookie de sesión con `SameSite=Strict` MUST no impedirlo, sin relajarse. El
  destino tras el acceso MUST limitarse a la página de resultado con un identificador numérico;
  cualquier otro destino lleva al inicio del área.
- **FR-032**: El retorno de cancelación MUST mostrar «Pago no completado», sin activar ni anular
  nada (solo cambia lo que se muestra), con las acciones de FR-030.

**Pago abierto (P26)**

- **FR-033**: «Continuar el pago» MUST llevar a la misma página de Stripe del pago abierto, sin
  crear otro.
- **FR-034**: «Anularlo» MUST cerrar primero la operación en Stripe y, solo si Stripe lo
  confirma, marcar el pago como «Anulado». Si Stripe responde que ya se cobró, MUST aplicarse el
  cobro (FR-018). Si Stripe no responde, el pago MUST seguir abierto y explicarse.
- **FR-035**: Un pago anulado o caducado MUST no conceder nada y MUST permitir iniciar otro.
- **FR-036**: Una orden de operador MUST revisar los pagos pendientes con más de un día de
  antigüedad, consultar su estado real en Stripe y confirmarlos o darlos por caducados con las
  mismas reglas. Lanzarla varias veces MUST no producir efectos adicionales. En la 015 la lanza
  el operador a mano; la 017 la incluirá en la tarea programada.
- **FR-037**: La baja de una cuenta (013) MUST intentar anular su pago abierto. Si no lo
  consigue, MUST completarse igualmente, y un cobro posterior seguirá FR-024.

**Mis pagos**

- **FR-038**: Mis pagos MUST listar los pagos propios, paginados y del más reciente al más
  antiguo, con la fecha, el concepto, el importe, el estado en palabras y «Ver recibo» cuando
  Stripe ofrezca un justificante.
- **FR-039**: Mis pagos MUST seguir disponible para quien ya no es socio. El justificante MUST
  llamarse «recibo», nunca «factura».
- **FR-040**: Un pago cobrado y en revisión MUST mostrarse como tal, sin presentar a la persona
  como socia por ese pago.

**Panel**

- **FR-041**: «Cuotas y pagos» MUST listar todos los pagos, paginados en el servidor, con las
  columnas de US7.1, y MUST filtrar por fechas, texto (nombre, correo o número de socio),
  concepto, modalidad, estado e incidencia abierta, con el total real.
- **FR-042**: El detalle de un pago MUST mostrar sus referencias de Stripe (operación y cobro),
  la anualidad concedida, los avisos recibidos (tipo, fecha y resultado) y sus incidencias, sin
  secretos ni datos del medio de pago.
- **FR-043**: La exportación MUST descargar en CSV el filtro actual, con las celdas protegidas
  contra fórmulas y los datos mínimos (sin correo, cliente de Stripe ni referencia del cobro), y MUST auditarse con los filtros y el número de filas, sin el texto buscado.
- **FR-044**: «Incidencias» MUST listar las incidencias, primero las abiertas, y permitir
  resolver una con una nota de 3 a 500 caracteres, que queda auditada con el administrador.
  Resolverla MUST no cambiar el pago ni conceder nada.
- **FR-045**: El panel MUST no ofrecer ninguna forma de marcar un pago como cobrado, crear un
  pago, fabricar una confirmación o cambiar un importe histórico.
- **FR-046**: El resumen del área MUST mostrar, para el periodo elegido:
  - las cuotas cobradas en línea (número e importe bruto), situadas en el periodo por la fecha de
    confirmación del cobro, el importe reembolsado y el neto;
  - en su propia línea, las anualidades registradas por administración (014);
  - los pagos pendientes y las incidencias abiertas.

  Cada indicador MUST enlazar a su listado con el mismo total. Las cuotas MUST contarse aparte de
  cualquier otra finalidad.

**Configuración y disponibilidad**

- **FR-047**: Los pagos en línea MUST estar disponibles solo si están activados por
  configuración, hay credenciales y la modalidad tiene precio. Si no, Mi membresía MUST mostrar
  «El alta está temporalmente indisponible», sin errores, y el plan MUST indicar que no se puede
  contratar y por qué.
- **FR-048**: Con los pagos desactivados, el alta manual de la 014 MUST seguir funcionando, y los
  avisos de pagos ya iniciados MUST seguir recibiéndose y aplicándose mientras haya credenciales.
- **FR-049**: El editor del plan MUST permitir guardar el identificador del precio de pago único.
  Al guardarlo, o al cambiar el importe de un plan que ya tiene precio, el sistema MUST comprobar
  en Stripe que el precio existe, está activo, es de pago único, está en euros, es del mismo
  entorno y cobra el importe del plan. Si no, MUST rechazarlo nombrando el problema. Sin
  credenciales, MUST rechazarlo explicándolo. El precio recurrente sigue sin editarse hasta la
  016.
- **FR-050**: El panel MUST mostrar si los pagos en línea están desactivados, sin configurar o
  activos, y en qué entorno, sin mostrar ningún secreto.
- **FR-051**: En producción con los pagos activados, la aplicación MUST no arrancar sin la clave
  de Stripe y el secreto de los avisos, ni con alguno que no tenga el formato que le corresponde
  (clave secreta o restringida; secreto de avisos). El mensaje MUST nombrar solo las variables.
- **FR-052**: El doble de la pasarela MUST existir solo dentro de las pruebas automáticas. Ninguna
  variable ni opción MUST permitir activarlo en un entorno desplegado.

**Seguridad, privacidad y transversales**

- **FR-053**: Las claves de Stripe MUST vivir solo en variables de entorno y nunca aparecer en
  registros, respuestas, capturas, documentos, el repositorio ni las imágenes de contenedor. Los
  errores de Stripe MUST resumirse (tipo y mensaje corto, sin cabeceras ni la respuesta completa)
  antes de guardarse o registrarse.
- **FR-054**: La web MUST no recibir ni mostrar datos de tarjeta: ni el número, ni sus últimas
  cifras, ni la marca, ni la caducidad. Las respuestas al corredor y al
  panel MUST usar esquemas propios, sin la entidad completa.
- **FR-055**: Una cookie de corredor MUST no abrir las rutas del panel, y una de administrador no
  MUST abrir las del corredor.
- **FR-056**: `GET /api/content` y las respuestas públicas MUST no incluir nada de pagos.
- **FR-057**: Con el área apagada, todas las pantallas y rutas nuevas, incluida la recepción de
  avisos, MUST responder 404.
- **FR-058**: Cada pantalla nueva MUST resolver los cinco estados del área (vacío, carga, error
  recuperable con Reintentar, sesión caducada y acceso denegado), funcionar con teclado con el
  foco visible, anunciar los errores y los cambios de estado, cumplir el contraste AA y no
  desbordar en horizontal a 360, 768, 1024 y 1440 px. A 360 px el resumen del pago se lee entero.
- **FR-059**: Todo el texto visible MUST tener ortografía española correcta, con tildes, «ñ»,
  signos de apertura y comillas «».
- **FR-060**: El estado efectivo de la membresía MUST ser «Pendiente de pago» para una cuenta que
  nunca fue socia y tiene su primer pago abierto (estado `pendiente` de la 014).
- **FR-061**: Cada pago, su confirmación, su anulación, su caducidad, cada incidencia y su
  resolución MUST quedar en la auditoría, con el actor (cuenta, sistema o administrador), sin
  secretos, datos de tarjeta ni correos.

### Key Entities

- **Pago**: una operación de cobro de una cuenta. Guarda la finalidad (alta o renovación de la
  cuota; los pedidos de artículos llegarán en la 022), la modalidad, la renovación, el importe
  esperado (copiado del plan al iniciar) y el cobrado (el que confirma Stripe), la moneda, lo
  reembolsado, el estado, las referencias de Stripe, la dirección para continuarlo,
  la fecha de cobro, un motivo de fallo resumido y el recibo. Nunca se borra.
- **Aviso de Stripe**: el registro mínimo de cada aviso recibido, con su identificador único, el
  tipo, el objeto, el entorno, el resultado y los intentos. Sin el contenido completo.
- **Incidencia de pago**: una discrepancia que la administración debe revisar. Tiene tipo,
  detalle, estado (abierta o resuelta), quién la resolvió, cuándo y con qué nota.
- **Cliente de Stripe**: la referencia de la cuenta en Stripe, sin datos personales en sus
  metadatos.
- **Anualidad** (014): gana el enlace a su pago cuando su origen es el pago en línea.
- **Plan** (014): gana el precio de pago único editable y comprobado.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Un corredor verificado llega desde su inicio a la página de pago de Stripe en tres
  pulsaciones como máximo, y antes de salir ve los seis datos de FR-002.
- **SC-002**: Si el cobro ya está confirmado en Stripe, la persona ve «Pago confirmado» con su
  número de socio en menos de 10 segundos desde que vuelve a la web.
- **SC-003**: Diez avisos repetidos del mismo cobro, en serie o a la vez, dejan exactamente un
  pago cobrado, una anualidad y un correo, en el 100 % de las ejecuciones de la prueba.
- **SC-004**: Ninguna variante de manipulación activa una membresía (0 activaciones en todas las
  variantes probadas): retorno con el identificador de otra cuenta o de un pago no cobrado,
  retorno de cancelación, parámetros añadidos, aviso sin firma, con el cuerpo alterado, firmado
  con otro secreto o con una marca de tiempo de más de cinco minutos.
- **SC-005**: Una renovación con anualidad vigente empieza exactamente en el fin de la vigente
  (0 segundos de diferencia), y tras caducar, en el instante de la confirmación.
- **SC-006**: El 100 % de los casos de discrepancia probados (importe, moneda, plan, finalidad,
  titular, pago desconocido, entorno y cuenta no activa) abren una incidencia y no conceden nada.
- **SC-007**: Cada filtro y cada indicador del panel coincide con un recuento independiente de la
  base en todas las combinaciones probadas.
- **SC-008**: Sin configuración de pagos, Mi membresía no muestra ningún error y no se crea
  ningún pago; el alta manual se completa como en la 014.
- **SC-009**: Un pago abandonado se puede continuar o anular en dos pulsaciones desde Mi
  membresía, y anularlo permite empezar otro en el acto.
- **SC-010**: El recorrido completo funciona con Stripe en modo de pruebas: alta, renovación
  anticipada, abandono y anulación, caducidad y aviso repetido, con 0 cargos reales.
- **SC-011**: Ninguna búsqueda en los registros de la aplicación encuentra las claves de Stripe,
  el secreto de los avisos ni datos de tarjeta, y los metadatos enviados a Stripe no contienen
  correo ni nombre.
- **SC-012**: Las pantallas nuevas tienen 0 incumplimientos AA y ningún desbordamiento
  horizontal a 360, 768, 1024 y 1440 px.

## Assumptions

- **Fuente de verdad del precio**: el importe vive en el plan (014) y el precio de pago único,
  en su identificador de Stripe, comprobado al guardarlo (FR-049). No hay precios en variables.
- **Cuotas reales pendientes**: los importes de Base y Colaborador y sus precios de producción los
  fija la asociación. Para la validación en modo de pruebas, el propietario configura precios de
  pruebas; nada de eso se escribe en el repositorio.
- **Confirmación en línea**: los avisos de Stripe se procesan dentro de la petición, en una
  transacción, y se responden como recibidos tras el commit (ficha §13).
- **Caducidad de la operación de Stripe**: la que fija Stripe por defecto. El pago local se da por
  caducado con su aviso o con la revisión de pendientes (FR-036); con P26 la persona no tiene que
  esperar.
- **Espera en «Verificando el pago»**: consultas espaciadas durante un minuto aproximadamente.
- **Solo tarjeta** (P25): sin métodos diferidos, así que un cobro completado está pagado en el
  acto. `fallido` es el pago cuya operación Stripe rechazó crear, o que se quedó sin ella 23 horas
  o más; `procesando`, una operación completada sin cobro, improbable con solo tarjeta.
- **Cliente de Stripe**: se crea uno por cuenta la primera vez que paga, sin correo, nombre ni
  datos personales en sus metadatos. La persona escribe su correo en la página de Stripe.
- **Clave restringida**: se recomienda una clave restringida de Stripe con solo lo que la feature
  usa: escritura de clientes y de sesiones de Checkout, y lectura de precios, pagos y cobros (para
  el recibo). Se documenta en la guía de operación.
- **Tiempo de espera**: cada llamada a Stripe espera como mucho 10 segundos; después se trata
  como «Stripe no responde».
- **Pago en revisión**: la asociación lo resuelve fuera del sistema y lo explica en la nota al
  resolver la incidencia. Si procede conceder la anualidad, la registra como cortesía (importe 0
  y, en el motivo, el número del pago), para no contar dos veces el dinero; si procede devolverlo,
  lo hace en Stripe (la 016 lo reflejará).
- **Una anualidad por delante**: no se puede pagar otra mientras haya una anualidad futura ya
  pagada a continuación de la vigente. Evita cobros dobles por error.
- **Membresía suspendida**: no puede iniciar pagos; si se confirma uno iniciado antes, la
  anualidad se concede y la suspensión sigue en vigor.
- **Reembolsos y disputas**: se tratan en la 016. Aquí los importes reembolsados existen y valen
  0, y el panel nunca ejecuta reembolsos.
- **Correos**: dos plantillas nuevas (confirmación de alta y de renovación) en el registro de la
  013, con envío por la cola existente.
- **Área apagada**: el área entera da 404, también la recepción de avisos. Apagar solo los pagos
  conserva la recepción (FR-048).
- **Moneda**: solo euros.
- **Validación obligatoria**: la feature no se da por terminada sin el recorrido de SC-010 con
  Stripe en modo de pruebas. El propietario facilitará la clave de pruebas, el secreto de los
  avisos y los precios de pruebas en un archivo local fuera de Git, nunca en el chat.
