# Implementation Plan: Cuentas de corredor, acceso y armazón del Área Peñasagra

**Branch**: `013-area-cuentas` | **Date**: 2026-12-20 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/013-area-cuentas/spec.md`

## Summary

Primera feature del Área Peñasagra (P14). Una persona crea su cuenta de corredor gratuita,
confirma su correo, entra (30 días, P19), recupera la contraseña, mantiene su perfil, cambia su
correo o su contraseña y se da de baja (P21). Se construyen también los **cimientos
compartidos**, que reutilizarán las features 014–025:

- sesiones de corredor separadas de las del panel (cookies `penasagra_socio`);
- cola de correo duradera en PostgreSQL atendida por un servicio `worker`, con transporte SMTP
  (Mailpit en desarrollo) o en memoria (pruebas);
- auditoría y registro `procesos`;
- armazón `/area-penasagra`, cargado bajo demanda, con los cinco destinos;
- botón de cabecera (P18);
- grupo «ÁREA PEÑASAGRA» del panel (Resumen, Cuentas y Auditoría);
- conmutador `AREA_ACTIVA`, con 404 real cuando está apagado, que permite fusionar a `main` sin
  abrir el área en producción.

Las decisiones técnicas están en [research.md](research.md) (R1–R25).

## Technical Context

**Language/Version**: Python 3.13 (backend) y TypeScript 5.9 con React 19.2 (frontend).

**Primary Dependencies**: FastAPI 0.165, SQLAlchemy 2.1, Alembic 1.20, Pydantic 2.14,
argon2-cffi y `smtplib` (biblioteca estándar); Vite 8 y lucide-react. **Ninguna dependencia
nueva** en `pyproject.toml` ni en `package.json`. La imagen `axllent/mailpit` solo se usa en
desarrollo.

**Storage**: PostgreSQL 17, con la migración `0011_area_cuentas` (6 tablas y la extensión
`pg_trgm`).

**Testing**: pytest contra PostgreSQL real (bases `trail_test_*`), vitest (Node, sin jsdom),
Playwright con axe detrás de Caddy y la API de Mailpit para leer los correos.

**Target Platform**: Linux (Docker Compose) y la MV de producción con Caddy y HTTPS.

**Project Type**: aplicación web (`frontend/`, `backend/` e `infra/`).

**Performance Goals**: el correo sale menos de 10 s después del `commit` (sondeo cada 5 s). Las
listas del panel van paginadas, con un máximo de 100 por página y búsqueda con índice
trigrama.

**Constraints**:

- **Seguridad**: los dos tipos de cookie no abren el ámbito del otro. Las respuestas de
  registro, reenvío y recuperación son uniformes. La CSP no permite scripts ni estilos en línea.
- **Accesibilidad y diseño**: axe AA 0 y sin desbordamiento entre 320 y 1440 px. `globals.css`
  no se toca.
- **Compatibilidad**: `GET /api/content` y las URLs públicas no cambian. Con el área apagada, la
  cabecera queda con 0 px de diferencia.

**Scale/Scope**: una asociación local, con centenares o pocos miles de cuentas. Son 10
historias, 13 rutas de corredor, 7 del panel, 6 pantallas del área y 3 vistas del panel.

## Constitution Check

*GATE: antes de investigar (✅) y de nuevo tras el diseño (✅, abajo).*

| Principio | Cumplimiento | Estado |
|---|---|---|
| I · Preservación visual | La cabecera solo cambia por decisión del propietario (P18). Con el área apagada, 0 px de diferencia. Con el área encendida, «INSCRIPCIONES» y el botón del menú no se mueven y la barra de 1000 px o menos no cambia. Capturas antes (`capturas/antes-013`) y después, `verificar-logo` con referencia previa, revisión a 320, 360, 768, 1024 y 1440 px. `globals.css` intacta; A-010 (cabecera) y A-011 (barra lateral del panel) en `ajustes.css`. Las láminas no son diseño (BASE_COMUN §1). | ✅ |
| II · Persistencia real | Todo en PostgreSQL con Alembic (0011). Concurrencia por `version` con 409 en el perfil y en las acciones del panel. La cola de correo es duradera. `localStorage` solo guarda una pista visual de la cabecera (`activa` y `autenticada`), que se confirma siempre con la API: no es almacenamiento de contenidos. `/api/content` no recibe nada del área. | ✅ |
| III · Seguridad del administrador | El panel no cambia salvo el campo aditivo `area` de `/api/session`. Las rutas `/api/admin/area` usan `requiere_admin` y `requiere_escritura`. La cookie de corredor da 401 en el panel. La vista de demostración no llama a la API del área. Sin secretos en Git: `.env.example` sin valores reales y la cuenta temporal de verificación fuera del repositorio. | ✅ |
| IV · Compatibilidad de datos y URLs | Migración solo aditiva, probada al subir y bajar sobre una base poblada. Ninguna URL existente cambia y `metadatos.test.ts` sigue con 11 rutas. El contrato `/api/content` no cambia. Las rutas nuevas cuelgan de `/area-penasagra` (BASE_COMUN §4). | ✅ |
| V · Funcionalidades verificables | Recorrido completo: base de datos, API, pantallas del área y panel. pytest con PostgreSQL real (también la concurrencia con dos conexiones), vitest, Playwright detrás de Caddy con correos reales en Mailpit, y regresión. Nada se marca sin evidencia. | ✅ |
| VI · Alcance controlado | Dentro de la excepción del área (P14): correo transaccional y un proceso supervisado. Sin pagos (015) ni cuotas, precios o textos legales inventados: «Hazte socio» explica sin precios y las condiciones aparecen como pendientes (FR-005). Remitente de desarrollo en un dominio reservado. Una sola feature activa. | ✅ |
| VII · Cuentas de corredor | Cuentas y sesiones separadas (R1 y R2). Argon2id, sesión opaca con huella, HttpOnly, SameSite=Strict, Secure en producción, límites persistentes con prefijo y Origin + CSRF. Autorización en FastAPI en cada operación. Datos mínimos, sin DNI. La baja anonimiza y conserva la fila (P21). El correo no depende de la memoria del proceso (`worker` y cola). | ✅ |

**Re-check tras el diseño** (data-model, contratos y research): sin desviaciones.

Desviaciones documentadas y sin conflicto con la constitución:

- `cancelado` como estado extra de la cola (R12 y data-model);
- cambio de correo y baja permitidos sin verificar (R10, BASE_COMUN §2 prevalece sobre la
  ficha);
- forma compacta del botón en el escritorio estrecho (R19, dentro de P18).

Se actualizan en el mismo commit `docs/socios/BASE_COMUN.md` §2 (fila de la cuenta sin
verificar), §8 (última referencia A-010) y §9 (`AREA_ACTIVA=si|no`).

## Project Structure

### Documentation (this feature)

```text
specs/013-area-cuentas/
├── plan.md              # Este archivo
├── research.md          # R1–R25
├── data-model.md        # 6 tablas, estados y validación
├── quickstart.md        # Arranque, recorrido, worker, área apagada, pruebas
├── contracts/
│   ├── area-cuenta.openapi.yaml   # /api/area/* (+ campo `area` de /api/session)
│   ├── admin-area.openapi.yaml    # /api/admin/area/*
│   └── rutas-web.md               # Caddy, AREA_ACTIVA, destino, cabecera, panel
├── checklists/
│   ├── requirements.md
│   └── seguridad-privacidad.md    # /speckit-checklist
└── tasks.md             # /speckit-tasks
```

### Source Code (repository root)

```text
backend/
├── alembic/versions/0011_area_cuentas.py          # nuevo
├── app/
│   ├── core/config.py                             # + AREA_ACTIVA, correo, límites, validación de producción
│   ├── models/{cuentas,correo,auditoria}.py       # nuevos (+ __init__.py)
│   ├── schemas/area_cuenta.py                     # nuevo
│   ├── correo/{__init__,transporte,plantillas}.py # nuevo
│   ├── services/{cuentas,sesiones_cuenta,correo,auditoria}.py   # nuevos
│   ├── api/{deps_area,area_cuenta,admin_area_cuentas}.py        # nuevos
│   ├── api/sesion.py                              # + campo `area`
│   ├── main.py                                    # routers y etiquetas
│   └── cli.py                                     # procesar-correos, correo-prueba
└── tests/
    ├── conftest.py                                # fixtures de cuenta y transporte en memoria
    └── test_area_{migracion,registro,acceso,tokens,perfil,aislamiento,admin}.py, test_correo.py

