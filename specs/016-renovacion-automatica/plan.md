# Implementation Plan: Renovación automática, portal de facturación y conciliación

**Branch**: `016-renovacion-automatica` | **Date**: 2026-12-22 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/016-renovacion-automatica/spec.md`

## Summary

La cuota se puede renovar sola cada año con una suscripción de Stripe, contratada en Checkout con
aceptación expresa. Cada anualidad la concede solo su factura pagada, con el periodo facturado:

- `suscripciones` y `aceptaciones_renovacion`: el acuerdo, su consentimiento y su final;
- los avisos se aplican con el estado actual del objeto en Stripe, sin depender del orden;
- con una anualidad pagada por delante, el primer cargo se fija en su fin y hoy no se cobra nada;
- la persona desactiva, reanuda y abre el portal desde Mi membresía;
- suspender, cambiar la cuota, revocar o reembolsar del todo desactivan la renovación (P28–P30);
- reembolsos y disputas reflejados, «Resincronizar» en la ficha y `conciliar-pagos` para el operador.

Decisiones técnicas en [research.md](research.md) (R1–R24), varias comprobadas en el entorno de pruebas
de Stripe antes de planificar.

## Technical Context

**Language/Version**: Python 3.13 y TypeScript 5.9 con React 19.2.

**Primary Dependencies**: las de la 015 (`stripe` 17.2, API `2026-12-16.endive`). **Ninguna nueva.**

**Storage**: PostgreSQL 17. Migración `0014_suscripciones`: 2 tablas, 2 columnas en `pagos` y 5 tipos de
incidencia.

**Testing**: pytest con PostgreSQL real y el doble ampliado; vitest; Playwright con axe, sin Stripe y
con `--stripe` y relojes de prueba.

**Target Platform**: Linux con Docker Compose; MV de producción con Caddy.

**Project Type**: aplicación web (`frontend/`, `backend/`, `infra/`).

**Performance Goals**: consultas a Stripe de 10 s como máximo; una cada 5 s por cuenta al volver; la
conciliación solo consulta lo pendiente.

**Constraints**:

- ningún cargo sin aceptación guardada; ninguna anualidad sin factura pagada;
- una suscripción vigente por cuenta, un pago y una anualidad por factura, también en la base;
- nada que deba sobrevivir a un reinicio depende de la memoria del proceso;
- sin secretos, datos de tarjeta ni datos personales en Stripe, registros o respuestas;
- `globals.css` y `ajustes.css` no se tocan; CSP sin cambios.

**Scale/Scope**: 10 historias, 3 rutas nuevas y 4 ampliadas del corredor, 1 nueva y 5 ampliadas del
panel, 11 avisos nuevos, 1 orden, 4 correos y ninguna pantalla nueva.

## Constitution Check

| Principio | Cumplimiento | Estado |
|---|---|---|
| I · Preservación visual | La web pública no cambia (44 capturas, cabecera y pie con 0 px frente a `antes-016`). En el área y el panel cambian once pantallas, con referencias en `antes-016-area`. Lo nuevo va en `area.css` y usa los componentes existentes. | ✅ |
| II · Persistencia real | PostgreSQL y Alembic. La renovación lleva `version` y 409. El estado se consulta siempre al servidor. | ✅ |
| III · Seguridad del administrador | «Resincronizar» usa `requiere_escritura` y se audita. Ninguna ruta reembolsa, cobra ni crea pagos (prueba sobre el OpenAPI). | ✅ |
| IV · Compatibilidad | Migración aditiva, probada al subir y bajar sobre una base poblada. Ninguna URL cambia. Los pagos manuales de la 015 siguen igual. | ✅ |
| V · Verificable | Recorrido completo y validación obligatoria con Stripe en modo de pruebas (SC-010). Sin ella no se declara terminada. | ✅ |
| VI · Alcance | Sin cambio de modalidad, prorrateos, reembolsos desde el panel ni recordatorios (017). No se inventan importes, precios ni textos legales. | ✅ |
| VII · Pagos y datos | Solo el servidor concede, con la factura verificada por firma o por consulta autenticada. Céntimos e instantes UTC. La cancelación pendiente se guarda en la base (R9). Historial conservado. | ✅ |

**Tras el diseño**: sin violaciones. Las desviaciones de la ficha están en R24.

Cambios en `docs/socios/BASE_COMUN.md`, en el mismo commit: §3 (`suscripciones` y
`aceptaciones_renovacion`), §5 (límite `area:renovacion`), §6 (cabeza `0014` y orden de bloqueo) y §7
(pasarela, renovación y conciliación).

## Project Structure

### Documentation

```text
specs/016-renovacion-automatica/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md, tasks.md
├── contracts/   area-renovacion.openapi.yaml, admin-renovacion.openapi.yaml, rutas-web.md
└── checklists/  requirements.md, seguridad-privacidad.md, pagos.md
```

### Source Code

```text
backend/
├── alembic/versions/0014_suscripciones.py          nuevo
├── app/models/suscripciones.py                     nuevo; pagos.py, __init__.py
├── app/pagos/pasarela.py, stripe.py                tipos y operaciones nuevas
├── app/services/renovacion.py                      nuevo: acuerdo, facturas, portal, desactivación
├── app/services/economia.py                        nuevo: reembolsos y disputas
├── app/services/conciliacion.py                    nuevo: conciliar y resincronizar
├── app/services/pagos.py, membresia.py, planes.py, cuentas.py   ampliados
├── app/api/area_pagos.py, area_cuenta.py, stripe_webhook.py     ampliados
├── app/api/admin_area_socios.py, _planes.py, _pagos.py, _cuentas.py
├── app/schemas/area_renovacion.py                  nuevo; area_pagos.py, area_membresia.py
├── app/correo/plantillas.py, app/cli.py, app/main.py
└── tests/   pasarela_simulada.py, conftest.py y test_renovacion_*.py, test_reembolsos.py,
             test_conciliacion.py
frontend/
├── src/area/componentes/BloqueRenovacion.tsx       nuevo
├── src/area/lib/renovacion.ts                      nuevo; textos.ts, pagos.ts, destino.ts
├── src/area/pantallas/Membresia.tsx, Inicio.tsx, Perfil.tsx, MisPagos.tsx
├── src/components/admin/area/BloqueSuscripcion.tsx nuevo; FichaSocio, EditorPlan, FichaPago, Pagos
├── src/styles/area.css
├── tests/area-renovacion.test.tsx                  nuevo
└── scripts/verificar-area-renovacion.mjs           nuevo
docs/  operacion.md, desarrollo.md, arquitectura.md, mapa de pantallas, socios/BASE_COMUN.md
```

**Structure Decision**: la aplicación existente. El dominio nuevo va en servicios propios, para que
`pagos.py` no crezca más y el pago único siga aislado.

## Complexity Tracking

Sin violaciones que justificar.
