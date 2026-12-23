---
description: "Tareas de implementación de la feature 021-rutas"
---

# Tasks: Biblioteca de rutas

**Input**: documentos de diseño de `specs/021-rutas/`: `plan.md`, `research.md` (R1–R18), `data-model.md`, `contracts/`
y `quickstart.md`.

**Tests**: incluidos (constitución V): pytest contra PostgreSQL real, vitest y Playwright con axe.

**Convenciones**: las de `specs/020-quedadas/tasks.md`:

- las pruebas de cada historia se escriben con ella, en el archivo que se indica;
- cada historia termina con su **seguimiento** (`docs/socios/ROADMAP.md`, `docs/ROADMAP.md` y `docs/ESTADO_PROYECTO.md`)
  y un commit `feat(021): … (USn)`; las que comparten archivos pueden ir juntas;
- las cuentas, rutas y tracks de las pruebas son ficticios, se señalan como tales y se retiran.

## Format: `[ID] [P?] [Story] Description`

**[P]**: se puede hacer en paralelo. **[Story]**: historia de la spec (US1…US6).

---

## Phase 1: Setup

- [X] T001 Rama `021-rutas` desde `main` limpio (`ecde774`) y `.specify/feature.json` apuntando a `specs/021-rutas`
- [X] T002 Línea base sin cambios (`main` del 2026-12-23): pytest **2462**, vitest **1477**, ruff 284 archivos, typecheck y build correctos
- [X] T003 Referencias previas en `frontend/capturas/`: `antes-021` (44, sin desbordamiento), `antes-021-area` (80), `logo-antes-021.json` y `panel-antes-021.json`; axe del panel 0 en 123 vistas
- [X] T004 Cuenta temporal del panel `verificacion021`, con la contraseña solo en el *scratchpad*

---

## Phase 2: Foundational (bloqueante)

**⚠️ CRITICAL**: ninguna historia empieza antes de terminar esta fase.

- [X] T005 Crear `backend/app/models/rutas.py` (`Ruta`), registrarlo en `backend/app/models/__init__.py` y añadir `ruta_id` a `backend/app/models/quedadas.py` y `analisis` a `backend/app/models/archivos_privados.py`, con las columnas, CHECK, claves e índices de `data-model.md`: `rutas.autor_cuenta_id`, `rutas.autor_admin_id`, `rutas.titulo`, `rutas.descripcion`, `rutas.punto_salida`, `rutas.distancia_km`, `rutas.desnivel_m`, `rutas.dificultad`, `rutas.wikiloc_url`, `rutas.gpx_id`, `rutas.estado`, `rutas.version`, `quedadas.ruta_id` y `archivos_privados.analisis`
- [X] T006 Escribir `backend/alembic/versions/0019_rutas.py` sobre `0018_quedadas`, sin filas nuevas (FR-033) y con el `downgrade` de `data-model.md`, y `backend/tests/test_rutas_migracion.py`: subir y bajar sobre una base poblada con quedadas y tracks sin cambiar nada de lo existente, y cada restricción; actualizar §3 y §6 de `docs/socios/BASE_COMUN.md` en el mismo commit
- [X] T007 [P] Crear `backend/app/services/analisis_gpx.py` (R3; FR-023, FR-025) y `backend/tests/caminos.py`, que fabrica tracks de distancia y desnivel conocidos; pruebas en `backend/tests/test_analisis_gpx.py`: SC-005 con y sin ruido, con muchos y con pocos puntos, GPX 1.0, 1.1 y sin espacio de nombres, varios tramos, `rte`, sin altitud, con altitud parcial o toda a cero, puntos imposibles, un punto, vacío, fuera de límites, 200 puntos como máximo y sin coordenadas en el resultado (FR-027), y el tiempo de un track de casi 10 MB (SC-006)
- [X] T008 Ampliar `backend/app/services/archivos_privados.py` (`ADMITIDOS`, análisis al subir y `copiar`; R1, R4) y `backend/app/api/area_archivos.py` (`?para=`, R5); pruebas en `backend/tests/test_archivos_privados.py`: subir con `para=ruta` devuelve el análisis y sin él responde como antes, `para` desconocido (400), y uno de tipo `ruta` no se adjunta a una quedada ni al revés

