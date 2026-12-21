# Feature Specification: Planes, anualidades, carnet y verificador del Área Peñasagra

**Feature Branch**: `014-membresia-carnet`

**Created**: 2026-12-21

**Status**: Draft

**Input**: User description: "Feature 014 «membresia-carnet»: planes, anualidades, carnet y
verificador del Área Peñasagra. La asociación tiene dos modalidades de socio, Base y
Colaborador, de cuota anual. Una cuenta se convierte en socio cuando se le concede su primera
anualidad: recibe un número de socio estable y correlativo y un periodo de doce meses. Las
anualidades no se solapan, se conservan siempre y una renovación anticipada empieza cuando
termina la vigente. Tener cuenta no convierte a nadie en socio. El estado (sin membresía,
pendiente, activa, caducada o suspendida) se comprueba en cada operación: en el instante exacto
del vencimiento el socio deja de serlo, sin depender de ningún proceso programado. El socio ve en
su perfil un carnet con su nombre, número, modalidad, estado en palabras, fin de vigencia, un
código QR y la mención «Corremos por Adriana», legible entero en un móvil de 360 px. Una cuenta
gratuita ve «Hazte socio» y una caducada, «Renovar». Un comercio escanea el QR y, con una sola
lectura y sin cuenta, ve «Socio activo» con el nombre mínimo para cotejar y la vigencia, o
«Membresía no activa» sin ninguna identidad si el carnet está caducado, suspendido, revocado o es
desconocido; si el servicio falla, «No se ha podido verificar» y Reintentar. El administrador,
desde el panel, ve un resumen del área, busca y filtra socios, abre su ficha con el historial de
anualidades, exporta el filtro, suspende o reactiva con motivo, regenera el carnet y configura los
dos planes. Además puede registrar una anualidad cobrada fuera de la pasarela (efectivo, Bizum o
transferencia) o de cortesía, con motivo obligatorio y auditoría, que nunca se presenta como un
pago confirmado por la pasarela (decisión P15). No hay socios previos que importar: la numeración
empieza en 0001 (decisión P16). También puede crear la cuenta de una persona que no se registra
sola e invitarla por correo a fijar su contraseña y aceptar las condiciones, y registrarle la
anualidad sin esperar a que la active. El pago con Stripe llega en la feature siguiente; hasta
entonces los planes sin importe no se pueden contratar y la pantalla lo explica. Detalle:
docs/socios/features/014-membresia-carnet.md y docs/socios/BASE_COMUN.md."

Documentos de origen: [ficha de la feature](../../docs/socios/features/014-membresia-carnet.md),
[base común del área](../../docs/socios/BASE_COMUN.md), [roadmap del área](../../docs/socios/ROADMAP.md)
y la [feature 013](../013-area-cuentas/spec.md), de la que esta parte. Láminas de referencia
(ilustran el recorrido, no el diseño): [02 · Carnet](../../docs/socios/imagen_mockup/02-carnet.png),
[04 · Verificación](../../docs/socios/imagen_mockup/04-verificar.png),
[09 · Gestión de socios](../../docs/socios/imagen_mockup/09-gestion.png) y
[12 · Editores](../../docs/socios/imagen_mockup/12-editores.png) («Editar plan»).

## Clarifications

### Session 2026-12-21

Decisiones de producto del §13 de la ficha, preguntadas al propietario con la recomendación de la
ficha al planificar la sesión. Se registran como P22–P24 en `docs/referencia/DISCREPANCIAS.md`.

- Q: ¿Puede el administrador crear desde el panel la cuenta de un vecino que no se registra solo,
  para darle de alta como socio? → A: sí, «Crear cuenta e invitar»: el panel crea la cuenta con
  nombre, apellidos y correo y envía un enlace para fijar la contraseña y aceptar las
  condiciones; la anualidad se puede registrar sin esperar a la activación (P22; FR-042–FR-046,
  US10).
- Q: En un alta manual o de cortesía, ¿puede la anualidad empezar en una fecha anterior a hoy? →
  A: no; se aplican las reglas de fechas y la fecha real del cobro se anota como dato informativo
  (P23; FR-007, FR-012, FR-013, US1).
- Q: Cuando un comercio escanea un carnet vigente, ¿qué nombre ve? → A: el nombre y la inicial del
  primer apellido, por ejemplo «Ana V.» (P24; FR-025, US3).

Cerradas con la recomendación de la ficha, sin pregunta porque no son de producto (ROADMAP §3.4).
Se recogen en «Assumptions»:

- el código del carnet se deriva de una clave del servidor para mostrar el mismo QR en varios
  dispositivos guardando solo su huella;
- el QR se genera en el servidor como gráfico vectorial propio;
- el número se muestra con cuatro cifras («0042»), como ya fija P16.

Precisiones de esta sesión, deducidas sin pregunta:

- mientras no exista el pago en línea, «Renovar» y «Hazte socio» indican que la asociación puede
  registrar la cuota a mano y enlazan a la página de contacto, que sigue con `mailto` (P15 y
  constitución); FR-022;
- la modalidad que muestran el carnet, la ficha y el listado es la de la anualidad vigente; sin
  anualidad vigente, la de la última no revocada (FR-018).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Registrar una anualidad manual o de cortesía (Priority: P1)

Como administrador, registro desde el panel una anualidad cobrada fuera de la pasarela (en
efectivo, por Bizum o por transferencia) o de cortesía para una cuenta, con su modalidad, el
importe cobrado y un motivo. Si la cuenta aún no era de un socio, pasa a serlo con el número
siguiente.

**Why this priority**: hasta la feature 015 es la **única** vía para que exista un socio. Sin ella
no hay carnet que mostrar ni verificar, y la asociación no puede dar de alta a quien ya ha pagado
en mano (decisión P15).

