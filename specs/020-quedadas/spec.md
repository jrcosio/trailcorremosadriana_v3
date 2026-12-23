# Feature Specification: Quedadas: entrenamientos, inscripción y archivos privados

**Feature Branch**: `020-quedadas`

**Created**: 2026-12-22

**Status**: Draft

**Input**: User description: "Feature 020 «quedadas»: entrenamientos y quedadas de socios, con archivos
privados. Los socios del Área Peñasagra consultan una agenda de quedadas ordenada por próxima salida. Cada
ficha muestra fecha y hora peninsular, punto de encuentro, responsable, recorrido, distancia y desnivel
aproximados, dificultad, ritmo, recomendaciones, inscritos, aforo y, si existe, un track GPX descargable. Con
«Me apunto» el socio confirma una plaza si queda aforo; ante dos peticiones simultáneas, la última plaza es de
una sola persona. «Cancelar mi plaza» la libera. Si el plazo terminó, el grupo está completo o la quedada se
canceló, la ficha lo explica. Un antiguo socio conserva la posibilidad de cancelar su plaza. Un organizador es
un corredor designado expresamente por la administración, con independencia de la cuota. Crea y edita quedadas
desde el móvil, consulta el listado operativo de las suyas y puede cancelarlas indicando el motivo; la
cancelación conserva el listado y retira el alta. El resto de socios ve el recuento de inscritos y solo los
nombres de quienes han dado su consentimiento para figurar en listados. Las actividades son para socios por
defecto; ampliar la audiencia es una decisión explícita. La administración gestiona quedadas, inscritos y
designaciones desde el panel. Los tracks y demás archivos reservados son privados: solo se descargan con una
sesión que tenga permiso sobre la quedada, el enlace copiado en otra sesión no sirve y nunca se sirven por el
canal público de imágenes de la web. Calendario personal y avisos generales de cambios quedan como
ampliaciones posteriores. Detalle: docs/socios/features/020-quedadas.md y docs/socios/BASE_COMUN.md."

Documentos de origen: [ficha de la feature](../../docs/socios/features/020-quedadas.md),
[base común del área](../../docs/socios/BASE_COMUN.md), [roadmap del área](../../docs/socios/ROADMAP.md) y la
[feature 014](../014-membresia-carnet/spec.md) (quién es socio vigente). Láminas de referencia (ilustran el
recorrido, no el diseño): [06 · Quedadas](../../docs/socios/imagen_mockup/06-quedadas.png) y
[11 · Operaciones](../../docs/socios/imagen_mockup/11-operaciones.png) («Participantes»).

## Clarifications

### Session 2026-12-22

Las seis decisiones del apartado 13 de la ficha se cierran con su recomendación. El propietario no las ha
respondido una a una, así que no se registran como P#: puede cambiar cualquiera sin rehacer el resto.

- Q: ¿Se avisa por correo a los inscritos cuando se cancela una quedada? → A: Sí, un correo con el motivo a
  cada inscrito. Los cambios en una quedada que sigue en pie no se notifican (FR-034, FR-024).
- Q: ¿Lleva foto cada quedada? → A: No en esta feature (Assumptions).
- Q: ¿Ve el organizador el teléfono de los inscritos? → A: No; solo nombre y apellidos, estado y fecha
  (FR-030).
- Q: ¿Hasta cuándo se puede cancelar la plaza? → A: Hasta la hora de salida (FR-017).
- Q: ¿Hay quedadas en borrador? → A: No. Se publican al guardarlas y se corrigen editándolas (FR-020).
- Q: ¿Puede apuntarse a una quedada ajena un organizador que no es socio? → A: No. Apuntarse exige siempre
  ser socio vigente (FR-012).

Precisiones de esta sesión, deducidas sin pregunta:

- **ampliar la audiencia a cuentas** abre la agenda, la ficha, los nombres con consentimiento y el track a
  cualquier cuenta con el correo verificado, pero **no el alta**: la ficha de la feature reserva «Me apunto» a
  los socios. A quien no lo es se le explica y se le ofrece Mi membresía (FR-007, FR-012);
- los nombres con consentimiento se muestran como «Javier L.», nombre e inicial del primer apellido, igual que
  en la lámina 06 y en el verificador del carnet (decisión P24) (FR-029);
- el módulo no necesita un interruptor propio: sin organizadores designados no hay quedadas, y quién lo será
  lo decide la asociación (Assumptions);
