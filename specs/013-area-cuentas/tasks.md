---
description: "Tareas de implementación de la feature 013-area-cuentas"
---

# Tasks: Cuentas de corredor, acceso y armazón del Área Peñasagra

**Input**: documentos de diseño de `specs/013-area-cuentas/` (plan, research R1–R25,
data-model, contratos y quickstart).

**Tests**: incluidos (constitución V): pytest contra PostgreSQL real, vitest (Node, sin jsdom,
`renderToStaticMarkup`), Playwright con axe detrás de Caddy y la API de Mailpit, y regresión
con las referencias previas ya tomadas.

**Convenciones de las tareas**:

- `dc() { docker compose -f compose.yaml -f compose.dev.yaml "$@"; }` para todos los comandos de
  Compose.
- Los campos con restricciones se citan como `data-model.md Entidad.campo`; la regla canónica es
  la del modelo de datos y solo se repite aquí lo que la tarea añade.
- Cada historia termina con su tarea de **seguimiento**: `docs/socios/ROADMAP.md` (§1 y §7),
  `docs/ROADMAP.md` y el punto de continuidad de `docs/ESTADO_PROYECTO.md`, con las pruebas
  ejecutadas y sus resultados, y un commit `feat(013): … (USn)`.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: se puede hacer en paralelo (archivos distintos, sin dependencias pendientes).
- **[Story]**: historia de la spec (US1…US10).

---

## Phase 1: Setup (preparación, ya hecha)

**Purpose**: rama, línea base y referencias previas antes de tocar la cabecera o el panel.

- [X] T001 Crear la rama `013-area-cuentas` desde `main` limpio y apuntar `.specify/feature.json` a `specs/013-area-cuentas`
- [X] T002 Medir la línea base en la rama sin cambios: pytest **399 passed**, vitest **121 passed**, ruff `check` y `format --check` correctos (114 archivos), typecheck correcto y build con `dist/assets/index-*.js` de 296,11 kB (89,89 kB gzip), que sirve de referencia para comprobar que la web pública no crece (R18)
- [X] T003 Tomar las referencias previas con Compose en marcha: `frontend/capturas/antes-013` (44 capturas, 0 con desbordamiento), `frontend/capturas/logo-antes-013.json` (`verificar-logo.mjs --referencia`, 90 vistas), `frontend/capturas/panel-antes-013.json` (`verificar-panel.mjs --referencia`) y `verificar-panel-aa.mjs` (0 incumplimientos en 69 vistas)
- [X] T004 Crear la cuenta temporal del panel `verificacion013` con `crear-admin --password-stdin`; la contraseña queda solo en el *scratchpad* de la sesión, fuera del repositorio (R25)

---

## Phase 2: Foundational (base, bloqueante)

**Purpose**: los cimientos compartidos del área (configuración, tablas, auditoría, cola de
correo y `worker`, sesiones de corredor, conmutador, Caddy, Compose y armazones de frontend).

**⚠️ CRITICAL**: ninguna historia empieza antes de terminar esta fase.

### Backend

