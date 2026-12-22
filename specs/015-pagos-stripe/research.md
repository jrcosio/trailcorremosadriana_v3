# Research: Feature 015 · Cuota anual con pago único en Stripe

Decisiones técnicas tomadas en el plan. Cada una cita su origen: la ficha
(`docs/socios/features/015-pagos-stripe.md`), la base común (`docs/socios/BASE_COMUN.md`), la
constitución, la spec (FR/SC) o una decisión del propietario (P25–P27). Se apoyan en lo que
dejaron la 013 (`specs/013-area-cuentas/research.md`) y la 014
(`specs/014-membresia-carnet/research.md`), que no se repite.

## R1. SDK oficial de Stripe, versión de API fijada y tiempos cortos

- **Decisión**:
  - dependencia `stripe>=17.2,<17.3`, añadida con `uv add` y fijada en `uv.lock`. Arrastra
    `requests` y `typing_extensions`, sin más;
  - un `StripeClient` por petición u orden, con:
    - `stripe_version="2026-12-16.endive"`, la versión de API del paquete 17.2.0
      (`stripe.api_version`), escrita como constante en `app/pagos/stripe.py`;
    - `http_client=stripe.RequestsClient(timeout=10)`: diez segundos como máximo por llamada,
      frente a los 80 por defecto;
    - `max_network_retries=2`: el SDK reintenta los fallos de red con la misma clave de
      idempotencia;
  - nunca la API global (`stripe.api_key`): la clave viaja solo dentro del cliente.
- **Revisión**: las dos versiones se confirman tras la validación en modo de pruebas (R24). Si la
  cuenta de pruebas exige otra versión de API, se cambia la constante y se anota aquí.
  - **Confirmadas** en la validación con Stripe en modo de pruebas (T102, 2026-12-22):
    - `stripe` 17.2.0 y la API `2026-12-16.endive`. Stripe la aceptó en todas las llamadas:
      cliente, sesión de Checkout, consulta con el recibo, caducidad y precio.
    - Un cambio: con esta API, Stripe ya no admite `payment_method_types` al crear la sesión y
      pide `allowed_payment_method_types` (R5, paso 3). Las pruebas con el doble no podían
      detectarlo.
    - Los avisos llegan con la versión del endpoint, no con la del cliente. La cuenta de pruebas
      tiene por defecto `2025-06-30.basil`, y `stripe listen --latest` los reenvía con
      `2026-12-16.endive`, como el endpoint de producción (`docs/operacion.md` §17). El recorrido
      pasó con las dos versiones.
    - Stripe CLI 1.57.0.
- **Razón**: ficha §9 («versión de paquete y de API fijadas tras la prueba en modo de pruebas»).
  Fijar la versión evita que un cambio de la cuenta de Stripe altere los objetos recibidos. Un
  tiempo corto impide que una caída de Stripe bloquee los hilos de la API.
- **Alternativa descartada**: llamadas HTTP propias con `httpx`. Reimplementaría la firma de los
  avisos, los reintentos y la idempotencia que el SDK ya resuelve.

## R2. La interfaz `Pasarela` y el doble de pruebas

- **Decisión**:
  - `app/pagos/pasarela.py` define un `Protocol` `Pasarela` y tipos propios, sin objetos de Stripe:
    - `SesionPago`: `id`, `url`, `estado` (`open`, `complete`, `expired`), `estado_cobro`
      (`paid`, `unpaid`, `no_payment_required`), `importe_centimos`, `moneda`, `cliente`,
      `referencia`, `metadatos`, `modo_real`, `payment_intent`, `expira_en`, `url_recibo`;
    - `PrecioPasarela`: `id`, `activo`, `tipo` (`one_time`, `recurring`), `moneda`,
      `importe_centimos`, `modo_real`;
    - `AvisoPasarela`: `id`, `tipo`, `modo_real`, `objeto` (`SesionPago` cuando es de Checkout).
  - Métodos: `crear_cliente(clave, metadatos)`, `crear_sesion(...)`, `obtener_sesion(id)`,
    `caducar_sesion(id)`, `obtener_precio(id)` y `verificar_aviso(cuerpo, firma)`.
  - Errores propios: `PasarelaNoDisponible` (sin configuración), `PasarelaCaida` (red, tiempo,
    5xx, límite de Stripe: transitorio), `OperacionRechazada` (Stripe rechaza la petición:
    definitivo), `SesionNoCaducable` (la sesión ya no está abierta), `PrecioInexistente` y
    `FirmaInvalida`.
  - `app/pagos/stripe.py` es la única implementación real y el único módulo que importa `stripe`.
    Traduce los errores del SDK a los propios y resume los mensajes sin secretos.
  - `app/pagos/__init__.py` expone `pasarela_de(ajustes)`, que devuelve la implementación real o
    lanza `PasarelaNoDisponible`, y la dependencia de FastAPI `obtener_pasarela(request)`, que sin
    configuración devuelve `None` para que cada ruta responda lo suyo (409 «indisponible» al
    iniciar, 503 en el aviso, el estado guardado en la consulta).
  - **El doble vive en `backend/tests/pasarela_simulada.py`**, fuera del paquete `app`: no se
    copia a la imagen de producción ni lo puede activar ninguna variable. Las pruebas lo inyectan
    con `app.dependency_overrides[obtener_pasarela]` y, en los servicios, como argumento.
  - Los servicios reciben la pasarela como argumento; nunca la construyen.
- **Avisos en las pruebas**: el doble no verifica firmas. Las pruebas firman el cuerpo con un
  ayudante (`t=…,v1=HMAC-SHA256(secreto, "t.cuerpo")`) y la ruta lo verifica con el SDK real, de
  modo que la verificación de firma también se prueba.
- **Razón**: ficha §2 y §9, FR-052 y ficha §10 («el doble no se puede activar fuera de las
  pruebas»). La 022 reutilizará la misma interfaz para `pedido_articulo` (BASE_COMUN §7).
- **Desviación de la ficha §9**: proponía `app/pagos/simulada.py`. Dentro de `app/` el doble
  viajaría en la imagen de producción; fuera de ella, FR-052 se cumple por construcción.
- **Alternativa descartada**: `stripe-mock` en Compose. Añade un servicio y una imagen, y no
  simula los avisos ni la caducidad.

## R3. Configuración: `PAGOS_ACTIVOS`, `STRIPE_SECRET_KEY` y `STRIPE_WEBHOOK_SECRET`

- **Decisión**: `Settings` gana:
  - `pagos_activos: Literal["si", "no"] = "no"`, como `AREA_ACTIVA`;
  - `stripe_secret_key: SecretStr = ""` y `stripe_webhook_secret: SecretStr = ""`. `SecretStr`
    hace que nunca se impriman en un `repr`, en una traza ni en un registro.

  Propiedades derivadas:

  | Propiedad | Valor |
  |---|---|
  | `pagos_configurados` | hay clave y secreto de avisos |
  | `pagos_disponibles` | área encendida, `PAGOS_ACTIVOS=si` y `pagos_configurados` |
  | `stripe_modo_real` | la clave empieza por `sk_live_` o `rk_live_` |
  | `estado_pagos` | `desactivados`, `sin_configurar`, `activos_pruebas` o `activos_reales` |

- **Producción**: el validador `_area_en_produccion` añade, con el área y los pagos encendidos:
  - `STRIPE_SECRET_KEY` que empiece por `sk_` o `rk_` (clave restringida recomendada en
    `docs/operacion.md`);
  - `STRIPE_WEBHOOK_SECRET` que empiece por `whsec_`.

  Sin ellas la API no arranca y el mensaje solo nombra las variables (FR-051).
