# Feature Specification: Envíos masivos de correo desde el panel

**Feature Branch**: `024-comunicaciones`

**Created**: 2026-12-23

**Status**: Draft

**Input**: User description: "Feature 024 «comunicaciones»: envíos masivos de correo desde el panel (decisión P17). La
asociación necesita escribir a sus socios y a las personas con cuenta desde el panel, sin exportar listas a otra
herramienta. El administrador redacta un envío con asunto y texto, lo previsualiza, se manda una prueba, elige la
audiencia (socios vigentes, socios de una modalidad, antiguos socios o todas las cuentas que lo hayan consentido), ve
cuántas personas lo recibirán y lo envía en el momento o lo programa. Puede cancelarlo mientras no haya empezado. Después
ve el progreso, cuántos se enviaron y cuántos fallaron, y puede reintentar los fallidos sin reenviar a quien ya lo
recibió. Los envíos de novedades solo llegan a quien ha marcado en su perfil que quiere recibir comunicaciones; esa
preferencia se comprueba en el momento de enviar. Cada correo incluye un enlace de baja que funciona sin iniciar sesión.
Nunca se escribe a cuentas sin verificar, suspendidas o dadas de baja, y nadie ve la dirección de otra persona. Los avisos
automáticos de la cuota no dependen de esa preferencia y tienen prioridad sobre un envío masivo. Los envíos sobreviven a
reinicios y no se duplican. Los destinatarios son siempre cuentas del área: no se importan listas externas ni existe una
lista de inscritos. No hay seguimiento de aperturas ni editor visual. Esta feature no figura en las especificaciones
originales: su alcance debe cerrarse en clarify. Detalle: docs/socios/features/024-comunicaciones.md y
docs/socios/BASE_COMUN.md."

Documentos de origen: [ficha de la feature](../../docs/socios/features/024-comunicaciones.md),
[base común del área](../../docs/socios/BASE_COMUN.md) §7, [roadmap del área](../../docs/socios/ROADMAP.md), y las features
[013](../013-area-cuentas/spec.md) (cola de correo y preferencias) y [017](../017-avisos-vencimiento/spec.md) (avisos).
Lámina de referencia (ilustra el recorrido, no el diseño):
[10 · Configuración](../../docs/socios/imagen_mockup/10-configuracion.png), «Comunicaciones».

## Clarifications

### Session 2026-12-23

Decididas por el propietario:

- Q: ¿Se puede escribir a los socios que no han marcado la casilla de comunicaciones? → A: Sí, con un segundo tipo de
  envío, «Información a los socios», que nace desactivado y se enciende en «Ajustes del área» cuando la asociación confirme
  su base legal (P43; FR-008 a FR-010).
- Q: ¿A qué horas salen? → A: De 9:00 a 21:00, hora peninsular, como los recordatorios. Lo que falte sigue a las 9:00
  siguientes, y el panel lo avisa antes de confirmar (P44; FR-020).
- Q: ¿Se puede detener un envío que ya ha empezado? → A: Sí. Lo que no ha salido se cancela y no se reanuda: se duplica
  como borrador (P45; FR-027).

Cerradas con la recomendación de la ficha §13, sin pregunta:

- Q: ¿Audiencia «empresas colaboradoras»? → A: No: no son cuentas del área (FR-007).
- Q: ¿Formato? → A: Texto con párrafos y enlaces, sin editor visual (FR-003).
- Q: ¿Estadísticas de apertura? → A: No (FR-034).
- Q: ¿Programación? → A: Fecha y hora peninsulares, sin envíos recurrentes (FR-016).
- Q: ¿Caduca el enlace de baja? → A: No (FR-029).

Precisiones de esta sesión, deducidas sin pregunta:

- **La prueba se manda a la dirección que se escribe al pedirla.** La ficha dice «la del propio administrador», pero las
  cuentas del panel no tienen correo (FR-006).
- **Un programado no se edita directamente**: vuelve a borrador y se confirma otra vez. Si no, se podría cambiar la
  audiencia sin volver a ver a cuántas personas llega (FR-017).
