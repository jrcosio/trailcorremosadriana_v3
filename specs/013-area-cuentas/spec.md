# Feature Specification: Cuentas de corredor, acceso y armazón del Área Peñasagra

**Feature Branch**: `013-area-cuentas`

**Created**: 2026-12-20

**Status**: Draft

**Input**: User description: "Feature 013 «area-cuentas»: cuentas de corredor, acceso y armazón
del Área Peñasagra. Una persona debe poder crear una cuenta gratuita en la web del Trail
Peñasagra con su nombre, apellidos, correo y contraseña; confirmar su correo con un enlace (y
reenviarlo); entrar y salir; recuperar la contraseña con un enlace de un solo uso; y mantener su
perfil (teléfono, tallas opcionales de camiseta y sudadera, preferencia de comunicaciones y
consentimiento para figurar en listados, ambos desactivados de partida), cambiar su correo
verificando la dirección nueva, cambiar su contraseña y darse de baja. Al abrir un enlace privado
sin sesión, la web pide acceso y devuelve a ese destino al entrar. La confirmación del correo es
la condición para lo que vendrá después (Pasaporte y contratación de la cuota). La web gana un
acceso «Área Peñasagra» en la cabecera y en el menú móvil; «Inscripciones» conserva su destino.
El área presenta cinco destinos estables (Mi perfil y carnet, Artículos exclusivos, Pasaporte,
Quedadas y Asociación); los que aún no existen lo indican. Con sesión gratuita se explica qué
habilita la cuota. Las cuentas de corredor son independientes de las del panel: un registro
público nunca crea un administrador, las dos sesiones conviven y ninguna abre el ámbito de la
otra. Los formularios de registro, reenvío y recuperación no revelan si un correo existe. El
sistema envía correos transaccionales que sobreviven a reinicios y no se duplican. El
administrador, desde una sección nueva «Área Peñasagra» del panel actual, localiza cuentas, ve su
ficha, las suspende o reactiva con motivo y consulta el registro de acciones sensibles. El área
puede mantenerse apagada por configuración hasta que la asociación apruebe su apertura. Detalle
funcional y técnico: docs/socios/features/013-area-cuentas.md y docs/socios/BASE_COMUN.md.
Decisiones del propietario: P14 a P17 en docs/referencia/DISCREPANCIAS.md."

Documentos de origen: [ficha de la feature](../../docs/socios/features/013-area-cuentas.md),
[base común del área](../../docs/socios/BASE_COMUN.md) y
[roadmap del área](../../docs/socios/ROADMAP.md). Láminas de referencia (ilustran el recorrido,
no el diseño): [01 · Cuenta](../../docs/socios/imagen_mockup/01-cuenta.png) y
[02 · Carnet](../../docs/socios/imagen_mockup/02-carnet.png) (solo «Editar perfil»).

## Clarifications

### Session 2026-12-20

Decisiones de producto del §13 de la ficha, preguntadas al propietario con la recomendación de la
ficha. Se registran como P18–P21 en `docs/referencia/DISCREPANCIAS.md`.

- Q: ¿Dónde va el botón «Área Peñasagra» de la cabecera pública? → A: por encima de 1000 px,
  botón secundario junto a «INSCRIPCIONES»; hasta 1000 px, dentro del desplegable, sin cambiar
  la barra móvil. Con sesión dice «Mi área» (P18; FR-031, US7).
- Q: ¿Cuánto dura la sesión de un corredor? → A: 30 días fijos desde que entra, sin renovación
  deslizante y revocable (P19; FR-012, US3-9).
- Q: ¿Qué política de contraseña se exige a los corredores? → A: entre 10 y 128 caracteres, sin
  reglas de composición, y distinta del correo (P20; FR-003, US1-3).
- Q: ¿Cómo funciona la baja que pide un corredor? → A: inmediata, confirmada con la contraseña;
  revoca las sesiones, anonimiza los datos personales y conserva la fila (P21; FR-025, US9).

Cerradas con la recomendación de la ficha, sin pregunta porque no son de producto (ROADMAP §3.4).
Se recogen en «Assumptions»:

- la caducidad de los enlaces: 48 h, 1 h y 24 h;
- el acceso limitado de la cuenta sin verificar;
- las tallas XS–XXL opcionales.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Crear una cuenta gratuita (Priority: P1)

Una persona que visita la web crea su cuenta del Área Peñasagra con su nombre, sus apellidos, su
correo y una contraseña, y acepta las condiciones del área. La web le pide que revise su correo,
donde recibe un enlace para confirmar la dirección. La cuenta existe desde ese momento, pero sin
verificar.

**Why this priority**: es la puerta de todo el área. Sin cuenta no hay socios, ni Pasaporte, ni
quedadas.

**Independent Test**: registrarse en `/area-penasagra/registro`, comprobar que el correo llega al
buzón de desarrollo y que la cuenta figura como «sin verificar» en el panel.

**Acceptance Scenarios**:

1. **Given** un visitante en `/area-penasagra/registro`, **When** rellena nombre, apellidos,
   correo y una contraseña válida, acepta las condiciones y envía, **Then** ve «Revisa tu correo»
   y recibe un correo con un enlace para confirmar la dirección.
2. **Given** un correo que ya tiene cuenta, **When** alguien se registra con él, **Then** la web
   responde exactamente igual que con un alta nueva, no se crea una segunda cuenta, la contraseña
   de la cuenta existente no cambia y esa dirección recibe un aviso «Ya tienes una cuenta» con el
   enlace de acceso.
3. **Given** una contraseña de menos de 10 caracteres, de más de 128 o igual al correo, **When**
   se envía el formulario, **Then** se muestra un error que nombra el campo y no se crea nada.
4. **Given** un correo escrito con mayúsculas o espacios alrededor, **When** se registra,
   **Then** se guarda sin espacios y en minúsculas, y cuenta como el mismo correo que su versión
   en minúsculas.
5. **Given** el formulario sin aceptar las condiciones, **When** se envía, **Then** se pide
   aceptarlas y no se crea nada.
6. **Given** muchos registros seguidos desde la misma conexión, **When** se supera el límite,
   **Then** la web pide esperar e indica cuánto.
7. **Given** una cuenta de corredor recién creada, **When** se intenta entrar con ella en el panel
   de administración, **Then** el panel la rechaza: un registro público nunca crea un
   administrador.

---

### User Story 2 - Confirmar el correo o reenviar el enlace (Priority: P1)

La persona registrada abre el enlace del correo y su dirección queda confirmada. Si el enlace
caducó o lo perdió, pide otro.

**Why this priority**: la confirmación del correo es la condición de todo lo que vendrá después
(Pasaporte, cuota, quedadas) y la única prueba de que la dirección es suya.

**Independent Test**: abrir el enlace una vez (verifica), abrirlo una segunda vez (informa de que
ya se usó), reenviar (llega uno nuevo e invalida el anterior).

**Acceptance Scenarios**:

1. **Given** un enlace de verificación vigente, **When** se abre, **Then** el correo queda
   confirmado, la página lo dice y el enlace desaparece de la barra de direcciones.
2. **Given** un enlace ya usado, **When** se abre otra vez, **Then** la página informa de que ya
   se usó y no cambia nada.
3. **Given** un enlace de más de 48 horas, **When** se abre, **Then** la página informa de que ha
   caducado y ofrece pedir otro.
4. **Given** una cuenta sin verificar, **When** se pide reenviar el enlace, **Then** llega un
   enlace nuevo y el anterior deja de servir.
5. **Given** la pantalla de reenvío sin sesión, **When** se escribe un correo, exista o no, **Then**
   la respuesta es la misma.
6. **Given** una cuenta sin verificar con la sesión iniciada, **When** abre su inicio, **Then** ve
   el aviso «Confirma tu correo» con «Reenviar» y la opción «Usar otro correo».

---

### User Story 3 - Entrar, ver el inicio y salir (Priority: P1)

El corredor entra con su correo y su contraseña, ve su inicio y cierra la sesión. Si abrió un
enlace privado del área sin sesión, la web le pide acceso y, al entrar, le lleva a ese enlace.

**Why this priority**: junto con las dos anteriores forma el recorrido mínimo útil (MVP):
registro, verificación y acceso.

**Independent Test**: abrir `/area-penasagra/perfil` sin sesión; la web lleva a
`/area-penasagra/acceso` y, tras entrar, al perfil.

**Acceptance Scenarios**:

1. **Given** credenciales correctas de una cuenta verificada, **When** entra, **Then** ve su
   inicio: saludo con su nombre, resumen del perfil, el bloque «Hazte socio» (que explica qué
   habilita la cuota y avisa de que la contratación aún no está disponible) y los cinco destinos
   del área. Los destinos que aún no existen dicen «Disponible próximamente», sin enlace roto.
2. **Given** un correo inexistente o una contraseña incorrecta, **When** intenta entrar, **Then**
   recibe el mismo mensaje genérico en los dos casos.
3. **Given** una cuenta sin verificar, **When** entra, **Then** puede hacerlo, pero solo ve su
   inicio con el aviso de verificación. El resto del área le pide confirmar el correo.
4. **Given** una cuenta suspendida por la administración, **When** acierta la contraseña,
   **Then** no entra y recibe un mensaje claro de que su cuenta está suspendida.
5. **Given** `/area-penasagra/perfil` abierto sin sesión, **When** la persona entra desde la
   pantalla de acceso, **Then** vuelve a `/area-penasagra/perfil`.
6. **Given** un destino de retorno que no es una página del área (otra web, el panel o una ruta
   mal formada), **When** se entra, **Then** se ignora y se va al inicio del área.
7. **Given** una sesión de corredor y otra del panel en el mismo navegador, **When** se cierra una
   de ellas, **Then** la otra sigue abierta.
