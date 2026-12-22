# Feature Specification: Pasaporte: vinculación revisada, historial y diploma

**Feature Branch**: `019-pasaporte`

**Created**: 2026-12-22

**Status**: Draft

**Input**: User description: "Feature 019 «pasaporte»: vinculación revisada de resultados, historial
deportivo y diploma. Una persona con cuenta y correo verificado (no hace falta ser socia; criterio propuesto
que la asociación confirmará y que debe poder cambiarse a «solo socios») puede reunir sus participaciones en
el Trail Peñasagra. Desde el Pasaporte elige la edición, la prueba y su dorsal, añade información privada
para contrastar su participación y solicita la revisión. Una persona de la organización coteja la solicitud
con evidencia propia, puede pedir una aclaración y aprueba o rechaza dejando constancia. Coincidir en nombre,
dorsal o club no basta por sí solo. Un resultado solo puede adjudicarse a una cuenta. El solicitante ve si su
solicitud está pendiente, aprobada, requiere información o rechazada, y qué debe hacer. El historial muestra
las participaciones verificadas de clasificaciones publicadas, con año, prueba, dorsal, tiempo y puesto
oficiales y su estado deportivo; el ritmo y el puesto de categoría, solo cuando se pueden determinar con
fiabilidad; lo que falta se muestra con una raya. Las estadísticas cuentan ediciones distintas terminadas,
suman kilómetros y desnivel conocidos y comparan tiempos solo entre recorridos equivalentes. De cada prueba
terminada y vinculada se puede descargar un diploma en PDF con nombre, edición, distancia, tiempo y puesto.
Cuando la organización corrige o retira una clasificación, las vinculaciones afectadas quedan en revisión: se
conserva el expediente, el resultado deja de contar y el diploma se deniega hasta que alguien verifica la
nueva fila. Un dorsal reutilizado por otra persona nunca se revincula solo. El administrador dispone de una
sección de vinculaciones y de un aviso en clasificaciones. Detalle: docs/socios/features/019-pasaporte.md y
docs/socios/BASE_COMUN.md."

Documentos de origen: [ficha de la feature](../../docs/socios/features/019-pasaporte.md),
[base común del área](../../docs/socios/BASE_COMUN.md), [roadmap del área](../../docs/socios/ROADMAP.md), la
[feature 006](../006-clasificaciones-csv/spec.md) (clasificaciones) y la
[013](../013-area-cuentas/spec.md) (cuentas). Láminas de referencia (ilustran el recorrido, no el diseño):
[05 · Pasaporte](../../docs/socios/imagen_mockup/05-pasaporte.png) y
[11 · Operaciones](../../docs/socios/imagen_mockup/11-operaciones.png) («Vinculaciones»).

## Clarifications

### Session 2026-12-22

Las seis decisiones del apartado 13 de la ficha se cierran con su recomendación. El propietario no las ha
respondido una a una, así que no se registran como P#: puede cambiar cualquiera sin rehacer el resto.

- Q: ¿Cuándo son equivalentes dos recorridos? → A: Cuando son la misma prueba con la misma distancia
  publicada en las dos ediciones. Si cambia la distancia, no se comparan (FR-029).
- Q: ¿Cómo se tratan los empates en el puesto de categoría? → A: Igual que en el podio (decisión P12): a
  igual puesto oficial, igual puesto de categoría, y el siguiente salta (FR-026).
- Q: ¿Cómo se genera el diploma? → A: Dentro de la propia aplicación, sin programas ni servicios externos
  (FR-032, FR-035).
- Q: ¿De dónde sale el diseño del diploma? → A: De una plantilla institucional común. La oficial de cada
  edición se incorporará cuando la asociación la entregue (FR-033, Assumptions).
- Q: ¿Se puede volver a presentar una solicitud rechazada? → A: Sí, con un máximo de solicitudes abiertas y
  de envíos por cuenta (FR-008, FR-009).
- Q: ¿Dónde se elige quién puede usar el Pasaporte? → A: En los ajustes del área, desde el panel, sin tocar
  código (FR-001, FR-002).

Precisiones de esta sesión, deducidas sin pregunta:

- el Pasaporte **nace cerrado**. La ficha dice que su apertura depende de que la asociación confirme quién
  puede usarlo y con qué criterios se revisa. Hasta entonces se lee «Disponible próximamente» y se abre con
  un ajuste (FR-001);
