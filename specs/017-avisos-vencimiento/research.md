# Research: Feature 017 · Avisos de vencimiento y proceso periódico

Decisiones técnicas, con su motivo y lo que se descartó. Parte de la cola de correo de la 013 (R13–R15), el
estado de la membresía de la 014 (R1, R2) y el bloque de renovación de la 016 (R15).

## R1 · El aviso es una fila propia y el correo, su transporte

- **Decisión**: tabla `avisos` con lo que significa la comunicación (tipo, a qué se refiere, cuándo tocaba y
  resultado) y `correo_id` al mensaje de la cola que la lleva.
- **Motivo**: un aviso omitido no tiene correo, y la cola vacía sus datos al enviar. El histórico necesita
  sobrevivir a las dos cosas.
- **Descartado**: añadir columnas a `correos` (mezcla los avisos con los enlaces de verificación); deducir
  el histórico de `correos.clave_unica` (no explica los omitidos ni los reenvíos).

## R2 · Unicidad con una clave de negocio

- **Decisión**: `avisos.clave`, única en la base:

  | Aviso | Clave |
  |---|---|
  | Recordatorio | `anualidad-<id>-vencimiento-<días>` o `anualidad-<id>-proximo_cargo-<días>` |
  | Caducidad | `anualidad-<id>-caducada` |
  | Confirmación | `anualidad-<id>-confirmacion` |
  | Cobro fallido | `pago-<id>-cobro_fallido` |
  | Cambios de la renovación | `suscripcion-<id>-activada[-<versión>]`, `suscripcion-<id>-desactivada-<versión>` |

  Los reenvíos llevan `reenvio = true` y la clave nula; un `CHECK` exige una cosa o la otra. Se inserta con
  `ON CONFLICT DO NOTHING`.
- **Motivo**: la ficha propone dos índices parciales, `(anualidad_id, tipo)` y `(pago_id, tipo)`, pero los
  tres recordatorios comparten anualidad y tipo, y una renovación se puede desactivar dos veces. Una sola
  clave cubre todos los casos con una sola restricción. Es el patrón de `correos.clave_unica` (013).
- **Consecuencia**: los avisos ya no usan `correos.clave_unica`. Quedaría una segunda garantía que podría
  contradecir a la primera al reintentar.

## R3 · `cuenta_id` en lugar de `socio_id`

- **Decisión**: `avisos.cuenta_id` obligatorio; el socio se obtiene por la cuenta (relación única).
- **Motivo**: quien recibe el correo es la cuenta. La 016 puede desactivar la renovación de alguien que aún
  no es socio.

## R4 · Una sola función decide qué toca

- **Decisión**: `avisos.situacion(db, cuenta, ahora)` (en `tasks.md`, `que_toca`) usa `membresia.estado` y
  `renovacion.estado_renovacion`, sin repetir sus reglas en SQL:

  | Membresía | Renovación | Aviso | Fecha base |
  |---|---|---|---|
  | activa | `activa`, con próximo cargo | `proximo_cargo` | próximo cargo |
  | activa | `cobro_fallido` | ninguno | |
  | activa | las demás | `vencimiento` | `vigente_hasta` |
  | caducada | `activa`, `cobrando`, `cobro_fallido` | ninguno | |
  | caducada, con otra anualidad por empezar | | ninguno | |
  | caducada | las demás | `caducada` | fin de la última, o fin de la renovación si es posterior |
  | suspendida, sin membresía | | ninguno | |

  Con un pago de cuota en revisión, ninguno.
- **Motivo**: es la misma situación que la persona ve en Mi membresía. Si el correo la calculara de otra
  forma, algún día dirían cosas distintas.
- **Otra anualidad por empezar**: pasa si se revoca la vigente o una intermedia. La persona consta como
  caducada, y a veces sin fecha de fin, pero ya tiene pagado lo siguiente (FR-007). Encontrado en la
  regresión de la 014 (T055): la ficha de ese socio respondía 500.
- **Coste**: unas diez consultas por candidato. Una consulta previa reduce los candidatos a quienes tienen un
  fin o un cargo dentro de la ventana, o una renovación terminada en los últimos 30 días. Con 300 avisos son
  segundos (SC-009).
- **Descartado**: una consulta única que inserte todos los avisos. Tendría que duplicar en SQL las reglas de
  la 016.

## R5 · Días de calendario y horario

- **Decisión**: el aviso de N días toca a las 9:00 peninsulares de `fecha(base) − N`. `services/horario.py`
  tiene `apertura(dia)`, `abierto(ahora)` y `siguiente_apertura(ahora)`, con la franja `[9:00, 21:00)` como
  constante (P32).
