# Research: Feature 024 · Envíos masivos de correo

Decisiones técnicas, con su motivo y lo que se descartó. Parte de la cola de la 013, la comprobación previa y el horario de
la 017, el borrador con `lo_que_falta` de la 022 y la 023, y el listado y la ficha del panel del área.

## R1 · Una fila de `correos` por persona

- **Decisión**: cada destinatario es una fila de `correos` con `envio_id` y `clave_unica = 'envio:<envío>:<cuenta>'`. No hay
  tabla de destinatarios.
- **Motivo**: la cola ya resuelve la posesión, los reintentos y los reinicios. La clave única es la garantía de FR-021, y los
  recuentos salen de contar esas filas: no se guarda ninguno que pueda desajustarse.
- **Descartado**: un único correo con todos en copia oculta (un fallo afectaría a todos, no hay baja por persona y FR-021
  exige uno por destinatario) y una tabla aparte (dos sitios para el mismo estado).

## R2 · Una sola regla de quién recibe

- **Decisión**: `audiencias.motivo_sql(categoria, audiencia, plan_id, ahora)`, una expresión `CASE` sobre `cuentas` y su
  socio, que vale nulo si la persona recibe el correo y, si no, el primer motivo:
  `cuenta_no_activa` → `sin_verificar` → `fuera_de_audiencia` → `sin_consentimiento`. La usan:
  - el recuento: se agrupa por motivo dentro de la audiencia, sin contar las cuentas dadas de baja;
  - la generación: `INSERT … SELECT … WHERE motivo IS NULL`;
  - la comprobación de cada correo: la misma expresión para una cuenta.
- La vigencia y la modalidad son `membresia.expr_estado` y `expr_plan_mostrado`, las del listado de socios.
- **Motivo**: FR-012 y SC-003. Con dos reglas, el número confirmado y los correos enviados acabarían siendo distintos.

## R3 · Un solo camino de salida

- **Decisión**: «Enviar» pone el envío en `programado` con la hora actual. Lo empieza siempre el `worker`, en su bucle, no
  `cron` ni la petición del panel.
- **Motivo**: hay un único punto donde se calculan los destinatarios (FR-015), se comprueba el horario y se deciden los
  casos de FR-026. El `worker` ya da una vuelta cada pocos segundos; `cron` iría de 5 en 5 minutos.
- **Consecuencia**: entre confirmar y empezar pasan unos segundos, en los que todavía se puede cancelar.

## R4 · Empezar

- **Decisión**: `salida_envios.empezar(fabrica, ahora)`, para cada `programado` vencido, con el área encendida y dentro del
  horario, en su propia transacción: bloquea la fila (`SKIP LOCKED`), vuelve a mirar su estado y `lo_que_falta`, genera los
  correos y pasa a `enviando`.
- Si algo falta (información desactivada o publicación que ya no se puede enlazar), no genera nada: vuelve a `borrador` con
  su `aviso` y consta en la auditoría como «sistema» (FR-026).
- **Motivo**: todo o nada. Un reinicio antes del `commit` deja el envío programado; después, los correos ya existen.

## R5 · Primero los demás correos

- **Decisión**: `_reclamar` toma solo los correos sin `envio_id`, en lotes de 20 como siempre. Después se reclaman los de
  envíos **de uno en uno** y, antes de cada uno, se mira si hay otro correo que ya pueda salir; si lo hay, la vuelta termina y
  empieza otra sin esperar.
- **Motivo**: FR-023 y SC-005. Un lote de 20 de un envío haría esperar a quien recupera su contraseña lo que tardara el
  servidor en admitirlos todos.
- **Descartado**: una columna de prioridad en `ORDER BY`: solo ordena lo que ya está en la cola al reclamar el lote.

## R6 · Ritmo

- **Decisión**: `correos.intentado_en` guarda cuándo se intentó por última vez. Al reclamar un correo de un envío se cuentan
  los intentos de los últimos 60 segundos, de cualquier correo; si llegan a `CORREO_MAX_POR_MINUTO` (30 por defecto, de 1 a
  600), espera a la siguiente vuelta. Contar y reclamar van bajo un *advisory lock* de transacción.
