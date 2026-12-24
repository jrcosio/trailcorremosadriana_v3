# Mapa de pantallas

El paquete contiene **16 fichas públicas/de revisión** y **24 fichas de administración**, con creación y edición documentadas por separado.

Cada ficha describe objetivo, composición, datos, acciones, estados y criterios de aceptación. Las rutas `:id` son dinámicas; los enlaces actuales de ejemplo se conservan en `/pantallas`.

## Web pública y revisión

| Pantalla | URL | Ficha |
|---|---|---|
| Inicio | `/` | [Abrir](screens/publica/01-inicio.md) |
| Pruebas y recorridos | `/carreras` | [Abrir](screens/publica/02-carreras.md) |
| Trail Peñasagra | `/carreras/trail-27k` | [Abrir](screens/publica/03-trail-27k.md) |
| Speed Trail | `/carreras/speed-14k` | [Abrir](screens/publica/04-speed-14k.md) |
| Familiar Peñasagra | `/carreras/familiar-7k` | [Abrir](screens/publica/05-familiar-7k.md) |
| Inscripciones | `/inscripciones` | [Abrir](screens/publica/06-inscripciones.md) |
| Noticias | `/noticias` | [Abrir](screens/publica/07-noticias.md) |
| Detalle de noticia | `/noticias/:id` | [Abrir](screens/publica/08-noticia-detalle.md) |
| Galería de imágenes | `/galeria` | [Abrir](screens/publica/09-galeria.md) |
| Detalle de álbum | `/galeria/:id` | [Abrir](screens/publica/10-album.md) |
| Clasificaciones | `/clasificaciones` | [Abrir](screens/publica/11-clasificaciones.md) |
| Reglamento | `/reglamento` | [Abrir](screens/publica/12-reglamento.md) |
| Corremos por Adriana | `/solidaridad` | [Abrir](screens/publica/13-solidaridad.md) |
| Patrocinadores y colaboradores | `/patrocinadores` | [Abrir](screens/publica/14-patrocinadores.md) |
| Contacto | `/contacto` | [Abrir](screens/publica/15-contacto.md) |
| Índice de revisión | `/pantallas` | [Abrir](screens/publica/16-indice-pantallas.md) |

## Administración

| Pantalla | URL | Ficha |
|---|---|---|
| Acceso de administrador | `/admin (sin sesión)` | [Abrir](screens/admin/01-acceso.md) |
| Resumen del administrador | `/admin (con sesión)` | [Abrir](screens/admin/02-resumen.md) |
| Noticias · listado | `/admin/noticias` | [Abrir](screens/admin/03-noticias-listado.md) |
| Noticias · crear | `/admin/noticias/nuevo` | [Abrir](screens/admin/04-noticias-nuevo.md) |
| Noticias · editar | `/admin/noticias/:id` | [Abrir](screens/admin/05-noticias-editar.md) |
| Clasificaciones · listado | `/admin/clasificaciones` | [Abrir](screens/admin/06-clasificaciones-listado.md) |
| Clasificaciones · crear | `/admin/clasificaciones/nuevo` | [Abrir](screens/admin/07-clasificaciones-nuevo.md) |
| Clasificaciones · editar | `/admin/clasificaciones/:id` | [Abrir](screens/admin/08-clasificaciones-editar.md) |
| Galería · listado | `/admin/galeria` | [Abrir](screens/admin/09-galeria-listado.md) |
| Galería · crear | `/admin/galeria/nuevo` | [Abrir](screens/admin/10-galeria-nuevo.md) |
| Galería · editar | `/admin/galeria/:id` | [Abrir](screens/admin/11-galeria-editar.md) |
| Pruebas y rutas · listado | `/admin/recorridos` | [Abrir](screens/admin/12-recorridos-listado.md) |
| Pruebas y rutas · crear | `/admin/recorridos/nuevo` | [Abrir](screens/admin/13-recorridos-nuevo.md) |
| Pruebas y rutas · editar | `/admin/recorridos/:id` | [Abrir](screens/admin/14-recorridos-editar.md) |
| Patrocinadores · listado | `/admin/patrocinadores` | [Abrir](screens/admin/15-patrocinadores-listado.md) |
| Patrocinadores · crear | `/admin/patrocinadores/nuevo` | [Abrir](screens/admin/16-patrocinadores-nuevo.md) |
| Patrocinadores · editar | `/admin/patrocinadores/:id` | [Abrir](screens/admin/17-patrocinadores-editar.md) |
| Colaboradores · listado | `/admin/colaboradores` | [Abrir](screens/admin/18-colaboradores-listado.md) |
| Colaboradores · crear | `/admin/colaboradores/nuevo` | [Abrir](screens/admin/19-colaboradores-nuevo.md) |
| Colaboradores · editar | `/admin/colaboradores/:id` | [Abrir](screens/admin/20-colaboradores-editar.md) |
| Inscripciones | `/admin/inscripciones` | [Abrir](screens/admin/21-inscripciones.md) |
| Fecha y contador | `/admin/evento` | [Abrir](screens/admin/22-evento.md) |
| Reglamento | `/admin/reglamento` | [Abrir](screens/admin/23-reglamento.md) |
| Contacto y ajustes | `/admin/ajustes` | [Abrir](screens/admin/24-ajustes.md) |