- el antiguo socio con plaza sigue viendo esa ficha para poder cancelarla, sin nombres ni track (FR-008);
- la administración puede liberar la plaza de un inscrito: sin eso, una cuenta suspendida ocuparía su plaza sin
  remedio (FR-037);
- una quedada cancelada no se reabre: se crea otra. Así nadie que haya recibido el aviso de cancelación queda
  apuntado sin saberlo (FR-033).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Designar organizadores (Priority: P1)

Como administrador, designo a un corredor como organizador y puedo revocarlo.

**Why this priority**: sin organizadores no hay quedadas creadas por corredores. La asociación decide aquí quién
puede convocar.

**Independent Test**: designar a una cuenta que no es socia y comprobar que puede crear quedadas; revocarla y
comprobar que ya no puede; mirar quién y cuándo hizo cada cosa.

**Acceptance Scenarios**:

1. **Given** una cuenta activa con el correo verificado, sea o no socia, **When** el administrador la busca y la
   designa, **Then** consta como organizadora con fecha y autor, y la persona ve «Organizar quedada».
2. **Given** una organizadora, **When** se revoca con motivo, **Then** deja de poder crear y gestionar desde ese
   momento, y la designación anterior se conserva con quién la revocó, cuándo y por qué.
3. **Given** una organizadora con quedadas publicadas, **When** se revoca, **Then** sus quedadas y sus inscritos
   siguen como estaban y se gestionan desde el panel.
4. **Given** una cuenta ya designada, **When** se intenta designar otra vez, **Then** se avisa y no se duplica.
5. **Given** una cuenta sin verificar, suspendida o dada de baja, **When** se intenta designar, **Then** no se
   puede y se explica.
6. **Given** una revocación, **When** se vuelve a designar a la misma persona, **Then** recupera la gestión de
   las quedadas que creó.

---

### User Story 2 - Crear una quedada desde el móvil (Priority: P1)

Como organizador, creo una quedada con todos sus datos y, si quiero, un track GPX.

**Why this priority**: es el contenido de la agenda.

**Independent Test**: con un móvil de 360 px, crear una quedada con todos los campos y un GPX y verla en la
agenda.

**Acceptance Scenarios**:

1. **Given** un organizador en un móvil de 360 px, **When** completa el formulario y guarda, **Then** no ha
   necesitado desplazarse en horizontal y la quedada aparece en la agenda con sus datos.
2. **Given** el formulario, **When** deja vacío un dato obligatorio o escribe uno imposible, **Then** se le
   dice en ese campo y no pierde lo escrito.
3. **Given** una fecha pasada, **When** guarda, **Then** no se crea y se le dice que la salida debe ser
   posterior a este momento.
4. **Given** que no indica límite de inscripción, **When** guarda, **Then** se admiten altas hasta la hora de
   salida.
5. **Given** un archivo que no es un GPX válido o supera el tamaño máximo, **When** lo elige, **Then** se
   rechaza con su motivo y puede guardar sin él.
6. **Given** la audiencia, **When** no la toca, **Then** la quedada es solo para socios; ampliarla exige
   elegirlo expresamente.
7. **Given** una persona sin designación vigente, **When** abre la dirección del formulario, **Then** se le
   explica que no puede organizar y no ve el formulario.

---

### User Story 3 - Consultar la agenda y la ficha (Priority: P1)

Como socio, veo las próximas quedadas en orden y abro la ficha de cada una.

**Why this priority**: es la puerta de entrada de los socios.

**Independent Test**: con quedadas pasadas, próximas y canceladas, comprobar qué sale en «Próximas», en qué orden
y qué muestra cada ficha.

**Acceptance Scenarios**:

1. **Given** varias quedadas, **When** el socio abre la agenda, **Then** ve las próximas de la más cercana a la
   más lejana, con fecha, título, distancia, desnivel y lugar.
2. **Given** una quedada cuya hora de salida ha llegado, **When** consulta «Próximas», **Then** ya no está; la
   encuentra en «Pasadas», donde la más reciente va primero.
3. **Given** una ficha, **When** la abre, **Then** ve fecha y hora peninsular, punto de encuentro, responsable,
   recorrido, distancia y desnivel aproximados, dificultad, ritmo, recomendaciones, inscritos y aforo.
4. **Given** una quedada sin aforo, **When** mira las plazas, **Then** lee que no hay límite.
5. **Given** ninguna quedada próxima, **When** abre la agenda, **Then** lo lee con claridad, sin una pantalla en
   blanco.
