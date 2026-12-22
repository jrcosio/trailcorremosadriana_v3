# Feature Specification: Empresas colaboradoras y ventajas para socios

**Feature Branch**: `018-ventajas-colaboradores`

**Created**: 2026-12-22

**Status**: Draft

**Input**: User description: "Feature 018 «ventajas-colaboradores»: empresas colaboradoras y ventajas
para socios. El administrador gestiona desde el panel las empresas colaboradoras del área y sus
ventajas. Cada empresa parte del colaborador que ya existe en la web (nombre, logotipo y enlace) y añade
una ficha privada con descripción, dirección, contacto, orden y habilitación en el área. Publicar su
logotipo en la web pública y habilitar sus beneficios para socios son decisiones separadas. Una empresa
puede tener varias ventajas, y una ventaja no tiene por qué ser un descuento porcentual: puede ser un
importe fijo, un regalo o una condición especial. Cada ventaja tiene título, descripción, beneficio,
condiciones, fecha de inicio, vencimiento opcional, orden y, opcionalmente, modalidad de socio elegible y
código promocional reservado. El administrador la previsualiza, la publica y la despublica; una empresa
con ventajas se archiva en lugar de borrarse. Las ventajas publicadas aparecen automáticamente en el
directorio situado bajo el carnet del socio, sin cambios de código ni despliegues, y solo mientras
coinciden a la vez: empresa habilitada, ventaja publicada, fechas vigentes y modalidad elegible. Al
caducar, despublicarse o deshabilitarse la empresa, dejan de mostrarse en la siguiente consulta. Cada
ventaja muestra el comercio, el beneficio, las condiciones, la vigencia y, si existen, la dirección y el
contacto. Un usuario registrado que no es socio ve una invitación a hacerse socio, pero nunca códigos ni
condiciones reservadas. La página pública de colaboradores tampoco los entrega. Detalle:
docs/socios/features/018-ventajas-colaboradores.md y docs/socios/BASE_COMUN.md."

Documentos de origen: [ficha de la feature](../../docs/socios/features/018-ventajas-colaboradores.md),
[base común del área](../../docs/socios/BASE_COMUN.md), [roadmap del área](../../docs/socios/ROADMAP.md),
la [feature 009](../009-patrocinadores-colaboradores/spec.md) (colaboradores de la web) y la
[014](../014-membresia-carnet/spec.md) (membresía y carnet). Láminas de referencia (ilustran el
recorrido, no el diseño): [02 · Carnet](../../docs/socios/imagen_mockup/02-carnet.png),
[10 · Configuración](../../docs/socios/imagen_mockup/10-configuracion.png) y
[12 · Editores](../../docs/socios/imagen_mockup/12-editores.png).

## Clarifications

### Session 2026-12-22

Las cuatro decisiones del apartado 13 de la ficha se cierran con su recomendación. El propietario no las
ha respondido una a una, así que no se registran como P#: puede cambiar cualquiera sin rehacer el resto.

- Q: ¿Puede una cuenta no socia ver qué comercios ofrecen ventajas? → A: No. Solo ve lo que ya es público
  en la web, los logotipos publicados (FR-023, FR-024).
- Q: ¿Tiene cada ventaja su propia imagen? → A: Es opcional. Sin ella se usa el logotipo de la empresa
  (FR-011, FR-019).
- Q: ¿El código se ve directamente o tras pulsar «Ver código»? → A: Tras pulsar, para que no salga sin
  querer en una captura o al enseñar el carnet en el mostrador (FR-021).
- Q: ¿Se avisa a los socios cuando se publica una ventaja? → A: No en esta feature. Podrá hacerse con un
  envío de la 024 (FR-034).

Precisiones de esta sesión, deducidas sin pregunta:

- las fechas de una ventaja son días de calendario en hora peninsular y el último día cuenta entero: «hasta
  el 31/12» se ve hasta las 24:00 de ese día (FR-012);