- **Compose**: las tres variables van solo al servicio `api` en `compose.yaml` (vacías por
  defecto) y `compose.produccion.yaml`. El `worker` no las necesita. `compose.dev.yaml` no les da
  valor: el desarrollo funciona sin Stripe, con los pagos indisponibles.
- **Validación con Stripe en modo de pruebas**: el propietario escribe las tres variables en
  `.env.stripe-pruebas`, en la raíz, ignorado por Git y con permisos 600. Se carga con
  `--env-file .env.stripe-pruebas` además del `.env` habitual (R24). El archivo nunca se lee en el
  chat.
- **`deploy.sh`**: con `AREA=si`, pregunta si los pagos se activan. Si es que sí, exige las dos
  variables con su prefijo y recuerda dar de alta el webhook (`docs/operacion.md`).
- **Razón**: ficha §12, BASE_COMUN §9 y FR-047–FR-053.
- **Alternativa descartada**: cargar los identificadores de precio en variables. BASE_COMUN §9
  los coloca en `planes_socio`, comprobados al guardarlos (R14).

## R4. Migración `0013_pagos`

- **Decisión**: migración aditiva sobre `0012_membresia`:
  - tres tablas nuevas: `pagos`, `eventos_stripe` e `incidencias_pago`;
  - `cuentas.stripe_customer_id`, única y anulable;
  - la clave ajena `anualidades.pago_id → pagos.id` (`RESTRICT`). La columna, su unicidad y la
    CHECK `origen_coherente` ya existen desde la 0012.

  El detalle está en [data-model.md](data-model.md). El `downgrade` es completo: quita la clave
  ajena, la columna y las tablas. No hay datos que transformar.
- **Restricciones de negocio en la base**:
  - unicidad de `stripe_checkout_id`, `stripe_payment_intent_id`, `stripe_invoice_id` y
    `clave_idempotencia`;
  - índice único parcial `uq_pagos_cuota_abierta` sobre `cuenta_id`, con
    `estado IN ('pendiente','procesando') AND finalidad IN ('cuota_alta','cuota_renovacion')`:
    como mucho un pago de cuota abierto por cuenta (FR-006, FR-007);
  - CHECK de estado, finalidad, renovación, moneda e importes; `pagado_en` obligatoria en
    `pagado`;
  - `eventos_stripe.stripe_event_id` único;
  - índice único parcial de una incidencia abierta por `(pago_id, tipo)`.
- **Razón**: ficha §6, BASE_COMUN §3 y §6, FR-019 y FR-026. La base es la última garantía contra
  duplicados aunque la lógica falle.

## R5. Iniciar el pago: dos transacciones con Stripe en medio

- **Decisión**: `services/pagos.py:iniciar(db, cuenta_id, plan, renovacion, pasarela, ajustes,
  ahora)`:

  1. **Transacción A** (`SELECT … FOR UPDATE` de la cuenta, BASE_COMUN §6):
     - comprueba FR-004–FR-006 en este orden: pagos disponibles, cuenta activa, membresía no
       suspendida, plan contratable, sin anualidad futura, sin pago abierto;
     - si hay un pago de cuota `pendiente` **con** sesión de Stripe → 409 «Tienes un pago sin
       terminar…» (US6.5);
     - si hay uno `pendiente` **sin** sesión (Stripe falló al crearla):
       - con menos de 23 horas y el mismo plan, se **reutiliza** (misma clave de idempotencia,
         FR-011);
       - con otro plan, pasa a `cancelado` («Sustituido antes de abrir el pago en Stripe»);
       - con 23 horas o más, pasa a `fallido`. Stripe olvida las claves de idempotencia a las 24
         horas;
     - si no se reutiliza, inserta el pago `pendiente`:
       - el importe del plan, `EUR` y el `plan_id`;
       - la finalidad (`cuota_alta` si la cuenta no tiene fila en `socios`, `cuota_renovacion` si
         la tiene, FR-010);
       - `renovacion='manual'`, el modo de Stripe configurado y el precio usado;
       - `clave_idempotencia = "pago-" + uuid4().hex`, generada al insertar y guardada: es
         estable para ese pago en todos sus reintentos;
     - registra `pago.iniciado` en la auditoría (actor cuenta) y hace `commit` (FR-008).
  2. **Cliente de Stripe**: si la cuenta no tiene `stripe_customer_id`, llama a
     `crear_cliente(clave="cuenta-<id>-cliente", metadatos={"cuenta_id": id})`, sin correo ni
     nombre. Lo guarda con `UPDATE … WHERE stripe_customer_id IS NULL`.
  3. **`crear_sesion`**, fuera de toda transacción, con:
     - `mode="payment"`, `allowed_payment_method_types=["card"]` (P25) y `locale="es"`. La
       validación en modo de pruebas (T102) mostró que, con la API fijada en R1, Stripe ya no
       admite `payment_method_types` al crear la sesión y pide este parámetro;
     - `line_items=[{price, quantity: 1}]` y `customer`;
     - `client_reference_id=str(pago_id)`;
     - `metadata={"pago_id", "cuenta_id", "finalidad", "plan"}`, repetidos en
       `payment_intent_data.metadata`;
     - `success_url=<origen>/area-penasagra/pagos/resultado?pago=<id>`;
     - `cancel_url=…?pago=<id>&cancelado=1`;
     - la clave de idempotencia del pago.

     El código del plan se añade a los metadatos de FR-009 para poder comprobar el plan sin otra
     llamada (FR-016). No es un dato personal.
  4. **Transacción C**: bloquea el pago y, si sigue `pendiente` y sin sesión, guarda
     `stripe_checkout_id`, `checkout_url` y `checkout_expira_en`. Devuelve
     `{pago_id, checkout_url}` (FR-012).
- **Fallos de Stripe**:
  - `PasarelaCaida` en los pasos 2 o 3: 503 «No se ha podido iniciar el pago. Inténtalo de
    nuevo.». El pago queda `pendiente` sin sesión y el reintento lo reutiliza con la misma clave,
    así que Stripe devuelve la misma sesión si llegó a crearla (FR-011, US1.9);
  - `OperacionRechazada` (precio archivado, clave revocada): el pago pasa a `fallido`, con
    `motivo_fallo` resumido, y la respuesta es 503 con el mismo texto. El detalle queda en el
    registro de la API, sin secretos.
- **Concurrencia**: dos peticiones a la vez se ordenan por el bloqueo de la cuenta. La segunda
  reutiliza el pago sin sesión de la primera con la misma clave. Si Stripe responde a la segunda
  con un conflicto de idempotencia («petición en curso»), se trata como `PasarelaCaida` (Edge
  Cases). El índice único parcial impide un segundo pago abierto aunque la lógica fallase.
- **Límite**: `huella("area:pago:" + cuenta_id)`, 10 inicios por hora (BASE_COMUN §5). Lo
  aplica la ruta antes de la transacción A.
- **Correo en Stripe**: la página de Stripe pide el correo, porque el cliente no lo tiene. Se
  comprueba en la validación en modo de pruebas (R24).
- **Razón**: ficha §5 (creación del Checkout), FR-003–FR-012. Ninguna transacción queda abierta
  mientras se espera a Stripe.
- **Alternativa descartada**: crear la sesión dentro de la transacción. Mantendría bloqueada la
  cuenta durante una llamada de red, y un fallo dejaría una sesión cobrable sin pago local.