6. **Given** una cuenta que no es socia, **When** abre la agenda, **Then** ve qué habilita la cuota y solo las
   quedadas abiertas a cuentas.
7. **Given** una quedada solo para socios, **When** la abre por su dirección alguien que no lo es, **Then** para
   esa persona no existe.

---

### User Story 4 - Apuntarse y cancelar la plaza (Priority: P1)

Como socio, confirmo mi plaza con un toque y la libero si no puedo ir.

**Why this priority**: es la acción principal. Con aforo limitado, el recuento tiene que ser de fiar.

**Independent Test**: lanzar a la vez dos altas de cuentas distintas para la última plaza y comprobar que solo
una la consigue; cancelar y comprobar que la plaza vuelve a estar libre.

**Acceptance Scenarios**:

1. **Given** una quedada con plazas, **When** el socio pulsa «Me apunto», **Then** ve confirmada su plaza y el
   recuento actualizado.
2. **Given** una sola plaza libre, **When** dos socios pulsan a la vez, **Then** uno la consigue y el otro lee
   que está completa; el recuento nunca supera el aforo.
3. **Given** un socio apuntado, **When** pulsa «Cancelar mi plaza» y lo confirma, **Then** la plaza queda libre
   y otra persona puede ocuparla.
4. **Given** un socio apuntado, **When** la orden de apuntarse llega otra vez, **Then** sigue con una sola plaza
   y sin error. Lo mismo al cancelar dos veces.
5. **Given** un límite a las 20:00:00, **When** el socio se apunta un instante antes, **Then** se le admite;
   **When** lo hace a las 20:00:00 en punto, **Then** no.
6. **Given** el plazo cerrado y la quedada sin salir, **When** un inscrito cancela, **Then** se le admite; a
   partir de la hora de salida, no.
7. **Given** un antiguo socio con plaza, **When** abre la ficha, **Then** puede cancelarla; si la cancela, no
   puede volver a apuntarse sin renovar.
8. **Given** una cuenta que no es socia en una quedada abierta a cuentas, **When** mira la ficha, **Then** lee
   que para apuntarse hace falta ser socio, con el enlace a Mi membresía.

---

### User Story 5 - Descargar el track con permiso (Priority: P1)

Como socio, descargo el GPX de la quedada; nadie sin permiso puede hacerlo.

**Why this priority**: hasta ahora todo lo que se sube a la web es público. Este módulo estrena los archivos
reservados que también usarán las rutas y los documentos de la asociación.

**Independent Test**: descargar el track como socio; repetir la misma dirección sin sesión, con otra cuenta sin
permiso y por el canal público de imágenes.

**Acceptance Scenarios**:

1. **Given** una quedada con track, **When** un socio pulsa «Descargar GPX», **Then** recibe el mismo archivo que
   subió el organizador.
2. **Given** la dirección del track, **When** la abre alguien sin sesión o sin permiso sobre la quedada,
   **Then** no se descarga y no se revela que exista.
3. **Given** el canal público de imágenes, **When** se prueba con el identificador interno del archivo, **Then**
   no existe.
4. **Given** una quedada que se cancela, **When** un socio pide el track, **Then** ya no se entrega.
5. **Given** un socio cuya cuota caduca, **When** repite la descarga, **Then** ya no se entrega.
6. **Given** una copia de seguridad, **When** se restaura, **Then** los tracks vuelven con ella.

---

### User Story 6 - Listado operativo y cancelación (Priority: P2)

Como organizador, consulto quién viene a mi quedada y la cancelo si hace falta, diciendo por qué.

**Why this priority**: es lo que necesita para salir al monte con el grupo. La quedada ya funciona sin ello.

**Independent Test**: abrir el listado de una quedada propia con inscritos y plazas canceladas; cancelarla con
motivo y comprobar la ficha, el listado y los correos.

**Acceptance Scenarios**:

1. **Given** una quedada propia, **When** abre el listado, **Then** ve el nombre y los apellidos de cada
   persona, si su plaza está confirmada o cancelada y la fecha en que se apuntó, aunque no hayan consentido
   figurar en listados.
2. **Given** una quedada de otro organizador, **When** intenta ver su listado, editarla o cancelarla, **Then**
   para él no existe esa opción ni esa dirección.
3. **Given** una quedada propia, **When** la cancela sin motivo, **Then** no se cancela y se le pide.
4. **Given** una quedada propia, **When** la cancela con motivo, **Then** la ficha lo muestra, desaparece «Me
   apunto» y el listado se conserva.
