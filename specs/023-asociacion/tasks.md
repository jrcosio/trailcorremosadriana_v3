---
description: "Tareas de implementación de la feature 023-asociacion"
---

# Tasks: Boletín, documentos y transparencia de la asociación

**Input**: documentos de diseño de `specs/023-asociacion/`: `plan.md`, `research.md` (R1–R16), `data-model.md`, `contracts/`
y `quickstart.md`.

**Tests**: incluidos (constitución V): pytest contra PostgreSQL real, vitest y Playwright con axe.

**Convenciones**: las de `specs/022-articulos-exclusivos/tasks.md`:

- las pruebas de cada historia se escriben con ella, en el archivo que se indica;
- cada bloque de historias termina con su **seguimiento** (`docs/socios/ROADMAP.md`, `docs/ROADMAP.md` y
  `docs/ESTADO_PROYECTO.md`) y un commit `feat(023): … (USn)`;
- las cuentas, publicaciones, importes y archivos de las pruebas son ficticios, se señalan como tales y se retiran.

## Format: `[ID] [P?] [Story] Description`

**[P]**: se puede hacer en paralelo. **[Story]**: historia de la spec (US1…US8).

---

## Phase 1: Setup

- [X] T001 Rama `023-asociacion` desde `main` limpio (`ec30410`) y `.specify/feature.json` apuntando a `specs/023-asociacion`
- [X] T002 Línea base sin cambios (cierre de la 022): pytest **2943**, vitest **1883**, ruff 320 archivos, typecheck y build correctos
- [X] T003 Referencias previas en `frontend/capturas/`: `antes-023` (44, sin desbordamiento), `antes-023-area` (116), `logo-antes-023.json` y `panel-antes-023.json`; axe del panel 0 en 138 vistas
- [X] T004 Cuenta temporal del panel `verificacion023`, con la contraseña solo en el *scratchpad*

---

## Phase 2: Foundational (bloqueante)

**⚠️ CRITICAL**: ninguna historia empieza antes de terminar esta fase.

- [X] T005 Crear `backend/app/models/publicaciones.py` (`Publicacion` y `PartidaEjercicio`) y registrarlos en `backend/app/models/__init__.py`, con las columnas, CHECK, claves e índices de `data-model.md`: `publicaciones.tipo`, `publicaciones.categoria`, `publicaciones.ejercicio`, `publicaciones.titulo`, `publicaciones.fecha`, `publicaciones.extracto`, `publicaciones.cuerpo`, `publicaciones.foto_id`, `publicaciones.foto_alt`, `publicaciones.adjunto_id`, `publicaciones.audiencia`, `publicaciones.estado`, `publicaciones.publicada_en`, `publicaciones.retirada_en`, `publicaciones.motivo_retirada`, `publicaciones.autor_id`, `publicaciones.version`, `partidas_ejercicio.publicacion_id`, `partidas_ejercicio.concepto`, `partidas_ejercicio.importe_centimos` y `partidas_ejercicio.orden`
- [X] T006 Escribir `backend/alembic/versions/0021_asociacion.py` sobre `0020_articulos`, sin filas nuevas (FR-036) y con el `downgrade` de `data-model.md`, y `backend/tests/test_asociacion_migracion.py`: subir y bajar sobre una base poblada sin cambiar nada de lo existente, y cada restricción; actualizar §3 y §6 de `docs/socios/BASE_COMUN.md` en el mismo commit
- [X] T007 [P] Crear `backend/app/services/fotos.py` (R3; FR-009, SC-006), declarar Pillow en `backend/pyproject.toml` y `backend/uv.lock`, y probarlo en `backend/tests/test_fotos.py`: ubicación, comentario, perfil y miniatura fuera; las ocho orientaciones; reducción y foto pequeña sin ampliar; transparencia, escala de grises, CMYK y animación; dañada, cortada, de 0 bytes y de más de 50 megapíxeles
- [X] T008 Ampliar `backend/app/services/archivos_privados.py` con los usos `publicacion` y `foto`, y `adjuntar` con el tipo de contenido que espera (R2), y `backend/app/api/area_archivos.py` (`?para=`, permiso y nombre por defecto de la descarga); el corredor que organiza no puede subirlos. Pruebas en `backend/tests/test_archivos_privados.py`: un PDF y una foto valen solo para lo suyo, lo demás responde como antes

**Checkpoint**: esquema, fotos y almacenamiento listos; las pruebas anteriores siguen en verde.

---

