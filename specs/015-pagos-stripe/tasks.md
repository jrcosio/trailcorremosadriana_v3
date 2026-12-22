---
description: "Tareas de implementación de la feature 015-pagos-stripe"
---

# Tasks: Cuota anual con pago único en Stripe (Área Peñasagra)

**Input**: documentos de diseño de `specs/015-pagos-stripe/`:

- `plan.md` y `research.md` (R1–R25);
- `data-model.md`;
- los contratos `area-pagos.openapi.yaml`, `admin-pagos.openapi.yaml` y `rutas-web.md`;
- `quickstart.md`.

**Tests**: incluidos (constitución V):

- pytest contra PostgreSQL real, con el doble de la pasarela (`backend/tests/pasarela_simulada.py`)
  y avisos firmados de verdad, verificados con el SDK oficial;
- vitest (Node, sin jsdom, `renderToStaticMarkup`);
- Playwright con axe detrás de Caddy (`frontend/scripts/verificar-area-pagos.mjs`), con
  credenciales ficticias y avisos firmados por el propio script (R23);
- regresión con las referencias previas ya tomadas;
- **validación obligatoria con Stripe en modo de pruebas** (R24, SC-010), en su propia fase.

**Convenciones de las tareas**:

- `dc() { docker compose -f compose.yaml -f compose.dev.yaml "$@"; }` para todos los comandos de
  Compose.
- Los campos con restricciones se citan como `data-model.md Entidad.campo`. La regla canónica es
  la del modelo de datos; aquí solo se repite lo que la tarea añade.
- Cada historia termina con su tarea de **seguimiento**:
  - `docs/socios/ROADMAP.md` (§1 y §7, fila 015), `docs/ROADMAP.md` (fila 15) y el punto de
    continuidad de `docs/ESTADO_PROYECTO.md`, con las pruebas ejecutadas y sus resultados;
  - un commit `feat(015): … (USn)`.
- Cada campo nuevo de entrada se registra en `ETIQUETAS_AREA` de `backend/app/main.py`, para que
  la validación responda 400 con el nombre que ve el usuario (R15).
- Ningún secreto de Stripe en el chat, el repositorio, los registros, las capturas ni los
  documentos. Las pruebas usan valores ficticios (`sk_test_pruebas…`, `whsec_pruebas…`).
- No se inventan importes ni identificadores de precio: los planes siguen sin importe ni precio
  salvo en las pruebas y en los recorridos, que los ponen por SQL y los devuelven a su valor.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: se puede hacer en paralelo (archivos distintos, sin dependencias pendientes).
- **[Story]**: historia de la spec (US1…US9).

---

## Phase 1: Setup (preparación, ya hecha)

**Purpose**: rama, línea base y referencias previas antes de tocar el área o el panel.

- [X] T001 Crear la rama `015-pagos-stripe` desde `main` limpio (`2954815`) y apuntar `.specify/feature.json` a `specs/015-pagos-stripe`
- [X] T002 Medir la línea base en la rama sin cambios:
  - pytest **913 passed** (tras levantar `db` con `dc up -d db`: un `docker compose run` sin `compose.dev.yaml` la había recreado);
  - vitest **606 passed** (12 archivos);
  - ruff `check` y `format --check` correctos (158 archivos);
  - typecheck correcto;
  - build con `dist/assets/index-*.js` de 303,72 kB, `Area-*.js` de 53,42 kB y `AreaAdmin-*.js` de 74,20 kB (referencia para comprobar que la web pública no crece).
- [X] T003 Tomar las referencias previas con Compose en marcha:
  - `frontend/capturas/antes-015` (44 capturas, 0 con desbordamiento);
  - `frontend/capturas/logo-antes-015.json` (90 vistas);
  - `frontend/capturas/panel-antes-015.json` (`verificar-panel.mjs --referencia`);
  - `verificar-panel-aa.mjs` (0 incumplimientos en 90 vistas de 29 rutas);
  - `frontend/capturas/antes-015-area` (16 imágenes: inicio del área con sesión, Resumen del panel, ficha del socio y editor del plan a 360, 768, 1024 y 1440 px), con los datos restaurados.
- [X] T004 Crear la cuenta temporal del panel `verificacion015` con `crear-admin --password-stdin`; la contraseña queda solo en el *scratchpad* de la sesión, fuera del repositorio

---

## Phase 2: Foundational (base, bloqueante)

**Purpose**: dependencia, configuración, tablas, pasarela y su doble, esqueleto del servicio,
rutas vacías, infraestructura y armazones del frontend.

**⚠️ CRITICAL**: ninguna historia empieza antes de terminar esta fase.

### Backend

- [X] T005 Añadir el SDK con `cd backend && uv add "stripe>=17.2,<17.3"` (versión fijada en `pyproject.toml` y `uv.lock`) y comprobar que la imagen de `api` se construye (`dc build api`) y que `python -c "import stripe; print(stripe.VERSION)"` dentro de ella da 17.2.x (R1)
- [X] T006 Ampliar `Settings` en `backend/app/core/config.py` (R3):
  - campos `pagos_activos: Literal["si", "no"] = "no"`, `stripe_secret_key: SecretStr` y `stripe_webhook_secret: SecretStr`, vacíos por defecto;
  - propiedades `pagos_configurados`, `pagos_disponibles`, `stripe_modo_real` y `estado_pagos` (`desactivados`, `sin_configurar`, `activos_pruebas` o `activos_reales`);
  - el validador `_area_en_produccion` exige, con el área y los pagos encendidos en producción, `STRIPE_SECRET_KEY` con `sk_` o `rk_` y `STRIPE_WEBHOOK_SECRET` con `whsec_`; el mensaje nombra solo las variables (FR-051).

  Crear `backend/tests/test_pagos_configuracion.py` con los casos del validador (faltan, prefijo incorrecto, correctos, pagos apagados, área apagada, fuera de producción), el valor de cada propiedad y que ni `repr(settings)` ni el mensaje de error contienen los valores
- [X] T007 [P] Crear `backend/app/models/pagos.py` con los modelos y registrarlos en `backend/app/models/__init__.py`:
  - `Pago`: `data-model.md` `Pago.id`, `Pago.cuenta_id`, `Pago.socio_id`, `Pago.plan_id`, `Pago.finalidad`, `Pago.renovacion`, `Pago.importe_centimos`, `Pago.moneda`, `Pago.cobrado_centimos`, `Pago.reembolsado_centimos`, `Pago.estado`, `Pago.proveedor`, `Pago.modo_real`, `Pago.stripe_price_id`, `Pago.stripe_checkout_id`, `Pago.checkout_url`, `Pago.checkout_expira_en`, `Pago.stripe_payment_intent_id`, `Pago.stripe_invoice_id`, `Pago.clave_idempotencia`, `Pago.pagado_en`, `Pago.motivo_fallo`, `Pago.url_recibo`, `Pago.consultado_en`, `Pago.creado_en` y `Pago.actualizado_en`, con `ck_pagos_cuota_completa`, `ck_pagos_cobro_registrado`, `ck_pagos_reembolso_acotado`, el índice único parcial `uq_pagos_cuota_abierta` y los índices `ix_pagos_cuenta_id_creado_en`, `ix_pagos_estado_creado_en` e `ix_pagos_pagado_en`;
  - `EventoStripe`: `data-model.md` `EventoStripe.id`, `EventoStripe.stripe_event_id`, `EventoStripe.tipo`, `EventoStripe.objeto_id`, `EventoStripe.pago_id`, `EventoStripe.modo_real`, `EventoStripe.estado`, `EventoStripe.intentos`, `EventoStripe.ultimo_error`, `EventoStripe.recibido_en` y `EventoStripe.procesado_en`, con `ck_eventos_stripe_procesado_con_fecha` e `ix_eventos_stripe_estado_recibido_en`;
  - `IncidenciaPago`: `data-model.md` `IncidenciaPago.id`, `IncidenciaPago.pago_id`, `IncidenciaPago.cuenta_id`, `IncidenciaPago.evento_id`, `IncidenciaPago.tipo`, `IncidenciaPago.detalle`, `IncidenciaPago.datos`, `IncidenciaPago.estado`, `IncidenciaPago.nota_resolucion`, `IncidenciaPago.resuelta_por`, `IncidenciaPago.resuelta_en`, `IncidenciaPago.version` y `IncidenciaPago.creado_en`, con `ck_incidencias_pago_resolucion_completa`, `uq_incidencias_pago_abierta` e `ix_incidencias_pago_estado_creado_en`.

  Las constantes de los valores permitidos (`ESTADOS_PAGO`, `FINALIDADES`, `FINALIDADES_CUOTA`, `ESTADOS_COBRADOS`, `TIPOS_INCIDENCIA`, `ESTADOS_EVENTO`) viven en el mismo módulo y alimentan los CHECK
- [X] T008 [P] Añadir `data-model.md` `Cuenta.stripe_customer_id` a `backend/app/models/cuentas.py` (única y anulable; la baja de la 013 no la borra) y la clave ajena `fk_anualidades_pago_id_pagos` de `data-model.md` `Anualidad.pago_id` en `backend/app/models/membresia.py`
- [X] T009 Escribir la migración `backend/alembic/versions/0013_pagos.py` sobre `0012_membresia` (R4):
  - `upgrade`: las tres tablas con sus CHECK, unicidades e índices; `cuentas.stripe_customer_id` con `uq_cuentas_stripe_customer_id`; `fk_anualidades_pago_id_pagos` (`RESTRICT`);
  - `downgrade` completo: quitar la clave ajena, la columna y las tres tablas, sin tocar los datos de la 013 ni de la 014.
- [X] T010 [P] Escribir `backend/tests/test_pagos_migracion.py`:
  - subir y bajar la 0013 sobre una base poblada (`importar_datos`, cuentas de la 013 y socios con anualidades de la 014) sin modificar los datos existentes;
  - la base rechaza:
    - un segundo pago de cuota abierto (`pendiente` o `procesando`) de la misma cuenta, y acepta otro si el primero está `cancelado`, `expirado`, `fallido` o `pagado`, o si es de `pedido_articulo`;
    - una cuota sin `plan_id` o sin `renovacion`;
    - un importe de 0 o de más de 100 000 000, una moneda distinta de `EUR`, un proveedor distinto de `stripe`, un estado o una finalidad desconocidos;
    - un `pagado` sin `pagado_en` o sin `cobrado_centimos`;
    - un reembolso mayor que lo cobrado;
    - `stripe_checkout_id`, `stripe_payment_intent_id`, `stripe_invoice_id` o `clave_idempotencia` repetidos;
    - una `checkout_url` o una `url_recibo` que no empiezan por `https://`;
    - un `stripe_event_id` repetido y un evento `procesado` sin `procesado_en`;
    - dos incidencias abiertas del mismo pago y tipo (y acepta una segunda si la primera está resuelta), y una resuelta sin nota;
    - dos cuentas con el mismo `stripe_customer_id`;
    - una anualidad `stripe` con un `pago_id` que no existe en `pagos`.
- [X] T011 Crear `backend/app/pagos/pasarela.py` (R2): el `Protocol` `Pasarela` con `crear_cliente`, `crear_sesion`, `obtener_sesion`, `caducar_sesion`, `obtener_precio` y `verificar_aviso`; los tipos propios `SesionPago`, `PrecioPasarela` y `AvisoPasarela` (dataclasses inmutables, sin objetos de Stripe); y los errores `PasarelaNoDisponible`, `PasarelaCaida`, `OperacionRechazada`, `SesionNoCaducable`, `PrecioInexistente` y `FirmaInvalida`
- [X] T012 Crear `backend/app/pagos/stripe.py`, el único módulo que importa `stripe` (R1, R2, R21):
  - `PasarelaStripe(ajustes)` construye `StripeClient` con la clave, `stripe_version="2026-12-16.endive"`, `http_client=stripe.RequestsClient(timeout=10)` y `max_network_retries=2`;
  - `crear_sesion` con `mode="payment"`, `payment_method_types=["card"]`, `locale="es"`, `line_items`, `customer`, `client_reference_id`, `metadata` repetidos en `payment_intent_data.metadata`, `success_url`, `cancel_url` y la clave de idempotencia (R5);
  - `obtener_sesion(id, con_recibo)` con `expand=["payment_intent.latest_charge"]` para `url_recibo`; del cobro solo se toma `receipt_url`, nunca `payment_method_details` (marca, últimas cifras ni caducidad, FR-054);
  - `verificar_aviso` con `construct_event(cuerpo, firma, secreto, tolerance=300)`;
  - traducción de errores: `APIConnectionError`, `RateLimitError`, `APIError` y 5xx → `PasarelaCaida`; `InvalidRequestError`, `AuthenticationError` y `PermissionError` → `OperacionRechazada` (o `PrecioInexistente` y `SesionNoCaducable` cuando corresponde); `SignatureVerificationError` y JSON inválido → `FirmaInvalida`;
  - los mensajes se resumen (tipo y texto corto, a 300 caracteres) sin cabeceras, cuerpo ni clave (FR-053).

  Crear `backend/app/pagos/__init__.py` con `obtener_pasarela(request)` (dependencia de FastAPI) y `pasarela_de(ajustes)`, que devuelven `PasarelaStripe` o lanzan `PasarelaNoDisponible` sin configuración. Ninguna variable ni opción elige otra implementación (FR-052)

  Hecho: `pasarela_de` lanza `PasarelaNoDisponible`; la dependencia `obtener_pasarela` devuelve `None` sin configuración, para que cada ruta responda lo suyo (409 «indisponible» al iniciar, 503 en el aviso, el estado guardado en la consulta). `resumir_error` vive en `pasarela.py` y oculta también claves enmascaradas (`sk_live_****…`). Evidencia: `test_pagos_pasarela.py` 35 passed
- [X] T013 [P] Crear el doble `backend/tests/pasarela_simulada.py` (R2), fuera de `app/`:
  - guarda en memoria clientes, sesiones y precios, y registra cada llamada con sus argumentos (para inspeccionar metadatos y claves de idempotencia);
  - la misma clave de idempotencia devuelve la misma sesión;
  - permite programar fallos por método (`PasarelaCaida`, `OperacionRechazada`, `SesionNoCaducable`);
  - ayudantes `completar(id, importe, moneda, …)`, `caducar(id)` y `precio(id, …)` para preparar los casos;
  - `verificar_aviso` delega en el SDK real con el secreto de pruebas, para que la firma se pruebe de verdad.
- [X] T014 Añadir a `backend/tests/conftest.py`:
  - `SECRETO_AVISOS_PRUEBAS` y `CLAVE_PRUEBAS` ficticias con el prefijo correcto;
  - `firmar_aviso(cuerpo, secreto=…, t=None) → cabecera` (`t=…,v1=HMAC-SHA256(secreto, "t.cuerpo")`) y `aviso_sesion(tipo, sesion, *, id=None, livemode=False) → bytes`, que construye un evento de Checkout como lo envía Stripe;
  - `cliente_pagos(database_url, pasarela, **ajustes)`, que llama a `crear_cliente` con `pagos_activos="si"`, la clave y el secreto de pruebas, y sustituye `obtener_pasarela` con `app.dependency_overrides`;
  - `plan_con_precio(database_url, codigo="base", importe=…, price="price_pruebas…")`, que fija importe y precio por SQL en una base de pruebas;
  - `pago_pendiente(database_url, cuenta_id, *, plan="base", con_sesion=True, estado="pendiente", **kw)`, que inserta un pago por SQL y devuelve su id y su `cs_…`.