## Área Peñasagra (features 013 a 025)

Añadidas por las features 013 a 025 (decisiones P14 y P17). No tienen ficha en este paquete: su referencia
es la especificación de cada una (`specs/NNN-*/spec.md`, por historia) y las láminas del área. Solo existen con el
área encendida (`AREA_ACTIVA=si`); apagada, todas responden 404. Son `noindex` y `robots.txt`
las excluye.

Cada sección se abre por separado (025 US6, decisión P46). Cerrada, su dirección muestra «Disponible próximamente»; en
pausa, se consulta con un aviso y sin los botones de alta.

| Pantalla | URL | Referencia |
|---|---|---|
| Inicio del área (cinco destinos) | `/area-penasagra` | 013 US3 · [lámina 01](../socios/imagen_mockup/01-cuenta.png) |
| Inicio del área · bloque de membresía: carnet con «Ampliar QR», «Hazte socio», «Renovar» o aviso de suspensión | `/area-penasagra` | 014 US2 · [lámina 02](../socios/imagen_mockup/02-carnet.png) |
| Inicio del área · «Ventajas» debajo del carnet, por empresa, con su detalle y «Ver código»; a quien no es socio, una invitación | `/area-penasagra` | 018 US3 y US5 · [lámina 02](../socios/imagen_mockup/02-carnet.png) |
| Acceso | `/area-penasagra/acceso` | US3 |
| Registro | `/area-penasagra/registro` | US1 · [lámina 01](../socios/imagen_mockup/01-cuenta.png) |
| Verificación del correo | `/area-penasagra/verificacion` | US2 y US6 |
| Recuperar la contraseña | `/area-penasagra/recuperar` | US4 |
| Mi perfil (datos, correo, contraseña y baja) | `/area-penasagra/perfil` | US5, US6 y US9 · [lámina 02](../socios/imagen_mockup/02-carnet.png) («Editar perfil») |
| Activa tu cuenta (invitación desde el panel) | `/area-penasagra/invitacion` | 014 US10 (decisión P22) |
| Mi membresía: modalidad, resumen antes de pagar, «Continuar al pago» o el pago sin terminar (continuar o anular) | `/area-penasagra/membresia` | 015 US1, US4 y US6 (decisiones P26 y P27) · [lámina 03](../socios/imagen_mockup/03-cuotas.png) |
| Inicio del área · la renovación en una línea, con «Ver mi renovación» (solo si la tiene) | `/area-penasagra` | 016 US3 |
| Mi membresía · renovación manual o automática, con su aceptación, y el bloque «Renovación» (activa, desactivada, cobro fallido, cobrando o sin terminar) | `/area-penasagra/membresia` | 016 US1–US6 (decisiones P28 y P29) · [lámina 03](../socios/imagen_mockup/03-cuotas.png) |
| Resultado del pago: «Verificando el pago», confirmado, no completado, en revisión o revisado | `/area-penasagra/pagos/resultado?pago=:id` | 015 US3 y US8 |
| Mis pagos, con «Ver recibo» | `/area-penasagra/pagos` | 015 US5 · [lámina 03](../socios/imagen_mockup/03-cuotas.png) |
| Mi Pasaporte: resumen, participaciones con «Descargar diploma», marcas por recorrido y solicitudes con su estado (o por qué no se puede usar) | `/area-penasagra/pasaporte` | 019 US1, US4, US5, US6 y US8 · [lámina 05](../socios/imagen_mockup/05-pasaporte.png) |
| Vincular una participación: edición, prueba, dorsal e información privada | `/area-penasagra/pasaporte/vincular` | 019 US1 · [lámina 05](../socios/imagen_mockup/05-pasaporte.png) |
| Inicio del área · aviso de que hay preguntas por responder, y «Pasaporte» como enlace si está abierto | `/area-penasagra` | 019 US8 y US9 |
| Clasificaciones · enlace al Pasaporte, solo si está abierto | `/clasificaciones` | 019 US9 |
| Quedadas: agenda de próximas y pasadas, con «Organizar quedada» para quien organiza | `/area-penasagra/entrenamientos` y `?ver=pasadas` | 020 US3 · [lámina 06](../socios/imagen_mockup/06-quedadas.png) |
| Ficha de una quedada: la salida, «Tu plaza», el recorrido con «Descargar GPX» y quién va; para quien la organiza, además, el listado, «Editar» y «Cancelar la quedada» | `/area-penasagra/entrenamientos/:id` | 020 US3 a US8 · [lámina 06](../socios/imagen_mockup/06-quedadas.png) |
| Organizar una quedada, o editarla (o por qué no se puede) | `/area-penasagra/entrenamientos/nueva` y `/area-penasagra/entrenamientos/:id/editar` | 020 US2 y US9 |
| Organizar una quedada · «Elegir una ruta», con la biblioteca en un diálogo; y, en la ficha de la quedada, el enlace a su ruta | `/area-penasagra/entrenamientos/nueva`, `/:id/editar` y `/:id` | 021 US3 y US4 |
| Rutas: la biblioteca, con sus filtros, y «Mis rutas» y «Crear ruta» para quien organiza (o por qué no se puede ver) | `/area-penasagra/entrenamientos/rutas`, con `?dificultad=`, `?distancia=` y `?ver=mias` | 021 US2 y US5 (decisiones P35 y P37) |
| Ficha de una ruta: el recorrido, «Descargar GPX», Wikiloc, el perfil de altitud y las próximas quedadas que la usan; para su autor, «Editar la ruta» y «Retirar la ruta» | `/area-penasagra/entrenamientos/rutas/:id` | 021 US2, US4, US5 y US6 (decisiones P36 y P38) |
| Crear una ruta, o editarla (o por qué no se puede) | `/area-penasagra/entrenamientos/rutas/nueva` y `/area-penasagra/entrenamientos/rutas/:id/editar` | 021 US1, US5 y US6 |
| Artículos exclusivos: el catálogo de las campañas abiertas, con «Catálogo» y «Mis pedidos» (o por qué no se puede ver) | `/area-penasagra/articulos-exclusivos` | 022 US2 y US9 · [lámina 07](../socios/imagen_mockup/07-articulos-exclusivos.png) |
| Ficha de un artículo: foto, precio, plazo, recogida, condiciones y «Solicitar gratis» o «Reservar y pagar» | `/area-penasagra/articulos-exclusivos/:id` | 022 US3, US4 y US5 (decisión P42) |
| Mis pedidos: el progreso, la recogida, el recibo, continuar o anular un pago y anular un regalo | `/area-penasagra/pedidos` | 022 US7 y US9 (decisión P39) |
| Resultado del pago y Mis pagos · la compra de un artículo, con su nombre | `/area-penasagra/pagos/resultado` y `/area-penasagra/pagos` | 022 US4 |
| Asociación: el destino de las aportaciones, el boletín interno y los documentos del ejercicio elegido | `/area-penasagra/asociacion` y `?ejercicio=` | 023 US3, US5 y US7 · [lámina 08](../socios/imagen_mockup/08-asociacion.png) |
| Una publicación: el texto, la foto, el reparto con su tabla y su anillo, y «Descargar» | `/area-penasagra/asociacion/:id` | 023 US3, US4 y US5 |
| Novedades por correo: dejar de recibirlas desde un correo, sin iniciar sesión (confirmar, hecho, o por qué no se puede) | `/area-penasagra/comunicaciones/baja?token=` (el código se quita de la dirección) | 024 US4 |
| Mi perfil · qué son las novedades, bajo su casilla | `/area-penasagra/perfil` | 024 US4 |
| Una sección sin abrir: para qué sirve y «Volver al inicio del área» (en Artículos exclusivos, además, «Ver mis pedidos») | La de cada sección: `/pasaporte`, `/entrenamientos`, `/articulos-exclusivos` y `/asociacion`, y las que cuelgan de ellas | 025 US6 |
| Mi perfil · «Una copia de tus datos», con «Descargar mis datos», y qué se conserva al darse de baja | `/area-penasagra/perfil` | 025 US7 |
| Verificador del carnet, sin cabecera ni pie: «Socio activo», «Membresía no activa», «No se ha podido verificar» o el límite | `/verificar/:codigo` (43 caracteres) | 014 US3 · [lámina 04](../socios/imagen_mockup/04-verificar.png) |

