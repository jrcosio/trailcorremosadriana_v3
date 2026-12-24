# Research: Cierre del Área Peñasagra

Formato: **decisión**, por qué y qué se descartó.

## R1 · Dónde vive el estado de un módulo

**Decisión**: columnas en `ajustes_area`, con `CHECK` de los valores de cada una. `services/modulos.py` lo traduce a tres estados
(`abierto`, `pausa`, `cerrado`) con sus textos. El Pasaporte conserva `pasaporte_acceso` y gana `pasaporte_en_pausa`.

**Por qué**: la fila ya tiene pantalla, versión, 409 y auditoría (017). Cambia en la siguiente petición sin reiniciar (SC-006).

**Descartado**: variables de entorno (exigen reiniciar y acceso al servidor) y una tabla por módulo (son siete valores fijos).

## R2 · Cómo se aplica: una dependencia por *router*

**Decisión**: `modulo("entrenamientos")` se pone en el `APIRouter` de cada módulo:

- lectura (`GET`, `HEAD`): vale si no está cerrado;
- escritura: vale solo si está abierto, salvo las rutas de `modulos.SALIDAS`, que valen siempre. También con el módulo cerrado,
  aunque ninguna pantalla lleve a ellas: lo que devuelven es solo lo propio, y quien tenía la página abierta puede salir;
- sin sesión no decide nada: la ruta responde 401 o 403 como hasta ahora.

Las rutas que no son de ningún módulo figuran en `modulos.SIEMPRE`. Una prueba recorre la aplicación y falla si una escritura del
corredor no está en un *router* con módulo ni en una de las dos listas (FR-027).

**Por qué**: es seguro por defecto. Una ruta nueva en `area_quedadas.py` ya nace protegida.

**Descartado**: comprobarlo en cada servicio. Son más de treinta sitios, y olvidarse de uno no se nota.

**Respuesta**: 403 con el texto en los dos casos. Las pantallas ya muestran el mensaje de un 403 sin vaciar el formulario. Un 409
significa «recarga», y aquí recargar no arregla nada.

## R3 · Rutas con un caso propio

- `POST /yo/renovacion`: activar es contratar; desactivar es una salida. Decide el cuerpo.
- `GET|HEAD /archivos/{id}`: depende de lo que contiene el archivo. Con su módulo cerrado, 404, como cualquier otro que no se
  puede leer.
- `GET /yo/pasaporte`: responde también cerrado, sin historial, para que la pantalla lo explique (019).
- `GET /yo/pedidos` y su anulación: siempre (FR-024).

## R4 · Contratación de la cuota cerrada

**Decisión**: las rutas de la cuota reciben unos `Settings` derivados con `pagos_activos="no"`. Es el comportamiento que ya existe
y está probado con la pasarela apagada: avisos, conciliación, renovaciones, consultar y anular siguen. Antes de llamar a
`iniciar_pago` se rechaza, para que no cierre el pago que ya estaba abierto. Los pedidos de artículos usan los ajustes sin
derivar.

**Por qué**: no hay un segundo camino que mantener ni que probar por separado.

**Descartado**: un estado nuevo dentro de `pagos.py`, que tendría que consultarse en ocho sitios.

## R5 · Qué ve cada persona

**Decisión**: `GET /api/area/sesion` devuelve `modulos`, con el estado de los siete. Sustituye a `pasaporte`. Con él:

- el inicio pinta «Disponible próximamente» en lo cerrado, como ya hacía (013);
- `Area.tsx` declara el módulo de cada pantalla y, si está cerrado, muestra la explicación sin pedir nada más;
- en pausa, un aviso encabeza las pantallas del módulo y no se ofrecen altas; los editores no abren el formulario.

El estado de los módulos no es secreto: es lo mismo que se lee en el inicio. No aparece en `/api/content` (FR-005).

**En el panel**: `AreaAdmin` lee los ajustes una vez y cada sección del módulo muestra un aviso si está en pausa o cerrado, con
enlace a «Ajustes del área». El panel trabaja igual con cualquier estado (FR-025).

## R6 · Cómo nacen y cómo se actualiza

