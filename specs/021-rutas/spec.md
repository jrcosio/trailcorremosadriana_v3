# Feature Specification: Biblioteca de rutas

**Feature Branch**: `021-rutas`

**Created**: 2026-12-23

**Status**: Draft

**Input**: User description: "Feature 021 «rutas»: biblioteca de rutas del Área Peñasagra (decisión P17 del
propietario). Además de las quedadas, el área ofrece un catálogo de recorridos reutilizables. Cada ruta tiene
título, descripción, punto de salida, distancia y desnivel aproximados, dificultad y un track GPX privado. Los
organizadores designados y la administración crean, editan y retiran rutas. Los socios consultan la biblioteca,
la filtran por dificultad o distancia y descargan el track. Al crear una quedada, el organizador puede elegir una
ruta de la biblioteca: sus datos se copian a la quedada, donde pueden ajustarse, y la ficha de la quedada enlaza
con la ruta. La ficha de una ruta muestra las próximas quedadas que la usan. Retirar una ruta la quita del
catálogo sin romper las quedadas que ya la utilizaban. Los tracks son privados, con las mismas garantías que los
de las quedadas. La biblioteca es independiente de las pruebas y recorridos de la carrera que ya publica la web,
que no cambian. No hay mapa interactivo. Esta feature no figura en las especificaciones originales: su alcance
debe cerrarse en clarify. Detalle: docs/socios/features/021-rutas.md y docs/socios/BASE_COMUN.md."

Documentos de origen: [ficha de la feature](../../docs/socios/features/021-rutas.md),
[base común del área](../../docs/socios/BASE_COMUN.md), [roadmap del área](../../docs/socios/ROADMAP.md) y la
[feature 020](../020-quedadas/spec.md) (quedadas, organizadores y archivos privados). Lámina de referencia (ilustra
el recorrido, no el diseño): [06 · Quedadas](../../docs/socios/imagen_mockup/06-quedadas.png), entrada «Rutas» y
pestaña «Ruta».

## Clarifications

### Session 2026-12-23

Respondidas por el propietario y registradas en `docs/referencia/DISCREPANCIAS.md`:

- Q: ¿Quién puede consultar la biblioteca? → A: Los socios vigentes y los organizadores designados, aunque no
  tengan cuota: sin eso, un organizador que no es socio no podría elegir una ruta (P35; FR-001).
- Q: ¿Qué se calcula a partir del track? → A: Una propuesta de distancia y desnivel, que se puede corregir, y un
  perfil de altitud dibujado por la propia web, sin mapa (P36; FR-023 a FR-027).
- Q: ¿Las rutas llevan foto? → A: No por ahora. La web no quita la ubicación que guardan las fotos de los móviles ni
  las reduce (P37; Assumptions).
- Q: ¿Puede enlazar con Wikiloc? → A: Sí, un enlace opcional de texto que solo admite direcciones de wikiloc.com, sin
  incrustar nada (P38; FR-012).

Cerradas con la recomendación de la ficha, dentro del plan que aprobó el propietario:

- Q: ¿Quién crea rutas? → A: Los organizadores designados y la administración (FR-008).
- Q: ¿Están ligadas a las pruebas de la carrera? → A: No. La biblioteca es independiente de `/carreras` (FR-034).

Precisiones de esta sesión, deducidas sin pregunta:

- **la quedada recibe su propia copia del track**. La ficha pide a la vez que use el de la ruta y que cambiar la ruta
  no altere las quedadas ya creadas: solo una copia cumple las dos cosas (FR-018);
- la descripción de la ruta es lo que pasa al recorrido de la quedada, así que es obligatoria y tiene su mismo
  máximo (FR-010, FR-016);
- retirar es reversible: una ruta retirada por error o por un cierre temporal del camino se vuelve a publicar
  (FR-021);
- quien organiza una quedada conserva su enlace con una ruta retirada, para que corregir otra cosa no lo borre
  (FR-019).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Crear una ruta (Priority: P1)

Como organizador, guardo una vez un recorrido que el grupo repite, con sus datos y su track.

**Why this priority**: sin rutas no hay biblioteca.

**Independent Test**: con un móvil de 360 px, crear una ruta con todos los campos y un GPX y verla en la biblioteca.