- [X] T005 Ampliar `Settings` en `backend/app/core/config.py` (R3, R14, R23): `area_activa` (`si`/`no`, por defecto `no`) con la propiedad `area_encendida`; `area_sesion_dias=30` (P19); los límites `area_acceso_max_intentos`, `area_registro_max` y `area_envios_max`; `correo_transporte` (`smtp`, `memoria` o `ninguno`), `smtp_host`, `smtp_port`, `smtp_usuario`, `smtp_password`, `smtp_seguridad` (`starttls`, `ssl` o `ninguna`) y `correo_remitente`; `condiciones_version` (vacía = «pendiente», FR-005); y un `model_validator` que, en producción con el área encendida, exige SMTP, `CORREO_REMITENTE` y `CONDICIONES_VERSION` con un mensaje en español sin valores secretos
- [X] T006 [P] Crear los modelos `Cuenta`, `SesionCuenta` y `TokenCuenta` en `backend/app/models/cuentas.py`, con las columnas, CHECK e índices de `data-model.md` `Cuenta.id`, `Cuenta.creado_en`, `Cuenta.actualizado_en` (`onupdate`), `Cuenta.correo`, `Cuenta.hash_password`, `Cuenta.nombre`, `Cuenta.apellidos`, `Cuenta.telefono`, `Cuenta.talla_camiseta`, `Cuenta.talla_sudadera`, `Cuenta.acepta_comunicaciones`, `Cuenta.visible_en_listados`, `Cuenta.condiciones_version`, `Cuenta.estado`, `Cuenta.suspendida_en`, `Cuenta.motivo_suspension`, `Cuenta.version`, `SesionCuenta.id`, `SesionCuenta.cuenta_id`, `SesionCuenta.creada_en`, `SesionCuenta.token_hash`, `SesionCuenta.csrf_hash`, `SesionCuenta.expira_en`, `TokenCuenta.id`, `TokenCuenta.cuenta_id`, `TokenCuenta.creado_en`, `TokenCuenta.proposito`, `TokenCuenta.token_hash`, `TokenCuenta.dato` y `TokenCuenta.expira_en`
- [X] T007 [P] Crear los modelos `Correo` y `Proceso` en `backend/app/models/correo.py` (`data-model.md` `Correo.id`, `Correo.cuenta_id`, `Correo.creado_en`, `Correo.enviado_en`, `Correo.destinatario`, `Correo.plantilla`, `Correo.datos`, `Correo.clave_unica`, `Correo.estado`, `Correo.intentos`, `Correo.reclamado_hasta`, `Correo.ultimo_error`, `Proceso.nombre`, `Proceso.ultimo_error` y `Proceso.detalle`) y `Auditoria` en `backend/app/models/auditoria.py` (`data-model.md` `Auditoria.id`, `Auditoria.creado_en`, `Auditoria.actor_tipo`, `Auditoria.actor_id`, `Auditoria.accion`, `Auditoria.entidad`, `Auditoria.entidad_id`, `Auditoria.motivo` y `Auditoria.datos`); registrar los tres módulos en `backend/app/models/__init__.py`
- [X] T008 Escribir la migración `backend/alembic/versions/0011_area_cuentas.py` sobre `0010_reglamento_contacto`: `CREATE EXTENSION IF NOT EXISTS pg_trgm`, las seis tablas con sus CHECK, el índice único de `data-model.md` `Cuenta.correo`, `ix_cuentas_creado_en`, el GIN `ix_cuentas_busqueda`, los parciales `ix_correos_pendientes` e `ix_correos_enviando`, `(cuenta_id, proposito)` en `tokens_cuenta` y `(entidad, entidad_id)` en `auditoria`; `downgrade` completo que borra las seis tablas y conserva la extensión
- [X] T009 [P] Escribir `backend/tests/test_area_migracion.py`: subir y bajar la 0011 sobre una base poblada (`importar_datos`) sin tocar las tablas existentes, y comprobar que la base rechaza un correo con mayúsculas o espacios, un `estado` o una talla fuera de la lista, un `cambiar_correo` sin `dato`, `intentos` negativos, una cuenta activa sin nombre y una suspendida sin `suspendida_en`
- [X] T010 [P] Crear `backend/app/services/auditoria.py` con `registrar(db, actor_tipo, actor_id, accion, entidad, entidad_id, motivo=None, datos=None)` en la misma transacción (R16; `data-model.md` `Auditoria.datos`: sin correos ni secretos) y `listar(db, filtros, limite, desplazamiento)` con `total`
- [X] T011 [P] Crear el paquete `backend/app/correo/` (R14, R15): `transporte.py` con `TransporteSmtp` (`smtplib`, con `starttls`, `ssl` o `ninguna`, y tiempo de espera), `TransporteMemoria` (lista consultable en pruebas) y `TransporteNinguno` (deja las filas pendientes), y la elección por `correo_transporte`; `plantillas.py` con un registro por nombre (`data-model.md` `Correo.plantilla`) de `verificar_correo`, `ya_tienes_cuenta`, `restablecer`, `cambiar_correo`, `aviso_cambio_correo`, `password_cambiada` y `prueba`, cada una en texto plano y HTML escapado, con la identidad del Trail Peñasagra, el nombre del destinatario, las fechas en hora peninsular (`services/fechas.py`), el origen público y la caducidad del enlace (FR-045)
- [X] T012 Crear `backend/app/services/correo.py` (R13): `encolar(db, destinatario, plantilla, datos, cuenta_id=None, clave_unica=None)` sin `commit` propio; `procesar_lote(sesion_factory, transporte, ahora)` que reclama con `FOR UPDATE SKIP LOCKED` las filas pendientes disponibles o en `enviando` con el plazo vencido (`data-model.md` `Correo.reclamado_hasta`, 5 min), envía fuera de la transacción, marca `enviado` o reprograma `data-model.md` `Correo.disponible_en` con espera de 1, 5, 15 y 60 min y después 4 h, y pasa a `fallido` al sexto intento (`data-model.md` `Correo.estado`, `Correo.intentos`); vacía `data-model.md` `Correo.datos` al enviar, fallar o cancelar; guarda `Correo.ultimo_error` sin secretos; actualiza `data-model.md` `Proceso.ultimo_intento_en`, `Proceso.ultimo_exito_en` y `Proceso.detalle` de la fila `correos`; y `cancelar_de_cuenta(db, cuenta_id)` para la baja
- [X] T013 Añadir a `backend/app/cli.py` la orden `procesar-correos [--continuo] [--intervalo 5]`, con cierre ordenado ante SIGTERM y SIGINT (termina el lote en curso) y sin escribir enlaces ni direcciones en la salida (FR-051)
- [X] T014 Escribir `backend/tests/test_correo.py` (FR-040–FR-043): un `rollback` no deja correos; dos conexiones con `SKIP LOCKED` no reclaman la misma fila; una fila `enviando` con el plazo vencido se reclama de nuevo; un error temporal reprograma con la espera prevista y el sexto deja `fallido`; un `enviado` no se reenvía; `datos` queda vacío tras enviar y fallar; `procesos` registra el último intento, el último éxito y el último error; las plantillas escapan el HTML, llevan versión de texto, el nombre del destinatario y las fechas en hora peninsular
- [X] T015 [P] Crear `backend/app/services/sesiones_cuenta.py` (R1), paralelo a `services/sesiones.py`: `crear(db, cuenta_id)` con caducidad absoluta de `area_sesion_dias` (`data-model.md` `SesionCuenta.expira_en`, sin renovación deslizante, P19) y solo las huellas (`data-model.md` `SesionCuenta.token_hash`, `SesionCuenta.csrf_hash`); `validar(db, token)` que exige sesión no revocada, no caducada y cuenta `activa`, y actualiza `data-model.md` `SesionCuenta.ultimo_uso_en` como mucho cada 5 min; `revocar` y `revocar_todas(db, cuenta_id, excepto=None)` (`data-model.md` `SesionCuenta.revocada_en`), `contar_activas` y `limpiar_antiguas` (7 días)
- [X] T016 Crear `backend/app/api/deps_area.py` (R2): las constantes `COOKIE_CUENTA="penasagra_socio"` y `COOKIE_CSRF_CUENTA="penasagra_socio_csrf"`; `area_activa` (404 `{"error": "No encontrado."}` si está apagada); `cuenta_actual`, `requiere_cuenta` (401 `SIN_SESION`), `requiere_verificada` (403 con el mensaje de confirmar el correo) y `requiere_escritura_cuenta`, en el orden Origin → sesión → CSRF, reutilizando `deps.comprobar_origen` y `deps.comprobar_csrf`; y el ayudante de cookies (HttpOnly, SameSite=Strict, `Secure` según `cookie_secure`, `Path=/`, `Max-Age` de 30 días) y de borrado
- [X] T017 Crear `backend/app/schemas/area_cuenta.py` con `CuentaYo` (sin `hash_password` ni tokens, R24) y `SesionArea`; crear `backend/app/api/area_cuenta.py` y `backend/app/api/admin_area_cuentas.py` vacíos con su `APIRouter` y la dependencia `area_activa`; registrarlos en `backend/app/main.py` junto con `ETIQUETAS_POR_RUTA` para `/api/area/` y `/api/admin/area/` (R24, validación en 400)
- [X] T018 Añadir el campo `area` (booleano, `area_encendida`) a `GET /api/session` en `backend/app/api/sesion.py`, sin cambiar el resto de la respuesta
- [X] T019 Ampliar `backend/tests/conftest.py` (R25): `crear_cliente` con `correo_transporte="memoria"` y `area_activa="si"` por defecto; *fixtures* y ayudantes `crear_cuenta(url, correo, verificada=True, …)`, `entrar_cuenta(cliente, correo, password)`, `csrf_cuenta(cliente)`, `escribir_cuenta(cliente, metodo, url, json)` y `correos_encolados(url, plantilla=None)` para leer la cola y extraer el token de `datos`
- [X] T020 Escribir la parte base de `backend/tests/test_area_aislamiento.py`: `GET /api/session` lleva `area` según la configuración; el validador de `Settings` rechaza producción con el área encendida y sin SMTP, remitente o condiciones, y la acepta con el área apagada

### Infraestructura

- [X] T021 [P] Añadir a `compose.yaml` el bloque común `x-area-env` (`AREA_ACTIVA`, `CORREO_*`, `SMTP_*`, `CONDICIONES_VERSION` y límites) para `api` y `worker`, `AREA_ACTIVA` para `web` y el servicio `worker` (misma construcción que `api`, `python -m app.cli procesar-correos --continuo`, `depends_on: db` sano, `restart: unless-stopped`, sin puertos); a `compose.dev.yaml` el servicio `mailpit` con versión fijada (SMTP solo en la red interna y buzón web en `127.0.0.1:8025`), `CORREO_TRANSPORTE=smtp`, `SMTP_HOST=mailpit`, `SMTP_PORT=1025`, `SMTP_SEGURIDAD=ninguna` y `AREA_ACTIVA=${AREA_ACTIVA:-si}`; y a `compose.produccion.yaml` las mismas variables sin valores por defecto (R22)
- [X] T022 [P] Documentar las variables nuevas en `.env.example` sin valores reales, con `AREA_ACTIVA=no` y una nota sobre la validación de producción (R3)
- [X] T023 [P] Añadir a `infra/caddy/Caddyfile`, antes de `@plantilla`, `@area_apagada` → `error 404`; `@area` (las siete rutas admitidas de `contracts/rutas-web.md`) con `Referrer-Policy "no-referrer"` y `rewrite /area-penasagra/index.html`; `@area_desconocida` → `error 404`; y excluir `/area-penasagra/*` de `@plantilla` (R21)