- con «solo socios», quien dejó de serlo sigue consultando y descargando lo suyo, porque la base común dice
  que el antiguo socio conserva el Pasaporte; para solicitar hace falta ser socio vigente (FR-002);
- una clasificación borrada y vuelta a subir es, para el expediente, la misma prueba de la misma edición: la
  vinculación en revisión se puede confirmar contra la nueva (FR-037);
- quien solicita nunca se entera de que un resultado ya es de otra cuenta: solo lo ve quien revisa (FR-007);
- resolver una solicitud no envía correos: el estado se ve en el Pasaporte y el inicio del área avisa cuando
  hace falta una respuesta (FR-012, FR-013).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Solicitar la vinculación de una participación (Priority: P1)

Como corredor con el correo verificado, elijo edición, prueba y dorsal, añado información privada y solicito
la revisión.

**Why this priority**: es la puerta de entrada. Sin solicitudes no hay historial ni diploma.

**Independent Test**: con el Pasaporte abierto, enviar una solicitud y comprobar que queda pendiente, que se
ve con el siguiente paso y que no aparece ningún resultado todavía.

**Acceptance Scenarios**:

1. **Given** una cuenta verificada que no es socia, **When** elige una edición y una prueba con
   clasificación publicada, escribe su dorsal y envía, **Then** la solicitud queda **pendiente** y la ve en
   su Pasaporte con el siguiente paso.
2. **Given** el formulario, **When** elige una edición, **Then** solo se le ofrecen las pruebas de esa
   edición con clasificación publicada.
3. **Given** un dorsal que no está en esa clasificación, **When** envía, **Then** se le dice que revise el
   dorsal y no se crea nada.
4. **Given** una solicitud abierta para una prueba, **When** intenta otra para la misma prueba y edición,
   **Then** no se crea y se le remite a la que ya tiene.
5. **Given** una solicitud rechazada, **When** la vuelve a presentar, **Then** se crea una nueva y la
   anterior se conserva.
6. **Given** el Pasaporte cerrado, **When** abre su dirección, **Then** lee que estará disponible
   próximamente y no puede enviar nada.
7. **Given** el Pasaporte en «solo socios», **When** entra alguien que nunca ha sido socio, **Then** se le
   explica y se le lleva a Mi membresía.

---

### User Story 2 - Revisar una solicitud (Priority: P1)

Como revisor, veo la solicitud junto a la fila oficial candidata, la contrasto con la evidencia de la
organización y la apruebo, pido una aclaración o la rechazo con motivo.

**Why this priority**: la revisión humana es la garantía de que un resultado es de quien dice ser.

**Independent Test**: aprobar una solicitud, pedir aclaración en otra y rechazar una tercera; comprobar en
cada caso lo que ve el solicitante y lo que queda en la auditoría.

**Acceptance Scenarios**:

1. **Given** una solicitud pendiente, **When** el revisor la abre, **Then** ve quién la pide, el dorsal, el
   comentario privado y la fila oficial de ese dorsal, con un recordatorio de que coincidir en nombre, dorsal
   o club no basta.
2. **Given** la ficha, **When** elige la fila y aprueba sin marcar que la ha contrastado con la evidencia de
   la organización, **Then** no se aprueba y se le dice por qué.
3. **Given** la fila elegida y la casilla marcada, **When** aprueba, **Then** se crea la vinculación con
   quién y cuándo la aprobó y una copia de los datos contrastados, y el solicitante la ve aprobada.
4. **Given** una duda, **When** pide una aclaración con un texto, **Then** el solicitante ve ese texto y que
   se espera su respuesta.
5. **Given** una solicitud que no se sostiene, **When** la rechaza con motivo, **Then** el solicitante ve el
   motivo y que puede volver a presentarla.
6. **Given** un rechazo o una aclaración sin texto, **When** confirma, **Then** no se guarda y se le pide el
   texto.
7. **Given** una solicitud que otra persona ya resolvió, **When** decide sobre ella, **Then** recibe un aviso
   de conflicto y no cambia nada.

---

### User Story 3 - Un resultado, una sola cuenta (Priority: P1)

Como sistema, impido que un resultado se atribuya a dos cuentas.

**Why this priority**: sin esta garantía, el historial y el diploma no valen nada.

**Independent Test**: aprobar dos solicitudes de cuentas distintas sobre la misma fila, primero seguidas y
después a la vez, y comprobar que solo queda una vinculación.

**Acceptance Scenarios**:

