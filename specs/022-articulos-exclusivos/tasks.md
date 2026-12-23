---
description: "Tareas de implementación de la feature 022-articulos-exclusivos"
---

# Tasks: Artículos exclusivos

**Input**: documentos de diseño de `specs/022-articulos-exclusivos/`: `plan.md`, `research.md` (R1–R23), `data-model.md`,
`contracts/` y `quickstart.md`.

**Tests**: incluidos (constitución V): pytest contra PostgreSQL real con la pasarela simulada, vitest, Playwright con axe y Stripe en
modo de pruebas.

**Convenciones**: las de `specs/021-rutas/tasks.md`:

- las pruebas de cada historia se escriben con ella, en el archivo que se indica;
- cada historia termina con su **seguimiento** (`docs/socios/ROADMAP.md`, `docs/ROADMAP.md` y `docs/ESTADO_PROYECTO.md`) y un commit
  `feat(022): … (USn)`; las que comparten archivos pueden ir juntas;
- las cuentas, campañas, artículos y fotos de las pruebas son ficticios, se señalan como tales y se retiran.

## Format: `[ID] [P?] [Story] Description`

**[P]**: se puede hacer en paralelo. **[Story]**: historia de la spec (US1…US10).

---

## Phase 1: Setup

- [X] T001 Rama `022-articulos-exclusivos` desde `main` limpio (`acd3868`) y `.specify/feature.json` apuntando a `specs/022-articulos-exclusivos`
- [X] T002 Línea base sin cambios (`main` del 2026-12-23): pytest **2696**, vitest **1685**, ruff 300 archivos, typecheck y build correctos
- [X] T003 Referencias previas en `frontend/capturas/`: `antes-022` (44, sin desbordamiento), `antes-022-area` (96), `logo-antes-022.json` y `panel-antes-022.json`; axe del panel 0 en 129 vistas
- [X] T004 Cuenta temporal del panel `verificacion022`, con la contraseña solo en el *scratchpad*

---

## Phase 2: Foundational (bloqueante)

**⚠️ CRITICAL**: ninguna historia empieza antes de terminar esta fase.

- [X] T005 Crear `backend/app/models/articulos.py` (`Campana`, `Articulo`, `Pedido`) y registrarlo en `backend/app/models/__init__.py`, con las columnas, CHECK, claves e índices de `data-model.md`: `campanas.titulo`, `campanas.descripcion`, `campanas.inicio`, `campanas.fin`, `campanas.recogida`, `campanas.recogida_fechas`, `campanas.condiciones`, `campanas.condiciones_version`, `campanas.fabricacion`, `campanas.estado`, `campanas.cerrada_en`, `campanas.cerrada_por`, `campanas.version`, `articulos.campana_id`, `articulos.nombre`, `articulos.foto`, `articulos.descripcion`, `articulos.modalidad`, `articulos.precio_centimos`, `articulos.variantes`, `articulos.orden`, `articulos.se_ofrece`, `articulos.version`, `pedidos.cuenta_id`, `pedidos.articulo_id`, `pedidos.articulo_nombre`, `pedidos.variante`, `pedidos.modalidad`, `pedidos.precio_centimos`, `pedidos.condiciones`, `pedidos.estado_economico`, `pedidos.estado_logistico`, `pedidos.en_corte`, `pedidos.pago_id`, `pedidos.confirmado_en`, `pedidos.disponible_en`, `pedidos.entregado_en`, `pedidos.cancelado_en` y `pedidos.version`
- [X] T006 Escribir `backend/alembic/versions/0020_articulos.py` sobre `0019_rutas`, sin filas nuevas (FR-045) y con `downgrade`, y `backend/tests/test_articulos_migracion.py`: subir y bajar sobre una base poblada con pagos y cuotas sin cambiar nada de lo existente, y cada restricción; actualizar §3 y §6 de `docs/socios/BASE_COMUN.md` en el mismo commit
- [X] T007 Preparar los pagos en `backend/app/services/pagos.py` y `backend/app/pagos/{pasarela,stripe}.py` sin cambiar lo que hacen las cuotas: `PrecioEnLinea` (R2), `abrir_en_stripe` (R3) y `cumplido` en `VistaPago` y en el filtro del panel (R6); ampliar `backend/tests/pasarela_simulada.py`; pruebas en `backend/tests/test_articulos_pasarela.py`: lo que recibe Stripe en cada caso, y las de la 015 y la 016 en verde sin tocarlas

