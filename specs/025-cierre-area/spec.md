# Feature Specification: Cierre del Área Peñasagra

**Feature Branch**: `025-cierre-area`

**Created**: 2026-12-24

**Status**: Draft

**Input**: User description: "Feature 025 «cierre-area»: cierre del Área Peñasagra para su apertura. Con todos los módulos
del área construidos, hay que dejarla lista para abrirse sin añadir funcionalidad. La feature comprueba que los cinco
recorridos de entrega se reproducen de principio a fin (cuenta y membresía, Pasaporte, comunidad, artículos exclusivos y
asociación), con sus estados vacío, carga, error recuperable, sesión caducada y acceso denegado; que todas las pantallas se
usan con teclado y lector y se ven bien de 360 a 1440 px; y que la web pública y el panel aprobados no han cambiado más de
lo previsto. Revisa la seguridad del conjunto: autorización en el servidor en todas las rutas y para cada tipo de sesión,
recursos privados ajenos, archivos privados, confirmaciones de pago, enumeración de cuentas y carnets, cabeceras de
privacidad, secretos y exportaciones. Ordena el tratamiento de los datos personales: qué se conserva y cuánto, qué se
anonimiza al darse de baja sin borrar lo económico, y cómo obtiene una persona sus datos. Prepara la operación: instalación
y actualización con una orden incluyendo el proceso de correo y las tareas programadas, copia y restauración con los datos y
archivos nuevos, monitorización de procesos y correo, y un procedimiento de incidencia que permita cerrar contrataciones o
escrituras de un módulo conservando la recepción de confirmaciones de pagos ya iniciados. Lo ensaya en un entorno aparte y
deja una lista de comprobación para activar los cobros reales, que requieren la validación del ensayo y la autorización de
la asociación. No despliega en producción ni activa cobros. Detalle: docs/socios/features/025-cierre-area.md y
docs/socios/BASE_COMUN.md."

Documentos de origen: [ficha de la feature](../../docs/socios/features/025-cierre-area.md),
[base común del área](../../docs/socios/BASE_COMUN.md) §5, §9 y §10, [roadmap del área](../../docs/socios/ROADMAP.md) §4.3 y
§5, [especificación funcional](../../docs/socios/Area_Penasagra.md) §4 y
[técnica](../../docs/socios/Area_Penasagra_Especificacion_Tecnica_React_FastAPI.md) §8 y §11 a §14. El modelo es el cierre de
la web pública, la feature [011](../011-cierre/spec.md).

## Clarifications

### Session 2026-12-24

Decididas por el propietario:

- Q: ¿Qué secciones están abiertas la primera vez que se publique el área? → A: Cuenta, cuota, carnet y ventajas. Pasaporte,
  Entrenamientos, Artículos exclusivos y Asociación nacen cerradas y se abren una a una desde «Ajustes del área» (P46;
  FR-018 y FR-019).
- Q: ¿Cuánto se guarda el rastro técnico? → A: Sesiones y enlaces caducados, 30 días. El texto de los correos se borra al
  enviarlos, como hasta ahora. La dirección de cada correo enviado y los avisos recibidos de Stripe, 13 meses (P47; FR-034).
- Q: ¿Qué se hace con una cuenta que nunca confirma su correo? → A: Se borra a los 30 días si no tiene nada asociado; la
  persona puede volver a registrarse (P48; FR-035).

Cerradas con la recomendación de la ficha §13, sin pregunta:

- Q: ¿Cómo son los interruptores? → A: Uno por módulo en los ajustes del panel, además del de la pasarela, que sigue en la
  configuración del servidor (FR-018).
- Q: ¿Se abre el área entera o por partes? → A: Por partes, con esos interruptores (P46).
- Q: ¿Formato de los datos propios? → A: Un archivo JSON que se descarga desde el perfil (FR-028).

Precisiones de esta sesión, deducidas sin pregunta:

- **Cerrar por una incidencia no es lo mismo que no haber abierto.** En una incidencia, las personas tienen plazas, pedidos y
  un historial que deben poder ver. Por eso hay dos estados además de «Abierto»: «En pausa» se consulta y no admite nada
  nuevo; «Cerrado» se anuncia como «Disponible próximamente» (FR-020 y FR-021).
- **Con un módulo en pausa siempre se puede salir**: cancelar una plaza o una quedada, retirar una ruta propia, anular un
  pedido, desactivar la renovación y darse de baja. Impedirlo obligaría a alguien a seguir donde no quiere (FR-021).
