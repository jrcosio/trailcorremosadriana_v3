---
description: "Tareas de implementación de la feature 019-pasaporte"
---

# Tasks: Pasaporte: vinculación revisada, historial y diploma

**Input**: documentos de diseño de `specs/019-pasaporte/`: `plan.md`, `research.md` (R1–R22), `data-model.md`,
`contracts/` y `quickstart.md`.

**Tests**: incluidos (constitución V): pytest contra PostgreSQL real, vitest y Playwright con axe.

**Convenciones**: las de `specs/018-ventajas-colaboradores/tasks.md`:

- las pruebas de cada historia se escriben con ella, en el archivo que se indica;
- cada historia termina con su **seguimiento** (`docs/socios/ROADMAP.md`, `docs/ROADMAP.md` y
  `docs/ESTADO_PROYECTO.md`) y un commit `feat(019): … (USn)`; las que comparten archivos pueden ir juntas;
- las ediciones, pruebas, clasificaciones y personas de las pruebas son ficticias, se señalan como tales y se
  retiran.

## Format: `[ID] [P?] [Story] Description`

**[P]**: se puede hacer en paralelo. **[Story]**: historia de la spec (US1…US9).

---

## Phase 1: Setup (hecha)

- [X] T001 Rama `019-pasaporte` desde `main` limpio (`a5ac48c`) y `.specify/feature.json` apuntando a `specs/019-pasaporte`
- [X] T002 Línea base sin cambios (cierre de la 018): pytest **2016**, vitest **1051**, ruff 245 archivos, typecheck y build correctos
- [X] T003 Referencias previas en `frontend/capturas/`: `antes-019`, `logo-antes-019.json`, `panel-antes-019.json` y `antes-019-area`; axe del panel 0 en 111 vistas
- [X] T004 Cuenta temporal del panel `verificacion019`, con la contraseña solo en el *scratchpad*

---

## Phase 2: Foundational (bloqueante)

**⚠️ CRITICAL**: ninguna historia empieza antes de terminar esta fase.

- [X] T005 Crear `backend/app/models/pasaporte.py` con `SolicitudVinculo`, `AclaracionVinculo` y `VinculoResultado` y registrarlos en `backend/app/models/__init__.py`, y añadir `ajustes_area.pasaporte_acceso` a `backend/app/models/avisos.py`, con las columnas, CHECK e índices de `data-model.md`
- [X] T006 Escribir `backend/alembic/versions/0017_pasaporte.py` sobre `0016_ventajas`, sin filas nuevas (FR-048) y con `downgrade` completo, y `backend/tests/test_pasaporte_migracion.py`: subir y bajar sobre una base poblada sin cambiar nada de lo existente, y cada restricción de `data-model.md`; actualizar §3 y §6 de `docs/socios/BASE_COMUN.md` en el mismo commit
- [X] T007 Añadir `pasaporte_acceso` a `backend/app/services/ajustes_area.py`, a su esquema y a su ruta en `backend/app/api/admin_area_avisos.py` (FR-001, FR-004), y crear `backend/app/services/pasaporte.py` con `acceso(db, cuenta_id, ahora)` (R10); pruebas en `backend/tests/test_pasaporte_acceso.py`: los tres valores con cuenta gratuita, socio vigente, antiguo socio y suspendido (FR-002), y la auditoría del cambio
- [X] T008 Añadir `pasaporte` a `GET /api/area/sesion` y a `GET /api/area/yo` (R17, R18) en `backend/app/api/area_cuenta.py` y `backend/app/schemas/area_cuenta.py`, con sus pruebas en `backend/tests/test_pasaporte_acceso.py`

**Checkpoint**: esquema y acceso listos; las pruebas de la 013 a la 018 siguen en verde.

---

## Phase 3: User Story 1 - Solicitar la vinculación de una participación (P1) 🎯 MVP

**Goal**: el corredor pide un resultado y sabe en qué estado está.

**Independent Test**: enviar una solicitud y verla pendiente con el siguiente paso.