**Independent Test**: registrar una anualidad manual para una cuenta sin membresía y comprobar que
recibe el número siguiente, una anualidad de doce meses que empieza en ese momento, un carnet y una
entrada en la auditoría; registrar después otra para la misma cuenta y comprobar que empieza
cuando termina la primera.

**Acceptance Scenarios**:

1. **Given** una cuenta activa sin membresía, **When** el administrador registra una anualidad
   manual de la modalidad Base, cobrada en efectivo, con importe y motivo, **Then** la cuenta pasa
   a socio con el número siguiente al último asignado, la anualidad empieza en ese instante y
   termina doce meses después, se crea su carnet y la acción queda auditada con el administrador,
   el origen, el medio, el importe y el motivo.
2. **Given** el mismo formulario, **When** el origen es «cortesía», **Then** el importe es 0 y no
   se pide medio de pago; el motivo sigue siendo obligatorio.
3. **Given** un socio con una anualidad vigente hasta una fecha, **When** el administrador
   registra otra, **Then** la nueva empieza exactamente en esa fecha (sin perder ni solapar días)
   y el número de socio no cambia.
4. **Given** un socio cuya última anualidad ya terminó, **When** se registra otra, **Then** la
   nueva empieza en el momento del registro.
5. **Given** el formulario de alta, **When** falta el motivo, el medio de una anualidad manual o
   el importe, o el importe de una cortesía no es 0, o la fecha de cobro es futura, **Then** no se
   registra nada y el error nombra el campo.
6. **Given** una cuenta suspendida o dada de baja, **When** se intenta registrar una anualidad,
   **Then** se rechaza y se explica por qué.
7. **Given** una anualidad manual, **When** aparece en la ficha, el listado, el resumen o la
   exportación, **Then** figura como «Registrada por administración» (con su medio) o como
   «Cortesía», nunca como pago confirmado en línea.
8. **Given** la confirmación del alta, **When** el administrador la revisa, **Then** ve cuándo
   empezará la anualidad (ahora o al terminar la vigente) antes de aceptar.

---

### User Story 2 - Ver mi carnet de socio (Priority: P1)

Como socio, veo en el inicio de mi área un carnet con mi nombre, mi número, la modalidad, el estado
en palabras, la fecha de fin de la vigencia, un código QR y la mención «Corremos por Adriana».
Puedo ampliar el QR para que el comercio lo lea con facilidad. Si no soy socio veo «Hazte socio»;
si mi membresía caducó, «Renovar»; si está suspendida, un aviso.

**Why this priority**: el carnet es lo que el socio enseña en un comercio y la prueba visible de
que la cuota sirve para algo.

**Independent Test**: entrar con una cuenta socia a 360 px y comprobar que el carnet se lee entero
sin desplazamiento horizontal; ampliar el QR y cerrarlo con Esc; entrar con una cuenta sin
membresía y ver «Hazte socio».

**Acceptance Scenarios**:

1. **Given** un socio vigente con sesión, **When** abre `/area-penasagra`, **Then** ve su carnet
   con nombre y apellidos, «N.º de socio 0042», la modalidad, «Activa», «Válida hasta» y la fecha
   en hora peninsular, el QR y «Corremos por Adriana».
2. **Given** el carnet, **When** pulsa «Ampliar QR», **Then** el QR se muestra grande en un
   diálogo que atrapa el foco, se cierra con Esc o con su botón y devuelve el foco al botón.
3. **Given** el mismo socio en otro dispositivo, **When** abre su carnet, **Then** ve el mismo QR.
4. **Given** una cuenta sin membresía, **When** abre el inicio, **Then** ve «Hazte socio» con las
   modalidades visibles (nombre, descripción e importe, o «Importe pendiente de aprobación») y
   por qué aún no se puede contratar en línea, sin ningún importe inventado.
5. **Given** una membresía caducada, **When** el socio abre el inicio, **Then** ve «Renovar» con
   la fecha en que caducó y cómo renovar mientras no exista el pago en línea, y no ve un carnet
   válido.
6. **Given** una membresía suspendida, **When** el socio abre el inicio, **Then** ve un aviso de
   suspensión y no ve el carnet.
7. **Given** cualquiera de los casos anteriores, **When** se mira a 360, 768, 1024 y 1440 px,
   **Then** no hay desplazamiento horizontal y el contraste cumple AA.
8. **Given** un socio vigente, **When** mira debajo del carnet, **Then** ve el espacio de ventajas
   con «Aún no hay ventajas publicadas».

---

### User Story 3 - Verificar un carnet en un comercio (Priority: P1)

Como comercio, escaneo el QR del carnet con la cámara del móvil y, sin cuenta y con una sola
lectura, sé si la persona es socia ahora mismo.

**Why this priority**: es la razón de ser del carnet: si un comercio no puede comprobarlo al
momento, las ventajas no se pueden aplicar.

**Independent Test**: escanear el QR de un socio vigente (resultado «Socio activo» con «Ana V.» y
la vigencia) y el de uno suspendido, uno caducado, uno revocado y un código inventado (el mismo
«Membresía no activa» en los cuatro).

**Acceptance Scenarios**:

1. **Given** el QR de un socio vigente, **When** el comercio lo escanea, **Then** ve «Socio
   activo — Asociación Peñasagra», el titular con el nombre y la inicial del primer apellido
   («Ana V.», decisión P24) y la fecha de fin de la vigencia.
2. **Given** el QR de una membresía caducada, suspendida o de un carnet regenerado o revocado, o
   un código que no existe, **When** se escanea, **Then** se ve «Membresía no activa», idéntico en
   todos los casos, sin nombre, número ni ningún dato que confirme que el código perteneció a
   alguien.
3. **Given** una captura antigua del QR de un socio que ya no es vigente, **When** se escanea,
   **Then** el resultado refleja el estado actual («Membresía no activa»).