**Decisión**: la migración pone los valores de P46 y, en la misma transacción, abre lo que ya tiene contenido: quedadas o rutas,
campañas y publicaciones. `downgrade` retira las columnas.

**En las pruebas**: `conftest` abre todos los módulos en cada caso, porque los más de 3.400 que existen los dan por abiertos.
`test_modulos.py` comprueba aparte cómo nacen. En los verificadores del navegador, `abrirModulos` los abre por SQL y los devuelve;
si ya estaban abiertos, no toca nada, y así pueden ir varios a la vez.

## R7 · El inventario, en el código

**Decisión**: `services/inventario.py` tiene una entrada por tabla: qué guarda de una persona, por qué, cuánto, qué hace la baja
y si va en el archivo de datos propios. Las pruebas comparan sus claves con las tablas de SQLAlchemy. `docs/socios/DATOS_PERSONALES.md`
lo explica para la asociación, y una prueba comprueba que nombra las mismas tablas.

**Por qué**: un documento solo se queda viejo (US10.4).

## R8 · Archivo de datos propios

**Decisión**: `GET /api/area/yo/datos` con `requiere_cuenta`, que devuelve un adjunto `mis-datos-penasagra.json` con
`Cache-Control: private, no-store`, 5 por hora y auditoría. Cada sección la compone una función pequeña de `mis_datos.py`. Claves
en español y fechas ISO. Un bloque inicial dice qué contiene y qué no.

- De lo que afecta a otros, solo lo propio: de una quedada que organiza, sus datos, no quién va.
- Fuera: huellas de contraseñas y enlaces, identificador y código del carnet, notas internas, motivos de suspensión, errores
  técnicos e identificadores de Stripe.
- Una prueba exige que cada tabla con `cuenta_id` esté declarada en el inventario como exportada o como excluida con su motivo.

El operador usa `exportar-datos --cuenta N` o `--correo X`, que escribe en la salida estándar y queda en la auditoría.

**Descartado**: ZIP con los GPX y PDF. Los archivos subidos aparecen con su nombre, su tamaño y dónde se descargan.

## R9 · La baja, comprobada con una huella

**Decisión**: `dar_de_baja` vacía además, con `huella.vaciar`, los motivos de la suspensión, de las altas manuales, de las
revocaciones y de las designaciones, la nota de sus incidencias de pago, el nombre original de sus archivos y el motivo de sus
filas de la auditoría. Donde la base exige un texto queda «Ya no se conserva.»; las frases fijas del sistema en su ficha no
cambian. La prueba crea una persona con textos únicos en todos los módulos, la da de baja y los busca en el texto completo de
todas las tablas (SC-007).

**Por qué**: la lista de columnas siempre se queda corta; buscar en todas no. La auditoría lo demuestra: el diseño la daba por
anónima y la prueba encontró en ella los motivos de la ficha, que pueden decir un nombre.

**Lo que se conserva**: anualidades, pagos, renovaciones, pedidos y las filas de la auditoría, que no llevan su nombre. Las rutas y
las quedadas que publicó siguen como de la organización, igual que decidieron la 020 y la 021; son recorridos, no textos sobre sí
misma. El motivo de la baja, opcional, queda en la auditoría y el formulario lo dice.

## R10 · La limpieza diaria

**Decisión**: orden `limpiar-datos`, con `--simular`. Cada parte tiene su transacción; si una falla, las demás siguen y el error
queda en `procesos` como `limpieza`. Los plazos están juntos en `inventario.py`: `RASTRO = 30 días` y `REGISTRO = 13 meses`.

| Parte | Qué borra |
|---|---|
| `sesiones` | Sesiones del corredor y del panel caducadas o cerradas hace más de 30 días |
| `enlaces` | Enlaces de un solo uso caducados o usados hace más de 30 días |
| `limites` | Contadores de intentos que ya no cuentan |
| `cuentas` | Cuentas sin confirmar (R11) |
| `correos` | La dirección de los correos cerrados hace más de 13 meses |
| `avisos_stripe` | Avisos de Stripe de más de 13 meses, salvo los de una incidencia abierta |
| `subidas` | Archivos privados que nadie llegó a usar y vistas previas de CSV caducadas |