- **Ventajas y Asociación solo tienen «Abierto» y «Cerrado»**: ahí las personas no escriben nada que se pueda parar.
- **Actualizar no cierra lo que ya se usa**: si una instalación ya tiene quedadas, rutas, campañas o publicaciones, ese módulo
  sigue abierto tras actualizar (FR-019).
- **Quien no puede entrar también puede pedir sus datos.** Una cuenta suspendida no abre el perfil; el operador obtiene el
  mismo archivo con una orden del servidor (FR-030).
- **Al restaurar una copia no se repiten correos.** La copia no sabe cuáles salieron después de hacerse, así que los que
  estaban en la cola se cancelan. Es preferible que falte uno a que llegue dos veces (FR-040).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Los cinco recorridos funcionan de principio a fin (Priority: P1)

Como propietario tengo la evidencia de que los cinco recorridos de entrega se reproducen enteros, no solo pantalla a pantalla.

**Why this priority**: cada módulo se comprobó por separado. Antes de abrir hay que ver que una persona real llega de un
extremo al otro.

**Independent Test**: ejecutar un guion por recorrido contra la instalación completa y comprobar que termina sin fallos y que
los datos quedan como estaban.

**Acceptance Scenarios**:

1. **Given** alguien sin cuenta, **When** se registra, confirma su correo, paga la cuota en modo de pruebas y abre su carnet,
   **Then** un comercio lo verifica como vigente; y cuando la anualidad caduca, lo verifica como no vigente.
2. **Given** una ventaja que publica la administración, **When** un socio abre su perfil, **Then** la ve; y deja de verla
   cuando se retira.
3. **Given** una fila de la clasificación, **When** un corredor la solicita y la organización la aprueba, **Then** aparece en
   su historial con su diploma, no se pierde al volver a importar el CSV (queda en revisión y vuelve cuando la organización
   confirma la fila nueva, como fijó la 019), y otra persona no puede quedársela.
4. **Given** una quedada creada desde un móvil con una plaza libre, **When** dos personas se apuntan a la vez, **Then** solo
   una la consigue; si la cancela, la otra puede ocuparla, y quien organiza ve quién va.
5. **Given** una campaña con una pulsera gratuita y una sudadera de pago con talla, **When** un socio pide las dos, **Then**
   aparecen en «Mis pedidos», se exportan al cerrar la campaña y se registra su recogida.
6. **Given** un acta en borrador, **When** se publica, se descarga y se retira, **Then** solo se puede descargar mientras está
   publicada y con una sesión válida; el enlace anterior deja de servir.
7. **Given** cualquiera de los recorridos, **When** no hay datos, el servidor tarda, falla, la sesión caduca o falta permiso,
   **Then** la pantalla lo explica y ofrece cómo seguir.

---

### User Story 2 - Todas las pantallas se pueden usar (Priority: P1)

Como persona usuaria puedo usar el área y el panel con teclado y lector de pantalla, en el móvil y en el escritorio.

**Why this priority**: la accesibilidad AA es una decisión del propietario (P4), y el móvil es donde se enseña el carnet.

**Independent Test**: revisar cada pantalla del área y del panel a 360, 768, 1024 y 1440 px, con su análisis de accesibilidad
y con un recorrido solo de teclado.

**Acceptance Scenarios**:

1. **Given** la lista de todas las pantallas del área y del panel, **When** se revisan a los cuatro anchos, **Then** hay 0
   incumplimientos AA y ninguna se desborda en horizontal.
2. **Given** un formulario o un diálogo, **When** se usa solo el teclado, **Then** el foco se ve, no se pierde, vuelve a su
   sitio al cerrar, y los errores se anuncian.
3. **Given** un móvil de 360 px, **When** se abre el carnet, su QR o la confirmación de una plaza, **Then** se ven completos
   sin desplazar en horizontal.
4. **Given** una pantalla nueva que nadie ha añadido a la revisión, **When** se ejecuta la comprobación, **Then** falla y dice
   cuál falta.

---

### User Story 3 - No hay fallos de autorización ni fugas (Priority: P1)

Como propietario sé que nadie ve ni cambia lo que no le corresponde.

**Why this priority**: el área guarda datos personales y pagos. Un fallo aquí no se arregla después de abrir.

**Independent Test**: probar cada operación del servidor con cada tipo de sesión y leer el código con una revisión
independiente.

**Acceptance Scenarios**:

1. **Given** todas las operaciones del área y de su panel, **When** se llaman sin sesión, con una sesión del otro ámbito, con
   una cuenta sin confirmar, suspendida, sin cuota, de socio o de quien organiza, **Then** cada una responde solo a quien debe.
2. **Given** una operación nueva que nadie ha clasificado, **When** se ejecutan las pruebas, **Then** fallan y dicen cuál es.
3. **Given** un pago, un pedido, una vinculación, una quedada o un archivo de otra persona, **When** se pide por su
   identificador, **Then** la respuesta es la misma que si no existiera.
4. **Given** un aviso de pago falsificado, repetido, desordenado o de otro entorno, **When** llega, **Then** no cambia nada
   que no deba.
5. **Given** la revisión independiente, **When** termina, **Then** no queda abierto ningún hallazgo; los que aparezcan se
   corrigen con su prueba.

---

### User Story 4 - Instalar y actualizar con una orden (Priority: P1)

Como operador instalo o actualizo el servidor con una sola orden, y el correo y las tareas programadas quedan en marcha.

**Why this priority**: es el paso que sigue a esta feature, y no se puede ensayar por primera vez en producción.

**Independent Test**: ensayar la instalación y la actualización en una copia limpia, con otro nombre, HTTPS y un dominio de
prueba.

**Acceptance Scenarios**:

1. **Given** un servidor sin nada, **When** se ejecuta la orden, **Then** la web, el área, el correo y las tareas programadas
   funcionan con HTTPS, y los módulos están como dice P46.
2. **Given** una instalación con datos de la versión anterior, **When** se actualiza, **Then** se hace antes una copia, los
   datos siguen y lo que ya se usaba sigue abierto.
3. **Given** una actualización que sale mal, **When** el operador vuelve a la versión anterior, **Then** la web funciona y no
   se ha borrado nada.
4. **Given** el ensayo terminado, **When** se retira, **Then** la instalación local no ha cambiado.

---

### User Story 5 - Recuperar una copia (Priority: P1)

Como operador restauro una copia y recupero cuentas, socios, pagos y archivos privados, sin que nadie reciba dos veces el
mismo correo.

**Why this priority**: una copia que no se ha restaurado nunca no es una copia.

**Independent Test**: copiar, cambiar y borrar datos y archivos, restaurar y comparar tabla a tabla y archivo a archivo.

**Acceptance Scenarios**:

1. **Given** una copia, **When** se restaura con una orden, **Then** todas las tablas y todos los archivos, públicos y
   privados, son idénticos.
2. **Given** una copia de una versión anterior, **When** se restaura sobre una base más nueva, **Then** termina bien y queda
   al día.
3. **Given** una copia con correos en la cola y un envío a medias o programado, **When** se restaura, **Then** no se repite
   ninguno, y el panel muestra el envío detenido o en borrador.
4. **Given** un archivo de copia dañado, **When** se intenta restaurar, **Then** se dice y la base actual sigue intacta.
5. **Given** una baja, un permiso retirado y una cuenta nueva posteriores a la copia, **When** se restaura, **Then** la baja y
   el permiso siguen retirados, y la siguiente cuenta no reutiliza el número de la que se perdió.
6. **Given** una suspensión, un organizador revocado, un carnet sustituido, una cuenta del panel desactivada y una contraseña
   cambiada después de la copia, **When** se restaura, **Then** nadie recupera el acceso que ya no tenía.
7. **Given** un envío programado que se canceló, se cambió de hora o salió después de la copia, **When** se restaura, **Then**
   queda en borrador.
8. **Given** una base actual que no se puede leer, **When** se restaura, **Then** se dice y no se cambia nada.

---

### User Story 6 - Abrir por partes y parar ante una incidencia (Priority: P1)

Como administrador abro cada sección cuando está lista y la paro si algo va mal, sin perder los pagos que ya están en marcha.

**Why this priority**: es lo que permite publicar el área sin esperar a tener todo el contenido (P46), y la única forma de
frenar un problema sin apagarla entera.

**Independent Test**: cambiar cada interruptor y comprobar qué ve y qué puede hacer cada persona; con la contratación cerrada,
confirmar un pago que ya había empezado.

**Acceptance Scenarios**:

1. **Given** el área recién instalada, **When** alguien entra, **Then** ve su perfil, su cuota y su carnet, y las demás
   secciones dicen «Disponible próximamente».
2. **Given** «Entrenamientos» cerrado, **When** la administración lo abre, **Then** el siguiente que entre ve la agenda, sin
   reiniciar nada.