- [X] T015 [P] Escribir `backend/tests/test_pagos_pasarela.py` sobre `backend/app/pagos/stripe.py`, sin red:
  - `verificar_aviso` acepta un aviso bien firmado y rechaza, con `FirmaInvalida`, la falta de firma, otra firma, el cuerpo alterado, otro secreto y una marca de tiempo de más de 300 s;
  - cada excepción del SDK (construida a mano y lanzada desde un método sustituido del cliente) se traduce al error propio, y su mensaje no contiene la clave ni cabeceras;
  - el cliente se construye con la versión de API, el tiempo de espera y los reintentos fijados;
  - `pasarela_de` sin configuración lanza `PasarelaNoDisponible`;
  - FR-052: `app.pagos.simulada` no existe, ningún módulo de `backend/app` importa `tests`, y el `Dockerfile` copia a `runtime` solo `alembic.ini`, `alembic`, `app` y `seed`.
- [X] T016 Crear el esqueleto de `backend/app/services/pagos.py`:
  - `ESTADOS_PAGO_TEXTO` y `TEXTOS_INCIDENCIA` (data-model «Estado en palabras» y «Tipos»);
  - `concepto(nombre_plan, finalidad)` («Cuota anual de socio · Base · Alta»);
  - `estado_en_palabras(pago, con_anualidad, incidencias_abiertas, incidencias_total)` con los derivados de data-model «Valores derivados» («No iniciado», «Pagado · en revisión», «Pagado · revisado por la asociación»);
  - `abrir_incidencia(db, *, tipo, pago_id, cuenta_id, evento_id, detalle, datos)`, con `INSERT … ON CONFLICT DO NOTHING` sobre `uq_incidencias_pago_abierta`, que escribe `data-model.md` `IncidenciaPago.tipo`, `IncidenciaPago.detalle` e `IncidenciaPago.datos` sin datos personales ni secretos y audita `incidencia.abierta` (actor sistema) solo si la crea;
  - `resumir_error(exc)` (tipo y mensaje recortado a 300 caracteres) para `data-model.md` `Pago.motivo_fallo` y `EventoStripe.ultimo_error`.
- [X] T017 [P] Crear `backend/app/schemas/area_pagos.py` con la entrada `InicioPago` (`extra="forbid"`, `plan: Literal["base","colaborador"]`, `renovacion: Literal["manual"]`) y las funciones de serialización por audiencia de los contratos: `membresia_pagos`, `pago_corredor`, `pago_resultado`, `pago_fila_panel`, `pago_ficha_panel`, `incidencia_panel` y `configuracion_pagos`. Nunca la entidad, `stripe_customer_id`, `clave_idempotencia`, `motivo_fallo` interno ni datos de tarjeta (FR-054)
- [X] T018 Crear los routers vacíos y registrarlos en `backend/app/main.py`:
  - `backend/app/api/area_pagos.py` (prefijo `/api/area`, `dependencies=[Depends(area_activa)]`);
  - `backend/app/api/stripe_webhook.py` (prefijo `/api/stripe`, solo `area_activa`; sin sesión, Origin ni CSRF, FR-014);
  - `backend/app/api/admin_area_pagos.py` (prefijo `/api/admin/area`, `area_activa`).

  Añadir a `ETIQUETAS_AREA` las etiquetas de R15 (`plan` → «modalidad», `renovacion` → «renovación», `importe_centimos` e `importe` → «importe», `cuenta_id` y `cuenta` → «cuenta», `finalidad` → «concepto», `stripe_price_unico` → «referencia de precio único», `nota`, `tipo`, `con_incidencia` → «con incidencia», `pagado_desde`, `pagado_hasta`, `admin_desde`, `admin_hasta`)

### Infraestructura

- [X] T019 [P] Añadir `PAGOS_ACTIVOS: ${PAGOS_ACTIVOS:-no}`, `STRIPE_SECRET_KEY: ${STRIPE_SECRET_KEY:-}` y `STRIPE_WEBHOOK_SECRET: ${STRIPE_WEBHOOK_SECRET:-}` **solo** al servicio `api` de `compose.yaml` (el `worker` no las recibe); documentarlas en `compose.produccion.yaml` y en `.env.example` sin valor, con la nota de usar una clave restringida y de dar de alta el webhook (R3). Comprobar con `dc config` que `worker` no las tiene y con `git check-ignore .env.stripe-pruebas` que el archivo de la validación queda fuera de Git
- [X] T020 [P] Ampliar el paso 1 de `deploy.sh`: con `AREA_ACTIVA=si`, preguntar si se activan los pagos; si es que sí, exigir `STRIPE_SECRET_KEY` (`sk_` o `rk_`) y `STRIPE_WEBHOOK_SECRET` (`whsec_`) sin mostrarlas y recordar el alta del webhook (`docs/operacion.md`). bash 3.2: `${VAR}` entre llaves antes de no ASCII. Comprobar con `uv run --with shellcheck-py shellcheck deploy.sh`. Hecho: el script no es interactivo, así que lee `PAGOS_ACTIVOS` del `.env` (`si`/`no`, otro valor es error) y avisa si vale `si` con el área apagada. Evidencia: shellcheck sin avisos y el bloque probado con bash 3.2 en seis casos (pruebas, real, faltan, área apagada, valor no válido y sin pagos)
- [X] T021 [P] Añadir `/area-penasagra/membresia`, `/area-penasagra/pagos` y `/area-penasagra/pagos/resultado` a la lista `@area` de `infra/caddy/Caddyfile`, antes de `@plantilla` (`contracts/rutas-web.md`). Ampliar `frontend/scripts/verificar-rutas.mjs`: las tres dan 200 con `noindex` y `no-referrer` (también con `?pago=1&cancelado=1`), `/area-penasagra/pagos/otra-cosa` y `/area-penasagra/membresia/algo` dan 404 real, y con el área apagada todas dan 404, también `POST /api/stripe/webhook`. Las rutas de la API (`/api/area/yo/membresia`, `/yo/pagos`, `/api/admin/area/pagos`, `/incidencias` y `POST /api/stripe/webhook`) entran en `API_AREA` en el punto de control del MVP (T056), cuando existen

### Frontend

- [X] T022 [P] Ampliar `frontend/src/area/lib/`:
  - `api.ts`: los tipos de `contracts/area-pagos.openapi.yaml` (`MembresiaPagos`, `PagoCorredor`, `PagoResultado`, `PaginaPagos`) y las llamadas `membresia()`, `iniciarPago()`, `pagos()`, `pago(id)` y `anularPago(id)`;
  - `textos.ts`: `ESTADOS_PAGO` (data-model «Estado en palabras») y `concepto(plan, finalidad)`;
  - `consulta.ts` (nuevo): `esperasConsulta()` → `[1, 2, 3, 5, 5, 8, 8, 10, 10, 10]` segundos y `esFinal(estado)` (R10);
  - `destino.ts`: `destinoSeguro` admite además `^/area-penasagra/pagos/resultado\?pago=[0-9]{1,18}(&cancelado=1)?$` y nada más con consulta (FR-031).

  Hecho: los tipos y las llamadas van en `frontend/src/area/lib/pagos.ts` (nuevo), junto a `rutaResultado(id, cancelado)`; `api.ts` sigue siendo el cliente genérico
- [X] T023 [P] En `frontend/src/area/Area.tsx`, buscar la pantalla con `segmentos.slice(2).join('/')` (rutas de dos segmentos) y registrar `membresia`, `pagos` y `pagos/resultado` como privadas, con pantallas provisionales en `frontend/src/area/pantallas/Membresia.tsx`, `ResultadoPago.tsx` y `MisPagos.tsx` que solo muestran el título con `Pagina`. Cualquier otra ruta de dos segmentos sigue en «no encontrada»
- [X] T024 [P] Añadir «Cuotas y pagos» (`pagos`) e «Incidencias» (`incidencias`) a `frontend/src/components/admin/area/secciones.ts`, en el orden Resumen, Socios, Cuentas, Cuotas y pagos, Incidencias, Planes y Auditoría, con `pagos` en `CON_FICHA`. En `frontend/src/components/admin/area/AreaAdmin.tsx`, vistas provisionales, el aviso de demostración (`previewOnly`, sin API) y el de área apagada. Añadir a `frontend/src/components/admin/area/lib/api.ts` los tipos de `contracts/admin-pagos.openapi.yaml`. En `frontend/scripts/verificar-panel.mjs`, `NUEVAS_015 = ['Cuotas y pagos', 'Incidencias']` con la misma comprobación que `NUEVAS_014`
- [X] T025 Crear `frontend/tests/area-pagos.test.tsx` con la base:
  - `esperasConsulta` (diez esperas, unos 62 s en total) y `esFinal`;
  - `destinoSeguro`: acepta el resultado con `pago=123` y con `&cancelado=1`; rechaza `pago=abc`, 19 cifras, otros parámetros, `//otro.example`, `javascript:` y `/area-penasagra/pagos?x=1`;
  - el orden de `SECCIONES_AREA`;
  - `/pantallas/admin/area-penasagra/pagos` e `/incidencias` (`previewOnly`) muestran «Vista de diseño» sin llamar a la API (constitución III);
  - `ESTADOS_PAGO` y `concepto` con su texto exacto.

  Incluir los textos nuevos en `frontend/tests/ortografia.test.tsx`

### Punto de control de la base

- [X] T026 Reconstruir y migrar (`dc build`, `dc run --rm api alembic upgrade head`, `dc up -d`) y comprobar:
  - pytest completo y ruff;
  - vitest, typecheck y build (el fragmento `index` no crece);
  - `node scripts/verificar-rutas.mjs` con las rutas nuevas;
  - `/api/ready` sin `migraciones_pendientes`;
  - con `AREA_ACTIVA=no`, las rutas nuevas en 404.

  Evidencia (2026-12-21): pytest **998 passed** (antes 913) y ruff limpio (172 archivos); vitest **650 passed** en 13 archivos (antes 606) y typecheck correcto; build con `index` en 304,98 kB (+1,26 kB, solo por las dos opciones nuevas de la barra lateral del panel, su texto y sus iconos `Receipt` y `TriangleAlert`; la web pública no cambia), `Area` 54,24 kB y `AreaAdmin` 74,94 kB; migración `0012_membresia → 0013_pagos` en la base local y `/api/ready` «disponible»; `verificar-rutas` 78/80 con el área encendida (las rutas nuevas en 200 con `noindex` y `no-referrer`, también con `?pago=1&cancelado=1`; `pagos/otra-cosa`, `membresia/algo` y `pagos/resultado/otra` en 404; las vistas de diseño del panel, «Vista de diseño») y 78/80 con el área apagada (todo el área en 404, también `POST /api/stripe/webhook`); los 2 fallos son los conocidos de la noticia `proxima-edicion` despublicada (dato local, no código)
- [X] T027 Seguimiento de la base en `docs/socios/ROADMAP.md`, `docs/ROADMAP.md` y `docs/ESTADO_PROYECTO.md`; commit `feat(015): base de pagos (configuración, tablas, pasarela y rutas)`

**Checkpoint**: base lista; las historias pueden empezar.

---

## Phase 3: User Story 1 — Elegir la modalidad y pagar la cuota en Stripe (P1) 🎯 MVP

**Goal**: Mi membresía muestra las modalidades contratables y el resumen de FR-002; «Continuar al
pago» registra el pago pendiente con el importe del plan y lleva a la página de Stripe.

**Independent Test**: con la pasarela simulada y un plan con importe y precio, `POST
/api/area/yo/checkout` con solo la modalidad deja un pago `pendiente` con el importe del plan y
devuelve la `checkout_url`; cualquier campo de más da 400 y no crea nada.

### Tests for User Story 1

- [X] T028 [P] [US1] Escribir `backend/tests/test_pagos_checkout.py`:
  - inicio correcto: 201 con solo `pago_id` y `checkout_url` (FR-012); el pago guarda el importe y el precio del plan, `EUR`, `cuota_alta`, `manual` y el modo; la auditoría tiene `pago.iniciado`;
  - la llamada al doble lleva `mode=payment`, solo tarjeta, `locale=es`, la clave de idempotencia del pago, `client_reference_id`, los metadatos `pago_id`, `cuenta_id`, `finalidad` y `plan` (también en el cobro), las direcciones de retorno con el origen público, y el cliente solo con `cuenta_id` (FR-009, SC-011);
  - 400 nombrando el campo con `importe_centimos`, `cuenta_id`, `finalidad`, `estado` o un campo cualquiera de más, y con una modalidad o una renovación no válidas; nada creado (FR-003, SC-004);
  - 401 sin sesión, 403 sin verificar, sin Origin o sin CSRF;
  - 409 en el orden de data-model «Validación»: pagos no disponibles, cuenta no activa, membresía suspendida, plan no contratable (oculto, sin importe, sin precio, sin renovación manual), anualidad futura (con la fecha) y pago abierto;
  - Stripe caído (`PasarelaCaida`) → 503 y el pago queda `pendiente` sin sesión; el reintento lo reutiliza con la misma clave y no crea otro (FR-011, US1.9); con otro plan, el anterior pasa a `cancelado`; con 23 h o más, a `fallido`;
  - Stripe rechaza (`OperacionRechazada`) → 503, el pago queda `fallido` con `motivo_fallo` resumido y se puede iniciar otro;
  - el cliente de Stripe se crea una vez por cuenta y se reutiliza;
  - dos peticiones a la vez, con dos hilos y dos clientes → un solo pago (FR-007);
  - límite de 10 inicios por hora → 429 con `Retry-After`.

  Evidencia (2026-12-21): `test_pagos_checkout.py` con 40 casos (28 pruebas, dos parametrizadas) (los de arriba más Mi membresía sin configuración, con pagos y con un pago abierto, sus bloqueos, sin verificar, área apagada → 404 y la cookie del panel → 401), junto a T029 y las pruebas adaptadas de la 014: **113 passed**
- [X] T029 [P] [US1] Ampliar `backend/tests/test_membresia_estado.py` con el estado `pendiente` (R9, FR-060): cuenta sin socio con un pago de cuota abierto con sesión → `pendiente`; sin sesión, cancelado o caducado → `sin_membresia`; un socio vigente o caducado que paga la renovación conserva `activa` o `caducada`; `/api/area/yo` y la ficha de la cuenta del panel muestran «Pendiente de pago». Evidencia: tres pruebas nuevas, incluidas en las 113 de T028
- [X] T030 [P] [US1] Añadir a `frontend/tests/area-pagos.test.tsx` Mi membresía en sus estados (`renderToStaticMarkup` con datos de ejemplo): carga, error con Reintentar, sin verificar (aviso y enlace, sin botón de pago), suspendida, anualidad futura con su fecha, indisponible, modalidades como grupo de radio con su importe y el resumen de FR-002 con sus seis datos (concepto, total, periodicidad sin renovación automática, inicio previsto, «Stripe procesa el cobro; esta web no ve los datos de tu tarjeta» y las condiciones aceptadas con versión y fecha), sin textos de reembolso ni desistimiento (P27). Evidencia: además, el envío (botón deshabilitado y «Abriendo la página de pago…»), el error con «Reintentar», `modalidadInicial`, el pago sin terminar con «Consultar el estado» y los enlaces del inicio; vitest **700 passed** (antes 650)

### Implementation for User Story 1

