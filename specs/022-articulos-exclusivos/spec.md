# Feature Specification: Artículos exclusivos

**Feature Branch**: `022-articulos-exclusivos`

**Created**: 2026-12-23

**Status**: Draft

**Input**: User description: "Feature 022 «articulos-exclusivos»: campañas de artículos para socios, pedidos y entrega.
La asociación ofrece a sus socios artículos físicos mediante campañas: una pulsera de regalo, una sudadera de pago, unos
calcetines o cualquier otro. Al publicar una campaña decide qué ofrece, el plazo de solicitud, cómo y dónde se recoge y
las condiciones, y para cada artículo, si es gratuito o de pago y sus variantes opcionales (una talla, un intervalo de
números). El socio ve un catálogo con foto, nombre y «Gratis» o el precio final. En la ficha ve el plazo, la recogida y
las condiciones, y solo elige variante si el artículo tiene opciones. Para un artículo gratuito pulsa «Solicitar gratis»
y la solicitud queda confirmada en Mis pedidos sin tarjeta, recibo ni paso por la pasarela. Para uno de pago pulsa
«Reservar y pagar»: el pedido queda pendiente hasta que se confirma el cobro y entonces aparece como reservado. Repetir
la misma petición no crea otro pedido. Ningún pedido amplía la vigencia de la membresía. El socio sigue regalos y compras
hasta la entrega, también cuando ya no es socio. Al cerrar una campaña, la organización concilia los cobros pendientes y
exporta las unidades confirmadas por artículo y variante, regalos incluidos, en un fichero para el proveedor sin datos
personales. Gestiona el estado de cada pedido y registra las entregas. Detalle:
docs/socios/features/022-articulos-exclusivos.md y docs/socios/BASE_COMUN.md." Con la decisión P42 del propietario: un
socio, una unidad de cada artículo.

Documentos de origen: [ficha de la feature](../../docs/socios/features/022-articulos-exclusivos.md),
[base común del área](../../docs/socios/BASE_COMUN.md), [roadmap del área](../../docs/socios/ROADMAP.md) y las features
[015](../015-pagos-stripe/spec.md) (pagos) y [016](../016-renovacion-automatica/spec.md) (reembolsos y conciliación).
Láminas de referencia (ilustran el recorrido, no el diseño):
[07 · Artículos exclusivos](../../docs/socios/imagen_mockup/07-articulos-exclusivos.png),
[11 · Operaciones](../../docs/socios/imagen_mockup/11-operaciones.png) y
[12 · Editores](../../docs/socios/imagen_mockup/12-editores.png).

## Clarifications

### Session 2026-12-23

Respondidas por el propietario y registradas en `docs/referencia/DISCREPANCIAS.md`:

- Q: ¿Puede el socio anular un pedido? → A: Solo los gratuitos, mientras la campaña siga abierta y en plazo. Uno pagado se
  remite a la organización y se devuelve en Stripe (P39; FR-021, FR-022).
- Q: ¿Se avisa cuando se puede recoger? → A: Sí, con un correo con el lugar y las fechas, además del que confirma el
  pedido (P40; FR-031).
- Q: ¿Qué pasa con el pedido si se devuelve el dinero en Stripe? → A: Con una devolución total, si no se ha entregado, se
  anula solo y deja de contar para el proveedor. Si ya se entregó o es parcial, solo se avisa en el panel (P41; FR-033,
  FR-034).
- Q: ¿Cuántas unidades puede pedir un socio? → A: Una de cada artículo: «no es una tienda esto». Sin cantidades, sin
  máximo configurable, sin carrito y sin tope total (P42; FR-012).

Cerradas con la recomendación de la ficha §13:

- Q: ¿Qué identifica un pedido? → A: Su número interno, sin prefijo inventado (FR-017).
- Q: ¿Puede haber varias campañas abiertas a la vez? → A: Sí (FR-005).
- Q: ¿Cuándo caduca un pedido pendiente de pago? → A: Cuando caduca la página de pago de Stripe (FR-019).

