# Feature Specification: Boletín, documentos y transparencia de la asociación

**Feature Branch**: `023-asociacion`

**Created**: 2026-12-23

**Status**: Draft

**Input**: User description: "Feature 023 «asociacion»: boletín interno, documentación y transparencia de la asociación. Un
editor de la asociación publica desde el panel entradas del boletín, documentos oficiales (estatutos, actas,
convocatorias, memorias) y resúmenes económicos por ejercicio, cada uno con título, fecha, audiencia y un adjunto
opcional. Puede guardar un borrador, previsualizarlo, publicarlo y retirarlo. Lo reservado tiene audiencia de socios por
defecto; ampliarla es una decisión explícita de publicación. El socio entra en la sección Asociación del área, elige un
ejercicio y consulta el destino de las aportaciones, el boletín interno y la documentación, y descarga los documentos que
su audiencia permite. Los importes y destinos aparecen únicamente tras la aprobación editorial; si aún no hay memoria de
un ejercicio se indica «Pendiente de publicación». El mismo filtro de audiencia y de publicación se aplica al listado, al
detalle y al fichero. Los adjuntos son privados: solo se descargan con una sesión válida de la audiencia, el enlace
copiado en otra sesión no sirve, nunca se sirven por el canal público de imágenes, y al retirar una publicación el enlace
anterior deja de dar acceso de inmediato. Las noticias públicas de la web y la sección pública de solidaridad no cambian:
esta última sigue siendo el destino abierto de «Corremos por Adriana». Detalle: docs/socios/features/023-asociacion.md y
docs/socios/BASE_COMUN.md."

Documentos de origen: [ficha de la feature](../../docs/socios/features/023-asociacion.md),
[base común del área](../../docs/socios/BASE_COMUN.md), [roadmap del área](../../docs/socios/ROADMAP.md) y la
[feature 020](../020-quedadas/spec.md) (archivos privados). Láminas de referencia (ilustran el recorrido, no el diseño):
[08 · Asociación](../../docs/socios/imagen_mockup/08-asociacion.png) y
[11 · Operaciones](../../docs/socios/imagen_mockup/11-operaciones.png), «Publicaciones».

## Clarifications

### Session 2026-12-23

Cerradas con la recomendación de la ficha §13, sin pregunta: ninguna es difícil de cambiar después.

- Q: ¿Qué formato tiene el cuerpo? → A: Texto con párrafos, como las noticias, sin HTML (FR-006).
- Q: ¿Se limita un documento a una modalidad de socio? → A: No. Dos audiencias: socios y todas las cuentas (FR-002).
- Q: ¿Varios adjuntos por publicación? → A: Uno. Si hacen falta más, son varias publicaciones (FR-007).
- Q: ¿Se conserva el archivo al retirar? → A: Sí. Borrar es otra acción, confirmada (FR-018, FR-019).
- Q: ¿Cómo se representa el reparto? → A: Un anillo con su tabla; solo la tabla si no hay reparto con sentido (FR-026).

Precisiones de esta sesión, deducidas sin pregunta:

- **«Pendiente de publicación» solo se dice a un socio**. A quien no lo es, esa frase podría ser falsa —el resumen existe,
  pero no para él— o revelar que existe. Lee otra cosa, igual en los dos casos (FR-024, FR-025);
- los **estatutos no son de un año**: el ejercicio es opcional en un documento, y los que no lo llevan salen con
  cualquiera (FR-005, FR-022);
- la **foto del boletín** que prevé la ficha es privada como el resto. En la 021 se descartaron las fotos porque la web no
  quita la ubicación que guardan los móviles ni las reduce (P37): aquí se hacen las dos cosas al subirla (FR-009);
- **ampliar la audiencia** se confirma también al editar una publicación ya publicada (FR-016).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Preparar una publicación en borrador (Priority: P1)

Como editor, escribo una entrada del boletín o un documento, le adjunto un PDF, lo guardo sin publicarlo y veo cómo
quedará.

**Why this priority**: sin contenido no hay sección, y nada debe verse antes de revisarlo.

**Independent Test**: crear un borrador de cada tipo con su PDF, abrir su vista previa y comprobar que ninguna respuesta
del área lo menciona.

