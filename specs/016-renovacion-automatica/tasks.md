---
description: "Tareas de implementación de la feature 016-renovacion-automatica"
---

# Tasks: Renovación automática, portal de facturación y conciliación

**Input**: documentos de diseño de `specs/016-renovacion-automatica/`: `plan.md`, `research.md`
(R1–R24), `data-model.md`, `contracts/` y `quickstart.md`.

**Tests**: incluidos (constitución V): pytest contra PostgreSQL real con el doble ampliado, vitest,
Playwright con axe detrás de Caddy y **validación obligatoria con Stripe en modo de pruebas** (SC-010).

**Convenciones**: las de `specs/015-pagos-stripe/tasks.md`, más estas:

- las pruebas de cada historia se escriben con ella, en el archivo que se indica;
- cada historia termina con su **seguimiento**: `docs/socios/ROADMAP.md`, `docs/ROADMAP.md` y el punto
  de continuidad de `docs/ESTADO_PROYECTO.md`, con las pruebas y sus resultados, y un commit
  `feat(016): … (USn)`;
- los identificadores de Stripe de las pruebas son ficticios; los del entorno de pruebas real no se
  escriben en el repositorio.

## Format: `[ID] [P?] [Story] Description`

**[P]**: se puede hacer en paralelo. **[Story]**: historia de la spec (US1…US10).

---

## Phase 1: Setup (hecha)

- [X] T001 Rama `016-renovacion-automatica` desde `main` limpio (`15e792d`) y `.specify/feature.json` apuntando a `specs/016-renovacion-automatica`
- [X] T002 Línea base sin cambios: pytest **1277 passed**, vitest **831 passed**, ruff correcto (181 archivos), typecheck y build (`index` 304,99 kB, `Area` 80,61 kB, `AreaAdmin` 106,68 kB)
- [X] T003 Referencias previas en `frontend/capturas/`: `antes-016`, `logo-antes-016.json`, `panel-antes-016.json` y `antes-016-area`; axe del panel 0 en 96 vistas
- [X] T004 Cuenta temporal del panel `verificacion016`, con la contraseña solo en el *scratchpad*
- [X] T005 Sondeo de Stripe en el entorno de pruebas con relojes (research, lo marcado **comprobado**)

---

## Phase 2: Foundational (bloqueante)

**⚠️ CRITICAL**: ninguna historia empieza antes de terminar esta fase.

- [X] T006 Crear `backend/app/models/suscripciones.py` con `Suscripcion` y `AceptacionRenovacion` y registrarlos en `backend/app/models/__init__.py`: todas las columnas, CHECK e índices de `data-model.md`, en particular `suscripciones.cuenta_id`, `suscripciones.plan_id`, `suscripciones.stripe_price_id`, `suscripciones.modo_real`, `suscripciones.primer_cargo_en`, `suscripciones.checkout_expira_en`, `suscripciones.estado_stripe`, `suscripciones.periodo_fin`, `suscripciones.proximo_intento_en`, `suscripciones.ultimo_error`, `suscripciones.situacion`, `suscripciones.importe_centimos`, `suscripciones.moneda`, `suscripciones.clave_idempotencia`, `suscripciones.stripe_checkout_id`, `suscripciones.checkout_url`, `suscripciones.stripe_subscription_id`, `suscripciones.cancelar_al_final`, `suscripciones.motivo_fin`, `suscripciones.desactivada_en`, `suscripciones.cancelacion_pendiente`, `suscripciones.version`, `aceptaciones_renovacion.importe_centimos`, `aceptaciones_renovacion.periodicidad` y `aceptaciones_renovacion.origen`
- [X] T007 Ampliar `backend/app/models/pagos.py`: `data-model.md` `pagos.suscripcion_id`, `pagos.disputa_estado`, el CHECK de `pagos.renovacion` con suscripción y los tipos nuevos de `incidencias_pago.tipo`
- [X] T008 Escribir `backend/alembic/versions/0014_suscripciones.py` sobre `0013_pagos`, con `downgrade` completo, y `backend/tests/test_renovacion_migracion.py`: subir y bajar sobre una base poblada con pagos de la 015 sin cambiarlos, y cada restricción de `data-model.md`
- [X] T009 Ampliar `backend/app/pagos/pasarela.py` y `backend/app/pagos/stripe.py` (R3–R5, R9, R14, R17):
  - tipos `SuscripcionPasarela`, `FacturaPasarela`, `CobroPasarela` (con su disputa) y `PortalPasarela`; `PrecioPasarela` con intervalo y número de intervalos; `SesionPago` con modo, suscripción y factura;
  - operaciones `crear_sesion_suscripcion`, `obtener_suscripcion`, `listar_suscripciones`, `cambiar_cancelacion`, `cancelar_suscripcion`, `obtener_factura`, `listar_facturas`, `anular_factura`, `obtener_cobro` (con lo reembolsado y la disputa), `cobros_con_cambios` (los de los reembolsos y disputas recientes) y `abrir_portal`;
  - `AvisoPasarela` con los avisos de R5 y los identificadores que necesita cada uno