- `correos.destinatario` pasa a `''`. Un `CHECK` impide que uno sin dirección vuelva a la cola. Los de un envío masivo nunca la
  llevan, porque se lee de la cuenta al entregarlos (024, R8): «Reintentar los fallidos» sigue igual.
- Una incidencia resuelta conserva su texto y suelta el aviso de Stripe que la originó.
- Se programa a las 05:20, entre la copia (04:00) y la conciliación (05:35), y `deploy.sh` la ejecuta una vez al terminar.
- Las limpiezas que ya se hacían al entrar pasan de 7 a 30 días, para que el plazo sea uno solo.

**Descartado**: hacerla en el `worker`. Mezclaría un proceso de cada cinco segundos con uno diario, y el panel no podría
distinguir cuál falla.

## R11 · Borrar una cuenta sin confirmar

**Decisión**: de una en una. Primero se bloquea la fila y después, con otra consulta, se comprueban las condiciones de FR-035.
«Nada asociado» se calcula con las claves foráneas de los modelos: cualquier tabla que apunte a `cuentas`, salvo sesiones,
enlaces y correos. Una tabla futura cuenta sin tocar nada. Antes se vacían sus correos y al final queda en la auditoría
«cuenta.eliminada», sin datos.

**Por qué**: quien confirma a la vez espera el bloqueo o lo tiene. Si llega antes, la segunda consulta ya la ve confirmada; si
llega después, su enlace no vale y puede registrarse otra vez.

**Sin hacer esperar a nadie**: la limpieza aguarda un bloqueo 0,3 s como mucho; si la persona tiene la cuenta tomada, se deja
para el día siguiente. Quien entra vuelve a leer la cuenta, ya bloqueada, después de comprobar la contraseña, y quien pide otro
enlace en ese instante recibe la respuesta de siempre. Una cuenta con un correo todavía en la cola también espera.

## R12 · Autorización: la matriz

**Decisión**: `test_permisos.py` recorre las rutas de la aplicación y las cruza con una tabla que dice, para cada una, qué responde a
cada sesión: ninguna, del otro ámbito, cuenta sin confirmar, confirmada sin cuota, suspendida, socia, organizadora y
administradora. Una ruta que no esté en la tabla hace fallar la prueba. Se comprueba «pasa o no pasa», no el contenido, que ya
tienen sus pruebas. Aparte, toda escritura con sesión se llama desde otro origen y sin su testigo (FR-009).

**Revisión independiente**: un agente sin mi contexto lee el código con la lista de FR-008 a FR-016 y otro revisa los cambios de
esta rama. Lo que encuentren se corrige con su prueba.

**Hallazgos de la primera** (ninguno crítico) y su arreglo, en `test_revision_seguridad.py` salvo lo indicado:

| Gravedad | Hallazgo | Arreglo |
|---|---|---|
| Alta | Un enlace pendiente para cambiar el correo seguía valiendo después de recuperar o cambiar la contraseña: quien hubiera entrado en una cuenta ajena podía quedársela | `anular_enlaces` al recuperar, cambiar la contraseña, cambiar el correo y suspender |
| Media | Solo las tres subidas tenían un tamaño máximo: un cuerpo enorme agotaba la memoria de la API | 5 MB en el panel y 512 KB en el resto, en el `Caddyfile`; `verificar-limites.mjs` lo comprueba con y sin `Content-Length` |
| Baja | El saludo de un correo llevaba el nombre escrito por quien registra una dirección ajena, y registrar la misma muchas veces no tenía límite por destinataria | Saludo sin nombre mientras no se confirme, texto sin caracteres de control y el registro cuenta en el límite de envíos |
| Baja | Un error de la base escribía en el registro la fila entera, y un carácter nulo daba un 500 | Los errores conservan el motivo y pierden los datos; `DataError` responde 400 |
| Baja | El tiempo de respuesta al pedir un enlace podía decir si la cuenta existe | La cuenta se busca y el correo se encola después de responder |
| Baja | Tras restaurar una copia, un enlace ya usado volvía a valer | `tras-restaurar` anula los de recuperación y cambio de correo |
| Baja | En IPv6 el límite era por dirección completa, y cada conexión tiene muchísimas | `ip_cliente` cuenta la red /64 |

