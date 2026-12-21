---
description: "Tareas de implementación de la feature 014-membresia-carnet"
---

# Tasks: Planes, anualidades, carnet y verificador del Área Peñasagra

**Input**: documentos de diseño de `specs/014-membresia-carnet/` (plan, research R1–R24,
data-model, contratos y quickstart).

**Tests**: incluidos (constitución V):

- pytest contra PostgreSQL real, también la concurrencia con dos conexiones;
- vitest (Node, sin jsdom, `renderToStaticMarkup`);
- Playwright con axe detrás de Caddy y la API de Mailpit;
- regresión con las referencias previas ya tomadas.

**Convenciones de las tareas**:

- `dc() { docker compose -f compose.yaml -f compose.dev.yaml "$@"; }` para todos los comandos de
  Compose.
- Los campos con restricciones se citan como `data-model.md Entidad.campo`. La regla canónica es
  la del modelo de datos; aquí solo se repite lo que la tarea añade.
- Cada historia termina con su tarea de **seguimiento**:
  - `docs/socios/ROADMAP.md` (§1 y §7), `docs/ROADMAP.md` (fila 14) y el punto de continuidad de
    `docs/ESTADO_PROYECTO.md`, con las pruebas ejecutadas y sus resultados;
  - un commit `feat(014): … (USn)`.
- Cada campo nuevo de entrada se registra en `ETIQUETAS_POR_RUTA` de `backend/app/main.py`, para
  que la validación responda 400 con el nombre que ve el usuario (R17).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: se puede hacer en paralelo (archivos distintos, sin dependencias pendientes).
- **[Story]**: historia de la spec (US1…US10).

---

## Phase 1: Setup (preparación, ya hecha)

**Purpose**: rama, línea base y referencias previas antes de tocar el inicio del área o el panel.

- [X] T001 Crear la rama `014-membresia-carnet` desde `main` limpio (`ba04b49`) y apuntar `.specify/feature.json` a `specs/014-membresia-carnet`
- [X] T002 Medir la línea base en la rama sin cambios: pytest **614 passed**, vitest **366 passed** (11 archivos), ruff `check` y `format --check` correctos (137 archivos), typecheck correcto y build con `dist/assets/index-*.js` de 302,27 kB y `Area-*.js` de 44,51 kB, referencia para comprobar que la web pública no crece
- [X] T003 Tomar las referencias previas con Compose en marcha:
  - `frontend/capturas/antes-014` (44 capturas, 0 con desbordamiento);
  - `frontend/capturas/logo-antes-014.json` (`verificar-logo.mjs --referencia --area`, 90 vistas);
  - `frontend/capturas/panel-antes-014.json` (`verificar-panel.mjs --referencia`);
  - `verificar-panel-aa.mjs` (0 incumplimientos en 81 vistas);
  - `frontend/capturas/antes-014-area` (inicio del área con sesión y Resumen del panel a 360, 768, 1024 y 1440 px, con el script temporal del *scratchpad*)
- [X] T004 Crear la cuenta temporal del panel `verificacion014` con `crear-admin --password-stdin`; la contraseña queda solo en el *scratchpad* de la sesión, fuera del repositorio

---

## Phase 2: Foundational (base, bloqueante)

**Purpose**: dependencia, configuración, tablas, servicios de membresía, carnet y planes,
filtro de registros, rutas vacías, infraestructura y armazones del frontend.

**⚠️ CRITICAL**: ninguna historia empieza antes de terminar esta fase.

### Backend

- [X] T005 Añadir `segno` con `cd backend && uv add segno` (versión fijada en `pyproject.toml` y `uv.lock`) y comprobar que la imagen de `api` se construye (`dc build api`) (R11)
- [X] T006 Ampliar `Settings` en `backend/app/core/config.py` con `carnet_secreto` (vacío por defecto), la constante `SECRETO_CARNET_DESARROLLO` y la propiedad `secreto_carnet`, que devuelve la configurada o, solo si `entorno != "produccion"`, la de desarrollo. El validador `_area_en_produccion` exige además, con el área encendida en producción, un `CARNET_SECRETO` de 32 caracteres o más, con un mensaje sin valores secretos (R21, FR-051). Añadir los casos (falta, 31 caracteres, 32 caracteres, área apagada) a `backend/tests/test_area_aislamiento.py`, junto a las pruebas del validador de la 013
- [X] T007 [P] Crear `backend/app/models/membresia.py` con los modelos:
  - `PlanSocio`: `data-model.md` `PlanSocio.id`, `PlanSocio.codigo`, `PlanSocio.nombre`, `PlanSocio.descripcion`, `PlanSocio.importe_centimos`, `PlanSocio.moneda`, `PlanSocio.visible`, `PlanSocio.renovacion_manual`, `PlanSocio.renovacion_automatica`, `PlanSocio.stripe_price_unico`, `PlanSocio.stripe_price_recurrente`, `PlanSocio.version`, `PlanSocio.creado_en` y `PlanSocio.actualizado_en`;
  - `Socio`: `data-model.md` `Socio.id`, `Socio.cuenta_id`, `Socio.numero`, `Socio.plan_id`, `Socio.renovacion`, `Socio.suspendido_en`, `Socio.motivo_suspension`, `Socio.version`, `Socio.creado_en` y `Socio.actualizado_en`;
  - `Anualidad`: `data-model.md` `Anualidad.id`, `Anualidad.socio_id`, `Anualidad.plan_id`, `Anualidad.inicio`, `Anualidad.fin`, `Anualidad.origen`, `Anualidad.medio`, `Anualidad.importe_centimos`, `Anualidad.moneda`, `Anualidad.motivo`, `Anualidad.cobrado_el`, `Anualidad.registrada_por`, `Anualidad.pago_id`, `Anualidad.revocada_en`, `Anualidad.motivo_revocacion`, `Anualidad.revocada_por` y `Anualidad.creado_en`, con `ck_anualidades_origen_coherente`, `ck_anualidades_revocacion_completa` y la `ExcludeConstraint` `ex_anualidades_sin_solape` (R5);
  - `Carnet`: `data-model.md` `Carnet.id`, `Carnet.socio_id`, `Carnet.token_hash`, `Carnet.creado_en` y `Carnet.revocado_en`, con el índice único parcial `uq_carnets_vigente`;
  - `Contador`: `data-model.md` `Contador.nombre` y `Contador.valor`.

  Registrarlos en `backend/app/models/__init__.py`.
- [X] T008 [P] Ampliar `backend/app/models/cuentas.py`:
  - columnas nuevas: `data-model.md` `Cuenta.invitada_en` y `Cuenta.invitada_por`;
  - columnas que pasan a anulables: `data-model.md` `Cuenta.condiciones_version` y `Cuenta.condiciones_aceptadas_en`;
  - los CHECK `condiciones_completas` y `condiciones_o_invitada`;
  - la propiedad `invitacion_pendiente`;
  - `data-model.md` `TokenCuenta.proposito` con `invitacion`.

  Añadir `"invitacion": timedelta(days=7)` a `VIGENCIA_TOKEN` en `backend/app/services/cuentas.py` (R12)
- [X] T009 Escribir la migración `backend/alembic/versions/0012_membresia.py` sobre `0011_area_cuentas`:
  - `upgrade`:
    - `CREATE EXTENSION IF NOT EXISTS btree_gist`;
    - las cinco tablas con sus CHECK, índices y la restricción de exclusión;
    - la siembra de `base` y `colaborador` (`data-model.md` «Siembra») y de `contadores ('socios', 0)`;
    - las columnas y los CHECK nuevos de `cuentas`, con `condiciones_*` anulables;
    - el CHECK de propósito ampliado.
  - `downgrade` completo (R12):
    - borrar los tokens `invitacion` y restaurar el CHECK;
    - suspender las cuentas con la invitación pendiente, con `motivo_suspension` y `suspendida_en`, `condiciones_version='pendiente'` y `condiciones_aceptadas_en=creado_en`, antes de restaurar `NOT NULL`;
    - borrar las columnas nuevas y las cinco tablas;
    - conservar la extensión.