## R6. Recepción de avisos: `POST /api/stripe/webhook`

- **Decisión**: `app/api/stripe_webhook.py`, con un `APIRouter` propio:
  - dependencias del router: solo `area_activa` (404 con el área apagada, FR-057). Sin sesión,
    Origin ni CSRF (FR-014). Las demás rutas los conservan;
  - el manejador es `async def`, porque necesita `await request.body()` (el cuerpo en bruto). El
    resto se ejecuta con `run_in_threadpool` (BASE_COMUN §6);
  - sin clave o sin secreto de avisos: 503 `{"error": "Los pagos no están configurados."}`. Stripe
    repite el aviso, que se aplicará cuando se configure. `PAGOS_ACTIVOS=no` **no** lo apaga
    (FR-048);
  - `verificar_aviso(cuerpo, cabecera Stripe-Signature)` con tolerancia de 300 s; si falla, 400
    `{"error": "Firma no válida."}` sin ningún efecto (FR-014);
  - cuerpo máximo de 256 KiB, con 413 si se supera, antes de verificar.
- **Procesamiento** (`services/pagos.py:procesar_aviso`), en **una** transacción:
  1. `INSERT … ON CONFLICT (stripe_event_id) DO NOTHING` en `eventos_stripe` y `SELECT … FOR UPDATE`
     de la fila. Si ya está `procesado` o `ignorado`, se responde 200 sin hacer nada (FR-019).
     Diez avisos simultáneos esperan al primero y ven su resultado (SC-003).
  2. `intentos += 1`.
  3. **Entorno**: si `livemode` no coincide con `stripe_modo_real`, el aviso queda `ignorado` con
     la incidencia `entorno` (US8.3).
  4. Según el tipo:
     - `checkout.session.completed`: `aplicar_cobro` (R7);
     - `checkout.session.expired`: `marcar_caducado` (R10);
     - cualquier otro: `ignorado` (FR-021).
  5. Estado `procesado`, `procesado_en` y `pago_id`; `commit`; 200 `{"recibido": true}`
     (FR-022).
- **Errores**: ante cualquier excepción, `rollback`. Después, en una transacción nueva, el aviso
  queda en `error` con los intentos y `ultimo_error` (tipo de excepción y mensaje recortado a 300
  caracteres, sin el cuerpo), y la respuesta es 500 `{"error": "No se ha podido procesar el
  aviso."}`. Stripe lo repite y la repetición lo completa (US2.5, FR-018).
- **Qué se guarda del aviso**: identificador, tipo, objeto (`cs_…`), entorno, fechas, estado,
  intentos y error. Nunca el cuerpo, la firma ni datos del medio de pago (FR-015).
- **Caddy**: `/api/*` ya va a la API sin tocar el cuerpo ni las cabeceras. Se comprueba en la
  validación con `stripe listen` (R24). No hace falta ninguna regla nueva.
- **Razón**: ficha §5 (confirmación), §13 (en línea) y FR-013–FR-022.
- **Alternativa descartada**: encolar el aviso y procesarlo en el `worker`. Añade latencia a
  «Verificando el pago» y otro punto de fallo. La consulta del servidor (R10) ya cubre un aviso
  retrasado.

## R7. Aplicar un cobro, una sola vez

- **Decisión**: `aplicar_cobro(db, sesion: SesionPago, pasarela, ajustes, ahora) → Pago | None`.
  La llaman el aviso, la consulta del estado (R10), la anulación (R11) y la revisión (R12).
  - Localiza el pago por `metadatos.pago_id` (o `referencia`) y lo bloquea (`FOR UPDATE`). Si no
    existe, abre la incidencia `pago_desconocido` (sin pago ni cuenta, con el `cs_…`) y termina
    (Edge Cases).
  - Si ya tiene el cobro aplicado (`pagado`, `reembolsado_parcial` o `reembolsado`), no hace nada
    (FR-019). Si el `cs_…` o el `pi_…` difieren de los guardados, abre la incidencia `duplicado`.
  - Si la sesión no está `complete`/`paid`, no concede nada: con `unpaid` el pago pasa a
    `procesando` y espera (P25 lo hace improbable).
  - **Comprobaciones** (FR-016), con su tipo de incidencia:

    | Comprobación | Incidencia |
    |---|---|
    | `cs_…` igual al guardado; si no había (Stripe falló al responder), se adopta | `sesion` |
    | `metadatos.cuenta_id` = `pago.cuenta_id` y `cliente` = `cuentas.stripe_customer_id` | `titular` |
    | `importe_centimos` = `pago.importe_centimos` | `importe` |
    | `moneda` = `eur` | `moneda` |
    | `metadatos.plan` = código del plan del pago | `plan` |
    | `metadatos.finalidad` = `pago.finalidad` | `finalidad` |

  - **Se registra el dinero siempre**: el pago pasa a `pagado`, con `cobrado_centimos`,
    `pagado_en`, `stripe_payment_intent_id` y `stripe_checkout_id`. Si el pago estaba `cancelado`
    o `expirado`, se aplica igual y se abre `pago_cerrado` (FR-023).
  - **Se concede solo si todo coincide y la cuenta está activa**:
    - con alguna discrepancia → incidencias y sin anualidad (FR-017, US8.1–US8.2);
    - con la cuenta suspendida o de baja → incidencia `cuenta_no_activa` y sin anualidad
      (FR-024);
    - en otro caso, `conceder_anualidad(origen="stripe", plan=…, importe_centimos=cobrado,
      pago_id=pago.id, secreto=…, ahora)` dentro de un `SAVEPOINT`. Si lanza `Conflicto` (por
      ejemplo, un solape), se deshace solo el `SAVEPOINT` y se abre `concesion_fallida`: el
      dinero queda registrado y Stripe no repite sin fin un aviso que siempre fallaría.
    - La suspensión de la **membresía** no impide la concesión (Edge Cases): la anualidad se
      concede y la suspensión sigue.
  - Con la anualidad concedida:
    - `pago.socio_id` se rellena;
    - se encola el correo `cuota_alta` (si el socio se acaba de crear) o `cuota_renovacion`, con
      `clave_unica="pago-<id>-confirmacion"` (FR-025);
    - se registra `pago.confirmado` (actor sistema), con la anualidad o las incidencias.
- **«En revisión»**: no es un estado guardado. Es un pago `pagado` sin anualidad enlazada (ni
  siquiera revocada). Mientras tenga una incidencia abierta se muestra «Pagado · en revisión»; con
  todas resueltas, «Pagado · revisado por la asociación». Nunca se presenta como alta (FR-040).
  Ajuste de la implementación (US8): el campo `en_revision` de la API (área, lista y ficha del
  panel) sigue esa misma definición de data-model, así que vale `false` una vez revisado; antes
  valía `true` para todo cobro sin anualidad y el resultado seguía diciendo «lo está revisando»
  tras la revisión. Lo que impide presentar a la persona como socia es la falta de anualidad (el
  bloque `membresia` del resultado), no este valor. La lista del panel lo lleva también, para
  colorear la pastilla del estado.
- **Datos de la incidencia** (data-model `IncidenciaPago.datos`): lo esperado, lo recibido y la
  operación de Stripe (`sesion`) en todos los tipos que tienen pago, también en
  `cuenta_no_activa` y `concesion_fallida` (ajuste de US8); `concesion_fallida` lleva además el
  `motivo` de la 014.
