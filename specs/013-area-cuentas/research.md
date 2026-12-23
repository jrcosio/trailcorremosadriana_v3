# Research: Feature 013 · Cuentas de corredor, acceso y armazón del Área Peñasagra

Decisiones técnicas tomadas en el plan. Cada una cita su origen: la ficha
(`docs/socios/features/013-area-cuentas.md`), la base común (`docs/socios/BASE_COMUN.md`), la
constitución o una decisión del propietario (P#).

## R1. Sesiones de corredor paralelas a las del panel

- **Decisión**:
  - **Tabla**: `sesiones_cuenta`, espejo de `sesiones`, en un servicio nuevo,
    `services/sesiones_cuenta.py`.
  - **Token y huella**: un token opaco de 256 bits (`nuevo_token`), del que solo se guarda la
    huella SHA-256.
  - **Caducidad**: absoluta, a los **30 días** de entrar, sin renovación deslizante (P19).
    `validar()` exige que la sesión no esté revocada ni caducada y que la cuenta esté `activa`.
    Una cuenta suspendida o dada de baja deja de tener sesión en la siguiente petición.
  - **Uso**: `ultimo_uso_en` se actualiza como mucho cada 5 minutos, como en el panel.
  - **Cookies**:
    - de sesión: `penasagra_socio`, `HttpOnly`;
    - CSRF: `penasagra_socio_csrf`, legible;
    - las dos con `SameSite=Strict`, `Secure` según `COOKIE_SECURE`, `path=/` y `Max-Age` igual
      al tiempo restante.
- **Razón**: la constitución (VII) y BASE_COMUN §5. `services/sesiones.py` está atado a
  `administradores` y no se reutiliza.
- **Alternativas descartadas**:
  - Una tabla de sesiones común con un tipo de actor: mezclaría ámbitos y obligaría a tocar el
    panel.
  - JWT: la sesión debe ser revocable en el servidor (principio III).

## R2. Dependencias del ámbito corredor

- **Decisión**: `api/deps_area.py` define:
  - `area_activa`: 404 si el área está apagada;
  - `cuenta_actual` → `SesionCuentaValida | None`;
  - `requiere_cuenta` → 401;
  - `requiere_verificada` → 403 «Confirma tu correo para continuar.»;
  - `requiere_escritura_cuenta`: Origin (403) → sesión (401) → CSRF (403), en ese orden.

  Se reutilizan sin cambios `deps.comprobar_origen` y `deps.comprobar_csrf`. Esta última solo lee
  `sesion.csrf_hash`, así que acepta el dataclass del corredor. La cabecera CSRF es la misma
  (`X-CSRF-Token`): el cliente de cada ámbito lee su propia cookie.
- **Aislamiento**:
  - `/api/admin/*` solo mira `penasagra_admin`, y `/api/area/*` solo `penasagra_socio`;
  - una cookie de un ámbito contra el otro → 401 (BASE_COMUN §2).
- **Alternativa descartada**: generalizar `deps.py` con parámetros de ámbito. Tocaría el código
  del panel aprobado sin necesidad.

## R3. Conmutador `AREA_ACTIVA`

- **Decisión**:
  - **Valores**: `AREA_ACTIVA=si|no`, como `PANTALLAS` (P5). Por defecto `no` en `compose.yaml`
    y en `Settings`; `si` en `compose.dev.yaml` (`${AREA_ACTIVA:-si}`, para poder probar el área
    apagada en local).
  - **API**: con el área apagada, todo `/api/area/*` y `/api/admin/area/*` responde 404 «No
    encontrado.», mediante una dependencia en cada router.
  - **Web**: Caddy da 404 real a `/area-penasagra*` (R21).
  - **Cabecera**: sin botón, porque `GET /api/area/sesion` da 404 (R19).
  - **Panel**: el grupo se oculta. `GET /api/session` añade `area: bool`, un cambio aditivo que
    no rompe a nadie.
  - **Producción**: un `model_validator` de `Settings` impide arrancar la API y el `worker` con
    `ENTORNO=produccion` y `AREA_ACTIVA=si` si falta alguno de estos valores:
    `CORREO_TRANSPORTE=smtp`, `SMTP_HOST`, `CORREO_REMITENTE` o `CONDICIONES_VERSION`. Así se
    aplica la regla de la ficha §13 («sin textos aprobados, el área sigue apagada»).
- **Alternativas descartadas**:
  - Una variable de compilación del frontend: obligaría a reconstruir la web para encender el
    área y podría quedar desalineada con Caddy y la API.
  - Inyectar el estado en el HTML con plantillas de Caddy: los HTML por ruta son estáticos y la
    plantilla prohíbe `{{`.

## R4. Registro uniforme

- **Decisión**: `POST /api/area/cuentas` responde siempre **201** con el mismo cuerpo:
  `{"ok": true, "mensaje": "Revisa tu correo…"}`.
  - **Correo libre**: se crea la cuenta, un token `verificar_correo` de 48 h y el correo
    `verificar_correo` en la cola.
  - **Correo ocupado**: se encola `ya_tienes_cuenta`, con el enlace de acceso y el de
    recuperación.
  - **Tiempos iguales**: en los dos casos se calcula un hash Argon2id de la contraseña recibida,
    así el coste de CPU es el mismo.
  - **Carrera entre dos registros**: la gana el índice único de `correo`. El `IntegrityError` se
    trata como «correo ocupado».
  - **Límite**: por IP (`area:registro:<ip>`), que cuenta todos los intentos.
  - **Validación**: la contraseña sigue P20 y se valida antes de tocar la base. Un error de
    validación no revela nada, porque no depende de la existencia de la cuenta.
- **Razón**: ficha §5 y §10 (enumeración) y SC-002.

## R5. Tokens de un solo uso

- **Decisión**: tabla `tokens_cuenta`, con `proposito` en `verificar_correo`, `restablecer` o
  `cambiar_correo`, la huella, `expira_en`, `usado_en` y `dato` (el correo nuevo).
  - **Caducidad**: 48 h, 1 h y 24 h (supuestos de la spec).
  - **Emisión**: emitir uno nuevo borra los **no usados** del mismo propósito y la misma cuenta.
    Los usados se conservan para poder responder «ya se usó». En cada emisión se borran los
    caducados de hace más de 7 días.
  - **Consumo**: `SELECT … FOR UPDATE` del token y de la cuenta y, en la misma transacción,
    `usado_en`.
  - **Mensajes**:
    - usado → 400 «Este enlace ya se ha usado.»;
    - caducado → 400 «Este enlace ha caducado. Pide uno nuevo.»;
    - inexistente, sustituido o de otro propósito → 400 «El enlace no es válido. Pide uno
      nuevo.»;
    - cuenta suspendida o dada de baja → 400 «El enlace no es válido.».
  - **Verificación del correo** (`POST /api/area/correo/verificar`): resuelve
    `verificar_correo` y `cambiar_correo` y responde `{"resultado": "verificado" |
    "correo_cambiado" | "ya_verificado"}`.
  - **Restablecimiento**: va por su propia ruta.
- **Enlaces**:
  - `PUBLIC_ORIGIN/area-penasagra/verificacion?token=…`, para los dos propósitos de verificación;
  - `PUBLIC_ORIGIN/area-penasagra/recuperar?token=…`.

  La página envía el token por `POST` y lo retira con `history.replaceState` (ficha §10).

## R6. Reenvío de la verificación

- **Decisión**: `POST /api/area/correo/reenviar`.
  - **Con una sesión válida**: exige Origin y CSRF y usa la cuenta de la sesión.
  - **Sin sesión**: exige Origin y `correo` en el cuerpo, con límites por correo
    (`area:envios:<correo>` y `area:envios-ip:<ip>`, R23).
  - **Respuesta**: siempre 200 uniforme. Solo una cuenta activa y sin verificar recibe un token
    nuevo, y el anterior deja de valer.

## R7. Acceso

- **Decisión**: `POST /api/area/sesion`, con límite por IP `area:acceso:<ip>` (8 fallos en 15
  min, como el panel, pero con un contador propio).
  - **Comprobación**: si la cuenta no existe, se verifica contra `HASH_FICTICIO`. Una contraseña
    vacía o de más de 128 caracteres no calcula el hash.
  - **Errores**: un único 401 «Correo o contraseña incorrectos.».
  - **Cuenta suspendida**: si acierta la contraseña, 403 «Tu cuenta está suspendida. Si crees que
    es un error, escribe a la organización.», sin sesión (ficha §5).
  - **Cuenta sin verificar**: entra.
  - **Al entrar**: `necesita_rehash` → se rehace el hash; se guarda `ultimo_acceso_en`; se
    limpian las sesiones caducadas de hace más de 7 días; y se responde con el resumen de la
    cuenta.
  - **Contador sin reinicio** (implementación, US3): a diferencia del panel, un acceso correcto
    **no** borra los fallos de esa IP. Con el registro abierto, cualquiera puede crearse una
    cuenta propia y usarla para vaciar el contador entre tandas de intentos contra cuentas
    ajenas; así, los 8 fallos cuentan siempre dentro de su ventana de 15 min.

## R8. Recuperación y restablecimiento

- **Decisión**:
  - **Petición**: `POST /password/solicitar` responde 200 uniforme. Solo una cuenta `activa`
    recibe un token `restablecer` de 1 h. Límites por correo y por IP.
  - **Restablecimiento**: `POST /password/restablecer` valida la contraseña (P20, contra el
    correo de la cuenta) y, en una sola transacción:
    - guarda el hash nuevo y `password_cambiada_en`;
    - **revoca todas** las sesiones;
    - marca el token y borra los demás `restablecer` sin usar;
    - registra la auditoría `cuenta.password_restablecida`;
    - encola el aviso `password_cambiada`.

    Si el correo no estaba verificado, queda verificado: abrir el enlace demuestra que la
    dirección es suya.
- **Razón**: ficha §5 y §11, «Recuperación y enlaces».

## R9. Perfil y concurrencia

- **Decisión**: `PATCH /api/area/yo/perfil` recibe los campos editables completos más `version`.
  - **Bloqueo**: `SELECT … FOR UPDATE` de la cuenta; si la versión no coincide,
    `services/errores.Conflicto` → 409.
  - **Nombre y apellidos**: de 1 a 80 y de 1 a 120 caracteres tras recortar (los de
    `data-model.md`, como en el registro).
  - **Teléfono**: vacío, o el patrón `^[0-9+()\-\s.]{6,25}$` con al menos 6 cifras.
  - **Tallas**: `XS`, `S`, `M`, `L`, `XL`, `XXL` o nulo, con `CHECK` en la tabla.
  - **Consentimientos**: cada cambio de una casilla guarda su fecha en `*_en`, tanto al activarla
    como al desactivarla, y se audita como `cuenta.consentimiento` con
    `{consentimiento: comunicaciones|listados, valor}` (sin datos personales).
  - **Respuesta**: el perfil con la `version` incrementada.
  - **Permisos**: exige una cuenta verificada (BASE_COMUN §2).

## R10. Cambio de correo (también para la cuenta sin verificar)

- **Conflicto de fuentes**:
  - la ficha §7 pide «Verificada» en `POST /yo/correo`;
  - BASE_COMUN §2 dice que la cuenta sin verificar puede «cambiar el correo»;
  - la lámina 01 muestra «Usar otro correo».

  Manda BASE_COMUN (orden de autoridad del área).
- **Decisión**: `POST /api/area/yo/correo` exige escritura (Origin → sesión → CSRF) y la
  contraseña, pero no la verificación. Hay un único flujo:
  1. Se normaliza el correo nuevo y debe ser distinto del actual.
  2. **Si el correo está libre**: token `cambiar_correo` de 24 h con `dato = correo nuevo`, y el
     correo `cambiar_correo` a la dirección nueva.
  3. **Si está ocupado por otra cuenta**: no se envía nada a esa dirección (FR-023). La
     respuesta es la misma.
  4. **Aviso**: el correo `aviso_cambio_correo` va a la dirección actual **solo si estaba
     verificada**. Si no, puede ser una dirección mal escrita de otra persona.
  5. **Confirmación**: se comprueba de nuevo que el correo sigue libre (FR-022). Si no, 409
     «Esa dirección ya la usa otra cuenta.» y el token queda usado. Si está libre, se sustituye
     el correo, `correo_verificado_en = ahora`, se borran los tokens `verificar_correo`
     pendientes y se registra la auditoría `cuenta.correo_cambiado`, sin direcciones.
- **Límite**: los fallos de contraseña cuentan en `area:password:<cuenta_id>` (R12).

## R11. Cambio de contraseña

- **Decisión**: `POST /api/area/yo/password`, con `actual` y `nueva`.
  - **Comprobación**: verifica la actual, con límite.
  - **Política**: P20.
  - **Sesiones**: revoca **las demás**, no la actual (ficha §5).
  - **Registro**: auditoría `cuenta.password_cambiada` y aviso `password_cambiada`.
  - **Permisos**: exige una cuenta verificada. Quien no ha verificado puede recuperar la
    contraseña con el enlace.

## R12. Baja inmediata (P21)

- **Decisión**: `POST /api/area/yo/baja`, con `password` y un `motivo` opcional de hasta 500
  caracteres. Se permite sin verificar. En una transacción:
  - **Cuenta**: `estado='baja'`; `nombre=''`, `apellidos=''`; teléfono y tallas nulos;
    consentimientos desactivados con fecha.
  - **Correo**: `baja-<id>-<hex16>@baja.invalid`, único y en minúsculas. El dominio `.invalid`
    está reservado y no puede recibir correo (RFC 2606).
  - **Contraseña**: `hash_password='!'`, que nunca verifica, así que `verificar_password`
    devuelve `False`.
  - **Sesiones y tokens**: se revocan todas las sesiones y se borran todos los tokens.
  - **Cola**: los correos pendientes o en envío de la cuenta pasan a `cancelado`. En **todas**
    sus filas `destinatario` toma el valor anonimizado y `datos = {}` (FR-026).
  - **Auditoría**: `cuenta.baja`, con actor la propia cuenta y el motivo, sin datos personales.
  - **Respuesta**: borra las cookies.
- **Límite**: los intentos con una contraseña incorrecta cuentan en `area:password:<cuenta_id>`
  (8 en 15 min), igual que en el cambio de correo y de contraseña.
- **Nuevo registro**: tras la baja, el correo original queda libre y puede registrarse de nuevo
  como una cuenta independiente.
- **Implementación (US9, 2026-12-20)**:
  - **Servicio**: `dar_de_baja` en `services/cuentas.py` y la ruta en `api/area_cuenta.py`. Pide
    escritura de corredor (Origin, sesión y CSRF), pero no verificación. Pasa por el mismo límite
    `area:password:<id>` y la misma respuesta de contraseña incorrecta que el cambio de correo.
  - **Hallazgo**: `correo.cancelar_de_cuenta` solo vaciaba `datos` en las filas que cancelaba. Un
    correo ya `enviado`, que el `worker` aún no hubiera vaciado, conservaba el nombre y el enlace.
    Ahora sustituye `destinatario` y vacía `datos` en todas las filas de la cuenta, como pedía esta
    decisión. Lo cubre `test_area_perfil.py`, que además busca en la base cualquier dato personal
    restante.
  - **Pantalla**: «Darse de baja» es la última sección del perfil y también se ve sin verificar.
    El diálogo es `Dialogo.tsx`, como en el panel. Si todo va bien, la pista local pasa a «sin
    sesión» antes de volver a `/`, para que la cabecera no muestre «Mi área» ni un instante.

## R13. Cola de correo y `worker`

- **Decisión**: tabla `correos` y `services/correo.py`.
  - **`encolar(db, plantilla, destinatario, datos, cuenta_id=None, clave_unica=None)`**: añade la
    fila **sin confirmar** la transacción, que es la del negocio. Valida que la plantilla exista.
  - **`procesar_lote(db, transporte, limite=20)`**:
    1. **Reclama** en una transacción corta con
       `UPDATE correos SET estado='enviando', reclamado_hasta=ahora+5 min,
       intentos=intentos+1 WHERE id IN (SELECT id … WHERE (estado='pendiente' AND
       disponible_en<=ahora) OR (estado='enviando' AND reclamado_hasta<ahora) ORDER BY id
       LIMIT n FOR UPDATE SKIP LOCKED) RETURNING …`, y confirma.
    2. **Envía** cada fila y confirma una a una.
       - **Éxito**: `enviado`, `enviado_en`, `datos = {}` y sin `reclamado_hasta`.
       - **Error temporal**: vuelve a `pendiente`, con `disponible_en = ahora + espera`. Las
         esperas son de 1, 5, 15 y 60 minutos y después 4 h.
       - **Al llegar a 6 intentos, o con un error permanente** (destinatario rechazado):
         `fallido`, con `datos = {}` y `ultimo_error` recortado.
  - **Garantía**: es «al menos una vez». Si el proceso muere entre el envío SMTP y el `commit`,
    ese correo puede repetirse cuando venza el plazo de posesión. Es el único caso y se acepta.
    Con el `worker` parado antes de reclamar, el correo sale exactamente una vez (SC-006).
  - **`procesos`**: fila `correos`, con `ultimo_intento_en` en cada vuelta, `ultimo_exito_en`
    en cada vuelta sin errores de transporte y `ultimo_error`. En `detalle` van
    `ultimo_envio_en`, `enviados` y `fallidos`.
  - **Orden de la CLI**: `python -m app.cli procesar-correos [--continuo] [--intervalo 5]`.
    Sin `--continuo` procesa un lote y sale. Con `--continuo` repite y se cierra de forma
    ordenada con SIGTERM o SIGINT, al acabar el correo en curso.
  - **Correo de prueba**: `python -m app.cli correo-prueba <destinatario> [--ya]` lo encola y,
    con `--ya`, procesa un lote al momento.
  - **Implementación (US10, 2026-12-21)**:
    - **`correo-prueba`**: valida la dirección como el alta (código 2 si no vale) y la encola con
      la plantilla `prueba`. Con `--ya` procesa la cola y lee la fila: «Correo de prueba
      enviado.», «El servicio worker lo está enviando.» (otro proceso la tomó antes; `SKIP
      LOCKED`), o el motivo con código 1 (fallido, reintento programado o transporte
      desactivado). Como `procesar-correos`, la salida no repite la dirección. `encolar` devuelve
      ahora el id de la fila.
    - **Cierre ordenado**: el bucle continuo devuelve al salir los manejadores de SIGTERM y SIGINT
      que había, para no dejar el proceso sin Ctrl+C. La prueba envía SIGTERM de verdad a mitad
      de un lote: el lote termina y ninguna fila se queda en `enviando`.
    - **Hallazgo**: un fallo inesperado del transporte (una excepción que no es `ErrorTemporal`)
      guardaba su texto en `ultimo_error`, que podría llevar la dirección o el contenido. Ahora
      solo los errores de los transportes propios, que ya llegan limpios, conservan su texto; de
      los demás se guarda el tipo (FR-051).
    - **`deploy.sh`**: el paso 1 rechaza un `AREA_ACTIVA` que no sea `si` o `no` y, con `si`, las
      variables que la validación de la configuración exige. Así no hace falta esperar a que la
      API no arranque y el despliegue vuelva atrás. El paso 9 comprueba una vuelta del `worker`
      en `procesos` durante el último minuto, y que el área responda 404 (apagada) o 200
      (encendida). Hallazgo de shellcheck 0.12 (SC2337, línea anterior a esta feature): con
      `pipefail`, el `grep -q` en una tubería podía saltarse la comprobación de valores sin
      rellenar en el `.env`; ahora lee de una sustitución de proceso.
    - **Verificación en Compose**: `frontend/scripts/verificar-area-worker.mjs`. La caída del
      servidor de correo se simula con `pause` de Mailpit y no con `stop`, porque Mailpit no
      tiene volumen y `stop` vaciaría el buzón entero. Para el `worker` el efecto es el mismo: el
      servidor no saluda, `SMTPServerDisconnected`, y reintento al minuto.
- **Razón**: BASE_COMUN §7 (`FOR UPDATE SKIP LOCKED`, plazo de posesión, espera creciente,
  último éxito en `procesos`) y la constitución VII: nada que deba sobrevivir a un reinicio
  depende de la memoria del proceso.
- **Alternativas descartadas**:
  - `BackgroundTasks`: no sobrevive a un reinicio (BASE_COMUN §7).
  - `LISTEN/NOTIFY`: rebajaría la latencia, pero añade complejidad. Consultar cada 5 s cumple
    SC-001.

## R14. Transporte de correo

- **Decisión**: el paquete `app/correo/`.
  - **`transporte.py`**: un protocolo `Transporte.enviar(mensaje: EmailMessage)` con tres
    implementaciones:
    - `TransporteSmtp`: `smtplib` con `SMTP_SEGURIDAD` igual a `starttls`, `ssl` o `ninguna`,
      tiempo máximo de 20 s y usuario y contraseña opcionales. Un código 5xx es un error
      permanente y cualquier otro fallo, temporal; el texto lleva solo el tipo y el código.
      Que el servidor rechace las credenciales (535) es temporal desde el 2026-12-23 (P33): el
      correo es bueno y sale al corregirlas;
    - `TransporteMemoria`: lista en memoria, para las pruebas;
    - `TransporteNinguno`: no reclama nada, deja las filas pendientes y anota en `procesos`
      «Transporte de correo desactivado (CORREO_TRANSPORTE=ninguno).».
  - **Mailpit**: no necesita un adaptador propio; en desarrollo es SMTP a `mailpit:1025` sin
    cifrado (ficha §2, «adaptadores SMTP, Mailpit y memoria»).
  - **Mensajes**: `multipart/alternative`, con texto y HTML, `From` igual a `CORREO_REMITENTE` y
    la cabecera `Auto-Submitted: auto-generated`.
- **Remitente de desarrollo**: `Trail Peñasagra (desarrollo) <no-responder@example.test>`. Es
  un dominio reservado y no inventa el remitente real, que está pendiente de la asociación.

## R15. Plantillas

- **Decisión**: `app/correo/plantillas.py` es un registro `{nombre: función(datos) → (asunto,
  texto, html)}`. Las plantillas son:
  - `verificar_correo`, `ya_tienes_cuenta`, `restablecer`, `cambiar_correo`,
    `aviso_cambio_correo`, `password_cambiada` y `prueba`.

  Su formato:
  - **Valores**: se escapan en el HTML con `html.escape`.
  - **Estilos**: en línea, como exige el correo. No hay imágenes ni recursos externos.
  - **Identidad**: «Trail Peñasagra · Corremos por Adriana» y la dirección del área.
  - **Fechas**: la de caducidad, en Europe/Madrid y en español («22 de diciembre de 2026 a las
    10:30»).

  Las features posteriores añaden sus plantillas al mismo registro.
- **Cuándo se calcula el enlace**: el enlace absoluto se forma al encolar, con
  `Settings.origen_publico`, y se guarda en `datos`, que se vacía tras el envío (R13).

## R16. Auditoría

- **Decisión**: el servicio `services/auditoria.py`:
  - **Firma**: `registrar(db, actor, accion, entidad, entidad_id, motivo=None, datos=None)`, en
    la misma transacción.
  - **Actor**: `Actor(tipo, id)` con tipo `administrador`, `cuenta` o `sistema`. Hay atajos para
    cada uno.
  - **Acciones de la 013**:
    - `cuenta.suspendida`, `cuenta.reactivada` y `cuenta.verificacion_reenviada`, por la
      administración;
    - `cuenta.password_restablecida`, `cuenta.password_cambiada`, `cuenta.correo_cambiado` y
      `cuenta.baja`, por la propia cuenta.
  - **Datos**: mínimos. Nunca guarda correos, contraseñas ni tokens.
  - **Persistencia**: la tabla no se edita desde la API, solo se añade.

## R17. API del panel

- **Decisión**: `api/admin_area_cuentas.py`, bajo `/api/admin/area`. Las lecturas usan
  `requiere_admin`; las escrituras, `requiere_escritura`.
- **Listas**:
  - **Paginación**: `limite` (de 1 a 100, por defecto 25) y `desplazamiento`, con `total`.
  - **Orden**: `creado_en DESC, id DESC`.
  - **Búsqueda (`q`)**: hasta 100 caracteres, en minúsculas, con `ILIKE` sobre
    `lower(nombre || ' ' || apellidos || ' ' || correo)`. Usa un índice GIN `pg_trgm`, una
    extensión de confianza en PostgreSQL 13 y siguientes que el dueño de la base puede crear.
  - **Filtros**: `estado` y `verificada`.
- **Acciones sobre una cuenta**:
  - **Suspender y reactivar**: exigen `motivo` (de 3 a 500 caracteres) y `version`. Una versión
    vieja → 409. Suspender una cuenta ya suspendida, reactivar una activa o tocar una baja → 409
    con su mensaje. Suspender revoca las sesiones.
  - **Reenviar la verificación**: solo para una cuenta activa sin verificar; si no, 409.
- **Resumen** (`GET /resumen`): cuentas por estado y verificadas, correos pendientes y
  fallidos y el estado del `worker` en `procesos`. La 014 y las siguientes lo amplían.
- **Auditoría** (`GET /auditoria`): filtros `entidad`, `entidad_id`, `actor_tipo` y `desde` y
  `hasta` (fechas `YYYY-MM-DD` en hora peninsular, ambas incluidas).

## R18. Frontend del área

- **Decisión**: `frontend/src/area/`, cargado con `React.lazy(() => import('@/area/Area'))`
  desde el `case 'area-penasagra'` de `Site.tsx`, dentro de la cabecera y el pie reales. La web
  pública no crece: Vite separa el área en su propio fragmento, con su CSS (`styles/area.css`).
- **Despacho y sesión**:
  - `Area.tsx` despacha por el segundo segmento de la ruta;
  - `lib/sesion.ts` pide `GET /api/area/sesion` en cada entrada directa;
  - `lib/destino.ts` acepta solo `^/area-penasagra(/[a-z0-9-]+)*$` y rechaza `//`, `\`,
    esquemas, `..`, consultas y fragmentos.
- **Cliente** (`lib/api.ts`): usa `apiFetch(url, init, 'penasagra_socio_csrf')` y convierte las
  respuestas en un resultado con tipo (`ok`, `error`, `sin_sesion`, `denegado`, `conflicto`,
  `limite` y `red`).
- **Estados**: cada pantalla resuelve los cinco (BASE_COMUN §8).
  - **Sesión caducada**: muestra «Tu sesión ha caducado» y enlaza a
    `/area-penasagra/acceso?destino=<ruta actual>`.
  - **Acceso denegado**: la cuenta sin verificar ve el aviso con «Reenviar» y «Usar otro
    correo».
- **Componentes**: el formulario con sus errores por campo (`aria-invalid`,
  `aria-describedby`), la contraseña con «Mostrar/Ocultar», el diálogo de confirmación con el
  foco atrapado, Esc y la devolución del foco, y la navegación de los cinco destinos.
- **Sin efectos en vitest**: Vitest corre sin jsdom, así que la lógica va en funciones puras
  (BASE_COMUN §11).
- **Estilos**: las clases existentes (`.container`, `.page-head`, `.button`, `.pill`,
  `.empty-state`, `.success-message`, `.error-message`) y `area.css` para lo nuevo, con las
  variables de `globals.css`. El botón principal es el de la web (P4).
- **Textos**: sacados de la especificación funcional («El Área Peñasagra permitirá…») y de
  BASE_COMUN §2 (lo que habilita la cuota). Sin precios.

## R19. Botón de la cabecera (P18)

- **Decisión**: el componente `AccesoArea`, dentro del `Header` de `Site.tsx`.
- **Estado**: un hook lee `localStorage['penasagra_area']` (solo `{activa, autenticada}`, sin
  datos personales) para pintar el estado conocido al instante, porque cada enlace recarga la
  página. Después lo confirma con `GET /api/area/sesion`: 404 → apagada; 200 → activa y
  `autenticada`.
- **Dos elementos**:
  - `a.nav-area`, entre `<nav>` y `.nav-cta`: visible por encima de 1000 px;
  - `a.nav-area-movil`, al final de `<nav>`: visible solo hasta 1000 px, en el desplegable.
- **Texto**: «Área Peñasagra» sin sesión y «Mi área» con sesión.
- **Medida previa** (2026-12-20, `/carreras`): hueco entre el logotipo y el primer enlace.

  | Ancho | 1001 | 1024 | 1100 | 1200 | 1201 | 1440 |
  |---|---|---|---|---|---|---|
  | Hueco (px) | 101 | 124 | 200 | 300 | 163 | 354 |

  Con el hueco mínimo actual (20 px hasta 1200 y 32 px por encima), el texto completo no cabe
  en todos los anchos. Por eso hay una **forma compacta**:
  - **Contenido**: el icono `CircleUserRound`.
  - **Nombre accesible**: `aria-label` con el texto completo y `title`.
  - **Medidas**: la misma altura que `.nav-cta`.
  - **Cuándo se usa**: en los anchos en los que el texto completo dejaría entre el logotipo y el
    primer enlace menos espacio que el hueco mínimo actual. Los umbrales exactos se fijan
    midiendo en la implementación (A-010).
  - **Medida en la implementación** (2026-12-20, `/carreras` y `/`): el botón mide 141,4 px con
    «Área Peñasagra», 83,3 px con «Mi área» y 46 px compacto, con la altura de «INSCRIPCIONES»
    (47,1 px). El texto largo cabe desde 1082 px (hueco 20) y desde 1244 px (hueco 32). Los
    umbrales usan el rótulo largo para los dos estados y dejan al menos 8 px de margen:

    | Tramo | 1001–1089 | 1090–1200 | 1201–1251 | 1252 en adelante |
    |---|---|---|---|---|
    | Forma | compacta | texto | compacta | texto |
    | Hueco que queda (px) | 34,6–122,6 | 28,2–138,2 | 85,3–135,3 | 40,9 o más |
- **Efecto en la cabecera**:
  - `.nav-cta` no se mueve, porque `nav` tiene `margin-left:auto` y el botón nuevo va antes de
    `.nav-cta`;
  - los enlaces de `<nav>` se desplazan a la izquierda lo que ocupa el botón;
  - la barra de 1000 px o menos no cambia.
- **Estilos**: `styles/ajustes.css` **A-010**, con su referencia a P18. `globals.css` no se toca.
- **Verificación**: `verificar-logo.mjs` gana medidas de `.nav-area`, con un modo para el área
  encendida:
  - **Comparación**: el logotipo, `.nav-cta` y `.menu-toggle` tienen 0 px de diferencia con la
    referencia previa; nada se solapa; el hueco mínimo se respeta; y no hay desbordamiento entre
    320 y 1440 px.
  - **Área apagada**: la comparación completa da 0 px.

## R20. Panel

- **Decisión**:
  - **Despacho**: `Admin.tsx` lee `section === 'area-penasagra'` y delega en
    `components/admin/area/AreaAdmin.tsx` (con `React.lazy`). `AreaAdmin` lee el resto de la ruta
    (`/admin/area-penasagra/<sección>/<id>`).
  - **Barra lateral**: un segundo bloque con el rótulo «ÁREA PEÑASAGRA» y tres entradas: Resumen
    (`/admin/area-penasagra`), Cuentas y Auditoría. Se muestra si `/api/session` devuelve
    `area: true`, o siempre en la vista de demostración.
  - **Datos**: las vistas no usan `SiteData` ni `guardarCambios`. Piden sus datos paginados con
    su propio cliente (`components/admin/area/lib/api.ts`) y usan las clases del panel
    (`admin-card`, `admin-table`, `status-pill`, `confirm-modal`).
  - **Vista de demostración**: con `previewOnly`, las vistas del área muestran un aviso y no
    llaman a la API (BASE_COMUN §11).
- **Comprobación**: `verificar-panel-aa.mjs` recoge `.admin-sidebar nav a`, así que revisa las
  rutas nuevas sin cambios.
- **Implementación (US8, 2026-12-20)**:
  - **Vistas**: `Resumen.tsx`, `Cuentas.tsx`, `FichaCuenta.tsx` y `Auditoria.tsx`, con su parte
    de presentación separada de la que pide datos (vitest pinta el marcado sin red). `comun.tsx`
    lleva la carga con sus estados (una respuesta 401 devuelve el panel al acceso y una respuesta
    tardía se descarta) y la paginación. Los filtros se pueden enlazar por la dirección
    (`?estado=suspendida`, `?entidad=cuenta&entidad_id=7`): así enlazan el resumen y la ficha.
  - **Acciones**: el diálogo es `area/componentes/Dialogo.tsx` (foco atrapado, Esc y vuelta del
    foco). Tras una acción, el botón que lo abrió puede desaparecer, así que el foco pasa al
    aviso. Un 409 se anuncia con «Recargar la ficha» y no pisa nada.
  - **Estilos**: las vistas importan `styles/area.css` (todo con prefijo `area-`), que gana su
    bloque «US8 · Panel». El rótulo del grupo necesita separarse del último enlace del grupo
    principal: **A-011** en `ajustes.css`.
  - **Barra lateral**: el texto visible de las entradas es «Resumen», «Cuentas» y «Auditoría»
    (`menu` en `secciones.ts`); el `nav` lleva `aria-label="Área Peñasagra"`. Con el área
    encendida, la barra lateral pasa de 7 a 8 ventanas con desplazamiento: a 1440×900 ya no cabe
    entera. Todo sigue alcanzable con el teclado y con la rueda (A-008), y las once opciones
    anteriores no se mueven. Con el área apagada, la barra lateral es la de antes.
  - **Hallazgo de axe** (`scrollable-region-focusable` a 360 px): una tabla que se desplaza en
    horizontal sin nada enfocable dentro no se puede recorrer con el teclado. La tabla de
    auditoría es una región enfocable con nombre, y la lista vacía ya no pinta la tabla.
- **Cuentas dadas de baja en el panel (US9)**: tras la baja, la cuenta no tiene nombre, y el
  enlace de la lista y el título de la ficha quedarían vacíos. `nombreCuenta` (`lib/formato.ts`)
  muestra entonces «Cuenta n.º <id>», un nombre que no identifica a la persona.

## R21. Caddy

- **Decisión**: en el bloque `handle` principal, antes de `@plantilla`:
  - **Área apagada**: `@area_apagada` (`/area-penasagra*` y `AREA_ACTIVA != si`) → `error 404`.
  - **Rutas admitidas** (`@area`): `/area-penasagra`, `/area-penasagra/`, `/acceso`,
    `/registro`, `/verificacion`, `/recuperar` y `/perfil`. Llevan la cabecera
    `Referrer-Policy "no-referrer"` y se reescriben a `/area-penasagra/index.html`.
  - **Rutas desconocidas**: `@area_desconocida` (`/area-penasagra/*` salvo
    `/area-penasagra/index.html`) → `error 404`.
  - **Plantilla**: `@plantilla` excluye `/area-penasagra/*`, para que una ruta del área
    desconocida no pase por la plantilla.

  `/area-penasagra/index.html` lo genera el plugin existente al añadir `/area-penasagra` a
  `RUTAS_NOINDEX`: es `noindex` y no lleva datos. `robots.txt` añade
  `Disallow: /area-penasagra`. `tests/metadatos.test.ts` no cambia: sigue con 11 rutas públicas.
  Las features siguientes amplían la lista de `@area` y `verificar-rutas.mjs`.
- **Comprobación**: el orden de las directivas de Caddy (`header`, `rewrite` y después `error`)
  se comprueba con `curl -I` en local.
- **Hallazgos del pulido (T103–T104, 2026-12-21)**:
  - **El HTML del área pedido directamente**: `/area-penasagra/index.html` respondía 200 con
    «no encontrada», y el contrato pide 404 para cualquier otra ruta. La excepción de
    `@area_desconocida` es necesaria porque `rewrite` corre antes que `error`. `@area_interna`
    compara la ruta original (`{http.request.orig_uri.path}`) y da 404 si se pidió ese archivo.
  - **Cabeceras en los errores**: el bloque `header` del sitio no se aplica en `handle_errors`,
    que escribe una respuesta nueva. Todos los 404 generados con `error` salían sin CSP, HSTS,
    `nosniff`, `X-Frame-Options` ni `Referrer-Policy`: los del área y, desde la 011, también
    `/pantallas` en producción. Ahora las cabeceras son el fragmento `(cabeceras_seguridad)`,
    importado en las dos rutas. Los errores bajo `/area-penasagra` llevan además `no-referrer`.
    `verificar-rutas.mjs` lo comprueba en cada ruta del área y `verificar-cierre.mjs` sigue con
    0 violaciones de CSP y la CSP propia de `/media`.
  - **`verificar-cierre.mjs`** (de la 011) volvía a crear `web` y, por dependencia, `api` solo
    con `compose.yaml`. Con `compose.dev.yaml` eso apagaba el área y dejaba la API sin el correo
    de Mailpit, y la comprobación de `/pantallas` se quedaba esperando mientras la API volvía a
    arrancar. Ahora cambia solo `web` (`--no-deps`) y lo restaura, también si falla, con los
    archivos de Compose de su etiqueta (`com.docker.compose.project.config_files`).

## R22. Compose y Mailpit

- **Decisión**:
  - **`compose.yaml`**:
    - un bloque común `x-area-env` (`AREA_ACTIVA`, `CORREO_*`, `SMTP_*`,
      `CONDICIONES_VERSION` y los límites), compartido por `api` y `worker`;
    - `web` recibe `AREA_ACTIVA`;
    - el servicio `worker` tiene la misma construcción que `api` (en caché), el comando
      `python -m app.cli procesar-correos --continuo`, `depends_on: db (healthy)`,
      `restart: unless-stopped` y ningún puerto.
  - **`compose.dev.yaml`**:
    - `mailpit` (`axllent/mailpit`, con versión fijada), con SMTP en la red interna y el buzón
      web en `127.0.0.1:8025`;
    - `CORREO_TRANSPORTE=smtp`, `SMTP_HOST=mailpit`, `SMTP_PORT=1025`,
      `SMTP_SEGURIDAD=ninguna` y `AREA_ACTIVA=${AREA_ACTIVA:-si}`.
  - **`compose.produccion.yaml`**: pasa las variables sin valores por defecto que inventen
    nada. La exigencia condicionada la hace `Settings` (R3).
  - **`deploy.sh`**: ya ejecuta `dc up -d --remove-orphans`, que arranca el `worker`. Se revisan
    los mensajes y las comprobaciones de §6 para incluirlo, y se pasa shellcheck.

## R23. Límites

- **Decisión**: claves con prefijo y hash (BASE_COMUN §5). La clave del panel no se toca.

  | Clave | Qué cuenta | Máximo | Ventana | Variable |
  |---|---|---|---|---|
  | `area:acceso:<ip>` | fallos de acceso | 8 | 15 min | `AREA_ACCESO_MAX_INTENTOS` |
  | `area:registro:<ip>` | todos los intentos | 10 | 60 min | `AREA_REGISTRO_MAX` |
  | `area:envios:<correo>` | reenvío, recuperación y cambio de correo | 5 | 60 min | `AREA_ENVIOS_MAX` |
  | `area:envios-ip:<ip>` | reenvío, recuperación y cambio de correo | 20 | 60 min | — |
  | `area:verificar:<ip>` | tokens no válidos | 30 | 15 min | — |
  | `area:password:<cuenta_id>` | contraseñas incorrectas en `/yo/*` | 8 | 15 min | — |

  Al superarlo: 429 «Demasiados intentos. Espera unos minutos antes de volver a intentarlo.»,
  con `Retry-After`.
- **Limpieza compartida** (hallada en la implementación): el acceso correcto al panel limpia
  `limites_login` con su ventana de 15 minutos, lo que borraba antes de tiempo los contadores del
  área de 60 minutos. `api/sesion.py` limpia ahora con `max(ventana, 60 min)`; la clave del panel
  sigue caducando a los 15 minutos en `segundos_de_bloqueo`, así que su límite no cambia
  (`test_area_registro.py`).
- **Cambio de correo** (hallado en la implementación, US6): `POST /yo/correo` también envía a
  una dirección que elige quien llama, así que cuenta en `envios:<correo nuevo>` y en
  `envios-ip`, tanto si la dirección está libre como si no (FR-023). Solo cuentan las
  peticiones que prosperan: un error de formato o de contraseña deshace el registro, y los de
  contraseña cuentan, en su lugar, en `area:password:<cuenta_id>`.
- **Desbloqueo en local**: las claves son huellas, así que no se puede filtrar por prefijo.
  `docker compose exec db psql -U trail -c 'DELETE FROM limites_login'` vacía también las del
  panel (`docs/desarrollo.md`).

## R24. Validación y errores

- **Decisión**: en `main.py`, `ETIQUETAS_POR_RUTA` gana `/api/area/` y `/api/admin/area/`. Sus
  etiquetas son: `nombre`, `apellidos`, `correo`, `password` → «contraseña», `actual` →
  «contraseña actual», `nueva` → «contraseña nueva», `correo_nuevo`, `telefono`,
  `talla_camiseta`, `talla_sudadera`, `acepta_condiciones` → «aceptación de las condiciones»,
  `acepta_comunicaciones`, `visible_en_listados`, `motivo`, `token` → «enlace» y `version`.

  La validación responde **400** (no 422). Las reglas de negocio (contraseña, teléfono) dan 400
  con el mensaje propio del servicio.
- **Esquemas Pydantic**: en `schemas/area_cuenta.py`, uno para el corredor (`CuentaYo`) y otro
  para el panel (`CuentaPanel`, `CuentaPanelFicha`). Nunca devuelven `hash_password` ni tokens.

## R25. Pruebas y verificación

- **Decisión**:
  - **Backend**: pytest contra PostgreSQL real.
    - *Fixtures* nuevas en `conftest.py`: `crear_cuenta(url, …)`, `entrar_cuenta(cliente, …)`,
      `csrf_cuenta(cliente)` y `escribir_cuenta(...)`, con el transporte en memoria.
    - La concurrencia se prueba con dos conexiones: `SKIP LOCKED`, registro duplicado y 409.
  - **Frontend**: vitest con funciones puras y `renderToStaticMarkup`.
  - **Navegador**: Playwright detrás de Caddy. Los enlaces se leen de la API de Mailpit
    (`http://127.0.0.1:8025/api/v1/…`).
  - **Limpieza**: `verificar-area-cuentas.mjs` usa direcciones `@example.test` y al terminar
    borra, por `docker compose exec db psql`:
    - las cuentas, en cascada con sus sesiones y tokens;
    - sus correos y su auditoría;
    - las claves de `limites_login` creadas durante la prueba (se compara con la instantánea
      previa);
    - los mensajes de Mailpit.
- **Cuenta temporal del panel**: `verificacion013`, con la contraseña en el *scratchpad* y no
  en el repositorio. Se retira al cerrar la feature.