- [X] T009 [US1] Crear `backend/app/services/vinculos.py` con `opciones` (FR-005), `solicitar` (R11, FR-006, FR-008) y `mis_solicitudes` (FR-010), y `backend/app/schemas/area_pasaporte.py` con las entradas y salidas del corredor
- [X] T010 [US1] Crear `backend/app/api/area_pasaporte.py` con `opciones`, `GET` y `POST /yo/vinculos` de `contracts/pasaporte.openapi.yaml`, y registrar el router y las etiquetas en `backend/app/main.py`; añadir el límite `area:vinculo` a §5 de `docs/socios/BASE_COMUN.md`
- [X] T011 [US1] Pruebas en `backend/tests/test_pasaporte_solicitudes.py`: opciones solo con clasificaciones publicadas (FR-005), solicitud correcta y sin correos (FR-013), dorsal inexistente, con espacios y en minúsculas, clasificación sin publicar, repetida, tras un rechazo, máximo de abiertas y de envíos (FR-008, FR-009), textos no válidos, permisos (FR-043) y ninguna pista de que la fila es de otra cuenta (FR-007)
- [X] T012 [US1] Crear `frontend/src/area/lib/pasaporte.ts`, `frontend/src/area/pantallas/VincularParticipacion.tsx`, `frontend/src/area/pantallas/Pasaporte.tsx` (estados de acceso y solicitudes) y `frontend/src/area/componentes/SolicitudesVinculo.tsx`, registrarlas en `frontend/src/area/Area.tsx`, con sus textos en `lib/textos.ts` y estilos en `frontend/src/styles/area.css`, y añadir las dos rutas a `infra/caddy/Caddyfile`
- [X] T013 [US1] Pruebas en `frontend/tests/area-pasaporte.test.tsx`: cerrado, solo socios, formulario, errores por campo, estados con su siguiente paso (FR-010), qué pide y qué no pide el comentario (FR-005, FR-017) y textos; ampliar `frontend/tests/ortografia.test.tsx` y `frontend/scripts/verificar-rutas.mjs`
- [ ] T014 [US1] Seguimiento y commit de US1

---

## Phase 4: User Story 2 - Revisar una solicitud (P1)

**Goal**: la organización decide con la fila oficial delante y deja constancia.

**Independent Test**: aprobar una, pedir aclaración en otra y rechazar una tercera, y ver el efecto en el corredor.

- [X] T015 [US2] Escribir en `backend/app/services/vinculos.py` `listar` (R20, FR-014), `ficha` (FR-015), `buscar_filas` y `decidir` (R2, R12, FR-019), con el orden de bloqueo de R6 y su auditoría sin textos (FR-023)
- [X] T016 [US2] Crear `backend/app/api/admin_area_vinculos.py` con las rutas de `/vinculos` y registrarlo con sus etiquetas en `backend/app/main.py`
- [X] T017 [US2] Pruebas en `backend/tests/test_pasaporte_revision.py`: cada decisión y su efecto, sin fila, sin evidencia, sin texto, fila de otra clasificación, sin publicar, ya resuelta, versión anterior, copia contrastada (FR-021), nota interna que no sale al corredor (FR-011), búsqueda de filas, listado con filtros, búsqueda y páginas (FR-014), el panel con el Pasaporte cerrado (FR-003), ningún correo (FR-013), permisos y auditoría
- [X] T018 [US2] Añadir la sección «Vinculaciones» a `frontend/src/components/admin/area/secciones.ts`, `AreaAdmin.tsx` y `lib/`, y crear `Vinculaciones.tsx` y `FichaVinculacion.tsx` con la fila sin elegir, el recordatorio y la casilla (FR-016), y a quién llega cada texto (FR-018)
- [X] T019 [US2] Pruebas en `frontend/tests/area-pasaporte.test.tsx` del listado y la ficha, y actualizar las listas de secciones de las pruebas y recorridos anteriores
- [ ] T020 [US2] Seguimiento y commit de US2