- **Un borrador se borra; un programado se cancela.** «Cancelado» conserva el rastro de lo que iba a salir; en un borrador
  no hay nada que conservar (FR-005, FR-018).
- **La cabecera de baja del programa de correo solo va en las novedades.** En la información a los socios, ese botón
  prometería algo que no hace. Las dos clases llevan el enlace en el texto (FR-028).
- **Una publicación reservada a los socios solo se enlaza en un envío a socios**: su título ya diría a los demás que
  existe, y la 023 lo impide (FR-032).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Redactar, previsualizar y probar un envío (Priority: P1)

Como administrador escribo un correo, veo cómo quedará y me mando una prueba antes de que lo reciba nadie.

**Why this priority**: un correo enviado no se puede recoger; revisarlo antes es la única protección.

**Independent Test**: guardar un borrador, abrir su vista previa, mandar una prueba a una dirección y comprobar que solo
llega ahí y que el envío sigue igual.

**Acceptance Scenarios**:

1. **Given** el panel, **When** escribe un asunto y pulsa «Guardar borrador», **Then** el envío aparece en la lista como
   «Borrador» y nadie recibe nada.
2. **Given** un borrador con párrafos y una dirección web en el texto, **When** abre la vista previa, **Then** ve el
   asunto, el saludo, los párrafos, el enlace y el pie tal como llegarán.
3. **Given** un borrador, **When** pide una prueba y escribe una dirección, **Then** llega un solo correo, a esa dirección,
   con «[Prueba]» en el asunto, y ni el estado ni los recuentos cambian.
4. **Given** el formulario, **When** falta el asunto o un dato no vale, **Then** se dice en ese campo y no se pierde lo
   escrito.
5. **Given** dos personas con el mismo borrador abierto, **When** la segunda guarda, **Then** se le dice que ha cambiado y
   no se sobrescribe nada.

---

### User Story 2 - Elegir la audiencia y saber a cuántas personas llega (Priority: P1)

Como administrador elijo a quién escribo y veo cuántas personas lo recibirán, y por qué otras no.

**Why this priority**: es lo que evita escribir a quien no se debe, y lo que explica un recuento más bajo de lo esperado.

**Independent Test**: con cuentas en todas las situaciones, comparar el recuento de cada audiencia con los correos que se
generan.

**Acceptance Scenarios**:

1. **Given** un borrador, **When** elige «Socios vigentes», «Socios de una modalidad», «Antiguos socios» o «Todas las
   cuentas», **Then** ve cuántas personas lo recibirían ahora.
2. **Given** socios que no han aceptado las novedades, **When** mira el recuento de un envío de novedades, **Then** lee
   cuántos quedan fuera y por qué, sin ver sus nombres.
3. **Given** un recuento confirmado, **When** el envío empieza y nadie ha cambiado de situación, **Then** se generan
   exactamente esos correos.
4. **Given** una audiencia vacía, **When** intenta enviarlo, **Then** se le dice que ahora no lo recibiría nadie y no se
   envía.

---

### User Story 3 - Enviarlo ahora, programarlo o cancelarlo (Priority: P1)

Como administrador decido cuándo sale, y puedo echarme atrás mientras no haya empezado.

**Why this priority**: sin enviar no hay feature, y programar y cancelar son lo que da control.

**Independent Test**: programar dos envíos, cancelar uno y comprobar que solo sale el otro, y no antes de su hora.

**Acceptance Scenarios**:

1. **Given** un borrador completo, **When** pulsa «Enviar», ve cuántas personas lo recibirán y confirma, **Then** empieza a
   salir en unos momentos.
2. **Given** un borrador completo, **When** elige un día y una hora y confirma, **Then** queda «Programado» y no sale nada
   antes.
3. **Given** que son las 23:00, o que la hora elegida cae fuera del horario, **When** va a confirmar, **Then** lee cuándo
   empezará a salir.
4. **Given** un envío programado, **When** lo cancela y confirma, **Then** queda «Cancelado» y no sale nunca.
5. **Given** un envío programado, **When** pulsa «Editar», **Then** vuelve a ser un borrador y no sale hasta que lo
   programe otra vez.
6. **Given** que el número de destinatarios ha cambiado desde que lo vio, **When** confirma, **Then** se le dice el nuevo y
   se le pide confirmarlo.