- **Concurrencia**: el aviso, la consulta del navegador y la anulación pueden llegar a la vez. El
  bloqueo del pago los ordena; el segundo ve `pagado` y no hace nada. Las unicidades de
  `stripe_payment_intent_id` y `anualidades.pago_id` son la última garantía (FR-019).
  - **ajuste de convergencia (T105)**: el bloqueo relee la fila (`populate_existing`, función
    `_bloquear` de `services/pagos.py`). Las sesiones no caducan los objetos al confirmar, así que
    un pago ya cargado en la petición (la consulta, la anulación o la transacción C de R5)
    volvía del `FOR UPDATE` con su estado de antes: la consulta o la anulación reaplicaban un cobro
    que el aviso ya había aplicado (500 por `uq_anualidades_pago_id`), y una segunda pestaña podía
    guardar su sesión en un pago ya sustituido. `tests/test_pagos_concurrencia.py` provoca los
    tres cruces sin depender de los tiempos.
- **Razón**: ficha §5, FR-016–FR-026 y US8. Registrar el dinero aunque no se conceda nada hace
  que la contabilidad cuadre con Stripe y que la persona pueda volver a pagar (FR-040).

## R8. Fechas: siempre las de la 014 en el instante de la confirmación

- **Decisión**: `aplicar_cobro` no pasa `inicio_previsto` a `conceder_anualidad` (usa
  `SIN_COMPROBAR`). Las fechas se calculan al confirmarse: encadenadas a la última no revocada si
  aún no ha terminado, o desde la confirmación (US4, SC-005).
- El resumen previo (R15) muestra el inicio que tendría **ahora** (`inicio_siguiente` de la 014);
  si cambia antes de la confirmación, manda la regla (US4.4).
- **Razón**: FR-018 y la 014 (R2 y R3). `conceder_anualidad` ya es el único punto de alta.

## R9. Estado `pendiente` de la membresía

- **Decisión**: `membresia.estado()` devuelve `pendiente` cuando la cuenta **no tiene fila en
  `socios`** y tiene un pago de cuota abierto (`pendiente` o `procesando` con sesión de Stripe,
  data-model «Valores derivados»; FR-060). Una cuenta que
  ya fue socia conserva su estado (`activa` o `caducada`) mientras paga la renovación.
- **Solo en Python**: `estados_sql` y las expresiones `expr_*` de la 014 recorren `socios`, y una
  cuenta en `pendiente` no tiene fila en `socios`: no cambian. La ficha de la cuenta del panel ya
  usa `estado()` y muestra «Pendiente de pago» sin más cambios.
- **Razón**: BASE_COMUN §3 («Pendiente de pago») y la 014, que dejó el estado sin producir.

## R10. Consultar el estado y caducar

- **Decisión**:
  - `GET /api/area/yo/pagos/{id}` (`requiere_cuenta`): 404 si no es de la cuenta (FR-028). Si el
    pago está `pendiente` con sesión, el servidor **puede** consultar Stripe (FR-029):
    - `UPDATE pagos SET consultado_en = ahora WHERE id = … AND (consultado_en IS NULL OR
      consultado_en < ahora - 5 s) RETURNING id`. Solo si devuelve la fila se llama a
      `obtener_sesion`: como mucho una consulta a Stripe cada cinco segundos por pago, aunque
      haya varias pestañas;
    - `complete` → `aplicar_cobro`; `expired` → `marcar_caducado`; `open` → nada;
    - un fallo de Stripe no es un error de la consulta: se devuelve el estado guardado.
  - `marcar_caducado(db, sesion)`: bloquea el pago y, solo si sigue `pendiente`, lo pasa a
    `expirado` y registra `pago.caducado`. Nunca toca un pago cobrado (FR-020, US2.6).
- **Recibo**: tras aplicar el cobro, `obtener_sesion` con `expand=["payment_intent.latest_charge"]`
  da `latest_charge.receipt_url`. Se pide después del `commit` y sin bloquear la respuesta. Si
  falla, la consulta del estado lo vuelve a intentar, con el mismo límite de cinco segundos, hasta
  tenerlo (Edge Cases). Como esa petición vive en la memoria del proceso, la recuperación no
  depende de ella: `url_recibo` nulo en un pago cobrado es el estado persistente que
  `revisar-pagos` completa (R12; constitución VII).
- **Página de resultado**: consulta con esperas crecientes de 1, 2, 3, 5, 5, 8, 8, 10, 10 y 10 s
  (unos 62 s, FR-027), en una función pura (`esperasConsulta()`) probada con vitest. Se detiene al
  llegar a un estado final o al ocultarse la pestaña, y se reanuda al volver.
- **Razón**: FR-027–FR-029 y SC-002. El aviso suele llegar en uno o dos segundos; la consulta
  cubre un aviso retrasado sin depender de él.

## R11. Anular un pago abierto (P26)

- **Decisión**: `POST /api/area/yo/pagos/{id}/anular` (`requiere_escritura_cuenta`):
  1. Transacción corta: bloquea el pago y comprueba que es de la cuenta (404) y que sigue
     `pendiente` (409 «Este pago ya no está abierto.»). Sin sesión, pasa a `cancelado` y termina.
  2. Fuera de la transacción, `caducar_sesion(cs_…)`:
     - si Stripe lo confirma, en otra transacción el pago pasa a `cancelado` (texto «Anulado»),
       si sigue `pendiente`, y se registra `pago.anulado` (actor cuenta);
     - con `SesionNoCaducable`, `obtener_sesion`: si está cobrada, `aplicar_cobro` y la respuesta
       muestra el pago confirmado (US6.3); si está caducada, `marcar_caducado`;
     - con `PasarelaCaida` u `OperacionRechazada` (por ejemplo, una clave revocada), 503 «No se ha
       podido anular el pago. Inténtalo de nuevo.» y el pago sigue abierto (US6.4).
- **Continuar el pago**: el navegador usa la `checkout_url` guardada; no hay ruta nueva (FR-033).
- **Baja de la cuenta** (FR-037): la ruta de baja, **después** del `commit` de la baja, llama a
  `anular_por_baja(db, cuenta_id, pasarela)`, que repite los pasos sin la comprobación de
  propietario. Un fallo de Stripe se registra y no impide la baja. Si después llega el cobro, R7
  abre `cuenta_no_activa`.
- **Razón**: P26, FR-030–FR-037. Cerrar primero en Stripe evita marcar anulado un pago que la
  persona podría completar aún en otra pestaña.

## R12. Revisión de pendientes antiguos: `revisar-pagos`

- **Decisión**: orden de operador `python -m app.cli revisar-pagos [--horas 24]`:
  - recorre los pagos `pendiente` o `procesando` creados hace más de `--horas`;
  - con sesión: `obtener_sesion`, y según el estado `aplicar_cobro`, `marcar_caducado` o, si
    Stripe la mantiene abierta tras su `expires_at`, `caducar_sesion` y `marcar_caducado`;
  - sin sesión y con más de 23 horas: `fallido`;
  - además, los pagos cobrados en los últimos 30 días sin `url_recibo`: `obtener_sesion` con el
    cobro expandido y, si Stripe ya lo ofrece, se guarda (R10);
  - cada pago en su propia transacción. Un fallo de Stripe deja ese pago como estaba y sigue con
    el siguiente;
  - imprime un resumen sin datos personales (revisados, confirmados, caducados, sin cambios,
    errores) y deja el último resultado en `procesos` (`revisar-pagos`).