---

## Phase 5: User Story 3 - Un resultado, una sola cuenta (P1)

**Goal**: ninguna secuencia deja una fila en dos cuentas.

**Independent Test**: aprobar a la vez dos solicitudes sobre la misma fila.

- [X] T021 [US3] Completar en `ficha` y `decidir` de `backend/app/services/vinculos.py` a quién pertenece cada fila, las otras solicitudes del mismo dorsal (FR-015) y el conflicto con nombre (R12), y mostrarlo en `FichaVinculacion.tsx`
- [X] T022 [US3] Pruebas en `backend/tests/test_pasaporte_concurrencia.py` con dos conexiones: dos aprobaciones de la misma fila (R3, FR-020, SC-003), dos decisiones sobre la misma solicitud, dos solicitudes iguales, solicitar y dar de baja, y aprobar y dar de baja
- [ ] T023 [US3] Seguimiento y commit de US3

---

## Phase 6: User Story 4 - Mi historial y mis estadísticas (P1)

**Goal**: el corredor ve sus participaciones y lo que suman.

**Independent Test**: comparar cada dato con la clasificación y las sumas con un cálculo aparte.

- [X] T024 [US4] Añadir `puesto_categoria_sql` a `backend/app/services/clasificaciones.py` (R8) y escribir en `backend/app/services/pasaporte.py` `historial`: participaciones (FR-024 a FR-027), en pausa (R5, FR-031), resumen (FR-028) y marcas (FR-029; R7, R9), y `GET /yo/pasaporte` en `backend/app/api/area_pasaporte.py`; añadir el servicio a §7 de `docs/socios/BASE_COMUN.md`
- [X] T025 [US4] Pruebas en `backend/tests/test_pasaporte_historial.py`: datos iguales a la consulta pública, puesto de categoría en las tres clasificaciones de prueba frente a un cálculo independiente y al podio (SC-006), empates, sin sexo, sin categoría, terminada o no según el estado, kilómetros y desnivel a cero, sumas parciales y nulas, ritmo, marcas con igual y distinta distancia, las 8 combinaciones de SC-004 y 1.000 solicitudes con 500 vinculaciones en menos de un segundo (SC-009)
- [X] T026 [US4] Completar `frontend/src/area/pantallas/Pasaporte.tsx` con el resumen, la tabla (que a 360 px se lee como fichas), las que están en pausa y las marcas; pruebas en `frontend/tests/area-pasaporte.test.tsx` con las rayas y su lectura (FR-030)
- [ ] T027 [US4] Seguimiento y commit de US4

---

## Phase 7: User Story 5 - Descargar el diploma (P1)

**Goal**: un PDF correcto, solo para su titular y solo cuando corresponde.

**Independent Test**: descargarlo, leer su texto y repetir la dirección desde otra cuenta.

- [X] T028 [US5] Añadir `reportlab` y `pypdf` (desarrollo) a `backend/pyproject.toml` y `uv.lock`, las tipografías, sus licencias y el logotipo a `backend/app/recursos/diploma/`, y escribir `backend/app/services/diploma.py` (R14, FR-033 a FR-035); anotar los recursos en `docs/referencia/11_RECURSOS_Y_LICENCIAS.md`
- [X] T029 [US5] Añadir a `backend/app/services/pasaporte.py` `para_diploma`, con las comprobaciones de FR-032, y la ruta del diploma (R15) a `backend/app/api/area_pasaporte.py`, con su límite en §5 de `docs/socios/BASE_COMUN.md`
- [X] T030 [US5] Pruebas en `backend/tests/test_pasaporte_diploma.py`: contenido, cabeceras y nombre del archivo, propiedades sin datos de la cuenta, 404 ajeno (FR-044), 401, 403, 409 por cada causa, 429, nombres con eñe, tildes, otros alfabetos, signos de marcado y 200 caracteres, dato desconocido omitido y menos de dos segundos (SC-009)
- [X] T031 [US5] Añadir el botón a `frontend/src/area/pantallas/Pasaporte.tsx` con la espera y el error en su sitio (R15), y sus pruebas
- [ ] T032 [US5] Seguimiento y commit de US5