- [X] T010 Ampliar `backend/tests/pasarela_simulada.py` con el mismo contrato y ayudantes para completar una sesión, generar y pagar facturas, fallar cobros, reembolsar y disputar; y `backend/tests/conftest.py` con `aviso_objeto`, `plan_automatico` y el ayudante `caso` (`backend/tests/automatica.py`)
- [X] T011 [P] Escribir `backend/tests/test_renovacion_pasarela.py` con el SDK real y un transporte HTTP falso: parámetros exactos enviados en cada operación, traducción de los objetos con la forma comprobada en R3–R6, y errores sin claves
- [X] T012 Añadir `periodo=(inicio, fin)` a `conceder_anualidad` en `backend/app/services/membresia.py` (R7), con sus pruebas en `backend/tests/test_renovacion_facturas.py`: ajuste por debajo de un segundo, rechazo del solape y solo con origen `stripe`
- [X] T013 Aplicar el orden de bloqueo cuenta → suscripción → pago (R8) en `backend/app/services/pagos.py`, sin cambiar ningún resultado de la 015 (`test_pagos_*.py` en verde)
- [X] T014 Hacer editables `planes_socio.renovacion_automatica` y `planes_socio.stripe_price_recurrente` (`data-model.md`) en `backend/app/services/planes.py`, `backend/app/schemas/area_membresia.py` y `backend/app/api/admin_area_planes.py`: `comprobar_precio` para los dos precios y `contratable(plan, ajustes, renovacion)` (R19, FR-048); pruebas en `backend/tests/test_renovacion_planes.py`
- [X] T015 Añadir a `backend/app/correo/plantillas.py` las cuatro plantillas de R21 y el próximo cargo en `cuota_alta` y `cuota_renovacion`; pruebas en `backend/tests/test_renovacion_correos.py`: textos, fechas en Europe/Madrid y enlaces solo al área (FR-027)

**Checkpoint**: esquema, pasarela y planes listos; la 015 sigue en verde.

---

## Phase 3: User Story 1 - Contratar con renovación automática (P1) 🎯 MVP

**Goal**: elegir «Automática», aceptar y llegar a Stripe con el consentimiento guardado.
**Independent Test**: sin aceptación no se crea nada; con ella quedan suscripción, aceptación y pago pendientes.

- [X] T016 [US1] Crear `backend/app/services/renovacion.py` con la contratación sin anualidad por delante (R3) e integrarla en `iniciar` de `backend/app/services/pagos.py`: validación en el orden de `data-model.md`, aceptación, suscripción y pago en una transacción, reutilización, anulación y caducidad que descartan la suscripción (FR-001, FR-004, FR-006, FR-007, FR-009, FR-052)
- [X] T017 [US1] Ampliar `POST /yo/checkout` en `backend/app/api/area_pagos.py`, `backend/app/schemas/area_pagos.py` y `ETIQUETAS_AREA` de `backend/app/main.py` (FR-003, FR-005); añadir `renovaciones`, `automatica` y `renovacion` a `GET /yo/membresia` en `backend/app/api/area_membresia.py` (contrato del área)
- [X] T018 [US1] Escribir `backend/tests/test_renovacion_contratar.py`: variantes sin aceptación, campos de más, plan no disponible, una por cuenta con dos conexiones, fallo de Stripe y reintento con la misma clave, anular y caducar, y metadatos sin datos personales
- [X] T019 [US1] Añadir la elección de renovación, el resumen de FR-002 y la casilla a `frontend/src/area/pantallas/Membresia.tsx`, con sus textos en `frontend/src/area/lib/renovacion.ts`, sus tipos en `frontend/src/area/lib/pagos.ts` y sus estilos en `frontend/src/styles/area.css`; pruebas en `frontend/tests/area-renovacion.test.tsx`
- [X] T020 [US1] Activar en `frontend/src/components/admin/area/EditorPlan.tsx` y `Planes.tsx` la renovación automática y el precio recurrente, con sus pruebas en `frontend/tests/area-renovacion.test.tsx`
- [X] T021 [US1] Seguimiento y commit de US1