- la modalidad que cuenta es la de la anualidad **vigente** del socio, no la que eligió para renovar
  (FR-016);
- archivar una empresa también la deshabilita. Al recuperarla, sus ventajas no reaparecen solas: hay que
  volver a habilitarla (FR-008);
- un colaborador con ficha en el área no se puede borrar desde «Colaboradores», tenga ventajas o no: así
  nunca se pierde una ficha sin querer (FR-009).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Ficha de la empresa y habilitación en el área (Priority: P1)

Como administrador, creo o completo la ficha de una empresa colaboradora y la habilito en el área.

**Why this priority**: sin empresas no hay ventajas. Es el primer paso de todo lo demás.

**Independent Test**: completar la ficha de un colaborador que ya sale en la web, habilitarlo en el área y
comprobar que su aparición en la web pública no cambia; repetirlo al revés.

**Acceptance Scenarios**:

1. **Given** un colaborador de la web sin ficha en el área, **When** el administrador lo elige en «Añadir
   empresa» y guarda, **Then** se crea su ficha con su nombre, logotipo y enlace, sin duplicarlo y sin
   habilitar.
2. **Given** una empresa que no está en la web, **When** la da de alta desde el área con nombre y
   logotipo, **Then** se crea como colaborador **sin publicar** en la web y con su ficha.
3. **Given** una ficha, **When** la habilita en el área, **Then** su logotipo sigue publicado o sin
   publicar en la web, como estaba.
4. **Given** una ficha, **When** publica o retira su logotipo de la web desde la ficha, **Then** la web
   pública cambia y la habilitación en el área, no.
5. **Given** dos administradores con la misma ficha abierta, **When** los dos guardan, **Then** el segundo
   recibe un aviso de conflicto y no se sobrescribe nada.
6. **Given** un correo de contacto mal escrito o un enlace que no es una dirección web, **When** guarda,
   **Then** se le dice qué campo revisar y no se guarda nada.

---

### User Story 2 - Crear, previsualizar y publicar una ventaja (Priority: P1)

Como administrador, creo una ventaja con título, beneficio, condiciones, vigencia y modalidad, la
previsualizo y la publico.

**Why this priority**: es el contenido que da valor a ser socio, y la asociación tiene que poder ponerlo
sin ayuda técnica.

**Independent Test**: crear una ventaja vigente de una empresa habilitada, ver su vista previa, publicarla
y comprobar que un socio la recibe en su siguiente consulta.

**Acceptance Scenarios**:

1. **Given** una empresa, **When** el administrador crea una ventaja con sus datos obligatorios, **Then**
   queda en borrador y ningún socio la ve.
2. **Given** una ventaja en borrador, **When** abre la vista previa, **Then** la ve como la verá el socio,
   con un aviso de por qué aún no se muestra.
3. **Given** una ventaja vigente de una empresa habilitada, **When** la publica, **Then** aparece al socio
   elegible en su siguiente consulta, sin desplegar.
4. **Given** una ventaja que es un regalo o una condición especial, **When** la guarda, **Then** no se le
   pide ningún porcentaje ni importe.
5. **Given** un último día anterior al primero, **When** guarda, **Then** se le dice que revise la fecha y
   no se guarda nada.
6. **Given** una ventaja publicada de una empresa sin habilitar, **When** mira su estado, **Then** el
   panel dice que está publicada pero no se ve, y por qué.
7. **Given** dos ediciones simultáneas de la misma ventaja, **When** las dos guardan, **Then** la segunda
   recibe el aviso de conflicto y no sobrescribe.

---

### User Story 3 - El socio ve sus ventajas bajo el carnet (Priority: P1)

Como socio, veo bajo mi carnet las ventajas a las que tengo derecho, con comercio, beneficio,
condiciones, vigencia y, si existen, dirección y contacto.

**Why this priority**: es el motivo de la feature para quien paga la cuota.

