---
description: "Tareas de implementación de la feature 017-avisos-vencimiento"
---

# Tasks: Avisos de vencimiento y proceso periódico

**Input**: documentos de diseño de `specs/017-avisos-vencimiento/`: `plan.md`, `research.md` (R1–R20),
`data-model.md`, `contracts/` y `quickstart.md`.

**Tests**: incluidos (constitución V): pytest contra PostgreSQL real con reloj explícito, vitest, Playwright
con axe y Mailpit detrás de Caddy, y los scripts del servidor con un `crontab` falso.

**Convenciones**: las de `specs/016-renovacion-automatica/tasks.md`:

- las pruebas de cada historia se escriben con ella, en el archivo que se indica;
- cada historia termina con su **seguimiento** (`docs/socios/ROADMAP.md`, `docs/ROADMAP.md` y
  `docs/ESTADO_PROYECTO.md`) y un commit `feat(017): … (USn)`;
- ninguna prueba usa datos de una persona real ni llama a Stripe.

## Format: `[ID] [P?] [Story] Description`

**[P]**: se puede hacer en paralelo. **[Story]**: historia de la spec (US1…US10).

---

## Phase 1: Setup (hecha)

- [X] T001 Rama `017-avisos-vencimiento` desde `main` limpio (`9b2f398`) y `.specify/feature.json` apuntando a `specs/017-avisos-vencimiento`
- [X] T002 Línea base sin cambios: pytest **1578 passed**, vitest **970 passed**, ruff correcto (202 archivos), typecheck y build (`index` 304,54 kB, `Area` 98,61 kB, `AreaAdmin` 114,67 kB)
- [X] T003 Referencias previas en `frontend/capturas/`: `antes-017`, `logo-antes-017.json`, `panel-antes-017.json` y `antes-017-area`; axe del panel 0 en 96 vistas
- [X] T004 Cuenta temporal del panel `verificacion017`, con la contraseña solo en el *scratchpad*

---

## Phase 2: Foundational (bloqueante)

**⚠️ CRITICAL**: ninguna historia empieza antes de terminar esta fase.

- [X] T005 Crear `backend/app/models/avisos.py` con `Aviso` y `AjustesArea` y registrarlos en `backend/app/models/__init__.py`, con las columnas, CHECK e índices de `data-model.md`: `avisos.cuenta_id`, `avisos.tipo`, `avisos.dias`, `avisos.anualidad_id`, `avisos.pago_id`, `avisos.suscripcion_id`, `avisos.clave`, `avisos.reenvio`, `avisos.debido_en`, `avisos.estado`, `avisos.motivo_omision`, `avisos.correo_id`, `avisos.resuelto_en`, `ajustes_area.id`, `ajustes_area.dias_aviso`, `ajustes_area.aviso_caducidad`, `ajustes_area.horas_alerta` y `ajustes_area.version`
- [X] T006 Escribir `backend/alembic/versions/0015_avisos.py` sobre `0014_suscripciones`, con la fila inicial de `ajustes_area` y `downgrade` completo, y `backend/tests/test_avisos_migracion.py`: subir y bajar sobre una base poblada sin cambiar nada de lo existente, y cada restricción de `data-model.md`
- [X] T007 [P] Crear `backend/app/services/horario.py` (R5): `abierto`, `apertura`, `siguiente_apertura` y `dia_peninsular`; pruebas en `backend/tests/test_avisos_horario.py` con los dos cambios de hora, la medianoche y los límites de 9:00 y 21:00
- [X] T008 Crear `backend/app/services/avisos.py` con lo común (R1, R2, R9): `crear` (inserta con `ON CONFLICT DO NOTHING` y encola el correo en la misma transacción), `omitir`, `construir` y las listas de tipos y motivos con su texto; y `backend/app/services/ajustes_area.py` con `leer`
- [X] T009 Hacer que `backend/app/services/correo.py` cierre el aviso en la misma transacción que su correo (enviado, fallido) y que la baja (`cancelar_de_cuenta`) omita los de la cuenta con `cuenta_no_activa` (FR-043); pruebas en `backend/tests/test_avisos_cola.py`
- [X] T010 [P] Ocultar el texto buscado (`q=`) en `backend/app/core/registros.py` (R19, FR-042), con sus pruebas en `backend/tests/test_registros.py`

**Checkpoint**: esquema y cola listos; las pruebas de la 013 a la 016 siguen en verde.

---

## Phase 3: User Story 1 - Recordatorio con renovación manual (P1) 🎯 MVP

**Goal**: tres recordatorios antes del fin, uno por día configurado.

**Independent Test**: con el reloj adelantado cada hora desde 31 días antes, salen tres correos, cada uno en su día y ninguno repetido.

