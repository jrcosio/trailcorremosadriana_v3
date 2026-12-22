---
description: "Tareas de implementación de la feature 020-quedadas"
---

# Tasks: Quedadas: entrenamientos, inscripción y archivos privados

**Input**: documentos de diseño de `specs/020-quedadas/`: `plan.md`, `research.md` (R1–R21), `data-model.md`,
`contracts/` y `quickstart.md`.

**Tests**: incluidos (constitución V): pytest contra PostgreSQL real, vitest y Playwright con axe.

**Convenciones**: las de `specs/019-pasaporte/tasks.md`:

- las pruebas de cada historia se escriben con ella, en el archivo que se indica;
- cada historia termina con su **seguimiento** (`docs/socios/ROADMAP.md`, `docs/ROADMAP.md` y
  `docs/ESTADO_PROYECTO.md`) y un commit `feat(020): … (USn)`; las que comparten archivos pueden ir juntas;
- las cuentas, quedadas y tracks de las pruebas son ficticios, se señalan como tales y se retiran.

## Format: `[ID] [P?] [Story] Description`

**[P]**: se puede hacer en paralelo. **[Story]**: historia de la spec (US1…US10).

---

## Phase 1: Setup (hecha)

- [X] T001 Rama `020-quedadas` desde `main` limpio (`58f8464`) y `.specify/feature.json` apuntando a `specs/020-quedadas`
- [X] T002 Línea base sin cambios (cierre de la 019): pytest **2267**, vitest **1214**, ruff 263 archivos, typecheck y build correctos
- [X] T003 Referencias previas en `frontend/capturas/`: `antes-020`, `logo-antes-020.json`, `panel-antes-020.json` y `antes-020-area`; axe del panel 0 en 114 vistas
- [X] T004 Cuenta temporal del panel `verificacion020`, con la contraseña solo en el *scratchpad*

---

## Phase 2: Foundational (bloqueante)

**⚠️ CRITICAL**: ninguna historia empieza antes de terminar esta fase.

- [X] T005 Crear `backend/app/models/archivos_privados.py` (`ArchivoPrivado`) y `backend/app/models/quedadas.py` (`DesignacionOrganizador`, `Quedada`, `InscripcionQuedada`) y registrarlos en `backend/app/models/__init__.py`, con las columnas, CHECK, claves e índices de `data-model.md`: `archivos_privados.clave`, `.tipo`, `.tamano`, `.nombre_original`, `.recurso_tipo`, `.recurso_id`, `.subido_por_cuenta`/`.subido_por_admin`; `designaciones_organizador.cuenta_id`, `.revocada_en`/`.motivo`; `quedadas.organizador_id`, `.version`, `.responsable`, `.titulo`, `.punto_encuentro`, `.recorrido`, `.ritmo`, `.limite_inscripcion`, `.distancia_km`, `.desnivel_m`, `.dificultad`, `.aforo`, `.gpx_id`, `.audiencia`, `.estado`, `.motivo_cancelacion`, `.cancelada_en`; `inscripciones_quedada.estado`, `.cancelada_en`
- [X] T006 Escribir `backend/alembic/versions/0018_quedadas.py` sobre `0017_pasaporte`, sin filas nuevas (FR-051) y con `downgrade` completo, y `backend/tests/test_quedadas_migracion.py`: subir y bajar sobre una base poblada sin cambiar nada de lo existente, y cada restricción de `data-model.md`; actualizar §6 de `docs/socios/BASE_COMUN.md` en el mismo commit
- [X] T007 Admitir el prefijo `privado/` en `backend/app/storage/local.py` (R1) y crear `backend/app/services/archivos_privados.py` con `subir`, `obtener`, `adjuntar`, `soltar`, `borrar`, `huerfanos` y `borrar_huerfanos` (R2, R3); pruebas en `backend/tests/test_archivos_privados.py` con almacenamiento local y S3 simulado: claves, contenido no GPX, adjuntar uno ajeno o ya adjunto (FR-043), borrado del objeto antes que la fila y fallo del almacenamiento
- [X] T008 Extraer `leer_subida` en `backend/app/api/archivos.py` sin cambiar `POST /api/upload` (R13): `backend/tests/test_subida.py` pasa sin tocarse

**Checkpoint**: esquema y almacenamiento listos; las pruebas anteriores siguen en verde.

---