- [X] T031 [US1] En `backend/app/services/planes.py`, sustituir `PAGO_EN_LINEA` por `contratable(plan, ajustes) → (bool, motivo)` con el orden y los mensajes de R14, y actualizar sus usos en `backend/app/schemas/area_membresia.py` y `backend/app/api/area_membresia.py` (`GET /api/area/planes`). Adaptar las pruebas de la 014 que esperaban siempre `contratable: false` (`backend/tests/test_admin_planes.py` y `backend/tests/test_carnet.py`). Hecho: `plan_panel` recibe también los ajustes (lista, ficha y edición del plan en el panel). Además, en `backend/app/main.py` un campo de más en `/api/area/` sin etiqueta propia se nombra («Revisa el campo «x».») si es un identificador sencillo; los demás siguen en «Datos no válidos.» (FR-003)
- [X] T032 [US1] Añadir el estado `pendiente` a `membresia.estado()` en `backend/app/services/membresia.py` (R9): solo cuando la cuenta no tiene fila en `socios` y tiene un pago de cuota abierto según data-model «Valores derivados». `estados_sql` y las expresiones `expr_*` no cambian
- [X] T033 [US1] Implementar en `backend/app/services/pagos.py` (R5, R15):
  - `datos_membresia(db, cuenta, ajustes, ahora)`: estado, planes con `contratable`, disponibilidad y motivo, bloqueo de la cuenta, pago abierto, finalidad e inicio previsto (`inicio_siguiente` de la 014) y las condiciones aceptadas (`Cuenta.condiciones_version` y `Cuenta.condiciones_aceptadas_en` de la 013);
  - `iniciar(db, cuenta_id, plan, renovacion, pasarela, ajustes, ahora)`: transacción A con la cuenta bloqueada y las comprobaciones en orden; reutilización, cancelación o fallo del pago sin sesión; inserción con `data-model.md` `Pago.finalidad`, `Pago.renovacion`, `Pago.importe_centimos`, `Pago.moneda`, `Pago.modo_real`, `Pago.stripe_price_id` y `Pago.clave_idempotencia` (`"pago-" + uuid4().hex`); auditoría `pago.iniciado`; commit;
  - el cliente de Stripe con la clave `cuenta-<id>-cliente`, guardado en `data-model.md` `Cuenta.stripe_customer_id` con `UPDATE … WHERE stripe_customer_id IS NULL`;
  - `crear_sesion` fuera de toda transacción;
  - transacción C: guarda `data-model.md` `Pago.stripe_checkout_id`, `Pago.checkout_url` y `Pago.checkout_expira_en` si sigue `pendiente` y sin sesión;
  - errores: `PasarelaCaida` deja el pago recuperable; `OperacionRechazada` lo pasa a `fallido` con `data-model.md` `Pago.motivo_fallo` y audita `pago.fallido`.
- [X] T034 [US1] Implementar en `backend/app/api/area_pagos.py` `GET /yo/membresia` (`requiere_cuenta`) y `POST /yo/checkout` (`requiere_escritura_verificada`, límite `huella("area:pago:" + cuenta_id)` de 10 por hora antes de la transacción), con la traducción de errores de R15 (409 con el texto de data-model «Validación», 503 «No se ha podido iniciar el pago. Inténtalo de nuevo.») y la respuesta 201 de `contracts/area-pagos.openapi.yaml`
- [X] T035 [US1] Implementar `frontend/src/area/pantallas/Membresia.tsx` (R17):
  - los cinco estados del área con el componente `Estado` (FR-058);
  - bloqueos con su texto y, sin verificar, el enlace para reenviar la verificación;
  - modalidades en un grupo de radio y el resumen de FR-002 en un `dl` legible a 360 px;
  - «Continuar al pago» con `window.location.assign(checkout_url)`, deshabilitado mientras se envía (sin dobles envíos) y el error anunciado con `role="alert"` y Reintentar.

  En `frontend/src/area/pantallas/Inicio.tsx`, «Hazte socio» y «Renovar» llevan a `/area-penasagra/membresia`. Estilos en `frontend/src/styles/area.css`, sin estilos en línea

  Hecho: el inicio muestra además el bloque «Pendiente de pago» con «Consultar el estado», y el texto de la 014 sobre la cuota a mano pasa a «Si lo prefieres, la asociación puede registrar tu cuota a mano.». Evidencia: typecheck y build correctos (`index` 304,98 kB, sin cambios; `Area` 63,03 kB); `verificar-area-membresia.mjs` de la 014 como regresión, 51 OK
- [X] T036 [US1] Crear `frontend/scripts/verificar-area-pagos.mjs` con su infraestructura y la parte de US1 (R23):
  - `recrearApi(env)`, que recrea solo `api` con las variables dadas usando los mismos archivos de Compose que tiene `web` (como `verificar-cierre.mjs`), y la restauración en un `finally`;
  - siembra y retirada por SQL (`docker compose exec -T db psql`): cuenta verificada `@example.test`, importe y precio ficticio (`price_verificacion…`) en un plan, y al terminar el plan como estaba, los pagos, eventos, incidencias, anualidades, socios, carnets, correos, auditoría y claves de límites de la prueba retirados y el valor anterior de `contadores`;
  - **sin credenciales**: Mi membresía muestra «El alta está temporalmente indisponible», sin botón de pago y sin errores, y no se crea ningún pago (SC-008); esa vista y los bloqueos (sin verificar, suspendida, anualidad futura) se revisan a 360, 768, 1024 y 1440 px con axe a 0 y sin desbordamiento;
  - **con credenciales ficticias** (`sk_test_verificacion`, `whsec_verificacion`): el resumen de FR-002 con sus seis datos a 360, 768, 1024 y 1440 px, sin desbordamiento y con axe a 0; desde el inicio se llega a «Continuar al pago» en tres pulsaciones como máximo (SC-001); al pulsarlo, Stripe rechaza la clave ficticia y se ve «No se ha podido iniciar el pago» con Reintentar, y el pago queda `fallido` o `pendiente` sin sesión (US1.9).

  Evidencia (2026-12-21): todo OK. Stripe rechazó la clave ficticia y el pago quedó `fallido` sin sesión; la petición solo lleva `plan` y `renovacion`; sin errores de JavaScript ni peticiones a otros orígenes; al terminar, la API restaurada y los datos como estaban (contador, planes, claves de límite y Mailpit)
- [X] T037 [US1] Seguimiento de US1 en `docs/socios/ROADMAP.md`, `docs/ROADMAP.md` y `docs/ESTADO_PROYECTO.md`; commit `feat(015): elegir la modalidad e iniciar el pago en Stripe (US1)`

---

## Phase 4: User Story 2 — Conceder la anualidad una sola vez al confirmarse el cobro (P1)

**Goal**: el aviso firmado de Stripe marca el pago como cobrado, concede la anualidad con el
único punto de alta de la 014, encola el correo y lo audita, una sola vez.

**Independent Test**: diez avisos firmados iguales, en serie y en paralelo, dejan un pago
`pagado`, una anualidad `stripe` enlazada y un correo.

### Tests for User Story 2

- [X] T038 [P] [US2] Escribir `backend/tests/test_pagos_webhook.py`:
  - alta: el pago pasa a `pagado` con `pagado_en` y `cobrado_centimos`; número de socio siguiente; anualidad de doce meses desde la confirmación con origen `stripe` y `pago_id`; carnet; correo `cuota_alta` encolado; auditoría `pago.confirmado` (US2.1);
  - diez avisos iguales en serie y diez a la vez (diez hilos, cada uno con su `TestClient`) → un pago cobrado, una anualidad, un correo y un evento `procesado` con sus intentos (SC-003);
  - avisos distintos del mismo pago, en cualquier orden, y la caducidad después del cobro → el pago sigue cobrado (US2.3, US2.6, FR-020);
  - firma ausente, inválida, de otro secreto, cuerpo alterado o marca de tiempo de más de 5 min → 400 sin registro del aviso, sin incidencia y sin cambios (FR-014, SC-004);
  - cuerpo de más de 256 KiB → 413 antes de verificar;
  - tipo no usado → `ignorado` y 200; `checkout.session.expired` → `expirado` y `pago.caducado`;
  - fallo pasajero a mitad (una excepción inyectada tras conceder) → 500, nada aplicado, evento en `error` con `intentos` y `ultimo_error`; la repetición lo completa (US2.5, FR-018);
  - el evento guarda solo los campos de data-model (sin cuerpo ni firma, FR-015);
  - sin secreto de avisos → 503; con `PAGOS_ACTIVOS=no` y credenciales → se procesa (FR-048); con el área apagada → 404;
  - la ruta no exige sesión, Origin ni CSRF.

  Evidencia (2026-12-21): `test_pagos_webhook.py` con 24 casos (17 pruebas; la firma en seis variantes, también el cuerpo vacío, y la configuración en tres), más un cobro de un pago anulado que se aplica con `pago_cerrado` (FR-023), un aviso del otro entorno con la incidencia `entorno` y el error sin secretos en `ultimo_error`; todos correctos
- [X] T039 [P] [US2] Añadir las plantillas `cuota_alta` («Ya eres socio de la Asociación Peñasagra») y `cuota_renovacion` («Hemos renovado tu cuota») a `backend/app/correo/plantillas.py` (R19), en texto y HTML, con el número, la modalidad, la vigencia en Europe/Madrid, el importe y los enlaces a Mi perfil y a Mis pagos, sin referencias de Stripe ni datos de tarjeta; probarlas en `backend/tests/test_correo.py`. Hecho: «Ver mi carnet» lleva al inicio del área, donde está el carnet (014); solo hechos, sin frases de cortesía. Evidencia: 8 casos nuevos (las dos plantillas, con la fecha en hora peninsular, y `importe_en_euros` en seis importes) y las dos entran en la prueba común de texto, HTML y escape

### Implementation for User Story 2

- [X] T040 [US2] Implementar en `backend/app/services/pagos.py` `procesar_aviso(db, aviso, pasarela, ajustes, ahora)` (R6): `INSERT … ON CONFLICT` y `FOR UPDATE` del evento con `data-model.md` `EventoStripe.stripe_event_id`, `EventoStripe.tipo`, `EventoStripe.objeto_id`, `EventoStripe.modo_real`, `EventoStripe.estado`, `EventoStripe.intentos`, `EventoStripe.procesado_en` y `EventoStripe.pago_id`; salida inmediata si ya está `procesado` o `ignorado`; comprobación del entorno (incidencia `entorno`); reparto por tipo. Hecho: sin el argumento `pasarela`, porque aplicar el aviso no llama a Stripe (el recibo llega con la consulta, US3); `registrar_error_aviso` deja el aviso en `error` en otra transacción con `ON CONFLICT … DO UPDATE` que no toca uno ya `procesado`
- [X] T041 [US2] Implementar `aplicar_cobro(db, sesion, pasarela, ajustes, ahora, evento_id=None)` (R7, R8):
  - localizar y bloquear el pago por los metadatos (o `pago_desconocido`); salir si el cobro ya está aplicado (`duplicado` si las referencias difieren); `procesando` con `unpaid`;
  - las seis comprobaciones con su incidencia;
  - registrar siempre el dinero: `data-model.md` `Pago.estado`, `Pago.cobrado_centimos`, `Pago.pagado_en`, `Pago.stripe_payment_intent_id` y `Pago.stripe_checkout_id`, con `pago_cerrado` si estaba cerrado;
  - conceder solo si todo coincide y la cuenta está activa (`cuenta_no_activa` si no), con `conceder_anualidad(origen="stripe", pago_id=…, importe_centimos=cobrado)` dentro de un `SAVEPOINT` (`concesion_fallida` si lanza `Conflicto`), y rellenar `data-model.md` `Pago.socio_id`;
  - encolar el correo con `clave_unica="pago-<id>-confirmacion"` y auditar `pago.confirmado`.

  Implementar también `marcar_caducado(db, sesion, origen)` (R10): solo un pago `pendiente` o `procesando` pasa a `expirado`

  Hecho: `aplicar_cobro(db, sesion, ajustes, ahora, evento_id)`, también sin `pasarela`. Además de los metadatos y la referencia, localiza el pago por su `cs_…`. `pago_cerrado` no impide conceder (FR-023: «se aplica si todo lo demás coincide»). La auditoría `pago.confirmado` lleva la anualidad o las incidencias abiertas y `en_revision`
- [X] T042 [US2] Implementar `POST /api/stripe/webhook` en `backend/app/api/stripe_webhook.py` (R6): manejador `async def` que lee el cuerpo en bruto (413 por encima de 256 KiB), 503 sin secreto, 400 `{"error": "Firma no válida."}` con `FirmaInvalida`, y el procesamiento con `run_in_threadpool` en una sesión propia; ante una excepción, `rollback`, el evento en `error` en otra transacción y 500; 200 `{"recibido": true}` solo tras el commit (FR-022). Hecho: el cuerpo se lee por trozos y se corta al pasar de 256 KiB (también si `Content-Length` ya lo anuncia), antes de comprobar la configuración y la firma
- [X] T043 [US2] Ampliar `frontend/scripts/verificar-area-pagos.mjs` con los avisos firmados por el script (HMAC-SHA256 con el secreto ficticio, `node:crypto`) enviados a `/api/stripe/webhook` a través de Caddy: un pago sembrado con su `cs_…` pasa a `pagado` con anualidad, socio y correo (comprobados por SQL y en Mailpit); el mismo aviso repetido no cambia nada; uno con la firma alterada da 400 sin efecto. Evidencia (2026-12-21): 15/15 OK con US1; el correo «Ya eres socio de la Asociación Peñasagra» llega a Mailpit una sola vez; la firma alterada y la de otro secreto dan 400 «Firma no válida.» sin registrar el aviso; la limpieza retira también las incidencias, su auditoría y los avisos de la pasada
- [X] T044 [US2] Seguimiento de US2 en los tres documentos; commit `feat(015): avisos de Stripe y concesión de la anualidad una sola vez (US2)`

---

## Phase 5: User Story 3 — Volver de Stripe y ver «Verificando el pago» (P1)

**Goal**: la página de resultado consulta el pago con esperas crecientes hasta un estado final,
nunca activa nada por sí misma y responde 404 para un pago ajeno.

**Independent Test**: la página de un pago pendiente muestra «Verificando el pago»; tras el aviso
firmado pasa a «Pago confirmado» con el número; con el pago de otra cuenta, «No encontramos ese
pago».

### Tests for User Story 3

- [X] T045 [P] [US3] Escribir `backend/tests/test_pagos_consulta.py` (parte de US3):
  - `GET /api/area/yo/pagos/{id}`: 404 para un pago de otra cuenta o inexistente (FR-028), 401 sin sesión;
  - pendiente con sesión: consulta al doble como mucho una vez cada 5 s por pago aunque haya varias peticiones (`consultado_en`); `complete` → aplica el cobro con las mismas reglas; `expired` → `expirado`; Stripe caído → el estado guardado, sin error;
  - el cobro aplicado por la consulta y por el aviso a la vez → una sola anualidad (FR-019);
  - `url_recibo` se rellena tras el commit y, si falla, se reintenta en la siguiente consulta (y lo completa `revisar-pagos`, T065);
  - SC-004: ninguna variante del retorno (otro identificador, pago no cobrado, `cancelado=1`, parámetros añadidos) cambia nada; la respuesta usa el esquema propio, sin la entidad.

  Evidencia (2026-12-21): `test_pagos_consulta.py` con 18 pruebas (24 casos: el identificador no válido en cuatro variantes y el retorno en cuatro), más el área apagada (404), la cookie del panel (401), cinco pestañas a la vez con una sola consulta a Stripe, un recibo que no es `https://` y el aviso que pide el recibo después de responder; con `test_pagos_webhook.py`, 47 correctas. Añade `pago_abierto_id` en el bloque `membresia` de `GET /yo`, también al renovar (FR-030)
- [X] T046 [P] [US3] Añadir a `frontend/tests/area-pagos.test.tsx` el resultado en sus estados: carga, error con Reintentar, sesión caducada (con el destino del resultado), «Verificando el pago» en una región `aria-live="polite"`, «Pago confirmado» con número, vigencia y enlaces al carnet y a Mis pagos, «Pago no completado» con `cancelado=1`, «Sigue pendiente de confirmar» con el correo prometido y el enlace a Mis pagos, y «No encontramos ese pago»

  Evidencia (2026-12-21): 14 pruebas nuevas en `area-pagos.test.tsx` (la dirección de vuelta, qué se ve tras cada respuesta, cuándo se sigue esperando, los estados con en revisión, caducado, anulado, fallido y reembolsado, y el inicio con el pago abierto también al renovar); vitest 740 correctas (700 antes), con los 26 textos nuevos de `TEXTOS` revisados por `ortografia.test.tsx`

### Implementation for User Story 3