4. **Given** el servicio no responde, **When** se abre el enlace del QR, **Then** se ve «No se ha
   podido verificar» y un botón Reintentar que repite la comprobación.
5. **Given** muchas comprobaciones fallidas desde el mismo origen, **When** se supera el límite,
   **Then** se ve un aviso con los minutos de espera y no se revela nada del código.
6. **Given** la página del verificador, **When** se inspecciona, **Then** no es indexable, no se
   guarda en caché, no envía su dirección a terceros, no carga recursos externos y no muestra la
   navegación de la web, solo el logotipo y un enlace discreto a la web.

---

### User Story 4 - Dejar de reconocer a un socio en el instante del vencimiento (Priority: P1)

Como sistema, en el instante exacto en que termina la última anualidad vigente dejo de reconocer al
socio: el carnet y el verificador dejan de valer sin esperar a ninguna tarea programada.

**Why this priority**: un carnet que sigue valiendo después de caducar regala ventajas y
desacredita a la asociación ante los comercios.

**Independent Test**: con una anualidad que termina en un instante conocido, comprobar el estado un
segundo antes («Activa», el verificador dice «Socio activo») y en ese mismo instante («Caducada»,
el verificador dice «Membresía no activa»), sin ejecutar nada entre medias.

**Acceptance Scenarios**:

1. **Given** una anualidad que termina en un instante T, **When** se consulta un instante antes
   de T, **Then** el socio está activo; **When** se consulta en T, **Then** ya no lo está.
2. **Given** una anualidad que empieza el 31 de enero, **When** se calcula su fin, **Then** es el
   31 de enero del año siguiente; **Given** una que empieza el 29 de febrero, **Then** termina el
   28 de febrero del año siguiente.
3. **Given** un socio que renovó por adelantado, **When** termina la primera anualidad, **Then**
   sigue activo sin interrupción hasta el fin de la segunda.
4. **Given** un socio vigente, **When** su cuenta se suspende o se da de baja, **Then** el carnet y
   el verificador dejan de reconocerlo en la siguiente comprobación.

---

### User Story 5 - Buscar socios, ver su ficha y exportar (Priority: P2)

Como administrador, busco y filtro socios, abro su ficha con todo su historial y exporto el
listado filtrado a una hoja de cálculo.

**Why this priority**: la junta necesita saber quién es socio y desde cuándo, atender consultas y
preparar listados (asambleas, seguros), pero el alta y el carnet funcionan sin ello.

**Independent Test**: con varios socios en distintos estados, comprobar que cada filtro devuelve
el mismo número de filas que un recuento directo, abrir una ficha y exportar el filtro; abrir el
archivo y comprobar que una celda que empezaba por «=» se muestra como texto.

**Acceptance Scenarios**:

1. **Given** la sección «Socios», **When** el administrador busca por nombre, apellidos, correo o
   número, **Then** ve las coincidencias paginadas, con el total y un orden estable.
2. **Given** el listado, **When** filtra por estado, modalidad, renovación o fechas de alta y de
   vencimiento, **Then** el total coincide con los registros y el filtro se resuelve en el
   servidor, nunca descargando el listado completo para filtrarlo en el navegador.
3. **Given** un socio, **When** se abre su ficha, **Then** se ven sus datos de contacto, el estado
   de la cuenta y el de la membresía, el número, la modalidad, la renovación, la fecha de fin de la
   vigencia, todas sus anualidades (también las revocadas) con origen, medio, importe, motivo,
   fecha de cobro y quién las registró, la fecha de emisión del carnet y las últimas acciones
   auditadas.
4. **Given** un filtro, **When** el administrador lo exporta, **Then** descarga un archivo con las
   mismas filas que el filtro, que se abre con tildes correctas en una hoja de cálculo en español,
   y la exportación queda auditada con los filtros y el número de filas.
5. **Given** un nombre que empieza por «=», «+», «-» o «@», **When** se exporta, **Then** la celda
   se trata como texto y no como fórmula.

---

### User Story 6 - Suspender o reactivar a un socio y regenerar su carnet (Priority: P2)

Como administrador, suspendo o reactivo la membresía de un socio con un motivo, y regenero su
carnet si se ha perdido o se ha compartido.

**Why this priority**: permite actuar ante un uso indebido o un móvil robado sin tocar las
anualidades ni la cuenta.

**Independent Test**: suspender a un socio vigente y comprobar que su QR dice «Membresía no
activa» en la siguiente lectura; reactivarlo y comprobar que vuelve a valer; regenerar el carnet y
comprobar que el QR anterior deja de valer y el nuevo vale.

**Acceptance Scenarios**:

1. **Given** un socio vigente, **When** el administrador lo suspende con un motivo, **Then** su
   carnet y sus funciones de socio dejan de valer en la siguiente comprobación, sin tocar sus
   anualidades, y la acción queda auditada.
2. **Given** un socio suspendido, **When** se reactiva con un motivo, **Then** vuelve a estar
   activo si tiene una anualidad vigente; la reactivación no crea anualidades ni equivale a un
   pago.
3. **Given** dos administradores con la misma ficha abierta, **When** el segundo intenta suspender
   tras un cambio del primero, **Then** recibe un aviso de conflicto y no se sobrescribe nada.
4. **Given** un socio, **When** el administrador regenera su carnet con un motivo, **Then** el QR
   anterior deja de valer al instante, el socio ve el nuevo al abrir su carnet y queda auditado.

---

### User Story 7 - Configurar los planes (Priority: P2)

Como administrador, edito los dos planes: nombre, descripción, importe, visibilidad y si se
pueden renovar a mano.

**Why this priority**: cuando la asociación fije las cuotas, alguien tiene que poder
introducirlas sin tocar el código; mientras tanto, los planes existen sin importe.

