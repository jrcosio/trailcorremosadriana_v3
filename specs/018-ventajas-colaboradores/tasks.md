---
description: "Tareas de implementación de la feature 018-ventajas-colaboradores"
---

# Tasks: Empresas colaboradoras y ventajas para socios

**Input**: documentos de diseño de `specs/018-ventajas-colaboradores/`: `plan.md`, `research.md` (R1–R20),
`data-model.md`, `contracts/` y `quickstart.md`.

**Tests**: incluidos (constitución V): pytest contra PostgreSQL real con reloj explícito, vitest y Playwright
con axe.

**Convenciones**: las de `specs/017-avisos-vencimiento/tasks.md`:

- las pruebas de cada historia se escriben con ella, en el archivo que se indica;
- cada historia termina con su **seguimiento** (`docs/socios/ROADMAP.md`, `docs/ROADMAP.md` y
  `docs/ESTADO_PROYECTO.md`) y un commit `feat(018): … (USn)`;
- las empresas y las ventajas de las pruebas son ficticias, se señalan como tales y se retiran.

## Format: `[ID] [P?] [Story] Description`

**[P]**: se puede hacer en paralelo. **[Story]**: historia de la spec (US1…US7).

---

## Phase 1: Setup (hecha)

- [X] T001 Rama `018-ventajas-colaboradores` desde `main` limpio (`d4bfb40`) y `.specify/feature.json` apuntando a `specs/018-ventajas-colaboradores`
- [X] T002 Línea base sin cambios (cierre de la 017): pytest **1858**, vitest **1002**, ruff 229 archivos, typecheck y build correctos
- [X] T003 Referencias previas en `frontend/capturas/`: `antes-018`, `logo-antes-018.json`, `panel-antes-018.json` y `antes-018-area`; axe del panel 0 en 105 vistas
- [X] T004 Cuenta temporal del panel `verificacion018`, con la contraseña solo en el *scratchpad*

---

## Phase 2: Foundational (bloqueante)

**⚠️ CRITICAL**: ninguna historia empieza antes de terminar esta fase.

- [X] T005 Crear `backend/app/models/ventajas.py` con `FichaColaborador` y `Ventaja` y registrarlos en `backend/app/models/__init__.py`, con las columnas, CHECK e índices de `data-model.md`: `fichas_colaborador.entidad_id`, `fichas_colaborador.descripcion`, `fichas_colaborador.direccion`, `fichas_colaborador.contacto_correo`, `fichas_colaborador.contacto_telefono`, `fichas_colaborador.orden`, `fichas_colaborador.habilitada`, `fichas_colaborador.archivada_en`, `fichas_colaborador.version`, `ventajas.ficha_id`, `ventajas.titulo`, `ventajas.descripcion`, `ventajas.tipo_beneficio`, `ventajas.valor`, `ventajas.condiciones`, `ventajas.codigo`, `ventajas.ambito`, `ventajas.imagen`, `ventajas.plan_id`, `ventajas.inicio`, `ventajas.fin`, `ventajas.publicada`, `ventajas.orden` y `ventajas.version`
- [X] T006 Escribir `backend/alembic/versions/0016_ventajas.py` sobre `0015_avisos`, sin filas iniciales (FR-035) y con `downgrade` completo, y `backend/tests/test_ventajas_migracion.py`: subir y bajar sobre una base poblada sin cambiar nada de lo existente, y cada restricción de `data-model.md`; actualizar §3 y §6 de `docs/socios/BASE_COMUN.md` en el mismo commit
- [X] T007 [P] Añadir `inicio_de_dia` a `backend/app/services/fechas.py` (R4) y usarla en `backend/app/services/auditoria.py` y `backend/app/services/avisos_panel.py`; pruebas en `backend/tests/test_ventajas_fechas.py` con los dos cambios de hora y los límites de 2000 y 2100
- [X] T008 Crear `backend/app/services/ventajas.py` con la regla (R3): `estado_sql(ahora)`, `estado_empresa_sql`, los textos y motivos de cada estado y los de cada tipo de beneficio; pruebas en `backend/tests/test_ventajas_visibilidad.py`: el estado de las 24 combinaciones de empresa, publicación y vigencia, y el instante exacto de inicio y fin