**Checkpoint**: esquema y pagos listos; las pruebas anteriores siguen en verde.

---

## Phase 3: User Story 1 - Preparar y abrir una campaña (P1) 🎯 MVP

**Goal**: la administración deja lista una campaña y la abre.

**Independent Test**: borrador con un regalo y una compra, invisible fuera del panel, y abrirla.

- [X] T008 [US1] Crear `backend/app/services/campanas.py` con crear, editar, borrar, abrir y los artículos (R11, R16, R17; FR-001 a FR-006, FR-044), `backend/app/schemas/area_articulos.py` con los límites de «Validación de la entrada» de `data-model.md` para `campanas.*` y `articulos.*`, y `backend/app/api/admin_area_campanas.py`, con su router y etiquetas en `backend/app/main.py`; actualizar §7 de `docs/socios/BASE_COMUN.md`
- [X] T009 [US1] Pruebas en `backend/tests/test_articulos_campanas.py`: cada límite de cada campo con su etiqueta, variantes repetidas, precio 0, 49, 50, 999.999 y 1.000.000, abrir sin cada dato y sin todos, con el fin pasado, editar abierta y cerrada, quedarse sin artículos, versión anticuada, dos ediciones a la vez, borrar en cada estado, auditoría sin valores, y permisos
- [x] T010 [US1] Crear `frontend/src/components/admin/area/Campanas.tsx`, `FichaCampana.tsx`, `EditorArticulo.tsx` y `lib/articulos.ts`, y registrar la sección en `secciones.ts` y `AreaAdmin.tsx`; pruebas en `frontend/tests/area-articulos.test.tsx`; actualizar las listas de secciones de los verificadores y pruebas que las comprueban

---

## Phase 4: User Story 2 - Ver el catálogo (P1)

**Goal**: el socio sabe qué hay, cuánto cuesta y con qué condiciones.

**Independent Test**: una campaña en cada situación: solo se ve la abierta y en plazo.

- [X] T011 [US2] Añadir `catalogo` y `ficha` a `backend/app/services/campanas.py` (R16; FR-007 a FR-009) y crear `backend/app/api/area_articulos.py` con `GET /campanas` y `/articulos/{id}`; pruebas en `backend/tests/test_articulos_catalogo.py`: cada situación, los instantes de inicio y fin, orden, mi pedido, lo que no se ofrece (404) y a quien no es socio lo mismo exista o no
- [x] T012 [US2] Crear `frontend/src/area/lib/articulos.ts`, `pantallas/Articulos.tsx`, `pantallas/FichaArticulo.tsx` y `componentes/PestanasArticulos.tsx`, con sus direcciones en `Area.tsx`, `lib/destino.ts` e `infra/caddy/Caddyfile`, el destino en `lib/textos.ts` (R20) y sus estilos en `area.css`; pruebas en `frontend/tests/area-articulos.test.tsx`; ampliar `frontend/tests/ortografia.test.tsx` y `frontend/scripts/verificar-rutas.mjs`

---

## Phase 5: User Stories 3 y 5 - Solicitar un regalo, una unidad (P1)

**Goal**: pedir un regalo sin pasarela y no poder duplicarlo.

**Independent Test**: con los pagos desactivados, pedirlo; repetir y pedirlo desde dos pestañas.

- [X] T013 [US3] Crear `backend/app/services/pedidos.py` con `pedir` para regalos (R1, R7, R11, R19; FR-010 a FR-015, FR-017, FR-020) y `POST` y `GET /yo/pedidos` en `backend/app/api/area_articulos.py`; plantilla `pedido_confirmado` y su ejemplo en `backend/app/correo/` (R12, FR-031); actualizar §5 de `docs/socios/BASE_COMUN.md`
- [X] T014 [US3] Pruebas en `backend/tests/test_articulos_pedidos.py`: con los pagos desactivados y sin ninguna llamada a la pasarela, cada condición de FR-010, variante que falta, sobra o no existe, condiciones sin aceptar, campos de más (precio, cuenta), versiones anticuadas, copia de lo aceptado, correo único y límite
- [X] T015 [US5] Pruebas en `backend/tests/test_articulos_unicidad.py`: 20 peticiones a la vez (SC-003) de un regalo y de una compra, repetir, otra variante, volver a pedir tras anular o caducar, dos artículos, y el índice por sí solo
- [x] T016 [US3] «Solicitar gratis» en `FichaArticulo.tsx` y `pantallas/MisPedidos.tsx` con `componentes/ProgresoPedido.tsx`; pruebas en `frontend/tests/area-articulos.test.tsx`: variante, condiciones, conflicto que vuelve a cargar, los estados y el vacío