---

## Phase 4: User Story 2 - Conceder con la factura pagada (P1) 🎯 MVP

**Goal**: un pago, una anualidad y un correo por factura, en cualquier orden.
**Independent Test**: los avisos de una factura repetidos, simultáneos y permutados dejan uno de cada.

- [X] T022 [US2] Implementar en `backend/app/services/renovacion.py` `sincronizar_suscripcion` (vincula y actualiza, nunca concede) y `aplicar_factura` (R6, FR-010–FR-015), con el correo y el próximo cargo (FR-017)
- [X] T023 [US2] Ampliar `procesar_aviso` en `backend/app/services/pagos.py` y `backend/app/api/stripe_webhook.py` con los avisos de factura y suscripción, consultando el objeto fuera de la transacción (R5, FR-016), y hacer que `aplicar_cobro` solo vincule las sesiones de suscripción
- [X] T024 [US2] Aplicar la factura también desde la página de resultado, la anulación y `revisar_pendientes` en `backend/app/services/pagos.py` (FR-013)
- [X] T025 [US2] Escribir `backend/tests/test_renovacion_facturas.py`: todas las permutaciones, diez repeticiones en serie y a la vez, segunda anualidad contigua, cada discrepancia de FR-011, cero euros, cuenta de baja o suspendida, suscripción desconocida y Stripe caído
- [X] T026 [US2] Mostrar «Renovación automática» en `frontend/src/area/pantallas/MisPagos.tsx`, `ResultadoPago.tsx` y `frontend/src/components/admin/area/FichaPago.tsx`, y el filtro por renovación en `Pagos.tsx` y `backend/app/api/admin_area_pagos.py` (FR-018, FR-046)
- [X] T027 [US2] Seguimiento y commit de US2

---

## Phase 5: User Story 3 - Desactivar la siguiente renovación (P1) 🎯 MVP

**Goal**: parar los cargos sin perder lo pagado, y poder deshacerlo.
**Independent Test**: desactivar y reanudar con confirmación de Stripe; dos peticiones a la vez dejan un estado.

- [X] T028 [US3] Implementar `estado_renovacion`, `desactivar` y `reanudar` en `backend/app/services/renovacion.py` (R9, R12, R13) y `POST /yo/renovacion` en `backend/app/api/area_pagos.py`, con `backend/app/schemas/area_renovacion.py` y el límite `area:renovacion` (FR-022–FR-024)
- [X] T029 [US3] Escribir `backend/tests/test_renovacion_desactivar.py`: cada estado del bloque, versión antigua, concurrencia, Stripe caído, límite, condiciones para reanudar, correo y auditoría
- [X] T030 [US3] Crear `frontend/src/area/componentes/BloqueRenovacion.tsx` con los seis estados, la confirmación y el conflicto, usarlo en `Membresia.tsx` y mostrar el próximo cargo en `Inicio.tsx` (FR-019–FR-021); pruebas en `frontend/tests/area-renovacion.test.tsx`
- [X] T031 [US3] Seguimiento y commit de US3

---

## Phase 6: User Story 4 - Portal de Stripe (P1) 🎯 MVP

**Goal**: cambiar la tarjeta en Stripe y volver con el estado al día.
**Independent Test**: solo se abre el portal propio y bien configurado; al volver se ve el estado real.

