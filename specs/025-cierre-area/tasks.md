---
description: "Tareas de implementación de la feature 025-cierre-area"
---

# Tasks: Cierre del Área Peñasagra

**Input**: documentos de diseño de `specs/025-cierre-area/`: `plan.md`, `research.md` (R1–R19), `data-model.md`, `contracts/` y
`quickstart.md`.

**Tests**: incluidos (constitución V): pytest contra PostgreSQL real, vitest, Playwright con axe y Mailpit, y ensayo con HTTPS.

**Convenciones**: las de `specs/024-comunicaciones/tasks.md`:

- las pruebas de cada historia se escriben con ella, en el archivo que se indica;
- cada bloque termina con su **seguimiento** (`docs/socios/ROADMAP.md`, `docs/ROADMAP.md` y `docs/ESTADO_PROYECTO.md`) y un commit
  `feat(025): … (USn)`;
- los datos de las pruebas son ficticios, en `example.test`, y se retiran. Todo correo va a Mailpit y todo pago, a Stripe en modo
  de pruebas o a la pasarela simulada.

**Orden**: primero lo que cambia el comportamiento (US6, US7, US10), después la operación (US5, US4, US8), y al final lo que
comprueba el conjunto (US3, US1, US2, US9), para comprobarlo ya con todo dentro.

## Format: `[ID] [P?] [Story] Description`

**[P]**: se puede hacer en paralelo. **[Story]**: historia de la spec (US1…US10).

---

## Phase 1: Setup

- [X] T001 Rama `025-cierre-area` desde `main` limpio (`70f8479`) y `.specify/feature.json` apuntando a `specs/025-cierre-area`
- [X] T002 Línea base sin cambios (cierre de la 024): pytest **3441**, vitest **2120**, ruff 355 archivos, typecheck y build correctos
- [X] T003 Referencias previas en `frontend/capturas/`: `antes-025` (44, sin desbordamiento), `antes-025-area` (128), `logo-antes-025.json` y `panel-antes-025.json`; axe del panel 0 en 150 vistas; peso de la portada antes del área (101.850 B) y ahora (107.867 B)
- [X] T004 Cuenta temporal del panel `verificacion025`, con la contraseña solo en el *scratchpad*, y foto de la base local

---

## Phase 2: Foundational (bloqueante)

**⚠️ CRITICAL**: ninguna historia empieza antes de terminar esta fase.

- [x] T005 Ampliar `backend/app/models/avisos.py` y `backend/app/models/correo.py` con las columnas y CHECK de `data-model.md`: `ajustes_area.registro_estado`, `ajustes_area.cuota_estado`, `ajustes_area.ventajas_estado`, `ajustes_area.entrenamientos_estado`, `ajustes_area.articulos_estado`, `ajustes_area.asociacion_estado`, `ajustes_area.pasaporte_en_pausa`, `avisos.motivo_omision` y `correos.destinatario`
- [x] T006 Escribir `backend/alembic/versions/0023_modulos.py` sobre `0022_envios` (R6; FR-018, FR-019) y `backend/tests/test_modulos_migracion.py`: valores al instalar, cada tabla con contenido abre su módulo, también con un borrador, subir y bajar sobre una base poblada sin cambiar nada más, y cada restricción; actualizar §3 y §6 de `docs/socios/BASE_COMUN.md` en el mismo commit
- [x] T007 Crear `backend/app/services/modulos.py` (R1 a R4): estados, textos, `SALIDAS`, `SIEMPRE` y los ajustes con la contratación cerrada; dependencia `modulo` en `backend/app/api/deps_area.py`; abrir todos los módulos en `backend/tests/conftest.py`

**Checkpoint**: esquema y regla listos; las pruebas anteriores siguen en verde.

---

## Phase 3: User Story 6 - Abrir por partes y parar (P1)

**Goal**: la administración abre, pausa y cierra cada sección, y el servidor lo aplica.

**Independent Test**: cambiar cada interruptor y comprobar qué ve y qué puede hacer cada persona; confirmar un pago empezado con la contratación cerrada.