- [X] T010 [P] Escribir `backend/tests/test_membresia_migracion.py`:
  - subir y bajar la 0012 sobre una base poblada (`importar_datos` y cuentas de la 013, una de ellas con la invitación pendiente) sin modificar los datos existentes, y comprobar que tras bajar esa cuenta queda suspendida;
  - planes sembrados sin importe y contador a 0;
  - la base rechaza:
    - un número 0 o repetido;
    - dos socios para una cuenta;
    - dos carnets vigentes para un socio;
    - una anualidad con `fin <= inicio`;
    - una manual sin medio o con importe 0;
    - una cortesía con importe distinto de 0 o con `cobrado_el`;
    - una `stripe` sin `pago_id`;
    - dos `pago_id` iguales;
    - dos anualidades no revocadas solapadas (y acepta dos encadenadas y una solapada si la otra está revocada);
    - una revocación sin motivo;
    - un plan con importe 0 o moneda distinta de `EUR`;
    - una cuenta no invitada sin condiciones;
    - un propósito desconocido.
- [X] T011 Crear `backend/app/services/membresia.py` con la parte de cálculo (R1, R2, data-model «Valores derivados»):
  - `sumar_meses`;
  - el dataclass `EstadoMembresia`, con `estado`, `socio_id`, `numero`, `plan`, `renovacion`, `vigente_hasta`, `caducada_en` e `inicio_siguiente`;
  - `estado(db, cuenta_id, ahora)` sobre las anualidades no revocadas y `data-model.md` `Socio.suspendido_en`;
  - `socio_vigente(db, cuenta_id, ahora)` (membresía `activa` y cuenta `activa`);
  - las expresiones SQL reutilizables `expr_estado`, `expr_vencimiento`, `expr_plan_mostrado` y `expr_origen_alta`, con `ahora` como parámetro.
- [X] T012 [P] Escribir `backend/tests/test_membresia_fechas.py` sobre `sumar_meses` y las reglas de fechas (SC-001):
  - 31-01 → 31-01;
  - 31-03 + 1 mes → 30-04;
  - 29-02 → 28-02;
  - hora conservada en UTC y un instante cercano al cambio de hora;
  - `vigente_hasta` con una cadena contigua, con un hueco por revocación y con una anualidad futura separada;
  - `vencimiento`, `caducada_en` e `inicio_siguiente` en cada caso.

  Las filas se insertan por SQL: el ayudante `conceder` no funciona hasta T031.
- [X] T013 [P] Escribir `backend/tests/test_membresia_estado.py`:
  - `sin_membresia` sin socio y con todas las anualidades revocadas;
  - `activa` en `inicio` y un microsegundo antes de `fin`, y `caducada` en `fin` exacto;
  - `suspendida` con anualidad vigente;
  - `socio_vigente` falso con la cuenta suspendida o dada de baja;
  - las expresiones SQL de T011 dan el mismo estado, vencimiento, plan mostrado y origen del alta que el cálculo en Python en un conjunto de casos (SC-006).

  Como en T012, las filas se insertan por SQL.
- [X] T014 Crear `backend/app/services/carnets.py` (R8, R9, R11):
  - `derivar_token(secreto, carnet_id)` con HMAC-SHA256 y base64url de 43 caracteres;
  - `emitir(db, socio, ahora)`, que guarda solo `data-model.md` `Carnet.token_hash` con `huella`;
  - `vigente_de(db, socio_id)`;
  - `regenerar(db, socio, actor_tipo, actor_id, motivo, causa)`, que marca `data-model.md` `Carnet.revocado_en`, emite otro y audita `carnet.regenerado`;
  - `revocar_de_socio(db, socio_id, ahora)`;
  - `url_verificador(s, token)` con `origen_publico`;
  - `trazado_qr(url)` con `segno`: corrección M, zona tranquila de 4 y trazado solo con `M`, `h`, `v` y `z`;
  - `titular(nombre, apellidos)` (P24, data-model «Valores derivados»);
  - `verificar(db, s, token, ahora)`: una sola consulta y siempre un HMAC; devuelve `("activo", titular, valido_hasta)` o `("no_activo",)`.
- [X] T015 [P] Crear `backend/app/services/planes.py` con `listar(db, solo_visibles)`, `obtener(db, id)`, la constante `PAGO_EN_LINEA = False` y `contratable(plan) → (bool, motivo)` con los dos mensajes de R14 (FR-040)
- [X] T016 [P] Crear el filtro `OcultarTokens` en `backend/app/core/registros.py`, que sustituye lo que sigue a `/api/area/verificar/` y `/verificar/` por `…` en los argumentos del registro, e instalarlo en el logger `uvicorn.access` desde `backend/app/main.py`. Escribir `backend/tests/test_registros.py`, que formatea un `LogRecord` con el formato de uvicorn y comprueba que el token no aparece y que otras rutas no cambian (R10, FR-029)
- [X] T017 Crear `backend/app/schemas/area_membresia.py` con las funciones de serialización por audiencia de los contratos:
  - `membresia_corredor`, `plan_area` (sin `stripe_price_*`), `carnet_corredor` y `verificacion` (exactamente las claves del contrato);
  - `anualidad_panel`, `socio_fila`, `socio_ficha` y `plan_panel` (nunca `token_hash`).

  Añadir `requiere_socio` (403 «No tienes una membresía activa.») a `backend/app/api/deps_area.py`. Crear los routers vacíos `backend/app/api/area_membresia.py`, `area_verificar.py`, `admin_area_socios.py` y `admin_area_planes.py`, con `dependencies=[Depends(area_activa)]`, y registrarlos en `backend/app/main.py` (R17)
- [X] T018 Añadir a `backend/tests/conftest.py`:
  - el ayudante `conceder(database_url, cuenta_id, *, plan="base", origen="cortesia", ahora=None, **kw)`, que llama a `membresia.conceder_anualidad` con una sesión propia y devuelve los identificadores;
  - el ayudante `socio_vigente(database_url)`, que crea una cuenta y le concede una anualidad;
  - el ayudante `token_carnet(database_url, socio_id)`, que deriva el token con el secreto de pruebas.

  `conceder_anualidad` se implementa en T031; hasta entonces el ayudante queda escrito pero sin usar.

### Infraestructura

- [X] T019 [P] Añadir `CARNET_SECRETO: ${CARNET_SECRETO:-}` al bloque `x-area-env` de `compose.yaml` (`api` y `worker`), documentarlo en `compose.produccion.yaml` y en `.env.example` sin valor, con la nota de 32 caracteres, `openssl rand -hex 32` y «no cambiar salvo compromiso: invalida todos los QR» (R21)
- [X] T020 [P] Ampliar el paso 1 de `deploy.sh`: con `AREA_ACTIVA=si`, exigir `CARNET_SECRETO` de 32 caracteres o más y sugerir `openssl rand -hex 32` (bash 3.2: `${VAR}` entre llaves antes de no ASCII); comprobar con `uv run --with shellcheck-py shellcheck deploy.sh`
- [X] T021 [P] Ampliar `infra/caddy/Caddyfile` según `contracts/rutas-web.md` (R18):
  - `@verificador` (`path_regexp ^/verificar/[A-Za-z0-9_-]{43}$` y área encendida) con `Referrer-Policy "no-referrer"`, `X-Robots-Tag "noindex"` y `Cache-Control "no-store"` y `rewrite /verificar/index.html`;
  - 404 para el resto de `/verificar*`, para `/verificar/index.html` pedido directamente (`orig_uri`) y para todo `/verificar*` con el área apagada;
  - `no-referrer` en `handle_errors` para `/verificar*`;
  - excluir `/verificar*` de `@plantilla`;
  - añadir `/area-penasagra/invitacion` a `@area`.

### Frontend