Precisiones de esta sesión, deducidas sin pregunta:

- con una unidad por artículo, la propia pareja socio–artículo impide duplicar: no hace falta una clave de solicitud
  (FR-013);
- quien confirma acepta lo que ha leído: si el precio o las condiciones cambian mientras tanto, se le vuelve a enseñar
  antes de aceptar (FR-011);
- al cerrar no puede quedar nadie pagando: las páginas de pago que sigan abiertas se cierran, y la administración lo sabe
  antes de confirmarlo (FR-025);
- marcar cien pedidos de uno en uno no es viable: el estado se cambia también para todos los de un artículo (FR-030);
- una entrega marcada por error se puede deshacer, con su motivo (FR-029).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Preparar y abrir una campaña (Priority: P1)

Como administrador, creo una campaña con su plazo, su recogida, sus condiciones y sus artículos, y la abro cuando está
lista.

**Why this priority**: sin campaña no hay nada que pedir.

**Independent Test**: crear una campaña en borrador con un artículo gratuito y otro de pago, comprobar que no se ve fuera
del panel y abrirla.

**Acceptance Scenarios**:

1. **Given** el panel, **When** crea una campaña solo con su título, **Then** queda en borrador y ningún socio la ve.
2. **Given** un artículo gratuito, **When** lo guarda, **Then** no se le pide precio; **Given** uno de pago, **When** lo guarda
   sin precio o con uno inferior al mínimo de la pasarela, **Then** se rechaza en ese campo.
3. **Given** una campaña sin plazo, recogida, condiciones o artículos, **When** intenta abrirla, **Then** se le dice todo lo que
   falta y sigue en borrador.
4. **Given** una campaña completa, **When** la abre, **Then** los socios la ven desde la fecha de inicio.
5. **Given** un artículo con pedidos, **When** cambia su nombre, precio, variantes o condiciones, **Then** los pedidos ya hechos
   conservan lo que se aceptó.
6. **Given** un artículo sin pedidos, **When** lo borra, **Then** desaparece; **Given** uno con pedidos, **Then** no se puede borrar,
   pero sí dejar de ofrecer.

---

### User Story 2 - Ver el catálogo (Priority: P1)

Como socio, veo qué artículos hay ahora, cuáles son gratis y cuánto cuestan los demás, y leo las condiciones antes de pedir.

**Why this priority**: es la puerta a todo lo demás.

**Independent Test**: con una campaña abierta, otra en borrador, otra programada y otra vencida, comprobar que solo se ve la
primera.

**Acceptance Scenarios**:

1. **Given** una campaña abierta y en plazo, **When** el socio abre Artículos exclusivos, **Then** ve cada artículo con foto,
   nombre y «Gratis» o su precio final.
2. **Given** un artículo, **When** abre su ficha, **Then** lee descripción, hasta cuándo puede pedirlo, dónde y cuándo se recoge y
   las condiciones completas.
3. **Given** un artículo que ya ha pedido, **When** lo ve en el catálogo o en su ficha, **Then** lee en qué estado está su pedido y no
   se le ofrece pedirlo otra vez.
4. **Given** ninguna campaña en plazo, **When** abre el catálogo, **Then** lo lee con claridad, sin una pantalla en blanco.
5. **Given** una cuenta sin cuota vigente, **When** abre el catálogo o una ficha, **Then** se le explica que es para socios, sin
   decirle qué artículos hay, y puede ir a sus pedidos.

---

### User Story 3 - Solicitar un regalo (Priority: P1)

Como socio, pido un artículo gratuito sin tarjeta ni pasos de pago.

**Why this priority**: es el recorrido más corto y funciona aunque los pagos no estén activos.

**Independent Test**: con los pagos desactivados, solicitar una pulsera sin variantes y verla confirmada en Mis pedidos.

**Acceptance Scenarios**:

1. **Given** un artículo gratuito sin variantes, **When** acepta las condiciones y pulsa «Solicitar gratis», **Then** el pedido queda
   confirmado y reservado, sin pasar por la pasarela.