- [X] T047 [US3] Implementar `consultar(db, cuenta_id, pago_id, pasarela, ajustes, ahora)` en `backend/app/services/pagos.py` (R10): filtro por `cuenta_id` en la misma sentencia, refresco limitado con `UPDATE … RETURNING` sobre `data-model.md` `Pago.consultado_en`, y el recibo (`data-model.md` `Pago.url_recibo`, solo `https://`) pedido tras el commit con `BackgroundTasks`, también desde el aviso
- [X] T048 [US3] Implementar `GET /yo/pagos/{id}` en `backend/app/api/area_pagos.py` (`requiere_cuenta`, `id` entero) con el esquema `pago_resultado` (estado en palabras, número de socio y fin de la vigencia si se concedió)
- [X] T049 [US3] Implementar `frontend/src/area/pantallas/ResultadoPago.tsx` (R17): consulta con `esperasConsulta()`, se detiene en un estado final o al ocultarse la pestaña y se reanuda al volver; `cancelado=1` solo cambia el texto. Resuelve los cinco estados del área con el componente `Estado` (FR-058). Sin sesión, el estado `sesion_caducada` lleva a entrar con `destino` igual a la dirección del resultado. En `frontend/src/area/pantallas/Inicio.tsx`, con un pago abierto, «Tienes un pago sin terminar» con «Consultar el estado» (FR-030)
- [X] T050 [US3] Ampliar `frontend/scripts/verificar-area-pagos.mjs` con el resultado:
  - un pago pendiente muestra «Verificando el pago»; tras enviar el aviso firmado pasa a «Pago confirmado» con el número, en menos de 10 s (SC-002);
  - sin confirmación, «Sigue pendiente de confirmar» al agotar la espera, con `page.clock` para no esperar un minuto;
  - `cancelado=1` muestra «Pago no completado» y el pago no cambia;
  - el pago de otra cuenta muestra «No encontramos ese pago»;
  - retorno sin sesión desde un enlace de `page.setContent` (otro origen): pide entrar y, tras entrar, vuelve a la consulta del mismo pago (FR-031);
  - el resultado en cada estado y el inicio del área con «Tienes un pago sin terminar» y «Consultar el estado», con axe a 0 y sin desbordamiento a 360, 768, 1024 y 1440 px.
  Evidencia (2026-12-21): 24 OK y salida 0 (US1, US2 y US3). «Pago confirmado» 0,8 s después del aviso, con el n.º 0004; «Sigue pendiente de confirmar» tras 11 consultas con el reloj simulado; `cancelado=1` con una sola consulta y el pago sin cambios; vuelta desde `page.setContent` con sesión (se ve el resultado) y sin ella (entra y vuelve a `?pago=…&cancelado=1`); axe 0 y sin desbordamiento en el inicio y en cinco estados del resultado a 360, 768, 1024 y 1440 px; datos restaurados
- [X] T051 [US3] Seguimiento de US3 en los tres documentos; commit `feat(015): retorno de Stripe y consulta del estado del pago (US3)`

---

## Phase 6: User Story 4 — Renovar sin perder días (P1)

**Goal**: el pago en línea respeta las reglas de fechas de la 014 en el instante de la
confirmación y conserva el número de socio.

**Independent Test**: un socio vigente hasta una fecha paga la renovación y la anualidad nueva
empieza exactamente en esa fecha; un socio caducado la empieza al confirmarse.

### Tests for User Story 4

- [X] T052 [P] [US4] Ampliar `backend/tests/test_pagos_consulta.py` con la renovación (SC-005):
  - socio vigente → `cuota_renovacion`; la anualidad nueva empieza en el `fin` exacto de la vigente (0 s), dura doce meses, el número no cambia y se encola `cuota_renovacion`;
  - socio caducado → empieza en el instante de la confirmación;
  - la vigente se revoca entre el inicio y la confirmación → empieza en la confirmación (US4.4);
  - un pago de alta cuya cuenta pasa a ser socia por un alta manual antes de confirmarse → correo de renovación (FR-010);
  - cuenta que ya fue socia → finalidad `cuota_renovacion` (US4.5).

  Evidencia (2026-12-21): 5 pruebas nuevas, correctas: la vigente encadena con 0 s de diferencia, doce meses, el mismo número, el correo `cuota_renovacion` y la vigencia nueva en el resultado; tras caducar empieza en la confirmación (igual a `pagado_en`); con la vigente revocada antes de confirmar, también; un alta confirmada tras un alta manual encadena tras ella con correo de renovación y conserva la finalidad `cuota_alta`; con todas las anualidades revocadas, Mi membresía propone `cuota_renovacion` (el caso caducado ya lo cubre `test_pagos_checkout.py`)
- [X] T053 [P] [US4] Añadir a `frontend/tests/area-pagos.test.tsx` el inicio previsto del resumen: la fecha de fin de la vigente para un socio vigente y «el día en que se confirme el pago» en otro caso, y el concepto de renovación

  Evidencia (2026-12-21): la renovación con vigente ya la cubría US1; se añade la renovación tras caducar y el alta («El día en que se confirme el pago.», concepto con «Renovación» o «Alta») y `textoInicio` en hora peninsular; vitest 741 correctas

### Implementation for User Story 4

- [X] T054 [US4] Comprobar y ajustar en `backend/app/services/pagos.py` que `aplicar_cobro` no pasa `inicio_previsto` (R8), que el correo se elige por si el socio se acaba de crear y que `datos_membresia` devuelve el inicio previsto de la 014
  Comprobado (2026-12-21), sin cambios en el código: `_conceder` no pasa `inicio_previsto` (la 014 lo deja sin comprobar), `alta` se decide por si la cuenta tenía socio justo antes de conceder y `datos_membresia` devuelve `inicio_siguiente` de la 014; lo demuestran las pruebas de T052
- [X] T055 [US4] Ampliar `frontend/scripts/verificar-area-pagos.mjs` con un socio vigente: el resumen muestra la fecha de inicio; tras el aviso firmado, el resultado muestra la vigencia nueva y el mismo número
  Evidencia (2026-12-21): 26 OK y salida 0; el resumen de un socio vigente dice «Cuota anual de socio · Base · Renovación» y «El <fin de la vigente>, cuando termina tu anualidad vigente.»; tras el aviso, «Pago confirmado» con el mismo número, la anualidad empieza en el fin exacto de la vigente, la vigencia mostrada es la de la anualidad nueva y el correo es `cuota_renovacion`
- [X] T056 [US4] **Punto de control del MVP**: pytest completo, ruff, vitest, typecheck, build, `verificar-area-pagos.mjs` (US1–US4), `verificar-area-membresia.mjs`, `verificar-area-cuentas.mjs` y `verificar-rutas.mjs`; con `AREA_ACTIVA=no`, las rutas nuevas y el webhook en 404
  Evidencia (2026-12-21): pytest **1102 passed** (2 avisos de pydantic sobre un alias en las dos pruebas que lanzan varios hilos a la vez, del arranque concurrente, no del código de la 015); ruff correcto (175 archivos); vitest 741; typecheck; build (`index` 304,97 kB, `Area` 71,51 kB); `verificar-area-pagos.mjs` 26/26; `verificar-area-membresia.mjs` 51/51; `verificar-area-cuentas.mjs` 57/57; `verificar-rutas.mjs` 82/84 con el área encendida y 82/84 apagada (los 2 fallos conocidos de `/noticias`). `API_AREA` suma `/api/area/yo/membresia` y `/api/area/yo/pagos/1` (401), `POST /api/area/yo/checkout` (403 sin Origin) y `POST /api/stripe/webhook` (503 sin configuración, 400 con ella); con `AREA_ACTIVA=no`, todas en 404. Mis pagos y las rutas del panel entran en `API_AREA` con US5, US7 y US8, cuando existan
- [X] T057 [US4] Seguimiento de US4 y del MVP en los tres documentos; commit `feat(015): renovación en línea sin perder días (US4)`

**Checkpoint**: MVP listo (inicio del pago, confirmación por aviso, resultado y renovación).

---

## Phase 7: User Story 5 — Consultar mis pagos y mis recibos (P2)

**Goal**: Mis pagos lista los pagos propios, paginados, con su estado en palabras y «Ver recibo».

**Independent Test**: una cuenta con pagos en varios estados los ve todos, del más reciente al
más antiguo, y el de otra cuenta no aparece.

### Tests for User Story 5

- [X] T058 [P] [US5] Ampliar `backend/tests/test_pagos_consulta.py` con `GET /api/area/yo/pagos`: orden, paginación (`limite` de 1 a 100, `desplazamiento`, `total`), estado en palabras de cada caso de data-model, `url_recibo` solo si existe, solo los de la cuenta, también para una cuenta que ya no es socia, y sin datos de tarjeta, cliente de Stripe ni `clave_idempotencia`
  Evidencia (2026-12-21): 23 pruebas nuevas en el archivo (52 en total, todas superadas): orden y estado en palabras de siete pagos sembrados; paginación 3/3/1 con `total` 7 y un desplazamiento fuera de rango vacío; 5 parámetros no válidos → 400 con «resultados por página» o «página»; solo los propios; una cuenta que ya no es socia ve su historial y su recibo; vacía, 401 sin sesión y 404 con el área apagada; las claves son las de `pago_corredor` sin `membresia` y el cuerpo no lleva `cus_`, `pi_`, `cs_test` (salvo la página de pago del abierto), `price_`, `clave_idempotencia` ni «tarjeta»; los 13 casos de la tabla «Estado en palabras» de data-model, uno a uno
- [X] T059 [P] [US5] Añadir a `frontend/tests/area-pagos.test.tsx` Mis pagos: lista con fecha, concepto, importe y estado; «Ver recibo» con `target="_blank"` y `rel="noopener noreferrer"`; la palabra «factura» no aparece; vacía con «Aún no has hecho ningún pago» y el enlace a Mi membresía; paginación
  Evidencia (2026-12-21): 6 pruebas nuevas (lista con fecha, concepto, importe y estado; «Ver recibo» con `target="_blank"`, `rel="noopener noreferrer"` y la nota «se abre en otra pestaña»; sin «factura»; vacía con «Aún no has hecho ningún pago» y «Ir a Mi membresía»; los cinco estados; el rango «Pagos 1–20 de 45» y los botones de página) y 13 textos nuevos en ortografía: vitest 741 → 760

### Implementation for User Story 5

- [X] T060 [US5] Implementar `listar_propios(db, cuenta_id, limite, desplazamiento)` en `backend/app/services/pagos.py` y `GET /yo/pagos` en `backend/app/api/area_pagos.py` (`requiere_cuenta`), con el esquema `pago_corredor`
  Evidencia (2026-12-21): `listar_propios` cuenta y pagina en la base (`creado_en` y `id` descendentes) y reutiliza `vistas`; `GET /yo/pagos` con `limite` 1–100 (20 por defecto) y `desplazamiento` ≥ 0; lo prueban las de T058. pytest completo **1112 passed** antes de añadir los 13 casos de la tabla, que pasan en su archivo; ruff correcto (175 archivos)
- [X] T061 [US5] Implementar `frontend/src/area/pantallas/MisPagos.tsx` con los cinco estados del área y la paginación, y enlazarla desde el inicio y desde Mi membresía
  Evidencia (2026-12-21): `MisPagos.tsx` con los cinco estados del área, la lista paginada (20 por página, «Más recientes» y «Más antiguos», el foco en el título de la lista al cambiar de página) y el estado vacío; enlazada desde el resumen del inicio («Mis pagos») y desde Mi membresía («Ver mis pagos»); el recibo del resultado también se abre en otra pestaña; typecheck y build correctos (`index` 304,97 kB, `Area` 75,44 kB)
- [X] T062 [US5] Ampliar `frontend/scripts/verificar-area-pagos.mjs` con Mis pagos (pagos sembrados en varios estados, uno con recibo): lista, paginación, «Ver recibo», axe a 0 y sin desbordamiento a los cuatro anchos
  Evidencia (2026-12-21): `verificar-area-pagos.mjs` 30/30 y salida 0, con 23 pagos sembrados (22 cerrados y 1 pagado con recibo): desde el inicio, 20 filas, «Pagos 1–20 de 23», del más reciente al más antiguo, «Ver recibo» con `_blank` y `noopener noreferrer`, sin «factura»; «Más antiguos» muestra 3, deja el foco en el título y se deshabilita; una cuenta sin pagos llega desde Mi membresía al estado vacío; axe 0 y sin desbordamiento a 360, 768, 1024 y 1440 px; datos restaurados. Regresión: `verificar-area-membresia.mjs` 51/51 y `verificar-area-cuentas.mjs` 57/57 (cambió el resumen del inicio); `verificar-rutas.mjs` 83/85 (los 2 fallos conocidos de `/noticias`) con `/api/area/yo/pagos` → 401 en `API_AREA`
- [X] T063 [US5] Seguimiento de US5 en los tres documentos; commit `feat(015): mis pagos y recibos (US5)`

---

## Phase 8: User Story 6 — Retomar o anular un pago sin terminar (P2)

**Goal**: un pago abierto se continúa en la misma página de Stripe o se anula (cerrándolo antes en
Stripe); la baja anula el pago abierto; la orden `revisar-pagos` cierra los pendientes antiguos.

**Independent Test**: un pago abierto se anula, queda «Anulado», no concede nada y permite
iniciar otro en el acto.

### Tests for User Story 6

- [X] T064 [P] [US6] Escribir `backend/tests/test_pagos_anular.py` (R11):
  - anular un pago con sesión: el doble caduca la sesión, el pago pasa a `cancelado`, `pago.anulado` en la auditoría, y se puede iniciar otro (FR-035, SC-009);
  - sin sesión: `cancelado` sin llamar a Stripe;
  - Stripe dice que ya se cobró (`SesionNoCaducable` y sesión pagada) → se aplica el cobro y la respuesta lo muestra confirmado (US6.3);
  - Stripe caído u otro error → 503 «No se ha podido anular el pago. Inténtalo de nuevo.» y el pago sigue abierto (US6.4);
  - 404 para un pago ajeno; 409 «Este pago ya no está abierto.» para uno cerrado; 403 sin Origin o CSRF;
  - baja de la cuenta con un pago abierto: la baja se completa y el pago queda anulado; con Stripe caído, la baja se completa igual y un cobro posterior abre `cuenta_no_activa` (FR-037);
  - la anualidad vigente conserva sus fechas en todos los casos (US6.9).
  Evidencia (2026-12-21): `backend/tests/test_pagos_anular.py`, 26 pruebas (con los casos parametrizados), todas pasan: anular con sesión caduca en el doble, deja `cancelado` con `pago.anulado` (cuenta, causa `anulacion`) y permite un checkout nuevo (201); sin sesión, ninguna llamada a Stripe; ya cobrado → confirmado con el recibo, el correo de alta una sola vez y 409 al repetir; ya caducado en Stripe → `expirado` con `pago.caducado` (origen `anulacion`); 503 con Stripe caído, con rechazo, con `SesionNoCaducable` y la consulta fallida, con la sesión aún abierta y sin pagos configurados, y el reintento funciona; 404 ajeno o inexistente; 409 para expirado, cancelado, fallido, procesando y pagado; 403 sin Origin o CSRF; 401 sin sesión o con la cookie del panel; 400 para ids no válidos; 404 con el área apagada; la baja anula el pago abierto (sistema, causa `baja`), también sin sesión; con Stripe caído la baja se completa y un cobro posterior abre `cuenta_no_activa`; la anualidad vigente no cambia; a Stripe solo van `sesion_id` y `con_recibo`.