7. **Given** un envío terminado, detenido o cancelado, **When** lo duplica, **Then** obtiene un borrador igual, sin fecha.

---

### User Story 4 - Dejar de recibirlos sin iniciar sesión (Priority: P1)

Como destinatario encuentro en cada correo un enlace para darme de baja que funciona sin entrar en mi cuenta.

**Why this priority**: es una obligación con quien recibe el correo y la condición para poder mandarlo.

**Independent Test**: abrir el enlace en un navegador sin sesión, confirmar la baja y comprobar que el siguiente envío de
novedades no llega y que la cuenta sigue intacta.

**Acceptance Scenarios**:

1. **Given** un correo de novedades, **When** abre su enlace sin sesión, **Then** ve de qué cuenta se trata sin leer la
   dirección completa, y un único botón para dejar de recibirlas.
2. **Given** esa página, **When** solo la abre y no pulsa nada, **Then** su preferencia no cambia.
3. **Given** la baja confirmada, **When** se manda el siguiente envío de novedades, **Then** no lo recibe, y sigue
   recibiendo los avisos de su cuota.
4. **Given** un programa de correo con su propio botón de baja, **When** lo pulsa, **Then** tiene el mismo efecto.
5. **Given** un enlace alterado, **When** lo abre, **Then** se le dice que no vale y cómo cambiarlo desde su perfil.
6. **Given** el mismo enlace meses después, o tras haberse dado ya de baja, **When** lo abre, **Then** sigue funcionando.

---

### User Story 5 - Cada correo una sola vez, a un ritmo controlado (Priority: P1)

Como asociación quiero que un envío a muchas personas ni se repita, ni se quede a medias, ni retrase los correos
importantes.

**Why this priority**: un fallo aquí molesta a todos los socios a la vez o bloquea la recuperación de una contraseña.

**Independent Test**: reiniciar el servicio de correo a mitad de un envío y encolar entre tanto un correo de cuenta.

**Acceptance Scenarios**:

1. **Given** un envío a N personas, **When** el servicio de correo se reinicia a medias, **Then** las N lo reciben una sola
   vez.
2. **Given** un envío en curso, **When** alguien pide restablecer su contraseña, **Then** ese correo sale antes que lo que
   queda del envío.
3. **Given** un ritmo máximo, **When** sale un envío grande, **Then** no se supera en ningún minuto.
4. **Given** un envío sin terminar a las 21:00, **When** pasa la noche, **Then** no sale ningún correo suyo y continúa a
   las 9:00.
5. **Given** cualquier correo de un envío, **When** alguien lo recibe, **Then** solo ve su propia dirección.

---

### User Story 6 - Seguir el progreso y reintentar los fallidos (Priority: P2)

Como administrador veo cuántos han salido, cuántos han fallado y a quién, y reintento los fallidos.

**Why this priority**: sin esto no se sabe si la convocatoria llegó.

**Independent Test**: provocar dos fallos en un envío, reintentarlos y comprobar que nadie más vuelve a recibirlo.

**Acceptance Scenarios**:

1. **Given** un envío en curso, **When** abre su ficha, **Then** ve cuántos hay, cuántos han salido, cuántos quedan,
   cuántos han fallado y cuántos se han omitido, y las cifras avanzan sin recargar.
2. **Given** un envío terminado con fallos, **When** los consulta, **Then** ve el nombre de cada persona, con el enlace a
   su cuenta, y qué pasó, nunca su dirección.
3. **Given** fallidos, **When** pulsa «Reintentar fallidos», **Then** vuelven a la cola solo esos.
4. **Given** correos omitidos, **When** mira el detalle, **Then** lee cuántos por cada motivo.

---

### User Story 7 - Respetar la preferencia al enviar, no al programar (Priority: P2)

Como persona que ha dicho que no, no recibo un envío que se programó cuando aún decía que sí.

**Why this priority**: el consentimiento vale en el momento de escribir, no unos días antes.

**Independent Test**: programar un envío, retirar un consentimiento antes de que empiece y otro con el envío en marcha.

**Acceptance Scenarios**:

1. **Given** un envío de novedades programado, **When** una persona desmarca la casilla antes de su hora, **Then** no lo
   recibe.
2. **Given** un envío ya empezado, **When** una persona que aún espera el suyo se da de baja, es suspendida o deja de ser
   socia, **Then** no lo recibe y consta como omitido con su motivo.
3. **Given** un envío programado, **When** alguien marca la casilla antes de su hora, **Then** sí lo recibe.

---

### User Story 8 - Enlazar una publicación del boletín (Priority: P3)

Como administrador añado al correo el enlace a algo que ya está publicado en Asociación.

**Why this priority**: ahorra escribir dos veces, pero el enlace también se puede pegar en el texto.

**Independent Test**: enlazar un acta de socios en un envío a socios y comprobar que el correo lleva su título y su enlace,
y nada de su contenido.

**Acceptance Scenarios**:

1. **Given** un borrador, **When** elige una publicación, **Then** el correo lleva su título y un enlace al área, nunca su
   texto ni su archivo.
2. **Given** una publicación para socios, **When** el envío es para antiguos socios o para todas las cuentas, **Then** no
   se puede enviar así y se dice por qué.
3. **Given** un envío programado, **When** su publicación se retira antes de la hora, **Then** no sale: vuelve a borrador y
   dice el motivo.

---

### User Story 9 - Detener un envío en marcha (Priority: P2)

Como administrador descubro un error y paro lo que aún no ha salido.

**Why this priority**: limita el daño de un error; decisión P45.

**Independent Test**: detener un envío con parte de los correos enviados y comprobar que no sale ninguno más.

**Acceptance Scenarios**:

1. **Given** un envío en curso, **When** pulsa «Detener» y confirma, **Then** no empieza a salir ningún otro correo, queda
   «Detenido» y dice cuántos salieron y cuántos no.
2. **Given** un envío detenido, **When** abre su ficha, **Then** no puede reanudarlo ni reintentarlo; puede duplicarlo, y
   se le avisa de que quienes ya lo recibieron lo recibirían otra vez.

---

### User Story 10 - Escribir a todos los socios cuando la asociación lo autorice (Priority: P2)

Como administrador mando información de la asociación a todos los socios con la cuota vigente, también a quien no quiere
novedades, una vez confirmada su base legal.

**Why this priority**: es la convocatoria de la asamblea; pero no puede usarse antes de validarla (P43).

**Independent Test**: intentar enviarlo con el ajuste apagado, encenderlo y enviarlo.

**Acceptance Scenarios**:

1. **Given** el ajuste apagado, que es como nace, **When** intenta enviar o programar una «Información a los socios»,
   **Then** se rechaza y se le dice dónde se activa y qué debe confirmar antes.
2. **Given** el ajuste encendido, **When** la envía, **Then** la reciben los socios vigentes con el correo confirmado,
   acepten o no las novedades, y nadie más.
3. **Given** ese tipo de envío, **When** elige la audiencia, **Then** solo puede elegir socios vigentes o los de una
   modalidad.
4. **Given** un envío de este tipo programado, **When** se apaga el ajuste antes de su hora, **Then** no sale: vuelve a
   borrador y dice el motivo.

### Edge Cases

- **Nadie ha marcado la casilla todavía**: el recuento es 0 y dice por qué. No se puede enviar.
- **Una persona cambia de correo con el envío en marcha**: lo recibe en la dirección de ese momento.
- **Una persona se da de baja de la web**: lo que esperaba se omite, y su dirección no queda en ningún sitio.
- **Cuentas invitadas que no se han activado**: no han confirmado su correo, así que no reciben ningún envío.
- **Socio con la membresía suspendida**: no es socio vigente ni antiguo socio. Solo le llegan las novedades para todas las
  cuentas, si las acepta.