5. **Given** esa cancelación, **When** se confirma, **Then** cada inscrito con plaza recibe un solo correo con
   la quedada, su fecha y el motivo.
6. **Given** una quedada cancelada o que ya ha salido, **When** el organizador la abre, **Then** consulta el
   listado, pero no puede editarla ni cancelarla.

---

### User Story 7 - Ver quién va, respetando el consentimiento (Priority: P2)

Como socio, veo cuántos somos y el nombre de quienes han aceptado figurar.

**Why this priority**: anima a apuntarse, pero la privacidad manda.

**Independent Test**: con inscritos que han consentido y otros que no, comparar el recuento con los nombres.

**Acceptance Scenarios**:

1. **Given** tres inscritos y uno sin consentimiento, **When** un socio mira la ficha, **Then** el recuento es
   3, ve dos nombres abreviados y «1 persona más».
2. **Given** alguien que retira su consentimiento, **When** se vuelve a consultar, **Then** su nombre ya no
   está y el recuento no cambia.
3. **Given** cualquier socio, **When** inspecciona lo que recibe su navegador, **Then** no hay apellidos
   completos, correos ni teléfonos de los demás, ni un indicio de quién no ha consentido.

---

### User Story 8 - Entender por qué no puedo apuntarme (Priority: P2)

Como socio, si no puedo apuntarme, la ficha me dice por qué.

**Why this priority**: evita llamadas y frustración. El alta ya está protegida sin esto.

**Independent Test**: preparar una quedada completa, otra con el plazo cerrado, otra cancelada y otra pasada, y
leer cada ficha.

**Acceptance Scenarios**:

1. **Given** una quedada completa, **When** abre la ficha, **Then** lee que está completa y no hay «Me apunto».
2. **Given** el plazo terminado, **When** abre la ficha, **Then** lee cuándo terminó.
3. **Given** una quedada cancelada, **When** abre la ficha, **Then** lee que se canceló y el motivo; en la agenda
   aparece como cancelada hasta su fecha.
4. **Given** una quedada que ya salió, **When** abre la ficha, **Then** lee que ya se ha realizado.
5. **Given** que se completó mientras leía, **When** pulsa «Me apunto», **Then** se le explica y la ficha pasa a
   mostrar la situación actual.

---

### User Story 9 - Editar una quedada (Priority: P2)

Como organizador, corrijo los datos de mi quedada sin romper las plazas confirmadas.

**Why this priority**: los planes de monte cambian. Sin ella habría que cancelar y crear otra.

**Independent Test**: editar cada dato de una quedada con inscritos e intentar dejar el aforo por debajo.

**Acceptance Scenarios**:

1. **Given** una quedada propia, **When** cambia sus datos y guarda, **Then** la ficha muestra los nuevos y las
   plazas confirmadas se conservan.
2. **Given** cinco inscritos, **When** baja el aforo a cuatro, **Then** no se guarda y se le dice cuántos hay;
   con cinco, sí.
3. **Given** un cambio de aforo y un alta a la vez, **When** ambos llegan, **Then** el recuento nunca supera el
   aforo que quede.
4. **Given** dos personas editando la misma quedada, **When** guarda la segunda con datos anticuados, **Then**
   recibe un aviso de conflicto y no se pisa nada.
5. **Given** una quedada con inscritos, **When** la edita, **Then** se le recuerda que los cambios no se avisan
   y que, si cambian mucho el plan, cancelar sí avisa a todos.
6. **Given** una quedada con track, **When** lo sustituye o lo quita, **Then** el anterior deja de poder
   descargarse al guardar y se borra.

---

### User Story 10 - Gestionar las quedadas desde el panel (Priority: P3)

Como administrador, gestiono cualquier quedada y sus inscritos.

**Why this priority**: es la red de seguridad cuando falta el organizador. El módulo funciona sin ella en el día a
día.

**Independent Test**: desde el panel, crear una quedada, editar y cancelar una de un organizador revocado, ver
sus participantes y liberar una plaza.

**Acceptance Scenarios**:

1. **Given** el panel, **When** abre Quedadas, **Then** ve todas, con fecha, responsable, inscritos, aforo y
   estado, y puede buscarlas y filtrarlas.
2. **Given** cualquier quedada próxima, **When** la edita o la cancela, **Then** rigen las mismas reglas que para
   su organizador.
3. **Given** una quedada, **When** abre sus participantes, **Then** ve el mismo listado operativo que su
   organizador.
4. **Given** un inscrito, **When** libera su plaza con motivo, **Then** el recuento baja y queda constancia de
   quién lo hizo.