## Phase 3: User Story 1 - Designar organizadores (P1) 🎯 MVP

**Goal**: la asociación decide quién convoca.

**Independent Test**: designar a una cuenta que no es socia, comprobar que consta y revocarla.

- [X] T009 [US1] Crear `backend/app/services/designaciones.py` con `designar`, `revocar`, `vigente`, `vigente_sql` y `listar` (R5, R20; FR-001 a FR-005), `requiere_organizador` y su variante de escritura en `backend/app/api/deps_area.py`, y `organizador` en `GET /api/area/yo` (`backend/app/api/area_cuenta.py`, `backend/app/schemas/area_cuenta.py`)
- [X] T010 [US1] Crear `backend/app/schemas/area_quedadas.py` y `backend/app/api/admin_area_quedadas.py` con las tres rutas de organizadores de `contracts/quedadas.openapi.yaml`, y registrar router y etiquetas en `backend/app/main.py`
- [X] T011 [US1] Pruebas en `backend/tests/test_organizadores.py`: designar a socia y no socia, repetida, sin verificar, suspendida, de baja, invitada e inexistente; revocar sin motivo, dos veces y a la vez; historial, volver a designar, efecto en la siguiente petición, cuenta suspendida (R5), auditoría, ningún correo, permisos y listado con sus páginas
- [X] T012 [US1] Crear `frontend/src/components/admin/area/Organizadores.tsx` y `lib/quedadas.ts` del panel: listado de vigentes y revocadas, búsqueda de la cuenta y confirmaciones; registrar la sección en `secciones.ts` y `AreaAdmin.tsx`; pruebas en `frontend/tests/area-quedadas.test.tsx`
- [X] T013 [US1] Seguimiento y commit de US1

---

## Phase 4: User Story 2 - Crear una quedada desde el móvil (P1)

**Goal**: un organizador publica una quedada completa desde el móvil.

**Independent Test**: crearla a 360 px con todos los campos y un GPX.

- [X] T014 [US2] Escribir en `backend/app/services/quedadas.py` `crear` y la validación entre campos (FR-019 a FR-023, R10), con su auditoría (FR-038, R20), con `adjuntar` en la misma transacción, y las entradas en `backend/app/schemas/area_quedadas.py` con los límites de la tabla «Validación de la entrada» de `data-model.md` para `quedadas.titulo`, `.descripcion`, `.punto_encuentro`, `.responsable`, `.recorrido`, `.ritmo`, `.recomendaciones`, `.distancia_km`, `.desnivel_m`, `.dificultad`, `.aforo` y `.audiencia`
- [X] T015 [US2] Crear `backend/app/api/area_quedadas.py` con `POST /quedadas` y `backend/app/api/area_archivos.py` con las dos subidas (FR-041, FR-045); registrar routers y etiquetas en `backend/app/main.py`; ampliar `@subida` en `infra/caddy/Caddyfile`; añadir el límite `area:archivo` a §5 de `docs/socios/BASE_COMUN.md`
- [X] T016 [US2] Pruebas en `backend/tests/test_quedadas_edicion.py`: alta con todo y con lo mínimo, cada límite de cada campo con su etiqueta, fechas pasadas, con zona, en los cambios de hora y con el límite posterior a la salida, audiencia por defecto, track propio, ajeno, ya usado e inexistente, sin designación (403) y auditoría; y en `backend/tests/test_archivos_privados.py`, la subida por la API: tipos, tamaño, vacío, límite por hora y permisos
- [X] T017 [US2] Crear `frontend/src/area/lib/quedadas.ts` y `frontend/src/area/componentes/FormularioQuedada.tsx` (R18) y `frontend/src/area/pantallas/EditorQuedada.tsx`, registrar las rutas con identificador en `frontend/src/area/Area.tsx` (R17) y en `infra/caddy/Caddyfile`, con estilos en `frontend/src/styles/area.css`; pruebas en `frontend/tests/area-quedadas.test.tsx`: valores iniciales, validación, cuerpo enviado, errores por campo sin perder lo escrito, avisos de audiencia, de quién verá al responsable y del track (FR-021, FR-023, FR-028, FR-045), y sin designación
- [X] T018 [US2] Seguimiento y commit de US2

---

## Phase 5: User Story 3 - Consultar la agenda y la ficha (P1)

**Goal**: el socio ve qué salidas hay y sus datos.