3. **Given** un módulo en pausa, **When** alguien intenta apuntarse, pedir o solicitar, **Then** se le explica que está en
   pausa y no se crea nada; puede consultar lo suyo y cancelarlo.
4. **Given** la contratación de cuotas cerrada, **When** llega la confirmación de un pago que ya había empezado, **Then** la
   anualidad se concede igual, y las renovaciones ya contratadas siguen su curso.
5. **Given** un módulo cerrado, **When** la administración trabaja en él, **Then** puede preparar su contenido con normalidad.
6. **Given** un cambio de estado, **When** se guarda, **Then** queda registrado quién lo hizo y cuándo; si otra persona cambió
   los ajustes antes, se avisa y no se sobrescribe.

---

### User Story 7 - Obtener mis datos y darme de baja (Priority: P2)

Como persona usuaria descargo todo lo que la asociación guarda de mí, y si me doy de baja no queda nada mío salvo lo
económico.

**Why this priority**: es un derecho de las personas, y afecta a todos los módulos a la vez.

**Independent Test**: una cuenta con actividad en todos los módulos descarga sus datos, se da de baja, y se busca su nombre,
su correo y su teléfono en toda la base.

**Acceptance Scenarios**:

1. **Given** una cuenta con actividad en todos los módulos, **When** pulsa «Descargar mis datos», **Then** recibe un archivo
   con todo lo suyo, sin datos de otras personas ni claves.
2. **Given** una cuenta sin confirmar, **When** pide sus datos o la baja, **Then** también puede.
3. **Given** un socio con renovación automática, un pedido de pago, un regalo sin entregar y plazas en quedadas, **When** se da
   de baja, **Then** no tendrá más cargos, sus plazas se liberan, el regalo se anula y el pedido pagado se conserva.
4. **Given** una cuenta dada de baja, **When** se busca su nombre, su correo, su teléfono o cualquier texto que escribió sobre
   sí misma en todas las tablas, **Then** no aparece; sus cuotas, pagos y pedidos siguen, sin nombre.

---

### User Story 8 - Saber qué falta para cobrar de verdad (Priority: P2)

Como propietario tengo la lista de lo que hay que hacer, comprobar y autorizar antes de activar los cobros reales.

**Why this priority**: es lo que separa el ensayo de la apertura con dinero, y depende también de la asociación.

**Independent Test**: recorrer la lista punto por punto en el ensayo, con claves de prueba.

**Acceptance Scenarios**:

1. **Given** la lista, **When** se recorre con claves de prueba, **Then** cada punto dice qué se hace, quién lo hace y cómo se
   comprueba.
2. **Given** los puntos que dependen de la asociación, **When** se lee la lista, **Then** están marcados como pendientes, sin
   inventar su contenido.
3. **Given** la configuración de Stripe, **When** el operador ejecuta la comprobación, **Then** sabe si las claves, el modo y
   los precios de cada plan son coherentes, sin que se cobre ni se cambie nada.

---

### User Story 9 - La web pública sigue igual de ligera (Priority: P3)

Como visitante, la web pública pesa y se ve lo mismo que antes del área.

**Why this priority**: la mayoría de las visitas no son de socios.

**Independent Test**: comparar lo que descarga la portada ahora y antes de la feature 013, y las capturas de todas las páginas.

**Acceptance Scenarios**:

1. **Given** la portada, **When** se compara con la de antes del área, **Then** solo ha crecido lo que ocupa el acceso de la
   cabecera, y no descarga nada del área.
2. **Given** las páginas públicas y el panel, **When** se comparan sus capturas, **Then** solo cambia lo previsto.

---

### User Story 10 - No guardar datos más de lo necesario (Priority: P2)

Como asociación tengo por escrito qué datos se guardan, por qué y cuánto tiempo, y lo que ya no hace falta se borra solo.

**Why this priority**: guardar de más es un riesgo sin ninguna ventaja, y nadie se acordaría de limpiar a mano.

**Independent Test**: con datos de distintas edades, ejecutar la limpieza y comprobar qué se borra y qué no.

**Acceptance Scenarios**:

1. **Given** sesiones, enlaces, avisos de Stripe y correos más antiguos que su plazo y otros más recientes, **When** se ejecuta
   la limpieza diaria, **Then** solo desaparecen los antiguos, y de los correos solo su dirección.