2. **Given** los pagos en línea desactivados, **When** hace lo mismo, **Then** funciona igual.
3. **Given** un artículo con variantes, **When** no elige ninguna, **Then** se le pide en ese campo.
4. **Given** las condiciones sin aceptar, **When** confirma, **Then** se le pide aceptarlas.
5. **Given** el pedido confirmado, **When** revisa su correo, **Then** tiene la confirmación con el artículo, la variante y la recogida.

---

### User Story 4 - Comprar un artículo (Priority: P1)

Como socio, reservo y pago un artículo en la página segura de Stripe.

**Why this priority**: es lo que permite encargar artículos que la asociación no puede regalar.

**Independent Test**: comprar una sudadera eligiendo talla y comprobar que solo aparece reservada tras el cobro verificado.

**Acceptance Scenarios**:

1. **Given** un artículo de pago con variantes, **When** elige una, acepta las condiciones y pulsa «Reservar y pagar», **Then** ve en
   Stripe el nombre del artículo, su variante y el mismo importe que en la ficha.
2. **Given** la página de pago abierta, **When** aún no ha pagado, **Then** Mis pedidos lo muestra «Pendiente de pago», con
   continuar y anular.
3. **Given** el cobro verificado por el servidor, **When** vuelve a la web, **Then** lee que su pedido está reservado y puede ir a Mis
   pedidos; su cuota no cambia.
4. **Given** la dirección de vuelta abierta sin haber pagado, **When** la carga, **Then** nada se confirma.
5. **Given** la página de pago caducada, **When** vuelve a la ficha dentro del plazo, **Then** puede pedirlo de nuevo.
6. **Given** los pagos desactivados, **When** abre un artículo de pago, **Then** se le dice que ahora no se puede comprar en línea.
7. **Given** la pasarela caída, **When** pulsa «Reservar y pagar», **Then** se le pide reintentar y un segundo intento no duplica nada.

---

### User Story 5 - Una unidad de cada artículo (Priority: P1)

Como asociación, garantizo que cada socio tiene como mucho una unidad de cada artículo, pase lo que pase con la conexión.

**Why this priority**: es la regla del propietario (P42) y evita cobros y encargos duplicados.

**Independent Test**: lanzar dos peticiones a la vez y repetir la misma petición: hay un solo pedido y un solo pago.

**Acceptance Scenarios**:

1. **Given** un pedido ya confirmado, **When** se repite la misma petición, **Then** se responde con ese mismo pedido.
2. **Given** un pedido vivo de una variante, **When** se pide otra variante del mismo artículo, **Then** se rechaza y se explica.
3. **Given** dos pestañas, **When** piden el mismo artículo a la vez, **Then** queda un pedido y, si es de pago, un solo pago.
4. **Given** un pedido anulado, caducado o devuelto, **When** el plazo sigue abierto, **Then** puede volver a pedirlo.
5. **Given** dos artículos distintos, **When** pide los dos, **Then** tiene un pedido de cada uno.

---

### User Story 6 - Cerrar la campaña y encargar (Priority: P1)

Como administrador, cierro la campaña y saco las unidades exactas que hay que encargar, sin datos de nadie.

**Why this priority**: es el objetivo de la campaña para la organización.

**Independent Test**: con regalos, compras, un pago a medias y otro caducado, cerrar y comparar el fichero con lo confirmado.

**Acceptance Scenarios**:

1. **Given** el plazo vencido, **When** un socio intenta pedir, **Then** no puede, aunque la campaña no se haya cerrado todavía.
2. **Given** pagos sin terminar, **When** la administración va a cerrar, **Then** se le dice cuántos hay y que se cerrarán.
3. **Given** un pago hecho cuyo aviso no llegó, **When** cierra, **Then** se comprueba en Stripe y entra en el corte.
4. **Given** la campaña cerrada, **When** exporta, **Then** el fichero lleva las unidades confirmadas por artículo y variante, regalos y
   compras una sola vez, sin nombres, correos ni números de socio.