**Acceptance Scenarios**:

1. **Given** el panel, **When** crea un documento con título, categoría, fecha y PDF y pulsa «Guardar borrador», **Then**
   aparece en la lista como «Borrador» y con audiencia «Socios».
2. **Given** un borrador, **When** un socio abre la sección, la dirección de la publicación o la del PDF, **Then** no
   existe para él.
3. **Given** un borrador, **When** el editor abre la vista previa, **Then** lo ve como lo verá su audiencia, con un aviso
   de que no está publicado.
4. **Given** el formulario, **When** falta el título o un dato no vale, **Then** se dice en ese campo y no se pierde lo
   escrito.
5. **Given** un archivo que no es un PDF o supera el máximo, **When** lo elige, **Then** se rechaza con su motivo.
6. **Given** una entrada del boletín, **When** añade una foto, **Then** se le pide su descripción, y la foto que se guarda
   no lleva la ubicación ni otros datos de la original.

---

### User Story 2 - Publicar y retirar (Priority: P1)

Como editor, decido cuándo se ve una publicación, quién la ve y cuándo deja de verse.

**Why this priority**: es el control que hace segura la sección.

**Independent Test**: publicar un acta, descargarla como socio, retirarla y repetir la descarga con el mismo enlace.

**Acceptance Scenarios**:

1. **Given** un borrador completo, **When** pulsa «Publicar» y confirma, **Then** su audiencia lo ve desde ese momento.
2. **Given** un borrador sin algo obligatorio, **When** intenta publicarlo, **Then** se le dice todo lo que falta, de una
   vez, y sigue en borrador.
3. **Given** la confirmación de publicar, **When** la lee, **Then** dice quién lo verá y, si hay archivo, recuerda
   revisar los datos personales que contenga.
4. **Given** la audiencia «Todas las cuentas», **When** publica, **Then** tiene que confirmarlo de forma expresa.
5. **Given** una publicación, **When** la retira indicando el motivo, **Then** el listado, el detalle y el archivo dejan
   de estar disponibles en la siguiente petición, también para quien los tenía abiertos.
6. **Given** una retirada, **When** la vuelve a publicar, **Then** vuelve a verse con el mismo archivo.
7. **Given** un borrador o una retirada, **When** la borra y confirma, **Then** desaparece con sus archivos. Una publicada
   no se puede borrar.

---

### User Story 3 - Consultar y descargar documentos (Priority: P1)

Como socio, encuentro los estatutos, las actas, las convocatorias y las memorias, y los descargo.

**Why this priority**: es el valor directo para el socio y el caso de seguridad que cierra la especificación técnica.

**Independent Test**: descargar un acta como socio; repetir con el enlace copiado sin sesión, en otra cuenta y contra el
canal público de imágenes.

**Acceptance Scenarios**:

1. **Given** documentos publicados, **When** el socio abre Asociación, **Then** los ve por fecha, del más reciente al más
   antiguo, con su categoría, y cada uno con «Descargar» si lleva archivo.
2. **Given** un documento con archivo, **When** pulsa «Descargar», **Then** recibe el PDF original.
3. **Given** el enlace del PDF, **When** se abre sin sesión, con una cuenta de fuera de su audiencia o por el canal
   público, **Then** no se descarga nada.
4. **Given** unos estatutos sin ejercicio, **When** cambia de ejercicio, **Then** siguen en la lista.
5. **Given** ningún documento, **When** abre la sección, **Then** lo lee con claridad.

---

### User Story 4 - Leer el boletín interno (Priority: P1)

Como socio, leo lo que cuenta la asociación.

**Why this priority**: es el contenido que más cambia y por el que se vuelve.

**Independent Test**: con tres entradas de fechas distintas, comprobar el orden y abrir cada una.

**Acceptance Scenarios**:

1. **Given** entradas publicadas, **When** abre Asociación, **Then** las ve por fecha, de la más reciente a la más
   antigua, con título, fecha y extracto si lo hay.
2. **Given** una entrada, **When** la abre, **Then** lee su texto con párrafos, ve la foto si la lleva y puede descargar
   su PDF si lo hay.