**Checkpoint**: esquema y regla listos; las pruebas de la 013 a la 017 siguen en verde.

---

## Phase 3: User Story 1 - Ficha de la empresa y habilitación en el área (P1) 🎯 MVP

**Goal**: la asociación da de alta una empresa y decide por separado si sale en la web y si la ven los socios.

**Independent Test**: completar la ficha de un colaborador que ya existe, habilitarlo y ver que la web pública no cambia; y al revés.

- [X] T009 [US1] Escribir en `backend/app/services/ventajas.py` `disponibles`, `crear_empresa` (las dos formas de R10, con la entidad bloqueada), `ficha_empresa`, `listar_empresas` (sin filtros todavía) y `actualizar_empresa` con las dos versiones, el orden de bloqueo de R2 y la auditoría de R11; validar según `data-model.md` `fichas_colaborador.descripcion`, `fichas_colaborador.direccion`, `fichas_colaborador.contacto_correo`, `fichas_colaborador.contacto_telefono` y `fichas_colaborador.orden`; añadir el servicio a §7 de `docs/socios/BASE_COMUN.md`
- [X] T010 [US1] Crear `backend/app/schemas/area_ventajas.py` y `backend/app/api/admin_area_ventajas.py` con las rutas de empresas de `contracts/ventajas.openapi.yaml`, y registrar el router y las etiquetas de los campos en `backend/app/main.py`
- [X] T011 [US1] Pruebas en `backend/tests/test_ventajas_empresas.py`: las dos altas, patrocinador y ficha repetida, los dos interruptores por separado (FR-005), errores con el nombre del campo, versiones de ficha y web, cambio parcial sin efecto que no sube la versión, permisos (FR-031) y auditoría sin valores (FR-030)
- [X] T012 [US1] Añadir a `frontend/src/components/admin/area/secciones.ts`, `AreaAdmin.tsx` y `lib/` la sección «Empresas y ventajas» con sus rutas (R12) y sus tipos, y actualizar las listas de secciones de las pruebas y recorridos anteriores
- [X] T013 [US1] Crear `frontend/src/components/admin/area/EmpresasVentajas.tsx` (listado de empresas), `AltaEmpresa.tsx`, `FichaEmpresa.tsx` y `CampoImagen.tsx`, con sus estilos en `frontend/src/styles/area.css`, el aviso de quién ve el contacto (FR-003) y a quién afecta cada interruptor (FR-005)
- [X] T014 [US1] Pruebas en `frontend/tests/area-ventajas.test.tsx`: listado, alta, ficha, conflicto, vacío, error y textos
- [X] T015 [US1] Seguimiento y commit de US1

---

## Phase 4: User Story 2 - Crear, previsualizar y publicar una ventaja (P1)

**Goal**: la asociación publica una ventaja sin ayuda técnica.

**Independent Test**: crear una ventaja vigente, verla en la vista previa, publicarla y ver su estado «Visible».

- [X] T016 [US2] Escribir en `backend/app/services/ventajas.py` `crear_ventaja`, `actualizar_ventaja`, `editor`, `listar_ventajas` (por empresa) y `vista_previa`; validar según `data-model.md` `ventajas.titulo`, `ventajas.descripcion`, `ventajas.tipo_beneficio`, `ventajas.valor`, `ventajas.condiciones`, `ventajas.codigo`, `ventajas.ambito`, `ventajas.imagen`, `ventajas.plan_id`, `ventajas.inicio`, `ventajas.fin` y `ventajas.orden`
- [X] T017 [US2] Añadir las rutas de ventajas a `backend/app/schemas/area_ventajas.py` y `backend/app/api/admin_area_ventajas.py`, con sus etiquetas en `backend/app/main.py`
- [X] T018 [US2] Pruebas en `backend/tests/test_ventajas_panel.py`: alta en borrador, los cuatro tipos, fechas y un solo día, imagen no admitida, modalidad, publicar y despublicar repetidos, estado y motivo, versión, empresa que no cambia, empresa archivada, vista previa, permisos, auditoría sin código (FR-036) y ningún correo al publicar (FR-034)
- [X] T019 [US2] Crear `frontend/src/area/lib/ventajas.ts` y `frontend/src/area/componentes/Ventajas.tsx` (R13): grupo por empresa, detalle con `<details>` y «Ver código» (FR-019 a FR-021)
- [X] T020 [US2] Crear `frontend/src/components/admin/area/EditorVentaja.tsx` con la vista previa y la lista de ventajas en `FichaEmpresa.tsx`, con el aviso de no poner el código en la imagen (FR-033); pruebas en `frontend/tests/area-ventajas.test.tsx`
- [X] T021 [US2] Seguimiento y commit de US2