**Independent Test**: con dos ventajas publicadas, una para todos y otra solo para Colaborador, entrar como
socio Base y como socio Colaborador y comparar lo que ve cada uno.

**Acceptance Scenarios**:

1. **Given** un socio vigente y ventajas visibles, **When** abre Mi perfil y carnet, **Then** ve bajo el
   carnet cada empresa con sus ventajas, y en cada una el beneficio, las condiciones y la vigencia.
2. **Given** una empresa con dirección, teléfono o correo, **When** abre el detalle de una ventaja,
   **Then** los ve y puede llamar o escribir desde ellos; los que falten no dejan hueco.
3. **Given** una ventaja limitada a Colaborador, **When** consulta un socio Base, **Then** no la recibe, ni
   se le dice que existe.
4. **Given** una ventaja con código, **When** abre su detalle, **Then** ve «Ver código» y el código solo
   aparece al pulsarlo.
5. **Given** que no hay ninguna ventaja visible para él, **When** abre su inicio, **Then** lee «Aún no hay
   ventajas publicadas».
6. **Given** que la consulta falla, **When** abre su inicio, **Then** el carnet se ve igual y el bloque de
   ventajas ofrece «Reintentar».

---

### User Story 4 - Retirar una ventaja (Priority: P1)

Como administrador, despublico una ventaja, deshabilito o archivo su empresa, y deja de mostrarse.

**Why this priority**: una ventaja que ya no vale y sigue a la vista es un problema en el mostrador.

**Independent Test**: con una ventaja a la vista de un socio, retirarla por cada una de las cuatro vías y
comprobar que la siguiente consulta no la trae.

**Acceptance Scenarios**:

1. **Given** una ventaja visible, **When** se despublica, **Then** la siguiente consulta del socio no la
   incluye.
2. **Given** una ventaja visible, **When** se deshabilita o se archiva su empresa, **Then** no aparece
   ninguna ventaja de esa empresa.
3. **Given** una ventaja con último día, **When** termina ese día en hora peninsular, **Then** deja de
   mostrarse sin que nadie haga nada.
4. **Given** una ventaja con fecha de inicio futura, **When** llega el primer instante de ese día, **Then**
   empieza a mostrarse.
5. **Given** un socio que caduca o es suspendido con la página abierta, **When** vuelve a consultar,
   **Then** no recibe ninguna ventaja.

---

### User Story 5 - Invitación para quien no es socio (Priority: P2)

Como corredor no socio, veo una invitación a hacerme socio en lugar de las ventajas.

**Why this priority**: es el escaparate de la cuota, pero la feature ya funciona sin él.

**Independent Test**: con ventajas publicadas, entrar con una cuenta gratuita y con un antiguo socio y
comprobar que ven la invitación y que ninguna respuesta contiene ventajas, códigos ni condiciones.

**Acceptance Scenarios**:

1. **Given** una cuenta que nunca ha sido socia, **When** abre su inicio, **Then** lee que las ventajas son
   para socios, con un enlace a Mi membresía.
2. **Given** un antiguo socio con la cuota caducada, **When** abre su inicio, **Then** se le invita a
   renovar para volver a verlas.
3. **Given** cualquiera de los dos, **When** pide las ventajas directamente al servidor, **Then** se le
   deniega sin decir cuántas hay ni de quién.
4. **Given** la invitación, **When** se lee, **Then** no nombra ninguna empresa ni promete un número de
   ventajas.

---

### User Story 6 - La web pública no entrega nada reservado (Priority: P2)

Como visitante de la página pública de colaboradores, nunca veo códigos ni condiciones reservadas.

**Why this priority**: si lo reservado se filtra, la cuota pierde su valor. Es una garantía sobre lo que ya
existe, no una pantalla nueva.

**Independent Test**: guardar los datos públicos de la web, crear una empresa con ficha completa y ventajas
con código, y comprobar que la respuesta pública no cambia en nada.

**Acceptance Scenarios**:

1. **Given** fichas y ventajas publicadas, **When** se piden los datos públicos de la web, **Then** no
   contienen descripción, dirección, contacto, condiciones ni códigos.
2. **Given** una empresa creada desde el área, **When** se abre la web pública, **Then** no aparece hasta
   que se publique su logotipo.
3. **Given** un administrador con sesión del panel y sin sesión de socio, **When** pide las ventajas por la
   vía del socio, **Then** se le deniega.

---

### User Story 7 - Ordenar, filtrar y archivar (Priority: P2)

Como administrador, ordeno empresas y ventajas, filtro el listado y archivo una empresa con ventajas.

**Why this priority**: hace falta cuando hay más de unas pocas empresas.

**Independent Test**: con varias empresas, cambiar el orden y comprobarlo en el directorio del socio;
archivar una con ventajas y recuperarla con todo su contenido.

**Acceptance Scenarios**:

1. **Given** varias empresas, **When** se cambia su orden, **Then** el directorio del socio las muestra así
   en la siguiente consulta; lo mismo con las ventajas de una empresa.
2. **Given** el listado, **When** se busca por nombre o se filtra por estado, **Then** se ven solo las que
   coinciden, con el total y sus páginas.
3. **Given** una empresa con ventajas, **When** se archiva, **Then** deja de estar en el listado habitual,
   se encuentra con el filtro «Archivadas» y conserva su ficha y sus ventajas.
4. **Given** una empresa archivada, **When** se recupera, **Then** vuelve sin habilitar.
5. **Given** un colaborador con ficha en el área, **When** se intenta borrar desde la sección
   «Colaboradores», **Then** no se borra y el mensaje dice que se archive en el área.
6. **Given** el listado de todas las ventajas, **When** se filtra por «Caducadas», **Then** aparecen las de
   cualquier empresa con el último día ya pasado.

---

### Edge Cases

- **Instante exacto**: a las 00:00 peninsulares del primer día la ventaja ya se ve; a las 00:00 del día
  siguiente al último, ya no. Vale también en los dos cambios de hora del año.
- **Ventaja de un solo día**: el primer y el último día pueden ser el mismo.
- **Cambio de modalidad**: un socio Base que contrata Colaborador para el año siguiente no ve las ventajas
  de Colaborador hasta que empiece esa anualidad.
- **Modalidad oculta en el panel**: que un plan no se ofrezca no retira las ventajas a quien ya lo tiene.
- **Empresa habilitada sin ventajas visibles**: no aparece en el directorio del socio.
- **Empresa sin dirección ni contacto**: el detalle no muestra esos apartados.
- **Textos largos o con saltos de línea**: las condiciones conservan los saltos y no desbordan a 360 px.
- **Texto con marcas o código**: se muestra tal cual, como texto; nunca se interpreta.
- **Imagen que no carga**: se lee el nombre de la empresa.
- **Borrado simultáneo**: si alguien borra el colaborador mientras otro crea su ficha, uno de los dos
  recibe un aviso claro y no queda una ficha sin empresa.
- **Dos fichas para el mismo colaborador**: no es posible; la segunda alta recibe un aviso.
- **Nombre repetido**: dos empresas pueden llamarse igual; cada una conserva su propia identidad.
- **Patrocinador**: solo los colaboradores tienen ficha en el área; un patrocinador no se ofrece.
- **Área apagada**: ninguna de las rutas nuevas responde y la web pública no cambia. Un colaborador con
  ficha sigue sin poder borrarse: su logotipo se retira de la web como siempre, desactivando «Visible en la web».
- **Sesión caducada** al guardar: el panel vuelve al acceso, como en las demás secciones.

## Requirements *(mandatory)*

### Functional Requirements

**Empresas**

- **FR-001**: El administrador MUST poder dar de alta una empresa en el área de dos formas: eligiendo un
  colaborador de la web que aún no tenga ficha, o creando uno nuevo con nombre, logotipo y, si lo tiene,
  enlace web.