- [X] T032 [US4] Implementar `abrir_portal` en `backend/app/services/renovacion.py` y `POST /yo/portal` en `backend/app/api/area_pagos.py` (R14, FR-025), sin caché ni registro de la dirección
- [X] T033 [US4] Añadir `actualizar` a `GET /yo/membresia` en `backend/app/api/area_membresia.py`, con reserva en `data-model.md` `suscripciones.consultado_en`, y tratar lo hecho en el portal (R12, FR-026)
- [X] T034 [US4] Escribir `backend/tests/test_renovacion_portal.py`: cliente propio, cada opción prohibida, sin cliente, Stripe caído, cancelar y reanudar desde el portal
- [X] T035 [US4] Añadir «Gestionar el método de pago» y el regreso con `?actualizar=1` a `BloqueRenovacion.tsx`, `Membresia.tsx` y `frontend/src/area/lib/destino.ts`, con sus pruebas
- [X] T036 [US4] Seguimiento y commit de US4

**Checkpoint**: MVP completo.

---

## Phase 7: User Story 6 - Cambiar de modo sin pagar dos veces (P2)

**Goal**: activar con un año ya pagado sin cobrar hoy, y bloquear los pagos duplicados.
**Independent Test**: el primer cargo queda en el fin exacto de lo pagado; el pago manual se rechaza con la automática activa.

- [X] T037 [US6] Implementar en `backend/app/services/renovacion.py` la activación diferida (R4, FR-008), `descartar` y el cierre de la activación sin terminar antes de otra operación (FR-032), con `POST /yo/renovacion/descartar` en `backend/app/api/area_pagos.py`
- [X] T038 [US6] Rechazar el pago manual en `backend/app/services/pagos.py` y la anualidad manual en `backend/app/services/membresia.py` con la renovación activa (FR-030), y otra modalidad con la automática activa (FR-031)
- [X] T039 [US6] Escribir `backend/tests/test_renovacion_cambio_modo.py`: márgenes de 48 horas y un año, anualidades de cada origen, contigüidad, sustitución de una renovación desactivada y operaciones simultáneas
- [X] T040 [US6] Mostrar en `Membresia.tsx` y `BloqueRenovacion.tsx` el resumen «Hoy no se cobra nada», continuar, descartar y los rechazos, sin ofrecer cambiar de modalidad (FR-031); pruebas en `frontend/tests/area-renovacion.test.tsx`
- [X] T041 [US6] Seguimiento y commit de US6

---

## Phase 8: User Story 5 - Cobro fallido (P2)

**Goal**: avisar una vez y no ampliar la vigencia hasta cobrar.
**Independent Test**: fallo, repetición y recuperación de la misma factura.

- [X] T042 [US5] Implementar el cobro fallido, su recuperación y el fin por impago en `backend/app/services/renovacion.py` (R15, FR-027–FR-029, FR-033)
- [X] T043 [US5] Escribir `backend/tests/test_renovacion_cobro_fallido.py`, incluidos el rechazo al contratar, `unpaid` y desactivar con la factura abierta
- [X] T044 [US5] Mostrar el cobro fallido en `BloqueRenovacion.tsx`, `Inicio.tsx`, `MisPagos.tsx` y `frontend/src/components/admin/area/Incidencias.tsx`, con sus pruebas
- [X] T045 [US5] Seguimiento y commit de US5

---

## Phase 9: User Story 10 - Dejar de cobrar cuando cambia la situación (P2)

**Goal**: suspender, cambiar la cuota, revocar y la baja paran los cargos (P28, P29).
**Independent Test**: cero cargos futuros en los cuatro casos, también si Stripe falla al primer intento.

