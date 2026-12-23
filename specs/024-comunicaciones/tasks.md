---
description: "Tareas de implementación de la feature 024-comunicaciones"
---

# Tasks: Envíos masivos de correo desde el panel

**Input**: documentos de diseño de `specs/024-comunicaciones/`: `plan.md`, `research.md` (R1–R18), `data-model.md`,
`contracts/` y `quickstart.md`.

**Tests**: incluidos (constitución V): pytest contra PostgreSQL real, vitest y Playwright con axe y Mailpit.

**Convenciones**: las de `specs/023-asociacion/tasks.md`:

- las pruebas de cada historia se escriben con ella, en el archivo que se indica;
- cada bloque de historias termina con su **seguimiento** (`docs/socios/ROADMAP.md`, `docs/ROADMAP.md` y
  `docs/ESTADO_PROYECTO.md`) y un commit `feat(024): … (USn)`;
- las cuentas y los envíos de las pruebas son ficticios, en `example.test`, y se retiran. Todo correo va a Mailpit.

## Format: `[ID] [P?] [Story] Description`

**[P]**: se puede hacer en paralelo. **[Story]**: historia de la spec (US1…US10).

---

## Phase 1: Setup

- [X] T001 Rama `024-comunicaciones` desde `main` limpio (`63c5200`) y `.specify/feature.json` apuntando a `specs/024-comunicaciones`
- [X] T002 Línea base sin cambios (cierre de la 023): pytest **3153**, vitest **2006**, ruff 335 archivos, typecheck y build correctos
- [X] T003 Referencias previas en `frontend/capturas/`: `antes-024` (44, sin desbordamiento), `antes-024-area` (128), `logo-antes-024.json` y `panel-antes-024.json`; axe del panel 0 en 144 vistas
- [X] T004 Cuenta temporal del panel `verificacion024`, con la contraseña solo en el *scratchpad*

---

## Phase 2: Foundational (bloqueante)

**⚠️ CRITICAL**: ninguna historia empieza antes de terminar esta fase.

- [X] T005 Crear `backend/app/models/envios.py` (`Envio`) y registrarlo en `backend/app/models/__init__.py`; ampliar `backend/app/models/correo.py` y `backend/app/models/avisos.py`; con las columnas, CHECK, claves e índices de `data-model.md`: `envios.asunto`, `envios.cuerpo`, `envios.categoria`, `envios.audiencia`, `envios.plan_id`, `envios.publicacion_id`, `envios.estado`, `envios.programado_para`, `envios.iniciado_en`, `envios.terminado_en`, `envios.aviso`, `envios.autor_id`, `envios.version`, `correos.envio_id`, `correos.motivo_omision`, `correos.intentado_en` y `ajustes_area.informacion_a_socios`
- [X] T006 Escribir `backend/alembic/versions/0022_envios.py` sobre `0021_asociacion`, sin filas nuevas (FR-039) y con el `downgrade` de `data-model.md`, y `backend/tests/test_envios_migracion.py`: subir y bajar sobre una base poblada sin cambiar nada de lo existente, cada restricción y los correos sin salir al bajar; actualizar §3 y §6 de `docs/socios/BASE_COMUN.md` en el mismo commit
- [X] T007 Crear `backend/app/services/audiencias.py` (R2; FR-007 a FR-009, FR-011, FR-012) y `backend/tests/test_envios_audiencias.py`: la tabla completa de SC-003 (cuenta × correo confirmado × casilla × membresía × modalidad × tipo × audiencia), el motivo de quien queda fuera y su orden, cuentas de baja fuera del recuento y SC-008 con 5.000 cuentas

**Checkpoint**: esquema y regla listos; las pruebas anteriores siguen en verde.

---

## Phase 3: User Story 4 - Baja sin sesión (P1), servidor

**Goal**: un enlace que deja de mandar novedades y nada más. Va primero: ningún correo puede salir sin él.

**Independent Test**: dar de baja una cuenta con su código, sin sesión, y repetirlo.

- [ ] T008 [US4] Crear `backend/app/services/baja.py` (R13, R16; FR-029 a FR-031) y `backend/app/api/area_baja.py` con las cuatro operaciones del contrato (R14; FR-028); ocultar el código en `backend/app/core/registros.py` (FR-037); registrar rutas y etiquetas en `backend/app/main.py`
- [ ] T009 [US4] Pruebas en `backend/tests/test_baja.py`: código válido, alterado, de otra cuenta, del carnet, vacío y de una cuenta inexistente o de baja; `GET` no cambia nada; `POST` con y sin formulario, repetido y a la vez; casilla, fecha, `version` y auditoría; perfil anticuado rechazado; sin Origin; dirección enmascarada; área apagada; nada en los registros

---

## Phase 4: User Stories 1, 2, 3, 8 y 10 - Redactar, elegir y programar (P1–P3), servidor

**Goal**: la administración lo prepara y lo confirma por la API. Van juntas porque comparten el servicio.