- [X] T022 [P] Añadir `/verificar` a `RUTAS_NOINDEX` en `frontend/src/seo/rutas.ts` y `Disallow: /verificar` a `frontend/public/robots.txt`; comprobar que el build genera `dist/verificar/index.html` con `noindex` y que `frontend/tests/metadatos.test.ts` sigue con 11 rutas públicas
- [X] T023 [P] Crear `frontend/src/area/lib/formato.ts` con funciones puras:
  - `numeroSocio(n)`: cuatro cifras, o las que tenga desde 10000;
  - `euros(centimos)`: «20,00 €» con `Intl`;
  - `centimosDeEuros(texto)`: admite «12», «12,5», «12,50» y «12.50»; rechaza negativos, más de dos decimales y texto;
  - `fechaHoraPeninsular(iso)`: «21/12/2027, 11:32» en Europe/Madrid;
  - `fechaPeninsular(iso)`.

  Ampliar `frontend/src/area/lib/cuenta.ts` con el tipo `Membresia` de `contracts/area-membresia.openapi.yaml` y crear los tipos `PlanArea`, `Carnet` y `Verificacion`.
- [X] T024 [P] Añadir «Socios» y «Planes» a `frontend/src/components/admin/area/secciones.ts`, en el orden Resumen, Socios, Cuentas, Planes y Auditoría (tipo `SeccionArea.ruta` ampliado). En `frontend/src/components/admin/area/AreaAdmin.tsx`, admitir `id` en `socios` y `planes`, con vistas provisionales, el aviso de demostración (`previewOnly`, sin API) y el de área apagada. Añadir a `frontend/src/components/admin/area/lib/api.ts` los tipos del panel de `contracts/admin-socios.openapi.yaml`
- [X] T025 Crear `frontend/tests/area-membresia.test.tsx` con la base: `numeroSocio` (1 → «0001», 42 → «0042», 12345 → «12345»), `euros`, `centimosDeEuros` (casos válidos y rechazos), `fechaHoraPeninsular` en invierno y en verano, y el orden de `SECCIONES_AREA`. Comprobar que `/pantallas/admin/area-penasagra/socios` y `/planes` (`previewOnly`) muestran el aviso «Vista de diseño» sin llamar a la API (constitución III), como `frontend/tests/area-cuentas.test.tsx`. Preparar en `frontend/tests/ortografia.test.tsx` la inclusión de los textos nuevos del área y del panel

### Punto de control de la base

- [X] T026 Reconstruir y migrar (`dc build`, `dc run --rm api alembic upgrade head`, `dc up -d`) y comprobar:
  - pytest completo y ruff;
  - vitest, typecheck y build;
  - `curl -I` a `/verificar/<43 caracteres>`: 200 con `noindex`, `no-referrer` y `no-store`;
  - `/verificar`, `/verificar/abc` y `/verificar/index.html`: 404;
  - `/area-penasagra/invitacion`: 200 con `Referrer-Policy: no-referrer` (FR-043);
  - con `AREA_ACTIVA=no dc up -d web api`, todas en 404.
- [X] T027 Seguimiento de la base en `docs/socios/ROADMAP.md`, `docs/ROADMAP.md` y `docs/ESTADO_PROYECTO.md`; commit `feat(014): base de membresía (tablas, cálculo, carnet, filtro de registros y rutas)`

**Checkpoint**: base lista; las historias pueden empezar.

---

## Phase 3: User Story 1 — Registrar una anualidad manual o de cortesía (P1) 🎯 MVP

**Goal**: desde la ficha de una cuenta, el panel registra una anualidad manual o de cortesía; la
primera crea el socio con el número siguiente y su carnet.

**Independent Test**: registrar una anualidad manual para una cuenta sin membresía (socio 0001,
anualidad de doce meses que empieza ahora, carnet y auditoría) y otra más, que empieza cuando
termina la primera.

### Tests for User Story 1

- [X] T028 [P] [US1] Escribir la parte del alta de `backend/tests/test_admin_socios.py`:
  - **Alta manual**: crea el socio con el número 1 y el carnet; la anualidad cubre `[ahora, ahora + 12 meses)`; audita `socio.creado` y `anualidad.registrada` con administrador, origen, medio, importe, modalidad, fechas y motivo.
  - **Cortesía**: importe 0, sin medio.
  - **Renovación con una vigente**: empieza en su `fin` y el número no cambia. Tras caducar: empieza ahora.
  - **400 nombrando el campo**:
    - sin motivo o con 2 o 501 caracteres;
    - manual sin medio o con importe 0, negativo o no entero;
    - cortesía con importe o con medio;
    - `cobrado_el` futura;
    - `origen=stripe`;
    - plan desconocido.
  - **Fecha de cobro antigua** (anterior a la apertura del área): se admite y no cambia las fechas de la anualidad.
  - **409**:
    - cuenta suspendida o dada de baja, con el motivo;
    - `inicio_previsto` distinto del calculado (un doble envío con `null` crea una sola anualidad).
  - **Ficha de la cuenta**: devuelve `membresia` con `inicio_siguiente`.
  - **Aislamiento**: una cookie de corredor da 401 y sin Origin o CSRF da 403.
- [X] T029 [P] [US1] Escribir `backend/tests/test_membresia_concurrencia.py` con dos conexiones reales (SC-005):
  - 20 repeticiones de dos altas simultáneas para la misma cuenta dan un solo socio y un solo número, y dos anualidades encadenadas sin solape;
  - altas simultáneas de cuentas distintas dan números consecutivos sin huecos;
  - una transacción deshecha no consume número;
  - un `INSERT` directo solapado lo rechaza la base.
- [X] T030 [P] [US1] Añadir a `frontend/tests/area-membresia.test.tsx` el marcado del formulario de alta:
  - campos con etiqueta;
  - el medio y la fecha de cobro solo con «Registrada por administración»;
  - el importe fijo en 0 con «Cortesía»;
  - la confirmación «Empezará ahora» o «Empezará el <fecha>»;
  - la etiqueta de cada origen («Registrada por administración · Efectivo», «Cortesía», «Pago en línea»).

### Implementation for User Story 1

- [X] T031 [US1] Implementar `conceder_anualidad` en `backend/app/services/membresia.py` (R3, R4, R16):
  - bloquea la cuenta (`FOR UPDATE`) y exige `cuentas.estado = 'activa'` (`CuentaNoActiva` con el motivo);
  - la primera vez crea el socio con `data-model.md` `Socio.numero` del `UPDATE contadores … RETURNING` (`data-model.md` `Contador.valor`) y su carnet (`carnets.emitir`);
  - calcula `data-model.md` `Anualidad.inicio` y `Anualidad.fin` y compara `inicio_previsto` (409);
  - valida y guarda `data-model.md` `Anualidad.plan_id`, `Anualidad.origen`, `Anualidad.medio`, `Anualidad.importe_centimos`, `Anualidad.motivo` (3–500), `Anualidad.cobrado_el` (no futura en Europe/Madrid) y `Anualidad.registrada_por`;
  - actualiza `data-model.md` `Socio.plan_id`;
  - traduce el `23P01` de la exclusión a 409;
  - audita `socio.creado` y `anualidad.registrada` (R13).
- [X] T032 [US1] Añadir a `backend/app/api/admin_area_socios.py`:
  - `POST /api/admin/area/cuentas/{id}/anualidades` (`requiere_escritura`, 201 con la ficha del socio);
  - `GET /api/admin/area/socios/{id}` con la ficha de `contracts/admin-socios.openapi.yaml` (`SocioFicha`, que US5 completa).

  Registrar las etiquetas «modalidad», «origen», «medio de pago», «importe», «motivo», «fecha de cobro» y «fecha de inicio» en `ETIQUETAS_POR_RUTA`.
- [X] T033 [US1] Ampliar la ficha de la cuenta de la 013 (`_ficha` en `backend/app/api/admin_area_cuentas.py` y `cuenta_panel_ficha` en `backend/app/schemas/area_cuenta.py`) con el bloque `membresia` (`socio_id`, `numero`, `estado`, `vigente_hasta`, `inicio_siguiente`) de `MembresiaCuenta`
- [X] T034 [US1] Crear en el panel:
  - `frontend/src/components/admin/area/FormularioAnualidad.tsx`: diálogo `confirm-modal` con modalidad, origen, medio, importe en euros, motivo y fecha de cobro, la confirmación con `inicio_siguiente` y los errores por campo; ante el 409, recarga la ficha y vuelve a confirmar;
  - en `FichaCuenta.tsx`, «Registrar anualidad» y «Ver socio n.º 0042»;
  - `FichaSocio.tsx` inicial: datos, estado, número, modalidad y anualidades con el origen en palabras;
  - la ruta `socios/{id}` en `AreaAdmin.tsx`.