**Independent Test**: con pasadas, próximas y canceladas, comprobar listas, orden y ficha.

- [X] T019 [US3] Añadir a `backend/app/services/quedadas.py` `quien`, `visible_sql`, `situacion`, `agenda` y `ficha` (R4, R8, R19) y `GET /quedadas` y `/quedadas/{id}` a `backend/app/api/area_quedadas.py`
- [X] T020 [US3] Pruebas en `backend/tests/test_quedadas_agenda.py`: orden y separación en el instante de la salida, páginas, canceladas en su lista, audiencias por persona (cuenta, socio, antiguo socio con y sin plaza, suspendido, organizador socio y no socio, revocado), 404 para lo que no ve, campos de la ficha y qué falta a quien la ve por su plaza (FR-006 a FR-011)
- [X] T021 [US3] Crear `frontend/src/area/pantallas/Quedadas.tsx` y `FichaQuedada.tsx`, enlazar el destino en `frontend/src/area/lib/textos.ts` (FR-053); pruebas en `frontend/tests/area-quedadas.test.tsx` (listas, vacío, quien no es socio, cada dato, sin aforo, los cinco estados) y ampliar `frontend/tests/ortografia.test.tsx` y `frontend/scripts/verificar-rutas.mjs`
- [X] T022 [US3] Seguimiento y commit de US3

---

## Phase 6: User Story 4 - Apuntarse y cancelar la plaza (P1)

**Goal**: una plaza con un toque, y un recuento de fiar.

**Independent Test**: dos altas a la vez para la última plaza; cancelar y reocupar.

- [X] T023 [US4] Escribir `apuntar` y `dejar` en `backend/app/services/quedadas.py` (R6, R7; FR-012 a FR-017) y `PUT` y `DELETE /quedadas/{id}/yo` con el límite `area:plaza` (FR-018); actualizar §5 y el orden de bloqueo de §6 de `docs/socios/BASE_COMUN.md`
- [X] T024 [US4] Pruebas en `backend/tests/test_quedadas_plazas.py`: alta, repetida, tras cancelar, límite exacto y un instante antes, sin límite propio, completa, cancelada, realizada, no socio (403), antiguo socio que cancela y no vuelve, repetir tras caducar, cancelar tras el plazo y tras la salida, recuento de la respuesta y límite por hora; y en `backend/tests/test_quedadas_concurrencia.py`: la última plaza con dos conexiones, 20 altas para 5 plazas (SC-003), la misma cuenta dos veces a la vez y la hora tomada con el bloqueo
- [X] T025 [US4] Añadir la plaza a `frontend/src/area/pantallas/FichaQuedada.tsx`: «Me apunto», confirmación de «Cancelar mi plaza», recuento y anuncio del resultado; pruebas en `frontend/tests/area-quedadas.test.tsx`
- [X] T026 [US4] Seguimiento y commit de US4

---

## Phase 7: User Story 5 - Descargar el track con permiso (P1)

**Goal**: el track llega a quien puede y a nadie más.

**Independent Test**: descargarlo como socio y repetir la dirección sin permiso y por `/media`.

- [X] T027 [US5] Escribir `puede_descargar` en `backend/app/services/quedadas.py` y `GET` y `HEAD` de los dos ámbitos en `backend/app/api/area_archivos.py` (R2, R14; FR-042, FR-044)
- [X] T028 [US5] Pruebas en `backend/tests/test_archivos_privados.py`: contenido idéntico y cabeceras, la tabla de SC-004 completa, track suelto, quedada cancelada, cuota caducada entre dos descargas, `HEAD` igual que `GET`, objeto perdido (404), `/media` con la clave y sus variantes codificadas (404) en local y S3, y `limpiar-archivos` sin tocar los privados (FR-040, FR-046)
- [ ] T029 [US5] Añadir la orden `limpiar-privados` a `backend/app/cli.py` (R3) con sus pruebas en `backend/tests/test_archivos_privados.py`, también con un archivo adjuntado a la vez; hacer que `infra/scripts/backup.sh` cuente y `infra/scripts/verificar-copia.sh` borre y compare también los privados (FR-047), y ensayar la restauración en un clon aparte (SC-007)
- [X] T030 [US5] Añadir «Descargar GPX» a `frontend/src/area/pantallas/FichaQuedada.tsx`; pruebas en `frontend/tests/area-quedadas.test.tsx`
- [X] T031 [US5] Seguimiento y commit de US5; actualizar §7 y §11 de `docs/socios/BASE_COMUN.md`