### Frontend

- [X] T024 [P] Ampliar `apiFetch(url, init, cookieCsrf = COOKIE_CSRF)` en `frontend/src/lib/api.ts` para enviar la cookie CSRF de cada ámbito sin cambiar el panel, y añadir a `frontend/tests/api.test.ts` el caso de la cookie `penasagra_socio_csrf`
- [X] T025 [P] Añadir `/area-penasagra` a `RUTAS_NOINDEX` en `frontend/src/seo/rutas.ts` y `Disallow: /area-penasagra` a `frontend/public/robots.txt`; comprobar que `frontend/tests/metadatos.test.ts` sigue con 11 rutas públicas
- [X] T026 [P] Crear las funciones puras del área: `frontend/src/area/lib/destino.ts` (`destinoSeguro`, solo `^/area-penasagra(/[a-z0-9-]+)*$`, R18) y `frontend/src/area/lib/validacion.ts` (correo, contraseña de 10 a 128 y distinta del correo, teléfono, tallas y coincidencia de confirmación, con los mensajes de `data-model.md` «Validación»)
- [X] T027 [P] Crear `frontend/src/area/lib/api.ts` (cliente con la cookie `penasagra_socio_csrf` que devuelve un resultado con tipo: `ok`, `error` con campo, `sin_sesion`, `denegado`, `conflicto`, `limite` con segundos y `red`) y `frontend/src/area/lib/sesion.ts` (`GET /api/area/sesion` y la pista `localStorage['penasagra_area']` con solo `{activa, autenticada}`)
- [X] T028 Crear los componentes de `frontend/src/area/componentes/`: `Campo.tsx` (etiqueta, `aria-invalid`, `aria-describedby`), `CampoPassword.tsx` («Mostrar/Ocultar»), `Estado.tsx` (los cinco estados de FR-030, con «Reintentar» y el enlace de sesión caducada a `/area-penasagra/acceso?destino=…`), `Dialogo.tsx` (foco atrapado, Esc y devolución del foco) y `Destinos.tsx` (los cinco destinos; los que no existen dicen «Disponible próximamente», sin enlace); y `frontend/src/area/lib/textos.ts` con los textos visibles
- [X] T029 Crear `frontend/src/area/Area.tsx` (despacho por el segundo segmento de la ruta, con una pantalla provisional por destino) y `frontend/src/styles/area.css` (variables de `globals.css`, sin tocarla); añadir a `frontend/src/components/Site.tsx` el `case 'area-penasagra'` con `React.lazy(() => import('@/area/Area'))` y `Suspense`, dentro de la cabecera y el pie reales
- [X] T030 [P] Crear el armazón del panel: `frontend/src/components/admin/area/AreaAdmin.tsx` (lazy, lee `/admin/area-penasagra/<sección>/<id>`; con `previewOnly` muestra el aviso de vista de diseño y no llama a la API; con el área apagada, «Esta sección no está disponible») y `frontend/src/components/admin/area/lib/api.ts`; delegar en él desde `frontend/src/components/admin/Admin.tsx` cuando `section === 'area-penasagra'`
- [X] T031 Escribir `frontend/tests/area-cuentas.test.tsx` con la base: `destinoSeguro` acepta las rutas del área y rechaza `//otra-web.com`, `/\otra`, `https://…`, `javascript:`, `/area-penasagra/../admin`, `/admin`, consultas y fragmentos; las reglas de `validacion.ts`; la conversión de respuestas del cliente a resultados con tipo; el marcado de `Estado` y `Destinos`; y añadir los textos de `frontend/src/area/lib/textos.ts` a `frontend/tests/ortografia.test.tsx`

### Punto de control de la base

- [X] T032 Reconstruir y migrar (`dc build`, `dc run --rm api alembic upgrade head`, `dc up -d`) y comprobar: pytest completo y ruff; vitest, typecheck y build (la web pública sin el área en su fragmento principal); `curl -I` a `/area-penasagra` (200, `noindex`, `Referrer-Policy: no-referrer`), a `/area-penasagra/xyz` (404) y, con `AREA_ACTIVA=no dc up -d web api`, a ambas (404); el `worker` en marcha y `correo-prueba` pendiente para US10
- [X] T033 Seguimiento de la base en `docs/socios/ROADMAP.md`, `docs/ROADMAP.md` y `docs/ESTADO_PROYECTO.md`; commit `feat(013): base del área (configuración, tablas, correo, sesiones y armazones)`

**Checkpoint**: base lista; las historias pueden empezar.

---

## Phase 3: User Story 1 — Crear una cuenta gratuita (P1) 🎯 MVP

**Goal**: alta de cuenta sin verificar con respuesta uniforme y correo de verificación en la cola.

**Independent Test**: registrarse en `/area-penasagra/registro`; el correo llega a Mailpit y la
cuenta queda sin verificar.

### Tests for User Story 1

- [X] T034 [P] [US1] Escribir `backend/tests/test_area_registro.py`: un alta crea la cuenta sin verificar con `condiciones_version` (`pendiente` si está vacía) y encola `verificar_correo`; un correo existente da la misma respuesta (estado y cuerpo), no crea otra cuenta, no cambia su `hash_password` y encola `ya_tienes_cuenta`; mayúsculas y espacios se normalizan; contraseña de 9 o 129 caracteres o igual al correo → 400 que nombra «contraseña»; sin aceptar condiciones → 400; el undécimo intento desde la misma IP → 429 con `Retry-After`; dos registros concurrentes con el mismo correo (dos conexiones) crean una sola cuenta con respuestas iguales; la cuenta de corredor no entra en `POST /api/login`; 20 altas nuevas y 20 con correo existente tienen una diferencia media de tiempo inferior a 100 ms (SC-002)
- [X] T035 [P] [US1] Añadir a `frontend/tests/area-cuentas.test.tsx` el marcado de la pantalla de registro: etiquetas, «Mostrar/Ocultar», aviso de condiciones pendientes y «Revisa tu correo»

### Implementation for User Story 1