3. **Given** más entradas de las que caben, **When** pide ver más, **Then** se añaden sin perder las anteriores.

---

### User Story 5 - Ver el destino de las aportaciones (Priority: P2)

Como socio, veo en qué se ha gastado el dinero en cada ejercicio.

**Why this priority**: da transparencia, pero solo cuando la asociación aprueba sus cuentas.

**Independent Test**: con un resumen publicado de un año y ninguno de otro, cambiar de ejercicio.

**Acceptance Scenarios**:

1. **Given** un ejercicio con resumen publicado, **When** lo elige, **Then** ve el reparto en un gráfico, y en una tabla
   cada concepto con su importe, su porcentaje y el total.
2. **Given** un ejercicio sin resumen publicado, **When** lo elige, **Then** lee «Pendiente de publicación», sin ningún
   importe.
3. **Given** un resumen en borrador, **When** elige su ejercicio, **Then** lee lo mismo.
4. **Given** un resumen con un único concepto con importe, **When** lo abre, **Then** ve solo la tabla.
5. **Given** un lector de pantalla, **When** recorre la sección, **Then** obtiene de la tabla todos los datos del gráfico.

---

### User Story 6 - Preparar el resumen económico (Priority: P2)

Como editor, anoto los conceptos e importes de la memoria aprobada.

**Why this priority**: alimenta la historia anterior.

**Independent Test**: teclear varios conceptos, comprobar el total, guardarlo en borrador y publicarlo.

**Acceptance Scenarios**:

1. **Given** un resumen nuevo, **When** añade, ordena y quita conceptos, **Then** ve el total al momento.
2. **Given** un importe como «1.234,56», **When** lo guarda y lo vuelve a abrir, **Then** es exactamente ese.
3. **Given** un importe negativo, con tres decimales o que no es un número, **When** guarda, **Then** se le dice en ese
   concepto.
4. **Given** un ejercicio que ya tiene un resumen publicado, **When** intenta publicar otro, **Then** se le dice cuál es
   y no se publica.

---

### User Story 7 - No ver lo reservado (Priority: P2)

Como corredor que no es socio, veo solo lo que la asociación abre a todas las cuentas y entiendo por qué.

**Why this priority**: protege lo reservado y explica el valor de la cuota.

**Independent Test**: comparar lo que reciben un socio, una cuenta, un antiguo socio y una cuenta suspendida.

**Acceptance Scenarios**:

1. **Given** publicaciones de las dos audiencias, **When** entra una cuenta que no es socia, **Then** ve solo las de
   «Todas las cuentas» y lee que el resto es para socios, con el enlace a Mi membresía.
2. **Given** la dirección de una publicación para socios, **When** la abre, **Then** responde como si no existiera.
3. **Given** un socio cuya cuota acaba de caducar, **When** hace la siguiente petición, **Then** ya no recibe lo
   reservado.
4. **Given** un ejercicio con contenido solo para socios, **When** mira los ejercicios disponibles, **Then** nada le
   indica que lo hay.

---

### User Story 8 - Corregir lo publicado (Priority: P3)

Como editor, corrijo una errata sin retirar la publicación y sin pisar el trabajo de otra persona.

**Why this priority**: es frecuente, pero mientras tanto se puede retirar y volver a publicar.

**Independent Test**: abrir la misma publicación en dos pestañas y guardar en las dos.

**Acceptance Scenarios**:

1. **Given** una publicada, **When** cambia un dato y guarda, **Then** su audiencia lo ve corregido desde ese momento, y
   el formulario se lo había advertido.
2. **Given** dos ediciones a la vez, **When** guarda la segunda, **Then** se le avisa del conflicto y no pisa la primera.
3. **Given** una publicada, **When** le quita algo obligatorio, **Then** se rechaza y se le dice qué falta.
4. **Given** una publicada, **When** sustituye su PDF, **Then** el enlace al anterior deja de funcionar.

### Edge Cases

- **Publicación que se retira mientras alguien la lee**: la siguiente petición responde como si no existiera, y la
  pantalla ofrece volver a Asociación.