- **Idempotencia**: todas las transiciones parten del estado bloqueado. Lanzarla dos veces no
  cambia nada más (FR-036, US6.8).
- **Programación**: en la 015 es manual. La 017 la incluirá en la tarea programada (BASE_COMUN
  §7).
- **Razón**: ficha §2 y §13 («la caducidad del Checkout es la de Stripe, con revisión de
  pendientes antiguos»). Es la base de la conciliación de la 016.

## R13. Recibos

- **Decisión**: `pagos.url_recibo` guarda `latest_charge.receipt_url`, la página de recibo que
  aloja Stripe. «Ver recibo» la abre en una pestaña nueva con `rel="noopener noreferrer"`. Nunca
  se llama «factura» (FR-039).
- **Razón**: ficha §5 (recibos). Stripe no emite facturas en un pago único de Checkout sin
  activarlas; no se inventa un documento fiscal.

## R14. Planes: precio único editable y comprobado

- **Decisión**:
  - `services/planes.py`:
    - `PAGO_EN_LINEA` desaparece. `contratable(plan, ajustes) → (bool, motivo)` comprueba, por
      este orden:
      - importe (`IMPORTE_PENDIENTE`);
      - visibilidad y renovación manual («Esta modalidad no está disponible.»);
      - `pagos_disponibles` y `stripe_price_unico` («El alta en línea está temporalmente
        indisponible.»);
    - `EDITABLES` añade `stripe_price_unico`. `stripe_price_recurrente` sigue rechazado con 400
      hasta la 016.
  - `PATCH /api/admin/area/planes/{id}`:
    - el formato es `^price_[A-Za-z0-9]{1,90}$` o nulo; si no, 400 «referencia de precio
      único»;
    - si el cambio deja el plan con precio y cambia el precio o el importe, **antes** de la
      transacción `obtener_precio(id)` comprueba (FR-049):

      | Comprobación | Mensaje (409) |
      |---|---|
      | Existe | «No existe ese precio en Stripe.» |
      | Activo | «El precio está archivado en Stripe.» |
      | Pago único | «Es un precio recurrente: aquí va uno de pago único.» |
      | Euros | «El precio no está en euros.» |
      | Mismo entorno | «El precio es del modo de pruebas y los pagos están en modo real.» (o al revés) |
      | Importe del plan | «El precio cobra X € y el plan, Y €.» |
      | Plan con importe | «Fija antes el importe del plan.» |

    - sin credenciales: 409 «Sin la clave de Stripe no se puede comprobar el precio.»; con
      Stripe caído, 503; si Stripe rechaza la consulta (`OperacionRechazada`, por ejemplo una
      clave sin permiso de lectura de precios), 409 «Stripe ha rechazado la comprobación del
      precio. Revisa la clave.»;
    - después, la transacción de la 014 (bloqueo, `version`, 409 y auditoría `plan.actualizado`,
      con el precio en los datos);
    - quitar el precio (nulo) no consulta a Stripe y deja el plan no contratable.
- **Ajustes al implementar (US9)**:
  - **Orden**: primero el formato de todos los campos (400), después la versión (409, para no
    consultar a Stripe en balde), «Fija antes el importe del plan.» y la falta de clave, y solo
    entonces la consulta. La transacción de lectura se cierra (`commit`) antes de llamar a
    Stripe, como al iniciar un pago (R5).
  - **Precio sin importe fijo**: un precio escalonado o de importe libre no tiene `unit_amount`.
    Se rechaza con 409 «El precio no tiene un importe fijo.», antes de comparar importes.
  - **Stripe caído**: 503 con «No se ha podido comprobar el precio en Stripe. Inténtalo de
    nuevo.», sin guardar nada.
  - **Formato**: el identificador exacto, sin espacios alrededor; el editor recorta los espacios
    antes de enviarlo y avisa junto al campo de un formato no válido sin llamar a la API.
  - **Editor**: el 409 de versión sigue ofreciendo «Recargar el plan»; cualquier otro 409 del
    plan es el motivo del precio y se muestra tal cual. El editor lee
    `GET /pagos/configuracion` para decir «Pagos en línea: …»; si no la puede leer, no dice
    nada y funciona igual.
- **Pagos abiertos**: guardan el importe y el precio con que se iniciaron. Se cobran y se
  comprueban con ellos aunque el plan cambie (Edge Cases).
- **Razón**: FR-049, US9.6 y BASE_COMUN §9 («los Price viven en `planes_socio`»).

## R15. API del corredor

- **Decisión**: `app/api/area_pagos.py`, con el prefijo `/api/area` y la dependencia
  `area_activa`:

  | Ruta | Acceso | Uso |
  |---|---|---|
  | `GET /yo/membresia` | `requiere_cuenta` | Todo lo que necesita Mi membresía en una llamada |
  | `POST /yo/checkout` | `requiere_escritura_verificada` y límite | Iniciar el pago (R5) |
  | `GET /yo/pagos` | `requiere_cuenta` | Mis pagos, paginado (`limite` ≤ 100, `desplazamiento`) |
  | `GET /yo/pagos/{id}` | `requiere_cuenta` | Estado con refresco (R10); 404 si es ajeno |
  | `POST /yo/pagos/{id}/anular` | `requiere_escritura_cuenta` | P26 (R11) |

  `GET /yo/membresia` devuelve:
  - el estado de la membresía (el de `/yo`);
  - los planes visibles, con importe, `contratable` y su motivo;
  - la disponibilidad de los pagos y su motivo;
  - el bloqueo de la cuenta, si lo hay: sin verificar, suspendida o anualidad futura con su
    fecha;
  - el pago abierto (identificador, plan, importe, `checkout_url` y fecha);
  - la finalidad que tendría un pago nuevo (alta o renovación);
  - el inicio previsto: la fecha de fin de la vigente o nulo, que se muestra como «el día en que
    se confirme el pago»;
  - las condiciones aceptadas por la cuenta (versión y fecha, P27).
- **`GET /api/area/planes`** pasa a calcular `contratable` con R14 (ficha §7).
- **Esquemas**: `schemas/area_pagos.py`, con un esquema de corredor y otro de panel. Nunca se
  devuelven la entidad, el cliente de Stripe, `clave_idempotencia` ni los errores internos
  (FR-054).
- **Entrada**: `POST /yo/checkout` usa `extra="forbid"`. Cualquier campo de más (importe,
  cuenta, finalidad, estado…) da 400 con su etiqueta (FR-003). Etiquetas nuevas en
  `ETIQUETAS_AREA`: `plan` → «modalidad», `renovacion` → «renovación», `importe_centimos` /
  `importe` → «importe», `cuenta_id` / `cuenta` → «cuenta», `finalidad` → «concepto», `estado` (ya
  existe), `stripe_price_unico` → «referencia de precio único», `nota` → «nota», `tipo` → «tipo»,
  `con_incidencia` → «con incidencia».
- **Códigos**:
  - 401 sin sesión; 403 sin verificar, sin Origin o sin CSRF;
  - 409 por estado: pagos indisponibles, suspendida, plan no contratable, anualidad futura, pago
    abierto o pago ya no abierto;
  - 429 por límite; 503 si Stripe falla.