frontend/
├── src/
│   ├── area/
│   │   ├── Area.tsx                               # entrada (lazy), despacho por ruta
│   │   ├── lib/{api,sesion,destino,validacion,textos}.ts
│   │   ├── componentes/                           # Campo, CampoPassword, Estado, Dialogo, Destinos…
│   │   └── pantallas/{Inicio,Acceso,Registro,Verificacion,Recuperar,Perfil}.tsx
│   ├── components/
│   │   ├── Site.tsx                               # case 'area-penasagra' + AccesoArea en Header
│   │   ├── AccesoArea.tsx                         # botón de cabecera (P18)
│   │   └── admin/
│   │       ├── Admin.tsx                          # delegación + grupo de la barra lateral
│   │       └── area/{AreaAdmin.tsx, lib/api.ts, Resumen.tsx, Cuentas.tsx, FichaCuenta.tsx, Auditoria.tsx}
│   ├── lib/api.ts                                 # cookie CSRF por ámbito
│   ├── seo/rutas.ts                               # RUTAS_NOINDEX + /area-penasagra
│   └── styles/{area.css (nuevo), ajustes.css (A-010)}
├── public/robots.txt
├── tests/{area-cuentas.test.tsx (nuevo), api.test.ts, ortografia.test.tsx}
└── scripts/{verificar-area-cuentas.mjs (nuevo), verificar-rutas.mjs, verificar-accesibilidad.mjs, verificar-logo.mjs}