8. **Given** muchos intentos fallidos desde la misma conexión, **When** se supera el límite,
   **Then** la web pide esperar e indica cuánto.
9. **Given** una sesión de más de 30 días, **When** se usa, **Then** la web pide entrar de nuevo,
   aunque se haya usado a diario.

---

### User Story 4 - Recuperar la contraseña (Priority: P1)

Quien olvidó su contraseña pide un enlace, lo abre y elige una nueva. Todas las sesiones abiertas
de esa cuenta dejan de valer.

**Why this priority**: sin recuperación, una contraseña olvidada deja la cuenta inaccesible y
obliga a intervenir a la organización.

**Independent Test**: pedir el enlace, completar el cambio y comprobar que una sesión abierta
antes deja de funcionar. Un enlace caducado o usado no cambia nada.

**Acceptance Scenarios**:

1. **Given** la pantalla «Recuperar contraseña», **When** se pide el enlace para un correo,
   **Then** la respuesta es la misma tanto si el correo tiene cuenta como si no. Si la tiene y la
   cuenta está activa, recibe un enlace válido durante una hora.
2. **Given** un enlace vigente, **When** se escribe y se confirma una contraseña nueva válida,
   **Then** la contraseña cambia, todas las sesiones de la cuenta se cierran y se puede entrar con
   la nueva.
3. **Given** un enlace caducado o ya usado, **When** se intenta cambiar la contraseña, **Then**
   no cambia nada y la página lo explica y ofrece pedir otro.
4. **Given** dos peticiones seguidas, **When** se usa el primer enlace, **Then** no sirve: solo
   vale el último.
5. **Given** que la nueva contraseña y su confirmación no coinciden, **When** se envía, **Then**
   se avisa antes de enviar nada.

---

### User Story 5 - Mantener el perfil (Priority: P2)

El corredor verificado actualiza sus datos: nombre, apellidos, teléfono, tallas de camiseta y
sudadera, si acepta recibir comunicaciones y si consiente figurar en listados.

**Why this priority**: los datos del perfil son los que usarán la cuota, el carnet, las quedadas
y los artículos. Pueden empezar a mantenerse antes de que existan esos módulos.

**Independent Test**: guardar cambios, recargar y verlos; editar en dos pestañas y comprobar que
la segunda no sobrescribe la primera.

**Acceptance Scenarios**:

1. **Given** el perfil de una cuenta verificada, **When** cambia sus datos y guarda, **Then** ve
   «Cambios guardados» y, al recargar, los datos nuevos.
2. **Given** una cuenta recién creada, **When** abre el perfil, **Then** las casillas de
   comunicaciones y de listados están desactivadas. Al activarlas, queda registrado cuándo se
   dio cada consentimiento.
3. **Given** el perfil abierto en dos pestañas, **When** guarda en una y después en la otra,
   **Then** la segunda muestra que otra edición ha cambiado los datos y no sobrescribe nada.
4. **Given** un teléfono con letras o demasiado corto, **When** se guarda, **Then** se muestra un
   error que nombra el campo.
5. **Given** las tallas, **When** se eligen, **Then** solo se admiten XS, S, M, L, XL, XXL o
   ninguna.
6. **Given** una cuenta sin verificar, **When** abre el perfil, **Then** ve que debe confirmar el
   correo para editarlo, con «Reenviar» y «Usar otro correo».

---

### User Story 6 - Cambiar el correo o la contraseña (Priority: P2)

El corredor cambia su correo confirmando la dirección nueva, o cambia su contraseña conociendo la
actual.

**Why this priority**: el correo es la identidad de la cuenta y el canal de todos los avisos.
Cambiarlo sin confirmar permitiría secuestrar la cuenta o perder el acceso.

**Independent Test**: pedir el cambio de correo; el correo no cambia hasta abrir el enlace enviado
a la dirección nueva, y la antigua recibe un aviso.

**Acceptance Scenarios**:

1. **Given** una cuenta verificada, **When** pide cambiar el correo con su contraseña, **Then**
   la dirección nueva recibe un enlace válido 24 horas, la antigua recibe un aviso y el correo de
   la cuenta no cambia todavía.
2. **Given** ese enlace, **When** se abre, **Then** el correo de la cuenta pasa a ser el nuevo, ya
   confirmado, y para entrar se usa a partir de entonces el nuevo.
3. **Given** que, entre la petición y la confirmación, otra cuenta se ha registrado con la
   dirección nueva, **When** se abre el enlace, **Then** la confirmación falla con un mensaje y el
   correo no cambia.
4. **Given** una contraseña actual incorrecta, **When** pide el cambio de correo o de contraseña,
   **Then** se muestra un error y no se envía ni se cambia nada.
5. **Given** una petición de cambio a una dirección que ya usa otra cuenta, **When** se envía,
   **Then** la respuesta es la misma que con una dirección libre, y a esa dirección no le llega
   ningún enlace para quedarse con ella.