- **Dos personas publican a la vez** dos resúmenes del mismo ejercicio: se publica uno y a la otra se le dice.
- **Cambiar el ejercicio** de un resumen publicado a otro que ya tiene uno: se rechaza igual.
- **Fecha futura**: se admite (una convocatoria) y no programa nada: se ve al publicar.
- **Importe cero** en un concepto: sale en la tabla y no en el gráfico. **Todos a cero**: solo la tabla.
- **Muchos conceptos**: el gráfico agrupa los menores en «Otros conceptos»; la tabla los da todos.
- **Porcentajes redondeados** que no suman 100: se indica que son aproximados. Los importes son exactos.
- **PDF protegido o dañado por dentro**: se entrega como se subió. El editor puede abrirlo antes de publicar.
- **Foto que no se puede leer** o de más de 50 megapíxeles: se rechaza con su motivo.
- **Formulario que se cierra** tras subir un archivo: no lo descarga nadie y la operación lo limpia, como en la 020.
- **El almacenamiento falla** al borrar un archivo sustituido: la edición vale y el archivo ya no se puede descargar.
- **Administrador que se borra**: sus publicaciones siguen.
- **Texto con marcas o código**: se muestra tal cual.
- **Un ejercicio en la dirección que no existe o no vale**: se muestra el que corresponda por defecto.
- **Sesión caducada mientras se escribe**: se puede volver a entrar en otra pestaña sin perder lo escrito.
- **Área apagada**: ninguna dirección nueva responde y la web no cambia.

## Requirements *(mandatory)*

### Functional Requirements

**Quién ve qué**

- **FR-001**: Fuera del panel solo MUST verse lo publicado. Borradores y retiradas MUST responder como si no existieran.
- **FR-002**: Cada publicación MUST tener una audiencia: «Socios», por defecto, o «Todas las cuentas» con el correo
  verificado. No hay audiencia pública. Lo de socios MUST verlo solo quien es socio vigente en el momento de cada
  petición.
- **FR-003**: La **misma regla** MUST decidir el listado, el resumen, los ejercicios que se ofrecen, el detalle, la foto
  y el archivo. Lo que una persona no puede ver MUST responder como si no existiera, y ninguna respuesta MUST indicarle
  que lo hay.

**Contenido**

- **FR-004**: Una publicación MUST ser de un tipo, que no cambia: entrada del **boletín**, **documento** (estatutos, acta,
  convocatoria, memoria u otro) o **resumen económico**.
- **FR-005**: Cada una MUST tener título (3 a 200 caracteres), fecha y audiencia. El ejercicio (un año de 2000 a 2100)
  MUST ser obligatorio para publicar un boletín o un resumen y opcional en un documento. MUST poder llevar un extracto de
  hasta 500 caracteres.
- **FR-006**: El cuerpo MUST ser texto con párrafos, de hasta 50.000 caracteres, y MUST mostrarse tal cual, sin
  interpretar marcas ni código.
- **FR-007**: MUST poder llevar un solo archivo, un PDF de hasta 10 MB comprobado por su contenido.
- **FR-008**: Al elegir un archivo, la pantalla MUST decir quién podrá descargarlo y pedir que se revisen los datos
  personales que contenga.
- **FR-009**: Una entrada del boletín MUST poder llevar una foto (JPG, PNG o WebP, hasta 10 MB) con su descripción,
  obligatoria si hay foto. Al subirla MUST enderezarse, reducirse a 1.600 px de lado como máximo y perder la ubicación y
  los demás datos de la original.

**Edición y publicación**

- **FR-010**: Solo la administración MUST poder crear, editar, publicar, retirar y borrar. Todo se crea en borrador.
- **FR-011**: Un borrador MUST poder guardarse solo con el título.
- **FR-012**: Para publicar MUST hacer falta, además del título y la fecha: en el boletín, el ejercicio y el cuerpo; en un
  documento, la categoría y un archivo o un cuerpo; en un resumen, el ejercicio y al menos un concepto. Si falta algo MUST
  decirse todo de una vez.
- **FR-013**: MUST poder verse una vista previa de lo guardado, en cualquier estado, con el mismo contenido y aspecto que
  tendrá para su audiencia.