- **Motivo**: FR-024. Es una ventana móvil, así que se cumple en cualquier minuto y no solo en los de reloj, y resiste
  reinicios y dos procesos a la vez. Los demás correos cuentan, pero nunca esperan.
- **Descartado**: dormir entre correos: un reinicio lo olvida y bloquearía los correos de cuenta.

## R7 · Horario

- **Decisión**: `horario.abierto` y `siguiente_apertura`, de la 017 (P32). Fuera de la franja no se empieza ningún envío ni se
  reclaman sus correos. No se reescribe `disponible_en`: a las 9:00 simplemente vuelven a poder reclamarse.
- **En el panel**: el servidor calcula cuándo saldría y lo manda con el recuento; el navegador no repite la regla.

## R8 · Comprobar y componer en el último momento

- **Decisión**: los correos de un envío nacen y mueren sin dirección ni `datos`: solo saben de qué cuenta son.
  `salida_envios.preparar`, justo antes de cada intento, devuelve el motivo para omitirlo o el mensaje compuesto con la
  dirección y el nombre actuales de la cuenta (FR-025).
- **Motivo**: FR-025 y US7. Además no se guardan miles de copias del texto ni de los enlaces de baja, y un cambio de correo
  no se pierde.
- **La publicación**, si se retira con el envío en marcha, deja de salir en los que faltan: título y enlace juntos.

## R9 · Detener, cancelar y terminar

- **Detener**: en una transacción, el envío pasa a `detenido` y sus correos `pendiente` a `cancelado` con motivo `detenido`.
  El que se esté entregando en ese instante acaba. Si su proceso muere, al reclamarlo otra vez `preparar` ve el envío detenido
  y lo omite.
- **Cancelar**: solo desde `programado`. Contra el `worker` gana quien bloquea antes la fila; el otro recibe el estado real.
- **Terminar**: al final de cada vuelta, un `UPDATE` pasa a `enviado` los que ya no tienen correos por salir. No depende de
  quién cerró el último, así que tampoco falla si fue una baja de cuenta.
- **Reintentar**: solo desde `enviado`. Los `fallido` vuelven a `pendiente` con los intentos a cero, y el envío, a `enviando`.
  Se comprueban otra vez al salir: quien se haya dado de baja entre tanto queda omitido. Una información a los socios no se
  reintenta con el ajuste desactivado (FR-010): es volver a escribir.

## R10 · Confirmar lo que se ha visto

- **Decisión**: enviar y programar reciben `version` y `destinatarios`. Si el recuento de ese momento es otro, 409 con el
  nuevo; si es 0, 409. El campo es obligatorio: sin él, 400.
- **Motivo**: FR-013 pide la confirmación también fuera de la pantalla, y una casilla «sí, confirmo» no diría a cuántos.
- `GET /envios/audiencia` devuelve, para un tipo, una audiencia y, si se indica, una fecha: el recuento, los excluidos por
  motivo y cuándo empezaría a salir. Lo usan el formulario, mientras se elige, y el diálogo de confirmación.
- Si ni siquiera al ritmo máximo caben todos antes de las 21:00, devuelve también cuándo seguirían (`sigue_en`), y el
  diálogo lo dice (P44). Es lo mejor que puede pasar: con otros correos en la cola o un servidor lento, tardarán más.

## R11 · Qué impide enviar

- **Decisión**: `envios.lo_que_falta` devuelve la lista completa: el texto, la información a los socios desactivada, o una
  publicación que no está publicada o que es para socios en un envío que llega a más gente. La usan enviar, programar, la ficha
  y `empezar` (R4).
- **Guardar** un borrador así se permite. Lo que nunca se guarda es una combinación imposible: información a los socios con
  otra audiencia, o una modalidad sin elegir cuál (400 y `CHECK`).

## R12 · El texto

- **Decisión**: un bloque nuevo de las plantillas, `Parrafo`, con partes de texto y enlaces. El cuerpo se separa en párrafos
  por líneas en blanco; los saltos simples se conservan. Solo `http://` y `https://` se convierten en enlace, y la puntuación
  final no forma parte de él. Todo se escapa.