**Independent Test**: crear, editar, probar, programar, cancelar y duplicar por la API, y ver la auditoría.

- [ ] T010 [US1] Ampliar `backend/app/correo/plantillas.py` con `Parrafo` y la plantilla `envio` (R12; FR-003, FR-004, FR-028, FR-032), `ejemplos.py` con su ejemplo y `transporte.py` con las cabeceras y su política (R15); pruebas en `backend/tests/test_envios_plantilla.py`: párrafos, saltos, enlaces con puntuación y paréntesis, marcas HTML, pie de cada tipo, publicación, prueba, y el mensaje tal como viaja: `List-Unsubscribe` en una línea y los demás correos, idénticos (SC-009)
- [ ] T011 [US1] Crear `backend/app/schemas/area_envios.py` con los límites de «Validación de la entrada» de `data-model.md` para `envios.*`, y `crear`, `editar`, `borrar`, `duplicar`, `probar`, `listar`, `ficha`, `fallidos` y `lo_que_falta` en `backend/app/services/envios.py` (R11, R17; FR-001, FR-002, FR-005, FR-006, FR-017, FR-019, FR-032 a FR-035); `backend/app/api/admin_area_envios.py`; rutas y etiquetas en `backend/app/main.py`
- [ ] T012 [US3] Añadir `recuento`, `enviar`, `programar`, `a_borrador` y `cancelar` al servicio y a la API (R3, R7, R10; FR-012 a FR-014, FR-016 a FR-018, FR-020)
- [ ] T013 [US10] Añadir `informacion_a_socios` a `backend/app/services/ajustes_area.py` y `backend/app/schemas/area_avisos.py` (FR-010), y devolver a borrador los envíos que enlazan una publicación que se borra, en `backend/app/services/publicaciones.py`
- [ ] T014 [US1] Pruebas en `backend/tests/test_envios_edicion.py`: alta mínima y completa, cada límite con su etiqueta, combinaciones imposibles, publicación que no existe o no está publicada, edición por campos, versión anticuada, dos a la vez, estados que no se editan ni se borran, duplicar, prueba con su límite y sin su dirección en la auditoría; y en `backend/tests/test_envios_panel.py`: filtros que suman, orden, páginas, cifras, vista previa, fallidos sin dirección, sesión, CSRF, Origin y área apagada (FR-036), y SC-008 con 200 envíos
- [ ] T015 [US3] Pruebas en `backend/tests/test_envios_programar.py`: cada cosa que falta, recuento distinto, 0 y ausente, fecha pasada, de más de un año, sin zona y en los cambios de hora, `sale_en` a cada hora del día, volver a borrador, cancelar, y el ajuste apagado (US10)

---

## Phase 5: User Stories 5, 6, 7 y 9 - La salida (P1–P2), servidor

**Goal**: cada correo una vez, a su hora, detrás de los importantes, y solo a quien procede.

**Independent Test**: un envío a 200 personas con el proceso interrumpido a medias.

- [ ] T016 [US5] Crear `backend/app/services/salida_envios.py` con `empezar`, `reclamar`, `preparar` y `terminar` (R4 a R9; FR-015, FR-020 a FR-026, FR-036) y usarlo desde `backend/app/services/correo.py` y `backend/app/cli.py`; `CORREO_MAX_POR_MINUTO` en `backend/app/core/config.py`, `compose.yaml` y `.env.example`; `contar_por_estado` sin los envíos (FR-038) y la baja de una cuenta con el motivo de lo que esperaba
- [ ] T017 [US9] Añadir `detener` y `reintentar` a `backend/app/services/envios.py` y a la API (R9; FR-027, FR-034)
- [ ] T018 [US5] Pruebas en `backend/tests/test_envios_salida.py`: uno por persona con su nombre y su dirección; SC-004 con 200 personas e interrupción en cada punto; dos procesos a la vez; SC-005; SC-006 con varios minutos simulados, dos procesos y correos de cuenta entre medias; horario y cambio de hora; área apagada; transporte apagado; temporal, permanente y agotado; 0 destinatarios; información desactivada y publicación retirada antes y durante (FR-026); y los demás correos y avisos, como antes
- [ ] T019 [US7] Pruebas en `backend/tests/test_envios_preferencia.py`: SC-007 y cada motivo de omisión antes de empezar y en marcha, también al reintentar; cambio de correo y de nombre; baja de la cuenta; y en `backend/tests/test_envios_control.py`: detener a medias, con uno entregándose y con su proceso muerto, cancelar contra empezar, reintentar solo los fallidos, cifras que cuadran en cada paso y auditoría de cada acción
- [ ] T020 Actualizar §5, §7 y §9 de `docs/socios/BASE_COMUN.md`; seguimiento y commits `feat(024)` del servidor

**Checkpoint**: la API y el servicio de correo completos, con todas sus pruebas.

---

## Phase 6: User Stories 1, 2, 3, 6, 8, 9 y 10 - Panel

**Goal**: la administración lo hace todo desde el navegador.