6. **Given** un cambio de contraseña con la actual correcta, **When** se guarda, **Then** la
   contraseña cambia, las demás sesiones de la cuenta se cierran y la actual sigue abierta.
7. **Given** una cuenta sin verificar que escribió mal su correo, **When** usa «Usar otro
   correo», **Then** sigue el mismo recorrido: la dirección nueva recibe el enlace y, al abrirlo,
   la cuenta queda verificada con ella. La dirección mal escrita no recibe ningún aviso.

---

### User Story 7 - Acceso «Área Peñasagra» en la cabecera (Priority: P2)

Cualquier visitante encuentra el acceso al área en la cabecera de la web y en el menú móvil. El
botón «Inscripciones» sigue llevando a donde llevaba.

**Why this priority**: sin acceso visible, nadie encuentra el área. La cabecera es una pantalla
aprobada y ajustada al píxel, así que el cambio se limita a lo decidido (P18).

**Independent Test**: capturas a 320, 360, 768, 1024 y 1440 px. La cabecera solo cambia donde se
ha decidido, y `/inscripciones` sigue igual.

**Acceptance Scenarios**:

1. **Given** una ventana de más de 1000 px, **When** se carga cualquier página pública, **Then**
   aparece un botón secundario «Área Peñasagra» junto a «INSCRIPCIONES».
2. **Given** una ventana de 1000 px o menos, **When** se abre el menú, **Then** «Área Peñasagra»
   figura dentro del desplegable, y la barra superior (logotipo, «INSCRIPCIONES» y botón del menú)
   no cambia.
3. **Given** una sesión de corredor iniciada, **When** se ve la cabecera, **Then** el acceso dice
   «Mi área».
4. **Given** el área apagada por configuración, **When** se carga la web, **Then** el acceso no
   aparece, la cabecera queda exactamente como antes y las páginas del área responden «no
   encontrada».
5. **Given** cualquier ancho entre 320 y 1440 px, **When** se carga una página, **Then** no hay
   desplazamiento horizontal.

---

### User Story 8 - Gestionar cuentas desde el panel (Priority: P2)

El administrador abre la sección «Área Peñasagra» del panel actual. Allí localiza una cuenta, ve
su ficha, la suspende o la reactiva con un motivo, reenvía la verificación y consulta el registro
de acciones sensibles.

**Why this priority**: la organización necesita poder atender a quien no recibe el correo y
cortar el acceso de una cuenta mal usada.

**Independent Test**: suspender una cuenta con sesión abierta. En su siguiente petición la sesión
deja de valer, y la acción figura en la auditoría con su motivo.

**Acceptance Scenarios**:

1. **Given** el panel con la sesión de administración, **When** se abre la barra lateral,
   **Then** aparece el grupo «ÁREA PEÑASAGRA», con Resumen, Cuentas y Auditoría.
2. **Given** la lista de cuentas, **When** se busca por nombre, apellidos o correo y se filtra por
   estado o verificación, **Then** se ve la página de resultados con el total, en orden estable y
   sin cargar todas las cuentas de golpe.
3. **Given** una cuenta, **When** se abre su ficha, **Then** se ven sus datos, su estado, si está
   verificada, cuántas sesiones activas tiene y sus últimas acciones auditadas, nunca su
   contraseña ni sus enlaces.
4. **Given** una cuenta activa con sesión abierta, **When** se suspende con motivo y confirmación,
   **Then** su sesión deja de valer en la siguiente petición y la acción queda en la auditoría.
5. **Given** una cuenta suspendida, **When** se reactiva con motivo, **Then** puede volver a
   entrar y la acción queda en la auditoría.
6. **Given** una cuenta sin verificar, **When** se reenvía la verificación desde la ficha,
   **Then** la cuenta recibe un enlace nuevo y la acción queda en la auditoría.
7. **Given** dos administradores sobre la misma ficha, **When** el segundo suspende con datos
   viejos, **Then** recibe un conflicto y no se pisa la acción del primero.
8. **Given** el resumen del área, **When** se abre, **Then** muestra las cuentas registradas y
   verificadas, los correos pendientes y fallidos y el último envío correcto.
9. **Given** la auditoría, **When** se filtra por entidad, actor o fechas, **Then** se ve la página
   de resultados con el total.
10. **Given** una sesión de corredor, **When** intenta abrir el panel o sus datos, **Then** se le
    deniega el acceso.

---

### User Story 9 - Darse de baja (Priority: P3)

El corredor da de baja su cuenta desde el perfil, confirmándolo con su contraseña.

**Why this priority**: es un derecho de la persona y una obligación de privacidad. Pocas cuentas
lo usarán en el arranque.

**Independent Test**: dar de baja una cuenta; ya no se puede entrar con ella, sus datos
personales quedan anonimizados y la auditoría lo registra.

**Acceptance Scenarios**:

1. **Given** el perfil, **When** confirma la baja con su contraseña, **Then** la sesión se
   cierra, se vuelve a la web y ya no se puede entrar con esa cuenta.