- [x] T008 [US6] Aplicar `modulo` a los *routers* de `backend/app/api/area_quedadas.py`, `area_rutas.py`, `area_articulos.py`, `area_asociacion.py`, `area_ventajas.py` y `area_archivos.py`, y a `area_pasaporte.py`; el registro en `area_cuenta.py`; la contratación en `area_pagos.py` y `area_membresia.py`; `modulos` en `GET /api/area/sesion` (R2 a R5; FR-020 a FR-024)
- [x] T009 [US6] Ampliar `backend/app/services/ajustes_area.py` y `backend/app/schemas/area_avisos.py` con los siete campos (FR-018, FR-026)
- [x] T010 [US6] Pruebas en `backend/tests/test_modulos.py`: toda escritura del corredor clasificada (FR-027); cada módulo en cada estado con lectura, escritura y salida; archivos con su módulo cerrado; Mis pedidos con el catálogo cerrado; registro cerrado con entrada, recuperación e invitación; sin sesión, 401; el panel, igual; ajustes con valor imposible, versión y auditoría; y en `backend/tests/test_modulos_cuota.py`: contratación cerrada con pago empezado, aviso de Stripe, conciliación, renovación cobrada, desactivar, activar, anular, alta manual y pedido de artículo (SC-006)
- [x] T011 [US6] Área: `frontend/src/area/lib/modulos.ts`, `componentes/Modulo.tsx`, `lib/sesion.ts`, `lib/textos.ts`, `Area.tsx`, `pantallas/Inicio.tsx`, `Registro.tsx`, `Acceso.tsx` y las pantallas con altas (contracts/pantallas «Área»; FR-020 a FR-024), y `frontend/src/components/EnlacePasaporte.tsx`; pruebas en `frontend/tests/area-modulos.test.tsx`: cada pantalla del código con su módulo, cada estado y los textos
- [x] T012 [US6] Panel: bloque «Módulos» y su confirmación en `frontend/src/components/admin/area/Ajustes.tsx`, `lib/modulos.ts`, `AvisoModulo.tsx` y `AreaAdmin.tsx` (contracts/pantallas «Panel»; FR-025, FR-026); estilos en `frontend/src/styles/area.css`; pruebas en `frontend/tests/admin-modulos.test.tsx`; ampliar `frontend/tests/ortografia.test.tsx`
- [x] T013 [US6] `abrirModulos` en `frontend/scripts/comun.mjs` y usarlo en los `verificar-area-*.mjs` que lo necesiten (R6); crear `frontend/scripts/verificar-area-modulos.mjs`: US6.1 a US6.6, teclado, axe y desbordamiento a los cuatro anchos
- [x] T014 [US6] Seguimiento, §10 de `docs/socios/BASE_COMUN.md` y commits `feat(025)`

**Checkpoint**: se puede publicar por partes.

---

## Phase 4: User Story 10 - Inventario y limpieza (P2)

**Goal**: lo que cumple su plazo se borra solo, y nada nuevo queda sin declarar.

**Independent Test**: con datos de distintas edades, ejecutar la limpieza y comprobar qué queda.

- [x] T015 [US10] Crear `backend/app/services/inventario.py` con una entrada por tabla y los plazos (R7; FR-033, FR-034, FR-035) y `backend/tests/test_inventario.py`
- [x] T016 [US10] Crear `backend/app/services/limpieza.py` y la orden `limpiar-datos` (R10, R11; FR-034 a FR-036), con `limpieza` en `backend/app/services/lotes.py`; plazo de 30 días en `sesiones.py`, `sesiones_cuenta.py` y `cuentas.py`
- [x] T017 [US10] Pruebas en `backend/tests/test_limpieza_diaria.py`: cada parte justo antes y después de su plazo; cada condición de FR-035 por separado, también con cada tabla que apunta a la cuenta; confirmar, pedir otro enlace y entrar mientras se borra; incidencia abierta y resuelta; correos con su registro y sus cifras; un fallo en cada parte sin afectar a las demás; simulación; dos a la vez; lo económico y la auditoría, intactos; salud y su alerta
- [x] T018 [US10] Mostrar la limpieza en el resumen del panel (`frontend/src/components/admin/area/Resumen.tsx` y sus pruebas) y programarla en `infra/scripts/tareas.sh` y `probar-tareas.sh`
- [x] T019 [US10] Escribir `docs/socios/DATOS_PERSONALES.md` y comprobarlo contra el inventario en `frontend/tests/documentos-area.test.ts`; §5 y §7 de `docs/socios/BASE_COMUN.md`; seguimiento y commit