**Checkpoint**: esquema, análisis y almacenamiento listos; las pruebas anteriores siguen en verde.

---

## Phase 3: User Story 1 - Crear una ruta (P1) 🎯 MVP

**Goal**: un organizador guarda un recorrido con su track.

**Independent Test**: crearla a 360 px con todos los campos y un GPX.

- [X] T009 [US1] Crear `backend/app/services/rutas.py` con `crear` (R8, R15; FR-008 a FR-011, FR-022) y `backend/app/schemas/area_rutas.py` con los límites de «Validación de la entrada» de `data-model.md` para `rutas.titulo`, `rutas.descripcion`, `rutas.punto_salida`, `rutas.distancia_km`, `rutas.desnivel_m`, `rutas.dificultad` y `rutas.wikiloc_url` (R6, FR-012); crear `backend/app/api/area_rutas.py` con `POST /rutas` y registrar router y etiquetas en `backend/app/main.py`
- [X] T010 [US1] Pruebas en `backend/tests/test_rutas_edicion.py`: alta con todo y con lo mínimo, cada límite de cada campo con su etiqueta, direcciones que imitan a Wikiloc (otro dominio, usuario, puerto, barra invertida, `http`, 301 caracteres), track propio, ajeno, ya usado, de tipo `quedada` e inexistente, sin designación (403) y auditoría
- [ ] T011 [US1] Extraer `frontend/src/area/componentes/CampoTrack.tsx` y `BotonTrack.tsx` de los archivos de la quedada sin cambiar lo que pintan (R12); crear `frontend/src/area/lib/rutas.ts`, `frontend/src/area/componentes/FormularioRuta.tsx` y `frontend/src/area/pantallas/EditorRuta.tsx`, con sus direcciones en `frontend/src/area/Area.tsx` y `infra/caddy/Caddyfile` (R13) y sus estilos en `frontend/src/styles/area.css`; pruebas en `frontend/tests/area-rutas.test.tsx`: valores iniciales, validación, cuerpo, errores por campo sin perder lo escrito, avisos de FR-011 y sin designación

---

## Phase 4: User Story 6 - Datos y perfil a partir del track (P3)

**Goal**: el track propone la distancia y el desnivel, y la ficha enseña el perfil. Va aquí porque comparte formulario con US1.

**Independent Test**: subir un track conocido y comparar la propuesta y el perfil.

- [ ] T012 [US6] Añadir la propuesta a `frontend/src/area/lib/rutas.ts` y `FormularioRuta.tsx` (R12; FR-024, FR-025) y crear `frontend/src/area/componentes/PerfilAltitud.tsx` (R14; FR-026, FR-027); pruebas en `frontend/tests/area-rutas.test.tsx`: campos vacíos, ya escritos, iguales a la propuesta, solo distancia, sin análisis, y el perfil con su nombre accesible, llano, y con dos puntos
- [ ] T013 [US6] Seguimiento y commit de US1 y US6

---

## Phase 5: User Story 2 - Consultar la biblioteca (P1)

**Goal**: el socio encuentra una ruta y descarga su track.

**Independent Test**: filtrar, abrir una ficha y descargar; repetir sin permiso.

- [X] T014 [US2] Añadir a `backend/app/services/rutas.py` `listar`, `ficha` y `puede_descargar`, con la regla `Quien.ve_biblioteca` de `quedadas.py` (R2, R9, R10; FR-001 a FR-007, FR-013, FR-026) y `GET /rutas` y `/rutas/{id}` a `backend/app/api/area_rutas.py`; registrar el permiso en `backend/app/api/area_archivos.py` (FR-014)
- [X] T015 [US2] Pruebas en `backend/tests/test_rutas_biblioteca.py`: orden con tildes y mayúsculas, filtros y sus fronteras (10 y 20 km), páginas, «mis rutas», autor con y sin consentimiento, retirado y de baja; y en `backend/tests/test_rutas_privacidad.py`: la tabla completa de SC-004 para ficha y track, cuota caducada y designación revocada entre dos peticiones, `/media` (404), contenido idéntico y cabeceras, campos prohibidos en ninguna respuesta (SC-009), `/api/content` idéntico (FR-032, SC-008), y cada ruta sin sesión, sin verificar, con la sesión equivocada, sin CSRF u Origin y con el área apagada (FR-031)
- [ ] T016 [US2] Crear `frontend/src/area/componentes/FiltrosRutas.tsx` y `frontend/src/area/pantallas/Rutas.tsx` y `FichaRuta.tsx`; añadir la pestaña a `frontend/src/area/pantallas/Quedadas.tsx` y la biblioteca filtrada a `frontend/src/area/lib/destino.ts` (R10); pruebas en `frontend/tests/area-rutas.test.tsx` (lista, filtros en la dirección, vacío con y sin filtro, sin permiso, cada dato, los cinco estados) y ampliar `frontend/tests/ortografia.test.tsx` y `frontend/scripts/verificar-rutas.mjs`
- [ ] T017 [US2] Seguimiento y commit de US2