5. **Given** una sesión de corredor, aunque sea de un organizador, **When** prueba las direcciones del panel,
   **Then** no entra; y al revés.
6. **Given** quedadas próximas cuyo organizador ya no lo es, **When** abre el resumen del área, **Then** ve
   cuántas son y llega a ellas.

---

### Edge Cases

- **Cambio de hora**: la salida se escribe y se lee siempre en hora peninsular. Una quedada del domingo del
  cambio conserva la hora escrita.
- **Límite de inscripción posterior a la salida**: no se admite.
- **Adelantar la salida por debajo del límite**: hay que ajustar también el límite; se dice en su campo.
- **Aforo quitado o ampliado**: una quedada completa vuelve a admitir altas mientras esté en plazo.
- **Cuota que caduca con una plaza confirmada**: la plaza se conserva y cuenta; la persona puede cancelarla.
- **Membresía suspendida**: como un antiguo socio: ve la ficha donde tiene plaza y puede cancelarla.
- **Cuenta suspendida**: no entra en el área. Su plaza se conserva hasta que la administración la libere.
- **Organizador con la cuenta suspendida**: sus quedadas se gestionan desde el panel mientras tanto.
- **Baja de una cuenta con plazas**: sus plazas en quedadas próximas quedan libres; en las pasadas y canceladas
  cuenta, sin nombre.
- **Baja de un organizador**: su designación termina, sus quedadas próximas siguen en pie y se gestionan desde el
  panel, y su nombre desaparece como responsable.
- **Baja o revocación a la vez que otra operación**: o llega antes y la otra ya no se admite, o llega después y
  deshace lo que toca. Nunca queda una plaza confirmada en una quedada próxima de una cuenta dada de baja.
- **Organizador que no es socio**: ve las quedadas que organiza y las abiertas a cuentas; no puede apuntarse a
  ninguna, tampoco a las suyas. No cuenta como inscrito.
- **Organizador que sí es socio**: puede apuntarse a la suya; entonces ocupa plaza.
- **Reducir la audiencia** de cuentas a socios: los inscritos son siempre socios, así que nadie pierde plaza.
- **Volver a apuntarse** después de cancelar: es la misma inscripción, con la fecha nueva.
- **Track subido y no guardado** (se cierra el formulario): nadie puede descargarlo y la operación lo limpia.
- **Track de otra persona**: no se puede adjuntar a una quedada un archivo que subió otra cuenta.
- **Texto con marcas o código**: se muestra tal cual; nunca se interpreta.
- **Correo desactivado o caído**: la cancelación se guarda igual y los avisos esperan en la cola o quedan como
  fallidos, como los demás correos.
- **Sesión caducada al pulsar «Me apunto»**: se pide acceder y se vuelve a la misma ficha.
- **Área apagada**: ninguna ruta nueva responde y la web no cambia.

## Requirements *(mandatory)*

### Functional Requirements

**Organizadores**

- **FR-001**: La administración MUST poder designar como organizadora a una cuenta activa con el correo
  verificado, sea o no socia, buscándola por nombre o correo.
- **FR-002**: Cada designación MUST guardar quién y cuándo la concedió y, al revocarse, quién, cuándo y por qué.
  Revocar MUST exigir un motivo de 3 a 500 caracteres. Una cuenta MUST tener como máximo una designación
  vigente; las anteriores MUST conservarse.
- **FR-003**: La designación MUST no depender de la cuota. Revocarla MUST surtir efecto en la siguiente
  petición, sin cerrar la sesión de la persona.
- **FR-004**: Revocar una designación, suspender o dar de baja una cuenta MUST no borrar ni cancelar sus
  quedadas: MUST seguir publicadas y gestionarse desde el panel.
- **FR-005**: Designar y revocar MUST quedar en la auditoría. MUST no enviarse correos por ello.

**Agenda y ficha**

- **FR-006**: La agenda MUST mostrar por separado las próximas (salida posterior a este momento, la más cercana
  primero) y las pasadas (la más reciente primero), con páginas. Una cancelada MUST seguir en su lista, marcada
  como tal.
- **FR-007**: Una quedada MUST verla: con audiencia «socios», los socios vigentes; con audiencia «cuentas»,
  cualquier cuenta con el correo verificado.
- **FR-008**: Además MUST verla quien tenga en ella una plaza confirmada y quien la organiza con designación
  vigente. Para los demás MUST ser como si no existiera. A quien solo la ve por su plaza MUST no entregársele
  los nombres de otros inscritos ni el track.