**Independent Test**: poner un importe al plan Base, comprobar que el inicio de una cuenta sin
membresía lo muestra y que las anualidades ya registradas conservan su importe; editar el plan en
dos pestañas y comprobar el aviso de conflicto.

**Acceptance Scenarios**:

1. **Given** la sección «Planes», **When** el administrador la abre, **Then** ve exactamente dos
   planes, Base y Colaborador, sin opción de crear ni borrar planes.
2. **Given** un plan, **When** cambia su importe, **Then** las anualidades y los importes ya
   registrados no cambian.
3. **Given** el editor, **When** se mira, **Then** la renovación automática y las referencias de
   precio de la pasarela se muestran pero no se pueden editar, con una nota de que llegan con el
   pago en línea.
4. **Given** un plan sin importe, **When** se consulta desde el área, **Then** aparece como no
   contratable con el motivo; en esta feature ningún plan es contratable en línea.
5. **Given** dos pestañas editando el mismo plan, **When** la segunda guarda, **Then** recibe un
   aviso de conflicto sin sobrescribir.

---

### User Story 8 - Ver el resumen del área (Priority: P3)

Como administrador, veo en el resumen cuántos socios hay activos, caducados y suspendidos, cuántos
caducan en los próximos 7 y 30 días, cuántas cuentas hay y cuántas altas hubo en un periodo,
separadas por origen, y cada número me lleva a su listado.

**Why this priority**: da a la junta una visión rápida, pero no es necesario para operar.

**Independent Test**: con datos conocidos, comprobar que cada indicador coincide con un recuento
directo y que su enlace abre un listado con el mismo total.

**Acceptance Scenarios**:

1. **Given** el resumen, **When** se abre, **Then** muestra socios activos, caducados,
   suspendidos, que caducan en 7 y en 30 días, cuentas registradas y verificadas, y lo que ya
   mostraba la feature 013 (correo y servicio de envío).
2. **Given** un periodo elegido, **When** se cambia, **Then** las altas del periodo se recalculan,
   separadas en pago en línea, registradas por administración y cortesía.
3. **Given** cualquier indicador, **When** se pulsa, **Then** abre el listado de socios con el
   filtro equivalente y el mismo total.

---

### User Story 9 - Corregir un error revocando una anualidad (Priority: P3)

Como administrador, revoco con un motivo una anualidad registrada por error.

**Why this priority**: los errores de alta ocurren, pero son raros y no bloquean el uso.

**Independent Test**: revocar la anualidad vigente de un socio y comprobar que deja de contar (el
socio ya no está activo si no tiene otra), que sigue en el historial marcada como revocada y que la
acción está auditada.

**Acceptance Scenarios**:

1. **Given** una anualidad, **When** el administrador la revoca con un motivo, **Then** deja de
   contar para el estado y para las fechas de las siguientes, se conserva en el historial con la
   fecha y el motivo de la revocación y queda auditada.
2. **Given** una anualidad ya revocada, **When** se intenta revocar otra vez, **Then** se rechaza
   con un aviso de conflicto.
3. **Given** un socio con todas sus anualidades revocadas, **When** se consulta, **Then** no tiene
   membresía y conserva su número.

---

### User Story 10 - Crear la cuenta de una persona e invitarla (Priority: P2)

Como administrador, creo la cuenta de un vecino que no se registra por sí mismo, con su nombre,
apellidos y correo; le llega un enlace para fijar su contraseña y aceptar las condiciones. Puedo
registrarle la anualidad sin esperar a que active la cuenta.

**Why this priority**: sin ella, quien paga en mano y no se maneja con la web no puede ser socio
(decisión P22), pero el alta manual funciona con cuentas registradas.

**Independent Test**: crear e invitar una cuenta, registrar su anualidad, abrir el enlace del
correo, fijar la contraseña aceptando las condiciones y comprobar que la sesión queda iniciada y
que el carnet se ve.

**Acceptance Scenarios**:

1. **Given** el panel, **When** el administrador crea una cuenta con nombre, apellidos y correo,
   **Then** la cuenta queda pendiente de activar, se envía a ese correo un enlace de un solo uso
   válido durante 7 días y la acción queda auditada.
2. **Given** un correo que ya tiene cuenta, **When** el administrador intenta crearla, **Then** el
   panel lo indica y enlaza a la ficha existente, sin crear otra.
3. **Given** el enlace de invitación, **When** la persona lo abre, fija una contraseña válida y
   acepta las condiciones, **Then** la cuenta queda activada con el correo confirmado y la sesión
   iniciada en el inicio del área.
4. **Given** el mismo enlace, **When** se abre por segunda vez o después de caducar, **Then** se
   explica que ya no vale y cómo pedir otro.
5. **Given** una cuenta invitada sin activar, **When** alguien intenta entrar con contraseña,
   **Then** el acceso falla con el mensaje genérico; **When** pide recuperar la contraseña o se
   registra con ese correo, **Then** la respuesta es la uniforme de siempre y a ese correo le llega
   de nuevo la invitación.
6. **Given** la ficha de una cuenta invitada, **When** el administrador reenvía la invitación,
   **Then** el enlace anterior deja de valer y se envía uno nuevo.
7. **Given** una cuenta invitada sin activar, **When** el administrador registra su anualidad,
   **Then** se acepta y la persona verá su carnet al activar la cuenta.

---

### Edge Cases

- **Dos altas simultáneas para la misma cuenta**: solo se crea un socio con un número; la segunda
  anualidad, si se acepta, empieza al terminar la primera, nunca se solapa con ella.
- **Altas simultáneas de cuentas distintas**: cada una recibe un número distinto y la numeración no
  deja huecos.
- **Revocar una anualidad intermedia** de una cadena de renovaciones: la vigencia termina donde
  acaba la última anualidad contigua; la siguiente, separada por el hueco, no se adelanta.
