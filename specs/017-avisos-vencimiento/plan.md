# Implementation Plan: Avisos de vencimiento y proceso periódico

**Branch**: `017-avisos-vencimiento` | **Date**: 2026-12-22 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/017-avisos-vencimiento/spec.md`

## Summary

Los avisos de la cuota salen solos y una vez. Una tarea del servidor lanza cada hora una orden que mira a
quién le toca un aviso y lo deja en la cola de la 013; el `worker` vuelve a comprobar la situación justo
antes de enviarlo:

- `avisos`: el histórico, con unicidad en la base y el motivo de lo que se omite;
- una sola función decide qué toca, con las mismas reglas que ve la persona en Mi membresía;
- tras una caída sale como mucho un aviso por socio, el más cercano al vencimiento;
- las confirmaciones y los avisos de la 015 y la 016 pasan al mismo histórico, y se confirma también la
  cuota registrada a mano;
- panel: Avisos, Ajustes del área con las plantillas, el bloque de la ficha y la salud en el resumen;
- `deploy.sh` programa `procesar-avisos` cada hora y `conciliar-pagos` cada día.

Decisiones técnicas en [research.md](research.md) (R1–R20).

## Technical Context

**Language/Version**: Python 3.13 y TypeScript 5.9 con React 19.2; bash 3.2 en los scripts del servidor.

**Primary Dependencies**: las de la 016. **Ninguna nueva.**

**Storage**: PostgreSQL 17. Migración `0015_avisos`: 2 tablas.

**Testing**: pytest con PostgreSQL real y reloj explícito; vitest; Playwright con axe y Mailpit; `tareas.sh`
con un `crontab` falso y shellcheck.

**Target Platform**: Linux con Docker Compose; MV de producción con `cron`.

**Project Type**: aplicación web (`frontend/`, `backend/`, `infra/`).

**Performance Goals**: 1.000 socios y 300 avisos debidos en menos de un minuto (SC-009).

**Constraints**:

- un aviso automático por clave de negocio, garantizado por la base;
- nada se envía sin comprobar antes que procede; nada depende de la memoria del proceso;
- recordatorios y caducidad, solo de 9:00 a 21:00 (P32);
- ningún planificador dentro de la aplicación;
- sin nombres, direcciones ni enlaces en registros ni en la salida de las órdenes;
- `globals.css` y `ajustes.css` no se tocan; CSP y Caddy sin cambios.

**Scale/Scope**: 10 historias, 7 rutas nuevas y 3 ampliadas del panel, ninguna del corredor, 1 orden, 4
plantillas, 3 pantallas nuevas y 2 ampliadas, y 1 script del servidor.

## Constitution Check

| Principio | Cumplimiento | Estado |
|---|---|---|
| I · Preservación visual | La web pública y el área del corredor no cambian (44 capturas y 0 px en cabecera y pie frente a `antes-017`). En el panel cambian el Resumen y la ficha del socio, y la barra lateral gana dos entradas en su grupo. Lo nuevo va en `area.css` con los componentes existentes. | ✅ |
| II · Persistencia real | PostgreSQL y Alembic. Los ajustes llevan `version` y 409. El estado de cada aviso está en la base. | ✅ |
| III · Seguridad del administrador | Lecturas con `requiere_admin` y escrituras con `requiere_escritura`; reintentar, reenviar y los ajustes se auditan. La cuenta temporal `verificacion017` se retira al cerrar. | ✅ |
| IV · Compatibilidad | Migración aditiva, probada al subir y bajar sobre una base poblada. Ninguna URL cambia. Los correos de la 015 y la 016 conservan su texto. | ✅ |
| V · Verificable | Recorrido completo con Mailpit, reloj simulado hora a hora y tareas instaladas en un `crontab` falso. | ✅ |
| VI · Alcance | Proceso periódico y correo transaccional, los que permite P14. Sin envíos masivos (024) ni edición de plantillas. Los días y el horario son decisiones del propietario (P31, P32). Los datos de ejemplo van señalados como tales. | ✅ |
| VII · Pagos y datos | Ningún aviso concede, cobra ni cambia una membresía, y la condición de socio no depende de que el lote se ejecute. La anualidad manual nunca se presenta como pago en línea. Los avisos sobreviven a reinicios. | ✅ |

**Tras el diseño**: sin violaciones. Las desviaciones de la ficha están en R20.

Cambios en `docs/socios/BASE_COMUN.md`, en el mismo commit: §3 (tipos de aviso), §6 (cabeza `0015`), §7
(avisos, correo y proceso periódico) y §9 (`TAREAS_PROGRAMADAS`).

## Project Structure

### Documentation

```text
specs/017-avisos-vencimiento/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md, tasks.md
├── contracts/   admin-avisos.openapi.yaml, rutas-web.md
└── checklists/  requirements.md, seguridad-privacidad.md
```

### Source Code

```text
backend/
├── alembic/versions/0015_avisos.py               nuevo
├── app/models/avisos.py                          nuevo: Aviso y AjustesArea; __init__.py
├── app/services/avisos.py                        nuevo: qué toca, crear y comprobar antes de enviar
├── app/services/avisos_panel.py                  nuevo: listar, reintentar y reenviar desde el panel (separado al implementar)
├── app/services/horario.py                       nuevo: franja de envío y días de calendario
├── app/services/lotes.py                         nuevo: bloqueo, registro y salud de los procesos
├── app/services/ajustes_area.py                  nuevo
├── app/services/correo.py, pagos.py, renovacion.py, cuentas.py, conciliacion.py   ampliados
├── app/api/admin_area_avisos.py                  nuevo; admin_area_socios.py
├── app/schemas/area_avisos.py                    nuevo; area_membresia.py, area_cuenta.py
├── app/correo/plantillas.py, ejemplos.py         cuatro plantillas; ejemplos nuevo
├── app/core/registros.py, app/cli.py, app/main.py
└── tests/   test_avisos_*.py, test_lotes.py
frontend/
├── src/components/admin/area/Avisos.tsx, Ajustes.tsx, BloqueAvisos.tsx   nuevos
├── src/components/admin/area/Resumen.tsx, FichaSocio.tsx, AreaAdmin.tsx, secciones.ts, lib/
├── src/styles/area.css
├── tests/area-avisos.test.tsx                    nuevo
└── scripts/verificar-area-avisos.mjs             nuevo
infra/scripts/   tareas.sh, probar-tareas.sh      nuevos
deploy.sh, .env.example
docs/  operacion.md, desarrollo.md, arquitectura.md, mapa de pantallas, socios/BASE_COMUN.md
```

**Structure Decision**: la aplicación existente. `avisos.py` depende de `membresia`, `renovacion` y `correo`;
estos lo llaman con importaciones locales, como ya hacen `pagos` y `renovacion` entre sí.

## Complexity Tracking

Sin violaciones que justificar.