- [X] T035 [US1] Crear `frontend/scripts/verificar-area-membresia.mjs` con su infraestructura:
  - instantánea previa de `limites_login` y de `contadores`;
  - cuentas `@example.test` y lectura de Mailpit;
  - `contextoPanel` y `contextoConSesion`, como en `verificar-area-cuentas.mjs`;
  - limpieza final, en orden: carnets, anualidades, socios, cuentas, auditoría de esas entidades, correos, claves nuevas de límites, valor anterior del contador y mensajes de Mailpit.

  Primer recorrido: alta manual desde la ficha de la cuenta (confirmación «Empezará ahora»), número asignado y segunda alta («Empezará el …») a 360, 768, 1024 y 1440 px, con axe 0 y sin desbordamiento. Medir el alta desde la ficha de la cuenta hasta la confirmación: menos de 1 minuto (SC-008).
- [X] T036 [US1] Ejecutar pytest, ruff, vitest, typecheck y `verificar-area-membresia.mjs`; seguimiento en `docs/socios/ROADMAP.md`, `docs/ROADMAP.md` y `docs/ESTADO_PROYECTO.md`; commit `feat(014): alta manual y de cortesía (US1)`

---

## Phase 4: User Story 2 — Ver mi carnet de socio (P1)

**Goal**: el inicio del área muestra el carnet al socio vigente y «Hazte socio», «Renovar» o el
aviso de suspensión en los demás casos.

**Independent Test**: con una cuenta socia a 360 px, el carnet se lee entero; «Ampliar QR» se
cierra con Esc; una cuenta sin membresía ve «Hazte socio».

### Tests for User Story 2

- [X] T037 [P] [US2] Escribir `backend/tests/test_carnet.py`:
  - `GET /api/area/yo` con `membresia` en cada estado (`numero`, `plan`, `vigente_hasta` y `caducada_en`);
  - `GET /api/area/yo/carnet`:
    - 403 sin membresía, caducada o suspendida;
    - 200 para el socio vigente, también sin verificar el correo;
    - el mismo `qr.trazado` en dos peticiones (mismo token);
    - el trazado es el de `trazado_qr(url_verificador(token))`, así que el QR solo codifica la URL;
    - ningún campo con el correo ni el token;
  - con otro `CARNET_SECRETO`, la petición regenera el carnet: el anterior queda revocado y se audita `carnet.regenerado` con actor `sistema`;
  - `GET /api/area/planes`: solo los visibles, sin `stripe_price_*`, `contratable` falso con «Importe pendiente de aprobación.» o «El pago en línea aún no está disponible.»;
  - una cookie del panel no abre estas rutas.
- [X] T038 [P] [US2] Añadir a `frontend/tests/area-membresia.test.tsx` el marcado del bloque de membresía:
  - **`Carnet`**: «N.º de socio 0042», nombre, modalidad, «Activa» en `pill`, «Válida hasta 21/12/2027, 11:32», `<svg role="img">` con un `<path>`, «Ampliar QR» y «Corremos por Adriana»;
  - **activa**: el hueco «Aún no hay ventajas publicadas»;
  - **`sin_membresia`**: «Hazte socio» con las modalidades, «Importe pendiente de aprobación» sin ningún importe inventado, el motivo y el enlace a `/contacto`;
  - **`caducada`**: «Renovar», «Caducó el …» y el enlace a `/contacto` (FR-022);
  - **`suspendida`**: el aviso sin carnet.

  Añadir los textos a `frontend/tests/ortografia.test.tsx`.

### Implementation for User Story 2

- [X] T039 [US2] Rellenar `membresia` en `cuenta_yo` (`backend/app/schemas/area_cuenta.py` y `GET /api/area/yo`) con `membresia.estado`. En `backend/app/api/area_membresia.py`, implementar:
  - `GET /api/area/planes` (`requiere_cuenta`, `planes.listar(solo_visibles=True)`);
  - `GET /api/area/yo/carnet` (`requiere_socio`), con el socio bloqueado: si no hay carnet vigente, o su huella no coincide con el token derivado del secreto actual, lo emite o regenera (R8) y devuelve `carnet_corredor` con `trazado_qr`.
- [X] T040 [US2] Crear `frontend/src/area/componentes/Carnet.tsx` (logotipo con `LogoImg`, datos, QR en `<svg viewBox="0 0 n n">` con `shape-rendering="crispEdges"`, «Ampliar QR» con el `Dialogo` de la 013). En `frontend/src/area/pantallas/Inicio.tsx`, sustituir `HazteSocio` por `BloqueMembresia`, con los cuatro estados y sus cinco variantes de carga y error; pide `/api/area/planes` o `/api/area/yo/carnet` según el estado. Añadir los textos a `frontend/src/area/lib/textos.ts` y los estilos a `frontend/src/styles/area.css`: carnet legible entero a 360 px, sin tocar `globals.css` ni `ajustes.css`
- [X] T041 [US2] Ampliar `frontend/scripts/verificar-area-membresia.mjs`:
  - carnet del socio a 360, 768, 1024 y 1440 px, sin desbordamiento y con axe 0;
  - «Ampliar QR» con teclado: el foco queda dentro, Esc cierra y el foco vuelve al botón;
  - el mismo trazado en dos contextos;
  - «Hazte socio» de una cuenta sin membresía;
  - «Renovar» (anualidad caducada por SQL) y aviso de suspensión (`suspendido_en` por SQL), restaurados al terminar.
- [X] T042 [US2] Adaptar `frontend/scripts/verificar-area-cuentas.mjs` al bloque nuevo («Hazte socio» sigue para la cuenta sin membresía; cambian los selectores del bloque) y ejecutarlo completo
- [X] T043 [US2] Ejecutar pytest, ruff, vitest, typecheck, build y los dos scripts; capturas del inicio del área en `frontend/capturas/despues-014-area` comparadas con `antes-014-area` (solo cambia el bloque de membresía); seguimiento y commit `feat(014): carnet en el inicio del área (US2)`

---

## Phase 5: User Story 3 — Verificar un carnet en un comercio (P1)

**Goal**: el QR lleva a `/verificar/<token>`, que muestra el estado actual sin cuenta y sin datos
de más.

**Independent Test**: un socio vigente da «Socio activo» con «Ana V.» y la vigencia. Uno
suspendido, uno caducado, uno revocado y un código inventado dan el mismo «Membresía no activa».

### Tests for User Story 3

- [X] T044 [P] [US3] Escribir `backend/tests/test_verificador.py`:
  - **Activo**: exactamente `{resultado, titular, valido_hasta}`. Titular P24:
    - «Ana» y «Vega Ruiz» → «Ana V.»;
    - «de la Vega» → «Ana D.»;
    - «'Ñúñez» → «Ana Ñ.»;
    - sin apellidos → «Ana».
  - **No activo**: cuerpo y cabeceras idénticos para membresía caducada, suspendida, carnet regenerado, carnet revocado, cuenta suspendida, cuenta dada de baja y token desconocido.
  - **Tiempo** (SC-004): 20 comprobaciones de cada caso no activo, con una diferencia media inferior a 100 ms.
  - **Cabeceras**: `X-Robots-Tag: noindex`, `Referrer-Policy: no-referrer` y `Cache-Control: no-store` en 200, 404 y 429.
  - **Token mal formado**: 404, y cuenta en el límite.
  - **Límite**:
    - el resultado 31 no activo desde una IP da 429 con `Retry-After` y «… en N minutos.»;
    - durante el bloqueo, también un código vigente da 429;
    - los resultados activos no cuentan;
    - otra IP no se ve afectada.
  - **Sesión**: funciona sin sesión y con cualquier cookie.
  - **Área apagada**: 404.
  - **Contenido público**: `/api/content` no contiene nada del área (BASE_COMUN §10).