- **FR-002**: Una empresa creada desde el área MUST quedar como colaborador de la web **sin publicar**.
- **FR-003**: La ficha MUST guardar, todo opcional: descripción (hasta 1.000 caracteres), dirección (200),
  correo y teléfono de contacto. MUST guardar además su orden y si está habilitada en el área. Una ficha
  nueva MUST nacer sin habilitar. El editor MUST avisar de que los socios verán la dirección y el contacto.
- **FR-004**: El nombre, el logotipo y el enlace MUST ser los del colaborador de la web, sin copia: un
  cambio en cualquiera de las dos secciones se ve en la otra.
- **FR-005**: «Logotipo en la web pública» y «Habilitada en el área» MUST ser dos interruptores
  independientes en la ficha, y cada uno MUST decir a quién afecta.
- **FR-006**: Un colaborador MUST tener como máximo una ficha, y un patrocinador, ninguna.
- **FR-007**: Los cambios de una empresa MUST llevar control de versión, tanto de la ficha como de los
  datos que comparte con la web. Ante un conflicto MUST no guardarse nada.
- **FR-008**: Archivar una empresa MUST deshabilitarla, conservar su ficha y sus ventajas y pedir
  confirmación. MUST poder recuperarse, y vuelve sin habilitar. Archivarla MUST no cambiar su logotipo en
  la web pública, y la confirmación MUST decirlo.
- **FR-009**: Un colaborador con ficha en el área MUST no poder borrarse. El aviso MUST explicar que se
  archive en el área y, si no debe salir en la web, que se retire su logotipo.
- **FR-010**: La sección «Colaboradores» del panel MUST seguir igual salvo por ese aviso.

**Ventajas**

- **FR-011**: Una empresa MUST poder tener varias ventajas. Cada una MUST tener título (hasta 120
  caracteres), tipo de beneficio, beneficio en texto (80), condiciones (2.000), primer día y orden; y MAY
  tener descripción (1.000), último día, dónde se aplica (120), modalidad elegible, código (60) e imagen.
- **FR-012**: El primer y el último día MUST ser días de calendario en hora peninsular, los dos incluidos.
  El último MUST no ser anterior al primero. Sin último día, la ventaja no caduca.
- **FR-013**: El tipo MUST ser uno de cuatro: descuento porcentual, descuento fijo, regalo o condición
  especial. El beneficio MUST ser texto libre que se muestra tal como se escribe.
- **FR-014**: Una ventaja nueva MUST nacer en borrador. Publicar y despublicar MUST ser acciones explícitas
  y repetibles.
- **FR-015**: El panel MUST mostrar para cada ventaja un único estado: **borrador**, **programada**
  (publicada, aún no ha empezado), **visible**, **oculta** (publicada y vigente, con la empresa sin
  habilitar o archivada) o **caducada**. Si no es visible, MUST decir por qué.
- **FR-016**: Una ventaja MUST mostrarse a un socio solo mientras se cumplan a la vez: empresa habilitada y
  sin archivar; ventaja publicada; fechas vigentes; y la modalidad de su anualidad vigente es la elegible,
  o la ventaja no tiene límite. MUST evaluarse en cada consulta, sin copias intermedias.
- **FR-017**: La vista previa MUST mostrar la ventaja guardada con el mismo aspecto que verá el socio, sin
  publicarla, y MUST decir si ahora se ve y para qué modalidad.
- **FR-018**: Los cambios de una ventaja MUST llevar control de versión, como los de la empresa. La empresa
  de una ventaja MUST no cambiar tras crearla. Una ventaja MUST no borrarse: se despublica. En una empresa
  archivada MUST no poder crearse ninguna.

**Directorio del socio**

- **FR-019**: El socio vigente MUST ver bajo su carnet las ventajas que le corresponden, agrupadas por
  empresa: nombre, imagen de la ventaja o logotipo, y enlace web si existe; y de cada ventaja el título, el
  beneficio y hasta cuándo vale. El enlace MUST abrirse aparte y sin decir a esa web desde qué página se
  llega.