5. **Given** la pasarela sin responder y pagos pendientes, **When** intenta cerrar, **Then** no se cierra y se le pide reintentar.
6. **Given** una campaña solo de regalos y los pagos desactivados, **When** cierra, **Then** se cierra igual.

---

### User Story 7 - Seguir mis pedidos (Priority: P2)

Como socio, sé en qué punto está cada pedido hasta que lo recojo.

**Why this priority**: evita preguntas a la organización, pero el pedido ya es válido sin esto.

**Independent Test**: avanzar un pedido por cada estado y leerlo en Mis pedidos.

**Acceptance Scenarios**:

1. **Given** un pedido confirmado, **When** abre Mis pedidos, **Then** ve su número, artículo, variante, importe o «Gratis», estado en
   palabras y una línea de progreso con el paso actual.
2. **Given** una campaña que no encarga fabricación, **When** mira el progreso, **Then** no aparece «En producción».
3. **Given** un pedido disponible, **When** lo abre, **Then** ve dónde y cuándo recogerlo, y ha recibido un correo que lo dice.
4. **Given** un regalo en una campaña abierta y en plazo, **When** lo anula y confirma, **Then** queda anulado y deja de contar.
5. **Given** un pedido pagado, **When** quiere anularlo, **Then** lee que debe escribir a la organización.

---

### User Story 8 - Gestionar y entregar (Priority: P2)

Como administrador, muevo los pedidos por su preparación y registro quién ha recogido el suyo.

**Why this priority**: ordena la entrega; una campaña pequeña podría sobrevivir sin ello.

**Independent Test**: marcar todos los pedidos de un artículo como disponibles y entregar uno.

**Acceptance Scenarios**:

1. **Given** un pedido reservado, **When** intenta saltárselo a entregado, **Then** no se le ofrece y el servidor lo rechaza.
2. **Given** un artículo con varios pedidos, **When** los marca todos disponibles a la vez, **Then** cambian solo los que aún no lo
   estaban y cada persona recibe un único correo.
3. **Given** la mesa de recogida, **When** busca a un socio por nombre o número, **Then** ve sus pedidos y si ya los recogió.
4. **Given** una entrega marcada por error, **When** la deshace con un motivo, **Then** vuelve a «Disponible para recogida».
5. **Given** dos personas del panel con el mismo pedido abierto, **When** las dos lo cambian, **Then** la segunda ve el conflicto.
6. **Given** cualquier cambio, **When** se consulta el pedido, **Then** consta quién lo hizo y cuándo.

---

### User Story 9 - Consultar mis pedidos sin ser socio (Priority: P2)

Como antiguo socio, sigo viendo lo que pedí, también lo que me falta por recoger.

**Why this priority**: lo pagado o reservado sigue siendo suyo.

**Independent Test**: caducar la cuota de una persona con pedidos y abrir Mis pedidos.

**Acceptance Scenarios**:

1. **Given** una cuota caducada, **When** abre Mis pedidos, **Then** ve todos los suyos, con su estado.
2. **Given** esa cuenta, **When** intenta pedir un artículo, **Then** no puede y se le explica.
3. **Given** un pedido de otra persona, **When** intenta anularlo por su dirección, **Then** responde como si no existiera.

---

### User Story 10 - Resolver un cobro fuera de tiempo (Priority: P3)

Como administrador, decido qué hacer con un cobro que llega tarde, sin que el encargo cambie en silencio.

**Why this priority**: es raro, pero hay dinero de por medio.

**Independent Test**: confirmar en Stripe un pago de un pedido ya anulado, con la campaña abierta y con la campaña cerrada.

**Acceptance Scenarios**:

1. **Given** un pedido caducado y su campaña todavía abierta, **When** llega su cobro, **Then** el pedido se confirma y se avisa en el
   panel.
2. **Given** la campaña cerrada, **When** llega ese cobro, **Then** el pedido no se confirma solo: el dinero consta, se abre una
   incidencia y el socio lee que se está revisando.