- [X] T065 [P] [US6] Escribir `backend/tests/test_pagos_revision.py` (R12): con pagos antiguos en varios estados (cobrado en Stripe, caducado, abierto tras su `expires_at`, sin sesión de más de 23 h y reciente, y un pago cobrado sin `url_recibo`), `revisar-pagos --horas 24` los confirma, caduca o da por fallidos con las mismas reglas; lanzarla dos veces no cambia nada más (FR-036); un fallo de Stripe deja ese pago como estaba y sigue; la salida no tiene datos personales y `procesos` guarda el resultado
  Evidencia (2026-12-21): `backend/tests/test_pagos_revision.py`, 5 pruebas: el escenario completo da revisados 5, confirmados 1, caducados 2, fallidos 1, sin cambios 1 y 2 recibos completados, `procesos.detalle` con esos números y sin datos personales, y una segunda pasada no cambia nada; un fallo de Stripe deja ese pago como estaba, sigue con los demás y guarda «1 pago sin respuesta de Stripe»; con `--horas 1` un pago reciente sin sesión no se da por fallido; un importe distinto deja el pago en revisión con su incidencia; sin pagos también se registra la pasada.
- [X] T066 [P] [US6] Añadir a `frontend/tests/area-pagos.test.tsx` el pago abierto en Mi membresía y en el resultado: «Tienes un pago sin terminar» con modalidad e importe, «Continuar el pago» con la misma `checkout_url`, «Anularlo» con diálogo de confirmación y el error de anulación anunciado
  Evidencia (2026-12-21): `frontend/tests/area-pagos.test.tsx`: 9 pruebas nuevas en «pago sin terminar: continuar o anular (US6.1, FR-033, SC-009)» (acciones en Mi membresía, en el inicio y en «Pago no completado», «Continuar el pago» solo con `https`, «Anularlo» solo si está pendiente, el diálogo con «Anulando…» y «Reintentar», el error con `role=alert` y los tres avisos tras anular) y los títulos del resultado con `tabindex="-1"`; `area-pagos` 68 passed y vitest completo **781 passed** (con 12 textos nuevos en la ortografía).

### Implementation for User Story 6

- [X] T067 [US6] Implementar en `backend/app/services/pagos.py` `anular(db, cuenta_id, pago_id, pasarela, ajustes, ahora)` y `anular_por_baja(db, cuenta_id, pasarela, ajustes, ahora)` (R11), con transacciones cortas y Stripe fuera de ellas
  Evidencia (2026-12-21): `anular` y `anular_por_baja` en `backend/app/services/pagos.py`: bloqueo y commit antes de llamar a Stripe, `_cerrar_en_stripe` fuera de la transacción, `SesionNoCaducable` → se consulta la sesión y se aplica lo que diga Stripe (origen `anulacion`), y `PagoNoAnulado` si sigue abierto o Stripe falla; probado en T064.
- [X] T068 [US6] Implementar `POST /yo/pagos/{id}/anular` en `backend/app/api/area_pagos.py` (`requiere_escritura_cuenta`) y, en `backend/app/api/area_cuenta.py`, llamar a `anular_por_baja` **después** del commit de `POST /yo/baja`, registrando sin propagar cualquier fallo de Stripe
  Evidencia (2026-12-21): `POST /api/area/yo/pagos/{pago_id}/anular` con `requiere_escritura_cuenta` (503 «No se ha podido anular el pago. Inténtalo de nuevo.») y la petición del recibo en segundo plano; `POST /yo/baja` llama a `anular_por_baja` tras su commit y registra sin propagar cualquier fallo. Por Caddy sin Origin, 403 (`verificar-rutas.mjs`).
- [X] T069 [US6] Implementar `revisar_pendientes(db_factory, pasarela, ajustes, horas, ahora)` en `backend/app/services/pagos.py` y la orden `revisar-pagos [--horas 24]` en `backend/app/cli.py` (R12), con una transacción por pago, que completa además el `url_recibo` que falte en los pagos cobrados de los últimos 30 días (R10, R12), y el resultado en `procesos` (`revisar-pagos`); probar la orden en `backend/tests/test_cli.py` (ayuda y salida sin credenciales: «Los pagos no están configurados.» y código distinto de 0)
  Evidencia (2026-12-21): `revisar_pendientes` (una sesión por pago, recibos de los últimos 30 días, resultado en `procesos` `revisar-pagos`) y la orden `revisar-pagos [--horas 24]` (de 0 a 720 horas); `test_cli.py` +2: la ayuda muestra `--horas`, `-1`, `721` y `muchas` salen con código 2, y sin credenciales «Los pagos no están configurados.» con código 1 y sin fila en `procesos`.
- [X] T070 [US6] Completar `frontend/src/area/pantallas/Membresia.tsx`, `ResultadoPago.tsx` e `Inicio.tsx` con el pago abierto (P26): «Continuar el pago» con `window.location.assign`, «Anularlo» con el `Dialogo` existente (foco atrapado y Esc) y el resultado anunciado; tras anular, las modalidades vuelven a estar disponibles
  Evidencia (2026-12-21): Mi membresía, el inicio y `ResultadoPago.tsx` con `AccionesPagoAbierto` (`frontend/src/area/componentes/PagoAbierto.tsx`); tras anular, el aviso recibe el foco y Mi membresía vuelve a mostrar las modalidades. typecheck y build correctos (`index` 304,97 kB, sin cambios; `Area` 79,85 kB).
- [X] T071 [US6] Ampliar `frontend/scripts/verificar-area-pagos.mjs` con el pago abierto: «Continuar el pago» navega a la `checkout_url` sembrada (interceptada con `page.route`, sin salir a Stripe); «Anularlo» en un pago sin sesión lo deja «Anulado» en dos pulsaciones y permite empezar otro (SC-009); con una sesión ficticia, Stripe rechaza la clave y se ve «No se ha podido anular el pago» con el pago aún abierto. Mi membresía con el pago abierto y el diálogo «Anularlo» abierto, a 360, 768, 1024 y 1440 px, con axe a 0, sin desbordamiento, el foco atrapado y Esc
  Evidencia (2026-12-21): `verificar-area-pagos.mjs` **38/38**, salida 0, datos restaurados. US6: Mi membresía con el pago abierto (concepto, importe y las dos acciones); el diálogo a 360, 768, 1024 y 1440 px; con el teclado el foco no sale, Esc cierra y vuelve a «Anularlo» sin anular nada; «Continuar el pago» abre la `checkout_url` sembrada (respondida con `page.route`, ninguna petición a otro origen) sin crear otro pago; con la clave ficticia, «No se ha podido anular el pago. Inténtalo de nuevo.» con «Reintentar» y el pago abierto; anular en 2 pulsaciones deja el pago `cancelado` y auditado, con el aviso enfocado y las modalidades de vuelta, y en el acto se puede empezar otro. El pago se anula sin Stripe real: justo antes de la petición, el script retira la sesión del pago, como en un pago que Stripe no llegó a abrir; el cierre en Stripe se prueba con el doble (T064) y en modo de pruebas (T101–T103). Axe 0 y sin desbordamiento a los cuatro anchos. Regresión: `verificar-area-membresia.mjs` 51/51, `verificar-area-cuentas.mjs` 57/57 y `verificar-rutas.mjs` 84/86 con `POST /api/area/yo/pagos/1/anular` → 403 (los 2 fallos conocidos de `/noticias`).
- [X] T072 [US6] Seguimiento de US6 en los tres documentos; commit `feat(015): retomar o anular un pago, baja y revisión de pendientes (US6)`
  Evidencia (2026-12-21): pytest completo **1158 passed** (1 aviso conocido de pydantic), ruff correcto (177 archivos), vitest 781; seguimiento en `docs/socios/ROADMAP.md` §7, `docs/ROADMAP.md` fila 15 y `docs/ESTADO_PROYECTO.md` (015 · US6, siguiente acción y pruebas ejecutadas); `research.md` recoge el origen `anulación` de `pago.caducado`.

---

## Phase 9: User Story 7 — Revisar cuotas y pagos en el panel (P2)

**Goal**: «Cuotas y pagos», su ficha, «Incidencias», el bloque «Cuotas» del resumen y el enlace
desde la ficha del socio, sin ninguna acción que fabrique o cambie pagos.

**Independent Test**: cada filtro y cada indicador coinciden con un recuento independiente de la
base; la exportación es un CSV seguro y auditado.

### Tests for User Story 7

- [X] T073 [P] [US7] Escribir `backend/tests/test_admin_pagos.py`:
  - `GET /api/admin/area/pagos`: cada filtro (`desde`, `hasta`, `pagado_desde`, `pagado_hasta`, `q` por nombre, apellidos, correo, número de socio e identificador, `cuenta`, `finalidad` y `cuota`, `plan`, `estado` y los derivados `abierto`, `en_revision` y `cobrado`, `con_incidencia`) y sus combinaciones dan el mismo `total` y las mismas filas que una consulta SQL independiente (SC-007); orden y paginación; 400 con la etiqueta para `desde > hasta` o un `limite` fuera de rango;
  - una cuenta dada de baja aparece anonimizada con su historial completo, también la que nunca fue socia, que se encuentra con `cuenta` (US7.4, ficha §7);
  - `GET /pagos/{id}`: referencias de Stripe, anualidad, avisos (tipo, fecha y resultado) e incidencias, sin secretos ni datos de tarjeta (FR-042);
  - `GET /pagos/exportar`: UTF-8 con BOM y `;`, las columnas de R22 (sin correo, cliente ni `pi_…`), celdas con `=`, `+`, `-` o `@` neutralizadas y la auditoría `pagos.exportados` con los filtros sin `q` y las filas (FR-043);
  - incidencias: primero las abiertas, filtros; resolver con nota de 3 a 500 caracteres (400 «nota» si no), `version` (409 si no coincide o ya está resuelta), auditoría `incidencia.resuelta` y el pago sin cambios (FR-044);
  - resumen: el bloque `cuotas` del periodo y cada indicador reproduce su total con el `filtro` que trae, también «por administración» con `GET /socios?admin_desde=…&admin_hasta=…` (FR-046);
  - la ficha del socio incluye `pago_id` en las anualidades `stripe` (US7.9);
  - el OpenAPI no tiene `POST`, `PATCH`, `PUT` ni `DELETE` sobre `/api/admin/area/pagos*`, salvo `POST /incidencias/{id}/resolver` (FR-045);
  - aislamiento: una cookie de corredor da 401 en las rutas del panel y una de administrador da 401 en `/api/area/yo/*` (FR-055).
  Evidencia (2026-12-21): `backend/tests/test_admin_pagos.py` **64 passed** (31 funciones, varias parametrizadas): once pagos de cinco cuentas (una dada de baja) en todos los estados; cada filtro y sus combinaciones contra un recuento SQL independiente; orden estable entre páginas; 400 nombrando el campo («hasta», «cobrado hasta», «resultados por página»…), también en la exportación sin auditarla; ficha con referencias, anualidad, avisos e incidencias y sin secretos; CSV con las filas exactas, fórmulas neutralizadas y un único `pagos.exportados` sin el texto buscado; incidencias (orden, filtros, resolver, 409, 400, 404, 403 sin Origin o CSRF); cada indicador de `cuotas` reproduce su total en su listado (también `admin_desde`/`admin_hasta` en socios, sin contar una anualidad revocada); `pago_id` en la ficha del socio; el OpenAPI sin rutas que escriban pagos; aislamiento de cookies, 401 sin sesión, 404 con el área apagada y `/api/content` sin pagos. `test_admin_socios.py` 113 passed con los campos aditivos (`pago_id`, `cuotas`).
- [X] T074 [P] [US7] Añadir a `frontend/tests/area-pagos.test.tsx` el panel: carga, vacío, error con Reintentar y sesión caducada en `Pagos`, `FichaPago` e `Incidencias` (FR-058); filtros de `Pagos` leídos de la consulta, columnas de US7.1 (importe cobrado solo si difiere), alerta de incidencia, ficha del pago sin botones de escritura, diálogo de «Resolver» con la nota obligatoria, bloque «Cuotas» del resumen con enlaces filtrados y «Ver pago» en la ficha del socio
  Evidencia (2026-12-21): 31 pruebas nuevas en `frontend/tests/area-pagos.test.tsx` (vitest **812**): filtros de `Pagos` en la dirección (ida y vuelta, derivados, valores desconocidos descartados, fechas al revés), aviso del filtro por cuenta, columnas de US7.1 con el cobrado solo si difiere, alerta y reembolso, baja sin enlace, tabla sin controles de escritura, vacío, carga con «Exportar CSV» desactivado, diálogo de exportar y nombre del archivo, 401 → `sin_sesion` en las tres rutas; ficha del pago (referencias con «Copiar», anualidad, avisos, recibo en otra pestaña, solo botones de copiar, en revisión, sin referencias); incidencias (filtros, filas, «Resolver» solo en las abiertas, nota de 3–500, diálogo con el error enlazado, aviso tras un 409); bloque «Cuotas» con sus enlaces que cada listado lee igual (SC-006) y su posición en el resumen; `admin_desde`/`admin_hasta` en socios; «Ver pago» y «Ver pagos»; nombres de las acciones auditadas. El error con «Reintentar» es el `ErrorCarga` común (probado en la 013).

### Implementation for User Story 7

- [X] T075 [US7] Implementar en `backend/app/services/pagos.py` `listar_panel(db, filtros, ahora)` (filtros en SQL, derivados de data-model, `total` real), `ficha_panel`, `exportar_csv` (R22, con `membresia.celda_segura`), `listar_incidencias`, `resolver_incidencia` con `data-model.md` `IncidenciaPago.estado`, `IncidenciaPago.nota_resolucion`, `IncidenciaPago.resuelta_por`, `IncidenciaPago.resuelta_en` e `IncidenciaPago.version`, y `resumen_cuotas(db, desde, hasta, ahora)` (R16). Añadir a `listar_socios` de `backend/app/services/membresia.py` los filtros `admin_desde` y `admin_hasta` (socios con alguna anualidad `manual` o `cortesia` registrada en el periodo)
  Evidencia (2026-12-21): `listar_panel`, `ficha_panel`, `exportar_csv`, `listar_incidencias`, `resolver_incidencia` y `resumen_cuotas` en `backend/app/services/pagos.py`, todo filtrado en SQL; `admin_desde`/`admin_hasta` y `resumen_administracion` en `membresia.py`. Probado por T073. Ajustes documentados: el CSV separa importe esperado y cobrado (R22), la auditoría de la exportación usa la entidad `exportacion` como la 014 (R20) y «En revisión» incluye el cobro sin anualidad y sin incidencias (data-model).
- [X] T076 [US7] Implementar en `backend/app/api/admin_area_pagos.py` `GET /pagos`, `GET /pagos/exportar`, `GET /pagos/{id:int}` (con el convertidor, para que `exportar` y `configuracion` de T088 nunca caigan en él), `GET /incidencias` y `POST /incidencias/{id}/resolver` (lectura con `requiere_admin`, escritura con `requiere_escritura`); ampliar `GET /resumen` en `backend/app/api/admin_area_socios.py` con el bloque `cuotas` y `GET /socios` con `admin_desde`/`admin_hasta`; añadir `pago_id` a `anualidad_panel` en `backend/app/schemas/area_membresia.py`
  Evidencia (2026-12-21): rutas de `backend/app/api/admin_area_pagos.py` (`pago_id` con `Path(ge=1)`, así que `exportar` nunca cae en la ficha), `GET /resumen` con `cuotas` y `GET /socios` con `admin_desde`/`admin_hasta`, `pago_id` en `anualidad_panel`. Probado por T073; `verificar-rutas.mjs` comprueba sin sesión las cuatro lecturas (401) y resolver (403).