- **FR-020**: El detalle de cada ventaja MUST mostrar las condiciones, la vigencia y, si existen, la
  descripción de la ventaja y de la empresa, dónde se aplica, la dirección y el contacto. Teléfono y
  correo MUST poder pulsarse.
- **FR-021**: Si la ventaja tiene código, MUST ofrecer «Ver código» y no mostrarlo hasta que se pulse. MUST
  poder ocultarse de nuevo.
- **FR-022**: El directorio MUST seguir el orden de las empresas y, dentro de cada una, el de sus ventajas;
  a igual orden, el nombre o la fecha de creación. Sin ventajas visibles MUST decir «Aún no hay ventajas
  publicadas». Un fallo del directorio MUST no afectar al carnet.

**Quien no es socio**

- **FR-023**: Quien no es socio vigente MUST ver, en lugar del directorio, que las ventajas son para
  socios: con enlace a Mi membresía para darse de alta o renovar. Con un pago sin terminar MUST no
  ofrecerse otro. Con la membresía suspendida MUST no aparecer nada: la pantalla ya remite a la asociación.
- **FR-024**: La invitación MUST no nombrar empresas ni decir cuántas ventajas hay.
- **FR-025**: El servidor MUST denegar el directorio a quien no sea socio vigente en ese instante: cuenta
  gratuita, cuota caducada, membresía o cuenta suspendida, y sesión del panel. La respuesta MUST no
  contener ningún dato de las ventajas.

**Panel**

- **FR-026**: El panel MUST tener la sección «Empresas y ventajas» en el grupo «Área Peñasagra», con dos
  listados: empresas y ventajas. Los dos MUST buscar por el nombre de la empresa (y el de ventajas, también
  por su título, nunca por su código), filtrar por estado y paginarse.
- **FR-027**: El listado de empresas MUST mostrar nombre, logotipo, estado, si sale en la web y cuántas
  ventajas tiene y cuántas se ven. Sin filtro, MUST dejar fuera las archivadas.
- **FR-028**: El listado de ventajas MUST mostrar título, empresa, beneficio, modalidad, vigencia y estado.
  La ficha de una empresa MUST mostrar las suyas. Los listados MUST decir como mucho si hay código, nunca
  cuál: solo aparece en el editor y en su vista previa.
- **FR-029**: El resumen del área MUST mostrar cuántas empresas están habilitadas y cuántas ventajas se ven
  ahora. Cada número MUST enlazar al listado que lo reproduce, con el mismo total.
- **FR-030**: Crear, editar, habilitar, archivar, recuperar, publicar y despublicar MUST quedar en la
  auditoría con su autor. MUST constar qué campos cambian, pero no el código ni los datos de contacto.

**Seguridad y transversales**

- **FR-031**: Las rutas nuevas del panel MUST exigir su sesión y, en las escrituras, CSRF y Origin. Una
  sesión de corredor MUST no abrirlas. Con el área apagada MUST responder 404.
- **FR-032**: `GET /api/content` y las demás respuestas públicas MUST no contener ningún dato de las fichas
  ni de las ventajas, tampoco para un administrador.
- **FR-033**: El logotipo y la imagen de una ventaja MUST pasar la validación de imágenes que ya existe y
  no admitir otro tipo de archivo. Son públicos para quien conozca su dirección, y el editor MUST avisar de
  que no se ponga el código en la imagen.
- **FR-034**: Publicar una ventaja MUST no enviar ningún correo.
- **FR-035**: El entorno MUST arrancar sin empresas ni ventajas: MUST no sembrarse ninguna.
- **FR-036**: Los códigos MUST no aparecer en registros, auditoría ni respuestas de error.
- **FR-037**: Las pantallas nuevas o ampliadas MUST resolver vacío, carga, error con Reintentar, sesión
  caducada y acceso denegado; funcionar con teclado; cumplir AA; no desbordar a 360, 768, 1024 y 1440 px; y
  usar ortografía española correcta.