- [X] T045 [P] [US3] Añadir a `frontend/tests/area-membresia.test.tsx` el marcado de `Verificador` en sus cinco estados:
  - carga;
  - «Socio activo — Asociación Peñasagra» con el titular y «Válida hasta»;
  - «Membresía no activa» sin ningún dato;
  - «No se ha podido verificar» con «Reintentar»;
  - límite con los minutos.

  El resultado va en `role="status"`, sin cabecera ni pie de la web y con el enlace a `/`. Añadir los textos a `ortografia.test.tsx`.

### Implementation for User Story 3

- [X] T046 [US3] Implementar `GET /api/area/verificar/{token}` en `backend/app/api/area_verificar.py` (R9):
  - forma `^[A-Za-z0-9_-]{43}$` (si no, 404 y cuenta en el límite);
  - `frenar_si_bloqueado` con `clave_limite("verificar-carnet", ip)`, 30 en `VENTANA_CORTA`, antes de consultar;
  - `carnets.verificar`;
  - un fallo registrado por cada `no_activo`;
  - las cabeceras en todas las respuestas, también en los errores, con un manejador propio de 404 y 429 para esta ruta.
- [X] T047 [US3] Crear `frontend/src/area/pantallas/Verificador.tsx`: token de `location.pathname`, `fetch` sin credenciales necesarias, estados de T045 y «Reintentar» que repite la petición. Añadir a `frontend/src/components/Site.tsx`:
  - `case 'verificar'`, con un retorno anticipado sin `Header` ni `Footer` y `React.lazy(() => import('@/area/pantallas/Verificador'))`;
  - el `useEffect` no pide `/api/content` en `/verificar`.

  Estilos en `frontend/src/styles/area.css`. Comprobar con el build que `index-*.js` solo crece en el cargador dinámico (R18)
- [X] T048 [US3] Ampliar `frontend/scripts/verificar-area-membresia.mjs`:
  - token del carnet calculado con el HMAC y el secreto de desarrollo o `CARNET_SECRETO`;
  - `/verificar/<token>` a 360, 768, 1024 y 1440 px: «Socio activo», titular y vigencia en menos de 2 s desde la navegación (SC-002), sin cabecera ni pie, axe 0 y sin desbordamiento;
  - todas las peticiones al mismo origen y ninguna a `/api/content`;
  - cabeceras de la página y de la API;
  - un token alterado da «Membresía no activa»;
  - `/verificar/abc` da 404;
  - la API interceptada con un 500 da «No se ha podido verificar», y «Reintentar» lo resuelve.
- [X] T049 [US3] Con Compose real (uvicorn y Caddy), pedir `/api/area/verificar/<token>` y comprobar que `dc logs api | grep -c <token>` da 0 y que la línea de acceso muestra `/api/area/verificar/…` (R10)
- [X] T050 [US3] Ejecutar pytest, ruff, vitest, typecheck, build y el script; seguimiento y commit `feat(014): verificador público del carnet (US3)`

---

## Phase 6: User Story 4 — Dejar de reconocer a un socio en el instante del vencimiento (P1)

**Goal**: el carnet y el verificador dejan de valer en el instante exacto del fin o de la
suspensión o baja de la cuenta, sin ningún proceso.

**Independent Test**: una anualidad que termina en T da «Socio activo» un instante antes y
«Membresía no activa» en T, sin ejecutar nada entre medias.

### Tests for User Story 4

- [X] T051 [P] [US4] Añadir a `backend/tests/test_verificador.py` y `backend/tests/test_carnet.py`:
  - con `data-model.md` `Anualidad.fin` puesto a `now() + 2 s` por SQL, el verificador y `/yo` dicen «activo» antes y «no activo» o `caducada` después, con 1 s de margen (SC-003), y `/yo/carnet` pasa a 403;
  - una renovación anticipada sigue activa sin interrupción al cruzar el primer `fin`;
  - suspender la cuenta (013) o darla de baja la deja «no activa» en la siguiente comprobación;
  - la baja revoca el carnet en la misma transacción (`data-model.md` `Carnet.revocado_en`) y conserva número y anualidades (FR-047).

### Implementation for User Story 4

- [X] T052 [US4] En `dar_de_baja` de `backend/app/services/cuentas.py`, revocar el carnet vigente del socio (`carnets.revocar_de_socio`) en la misma transacción y auditar `carnet.revocado` con `causa: baja` (R8, R13). Comprobar que ningún cálculo de estado usa caché ni datos guardados (R1)
- [X] T053 [US4] Ampliar `frontend/scripts/verificar-area-membresia.mjs` con el vencimiento exacto: `fin = now() + 15 s` por SQL; antes, «Socio activo»; después, «Membresía no activa» en el verificador y «Renovar» en el inicio, sin ejecutar nada; se restaura al terminar
- [X] T054 [US4] **Punto de control del MVP (US1–US4)**:
  - pytest completo y ruff;
  - vitest, typecheck y build;
  - `verificar-area-membresia.mjs` y `verificar-area-cuentas.mjs`;
  - con `AREA_ACTIVA=no`, `/verificar/<token>`, `/area-penasagra/invitacion` y las rutas nuevas de la API dan 404.

  Seguimiento y commit `feat(014): vencimiento exacto y baja que revoca el carnet (US4)`

**Checkpoint**: MVP listo (alta manual, carnet, verificador y vencimiento exacto).

---

## Phase 7: User Story 5 — Buscar socios, ver su ficha y exportar (P2)

**Goal**: listado paginado y filtrado en el servidor, ficha completa y exportación CSV auditada.

**Independent Test**: con socios en distintos estados, cada filtro devuelve el mismo total que un
recuento directo. La ficha muestra todo el historial. El CSV abierto muestra como texto una
celda que empezaba por «=».

### Tests for User Story 5

