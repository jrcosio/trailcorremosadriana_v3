# Implementation Plan: Cuota anual con pago único en Stripe

**Branch**: `015-pagos-stripe` | **Date**: 2026-12-21 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/015-pagos-stripe/spec.md`

## Summary

Tercera feature del Área Peñasagra (P14) y la primera que maneja dinero. Un corredor verificado
paga su cuota anual (Base o Colaborador) en la página alojada por Stripe, y **solo el servidor**
concede la anualidad tras verificar el cobro:

- interfaz `Pasarela` con el SDK oficial de Stripe y un doble que solo existe en las pruebas;
- pago local registrado **antes** de crear la sesión de Checkout, con clave de idempotencia
  estable, solo tarjeta (P25) y metadatos mínimos;
- avisos de Stripe verificados sobre el cuerpo en bruto y procesados en línea, una vez por
  aviso, con 2xx tras el commit;
- `aplicar_cobro` idempotente, que comprueba importe, moneda, plan, finalidad, titular y entorno,
  registra siempre el dinero y concede la anualidad con `conceder_anualidad` de la 014, o abre
  una incidencia;
- «Verificando el pago» con consulta espaciada y refresco limitado desde el servidor; retomar o
  anular un pago abierto (P26); resumen previo sin textos inventados (P27);
- Mis pagos con recibo, panel «Cuotas y pagos» e «Incidencias», resumen de cuotas y precio único
  comprobado en Stripe al guardar el plan;
- sin configuración, «El alta está temporalmente indisponible» y el alta manual de la 014 intacta.

Las decisiones técnicas están en [research.md](research.md) (R1–R25).

## Technical Context

**Language/Version**: Python 3.13 (backend) y TypeScript 5.9 con React 19.2 (frontend).

**Primary Dependencies**: FastAPI 0.165, SQLAlchemy 2.1, Alembic 1.20, Pydantic 2.14 y
pydantic-settings 2.16; Vite 8 y lucide-react.

- **Dependencia nueva**: `stripe>=17.2,<17.3` (SDK oficial; arrastra `requests`), con `uv add` y
  la versión fijada en `uv.lock`. API de Stripe fijada en `2026-12-16.endive` (R1).
- En el frontend, **ninguna** dependencia nueva: ni Stripe.js ni la clave publicable (Checkout
  alojado).

**Storage**: PostgreSQL 17, con la migración `0013_pagos`:

- 3 tablas (`pagos`, `eventos_stripe`, `incidencias_pago`);
- `cuentas.stripe_customer_id`;
- la clave ajena `anualidades.pago_id → pagos.id`.

**Testing**:

- pytest contra PostgreSQL real (bases `trail_test_*`), con el doble de la pasarela, avisos
  firmados de verdad y concurrencia con varias conexiones;
- vitest (Node, sin jsdom);
- Playwright con axe detrás de Caddy: sin Stripe (pagos sembrados por SQL) y con `--stripe` en
  modo de pruebas (`stripe listen`).

**Target Platform**: Linux (Docker Compose) y la MV de producción con Caddy y HTTPS.

**Project Type**: aplicación web (`frontend/`, `backend/` e `infra/`).

**Performance Goals**:

- «Pago confirmado» en menos de 10 s desde la vuelta si Stripe ya confirmó (SC-002);
- llamadas a Stripe con 10 s de tiempo máximo y 2 reintentos de red (R1);
- como mucho una consulta a Stripe cada 5 s por pago desde la página de resultado (R10);
- listados paginados (máximo 100) y filtrados en la base.

**Constraints**:

- **Dinero**: solo lo concede el servidor tras verificar el cobro. Una vez por aviso y por pago,
  garantizado también por unicidades en la base. Céntimos enteros y `EUR`.
- **Secretos**: `SecretStr`, solo en el servicio `api`; nunca en registros, respuestas, capturas
  ni documentos. El archivo de la validación, `.env.stripe-pruebas`, queda fuera de Git y de las
  imágenes.
- **Privacidad**: metadatos de Stripe sin correo ni nombre; sin datos de tarjeta en la web.
- **CSP**: sin cambios. Sin scripts ni estilos en línea; la web solo navega a Stripe.
- **Accesibilidad**: axe AA 0 y sin desbordamiento a 360, 768, 1024 y 1440 px. El resumen del
  pago se lee entero a 360 px.
- **Diseño**: `globals.css` y `ajustes.css` no se tocan; los estilos nuevos van en `area.css`.
- **Compatibilidad**: `GET /api/content` y las URLs públicas no cambian.

**Scale/Scope**: una asociación local, con centenares de socios y unos cientos de pagos al año.
Son:

- 9 historias;
- 5 rutas de corredor y el webhook;
- 7 rutas del panel (6 nuevas y el resumen ampliado), más el `PATCH` de planes y el listado de
  socios ampliados;
- 3 pantallas del área nuevas y el inicio ampliado;
- 3 vistas del panel nuevas y 3 ampliadas;
- 1 orden de operador (`revisar-pagos`) y 2 plantillas de correo.

## Constitution Check

*GATE: antes de investigar (✅) y de nuevo tras el diseño (✅, abajo).*

| Principio | Cumplimiento | Estado |
|---|---|---|
| I · Preservación visual | La web pública y su cabecera no cambian (`verificar-logo --comparar capturas/logo-antes-015.json`, 0 px; capturas `despues-015` frente a `antes-015`, 44/44). En el área cambia el bloque de membresía del inicio (enlaces a Mi membresía y aviso de pago abierto); en el panel, el Resumen gana el bloque «Cuotas», la barra lateral dos entradas y el editor del plan habilita un campo que ya existía desactivado. Hay referencias previas: `capturas/antes-015`, `antes-015-area` (inicio del área, Resumen, Planes y editor del plan a cuatro anchos) y `panel-antes-015.json`. `globals.css` y `ajustes.css` intactas; lo nuevo va en `area.css`. Las láminas 03 y 09 no son diseño (BASE_COMUN §1; divergencias en la ficha §8). | ✅ |
| II · Persistencia real | Todo en PostgreSQL con Alembic (0013). Las incidencias se resuelven con `version` y 409; los planes conservan su `version`. Sin `localStorage`: el estado del pago se consulta siempre al servidor. `/api/content` no recibe nada de pagos (prueba explícita, FR-056). | ✅ |
| III · Seguridad del administrador | Las rutas nuevas de `/api/admin/area` usan `requiere_admin` y `requiere_escritura`; una cookie de corredor da 401 (prueba de aislamiento). **Ninguna** ruta del panel crea, cobra ni cambia un pago (FR-045, prueba sobre el OpenAPI). La vista de demostración no llama a la API. Las claves de Stripe, fuera de Git: la API no arranca en producción con los pagos activos sin ellas, y `.env.example` las lista sin valor. El webhook solo se autentica por firma y no abre nada más. La cuenta temporal `verificacion015` se retira al cerrar. | ✅ |
| IV · Compatibilidad de datos y URLs | Migración aditiva sobre `0012`: tablas nuevas, una columna anulable y una clave ajena sobre una columna que solo puede tener nulos (ningún pago existía). Se prueba al subir y bajar sobre una base poblada. Ninguna URL existente cambia: `/area-penasagra/membresia`, `/pagos` y `/pagos/resultado` ya estaban reservadas en BASE_COMUN §4.1, y `/api/stripe/webhook` en §4.2. `metadatos.test.ts` sigue con 11 rutas. | ✅ |
| V · Funcionalidades verificables | Recorrido completo: base, API, área y panel. pytest con PostgreSQL real (migración, inicio, avisos y concurrencia, discrepancias, consulta, anulación, revisión, panel, configuración y privacidad), vitest, `verificar-area-pagos.mjs` detrás de Caddy y regresión. **Validación obligatoria con Stripe en modo de pruebas** (SC-010, R24): sin ella la feature no se declara terminada. Nada se marca sin evidencia. | ✅ |
| VI · Alcance controlado | Solo pago único y renovación manual: sin suscripciones, `invoice.*`, portal, reembolsos ni disputas (016), sin recordatorios (017) ni pedidos (022). No se inventan cuotas, identificadores de precio ni textos legales: los planes siguen sin importe ni precio hasta que la asociación los fije, y el resumen previo solo muestra hechos garantizados y la referencia a las condiciones aceptadas (P27). Una sola feature activa. | ✅ |
| VII · Cuentas de corredor y socios | La anualidad la concede **solo** el servidor tras verificar el cobro (FR-013), mediante el único punto de alta de la 014. La verificación es el aviso con la firma de Stripe o, cuando el aviso se retrasa, la consulta del servidor a Stripe autenticada con la clave secreta y por TLS, que la ficha §5 aprueba como equivalente: nunca intervienen datos del navegador más allá del identificador del pago propio. La condición de socio sigue derivándose en cada petición; `pendiente` se calcula igual (R9). Importes en céntimos e instantes UTC. Pagos, avisos e incidencias nunca se borran; la baja conserva lo económico. Nada depende de la memoria del proceso: el aviso se procesa en una transacción y el correo va por la cola de la 013 en la misma transacción; el recibo que falte lo completa `revisar-pagos` (R10, R12). El doble de la pasarela no puede activarse fuera de las pruebas (FR-052). | ✅ |

**Re-check tras el diseño** (data-model, contratos y research): sin violaciones.

Desviaciones documentadas, sin conflicto con la constitución:

- **El doble fuera de `app/`** (R2): la ficha §9 lo proponía en `app/pagos/simulada.py`. En
  `backend/tests/pasarela_simulada.py` no entra en la imagen `runtime` (que solo copia `app/`),
  así que FR-052 se cumple por construcción.
- **Metadatos de Stripe**: además de pago, cuenta y finalidad, el código del plan (`base` o
  `colaborador`), para comprobar el plan sin otra llamada (FR-016). No es un dato personal (R5).
  FR-009 lo recoge desde la revisión de seguridad.
- **Dinero registrado aunque no se conceda** (R7): un cobro con discrepancias queda `pagado` sin
  anualidad («en revisión»), para que la contabilidad cuadre con Stripe. Es la precisión de la
  sesión de aclaraciones.
- **Webhook asíncrono**: el manejador es `async def` para leer el cuerpo en bruto. La base de
  datos va por `run_in_threadpool`, como prevé BASE_COMUN §6.
- **Filtro nuevo en el listado de socios** (`admin_desde`, `admin_hasta`): para que el indicador
  «por administración» del resumen enlace a un listado con el mismo total (FR-046, R16).

Se actualizan en el mismo commit `docs/socios/BASE_COMUN.md` (R25):

- §5: clave del límite `area:pago`;
- §6: cabeza de migraciones `0013_pagos`;
- §7: contrato de la pasarela y ubicación del doble;
- §9: `PAGOS_ACTIVOS`, `STRIPE_SECRET_KEY` y `STRIPE_WEBHOOK_SECRET` cerradas.

## Project Structure

### Documentation (this feature)

```text
specs/015-pagos-stripe/
├── plan.md              # Este archivo
├── research.md          # R1–R25
├── data-model.md        # 3 tablas, cambios en cuentas y anualidades, estados, derivados y validación
├── quickstart.md        # Arranque, nivel sin Stripe, validación en modo de pruebas, área apagada y pruebas
├── contracts/
│   ├── area-pagos.openapi.yaml   # /api/area: yo/membresia, yo/checkout, yo/pagos(/{id}, /anular), planes; /api/stripe/webhook
│   ├── admin-pagos.openapi.yaml  # /api/admin/area: resumen (cuotas), pagos, exportar, configuracion, incidencias, planes, socios
│   └── rutas-web.md              # /area-penasagra/membresia, /pagos, /pagos/resultado, retorno de Stripe, panel y Caddy
├── checklists/
│   ├── requirements.md
│   ├── seguridad-privacidad.md   # /speckit-checklist
│   └── pagos.md                  # /speckit-checklist (ROADMAP §3.6)
└── tasks.md             # /speckit-tasks
```

### Source Code (repository root)

```text
backend/
├── pyproject.toml · uv.lock                               # + stripe
├── alembic/versions/0013_pagos.py                         # nuevo
├── app/
│   ├── core/config.py                                     # + pagos_activos, stripe_*, propiedades y validación de producción
│   ├── pagos/                                             # nuevo
│   │   ├── __init__.py                                    # obtener_pasarela
│   │   ├── pasarela.py                                    # Protocol, tipos y errores
│   │   └── stripe.py                                      # implementación con el SDK
│   ├── models/pagos.py                                    # nuevo: Pago, EventoStripe, IncidenciaPago
│   ├── models/{__init__,cuentas,membresia}.py             # registro; stripe_customer_id; FK de pago_id
│   ├── schemas/area_pagos.py                              # nuevo: corredor y panel
│   ├── services/pagos.py                                  # nuevo: iniciar, aplicar_cobro, procesar_aviso, consultar, anular, revisar, listados, resumen, CSV
│   ├── services/{membresia,planes}.py                     # pendiente; contratable y precio comprobado
│   ├── correo/plantillas.py                               # + cuota_alta, cuota_renovacion
│   ├── api/{area_pagos,stripe_webhook,admin_area_pagos}.py   # nuevos
│   ├── api/{area_membresia,area_cuenta,admin_area_planes,admin_area_socios}.py   # contratable; baja que anula; precio; resumen, filtro admin_desde/hasta y pago_id
│   ├── cli.py                                             # + revisar-pagos
│   └── main.py                                            # routers y etiquetas
└── tests/
    ├── pasarela_simulada.py                               # el doble (solo pruebas)
    ├── conftest.py                                        # pasarela, firmar_aviso, pago_pendiente, plan_con_precio
    └── test_pagos_{migracion,pasarela,checkout,webhook,discrepancias,consulta,anular,revision,configuracion,privacidad}.py,
        test_admin_pagos.py, test_admin_planes.py (adaptada)