---

## Phase 8: User Story 6 - Corregir una clasificación sin perder el expediente (P1)

**Goal**: una corrección nunca deja un resultado en manos de otra persona.

**Independent Test**: reimportar con el dorsal cambiado de persona.

- [X] T033 [US6] Escribir `invalidar` en `backend/app/services/vinculos.py` (R4, FR-036) y llamarla desde `_sustituir`, `guardar` y `borrar` de `backend/app/services/clasificaciones.py`; borrar las solicitudes en `backend/app/services/cuentas.py:dar_de_baja` (R16)
- [X] T034 [US6] Pruebas en `backend/tests/test_pasaporte_correccion.py`: sustituir por el panel y por la orden del operador, borrar, reasignar de prueba y de edición, importación que falla, título o publicación que cambian sin invalidar, mismo dorsal y mismo nombre que no se confirman solos (FR-037), ningún expediente perdido (SC-005), área apagada, despublicar y volver (FR-040), auditoría del sistema, prueba borrada y baja de la cuenta (FR-046); en `test_pasaporte_concurrencia.py`, aprobar e importar a la vez
- [X] T035 [US6] Añadir `GET /vinculos-resultado` (R19) a `backend/app/api/admin_area_vinculos.py` y los avisos a `frontend/src/components/admin/ClassificationManager.tsx` (FR-039), sin cambiar nada si no hay vinculaciones; pruebas en `frontend/tests/area-pasaporte.test.tsx`
- [ ] T036 [US6] Seguimiento y commit de US6

---

## Phase 9: User Story 7 - Confirmar la fila nueva tras una corrección (P2)

**Goal**: lo que está en revisión vuelve a contar o se retira.

**Independent Test**: confirmar una y retirar otra tras una importación.

- [X] T037 [US7] Escribir en `backend/app/services/vinculos.py` `confirmar` (FR-037) y `retirar` (FR-022; R13) y sus rutas en `backend/app/api/admin_area_vinculos.py`
- [X] T038 [US7] Pruebas en `backend/tests/test_pasaporte_revision.py`: confirmar la misma y otra fila, sin evidencia, sin clasificación, fila de otra cuenta, retirar vigente y en revisión, versión anterior, fila libre después y nueva solicitud del corredor
- [X] T039 [US7] Añadir a `FichaVinculacion.tsx` la comparación con las diferencias señaladas también con palabras (FR-038), confirmar y retirar; pruebas en `frontend/tests/area-pasaporte.test.tsx`
- [ ] T040 [US7] Seguimiento y commit de US7

---

## Phase 10: User Story 8 - Responder a una aclaración (P2)

**Goal**: una duda se resuelve sin rechazar.

**Independent Test**: preguntar, responder y ver la conversación en la ficha.

- [X] T041 [US8] Escribir `responder` en `backend/app/services/vinculos.py` y su ruta en `backend/app/api/area_pasaporte.py`; pruebas en `backend/tests/test_pasaporte_solicitudes.py`: vuelve a pendiente, dos rondas, ya resuelta, versión anterior, ajena (404) y límite de envíos
- [X] T042 [US8] Añadir la respuesta a `frontend/src/area/componentes/SolicitudesVinculo.tsx` sin perder lo escrito si falla, y el aviso a `frontend/src/area/pantallas/Inicio.tsx` (FR-012); pruebas en `frontend/tests/area-pasaporte.test.tsx`
- [ ] T043 [US8] Seguimiento y commit de US8

---

## Phase 11: User Story 9 - Llegar al Pasaporte desde las clasificaciones (P3)

**Goal**: quien se busca en la clasificación descubre el Pasaporte.

**Independent Test**: seguir el enlace sin sesión y llegar al Pasaporte.