1. **Given** una fila ya vinculada, **When** se abre otra solicitud con ese dorsal, **Then** el revisor ve
   que está adjudicada y a qué cuenta.
2. **Given** esa segunda solicitud, **When** se intenta aprobar con la misma fila, **Then** se rechaza por
   conflicto y la solicitud sigue abierta.
3. **Given** dos solicitudes sobre la misma fila, **When** se aprueban a la vez, **Then** queda exactamente
   una vinculación y la otra decisión recibe el conflicto.
4. **Given** una misma solicitud, **When** dos revisores deciden a la vez, **Then** vale una decisión y la
   otra recibe el conflicto.
5. **Given** un solicitante cuyo dorsal ya es de otra cuenta, **When** envía su solicitud, **Then** se le
   admite como a cualquiera, sin decirle nada de la otra cuenta.

---

### User Story 4 - Mi historial y mis estadísticas (Priority: P1)

Como corredor, veo mis participaciones verificadas con año, prueba, dorsal, tiempo y puesto oficiales, y mis
estadísticas.

**Why this priority**: es el valor del Pasaporte para el corredor.

**Independent Test**: con varias participaciones aprobadas, comparar cada dato con la clasificación publicada
y las sumas con un cálculo hecho aparte.

**Acceptance Scenarios**:

1. **Given** varias participaciones vigentes, **When** abre el Pasaporte, **Then** ve de cada una año,
   prueba, dorsal, tiempo, puesto y estado, iguales que en la clasificación publicada.
2. **Given** participaciones terminadas en dos ediciones y dos en la misma, **When** mira el resumen,
   **Then** cuenta ediciones distintas y suma los kilómetros y el desnivel de todas las terminadas.
3. **Given** un abandono, **When** mira la tabla, **Then** aparece como tal, con raya en lo que falte, sin
   contar en las estadísticas.
4. **Given** un tiempo que no se puede interpretar o una distancia desconocida, **When** mira el ritmo,
   **Then** ve una raya, nunca un cero.
5. **Given** la misma prueba con la misma distancia en dos ediciones, **When** mira sus marcas, **Then** ve
   la mejor y la diferencia de una edición a otra.
6. **Given** la misma prueba con distinta distancia, **When** mira sus marcas, **Then** no se comparan.
7. **Given** una cuenta sin participaciones, **When** abre el Pasaporte, **Then** ve cómo vincular la
   primera, sin cifras a cero.

---

### User Story 5 - Descargar el diploma (Priority: P1)

Como corredor, descargo el diploma en PDF de una prueba terminada.

**Why this priority**: es el recuerdo tangible de la carrera y lo más pedido por los corredores.

**Independent Test**: descargar el diploma de una participación vigente y comprobar sus datos; usar la misma
dirección desde otra cuenta y sin sesión, y repetir con la vinculación en revisión.

**Acceptance Scenarios**:

1. **Given** una participación vigente y terminada, **When** pulsa «Descargar diploma», **Then** recibe un
   PDF con el nombre de la clasificación, la edición, la prueba, la distancia, el tiempo y el puesto.
2. **Given** la dirección del diploma, **When** la abre otra cuenta o alguien sin sesión, **Then** no se
   descarga y no se revela que exista.
3. **Given** un abandono, **When** mira esa participación, **Then** no se le ofrece diploma, y si lo pide
   igualmente se deniega.
4. **Given** una vinculación en revisión o una clasificación sin publicar, **When** pide el diploma, **Then**
   se deniega y se le explica.
5. **Given** un nombre con eñe, tildes o letras de otros idiomas, **When** abre el PDF, **Then** se lee
   entero y bien escrito.

---

### User Story 6 - Corregir una clasificación sin perder el expediente (Priority: P1)

Como sistema, al sustituir o retirar una clasificación dejo en revisión las vinculaciones afectadas y las
saco del cómputo hasta una nueva aprobación.

**Why this priority**: las clasificaciones se corrigen. Sin esto, un corredor podría acabar con el resultado
de otra persona.

**Independent Test**: vincular un resultado, volver a importar la clasificación con el dorsal cambiado de
persona y comprobar que el expediente se conserva, las estadísticas bajan y el diploma se deniega.

**Acceptance Scenarios**:

1. **Given** vinculaciones vigentes, **When** se sustituye el CSV de esa clasificación, **Then** todas pasan
   a **en revisión** en la misma operación, aunque el dorsal y el nombre sean idénticos.