3. **Given** ese caso, **When** la administración lo admite con un motivo, **Then** el pedido se confirma como ajuste posterior: el
   corte no cambia y el fichero enseña los dos.
4. **Given** ese caso, **When** se devuelve el dinero en Stripe, **Then** el pedido queda anulado.
5. **Given** un cobro en revisión, **When** se intenta cerrar la campaña, **Then** se pide resolverlo antes.

### Edge Cases

- **Límite del plazo**: en el instante de inicio ya se puede pedir y en el de fin ya no.
- **Pago empezado en plazo y terminado después**: vale, mientras la página de pago siga abierta y la campaña no se haya cerrado.
- **La cuota caduca entre reservar y pagar**: el pedido vale; se comprobó al reservarlo.
- **Cuenta suspendida o dada de baja cuando llega el cobro**: el dinero consta, el pedido no se confirma y se abre una incidencia.
- **Dos pedidos cobrados del mismo artículo** (uno caducado que se cobra tarde y otro posterior): solo cuenta uno; el otro
  cobro queda en revisión para devolverlo.
- **La administración cambia el precio con la ficha abierta**: el socio lo ve antes de aceptar; nunca se le cobra un importe que
  no ha visto.
- **La administración cambia un artículo de pago a gratuito, o al revés**, con pedidos hechos: esos pedidos no cambian.
- **La administración adelanta o alarga el plazo**: vale desde ese momento. Una campaña cerrada no se vuelve a abrir.
- **Se cierra antes del fin del plazo**: se puede, con su aviso.
- **Una variante que deja de ofrecerse**: los pedidos que la tenían siguen contando con ella en el encargo.
- **Devolución que después falla en Stripe**: el pedido anulado no revive solo; queda en revisión.
- **Disputa del cobro**: solo abre una incidencia. El pedido no cambia.
- **Baja de la cuenta**: sus regalos sin entregar de campañas aún sin cerrar se anulan; lo pagado y lo ya encargado se
  conserva, sin su nombre.
- **Una campaña sin ningún pedido**: se puede cerrar; el fichero sale solo con su cabecera.
- **Nombre de artículo o variante que empieza por «=», «+», «-» o «@»**: el fichero no ejecuta fórmulas.
- **Sesión caducada al confirmar**: vuelve a la misma ficha tras entrar.
- **Área apagada**: ninguna ruta nueva responde y la web no cambia. Los avisos de Stripe responden 404, como desde la 015: Stripe los
  repite y la conciliación recupera lo que falte, así que ningún cobro se pierde.

## Requirements *(mandatory)*

### Functional Requirements

**Campañas y artículos**

- **FR-001**: La administración MUST poder crear, editar, abrir y cerrar campañas. Una campaña MUST tener título, descripción,
  inicio y fin del plazo, lugar y modo de recogida, fechas de recogida, condiciones y si encarga fabricación.
- **FR-002**: Una campaña nueva MUST quedar en borrador, donde solo el título es obligatorio, y MUST no verse fuera del panel.
  Solo un borrador MUST poder borrarse.
- **FR-003**: Abrirla MUST exigir todos los datos de FR-001, un fin posterior al inicio y a ese momento, y al menos un artículo
  que se ofrezca. Si algo falta MUST decirse todo de una vez. Una campaña abierta MUST no poder quedarse sin esos datos.
- **FR-004**: Cada artículo MUST tener nombre, foto, descripción opcional, modalidad (gratuito o de pago), precio, variantes
  opcionales en orden, posición y si se ofrece. El precio MUST ser cero si es gratuito y, si es de pago, de 0,50 € a 9.999,99 €.
- **FR-005**: MUST poder haber varias campañas abiertas a la vez, cada una con artículos gratuitos y de pago.
- **FR-006**: Cambiar un artículo o una campaña MUST no cambiar los pedidos ya hechos. Un artículo con pedidos MUST no poder
  borrarse, pero sí dejar de ofrecerse. En una campaña cerrada solo MUST poder cambiarse la recogida.