2. **Given** una cuenta que lleva más de 30 días sin confirmar su correo y no tiene nada asociado, **When** se ejecuta,
   **Then** se borra; si tiene una cuota, una invitación o pidió otro enlace hace poco, se conserva.
3. **Given** que la limpieza lleva más de un día sin terminar bien, **When** se abre el resumen del panel, **Then** lo avisa y
   dice qué hacer.
4. **Given** el inventario de datos, **When** se añade una tabla nueva que no figura en él, **Then** las pruebas fallan.

### Edge Cases

- **Un módulo se pone en pausa mientras alguien rellena un formulario**: al enviarlo se le explica, y no pierde lo escrito.
- **Se cierra «Artículos exclusivos» con pedidos sin recoger**: el catálogo desaparece, pero cada persona sigue viendo y
  gestionando los suyos en «Mis pedidos».
- **Se cierra «Entrenamientos» con personas apuntadas**: el panel recuerda, antes de guardar, que en ese caso conviene «En
  pausa».
- **Se cierran las cuentas nuevas**: quien ya tiene cuenta entra igual, y las invitaciones de la administración siguen
  sirviendo.
- **Un enlace de un correo lleva a un módulo cerrado**: la página lo explica; no es un error.
- **Se cierra la contratación con un pago a medias**: la persona puede terminarlo o anularlo.
- **La persona pide sus datos muchas veces seguidas**: hay un máximo por hora, y se le dice cuánto esperar.
- **Dos limpiezas a la vez, o una limpieza mientras alguien confirma su correo**: nadie pierde una cuenta que acaba de
  confirmar.
- **Falla una parte de la limpieza**: las demás se hacen y el fallo queda a la vista.
- **Se restaura una copia más nueva que la versión instalada**: se dice y no se continúa.
- **Fin de mes y años bisiestos**: una cuota que empieza el 29 de febrero o el 31 de un mes caduca en la fecha prevista.
- **Stripe no responde durante un pago, una baja o la conciliación**: no se pierde ni se duplica nada, y se puede reintentar.
- **El proceso de correo o la tarea de avisos se paran unas horas**: al volver, recuperan lo pendiente sin repetir.

## Requirements *(mandatory)*

### Functional Requirements

**Comprobación del conjunto**

- **FR-001**: MUST existir un guion reproducible por cada uno de los cinco recorridos de entrega de la especificación
  funcional §4. Cada uno actúa como lo haría una persona, contra la instalación completa, y deja los datos como estaban.
- **FR-002**: Cada pantalla de los cinco recorridos MUST resolver los estados vacío, carga, error recuperable, sesión caducada
  y acceso denegado, y eso MUST comprobarse.
- **FR-003**: Todas las pantallas del área y de su panel MUST tener 0 incumplimientos WCAG AA y ningún desbordamiento
  horizontal a 360, 768, 1024 y 1440 px. La lista de pantallas MUST salir del propio código, de modo que una nueva sin revisar
  haga fallar la comprobación.
- **FR-004**: Los formularios y diálogos MUST poder usarse solo con el teclado, con el foco visible y devuelto al cerrar, y los
  errores anunciados.
- **FR-005**: Las URLs, las pantallas, los metadatos y las páginas 404 de la web pública MUST ser los aprobados. El contenido
  público MUST NOT incluir nada del área, tampoco el estado de sus módulos.
- **FR-006**: La portada MUST NOT descargar nada del área, y su peso respecto a antes de la feature 013 MUST crecer solo por el
  acceso de la cabecera. El límite queda fijado en una comprobación automática.
- **FR-007**: Cada caso de la especificación técnica §12 y del roadmap §4.3 MUST tener al menos una prueba automática
  localizada por su nombre en un documento de trazabilidad.

**Seguridad**

- **FR-008**: Cada operación del área, de su panel y de los avisos de Stripe MUST estar clasificada por quién puede usarla, y
  probada sin sesión, con la sesión del otro ámbito y con cada tipo de cuenta. Una operación sin clasificar MUST hacer fallar
  las pruebas.
- **FR-009**: Toda escritura con sesión MUST rechazarse si viene de otro origen o sin su testigo antifalsificación.
- **FR-010**: Lo que pertenece a otra persona MUST responder igual que lo que no existe.
- **FR-011**: Un archivo privado MUST NOT obtenerse por la dirección pública de archivos, con otra sesión sin permiso ni después
  de retirarse lo que lo contenía.