- **Motivo**: las anualidades terminan a la hora exacta del pago. «El día antes» para una persona es la
  víspera. `zoneinfo` resuelve los cambios de hora.
- El lote no crea recordatorios fuera de la franja. El `worker` lo comprueba también antes de cada intento
  y **aplaza** el correo a la apertura siguiente, sin gastar un intento.

## R6 · Del aviso más cercano, y los atrasados se omiten

- **Decisión**: entre los días que ya tocaban se toma el menor. Si para esa anualidad ya hay un recordatorio
  no omitido de los mismos días o menos, no se crea nada. Al crear uno, los de más días que sigan en cola se
  omiten y los que nunca se crearon se insertan ya omitidos, con `atrasado`.
- El aviso de caducidad es el último de la misma escala.
- **Motivo**: cumple «sin avalancha» en los tres casos (tarea parada, `worker` parado y transporte
  desactivado) con una sola regla, y deja constancia de lo que se perdió (ficha §5).
- Los dos tipos de recordatorio comparten la escala: activar o desactivar la renovación no repite el día.
- **Un omitido puede volver**: si el que toca ya existe pero quedó omitido (el socio estaba suspendido, o
  había renovado y esa anualidad se revocó), la pasada lo devuelve a `pendiente` en su misma fila, con otro
  correo. La clave única sigue garantizando uno por persona. Solo vale para los avisos de fecha; las
  confirmaciones y los cambios de la renovación no vuelven. Encontrado en la revisión del código (T059).
- La pasada **bloquea la cuenta** antes de decidir: sin eso, una baja simultánea podía dejar en la cola la
  dirección que acababa de borrarse (T059).
- Los omitidos solo se insertan al crear uno nuevo. Añadir un día más lejano en los ajustes no llena el
  histórico de filas que nadie perdió.

## R7 · Comprobar de nuevo antes de cada intento

- **Decisión**: `correo.procesar_lote` pregunta a `avisos.antes_de_enviar(db, correo_id, ahora)` justo antes
  de enviar. Responde seguir, omitir con motivo (correo `cancelado` y sin datos, aviso `omitido`) o aplazar.
  Un correo sin aviso sigue como en la 013.
- **Motivo**: el lote crea y el `worker` envía segundos o días después. Es el único punto por el que pasan
  todos los intentos.
- Al cerrar el envío, el aviso cambia de estado en la misma transacción que el correo.

## R8 · Tope de 30 días para el aviso de caducidad

- **Decisión**: no se crea si han pasado más de 30 días desde la fecha base de R4.
- **Motivo**: sin tope, activar el aviso en los ajustes escribiría a todos los antiguos socios de la historia.
  30 días cubren cualquier caída razonable y los reintentos de cobro de Stripe.

## R9 · Contenido construido desde la base

- **Decisión**: `avisos.construir(db, aviso, ajustes)` obtiene la plantilla y los datos de las tablas. Lo usan
  el lote, el reintento y el reenvío, y también las confirmaciones y los cambios de la 015 y la 016.
- **Motivo**: la cola vacía los datos al fallar (013, FR-042), así que reintentar exige reconstruirlos. De
  paso, salen con el nombre, la dirección y las fechas de hoy.
- Un reintento reutiliza la misma fila de `correos`, a cero.

## R10 · Confirmar la cuota registrada a mano

- **Decisión**: plantilla `cuota_registrada`, encolada por la ruta `POST /cuentas/{id}/anualidades` en la
  misma transacción que la concesión.
- **Motivo**: `conceder_anualidad` no conoce la configuración ni debe enviar correos. La ruta es el único
  sitio que registra anualidades a mano. El texto no puede ser el de la 015: dice «hemos recibido el pago» y
  enlaza a Mis pagos, donde una anualidad manual no figura (P15).

## R11 · Un bloqueo de sesión de PostgreSQL por orden

- **Decisión**: `services/lotes.py` toma `pg_try_advisory_lock` en una conexión propia mientras trabaja la
  orden. Si está ocupado, la orden lo dice y termina con 0.
- **Motivo**: el servidor lo suelta cuando se cierra la conexión, también si el proceso muere. Es la
  recuperación del bloqueo abandonado que pide la ficha, sin plazos ni limpieza.
- **Descartado**: una fila con caducidad en `procesos` (hay que elegir el plazo y puede vencer con el lote en
  marcha).
- Aunque dos lotes trabajaran a la vez, R2 impediría los duplicados.

## R12 · Programación con `cron` del host

- **Decisión**: `infra/scripts/tareas.sh instalar|retirar|ver`, que llama `deploy.sh`. Dos líneas marcadas,
  como la copia diaria:
  - minuto 5 de cada hora: `docker compose exec -T api python -m app.cli procesar-avisos`;
  - 05:35: `… conciliar-pagos`, solo si hay clave de Stripe y secreto de avisos.