- [X] T011 [US1] Añadir la plantilla `vencimiento` a `backend/app/correo/plantillas.py` (FR-003, FR-014): fecha, modalidad, renovar antes no hace perder días y enlace a Mi membresía; pruebas en `backend/tests/test_avisos_plantillas.py`
- [X] T012 [US1] Escribir en `backend/app/services/avisos.py` `que_toca` para la renovación manual o desactivada (R4), la elección del día más cercano con los atrasados omitidos (R6), la consulta de candidatos y `procesar(fabrica, ajustes, ahora)`, con una transacción por socio (FR-022)
- [X] T013 [US1] Añadir la orden `procesar-avisos` a `backend/app/cli.py` según `contracts/rutas-web.md` (sin datos personales en la salida; área apagada → 0)
- [X] T014 [US1] Pruebas en `backend/tests/test_avisos_recordatorios.py`: SC-001 (hasta el fin), SC-002 con conexiones simultáneas, manual y cortesía, suspendidos y cuentas no activas, pago en revisión, renovación anticipada, 29 de febrero, cambio de hora, lista vacía, un fallo con un socio que no afecta a los demás, cuentas sin verificar e invitadas, y sin las comunicaciones aceptadas (FR-015)
- [X] T015 [US1] Seguimiento y commit de US1

---

## Phase 4: User Story 2 - Aviso del próximo cargo (P1)

**Goal**: quien tiene la renovación automática sabe antes qué se le va a cobrar y cuándo.

**Independent Test**: con el cargo a 7 días, el correo dice importe y fecha previstos y que no se ha cobrado nada.

- [X] T016 [US2] Añadir la plantilla `proximo_cargo` a `backend/app/correo/plantillas.py` (FR-004) y sus pruebas en `backend/tests/test_avisos_plantillas.py`: ninguna frase da el cargo por hecho (SC-005)
- [X] T017 [US2] Ampliar `que_toca` en `backend/app/services/avisos.py` con las situaciones de la renovación automática (R4) y la escala común a los dos tipos (R6)
- [X] T018 [US2] Pruebas en `backend/tests/test_avisos_proximo_cargo.py`: activa, desactivada por la persona y por el sistema, cobrando, cobro fallido, sin fecha de cargo, activación diferida y cambio de modo entre dos avisos
- [X] T019 [US2] Seguimiento y commit de US2

---

## Phase 5: User Story 3 - No avisar de lo que ya no procede (P1)

**Goal**: nadie recibe un aviso que dejó de ser cierto mientras esperaba en la cola.

**Independent Test**: un recordatorio en la cola, una renovación y el `worker`: no sale nada y queda omitido con su motivo.

- [X] T020 [US3] Escribir `antes_de_enviar` en `backend/app/services/avisos.py` (seguir, omitir con motivo o aplazar; R7) y llamarlo desde `procesar_lote` en `backend/app/services/correo.py` antes de cada intento, sin gastar un intento al aplazar; sumar omitidos y aplazados al resultado y a la salida de `backend/app/cli.py`
- [X] T021 [US3] Pruebas en `backend/tests/test_avisos_comprobacion.py`: cada motivo de `avisos.motivo_omision` (`data-model.md`), SC-003 con las cuatro formas de renovar, reintentos, horario (P32) y un correo sin aviso, que no cambia
- [X] T022 [US3] Seguimiento y commit de US3

---

## Phase 6: User Story 4 - Aviso de membresía caducada (P1)

**Goal**: un solo aviso al terminar la cuota sin otra posterior.

**Independent Test**: una anualidad terminada sin otra posterior genera un aviso; con otra, ninguno.

- [X] T023 [US4] Añadir la plantilla `caducada` a `backend/app/correo/plantillas.py` (FR-007) y sus pruebas en `backend/tests/test_avisos_plantillas.py`
- [X] T024 [US4] Ampliar `que_toca` y los candidatos en `backend/app/services/avisos.py` con la caducidad: ajuste activo, cobro en curso o reintentándose, y tope de 30 días (R8)
- [X] T025 [US4] Pruebas en `backend/tests/test_avisos_caducada.py`: los cinco escenarios de US4, fin de madrugada, renovación automática que termina tras los reintentos y SC-001 completo
- [X] T026 [US4] Seguimiento y commit de US4

**Checkpoint**: MVP. Con la orden lanzada a mano, los avisos salen una vez y solo si proceden.

---

## Phase 7: User Story 5 - Proceso periódico que se recupera solo (P2)

**Goal**: la tarea se ejecuta sola, no se solapa y tras una caída no inunda a nadie.

**Independent Test**: parado de 31 a 5 días antes, una ejecución manda solo el aviso de 7 días y deja omitido el de 30.