- **Revocar la anualidad vigente** con otra ya registrada a continuación: el socio deja de estar
  activo hasta que empiece la siguiente.
- **Membresía caducada y nueva alta**: la anualidad nueva empieza en ese momento, no al terminar
  la antigua.
- **Cuenta suspendida (feature 013) con membresía vigente**: el estado de la membresía sigue siendo
  «Activa» en el panel (conceptos separados), pero el carnet y el verificador no la reconocen.
- **Baja de una cuenta socia** (feature 013, P21): el carnet se revoca en la misma operación;
  número y anualidades se conservan; el verificador responde «Membresía no activa».
- **Código del QR mal formado, demasiado corto o con caracteres extraños**: la página no existe
  (404), sin pistas.
- **Carnet de un socio cuyo nombre empieza por un signo o tiene un apellido compuesto**: el titular
  del verificador usa la primera letra visible del primer apellido; sin apellidos, solo el nombre.
- **Importe con más de dos decimales o negativo** en un plan o en un alta: se rechaza nombrando el
  campo.
- **Exportación de un filtro vacío**: descarga un archivo solo con la cabecera y queda auditada.
- **Invitación a un correo con mayúsculas o espacios**: se normaliza como en el registro.
- **Área apagada**: el verificador, las pantallas y todas las rutas nuevas responden 404, igual que
  el resto del área.
- **Fecha de cobro anterior a la apertura del área o muy antigua**: se admite como dato
  informativo; no cambia las fechas de la anualidad.

## Requirements *(mandatory)*

### Functional Requirements

**Membresía y anualidades**

- **FR-001**: Una cuenta MUST convertirse en socio únicamente al concedérsele su primera
  anualidad. Tener cuenta, con el correo confirmado o no, no convierte a nadie en socio.
- **FR-002**: El estado de la membresía MUST calcularse en cada operación a partir de las
  anualidades y de la suspensión del socio, sin guardarse como dato. Los estados son: sin
  membresía, pendiente (reservado para el pago en línea de la feature 015; esta feature nunca lo
  produce), activa, caducada y suspendida. Se muestran siempre en palabras.
- **FR-003**: Una membresía MUST estar «activa» si existe una anualidad no revocada con
  inicio ≤ ahora < fin y el socio no está suspendido; «suspendida» si hay una suspensión
  administrativa en vigor, aunque haya anualidad vigente; «caducada» si tiene anualidades no
  revocadas y ninguna vigente; y «sin membresía» si no tiene ninguna anualidad no revocada.
- **FR-004**: El sistema MUST reconocer a una persona como socio vigente (carnet válido,
  verificador y funciones de socio) solo si su membresía está activa **y** su cuenta está activa
  (ni suspendida ni dada de baja). El estado de la cuenta, el de la membresía y el de los pagos son
  conceptos separados y ninguno se deduce de otro.
- **FR-005**: Cada anualidad MUST cubrir el intervalo [inicio, fin): en el instante exacto de su fin
  deja de estar vigente, sin depender de ninguna tarea programada.
- **FR-006**: El fin MUST ser el inicio más doce meses de calendario, calculado en UTC; si el día
  no existe en el mes de destino se usa el último día de ese mes (el 29 de febrero pasa al 28).
- **FR-007**: El inicio de una anualidad nueva MUST ser el mayor fin de las anualidades no
  revocadas del socio si es posterior al momento de la concesión (renovación anticipada, sin perder
  ni solapar días), o el momento de la concesión en otro caso. Nunca es anterior a la concesión
  (decisión P23).
- **FR-008**: Las anualidades no revocadas de un mismo socio MUST NOT solaparse nunca, tampoco
  cuando dos operaciones llegan a la vez, y una misma operación de pago no puede originar dos
  anualidades.
- **FR-009**: Las anualidades MUST conservarse siempre. Una revocación marca la fecha y el motivo y
  la anualidad deja de contar, pero no se borra.
- **FR-010**: La concesión de anualidades MUST hacerse en un único punto del sistema, que
  reutilizarán el pago único (015) y la renovación automática (016). Dos concesiones simultáneas
  para la misma cuenta producen un solo socio con un solo número.
- **FR-011**: El número de socio MUST asignarse al conceder la primera anualidad, ser correlativo
  desde 1 sin huecos (decisión P16), único y no cambiar nunca, tampoco al caducar, suspender,
  revocar ni dar de baja la cuenta. Se muestra con cuatro cifras («0042»); a partir de 10000, con
  las que tenga.

**Alta manual y de cortesía (decisión P15)**

- **FR-012**: El administrador MUST poder registrar una anualidad para una cuenta activa,
  confirmada o no, indicando: modalidad; origen, manual o cortesía; medio (efectivo, Bizum o
  transferencia, solo si es manual); importe cobrado (mayor que 0 si es manual, 0 si es
  cortesía); motivo obligatorio de 3 a 500 caracteres; y, si es manual, la fecha real del cobro,
  opcional y no futura, que es solo informativa.
- **FR-013**: El alta manual MUST aplicar las mismas reglas de fechas que cualquier anualidad
  (FR-006 y FR-007): el administrador no elige el inicio (decisión P23). Antes de confirmar, el
  panel indica si empezará en ese momento o al terminar la vigente.
- **FR-014**: Un alta para una cuenta suspendida o dada de baja MUST rechazarse con un motivo
  comprensible.
- **FR-015**: Cada alta MUST guardar quién la registró y cuándo, y quedar auditada con su origen,
  medio, importe, modalidad, fechas y motivo.
- **FR-016**: Una anualidad manual MUST mostrarse siempre como «Registrada por administración»
  (con su medio) o como «Cortesía», y contabilizarse aparte de los pagos en línea en la ficha, el
  listado, el resumen y la exportación. Nunca se presenta como un pago confirmado por la pasarela.