- **Todos los destinatarios desaparecen entre la programación y la hora**: el envío termina con 0 destinatarios.
- **El servidor de correo no responde**: cada correo se reintenta con las esperas de siempre; el envío sigue «Enviando».
- **El servicio de correo está parado a la hora programada**: sale en cuanto vuelve, dentro del horario.
- **El área se apaga con envíos pendientes**: no sale ninguno, porque su enlace de baja no funcionaría.
- **La publicación enlazada se retira con el envío en marcha**: lo que falta sale sin su título ni su enlace.
- **Se cancela en el mismo instante en que empieza**: gana uno de los dos y el otro recibe el estado real.
- **Se guarda el perfil con una pestaña abierta desde antes de la baja**: se rechaza por anticuado; la baja no se deshace
  sola.
- **Se restaura una copia de seguridad con un envío a medias**: la copia no sabe qué salió después de hacerse. La guía de
  operación MUST decir cómo detenerlo antes de volver a encender el servicio de correo.
- **El cambio de hora**: las 9:00 y las 21:00 son siempre las peninsulares.

## Requirements *(mandatory)*

### Functional Requirements

**Contenido**

- **FR-001**: Solo la administración MUST poder crear, ver, enviar y gestionar envíos. Todo se crea en borrador.
- **FR-002**: Un envío MUST tener asunto (3 a 150 caracteres, en una línea), texto (hasta 10.000), tipo, audiencia y, si
  procede, una publicación enlazada. Un borrador MUST poder guardarse solo con el asunto; para enviarlo MUST hacer falta
  también el texto.
- **FR-003**: El texto MUST conservar sus párrafos y saltos de línea, y las direcciones web `http` y `https` que contenga
  MUST poder pulsarse. Todo lo demás MUST mostrarse tal cual, sin interpretar marcas ni código.
- **FR-004**: Cada correo MUST saludar por el nombre, llevar la identidad del Trail Peñasagra, decir por qué se recibe y
  enlazar al área. MUST poder verse antes una vista previa de lo guardado con ese mismo contenido.
- **FR-005**: Un borrador MUST poder borrarse, con confirmación. Lo programado, enviado, detenido o cancelado MUST no
  borrarse.
- **FR-006**: MUST poder mandarse una prueba de un borrador o de un programado a una dirección escrita en ese momento, con
  «[Prueba]» en el asunto y un enlace de baja sin efecto. MUST no cambiar el envío ni sus recuentos, y MUST limitarse a 10
  por hora y administrador.

**A quién**

- **FR-007**: Las audiencias MUST calcularse sobre las cuentas del área: socios vigentes, socios vigentes de una modalidad,
  antiguos socios (con la cuota caducada) y todas las cuentas. MUST no poder añadirse direcciones ni listas.
- **FR-008**: Un envío MUST ser de «Novedades» o de «Información a los socios». Las **novedades** MUST llegar solo a quien
  tenga marcada la casilla de comunicaciones. Al elegir el tipo MUST leerse para qué es cada uno.
- **FR-009**: La **información a los socios** MUST llegar solo a socios vigentes, con o sin la casilla, y MUST admitir solo
  las dos primeras audiencias.
- **FR-010**: La información a los socios MUST estar desactivada hasta que la administración la active en «Ajustes del
  área», donde MUST decirse qué hay que confirmar antes. Desactivada, MUST poder redactarse y probarse, pero no enviarse ni
  programarse. Apagarla MUST no parar un envío ya empezado.
- **FR-011**: MUST no escribirse nunca a una cuenta sin el correo confirmado, suspendida o dada de baja.
- **FR-012**: Antes de confirmar MUST verse cuántas personas lo recibirían en ese momento y cuántas de la audiencia quedan
  fuera por cada motivo, sin sus nombres. El recuento y los correos generados MUST salir de la **misma regla**.

**Cuándo**

- **FR-013**: Enviar y programar MUST exigir una confirmación que muestre el recuento. Si al confirmar es otro, MUST
  rechazarse con el nuevo. También MUST rechazarse sin confirmación si no se usa la pantalla.
- **FR-014**: Con 0 destinatarios MUST rechazarse el envío y la programación.
- **FR-015**: Los destinatarios MUST calcularse al empezar a enviar, no al programar.
- **FR-016**: MUST poder programarse a una fecha y una hora peninsulares futuras, a un año vista como máximo. MUST no salir
  nada antes.
- **FR-017**: Un programado MUST poder volver a borrador para editarlo. Un envío programado, en curso o terminado MUST no
  poder editarse.