**Catálogo**

- **FR-007**: El catálogo y las fichas MUST verlos solo los socios vigentes, comprobado en cada petición. A los demás MUST
  explicárseles sin decir qué artículos hay, con el camino a Mi membresía y a Mis pedidos; la respuesta MUST ser la misma exista o no
  el artículo.
- **FR-008**: MUST mostrar solo los artículos que se ofrecen de campañas abiertas y en plazo, con foto, nombre y «Gratis» o el
  precio final, y el estado de mi pedido si lo hay. Lo que no se ofrece MUST responder como si no existiera.
- **FR-009**: La ficha MUST mostrar descripción, plazo, recogida, fechas de recogida y condiciones completas, y pedir variante solo si
  el artículo las tiene.

**Pedido**

- **FR-010**: Pedir MUST exigir correo verificado, cuota vigente, campaña abierta y en plazo, artículo que se ofrezca, variante
  válida y condiciones aceptadas, todo comprobado en el servidor en ese momento.
- **FR-011**: El precio, la modalidad y la persona MUST decidirlos el servidor. Si el artículo o las condiciones han cambiado desde
  que se leyeron, MUST rechazarse sin crear nada y enseñarse lo nuevo.
- **FR-012**: Un socio MUST tener como mucho un pedido vivo (pendiente de pago o confirmado, también si ya se entregó) de cada
  artículo. MUST garantizarse también con peticiones simultáneas.
- **FR-013**: Repetir la petición de un pedido vivo con la misma variante MUST devolver ese pedido y, si está pendiente de pago, su
  página de pago. Con otra variante MUST rechazarse con su explicación.
- **FR-014**: Cada pedido MUST guardar copia del nombre del artículo, la variante, la modalidad, el precio y las condiciones
  aceptadas.
- **FR-015**: Un pedido gratuito MUST quedar confirmado en la misma operación, sin pago, sin pasarela y también con los pagos
  desactivados.
- **FR-016**: Un pedido de pago MUST quedar pendiente y confirmarse solo cuando el servidor verifica el cobro, una sola vez. Ni la
  dirección de vuelta ni nada que envíe el navegador MUST confirmarlo. Si el importe, la moneda o la persona no son los del pedido, MUST
  quedar en revisión.
- **FR-017**: Cada pedido MUST identificarse por su número. Un pedido ajeno MUST responder como si no existiera.
- **FR-018**: Ningún pedido MUST conceder, ampliar ni cambiar una membresía, ni contar como cuota en ningún aviso, filtro o
  resumen.
- **FR-019**: Si el pago caduca, se anula o no se puede iniciar, el pedido MUST quedar caducado o anulado y dejar de ocupar la
  unidad del socio.
- **FR-020**: Los pedidos y las anulaciones MUST tener un límite conjunto de 20 por cuenta y hora.

**Anular**

- **FR-021**: El socio MUST poder anular un pedido gratuito no entregado mientras la campaña siga abierta y en plazo, con
  confirmación.
- **FR-022**: Un pedido pagado MUST no poder anularse desde la web: MUST remitirse a la organización. Uno pendiente de pago MUST
  anularse cerrando antes su página de pago, como los demás pagos.
- **FR-023**: La administración MUST poder anular con un motivo, en cualquier momento, un pedido gratuito no entregado y uno sin
  confirmar cuyo cobro esté en revisión. Anularlo MUST no devolver dinero, y MUST decirse.

**Cierre y encargo**

- **FR-024**: Desde el fin del plazo MUST no admitirse pedidos nuevos, sin esperar a ningún proceso ni al cierre.
- **FR-025**: Cerrar MUST pedir confirmación diciendo cuántos pagos hay sin terminar; MUST comprobar cada uno en Stripe, dar por
  bueno el cobrado y cerrar la página de los demás. Si alguno no se puede comprobar, o hay un cobro en revisión, MUST no
  cerrarse. Sin pagos pendientes MUST poder cerrarse sin la pasarela.