**Acceptance Scenarios**:

1. **Given** un organizador en un móvil de 360 px, **When** completa el formulario y guarda, **Then** no ha
   necesitado desplazarse en horizontal y la ruta aparece en la biblioteca con sus datos.
2. **Given** el formulario, **When** deja vacío un dato obligatorio o escribe uno imposible, **Then** se le dice en
   ese campo y no pierde lo escrito.
3. **Given** un archivo que no es un GPX válido o supera el tamaño máximo, **When** lo elige, **Then** se rechaza con
   su motivo y puede guardar sin él.
4. **Given** un enlace que no es de Wikiloc, **When** guarda, **Then** se rechaza en su campo y se le dice cuál vale.
5. **Given** una persona sin designación vigente, **When** abre la dirección del formulario, **Then** se le explica
   que no puede crear rutas y no ve el formulario.

---

### User Story 2 - Consultar la biblioteca (Priority: P1)

Como socio, busco una ruta que me convenga por dificultad o distancia y descargo su track.

**Why this priority**: es el valor directo para el socio: entrenar por su cuenta.

**Independent Test**: con varias rutas, filtrar, abrir una ficha y descargar el track; repetir la descarga sin permiso.

**Acceptance Scenarios**:

1. **Given** rutas publicadas, **When** el socio abre la biblioteca, **Then** las ve por orden alfabético, con punto
   de salida, distancia, desnivel y dificultad.
2. **Given** la biblioteca, **When** elige una dificultad, un tramo de distancia o ambos, **Then** ve solo las que
   cumplen todo, y puede compartir o recargar esa dirección sin perder el filtro.
3. **Given** un filtro sin resultados, **When** lo aplica, **Then** lo lee con claridad y puede quitarlo.
4. **Given** una ruta con track, **When** pulsa «Descargar GPX», **Then** recibe el archivo original.
5. **Given** una cuenta que no es socia ni organiza, **When** abre la biblioteca, una ficha o la dirección de un
   track, **Then** no ve ninguna ruta, no descarga nada y se le explica qué habilita la cuota.
6. **Given** la dirección de un track copiada en otra sesión sin permiso o probada en el canal público, **When** se
   abre, **Then** responde como si no existiera.
7. **Given** ninguna ruta, **When** abre la biblioteca, **Then** lo lee con claridad, sin una pantalla en blanco.

---

### User Story 3 - Usar una ruta en una quedada (Priority: P1)

Como organizador, al crear una quedada elijo una ruta y no vuelvo a teclear el recorrido.

**Why this priority**: es el motivo de que las rutas sean reutilizables.

**Independent Test**: elegir una ruta, ajustar un dato, publicar la quedada y cambiar después la ruta: la quedada no
cambia.

**Acceptance Scenarios**:

1. **Given** el formulario de una quedada, **When** elige una ruta, **Then** se rellenan recorrido, distancia,
   desnivel, dificultad y track, y también el título y el punto de encuentro si estaban vacíos.
2. **Given** esos datos, **When** ajusta cualquiera y publica, **Then** la quedada guarda lo ajustado y la ruta no
   cambia.
3. **Given** un recorrido ya escrito, **When** elige una ruta, **Then** se le avisa de lo que se va a sustituir y
   puede no hacerlo.
4. **Given** una quedada creada con una ruta, **When** la ruta cambia sus datos o su track, o se retira, **Then** la
   quedada y su track siguen como estaban.
5. **Given** una ruta con track, **When** el organizador quita o cambia el track de su quedada, **Then** el de la ruta
   no cambia.
6. **Given** una ruta retirada, **When** abre el selector, **Then** no está.
7. **Given** una quedada publicada, **When** la edita, **Then** puede elegir una ruta, cambiarla o quitar el enlace sin
   perder los datos.

---

### User Story 4 - Ir de la quedada a la ruta y al revés (Priority: P2)

Como socio, paso de una quedada a su ruta y veo qué salidas hay para una ruta.

**Why this priority**: une las dos partes, pero cada una sirve por separado.

**Independent Test**: seguir el enlace en los dos sentidos.

**Acceptance Scenarios**:

1. **Given** una quedada creada con una ruta publicada, **When** el socio abre su ficha, **Then** ve el nombre de la
   ruta y un enlace a ella.
2. **Given** una ruta usada en quedadas próximas, **When** abre su ficha, **Then** las ve, la más cercana primero, y
   solo las que puede ver.
3. **Given** una quedada cuya ruta se ha retirado, **When** un socio abre su ficha, **Then** no hay enlace roto: la
   ficha muestra sus propios datos.
4. **Given** una quedada abierta a cuentas, **When** la abre quien no es socio, **Then** ve la quedada sin el enlace a
   una biblioteca que no puede consultar.

---

### User Story 5 - Corregir y retirar rutas (Priority: P2)

Como organizador, corrijo o retiro mis rutas; la administración, cualquiera.

**Why this priority**: los caminos cambian; una ruta equivocada en la biblioteca es peor que ninguna.

**Independent Test**: editar una ruta, retirarla y volver a publicarla, como autor y desde el panel.

**Acceptance Scenarios**:

1. **Given** una ruta propia, **When** la edita, **Then** la biblioteca muestra los datos nuevos.
2. **Given** una ruta propia, **When** la retira y lo confirma, **Then** desaparece de la biblioteca y del selector, y
   sigue en «Mis rutas», marcada como retirada.
3. **Given** una ruta retirada, **When** la vuelve a publicar, **Then** reaparece con sus datos.
4. **Given** una ruta de otra persona, **When** un organizador intenta editarla o retirarla, **Then** responde como si
   no existiera.
5. **Given** dos personas editando la misma ruta, **When** guarda la segunda, **Then** se le avisa del conflicto y no
   se sobrescribe nada.
6. **Given** el panel, **When** la administración abre «Rutas», **Then** ve todas, con búsqueda y filtro por estado, y
   puede crear, editar, retirar y volver a publicar cualquiera.
7. **Given** un organizador revocado, **When** abre la biblioteca sin ser socio, **Then** ya no la ve; sus rutas siguen
   publicadas y las gestiona la administración.

---

### User Story 6 - Datos y perfil a partir del track (Priority: P3)

Como organizador, subo el track y la web me propone la distancia y el desnivel; como socio, veo el perfil.

**Why this priority**: ahorra trabajo y ayuda a elegir, pero la ruta vale sin ello.

**Independent Test**: subir un track de distancia y desnivel conocidos y comparar la propuesta y el perfil.

**Acceptance Scenarios**:

1. **Given** la distancia y el desnivel vacíos, **When** sube un track, **Then** se rellenan con el cálculo, se dice que
   salen del track y se pueden corregir.
2. **Given** una distancia ya escrita, **When** sube un track con otra, **Then** no se cambia sola: se le ofrece usar
   la del track.
3. **Given** un track sin altitudes, **When** lo sube, **Then** se propone solo la distancia y la ficha no muestra
   perfil.
4. **Given** una ruta con altitudes, **When** un socio abre su ficha, **Then** ve el perfil con sus altitudes mínima y
   máxima, también escritas para quien no ve el dibujo.
5. **Given** un track con el que no se puede calcular nada, **When** lo sube, **Then** se guarda igual y escribe los
   datos a mano.

### Edge Cases

- **Organizador que no es socio**: ve la biblioteca y descarga; al revocarse su designación deja de verla desde la
  siguiente petición.
- **Socio cuya cuota caduca** con la biblioteca abierta: la siguiente petición ya no la entrega.
- **Autor que no acepta figurar** o que se da de baja: consta «Organización». Sus rutas siguen publicadas.
- **Ruta que se retira mientras alguien rellena una quedada con ella**: al guardar se le dice que ya no está
  disponible, con lo escrito intacto; puede quitar el enlace y publicar con los mismos datos.
- **Ruta que se retira o cambia entre elegirla y guardar**: el track ya copiado sigue sirviendo.
- **Ruta sin track** elegida en una quedada que ya tenía uno: el que había se quita, porque era de otro recorrido, y
  se avisa antes como de lo demás.
- **El track de la ruta no se puede copiar** (límite de subidas, fallo del servidor): los demás datos se rellenan, el
  campo del track lo explica y se puede volver a elegir la ruta o subir el archivo.