2. **Given** una vinculación en revisión, **When** el corredor abre el Pasaporte, **Then** la ve aparte, con
   el motivo, sin contar en las estadísticas y sin diploma.
3. **Given** una clasificación con vinculaciones, **When** se borra, **Then** el expediente se conserva y las
   vinculaciones quedan en revisión.
4. **Given** una importación que falla, **When** no se guarda, **Then** las vinculaciones siguen como
   estaban.
5. **Given** una clasificación que se despublica sin cambiar sus datos, **When** el corredor consulta,
   **Then** no cuenta ni hay diploma; **When** se vuelve a publicar, **Then** vuelve a contar sin otra
   revisión.
6. **Given** el editor de una clasificación con vinculaciones, **When** el administrador va a sustituirla o
   borrarla, **Then** se le avisa de cuántas quedarán en revisión.

---

### User Story 7 - Confirmar la fila nueva tras una corrección (Priority: P2)

Como revisor, confirmo la fila nueva que corresponde a cada vinculación en revisión.

**Why this priority**: cierra el ciclo de la historia 6. Mientras no se haga, el corredor solo pierde datos
de vista: no hay riesgo de atribución equivocada.

**Independent Test**: tras una nueva importación, confirmar una vinculación cuyo dorsal sigue siendo de la
misma persona y retirar otra cuyo dorsal ahora es de otra.

**Acceptance Scenarios**:

1. **Given** una vinculación en revisión, **When** el revisor la abre, **Then** ve la copia contrastada junto
   a la fila actual del mismo dorsal, con las diferencias señaladas.
2. **Given** la fila correcta, **When** la confirma con la casilla de evidencia, **Then** la participación
   vuelve a contar con los datos nuevos.
3. **Given** un dorsal que ahora es de otra persona, **When** la retira con motivo, **Then** la vinculación
   desaparece, la solicitud queda rechazada y el corredor lee el motivo.
4. **Given** un corredor que cambió de dorsal en la corrección, **When** el revisor busca por nombre, **Then**
   encuentra la fila y la puede confirmar.
5. **Given** una clasificación retirada y sin sustituta publicada, **When** intenta confirmar, **Then** no
   puede y se le explica.
6. **Given** la sección de clasificaciones, **When** hay vinculaciones en revisión, **Then** ve cuántas son y
   un enlace a ellas.

---

### User Story 8 - Responder a una aclaración (Priority: P2)

Como corredor, respondo a una petición de aclaración.

**Why this priority**: evita rechazar por falta de un dato. Sin ella se podría rechazar y volver a pedir.

**Independent Test**: pedir una aclaración desde el panel, responder desde el Pasaporte y comprobar que la
solicitud vuelve a la cola del revisor con la conversación completa.

**Acceptance Scenarios**:

1. **Given** una solicitud que requiere información, **When** el corredor responde, **Then** vuelve a
   **pendiente** con su respuesta.
2. **Given** una segunda petición, **When** el revisor abre la ficha, **Then** ve todas las preguntas y
   respuestas en orden.
3. **Given** una solicitud que se resolvió mientras escribía, **When** responde, **Then** recibe un aviso de
   que ha cambiado y no se guarda.
4. **Given** una respuesta pendiente, **When** entra en el inicio del área, **Then** ve el aviso con el enlace
   al Pasaporte.
5. **Given** la solicitud de otra persona, **When** intenta responderla, **Then** no existe para él.

---

### User Story 9 - Llegar al Pasaporte desde las clasificaciones (Priority: P3)

Como visitante de las clasificaciones, veo cómo llevar mi resultado al Pasaporte.

**Why this priority**: es la entrada natural, pero el Pasaporte funciona sin ella.

**Independent Test**: con el Pasaporte abierto, seguir el enlace del aviso final sin sesión y con ella; con el
Pasaporte cerrado o el área apagada, comprobar que la página es idéntica a la de antes.

**Acceptance Scenarios**:

1. **Given** el Pasaporte abierto, **When** un visitante llega al final de las clasificaciones, **Then** ve un
   enlace discreto a su Pasaporte.
2. **Given** un visitante sin sesión, **When** lo sigue, **Then** pasa por el acceso o el registro y llega al
   Pasaporte.
3. **Given** el Pasaporte cerrado o el área apagada, **When** abre las clasificaciones, **Then** la página es
   la misma de siempre.
4. **Given** cualquier caso, **When** mira la tabla pública, **Then** no cambia nada ni se sabe qué filas
   están vinculadas.

---

### Edge Cases

