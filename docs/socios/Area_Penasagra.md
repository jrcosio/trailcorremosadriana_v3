# Área Peñasagra · Especificación funcional

El Área Peñasagra permitirá a una persona recuperar sus resultados del Trail, hacerse socia y participar en la asociación durante todo el año. El acceso se incorpora a la cabecera y al menú móvil de la web de la carrera. **Inscripciones** conserva su destino actual. El dorsal solidario y las inscripciones deportivas siguen su propio circuito. [Especificación técnica](./Area_Penasagra_Especificacion_Tecnica_React_FastAPI.md)

## 1. Entrada, identidad y acceso

Al abrir un enlace privado, la web pide acceso y recupera el destino interno tras iniciar sesión. El alta gratuita requiere nombre, apellidos, correo y contraseña. La confirmación del correo desbloquea el Pasaporte y la contratación. La persona puede reenviar el enlace, recuperar la contraseña y cerrar sesión. Una sesión caducada durante una compra permite volver a consultar la misma operación.

| Persona | Qué puede hacer |
|---|---|
| Visitante o comercio | Consultar la web pública, crear cuenta y verificar un carnet presentado por su titular. |
| Corredor con correo verificado | Editar su perfil, reclamar resultados, descargar sus diplomas y consultar sus operaciones. |
| Socio vigente | Además, presentar carnet, consultar ventajas, solicitar artículos exclusivos gratuitos o de pago y acceder a las actividades y publicaciones de su audiencia. |
| Antiguo socio | Conserva perfil, Pasaporte, recibos y pedidos propios, incluso pendientes de entrega. Puede renovar. |
| Organizador designado | Crear quedadas y gestionar sus propias actividades e inscritos. La designación es expresa e independiente de la cuota. |
| Administración | Gestionar el área desde el panel actual. Las suspensiones, vinculaciones, exportaciones y cambios de publicación quedan registrados. |

Se propone **Pasaporte gratuito** para facilitar la entrada desde las clasificaciones. La asociación validará este criterio antes de abrir el registro. Las actividades y documentos reservados tendrán audiencia de socios por defecto. Ampliar una audiencia será una decisión explícita de publicación.

## 2. Pantallas y referencias visuales

Las láminas agrupan pantallas consecutivas de un mismo recorrido. Los datos de muestra, dibujos de marca, QR, precios y fechas sirven para leer la composición. El desarrollo usará el logotipo oficial del componente LogoImg, las fuentes locales Barlow Condensed y Manrope y los valores publicados por la asociación. En los doce mockups generados con GPT, el índice recoge el encargo de cada lámina. La composición ilustra el recorrido; los campos, permisos, textos de estado y colores definitivos se rigen por esta especificación y las hojas de estilo de la web. En administración se conserva la barra lateral verde y en la web, la cabecera blanca. [Clasificaciones actuales](../img/readme/clasificaciones.jpg) · [Panel actual](../img/readme/panel.jpg)