2. **Given** una cuenta dada de baja, **When** se mira en el panel, **Then** su nombre, apellidos,
   teléfono y correo están anonimizados, la fila se conserva y la auditoría registra la baja sin
   datos personales.
3. **Given** una contraseña incorrecta, **When** se confirma la baja, **Then** no se hace nada.
4. **Given** un correo cuya cuenta se dio de baja, **When** alguien se registra con él, **Then**
   se crea una cuenta nueva e independiente.
5. **Given** una cuenta sin verificar, **When** pide la baja, **Then** también puede darse de
   baja.

---

### User Story 10 - El correo sale una sola vez y se recupera tras un reinicio (Priority: P3)

El operador comprueba que los correos salen, que un reinicio del servicio de envío no los pierde
ni los duplica, y cuándo fue el último envío correcto.

**Why this priority**: sin correo fiable no hay verificación ni recuperación. Es parte de los
cimientos que reutilizan las features siguientes.

**Independent Test**: parar el servicio de envío, registrar una cuenta y arrancarlo. El correo
sale una sola vez y el registro de procesos muestra el último éxito.

**Acceptance Scenarios**:

1. **Given** el servicio de envío parado, **When** se registra una cuenta y después se arranca,
   **Then** el correo de verificación sale una sola vez.
2. **Given** un fallo pasajero del servidor de correo, **When** se intenta enviar, **Then** se
   reintenta con esperas crecientes. Tras el máximo de intentos queda como fallido y figura en el
   resumen del panel.
3. **Given** un correo enviado, **When** se consulta la cola, **Then** ya no conserva el enlace
   que contenía.
4. **Given** el operador, **When** lanza la orden de correo de prueba, **Then** el correo llega al
   buzón indicado.
5. **Given** una operación que falla y se deshace, **When** termina, **Then** no queda ningún
   correo suyo en la cola.

---

### Edge Cases

- Un registro concurrente con el mismo correo desde dos pestañas: se crea una sola cuenta y las
  dos respuestas son iguales.
- Un enlace abierto con el correo ya verificado por otro enlace: informa de que ya está
  confirmado, sin error.
- Un enlace de verificación de una cuenta dada de baja o suspendida: no verifica nada y responde
  como enlace no válido.
- Pedir recuperación para una cuenta suspendida o dada de baja: respuesta uniforme y ningún
  enlace.
- Un token manipulado, vacío o demasiado largo: «enlace no válido», sin errores internos.
- La sesión caduca mientras se edita el perfil: al guardar, la pantalla explica que la sesión ha
  caducado y permite volver a entrar y regresar al perfil sin perder la ruta.
- La API no responde: cada pantalla muestra un error con «Reintentar».
- Una cuenta suspendida con la sesión abierta en otra pestaña: su siguiente petición responde «sin
  sesión» y la pantalla lo explica.
- El correo de la cuenta cambia mientras hay un enlace de recuperación pendiente: el enlace sigue
  siendo de la cuenta, no de la dirección.
- Un destino de retorno del tipo `//otra-web.com`, `/\otra`, `/area-penasagra/../admin`,
  `javascript:` o una URL absoluta: se descarta.
- Varios cambios de correo seguidos: solo vale el último enlace.
- Un registro con el área apagada: todo el área y sus datos responden «no encontrada».
- El servicio de envío muere a mitad de un lote: los correos reclamados y no enviados vuelven a la
  cola cuando vence su plazo de posesión.

## Requirements *(mandatory)*

### Functional Requirements

**Cuenta y registro**

- **FR-001**: El sistema MUST permitir crear una cuenta de corredor con nombre, apellidos, correo,
  contraseña y aceptación de las condiciones del área. Las cuentas de corredor son independientes
  de las de administración: un registro nunca crea ni amplía una cuenta del panel.
- **FR-002**: El correo MUST guardarse sin espacios alrededor y en minúsculas, y ser único entre
  las cuentas que no se han dado de baja.
- **FR-003**: La contraseña MUST tener entre 10 y 128 caracteres, sin reglas de composición, y
  ser distinta del correo (decisión P20).
- **FR-004**: El registro con un correo que ya tiene cuenta MUST responder igual que un alta nueva
  (mismo estado, mismo mensaje y tiempo comparable). A esa dirección se envía un aviso «ya tienes
  una cuenta» con el enlace de acceso.
- **FR-005**: El sistema MUST guardar qué versión de las condiciones se aceptó y cuándo. Mientras
  la asociación no apruebe los textos legales, el formulario lo indica y la versión guardada es
  «pendiente».

**Verificación del correo**

- **FR-006**: Tras el registro, el sistema MUST enviar un enlace de verificación de un solo uso,
  válido 48 horas. Emitir uno nuevo invalida los anteriores del mismo propósito.
- **FR-007**: La persona MUST poder reenviar el enlace con la sesión iniciada o escribiendo su
  correo. La respuesta sin sesión es la misma exista o no la cuenta.