- **Motivo**: es el patrón existente y el origen único que exige la ficha. `exec` en `api` no crea un
  contenedor cada hora y es el único servicio con las credenciales de Stripe.
- `TAREAS_PROGRAMADAS=no` en el `.env` las retira, como `COPIAS_PROGRAMADAS`. Tras instalarlas, el
  despliegue lanza cada una una vez: comprueba que funcionan y deja el primer éxito.
- **Descartado**: un `timer` de systemd (otro mecanismo para lo mismo) y un planificador en el `worker`
  (prohibido por la ficha y BASE_COMUN §7).

## R13 · Salud calculada al consultar

- **Decisión**: `lotes.salud(db, horas, ajustes, ahora)` compara `procesos.ultimo_exito_en` con el umbral en
  cada petición del resumen: `horas_alerta` para `avisos` y `correos`; 24 h más `horas_alerta` para
  `conciliar-pagos`, y solo con Stripe configurado.
- **Motivo**: si la alerta dependiera de un proceso, se callaría justo cuando hace falta.
- El error se muestra solo si el último intento es posterior al último éxito.

## R14 · Ajustes en una fila única

- **Decisión**: `ajustes_area` con `CHECK (id = 1)`, creada por la migración con los valores de P31, y
  `version` con 409. Los días, en un `smallint[]` con sus límites en `CHECK`; la repetición la rechaza el
  servicio y se guardan de mayor a menor.
- **Descartado**: variables de entorno (la asociación no las puede cambiar) y la tabla `configuracion` de la
  web (es contenido público con otro ciclo).

## R15 · Vista de las plantillas sin HTML ajeno

- **Decisión**: la API devuelve el asunto y los bloques (texto o enlace) y el panel los pinta con sus
  propios elementos. Los datos de ejemplo están en `app/correo/ejemplos.py`, uno por plantilla.
- **Motivo**: la CSP impide los estilos en línea del HTML del correo, y así no hay que insertar HTML. Una
  prueba exige un ejemplo por cada plantilla, para que las futuras features no lo olviden.
- Se muestran todas las plantillas del área, no solo las de avisos (técnica §9.4). Los enlaces de ejemplo se
  ven como texto: no llevan a ningún sitio.

## R16 · Qué se puede reenviar

- **Decisión**: `avisos.reenviables(db, cuenta, ahora)` da los tipos que proceden ahora. El reenvío se
  construye con los datos actuales y se crea con la cuenta bloqueada, para que dos pulsaciones no creen dos.
- Un recordatorio se ofrece solo si faltan 90 días o menos, el máximo configurable.
- **Motivo**: reenviar «tu cuota termina el…» a quien ya renovó sería el error que evita US3.

## R17 · Listado con totales por pestaña

- **Decisión**: `GET /avisos` devuelve `total` y `totales` por estado con los demás filtros aplicados, en una
  sola consulta agregada. El orden es `debido_en` descendente, y ascendente en la cola.
- **Motivo**: las cuatro pestañas muestran su número sin cuatro peticiones, y el resumen enlaza al mismo
  total (SC-008).

## R18 · Pruebas con reloj

- `procesar(fabrica, ajustes, ahora)` y `procesar_lote(…, ahora)` reciben el instante. SC-001 recorre 34 días
  hora a hora contra PostgreSQL real.
- La alternancia y el bloqueo se prueban con dos conexiones reales y un proceso muerto a mitad.
- `tareas.sh` se prueba con un `crontab` falso en el `PATH`.
- Nada toca Stripe: el doble de la 016 basta. No hace falta repetir la validación en modo de pruebas.

## R19 · El texto buscado, fuera del registro de acceso

- **Decisión**: el filtro de `core/registros.py` (014) oculta también el valor de `q=` en las peticiones.
- **Motivo**: uvicorn escribe la dirección completa de cada petición y en `q` se busca por nombre o correo
  (FR-042). El arreglo es central y cubre también Socios, Cuentas y Pagos.

## R20 · Desviaciones de la ficha

- §6: `cuenta_id` en lugar de `socio_id` (R3), `clave` en lugar de dos índices parciales (R2), y las columnas
  `dias`, `suscripcion_id` y `reenvio`.
- §8: el panel tiene cuatro pestañas; la ficha nombra dos. «Enviados» y «Omitidos» responden a «¿le ha
  llegado?».
- §9: `services/lotes.py` lleva también la salud, y el horario va en `services/horario.py`.
- §4: los correos enlazan a Mi membresía, donde se renueva desde la 015, y no a Mi perfil.