| Referencia | Pantalla o estado | Acción principal |
|---|---|---|
| [01 · Cuenta](imagen_mockup/01-cuenta.png) | Acceso, registro, verificación y recuperación | Entrar, confirmar correo o restablecer contraseña con enlace de un uso. |
| [02 · Carnet](imagen_mockup/02-carnet.png) | Inicio, ventajas y edición de perfil | Mostrar el QR desde el móvil, ver las condiciones de una ventaja y actualizar datos. |
| [03 · Cuotas](imagen_mockup/03-cuotas.png) | Contratación, pagos y retorno de Stripe | Elegir cuota y renovación, consultar resultado, gestionar suscripción y descargar recibo disponible. |
| [04 · Verificación](imagen_mockup/04-verificar.png) | Verificador público en móvil | Comprobar la vigencia en el momento del escaneo. |
| [05 · Pasaporte](imagen_mockup/05-pasaporte.png) | Historial deportivo y solicitud de vinculación | Identificar una participación, consultar la resolución y descargar diploma. |
| [06 · Quedadas](imagen_mockup/06-quedadas.png) | Agenda, ficha y editor de organización | Apuntarse, cancelar plaza, descargar GPX y gestionar asistencia. |
| [07 · Artículos exclusivos](imagen_mockup/07-articulos-exclusivos.png) | Catálogo, ficha de artículo y Mis pedidos | Solicitar un regalo o comprar un artículo y consultar su entrega. |
| [08 · Asociación](imagen_mockup/08-asociacion.png) | Impacto por ejercicio, boletín y documentación | Leer una publicación y descargar el documento permitido. |
| [09 · Gestión de socios](imagen_mockup/09-gestion.png) | Resumen, listado, ficha y pagos | Localizar incidencias, revisar movimientos y exportar el filtro. |
| [10 · Configuración](imagen_mockup/10-configuracion.png) | Planes, empresas, editor de oferta y comunicaciones | Configurar, publicar y revisar avisos. |
| [11 · Operaciones](imagen_mockup/11-operaciones.png) | Vinculaciones, participantes, campañas y publicaciones | Resolver solicitudes, coordinar quedadas, cerrar lotes y publicar documentos. |
| [12 · Editores](imagen_mockup/12-editores.png) | Campaña, pedido, empresa colaboradora y plan | Configurar el artículo como gratuito o de pago, registrar entrega, editar una empresa y configurar las modalidades de renovación. |

El perfil, los pedidos y los recibos son accesibles desde Inicio. El área presenta cinco destinos estables: **Mi perfil y carnet**, **Artículos exclusivos**, **Pasaporte**, **Quedadas** y **Asociación**. Con sesión gratuita se explicará qué habilita la cuota antes de ofrecer el alta. Las secciones de gestión usan la misma ficha para alta y edición, y muestran detalle, participantes o incidencias en contexto. Checkout y Customer Portal se abren en las páginas alojadas por Stripe.

## 3. Recorridos y condiciones de aceptación

### Mi perfil, carnet y ventajas

La persona puede actualizar teléfono, tallas opcionales de camiseta y sudadera, preferencias de comunicación y consentimiento opcional para figurar en listados. El cambio de correo exige verificar la nueva dirección. La visibilidad del nombre parte desactivada. Un socio ve su nombre, número estable, modalidad, estado en palabras, fin de vigencia, QR y la mención «Corremos por Adriana». Una cuenta gratuita ve «Hazte socio». Una caducada ve «Renovar». Si existe una operación abierta, se ofrece consultar su estado.

La pantalla del comercio debe resolver el escaneo con una sola lectura. Una comprobación vigente muestra «Socio activo», el nombre mínimo de cotejo y la vigencia. Con carnet caducado, suspendido, revocado o desconocido se muestra «Membresía no activa» sin identidad. Si el servicio está caído, se muestra «No se ha podido verificar» y Reintentar. Una captura antigua del carnet conduce a una comprobación actualizada.

Cada ventaja incluye comercio, beneficio, condiciones, vigencia y, si están disponibles, dirección y contacto. Solo aparece bajo el carnet mientras coincidan empresa habilitada para el directorio, publicación, fechas y modalidad. Publicar, despublicar o archivar desde el panel debe reflejarse en la siguiente consulta. Una página pública de colaboradores nunca entrega códigos ni condiciones reservados.

### Alta, renovación y justificantes

El usuario elige Base o Colaborador, consulta el precio anual confirmado y selecciona renovación manual o automática. La automática exige aceptación expresa del cargo futuro. Antes de salir hacia Stripe se muestran concepto, total, periodicidad y condiciones. Si faltan precios o configuración, la pantalla informa de que el alta está temporalmente indisponible.