- **FR-009**: La ficha MUST mostrar título, descripción, fecha y hora peninsular, límite de inscripción, punto
  de encuentro, responsable, recorrido, distancia y desnivel aproximados, dificultad, ritmo, recomendaciones,
  inscritos, aforo o su ausencia, y si hay track. Un dato opcional vacío MUST no mostrarse.
- **FR-010**: A una cuenta que no es socia MUST explicársele qué habilita la cuota, con el enlace a Mi membresía.
- **FR-011**: La ficha MUST decir a la persona si está apuntada y, si no puede apuntarse, el motivo: cancelada,
  ya realizada, plazo terminado, completa o que hace falta ser socio. Solo MUST ofrecer lo que puede hacer.

**Inscripción**

- **FR-012**: Apuntarse MUST exigir ser socio vigente, que la quedada esté publicada, que no haya vencido el
  límite de inscripción y que quede plaza.
- **FR-013**: Con peticiones simultáneas, las plazas confirmadas MUST no superar nunca el aforo. MUST
  garantizarse también cuando a la vez se edita el aforo o se cancela la quedada.
- **FR-014**: Una cuenta MUST tener como máximo una inscripción por quedada. Apuntarse estando apuntado o
  cancelar una plaza ya cancelada MUST devolver la situación actual sin error y sin cambiar nada.
- **FR-015**: Se admiten altas mientras el momento sea anterior al límite; en el instante exacto del límite, ya
  no. Sin límite propio, el límite MUST ser la hora de salida.
- **FR-016**: La respuesta al apuntarse y al cancelar MUST llevar la situación de la persona y el recuento
  después de confirmarse el cambio.
- **FR-017**: Cancelar la propia plaza MUST poder hacerlo cualquier cuenta con una plaza confirmada, sea o no
  socia, hasta la hora de salida y con una confirmación previa. Al cancelar, la plaza MUST quedar libre.
- **FR-018**: Una cuenta MUST poder hacer como máximo 60 altas y cancelaciones por hora.

**Creación y edición**

- **FR-019**: Crear MUST exigir designación vigente. Editar, cancelar y ver el listado operativo MUST exigir,
  además, ser quien la creó. Lo ajeno MUST responder como si no existiera.
- **FR-020**: Una quedada MUST publicarse al guardarse. No hay borradores.
- **FR-021**: MUST ser obligatorios: título, fecha y hora, punto de encuentro, responsable, recorrido, distancia,
  desnivel, dificultad y ritmo. MUST ser opcionales: descripción, recomendaciones, límite de inscripción, aforo
  y track. El responsable MUST venir propuesto con el nombre del organizador y poder cambiarse; la pantalla MUST
  decir quién lo verá.
- **FR-022**: La salida MUST ser posterior a este momento al crear y al cambiarla. El límite MUST no ser
  posterior a la salida y, al crear, MUST ser posterior a este momento. El aforo, si lo hay, MUST ser un entero
  de 1 a 500; la distancia, mayor que 0 y hasta 300 km; el desnivel, de 0 a 20.000 m; la dificultad, baja, media
  o alta.
- **FR-023**: La audiencia MUST ser «socios» salvo elección expresa de «cuentas», cuya opción MUST explicar qué
  verán y que apuntarse seguirá siendo de socios.
- **FR-024**: Editar MUST conservar las inscripciones y MUST no enviar avisos. Si hay inscritos, la pantalla
  MUST decirlo y señalar que cancelar sí avisa.
- **FR-025**: El aforo MUST no poder quedar por debajo de las plazas confirmadas; el rechazo MUST decir cuántas
  hay.
- **FR-026**: Una edición con datos anticuados MUST rechazarse por conflicto sin cambiar nada.
- **FR-027**: Una quedada cancelada o cuya hora de salida ha llegado MUST no poder editarse ni cancelarse.
- **FR-028**: Todo el formulario MUST completarse a 360 px sin desplazamiento horizontal y con teclado.

**Inscritos y privacidad**

- **FR-029**: Quien ve la quedada por su audiencia, o porque la organiza, MUST ver el recuento de plazas
  confirmadas y los nombres, abreviados como «Javier L.», solo de quienes tienen en ese momento el
  consentimiento para figurar en listados, más cuántas personas hay sin nombre.