- [X] T027 [US5] Crear `backend/app/services/lotes.py` (R11): bloqueo de sesión de PostgreSQL y registro en `procesos` (un fallo parcial no es un éxito, FR-021); usarlo en `procesar-avisos` y en `conciliar-pagos` desde `backend/app/cli.py`
- [X] T028 [US5] Pruebas en `backend/tests/test_lotes.py` (alternancia, proceso muerto a mitad, éxito y fallo parcial, salida sin datos personales) y `backend/tests/test_avisos_recuperacion.py` (SC-004 con caídas del lote, del `worker` y del transporte, y reinicio con avisos en la cola)
- [X] T029 [US5] Crear `infra/scripts/tareas.sh` (`instalar`, `retirar`, `ver`; R12) y `infra/scripts/probar-tareas.sh` con un `crontab` falso: SC-010, área apagada, `TAREAS_PROGRAMADAS=no`, sin Stripe y tareas ajenas intactas; shellcheck y bash 3.2
- [X] T030 [US5] Llamar a `tareas.sh` desde `deploy.sh` y lanzar cada orden una vez al desplegar; añadir `TAREAS_PROGRAMADAS` a `.env.example`
- [X] T031 [US5] Prueba de volumen (SC-009) con 1.000 socios y 300 avisos en `backend/tests/test_avisos_recuperacion.py`
- [X] T032 [US5] Seguimiento y commit de US5

---

## Phase 8: User Story 10 - Confirmación de toda cuota (P2)

**Goal**: toda cuota se confirma por correo y consta en el histórico.

**Independent Test**: registrar una cuota en efectivo y otra de cortesía genera dos correos distintos que no hablan de un pago en línea.

- [X] T033 [US10] Añadir la plantilla `cuota_registrada` a `backend/app/correo/plantillas.py` (FR-013; variantes de cortesía y de cuenta invitada) con sus pruebas en `backend/tests/test_avisos_plantillas.py`
- [X] T034 [US10] Pasar `encolar_confirmacion` de `backend/app/services/pagos.py` a `avisos.crear` sin cambiar el texto, y crear la confirmación en `registrar_anualidad` de `backend/app/api/admin_area_socios.py` (R10)
- [X] T035 [US10] Pruebas en `backend/tests/test_avisos_confirmaciones.py`: en línea, renovación automática, los tres medios manuales, cortesía, invitada, error que deshace todo y aviso repetido de Stripe
- [X] T036 [US10] Seguimiento y commit de US10

---

## Phase 9: User Story 9 - Cobro fallido y renovación desactivada (P3)

**Goal**: los correos de la 016 cuentan como avisos y no salen si ya no son ciertos.

**Independent Test**: un cobro fallido en la cola que se cobra antes de salir no se envía.

*Va antes que US6 porque el panel necesita el histórico completo.*

- [X] T037 [US9] Pasar los correos de `backend/app/services/renovacion.py` (activada, desactivada, cuota cambiada y cobro fallido) a `avisos.crear`, con las claves de R2 y sin cambiar los textos
- [X] T038 [US9] Pruebas en `backend/tests/test_avisos_renovacion.py`: una vez por factura y por desactivación, cobro resuelto antes de salir, cuenta no activa y textos de la 016 iguales
- [X] T039 [US9] Seguimiento y commit de US9

---

## Phase 10: User Story 6 - Ver, reintentar y reenviar avisos (P2)

**Goal**: la asociación responde a «no me ha llegado».

**Independent Test**: un aviso fallido se ve con su error, se reintenta y llega; un reenvío desde la ficha queda auditado.

- [X] T040 [US6] Escribir en `backend/app/services/avisos_panel.py` el listado con totales (R17), `reintentar`, `reenviables` y `reenviar` (R16), con bloqueo de la cuenta y auditoría
- [X] T041 [US6] Crear `backend/app/schemas/area_avisos.py` y `backend/app/api/admin_area_avisos.py` según `contracts/admin-avisos.openapi.yaml`, añadir `avisos` a la ficha en `backend/app/api/admin_area_socios.py`, y registrar el router y las etiquetas de los campos en `backend/app/main.py`
- [X] T042 [US6] Pruebas en `backend/tests/test_avisos_panel.py`: permisos (FR-040), filtros y totales, reintento que ya no procede, reintento a la dirección actual, un aviso enviado que no se reintenta (FR-016), dos reintentos y dos reenvíos a la vez, tipos que proceden, auditoría y ausencia de direcciones y contenido
- [X] T043 [US6] Crear `frontend/src/components/admin/area/Avisos.tsx` y su entrada en la barra lateral, con los tipos en `frontend/src/components/admin/area/lib/`
- [X] T044 [US6] Crear `frontend/src/components/admin/area/BloqueAvisos.tsx` con «Reenviar un aviso» y añadirlo a `FichaSocio.tsx`
- [X] T045 [US6] Pruebas en `frontend/tests/area-avisos.test.tsx`: pestañas, fila por resultado, vacío, error y textos
- [X] T046 [US6] Seguimiento y commit de US6