---

## Phase 6: User Story 3 - Usar una ruta en una quedada (P1)

**Goal**: elegir una ruta en vez de teclear el recorrido.

**Independent Test**: elegir, ajustar, publicar y cambiar después la ruta: la quedada no cambia.

- [X] T018 [US3] Añadir `copiar_track` a `backend/app/services/rutas.py` y `POST /rutas/{id}/copiar-track` a `backend/app/api/area_rutas.py` (R1, R8; FR-018, FR-020), y `ruta_id` a `backend/app/services/quedadas.py` y `backend/app/schemas/area_quedadas.py` (R7; FR-019), según `data-model.md` para `quedadas.ruta_id`; actualizar §5 y el orden de bloqueo de §6 de `docs/socios/BASE_COMUN.md`
- [X] T019 [US3] Pruebas en `backend/tests/test_rutas_quedadas.py`: SC-003 completa (cambiar cada dato y el track, retirar y volver a publicar), quitar y cambiar el track de la quedada sin tocar el de la ruta, elegir una retirada, inexistente o nula, conservar la retirada al editar, cambiarla y quitarla, copia de una ruta sin track, retirada o ajena, límite por hora sumado a las subidas, almacenamiento caído, copia a la vez que se sustituye el track, y nada roto en las pruebas de la 020
- [ ] T020 [US3] Crear `frontend/src/area/componentes/SelectorRuta.tsx` y el bloque del formulario en `FormularioQuedada.tsx`, con `aplicarRuta` y `sustituye` en `frontend/src/area/lib/rutas.ts` (R12; FR-015 a FR-017) y `ruta` en `frontend/src/area/lib/quedadas.ts` y `EditorQuedada.tsx`; pruebas en `frontend/tests/area-rutas.test.tsx` y `area-quedadas.test.tsx`: qué se rellena, qué se conserva, qué se pregunta, sin track, retirada, quitar el enlace y copia fallida
- [ ] T021 [US3] Seguimiento y commit de US3

---

## Phase 7: User Story 4 - Ir de la quedada a la ruta y al revés (P2)

**Goal**: enlaces en los dos sentidos, sin contar nada a quien no puede verlo.

**Independent Test**: seguirlos como socio y como cuenta sin cuota.

- [X] T022 [US4] Añadir `ruta` a la ficha de la quedada en `backend/app/services/quedadas.py` y `schemas/area_quedadas.py` (R7, FR-028) y las próximas quedadas a `backend/app/services/rutas.py` (FR-029); pruebas en `backend/tests/test_rutas_quedadas.py`: publicada, retirada, quien organiza, cuenta sin cuota, antiguo socio con plaza, diez como máximo, total, canceladas, pasadas y las que no puede ver
- [ ] T023 [US4] Enlazar la ruta en `frontend/src/area/pantallas/FichaQuedada.tsx` y las quedadas en `FichaRuta.tsx`; pruebas en `frontend/tests/area-rutas.test.tsx` y `area-quedadas.test.tsx`
- [ ] T024 [US4] Seguimiento y commit de US4

---

## Phase 8: User Story 5 - Corregir y retirar rutas (P2)

**Goal**: la biblioteca se mantiene al día, desde el área y desde el panel.

**Independent Test**: editar, retirar y volver a publicar, como autor y desde el panel.