---

## Phase 5: User Story 3 - El socio ve sus ventajas bajo el carnet (P1)

**Goal**: el socio ve lo suyo y solo lo suyo.

**Independent Test**: con una ventaja para todos y otra para Colaborador, comparar lo que recibe cada modalidad.

- [X] T022 [US3] Escribir `directorio` en `backend/app/services/ventajas.py` (R5) y `GET /api/area/yo/ventajas` en `backend/app/api/area_ventajas.py`, con el mismo `ahora` para la membresía y las fechas, y registrarlo en `backend/app/main.py`
- [X] T023 [US3] Pruebas en `backend/tests/test_ventajas_visibilidad.py`: las 72 combinaciones de SC-003 comparadas con una regla escrita aparte y con el estado del panel, la modalidad de la anualidad vigente y no la de renovar, plan oculto, orden (FR-022) y empresa sin ventajas visibles
- [X] T024 [US3] Sustituir el hueco de las ventajas en `frontend/src/area/pantallas/Inicio.tsx` por el directorio, con carga independiente del carnet (R14) y sus textos en `frontend/src/area/lib/textos.ts`; pruebas en `frontend/tests/area-ventajas.test.tsx` y ajuste de `frontend/tests/area-membresia.test.tsx` y `frontend/scripts/verificar-area-membresia.mjs`
- [X] T025 [US3] Seguimiento y commit de US3

---

## Phase 6: User Story 4 - Retirar una ventaja (P1)

**Goal**: lo que ya no vale deja de verse en la siguiente consulta.

**Independent Test**: retirar una ventaja a la vista por cada una de las cuatro vías.

- [X] T026 [US4] Completar en `backend/app/services/ventajas.py` y en `FichaEmpresa.tsx` archivar y recuperar (R9), con la confirmación que dice que la web pública no cambia (FR-008), y «Despublicar» en `EditorVentaja.tsx` sin perder lo no guardado
- [X] T027 [US4] Pruebas en `backend/tests/test_ventajas_retirada.py`: las cuatro vías (SC-002), inicio y fin en los cambios de hora, recuperar sin habilitar, habilitar una archivada, y socio que caduca o es suspendido (403 sin datos)
- [X] T028 [US4] Pruebas en `backend/tests/test_ventajas_concurrencia.py`: dos ediciones de la misma ventaja y de la misma empresa (SC-006), dos altas del mismo colaborador, alta y borrado a la vez, archivar mientras se crea una ventaja, y edición desde «Colaboradores» a la vez que desde la ficha
- [X] T029 [US4] Seguimiento y commit de US4

---

## Phase 7: User Story 5 - Invitación para quien no es socio (P2)

**Goal**: quien no es socio sabe que existen ventajas y no recibe ninguna.

**Independent Test**: entrar con una cuenta gratuita y con un antiguo socio; ninguna respuesta contiene ventajas.

- [X] T030 [US5] Añadir la invitación a `frontend/src/area/pantallas/Inicio.tsx` según el estado de la membresía (R15), sin llamar al servidor; pruebas en `frontend/tests/area-ventajas.test.tsx`: los cinco estados, sin nombrar empresas ni números (FR-024)
- [X] T031 [US5] Pruebas en `backend/tests/test_ventajas_privacidad.py`: 403 o 401 sin datos (SC-004) para cada caso de FR-025 (cuenta gratuita, caducada, membresía y cuenta suspendidas, pago sin terminar, sesión del panel y sin sesión)
- [X] T032 [US5] Seguimiento y commit de US5

---

## Phase 8: User Story 6 - La web pública no entrega nada reservado (P2)