---

## Phase 5: User Story 7 - Mis datos y la baja (P2)

**Goal**: una persona obtiene lo suyo, y al irse no queda nada suyo salvo lo económico.

**Independent Test**: una cuenta con actividad en todo descarga, se da de baja y se busca en toda la base.

- [x] T020 [US7] Crear `backend/app/services/mis_datos.py`, `GET /api/area/yo/datos` en `backend/app/api/area_cuenta.py` y la orden `exportar-datos` (R8; FR-028 a FR-030)
- [x] T021 [US7] Pruebas en `backend/tests/test_mis_datos.py`: cada sección con su contenido y vacía; cada tabla del inventario, exportada o excluida; sin datos de otras personas, claves ni notas internas; sin confirmar, suspendida y de baja; límite, cabeceras, auditoría y SC-008 con mucha actividad; la orden con cuenta, con correo y con uno que no existe
- [x] T022 [US7] Vaciar en `backend/app/services/cuentas.py` lo que aún queda tras la baja (R9; FR-031, FR-032, SC-007), y `backend/tests/test_huella_baja.py`: una persona con textos únicos en todos los módulos, su baja y la búsqueda en todas las tablas; con renovación, pedido pagado, regalo, plazas y quedada propia
- [x] T023 [US7] Sección «Una copia de tus datos» en `frontend/src/area/pantallas/Perfil.tsx`, con sus pruebas, y su recorrido en `verificar-area-modulos.mjs`; seguimiento y commit

---

## Phase 6: User Story 5 - Recuperar una copia (P1)

**Goal**: restaurar con una orden, sin arriesgar lo actual ni repetir correos.

**Independent Test**: copiar, cambiar, restaurar y comparar.

- [x] T024 [US5] Crear `infra/scripts/comun.sh` (archivos de Compose en uso y utilidades) y rehacer `backup.sh`, `restore.sh` y `verificar-copia.sh` (R13; FR-039)
- [x] T025 [US5] Crear `backend/app/services/restauracion.py` y la orden `tras-restaurar` (R14; FR-040), con las bajas y los permisos posteriores a la copia y los números que salen fuera, con el motivo `copia_restaurada` en `backend/app/services/avisos.py` y en el panel; pruebas en `backend/tests/test_restauracion.py`: correos de cuenta, de aviso y de envío en cada estado; avisos que tocaban entre la copia y la restauración; envío a medias, programado vencido y futuro; repetirla no cambia nada; con y sin Stripe
- [x] T026 [US5] Reconocer una base más nueva en `backend/app/services/esquema.py` (R15), con su prueba

---

## Phase 7: User Story 4 - Instalar, actualizar y volver (P1)

**Goal**: todo con una orden, ensayado.

**Independent Test**: `ensayo-area.sh` de principio a fin.

- [x] T027 [US4] Ampliar `deploy.sh`: versión anterior, `--volver`, `web` recreada, limpieza, módulos y retención de copias (R13, R15; FR-037, FR-038)
- [x] T028 [US4] Crear `backend/app/services/estado_area.py` y la orden `estado-area`, con sus pruebas (R16; FR-041)
- [x] T029 [US4] Crear `infra/scripts/ensayo-area.sh` y ejecutarlo: instalar la versión anterior al área, actualizar, crear actividad, volver, actualizar, copiar, restaurar una copia actual, una antigua, una dañada y una más nueva, y retirar (FR-043; SC-004, SC-005); `shellcheck` en todos los guiones
- [x] T030 [US4] Procedimiento de incidencia y secciones nuevas en `docs/operacion.md` (FR-042); seguimiento y commits