- [X] T046 [US10] Implementar `desactivar_por_sistema` y `completar_cancelaciones` en `backend/app/services/renovacion.py` (R9, FR-034, FR-036, FR-038) y llamarlos desde `suspender` y `revocar_anualidad` de `backend/app/services/membresia.py`, `suspender` de `backend/app/services/cuentas.py` y `actualizar` de `backend/app/services/planes.py` (R11), con sus rutas `admin_area_socios.py`, `admin_area_cuentas.py` y `admin_area_planes.py`
- [X] T047 [US10] Cancelar en Stripe antes de la baja en `backend/app/api/area_cuenta.py` y `backend/app/services/cuentas.py` (R10, FR-037)
- [X] T048 [US10] Escribir `backend/tests/test_renovacion_sistema.py`: cada motivo, correo, reactivación sin renovación, Stripe caído y completado después, operación abierta con el importe anterior, plan sin importe y baja rechazada
- [X] T049 [US10] Avisar de los socios afectados en `EditorPlan.tsx`, explicar la baja en `frontend/src/area/pantallas/Perfil.tsx` y distinguir las tres acciones en `FichaSocio.tsx` (FR-035, FR-039), con sus pruebas
- [X] T050 [US10] Seguimiento y commit de US10

---

## Phase 10: User Story 7 - Reembolsos y disputas (P2)

**Goal**: reflejar lo que ocurre en Stripe; el reembolso total revoca (P30).
**Independent Test**: parcial y luego total; disputa ganada y perdida; avisos repetidos y desordenados.

- [X] T051 [US7] Crear `backend/app/services/economia.py` (R16, FR-040–FR-045) y conectar sus avisos en `backend/app/services/pagos.py`
- [X] T052 [US7] Escribir `backend/tests/test_reembolsos.py`, con pagos únicos y automáticos, el neto del resumen, cobros ajenos y la ausencia de rutas que reembolsen
- [X] T053 [US7] Mostrar reembolsos y disputas en `MisPagos.tsx`, `FichaPago.tsx`, `Pagos.tsx`, `Incidencias.tsx` y `Resumen.tsx`, con sus pruebas
- [X] T054 [US7] Seguimiento y commit de US7

---

## Phase 11: User Story 8 - Resincronizar un socio (P2)

**Goal**: aplicar el estado de Stripe a una ficha y ver qué cambió.
**Independent Test**: recupera una factura sin aviso; repetirlo no cambia nada.

- [X] T055 [US8] Crear `backend/app/services/conciliacion.py` con `resincronizar` (R18) y `POST /socios/{id}/resincronizar` y el bloque `suscripcion` en `backend/app/api/admin_area_socios.py` (FR-046, FR-047); pruebas en `backend/tests/test_conciliacion.py`
- [X] T056 [US8] Crear `frontend/src/components/admin/area/BloqueSuscripcion.tsx` y usarlo en `FichaSocio.tsx`, con sus pruebas
- [X] T057 [US8] Seguimiento y commit de US8

---

## Phase 12: User Story 9 - Conciliar con Stripe (P3)

**Goal**: recuperar lo perdido con una orden repetible.
**Independent Test**: una conciliación recupera todo; la segunda no cambia nada.

- [X] T058 [US9] Implementar `conciliar` en `backend/app/services/conciliacion.py` y la orden `conciliar-pagos` en `backend/app/cli.py` (R18, FR-049, FR-050); pruebas en `backend/tests/test_conciliacion.py`, incluidos fallos parciales, consultas mínimas y código de salida
- [X] T059 [US9] Seguimiento y commit de US9

---

## Phase 13: Verificación en navegador y regresión

- [X] T060 Escribir `frontend/scripts/verificar-area-renovacion.mjs`, nivel sin Stripe (`quickstart.md`, FR-055), con las tres pulsaciones de SC-005 y los datos devueltos a su estado, y ejecutarlo
- [X] T061 [P] Añadir los textos nuevos a `frontend/tests/ortografia.test.tsx`
- [X] T062 Regresión completa: pytest, vitest, ruff, typecheck, build (la web pública no crece), rutas, accesibilidad, `verificar-area*.mjs`, `verificar-panel*.mjs`, y capturas frente a `antes-016` y `antes-016-area` (FR-056)
- [X] T063 [P] Comprobar el área apagada y que `GET /api/content` no cambia (FR-054), y que ninguna respuesta ni registro contiene secretos, correos o nombres (FR-051, FR-053, SC-011)

---

## Phase 14: Validación con Stripe en modo de pruebas (SC-010, obligatoria)