- **FR-026**: El corte MUST quedar fijado al cerrar: qué pedidos entran en el encargo. Lo que cambie después MUST constar aparte,
  como ajuste.
- **FR-027**: Con la campaña cerrada, MUST poder exportarse un fichero con cada artículo y variante, sus unidades en el corte, los
  ajustes posteriores y el total. MUST no llevar datos personales, MUST no ejecutar fórmulas y MUST quedar en la auditoría.
- **FR-028**: El panel MUST mostrar en cualquier momento las unidades confirmadas por artículo y variante.

**Preparación y entrega**

- **FR-029**: Un pedido confirmado MUST avanzar solo de reservado a en producción (si la campaña encarga fabricación), a
  disponible para recogida y a entregado; sin fabricación o con el artículo ya hecho, de reservado a disponible. La
  entrega MUST poder deshacerse con un motivo. Cada cambio MUST guardar quién y cuándo.
- **FR-030**: El panel MUST poder cambiar un pedido o pasar a la vez, a en producción o a disponible, todos los de una campaña o de un
  artículo para los que ese paso sea válido. La entrega MUST registrarse siempre de uno en uno.
- **FR-031**: MUST enviarse un correo al confirmarse un pedido y otro al quedar disponible, con el lugar y las fechas. Como mucho
  uno de cada por pedido.
- **FR-032**: El panel MUST listar los pedidos en páginas, con filtros por campaña, artículo y estado, y búsqueda por nombre, correo,
  número de socio o número de pedido.

**Cobros, devoluciones y ajustes**

- **FR-033**: Con una devolución total en Stripe, un pedido no entregado MUST anularse solo, dejar de contar para el proveedor y
  constar en una incidencia.
- **FR-034**: Con una devolución parcial, una disputa o un pedido ya entregado, el pedido MUST no cambiar y MUST abrirse una
  incidencia.
- **FR-035**: Un cobro de un pedido caducado o anulado MUST registrarse siempre y abrir una incidencia. El pedido MUST confirmarse solo
  si la campaña no está cerrada, la cuenta está activa y no hay otro pedido vivo del mismo artículo; si no, MUST quedar en
  revisión.
- **FR-036**: La administración MUST poder admitir un pedido con el cobro en revisión, con un motivo. Con la campaña cerrada MUST
  constar como ajuste.
- **FR-037**: La revisión de pagos pendientes, la conciliación y la resincronización de un socio MUST incluir los pagos de pedidos.

**Consulta**

- **FR-038**: Mis pedidos MUST mostrar todos los de la cuenta, del más reciente al más antiguo y en páginas, también sin cuota
  vigente, con el progreso y, si procede, continuar o anular el pago, el recibo y la recogida.
- **FR-039**: Mis pagos MUST llamar a cada compra por su artículo. La página de resultado de un pago MUST hablar del pedido, no de la
  cuota, y llevar a Mis pedidos.
- **FR-040**: El panel MUST mostrar las ventas de artículos separadas de las cuotas, en el resumen y en el filtro de pagos.

**Transversales**

- **FR-041**: Las rutas del corredor MUST exigir su sesión y las del panel, la suya; las escrituras, además, CSRF y Origin. Con el área
  apagada MUST responder 404.
- **FR-042**: Las respuestas públicas de la web MUST no contener campañas, artículos ni pedidos. Las fotos son imágenes públicas desde
  que se suben, como las demás de la web.
- **FR-043**: A Stripe MUST enviarse solo el nombre del artículo, su variante, el importe e identificadores internos: ni nombres ni
  correos.
- **FR-044**: Una edición con datos anticuados MUST rechazarse sin cambiar nada. Abrir, cerrar, exportar, anular, admitir, entregar y
  editar MUST quedar en la auditoría.