- **FR-038**: Las pantallas aprobadas de la web y del panel MUST quedar igual salvo en lo previsto.

### Key Entities

- **Empresa colaboradora (ficha del área)**: lo que el área añade a un colaborador de la web: descripción,
  dirección, contacto, orden, si está habilitada, si está archivada y su versión. Una por colaborador.
- **Ventaja**: un beneficio de una empresa para los socios, con su texto, su vigencia, su modalidad
  elegible, su código reservado, si está publicada, su orden y su versión. Su estado se calcula, no se
  guarda.
- **Colaborador de la web** (009): nombre, logotipo, enlace y si su logotipo está publicado. No cambia de
  forma; la ficha se apoya en él.
- **Socio, anualidad y modalidad** (014): no cambian. Deciden quién ve qué.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Un administrador da de alta una empresa y publica su primera ventaja en menos de 5 minutos,
  sin salir de la sección ni pedir ayuda.
- **SC-002**: Una ventaja publicada llega al socio elegible en su siguiente consulta, y una retirada por
  cualquiera de las cuatro vías (despublicar, deshabilitar, archivar o caducar) no llega en la siguiente.
- **SC-003**: En las 72 combinaciones de empresa (sin habilitar, habilitada o archivada), ventaja (en
  borrador o publicada), vigencia (antes, durante, después o sin último día) y modalidad (sin límite,
  elegible o no), el socio ve solo las que cumplen las cuatro condiciones, y el estado del panel coincide.
- **SC-004**: Ninguna respuesta a un visitante, a una cuenta no socia o a un antiguo socio contiene un
  código, una condición, una dirección ni un contacto.
- **SC-005**: Los datos públicos de la web son idénticos antes y después de crear empresas y ventajas,
  salvo por los logotipos que el administrador publique.
- **SC-006**: De dos ediciones simultáneas de la misma empresa o ventaja se guarda exactamente una.
- **SC-007**: Un socio encuentra las condiciones y la dirección de una ventaja en un máximo de dos
  pulsaciones desde su carnet, también a 360 px de ancho.
- **SC-008**: Con 100 empresas y 500 ventajas, el directorio y los listados del panel se muestran en menos
  de un segundo.
- **SC-009**: Cada número del resumen coincide con el total del listado al que enlaza.
- **SC-010**: Las pantallas nuevas o ampliadas tienen 0 incumplimientos AA y ningún desbordamiento
  horizontal. En las aprobadas, las capturas de antes y después solo cambian en lo previsto.

## Assumptions

- **Contenido real pendiente**: la asociación aún no ha dado empresas, ventajas ni descuentos por
  modalidad. No bloquea el desarrollo; las pruebas usan datos señalados como ficticios y los retiran.
- **Modalidades**: las dos de la 014, Base y Colaborador. «Colaborador» es una modalidad de socio y no
  tiene relación con las empresas colaboradoras; el panel lo distingue al elegirla.
- **Dónde se editan los datos compartidos**: el nombre, el logotipo, el enlace y su publicación se pueden
  cambiar desde la ficha del área y desde «Colaboradores». El orden en la web solo se cambia allí.
- **Contacto**: es el profesional de la empresa. Si es el de una persona, la asociación se asegura antes de
  que acepta que lo vean los socios.
- **Ventajas sin borrado**: una creada por error se queda en borrador, que ningún socio ve. La ficha de la
  feature no prevé borrarlas.
- **Fuera de alcance**: planes de pago para empresas (P17), canje o validación de códigos en el comercio,
  estadísticas de uso, avisos a los socios y alta por parte de la propia empresa.
- **Láminas**: las divergencias de la 02, la 10 y la 12 se resuelven como dice el apartado 8 de la ficha.
- **Número de ventajas**: se esperan decenas, no miles; el directorio del socio no se pagina.
