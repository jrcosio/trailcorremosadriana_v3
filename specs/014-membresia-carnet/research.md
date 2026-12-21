# Research: Feature 014 · Planes, anualidades, carnet y verificador

Decisiones técnicas tomadas en el plan. Cada una cita su origen: la ficha
(`docs/socios/features/014-membresia-carnet.md`), la base común (`docs/socios/BASE_COMUN.md`),
la constitución, la spec (FR/SC) o una decisión del propietario (P#). Se apoyan en lo que dejó la
013 (`specs/013-area-cuentas/research.md`, R1–R25), que no se repite.

## R1. Estado de la membresía, siempre calculado

- **Decisión**: el estado no se guarda. `services/membresia.py` lo calcula en cada petición a
  partir de la fila `socios` y de sus anualidades **no revocadas**, con un `ahora` explícito
  (inyectable en las pruebas):

  | Orden | Condición | Estado |
  |---|---|---|
  | 1 | La cuenta no tiene fila en `socios`, o todas sus anualidades están revocadas | `sin_membresia` |
  | 2 | `socios.suspendido_en` no es nulo | `suspendida` |
  | 3 | Hay una anualidad con `inicio ≤ ahora < fin` | `activa` |
  | 4 | En otro caso | `caducada` |

  `pendiente` existe en el tipo y en los contratos, pero la 014 nunca lo produce: lo usará la 015
  con un pago iniciado (FR-002).
- **Socio vigente** (carnet, verificador y `requiere_socio`): estado `activa` **y**
  `cuentas.estado = 'activa'` (FR-004). El panel muestra los dos estados por separado: una cuenta
  suspendida con anualidad vigente figura con la membresía «Activa» y la cuenta «Suspendida».
- **Dos implementaciones con la misma regla**:
  - en Python, `estado(db, cuenta_id, ahora) → EstadoMembresia` para una cuenta (área, ficha,
    carnet);
  - en SQL, expresiones reutilizables (`expr_estado`, `expr_vencimiento`) para el listado, los
    filtros, la exportación y el resumen, que se resuelven en la base (FR-031).

  Una prueba compara las dos sobre el mismo conjunto de casos (SC-006).
- **Razón**: constitución VII («la condición de socio se deriva… sin rol guardado ni proceso
  programado») y FR-002–FR-005. Sin proceso programado no hay ventana en la que el dato
  guardado y la realidad discrepen (SC-003).
- **Alternativa descartada**: una columna `estado` mantenida por un proceso periódico. Exige un
  trabajo programado (no existe hasta la 017) y deja ventanas en las que el carnet vale después
  del vencimiento.

## R2. Fechas de las anualidades

- **Decisión**:
  - **Intervalo** `[inicio, fin)` en instantes UTC (`DateTime(timezone=True)`); vigente si
    `inicio ≤ ahora < fin` (FR-005).
  - **`sumar_meses(instante, 12)`**: suma meses de calendario sobre la fecha UTC y conserva la
    hora. Si el día no existe en el mes de destino se usa el último día de ese mes (31-01 → 31-01;
    29-02 → 28-02). Función pura, con pruebas de los finales de mes y del año bisiesto (FR-006,
    SC-001).
  - **Inicio de una anualidad nueva** = `max(ahora, mayor fin de las no revocadas)`. Con una
    vigente (o futura) se encadena sin perder ni solapar días; tras caducar empieza ahora. Nunca es
    anterior a la concesión (FR-007, P23).
  - **`vigente_hasta`**: el fin de la cadena contigua que contiene `ahora`, es decir, el menor
    `fin > ahora` de una anualidad no revocada sin otra no revocada que empiece exactamente en ese
    `fin`. Solo existe con una anualidad vigente. Una revocación intermedia corta la cadena: la
    anualidad posterior al hueco no adelanta su inicio (casos límite de la spec).
  - **`vencimiento`** (listado, filtros, exportación): `vigente_hasta` si hay anualidad vigente;
    si no, el mayor `fin ≤ ahora` de las no revocadas (cuándo caducó); nulo si no hay ninguna.
  - **Presentación**: el carnet y el verificador muestran «Válida hasta» con la fecha y la hora
    en Europe/Madrid («21/12/2027, 11:32»). Con solo la fecha, el último día parecería válido
    entero, y el fin es un instante (FR-005, FR-018).
- **Razón**: ficha §5 y spec US4. El cálculo en UTC evita que el cambio de hora desplace el fin.
- **Alternativas descartadas**:
  - Fin a medianoche de Madrid: contradice FR-006 («calculado en UTC»).
  - `relativedelta` de `python-dateutil`: sería una dependencia nueva para cuatro líneas.

## R3. `conceder_anualidad`, el único punto que crea anualidades

- **Decisión**: `services/membresia.py:conceder_anualidad(db, cuenta_id, *, plan, origen,
  importe_centimos, medio=None, motivo=None, cobrado_el=None, registrada_por=None, pago_id=None,
  inicio_previsto=…, ahora=None) → Anualidad`. Es el único código que inserta en `anualidades`
  (FR-010); la 015 y la 016 lo llamarán con `origen='stripe'` y `pago_id`.
  1. `SELECT … FROM cuentas WHERE id = :id FOR UPDATE`: la fila de la cuenta es la que manda,
     exista o no el socio (BASE_COMUN §6). Dos concesiones simultáneas para la misma cuenta se
     ordenan aquí.
  2. La cuenta debe estar `activa` (FR-014). Puede estar sin verificar o con la invitación
     pendiente (P22).
  3. Si no hay socio: `UPDATE contadores SET valor = valor + 1 WHERE nombre = 'socios' RETURNING
     valor` (bloquea la fila hasta el `commit`) y se crea el socio con ese número y su carnet
     (R4 y R8).
  4. Se calcula el inicio (R2) y se compara con `inicio_previsto` (R16): si el panel mostró otra
     fecha, 409 sin crear nada.
  5. Se inserta la anualidad, se actualiza `socios.plan_id` (modalidad elegida para renovar) y se
     audita (R13). Un único `commit`, que hace el llamador.
- **Socio suspendido**: se le puede registrar una anualidad (pagar no reactiva); la membresía
  sigue «Suspendida» hasta que se reactive (FR-034).
- **Errores**: `CuentaNoActiva` → 409 con el motivo («La cuenta está suspendida.», «La cuenta está
  dada de baja.»); validación → 400 con el campo (R16).
- **Razón**: FR-008, FR-010, SC-005 y BASE_COMUN §7 (servicio de membresía).
- **Alternativa descartada**: bloquear solo el socio. No existe antes de la primera anualidad, que
  es justo el caso de carrera de SC-005.

## R4. Número de socio y contador sin huecos

- **Decisión**: tabla `contadores (nombre PK, valor)` con la fila `('socios', 0)` sembrada por la
  migración. El número se toma con `UPDATE … RETURNING` dentro de la transacción de la
  concesión: si la transacción se deshace, el incremento también, así que no quedan huecos
  (P16, FR-011). Orden de bloqueo siempre igual (cuenta → contador), sin interbloqueos.
  - `socios.numero` es único y `> 0`, y nunca se actualiza (ningún servicio lo escribe tras el
    `INSERT`).
  - Se muestra con cuatro cifras: `String(n).padStart(4, '0')` en el frontend y `f"{n:04d}"` en
    el CSV. Desde 10000, con las que tenga.
- **Razón**: una secuencia de PostgreSQL deja huecos al deshacer una transacción, y P16 pide la
  numeración correlativa.
- **Alternativas descartadas**:
  - `SEQUENCE`: huecos.
  - `max(numero) + 1`: dos transacciones leen el mismo máximo sin bloqueo de tabla.

## R5. Sin solapes: restricción de exclusión

- **Decisión**: `CREATE EXTENSION IF NOT EXISTS btree_gist` (extensión de confianza en PG17, como
  `pg_trgm` en la 0011) y
  `EXCLUDE USING gist (socio_id WITH =, tstzrange(inicio, fin, '[)') WITH &&) WHERE (revocada_en
  IS NULL)`, con el nombre `ex_anualidades_sin_solape`. Es la última defensa: con el bloqueo de R3
  nunca debería saltar. Si salta (`23P01`), la API responde 409 «Ya hay una anualidad en ese
  periodo.» sin crear nada.
- `pago_id` único (anulable) impide dos anualidades para un mismo pago (FR-008). La FK a `pagos`
  la añade la 015.
- El modelo declara la restricción con `ExcludeConstraint` para que los metadatos y la
  migración coincidan. El `downgrade` no borra la extensión (puede usarla otra base).
- **Razón**: ficha §6 y FR-008. El rango semiabierto `[)` permite encadenar (`fin` de una = `inicio`
  de la siguiente) sin solape.

## R6. Suspensión y reactivación de la membresía

- **Decisión**: columnas `socios.suspendido_en` y `socios.motivo_suspension` (las dos nulas o las
  dos con valor) y `socios.version`.
  - `POST /api/admin/area/socios/{id}/suspender` y `/reactivar` con `{motivo, version}`: bloqueo
    del socio con `FOR UPDATE`, comparación de la versión (409 «La ficha ha cambiado…» sin
    sobrescribir) y auditoría `socio.suspendido` o `socio.reactivado` con el motivo.
  - Suspender una ya suspendida o reactivar una no suspendida es 409 con el motivo.
  - El efecto es inmediato porque el estado se calcula en cada petición (R1). La reactivación no
    crea anualidades ni toca las fechas (FR-034).
- La suspensión **de la cuenta** (013) es otra cosa: impide entrar y hace que el carnet no valga
  (FR-004), sin tocar la membresía.
- **Razón**: FR-034, US6 y BASE_COMUN §4.2 (409 por versión).

## R7. Revocación de una anualidad

- **Decisión**: `POST /api/admin/area/anualidades/{id}/revocar` con `{motivo}`. Bloquea el socio y
  la anualidad, marca `revocada_en`, `motivo_revocacion` y `revocada_por`, y audita
  `anualidad.revocada`. Revocar una ya revocada es 409 (FR-036).
  - Nunca se borra (FR-009) y deja de contar para el estado y para el inicio de la siguiente (R2).
  - El socio conserva su número y su carnet: con todas las anualidades revocadas está
    `sin_membresia` y el verificador responde «Membresía no activa» porque no hay ninguna vigente.
- **Razón**: US9 y constitución VII (se conserva el historial económico).

## R8. Carnet: token derivado, huella y regeneración

- **Decisión**:
  - **Token** = `base64url(HMAC-SHA256(CARNET_SECRETO, "carnet:<id>"))` sin relleno: **43
    caracteres** de `[A-Za-z0-9_-]`, 256 bits. Se deriva cuando hace falta mostrarlo; en la base
    solo está `carnets.token_hash = huella(token)` (SHA-256, como el resto de tokens).
  - **Mismo QR en cualquier dispositivo y momento** (FR-017): el token depende solo del secreto
    y del `id` del carnet.
  - **Uno vigente por socio**: índice único parcial `(socio_id) WHERE revocado_en IS NULL`. Se crea
    con la primera anualidad (R3). Si un socio vigente no tuviera carnet, `GET /yo/carnet` lo crea.
  - **Regenerar** (FR-021, FR-035): en una transacción, con el socio bloqueado, se marca
    `revocado_en` en el vigente y se inserta otro (otro `id` → otro token). El QR anterior deja de
    valer en el `commit`. Auditoría `carnet.regenerado` con el motivo.
  - **Cambio del secreto**: el verificador comprueba además que la huella guardada coincide con
    la del token derivado con el secreto **actual** (R9). Si el operador cambia el secreto (solo
    ante un compromiso), todos los QR anteriores pasan a «Membresía no activa» al instante, y cada
    carnet se regenera la siguiente vez que su socio lo abre (`GET /yo/carnet` detecta la
    discrepancia, bloquea el socio y regenera; auditoría `carnet.regenerado` con actor
    `sistema`).
  - **Baja de la cuenta** (013, P21): `dar_de_baja` revoca el carnet vigente en la misma
    transacción (FR-047). Las anualidades y el número se conservan.
- **Razón**: ficha §13 (recomendación) y FR-017. Guardar el token cifrado exigiría gestionar
  otra clave y un descifrado; derivarlo solo exige el secreto.
- **Alternativas descartadas**:
  - Token aleatorio guardado en claro: un volcado de la base permitiría falsificar carnets.
  - Token aleatorio mostrado una sola vez: el socio no podría verlo en otro dispositivo.

## R9. Verificador público

- **Decisión**: `GET /api/area/verificar/{token}` en `api/area_verificar.py`, sin sesión, con
  `area_activa` (404 con el área apagada, FR-050).
  1. **Forma**: un token que no cumple `^[A-Za-z0-9_-]{43}$` responde 404 «No encontrado.» y
     cuenta en el límite. La página web nunca lo pide: Caddy ya da 404 (R18).
  2. **Límite** (FR-028): `frenar_si_bloqueado(db, clave_limite("verificar-carnet", ip), 30,
     VENTANA_CORTA)` **antes** de consultar. Solo los resultados `no_activo` (y los mal formados)
     cuentan: un comercio con mucho movimiento no se frena con socios vigentes. Al superarlo, 429
     con `Retry-After` y «Demasiadas comprobaciones. Prueba de nuevo en N minutos.». La clave de
     la 013 `area:verificar:<ip>` ya existe para los enlaces del correo; la del carnet es
     distinta.
  3. **Una consulta**: carnet por `token_hash` → socio → cuenta → anualidad vigente (subconsulta
     `vigente_hasta`). Siempre la misma consulta, encuentre o no el carnet.
  4. **Siempre se calcula un HMAC** (con el `id` del carnet encontrado o con uno ficticio), para
     comprobar el secreto actual (R8) y que el tiempo no distinga un token inexistente de uno
     revocado.
  5. **Activo** si: carnet encontrado y no revocado, huella igual a la del token derivado,
     membresía `activa` y cuenta `activa`. Respuesta `{"resultado": "activo", "titular": "Ana V.",
     "valido_hasta": "<ISO UTC>"}`.
  6. **Cualquier otro caso**: exactamente `{"resultado": "no_activo"}`, 200, con las mismas
     cabeceras, y se registra un fallo en el límite (FR-026, SC-004).
- **Cabeceras**: `X-Robots-Tag: noindex` y `Referrer-Policy: no-referrer` en todas las respuestas
  de la ruta (también 404 y 429). `Cache-Control: no-store` ya lo pone el middleware de `/api/*`.
- **Titular** (P24): `nombre` + espacio + primera letra alfabética de `apellidos` en mayúscula +
  punto («Ana V.»). Sin apellidos, solo el nombre. No se saltan partículas («de la Vega» → «D.»),
  para que la regla sea simple y predecible.
- **Razón**: ficha §5 y §10, FR-024–FR-030 y SC-002.
- **Alternativa descartada**: 404 para los no activos. Distinguiría «no existe» de «existe y no
  vale» si alguna vez se respondiera distinto, y el comercio necesita una pantalla clara.

## R10. El token fuera de los registros

- **Decisión**:
  - **Uvicorn** escribe el registro de acceso (`"GET /api/area/verificar/<token> HTTP/1.1" 200`).
    `main.py` añade al logger `uvicorn.access` un `logging.Filter` (`OcultarTokens`) que sustituye
    lo que sigue a `/api/area/verificar/` y a `/verificar/` por `…` en los argumentos del
    registro. Se instala al importar la aplicación, después de que uvicorn configure el
    `logging`, y se prueba formateando un `LogRecord` real.
  - **Caddy** no tiene directiva `log`: no escribe registro de acceso (013). Se mantiene así y se
    anota en `docs/operacion.md`.
  - **Errores**: los manejadores de la API no registran la ruta. La auditoría y los límites solo
    guardan la huella de la IP y nunca el token.
- **Razón**: FR-029 y ficha §10. La 013 ya mantuvo los tokens del correo fuera de las URL de la
  API (van en el cuerpo de un POST); el del carnet tiene que ir en la URL del QR.
- **Verificación**: una prueba de pytest del filtro y, en el quickstart,
  `dc logs api | grep -c <token>` debe dar 0.

## R11. QR generado en el servidor como trazado SVG

- **Decisión**: dependencia nueva `segno` (Python puro y sin dependencias), fijada con `uv add`
  en `pyproject.toml` y `uv.lock`.
  - Contenido: `{ORIGEN_PUBLICO}/verificar/{token}` (*punycode*, `https://xn--…`), corrección de
    errores M y zona tranquila de 4 módulos. Solo la URL: ni nombre, ni correo, ni número (FR-019).
  - `services/carnets.py:trazado_qr(url) → {"tamano": n, "trazado": "M4 4h3v1h-3z…"}`: recorre
    `qr.matrix` y une los módulos oscuros consecutivos de cada fila en un rectángulo. Sale una
    cadena de pocos kilobytes.
  - React lo pinta en un `<svg viewBox="0 0 n n" role="img" aria-label="Código QR del carnet">`
    con un `<path d=… />` y `shape-rendering="crispEdges"`. Sin `innerHTML`, sin estilos en línea
    y sin recursos externos (CSP).
- **Razón**: ficha §13 (recomendación) y BASE_COMUN §8 («el QR y los gráficos son SVG propios»).
  Así no crece el JavaScript del navegador.
- **Alternativas descartadas**:
  - Una librería QR en el navegador: más peso en el área y otra dependencia de npm.
  - Devolver el SVG completo e insertarlo con `dangerouslySetInnerHTML`: abre la puerta a inyectar
    marcado.
  - `qrcode` de PyPI: necesita Pillow o pypng para algunos formatos y tiene más superficie.

## R12. Crear cuenta e invitar (P22)

- **Decisión**:
  - **Modelo**:
    - `cuentas.invitada_en` y `cuentas.invitada_por` (FK a `administradores`, `SET NULL`);
    - `condiciones_version` y `condiciones_aceptadas_en` pasan a admitir nulo, con dos CHECK: las
      dos nulas o las dos con valor, y solo nulas si la cuenta está invitada. Una cuenta invitada
      no ha aceptado nada, y guardar una aceptación falsa sería peor que relajar la restricción.
      No se modifica ningún dato existente.
  - **Invitación pendiente** = `condiciones_aceptadas_en IS NULL` (propiedad
    `Cuenta.invitacion_pendiente`). La cuenta se crea `activa`, sin verificar y con
    `hash_password = '!'`, que nunca verifica (como tras la baja).
  - **Propósito nuevo** `invitacion` en `tokens_cuenta` (CHECK ampliado), válido **7 días**. Al
    emitir uno nuevo, los anteriores del mismo propósito dejan de valer (`emitir_token` de la 013).
  - **Panel**:
    - `POST /api/admin/area/cuentas/invitar` `{nombre, apellidos, correo}` → 201 con la ficha de
      la cuenta. Si el correo ya tiene cuenta (no dada de baja) → 409 `{"error": "Ya existe una
      cuenta con ese correo.", "cuenta_id": n}`, y el panel enlaza a esa ficha (FR-042). Al
      panel sí se le puede decir que existe.
    - `POST /api/admin/area/cuentas/{id}/reenviar-invitacion` → ficha; 409 si la cuenta no tiene
      la invitación pendiente (FR-045). El 013 `reenviar-verificacion` sobre una invitada
      pendiente responde 409 «La cuenta tiene una invitación pendiente: reenvía la invitación.».
  - **Correo**: plantilla nueva `invitacion` (texto y HTML, identidad del Trail, nombre, quién
    invita —«la Asociación Peñasagra»—, enlace `…/area-penasagra/invitacion?token=…` y fecha de
    caducidad en Europe/Madrid).
  - **Aceptar**: `POST /api/area/invitacion/aceptar` `{token, password, acepta_condiciones}`:
    - `usar_token(("invitacion",))`; un enlace no válido cuenta en el límite
      `area:verificar:<ip>`, como en la 013;
    - contraseña con la política P20 (`validar_password_corredor`) y condiciones obligatorias; un
      error de contraseña no consume el enlace;
    - guarda el hash, `condiciones_version` (la configurada o `pendiente`, como el registro),
      `condiciones_aceptadas_en`, `correo_verificado_en` (el enlace prueba que el correo es suyo)
      y `password_cambiada_en`;
    - abre la sesión de corredor (cookies de la 013) y responde como `POST /sesion`
      (FR-043).
  - **Flujos públicos sobre una invitada pendiente** (FR-044), con la misma respuesta uniforme de
    siempre:
    - acceso → como un correo inexistente (`HASH_FICTICIO`, mismo tiempo, 401 genérico);
    - `password/solicitar`, `cuentas` (registro) y `correo/reenviar` → reenvían la invitación
      (enlace nuevo) en lugar de su correo habitual, con los mismos límites de envío.
  - **Auditoría**: `cuenta.invitada` y `cuenta.invitacion_reenviada` (actor administrador) y
    `cuenta.invitacion_aceptada` (actor cuenta) (FR-046).
  - **Anualidad sin esperar**: `conceder_anualidad` acepta cuentas `activa` con la invitación
    pendiente (FR-045, US10-7).
- **Razón**: P22, US10 y BASE_COMUN §5 (tokens por propósito). Ninguna cuenta entra sin haber
  aceptado las condiciones (SC-012).
- **Alternativas descartadas**:
  - Rellenar `condiciones_version='pendiente'` y una fecha de aceptación: registraría una
    aceptación que no ha ocurrido.
  - Reutilizar el propósito `restablecer`: dura 1 hora y no pide aceptar las condiciones.
- **`downgrade`**: antes de restaurar `NOT NULL`, las cuentas con la invitación pendiente pasan a
  `suspendida` (con `suspendida_en` y el motivo «Invitación pendiente al deshacer la migración
  0012»), con `condiciones_version='pendiente'` y `condiciones_aceptadas_en=creado_en`. Suspendidas,
  no pueden entrar ni recuperar la contraseña sin aceptar nada. Se documenta en la migración.

## R13. Auditoría de las acciones nuevas

- **Decisión**: `auditoria.registrar` de la 013, en la misma transacción. Entidad `socio` (con el
  `id` del socio) para todo lo que se ve en su ficha:

  | Acción | Actor | Datos (mínimos, sin secretos) |
  |---|---|---|
  | `socio.creado` | administrador (o sistema en la 015) | `numero`, `cuenta_id` |
  | `anualidad.registrada` | administrador | `anualidad_id`, `plan`, `origen`, `medio`, `importe_centimos`, `inicio`, `fin`, `cobrado_el` |
  | `anualidad.revocada` | administrador | `anualidad_id` |
  | `socio.suspendido`, `socio.reactivado` | administrador | — (el motivo va en `motivo`) |
  | `carnet.regenerado` | administrador o sistema | `carnet_id` anterior y nuevo; `causa` (`panel`, `secreto`) |
  | `carnet.revocado` | cuenta | `causa: baja` |

  Además: `plan.actualizado` (entidad `plan`, con los campos cambiados antes y después),
  `socios.exportados` (entidad `exportacion`, `entidad_id='socios'`, con los filtros y el número
  de filas; de `q` solo consta `busqueda: true`, porque puede ser un correo o un nombre) y las tres de la invitación (R12). El motivo de cada acción va en la columna `motivo`.
- **Razón**: FR-015, FR-033, FR-035, FR-036, FR-046 y SC-007 (exactamente un registro por
  exportación).

## R14. Planes

- **Decisión**: la migración siembra `base` («Base») y `colaborador` («Colaborador») con importe
  nulo, descripción vacía, `moneda='EUR'`, visibles, renovación manual sí, automática no y sin
  referencias de precio (FR-037). No hay alta ni borrado de planes.
  - `PATCH /api/admin/area/planes/{id}` admite `nombre` (1–60), `descripcion` (0–1000),
    `importe_centimos` (nulo o entero de 1 a 100 000 000), `visible`, `renovacion_manual` y
    `version` (409 por conflicto). `renovacion_automatica`, `moneda`, `codigo` y
    `stripe_price_*` no se aceptan (400 nombrando el campo): llegan con la 015 y la 016
    (FR-038).
  - Cambiar el importe no toca `anualidades.importe_centimos`, que es una copia (FR-039).
  - **Contratable** (FR-040): `visible ∧ importe ∧ stripe_price_unico ∧ pago en línea activo`. En
    la 014 el último término es la constante `PAGO_EN_LINEA = False` de `services/planes.py`, que
    la 015 sustituirá. Motivo: «Importe pendiente de aprobación.» si no hay importe; si no, «El
    pago en línea aún no está disponible.».
  - El editor del panel recibe el importe en euros («12,50») y envía céntimos; rechaza negativos y
    más de dos decimales (caso límite de la spec).
- **Razón**: FR-037–FR-040 y constitución VI (no se inventan cuotas).

## R15. Listado, filtros y resumen en la base

- **Decisión**: una consulta con `socios ⋈ cuentas` y subconsultas correlacionadas sobre
  `anualidades` (índice por `socio_id`) para `estado`, `vencimiento`, la modalidad mostrada y el
  origen del alta. Filtros, total y página en SQL, con `limite` ≤ 100 y orden estable por
  `numero` (único) (FR-031):
  - `q`: si son solo cifras, también `numero = q`; siempre texto sobre la expresión trigrama de la
    013 (nombre, apellidos y correo), con `%`, `_` y `\` escapados;
  - `estado` (`sin_membresia`, `activa`, `caducada`, `suspendida`) y `estado_cuenta`;
  - `plan` (código de la modalidad mostrada) y `renovacion`;
  - `origen_alta` (origen de la primera anualidad del socio);
  - `alta_desde`/`alta_hasta` (fecha de `socios.creado_en` en Europe/Madrid, inclusivas) y
    `vence_desde`/`vence_hasta` (fecha del vencimiento);
  - `caducan_en_dias` (1–366): activa y `vencimiento ≤ ahora + N días`.
- **Modalidad mostrada** (FR-018): la de la anualidad vigente; si no hay, la de la última no
  revocada; si no hay ninguna, `socios.plan_id`.
- **Resumen** (FR-041): `GET /api/admin/area/resumen?desde=&hasta=` (por defecto, los últimos 30
  días en Europe/Madrid) añade el bloque `socios`. Cada indicador devuelve `{total, filtro}`, y el
  `filtro` son exactamente los parámetros del listado que lo reproducen, así que el enlace abre un
  listado con el mismo total (SC-006):

  | Indicador | Filtro |
  |---|---|
  | Socios vigentes | `estado=activa&estado_cuenta=activa` |
  | Caducan en 7 / 30 días | lo anterior + `caducan_en_dias=7` / `30` |
  | Caducados | `estado=caducada` |
  | Suspendidos | `estado=suspendida` |
  | Altas del periodo: pago en línea, registradas por administración y cortesía | `origen_alta=stripe` / `manual` / `cortesia` + `alta_desde` y `alta_hasta` |

  Las cuentas registradas y verificadas, el correo y el `worker` siguen como en la 013.
- **Razón**: BASE_COMUN §4.2 (nunca se filtra en el navegador) y SC-006.
- **Alternativa descartada**: filtros por fecha para «caducan en 7 días»: los límites de día y las
  24 h exactas no coincidirían con el indicador.

## R16. Alta manual y de cortesía (P15, P23)

- **Decisión**: `POST /api/admin/area/cuentas/{id}/anualidades` con:

  | Campo | Regla |
  |---|---|
  | `plan` | `base` o `colaborador` (cualquiera de los dos, visible o no) |
  | `origen` | `manual` o `cortesia` (`stripe` no se acepta desde el panel) |
  | `medio` | `efectivo`, `bizum` o `transferencia`; obligatorio si `manual`, prohibido si `cortesia` |
  | `importe_centimos` | entero > 0 si `manual`; exactamente 0 si `cortesia` |
  | `motivo` | 3–500 caracteres tras recortar |
  | `cobrado_el` | fecha opcional, solo `manual`, no futura en Europe/Madrid; puede ser antigua (informativa) |
  | `inicio_previsto` | `null` si el panel mostró «empezará ahora», o el instante ISO que mostró como inicio |

  - **`inicio_previsto`** (FR-013): la ficha de la cuenta y la del socio devuelven
    `inicio_siguiente` (el inicio que tendría una anualidad registrada ahora, o `null` si es
    «ahora»). El panel lo muestra en la confirmación y lo reenvía. Si el servidor calcula otro
    (otra alta entretanto, un doble clic o un vencimiento en medio), 409 «La membresía ha cambiado
    mientras registrabas la anualidad: revisa la fecha de inicio.» sin crear nada.
  - Respuesta 201 con la ficha del socio.
  - Las CHECK de la tabla repiten las reglas de origen, medio e importe (data-model).
- **Presentación** (FR-016): `origen` se traduce siempre: `manual` → «Registrada por
  administración · Efectivo/Bizum/Transferencia», `cortesia` → «Cortesía», `stripe` → «Pago en
  línea». El CSV, el listado y el resumen los separan.
- **Razón**: P15, P23, US1 y SC-008 (el formulario está en la propia ficha de la cuenta).

## R17. API y esquemas

- **Decisión**:
  - **Routers nuevos**:
    - `api/area_membresia.py` (`/api/area/planes` y `/api/area/yo/carnet`);
    - `api/area_verificar.py` (público);
    - `api/admin_area_socios.py` (socios, anualidades, carnet, invitaciones y resumen ampliado);
    - `api/admin_area_planes.py`.

    Todos con `dependencies=[Depends(area_activa)]`.
  - **`deps_area.requiere_socio`**: `requiere_cuenta` + estado `activa` → si no, 403 «No tienes
    una membresía activa.».
  - **`GET /api/area/yo`**: rellena `membresia` (`estado`, `numero`, `plan`, `renovacion`,
    `vigente_hasta`, `caducada_en`), que la 013 dejó en `{"estado": "sin_membresia"}`.
  - **`POST /api/area/invitacion/aceptar`**: en `api/area_cuenta.py`, junto al resto del ciclo de
    la cuenta.
  - **Resumen**: `GET /api/admin/area/resumen` se mueve de `admin_area_cuentas.py` a
    `admin_area_socios.py` (misma ruta, cuerpo ampliado y aditivo).
  - **Esquemas**: `schemas/area_membresia.py` con funciones de serialización por audiencia
    (público, corredor y panel), nunca la entidad. Nunca salen `token_hash`, el token del carnet
    (salvo dentro del QR), `stripe_price_*` hacia el corredor ni identificadores internos en el
    verificador (FR-049).
  - **Etiquetas**: los campos nuevos se registran en `ETIQUETAS_POR_RUTA` de `main.py`, para que
    la validación responda 400 con el nombre que ve el usuario («modalidad», «origen», «medio de
    pago», «importe», «motivo», «fecha de cobro», «fecha de inicio», «nombre», «descripción»,
    «visibilidad», «renovación manual», «versión», «enlace», «contraseña» y «condiciones»).
- **Razón**: ficha §7, BASE_COMUN §4.2 y contratos de esta feature.

## R18. Rutas web, Caddy y metadatos

- **Decisión**:
  - **`/verificar/{token}`**: `@verificador` con `path_regexp ^/verificar/[A-Za-z0-9_-]{43}$` y
    `expression {env.AREA_ACTIVA} == "si"`.
    - Cabeceras: `Referrer-Policy: no-referrer`, `X-Robots-Tag: noindex` y
      `Cache-Control: no-store`, que sustituye al `no-cache` del resto de HTML.
    - Se reescribe a `/verificar/index.html`.
    - Todo lo demás de `/verificar*` da 404 real: `/verificar`, `/verificar/abc`, otra longitud,
      `/verificar/index.html` pedido directamente (por `orig_uri`) y cualquier `/verificar*` con
      el área apagada. Las páginas 404 de `/verificar*` también llevan `no-referrer`.
  - **`/area-penasagra/invitacion`**: entra en la lista `@area` de la 013 (con o sin `?token=`).
  - **`@plantilla`** excluye `/verificar*`, como ya excluye el área.
  - **`RUTAS_NOINDEX`** gana `/verificar`. El plugin genera `verificar/index.html`, con los
    metadatos genéricos y `noindex`, sin datos. `robots.txt` añade `Disallow: /verificar`.
    `metadatos.test.ts` sigue con sus 11 rutas públicas.
  - **`Site.tsx`**: el `useEffect` no pide `/api/content` en `/verificar` (no lo necesita y así
    responde antes, SC-002), y `case 'verificar'` devuelve antes de la cabecera y el pie el
    `Verificador`, cargado bajo demanda.
- **Razón**: BASE_COMUN §4.1 y §9, FR-029, FR-030 y FR-050. El patrón es el de la 013 (R21).

## R19. Frontend del área

- **Decisión**:
  - **`Inicio.tsx`**: `HazteSocio` pasa a `BloqueMembresia`, según `yo.membresia.estado`:
    - `activa` → `Carnet` y debajo el hueco de ventajas («Aún no hay ventajas publicadas»);
    - `sin_membresia` → «Hazte socio» con las modalidades de `GET /api/area/planes` (nombre,
      descripción, importe en euros o «Importe pendiente de aprobación» y el motivo de que no se
      pueda contratar) y un enlace a `/contacto` («La asociación puede registrar tu cuota»);
    - `caducada` → «Renovar» con «Caducó el …» y el mismo enlace;
    - `suspendida` → aviso sin carnet.

    Cada estado con sus cinco variantes (FR-052).
  - **`componentes/Carnet.tsx`**: logotipo (`LogoImg`), «N.º de socio 0042», nombre y apellidos,
    modalidad, estado en `pill`, «Válida hasta …», QR en `<svg>` y «Corremos por Adriana».
    «Ampliar QR» abre el `Dialogo` de la 013 (foco atrapado, Esc y foco devuelto) con el mismo
    trazado a mayor tamaño. Pide `GET /api/area/yo/carnet` solo si la membresía está activa.
  - **`pantallas/Verificador.tsx`**: logotipo, resultado y enlace discreto «trailpeñasagra.com»
    a `/`. Estados:
    - carga;
    - «Socio activo — Asociación Peñasagra», con el titular y «Válida hasta»;
    - «Membresía no activa»;
    - «No se ha podido verificar» con Reintentar;
    - límite («Demasiadas comprobaciones…», con los minutos de `Retry-After`).

    El resultado se anuncia con `role="status"`. No usa `TEXTOS` del área ni la sesión de
    corredor.
  - **`pantallas/Invitacion.tsx`** (`/area-penasagra/invitacion`): toma el token una vez y lo
    retira de la URL con `history.replaceState` (como `Recuperar`), pide la contraseña (con
    `CampoPassword` y la validación de la 013) y la aceptación de las condiciones, y al terminar
    va a `/area-penasagra` con la sesión abierta.
  - **`lib/api.ts` y `lib/textos.ts`**: tipos y textos nuevos. `formatoNumeroSocio`,
    `euros(centimos)` y `centimosDeEuros(texto)` como funciones puras con pruebas.
- **Razón**: FR-018–FR-023, FR-052 y BASE_COMUN §8.

## R20. Panel

- **Decisión**:
  - **`secciones.ts`**: Resumen, **Socios**, Cuentas, **Planes** y Auditoría. `AreaAdmin.tsx`
    admite `id` en `socios` y `planes`. Las entradas nuevas añaden dos enlaces a
    `.admin-sidebar nav a`, que `verificar-panel-aa.mjs` recoge solo. Sin estilos nuevos en
    `ajustes.css`: el grupo ya existe (A-011).
  - **`Socios.tsx`**: búsqueda, filtros (estado, estado de la cuenta, modalidad, renovación,
    origen del alta, alta, vencimiento y «caducan en») leídos de la URL y reflejados con
    `history.replaceState`, para que los enlaces del resumen abran el listado filtrado. Tabla
    paginada con el patrón de `Cuentas.tsx`. «Exportar CSV» pide confirmación (con el número de
    filas) y descarga con `fetch` + `Blob`.
  - **`FichaSocio.tsx`**:
    - contacto, estado de la cuenta y de la membresía, número, modalidad, renovación y
      vencimiento;
    - anualidades con origen, medio, importe, motivo, fecha de cobro, quién la registró y, si
      procede, la revocación;
    - fecha de emisión del carnet y últimas acciones auditadas;
    - acciones, cada una con su diálogo y motivo: renovar (el formulario de alta), revocar,
      suspender o reactivar y regenerar el carnet.
  - **`FichaCuenta.tsx`**: «Registrar anualidad» (formulario de alta con la confirmación de
    `inicio_siguiente`), «Reenviar invitación» si está pendiente, «Invitación pendiente» como
    estado y «Ver socio n.º 0042».
  - **`Cuentas.tsx`**: «Crear cuenta e invitar» (diálogo con nombre, apellidos y correo; el 409
    enlaza a la ficha existente).
  - **`Planes.tsx` y `EditorPlan.tsx`**: lista de los dos planes y editor. El importe va en
    euros, opcional; la renovación automática y las referencias de precio aparecen desactivadas
    con la nota «Llegan con el pago en línea».
  - **`Resumen.tsx`**: bloque «Socios» con los indicadores de R15, el periodo (`desde`/`hasta`)
    y enlaces construidos con `filtro`.
  - **Demostración**: en `/pantallas/admin/area-penasagra/*` las vistas nuevas muestran el aviso de
    la 013 y no llaman a la API.
- **Razón**: FR-031–FR-046, BASE_COMUN §8 (panel) y US5–US10.

## R21. `CARNET_SECRETO`

- **Decisión**:
  - `Settings.carnet_secreto: str = ""`. La propiedad `secreto_carnet` devuelve el configurado o,
    **solo fuera de producción**, la constante `SECRETO_CARNET_DESARROLLO` (documentada como de
    desarrollo).
  - El validador `_area_en_produccion` de la 013 exige además, con `ENTORNO=produccion` y
    `AREA_ACTIVA=si`, un `CARNET_SECRETO` de al menos 32 caracteres (FR-051). La API y el `worker`
    no arrancan sin él.
  - `compose.yaml` pasa `CARNET_SECRETO: ${CARNET_SECRETO:-}` a `api` y `worker`.
    `compose.produccion.yaml` lo deja documentado; `.env.example` lo lista sin valor, con la nota
    de no cambiarlo salvo compromiso (cambiarlo invalida todos los QR, R8). En desarrollo no hace
    falta valor.
  - `deploy.sh`, paso 1: con `AREA_ACTIVA=si`, exige `CARNET_SECRETO` de 32 caracteres o más y
    sugiere `openssl rand -hex 32` (bash 3.2, `shellcheck`).
- **Razón**: ficha §12, BASE_COMUN §9 y FR-051. Ningún secreto en Git.
- **Alternativa descartada**: un valor de desarrollo en `compose.dev.yaml`. Un secreto con
  apariencia de real en un archivo versionado confunde; la constante en el código solo existe
  fuera de producción.

## R22. Exportación CSV

- **Decisión**: `GET /api/admin/area/socios/exportar` con los mismos filtros que el listado, sin
  paginar. `requiere_admin`, igual que las lecturas: la cookie `SameSite=Strict` impide que otra web
  la dispare.
  - **Formato**: UTF-8 con BOM, separador `;`, líneas `\r\n` (módulo `csv`) y nombre
    `socios-AAAA-MM-DD.csv` en `Content-Disposition: attachment`.
  - **Columnas**: Número (cuatro cifras), Nombre, Apellidos, Correo, Modalidad, Estado de la
    membresía, Estado de la cuenta, Alta inicial, Vencimiento, Renovación y Origen del alta. Los
    estados van en palabras y las fechas en dd/mm/aaaa (Europe/Madrid). Sin teléfono ni tallas
    (datos mínimos).
  - **Fórmulas**: cualquier celda que empiece por `=`, `+`, `-`, `@`, tabulador o retorno lleva
    un apóstrofo delante (FR-033, SC-007).
  - **Auditoría**: exactamente un `socios.exportados` por petición, con los filtros y el número
    de filas, también con el filtro vacío (solo la cabecera). El texto de `q` no se guarda (puede
    ser un correo o un nombre, y la auditoría de la 013 no guarda datos personales): solo
    `busqueda: true`.
- **Razón**: FR-033, US5 y ficha §10. Una hoja de cálculo en español abre así el archivo con las
  tildes correctas.

## R23. Pruebas y verificación

- **pytest** (PostgreSQL real):
  - `test_membresia_migracion.py`: subir y bajar sobre una base poblada con cuentas de la 013,
    también con una invitación pendiente; restricciones (exclusión, CHECK de origen, carnet único
    vigente, número único, condiciones de la invitada); siembra de los planes sin importe.
  - `test_membresia_fechas.py`: `sumar_meses`, límite exacto, renovación encadenada y tras
    caducar, `vigente_hasta` con una revocación intermedia (SC-001, SC-003).
  - `test_membresia_estado.py`: los estados, la cuenta suspendida o dada de baja, todas las
    anualidades revocadas, y la coincidencia entre Python y SQL.
  - `test_membresia_concurrencia.py`: con dos conexiones reales, 20 repeticiones de dos altas
    simultáneas para la misma cuenta (un socio, un número, sin solape) y altas de cuentas
    distintas sin huecos (SC-005).
  - `test_carnet.py`: derivación estable, regenerar invalida el anterior, cambio de secreto, baja
    que revoca, QR solo con la URL (SC-011).
  - `test_verificador.py`: cuerpo y cabeceras idénticos en los casos no activos, titular P24,
    límite con 429, 404 con el área apagada o con un token mal formado, filtro del registro
    (SC-004).
  - `test_admin_socios.py`: alta manual y de cortesía, `inicio_previsto`, revocar, suspender y
    reactivar con 409, listado y filtros contra un recuento directo, CSV, resumen y sus
    `filtro`, aislamiento de la cookie de corredor, `/api/content` sin nada nuevo (SC-006,
    SC-007).
  - `test_admin_planes.py`: lista, PATCH con 409, campos no editables, importe sin efecto en las
    anualidades, `contratable` siempre falso.
  - `test_invitacion.py`: crear (409 si existe), aceptar (P20, condiciones, verificada y con
    sesión), enlace usado o caducado, flujos públicos que reenvían, acceso imposible sin aceptar
    (SC-012).
- **vitest**: carnet en sus estados, verificador en sus pantallas, «Hazte socio» con planes sin
  importe, euros y céntimos, número con cuatro cifras y ortografía de los textos nuevos.
- **Playwright** `verificar-area-membresia.mjs` y la regresión, según el quickstart. Deja los datos
  como estaban, también el valor de `contadores`.

## R24. Cambios en BASE_COMUN (mismo commit)

- §3: tabla `contadores` en el glosario; propósito `invitacion` y origen de las anualidades ya
  estaban.
- §4.1: ruta `/area-penasagra/invitacion` (014).
- §5:
  - propósito `invitacion` (7 días) en los tokens de un solo uso;
  - la clave del límite del verificador pasa a `area:verificar-carnet:<ip>`, porque
    `area:verificar:` ya la usa la 013 para los enlaces del correo;
  - la cuenta invitada no entra hasta aceptar.
- §9: `CARNET_SECRETO` cerrada (≥ 32 caracteres en producción con el área encendida; constante
  de desarrollo fuera de producción; cambiarla invalida los QR).