---

## Phase 8: User Story 8 - Saber qué falta para cobrar (P2)

**Goal**: la lista, recorrida con claves de prueba.

**Independent Test**: seguirla punto por punto.

- [x] T031 [US8] Crear `backend/app/services/comprobacion_stripe.py` y la orden `comprobar-stripe`, con `backend/tests/test_comprobacion_stripe.py` (R16; FR-045), y ejecutarla contra Stripe en modo de pruebas
- [x] T032 [US8] Escribir `docs/socios/COBROS_REALES.md` (FR-044) y recorrerla con las claves de prueba, sin desplegar, sin cobros reales y sin fijar políticas (FR-046)

---

## Phase 9: User Story 3 - Sin fallos de autorización ni fugas (P1)

**Goal**: cada operación responde solo a quien debe.

**Independent Test**: la matriz y la revisión independiente.

- [x] T033 [US3] Crear `backend/tests/test_permisos.py` (R12; FR-008 a FR-011): todas las rutas con cada sesión, sin clasificar, otro origen, sin testigo y lo ajeno
- [x] T034 [US3] Comprobar FR-012 a FR-017 con pruebas localizadas; las que falten, añadirlas; dependencias sin vulnerabilidades altas ni críticas en producción
- [x] T035 [US3] Revisión independiente de seguridad del área completa y revisión de los cambios de la rama; corregir cada hallazgo con su prueba (SC-003)

---

## Phase 10: User Story 9 - La web pública, ligera (P3)

- [x] T036 [US9] Cargar el panel con `lazy` en `frontend/src/components/Site.tsx` y crear `frontend/plugins/peso-portada.ts`, que comprueba el peso en cada construcción, con sus pruebas en `frontend/tests/peso-portada.test.ts` (R17; FR-006, SC-009)

---

## Phase 11: User Story 1 - Los cinco recorridos (P1)

- [x] T037 [US1] Crear `frontend/scripts/recorridos.mjs` y los cinco `verificar-recorrido-*.mjs` (R18; FR-001, FR-002, SC-001)

---

## Phase 12: User Story 2 - Todas las pantallas (P1)

- [x] T038 [US2] Crear `frontend/scripts/verificar-area-pantallas.mjs` (R18; FR-003, FR-004, SC-002) y corregir lo que encuentre

---

## Phase 13: Polish & cierre

- [x] T039 Escribir `docs/socios/TRAZABILIDAD.md` y comprobarla en `frontend/tests/documentos-area.test.ts` (FR-007, SC-011)
- [x] T040 [P] Documentación: `docs/arquitectura.md`, `docs/operacion.md`, `docs/desarrollo.md`, `docs/referencia/03_MAPA_PANTALLAS.md`, `.env.example`, `README.md` y `CLAUDE.md` (FR-047)
- [ ] T041 Regresión: 44 capturas públicas idénticas, medidas de cabecera y pie, capturas del área y del panel frente a `antes-025`, y todos los `verificar-*.mjs` (FR-005, SC-010)
- [ ] T042 `converge` y suite final: pytest, ruff, vitest, typecheck, build y `shellcheck`
- [ ] T043 Cierre: retirar `verificacion025`, comparar la base con la foto inicial, seguimiento final y merge `--no-ff` a `main`, sin `push`

---

## Dependencies & Execution Order

- **Phase 2** bloquea todas. **US6** va primero: cambia qué responde cada ruta.
- **US10 → US7**: la exportación y la baja se comprueban contra el inventario.
- **US5 → US4**: el ensayo usa la restauración nueva.
- **US3, US1 y US2** al final, con todo dentro. **US9** antes de las capturas de la regresión.
- En paralelo: T015 y T024; T028 y T031; T037 y T038; los documentos.

## Implementation Strategy

Cada bloque deja la rama funcionando y con su commit. El mínimo para poder abrir es la fase 3 (módulos) con la 6 y la 7
(restaurar e instalar); el resto lo comprueba y lo completa.