**Independent Test**: recorrido del quickstart, puntos 1 a 5 y 9 a 13.

- [ ] T021 [US1] Crear `frontend/src/components/admin/area/lib/envios.ts`, `Comunicaciones.tsx`, `FormularioEnvio.tsx` y `CorreoCompuesto.tsx`, que comparte con `Plantilla.tsx` (FR-002 a FR-004, FR-008, FR-009, FR-012, FR-032, FR-033); registrar la sección en `secciones.ts`, `AreaAdmin.tsx` y `Admin.tsx`; estilos en `frontend/src/styles/area.css`; pruebas en `frontend/tests/admin-envios.test.tsx`: textos de cada estado, tipo, audiencia y motivo, validación por campo, audiencias de cada tipo, bloques con enlaces y la lista con sus filtros
- [ ] T022 [US3] Crear `frontend/src/components/admin/area/FichaEnvio.tsx` y `ConfirmarEnvio.tsx`: vista previa, prueba, enviar, programar, editar, cancelar, detener, reintentar, duplicar, borrar y progreso que se actualiza solo (FR-005, FR-006, FR-010, FR-013, FR-016 a FR-020, FR-026, FR-027, FR-033, FR-034), y los nombres de las acciones en `lib/formato.ts`; pruebas en `frontend/tests/admin-envios.test.tsx`: qué ofrece cada estado, el número que cambia, la espera al horario y las cifras
- [ ] T023 [US10] Añadir «Información a los socios» a `frontend/src/components/admin/area/Ajustes.tsx`, con lo que hay que confirmar antes (FR-010); actualizar las listas de secciones de los verificadores y las pruebas que las comprueban

---

## Phase 7: User Story 4 - Área

**Goal**: la persona se da de baja desde el correo.

**Independent Test**: recorrido del quickstart, punto 8.

- [ ] T024 [US4] Crear `frontend/src/area/pantallas/BajaComunicaciones.tsx` (FR-030, FR-031, FR-040), registrarla en `frontend/src/area/Area.tsx`, `infra/caddy/Caddyfile` y `frontend/scripts/verificar-rutas.mjs`, y explicar la casilla en `frontend/src/area/pantallas/Perfil.tsx` y `lib/textos.ts`; pruebas en `frontend/tests/area-baja.test.tsx`: cada estado, enlace que no vale, de prueba, ya dada de baja, cuenta que ya no existe y error con reintento; ampliar `frontend/tests/ortografia.test.tsx`
- [ ] T025 Seguimiento y commits `feat(024)` de la interfaz

---

## Phase 8: Polish & Cross-Cutting

- [ ] T026 Escribir `frontend/scripts/verificar-area-comunicaciones.mjs` con los quince puntos de `quickstart.md` y ejecutarlo: 0 fallos, axe 0, sin desbordamiento, los estados de FR-040 y datos, disco y buzón como estaban; medir SC-001 y SC-002 en el recorrido
- [ ] T027 Regresión: `verificar-rutas`, `verificar-accesibilidad`, `verificar-panel-aa`, `verificar-panel`, `verificar-logo`, `verificar-subida` y los `verificar-area-*.mjs` anteriores; capturas de antes y después (FR-038, FR-040, SC-009, SC-010)
- [ ] T028 [P] Documentación: `docs/operacion.md` (límites del proveedor, SPF, DKIM y DMARC, detener, restaurar una copia y cambio de la clave), `docs/desarrollo.md`, `docs/arquitectura.md` y `docs/referencia/03_MAPA_PANTALLAS.md`
- [ ] T029 Revisión del código de la rama y corrección de los hallazgos, cada uno con su prueba
- [ ] T030 `converge`: contrastar el código con `spec.md`, `plan.md` y `tasks.md`
- [ ] T031 Suite completa: pytest, ruff, typecheck, vitest y build, con sus resultados en el seguimiento
- [ ] T032 Cierre: retirar `verificacion024` y sus sesiones, comprobar que la base y el disco locales quedan como estaban (con la migración `0022`), seguimiento final y merge `--no-ff` a `main`, sin push

---

## Dependencies & Execution Order

- **Foundational (T005–T007)** bloquea todo.
- **Baja (T008)** antes que la plantilla (T010): el correo lleva su enlace.
- **Preparar** (Phase 4) antes que **salir** (Phase 5): lo que sale es lo programado.
- **Servidor** antes que la interfaz: las dos partes comparten el contrato.
- **Polish** al final. T032 cierra.

### En paralelo

T010 con T011. T024 con T021 y T022. T028 no depende de T026 ni T027.

## Implementation Strategy

1. **MVP**: Foundational, baja, y US1, US2, US3 y US5: redactar, elegir, confirmar y que salga una vez a cada persona.
2. **Control**: US6, US7 y US9: progreso, preferencia al enviar y detener.
3. **Alcance**: US8 y US10: publicación enlazada e información a los socios.
4. **Cierre**: verificación, regresión, revisión, `converge` y merge.