- **FR-014**: Publicar MUST pedir confirmación, decir quién lo verá y recordar los datos personales si hay archivo.
- **FR-015**: Editar una publicada MUST aplicarse al momento, con un aviso antes de guardar, y MUST rechazarse si la deja
  sin algo de FR-012.
- **FR-016**: Ampliar la audiencia a «Todas las cuentas» MUST pedir una confirmación expresa, al publicar y al editar una
  publicada. Sin ella MUST rechazarse también si no se usa la pantalla.
- **FR-017**: Retirar MUST pedir confirmación y motivo, y MUST cortar el acceso al listado, al detalle, a la foto y al
  archivo desde la siguiente petición.
- **FR-018**: Retirar MUST conservar el contenido y los archivos. Una retirada MUST poder editarse y volver a publicarse.
- **FR-019**: Borrar MUST admitirse solo en borradores y retiradas, con confirmación, y MUST borrar también sus archivos.
- **FR-020**: Toda modificación con datos anticuados MUST rechazarse por conflicto sin cambiar nada. Crear, editar,
  publicar, retirar y borrar MUST quedar en la auditoría con su autor; una edición MUST anotar qué campos cambian, no sus
  valores, y la audiencia cuando se publica o cambia.

**Sección Asociación**

- **FR-021**: El destino «Asociación» del área MUST dejar de decir «Disponible próximamente» y llevar a la sección.
- **FR-022**: La sección MUST tener un selector de ejercicio con el año en curso y los que tengan algo que esa persona
  pueda ver, del más reciente al más antiguo. Por defecto MUST elegirse el más reciente con contenido, y si no hay
  ninguno, el año en curso. El ejercicio MUST quedar en la dirección. Los documentos sin ejercicio MUST salir con todos.
- **FR-023**: MUST mostrar «Destino de las aportaciones», «Boletín interno» y «Documentación» del ejercicio elegido. El
  boletín y los documentos, por fecha descendente y por partes, con la opción de ver más.
- **FR-024**: Sin resumen publicado de un ejercicio, un socio MUST leer «Pendiente de publicación», sin importes.
- **FR-025**: Quien no es socio MUST leer que la asociación publica además contenido para socios, con el enlace a Mi
  membresía, y, si no puede ver un resumen, un texto que MUST ser el mismo exista o no.
- **FR-026**: El resumen MUST mostrar una tabla con cada concepto, su importe, su porcentaje aproximado y el total. MUST
  acompañarla un gráfico de anillo solo si hay al menos dos conceptos con importe. El gráfico MUST no aportar ningún dato
  que no esté en la tabla, ni distinguir los conceptos solo por el color.
- **FR-027**: El detalle de una publicación MUST mostrar título, tipo o categoría, fecha, ejercicio, texto, foto, conceptos
  y archivo, los que tenga. MUST no mostrar quién la escribió.

**Resumen económico**

- **FR-028**: Un resumen MUST tener de 1 a 30 conceptos para publicarse, cada uno con su nombre (2 a 120 caracteres, sin
  repetir) y su importe en euros, de 0 a 10.000.000, con dos decimales como máximo, y MUST conservarse su orden. El total
  MUST calcularse, no teclearse. Los importes MUST guardarse sin pérdida.
- **FR-029**: MUST haber como mucho un resumen publicado por ejercicio, también con dos publicaciones a la vez.

**Archivos**

- **FR-030**: En **cada** descarga MUST comprobarse la sesión y FR-003. El archivo y la foto MUST guardarse y entregarse
  con las garantías de la 020: fuera del canal público y de cualquier memoria compartida, y en las copias de seguridad. El
  PDF, como descarga e idéntico al original.
- **FR-031**: Sustituir o quitar un archivo o una foto MUST invalidar el enlace anterior y borrarlo. Lo subido MUST
  adjuntarlo solo quien lo subió, una vez, y cada archivo MUST valer solo para lo que se subió.

**Panel**

- **FR-032**: El panel MUST tener la sección «Publicaciones», con todas, filtros por tipo, estado y ejercicio, búsqueda
  por título y páginas. Cada fila MUST decir tipo, título, fecha, ejercicio, audiencia y estado.