- **FR-008**: Abrir un enlace usado, caducado o no válido MUST no cambiar nada y explicar el
  motivo, con la opción de pedir otro.

**Acceso y sesiones**

- **FR-009**: El acceso MUST responder con un único mensaje genérico ante cualquier error de
  credenciales, y tardar lo mismo exista o no la cuenta.
- **FR-010**: Una cuenta sin verificar MUST poder entrar, pero solo ver su inicio con el aviso de
  verificación, reenviar el enlace, cambiar el correo, darse de baja y cerrar la sesión.
- **FR-011**: Una cuenta suspendida MUST no poder entrar. Tras acertar la contraseña recibe un
  mensaje claro de suspensión.
- **FR-012**: La sesión de corredor MUST caducar a los 30 días de entrar, sin renovarse con el
  uso, y ser revocable (decisión P19).
- **FR-013**: Las sesiones de corredor y de administración MUST convivir en el mismo navegador
  sin interferir: cerrar una no cierra la otra, y ninguna da acceso al ámbito de la otra. Las
  cookies de la sesión de corredor MUST cumplir tres condiciones:
  - el identificador de sesión no es legible por scripts;
  - las cookies solo viajan en peticiones del propio sitio;
  - en producción solo viajan por HTTPS.

  El servidor guarda solo una huella del identificador.
- **FR-014**: El registro, el acceso, el reenvío, la recuperación y la verificación MUST tener
  límites de intentos persistentes, independientes de los del panel. Al superarlos se indica el
  tiempo de espera.
- **FR-015**: Al abrir una página privada del área sin sesión, la web MUST llevar a la pantalla de
  acceso y, al entrar, volver a esa página. Solo se acepta como destino una ruta interna del
  área; cualquier otro valor se descarta.

**Recuperación de la contraseña**

- **FR-016**: La petición de recuperación MUST responder igual exista o no la cuenta. Solo una
  cuenta activa recibe un enlace de un solo uso, válido una hora.
- **FR-017**: Completar el restablecimiento MUST cerrar todas las sesiones de la cuenta.

**Perfil**

- **FR-018**: Una cuenta verificada MUST poder editar nombre, apellidos, teléfono (opcional, con
  formato laxo), talla de camiseta y de sudadera (XS, S, M, L, XL, XXL o ninguna), preferencia de
  comunicaciones y consentimiento para figurar en listados.
- **FR-019**: Las dos casillas de consentimiento MUST partir desactivadas y guardar la fecha de
  cada cambio.
- **FR-020**: La edición del perfil MUST detectar ediciones concurrentes: si los datos cambiaron
  desde que se abrieron, se rechaza el guardado con un mensaje y sin sobrescribir.

**Cambio de correo y de contraseña**

- **FR-021**: El cambio de correo MUST pedir la contraseña actual y enviar a la dirección nueva un
  enlace de un solo uso, válido 24 horas. El correo de la cuenta no cambia hasta confirmarlo.
  Solo se avisa a la dirección antigua si estaba verificada.
- **FR-022**: Al confirmar, MUST comprobarse de nuevo que la dirección nueva sigue libre. Si no,
  la confirmación falla con un mensaje y nada cambia.
- **FR-023**: Una petición de cambio a una dirección ocupada MUST responder igual que a una libre
  y no enviar a esa dirección ningún enlace que permita quedarse con ella.
- **FR-024**: El cambio de contraseña MUST pedir la actual y cerrar las demás sesiones de la
  cuenta, conservando la actual.

**Baja**

- **FR-025**: La baja MUST ser inmediata, confirmada con la contraseña (decisión P21). Cierra
  todas las sesiones e invalida los enlaces pendientes. Nombre, apellidos, teléfono, tallas y
  correo quedan anonimizados; el correo pasa a un valor único que no puede recibir correo ni
  usarse para entrar. Se conserva la fila para la integridad del historial y se registra en la
  auditoría.
- **FR-026**: Los correos de la cola asociados a una cuenta dada de baja MUST dejar de enviarse y
  perder la dirección y los datos personales.

**Área y navegación**

- **FR-027**: El inicio del área sin sesión MUST explicar qué es el área y ofrecer «Acceder» y
  «Crear cuenta».
- **FR-028**: El inicio con sesión MUST mostrar el saludo, el aviso de verificación si procede,
  un resumen del perfil, el bloque «Hazte socio» y la navegación a los cinco destinos, en este
  orden: Mi perfil y carnet, Artículos exclusivos, Pasaporte, Quedadas y Asociación. Los
  destinos que aún no existen indican «Disponible próximamente», sin enlace. «Hazte socio»
  explica qué habilita la cuota y avisa de que la contratación aún no está disponible, sin
  precios ni condiciones inventados.
- **FR-029**: Las páginas del área MUST quedar fuera de los buscadores y no cargar recursos
  externos. Las páginas que reciben un enlace con token MUST retirarlo de la barra de direcciones
  y no enviarlo a terceros.