**Carnet**

- **FR-017**: Cada socio MUST tener como máximo un carnet vigente, creado al concederse su primera
  anualidad. El carnet se identifica con un código aleatorio y opaco, sin datos personales, del
  que el sistema solo guarda una huella; el mismo carnet se muestra igual en cualquier dispositivo
  y en cualquier momento.
- **FR-018**: El carnet MUST mostrar el nombre y los apellidos, «N.º de socio» con el número, la
  modalidad, el estado en palabras, «Válida hasta» con la fecha de fin de la vigencia en hora
  peninsular, el código QR y la mención «Corremos por Adriana». No usa fórmulas con género
  («Socia n.º») porque el género no se guarda. La modalidad mostrada (en el carnet, la ficha y el
  listado) es la de la anualidad vigente; sin anualidad vigente, la de la última no revocada.
- **FR-019**: El QR MUST contener solo la dirección pública del verificador con el código del
  carnet: nunca el nombre, el correo ni el número de socio.
- **FR-020**: El socio MUST poder ampliar el QR en un diálogo accesible (foco atrapado, cierre con
  Esc, foco devuelto al cerrar).
- **FR-021**: Regenerar un carnet MUST invalidar el anterior en el mismo instante.

**Inicio del área según la membresía**

- **FR-022**: El inicio del área con sesión MUST mostrar, según el estado:
  - socio vigente: el carnet y el espacio de ventajas con «Aún no hay ventajas publicadas»;
  - sin membresía: «Hazte socio», con las modalidades visibles (nombre, descripción e importe, o
    «Importe pendiente de aprobación») y por qué aún no se pueden contratar en línea;
  - caducada: «Renovar», con la fecha en que caducó;
  - suspendida: un aviso de suspensión, sin carnet.

  Mientras no exista el pago en línea, «Hazte socio» y «Renovar» explican que la asociación puede
  registrar la cuota a mano y enlazan a la página de contacto.
- **FR-023**: Ningún importe, ventaja ni texto legal MUST inventarse: lo que la asociación no haya
  fijado se presenta como pendiente.

**Verificador público**

- **FR-024**: El sistema MUST ofrecer una página pública de verificación, a la que lleva el QR, que
  consulta sin sesión el estado **actual** del carnet en cada lectura.
- **FR-025**: Con un socio vigente MUST mostrar «Socio activo — Asociación Peñasagra», el titular
  con el nombre y la inicial del primer apellido («Ana V.», decisión P24) y la fecha de fin de la
  vigencia.
- **FR-026**: Con una membresía caducada o suspendida, un carnet revocado o regenerado, una cuenta
  suspendida o dada de baja, o un código desconocido, MUST mostrar «Membresía no activa», con una
  respuesta idéntica en todos los casos (contenido, estado y cabeceras), sin ninguna identidad y
  sin confirmar que el código perteneció a alguien. El tiempo de respuesta no debe permitir
  distinguir los casos.
- **FR-027**: Si el servicio no responde MUST mostrar «No se ha podido verificar» con un botón
  Reintentar.
- **FR-028**: Las comprobaciones que no resultan en un socio activo, y las de direcciones mal
  formadas, MUST limitarse por origen de red de forma persistente (30 en 15 minutos). Al
  superarlo, mientras dura el bloqueo no se comprueba ningún código desde ese origen, tampoco uno
  vigente, y se muestra un aviso con los minutos de espera que no revela nada del código.
- **FR-029**: La página y la respuesta del verificador MUST ser no indexables y no almacenables en
  caché, no enviar su dirección a terceros, no cargar recursos de terceros ni analítica, y el
  código del carnet MUST NOT escribirse en ningún registro.
- **FR-030**: La página MUST estar pensada para móvil, sin la navegación de la web: solo el
  logotipo, el resultado y un enlace discreto a la web. Una dirección de verificación mal formada
  no existe (404).

**Panel: socios**

- **FR-031**: El panel MUST ofrecer una sección «Socios» con un listado paginado (hasta 100 por
  página, con total y orden estable) con número, nombre, correo, modalidad, estado de la membresía,
  alta inicial, vencimiento, renovación y origen del alta (en palabras, FR-016). Permite buscar por nombre, apellidos, correo o número y
  filtrar por estado, modalidad, renovación y fechas de alta y de vencimiento. Todo se filtra en el
  servidor.
- **FR-032**: La ficha de un socio MUST mostrar sus datos de contacto, el estado de la cuenta y el
  de la membresía, el número, la modalidad, la renovación, la fecha de fin de la vigencia, todas
  sus anualidades (también las revocadas) con origen, medio, importe, motivo, fecha de cobro, quién
  la registró y, si procede, la revocación; la fecha de emisión del carnet; y las últimas acciones
  auditadas.
- **FR-033**: El administrador MUST poder exportar el listado filtrado a un archivo de hoja de
  cálculo con las mismas filas que el filtro. Se abre con tildes correctas en una hoja de cálculo
  en español y cualquier celda que empiece por «=», «+», «-», «@», tabulador o retorno se trata
  como texto. Lleva solo las columnas del listado más los apellidos y el estado de la cuenta
  (número, nombre, apellidos, correo, modalidad, estado de la membresía, estado de la cuenta,
  alta inicial, vencimiento, renovación y origen del alta): ni teléfono, ni tallas, ni otros
  datos del perfil. Cada exportación queda auditada con los filtros y el número de filas; del
  texto buscado solo consta que hubo búsqueda, porque puede ser un correo o un nombre y la
  auditoría no guarda datos personales (feature 013).
- **FR-034**: El administrador MUST poder suspender y reactivar una membresía con un motivo de 3 a
  500 caracteres y control de versión (aviso de conflicto si cambió). La suspensión tiene efecto
  en la siguiente comprobación; la reactivación no crea anualidades ni equivale a un pago.