- **FR-045**: El entorno MUST arrancar sin campañas: MUST no sembrarse ninguna, ni inventarse artículos, precios, plazos o condiciones.
- **FR-046**: La baja de una cuenta MUST conservar sus pedidos sin su nombre, MUST anular sus regalos no entregados de campañas sin
  cerrar y MUST cerrar sus páginas de pago abiertas.
- **FR-047**: Las pantallas nuevas o ampliadas MUST resolver vacío, carga, error con Reintentar, sesión caducada y acceso denegado;
  funcionar con teclado; cumplir AA; no desbordar a 360, 768, 1024 y 1440 px; y usar ortografía española correcta. Las
  pantallas aprobadas MUST quedar igual salvo en lo previsto.

### Key Entities

- **Campaña**: qué se ofrece, desde y hasta cuándo, dónde se recoge y con qué condiciones. En borrador, abierta o cerrada.
- **Artículo**: algo físico de una campaña, gratuito o de pago, con sus variantes si las tiene.
- **Pedido**: una unidad de un artículo para una persona, con copia de lo aceptado. Tiene un estado económico (pendiente de pago,
  confirmado, caducado o anulado) y, si está confirmado, uno de preparación (reservado, en producción, disponible o entregado).
- **Corte**: los pedidos que entran en el encargo al cerrar. Los ajustes son lo que cambia después.
- **Pago** (015): gana la finalidad «pedido de artículo». Un pago, un pedido.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Un socio solicita un regalo desde un móvil de 360 px en menos de 30 segundos desde que abre el catálogo.
- **SC-002**: Un socio llega a la página de pago de un artículo con variante en menos de 45 segundos desde que abre el catálogo.
- **SC-003**: Con 20 peticiones simultáneas del mismo socio para el mismo artículo queda exactamente un pedido y, si es de pago, un
  solo pago.
- **SC-004**: En el 100 % de los casos probados (regalos, compras, pagos caducados, anulados, devueltos y tardíos), el fichero
  coincide con los pedidos confirmados, contados una vez.
- **SC-005**: El fichero, la página de Stripe y los registros no contienen ningún nombre, correo ni número de socio.
- **SC-006**: En todas las combinaciones de persona (sin sesión, sin verificar, cuenta sin cuota, antiguo socio, suspendido, socio) y
  situación de la campaña, solo se ve y se pide lo permitido.
- **SC-007**: La vigencia de la membresía es idéntica antes y después de cualquier pedido.
- **SC-008**: Con 20 campañas, 100 artículos y 5.000 pedidos, el catálogo, Mis pedidos, el listado del panel y el cierre sin pagos
  pendientes responden en menos de un segundo.
- **SC-009**: La administración marca 100 pedidos como disponibles con una sola acción y sale un correo por persona y pedido.
- **SC-010**: Las respuestas públicas de la web son idénticas antes y después de crear campañas y pedidos.
- **SC-011**: Las pantallas nuevas o ampliadas tienen 0 incumplimientos AA y ningún desbordamiento horizontal. En las aprobadas, las
  capturas de antes y después solo cambian en lo previsto.

## Assumptions

- **Pendiente de la asociación, por campaña**: artículos, fotos, precios, variantes, plazos, recogida y condiciones, incluidas las de
  devolución de las compras. Son datos de operación y no bloquean el desarrollo.
- **Textos legales**: las condiciones las escribe la asociación. La web no propone ninguno.
- **Precio final**: el que se escribe es el que se paga, impuestos incluidos.
- **Entrega**: solo por recogida. Sin envíos, portes ni direcciones.
- **Reserva, no almacén**: no hay existencias ni tope de unidades. Si algo se agota, se deja de ofrecer.
- **Fotos**: se suben como las demás imágenes de la web, desde el panel.
- **Lámina 07**: los pasos y precios que dibuja son de muestra. Los pasos reales son los de FR-029.
- **Fuera de alcance**: carrito, cantidades, cupones, envíos, existencias, cambiar la talla de un pedido, hacer devoluciones desde el
  panel y exportar listados con nombres.
- **Volumen**: unas pocas campañas al año, decenas de artículos y cientos de pedidos.