**Goal**: lo reservado no sale del área.

**Independent Test**: `/api/content` es idéntico antes y después de crear fichas y ventajas.

- [X] T033 [US6] Pruebas en `backend/tests/test_ventajas_privacidad.py`: `/api/content` y `?admin=1` idénticos con y sin fichas y ventajas (SC-005), empresa nueva sin publicar, ningún código en registros ni errores (FR-036), área apagada (404) e imagen de una ventaja que `limpiar-archivos` no borra
- [X] T034 [US6] Seguimiento y commit de US6

---

## Phase 9: User Story 7 - Ordenar, filtrar y archivar (P2)

**Goal**: el listado sigue sirviendo con cien empresas.

**Independent Test**: cambiar el orden y verlo en el directorio; filtrar, archivar y recuperar.

- [X] T035 [US7] Añadir a `backend/app/services/ventajas.py` y a sus rutas la búsqueda, los filtros y las páginas de los dos listados (R16), y el bloque `ventajas` del resumen en `backend/app/api/admin_area_socios.py`
- [X] T036 [US7] Traducir en `backend/app/services/entidades.py` el borrado de un colaborador con ficha en un 409 que remite al área (R8, FR-009)
- [X] T037 [US7] Pruebas en `backend/tests/test_ventajas_listados.py`: búsqueda sin comodines ni código, filtros, páginas, orden, resumen con el mismo total que su listado (SC-009), borrado con ficha, y 100 empresas con 500 ventajas en menos de un segundo (SC-008)
- [X] T038 [US7] Añadir a `frontend/src/components/admin/area/EmpresasVentajas.tsx` los filtros en la dirección, las páginas y la vista de todas las ventajas, y a `Resumen.tsx` y `FichaCuenta.tsx` sus enlaces; pruebas en `frontend/tests/area-ventajas.test.tsx`
- [X] T039 [US7] Seguimiento y commit de US7

---

## Phase 10: Polish & Cross-Cutting

- [X] T040 Escribir `frontend/scripts/verificar-area-ventajas.mjs` con los trece puntos de `quickstart.md` y ejecutarlo: 0 fallos, axe 0, sin desbordamiento, los estados de FR-037 y datos como estaban; medir SC-001 y SC-007 en el recorrido
- [ ] T041 Regresión: `verificar-rutas`, `verificar-accesibilidad`, `verificar-panel-aa`, `verificar-logo` y los `verificar-area-*.mjs` anteriores; capturas de antes y después (FR-038, SC-010)
- [ ] T042 [P] Documentación: `docs/operacion.md`, `docs/desarrollo.md`, `docs/arquitectura.md` y el mapa de pantallas
- [ ] T043 Suite completa: pytest, ruff, typecheck, vitest y build, con sus resultados en el seguimiento
- [ ] T044 Revisión del código de la rama y corrección de los hallazgos, cada uno con su prueba
- [ ] T045 `converge`: contrastar el código con `spec.md`, `plan.md` y `tasks.md`
- [ ] T046 Cierre: retirar `verificacion018` y sus sesiones, comprobar que la base local queda como estaba (con la migración `0016`), seguimiento final y merge `--no-ff` a `main`, sin push

---

## Dependencies & Execution Order

- **Foundational (T005–T008)** bloquea todo.
- **US1** → **US2** (una ventaja necesita su empresa) → **US3** (el socio ve lo publicado) → **US4**.
- **US5** y **US6** solo necesitan la ruta de US3.
- **US7** necesita los listados de US1 y US2. T036 no depende de nada más que la base.
- **Polish** al final; T046 cierra.

### En paralelo

T007 no comparte archivos con T005 y T006. En US1, T012 puede ir a la vez que T011 una vez cerrado el
contrato; en US2, T019 a la vez que T016–T018. En US7, T036 a la vez que T035. T042 no depende de T040 ni T041.

## Implementation Strategy

1. **MVP**: Foundational, US1, US2 y US3. La asociación publica y el socio ve.
2. **Seguro**: US4, US5 y US6. Lo retirado desaparece y lo reservado no sale.
3. **Cómodo**: US7.
4. **Cierre**: verificación, regresión, revisión, `converge` y merge.