- **Ajustes de convergencia**:
  - T108 (US9.1): `pagos_disponibles` es falso también cuando, con los pagos activos, ninguna
    modalidad visible se puede contratar (sin importe o sin precio); el motivo es el mismo.
  - T109 (FR-010): el bloque `membresia` del resultado lleva `alta`, si la anualidad del pago fue
    la primera del socio. La página elige «Ya eres socio…» o «Hemos renovado tu cuota.» con él, y
    no con la finalidad del inicio, igual que el correo.
  - T106: las incidencias del panel salen sin el cliente de Stripe (`cus_…`) en `datos`; la
    incidencia `titular` lo conserva en la base para el operador.

## R16. API del panel

- **Decisión**: `app/api/admin_area_pagos.py`, con el prefijo `/api/admin/area`, `area_activa`,
  `requiere_admin` en lectura y `requiere_escritura` en escritura:

  | Ruta | Uso |
  |---|---|
  | `GET /pagos` | Filtros `desde`, `hasta` (día de creación en Madrid), `pagado_desde`, `pagado_hasta` (día de cobro), `q` (nombre, apellidos, correo, número de socio o identificador del pago), `cuenta` (identificador; lo usa «Ver pagos» de la ficha de la cuenta, también dada de baja, ficha §7 y US7.4), `finalidad` (o `cuota`), `plan`, `estado` (o un derivado), `con_incidencia`; `limite` y `desplazamiento`; `total` real (FR-041) |
  | `GET /pagos/exportar` | CSV del mismo filtro (R22) |
  | `GET /pagos/configuracion` | `estado_pagos` (R3) y los planes con precio, sin secretos (FR-050) |
  | `GET /pagos/{id}` | Detalle: referencias de Stripe, anualidad, avisos e incidencias (FR-042) |
  | `GET /incidencias` | Filtros `estado` y `tipo`, primero las abiertas, paginado |
  | `POST /incidencias/{id}/resolver` | `nota` de 3 a 500 caracteres y `version`; 409 si ya está resuelta (FR-044) |

- **Resumen**: `GET /api/admin/area/resumen` gana el bloque `cuotas` del periodo (FR-046):

  | Indicador | Regla | Listado que reproduce el total |
  |---|---|---|
  | Cuotas cobradas | Número e importe bruto (`cobrado_centimos`) de los pagos de cuota cobrados (`pagado`, `reembolsado_parcial`, `reembolsado` o `disputado`) con `pagado_en` en el periodo | `/pagos?finalidad=cuota&estado=cobrado&pagado_desde=…&pagado_hasta=…` |
  | Reembolsado y neto | Suma de `reembolsado_centimos` de esos pagos (0 hasta la 016) y bruto menos reembolsado | el mismo |
  | Por administración | Socios con alguna anualidad `manual` o `cortesia` registrada en el periodo, con la suma de sus importes, en su propia línea | `/socios?admin_desde=…&admin_hasta=…` (filtro nuevo sobre el listado de la 014) |
  | Pendientes ahora | Pagos de cuota abiertos | `/pagos?finalidad=cuota&estado=abierto` |
  | Incidencias abiertas | Incidencias con estado `abierta` | `/incidencias?estado=abierta` |

  Cada indicador trae su `filtro` para enlazar al listado con el mismo total (SC-007). Las cuotas
  se filtran por `finalidad IN ('cuota_alta','cuota_renovacion')` (`finalidad=cuota`), nunca
  mezcladas con `pedido_articulo` (ficha §5, contabilidad). `estado` admite, además de los nueve
  estados, los derivados `abierto`, `en_revision` y `cobrado` (data-model).
- **Ficha del socio**: cada anualidad incluye `pago_id`, para enlazar a su pago (US7.9).
- **Sin escritura sobre pagos**: no hay `POST`, `PATCH` ni `DELETE` de pagos (FR-045). Una prueba
  recorre el OpenAPI y lo comprueba.

## R17. Frontend del área

- **Rutas** (`area/Area.tsx`): el mapa `PANTALLAS` admite rutas de dos segmentos
  (`pagos/resultado`), con la clave `segmentos.slice(2).join('/')`:
  - `membresia` → `pantallas/Membresia.tsx` (privada);
  - `pagos` → `pantallas/MisPagos.tsx` (privada);
  - `pagos/resultado` → `pantallas/ResultadoPago.tsx` (privada).
- **Retorno sin sesión** (FR-031): `destinoSeguro` admite además
  `/area-penasagra/pagos/resultado?pago=<dígitos>[&cancelado=1]`, con un patrón cerrado. Al
  volver sin sesión, el estado `sesion_caducada` lleva ahí tras entrar. `SameSite=Strict` no
  estorba: la navegación desde Stripe carga el HTML estático, y la primera llamada a la API sale
  ya del propio origen con la cookie (BASE_COMUN §5). Lo prueba Playwright (R23).
- **Mi membresía**:
  - bloqueos con su texto: sin verificar (con enlace), suspendida, anualidad futura e
    indisponible;
  - pago abierto: «Tienes un pago sin terminar», con «Continuar el pago» y «Anularlo», con
    diálogo de confirmación;
  - modalidades como grupo de radio;
  - el resumen de FR-002 en una lista de definiciones (`dl`), legible a 360 px;
  - «Continuar al pago» lleva a `checkout_url` con `window.location.assign`.
- **Resultado del pago**:
  - «Verificando el pago» en una región `aria-live="polite"`;
  - estados finales: «Pago confirmado» (número, vigencia y enlaces), «Pagado · en revisión»,
    «Pago no completado» (con `cancelado=1` o caducado o anulado: acciones de P26) y «Sigue
    pendiente de confirmar», con el correo prometido y enlace a Mis pagos;
  - un identificador ajeno o inexistente muestra «No encontramos ese pago»;
  - con `cancelado=1`, el pago no se activa de ningún modo: es solo el texto.
- **Mis pagos**: lista paginada con fecha, concepto, importe, estado en palabras y «Ver recibo»;
  vacía con «Aún no has hecho ningún pago» y el enlace a Mi membresía.
- **Inicio**: el bloque de membresía de la 014 enlaza «Hazte socio» y «Renovar» a Mi membresía.
  Con un pago abierto muestra «Tienes un pago sin terminar» con «Consultar el estado»
  (FR-030), también con la membresía suspendida (convergencia T107).
- **Pago abierto primero** (convergencia T107): en Mi membresía, el pago sin terminar se muestra
  antes que la indisponibilidad o el bloqueo, para poder continuarlo o anularlo con los pagos
  nuevos desactivados (US9.7) o la membresía suspendida.
- **Textos**: en `area/lib/textos.ts`, con los estados en palabras (`ESTADOS_PAGO`) y los
  conceptos («Cuota anual de socio · Base · Alta»).
- **Estilos**: en `styles/area.css`, sin estilos en línea. Los cinco estados con el componente
  `Estado` existente (FR-058).

## R18. Panel

- **Secciones** (`secciones.ts`): Resumen, Socios, Cuentas, **Cuotas y pagos** (`pagos`),
  **Incidencias** (`incidencias`), Planes y Auditoría. `CON_FICHA` añade `pagos`.
- **Vistas nuevas**:
  - `Pagos.tsx`: filtros en la URL, como Socios; tabla con las columnas de US7.1; alerta de
    incidencia; «Exportar CSV» con confirmación;
  - `FichaPago.tsx`: datos, referencias de Stripe con «Copiar», anualidad enlazada al socio,
    avisos e incidencias. Sin ninguna acción de escritura;
  - `Incidencias.tsx`: lista con filtro de estado y «Resolver» con un diálogo de nota.
  - Lo esperado y lo recibido de cada incidencia, en una línea bajo su detalle, en «Incidencias»
    y en la ficha del pago (`esperadoRecibido` en `lib/formato.ts`, US8): importes en euros,
    modalidad, concepto, entorno, estado de la cuenta, estado previo del pago y referencias de
    la operación. Del titular dice qué cuenta llegó, nunca el cliente de Stripe (FR-042).