- **FR-035**: El administrador MUST poder regenerar el carnet de un socio, con confirmación y un
  motivo de 3 a 500 caracteres; queda auditado.
- **FR-036**: El administrador MUST poder revocar una anualidad con un motivo de 3 a 500
  caracteres; revocar una ya revocada es un conflicto. Queda auditado.

**Panel: planes**

- **FR-037**: MUST existir exactamente dos planes, Base y Colaborador, creados sin importe ni
  descripción. No se pueden crear ni borrar planes.
- **FR-038**: El administrador MUST poder editar el nombre, la descripción, el importe (en euros con
  céntimos, opcional), la visibilidad y la disponibilidad de la renovación manual, con control de
  versión. La renovación automática y las referencias de precio de la pasarela se muestran sin
  poder editarse hasta las features 015 y 016.
- **FR-039**: Cambiar el importe de un plan MUST NOT alterar las anualidades ni los importes ya
  registrados.
- **FR-040**: Un plan MUST considerarse contratable en línea solo si es visible, tiene importe y
  referencia de precio válida y el pago en línea está activo. En esta feature ninguno lo es, y las
  pantallas lo explican.

**Panel: resumen**

- **FR-041**: El resumen del área MUST añadir a lo que ya muestra (feature 013): socios activos,
  caducados y suspendidos; los que caducan en los próximos 7 y 30 días; y las altas de un periodo
  elegido (por defecto, los últimos 30 días), separadas en pago en línea, registradas por
  administración y cortesía. Cada indicador enlaza al listado con el filtro equivalente y el mismo
  total.

**Crear cuenta e invitar (decisión P22)**

- **FR-042**: El administrador MUST poder crear una cuenta con nombre, apellidos y correo. Si el
  correo ya tiene cuenta, el panel lo indica y enlaza a su ficha (solo el panel lo sabe; las
  respuestas públicas siguen siendo uniformes). La cuenta queda pendiente de
  activar y se envía a ese correo un enlace de un solo uso válido durante 7 días.
- **FR-043**: Al abrir el enlace, la persona MUST fijar su contraseña (con la política de la
  decisión P20) y aceptar las condiciones; la cuenta queda activada, con el correo confirmado y la
  sesión iniciada. Un enlace usado o caducado se explica sin dar detalles y ofrece cómo pedir otro.
  Como los enlaces de la feature 013, el de invitación se retira de la barra de direcciones al
  abrirlo, la página no envía su dirección a terceros y los intentos con enlaces no válidos se
  limitan por origen de red.
- **FR-044**: Una cuenta pendiente de activar MUST NOT poder entrar con contraseña: el acceso
  falla con el mismo mensaje y en un tiempo comparable al de un correo sin cuenta (en 20 intentos
  de cada tipo, una diferencia media inferior a 100 ms, como en la feature 013). Pedir la
  recuperación de la contraseña, registrarse con ese correo o pedir de nuevo el enlace de
  confirmación responde igual que siempre (sin revelar nada) y reenvía la invitación.
- **FR-045**: El administrador MUST poder reenviar la invitación (el enlace anterior deja de valer)
  y registrar la anualidad de una cuenta pendiente de activar.
- **FR-046**: Crear, reenviar y aceptar una invitación MUST quedar auditado.

**Integración con la feature 013**

- **FR-047**: La baja de una cuenta socia MUST revocar su carnet en la misma operación y conservar
  su número y sus anualidades.
- **FR-048**: Las acciones nuevas del panel MUST requerir la sesión del panel (lectura) y además el
  origen y el código anti-falsificación (escritura); una sesión de corredor no abre ninguna. Los
  datos de la membresía de una cuenta solo los ve su titular y el panel.
- **FR-049**: Cada respuesta MUST incluir solo los datos de su audiencia: el verificador público,
  solo el resultado, el titular abreviado y la vigencia; nunca el correo, el número, los apellidos
  completos ni identificadores internos. El contenido público de la web no cambia ni incluye nada
  del área.
- **FR-050**: Con el área apagada por configuración, el verificador, las pantallas y todas las
  rutas nuevas MUST responder como inexistentes (404), igual que el resto del área.
- **FR-051**: En producción, el área MUST NOT poder encenderse sin la clave con la que se generan
  los códigos de los carnets, de al menos 32 caracteres, que no se guarda en el repositorio.

**Calidad**

- **FR-052**: Cada pantalla nueva MUST resolver los cinco estados del área (vacío, carga, error
  recuperable con Reintentar, sesión caducada y acceso denegado), funcionar con teclado con el foco
  visible, anunciar los errores y cumplir el contraste AA, sin desplazamiento horizontal a 360, 768,
  1024 y 1440 px. A 360 px el carnet se lee entero.
- **FR-053**: Todo el texto visible MUST tener ortografía española correcta, con tildes, «ñ»,
  signos de apertura y comillas «».
- **FR-054**: La web pública, su cabecera y las pantallas aprobadas MUST NOT cambiar. En el área
  solo cambia el bloque «Hazte socio» del inicio; en el panel, el resumen gana un bloque y la barra
  lateral del grupo «Área Peñasagra», dos entradas (Socios y Planes).
- **FR-055**: Los errores MUST explicarse en español, nombrando el campo que ve el usuario; los
  conflictos de versión no sobrescriben nada.

### Key Entities

- **Plan de socio**: una de las dos modalidades (Base y Colaborador). Nombre, descripción, importe
  opcional en céntimos y moneda, visibilidad, disponibilidad de renovación manual y automática,
  referencias de precio de la pasarela (para 015 y 016) y versión.
- **Socio**: la condición de socio de una cuenta, que se crea con su primera anualidad. Número
  único y estable, modalidad actual, tipo de renovación, suspensión (fecha y motivo) y versión. Una
  cuenta tiene como máximo un socio y un socio nunca se borra.