## Phase 3: User Stories 1, 2, 6 y 8 - Preparar, publicar, retirar y corregir (P1–P3), servidor

**Goal**: la administración gestiona publicaciones de los tres tipos por la API. Van juntas porque comparten el servicio.

**Independent Test**: crear, publicar, corregir, retirar y borrar por la API, y ver la auditoría.

- [X] T009 [US1] Crear `backend/app/schemas/area_asociacion.py` con los límites de «Validación de la entrada» de `data-model.md` para `publicaciones.*` y `partidas_ejercicio.*`, y `crear`, `editar` y `ficha_panel` en `backend/app/services/publicaciones.py` (R2, R9, R11, R12; FR-004 a FR-007, FR-009 a FR-011, FR-028, FR-031); `backend/app/api/admin_area_publicaciones.py` con listado (FR-032), alta, ficha, edición y vista previa (R13, FR-013); registrar rutas y etiquetas en `backend/app/main.py`
- [X] T010 [US2] Añadir `lo_que_falta`, `publicar`, `retirar` y `borrar` al servicio y a la API (R5 a R8; FR-012, FR-014 a FR-020, FR-029, FR-033)
- [X] T011 [US1] Pruebas en `backend/tests/test_asociacion_edicion.py`: alta de cada tipo con lo mínimo y con todo, cada límite con su etiqueta, campos que no son de su tipo, archivos propios, ajenos, usados y del otro uso, foto sin descripción, conceptos repetidos y desordenados, edición por campos, nulos explícitos, sin cambios, versión anticuada, dos a la vez y auditoría sin valores; y en `backend/tests/test_asociacion_panel.py`: filtros que suman, búsqueda, orden, páginas y vista previa en cada estado
- [X] T012 [US2] Pruebas en `backend/tests/test_asociacion_publicacion.py`: lo que falta de cada tipo, publicar, retirar con motivo, volver a publicar, editar una publicada que quedaría incompleta, ampliar la audiencia con y sin confirmación al publicar y al editar, dos resúmenes del mismo ejercicio en serie y a la vez, cambiar su ejercicio, borrar en cada estado y con el almacenamiento caído

---

## Phase 4: User Stories 3, 4, 5 y 7 - Consultar (P1–P2), servidor

**Goal**: cada persona recibe lo suyo y nada más.

**Independent Test**: la tabla de SC-003.

- [X] T013 [US3] Añadir `visible_sql`, `seccion`, `listar`, `ficha` y `puede_descargar` al servicio (R1, R10, R11; FR-001 a FR-003, FR-022 a FR-025, FR-027) y crear `backend/app/api/area_asociacion.py`; registrar el permiso en `backend/app/api/area_archivos.py` (FR-030); actualizar §7 de `docs/socios/BASE_COMUN.md`
- [X] T014 [US7] Pruebas en `backend/tests/test_asociacion_privacidad.py`: la tabla completa de SC-003 para sección, ejercicios, detalle, foto y PDF; SC-004 y cuota caducada entre dos peticiones; SC-009; `/media` (404); `/api/content` idéntico (SC-008); PDF idéntico y cabeceras; sin autor ni estado en la salida; archivo sustituido; sesión, verificación, CSRF y Origin, sesiones que no se cruzan y área apagada (FR-034); y nada privado en registros ni errores (FR-035)
- [X] T015 [US5] Pruebas en `backend/tests/test_asociacion_seccion.py`: ejercicios ofrecidos y el de por defecto, el que no existe, cambio de año en Europe/Madrid, orden, páginas, documentos sin ejercicio, resumen con sus conceptos y su total al céntimo (SC-005), borrador de resumen y medida de SC-007 con 500 publicaciones
- [X] T016 Seguimiento y commits `feat(023)` del servidor

**Checkpoint**: la API completa, con todas sus pruebas.

---

## Phase 5: User Stories 1, 2, 6 y 8 - Panel

**Goal**: la administración lo hace todo desde el navegador.

**Independent Test**: recorrido del quickstart, puntos 2 a 5, 9 y 11 a 13.