- **FR-012**: Los avisos de Stripe MUST exigir su firma sobre el cuerpo original, ser del mismo entorno (pruebas o real) y
  aplicarse una sola vez aunque lleguen repetidos o desordenados.
- **FR-013**: Registro, acceso, recuperación, baja de comunicaciones y verificación del carnet MUST NOT revelar si existe una
  cuenta o un carnet. Todas menos la baja MUST tener límites de uso que sobrevivan a un reinicio: a la baja la llaman los
  programas de correo desde direcciones compartidas, y su código no se puede adivinar (024).
- **FR-014**: Ninguna página MUST cargar recursos de terceros ni incumplir la política de seguridad de contenido. La página de
  verificación MUST conservar sus cabeceras de privacidad.
- **FR-015**: Los secretos, las contraseñas, los enlaces de un solo uso y los códigos del carnet MUST NOT aparecer en el
  repositorio, en los registros ni en las respuestas.
- **FR-016**: Toda exportación MUST quedar en la auditoría, y las que se abren con una hoja de cálculo MUST estar protegidas
  frente a fórmulas.
- **FR-017**: Las dependencias MUST tener la versión fijada y no presentar vulnerabilidades conocidas de gravedad alta o
  crítica en lo que se instala en producción.

**Interruptores por módulo**

- **FR-018**: «Ajustes del área» MUST permitir cambiar el estado de cada módulo sin reiniciar nada:

  | Módulo | Estados | Al instalar (P46) |
  |---|---|---|
  | Cuentas nuevas | Abierto · Cerrado | Abierto |
  | Contratación de la cuota | Abierto · Cerrado | Abierto |
  | Ventajas | Abierto · Cerrado | Abierto |
  | Pasaporte | Cerrado · Todas las cuentas · Socios, como hasta ahora, y además «En pausa» | Cerrado |
  | Entrenamientos (quedadas y rutas) | Abierto · En pausa · Cerrado | Cerrado |
  | Artículos exclusivos | Abierto · En pausa · Cerrado | Cerrado |
  | Asociación | Abierto · Cerrado | Cerrado |

- **FR-019**: Al actualizar una instalación, un módulo que ya tenga contenido (quedadas o rutas, campañas, publicaciones) MUST
  seguir abierto.
- **FR-020**: Un módulo **cerrado** MUST anunciarse en el inicio del área como «Disponible próximamente», sin enlace. Sus
  páginas MUST explicarlo a quien llegue por su dirección, y el servidor MUST NOT entregar su contenido a ninguna cuenta.
- **FR-021**: Un módulo **en pausa** MUST poder consultarse y MUST rechazar, en el servidor, cualquier alta o cambio de las
  personas, con un texto que lo explique. MUST seguir admitiendo las salidas: cancelar una plaza o una quedada, retirar una
  ruta propia y anular un pedido. Las pantallas MUST avisar de la pausa antes de que alguien rellene nada.
- **FR-022**: Con la contratación de la cuota cerrada, MUST NOT poder iniciarse ningún pago ni activarse ninguna renovación. MUST
  seguir funcionando: los avisos de Stripe, la conciliación, terminar o anular un pago ya empezado, los cargos de las
  renovaciones ya contratadas, desactivarlas y las altas manuales de la administración.
- **FR-023**: Con las cuentas nuevas cerradas, el registro MUST decirlo y no crear cuentas. Entrar, recuperar la contraseña,
  confirmar el correo y aceptar una invitación MUST seguir funcionando.
- **FR-024**: «Mis pedidos» MUST seguir disponible para quien tenga alguno, aunque «Artículos exclusivos» esté cerrado.
- **FR-025**: El panel MUST funcionar por completo con cualquier combinación de estados, y MUST mostrar en cada sección que su
  módulo está en pausa o cerrado.
- **FR-026**: Cada cambio de estado MUST quedar en la auditoría y respetar el control de versiones de los ajustes. Cerrar o
  poner en pausa MUST pedir confirmación y decir a qué afecta.
- **FR-027**: Cada escritura que hacen las personas MUST estar asignada a un módulo o declarada como salida; una nueva sin
  asignar MUST hacer fallar las pruebas.

**Datos personales**

- **FR-028**: Cualquier persona con sesión, también sin confirmar el correo, MUST poder descargar desde su perfil un archivo JSON
  con lo que se guarda de ella: cuenta y preferencias, condiciones aceptadas, membresía, carnet, pagos, renovaciones, avisos y
  correos enviados, solicitudes y participaciones, quedadas que organiza y a las que va, rutas, pedidos y archivos subidos.