- **Dorsal con ceros o en minúsculas**: el dorsal se compara sin espacios sobrantes ni mayúsculas, igual que
  al importar. «007» y «7» son dorsales distintos.
- **La clasificación se despublica con solicitudes pendientes**: siguen abiertas; no se pueden aprobar hasta
  que se vuelva a publicar, y el revisor lo ve.
- **Misma edición, dos pruebas**: se pueden tener vinculadas las dos; cuentan como una edición y dos pruebas.
- **Clasificación asignada a otra prueba o edición por corrección**: sus vinculaciones pasan a revisión,
  aunque no se suba otro CSV.
- **Tiempo sin puesto** («Cuarentena», por ejemplo): se muestra tal cual, sin contar como terminada.
- **Puesto con estado contradictorio** (descalificado con puesto): no cuenta como terminada.
- **Distancia o desnivel a cero en la ficha de la prueba**: se consideran desconocidos: raya, y no suman.
- **Prueba no competitiva**: se vincula igual. Si la clasificación no trae puesto, no hay puesto que mostrar
  ni diploma.
- **Sin categoría, o sin sexo en una clasificación que lo distingue**: raya en el puesto de categoría.
- **Nombre muy largo en el diploma**: se ajusta sin cortarse ni salirse de la página.
- **Baja de la cuenta**: se borran sus solicitudes, sus respuestas y sus vinculaciones, y el resultado queda
  libre para otra solicitud. La clasificación pública no cambia.
- **Cuenta suspendida**: no entra en el área; su vinculación se conserva.
- **Baja o suspensión con solicitudes abiertas**: las de una baja desaparecen de la cola; las de una
  suspendida siguen, el revisor ve que lo está y puede resolverlas.
- **Baja mientras se aprueba**: o se aprueba y la baja lo borra, o la solicitud ya no existe; nunca queda una
  vinculación de una cuenta dada de baja.
- **Prueba borrada del sistema** tras retirar su clasificación: el expediente conserva la edición y el nombre
  de la prueba.
- **Área apagada**: ninguna ruta nueva responde y la web no cambia; corregir una clasificación sigue dejando
  en revisión sus vinculaciones.
- **Cerrar el Pasaporte después de abrirlo**: nadie lo ve ni descarga; no se borra nada y al abrirlo vuelve.
- **Sesión caducada al enviar**: se pide acceder de nuevo, como en el resto del área.
- **Texto con marcas o código**: se muestra tal cual, como texto; nunca se interpreta.

## Requirements *(mandatory)*

### Functional Requirements

**Acceso al Pasaporte**

- **FR-001**: Los ajustes del área MUST permitir elegir entre **cerrado**, **abierto a cualquier cuenta con el
  correo verificado** y **abierto solo a socios**. MUST nacer cerrado. Mientras está cerrado, las pantallas
  MUST decir que estará disponible próximamente y el servidor MUST no entregar ni admitir nada del corredor.
- **FR-002**: Con «solo socios», solicitar y responder MUST exigir ser socio vigente; consultar y descargar,
  serlo o haberlo sido. A quien nunca lo ha sido MUST explicársele y ofrecérsele Mi membresía.
- **FR-003**: La sección de vinculaciones del panel MUST funcionar con cualquiera de los tres valores.
- **FR-004**: El cambio del ajuste MUST aplicarse en la siguiente consulta y quedar en la auditoría.

**Solicitud**

- **FR-005**: El corredor MUST elegir edición y prueba entre las que tienen clasificación **publicada**, y
  escribir su dorsal. MAY añadir un comentario privado de hasta 1.000 caracteres; el formulario MUST sugerir
  qué ayuda a contrastar y pedir que no se incluyan documentos de identidad ni datos de otras personas.
- **FR-006**: El dorsal MUST existir en esa clasificación. Si no, MUST decirse en ese campo.
- **FR-007**: Ninguna respuesta al solicitante MUST revelar si la fila está vinculada o solicitada por otra
  cuenta.
- **FR-008**: Una cuenta MUST tener como máximo una solicitud abierta por prueba y edición, y 10 abiertas en
  total. Con una vinculación viva de esa prueba MUST no poder solicitarla otra vez. Tras un rechazo, MUST
  poder presentarse de nuevo.
- **FR-009**: Una cuenta MUST poder hacer como máximo 10 envíos por hora, entre solicitudes y respuestas. Al
  superarlo MUST pedírsele que espere.