| Situación | Resultado visible |
|---|---|
| Alta manual confirmada | Se asigna número de socio y comienza una anualidad de doce meses. |
| Renovación manual con anualidad vigente | Se conserva el tiempo ya pagado. Tras caducar, el periodo comienza en el nuevo pago. |
| Renovación automática | La factura anual confirmada genera un periodo. Desactivar la siguiente renovación mantiene el acceso hasta el fin pagado. |
| Retorno del navegador antes de confirmación | «Verificando el pago», consulta limitada y enlace a Mis pagos. Cerrar la pestaña permite retomar la consulta. |
| Fallo o abandono | El detalle indica el estado conocido y ofrece reintento cuando se resuelva el intento anterior. El periodo vigente conserva su fecha. |
| Reembolso o disputa | Administración ve importe e incidencia. La política aprobada determina cualquier revocación. |

El usuario puede consultar historial y recibos, actualizar su método de pago en el portal y solicitar la baja desde la ficha. La ficha distingue desactivar renovación, suspender beneficios y tramitar la baja de la cuenta. Las cuotas, compras y posibles aportaciones voluntarias se contabilizan por separado. Administración puede revisar incidencias y resincronizar con Stripe. Los avisos de alta, renovación, próximo cargo o vencimiento, cancelación y fallo se registran con su resultado.

### Pasaporte y diplomas

Desde Pasaporte se elige edición, prueba y dorsal y se solicita revisión con información privada suficiente para contrastar la participación. Quien revisa coteja la solicitud con evidencia de organización, puede pedir aclaración y deja constancia de la resolución. Una coincidencia de nombre, dorsal público o club por sí sola resulta insuficiente. Una fila solo puede adjudicarse a una cuenta. El solicitante ve pendiente, aprobada, requiere información o rechazada y la indicación del siguiente paso.

El historial muestra las participaciones verificadas de clasificaciones publicadas, incluido su estado deportivo. Las estadísticas cuentan ediciones distintas finalizadas, suman kilómetros y desnivel conocidos y comparan tiempos válidos de recorridos equivalentes. En la tabla aparecen año, prueba, dorsal, tiempo y puesto oficiales. Ritmo y puesto de categoría se muestran cuando se pueden determinar de forma fiable. Un dato ausente se representa con raya. El diploma PDF requiere resultado finalizado, vigente y vinculado. Se usa plantilla oficial por edición o una plantilla institucional común con nombre, edición, distancia, tiempo y puesto. Una corrección del CSV deja en revisión las vinculaciones afectadas hasta verificar la nueva fila.

### Entrenamientos y quedadas

La agenda se ordena por próxima salida. Cada ficha incluye fecha y hora peninsular, punto de encuentro, responsable, recorrido, distancia y desnivel aproximados, dificultad, ritmo, recomendaciones, inscritos, aforo y GPX opcional. **Me apunto** confirma una plaza si queda aforo. El último cupo se asigna a una sola persona incluso ante dos peticiones simultáneas. Cambiar a **Cancelar mi plaza** libera la plaza. Si termina el plazo, se completa el grupo o se cancela la actividad, la ficha explica el motivo.

El organizador crea o edita desde el móvil, consulta el listado operativo de su quedada y puede cancelarla indicando el motivo. El resto de socios ve el recuento y solo los nombres con consentimiento. Una cancelación conserva el listado para informar a inscritos y retira el botón de alta. Calendario personal y avisos generales de cambios quedan como ampliaciones.

### Artículos exclusivos

La asociación puede ofrecer a sus socios una pulsera de regalo, una sudadera de pago, unos calcetines o cualquier otro artículo físico. Al publicar una campaña elige qué ofrece, cómo se recoge y, **para cada artículo**, si es gratuito o de pago. Una pulsera también puede venderse y una sudadera puede regalarse. Los ejemplos del mockup ilustran esas posibilidades y dejan el catálogo abierto.

En el catálogo, cada artículo muestra su foto, nombre y «Gratis» o su precio final. En la ficha se indica el plazo de solicitud, el lugar o modalidad de entrega y las condiciones. Solo se pide elegir variante si el artículo tiene opciones, por ejemplo una talla para una sudadera o un intervalo de números para calcetines. Una pulsera de modelo único se solicita directamente. La asociación puede fijar un máximo de unidades por socio y artículo y comunicarlo antes de confirmar.