Las referencias sin número de feature son de la 013.

En el panel, grupo «ÁREA PEÑASAGRA» de la barra lateral (013 US8; la 014 añade Socios y Planes; la 015, Cuotas y pagos e Incidencias; la 017, Avisos y Ajustes del área; la 018, Empresas y ventajas; la 019, Vinculaciones; la 020, Quedadas y Organizadores; la 021, Rutas; la 022, Campañas y Pedidos; la 023, Publicaciones, y la 024, Comunicaciones):

| Pantalla | URL | Referencia |
|---|---|---|
| Resumen del área (con el bloque de socios, las altas y las cuotas del periodo, el estado de los pagos, las empresas y ventajas a la vista, las vinculaciones que esperan, las quedadas próximas, los avisos y la salud de los procesos, con su alerta) | `/admin/area-penasagra` | 013 US8, 014 US8, 015 US7 y US9, 017 US8, 018 US7 y 019 US2 |
| Socios · listado (filtros en la dirección y exportación CSV) | `/admin/area-penasagra/socios` | 014 US5 |
| Socios · ficha (anualidades, renovación automática con «Resincronizar», sus avisos con «Reenviar un aviso», suspender, reactivar, regenerar el carnet y revocar) | `/admin/area-penasagra/socios/:id` | 014 US1, US5, US6 y US9, 016 US8 y 017 US6 |
| Cuentas · listado (con «Crear cuenta e invitar») | `/admin/area-penasagra/cuentas` | 013 US8 y 014 US10 |
| Cuentas · ficha (con «Registrar anualidad» y «Reenviar invitación») | `/admin/area-penasagra/cuentas/:id` | 013 US8 y 014 US1 y US10 |
| Planes · listado | `/admin/area-penasagra/planes` | 014 US7 |
| Planes · editor (con las referencias de precio único y anual, comprobadas en Stripe, la renovación automática y el aviso al cambiar la cuota) | `/admin/area-penasagra/planes/:id` | 014 US7, 015 US9 y 016 US10 |
| Cuotas y pagos · listado (filtros en la dirección y exportación CSV) | `/admin/area-penasagra/pagos` | 015 US7 · [lámina 09](../socios/imagen_mockup/09-gestion.png) |
| Cuotas y pagos · ficha del pago (solo lectura: referencias, lo devuelto, la disputa, avisos e incidencias) | `/admin/area-penasagra/pagos/:id` | 015 US7 y US8, y 016 US7 |
| Incidencias (con «Resolver» y nota) | `/admin/area-penasagra/incidencias` | 015 US7 y US8 |
| Empresas y ventajas · los dos listados (filtros en la dirección) | `/admin/area-penasagra/ventajas` y `?vista=ventajas` | 018 US1 y US7 · [lámina 10](../socios/imagen_mockup/10-configuracion.png) |
| Empresas y ventajas · añadir una empresa (un colaborador que ya está o una nueva) | `/admin/area-penasagra/ventajas/nueva` | 018 US1 |
| Empresas y ventajas · ficha de la empresa (dos interruptores, sus ventajas y «Archivar la empresa») | `/admin/area-penasagra/ventajas/:id` | 018 US1 y US4 · [lámina 12](../socios/imagen_mockup/12-editores.png) |
| Empresas y ventajas · editor de una ventaja, con vista previa y publicación | `/admin/area-penasagra/ventajas/:id/nueva` y `/admin/area-penasagra/ventajas/:id/:ventaja` | 018 US2 |
| Vinculaciones · listado (filtros en la dirección) | `/admin/area-penasagra/vinculaciones` | 019 US2 · [lámina 11](../socios/imagen_mockup/11-operaciones.png) |
| Vinculaciones · expediente: lo que pide la persona, la fila oficial, lo que ha cambiado y la decisión | `/admin/area-penasagra/vinculaciones/:id` | 019 US2, US3, US7 y US8 · [lámina 11](../socios/imagen_mockup/11-operaciones.png) |
| Quedadas · listado (filtros en la dirección) | `/admin/area-penasagra/quedadas` | 020 US10 · [lámina 11](../socios/imagen_mockup/11-operaciones.png) |
| Quedadas · organizar una desde el panel | `/admin/area-penasagra/quedadas/nueva` | 020 US10 |
| Quedadas · ficha: el formulario (o los datos, si ya ha salido o está cancelada), los participantes con «Liberar plaza» y «Cancelar la quedada» | `/admin/area-penasagra/quedadas/:id` | 020 US10 · [lámina 11](../socios/imagen_mockup/11-operaciones.png) |
| Rutas · listado (filtros en la dirección) | `/admin/area-penasagra/rutas` | 021 US5 |
| Rutas · crear una desde el panel | `/admin/area-penasagra/rutas/nueva` | 021 US1 |
| Rutas · ficha: el formulario, el perfil, «Retirar la ruta» o «Volver a publicar» y las quedadas que la usan | `/admin/area-penasagra/rutas/:id` | 021 US5 |
| Campañas · listado | `/admin/area-penasagra/campanas` | 022 US1 |
| Campañas · crear una | `/admin/area-penasagra/campanas/nueva` | 022 US1 |
| Campañas · ficha: los artículos, las unidades pedidas, el avance de los pedidos, los datos, y abrir, cerrar o descargar el encargo | `/admin/area-penasagra/campanas/:id` | 022 US1, US6 y US8 · [lámina 12](../socios/imagen_mockup/12-editores.png) |
| Pedidos · listado (filtros en la dirección) | `/admin/area-penasagra/pedidos` | 022 US8 |
| Pedidos · ficha: lo pedido, su pago, el siguiente paso, anular o admitir con un motivo y el historial | `/admin/area-penasagra/pedidos/:id` | 022 US8 y US10 |
| Publicaciones · listado (filtros en la dirección) | `/admin/area-penasagra/publicaciones` | 023 US1 · [lámina 11](../socios/imagen_mockup/11-operaciones.png) |
| Publicaciones · crear una | `/admin/area-penasagra/publicaciones/nueva` | 023 US1 y US6 |
| Publicaciones · ficha: el formulario, la vista previa y publicar, retirar, volver a publicar o borrar | `/admin/area-penasagra/publicaciones/:id` | 023 US2, US6 y US8 |
| Comunicaciones · listado de envíos (filtros en la dirección) | `/admin/area-penasagra/comunicaciones` | 024 US1 |
| Comunicaciones · crear un envío, con el recuento de a quién llega | `/admin/area-penasagra/comunicaciones/nueva` | 024 US1 y US2 |
| Comunicaciones · ficha: el formulario, la vista previa, la prueba, enviar o programar, y cómo va, con «Detener» y «Reintentar los fallidos» | `/admin/area-penasagra/comunicaciones/:id` | 024 US1 a US3 y US5 a US9 (decisiones P44 y P45) |
| Organizadores · vigentes y revocadas, con «Designar» y «Revocar» | `/admin/area-penasagra/organizadores` y `?estado=revocadas` | 020 US1 |
| Auditoría | `/admin/area-penasagra/auditoria` | 013 US8 |
| Avisos (en cola, fallidos, enviados y omitidos; filtros en la dirección y «Reintentar») | `/admin/area-penasagra/avisos` | 017 US6 |
| Ajustes del área (los módulos: abrir, poner en pausa o cerrar cada sección, con confirmación; días de aviso, aviso al caducar, horas de la alerta, la información a los socios y lista de plantillas) | `/admin/area-penasagra/ajustes` | 025 US6 (decisión P46), 017 US7, 019 y 024 US10 (decisión P43) |
| Aviso en las secciones de un módulo que no está abierto, con un enlace a los ajustes | Cuentas, Planes, Empresas y ventajas, Vinculaciones, Quedadas, Rutas, Organizadores, Campañas, Pedidos y Publicaciones | 025 US6 |
| Ajustes del área · plantilla (solo lectura, con datos de ejemplo) | `/admin/area-penasagra/ajustes/:plantilla` | 017 US7 |

Sus vistas de diseño (`/pantallas/admin/area-penasagra/…`) muestran un aviso y no llaman a la API.

## Vistas de diseño del panel

Cada URL administrativa dispone de una vista de referencia anteponiendo `/pantallas`: por ejemplo, `/pantallas/admin/noticias/nuevo`. Usa datos iniciales y no permite persistir cambios. No es un mecanismo alternativo de acceso al CMS real.

El shell del administrador (barra lateral, contexto, ver web, mensajes y cierre de sesión) es compartido. Los listados, nuevos y editores son pantallas distintas aunque la implementación reutilice formularios.