- **FR-010**: El Pasaporte MUST listar las solicitudes de la cuenta con edición, prueba, dorsal, fecha,
  comentario, estado y siguiente paso. Los estados MUST ser cuatro: pendiente, requiere información, aprobada
  y rechazada.
- **FR-011**: El comentario, las aclaraciones y el motivo MUST verlos solo el solicitante y la administración.
- **FR-012**: El inicio del área MUST avisar si alguna solicitud espera una respuesta del corredor.
- **FR-013**: Solicitar o resolver MUST no enviar correos.

**Revisión**

- **FR-014**: El panel MUST tener la sección «Vinculaciones» con un listado que se filtra por estado, incluye
  «en revisión» tras una corrección, busca por nombre, correo o dorsal, y se pagina. Por defecto MUST mostrar
  lo que espera a la administración, lo más antiguo primero.
- **FR-015**: La ficha MUST mostrar la cuenta, la prueba y el dorsal pedidos, el comentario, las aclaraciones,
  la fila oficial con ese dorsal, si ya está vinculada y a quién, y otras solicitudes sobre el mismo dorsal.
  MUST poder buscarse otra fila de la misma clasificación.
- **FR-016**: Aprobar MUST exigir una fila de la clasificación publicada de esa prueba y edición, y marcar que
  se ha contrastado con evidencia de la organización. La pantalla MUST recordar que coincidir en nombre,
  dorsal o club no basta. La fila candidata MUST no venir ya elegida.
- **FR-017**: La aplicación MUST no pedir ni guardar documentos de evidencia.
- **FR-018**: Pedir una aclaración o rechazar MUST exigir un texto de 3 a 500 caracteres que el solicitante
  leerá, y la pantalla MUST decirlo. El revisor MAY dejar además una nota interna que el solicitante no ve.
- **FR-019**: Una solicitud MUST poder aprobarse o rechazarse mientras esté pendiente o requiera información;
  pedir aclaración, solo si está pendiente. Decidir sobre una ya resuelta o con datos anticuados MUST
  rechazarse por conflicto sin cambiar nada.
- **FR-020**: Una fila MUST pertenecer como máximo a una cuenta, y una cuenta MUST tener como máximo una
  vinculación por prueba y edición. MUST garantizarse también con decisiones simultáneas.
- **FR-021**: La vinculación MUST guardar quién la aprobó, cuándo, una copia de lo contrastado (dorsal,
  nombre oficial, tiempo, puesto, categoría y estado) y la fecha de importación de la clasificación.
- **FR-022**: Una vinculación aprobada MUST poder retirarse con motivo, vigente o en revisión. La solicitud
  MUST quedar rechazada con ese motivo y la fila, libre.
- **FR-023**: Aprobar, pedir aclaración, rechazar, confirmar y retirar MUST quedar en la auditoría con su
  autor. La auditoría MUST no contener el comentario, las aclaraciones, la nota ni el motivo.

**Historial y estadísticas**

- **FR-024**: La tabla MUST mostrar solo participaciones vigentes de clasificaciones publicadas: año, prueba,
  dorsal, tiempo, puesto y estado deportivo, leídos de la clasificación en cada consulta, con lo más reciente
  primero.
- **FR-025**: El ritmo MUST mostrarse solo con prueba terminada, tiempo en horas, minutos y segundos y
  distancia conocida; en minutos y segundos por kilómetro, redondeado al presentarlo.
- **FR-026**: El puesto de categoría MUST calcularse sobre la clasificación completa, con las reglas del podio
  (P12), y mostrarse solo si el corredor tiene puesto y categoría, y sexo cuando la clasificación lo
  distingue.
- **FR-027**: Una participación MUST contar como **terminada** solo si tiene puesto oficial y su estado no lo
  contradice.
- **FR-028**: El resumen MUST dar ediciones distintas terminadas, pruebas terminadas, kilómetros y desnivel.
  Las sumas MUST incluir solo lo conocido y decir cuántas pruebas quedan fuera por falta del dato.
- **FR-029**: Las marcas MUST compararse solo entre participaciones terminadas de la misma prueba con la misma
  distancia publicada y tiempo interpretable. MUST mostrarse la mejor marca y la diferencia entre ediciones
  consecutivas cuando haya al menos dos.
- **FR-030**: Lo que falta MUST mostrarse con una raya (—), con su lectura para quien usa lector de pantalla;
  nunca con un cero.