- **Ampliadas**:
  - `Resumen.tsx`: bloque «Cuotas», con enlaces filtrados, y el estado de los pagos en línea;
  - `FichaSocio.tsx`: «Ver pago» en las anualidades de Stripe;
  - `EditorPlan.tsx`: el campo «Referencia de precio único» se habilita, con la nota de que se
    comprueba en Stripe y el estado de los pagos. El precio recurrente sigue desactivado (016).
- **Modo demostración**: las vistas nuevas no llaman a la API con `previewOnly` (BASE_COMUN §11).
- **`verificar-panel.mjs`**: `NUEVAS_015 = ['Cuotas y pagos', 'Incidencias']`, con la misma
  comprobación que `NUEVAS_014`: las opciones anteriores conservan su orden y solo se insertan las
  nuevas.

## R19. Correos de confirmación

- **Decisión**: dos plantillas en el registro de la 013 (`correo/plantillas.py`):
  - `cuota_alta`: «Ya eres socio de la Asociación Peñasagra», con el número, la modalidad, la
    vigencia hasta (Europe/Madrid), el importe y los enlaces a Mi perfil y carnet y a Mis pagos;
  - `cuota_renovacion`: «Hemos renovado tu cuota», con los mismos datos.

  Texto plano y HTML. Sin datos de tarjeta ni referencias de Stripe. Se encolan con
  `clave_unica="pago-<id>-confirmacion"` en la transacción del cobro (FR-025).
- **Sin correo** para el pago en revisión, anulado o caducado: la persona lo ve en Mis pagos.

## R20. Auditoría

| Acción | Actor | Entidad | Datos |
|---|---|---|---|
| `pago.iniciado` | cuenta | pago | plan, finalidad, importe |
| `pago.confirmado` | sistema | pago | anualidad o incidencias, `en_revision` |
| `pago.anulado` | cuenta o sistema (baja) | pago | causa |
| `pago.caducado` | sistema | pago | origen (aviso, consulta, anulación o revisión) |
| `pago.fallido` | sistema | pago | motivo resumido |
| `incidencia.abierta` | sistema | incidencia | tipo, pago |
| `incidencia.resuelta` | administrador | incidencia | sin la nota (va en la incidencia) |
| `pagos.exportados` | administrador | `exportacion` (`entidad_id = 'pagos'`, como `socios.exportados` de la 014) | filtros sin `q` (con `busqueda: true` si la hubo), filas |
| `plan.actualizado` | administrador | plan | ya existe; añade el precio |

Sin secretos, correos ni datos de tarjeta (FR-061).

## R21. Seguridad y privacidad

- **Sin tarjeta**: Checkout alojado. No se usa la clave publicable ni Stripe.js (FR-054). La CSP
  no cambia: la web solo navega a `checkout.stripe.com`, y una navegación no la limita la CSP.
- **Secretos** (FR-053, SC-011):
  - `SecretStr` en la configuración;
  - el cliente de Stripe se construye con la clave dentro de `app/pagos/stripe.py` y nunca se
    registra;
  - los errores del SDK se resumen sin cabeceras;
  - `ultimo_error` y `motivo_fallo` nunca guardan la respuesta completa;
  - una prueba busca la clave y el secreto de prueba en los registros capturados de toda la
    suite;
  - **ajuste al implementar (T092)**: a nivel INFO y DEBUG el SDK registra las peticiones y las
    respuestas enteras (el correo y el nombre del titular del cobro, la tarjeta enmascarada y
    los mensajes de error de Stripe). Con el registro raíz en WARNING, el valor por defecto, no
    sale nada; para que subirlo tampoco lo saque, `app/pagos/stripe.py` fija el registrador
    `stripe` en WARNING. `STRIPE_LOG`, que hace que el SDK escriba en la salida de error sin
    pasar por el registro, no se define en ningún archivo de Compose ni en `.env.example`. La
    prueba recorre el pago con el SDK real y un cliente HTTP falso, con el registro raíz en
    DEBUG.
- **Metadatos mínimos**: `pago_id`, `cuenta_id`, `finalidad` y `plan`. El cliente, solo
  `cuenta_id`. Una prueba inspecciona las llamadas al doble (SC-011).
- **Aislamiento** (FR-055): una cookie de corredor da 401 en `/api/admin/area/pagos*` e
  `/incidencias*`, y una de administrador da 401 en `/api/area/yo/*`.
- **`/api/content`** sin nada de pagos (FR-056), con prueba.
- **404 de lo ajeno** (FR-028): la consulta filtra por `cuenta_id` en la misma sentencia.
- **Webhook**: firma sobre el cuerpo en bruto, tolerancia de 300 s, tamaño máximo y ningún
  efecto si falla.
- **Retorno**: `pago` es un entero validado; `cancelado=1` solo cambia un texto (FR-013).

## R22. Exportación CSV

- **Decisión**: reutiliza `membresia.celda_segura` y el formato de la 014 (UTF-8 con BOM, `;`).
- **Columnas**: fecha de creación, fecha de cobro, persona («Nombre Apellidos» o «Cuenta dada de
  baja»), número de socio, modalidad, concepto, renovación, importe esperado, importe cobrado
  (vacío si no se cobró), reembolsado, estado en palabras, incidencia abierta (sí/no) y
  referencia de la operación (`cs_…`). Sin correo, sin cliente de Stripe y sin `pi_…`. Fechas en
  hora peninsular («dd/mm/aaaa hh:mm») e importes con coma decimal («20,00»). Ajuste de la
  implementación (US7): el importe se separa en esperado y cobrado, como en la tabla del panel
  (US7.1), para que una discrepancia se vea también en la hoja de cálculo.
- **Auditoría** `pagos.exportados`, con los filtros sin `q` y el número de filas (FR-043).
- **Exportación con GET**, como en la 014 (R22): lectura auditada con `requiere_admin` y la
  cookie `SameSite=Strict`.

## R23. Pruebas y verificación

- **pytest** (PostgreSQL real; el doble y avisos firmados de verdad):
  - `test_pagos_migracion.py`: subir y bajar la 0013 sobre una base poblada con cuentas, socios y
    anualidades; restricciones (índice de pago abierto, unicidades y CHECK);
  - `test_pagos_pasarela.py`: la implementación de Stripe sin red (firma con el SDK real,
    tolerancia, traducción y resumen de errores, cliente con la versión y los tiempos fijados) y
    que el doble no es importable desde `app` (FR-052);
  - `test_pagos_checkout.py`:
    - validaciones con 400 y 409;
    - el importe del plan y no del navegador;
    - metadatos mínimos;
    - Stripe caído y reintento con la misma clave;
    - dos peticiones a la vez → un pago;
    - límite;
  - `test_pagos_webhook.py`:
    - firma inválida o alterada;
    - diez avisos en serie y en paralelo con varias conexiones → un pago, una anualidad y un
      correo (SC-003);
    - desorden (caducado tras cobrado);
    - tipo ignorado;
    - fallo a mitad (con una excepción inyectada) → 500, sin nada aplicado, y el reintento lo
      completa;
    - área apagada → 404; sin secreto → 503; pagos desactivados → se procesa;
  - `test_pagos_discrepancias.py`: importe, moneda, plan, finalidad, titular, desconocido,
    entorno, cuenta no activa y pago cerrado (SC-006);
  - `test_pagos_consulta.py`:
    - 404 de lo ajeno;
    - refresco limitado a cinco segundos;
    - aplicación por consulta;
    - el retorno manipulado no activa nada (SC-004);
    - renovación anticipada y tras caducar (SC-005);
  - `test_pagos_anular.py`: anular, ya cobrado, Stripe caído y baja con pago abierto;
  - `test_pagos_revision.py`: la orden dos veces;
  - `test_admin_pagos.py`:
    - filtros y totales contra un recuento independiente (SC-007);
    - detalle, CSV seguro y auditado, e incidencias resueltas;
    - resumen;
    - sin rutas de escritura;
    - aislamiento de cookies;
  - `test_pagos_configuracion.py`:
    - validador de producción;
    - `estado_pagos`;
    - comprobación del precio al guardar el plan;
    - `contratable`;
  - `test_pagos_privacidad.py`: `/api/content` sin pagos y ningún secreto en los registros
    (SC-011);
  - las pruebas existentes de `test_admin_planes.py` que esperaban 400 con
    `stripe_price_unico` se adaptan a la regla nueva.