- **FR-030**: Cada pantalla del área MUST resolver cinco estados: vacío, carga, error recuperable
  con «Reintentar», sesión caducada (permite volver a entrar y regresar a la misma pantalla) y
  acceso denegado.

**Cabecera de la web**

- **FR-031**: La cabecera pública MUST mostrar «Área Peñasagra» como botón secundario junto a
  «INSCRIPCIONES» por encima de 1000 px y dentro del menú desplegable hasta 1000 px. La barra
  móvil no cambia. Con sesión de corredor, el texto pasa a ser «Mi área» (decisión P18).
- **FR-032**: «INSCRIPCIONES» MUST conservar su destino y su aspecto. El resto de la cabecera no
  cambia.

**Panel de administración**

- **FR-033**: El panel MUST incluir un grupo «ÁREA PEÑASAGRA» con Resumen, Cuentas y Auditoría,
  que usa los datos reales del servidor, por páginas. En la vista de demostración del panel, esas
  secciones muestran un aviso y no consultan ni guardan nada.
- **FR-034**: La lista de cuentas MUST permitir buscar por nombre, apellidos o correo y filtrar
  por estado y verificación, con paginación, total y orden estable.
- **FR-035**: La ficha MUST mostrar los datos de la cuenta, su estado, su verificación, el número
  de sesiones activas y las últimas acciones auditadas, sin contraseña, huellas ni enlaces.
- **FR-036**: Suspender y reactivar MUST exigir motivo y confirmación, detectar conflictos de
  edición y quedar en la auditoría. Suspender cierra las sesiones activas.
- **FR-037**: Reenviar la verificación desde la ficha MUST quedar en la auditoría.
- **FR-038**: El resumen MUST mostrar las cuentas registradas y verificadas, los correos
  pendientes y fallidos y el último envío correcto del servicio de correo.
- **FR-039**: La auditoría MUST poder consultarse con filtros (entidad, identificador, tipo de
  actor y fechas), por páginas y con total.

**Correo transaccional**

- **FR-040**: Los correos MUST encolarse en la misma operación que los origina: si la operación
  se deshace, el correo no existe. Se envían después, desde un servicio independiente que
  sobrevive a reinicios.
- **FR-041**: Un correo enviado MUST no reenviarse. Los fallos pasajeros se reintentan con
  esperas crecientes hasta un máximo, tras el que el correo queda como fallido.
- **FR-042**: Tras el envío, MUST borrarse de la cola cualquier dato que contenga un enlace con
  token.
- **FR-043**: El servicio de envío MUST registrar su último intento, su último éxito y su último
  error.
- **FR-044**: El operador MUST disponer de una orden para procesar la cola y otra para enviar un
  correo de prueba.
- **FR-045**: Los correos MUST llevar texto plano y HTML con la identidad del Trail Peñasagra, el
  nombre del destinatario, las fechas en hora peninsular y el enlace al área.

**Auditoría**

- **FR-046**: El sistema MUST registrar las acciones sensibles en la misma operación: suspensión,
  reactivación, reenvío por la administración, restablecimiento y cambio de contraseña, cambio de
  correo y baja. Cada registro guarda el actor (administración, cuenta o sistema), la acción, la
  entidad, el motivo y los datos mínimos, sin secretos.

**Conmutador del área**

- **FR-047**: Una opción de configuración MUST encender o apagar el área. Apagada, no aparece el
  acceso de la cabecera ni el grupo del panel, y todas las páginas y datos del área responden «no
  encontrada». En producción, el área no puede encenderse sin la configuración de correo y la
  versión de las condiciones.

**Privacidad y compatibilidad**

- **FR-048**: Los contenidos públicos de la web MUST no incluir ningún dato del área. Las URLs
  públicas existentes, sus contenidos y su respuesta «no encontrada» no cambian.
- **FR-049**: Todos los textos visibles MUST estar en español correcto, con tildes, «ñ», signos
  de apertura y comillas «».
- **FR-050**: Las pantallas del área MUST cumplir WCAG 2.1 AA, ser utilizables con el teclado
  (orden lógico, foco visible, diálogos que atrapan el foco y se cierran con Esc) y no desbordar
  en horizontal entre 320 y 1440 px.
- **FR-051**: Los tokens, las contraseñas y las huellas MUST NOT aparecer en registros, mensajes
  de error, respuestas de la API, auditoría ni capturas de verificación. Los tokens viajan en el
  cuerpo de las peticiones, nunca en la ruta ni en la consulta de una llamada a la API.

### Key Entities

- **Cuenta de corredor**: persona registrada en el área. Guarda correo (único), contraseña
  protegida, nombre, apellidos, teléfono, tallas, consentimientos con su fecha, versión de las
  condiciones aceptada, estado (activa, suspendida o baja), cuándo se verificó el correo, motivo
  de suspensión, último acceso y una versión para detectar ediciones concurrentes.
- **Sesión de corredor**: acceso abierto de una cuenta, con caducidad absoluta y revocable.
  Separada de las sesiones del panel.