infra/caddy/Caddyfile                              # rutas del área y 404
compose.yaml · compose.dev.yaml · compose.produccion.yaml · .env.example · deploy.sh
docs/{arquitectura,desarrollo,operacion}.md · docs/referencia/03_MAPA_PANTALLAS.md
```

**Structure Decision**: la estructura web existente. El área vive en `frontend/src/area/` y
`frontend/src/components/admin/area/` (BASE_COMUN §8). El backend sigue el patrón `api/`,
`services/`, `models/` y `schemas/`, más el paquete `correo/`.

## Fases de implementación

1. **Base** (bloquea todo):
   - configuración y migración con sus modelos;
   - servicios de auditoría, correo (cola, transportes, plantillas y CLI) y sesiones de
     corredor;
   - `deps_area` y conmutador;
   - Compose (`worker` y Mailpit) y Caddy;
   - `lib/api.ts` por ámbito, `RUTAS_NOINDEX` y `robots.txt`;
   - armazón `Area.tsx` (lazy) y `AreaAdmin.tsx`.
2. **MVP (US1–US3)**: registro, verificación y reenvío, acceso, sesión, cierre, destino e inicio
   con los cinco destinos. Punto de control: pytest, vitest y el recorrido en el navegador.
3. **US4** recuperación → **US5** perfil → **US6** correo y contraseña → **US7** cabecera (con
   referencias previas ya tomadas) → **US8** panel → **US9** baja → **US10** operación del
   `worker`.
4. **Pulido**: documentación, `verificar-area-cuentas.mjs` completo, regresión, capturas
   después, axe y `converge`.

## Complexity Tracking

Sin violaciones de la constitución que justificar.