- [X] T044 [US9] Añadir el enlace al aviso final de `frontend/src/components/Results.tsx` (R18, FR-041) y hacer que «Pasaporte» enlace en `frontend/src/area/componentes/Destinos.tsx` cuando está abierto; pruebas en `frontend/tests/area-pasaporte.test.tsx`: abierto, cerrado y apagado
- [X] T045 [US9] Pruebas en `backend/tests/test_pasaporte_privacidad.py`: `/api/content`, `?admin=1` y las clasificaciones públicas idénticos con y sin vinculaciones (FR-042, SC-008), cada ruta del corredor y del panel con otra cuenta, sin sesión y con la sesión equivocada, sin ningún dato ajeno (FR-044, SC-007), ningún texto privado en registros, auditoría ni errores (FR-045), sesiones que no se abren entre sí y área apagada (404)
- [ ] T046 [US9] Seguimiento y commit de US9

---

## Phase 12: Polish & Cross-Cutting

- [X] T047 Añadir el ajuste a `frontend/src/components/admin/area/Ajustes.tsx` con lo que significa cada valor (FR-001) y el bloque «Pasaporte» al resumen en `backend/app/api/admin_area_socios.py` y `Resumen.tsx` (FR-047), con sus pruebas (SC-010)
- [X] T048 Escribir `frontend/scripts/verificar-area-pasaporte.mjs` con los quince puntos de `quickstart.md` y ejecutarlo: 0 fallos, axe 0, sin desbordamiento, los estados de FR-049 y datos como estaban; medir SC-001 y SC-002 en el recorrido
- [X] T049 Regresión: `verificar-rutas`, `verificar-accesibilidad`, `verificar-panel-aa`, `verificar-logo`, `verificar-clasificaciones` y los `verificar-area-*.mjs` anteriores; capturas de antes y después (FR-050, SC-011)
- [X] T050 [P] Documentación: `docs/operacion.md`, `docs/desarrollo.md`, `docs/arquitectura.md` y el mapa de pantallas
- [X] T051 Suite completa: pytest, ruff, typecheck, vitest y build, con sus resultados en el seguimiento
- [X] T052 Revisión del código de la rama y corrección de los hallazgos, cada uno con su prueba
- [X] T053 `converge`: contrastar el código con `spec.md`, `plan.md` y `tasks.md`
- [ ] T054 Cierre: retirar `verificacion019` y sus sesiones, comprobar que la base local queda como estaba (con la migración `0017`), seguimiento final y merge `--no-ff` a `main`, sin push

---

## Dependencies & Execution Order

- **Foundational (T005–T008)** bloquea todo.
- **US1** → **US2** (hay que tener qué revisar) → **US3**, **US4** y **US5** (hay que tener qué mostrar).
- **US6** necesita vinculaciones (US2) → **US7**. **US8** necesita US2.
- **US9** solo necesita T008.
- T047 no depende de ninguna pantalla del corredor, pero abrir el Pasaporte desde el panel la necesita: puede
  adelantarse.
- **Polish** al final; T054 cierra.

### En paralelo

T028 no comparte archivos con US4. T044 puede ir a la vez que cualquier historia desde T008. T050 no depende de
T048 ni T049.

## Implementation Strategy

1. **MVP**: Foundational y US1 a US6. Se pide, se revisa, se ve, se descarga y una corrección no lo estropea.
   US6 entra en el MVP: sin ella no se puede abrir.
2. **Completo**: US7 y US8.
3. **Descubrible**: US9.
4. **Cierre**: verificación, regresión, revisión, `converge` y merge.

---

## Phase 13: Convergence

- [X] T055 Probar por la API, en `backend/tests/test_pasaporte_correccion.py`, el expediente cuya prueba se ha borrado tras retirar su clasificación: la ficha y el Pasaporte conservan edición y nombre, no se puede confirmar ni aprobar, y sí retirar o rechazar, per caso límite «Prueba borrada del sistema» y T034 (partial)