- [X] T036 [US1] Crear `backend/app/services/cuentas.py` con `normalizar_correo` y `validar_password_corredor` (P20), `emitir_token(db, cuenta, proposito, dato=None)` (R5: borra los no usados del mismo propósito y los caducados de hace más de 7 días; `data-model.md` `TokenCuenta.proposito`, `TokenCuenta.token_hash`, `TokenCuenta.dato` y `TokenCuenta.expira_en` con 48 h, 1 h o 24 h) y `registrar(...)` (R4: Argon2 en las dos ramas, `IntegrityError` tratado como correo existente; `data-model.md` `Cuenta.correo`, `Cuenta.nombre`, `Cuenta.apellidos`, `Cuenta.hash_password`, `Cuenta.condiciones_version`, `Cuenta.condiciones_aceptadas_en`, `Cuenta.acepta_comunicaciones` y `Cuenta.visible_en_listados` con `false`), con la auditoría `cuenta.creada`
- [X] T037 [US1] Añadir `RegistroEntrada` a `backend/app/schemas/area_cuenta.py` y `POST /api/area/cuentas` a `backend/app/api/area_cuenta.py` (Origin, límite `area:registro:<ip>`, 201 uniforme según `contracts/area-cuenta.openapi.yaml`)
- [X] T038 [US1] Crear `frontend/src/area/pantallas/Registro.tsx` (nombre, apellidos, correo, contraseña, aceptación con el aviso de condiciones pendientes, errores por campo, límite con espera y «Revisa tu correo») y engancharla en `frontend/src/area/Area.tsx`
- [X] T039 [US1] Crear `frontend/scripts/verificar-area-cuentas.mjs` con su infraestructura: instantánea previa de `limites_login`, lectura de enlaces en la API de Mailpit, direcciones `@example.test` y limpieza final (cuentas, correos, auditoría, claves nuevas de `limites_login` y mensajes de Mailpit); primer recorrido: registro, correo recibido una vez en menos de 60 s (SC-001), alta repetida con la misma respuesta y aviso «Ya tienes una cuenta»
- [X] T040 [US1] Ejecutar pytest, ruff, vitest, typecheck y `verificar-area-cuentas.mjs`; seguimiento en `docs/socios/ROADMAP.md`, `docs/ROADMAP.md` y `docs/ESTADO_PROYECTO.md`; commit `feat(013): registro de cuentas de corredor (US1)`

---

## Phase 4: User Story 2 — Confirmar el correo o reenviar el enlace (P1)

**Goal**: verificación con enlace de un solo uso y reenvío uniforme.

**Independent Test**: abrir el enlace dos veces (verifica y después «ya se ha usado») y reenviar
(el anterior deja de servir).

### Tests for User Story 2

- [X] T041 [P] [US2] Escribir `backend/tests/test_area_tokens.py` (parte de verificación): un enlace vigente verifica una vez y la segunda dice «Este enlace ya se ha usado.»; uno de más de 48 h → «Este enlace ha caducado. Pide uno nuevo.»; uno manipulado, vacío o de más de 200 caracteres → «El enlace no es válido. Pide uno nuevo.» sin error interno; reenviar invalida el anterior; una cuenta suspendida o dada de baja no se verifica; un correo ya verificado responde `ya_verificado`; el reenvío sin sesión responde igual exista o no la cuenta; los límites `area:verificar:<ip>`, `area:envios:<correo>` y `area:envios-ip:<ip>` dan 429; 20 reenvíos sin sesión a correos existentes y 20 a inexistentes difieren en menos de 100 ms de media (SC-002)
- [X] T042 [P] [US2] Añadir a `frontend/tests/area-cuentas.test.tsx` el marcado de la pantalla de verificación en sus resultados (`verificado`, `ya_verificado`, usado, caducado, no válido) y del formulario de reenvío

### Implementation for User Story 2

- [X] T043 [US2] Añadir a `backend/app/services/cuentas.py` `usar_token(db, token, propositos)` (R5: busca por huella, compara en tiempo constante y marca `data-model.md` `TokenCuenta.usado_en`) y `verificar_correo` (fija `data-model.md` `Cuenta.correo_verificado_en`; resuelve también `cambiar_correo`, que se completa en US6), y `reenviar_verificacion` (R6), con la auditoría correspondiente
- [X] T044 [US2] Añadir `POST /api/area/correo/verificar` (token en el cuerpo, resultado `verificado`, `correo_cambiado` o `ya_verificado`) y `POST /api/area/correo/reenviar` (con sesión o con correo, respuesta uniforme) a `backend/app/api/area_cuenta.py`, con sus límites (R23)
- [X] T045 [US2] Crear `frontend/src/area/pantallas/Verificacion.tsx`: lee `?token=`, lo retira con `history.replaceState` antes de enviarlo por POST, muestra el resultado y, sin token o con un enlace caducado, ofrece el formulario de reenvío
- [X] T046 [US2] Ampliar `verificar-area-cuentas.mjs`: abrir el enlace de Mailpit (la barra de direcciones queda sin token), abrirlo de nuevo, reenviar y comprobar que el primero ya no sirve
- [X] T047 [US2] Ejecutar pytest, ruff, vitest y `verificar-area-cuentas.mjs`; seguimiento en `docs/socios/ROADMAP.md`, `docs/ROADMAP.md` y `docs/ESTADO_PROYECTO.md`; commit `feat(013): verificación y reenvío del correo (US2)`

---

## Phase 5: User Story 3 — Entrar, ver el inicio y salir (P1)

**Goal**: acceso con mensaje genérico, sesión de 30 días, destino de retorno seguro, inicio con
los cinco destinos y cierre de sesión independiente del panel.

**Independent Test**: abrir `/area-penasagra/perfil` sin sesión → acceso → vuelta al perfil.

### Tests for User Story 3

- [X] T048 [P] [US3] Escribir `backend/tests/test_area_acceso.py`: entrar crea las cookies `penasagra_socio` (HttpOnly, SameSite=Strict, `Path=/`) y `penasagra_socio_csrf`; correo inexistente y contraseña incorrecta dan el mismo 401 «Correo o contraseña incorrectos.» (con `HASH_FICTICIO`); una cuenta sin verificar entra y `/api/area/yo` dice `verificada: false`; una suspendida que acierta recibe 403 con su mensaje; el noveno fallo → 429 con `Retry-After`; una sesión creada hace más de 30 días no vale aunque se haya usado ayer; cerrar sesión revoca y borra las cookies; un hash con parámetros antiguos se recalcula al entrar; 20 accesos fallidos con correo inexistente y 20 con contraseña incorrecta difieren en menos de 100 ms de media (FR-009); los fallos del corredor no bloquean el acceso al panel y viceversa (FR-014)
- [X] T049 [P] [US3] Completar `backend/tests/test_area_aislamiento.py`: la cookie de corredor da 401 en `/api/admin/*` y la del panel en `/api/area/yo`; cerrar una sesión conserva la otra; una escritura sin Origin válido → 403 y sin CSRF → 403; `GET /api/content` y `GET /api/content?admin=1` no contienen ningún campo ni dato del área; con `area_activa="no"`, todas las rutas de `/api/area/*` responden 404 JSON `{"error": "No encontrado."}`
- [X] T050 [P] [US3] Añadir a `frontend/tests/area-cuentas.test.tsx` el marcado de Acceso (destino conservado), de Inicio sin sesión («Acceder» y «Crear cuenta»), de Inicio con sesión (saludo, aviso «Confirma tu correo» con «Reenviar» y «Usar otro correo», «Hazte socio» sin precios y los cinco destinos) y del estado de sesión caducada

### Implementation for User Story 3