- **FR-029**: El archivo MUST NOT incluir datos de otras personas, contraseñas, códigos, claves ni notas internas, y MUST decir
  qué contiene. La descarga MUST quedar en la auditoría, tener un máximo por hora y no guardarse en ninguna caché.
- **FR-030**: El operador MUST poder obtener el mismo archivo con una orden del servidor, para atender a quien no puede entrar.
- **FR-031**: Tras una baja, MUST NOT quedar en la base el nombre, los apellidos, el correo, el teléfono ni ningún texto que la
  persona escribiera sobre sí misma, ni los motivos que la administración anotó en su ficha. MUST conservarse sin nombre lo
  económico: anualidades, pagos, renovaciones y pedidos. La auditoría conserva qué se hizo, quién y cuándo, sin los motivos que
  se escribieron de esa persona. El que ella quiera dejar al irse sí queda: es opcional y el formulario MUST avisar de que se
  guarda sin su nombre.
- **FR-032**: La baja MUST aplicar las reglas de cada módulo en una sola operación: sin más cargos, carnet anulado, plazas
  liberadas, quedadas propias a cargo de la organización, regalos sin entregar anulados y pedidos pagados conservados.
- **FR-033**: MUST existir un inventario de los datos personales que diga, por cada tabla y por cada archivo, qué se guarda, por
  qué, cuánto tiempo y qué pasa con la baja. Una tabla sin entrada en el inventario MUST hacer fallar las pruebas.
- **FR-034**: Una limpieza diaria MUST borrar las sesiones y los enlaces caducados o usados hace más de 30 días, los avisos de
  Stripe de más de 13 meses y la dirección de los correos cerrados hace más de 13 meses, sin borrar el registro del envío ni
  sus recuentos. MUST conservar los avisos de Stripe que estén en una incidencia abierta.
- **FR-035**: La limpieza MUST borrar las cuentas con más de 30 días que nunca confirmaron el correo, si no tienen nada asociado,
  no son una invitación de la administración, no están suspendidas y no han pedido otro enlace en esos 30 días.
- **FR-036**: La limpieza MUST NOT tocar anualidades, pagos, renovaciones, pedidos ni auditoría. Un fallo en una parte MUST NOT
  impedir las demás. MUST decir cuánto ha borrado, poder simularse y verse en la salud de los procesos del panel.

**Operación**

- **FR-037**: Una sola orden MUST instalar y actualizar el servidor: copia previa, migraciones, web, correo y tareas programadas
  (avisos, conciliación y limpieza), con sus comprobaciones al final.
- **FR-038**: Volver a la versión anterior MUST dejar la web funcionando y MUST NOT borrar datos.
- **FR-039**: Restaurar una copia MUST hacerse con una sola orden y recuperar todas las tablas y los archivos, también desde una
  copia de una versión anterior. Si la copia no vale, la base actual MUST quedar intacta.
- **FR-040**: Al restaurar, los correos que estaban en la cola MUST cancelarse, un envío a medias MUST quedar detenido y uno
  programado cuya hora ya ha pasado, o que ya no lo estaba así en la base sustituida, MUST volver a borrador. La orden MUST
  decir cuántos. Quien se dio de baja, retiró un permiso, perdió un acceso o cambió su contraseña después de la copia MUST
  seguir igual. Si la base sustituida no se puede leer, MUST NOT restaurarse sin que el operador lo pida expresamente. Ningún
  número de socio, QR, enlace o cliente de pago entregado después MUST valer para otra persona.
- **FR-041**: El operador MUST poder conocer con una orden, y la administración en el panel, el último éxito de cada proceso, la
  cola de correo y las incidencias de pago abiertas. La orden MUST terminar con error si algo necesita atención, para que un
  vigilante externo pueda usarla.
- **FR-042**: MUST existir un procedimiento de incidencia escrito: cerrar o poner en pausa el módulo, conservar los avisos de
  Stripe, conciliar y comprobar antes de reabrir.
- **FR-043**: La instalación, la actualización, la vuelta atrás y la restauración MUST ensayarse en una copia limpia aparte, con
  HTTPS y un dominio de prueba, y retirarse sin tocar la instalación local.
- **FR-044**: MUST existir la lista de comprobación de los cobros reales, con quién hace cada punto y cómo se comprueba, y con lo
  que depende de la asociación marcado como pendiente.
- **FR-045**: El operador MUST poder comprobar la configuración de Stripe con una orden que solo lee: modo de las claves,
  coherencia con el entorno y precio de cada plan.