- **FR-033**: La ficha MUST decir desde cuándo está publicada, o cuándo y por qué se retiró.

**Transversales**

- **FR-034**: Las direcciones nuevas del corredor MUST exigir cuenta con el correo verificado; las del panel, su sesión; las
  escrituras, además, CSRF y Origin. Una sesión MUST no abrir las de la otra. Con el área apagada MUST responder 404.
- **FR-035**: Las respuestas públicas de la web, `/noticias` y `/solidaridad` MUST no cambiar ni contener publicaciones,
  importes ni archivos de esta sección. Los registros técnicos y los errores MUST no contener su texto ni la ubicación
  interna de un archivo.
- **FR-036**: La sección MUST arrancar vacía: MUST no sembrarse ninguna publicación, concepto ni importe.
- **FR-037**: Las pantallas nuevas o ampliadas MUST resolver vacío, carga, error con Reintentar, sesión caducada y acceso
  denegado; funcionar con teclado; cumplir AA; no desbordar a 360, 768, 1024 y 1440 px; y usar ortografía española
  correcta. Las pantallas aprobadas MUST quedar igual salvo en lo previsto.

### Key Entities

- **Publicación**: lo que la asociación comunica: tipo, título, fecha, ejercicio, texto, audiencia y estado (borrador,
  publicada o retirada), con un archivo y, en el boletín, una foto.
- **Partida de un ejercicio**: un concepto y su importe, dentro de un resumen económico y en su orden.
- **Archivo privado** (020): el PDF o la foto. Su permiso es siempre el de la publicación de la que cuelga.
- **Socio y administración** (013, 014): no cambian. Deciden quién ve y quién publica.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Un socio encuentra y descarga un acta desde el inicio del área, en el móvil, en menos de 30 segundos.
- **SC-002**: Un editor deja publicado un documento con su PDF en menos de 2 minutos.
- **SC-003**: En todas las combinaciones de persona (sin sesión, sin verificar, cuenta, antiguo socio, socio, suspendida),
  audiencia y estado, el listado, los ejercicios, el detalle, la foto y el archivo coinciden: se entregan todos o ninguno.
- **SC-004**: Tras retirar, el 100 % de las peticiones siguientes al detalle, a la foto y al archivo se rechazan, también
  con el enlace guardado y la sesión abierta.
- **SC-005**: Los importes que ve un socio son exactamente los tecleados, al céntimo, y el total es su suma.
- **SC-006**: Una foto con ubicación, subida a una entrada, se entrega sin ningún dato de la original.
- **SC-007**: Con 500 publicaciones, la sección, un detalle y el listado del panel se muestran en menos de un segundo.
- **SC-008**: Las respuestas públicas de la web son idénticas antes y después de crear publicaciones.
- **SC-009**: Con las mismas publicaciones para cuentas, lo que recibe quien no es socio es idéntico haya o no contenido
  para socios.
- **SC-010**: Las pantallas nuevas o ampliadas tienen 0 incumplimientos AA y ningún desbordamiento horizontal. En las
  aprobadas, las capturas de antes y después solo cambian en lo previsto.

## Assumptions

- **Pendiente de la asociación**, para abrir la sección en producción y no para construirla: quién revisa los adjuntos y
  los importes, qué audiencia tiene cada tipo de documento, y los documentos e importes reales.
- **Quién edita**: el panel tiene un solo nivel de administrador. «Editor» es cualquiera de ellos.
- **Contenido**: los conceptos, ejercicios y documentos de las láminas son ejemplos inventados y no se crean.
- **Sin interruptor propio**: no se ve nada hasta que alguien publica.
- **Ejercicio**: el año natural.
- **El PDF se entrega como se sube**, con los datos que lleve dentro. Por eso se pide revisarlo.
- **Lámina 08**: «Asociación» no va en el menú de la web: es uno de los cinco destinos del área.
- **Fuera de alcance**: avisos por correo (024), noticias públicas, contabilidad, conexión con los pagos del área,
  comentarios, votaciones, publicación programada, historial de versiones y audiencia por modalidad.
- **Volumen**: decenas de publicaciones al año.