- **vitest** (`tests/area-pagos.test.tsx`):
  - Mi membresía en sus estados;
  - resumen de FR-002;
  - resultado en sus estados;
  - Mis pagos;
  - `esperasConsulta`;
  - `destinoSeguro` con el resultado;
  - formato de euros;
  - ortografía de los textos nuevos.
- **Playwright** (`scripts/verificar-area-pagos.mjs`), detrás de Caddy y dejando los datos como
  estaban:
  - **sin credenciales**: Mi membresía indisponible, el alta manual sigue funcionando y el editor
    del plan explica que sin la clave no se puede comprobar el precio;
  - **con credenciales ficticias** (`sk_test_verificacion`, `whsec_verificacion`): el script
    recrea el servicio `api` con ellas, como `verificar-cierre.mjs` hace con `PANTALLAS`, y al
    terminar lo deja como estaba. Así:
    - Mi membresía muestra el resumen de FR-002 con un plan con importe y precio puestos por SQL;
    - «Continuar al pago» falla porque Stripe rechaza la clave ficticia, y se ve «No se ha podido
      iniciar el pago» (US1.9). Es la única llamada que sale hacia Stripe, sin datos personales;
    - pagos sembrados por SQL con una sesión ficticia, y avisos **firmados por el propio script**
      con el secreto ficticio y enviados a `/api/stripe/webhook` a través de Caddy: «Verificando
      el pago» pasa a «Pago confirmado», a «Pagado · en revisión» o a «Caducado», y el panel
      muestra el pago, sus avisos y sus incidencias, con axe a los cuatro anchos;
    - el retorno sin sesión, abierto desde un enlace de `page.setContent` (otro origen),
      comprobando que tras entrar vuelve a la consulta (FR-031);
  - **con `--stripe`** (modo de pruebas, R24): el recorrido de SC-010 con la tarjeta de pruebas
    `4242 4242 4242 4242`.
- **Regresión**: `verificar-rutas` (rutas nuevas y 404), `verificar-accesibilidad`,
  `verificar-panel --comparar capturas/panel-antes-015.json`, `verificar-panel-aa`,
  `verificar-logo --comparar capturas/logo-antes-015.json` (0 px) y las capturas
  `despues-015` frente a `antes-015` (44/44 idénticas).
- **Ajuste en las pruebas concurrentes (T098)**: antes de lanzar las peticiones a la vez, cada
  aplicación de prueba hace una petición sin efectos por la misma ruta
  (`conftest.preparar_rutas`). FastAPI prepara cada router incluido en la primera petición, y
  los routers del módulo los comparten todas las aplicaciones de las pruebas: varias preparándolos
  a la vez hacían que Pydantic avisara a veces sin motivo (`UnsupportedFieldAttributeWarning`,
  una de cada seis vueltas). Con la preparación, 15 de 15 vueltas limpias con el aviso tratado
  como error. En producción hay una sola aplicación.

## R24. Validación obligatoria con Stripe en modo de pruebas

- **Preparación del propietario** (se le pide al llegar a este punto, nunca por el chat):
  1. En su cuenta de Stripe, en **modo de pruebas**: dos precios de pago único en euros (Base y
     Colaborador) y una clave secreta o restringida de pruebas.
  2. Instalar Stripe CLI y ejecutar `stripe login`.
  3. Crear en la raíz `.env.stripe-pruebas`, con permisos 600 y fuera de Git, con
     `PAGOS_ACTIVOS=si`, `STRIPE_SECRET_KEY=sk_test_…` y `STRIPE_WEBHOOK_SECRET=whsec_…`. El
     secreto lo imprime `stripe listen --print-secret`.
- **Recorrido**:
  - `stripe listen --forward-to localhost:8080/api/stripe/webhook`, que atraviesa Caddy;
  - API arrancada con `--env-file .env.stripe-pruebas`;
  - importes de pruebas en los planes y sus precios guardados desde el panel (comprobados contra
    Stripe);
  - `verificar-area-pagos.mjs --stripe`: alta, renovación anticipada, abandono y anulación,
    caducidad (`stripe checkout sessions expire`) y aviso repetido (`stripe events resend`).
- **Al terminar**: se devuelven los planes a su importe y precio anteriores (sin importe y sin
  precio), se retiran los datos de prueba y se anotan las versiones confirmadas (R1). El archivo
  `.env.stripe-pruebas` es del propietario y no se toca.
- **Sin las credenciales**: la feature queda «a falta de la validación en modo de pruebas» en
  `ESTADO_PROYECTO.md` (ficha §13), sin declararla terminada.
- **Resultado** (2026-12-22, T101–T103): hecha en el *sandbox* de la asociación, con los
  importes de prueba que dio el propietario (Base 10,00 € y Colaborador 12,00 €) y una clave
  restringida de pruebas. `verificar-area-pagos.mjs --stripe` dio **21/21**. El script lanza
  `stripe listen --latest` y busca los precios por sus apodos. Además del recorrido previsto,
  comprueba el aviso perdido: con la escucha parada, solo `revisar-pagos` lo confirma. Lo que
  ha enseñado la prueba real:
  - el parámetro de «solo tarjeta» cambió con la API fijada (R1 y R5);
  - los avisos llegan con la versión del endpoint, y `--latest` la iguala a la fijada (R1);
  - Stripe guarda en su cliente el correo que la persona escribe en su página. La web no se lo
    envía, y la segunda vez Stripe no lo pide;
  - la página de Stripe ofrece Apple Pay, Google Pay y Link, que pagan con tarjeta (P25 solo
    excluye los métodos diferidos).

  Los dos últimos puntos están en `docs/operacion.md` §17.

## R25. Cambios en BASE_COMUN (mismo commit)

- §5: clave de límite `huella("area:pago:" + cuenta_id)` para iniciar pagos.
- §6: cabeza de migraciones `0013_pagos` tras la 015.
- §7: contrato de la pasarela (`app/pagos/pasarela.py`, `obtener_pasarela`, errores) y el doble
  en `backend/tests/pasarela_simulada.py`.
- §9: `PAGOS_ACTIVOS`, `STRIPE_SECRET_KEY` y `STRIPE_WEBHOOK_SECRET` cerradas (valores,
  prefijos, validador de producción y `.env.stripe-pruebas` para la validación).