- **FR-030**: El listado operativo MUST mostrar nombre, apellidos, estado de la plaza y fecha de inscripción de
  todas las inscripciones, confirmadas y canceladas, y MUST verlo solo el organizador de esa quedada y la
  administración. MUST no mostrar correo, teléfono, tallas ni si la persona ha consentido figurar.
- **FR-031**: Ninguna respuesta a otros corredores MUST contener apellidos completos, correos, teléfonos,
  identificadores de cuenta de los inscritos ni cuáles no han consentido.

**Cancelación**

- **FR-032**: Cancelar una quedada MUST exigir un motivo de 3 a 500 caracteres y una confirmación. La pantalla
  MUST decir que lo leerán los inscritos y quienes vean la ficha.
- **FR-033**: Una quedada cancelada MUST conservar sus inscripciones y su listado, MUST no admitir altas ni bajas
  y MUST no poder reabrirse.
- **FR-034**: Cada persona con plaza confirmada al cancelar MUST recibir un único correo con el título, la fecha
  y hora, el motivo y el enlace a la ficha. Si la cancelación no se guarda, MUST no enviarse ninguno.

**Panel**

- **FR-035**: El panel MUST tener las secciones «Quedadas» y «Organizadores». Quedadas MUST listar todas, con
  filtro por próximas, pasadas, canceladas y sin organizador vigente, búsqueda por título, lugar o responsable, y
  páginas. Organizadores MUST listar las designaciones vigentes y las revocadas.
- **FR-036**: La administración MUST poder crear, editar y cancelar cualquier quedada con las mismas reglas que
  un organizador, subir y descargar su track y ver sus participantes.
- **FR-037**: La administración MUST poder liberar una plaza confirmada de una quedada publicada que no ha
  salido, con motivo de 3 a 500 caracteres. MUST quedar en la auditoría. La pantalla MUST decir que la persona no
  recibe aviso.
- **FR-038**: Crear, editar y cancelar quedadas MUST quedar en la auditoría con su autor, corredor o
  administrador. Las altas y bajas propias no: constan en la inscripción.
- **FR-039**: El resumen del área MUST mostrar cuántas quedadas publicadas hay próximas y cuántas de ellas no
  tienen organizador vigente. Cada número MUST enlazar al listado con el mismo total.

**Archivos privados**

- **FR-040**: Los tracks MUST guardarse separados de los archivos públicos de la web. MUST no poder obtenerse
  por el canal público de imágenes, con ningún almacenamiento, ni aparecer en el contenido público.
- **FR-041**: Solo MUST admitirse un track que sea un GPX válido, comprobado por su contenido, y de hasta el
  tamaño máximo de la web (10 MB). El rechazo MUST explicar el motivo.
- **FR-042**: En **cada** descarga MUST comprobarse la sesión, que la quedada sigue publicada y que la persona
  pertenece a su audiencia o la organiza. Si algo falla MUST responder como si no existiera.
- **FR-043**: Un track MUST poder adjuntarlo solo quien lo subió, y a una sola quedada. Sin quedada, MUST no
  poder descargarlo ningún corredor.
- **FR-044**: La descarga MUST entregarse como archivo adjunto, idéntico al original, sin quedar en memorias
  compartidas ni poder interpretarse como página.
- **FR-045**: Una cuenta MUST poder subir como máximo 20 archivos por hora. La pantalla MUST avisar de quién
  podrá descargar el track y de que se compruebe que no empieza en un domicilio.
- **FR-046**: El operador MUST poder listar y borrar los archivos privados sin quedada. La limpieza de archivos
  públicos MUST no tocarlos, y MUST no borrarse ninguno que esté en uso.
- **FR-047**: Las copias de seguridad MUST incluir los archivos privados y la restauración MUST recuperarlos.

**Seguridad y transversales**

- **FR-048**: Las rutas nuevas del corredor MUST exigir cuenta con el correo verificado; las del panel, su
  sesión; las escrituras, además, CSRF y Origin. Una sesión MUST no abrir las rutas de la otra. Con el área
  apagada MUST responder 404.
- **FR-049**: `GET /api/content` y las demás respuestas públicas MUST no contener quedadas, inscritos,
  organizadores ni archivos privados. Los registros técnicos y los errores MUST no contener nombres, motivos ni la
  ubicación interna de un archivo.
- **FR-050**: La baja de una cuenta MUST terminar su designación, liberar sus plazas próximas, quitar su nombre
  como responsable de las quedadas que organizó y dejar sus inscripciones pasadas sin nombre.