- [X] T051 [US3] Añadir a `backend/app/services/cuentas.py` `autenticar(db, correo, password, ip)` (R7: límite `area:acceso:<ip>`, `HASH_FICTICIO`, suspendida con 403, recálculo del hash, `data-model.md` `Cuenta.estado` y `Cuenta.ultimo_acceso_en`), con la auditoría de acceso fallido de cuenta suspendida
- [X] T052 [US3] Añadir `POST /api/area/sesion`, `GET /api/area/sesion` (adelantada en US1: el recorrido de registro en el navegador la necesita para saber que el área está encendida), `POST /api/area/sesion/cerrar` y `GET /api/area/yo` a `backend/app/api/area_cuenta.py` según `contracts/area-cuenta.openapi.yaml`
- [X] T053 [US3] Crear `frontend/src/area/pantallas/Acceso.tsx` (correo, contraseña, `?destino=` con `destinoSeguro`, enlaces a registro y recuperación) e `frontend/src/area/pantallas/Inicio.tsx` (sin sesión: qué es el área; con sesión: saludo, aviso de verificación, resumen del perfil, «Hazte socio» con lo que habilita la cuota sin precios, `Destinos` y «Cerrar sesión»); proteger en `frontend/src/area/Area.tsx` las páginas privadas (sin sesión → `/area-penasagra/acceso?destino=<ruta>`; sin verificar → aviso de confirmar el correo)
- [X] T054 [US3] Ampliar `verificar-area-cuentas.mjs`: `/area-penasagra/perfil` sin sesión → acceso → perfil; destinos maliciosos → inicio del área; mensaje genérico; cuenta sin verificar solo ve el inicio; sesiones de corredor y del panel (`verificacion013`) conviven y cerrar una conserva la otra; teclado y foco en Acceso y Registro; los cinco estados (error recuperable con «Reintentar» interceptando la API, sesión caducada al borrar la cookie y acceso denegado de la cuenta sin verificar); ninguna petición a otros orígenes (FR-029); axe y desbordamiento a 360, 768, 1024 y 1440 px en inicio, acceso, registro y verificación
- [X] T055 [US3] Seguimiento en `docs/socios/ROADMAP.md`, `docs/ROADMAP.md` y `docs/ESTADO_PROYECTO.md`; commit `feat(013): acceso, inicio y cierre de sesión del área (US3)`

**Checkpoint MVP (US1–US3)**:

- [X] T056 [US3] Punto de control del MVP: `dc --profile test run --rm --build api-test` y ruff; vitest, typecheck y build (el fragmento principal no crece respecto a T002 más allá del cargador del área); `verificar-area-cuentas.mjs` completo hasta US3, con los datos como estaban; `verificar-rutas.mjs` y `verificar-accesibilidad.mjs` sin regresiones; con `AREA_ACTIVA=no`, `curl` a `/api/area/sesion` y a `/area-penasagra/acceso` → 404. Anotar los resultados en `docs/ESTADO_PROYECTO.md`

---

## Phase 6: User Story 4 — Recuperar la contraseña (P1)

**Goal**: enlace de una hora, de un solo uso, que cambia la contraseña y cierra todas las sesiones.

**Independent Test**: pedir el enlace, completar el cambio y comprobar que una sesión anterior
deja de valer.

### Tests for User Story 4

- [X] T057 [P] [US4] Ampliar `backend/tests/test_area_tokens.py` (recuperación): la petición responde igual con correo existente, inexistente, suspendido o dado de baja, y solo la cuenta activa recibe `restablecer`; el enlace dura 1 h; restablecer cambia la contraseña, revoca todas las sesiones, verifica el correo y no deja entrar con la antigua; un enlace usado o caducado no cambia nada; con dos peticiones seguidas, el primer enlace no vale; la contraseña nueva cumple P20; el enlace sigue siendo de la cuenta aunque cambie su correo; 20 peticiones con correo existente y 20 con inexistente difieren en menos de 100 ms de media (SC-002)
- [X] T058 [P] [US4] Añadir a `frontend/tests/area-cuentas.test.tsx` la comprobación de coincidencia de la contraseña nueva y el marcado de Recuperar en sus dos modos

### Implementation for User Story 4

- [X] T059 [US4] Añadir a `backend/app/services/cuentas.py` `solicitar_restablecimiento` y `restablecer_password` (R8: `data-model.md` `Cuenta.hash_password`, `Cuenta.password_cambiada_en` y `Cuenta.correo_verificado_en`; `revocar_todas`; plantilla `password_cambiada`), con la auditoría `cuenta.password_restablecida`
- [X] T060 [US4] Añadir `POST /api/area/password/solicitar` y `POST /api/area/password/restablecer` a `backend/app/api/area_cuenta.py`, con los límites de envío y de verificación (R23)
- [X] T061 [US4] Crear `frontend/src/area/pantallas/Recuperar.tsx`: sin token, pide el correo y responde de forma uniforme; con `?token=`, lo retira de la barra, pide la contraseña nueva y su confirmación, avisa si no coinciden antes de enviar y explica el enlace usado o caducado con «Pedir otro»
- [X] T062 [US4] Ampliar `verificar-area-cuentas.mjs`: pedir el enlace, abrirlo desde Mailpit, cambiar la contraseña, comprobar que la sesión abierta antes (otro contexto del navegador) pasa a «Tu sesión ha caducado» y entrar con la nueva; axe y desbordamiento de Recuperar en sus dos modos a 360, 768, 1024 y 1440 px
- [X] T063 [US4] Ejecutar pytest, ruff, vitest y `verificar-area-cuentas.mjs`; seguimiento en `docs/socios/ROADMAP.md`, `docs/ROADMAP.md` y `docs/ESTADO_PROYECTO.md`; commit `feat(013): recuperación de la contraseña (US4)`

---

## Phase 7: User Story 5 — Mantener el perfil (P2)

**Goal**: perfil editable con consentimientos fechados y control de concurrencia por `version`.

**Independent Test**: guardar, recargar y ver los cambios; dos pestañas → 409 sin sobrescribir.

### Tests for User Story 5

- [X] T064 [P] [US5] Escribir `backend/tests/test_area_perfil.py` (perfil): `PATCH /api/area/yo/perfil` guarda y sube `version`; una versión vieja → 409 sin sobrescribir (dos conexiones); activar un consentimiento guarda su fecha y desactivarlo la actualiza; teléfono con letras o con menos de 6 cifras → 400 que nombra «teléfono»; talla fuera de la lista → 400; una cuenta sin verificar → 403
- [X] T065 [P] [US5] Añadir a `frontend/tests/area-cuentas.test.tsx` el marcado del perfil: casillas desactivadas de partida, selector de tallas con «Sin talla», «Cambios guardados», conflicto con «Recargar» y aviso de cuenta sin verificar

### Implementation for User Story 5

- [X] T066 [US5] Añadir `PerfilEntrada` a `backend/app/schemas/area_cuenta.py` y `actualizar_perfil` a `backend/app/services/cuentas.py` (R9: `data-model.md` `Cuenta.nombre`, `Cuenta.apellidos`, `Cuenta.telefono`, `Cuenta.talla_camiseta`, `Cuenta.talla_sudadera`, `Cuenta.acepta_comunicaciones`, `Cuenta.acepta_comunicaciones_en`, `Cuenta.visible_en_listados`, `Cuenta.visible_en_listados_en` y `Cuenta.version` con `Conflicto`), con la auditoría de los cambios de consentimiento
- [X] T067 [US5] Añadir `PATCH /api/area/yo/perfil` (`requiere_verificada` y `requiere_escritura_cuenta`) a `backend/app/api/area_cuenta.py`
- [X] T068 [US5] Crear `frontend/src/area/pantallas/Perfil.tsx` con la sección «Tus datos» (los cinco estados; la sesión caducada al guardar conserva la ruta en `destino`)
- [X] T069 [US5] Ampliar `verificar-area-cuentas.mjs`: guardar y recargar; dos pestañas con 409 y «Recargar»; error del teléfono con el foco en el campo; axe y desbordamiento del perfil con sesión a 360, 768, 1024 y 1440 px
- [X] T070 [US5] Ejecutar pytest, ruff, vitest y `verificar-area-cuentas.mjs`; seguimiento en `docs/socios/ROADMAP.md`, `docs/ROADMAP.md` y `docs/ESTADO_PROYECTO.md`; commit `feat(013): perfil del corredor (US5)`