---

## Phase 6: User Story 4 - Comprar un artículo (P1)

**Goal**: pagar en Stripe y ver el pedido reservado solo tras el cobro verificado.

**Independent Test**: comprar con variante y volver; volver sin pagar no confirma nada.

- [X] T017 [US4] Ampliar `pedir` a las compras y añadir `concluir_cobro` y `soltar` a `backend/app/services/pedidos.py`, y sus llamadas en `backend/app/services/pagos.py` (R3, R4, R5; FR-016, FR-018, FR-019, FR-035); `pedido` en `backend/app/api/area_pagos.py` y `schemas/area_pagos.py` (R20, FR-039)
- [X] T018 [US4] Pruebas en `backend/tests/test_articulos_compras.py`: aviso, resultado y conciliación en cualquier orden y repetidos, discrepancias, pasarela caída y reintento, sesión caducada, anular, precio que cambia entre intentos, cuota y vigencia idénticas (SC-007), un pago de cuota y uno de artículo a la vez, y lo que se envía a Stripe, sin datos personales (FR-043, SC-005)
- [x] T019 [US4] «Reservar y pagar» en `FichaArticulo.tsx`, el pedido en `ResultadoPago.tsx`, `MisPagos.tsx`, `lib/pagos.ts` y `MisPedidos.tsx`; pruebas en `frontend/tests/area-articulos.test.tsx`

---

## Phase 7: User Story 6 - Cerrar la campaña y encargar (P1)

**Goal**: las unidades exactas, sin datos de nadie.

**Independent Test**: regalos, compras, un pago a medias y otro caducado: el fichero coincide con lo confirmado.

- [X] T020 [US6] Añadir `cerrar`, `unidades` y `exportar` a `backend/app/services/campanas.py` (R8, R9, R10; FR-024 a FR-028) y sus rutas a `backend/app/api/admin_area_campanas.py`
- [X] T021 [US6] Pruebas en `backend/tests/test_articulos_cierre.py`: SC-004 completa, cobrado sin aviso, página abierta, pasarela caída, pagos desactivados con y sin pendientes, cobro en revisión, dos cierres a la vez, un pedido que se cruza con el cierre, ajustes en los dos sentidos, variante retirada, campaña vacía, celdas con fórmulas y auditoría
- [x] T022 [US6] Unidades, cierre con su aviso y exportación en `FichaCampana.tsx`; pruebas en `frontend/tests/area-articulos.test.tsx`

---

## Phase 8: User Stories 7 y 8 - Seguir, gestionar y entregar (P2)

**Goal**: el socio sabe en qué punto está su pedido y la organización lo mueve hasta entregarlo.

**Independent Test**: marcar disponibles los de un artículo, entregar uno, deshacerlo y leerlo en Mis pedidos.

- [X] T023 [US7] Añadir `anular` a `backend/app/services/pedidos.py` y su ruta (FR-021, FR-022), con la línea de progreso y la recogida en `GET /yo/pedidos` (FR-038); pruebas en `backend/tests/test_articulos_pedidos.py`: en plazo, vencido, cerrada, entregado, pagado y ajeno
- [X] T024 [US8] Añadir los pasos, el avance en bloque, el listado, la ficha y la anulación del panel a `backend/app/services/pedidos.py` (R13, R14; FR-023, FR-029, FR-030, FR-032) y crear `backend/app/api/admin_area_pedidos.py`; plantilla `pedido_disponible`
- [X] T025 [US8] Pruebas en `backend/tests/test_articulos_panel.py`: cada paso válido y no válido, con y sin fabricación, en bloque con 100 pedidos (SC-009), deshacer, correo único, filtros que suman, búsqueda, versión anticuada, dos a la vez, historial y permisos cruzados
- [x] T026 [US7] Progreso, recogida y anular en `MisPedidos.tsx`; pruebas en `frontend/tests/area-articulos.test.tsx`
- [x] T027 [US8] Crear `frontend/src/components/admin/area/Pedidos.tsx` y `FichaPedido.tsx`, el avance en bloque en `FichaCampana.tsx`, el enlace desde la ficha del socio y las acciones en `lib/formato.ts`; pruebas en `frontend/tests/area-articulos.test.tsx`