- [X] T055 [P] [US5] Ampliar `backend/tests/test_admin_socios.py` con el listado, la ficha y la exportación:
  - **Listado**:
    - con un conjunto de socios en cada estado, cada filtro (`q` por número, nombre, apellidos y correo, `estado`, `estado_cuenta`, `plan`, `renovacion`, `origen_alta`, fechas de alta y de vencimiento y `caducan_en_dias`) da el mismo `total` que una consulta directa;
    - `%`, `_` y `\` se buscan como texto;
    - orden por número estable entre páginas;
    - 400 con `limite` 101, `desde` posterior a `hasta`, `caducan_en_dias` 0 o 367, o un estado desconocido.
  - **Ficha**: anualidades revocadas incluidas, nombres de quien registró y revocó, `carnet_emitido_en`, `ultimas_acciones` e `inicio_siguiente`.
  - **CSV**:
    - BOM, `;` y CRLF;
    - las once columnas de `contracts/admin-socios.openapi.yaml`, sin teléfono ni tallas;
    - número con cuatro cifras, estados en palabras y fechas dd/mm/aaaa;
    - un apóstrofo delante de `=`, `+`, `-`, `@`, tabulador y retorno;
    - el filtro vacío da solo la cabecera;
    - exactamente un `socios.exportados` por petición, con los filtros, `busqueda: true` sin el texto de `q` y el número de filas (SC-007).
  - **Aislamiento**: una cookie de corredor da 401.
- [X] T056 [P] [US5] Añadir a `frontend/tests/area-membresia.test.tsx`: las funciones puras `filtrosDeUrl` y `urlDeFiltros` (ida y vuelta, y descarte de valores desconocidos), el marcado de la tabla de socios (número con cuatro cifras, estado en palabras, origen del alta en palabras —«Registrada por administración», «Cortesía»— y «Cuenta dada de baja») y el de la ficha (origen y revocación)

### Implementation for User Story 5

- [X] T057 [US5] Implementar en `backend/app/services/membresia.py` (R15, R22):
  - `listar_socios(db, filtros, limite, desplazamiento, ahora)`, con las expresiones de T011, la búsqueda trigrama de la 013 y el número si `q` son cifras;
  - `exportar_csv(db, filtros, ahora)`, con la neutralización de fórmulas y la auditoría `socios.exportados`;
  - `ficha_socio(db, socio_id, ahora)`.
- [X] T058 [US5] Añadir a `backend/app/api/admin_area_socios.py` `GET /api/admin/area/socios` y `GET /api/admin/area/socios/exportar` (`text/csv; charset=utf-8`, `Content-Disposition` con `socios-AAAA-MM-DD.csv`), y completar `GET /api/admin/area/socios/{id}` según `contracts/admin-socios.openapi.yaml`
- [X] T059 [US5] Crear `frontend/src/components/admin/area/Socios.tsx`:
  - búsqueda y filtros sincronizados con la URL (`history.replaceState`);
  - tabla paginada con el patrón de `Cuentas.tsx` y `Paginacion`, con las columnas de FR-031 y el origen del alta en palabras (FR-016);
  - los cinco estados de FR-052 con `useDatosPanel`, `Cargando` y `ErrorCarga` (vacío, carga, error con Reintentar, sesión caducada y acceso denegado);
  - «Exportar CSV» con una confirmación que muestra el número de filas, y descarga con `fetch` y `Blob`.

  Completar `FichaSocio.tsx` con contacto, estado de la cuenta y de la membresía, anualidades con todos sus datos, carnet y últimas acciones. Engancharlas en `AreaAdmin.tsx`.
- [X] T060 [US5] Ampliar `frontend/scripts/verificar-area-membresia.mjs`: búsqueda por número y por nombre, filtros por estado con el total esperado, exportación descargada y leída (BOM, columnas y una celda «=» de un nombre de prueba con el apóstrofo), auditoría de la exportación y vistas a 4 anchos con axe 0
- [X] T061 [US5] Ejecutar pytest, ruff, vitest, typecheck y el script; seguimiento y commit `feat(014): listado, ficha y exportación de socios (US5)`

---

## Phase 8: User Story 6 — Suspender o reactivar a un socio y regenerar su carnet (P2)

**Goal**: acciones con motivo y control de versión, con efecto inmediato en el carnet y el
verificador.

**Independent Test**: suspender da «Membresía no activa» en la siguiente lectura; reactivar lo
devuelve a «Socio activo»; regenerar invalida el QR anterior.

### Tests for User Story 6

- [X] T062 [P] [US6] Ampliar `backend/tests/test_admin_socios.py` con suspender, reactivar y regenerar:
  - **Suspender**: guarda `data-model.md` `Socio.suspendido_en` y `Socio.motivo_suspension`, incrementa `Socio.version` y audita `socio.suspendido`. El verificador y `/yo` lo reflejan en la siguiente petición.
  - **Reactivar**: vuelve a activo sin crear anualidades.
  - **409 sin cambios**: una versión vieja, suspender una ya suspendida y reactivar una no suspendida.
  - **Regenerar**: el token anterior da «no activo» y el nuevo «activo»; audita con el motivo; con la cuenta dada de baja da 409.
  - **400**: un motivo de 2 o 501 caracteres.
- [X] T063 [P] [US6] Añadir a `frontend/tests/area-membresia.test.tsx` el marcado de los diálogos de suspender, reactivar y regenerar: motivo obligatorio, aviso del efecto («El carnet dejará de valer al instante») y mensaje de conflicto

### Implementation for User Story 6

- [X] T064 [US6] Implementar `suspender(db, socio_id, motivo, version, admin_id)` y `reactivar(...)` en `backend/app/services/membresia.py` (R6), con `FOR UPDATE`, comparación de `data-model.md` `Socio.version` y auditoría; usar `carnets.regenerar` con `causa: panel`
- [X] T065 [US6] Añadir a `backend/app/api/admin_area_socios.py` `POST /socios/{id}/suspender`, `/reactivar` y `/carnet/regenerar` según `contracts/admin-socios.openapi.yaml`
- [X] T066 [US6] Añadir a `frontend/src/components/admin/area/FichaSocio.tsx` las acciones «Suspender», «Reactivar» y «Regenerar carnet», cada una con su diálogo y motivo; ante el 409, mensaje y recarga de la ficha. La ficha resuelve los cinco estados de FR-052, también el socio inexistente («Este socio no existe.»)
- [X] T067 [US6] Ampliar `frontend/scripts/verificar-area-membresia.mjs`: suspender (verificador «Membresía no activa» e inicio con el aviso), reactivar («Socio activo»), regenerar (QR anterior no activo y nuevo activo) y conflicto con dos pestañas; cada diálogo abierto a 360, 768, 1024 y 1440 px con axe 0 y sin desbordamiento (constitución I, SC-009)
- [X] T068 [US6] Ejecutar las pruebas y el script; seguimiento y commit `feat(014): suspender, reactivar y regenerar el carnet (US6)`

---

## Phase 9: User Story 7 — Configurar los planes (P2)

**Goal**: editar los dos planes, sin crear ni borrar, con control de versión y sin tocar los
históricos.

**Independent Test**: poner un importe a Base: «Hazte socio» lo muestra, las anualidades ya
registradas conservan su importe y dos pestañas dan conflicto.

### Tests for User Story 7

- [X] T069 [P] [US7] Escribir `backend/tests/test_admin_planes.py`:
  - `GET /planes` devuelve dos planes en orden `base` y `colaborador`;
  - `PATCH` de `data-model.md` `PlanSocio.nombre`, `PlanSocio.descripcion`, `PlanSocio.importe_centimos` (nulo o de 1 a 100 000 000), `PlanSocio.visible` y `PlanSocio.renovacion_manual` incrementa `PlanSocio.version` y audita `plan.actualizado` con los cambios;
  - 409 con una versión vieja;
  - 400 nombrando el campo con `codigo`, `moneda`, `renovacion_automatica`, `stripe_price_unico` o `stripe_price_recurrente`, y con un importe negativo, 0 o fraccionario;
  - cambiar el importe no altera `data-model.md` `Anualidad.importe_centimos`;
  - un plan oculto desaparece de `/api/area/planes`;
  - `contratable` sigue falso con importe;
  - no existen `POST` ni `DELETE`;
  - una cookie de corredor da 401.
- [X] T070 [P] [US7] Añadir a `frontend/tests/area-membresia.test.tsx` el marcado de `EditorPlan`: importe en euros, renovación automática y referencias de precio desactivadas con «Llegan con el pago en línea», y lista sin «Nuevo plan»

### Implementation for User Story 7

- [X] T071 [US7] Implementar `actualizar(db, plan_id, cambios, version, admin_id)` en `backend/app/services/planes.py` (R14), con validación, 409 y auditoría, y `GET /api/admin/area/planes`, `GET /planes/{id}` y `PATCH /planes/{id}` en `backend/app/api/admin_area_planes.py`. Registrar las etiquetas «nombre», «descripción», «importe», «visibilidad», «renovación manual» y «versión»
- [X] T072 [US7] Crear `frontend/src/components/admin/area/Planes.tsx` y `EditorPlan.tsx` (patrón `admin-editor`, importe en euros con `centimosDeEuros`, `version`, mensaje de conflicto y los cinco estados de FR-052) y engancharlos en `AreaAdmin.tsx`
- [X] T073 [US7] Ampliar `frontend/scripts/verificar-area-membresia.mjs`: editar el importe y la descripción de Base, ver «20,00 €» en «Hazte socio» de una cuenta sin membresía sin opción de contratar, conflicto con dos pestañas, la lista y el editor a 360, 768, 1024 y 1440 px con axe 0 y sin desbordamiento (constitución I, SC-009) y restaurar el plan como estaba
- [X] T074 [US7] Ejecutar las pruebas y el script; seguimiento y commit `feat(014): configuración de los planes (US7)`

---

## Phase 10: User Story 10 — Crear la cuenta de una persona e invitarla (P2)

**Goal**: el panel crea una cuenta con la invitación pendiente; la persona la activa con el
enlace, fija su contraseña y acepta las condiciones.

**Independent Test**: crear e invitar, registrar la anualidad, abrir el enlace, fijar la
contraseña aceptando las condiciones y ver el carnet con la sesión iniciada.

### Tests for User Story 10

- [X] T075 [P] [US10] Escribir `backend/tests/test_invitacion.py`:
  - **Invitar**:
    - crea la cuenta `activa` y sin verificar, con `data-model.md` `Cuenta.invitada_en` y `Cuenta.invitada_por` rellenas y `Cuenta.condiciones_version` y `Cuenta.condiciones_aceptadas_en` nulas;
    - encola `invitacion` con un enlace de 7 días;
    - audita `cuenta.invitada`;
    - normaliza el correo;
    - 409 con `cuenta_id` si ya existe;
    - 400 nombrando el campo.
  - **Antes de aceptar**:
    - el acceso con cualquier contraseña da el 401 genérico; en 20 intentos de cada tipo, la diferencia media con un correo inexistente es inferior a 100 ms (FR-044, como el FR-009 de la 013);
    - `password/solicitar`, `cuentas` y `correo/reenviar` responden igual que siempre y encolan una invitación nueva, que invalida la anterior.
  - **Reenviar**:
    - `reenviar-invitacion` invalida el enlace anterior y audita;
    - da 409 si no está pendiente;
    - `reenviar-verificacion` (013) da 409 si la invitación está pendiente.
  - **Anualidad**: se acepta con la invitación pendiente.
  - **Aceptar**:
    - con una contraseña P20 y las condiciones: verificada, `condiciones_*` rellenas, sesión abierta (cookies), auditoría `cuenta.invitacion_aceptada` y el carnet visible;
    - un error de contraseña o de condiciones no consume el enlace;
    - un enlace usado, caducado o de una cuenta suspendida da 400 con su mensaje;
    - los enlaces no válidos cuentan en `area:verificar:<ip>`.
- [X] T076 [P] [US10] Añadir a `frontend/tests/area-membresia.test.tsx` el marcado de `Invitacion` (contraseña con «Mostrar/Ocultar», condiciones, errores y enlace usado o caducado con cómo pedir otro) y del diálogo «Crear cuenta e invitar» (409 con el enlace a la ficha). Añadir los textos a `ortografia.test.tsx`

### Implementation for User Story 10

- [X] T077 [US10] Ampliar `backend/app/services/cuentas.py` (R12):
  - `crear_e_invitar(db, s, datos, admin_id)` (`hash_password='!'`, `CorreoOcupado` con el `id`);
  - `reenviar_invitacion(db, s, cuenta, actor)`;
  - `aceptar_invitacion(db, s, token, password, acepta)`;
  - `autenticar` trata la invitación pendiente como un correo inexistente (`HASH_FICTICIO`);
  - `registrar`, `solicitar_restablecimiento` y `reenviar_verificacion` reenvían la invitación si está pendiente.

  Añadir la plantilla `invitacion` a `backend/app/correo/plantillas.py` (texto y HTML, identidad, nombre, enlace a `/area-penasagra/invitacion?token=…` y caducidad en Europe/Madrid).
- [X] T078 [US10] Añadir a la API:
  - en `backend/app/api/admin_area_socios.py`: `POST /api/admin/area/cuentas/invitar` y `/cuentas/{id}/reenviar-invitacion`;
  - el 409 de `reenviar-verificacion` en `backend/app/api/admin_area_cuentas.py`;
  - `invitacion_pendiente`, `invitada_en` e `invitada_por` en `cuenta_panel` y `cuenta_panel_ficha` (`backend/app/schemas/area_cuenta.py`);
  - en `backend/app/api/area_cuenta.py`: `POST /api/area/invitacion/aceptar` (Origin, límite de enlaces no válidos y cookies como `POST /sesion`).

  Registrar las etiquetas «enlace», «contraseña» y «condiciones».
- [X] T079 [US10] Crear `frontend/src/area/pantallas/Invitacion.tsx` (token con `useTokenDeLaUrl` y retirado de la URL, `CampoPassword`, condiciones y paso a `/area-penasagra` con la sesión; sin token, enlace no válido y error recuperable con Reintentar, FR-052) y añadir la ruta `invitacion` a `frontend/src/area/Area.tsx`. En el panel:
  - «Crear cuenta e invitar» en `Cuentas.tsx`;
  - «Invitación pendiente» y «Reenviar invitación» en `FichaCuenta.tsx`.
- [X] T080 [US10] Ampliar `frontend/scripts/verificar-area-membresia.mjs`:
  - crear e invitar desde el panel;
  - el acceso falla antes de aceptar;
  - registrar la anualidad;
  - abrir el enlace de Mailpit, comprobar que el token sale de la URL, fijar la contraseña y aceptar;
  - ver el carnet en menos de 3 minutos (SC-012);
  - abrir el enlace otra vez («Este enlace ya se ha usado.»);
  - vistas a 4 anchos con axe 0.
- [X] T081 [US10] Ejecutar las pruebas, el script y `verificar-area-cuentas.mjs`; seguimiento y commit `feat(014): crear cuenta e invitar (US10, decisión P22)`

---

## Phase 11: User Story 8 — Ver el resumen del área (P3)

**Goal**: indicadores de socios y altas del periodo por origen, cada uno con el enlace a su
listado con el mismo total.

**Independent Test**: con datos conocidos, cada indicador coincide con un recuento directo y su
enlace abre un listado con el mismo total.

### Tests for User Story 8

- [X] T082 [P] [US8] Ampliar `backend/tests/test_admin_socios.py` con el resumen:
  - `GET /api/admin/area/resumen` mantiene `cuentas`, `correos` y `worker` de la 013;
  - `socios` con `vigentes`, `caducan_7`, `caducan_30`, `caducados`, `suspendidos` y `altas` por origen;
  - cada `total` es igual a un recuento directo y al `total` de `GET /socios` con su `filtro` (SC-006);
  - el periodo por defecto son los últimos 30 días, se puede elegir otro y `desde` posterior a `hasta` da 400.
- [X] T083 [P] [US8] Añadir a `frontend/tests/area-membresia.test.tsx` el marcado del bloque «Socios» del resumen: indicadores con sus enlaces construidos con `filtro`, el periodo y las altas separadas en «Pago en línea», «Registradas por administración» y «Cortesía»

### Implementation for User Story 8

- [X] T084 [US8] Implementar `resumen(db, desde, hasta, ahora)` en `backend/app/services/membresia.py` (R15) y mover `GET /api/admin/area/resumen` de `backend/app/api/admin_area_cuentas.py` a `backend/app/api/admin_area_socios.py`, con `desde` y `hasta` y el cuerpo ampliado de forma aditiva
- [X] T085 [US8] Ampliar `frontend/src/components/admin/area/Resumen.tsx` con el bloque «Socios»: indicadores enlazados a `/admin/area-penasagra/socios?<filtro>` y periodo con dos campos de fecha
- [X] T086 [US8] Ampliar `frontend/scripts/verificar-area-membresia.mjs`: cada enlace del resumen abre un listado con el mismo total; el Resumen a 360, 768, 1024 y 1440 px con axe 0 y sin desbordamiento, y sus capturas en `frontend/capturas/despues-014-area` comparadas con `antes-014-area` (solo cambia el bloque nuevo; constitución I)
- [X] T087 [US8] Ejecutar las pruebas y el script; seguimiento y commit `feat(014): resumen de socios (US8)`

---

## Phase 12: User Story 9 — Corregir un error revocando una anualidad (P3)

**Goal**: revocar con motivo, sin borrar, con efecto en el estado y en las fechas siguientes.

**Independent Test**: revocar la anualidad vigente: el socio deja de estar activo si no tiene
otra, y la anualidad sigue en el historial como revocada y auditada.

### Tests for User Story 9

- [X] T088 [P] [US9] Ampliar `backend/tests/test_admin_socios.py` con la revocación:
  - guarda `data-model.md` `Anualidad.revocada_en`, `Anualidad.motivo_revocacion` y `Anualidad.revocada_por` y audita `anualidad.revocada`;
  - el estado pasa a `caducada` o `sin_membresia` y el número se conserva;
  - revocar una intermedia corta `vigente_hasta`;
  - una concesión posterior empieza tras el mayor `fin` no revocado;
  - el verificador da «no activo»;
  - revocar otra vez da 409;
  - un motivo de 2 o 501 caracteres da 400.

### Implementation for User Story 9

- [X] T089 [US9] Implementar `revocar_anualidad(db, anualidad_id, motivo, admin_id)` en `backend/app/services/membresia.py` (R7), con el socio bloqueado, y `POST /api/admin/area/anualidades/{id}/revocar` en `backend/app/api/admin_area_socios.py`
- [X] T090 [US9] Añadir a `frontend/src/components/admin/area/FichaSocio.tsx` «Revocar» en cada anualidad no revocada (diálogo con motivo y aviso del efecto) y la marca «Revocada el … — motivo» en el historial, con su prueba de marcado en `frontend/tests/area-membresia.test.tsx`
- [X] T091 [US9] Ampliar `frontend/scripts/verificar-area-membresia.mjs` con la revocación de la anualidad vigente (estado, historial y verificador) y el diálogo a 360, 768, 1024 y 1440 px con axe 0 y sin desbordamiento (constitución I); ejecutar las pruebas; seguimiento y commit `feat(014): revocar una anualidad (US9)`

---

## Phase 13: Polish & Cross-Cutting Concerns

**Purpose**: documentación, verificación completa, regresión, convergencia y cierre.

- [X] T092 [P] Actualizar la documentación:
  - `docs/arquitectura.md`: membresía calculada, `conceder_anualidad`, carnet y verificador, `segno`;
  - `docs/desarrollo.md`: `CARNET_SECRETO` en local, `verificar-area-membresia.mjs` y el cálculo del token en el script;
  - `docs/operacion.md`: `CARNET_SECRETO` en producción y su rotación, el verificador sin registro de acceso en Caddy, el filtro de uvicorn y el área apagada.
- [X] T093 [P] Actualizar `docs/referencia/03_MAPA_PANTALLAS.md` con el bloque de membresía del inicio, el verificador, la invitación y las vistas del panel (Socios, ficha, Planes y editor)
- [X] T094 [P] Ampliar `frontend/scripts/verificar-rutas.mjs` (área encendida: `/verificar/<43>` con 200 y sus cabeceras, `/verificar`, `/verificar/abc` y `/verificar/index.html` con 404, `/area-penasagra/invitacion` con 200 y `no-referrer`; área apagada: todas con 404) y `frontend/scripts/verificar-accesibilidad.mjs` (verificador con un token desconocido e invitación sin token), limpiando las claves nuevas de límites
- [X] T095 Regresión completa:
  - pytest (`dc --profile test run --rm --build api-test`), ruff `check` y `format --check`, vitest, typecheck y build, comparando el tamaño de `index-*.js` con T002;
  - `verificar-rutas.mjs`, `verificar-accesibilidad.mjs` y `verificar-panel-aa.mjs`;
  - `verificar-panel.mjs --comparar capturas/panel-antes-014.json`;
  - `verificar-logo.mjs --comparar capturas/logo-antes-014.json --area` (0 px). Hecho sin `--area`: la referencia ya se tomó con el área encendida y ese modo, de la 013, espera que la navegación se desplace lo que ocupa el botón;
  - `verificar-area-cuentas.mjs`, `verificar-area-worker.mjs`, `verificar-cierre.mjs` y `verificar-area-membresia.mjs` completo, con la limpieza comprobada;
  - `capturas.mjs` en `frontend/capturas/despues-014`, comparado con `antes-014` (44/44 idénticas);
  - `shellcheck deploy.sh`.
- [X] T096 Con `AREA_ACTIVA=no`:
  - todas las rutas nuevas (web y API) dan 404;
  - la cabecera y el pie, 0 px de diferencia (`verificar-logo --comparar`);
  - la barra lateral del panel, igual;
  - la web pública, idéntica.

  Al terminar, volver a encender el área.
- [X] T097 Ejecutar `/speckit-converge` y completar las tareas que añada hasta cumplir BASE_COMUN §10 y la ficha §11. Resultado: convergido, sin tareas nuevas. Se revisaron FR-001–FR-055, SC-001–SC-012, los 14 casos límite, las decisiones del plan y la constitución. Comprobación en vivo: el registro de la API escribe `/api/area/verificar/…` y no el token.
- [X] T098 Cierre:
  - retirar la cuenta temporal `verificacion014` de la base local;
  - marcar 014 ✅ en `docs/socios/ROADMAP.md` y `docs/ROADMAP.md`;
  - mover el punto de continuidad de `docs/ESTADO_PROYECTO.md` a la 015, con las pruebas y sus resultados;
  - commit `docs(014): cierre`;
  - `git merge --no-ff 014-membresia-carnet` a `main`, **sin push**.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (fase 1)**: hecha.
- **Base (fase 2)**: bloquea todas las historias. Dentro de ella, T005–T009 (dependencia,
  configuración, modelos y migración) van antes de las pruebas T010, T012 y T013 y de los
  servicios T011 y T014–T015.
- **US1 → US2 → US3 → US4**: forman el MVP.
  - US2 necesita socios creados con `conceder_anualidad` (US1).
  - US3 necesita el carnet (US2) para el recorrido del navegador. Su API solo necesita la base y
    US1.
  - US4 usa el verificador (US3) y el inicio (US2).
- **US5**: necesita socios (US1). Sus funciones de listado las reutiliza US8.
- **US6**: necesita la ficha del socio (US1 y US5) y el verificador (US3).
- **US7**: solo necesita la base y el bloque «Hazte socio» (US2).
- **US10**: necesita el alta (US1) y el carnet (US2) para el recorrido completo.
- **US8**: necesita el listado y sus filtros (US5).
- **US9**: necesita la ficha del socio (US5).
- **Pulido**: tras todas las historias.

### Within Each User Story

- Pruebas primero (deben fallar), después servicio, ruta, pantalla, recorrido en el navegador y
  seguimiento con commit.

### Parallel Opportunities

- Base:
  - T007 y T008 (modelos);
  - T010, T012 y T013 (pruebas);
  - T015 y T016 (planes y registros);
  - T019–T021 (infraestructura);
  - T022–T024 (frontend).

  Todas en archivos distintos.
- En cada historia, las pruebas de pytest y de vitest marcadas [P] van en paralelo.
- US7 (planes) es independiente de US5 y US6 y puede ir en paralelo con ellas.

## Parallel Example: User Story 1

```text
Task: "T028 [US1] backend/tests/test_admin_socios.py (alta)"
Task: "T029 [US1] backend/tests/test_membresia_concurrencia.py"
Task: "T030 [US1] formulario de alta en frontend/tests/area-membresia.test.tsx"
```

## Parallel Example: Base

```text
Task: "T007 models/membresia.py"       Task: "T008 models/cuentas.py"
Task: "T019 compose*.yaml y .env"      Task: "T021 infra/caddy/Caddyfile"
Task: "T022 seo/rutas.ts y robots"     Task: "T023 area/lib/formato.ts"
```

## Implementation Strategy

### MVP primero (US1–US4)

1. Base completa (fase 2) con su punto de control (T026).
2. US1, US2, US3 y US4, cada una con sus pruebas y su commit.
3. **Parar y validar** en T054: pytest, vitest, build, los recorridos del navegador y el área
   apagada.

### Entrega incremental

- Después del MVP: US5 (socios), US6 (suspender y regenerar), US7 (planes), US10 (invitar), US8
  (resumen) y US9 (revocar), con su seguimiento tras cada una.
- La fusión a `main` es segura con el área apagada (`AREA_ACTIVA=no` por defecto en producción),
  y en producción no arranca sin `CARNET_SECRETO` si se enciende.

## Notes

- Cada recorrido del navegador deja los datos de prueba como estaban, también el valor de
  `contadores`. Las filas de socios, anualidades y carnets de prueba se borran por SQL en el
  orden de sus claves ajenas.
- Nada se marca sin evidencia. Si algo no se puede resolver, queda en «Bloqueos» de
  `docs/ESTADO_PROYECTO.md`.
- Sin importes, identificadores de precio, ventajas ni textos legales inventados: los planes
  quedan sin importe y no contratables, y la pantalla lo explica.