- **Anualidad**: un periodo de doce meses [inicio, fin). Modalidad, origen (pasarela, manual o
  cortesía), medio, importe, motivo, fecha de cobro, administrador que la registró, pago asociado
  (desde la 015) y revocación (fecha y motivo).
- **Carnet**: la credencial verificable de un socio. Huella del código, fecha de emisión y de
  revocación. Como máximo uno vigente por socio.
- **Contador de numeración**: el último número de socio asignado, que garantiza números
  correlativos y sin huecos.
- **Cuenta (feature 013), ampliada**: además puede estar **invitada** (quién y cuándo la creó
  desde el panel) y pendiente de activar hasta que la persona fija su contraseña y acepta las
  condiciones.
- **Enlace de invitación**: un nuevo propósito de los enlaces de un solo uso de la 013, válido
  7 días.
- **Registro de auditoría (feature 013)**: recibe las acciones nuevas (altas, revocaciones,
  suspensiones, regeneraciones, exportaciones, cambios de plan e invitaciones).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: El 100 % de los casos de fechas probados (instante exacto del fin, finales de mes,
  29 de febrero, renovación anticipada encadenada, renovación tras caducar y revocación intermedia)
  dan el resultado esperado.
- **SC-002**: Un comercio obtiene el resultado del verificador en menos de 2 segundos desde que
  escanea el QR, con una sola lectura y sin cuenta.
- **SC-003**: En el instante del vencimiento, con un margen de 1 segundo, el carnet y el
  verificador dejan de reconocer al socio sin ninguna intervención ni tarea programada.
- **SC-004**: Los casos no activos (caducada, suspendida, carnet revocado o regenerado, cuenta
  suspendida o dada de baja y código desconocido) producen respuestas idénticas, ninguna contiene
  un dato personal y su tiempo medio de respuesta no difiere en más de 100 ms entre casos en 20
  comprobaciones de cada uno.
- **SC-005**: En 20 repeticiones de dos altas simultáneas para la misma cuenta se crea siempre un
  solo socio con un solo número, y nunca se registran anualidades solapadas.
- **SC-006**: Los totales del resumen y del listado coinciden al 100 % con un recuento
  independiente de los registros, y cada enlace del resumen abre un listado con el mismo total.
- **SC-007**: Ninguna celda de una exportación se interpreta como fórmula y cada exportación deja
  exactamente un registro de auditoría.
- **SC-008**: Un administrador registra un alta manual en menos de 1 minuto desde la ficha de la
  cuenta.
- **SC-009**: A 360 px el carnet completo (nombre, número, modalidad, estado, vigencia, QR y
  mención) se ve sin desplazamiento horizontal, y las pantallas nuevas tienen 0 incumplimientos AA
  a 360, 768, 1024 y 1440 px.
- **SC-010**: Las capturas de la web pública no cambian, la cabecera tiene 0 px de diferencia y,
  con el área apagada, todas las direcciones nuevas responden 404.
- **SC-011**: Tras regenerar un carnet, el QR anterior responde «Membresía no activa» en el 100 %
  de las lecturas siguientes.
- **SC-012**: Una persona invitada activa su cuenta y ve su carnet en menos de 3 minutos desde que
  abre el correo, y ninguna cuenta invitada puede entrar sin haber aceptado las condiciones.

## Assumptions

- **Decisiones del propietario** (2026-12-21): crear cuenta e invitar (P22); el alta manual no
  admite un inicio anterior y la fecha del cobro se anota (P23); el comercio ve el nombre y la
  inicial del primer apellido (P24). Se registran en `docs/referencia/DISCREPANCIAS.md`.
- **Sin pasarela**: el pago con Stripe llega en la feature 015 y la renovación automática en la
  016; hasta entonces el alta manual es la única vía y ningún plan es contratable en línea.
- **Importes y diferencias entre modalidades**: dependen de la asociación (ROADMAP del área §5). Los
  planes se crean sin importe ni descripción; lo que se introduzca después en el panel no es un
  dato inventado.
- **Ser socio no exige tener el correo confirmado**: la anualidad puede registrarse para una cuenta
  invitada o sin confirmar (P22); el carnet se ve en el inicio, que una cuenta sin confirmar ya
  puede ver (BASE_COMUN §2).
- **El código del carnet** se deriva de una clave del servidor, de modo que se puede mostrar el
  mismo en varios dispositivos guardando solo su huella. Cambiar la clave (solo ante un
  compromiso) deja sin valor al instante todos los QR emitidos, y cada carnet se regenera la
  siguiente vez que su socio lo abre.
- **El QR se genera en el servidor** como gráfico vectorial propio, sin librerías nuevas en el
  navegador ni recursos externos.
- **Límite del verificador**: solo cuentan las comprobaciones que no resultan en un socio activo,
  para no frenar a un comercio con mucho movimiento.
- **Formato de exportación**: valores separados por punto y coma en UTF-8 con marca de orden de
  bytes, para que una hoja de cálculo en español lo abra directamente.
- **La invitación** dura 7 días, como un enlace de confirmación prolongado, porque la persona puede
  no mirar el correo a diario.
- **Una cuenta suspendida no puede entrar** (feature 013): el caso de la membresía suspendida se ve
  en el inicio solo cuando la suspensión es de la membresía, no de la cuenta.
- **Fuera de alcance**: pago en línea, recibos y «Verificando el pago» (015); renovación automática
  (016); recordatorios y avisos de caducidad (017); ventajas y comercios (018), de los que queda el
  espacio vacío; Wallet e insignias; importación de socios previos (P16); la orden de operador
  opcional `listar-socios`.
- **Datos personales**: la exportación y la ficha son solo para el panel; la conservación y la
  supresión definitivas se revisan en la feature 025.