---

## Phase 8: User Story 6 - Listado operativo y cancelación (P2)

**Goal**: el organizador sabe quién viene y puede cancelar avisando.

**Independent Test**: ver el listado de la propia y cancelarla con motivo.

- [X] T032 [US6] Escribir `participantes` y `cancelar` en `backend/app/services/quedadas.py` (R7, R12; FR-030, FR-032 a FR-034, FR-038), la plantilla `quedada_cancelada` en `backend/app/correo/plantillas.py` con su ejemplo en `ejemplos.py`, y `POST /cancelar` y `GET /participantes`
- [X] T033 [US6] Pruebas en `backend/tests/test_quedadas_cancelacion.py`: sin motivo, con versión anticuada, dos veces, a la vez que un alta y que una baja de plaza (sin interbloqueo), un correo por plaza confirmada (SC-006) y ninguno si falla, listado conservado, ajena (404), pasada (409), y el listado operativo con sus campos y sin los prohibidos
- [X] T034 [US6] Crear `frontend/src/area/componentes/InscritosQuedada.tsx` con el listado operativo y añadir la cancelación con motivo a `FichaQuedada.tsx`; pruebas en `frontend/tests/area-quedadas.test.tsx` y en las de plantillas de `backend/tests/test_avisos_plantillas.py`
- [X] T035 [US6] Seguimiento y commit de US6

---

## Phase 9: User Story 7 - Ver quién va, respetando el consentimiento (P2)

**Goal**: el recuento es de todos; los nombres, de quien quiere.

**Independent Test**: comparar recuento y nombres con y sin consentimiento.

- [X] T036 [US7] Escribir `inscritos` en `backend/app/services/quedadas.py` (R11, FR-029) y `GET /quedadas/{id}/inscritos`; pruebas en `backend/tests/test_quedadas_privacidad.py`: abreviatura, orden, sin consentimiento, retirarlo, suspendida y de baja, páginas, 404 a quien solo tiene plaza, y ningún dato prohibido en ninguna respuesta del corredor (FR-031, SC-005)
- [X] T037 [US7] Añadir los nombres y «N personas más» a `frontend/src/area/componentes/InscritosQuedada.tsx`; pruebas en `frontend/tests/area-quedadas.test.tsx`
- [X] T038 [US7] Seguimiento y commit de US7

---

## Phase 10: User Story 8 - Entender por qué no puedo apuntarme (P2)

**Goal**: cada caso tiene su explicación.

**Independent Test**: leer la ficha de una completa, cerrada, cancelada y pasada.

- [X] T039 [US8] Textos de cada `motivo_no` en `frontend/src/area/lib/quedadas.ts` y su presentación en `FichaQuedada.tsx` y `Quedadas.tsx`, con la recarga de la situación tras un 409 (FR-011, US8.5); pruebas en `frontend/tests/area-quedadas.test.tsx` y de la prioridad de `situacion` (R8) en `backend/tests/test_quedadas_agenda.py`
- [X] T040 [US8] Seguimiento y commit de US8

---

## Phase 11: User Story 9 - Editar una quedada (P2)

**Goal**: corregir sin romper plazas.

**Independent Test**: editar cada dato e intentar dejar el aforo por debajo.

- [X] T041 [US9] Escribir `editar` en `backend/app/services/quedadas.py` (R3, R7, R9; FR-024 a FR-027, FR-038) y `PATCH /quedadas/{id}`; pruebas en `backend/tests/test_quedadas_edicion.py`: cada campo, inscritos conservados, aforo por debajo, igual y quitado, versión anticuada, pasada y cancelada, límite ya vencido que no se toca, adelantar la salida, track conservado, sustituido, quitado y con el almacenamiento caído, ajena (404), revocado (404), sin correos y auditoría; y en `backend/tests/test_quedadas_concurrencia.py`, aforo y alta a la vez
- [X] T042 [US9] Modo de edición en `frontend/src/area/pantallas/EditorQuedada.tsx`, con el aviso de FR-024; pruebas en `frontend/tests/area-quedadas.test.tsx`
- [X] T043 [US9] Seguimiento y commit de US9

---