- **Vista previa**: el servidor manda esos mismos bloques y el panel los pinta como elementos de React, sin HTML.
- **Descartado**: Markdown o HTML (FR-003) y reconocer «www.» o correos sueltos: acertaría casi siempre, y un enlace erróneo en
  un correo ya enviado no se corrige.

## R13 · El código de baja

- **Decisión**: `<cuenta>.<HMAC-SHA256(CARNET_SECRETO, 'baja:<cuenta>')>`, en base64url. No se guarda. Se comprueba con
  comparación de tiempo constante **antes** de tocar la base, así que uno inventado no dice nada (FR-029).
- **Motivo**: no caduca, no hay tabla que limpiar ni variable que configurar, y el prefijo `baja:` lo separa del carnet:
  ninguno de los dos sirve para lo otro. Si la clave del carnet se cambia por un compromiso, los enlaces anteriores dejan de
  valer; queda anotado en la operación.
- **Descartado**: `tokens_cuenta` (de un solo uso y con caducidad) y una variable propia, que habría que añadir a mano en el
  `.env` del servidor.

## R14 · Página de baja y baja en un clic

- **Página**: `/area-penasagra/comunicaciones/baja?token=…`, sin sesión. `GET /api/area/comunicaciones/baja` dice la dirección
  enmascarada (`a***@e***.com`) y si aún las recibe; `POST` la baja.
- **Un clic** (RFC 8058): `List-Unsubscribe` lleva `/api/area/comunicaciones/baja/un-clic?token=…`, y
  `List-Unsubscribe-Post`, su valor fijo. Con `POST` hace la baja; con `GET`, que es lo que hacen los programas antiguos,
  redirige a la página. Nunca cambia nada con `GET` (FR-030): los antivirus abren los enlaces de los correos.
- **Sin Origin, CSRF ni límite por IP**: quien llama es el proveedor de correo, desde pocas direcciones y para muchas personas.
  La autorización es el código, imposible de adivinar, y lo único que permite es dejar de recibir correos.
- **Sobre una cuenta dada de baja**, responde que ya no recibe nada, sin dirección.

## R15 · La cabecera, sin partir

- **Hallazgo**: `EmailMessage` pliega a 78 caracteres y, como una dirección no tiene espacios, la convierte en
  `=?utf-8?q?…?=`. Ningún programa la reconocería como baja. Comprobado con la versión de Python de la imagen.
- **Decisión**: una política de correo propia que escribe `List-Unsubscribe` en una línea (RFC 5322 admite 998) y deja todo lo
  demás igual. Se usa solo en los mensajes que llevan cabeceras, así que los correos que ya existen no cambian (SC-009).
- **Prueba**: se lee el mensaje tal como viaja, no el objeto de Python.

## R16 · La baja y el perfil

- **Decisión**: `baja.dar` bloquea la cuenta, desmarca la casilla con su fecha, sube `version` y audita
  `cuenta.consentimiento`, igual que el perfil, con `{"origen": "enlace"}`. Si ya no las recibía, no escribe nada.
- **Motivo**: con `version`, una pestaña abierta desde antes no vuelve a marcarla al guardar.

## R17 · Las pruebas

- **Decisión**: un correo de los demás (sin `envio_id`), con la misma plantilla, «[Prueba]» en el asunto y un enlace de baja
  con `token=prueba`, que lleva a la página y explica que no hace nada. Sale al momento, a cualquier hora, y no aparece en
  ningún recuento.
- **Límite**: 10 por hora y administrador, con `limites_login`. La auditoría dice que se probó, no a qué dirección.

## R18 · Diferencias con la ficha

| La ficha dice | Aquí | Por qué |
|---|---|---|
| Estados con `enviando` y `cancelado` | Se añade `detenido` | P45: hay que distinguir lo que nunca salió de lo que salió a medias |
| «Comunicaciones» puede reunir los avisos de la cuota | Son dos entradas vecinas | «Avisos» está aprobada y su dirección no cambia |
| El token de baja, en su propia tabla o firmado | Firmado (R13) | Sin caducidad no hay nada que guardar |
| La prueba, a la dirección del administrador | A la que se escriba | Las cuentas del panel no tienen correo |
| Recuentos guardados en `envios` | Se cuentan (R1) | No pueden desajustarse |