**Hallazgos de la segunda**, sobre los cambios de la rama:

| Gravedad | Hallazgo | Arreglo |
|---|---|---|
| Alta | Con una restauración cortada, volver a lanzar `restore.sh` podía borrar los archivos actuales y dejar los antiguos | Con algo a medias se niega y ofrece `--deshacer` o `--terminar`; lo comprueba el §8 de `ensayo-area.sh` |
| Media | Si fallaba repetir una baja o retirar un permiso, `tras-restaurar` lo anotaba y seguía: volvían los datos de quien se fue | Termina con error y `restore.sh` lo deshace todo. Seguir sin ello exige `--sin-repetir-bajas`; `test_restauracion.py` |
| Media | Un `deploy.sh --volver` que no arrancaba dejaba el código cambiado y no se podía repetir | Repone la versión instalada y recuerda a cuál se volvía; §4 de `ensayo-area.sh` |
| Baja | Si la contraseña cambiaba mientras se comprobaba la antigua, esta aún abría una sesión, en el área y en el panel | Se compara de nuevo con la fila bloqueada; `test_revision_seguridad.py` |

**Hallazgos de la tercera** (`/code-review` de toda la rama, antes de la regresión final):

| Gravedad | Hallazgo | Arreglo |
|---|---|---|
| Alta | Tras restaurar, volvían a entrar las cuentas suspendidas, los organizadores revocados y los administradores desactivados después de la copia, y valían los carnets sustituidos y las contraseñas ya cambiadas | Se repite todo lo que quitaba acceso (R14); `test_restauracion.py` y §7 de `ensayo-area.sh` |
| Alta | Un envío cancelado o adelantado después de la copia seguía programado en ella y salía a su hora | Vuelve a borrador si en la base sustituida ya no estaba igual; `test_restauracion.py` |
| Media | Si no se podían leer las cuentas actuales, se tomaba por «no hay cuentas» y no se repetía ninguna baja | Termina con error sin cambiar nada; `test_restauracion.py` y §7 de `ensayo-area.sh` |
| Media | El número de socio volvía al de la copia y se daba otra vez el de otra persona | Sigue por donde iba; `test_restauracion.py` |
| Media | Un `--volver` que no podía cambiar el código, o que se cortaba, dejaba el servidor sin tareas programadas | Se repone todo al salir, también con Ctrl-C o sin conexión; §4 de `ensayo-area.sh` |
| Baja | Registrarse mientras la limpieza borraba la cuenta sin confirmar de ese correo daba un 500 | Se repite como un alta nueva; `test_limpieza_diaria.py` |
| Baja | Si la base fallaba justo después de responder, el enlace pedido no salía nunca | Se reintenta tres veces en 21 segundos y, si no, queda en el registro; `test_revision_seguridad.py` |

**Dependencias** (FR-017, comprobado el 2026-12-24): `npm audit --omit=dev`, sin avisos. Vite 8.0.13 tenía un aviso crítico que
afecta al servidor de desarrollo, no a lo que se instala; se sube a 8.1.7 y `npm audit` queda a 0. `pip-audit` sobre lo que lleva
la imagen da uno: Pillow 13.0.0, CVE-2026-137940, moderado y sin versión corregida. Está en `ImageMath`, que la aplicación no usa:
`fotos.py` solo abre JPEG, PNG y WebP. Se actualizará cuando salga la corrección.

**Pruebas de cada requisito** (FR-012 a FR-016): los avisos de Stripe, `test_pagos_webhook`; que nada diga si una cuenta existe,
`test_area_registro`, `test_area_acceso`, `test_area_tokens`, `test_baja` y `test_verificador`; límites que sobreviven, `test_limites`;
recursos de terceros, cada `verificar-area-*.mjs`; secretos, `test_registros`, los `test_*_privacidad` y `documentos-area.test.ts`,
que mira todos los archivos versionados; exportaciones, `test_admin_socios`, `test_admin_pagos`, `test_articulos_cierre` y
`test_mis_datos`.

## R13 · Restaurar sin poner en riesgo lo actual