- [X] T077 [US7] Implementar el panel en `frontend/src/components/admin/area/`: `Pagos.tsx` (filtros en la URL, tabla, paginación y «Exportar CSV» con confirmación), `FichaPago.tsx` (datos, referencias de Stripe con «Copiar», anualidad enlazada al socio, avisos e incidencias, solo lectura) e `Incidencias.tsx` (filtro de estado y «Resolver» con un diálogo de nota), las tres con los estados de carga, vacío, error con Reintentar y sesión caducada (FR-058); ampliar `Resumen.tsx` con el bloque «Cuotas» y sus enlaces, `FichaCuenta.tsx` con «Ver pagos» (`/admin/area-penasagra/pagos?cuenta=<id>`), `FichaSocio.tsx` con «Ver pago» y `Socios.tsx` con `admin_desde`/`admin_hasta` leídos de la URL. Estilos en `frontend/src/styles/area.css`
  Evidencia (2026-12-21): `Pagos.tsx`, `FichaPago.tsx` e `Incidencias.tsx` nuevos; `Resumen.tsx` (bloque «Cuotas del periodo»), `FichaCuenta.tsx` («Ver pagos de esta cuenta»), `FichaSocio.tsx` («Ver pago»), `Socios.tsx` (`admin_desde`/`admin_hasta` con su aviso y «Quitar este filtro»), `lib/api.ts`, `lib/formato.ts` y estilos al final de `styles/area.css` (`globals.css` y `ajustes.css` intactos). typecheck y build correctos: `index` 304,99 kB (sin cambios apreciables), `AreaAdmin` 103,71 kB.
- [X] T078 [US7] Ampliar `frontend/scripts/verificar-area-pagos.mjs` con el panel (sesión de `verificacion015`): listado con filtros, ficha, descarga y contenido del CSV, resolver una incidencia, enlaces del resumen con el mismo total que el listado y «Ver pago» desde la ficha del socio. A 360, 768, 1024 y 1440 px, con axe a 0 y sin desbordamiento: el listado con filtros, la ficha del pago, «Incidencias» con el diálogo «Resolver» abierto (foco atrapado y Esc), el Resumen con el bloque «Cuotas» y la ficha del socio con «Ver pago». Ejecutar `verificar-panel.mjs --comparar capturas/panel-antes-015.json` y `verificar-panel-aa.mjs`
  Evidencia (2026-12-21): `verificar-area-pagos.mjs` **45/45**, salida 0, datos restaurados (también la exportación auditada). US7: búsqueda (33), «Cobrados» (5) y «Con incidencia abierta» (1) con el mismo total que la base y la dirección que los conserva al recargar; ninguna acción de escritura; ficha con «Copiar» al portapapeles y anunciado; CSV `pagos-2026-12-21.csv` con BOM, cabecera, 33 filas y la fórmula neutralizada, un único `pagos.exportados` sin el texto buscado; «Resolver» con el foco atrapado y Esc a los cuatro anchos, sin nota no se envía, con ella queda resuelta (versión 2) y el pago sigue `pagado` sin anualidad; las cuatro tarjetas de «Cuotas» abren su listado con el mismo total; «Ver pago» y «Ver pagos». Axe 0 y sin desbordamiento a 360, 768, 1024 y 1440 px en el listado, los pagos de una cuenta, las dos fichas del pago, «Incidencias» con el diálogo, el resumen y la ficha del socio. `verificar-panel.mjs --comparar capturas/panel-antes-015.json` 3/3 y `verificar-panel-aa.mjs` 96 vistas sin incumplimientos. Regresión: `verificar-area-membresia.mjs` 51/51, `verificar-area-cuentas.mjs` 57/57 y `verificar-rutas.mjs` 89/91 (los 2 fallos conocidos de `/noticias`).
- [X] T079 [US7] Seguimiento de US7 en los tres documentos; commit `feat(015): cuotas, pagos e incidencias en el panel (US7)`
  Evidencia (2026-12-21): pytest completo **1222 passed** (sin avisos), ruff correcto (178 archivos), vitest 812; seguimiento en `docs/socios/ROADMAP.md` §7, `docs/ROADMAP.md` fila 15 y `docs/ESTADO_PROYECTO.md` (015 · US7, siguiente acción y pruebas ejecutadas); `research.md` (R20 y R22) y `data-model.md` («En revisión») recogen los ajustes de la implementación.

---

## Phase 10: User Story 8 — No activar nada si el cobro no coincide (P2)

**Goal**: cada discrepancia registra el dinero sin conceder nada y abre su incidencia; la persona
ve «Pagado · en revisión» y puede empezar otro pago.

**Independent Test**: un aviso firmado con otro importe deja el pago cobrado, sin anualidad, y
una incidencia `importe` con lo esperado y lo recibido.

### Tests for User Story 8

- [X] T080 [P] [US8] Escribir `backend/tests/test_pagos_discrepancias.py` (SC-006): importe, moneda, plan, finalidad, titular (cuenta y cliente), sesión distinta, pago desconocido, entorno, cuenta suspendida y dada de baja, pago cerrado (anulado o caducado, que sí concede), concesión fallida por solape y cobro duplicado. En cada caso: nada concedido salvo donde la spec lo indica, la incidencia con su tipo, `esperado` y `recibido`, un solo `incidencia.abierta` aunque el aviso se repita (FR-017), la membresía suspendida sigue suspendida con la anualidad concedida, y el pago en revisión no impide iniciar otro
  Evidencia (2026-12-21): `backend/tests/test_pagos_discrepancias.py` con **21 pruebas** (13 funciones), en verde: importe, moneda, plan, finalidad y titular (cuenta y cliente) con el dinero registrado, sin socio, anualidad, carnet ni correo, la incidencia con `esperado`, `recibido` y `sesion`, y un solo `incidencia.abierta` aunque el aviso se repita o llegue con otro identificador; operación distinta de la registrada (no se sustituye); varias discrepancias, una incidencia por tipo; pago desconocido (sin pago ni cuenta) y sesión sin cobro (nada); entorno en los dos sentidos (ignorado y sin tocar el pago); cuenta suspendida y dada de baja (con Stripe caído al anular); membresía suspendida (concede y sigue suspendida, correo de renovación); pago anulado, caducado y no iniciado (concede y abre `pago_cerrado`); solape simulado tras crear socio, carnet y anualidad (el `SAVEPOINT` lo deshace todo, el contador sigue en 0 y el aviso queda procesado); cobro duplicado con otra operación. El pago en revisión no hace socia (`sin_membresia` en Mi membresía y en `/yo`), deja iniciar otro (201) y, resuelta la incidencia, se lee «revisado». Ajuste del servicio: `cuenta_no_activa` y `concesion_fallida` llevan también la operación (`sesion`) en `datos`, como el resto (data-model `IncidenciaPago.datos`).
- [X] T081 [P] [US8] Añadir a `frontend/tests/area-pagos.test.tsx` «Pagado · en revisión» y «Pagado · revisado por la asociación» en el resultado, Mis pagos y la ficha del pago, sin presentar a la persona como socia por ese pago (FR-040)
  Evidencia (2026-12-21): 9 pruebas nuevas en `frontend/tests/area-pagos.test.tsx`: resultado en revisión y revisado sin «Pago confirmado», número de socio ni carnet (también si llegara un bloque de membresía); Mis pagos con los dos textos; la lista del panel con la pastilla `draft` en revisión y `published` revisado; la ficha revisada sin el aviso; `esperadoRecibido` para los doce tipos, sin el cliente de Stripe del titular, y su línea en la tabla de «Incidencias». vitest **823** en verde y typecheck correcto.

### Implementation for User Story 8

- [X] T082 [US8] Ajustar las pantallas `frontend/src/area/pantallas/ResultadoPago.tsx` y `MisPagos.tsx` y el panel (`Pagos.tsx`, `FichaPago.tsx`, `Incidencias.tsx`) para el pago en revisión y los textos de cada tipo de incidencia (`TEXTOS_INCIDENCIA`), y comprobar que `datos_membresia` permite iniciar otro pago con uno en revisión
  Evidencia (2026-12-21): `ResultadoPago.tsx` añade «Pago revisado por la asociación» (`TEXTOS.pagoRevisado`); `MisPagos.tsx` ya mostraba el estado en palabras y no cambia; `Pagos.tsx` colorea con `en_revision`; `FichaPago.tsx` con un aviso válido para cualquier incidencia y lo esperado/recibido; `Incidencias.tsx` con lo esperado/recibido bajo el detalle y sus textos corregidos (no solo discrepancias; resolver no cambia el pago). Los textos de tipo son los de `TEXTOS_INCIDENCIA` (`tipo_texto`). En el backend, `en_revision` sigue la definición de data-model (falso una vez revisado) y va también en la fila del panel; contratos `area-pagos` y `admin-pagos` actualizados. `datos_membresia` deja iniciar otro pago con uno en revisión (T080, 201). Build: `index` 304,99 kB (sin cambios), `Area` 80,61 kB, `AreaAdmin` 105,40 kB.
- [X] T083 [US8] Ampliar `frontend/scripts/verificar-area-pagos.mjs` con un aviso firmado con otro importe: el resultado muestra «Pagado · en revisión», el panel la incidencia; tras resolverla, «Pagado · revisado por la asociación»
  Evidencia (2026-12-21): `verificar-area-pagos.mjs` **50/50**, salida 0, datos restaurados (0 incidencias, pagos, avisos ni auditorías de incidencias de la pasada). US8: aviso firmado con 15,00 € para un pago de 20,00 € (dos veces) → pago cobrado sin anualidad, socio ni correo y una incidencia `importe`; la persona ve «Pago recibido y en revisión», «Pagado · en revisión» en Mis pagos y puede elegir modalidad otra vez; el panel muestra la ficha en revisión y «Esperado: 20,00 € · Recibido: 15,00 €» en la ficha y en «Incidencias»; tras resolverla, «Pagado · revisado por la asociación» en el panel (sin aviso) y en Mis pagos, y «Pago revisado por la asociación» en el resultado. Axe 0 y sin desbordamiento a 360, 768, 1024 y 1440 px en el resultado en revisión y revisado y en la ficha en revisión. US7 se ajusta: la ficha del pago ya resuelto se revisa como «revisado». Regresión: `verificar-panel.mjs --comparar capturas/panel-antes-015.json` 3/3, `verificar-panel-aa.mjs` 96 vistas sin incumplimientos y `verificar-rutas.mjs` 89/91 (los 2 fallos conocidos de `/noticias`).
- [X] T084 [US8] Seguimiento de US8 en los tres documentos; commit `feat(015): discrepancias e incidencias sin activar nada (US8)`
  Evidencia (2026-12-21): seguimiento en `docs/socios/ROADMAP.md` §7, `docs/ROADMAP.md` fila 15 y `docs/ESTADO_PROYECTO.md` (015 · US8, siguiente acción y pruebas ejecutadas); `research.md` (R7 y R18) y los contratos `area-pagos` y `admin-pagos` recogen los ajustes de la implementación (`en_revision`, `datos` con la operación y lo esperado/recibido en el panel).

---

## Phase 11: User Story 9 — Funcionar sin configuración de pagos (P3)

**Goal**: sin pagos configurados el área lo dice sin errores; el panel muestra el estado de la
configuración; el precio único se edita y se comprueba en Stripe.

**Independent Test**: con los pagos desactivados, Mi membresía muestra la indisponibilidad, no se
puede crear ningún pago y el alta manual funciona; guardar un precio inválido da 409 con el
motivo.

### Tests for User Story 9

- [X] T085 [P] [US9] Ampliar `backend/tests/test_pagos_configuracion.py`:
  - `GET /api/admin/area/pagos/configuracion` en los cuatro estados, sin secretos (FR-050);
  - `PATCH /api/admin/area/planes/{id}` con `stripe_price_unico`: formato (400 «referencia de precio único»), cada comprobación de R14 con su 409, sin credenciales 409, Stripe caído 503, Stripe rechaza la consulta 409, quitar el precio sin llamar a Stripe y cambiar el importe de un plan con precio vuelve a comprobarlo; `plan.actualizado` en la auditoría con el precio;
  - un pago abierto se cobra y se comprueba con el importe con que se inició aunque el plan cambie;
  - con los pagos desactivados: `GET /yo/membresia` indisponible, `POST /yo/checkout` 409 sin crear nada, el alta manual de la 014 funciona y el webhook sigue aplicando cobros (FR-048, SC-008).
  Evidencia (2026-12-21): `test_pagos_configuracion.py` +23 pruebas: configuración en los cuatro estados sin la clave, el secreto ni sus prefijos (y 401 sin sesión, 404 con el área apagada); PATCH con cada comprobación de R14 y su 409 (archivado, recurrente, no en euros, modo real con pagos de pruebas y al revés, otro importe, sin importe fijo), no existe y Stripe rechaza la consulta (409), Stripe caído (503), sin la clave en «desactivados» y «sin configurar» (409), plan sin importe (409 sin consultar), un precio bueno guardado, auditado con el precio y contratable, cambiar el importe de un plan con precio lo vuelve a comprobar, quitar el precio o cambiar otros campos no consulta, versión vieja sin consultar y formatos no válidos (400). Un pago abierto se cobra con sus 20,00 € y su precio aunque el plan pase a 25,00 € (sin incidencia). Con los pagos desactivados: Mi membresía indisponible, checkout 409 sin crear nada ni llamar a Stripe, el aviso del pago ya abierto se aplica y el alta manual da 201. `pytest tests/test_pagos_configuracion.py tests/test_admin_planes.py`: 87 en verde.
- [X] T086 [P] [US9] Adaptar `backend/tests/test_admin_planes.py`: `stripe_price_unico` deja de dar 400 por no editable y pasa a la regla nueva; `stripe_price_recurrente` sigue en 400 hasta la 016
  Evidencia (2026-12-21): `test_admin_planes.py`: `stripe_price_unico` sale de los «no editables» y entra con su formato (`prod_x`, `price_x `, `price_` y un número dan 400 «referencia de precio único»); `stripe_price_recurrente` sigue en 400. Docstring al día.
- [X] T087 [P] [US9] Añadir a `frontend/tests/area-pagos.test.tsx` el editor del plan con «Referencia de precio único» habilitada y su nota, el precio recurrente desactivado y el estado de los pagos en el resumen («Desactivados», «Sin configurar», «Activos · modo de pruebas», «Activos · modo real»)
  Evidencia (2026-12-21): `area-pagos.test.tsx` añade «US9: el editor del plan…» (6 pruebas): el campo editable con su ayuda y sin precio inventado, el recurrente y la renovación automática desactivados, «Pagos en línea: …» en el editor y en el resumen en los cuatro estados sin `sk_`/`rk_`/`whsec_`, el formato como la API y el cuerpo (recortado o nulo), el error junto al campo y el 409 del precio frente al de versión. Se adaptan `area-membresia.test.tsx` (014: el precio único ya no está desactivado; dos campos desactivados) y `ortografia.test.tsx` (ayuda y error nuevos). vitest **831** en verde.

### Implementation for User Story 9

- [X] T088 [US9] Implementar en `backend/app/services/planes.py` la edición de `data-model.md` `PlanSocio.stripe_price_unico` (añadirlo a `EDITABLES`) con la comprobación previa de R14 (`obtener_precio` antes de la transacción y los mensajes 409), y en `backend/app/api/admin_area_planes.py` la traducción a 409 y 503; implementar `GET /pagos/configuracion` en `backend/app/api/admin_area_pagos.py`
  Evidencia (2026-12-21): `planes.py` añade `stripe_price_unico` a `EDITABLES` con el formato de R14 y `comprobar_precio` (fuera de la transacción: valida, versión, importe, clave, `commit` y `obtener_precio`, con los mensajes de R14 y `StripeNoResponde`); `admin_area_planes.py` la llama con `Depends(obtener_pasarela)` y traduce 400/503 (409 por `Conflicto`); `PlanCambioEntrada` admite el precio; `GET /pagos/configuracion` en `admin_area_pagos.py`, antes de `/pagos/{pago_id}`. Ajustes anotados en R14 y en el contrato `admin-pagos`. Ruff limpio.