- **Quedada abierta a cuentas** creada con una ruta: la copia del track la descarga quien ve la quedada (020), aunque no
  pueda ver la biblioteca. La opción de audiencia ya se lo dice a quien organiza.
- **Formulario que se cierra** tras elegir una ruta o subir un track: la copia suelta no la descarga nadie y la
  operación la limpia, como en la 020.
- **Track con varios tramos**: los saltos entre un tramo y otro no cuentan como distancia.
- **Track con ruido** del GPS: subidas y bajadas de unos pocos metros no se suman como desnivel.
- **Track con puntos imposibles** o con altitud en solo unos puntos: se ignoran los imposibles, y sin altitud suficiente
  no hay desnivel ni perfil.
- **Resultado fuera de los límites** (más de 300 km): no se propone.
- **Dos rutas con el mismo título**: se admiten. Las distinguen el punto de salida y los datos.
- **Texto con marcas o código**, o dirección que imita a Wikiloc: el texto se muestra tal cual y la dirección se rechaza.
- **Sesión caducada mientras se rellena**: se puede volver a entrar en otra pestaña sin perder lo escrito.
- **Área apagada**: ninguna ruta nueva responde y la web no cambia.

## Requirements *(mandatory)*

### Functional Requirements

**Acceso**

- **FR-001**: La biblioteca, las fichas y los tracks MUST verlos solo los socios vigentes y los organizadores con
  designación vigente. MUST comprobarse en cada petición.
- **FR-002**: A cualquier otra cuenta verificada MUST explicársele que es para socios, con el enlace a Mi membresía, sin
  decir qué rutas hay.

**Biblioteca y ficha**

- **FR-003**: La biblioteca MUST mostrar las rutas publicadas por orden alfabético del título, en páginas, con título,
  punto de salida, distancia y desnivel aproximados, dificultad y si hay track.
- **FR-004**: MUST poder filtrarse por dificultad y por tramo de distancia (hasta 10 km; más de 10 y hasta 20; más de
  20), a la vez o por separado. El filtro MUST quedar en la dirección de la página y MUST poder quitarse.
- **FR-005**: Quien organiza MUST tener además «Mis rutas», con las suyas, publicadas y retiradas, marcadas como tales.
  Una ruta retirada MUST existir solo para su autor con designación vigente y para la administración: para los demás MUST
  responder como si no existiera.
- **FR-006**: La ficha MUST mostrar título, descripción, punto de salida, distancia y desnivel rotulados como
  aproximados, dificultad, autor, el enlace a Wikiloc y el track si los hay, y las próximas quedadas.
- **FR-007**: El autor MUST mostrarse abreviado («Ana V.») solo si es un corredor que en ese momento acepta figurar en
  listados; en los demás casos, «Organización». MUST no entregarse su nombre completo, su correo ni su identificador.

**Creación**

- **FR-008**: Crear rutas MUST exigir designación vigente o sesión del panel.
- **FR-009**: Una ruta MUST publicarse al guardarse. No hay borradores.
- **FR-010**: MUST ser obligatorios: título (3 a 120 caracteres), descripción (3 a 1.000), punto de salida (3 a 200),
  distancia (mayor que 0 y hasta 300 km, con dos decimales como máximo), desnivel positivo (0 a 20.000 m) y dificultad
  (baja, media o alta). MUST ser opcionales el track y el enlace a Wikiloc.
- **FR-011**: El track MUST cumplir las reglas de la 020: GPX válido por su contenido, 10 MB como máximo, 20 subidas por
  hora y cuenta, adjuntarlo solo quien lo subió y una sola vez. La pantalla MUST avisar de quién podrá descargarlo, de
  que se compruebe que no empieza en un domicilio y de que se entrega tal cual, con la fecha y la hora si las lleva.
- **FR-012**: El enlace a Wikiloc MUST ser una dirección segura (`https`) de `wikiloc.com` o de uno de sus subdominios, de
  hasta 300 caracteres. MUST mostrarse como enlace de texto que se abre aparte, sin decirle a Wikiloc de qué página
  viene la visita. MUST no incrustarse ni pedirse nada a Wikiloc.

**Track**