- [ ] T017 [US1] Crear `frontend/src/area/lib/asociacion.ts` (tipos, textos, fechas y porcentajes) y `frontend/src/area/componentes/VistaPublicacion.tsx` y `Reparto.tsx` (R13, R14; FR-026, FR-027), con sus estilos en `frontend/src/styles/area.css`; pruebas en `frontend/tests/area-asociacion.test.tsx`: tramos del anillo, agrupación, uno, cero y treinta conceptos, porcentajes, texto con marcas y lo que falta en cada tipo
- [ ] T018 [US1] Crear `frontend/src/components/admin/area/lib/publicaciones.ts`, `Publicaciones.tsx`, `FormularioPublicacion.tsx` y `Partidas.tsx` (FR-008, FR-009, FR-028, FR-032), y registrar la sección en `secciones.ts`, `AreaAdmin.tsx` y `Admin.tsx`; pruebas en `frontend/tests/admin-publicaciones.test.tsx`: importes en español a céntimos y vuelta, validación por campo, filas que se añaden, mueven y quitan, y la lista con sus filtros
- [ ] T019 [US2] Crear `frontend/src/components/admin/area/FichaPublicacion.tsx`: estado, vista previa, publicar, retirar con motivo, volver a publicar y borrar (FR-013 a FR-019, FR-033), y los nombres de las acciones en `lib/formato.ts`; pruebas en `frontend/tests/admin-publicaciones.test.tsx`: cada diálogo, la confirmación de audiencia, el conflicto y lo que falta; actualizar las listas de secciones de los verificadores y las pruebas que las comprueban

---

## Phase 6: User Stories 3, 4, 5 y 7 - Área

**Goal**: el socio consulta y descarga.

**Independent Test**: recorrido del quickstart, puntos 1, 5 a 7, 10 y 11.

- [ ] T020 [US3] Crear `frontend/src/area/pantallas/Asociacion.tsx` y `FichaPublicacion.tsx` y `frontend/src/area/componentes/BotonArchivo.tsx` (FR-021 a FR-027, FR-037); registrar las direcciones en `frontend/src/area/Area.tsx`, el destino en `lib/textos.ts` y las rutas en `infra/caddy/Caddyfile` y `frontend/scripts/verificar-rutas.mjs`
- [ ] T021 [US4] Pruebas en `frontend/tests/area-asociacion.test.tsx`: sección con todo, vacía, de socio y de quien no lo es, sin resumen, cambio de ejercicio, «Ver más», los cinco estados, detalle de cada tipo y que no existe; ampliar `frontend/tests/ortografia.test.tsx`
- [ ] T022 Seguimiento y commits `feat(023)` de la interfaz

---

## Phase 7: Polish & Cross-Cutting

- [ ] T023 Escribir `frontend/scripts/verificar-area-asociacion.mjs` con los quince puntos de `quickstart.md` y ejecutarlo: 0 fallos, axe 0, sin desbordamiento, los estados de FR-037 y datos y disco como estaban; medir SC-001 y SC-002 en el recorrido
- [ ] T024 Regresión: `verificar-rutas`, `verificar-accesibilidad`, `verificar-panel-aa`, `verificar-panel`, `verificar-logo`, `verificar-subida` y los `verificar-area-*.mjs` anteriores; capturas de antes y después (FR-035, FR-037, SC-010)
- [ ] T025 [P] Documentación: `docs/operacion.md`, `docs/desarrollo.md`, `docs/arquitectura.md` y `docs/referencia/03_MAPA_PANTALLAS.md`
- [ ] T026 Revisión del código de la rama y corrección de los hallazgos, cada uno con su prueba
- [ ] T027 `converge`: contrastar el código con `spec.md`, `plan.md` y `tasks.md`
- [ ] T028 Suite completa: pytest, ruff, typecheck, vitest y build, con sus resultados en el seguimiento
- [ ] T029 Cierre: retirar `verificacion023` y sus sesiones, comprobar que la base y el disco locales quedan como estaban (con la migración `0021`), seguimiento final y merge `--no-ff` a `main`, sin push

---

## Dependencies & Execution Order

- **Foundational (T005–T008)** bloquea todo; T007 no depende de T005 ni T006.
- **Servidor** (Phase 3 → Phase 4) antes de la interfaz: las dos partes comparten el contrato.
- **Panel** antes que **Área**: hace falta poder publicar para verlo; `VistaPublicacion` y `Reparto` (T017) sirven a las dos.
- **Polish** al final. T029 cierra.

### En paralelo

T007 con T005 y T006. T025 no depende de T023 ni T024.

## Implementation Strategy

1. **MVP**: Foundational, el servidor y, en la interfaz, US1, US2 y US3: preparar, publicar, descargar y retirar un acta.
2. **Contenido**: US4, el boletín con su foto.
3. **Transparencia**: US5 y US6.
4. **Cierre**: verificación, regresión, revisión, `converge` y merge.