**Decisión**: `restore.sh`:

1. comprueba que la copia se lee entera (`pg_restore --list` y `tar -t`) y pide la confirmación;
2. la restaura en una base nueva, `<base>_restaurada`, con la web en marcha;
3. la migra allí. Si es más nueva que el código, lo dice y termina;
4. extrae los archivos en una carpeta aparte del mismo volumen;
5. para `api` y `worker`, y prepara la copia (R14) todavía aparte;
6. cambia las carpetas y los nombres de las bases, estos en una sola transacción, y arranca `api`;
7. si la web responde, arranca `worker` y borra la base y los archivos sustituidos. Si algo falla antes, los devuelve a su
   sitio.

Usa los archivos de Compose con los que se creó la base: con otros, una orden suelta usaría los valores de desarrollo.

Los archivos quedan como en la copia, sin los que se añadieron después.

**Por qué**: hoy `pg_restore --clean` escribe sobre la base actual. Una copia dañada, o de una versión con menos tablas, la deja a
medias (US5.2 y US5.4).

**Copia**: `backup.sh` escribe con otro nombre, comprueba que el volcado se lee y entonces lo renombra; los archivos nacen con
permisos 600, y la tarea diaria solo borra las copias antiguas si la de hoy ha salido bien. Hoy, tras 14 días de fallos, las
borraría todas.

## R14 · La cola tras restaurar

**Decisión**: orden `tras-restaurar`, que lanza `restore.sh` sobre la copia, con la web parada y antes de usarla:

1. salta 10 000 números en `cuentas`, `carnets`, `pagos`, `suscripciones` y `pedidos`, sigue la numeración de los socios por
   donde iba y cierra todas las sesiones;
2. repite lo que se cortó después de la copia, con lo que dice la base que se va a sustituir: bajas, permisos, suspensiones de
   cuentas y membresías, organizadores, carnets sustituidos, cuentas del panel y contraseñas;
3. con Stripe configurado, concilia, para recuperar los cobros posteriores a la copia;
4. crea los avisos de la cuota que ya tocaban, a cualquier hora;
5. cancela todos los correos de la cola. Los avisos quedan «omitidos» con el motivo «Se restauró una copia», y esos no
   vuelven solos a la cola;
6. detiene los envíos a medias y devuelve a borrador los programados cuya hora ha pasado, o que en la base sustituida ya no
   estaban programados con esa versión y a esa hora;
7. enumera lo demás que hizo la administración después de la copia (acción y número), para repasarlo.

**Por qué**: la copia no sabe qué salió después de hacerse. Si los pasos 3 y 4 fueran después del 5, los avisos ya enviados
volverían a salir en la hora siguiente. Es preferible que falte uno a que llegue dos veces.

**Los números** (hallado al implementar): el QR del carnet, el enlace de baja de los correos y el cliente de Stripe se
derivan del número de la fila. Si se repitieran, lo que recibió una persona después de la copia valdría para otra.

El número de socio es la excepción: lo ve la gente y es correlativo (P16), así que no salta, solo no retrocede.

**Las bajas y los permisos** (hallado al implementar): devolver los datos de quien se fue, o escribir a quien pidió no recibir
nada, incumple lo que esa persona ya había ejercido.

**Los accesos y las contraseñas** (hallado en la revisión del código): una suspensión o una contraseña cambiada suelen ser la
respuesta a un problema, y la copia la deshacía sin decirlo. Solo se repite lo que quita acceso. Reactivar a alguien es una
decisión: aparece en la lista del paso 7. Un carnet sustituido se revoca y el socio recibe otro al abrir su área.

**De dónde se lee**: `tras-restaurar --sustituida <base>` abre la que se deja, que está en el mismo servidor, y mira antes qué
tablas tiene (`situacion.py`). Antes el guion le pasaba un listado por la entrada, y un fallo al hacerlo se confundía con «no hay
cuentas». Ahora, si no se puede leer, termina con error y `restore.sh` lo deshace. Seguir a ciegas exige `--sin-repetir-bajas`.

`verificar-copia.sh` usa `--conservar-cola`: para el `worker`, comprueba que las tablas son idénticas y no se ha perdido tiempo.