- **FR-018**: Un programado MUST poder cancelarse mientras no haya empezado, también si espera al horario. Cancelado, MUST
  no salir.
- **FR-019**: Cualquier envío MUST poder duplicarse como borrador, sin fecha ni recuentos.

**Cómo sale**

- **FR-020**: Los correos de un envío MUST salir solo de 9:00 a 21:00, hora peninsular. Lo que falte MUST seguir a las 9:00
  siguientes. El panel MUST decirlo antes de confirmar cuando proceda. Las pruebas MUST salir al momento.
- **FR-021**: Cada destinatario MUST generar un único correo por envío, garantizado por la base de datos, y MUST recibirlo
  solo él, sin ver otras direcciones.
- **FR-022**: Un reinicio en cualquier punto MUST no perder ni duplicar destinatarios. Solo puede repetirse el correo que
  se estuviera entregando si el servicio muere en ese instante.
- **FR-023**: Los demás correos del área MUST salir siempre antes que los de un envío, también con uno en curso.
- **FR-024**: MUST haber un ritmo máximo por minuto, configurable en el servidor, que cuente todos los correos y solo haga
  esperar a los envíos.
- **FR-025**: Justo antes de cada correo MUST comprobarse otra vez FR-007 a FR-009 y FR-011. Si la persona ya no cumple,
  MUST omitirse y anotarse el motivo. MUST usarse su dirección y su nombre de ese momento.
- **FR-026**: Si a la hora de empezar la información a los socios está desactivada, o la publicación enlazada ya no se puede
  enlazar, MUST no salir nada: el envío MUST volver a borrador y decir el motivo.
- **FR-027**: Un envío en curso MUST poder detenerse, con confirmación. Desde ese momento MUST no empezar a salir ningún
  otro correo; el resto MUST constar como omitido. Un detenido MUST no poder reanudarse.

**Baja**

- **FR-028**: Todo correo de un envío MUST llevar en el texto un enlace para dejar de recibir las novedades, y los de
  novedades, además, la cabecera estándar de baja en un clic.
- **FR-029**: El enlace MUST funcionar sin sesión, MUST no caducar y MUST servir solo para eso. Un enlace alterado o
  inventado MUST rechazarse sin decir si la cuenta existe.
- **FR-030**: Abrir el enlace MUST no cambiar nada: la baja MUST confirmarse con un botón. La página MUST mostrar la
  dirección enmascarada y enlazar al perfil. Repetir la baja MUST dar el mismo resultado. Si la cuenta ya se dio de baja de
  la web, MUST decirse solo que no recibe nada.
- **FR-031**: La baja MUST desmarcar la casilla del perfil con su fecha, quedar en la auditoría y no afectar a la cuenta,
  a los avisos de la cuota ni a la información a los socios, y la página MUST decirlo. El perfil MUST explicar qué se
  recibe con la casilla y qué no depende de ella.

**Publicación enlazada**

- **FR-032**: MUST poder enlazarse una publicación publicada de la 023; el correo MUST llevar solo su título y su enlace.
  Una publicación para socios MUST admitirse solo en envíos a socios vigentes o de una modalidad.

**Seguimiento**

- **FR-033**: La sección «Comunicaciones» MUST listar los envíos con filtros por estado y tipo, búsqueda por asunto y
  páginas; cada fila MUST decir asunto, tipo, audiencia, cuándo, estado y recuentos. La ficha MUST mostrar destinatarios,
  enviados, pendientes, fallidos y omitidos por motivo, y actualizarse sola mientras sale.
- **FR-034**: MUST poder verse quién ha fallado, por su nombre y nunca por su dirección, y por qué. MUST poder reintentarse
  los fallidos de un envío terminado sin escribir a nadie más. MUST no haber píxeles, enlaces reescritos ni recuentos de
  apertura.
- **FR-035**: Crear, editar, borrar, programar, volver a borrador, cancelar, empezar, detener, reintentar, duplicar y
  probar MUST quedar en la auditoría con su autor, o «sistema», sin direcciones ni el texto.

**Transversales**