- **FR-046**: Esta feature MUST NOT desplegar en producción, cambiar el dominio, activar cobros reales ni fijar ninguna política
  jurídica o fiscal.
- **FR-047**: La documentación MUST quedar al día: arquitectura, operación, desarrollo, mapa de pantallas, variables de
  configuración, `README.md` y `CLAUDE.md`.

### Key Entities

- **Ajustes del área** (ya existe): ganan el estado de cada módulo. No hay tablas nuevas.
- **Módulo**: una sección del área que se abre, se pone en pausa o se cierra.
- **Salida**: algo que una persona puede hacer siempre para dejar de participar: cancelar, anular, desactivar o darse de baja.
- **Archivo de datos propios**: lo que se guarda de una persona, para ella. Se genera al pedirlo y no se conserva.
- **Limpieza**: el proceso diario que borra lo que ha cumplido su plazo.
- **Inventario de datos personales**: qué se guarda, por qué, cuánto y qué pasa con la baja.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Los cinco recorridos terminan sin ningún fallo, y la base local queda igual que antes de ejecutarlos.
- **SC-002**: El 100 % de las pantallas del área y del panel tiene 0 incumplimientos AA y ningún desbordamiento a 360, 768, 1024
  y 1440 px.
- **SC-003**: El 100 % de las operaciones del servidor está clasificado y probado con cada tipo de sesión, y la revisión
  independiente termina sin ningún hallazgo abierto.
- **SC-004**: Un ensayo desde cero instala, actualiza, vuelve atrás y restaura sin intervención manual fuera de las órdenes
  documentadas.
- **SC-005**: Tras restaurar, el 100 % de las tablas y de los archivos coincide con la copia, y ninguna persona recibe un correo
  repetido.
- **SC-006**: Un cambio de estado de un módulo tiene efecto en la siguiente petición, y con la contratación cerrada se confirma
  el 100 % de los pagos ya empezados.
- **SC-007**: Tras una baja, buscar en toda la base el nombre, el correo, el teléfono y los textos de esa persona da 0 resultados.
- **SC-008**: Una persona obtiene sus datos en menos de 5 segundos y en 2 pulsaciones desde su perfil.
- **SC-009**: La portada no descarga ningún archivo del área, y lo que ha crecido desde antes de la feature 013 es como mucho un
  2 % de su JavaScript y su CSS comprimidos.
- **SC-010**: Las capturas de la web pública son idénticas a las anteriores a esta feature, y en el panel solo cambian «Ajustes
  del área», el resumen y los avisos de módulo cerrado.
- **SC-011**: Cada uno de los casos de aceptación del roadmap §4.3 señala una prueba que existe y pasa.

## Assumptions

- Dependen de la asociación y no se inventan: credenciales de producción, autorización de los cobros, criterios definitivos de
  conservación, textos legales y política de devoluciones. Se listan como pendientes; no detienen el resto.
- Los plazos de P47 y P48 son los del propietario. Cambiarlos es editar una constante documentada; no hay pantalla para ello.
- El estado de los módulos no afecta al verificador del carnet ni a los avisos automáticos de la cuota.
- La pasarela conserva su interruptor general en la configuración del servidor (`PAGOS_ACTIVOS`): con él apagado no se inicia
  ningún pago, tampoco de artículos, aunque los módulos estén abiertos.
- El rastro que Stripe guarda de una persona (su ficha de cliente y sus recibos) lo gestiona la asociación desde Stripe; aquí se
  documenta.
- La auditoría es el registro de quién hizo qué y no pierde filas. Con la baja solo se vacía el texto de los motivos sobre esa
  persona, que los escribe la administración y pueden decir su nombre.
- Lo que alguien escribió para el grupo (una quedada, una ruta o su track) no es un texto sobre sí misma: sigue, a nombre de la
  organización, como decidieron la 020 y la 021.
- El ensayo se hace en el equipo de desarrollo con un dominio `.localhost`; la instalación real la pide el propietario.
- «Panel: no perder lo escrito si caduca la sesión» en las fichas de las features 018 a 022 se propuso aparte y no entra aquí.

## Out of Scope

- Desplegar en producción, cambiar el dominio y activar cobros reales.
- Funcionalidad nueva: Wallet, insignias, calendario personal, aportaciones voluntarias, varias cuentas de administración con
  roles.
- Abrir los módulos o cargar contenido real de la asociación.