---

## Phase 8: User Story 6 — Cambiar el correo o la contraseña (P2)

**Goal**: cambio de correo confirmado en la dirección nueva y cambio de contraseña que cierra
las demás sesiones.

**Independent Test**: pedir el cambio; el correo no cambia hasta abrir el enlace de la dirección
nueva, y la antigua (verificada) recibe un aviso.

### Tests for User Story 6

- [X] T071 [P] [US6] Ampliar `backend/tests/test_area_perfil.py` (correo y contraseña): la petición encola `cambiar_correo` (24 h) a la nueva y `aviso_cambio_correo` a la antigua solo si estaba verificada; el correo no cambia hasta confirmar; al confirmar, el correo es el nuevo y queda verificado; si otra cuenta registró la dirección entre medias → 409 «Esa dirección ya la usa otra cuenta.» sin cambios; una dirección ocupada da la misma respuesta y no recibe enlace; contraseña incorrecta → 400 sin encolar nada y, al noveno fallo, 429; solo vale el último enlace; una cuenta sin verificar puede cambiar el correo y queda verificada con el nuevo; cambiar la contraseña revoca las demás sesiones, conserva la actual y encola `password_cambiada`; sin verificar → 403
- [X] T072 [P] [US6] Añadir a `frontend/tests/area-cuentas.test.tsx` el marcado de las secciones «Correo» y «Contraseña» del perfil y de «Usar otro correo»

### Implementation for User Story 6

- [X] T073 [US6] Añadir a `backend/app/services/cuentas.py` `solicitar_cambio_correo` y la confirmación `cambiar_correo` dentro de `usar_token` (R10: `data-model.md` `TokenCuenta.dato`, `Cuenta.correo` y `Cuenta.correo_verificado_en`, nueva comprobación de que está libre) y `cambiar_password` (R11: `data-model.md` `Cuenta.hash_password`, `Cuenta.password_cambiada_en`; límite `area:password:<cuenta_id>`), con la auditoría `cuenta.correo_cambiado` y `cuenta.password_cambiada`
- [X] T074 [US6] Añadir `POST /api/area/yo/correo` (sesión y escritura, sin exigir verificación) y `POST /api/area/yo/password` (verificada) a `backend/app/api/area_cuenta.py`
- [X] T075 [US6] Añadir a `frontend/src/area/pantallas/Perfil.tsx` las secciones «Correo» y «Contraseña», y enlazar «Usar otro correo» del aviso de verificación (Inicio y Perfil) con la sección «Correo», disponible también sin verificar
- [X] T076 [US6] Ampliar `verificar-area-cuentas.mjs`: cambio de correo con el enlace de Mailpit, aviso a la antigua, acceso con la nueva; cambio de contraseña con dos contextos (el otro pasa a sesión caducada); «Usar otro correo» en una cuenta sin verificar
- [X] T077 [US6] Ejecutar pytest, ruff, vitest y `verificar-area-cuentas.mjs`; seguimiento en `docs/socios/ROADMAP.md`, `docs/ROADMAP.md` y `docs/ESTADO_PROYECTO.md`; commit `feat(013): cambio de correo y de contraseña (US6)`

---

## Phase 9: User Story 7 — Acceso «Área Peñasagra» en la cabecera (P2)

**Goal**: botón secundario junto a «INSCRIPCIONES» por encima de 1000 px y enlace en el
desplegable hasta 1000 px (P18); con el área apagada, la cabecera queda idéntica.

**Independent Test**: `verificar-logo.mjs` con el área apagada (0 px) y encendida, y capturas a
320, 360, 768, 1024 y 1440 px.

### Tests for User Story 7

- [X] T078 [P] [US7] Añadir a `frontend/tests/area-cuentas.test.tsx` el marcado de `AccesoArea` (apagada: nada; sin sesión: «Área Peñasagra»; con sesión: «Mi área»; forma compacta con `aria-label` y `title`) y la lectura defensiva de la pista de `localStorage`; añadir los textos nuevos a `frontend/tests/ortografia.test.tsx`
- [X] T079 [P] [US7] Ampliar `frontend/scripts/verificar-logo.mjs` con las medidas de `.nav-area` y `.nav-area-movil` y un modo `--area` para el área encendida: logotipo, `.nav-cta` y `.menu-toggle` con 0 px de diferencia respecto a la referencia previa, sin solapes, con el hueco mínimo respetado y sin desbordamiento entre 320 y 1440 px

### Implementation for User Story 7

- [X] T080 [US7] Crear `frontend/src/components/AccesoArea.tsx` (hook que pinta la pista de `localStorage` y la confirma con `GET /api/area/sesion`; 404 → apagada) e insertarlo en el `Header` de `frontend/src/components/Site.tsx`: `a.nav-area` entre `<nav>` y `.nav-cta` y `a.nav-area-movil` al final de `<nav>`
- [X] T081 [US7] Añadir A-010 a `frontend/src/styles/ajustes.css` (P18): estilo secundario de `.nav-area` con la altura de `.nav-cta`, la forma compacta con `CircleUserRound` en los anchos que se midan sin hueco suficiente (umbrales anotados en el comentario) y la visibilidad de `.nav-area` y `.nav-area-movil` por encima y por debajo de 1000 px
- [X] T082 [US7] Verificar la cabecera: con `AREA_ACTIVA=no`, `verificar-logo.mjs --comparar capturas/logo-antes-013.json` con 0 px; con `AREA_ACTIVA=si`, `verificar-logo.mjs --area --comparar capturas/logo-antes-013.json` y referencia nueva `capturas/logo-area-013.json`; capturas a 320, 360, 768, 1024 y 1440 px en `frontend/capturas/despues-013` (solo cambian la cabecera por encima de 1000 px y el desplegable); `/inscripciones` sigue igual en `verificar-rutas.mjs`; `verificar-accesibilidad.mjs` a 0
- [X] T083 [US7] Seguimiento en `docs/socios/ROADMAP.md`, `docs/ROADMAP.md` y `docs/ESTADO_PROYECTO.md` (con las medidas y los umbrales de A-010); commit `feat(013): acceso al área en la cabecera (US7, decisión P18)`

---

## Phase 10: User Story 8 — Gestionar cuentas desde el panel (P2)

**Goal**: grupo «ÁREA PEÑASAGRA» del panel con Resumen, Cuentas (lista, ficha, suspender,
reactivar y reenviar) y Auditoría.