- **FR-031**: Las participaciones en revisión o de clasificaciones sin publicar MUST aparecer aparte, con
  edición, prueba y dorsal, y por qué no cuentan; sin tiempo, puesto ni diploma.

**Diploma**

- **FR-032**: MUST poder descargarse un diploma en PDF por cada participación terminada. En **cada** descarga
  MUST comprobarse la sesión del titular, la vinculación vigente, la clasificación publicada y la prueba
  terminada. Si algo falla MUST denegarse, y a quien no es el titular, como si no existiera.
- **FR-033**: El diploma MUST llevar el nombre que consta en la clasificación, la edición, la prueba, la
  distancia, el tiempo y el puesto. Un dato desconocido MUST omitirse, nunca inventarse. MUST no llevar
  firmas, cargos ni patrocinadores.
- **FR-034**: El diploma MUST reproducir bien el español y los nombres con letras de otros alfabetos latinos,
  y ajustar los nombres largos sin cortarlos.
- **FR-035**: El diploma MUST generarse en cada descarga, sin guardarse ni quedar en ninguna memoria
  compartida. El nombre del archivo MUST no llevar datos personales, y el documento MUST no contener, ni a la
  vista ni en sus propiedades, ningún otro dato de la cuenta. MUST haber un máximo de 30 descargas por cuenta y
  hora.

**Corrección de clasificaciones**

- **FR-036**: Sustituir los resultados de una clasificación, borrarla o asignarla a otra prueba o edición MUST
  dejar **en revisión** todas sus vinculaciones vigentes en la misma operación, por cualquier vía (panel u
  operador) y con el área apagada o encendida. Si la operación falla, MUST no cambiar ninguna.
- **FR-037**: Una vinculación en revisión MUST conservar su expediente y su copia. MUST volver a contar solo
  cuando un revisor confirme una fila de la clasificación publicada de esa prueba y edición, con la misma
  casilla de evidencia. MUST nunca confirmarse sola.
- **FR-038**: La ficha de una vinculación en revisión MUST proponer la fila del mismo dorsal, señalar cada
  diferencia con la copia y permitir buscar otra.
- **FR-039**: La sección de clasificaciones MUST avisar de cuántas vinculaciones hay en revisión, con enlace a
  ellas, y avisar antes de sustituir o borrar una clasificación con vinculaciones. Con el área apagada o sin
  vinculaciones MUST quedar igual que ahora.
- **FR-040**: Despublicar MUST sacar del cómputo sus resultados, y volver a publicar, devolverlos sin otra
  revisión.

**Clasificaciones públicas**

- **FR-041**: `/clasificaciones` MUST ofrecer un enlace discreto al Pasaporte en su aviso final solo con el
  área encendida y el Pasaporte abierto. Sin sesión MUST llevar al acceso o al registro y volver al Pasaporte.
- **FR-042**: La clasificación pública y sus datos MUST no cambiar ni revelar qué filas están vinculadas.

**Seguridad y transversales**

- **FR-043**: Las rutas nuevas del corredor MUST exigir cuenta con el correo verificado; las del panel, su
  sesión; las escrituras, además, CSRF y Origin. Una sesión MUST no abrir las rutas de la otra. Con el área
  apagada MUST responder 404.
- **FR-044**: Lo que es de otra cuenta MUST responder como si no existiera.
- **FR-045**: `GET /api/content` y las demás respuestas públicas MUST no contener ningún dato de solicitudes ni
  de vinculaciones. Los comentarios, aclaraciones y motivos MUST no aparecer en registros ni en errores.
- **FR-046**: La baja de una cuenta MUST borrar sus solicitudes, aclaraciones y vinculaciones, y dejar libres
  sus filas.
- **FR-047**: El resumen del área MUST mostrar cuántas solicitudes esperan a la administración y cuántas
  vinculaciones están en revisión. Cada número MUST enlazar al listado con el mismo total.
- **FR-048**: El entorno MUST arrancar sin solicitudes ni vinculaciones: MUST no sembrarse ninguna.
- **FR-049**: Las pantallas nuevas o ampliadas MUST resolver vacío, carga, error con Reintentar, sesión
  caducada y acceso denegado; funcionar con teclado; cumplir AA; no desbordar a 360, 768, 1024 y 1440 px; y
  usar ortografía española correcta.
- **FR-050**: Las pantallas aprobadas de la web y del panel MUST quedar igual salvo en lo previsto.

### Key Entities