- [X] T025 [US5] Añadir `editar`, `retirar`, `publicar`, `listar_panel` y `ficha_panel` a `backend/app/services/rutas.py` (R8, R11, R15, R17; FR-021, FR-022, FR-030), `PATCH`, `/retirar` y `/publicar` a `backend/app/api/area_rutas.py` y crear `backend/app/api/admin_area_rutas.py`; actualizar §2, §4.1 y §7 de `docs/socios/BASE_COMUN.md`
- [X] T026 [US5] Pruebas en `backend/tests/test_rutas_edicion.py`: cada campo, sin cambios, track sustituido, quitado y con el almacenamiento caído, versión anticuada, dos a la vez, retirar y publicar repetidas, editar una retirada, ajena (404), revocado (404), suspendido y auditoría sin valores; y en `backend/tests/test_rutas_panel.py`: filtros que suman, búsqueda, autor y designación, las mismas reglas, cualquiera editable, y permisos cruzados
- [ ] T027 [US5] Modo de edición en `EditorRuta.tsx`, retirar y volver a publicar en `FichaRuta.tsx` y «Mis rutas» en `Rutas.tsx`; pruebas en `frontend/tests/area-rutas.test.tsx`
- [ ] T028 [US5] Crear `frontend/src/components/admin/area/Rutas.tsx`, `FichaRuta.tsx` y `lib/rutas.ts`, registrar la sección en `secciones.ts`, `AreaAdmin.tsx` y `Admin.tsx`, el selector en `FichaQuedada.tsx` del panel y las acciones en `lib/formato.ts`; pruebas en `frontend/tests/area-rutas.test.tsx`; actualizar las listas de secciones de `verificar-area-cuentas.mjs`, `verificar-panel.mjs` y las pruebas que las comprueban
- [ ] T029 [US5] Seguimiento y commit de US5

---

## Phase 9: Polish & Cross-Cutting

- [X] T030 Corregir el orden del directorio de ventajas en `backend/app/services/ventajas.py` (R9), con su prueba en la suya de la 018 y commit `fix(018)`
- [X] T031 Pruebas en `backend/tests/test_rutas_privacidad.py`: baja del autor (R16, FR-035), y nada privado en registros ni errores (FR-032); medir SC-007 con 500 rutas y 500 quedadas en una base temporal
- [ ] T032 Escribir `frontend/scripts/verificar-area-rutas.mjs` con los dieciséis puntos de `quickstart.md` y ejecutarlo: 0 fallos, axe 0, sin desbordamiento, los estados de FR-036 y datos y disco como estaban; medir SC-001 y SC-002 en el recorrido
- [ ] T033 Regresión: `verificar-rutas`, `verificar-accesibilidad`, `verificar-panel-aa`, `verificar-panel`, `verificar-logo`, `verificar-subida` y los `verificar-area-*.mjs` anteriores; capturas de antes y después (FR-034, FR-036, SC-010)
- [ ] T034 [P] Documentación: `docs/operacion.md`, `docs/desarrollo.md`, `docs/arquitectura.md` y el mapa de pantallas
- [ ] T035 Revisión del código de la rama y corrección de los hallazgos, cada uno con su prueba
- [ ] T036 `converge`: contrastar el código con `spec.md`, `plan.md` y `tasks.md`
- [ ] T037 Suite completa: pytest, ruff, typecheck, vitest y build, con sus resultados en el seguimiento
- [ ] T038 Cierre: retirar `verificacion021` y sus sesiones, comprobar que la base y el disco locales quedan como estaban (con la migración `0019`), seguimiento final y merge `--no-ff` a `main`, sin push

---

## Dependencies & Execution Order

- **Foundational (T005–T008)** bloquea todo; T007 no depende de T005 ni T006.
- **US1** → **US6** (mismo formulario) → **US2** → **US3** (hace falta qué elegir) → **US4**. **US5** necesita US1 y US2.
- **Polish** al final. T038 cierra.

### En paralelo

T007 con T005 y T006. T034 no depende de T032 ni T033.

## Implementation Strategy

1. **MVP**: Foundational, US1, US6 y US2: se crea, se busca y se descarga con permiso.
2. **Reutilizable**: US3 y US4.
3. **Al día**: US5 y el panel.
4. **Cierre**: verificación, regresión, revisión, `converge` y merge.