- **FR-013**: En **cada** descarga MUST comprobarse la sesión, que la persona cumple FR-001 y que la ruta está publicada.
  El autor con designación vigente MUST poder descargar también el de una ruta suya retirada. Si algo falla MUST
  responder como si no existiera.
- **FR-014**: El track MUST entregarse y guardarse con las garantías de la 020: adjunto, idéntico al original, fuera del
  canal público y de cualquier memoria compartida, e incluido en las copias de seguridad.

**Rutas en las quedadas**

- **FR-015**: El formulario de una quedada, en el área y en el panel, MUST permitir elegir una ruta publicada, con los
  filtros de FR-004.
- **FR-016**: Al elegirla MUST rellenarse recorrido (con la descripción de la ruta), distancia, desnivel, dificultad y
  track; el título y el punto de encuentro, solo si están vacíos. Todo MUST poder ajustarse sin cambiar la ruta.
- **FR-017**: Si alguno de los datos que se van a sustituir ya tiene algo distinto, MUST pedirse confirmación antes.
- **FR-018**: La quedada MUST recibir una copia propia del track. Cambiar, retirar o volver a publicar la ruta MUST no
  cambiar los datos ni el track de ninguna quedada, y al revés.
- **FR-019**: Una quedada MUST poder guardar el enlace a una ruta como máximo. Solo MUST poder elegirse una publicada, pero
  editar una quedada MUST conservar la que ya tenía aunque se haya retirado. Quitar el enlace MUST conservar los datos.
- **FR-020**: Copiar un track MUST contar en el límite de subidas de FR-011, MUST exigir designación vigente o sesión del
  panel y MUST dejar la copia a nombre de quien la pide.

**Editar y retirar**

- **FR-021**: Editar, retirar y volver a publicar una ruta MUST poder hacerlo su autor con designación vigente y la
  administración. Para otro organizador MUST responder como si no existiera. Retirar MUST pedir confirmación, decir que
  las quedadas no cambian y ser reversible.
- **FR-022**: Una edición, una retirada o una publicación con datos anticuados MUST rechazarse por conflicto sin cambiar
  nada. Crear, editar, retirar y volver a publicar MUST quedar en la auditoría con su autor. Una edición MUST anotar
  qué campos cambian, no sus valores.

**Datos y perfil del track**

- **FR-023**: Al subir el track de una ruta MUST calcularse la distancia y, si hay altitud suficiente, el desnivel positivo
  y un perfil. MUST descartarse los puntos imposibles, MUST no contarse los saltos entre tramos y MUST filtrarse el ruido
  de la altitud.
- **FR-024**: Con la distancia o el desnivel vacíos, MUST rellenarse con el cálculo y decirlo. Con algo escrito, MUST
  conservarse y ofrecerse el del track. Siempre MUST poder corregirse.
- **FR-025**: Si no se puede calcular algo o queda fuera de los límites de FR-010, MUST no proponerse y MUST poder guardarse
  igual.
- **FR-026**: La ficha MUST mostrar el perfil solo si el track tiene altitud suficiente, con la distancia y las altitudes
  mínima y máxima, también en texto.
- **FR-027**: El perfil MUST corresponder siempre al track vigente de la ruta, MUST no contener coordenadas y MUST no pedir
  nada a servicios externos.

**Quedadas y rutas**

- **FR-028**: La ficha de una quedada MUST enlazar con su ruta solo si está publicada y quien mira cumple FR-001. A los demás
  MUST no decirles que la hay ni cómo se llama. Quien organiza la quedada MUST saber también que la suya está retirada.
- **FR-029**: La ficha de una ruta MUST mostrar hasta diez quedadas próximas y no canceladas que la usan, la más cercana
  primero, y cuántas hay en total, contando solo las que esa persona puede ver.

**Panel**

- **FR-030**: El panel MUST tener la sección «Rutas», con todas, filtro por publicadas y retiradas, búsqueda por título o
  punto de salida, y páginas. MUST mostrar el autor con su nombre completo y si su designación sigue vigente.

**Transversales**

- **FR-031**: Las rutas nuevas del corredor MUST exigir cuenta con el correo verificado; las del panel, su sesión; las
  escrituras, además, CSRF y Origin. Una sesión MUST no abrir las rutas de la otra. Con el área apagada MUST responder
  404.