## Phase 12: User Story 10 - Gestionar las quedadas desde el panel (P3)

**Goal**: la administración llega donde no llega el organizador.

**Independent Test**: editar y cancelar la de un revocado, y liberar una plaza.

- [X] T044 [US10] Escribir `listar_panel`, `liberar` y `resumen` en `backend/app/services/quedadas.py` (R16; FR-035 a FR-037, FR-039) y sus rutas en `backend/app/api/admin_area_quedadas.py` y `admin_area_socios.py`; pruebas en `backend/tests/test_quedadas_panel.py`: filtros que suman, búsqueda, las reglas del organizador, `sin_organizador`, liberar con su auditoría y sus rechazos, permisos cruzados y resumen con los mismos totales (SC-010)
- [X] T045 [US10] Crear `frontend/src/components/admin/area/Quedadas.tsx` y `FichaQuedada.tsx` con el formulario compartido, participantes, cancelación y liberación, y el bloque del resumen en `Resumen.tsx`; pruebas en `frontend/tests/area-quedadas.test.tsx`; actualizar las listas de secciones de `verificar-area-cuentas.mjs` y `verificar-panel.mjs`
- [X] T046 [US10] Seguimiento y commit de US10

---

## Phase 13: Polish & Cross-Cutting

- [X] T047 Escribir `por_baja` en `backend/app/services/quedadas.py` y llamarla desde `backend/app/services/cuentas.py` (R15, FR-050), con el texto en `frontend/src/area/pantallas/Perfil.tsx`; pruebas en `backend/tests/test_quedadas_privacidad.py`: plazas próximas y pasadas, designación, responsable, listado sin nombre, y baja a la vez que un alta y que una cancelación
- [X] T048 Pruebas en `backend/tests/test_quedadas_privacidad.py`: `/api/content`, `?admin=1` y las demás respuestas públicas idénticas con y sin quedadas (FR-049, SC-008), cada ruta sin sesión, sin verificar, con la sesión equivocada, sin CSRF u Origin y con el área apagada (FR-048), y nada privado en registros ni errores
- [ ] T049 Medir SC-009 con 500 quedadas y 10.000 inscripciones en una base temporal
- [X] T050 Escribir `frontend/scripts/verificar-area-quedadas.mjs` con los dieciséis puntos de `quickstart.md` y ejecutarlo: 0 fallos, axe 0, sin desbordamiento, los estados de FR-052 y datos y disco como estaban; medir SC-001 y SC-002 en el recorrido
- [ ] T051 Regresión: `verificar-rutas`, `verificar-accesibilidad`, `verificar-panel-aa`, `verificar-panel`, `verificar-logo`, `verificar-subida` y los `verificar-area-*.mjs` anteriores; capturas de antes y después (FR-053, SC-011)
- [ ] T052 [P] Documentación: `docs/operacion.md`, `docs/desarrollo.md`, `docs/arquitectura.md` y el mapa de pantallas
- [ ] T053 Suite completa: pytest, ruff, typecheck, vitest y build, con sus resultados en el seguimiento
- [ ] T054 Revisión del código de la rama y corrección de los hallazgos, cada uno con su prueba
- [ ] T055 `converge`: contrastar el código con `spec.md`, `plan.md` y `tasks.md`
- [ ] T056 Cierre: retirar `verificacion020` y sus sesiones, comprobar que la base y el disco locales quedan como estaban (con la migración `0018`), seguimiento final y merge `--no-ff` a `main`, sin push

---

## Dependencies & Execution Order

- **Foundational (T005–T008)** bloquea todo.
- **US1** → **US2** (hace falta quien cree) → **US3** → **US4** y **US5** (hace falta qué ver).
- **US6**, **US7** y **US8** necesitan US4. **US9** necesita US2 y US4. **US10** reutiliza US6 y US9.
- **Polish** al final; T047 necesita US4 y US6. T056 cierra.

### En paralelo

US5 y US4 no comparten servicio de escritura. T029 (copias) no depende de ninguna pantalla. T052 no depende de T050
ni T051.

## Implementation Strategy

1. **MVP**: Foundational y US1 a US5: se designa, se publica, se ve, se apunta y se descarga con permiso.
2. **Operable**: US6 a US9.
3. **Red de seguridad**: US10 y la baja.
4. **Cierre**: verificación, regresión, revisión, `converge` y merge.