- [X] T089 [US9] Habilitar «Referencia de precio único» en `frontend/src/components/admin/area/EditorPlan.tsx` con la nota de que se comprueba en Stripe y el motivo del 409, y mostrar el estado de los pagos en `Resumen.tsx` y en el editor
  Evidencia (2026-12-21): `EditorPlan.tsx`: «Referencia de precio único» editable con su ayuda (se comprueba en Stripe), validación del formato junto al campo, `stripe_price_unico` en el cuerpo, `avisoConflicto` (el 409 de versión ofrece «Recargar el plan»; los demás muestran el motivo) y «Pagos en línea: …» leído de `/pagos/configuracion`; `NOTA_PAGO_EN_LINEA` queda para el recurrente y la renovación automática. `Resumen.tsx` ya mostraba el estado (US7). typecheck limpio; build: `index` 304,99 kB (sin cambios), `AreaAdmin` 106,65 kB.
- [X] T090 [US9] Ampliar `frontend/scripts/verificar-area-pagos.mjs`: sin credenciales, guardar un precio en el editor muestra «Sin la clave de Stripe no se puede comprobar el precio.» y el plan no cambia; el resumen muestra «Sin configurar» o «Activos · modo de pruebas» según las variables. El editor del plan con el precio habilitado y con el mensaje de error, a 360, 768, 1024 y 1440 px, con axe a 0 y sin desbordamiento
  Evidencia (2026-12-21): `verificar-area-pagos.mjs` **53/53**, salida 0, datos y API restaurados. US9: con las credenciales ficticias el editor dice «Activos · modo de pruebas» y Stripe rechaza la comprobación de otro precio («Stripe ha rechazado la comprobación del precio. Revisa la clave.»); sin credenciales, «Sin configurar» en el editor y en el resumen, «prod_123» avisado junto al campo sin ningún PATCH y «Sin la clave de Stripe no se puede comprobar el precio.» con el foco en el aviso; el plan no cambia. Axe 0 y sin desbordamiento a 360, 768, 1024 y 1440 px con el error del campo y con el motivo del 409. `verificar-area-membresia.mjs` (014, adaptado: el precio único editable) 51/51. Regresión: pytest completo **1269** (0 avisos), `verificar-panel.mjs --comparar capturas/panel-antes-015.json` 3/3, `verificar-panel-aa.mjs` 96 vistas sin incumplimientos y `verificar-rutas.mjs` 89/91 (los 2 fallos conocidos de `/noticias`).
- [X] T091 [US9] Seguimiento de US9 en los tres documentos; commit `feat(015): pagos sin configurar y precio único comprobado (US9)`
  Evidencia (2026-12-21): seguimiento en `docs/socios/ROADMAP.md` §7, `docs/ROADMAP.md` fila 15 y `docs/ESTADO_PROYECTO.md` (015 · US9, siguiente acción y pruebas ejecutadas); `research.md` (R14) y el contrato `admin-pagos` recogen los ajustes.

---

## Phase 12: Polish & Cross-Cutting Concerns

- [X] T092 [P] Escribir `backend/tests/test_pagos_privacidad.py` (SC-011, FR-053, FR-056, FR-061): `GET /api/content` sin nada de pagos; un recorrido completo (inicio, aviso, consulta, anulación y errores de la pasarela) con `caplog` a nivel `DEBUG`, también del registrador `stripe`, sin la clave ni el secreto de pruebas; los metadatos enviados al doble sin correo ni nombre; la auditoría de pagos sin correos, secretos ni datos de tarjeta
  Evidencia (2026-12-21): `backend/tests/test_pagos_privacidad.py` (2 pruebas) recorre el pago con la pasarela **real** (`PasarelaStripe` y el SDK oficial) y un cliente HTTP falso que responde como Stripe, sin red: alta (cliente, sesión, consulta, aviso firmado y recibo con el cobro expandido, que trae el correo, el nombre y la tarjeta), renovación anulada en Stripe, la clave rechazada al iniciar (503) y al comprobar el precio (409, con la clave en el mensaje de Stripe) y un aviso mal firmado (400), con el registro raíz en DEBUG. **Hallazgo corregido**: a nivel INFO/DEBUG el SDK registraba las peticiones y las respuestas enteras (titular, tarjeta enmascarada y el mensaje con la clave); `app/pagos/stripe.py` fija el registrador `stripe` en WARNING (research R21, ajuste T092) y la prueba lo comprueba (ningún registro de `stripe` y `stripe.log` nulo; antes del ajuste los capturaba). Sin la clave ni el secreto en los registros; lo enviado a Stripe sin correo ni nombre, y los metadatos son exactamente `pago_id`, `cuenta_id`, `finalidad` y `plan`; lo guardado (pagos y avisos) solo con la página del recibo; la auditoría (`pago.iniciado`, `pago.confirmado`, `pago.anulado`…) sin correos, nombres, secretos ni tarjeta; `/api/content` (público y `?admin=1`) sin claves ni referencias de pagos. 37 en verde con `test_pagos_pasarela`.
- [X] T093 [P] Actualizar la documentación: `docs/arquitectura.md` (paquete `app/pagos`, webhook y tablas), `docs/desarrollo.md` (Stripe CLI, `stripe listen`, `.env.stripe-pruebas` y el doble de pruebas), `docs/operacion.md` (variables, clave restringida con sus permisos, alta del webhook con los eventos `checkout.session.completed` y `checkout.session.expired`, `revisar-pagos` y qué hacer con un pago en revisión) y `docs/referencia/03_MAPA_PANTALLAS.md` (las pantallas nuevas del área y del panel)
  Evidencia (2026-12-21): `docs/arquitectura.md` (sección de la 015: pasarela, datos, flujo, API, frontend y verificación; diagrama de procesos con Stripe y el webhook); `docs/desarrollo.md` («Pagos con Stripe en local»: sin Stripe por defecto, el doble, `verificar-area-pagos.mjs`, `.env.stripe-pruebas` con permisos 600, `stripe listen` y `--env-file`); `docs/operacion.md` §17 (variables, clave restringida con sus permisos, por confirmar en R24, alta del webhook con los dos eventos y la versión de la API, precios, `revisar-pagos`, qué hacer con un pago en revisión, secretos y `STRIPE_LOG`; `deploy.sh` ya citaba la §17); `docs/referencia/03_MAPA_PANTALLAS.md` (Mi membresía, resultado, Mis pagos, Cuotas y pagos, ficha del pago, Incidencias y el editor del plan).
- [X] T094 Adaptar `frontend/scripts/verificar-area-membresia.mjs` y `verificar-area-cuentas.mjs` a los enlaces nuevos del inicio y ejecutar `verificar-area-pagos.mjs` completo (sin credenciales y con las ficticias), comprobando que deja los datos y la configuración de `api` como estaban
  Evidencia (2026-12-21): con la imagen reconstruida tras el ajuste del registrador (T092), `verificar-area-pagos.mjs` **53/53** (US1–US9, sin credenciales y con las ficticias), `verificar-area-membresia.mjs` **51/51** (el editor del plan ya espera `[false,true,true]` en los campos de Stripe desactivados: el precio único se edita desde US9) y `verificar-area-cuentas.mjs` **57/57**. Después: 0 cuentas `@example.test`, 0 pagos, 0 incidencias, planes sin importe ni precio, y el entorno de `api` igual que antes (`AREA_ACTIVA=si`, `PAGOS_ACTIVOS=no`, estado `desactivados`).
- [X] T095 Regresión: `verificar-rutas`, `verificar-accesibilidad`, `verificar-panel --comparar capturas/panel-antes-015.json`, `verificar-panel-aa`, `verificar-logo --comparar capturas/logo-antes-015.json` (0 px), `verificar-area-worker` y `verificar-cierre`; capturas `frontend/capturas/despues-015` frente a `antes-015` (44/44 idénticas) y `frontend/capturas/despues-015-area`, con el mismo script y los mismos datos que `antes-015-area`, donde solo cambian los bloques previstos (constitución I)
  Evidencia (2026-12-22): `verificar-rutas` 89/91 (los 2 fallos conocidos de `/noticias`, contenido de la base local: «Peñasagra 2027» y `/noticias/proxima-edicion`, ajenos a la 015); `verificar-accesibilidad`: axe 0 incumplimientos en 25 rutas a 360 y 1440 px y sin desbordamiento de 320 a 1440 px; `verificar-panel --comparar capturas/panel-antes-015.json` 3 OK (las opciones anteriores no se mueven; el grupo añade «Cuotas y pagos» e «Incidencias»); `verificar-panel-aa` 0 incumplimientos en 96 vistas (31 rutas, con pagos, incidencias y el plan); `verificar-logo --comparar capturas/logo-antes-015.json` **0 px** en 90 vistas; `verificar-area-worker` 5/5; `verificar-cierre` 7/7 (configuración y área restauradas). Capturas: `capturas/despues-015` **44/44 idénticas** a `antes-015` (y los 44 `.txt` iguales); `capturas/despues-015-area` frente a `antes-015-area` (16): cambian solo el bloque de membresía del inicio del área, el bloque de cuotas del Resumen, la tarjeta «Pago en línea» del editor del plan y la barra lateral (dos opciones nuevas; a 360 px, «Planes» idéntica). Hallazgo: la pasada de accesibilidad interrumpida antes dejó una clave `area:verificar-carnet:<IP>` en `limites_login` que las pasadas siguientes tomaban por previa; se retiró y la tabla queda vacía.
- [X] T096 Con `AREA_ACTIVA=no`: las tres rutas del área, las del panel y `POST /api/stripe/webhook` en 404; la web pública y el resto del panel como antes (FR-057)
  Evidencia (2026-12-22): `AREA_ACTIVA=no` en `api`, `web` y `worker`. `curl`: `/area-penasagra/membresia`, `/area-penasagra/pagos`, `/area-penasagra/pagos/resultado?pago=1`, `/api/area/yo/membresia`, `/api/area/yo/pagos`, `/api/admin/area/pagos`, `/api/admin/area/pagos/configuracion`, `/api/admin/area/incidencias` y `POST /api/stripe/webhook` (con y sin firma) → **404** `{"error":"No encontrado."}`; `/api/session` → `area:false`. `verificar-rutas` 89/91 «área apagada» (todas las del área y de la API del área en 404 con cabeceras de seguridad; los 2 fallos conocidos de `/noticias`). `verificar-panel --comparar capturas/panel-antes-013.json`: barra lateral como antes del área (7 ventanas con desplazamiento y 1 sin él) y axe 0; `verificar-logo --comparar capturas/logo-antes-013.json`: 0 px en 90 vistas; `capturas/despues-015-apagada` **44/44 idénticas** a `antes-013`. Área encendida de nuevo al terminar (`area:true`, `/area-penasagra/pagos` → 200, `PAGOS_ACTIVOS=no`).
- [X] T097 Secretos y doble fuera de producción: `dc logs api` sin las claves ficticias usadas; `git grep` sin claves con forma real (`sk_live_`, `rk_live_`, `whsec_` seguidos de caracteres que no sean de ejemplo); en la imagen `runtime`, `backend/tests` no existe y `import tests.pasarela_simulada` falla (FR-052, FR-053)
  Evidencia (2026-12-22): con la imagen final, `verificar-area-pagos.mjs` (53/53) recreó `api` 5 veces (sin credenciales y con las ficticias) mientras se recogía el registro de cada contenedor: 516 líneas, con los errores reales de Stripe a la clave ficticia escritos como «Invalid API Key provided: [oculto]», y **0** apariciones de `sk_test_verificacion`, `whsec_verificacion`, `whsec_otro_secreto` o de cualquier cadena con forma de clave (`(sk|rk)_(live|test)_…`, `whsec_…`). `git grep`: solo valores de ejemplo (`sk_test_verificacion`, `sk_live_pruebas_015`, `rk_test_restringida_ficticia`, `whsec_pruebas_015_firma_de_avisos`…), ninguno con forma real. `STRIPE_LOG` no aparece en `compose*.yaml`, `.env.example` ni `deploy.sh`. Imagen `runtime`: `/app/tests` no existe, `import tests.pasarela_simulada` → `ModuleNotFoundError`, `stripe` 17.2.0 con su registrador en WARNING. Al terminar, `api` como estaba (`AREA_ACTIVA=si`, `PAGOS_ACTIVOS=no`, sin clave) y 0 cuentas `@example.test`, pagos, incidencias o claves de límite.
- [X] T098 Pruebas completas finales: pytest, ruff (`check` y `format --check`), vitest, typecheck y build (el fragmento `index` sigue en su tamaño), con los números anotados
  Evidencia (2026-12-22), con los ajustes de convergencia (T105–T110): pytest **1277 passed, 0 avisos** (260 s); ruff `check` y `format --check` sin cambios (181 archivos); vitest **831** (13 archivos); typecheck sin errores; build con `index` en **304,99 kB** (igual que antes de la 015), `Area` 80,61 kB y `AreaAdmin` 106,68 kB. Una primera vuelta dio 1277 con 1 aviso de Pydantic (`UnsupportedFieldAttributeWarning`) en una prueba concurrente: con la traza, FastAPI preparando a la vez el mismo router compartido por varias aplicaciones de prueba (una de cada seis vueltas). Las cuatro pruebas concurrentes de pagos hacen antes una petición sin efectos por la misma ruta (`conftest.preparar_rutas`, research R23): 15 de 15 vueltas limpias con el aviso tratado como error.
- [X] T099 `/speckit-converge` contra spec, plan, research, contratos y estas tareas, y contra BASE_COMUN §10 y la ficha 015 §11; resolver lo que añada
  Evidencia (2026-12-22): `/speckit-converge` con una revisión independiente del código frente a spec (US1–US9, FR-001–FR-061, SC-001–SC-012, casos límite), plan, research R1–R25, contratos y tareas, BASE_COMUN §10 y ficha §11. Seis huecos reales, cada uno comprobado después en el código: **Phase 15 · Convergence (T105–T110)**, todos resueltos con pruebas (el más serio, T105: bloqueos que no releían el pago). El séptimo hallazgo era la falta de evidencia de T095–T098, ya cerrada. Lo demás revisado, conforme: textos, códigos de error, esquemas frente a contratos, filtros y CSV del panel, auditoría, privacidad, área apagada y validador de producción.
- [X] T100 Seguimiento del pulido en los tres documentos; commit `feat(015): pulido, documentación y regresión`
  Evidencia (2026-12-22): `docs/socios/ROADMAP.md` §7 (fila 015), `docs/ROADMAP.md` (fila 15) y `docs/ESTADO_PROYECTO.md` (pulido, `converge`, siguiente acción y dos filas de «Pruebas ejecutadas») al día; commit `feat(015): pulido, documentación y regresión` en la rama, sin push.

---

## Phase 13: Validación con Stripe en modo de pruebas (bloqueada por el propietario)

**Purpose**: SC-010 y R24. Sin esta fase la feature queda «a falta de la validación en modo de
pruebas», sin declararla terminada. Nunca se hace un cargo real.

- [X] T101 Pedir al propietario, sin que comparta nada por el chat:
  - en su cuenta de Stripe en **modo de pruebas**: dos precios de pago único en euros (Base y Colaborador) y una clave restringida o secreta de pruebas;
  - Stripe CLI instalado, `stripe login` y `stripe listen --forward-to localhost:8080/api/stripe/webhook` en marcha;
  - `.env.stripe-pruebas` en la raíz, con permisos 600, con `PAGOS_ACTIVOS=si`, `STRIPE_SECRET_KEY` y `STRIPE_WEBHOOK_SECRET` (el que imprime `stripe listen --print-secret`).
  Evidencia (2026-12-22): se usa el *sandbox* de la asociación en Stripe. Nada de lo que sigue pasó por el chat.
  - Stripe CLI 1.57.0, instalado con Homebrew; `stripe login` hecho por el propietario.
  - Dos precios de pago único en euros, con los importes de prueba que dio el propietario: «Cuota Base (pruebas)», 10,00 €, y «Cuota Colaborador (pruebas)», 12,00 €. Se crearon con la CLI y llevan esos apodos.
  - Una clave restringida de pruebas creada por el propietario. La primera que pegó era `rk_live_`: se detectó solo por su prefijo, sin leerla, y la cambió por una `rk_test_`.
  - `.env.stripe-pruebas`: permisos 600 e ignorado por Git. `PAGOS_ACTIVOS` y el secreto de `stripe listen --print-secret` se escribieron sin mostrarlos, y la clave la pegó el propietario.
  - `stripe listen` lo lanza y lo para el propio script.