- **FR-032**: Las respuestas públicas de la web MUST no contener rutas ni tracks. Los registros técnicos y los errores MUST
  no contener nombres ni la ubicación interna de un archivo.
- **FR-033**: El entorno MUST arrancar con la biblioteca vacía: MUST no sembrarse ninguna ruta.
- **FR-034**: Las pruebas y recorridos de la carrera que publica la web MUST no cambiar, ni mezclarse con la biblioteca.
- **FR-035**: La baja de una cuenta MUST conservar sus rutas y sus tracks, sin su nombre. Las gestiona la administración.
- **FR-036**: Las pantallas nuevas o ampliadas MUST resolver vacío, carga, error con Reintentar, sesión caducada y acceso
  denegado; funcionar con teclado; cumplir AA; no desbordar a 360, 768, 1024 y 1440 px; y usar ortografía española
  correcta. Las pantallas aprobadas MUST quedar igual salvo en lo previsto.

### Key Entities

- **Ruta**: un recorrido reutilizable, con sus datos, su autor (un corredor o la administración), su enlace a Wikiloc y su
  track. Publicada o retirada.
- **Track de una ruta**: un archivo privado (020) que cuelga de la ruta, con lo que se ha calculado de él.
- **Quedada** (020): gana, si se eligió, la ruta de la que partió. Sus datos y su track son suyos.
- **Organizador y socio** (014, 020): no cambian. Deciden quién ve, quién crea y quién edita.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Un socio que abre la biblioteca en el móvil encuentra una ruta por dificultad y distancia y descarga su track
  en menos de 30 segundos.
- **SC-002**: Un organizador publica una quedada a partir de una ruta desde un móvil de 360 px en menos de 90 segundos, sin
  teclear distancia, desnivel ni dificultad.
- **SC-003**: Tras cambiar todos los datos y el track de una ruta y retirarla, las quedadas que la usaban conservan el 100 %
  de sus datos y un track idéntico al que tenían.
- **SC-004**: En todas las combinaciones de persona (sin sesión, sin verificar, cuenta, antiguo socio, socio, organizador
  autor, otro organizador, organizador revocado) y estado de la ruta, la ficha y el track se entregan solo en las
  permitidas.
- **SC-005**: Con tracks de distancia y desnivel conocidos, la propuesta se aparta como máximo un 2 % en la distancia y un
  10 % en el desnivel, también con ruido de ±3 m en la altitud.
- **SC-006**: Un track de casi 10 MB se sube y se calcula en menos de 10 segundos.
- **SC-007**: Con 500 rutas y 500 quedadas, la biblioteca filtrada, una ficha y el listado del panel se muestran en menos de
  un segundo.
- **SC-008**: Las respuestas públicas de la web son idénticas antes y después de crear rutas.
- **SC-009**: Ninguna respuesta a un corredor contiene el nombre de un autor sin consentimiento, ni un apellido completo.
- **SC-010**: Las pantallas nuevas o ampliadas tienen 0 incumplimientos AA y ningún desbordamiento horizontal. En las
  aprobadas, las capturas de antes y después solo cambian en lo previsto.

## Assumptions

- **Pendiente de la asociación**: quiénes serán organizadores, como en la 020. No bloquea nada: la administración también
  crea rutas desde el panel.
- **Contenido**: las rutas las escribe la organización. Las de la ficha («circular de Cosío», «Peña Sagra») son ejemplos y
  no se crean.
- **Fotos**: fuera por decisión P37. Añadirlas será una historia propia que trate antes la ubicación y el tamaño.
- **Aproximado**: distancia y desnivel orientan. La aplicación no afirma nada sobre el estado o la seguridad de un camino.
- **Desnivel**: es el positivo acumulado, como en las quedadas.
- **Lámina 06**: «Rutas» no es un sexto destino del área: es una pestaña de Quedadas, como resuelve la ficha §8.
- **Fuera de alcance**: mapa, rutas subidas por cualquier socio, valoraciones, comentarios, importación masiva, enlazar solas
  las quedadas ya creadas y proponer datos al subir un track directamente a una quedada.
- **Volumen**: decenas de rutas.