| Modalidad | Acción del socio | Resultado |
|---|---|---|
| Gratuito | Pulsa **Solicitar gratis** y confirma la cantidad y las condiciones de entrega. | La solicitud queda confirmada en **Mis pedidos**, sin tarjeta, recibo de pago ni paso por Stripe. |
| De pago | Elige la variante cuando corresponda, revisa el total y pulsa **Reservar y pagar**. | Stripe tramita el cobro. El pedido queda pendiente hasta confirmación y entonces aparece como reservado. |

Cada pedido corresponde a un artículo y conserva cantidad, variante si existe, modalidad, precio y condiciones aceptadas. El socio puede seguir tanto regalos como compras desde la confirmación hasta la entrega. «En producción» se usa únicamente en campañas que encarguen fabricación. Para artículos ya disponibles se puede pasar directamente a «Disponible para recogida» y después a «Entregado».

Al cerrar una campaña, organización concilia los cobros pendientes y exporta las **unidades confirmadas** por artículo y, si procede, variante. El lote incluye los regalos confirmados. El fichero de proveedor contiene cantidades sin datos personales. El registro de entregas permite comprobar si un socio ya ha recogido su artículo.

### Asociación y transparencia

Un editor publica entradas del boletín, documentos oficiales o resúmenes por ejercicio, con título, fecha, audiencia y adjunto opcional. Puede guardar borrador, previsualizar, publicar y retirar. El socio puede consultar estatutos, actas, convocatorias y memorias según audiencia. Los importes y destinos aparecen únicamente después de aprobación editorial. Si aún no hay memoria de un ejercicio se indica «Pendiente de publicación». La sección pública de solidaridad sigue siendo el destino abierto de «Corremos por Adriana».

## 4. Entrega y conformidad

| Entrega | Recorrido que debe poder reproducirse |
|---|---|
| 1 · Cuenta y membresía | Alta gratuita → correo verificado → cuota de prueba → carnet → verificación en comercio → renovación o caducidad. Administración publica una ventaja y comprueba su aparición y retirada. |
| 2 · Pasaporte | Solicitar una fila → revisión → historial y diploma → reimportar el CSV → comprobar que se impide atribuir el resultado a otra persona. |
| 3 · Comunidad | Crear quedada desde móvil → disputar la última plaza → cancelar inscripción → consultar inscritos autorizados. |
| 4 · Artículos exclusivos | Solicitar una pulsera gratuita sin talla y comprar una sudadera con talla → comprobar ambas en Mis pedidos → cerrar campaña → exportar las unidades confirmadas → registrar recogida. |
| 5 · Asociación | Guardar acta privada en borrador → publicar → descargar con sesión válida → retirar → comprobar que el enlace anterior deja de dar acceso. |

En cada entrega se probarán estados vacío, carga, error recuperable, sesión caducada y acceso denegado. La navegación por teclado deberá alcanzar formularios, diálogos y botones en orden de lectura, devolver el foco al cerrar y anunciar los errores y cambios de estado. A 360 px se leerá el carnet completo, se podrá mostrar el QR y confirmar una plaza sin desplazamiento horizontal de la página.

**Antes de abrir cada módulo**, la asociación deberá fijar las cuotas y condiciones de baja, política de incidencias económicas, calendario de avisos, responsables, criterios de vinculación y audiencias. Para cada campaña de artículos exclusivos decidirá artículos, modalidad gratuita o de pago, variantes, límites de unidades, plazos y condiciones de entrega y cancelación. Las compras incluirán condiciones de devolución. Para transparencia deberá identificar la persona responsable de revisar adjuntos e importes. La incorporación a Wallet, las insignias, el calendario y las aportaciones extra independientes quedan para una decisión posterior.