- [X] T102 Con el archivo preparado (comprobar solo que existe, sus permisos y `git check-ignore`, sin leerlo): `dc --env-file .env.stripe-pruebas up -d api`; importes de prueba en los planes y sus precios guardados desde el panel, comprobados contra Stripe; `verificar-area-pagos.mjs --stripe` con la tarjeta `4242 4242 4242 4242`: alta, renovación anticipada, abandono y anulación, caducidad (`stripe checkout sessions expire`), aviso repetido (`stripe events resend`) y `revisar-pagos --horas 0` dos veces. Comprobar en Stripe que los metadatos y el cliente no llevan correo ni nombre, y anotar las versiones confirmadas (R1)
  Evidencia (2026-12-22): `verificar-area-pagos.mjs --stripe` **21/21** con la tarjeta 4242, a través de Caddy, con `stripe listen --latest` y la API en `activos_pruebas`.
  - **Hallazgo**: con la API fijada, Stripe rechazaba la sesión porque ya no admite `payment_method_types`. Ahora se usa `allowed_payment_method_types: ["card"]` en `app/pagos/stripe.py`; `test_pagos_pasarela` y research R1 y R5 están al día.
  - **Precios** desde el panel, con el editor en «Activos · modo de pruebas»:
    - el precio de 12,00 € en el plan de 10,00 € se rechaza: «El precio cobra 12,00 € y el plan, 10,00 €.»;
    - uno inexistente: «No existe ese precio en Stripe.»;
    - Base 10,00 € y Colaborador 12,00 € se guardan con su precio.
  - **Alta**:
    - «Pago confirmado» con el n.º 0001 en 0,1 s desde la vuelta (SC-002);
    - un pago, una anualidad, un socio, un aviso y un correo de alta;
    - «Ver recibo» a pay.stripe.com.
  - **Aviso repetido**: tres `stripe events resend`, respondidos con 200 sin cambiar nada.
  - **Renovación anticipada**:
    - encadenada al fin exacto de la anterior, con el mismo número;
    - llega «Hemos renovado tu cuota»;
    - un tercer intento da 409 «Ya tienes pagada la cuota hasta el 22/12/2028.».
  - **Abandono y anulación**:
    - «Atrás» en Stripe lleva a «Pago no completado»;
    - «Continuar el pago» abre la misma página de Stripe;
    - «Anularlo» deja la sesión `expired` en Stripe, y su aviso no cambia el pago anulado.
  - **Caducidad**: Colaborador 12,00 € y `stripe checkout sessions expire` dejan el pago «Caducado».
  - **Aviso perdido**: con la escucha parada, `revisar-pagos --horas 0` lo confirma (1 confirmado, 1 recibo). La segunda vez revisa 0.
  - **Privacidad** en 5 sesiones y 3 clientes:
    - metadatos solo con `pago_id`, `cuenta_id`, `finalidad` y `plan`, iguales en el cobro;
    - el cliente se crea sin nombre, teléfono ni dirección, y solo con `cuenta_id`;
    - el correo que la persona escribe en la página de Stripe lo guarda Stripe en el cliente; la web no lo envía.
  - **Versiones (R1)**: `stripe` 17.2.0; la API `2026-12-16.endive`, aceptada en todas las llamadas e igual a la de los avisos reenviados (la cuenta tiene por defecto `2025-06-30.basil`); CLI 1.57.0.
  - **Otras comprobaciones**:
    - una pasada anterior, sin `--latest` (avisos con `basil`), también salió completa (21/21);
    - el registro de los 3 contenedores `api` de la pasada tiene 134 líneas, sin claves ni avisos de error;
    - sin errores de JavaScript en nuestras páginas.
  - **Pasadas interrumpidas**: cuatro, todas por fallos del propio script, ya corregidos. El campo del correo de Stripe fijo o ausente en el segundo pago, una espera que contaba vueltas en lugar de segundos, la lectura de la página de Stripe antes de pintarse y la versión de los avisos leída del evento guardado. Las cuatro limpiaron sus datos, y las 3 sesiones que dejaron abiertas en Stripe se cerraron con la CLI.
- [X] T103 Dejarlo como estaba: planes sin importe ni precio, datos de prueba retirados, `api` recreada sin el archivo; anotar los resultados en `docs/ESTADO_PROYECTO.md`. El archivo `.env.stripe-pruebas` es del propietario y no se toca
  Evidencia (2026-12-22): comprobado aparte, tras la última pasada.
  - **Planes**: Base y Colaborador sin importe ni precio, en la versión 1.
  - **Datos de prueba**: 0 cuentas `@example.test`, 0 pagos, 0 avisos, 0 incidencias y 0 socios; el contador de socios en 0.
  - **Restos de la pasada**: `procesos` solo con «correos», 0 claves en `limites_login`, 0 auditorías de planes y 0 correos de pagos; Mailpit sin mensajes de la pasada.
  - **Servicios**: la API en «desactivados», sin el archivo; `stripe listen` parado.
  - **Archivo**: `.env.stripe-pruebas` sin tocar (600).
  - **En Stripe** (solo el *sandbox*) quedan:
    - los dos precios de prueba, para otra validación;
    - los pagos y clientes de prueba, porque los pagos no se pueden borrar.

---

## Phase 14: Cierre

- [X] T104 Retirar la cuenta `verificacion015` (`DELETE FROM administradores WHERE usuario='verificacion015'`) y su contraseña del *scratchpad*; marcar la 015 como ✅ (o «a falta de la validación en modo de pruebas» si T101–T103 siguen bloqueadas) en `docs/socios/ROADMAP.md`, `docs/ROADMAP.md` y `docs/ESTADO_PROYECTO.md`, con el punto de continuidad a la 016; commit `docs(015): cierre`; merge `--no-ff` a `main`. **Sin push**
  Evidencia (2026-12-22):
  - `verificacion015` retirada: `administradores` queda solo con `admin`. Sus 155 sesiones se borraron en cascada, y 1 archivo de prueba quedó con `subido_por` vacío.
  - La contraseña se borró del *scratchpad*.
  - La base queda sin cuentas del área, socios ni pagos.
  - 015 ✅ en los dos roadmaps y en `ESTADO_PROYECTO.md`, con el punto de continuidad en la 016.
  - Merge `--no-ff` a `main`, sin push.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (fase 1)**: hecha.
- **Base (fase 2)**: bloquea todas las historias. Dentro de ella:
  - T005–T009 (dependencia, configuración, modelos y migración) van antes de T010 y de los
    servicios;
  - T011 antes de T012, T013 y T015;
  - T013 y T014 antes de cualquier prueba de las historias.
- **US1 → US2 → US3 → US4** forman el MVP:
  - US2 necesita pagos creados (US1) o sembrados con `pago_pendiente`;
  - US3 reutiliza `aplicar_cobro` (US2);
  - US4 prueba las fechas sobre el aviso (US2) y la consulta (US3).
- **US5**: solo necesita la base; su recorrido del navegador usa el resultado (US3).
- **US6**: necesita `iniciar` (US1), `aplicar_cobro` y `marcar_caducado` (US2) y Mi membresía (US1).
- **US7**: necesita pagos e incidencias (US2); el bloque del resumen usa los filtros del listado.
- **US8**: necesita `aplicar_cobro` (US2) y el panel (US7) para la parte visible.
- **US9**: necesita `contratable` (US1) y el estado de la configuración en el panel (US7).
- **Pulido**: tras todas las historias.
- **Validación con Stripe**: tras el pulido, y solo cuando el propietario lo haya preparado.
- **Cierre**: al final.

### Within Each User Story

- Pruebas primero (deben fallar), después servicio, ruta, pantalla, recorrido en el navegador y
  seguimiento con commit.

### Parallel Opportunities

- Base:
  - T007 y T008 (modelos);
  - T010, T013 y T015 (pruebas y doble);
  - T016 y T017 (servicio y esquemas);
  - T019–T021 (infraestructura);
  - T022–T024 (frontend).

  Todas en archivos distintos.
- En cada historia, las pruebas de pytest y de vitest marcadas [P] van en paralelo.
- US5 es independiente de US6 y de US7 en el backend.

## Parallel Example: User Story 1

```text
Task: "T028 [US1] backend/tests/test_pagos_checkout.py"
Task: "T029 [US1] backend/tests/test_membresia_estado.py (pendiente)"
Task: "T030 [US1] Mi membresía en frontend/tests/area-pagos.test.tsx"
```

## Parallel Example: Base

```text
Task: "T007 models/pagos.py"               Task: "T008 models/cuentas.py y membresia.py"
Task: "T013 tests/pasarela_simulada.py"    Task: "T015 tests/test_pagos_pasarela.py"
Task: "T019 compose*.yaml y .env.example"  Task: "T021 infra/caddy/Caddyfile"
Task: "T022 area/lib/*.ts"                 Task: "T024 panel: secciones.ts y AreaAdmin.tsx"
```

## Implementation Strategy

### MVP primero (US1–US4)

1. Base completa (fase 2) con su punto de control (T026).
2. US1, US2, US3 y US4, cada una con sus pruebas y su commit.
3. **Parar y validar** en T056: pytest, vitest, build, los recorridos del navegador y el área
   apagada.

### Entrega incremental

- Después del MVP: US5 (mis pagos), US6 (retomar, anular, baja y revisión), US7 (panel), US8
  (discrepancias) y US9 (configuración y precio), con su seguimiento tras cada una.
- La fusión a `main` es segura: con `PAGOS_ACTIVOS=no` por defecto los pagos están indisponibles,
  y en producción la API no arranca con los pagos activados sin credenciales con el formato
  correcto.

## Notes

- Cada recorrido del navegador deja los datos de prueba y la configuración de `api` como estaban,
  también el valor de `contadores`. Las filas de prueba se borran por SQL en el orden de sus
  claves ajenas (incidencias, eventos, anualidades, carnets, pagos, socios, cuentas).
- Nada se marca sin evidencia. Si algo no se puede resolver, queda en «Bloqueos» de
  `docs/ESTADO_PROYECTO.md`.
- Sin importes, identificadores de precio ni textos legales inventados: fuera de las pruebas, los
  planes siguen sin importe ni precio y Mi membresía explica que el alta en línea está
  indisponible.

## Phase 15: Convergence

Origen: `/speckit-converge` (T099, 2026-12-22), con una lectura independiente del código frente a
spec, plan, research, contratos y tareas, y cada hallazgo comprobado después en el código.

- [X] T105 Refrescar el pago al bloquearlo (`populate_existing` en los `SELECT … FOR UPDATE` de `backend/app/services/pagos.py`: `_pago_de_sesion`, la transacción C de `iniciar`, `_marcar_fallido`, `_cerrar_en_stripe`, `anular` y `_cuota_abierta` con bloqueo). Con `expire_on_commit=False`, si el pago ya está en la sesión el bloqueo lo devuelve sin releerlo: la consulta del resultado o la anulación vuelven a aplicar un cobro que el aviso ya aplicó (500 por `uq_anualidades_pago_id`), y una segunda pestaña guarda su sesión en un pago ya sustituido. Pruebas deterministas en `backend/tests/test_pagos_concurrencia.py` que cambian el pago desde otra conexión mientras la pasarela responde, per FR-019, FR-011, research R5 y R7, caso límite «dos pestañas» (contradicts)
  Evidencia (2026-12-22): función `_bloquear` (`with_for_update` + `populate_existing`) en los siete bloqueos del pago. `tests/test_pagos_concurrencia.py` (3 pruebas): la primera llamada al doble lanza antes otra petición completa (el aviso, o la otra pestaña). **Sin el ajuste fallan las tres**: consulta y anulación con `UniqueViolation` en `uq_anualidades_pago_id`, y la primera pestaña recibía 201 con la página de un pago ya sustituido. Con él: consulta y anulación responden 200 «pagado» con una anualidad, un correo y un `pago.confirmado`; la primera pestaña recibe 409 «Este pago ya no está abierto.», su sesión se cierra en Stripe y solo queda abierta la del segundo pago.
- [X] T106 Quitar el cliente de Stripe (`cus_…`) de los `datos` de las incidencias en las respuestas del panel (`incidencia_panel` en `backend/app/schemas/area_pagos.py`); prueba con una incidencia `titular` en `backend/tests/test_admin_pagos.py`, per research R15 («nunca se devuelven … el cliente de Stripe», FR-054) y contrato admin-pagos (contradicts)
  Evidencia (2026-12-22): `_datos_incidencia` en `schemas/area_pagos.py`; `test_una_incidencia_de_titular_no_saca_el_cliente_de_stripe`: lista, ficha y resolución sin `cus_`, con la cuenta y la operación; en la base la incidencia lo conserva. Contrato `admin-pagos` (`datos`) actualizado.
- [X] T107 Mostrar el pago sin terminar antes de la indisponibilidad o del bloqueo en Mi membresía (`frontend/src/area/pantallas/Membresia.tsx`) y también con la membresía suspendida en el inicio (`frontend/src/area/pantallas/Inicio.tsx`); vitest en `frontend/tests/area-pagos.test.tsx`, per FR-030, P26, US9.7 y caso límite «suspensión con un pago abierto» (partial)
  Evidencia (2026-12-22): `VistaMembresia` muestra antes el pago abierto; `BloqueMembresia` también con la membresía suspendida. vitest: con los pagos desactivados y con la membresía suspendida, «Tienes un pago sin terminar», «Continuar el pago» y «Anularlo», sin modalidades; en el inicio, suspendida con pago abierto → «Consultar el estado» antes del aviso de suspensión (la prueba anterior decía lo contrario y se corrigió con FR-030).
- [X] T108 Si ningún plan visible se puede contratar, Mi membresía da los pagos por no disponibles, con el mismo aviso y sin botón (`datos_membresia` en `backend/app/services/pagos.py`); prueba en `backend/tests/test_pagos_configuracion.py`, per US9.1 y FR-047 (partial)
  Evidencia (2026-12-22): `datos_membresia` da `pagos_disponibles=false` con el motivo de siempre si ninguna modalidad visible se puede contratar; `test_sin_ninguna_modalidad_con_precio_el_alta_en_linea_esta_indisponible` (sin precios → indisponible; con uno → disponible y la otra con su motivo).
- [X] T109 Elegir «Ya eres socio…» o «Hemos renovado tu cuota.» en la página de resultado según lo ocurrido al confirmarse, como el correo (`alta` en el bloque `membresia` de ResultadoPago: `backend/app/api/area_pagos.py`, contrato `area-pagos`, `frontend/src/area/pantallas/ResultadoPago.tsx`); pruebas en `backend/tests/test_pagos_consulta.py` y vitest, per FR-010 (contradicts)
  Evidencia (2026-12-22): `pagos.concedio_alta` y `membresia.alta` en el resultado (contrato `area-pagos` actualizado); `ResultadoPago.tsx` elige el texto con él. Pytest: el alta normal → `alta: true` y correo `cuota_alta`; iniciado como alta tras un alta manual → `alta: false` y correo `cuota_renovacion`. vitest: el mismo caso dice «Hemos renovado tu cuota.» y no «Ya eres socio».
- [X] T110 Corregir la ayuda de la nota de «Resolver» (`frontend/src/components/admin/area/Incidencias.tsx`): la nota queda en la incidencia con el administrador, y la auditoría registra la resolución sin la nota (research R20), per FR-044 (contradicts)
  Evidencia (2026-12-22): ayuda «Qué se ha comprobado o hecho. Queda en la incidencia junto a tu usuario; la auditoría registra quién la resolvió.» y comentario de cabecera con R20; vitest y ortografía en verde.