frontend/
├── src/
│   ├── area/
│   │   ├── Area.tsx                                       # rutas de dos segmentos
│   │   ├── lib/{api,textos,formato,destino,consulta}.ts   # tipos, textos, euros, destino del resultado, esperasConsulta
│   │   └── pantallas/{Membresia,ResultadoPago,MisPagos (nuevas), Inicio (ampliada)}.tsx
│   ├── components/admin/area/{AreaAdmin,secciones,Resumen,FichaSocio,EditorPlan,Socios}.tsx, lib/api.ts
│   │   + {Pagos,FichaPago,Incidencias}.tsx (nuevas)
│   └── styles/area.css
├── tests/{area-pagos.test.tsx (nuevo), ortografia.test.tsx}
└── scripts/{verificar-area-pagos.mjs (nuevo), verificar-rutas.mjs, verificar-panel.mjs, verificar-area-membresia.mjs}

infra/caddy/Caddyfile                                      # @area + membresia, pagos y pagos/resultado
compose.yaml · compose.produccion.yaml · .env.example · deploy.sh     # PAGOS_ACTIVOS, STRIPE_*
docs/{arquitectura,desarrollo,operacion}.md · docs/referencia/03_MAPA_PANTALLAS.md · docs/socios/BASE_COMUN.md
```

**Structure Decision**: la estructura web existente y la del área (BASE_COMUN §8).

- El backend sigue el patrón `api/`, `services/`, `models/` y `schemas/`, más el paquete
  `app/pagos/`, el único que importa `stripe`.
- El área sigue en `frontend/src/area/`, cargada bajo demanda.
- El panel sigue en `frontend/src/components/admin/area/`.

## Fases de implementación

1. **Base** (bloquea todo):
   - `stripe` con `uv add`;
   - configuración (`PAGOS_ACTIVOS`, `STRIPE_*`, propiedades y validador), Compose,
     `.env.example`;
   - migración 0013 y modelos;
   - `app/pagos/` (interfaz, Stripe y `obtener_pasarela`) y el doble en `tests/`;
   - esqueleto de `services/pagos.py`, esquemas y routers vacíos con `area_activa`;
   - etiquetas y fixtures de pytest (`firmar_aviso`, pagos y planes con precio);
   - tipos y textos del frontend; `Area.tsx` con dos segmentos; `secciones.ts`;
   - Caddy y `verificar-rutas`.
2. **MVP (US1–US4)**:
   - `GET /yo/membresia`, `POST /yo/checkout` y Mi membresía;
   - webhook y `aplicar_cobro` con la concesión, el correo y la auditoría;
   - consulta del estado y página de resultado;
   - renovación encadenada.

   Punto de control: pytest, vitest y el recorrido en el navegador sin Stripe.
3. **US5** Mis pagos y recibos → **US6** retomar, anular, caducar, baja y `revisar-pagos` →
   **US7** panel (listado, ficha, CSV, incidencias, resumen y enlace desde la ficha del socio) →
   **US8** discrepancias → **US9** indisponibilidad, estado de la configuración y precio
   comprobado.
4. **Pulido**:
   - documentación (`desarrollo.md` con Stripe CLI, `operacion.md` con el alta del webhook);
   - `verificar-area-pagos.mjs` completo;
   - regresión y capturas «después», también con el área apagada;
   - axe y `converge`.
5. **Validación con Stripe en modo de pruebas** (R24), con lo que prepare el propietario. Sin
   ella, la feature queda «a falta de la validación».

## Complexity Tracking

Sin violaciones de la constitución que justificar.