**Independent Test**: suspender una cuenta con sesión abierta; su siguiente petición da 401 y la
auditoría registra el motivo.

### Tests for User Story 8

- [X] T084 [P] [US8] Escribir `backend/tests/test_area_admin.py`: la lista pagina con `total`, `limite` de 1 a 100 y orden `creado_en DESC, id DESC`, busca por nombre, apellidos o correo y filtra por estado y verificación; la ficha no incluye `hash_password` ni tokens y cuenta las sesiones activas y las últimas acciones; suspender exige motivo de 3 a 500 caracteres, revoca las sesiones (la siguiente petición del corredor → 401) y audita; reactivar audita y deja entrar; una versión vieja → 409; suspender una suspendida, reactivar una activa o tocar una baja → 409; reenviar la verificación solo para una activa sin verificar; el resumen cuenta cuentas, verificadas, correos pendientes y fallidos y el estado del `worker`; la auditoría filtra por entidad, identificador, actor y fechas (hora peninsular, ambas incluidas); la cookie de corredor → 401 y una escritura sin CSRF → 403; con `area_activa="no"`, las siete rutas responden 404 JSON y el grupo no aparece
- [X] T085 [P] [US8] Añadir a `frontend/tests/area-cuentas.test.tsx` el marcado de las vistas del panel (lista con paginación, ficha sin contraseña ni enlaces, diálogo de motivo y aviso en `previewOnly`)

### Implementation for User Story 8

- [X] T086 [US8] Añadir `CuentaPanel`, `CuentaPanelFicha`, `AccionCuentaEntrada` y `ResumenArea` a `backend/app/schemas/area_cuenta.py`; añadir a `backend/app/services/cuentas.py` `listar_cuentas`, `ficha_cuenta`, `suspender` y `reactivar` (R17: `data-model.md` `Cuenta.estado`, `Cuenta.suspendida_en`, `Cuenta.motivo_suspension`, `Cuenta.version` y `Auditoria.motivo`) y `resumen_area` (con `procesos`); reutilizar `reenviar_verificacion` desde el panel
- [X] T087 [US8] Implementar en `backend/app/api/admin_area_cuentas.py` las siete rutas de `contracts/admin-area.openapi.yaml` con `requiere_admin` (lecturas) y `requiere_escritura` (acciones)
- [X] T088 [US8] Crear en `frontend/src/components/admin/area/` las vistas `Resumen.tsx`, `Cuentas.tsx` (búsqueda, filtros y paginación), `FichaCuenta.tsx` (suspender, reactivar y reenviar con motivo y confirmación en `confirm-modal`, y conflicto) y `Auditoria.tsx` (filtros y paginación), con las clases del panel
- [X] T089 [US8] Añadir a la barra lateral de `frontend/src/components/admin/Admin.tsx` el grupo «ÁREA PEÑASAGRA» (Resumen, Cuentas y Auditoría), visible con `area: true` en `/api/session` o en la vista de demostración
- [X] T090 [US8] Ampliar `verificar-area-cuentas.mjs` con `verificacion013`: buscar la cuenta de prueba, ficha, suspender con su sesión abierta (pasa a «sin sesión»), reactivar, reenviar la verificación, ver la auditoría y el 409 con dos pestañas; ejecutar `verificar-panel-aa.mjs` (con el grupo nuevo) y `verificar-panel.mjs --comparar capturas/panel-antes-013.json`, revisando que solo cambia la barra lateral
- [X] T091 [US8] Ejecutar pytest, ruff, vitest y build; seguimiento en `docs/socios/ROADMAP.md`, `docs/ROADMAP.md` y `docs/ESTADO_PROYECTO.md`; commit `feat(013): gestión de cuentas en el panel (US8)`

---

## Phase 11: User Story 9 — Darse de baja (P3)

**Goal**: baja inmediata con contraseña que revoca, anonimiza, cancela correos y conserva la
fila (P21).

**Independent Test**: dar de baja una cuenta; no se puede entrar, sus datos quedan anonimizados
y la auditoría lo registra.

### Tests for User Story 9

- [X] T092 [P] [US9] Ampliar `backend/tests/test_area_perfil.py` (baja): con la contraseña correcta, la cuenta pasa a `baja`, el correo es `baja-<id>-<hex16>@baja.invalid`, el hash `'!'`, el nombre, los apellidos y el teléfono quedan vacíos, las sesiones se revocan, las cookies se borran y los correos pendientes quedan `cancelado` sin datos ni destinatario real; la auditoría `cuenta.baja` no lleva datos personales; con la contraseña incorrecta no cambia nada; una cuenta sin verificar también puede; el mismo correo se puede registrar después como cuenta nueva; la cuenta de baja no entra ni recupera la contraseña

### Implementation for User Story 9

- [X] T093 [US9] Añadir a `backend/app/services/cuentas.py` `dar_de_baja` (R12: `data-model.md` `Cuenta.estado`, `Cuenta.baja_en`, `Cuenta.correo`, `Cuenta.hash_password`, `Cuenta.nombre`, `Cuenta.apellidos`, `Cuenta.telefono`, `Cuenta.talla_camiseta`, `Cuenta.talla_sudadera`, `Cuenta.acepta_comunicaciones` y `Cuenta.visible_en_listados`; `revocar_todas`; `correo.cancelar_de_cuenta` con `data-model.md` `Correo.estado`, `Correo.destinatario` y `Correo.datos`; borrado de sus tokens) y `POST /api/area/yo/baja` a `backend/app/api/area_cuenta.py`
- [X] T094 [US9] Añadir a `frontend/src/area/pantallas/Perfil.tsx` la sección «Darse de baja» con `Dialogo` (contraseña, foco atrapado, Esc) y vuelta a la web tras la baja
- [X] T095 [US9] Ampliar `verificar-area-cuentas.mjs`: baja con teclado (foco atrapado, Esc y axe con el diálogo abierto), imposibilidad de entrar y ficha anonimizada en el panel
- [X] T096 [US9] Ejecutar pytest, ruff, vitest y `verificar-area-cuentas.mjs`; seguimiento en `docs/socios/ROADMAP.md`, `docs/ROADMAP.md` y `docs/ESTADO_PROYECTO.md`; commit `feat(013): baja de la cuenta (US9, decisión P21)`

---

## Phase 12: User Story 10 — El correo sale una sola vez y se recupera tras un reinicio (P3)

**Goal**: operación verificable del `worker`: sin pérdidas ni duplicados, reintentos, último
éxito y correo de prueba.

**Independent Test**: parar el `worker`, registrar y arrancarlo; el correo sale una vez y
`procesos` registra el éxito.

### Tests for User Story 10

- [X] T097 [P] [US10] Ampliar `backend/tests/test_correo.py`: la orden `correo-prueba` encola y envía la plantilla `prueba` al destinatario indicado; el bucle continuo termina tras la señal sin dejar filas en `enviando`; un transporte que falla de forma permanente deja `fallido` con `ultimo_error` sin secretos y figura en el resumen

### Implementation for User Story 10