---

## Phase 9: User Stories 9 y 10 - Antiguos socios, devoluciones y cobros tardíos (P2 y P3)

**Goal**: ningún pedido ni ningún cobro se pierde ni cambia el encargo en silencio.

**Independent Test**: caducar la cuota y mirar Mis pedidos; cobrar un pedido anulado antes y después del cierre.

- [X] T028 [US10] Reembolsos y disputas en `backend/app/services/economia.py`, varios pagos abiertos en `conciliacion.py` y `pagos.py`, `admitir` en `pedidos.py` y su ruta (R5, R15; FR-033 a FR-037)
- [X] T029 [US9] Baja en `backend/app/services/cuentas.py` y `pedidos.py` (R18, FR-046)
- [X] T030 [US10] Pruebas en `backend/tests/test_articulos_devoluciones.py`: cada fila de R5, dos cobros del mismo artículo, total, parcial, entregado, disputa, reembolso que falla, admitir con la campaña abierta y cerrada, y resincronizar con dos pagos abiertos; y en `backend/tests/test_articulos_privacidad.py`: SC-006 completa, antiguo socio, baja, cada ruta sin sesión, sin CSRF u Origin, con la sesión equivocada y con el área apagada (FR-041), `/api/content` idéntico (FR-042, SC-010) y nada personal en registros
- [x] T031 [US10] Revisión, admitir y anular en `FichaPedido.tsx`; ventas aparte en `Resumen.tsx`, filtro en `Pagos.tsx` y pedido en `FichaPago.tsx`, con `resumen_articulos` en `backend/app/services/pagos.py` y el filtro en `backend/app/api/admin_area_pagos.py` (R21, FR-040); pruebas en `backend/tests/test_articulos_panel.py` y `frontend/tests/area-articulos.test.tsx`

---

## Phase 10: Polish & Cross-Cutting

- [x] T032 Medir SC-008 (R22) en una base temporal con 20 campañas, 100 artículos y 5.000 pedidos
- [x] T033 Escribir `frontend/scripts/verificar-area-articulos.mjs` con los quince puntos de `quickstart.md` y ejecutarlo: 0 fallos, axe 0, sin desbordamiento, los estados de FR-047 y datos y disco como estaban; medir SC-001 y SC-002
- [x] T034 Validar en Stripe en modo de pruebas con `--stripe`: compra, devolución y cierre con una página abierta
- [ ] T035 Regresión: `verificar-rutas`, `verificar-accesibilidad`, `verificar-panel-aa`, `verificar-panel`, `verificar-logo`, `verificar-subida` y los `verificar-area-*.mjs` anteriores; capturas de antes y después (SC-011)
- [x] T036 [P] Documentación: `docs/operacion.md`, `docs/desarrollo.md`, `docs/arquitectura.md` y el mapa de pantallas
- [x] T037 Revisión del código de la rama y corrección de los hallazgos, cada uno con su prueba
- [x] T038 `converge`: contrastar el código con `spec.md`, `plan.md` y `tasks.md`
- [ ] T039 Suite completa: pytest, ruff, typecheck, vitest y build, con sus resultados en el seguimiento
- [ ] T040 Cierre: retirar `verificacion022` y sus sesiones, comprobar que la base y el disco locales quedan como estaban (con la migración `0020`), seguimiento final y merge `--no-ff` a `main`, sin push

---

## Dependencies & Execution Order

- **Foundational (T005–T007)** bloquea todo; T007 no depende de T005 ni T006.
- **US1** → **US2** → **US3 y US5** → **US4** → **US6** → **US7 y US8** → **US9 y US10**.
- **Polish** al final. T040 cierra.

### En paralelo

T007 con T005 y T006. T036 no depende de T033 a T035.

## Implementation Strategy

1. **MVP**: Foundational, US1, US2, US3 y US5: se abre una campaña de regalos y se piden.
2. **Compras**: US4.
3. **Encargo**: US6.
4. **Entrega y excepciones**: US7 a US10.
5. **Cierre**: verificación, Stripe en pruebas, regresión, revisión, `converge` y merge.

## Phase 11: Convergence

- [x] T041 Probar en `backend/tests/test_articulos_compras.py` que un cobro confirma el pedido aunque la cuota haya caducado entre
  medias per Edge Cases «La cuota caduca entre reservar y pagar» (partial)