- **FR-051**: El entorno MUST arrancar sin quedadas ni organizadores: MUST no sembrarse ninguno.
- **FR-052**: Las pantallas nuevas o ampliadas MUST resolver vacío, carga, error con Reintentar, sesión caducada
  y acceso denegado; funcionar con teclado; cumplir AA; no desbordar a 360, 768, 1024 y 1440 px; y usar
  ortografía española correcta.
- **FR-053**: El destino «Quedadas» del área MUST dejar de decir «Disponible próximamente» y enlazar con la
  agenda. Las pantallas aprobadas de la web y del panel MUST quedar igual salvo en lo previsto.

### Key Entities

- **Designación de organizador**: a quién, quién y cuándo la concedió y, si acabó, quién, cuándo y por qué. Una
  vigente por cuenta; las anteriores son historial.
- **Quedada**: la salida, con sus datos, su audiencia, su aforo, su límite y su organizador (o el panel).
  Publicada o cancelada; «completa», «plazo cerrado» y «realizada» se deducen.
- **Inscripción**: la plaza de una cuenta en una quedada, confirmada o cancelada, con sus fechas. Una por
  cuenta y quedada.
- **Archivo privado**: un archivo reservado, con quién lo subió y el recurso del que depende su permiso. Aquí,
  una quedada; las rutas (021) y las publicaciones (023) usarán el mismo.
- **Cuenta y socio** (013, 014): no cambian. Deciden quién ve y quién se apunta.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Un socio que abre la agenda en el móvil confirma su plaza en menos de 30 segundos y tres toques.
- **SC-002**: Un organizador publica una quedada completa con su track desde un móvil de 360 px en menos de 3
  minutos.
- **SC-003**: Con 20 altas simultáneas para 5 plazas quedan exactamente 5 confirmadas, y el recuento mostrado
  coincide siempre con las plazas reales.
- **SC-004**: En todas las combinaciones de persona (sin sesión, cuenta, socio, antiguo socio con plaza,
  organizador de esa quedada, otro organizador), audiencia y estado de la quedada, el track se entrega solo en
  las permitidas.
- **SC-005**: Ninguna respuesta a un corredor que no organiza la quedada contiene un nombre sin consentimiento ni
  un apellido completo ajeno.
- **SC-006**: Al cancelar una quedada con N plazas confirmadas se preparan exactamente N correos, también si la
  orden llega dos veces.
- **SC-007**: Los tracks recuperados de una copia de seguridad son idénticos a los originales.
- **SC-008**: Las respuestas públicas de la web son idénticas antes y después de crear quedadas, inscripciones y
  archivos privados.
- **SC-009**: Con 500 quedadas y 10.000 inscripciones, la agenda, una ficha con 200 inscritos y el listado del
  panel se muestran en menos de un segundo.
- **SC-010**: Cada número del resumen coincide con el total del listado al que enlaza.
- **SC-011**: Las pantallas nuevas o ampliadas tienen 0 incumplimientos AA y ningún desbordamiento horizontal. En
  las aprobadas, las capturas de antes y después solo cambian en lo previsto.

## Assumptions

- **Pendiente de la asociación**: quiénes serán organizadores y confirmar que la audiencia por defecto es «solo
  socios». No bloquea el desarrollo. Hasta que se designe a alguien, la agenda dice que no hay quedadas.
- **Sin interruptor propio**: a diferencia del Pasaporte, el módulo se abre con el área. No hay nada que ver
  hasta que alguien crea una quedada.
- **Seguro y responsabilidad**: la aplicación no afirma nada sobre seguros, licencias ni responsabilidad en las
  salidas. Si la asociación quiere un texto, lo dará ella.
- **Fotos**: no hay foto por quedada, ni la genérica de la lámina 06.
- **Láminas**: las divergencias de la 06 y la 11 se resuelven como dice el apartado 8 de la ficha.
- **Contacto con los inscritos**: el organizador no recibe correos ni teléfonos. Para avisar de algo a todos,
  cancela; los avisos generales de cambios son una ampliación posterior.
- **Asistencia**: el índice de láminas habla de «gestionar asistencia». Se entiende como el listado operativo; no
  se registra quién acudió.
- **Conservación**: las quedadas pasadas y sus inscripciones se guardan sin plazo, como el resto del historial; la
  baja de la cuenta las deja sin nombre.
- **Fuera de alcance**: biblioteca de rutas (021), calendario personal, avisos de cambios, lista de espera,
  valoraciones, chat, compartir en redes y mapa interactivo.
- **Volumen**: decenas de quedadas al año y decenas de inscritos en cada una.