- [X] T098 [US10] Añadir la orden `correo-prueba <destinatario>` a `backend/app/cli.py` (FR-044) y revisar en `deploy.sh` los mensajes y las comprobaciones del `worker` (bash 3.2); pasar `uv run --with shellcheck-py shellcheck deploy.sh`
- [X] T099 [US10] Verificar en Compose (quickstart): `dc stop worker`, registrar una cuenta, `dc start worker` → el correo llega a Mailpit una sola vez y `procesos` registra el último éxito; con `dc stop mailpit` el correo se reintenta con espera creciente y, al volver Mailpit, sale una vez; `dc run --rm api python -m app.cli correo-prueba prueba@example.test` llega al buzón; la cola no conserva enlaces de los enviados; dejar los datos como estaban (hecho con `frontend/scripts/verificar-area-worker.mjs`; la caída de Mailpit se simula con `pause`, porque `stop` vaciaría su buzón: R13)
- [X] T100 [US10] Seguimiento en `docs/socios/ROADMAP.md`, `docs/ROADMAP.md` y `docs/ESTADO_PROYECTO.md`; commit `feat(013): operación del worker de correo (US10)`

---

## Phase 13: Polish & Cross-Cutting Concerns

**Purpose**: documentación, verificación completa, regresión, convergencia y cierre.

- [X] T101 [P] Actualizar `docs/arquitectura.md` (servicio `worker`, cola de correo, sesiones de corredor, `AREA_ACTIVA` y el área en el frontend), `docs/desarrollo.md` (Mailpit, `AREA_ACTIVA`, desbloqueo de límites, `verificar-area-cuentas.mjs`) y `docs/operacion.md` (variables del área y del SMTP, área apagada en producción, `worker`, `correo-prueba`, `procesos`)
- [X] T102 [P] Actualizar `docs/referencia/03_MAPA_PANTALLAS.md` con las seis pantallas del área y las tres vistas del panel
- [X] T103 [P] Ampliar `frontend/scripts/verificar-rutas.mjs` (rutas del área con 200 y `noindex`, una desconocida con 404 y, con el área apagada, todas 404) y `frontend/scripts/verificar-accesibilidad.mjs` (pantallas públicas del área)
- [X] T104 Regresión completa: pytest (`dc --profile test run --rm --build api-test`), ruff `check` y `format --check`, vitest, typecheck y build; `verificar-rutas.mjs`, `verificar-accesibilidad.mjs`, `verificar-panel-aa.mjs`, `verificar-panel.mjs --comparar`, `verificar-logo.mjs` (apagada y encendida), `verificar-area-cuentas.mjs` completo con la limpieza comprobada y `capturas.mjs` en `frontend/capturas/despues-013` comparado con `antes-013`
- [X] T105 Ejecutar `/speckit-converge` y completar las tareas que añada hasta cumplir BASE_COMUN §10 y la ficha §11 — *converged*, sin tareas nuevas: US1–US10, FR-001–FR-051, SC-001–SC-011, las 13 rutas del corredor y las 7 del panel frente a `contracts/`, `GET /api/session` con `area`, el validador de producción de `Settings`, las auditorías de FR-046, la limpieza de enlaces y sesiones, la migración sobre una base poblada, `/api/content` sin datos privados y los criterios de BASE_COMUN §10 y de la ficha §11, todos con evidencia en pruebas ya ejecutadas
- [X] T106 Cierre: retirar la cuenta temporal `verificacion013` de la base local; marcar 013 ✅ en `docs/socios/ROADMAP.md` y `docs/ROADMAP.md`; mover el punto de continuidad de `docs/ESTADO_PROYECTO.md` a la 014 con las pruebas y sus resultados; commit `docs(013): cierre`; `git merge --no-ff 013-area-cuentas` a `main`, **sin push**

---

## Phase 14: Corrección · contraseña del correo rechazada (2026-12-23, decisión P33)

- [X] T107 En `backend/app/correo/transporte.py`, que el servidor rechace las credenciales (SMTP 535) es un fallo temporal: el
  correo se reintenta con las esperas de siempre y sale al corregirlas. Prueba en `backend/tests/test_correo.py`; guía en
  `docs/operacion.md`.
  Evidencia: la prueba falla con el código anterior y pasa con el nuevo; un 550 sigue fallando al primer intento.

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (fase 1)**: hecha.
- **Base (fase 2)**: bloquea todas las historias. Dentro de ella, T005–T008 (configuración, modelos y
  migración) y T019 (ayudantes de `conftest.py`) van antes de las pruebas T009, T014 y T020.
- **US1 → US2 → US3**: forman el MVP. US2 necesita los tokens de US1 (`emitir_token`) y US3 usa
  las cuentas verificadas de US2 en el navegador.
- **US4**: necesita `usar_token` (US2) y el acceso (US3).
- **US5, US6 y US9**: necesitan la sesión de US3; US6 amplía `usar_token` (US2) y la pantalla
  de perfil (US5); US9 amplía el perfil (US5).
- **US7**: solo necesita `GET /api/area/sesion` (US3). Se puede hacer en paralelo con US4–US6.
- **US8**: necesita las cuentas (US1) y la sesión (US3); la acción «reenviar» reutiliza US2.
- **US10**: necesita la cola (base) y el registro (US1).
- **Pulido**: tras todas las historias.

### Within Each User Story

- Pruebas primero (deben fallar), después servicio, ruta, pantalla, recorrido en el navegador y
  seguimiento con commit.

### Parallel Opportunities

- Base: T006 y T007 (modelos), T009–T011 (pruebas de migración, auditoría y correo), T015
  (sesiones), T021–T023 (infraestructura) y T024–T027 (frontend) en archivos distintos.
- En cada historia, las pruebas de pytest y de vitest marcadas [P] van en paralelo.
- US7 (cabecera) es independiente de US4–US6 y puede ir en paralelo con ellas.

## Parallel Example: User Story 1

```text
Task: "T034 [US1] backend/tests/test_area_registro.py"
Task: "T035 [US1] marcado de Registro en frontend/tests/area-cuentas.test.tsx"
```

## Parallel Example: Base

```text
Task: "T006 models/cuentas.py"        Task: "T007 models/correo.py y models/auditoria.py"
Task: "T021 compose*.yaml"            Task: "T023 infra/caddy/Caddyfile"
Task: "T024 frontend/src/lib/api.ts"  Task: "T026 area/lib/destino.ts y validacion.ts"
```

## Implementation Strategy

### MVP primero (US1–US3)

1. Base completa (fase 2) con su punto de control (T032).
2. US1, US2 y US3, cada una con sus pruebas y su commit.
3. **Parar y validar** en T056: pytest, vitest, build y el recorrido del navegador.

### Entrega incremental

- Después del MVP: US4 (recuperación), US5 (perfil), US6 (correo y contraseña), US7 (cabecera),
  US8 (panel), US9 (baja) y US10 (operación del `worker`), con su seguimiento tras cada una.
- La fusión a `main` es segura con el área apagada (`AREA_ACTIVA=no` por defecto en producción).

## Notes

- Cada historia deja los datos de prueba como estaban (`verificar-area-cuentas.mjs`).
- Nada se marca sin evidencia; si algo no se puede resolver, queda en «Bloqueos» de
  `docs/ESTADO_PROYECTO.md`.
- Sin precios, cuotas, empresas, ventajas ni textos legales inventados: «Hazte socio» explica
  sin importes y las condiciones figuran como pendientes.