---

## Phase 11: User Story 7 - Configurar los días de aviso (P2)

**Goal**: la asociación decide cuándo se avisa y ve cómo son los correos.

**Independent Test**: tras cambiar 30, 7 y 1 por 15 y 3, quien ya recibió el de 30 no recibe nada hasta el de 15.

- [X] T047 [US7] Completar `backend/app/services/ajustes_area.py` con `guardar` (validación de `ajustes_area.dias_aviso` y `ajustes_area.horas_alerta` según `data-model.md`, versión y auditoría) y crear `backend/app/correo/ejemplos.py` (R15)
- [X] T048 [US7] Añadir a `backend/app/api/admin_area_avisos.py` las rutas de ajustes y plantillas; pruebas en `backend/tests/test_avisos_ajustes.py`: límites, campo nombrado, 409, efecto solo en lo no creado y un ejemplo por cada plantilla
- [X] T049 [US7] Crear `frontend/src/components/admin/area/Ajustes.tsx` (ajustes, lista de plantillas y vista de una) y su entrada en la barra lateral; pruebas en `frontend/tests/area-avisos.test.tsx`
- [X] T050 [US7] Seguimiento y commit de US7

---

## Phase 12: User Story 8 - Salud del proceso en el resumen (P2)

**Goal**: si algo se para, se ve.

**Independent Test**: con el último éxito de hace cuatro horas aparece la alerta; tras ejecutar la orden desaparece.

- [X] T051 [US8] Añadir `salud` a `backend/app/services/lotes.py` (R13) y ampliar el resumen en `backend/app/api/admin_area_socios.py` con los procesos, los avisos y los pagos fallidos del periodo; pruebas en `backend/tests/test_avisos_resumen.py`: umbrales, nunca ejecutado, sin Stripe y SC-008
- [X] T052 [US8] Ampliar `frontend/src/components/admin/area/Resumen.tsx` con las alertas y «Avisos y procesos»; pruebas en `frontend/tests/area-avisos.test.tsx`
- [X] T053 [US8] Seguimiento y commit de US8

---

## Phase 13: Polish & Cross-Cutting

- [X] T054 Escribir `frontend/scripts/verificar-area-avisos.mjs` con los once puntos de `quickstart.md` y ejecutarlo: 0 fallos, axe 0, sin desbordamiento y datos como estaban
- [ ] T055 Regresión: `verificar-rutas`, `verificar-accesibilidad`, `verificar-panel-aa`, `verificar-logo` y los `verificar-area-*.mjs` anteriores; capturas de antes y después
- [X] T056 Área apagada y privacidad: prueba en `backend/tests/test_avisos_privacidad.py` (rutas 404, orden sin efecto, `/api/content` y respuestas del corredor sin avisos, SC-011) y comprobación en navegador
- [ ] T057 [P] Documentación: `docs/operacion.md` (tareas programadas, alerta y qué hacer), `docs/desarrollo.md`, `docs/arquitectura.md`, el mapa de pantallas y `docs/socios/BASE_COMUN.md`
- [ ] T058 Suite completa: pytest, ruff, typecheck, vitest, build, `probar-tareas.sh` y shellcheck, con sus resultados en el seguimiento
- [ ] T059 Revisión del código de la rama y corrección de los hallazgos, cada uno con su prueba
- [ ] T060 `converge`: contrastar el código con `spec.md`, `plan.md` y `tasks.md`
- [ ] T061 Cierre: retirar `verificacion017` y sus sesiones, comprobar que la base local queda como estaba (con la migración `0015`), seguimiento final y merge `--no-ff` a `main`, sin push

---

## Dependencies & Execution Order

- **Foundational (T005–T010)** bloquea todo.
- **US1** → **US2**, **US3** y **US4** (amplían `que_toca`). US3 solo necesita US1; US2 y US4 añaden sus motivos.
- **US5** necesita la orden de US1.
- **US10** y **US9** solo necesitan la base y `antes_de_enviar` (US3).
- **US6** necesita US9 y US10 para que el histórico esté completo. **US7** y **US8** necesitan la API de US6.
- **Polish** al final; T061 cierra.

### En paralelo

T007 y T010 no comparten archivos con T005–T009. T029 (scripts del servidor) puede ir a la vez que T027 y T028.
En US6, T043 y T044 pueden ir juntas una vez cerrado el contrato. T057 no depende de T054–T056.

## Implementation Strategy

1. **MVP**: Foundational, US1, US2, US3 y US4. La orden lanzada a mano ya avisa bien.
2. **Autónomo**: US5. A partir de aquí funciona sin nadie.
3. **Histórico completo**: US10 y US9.
4. **Panel**: US6, US7 y US8.
5. **Cierre**: verificación, regresión, revisión, `converge` y merge.