- **Enlace de un solo uso**: token de una cuenta para un propósito (verificar el correo,
  restablecer la contraseña o cambiar el correo), con caducidad, fecha de uso y, en el cambio de
  correo, la dirección nueva.
- **Correo en cola**: mensaje pendiente de envío, con destinatario, plantilla, datos, estado
  (pendiente, enviando, enviado, fallido o cancelado por la baja), intentos, próxima disponibilidad y último error.
- **Proceso**: registro del último intento, éxito y error de cada servicio de fondo.
- **Registro de auditoría**: acción sensible con actor, entidad, motivo y datos mínimos.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Una persona completa registro, verificación y primer acceso en menos de 3 minutos,
  y el correo de verificación llega en menos de 1 minuto con el servicio de envío en marcha.
- **SC-002**: Las respuestas del registro, el reenvío y la recuperación son idénticas para un
  correo existente y para uno inexistente: mismo estado, mismo mensaje y diferencia media de
  tiempo inferior a 100 ms sobre 20 intentos de cada tipo.
- **SC-003**: El 100 % de los enlaces usados, caducados o sustituidos se rechaza sin cambiar
  nada.
- **SC-004**: Tras restablecer la contraseña, el 100 % de las sesiones previas de la cuenta deja
  de valer. Tras suspender, la siguiente petición de la cuenta ya se rechaza.
- **SC-005**: Ninguna sesión de corredor accede a ningún dato del panel, y ninguna del panel a
  ningún dato del corredor (0 casos en las pruebas de aislamiento).
- **SC-006**: Con el servicio de envío parado durante un registro, al arrancarlo el correo se
  entrega exactamente una vez.
- **SC-007**: 0 incumplimientos AA en la revisión automática de accesibilidad de todas las
  pantallas del área y del panel, a 360, 768, 1024 y 1440 px, y 0 desbordamientos horizontales
  entre 320 y 1440 px.
- **SC-008**: Con el área apagada, la cabecera pública y el resto de la web quedan idénticas a
  las de antes (0 px de diferencia), y todas las rutas del área responden «no encontrada».
- **SC-009**: Con el área encendida, la cabecera solo cambia en el botón nuevo y en el
  desplegable, y «INSCRIPCIONES» y el botón del menú conservan su posición y su tamaño exactos.
- **SC-010**: Los contenidos públicos de la web no contienen ningún correo, nombre ni dato de las
  cuentas (comprobación explícita).
- **SC-011**: La regresión de la web pública y del panel (rutas, accesibilidad, cabecera y panel)
  sigue en verde.

## Assumptions

- Los textos legales (política de privacidad y condiciones del área) y el remitente y servicio de
  correo de producción están pendientes de la asociación. No bloquean el desarrollo, pero sí la
  apertura. Hasta entonces, el área sigue apagada en producción, el registro indica que las
  condiciones están pendientes y en desarrollo los correos llegan a un buzón local.
- Caducidad de los enlaces (recomendación de la ficha): verificación 48 h, restablecimiento 1 h y
  cambio de correo 24 h.
- Una cuenta sin verificar puede entrar con acceso limitado a su inicio (ficha §13). También puede
  cambiar el correo («Usar otro correo») y darse de baja (BASE_COMUN §2 prevalece sobre la ficha
  §7, que pedía verificación para cambiar el correo).
- Las tallas son una lista cerrada XS–XXL, opcional. El teléfono es opcional, con formato laxo
  (cifras, espacios, «+», guiones y paréntesis).
- La recuperación no envía enlace a cuentas suspendidas o dadas de baja; la respuesta sigue siendo
  uniforme.
- Excepción aceptada a la no enumeración (ficha §5): una cuenta suspendida recibe un mensaje
  propio, pero solo tras acertar la contraseña. Ante cualquier error de credenciales, el mensaje
  es genérico.
- La conservación y supresión de los datos personales es una decisión pendiente de la asociación
  (ROADMAP del área §5). Se cierra en la 025. Hasta entonces, cada parte conserva lo siguiente:
  - las sesiones caducadas y los tokens caducados se borran a los 7 días;
  - los correos enviados conservan el destinatario, pero no los datos;
  - la auditoría se conserva.
- La baja no tiene aún condiciones adicionales. Las features posteriores añadirán las suyas
  (suscripción activa, pedidos pendientes).
- Hay un único nivel de administrador; varias cuentas de administración con roles siguen fuera de
  alcance.
- Fuera de alcance de esta feature: planes, cuota, carnet y verificador (014); pagos (015); avisos
  de vencimiento y vista de la cola de correo en el panel (017); preferencias detalladas y baja
  de envíos (024).
- Las láminas ilustran el recorrido, no el diseño. Se usan la cabecera real y los estilos de la
  web. La lámina 01 dice «gestionar tu inscripción», que es incorrecto: las inscripciones siguen
  en su plataforma externa. En la lámina 02, «Preferencias» no es un texto libre, sino las dos
  casillas.