## R15 · Volver a la versión anterior

**Decisión**: `deploy.sh` anota la versión que funciona en `.despliegue/version` y, al actualizar, la guarda como anterior.
`deploy.sh --volver` hace una copia, cambia el código, construye y arranca, **sin tocar la base**, y ajusta las tareas programadas a
esa versión. Comprueba la portada, el contenido y la salud, no `/api/ready`. Si algo falla o se corta antes de que la otra esté
en marcha, el código, las imágenes, los contenedores y las tareas vuelven a ser los instalados.

**Por qué**: las migraciones son aditivas (constitución IV), así que el código anterior funciona sobre la base nueva. Hoy la guía
dice restaurar la copia, que borra lo ocurrido desde entonces (FR-038).

**`/api/ready`**: desde ahora, una base con una revisión que este código no conoce es una base más nueva, y responde
«disponible». Solo una revisión conocida y anterior es una migración pendiente.

**`web` se recrea siempre**: el `Caddyfile` va montado como archivo. Si solo cambia él, Compose no recrea el contenedor y Caddy
seguiría con el antiguo.

## R16 · Lo que mira el operador

- `estado-area`: último éxito de cada proceso, correos en cola, fallidos, incidencias abiertas y módulos. Termina con 1 si algo
  necesita atención, para usarla con cualquier vigilante.
- `comprobar-stripe`: solo lectura. Dice el modo de la clave y si encaja con el entorno, el estado del secreto de avisos, el
  último aviso recibido y, para cada plan visible, si su precio existe, está activo y coincide en importe, moneda y periodo.
  No muestra ninguna clave.

## R17 · El peso de la portada

**Medida**: 101.850 B antes del área y 107.867 B al empezar esta feature (+5,9 %). Casi todo es el panel, que `Site.tsx` importa de forma estática;
del área solo entran la sesión, el acceso de la cabecera y el enlace del Pasaporte, unos 2 kB.

**Decisión**: cargar el panel con `lazy`, como ya se hace con el área. La portada queda en **92.506 B**, un 9 % menos que antes del
área. `plugins/peso-portada.ts` suma en cada construcción lo que descarga la portada y la hace fallar por encima de
101.850 B × 1,02, si aparece algo del panel o si aparece algo de `src/area/` que no sea lo imprescindible (`inicio`, `modulos`,
`rotulos` y `sesion`).

**Por qué un complemento de la construcción**, y no un guion aparte: ahí se sabe de qué archivo viene cada trozo; en `dist` solo
quedan nombres con huella.

## R18 · Recorridos y accesibilidad

- **Recorridos** (US1): cinco guiones que actúan solo por la pantalla. `recorridos.mjs` tiene lo común: cuentas, correo, base,
  limpieza y estados. Cada uno fuerza además carga, error, sesión caducada y acceso denegado interceptando la red.
- **Accesibilidad** (US2): `verificar-area-pantallas.mjs` lee las pantallas de `Area.tsx` y de `secciones.ts`, visita cada una
  con contenido a los cuatro anchos y falla si aparece una que no sabe abrir. El teclado se comprueba en cada formulario y diálogo.
  Encontró dos fallos, corregidos: el menú cerrado del panel en el móvil recibía el foco (A-013) y las opciones de
  «Registrar anualidad» salían cortadas desde la 014.
- **Trazabilidad** (FR-007): `docs/socios/TRAZABILIDAD.md`; una prueba comprueba que cada una que cita existe.

## R19 · Diferencias con la ficha

| Ficha | Aquí | Por qué |
|---|---|---|
| Interruptores de sí o no | Tres estados | Cerrar por una incidencia no puede quitar a nadie lo que ya tiene (FR-020 y FR-021) |
| Variables del área con `:?` en Compose | La comprobación de `deploy.sh` y de la aplicación | Con el área apagada no hacen falta, y `:?` obligaría a definirlas |
| US6 y US10 | P1 y P2 | P46 hace que la apertura dependa de los módulos; P47 y P48 merecen su propia historia |
| Ampliar `verificar-accesibilidad` | Guion propio | El de la web pública no inicia sesión |
