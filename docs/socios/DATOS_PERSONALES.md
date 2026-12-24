# Datos personales del Área Peñasagra

Qué se guarda de cada persona, para qué, cuánto tiempo y qué pasa cuando se da de baja. Lo que ya no hace falta se borra solo.

Este documento describe lo que hace la web. No es un texto legal ni una política de privacidad: eso lo decide la asociación
([lo que falta por decidir](#lo-que-decide-la-asociación)).

## En pocas palabras

- **No se guardan** el DNI, la fecha de nacimiento, la dirección postal, los datos de la tarjeta ni ningún dato de salud.
- **Cada persona ve y descarga lo suyo** desde su perfil, y puede darse de baja sin pedírselo a nadie.
- **Con la baja** se borran su nombre, su correo, su teléfono y lo que escribió sobre sí misma. Se conserva, sin su nombre, lo
  económico: cuotas, pagos, renovaciones y pedidos.
- **Cada día, a las 05:20**, se borra lo que ha cumplido su plazo:

| Qué se borra | Cuándo |
|---|---|
| Sesiones y enlaces de un solo uso | 30 días después de caducar, cerrarse o usarse |
| Cuentas que nunca confirmaron su correo | A los 30 días, si no tienen nada asociado ni han pedido otro enlace |
| Dirección de los correos enviados, fallidos o cancelados | A los 13 meses. Queda qué correo fue y cuándo |
| Avisos de Stripe | A los 13 meses, salvo los de una incidencia sin resolver |
| Contadores de intentos de acceso | Al cabo de una hora |
| Archivos subidos que nadie llegó a usar | Al día siguiente |

Los plazos son los de las decisiones P47 y P48 (`docs/referencia/DISCREPANCIAS.md`) y están en
`backend/app/services/inventario.py`. Si la limpieza deja de funcionar, el resumen del área lo avisa.

## Qué se guarda

La columna «Tabla» es el nombre que tiene en la base de datos. Una prueba impide que se añada una tabla sin explicarla aquí.

### Cuenta y acceso

| Tabla | Qué guarda | Para qué | Cuánto tiempo | Con la baja |
|---|---|---|---|---|
| `cuentas` | Correo, nombre, apellidos, teléfono, tallas, preferencias, condiciones aceptadas y la huella de la contraseña. | Entrar en el área y saber quién es cada persona. | Mientras exista la cuenta. Sin confirmar el correo ni usarla, 30 días. | Queda la fila sin nombre, correo, teléfono, tallas ni motivos. |
| `sesiones_cuenta` | Cuándo se entró y hasta cuándo vale cada sesión. | No pedir la contraseña en cada página. | 30 días desde que caduca o se cierra. | Se cierran todas; se borran en 30 días. |
| `tokens_cuenta` | La huella de los enlaces de un solo uso y, si se cambia de correo, la dirección nueva. | Confirmar el correo, recuperar la contraseña y aceptar una invitación. | 30 días desde que caduca o se usa. | Se borran. |
| `limites_login` | Una huella del origen de la conexión, de la dirección escrita o de la cuenta, y cuántos intentos lleva. | Frenar a quien prueba contraseñas o pide correos sin parar. | Una hora, o lo que dure el bloqueo del panel; se borran cada día. | Se borran solos en ese plazo. |

### Cuota, carnet y dinero

| Tabla | Qué guarda | Para qué | Cuánto tiempo | Con la baja |
|---|---|---|---|---|
| `socios` | Número de socio, plan, si se renueva y, si se suspendió, por qué. | Llevar el registro de socios. | Sin plazo automático: es el registro económico de la asociación. | Quedan el número y el plan, sin motivos. |
| `carnets` | Cuándo se emitió y se anuló cada carnet, y la huella de su código. | Enseñar el carnet y comprobarlo. | Mientras exista la cuenta. | Se anula el que esté en vigor. |
| `anualidades` | Fechas, importe, medio de pago y, en las altas manuales, su motivo. | Saber quién está al corriente y justificar los cobros. | Sin plazo automático: es el registro económico de la asociación. | Se conservan sin nombre ni motivos. |
| `pagos` | Importe, fecha, estado, recibo e identificadores de Stripe. Nunca la tarjeta. | Cobrar, devolver y justificar. | Sin plazo automático: es el registro económico de la asociación. | Se conservan sin nombre. |
| `suscripciones` | Plan, importe, situación y fechas de la renovación automática. | Renovar la cuota a quien lo ha pedido. | Sin plazo automático: es el registro económico de la asociación. | Se desactivan y se conservan sin nombre. |
| `aceptaciones_renovacion` | Qué importe y qué condiciones se aceptaron, y cuándo. | Demostrar que la persona aceptó la renovación automática. | Sin plazo automático: es el registro económico de la asociación. | Se conservan sin nombre. |
| `incidencias_pago` | Qué no cuadra en un pago y cómo se resolvió. | Revisar los cobros que no cuadran. | Sin plazo automático: es el registro económico de la asociación. | Se conservan sin nombre ni nota. |
| `eventos_stripe` | Qué aviso llegó de Stripe, cuándo y de qué pago. No se guarda su contenido. | No aplicar dos veces el mismo aviso. | 13 meses, o hasta que se resuelva la incidencia que lo usa. | No cambia: no dice de quién es. |
| `pedidos` | Qué artículo y qué talla se pidió, a qué precio y cuándo se recogió. | Fabricar y entregar los artículos. | Sin plazo automático: es el registro económico de la asociación. | Los pagados se conservan sin nombre; los regalos sin entregar se anulan. |

### Correos

| Tabla | Qué guarda | Para qué | Cuánto tiempo | Con la baja |
|---|---|---|---|---|
| `correos` | A qué dirección se escribió, con qué plantilla, cuándo y si salió. El texto se borra al enviarlo. | Enviar los correos y saber si llegaron a salir. | La dirección, 13 meses. El registro sin ella, sin plazo. | Se cancelan los que esperan y todos pierden la dirección. |
| `avisos` | Qué aviso de la cuota tocaba, cuándo y si se envió. | Avisar una sola vez de cada cosa. | Mientras exista la cuenta. | Se omiten los que esperan; el resto se conserva sin nombre. |

### Pasaporte

| Tabla | Qué guarda | Para qué | Cuánto tiempo | Con la baja |
|---|---|---|---|---|
| `solicitudes_vinculo` | Qué dorsal se reclama, el comentario privado y la respuesta. | Comprobar de quién es cada resultado. | Mientras exista la cuenta. | Se borran. |
| `aclaraciones_vinculo` | Lo que pregunta la administración y lo que se responde. | Resolver una solicitud con dudas. | Mientras exista la cuenta. | Se borran con su solicitud. |
| `vinculos_resultado` | Qué resultados publicados son de la persona. | Mostrar su historial y su diploma. | Mientras exista la cuenta. | Se borran. La clasificación publicada no cambia. |

### Entrenamientos

| Tabla | Qué guarda | Para qué | Cuánto tiempo | Con la baja |
|---|---|---|---|---|
| `quedadas` | Quién la organiza y lo que escribió: punto de encuentro, recorrido y recomendaciones. | Quedar para entrenar. | Mientras exista la cuenta. | Queda a cargo de la organización, sin su nombre. Lo que escribió para el grupo sigue. |
| `inscripciones_quedada` | A qué quedadas se apuntó y si canceló. | Saber cuántas plazas quedan y quién va. | Mientras exista la cuenta. | Libera las plazas de las próximas; las pasadas quedan sin nombre. |
| `designaciones_organizador` | Desde cuándo y hasta cuándo puede organizar, y por qué terminó. | Saber quién puede crear quedadas y rutas. | Mientras exista la cuenta. | Termina, y queda sin nombre ni motivo. |
| `rutas` | Quién la creó y lo que escribió de ella. | Compartir recorridos con el grupo. | Hasta que la administración lo borre. | Sigue en la biblioteca como «Organización». |
| `archivos_privados` | Los tracks que sube cada persona, con su nombre de archivo, y las fotos y los documentos de la asociación. | Descargarlos desde su quedada, su ruta o su publicación. | Lo que dure aquello en lo que se usan. Los que nadie llega a usar, un día. | Los que no se usan se borran; los demás siguen en su quedada o su ruta, sin el nombre que les puso. |

### Registro de actividad

| Tabla | Qué guarda | Para qué | Cuánto tiempo | Con la baja |
|---|---|---|---|---|
| `auditoria` | Qué hizo cada persona y cuándo, con su número interno, y el motivo que se escribió si la acción lo pide. | Poder explicar cualquier cambio. | Sin plazo automático. | Se conserva sin los motivos que se escribieron de esa persona. El de la baja, si quiso escribirlo, sí queda: el formulario avisa de ello. |

### Web pública y panel

| Tabla | Qué guarda | Para qué | Cuánto tiempo | Con la baja |
|---|---|---|---|---|
| `administradores` | Usuario y huella de la contraseña de quien entra en el panel. | Entrar en el panel. | Hasta que el operador lo desactive o lo borre. | No tiene relación con las cuentas del área. |
| `sesiones` | Cuándo se entró en el panel y hasta cuándo vale cada sesión. | No pedir la contraseña en cada página. | 30 días desde que caduca o se cierra. | No tiene relación con las cuentas del área. |
| `fichas_colaborador` | Correo, teléfono y dirección de cada empresa colaboradora. | Que los socios puedan usar sus ventajas. | Hasta que la administración lo borre. | No tiene relación con las cuentas del área. |
| `resultados` | Nombre, dorsal, club, categoría y tiempo de quienes corrieron. | Publicar las clasificaciones. | Hasta que la administración lo borre. | No cambia: son resultados deportivos publicados. |
| `importaciones_csv` | Una clasificación subida y todavía sin guardar. | Revisarla antes de publicarla. | Media hora sin guardarla; se borran cada día. | No tiene relación con las cuentas del área. |
| `configuracion` | Correo, teléfono e Instagram de la asociación. | Mostrar el contacto en la web. | Hasta que la administración lo borre. | No tiene relación con las cuentas del área. |

## Tablas sin datos de personas

Si alguien escribe el nombre de una persona en un texto libre (una noticia, un boletín, un envío), responde quien lo publica.

- `ajustes_area`: Los ajustes del área y el estado de cada módulo.
- `albumes`: Los álbumes de la galería pública.
- `archivos`: Las imágenes y los documentos de la web pública.
- `articulos`: El catálogo de cada campaña.
- `campanas`: Las campañas de artículos.
- `carreras`: Las pruebas de la web.
- `carreras_edicion`: Las pruebas de cada edición.
- `clasificaciones`: Qué clasificaciones hay y si están publicadas.
- `contadores`: El último número de socio usado.
- `ediciones`: Las ediciones de la carrera.
- `entidades`: Patrocinadores y colaboradores de la web.
- `envios`: El asunto y el texto de los envíos masivos, y a qué grupo van.
- `fotografias`: Las fotografías de la galería pública.
- `noticias`: Las noticias de la web.
- `partidas_ejercicio`: Las partidas de los resúmenes económicos.
- `planes_socio`: Los planes de la cuota.
- `procesos`: Cuándo funcionó por última vez cada proceso.
- `publicaciones`: Los boletines, documentos y resúmenes de la asociación.
- `ventajas`: Las ventajas de las empresas colaboradoras.

## Fuera de la base de datos

| Dónde | Qué hay | Cuánto tiempo |
|---|---|---|
| Copias de seguridad del servidor | Todo lo anterior, como estaba ese día | 14 días. Quien se da de baja sigue en ellas hasta que caducan |
| Copias guardadas en otro sitio | Lo mismo | Lo que decida quien las guarda |
| Almacenamiento de archivos | Los tracks, las fotos y los documentos | Lo mismo que su fila en `archivos_privados` |
| Registro de la aplicación | Hora, dirección de red y página pedida, sin códigos ni lo que se busca | Hasta la siguiente actualización de la web |
| Registro de las tareas y de las copias | Solo recuentos | Sin plazo |
| Stripe | Correo, titular y medio de pago de quien paga, y sus recibos | Según Stripe; lo gestiona la asociación desde su cuenta |
| Proveedor de correo | Los correos que entrega | Según el contrato con el proveedor |

Al restaurar una copia vuelven los datos que tenía ese día, pero quien se dio de baja o retiró un permiso después sigue de
baja o sin él: la orden lo repite sola. Solo en un servidor nuevo, sin la base anterior, hay que repasarlo a mano
(`docs/operacion.md` §7).

## Cómo se atiende una petición

| La persona quiere | Qué hace | Si no puede entrar |
|---|---|---|
| Saber qué se guarda de ella | «Mi perfil» → «Una copia de tus datos» → «Descargar mis datos» | El operador ejecuta `exportar-datos --correo …` y le entrega el archivo |
| Corregir algo | «Mi perfil». El correo se confirma con un enlace | Recupera la contraseña con «¿Has olvidado tu contraseña?» |
| No salir en los listados | «Mi perfil» → preferencias | Igual |
| No recibir novedades | El enlace al pie de cualquier envío, sin entrar | Ese mismo enlace |
| Que se borre su cuenta | «Mi perfil» → «Darme de baja» | Recupera la contraseña y se da de baja |

Antes de entregar un archivo a quien no puede entrar hay que comprobar que es esa persona. El archivo se entrega solo a la
dirección de su cuenta y después se borra del servidor.

## Lo que decide la asociación

La web funciona sin esto, pero falta por confirmar:

- Los textos definitivos: condiciones del área, política de privacidad y, si procede, contratos con los proveedores.
- Cuánto tiempo hay que conservar lo económico y la auditoría. Hoy no se borran nunca.
- Quién recibe y contesta las peticiones, y en qué plazo.
- Si los plazos de 30 días y 13 meses son los definitivos.