- **FR-036**: Las direcciones del panel MUST exigir su sesión y las escrituras, además, CSRF y Origin. Toda modificación con
  datos anticuados MUST rechazarse por conflicto. Con el área apagada MUST responder 404 y MUST no salir ningún envío.
- **FR-037**: El código del enlace de baja y las direcciones MUST no aparecer en registros técnicos ni en errores. Las
  respuestas públicas de la web MUST no cambiar.
- **FR-038**: Los avisos de la cuota y los demás correos MUST seguir igual, y los recuentos de correo del resumen MUST no
  mezclarlos con los envíos.
- **FR-039**: La feature MUST arrancar sin envíos. MUST no inventarse el texto legal del pie.
- **FR-040**: Las pantallas nuevas o ampliadas MUST resolver vacío, carga, error con Reintentar, sesión caducada y acceso
  denegado; funcionar con teclado; cumplir AA; no desbordar a 360, 768, 1024 y 1440 px; y usar ortografía española
  correcta. Las pantallas aprobadas MUST quedar igual salvo en lo previsto.

### Key Entities

- **Envío**: lo que la asociación escribe a muchas personas: asunto, texto, tipo, audiencia, publicación enlazada, fecha y
  estado (borrador, programado, enviando, enviado, detenido o cancelado).
- **Correo** (013): cada mensaje de la cola. Uno de un envío sabe de cuál es y, si no sale, por qué.
- **Cuenta y socio** (013, 014): no cambian. La casilla de comunicaciones y la vigencia deciden quién recibe.
- **Enlace de baja**: un código propio de cada cuenta que solo sirve para dejar las novedades.
- **Ajustes del área** (017): ganan el permiso para la información a los socios.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Un administrador redacta, prueba y manda un envío en menos de 3 minutos, sin contar lo que tarda en escribir.
- **SC-002**: Una persona deja de recibir novedades en menos de 15 segundos y dos toques desde el correo, sin contraseña.
- **SC-003**: En todas las combinaciones de situación de la cuenta, casilla, tipo y audiencia, el recuento mostrado, los
  correos generados y los entregados coinciden.
- **SC-004**: En un envío a 200 personas con el servicio de correo reiniciado a medias, cada una recibe exactamente uno.
- **SC-005**: Un correo de cuenta pedido durante un envío sale antes que el siguiente correo del envío.
- **SC-006**: En ningún minuto salen más correos de un envío de los que permite el ritmo máximo.
- **SC-007**: El 100 % de quienes retiran su consentimiento antes de que salga su correo no lo reciben.
- **SC-008**: Con 5.000 cuentas y 200 envíos, el recuento, la lista y una ficha se muestran en menos de un segundo.
- **SC-009**: Las respuestas públicas de la web y los correos que ya existían son idénticos antes y después.
- **SC-010**: Las pantallas nuevas o ampliadas tienen 0 incumplimientos AA y ningún desbordamiento horizontal. En las
  aprobadas, las capturas de antes y después solo cambian en lo previsto.

## Assumptions

- **Pendiente de la asociación**, para usarlo en producción y no para construirlo: la validación legal (consentimiento,
  base para escribir a los socios y texto del pie con la identidad del remitente) y la configuración del dominio de correo
  para envíos numerosos (SPF, DKIM y DMARC). Hasta entonces se prueba contra el buzón de desarrollo.
- **Los avisos de la cuota se quedan donde están**, en «Avisos»: es una pantalla aprobada y su dirección no cambia. La
  lámina los reúne en una sola sección; aquí son dos entradas vecinas del menú.
- **Ritmo máximo**: 30 por minuto mientras no se conozca el límite del proveedor.
- **Las respuestas** llegan a la dirección remitente configurada; no hay buzón de entrada en el panel.
- **Lámina 10**: «358 inscritos», «1.245 contactos» y «12 empresas» son inventados. No existen esas audiencias.
- **Fuera de alcance**: listas externas, inscritos, empresas, editor visual, plantillas, imágenes, adjuntos, envíos
  recurrentes, segmentación avanzada, estadísticas de apertura, SMS y notificaciones en el móvil.
- **Volumen**: cientos de cuentas y unos pocos envíos al mes; se comprueba con miles.