- [X] T064 Comprobar los permisos de la clave restringida del propietario sin mostrarla; si falta alguno, pedírselo
- [X] T065 Añadir a `frontend/scripts/verificar-area-renovacion.mjs` el nivel `--stripe` con relojes (los nueve pasos de `quickstart.md`) y ejecutarlo, con 0 cargos reales y los relojes borrados al final

---

## Phase 15: Polish

- [X] T066 [P] Documentar en `docs/operacion.md` los avisos nuevos del webhook, los permisos de la clave, la configuración del portal, los reintentos y `conciliar-pagos`; y actualizar `docs/desarrollo.md`, `docs/arquitectura.md` y el mapa de pantallas
- [X] T067 Revisión del código de la rama con `/code-review` y corrección de lo confirmado
- [X] T068 `/speckit-converge` y cierre de lo que añada
- [X] T069 Cierre: retirar `verificacion016`, comprobar que la base local queda como estaba, seguimiento final y merge `--no-ff` a `main`, sin push

---

## Dependencies & Execution Order

```text
Setup → Base → US1 → US2 → US3 → US4 (MVP) → US6 → US5 → US10 → US7 → US8 → US9
                                              → verificación → Stripe → pulido
```

- US2 necesita la suscripción de US1; US3 y US4, la vinculación de US2.
- US5 y US7 usan la cancelación de US10 en el reembolso total y en el impago: la función común
  (`desactivar_por_sistema`) se escribe con la primera que la necesite.
- US8 y US9 reutilizan las funciones de US2, US5, US7 y US10.
- US6 va antes que US5 porque cierra el riesgo de cobrar dos veces.

**En paralelo**: T011 con T012–T015; en cada historia, sus pruebas de backend y su frontend una vez
fijado el contrato; T061 y T063 entre sí; T066 con T067.

## Implementation Strategy

1. Base y MVP (US1–US4), con la 015 en verde en cada paso.
2. US6, US5, US10 y US7: lo que protege el dinero de la persona.
3. US8 y US9: recuperación.
4. Verificación, Stripe en modo de pruebas y cierre. Sin T065 la feature no se da por terminada.

## Phase 16: Convergence

- [X] T070 Ofrecer «Gestionar el método de pago» en Mi membresía a quien tuvo una renovación automática y ya no la tiene, también con la membresía caducada, en `backend/app/services/renovacion.py` y `frontend/src/area/pantallas/Membresia.tsx`, con sus pruebas per FR-025 (partial)

## Phase 17: Corrección · avisos simultáneos (2026-12-23)

Petición del propietario al revisar la 020: «todo fallo tiene que ser reparado». Dos avisos de Stripe casi a la vez podían
abrir una incidencia falsa («no se contrató en la web… cancélala en Stripe») sobre una renovación legítima.

- [X] T071 Buscar la renovación en una sola sentencia en `_localizar`, de `backend/app/services/renovacion.py`, con una prueba que fuerza el cruce en `backend/tests/test_renovacion_facturas.py` (FR-016, research R5)

  Evidencia (2026-12-23): la prueba del cruce falla con el código anterior y pasa con el nuevo.
  `test_diez_avisos_a_la_vez_no_duplican_nada`, con cuatro contenedores a la vez (60 conexiones de 100): 18 fallos de 48
  antes, todos `incidencias_pago: 1`, y **0 de 112** después.
- [X] T072 Comprobar tras el bloqueo, en `sincronizar_suscripcion`, que la renovación no se ha vinculado a otra suscripción de Stripe mientras se esperaba; si es así, no se le aplica un estado ajeno (FR-011, research R5)

  Evidencia (2026-12-23): sin la comprobación, `test_un_cruce_no_aplica_a_la_renovacion_el_estado_de_otra_suscripcion`
  falla; con ella, pasa y queda la incidencia de la suscripción ajena.
- [X] T073 Revisar si `pagos.py`, `economia.py` y `conciliacion.py` deciden «no existe» con dos lecturas sin bloqueo

  Evidencia (2026-12-23): ninguno más. Un pago se busca por su `id`, que no cambia, o con la cuenta bloqueada
  (`bloquear_pago`); la factura se busca después de vincular su suscripción en la misma transacción, y la
  conciliación usa `sincronizar_suscripcion`.