- **Solicitud de vinculación**: quién pide qué resultado (edición, prueba, dorsal), su comentario privado, su
  estado, cómo se resolvió, por quién y cuándo. Es el expediente: se conserva aunque cambie la clasificación.
- **Aclaración**: una pregunta del revisor y la respuesta del corredor, dentro de una solicitud. Puede haber
  varias.
- **Vinculación**: la relación aprobada entre una cuenta y una fila oficial, con la copia de lo contrastado.
  Vigente o en revisión. Una por fila y una por cuenta y prueba.
- **Participación**: lo que ve el corredor de una vinculación: los datos actuales de la clasificación más el
  ritmo y el puesto de categoría calculados. No se guarda.
- **Clasificación, resultado, edición y prueba** (006): no cambian de forma. El resultado no identifica a una
  persona.
- **Cuenta y socio** (013, 014): no cambian. Deciden quién entra.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Un corredor con cuenta envía una solicitud en menos de 2 minutos desde que abre el Pasaporte.
- **SC-002**: Un revisor resuelve una solicitud clara en menos de un minuto desde que la abre, sin salir de la
  ficha salvo para consultar su evidencia.
- **SC-003**: En ninguna secuencia de aprobaciones, simultáneas o no, una fila queda en dos cuentas.
- **SC-004**: En las 8 combinaciones de vinculación (vigente o en revisión), clasificación (publicada o no) y
  resultado (terminado o no), solo una cuenta en las estadísticas y permite descargar el diploma.
- **SC-005**: Tras corregir una clasificación con vinculaciones, el 100 % queda en revisión, ninguna cuenta y
  ningún expediente se pierde.
- **SC-006**: Los datos del historial coinciden con la clasificación publicada en todas las filas, y el puesto
  de categoría coincide con un cálculo independiente en las tres clasificaciones de 2026.
- **SC-007**: Ninguna respuesta a otra cuenta, a un visitante o a una sesión sin permiso contiene un dato de
  una solicitud, una vinculación o un diploma ajenos.
- **SC-008**: Las respuestas públicas de clasificaciones y de contenido son idénticas antes y después de
  solicitar, aprobar y retirar vinculaciones.
- **SC-009**: Con 1.000 solicitudes y 500 vinculaciones, el Pasaporte y el listado del panel se muestran en
  menos de un segundo, y un diploma se descarga en menos de dos.
- **SC-010**: Cada número del resumen y del aviso de clasificaciones coincide con el total del listado al que
  enlaza.
- **SC-011**: Las pantallas nuevas o ampliadas tienen 0 incumplimientos AA y ningún desbordamiento horizontal.
  En las aprobadas, las capturas de antes y después solo cambian en lo previsto.

## Assumptions

- **Pendiente de la asociación**: confirmar el Pasaporte gratuito, los criterios de vinculación, quién revisa
  y la plantilla oficial del diploma. No bloquea el desarrollo: el Pasaporte queda construido y **cerrado**.
- **Quién revisa**: cualquier administrador del panel. No hay un papel de revisor aparte; la asociación decide
  a quién se lo encarga.
- **Diploma oficial por edición**: cuando se entregue, irá como historia nueva. No se construye un gestor de
  plantillas (fuera de alcance según la ficha).
- **Nombre en el diploma**: el de la clasificación, no el de la cuenta. Si está mal escrito, se corrige la
  clasificación.
- **«47 / 156»**: la lámina 05 lo muestra; la tabla lleva solo el puesto, para no confundir total de
  clasificados con total de participantes.
- **Nombres de las pruebas**: los de la ficha de cada edición. Los de la lámina 05 son inventados.
- **Una fila sin dorsal** no se puede solicitar por el corredor; el revisor la puede encontrar por nombre si
  la petición llega con otro dorsal.
- **Tiempos**: los oficiales vienen en horas, minutos y segundos. Con otro formato se muestran tal cual, sin
  ritmo ni comparación.
- **Fuera de alcance**: resultados de otras carreras, insignias, documentos de evidencia, edición del diploma
  desde el panel, avisos por correo, cancelar una solicitud propia y compartir el Pasaporte con terceros.
- **Láminas**: las divergencias de la 05 y la 11 se resuelven como dice el apartado 8 de la ficha.
- **Conservación**: las solicitudes resueltas, con su conversación, se guardan mientras exista la cuenta, como el
  resto de sus datos del área; su baja las borra.
- **Volumen**: cientos de participantes por edición y pocas ediciones; el Pasaporte del corredor no se pagina.
