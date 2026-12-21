# Implementation Plan: Planes, anualidades, carnet y verificador del Área Peñasagra

**Branch**: `014-membresia-carnet` | **Date**: 2026-12-21 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/014-membresia-carnet/spec.md`

## Summary

Segunda feature del Área Peñasagra (P14). Define **qué es ser socio** sin pasarela de pago:

- dos planes, Base y Colaborador, **sin importe** hasta que la asociación lo fije;
- socios con número correlativo y estable desde 0001 (P16);
- anualidades de doce meses `[inicio, fin)`, sin solapes (restricción de exclusión) y con el
  estado calculado en cada petición, sin proceso programado;
- `conceder_anualidad`, el único punto que crea anualidades, que reutilizarán la 015 y la 016;
- carnet con QR y verificador público para comercios: siempre 200, «Socio activo» con el titular
  abreviado (P24) o «Membresía no activa» idéntico en todos los demás casos;
- en el panel: Resumen ampliado, Socios (listado, ficha y CSV), Planes, alta manual o de cortesía
  (P15, P23) y «Crear cuenta e invitar» (P22).

Las decisiones técnicas están en [research.md](research.md) (R1–R24).

## Technical Context

**Language/Version**: Python 3.13 (backend) y TypeScript 5.9 con React 19.2 (frontend).

**Primary Dependencies**: FastAPI 0.165, SQLAlchemy 2.1, Alembic 1.20, Pydantic 2.14 y
argon2-cffi; Vite 8 y lucide-react.

- **Dependencia nueva**: `segno` (Python puro, sin dependencias) para la matriz del QR, con
  `uv add` y la versión fijada en `uv.lock` (R11).
- En el frontend, **ninguna** dependencia nueva.

**Storage**: PostgreSQL 17, con la migración `0012_membresia`:

- 5 tablas (`planes_socio`, `socios`, `anualidades`, `carnets`, `contadores`);
- la extensión `btree_gist`;
- ampliaciones de `cuentas` y `tokens_cuenta`.

**Testing**:

- pytest contra PostgreSQL real (bases `trail_test_*`), también la concurrencia con dos
  conexiones;
- vitest (Node, sin jsdom);
- Playwright con axe detrás de Caddy y la API de Mailpit para la invitación.

**Target Platform**: Linux (Docker Compose) y la MV de producción con Caddy y HTTPS.

**Project Type**: aplicación web (`frontend/`, `backend/` e `infra/`).

**Performance Goals**:

- el verificador responde con una sola consulta indexada (`carnets.token_hash` único y
  `anualidades.socio_id`), en menos de 2 s desde el escaneo (SC-002);
- listados paginados (máximo 100) filtrados en la base.

**Constraints**:

- **Privacidad del verificador**:
  - respuesta idéntica en los casos no activos;
  - `noindex`, `no-store` y `no-referrer`;
  - el token fuera de los registros;
  - el QR solo con la URL.
- **Fechas**: en UTC con `[inicio, fin)`; se muestran en Europe/Madrid.
- **Dinero**: en céntimos.
- **CSP**: sin scripts ni estilos en línea; el QR como `<path>` SVG propio.
- **Accesibilidad**: axe AA 0 y sin desbordamiento a 360, 768, 1024 y 1440 px; el carnet entero
  a 360 px.
- **Diseño**: `globals.css` y `ajustes.css` no se tocan; los estilos nuevos van en `area.css`.
- **Compatibilidad**: `GET /api/content` y las URLs públicas no cambian.

**Scale/Scope**: una asociación local, con centenares de socios. Son:

- 10 historias;
- 5 rutas de corredor (3 nuevas);
- 14 rutas del panel (13 nuevas o ampliadas);
- 3 pantallas del área (carnet en el inicio, verificador e invitación);
- 4 vistas del panel nuevas y 3 ampliadas.

## Constitution Check

*GATE: antes de investigar (✅) y de nuevo tras el diseño (✅, abajo).*

| Principio | Cumplimiento | Estado |
|---|---|---|
| I · Preservación visual | La web pública y su cabecera no cambian (`verificar-logo --comparar capturas/logo-antes-014.json`, 0 px). En el área solo cambia el bloque «Hazte socio» del inicio; en el panel, el Resumen gana un bloque y la barra lateral dos entradas (FR-054). Hay referencias previas: `capturas/antes-014` (44, sin desbordamiento), `antes-014-area` (inicio del área y resumen del panel a cuatro anchos) y `panel-antes-014.json`. `globals.css` y `ajustes.css` intactas; lo nuevo va en `area.css`. Las láminas no son diseño (BASE_COMUN §1; divergencias en la ficha §8). | ✅ |
| II · Persistencia real | Todo en PostgreSQL con Alembic (0012). Planes y suspensiones con `version` y 409. Sin `localStorage`. `/api/content` no recibe nada del área (prueba explícita). | ✅ |
| III · Seguridad del administrador | Las rutas `/api/admin/area` nuevas usan `requiere_admin` y `requiere_escritura`; una cookie de corredor da 401 (prueba de aislamiento). La vista de demostración no llama a la API. `CARNET_SECRETO` fuera de Git: la API no arranca en producción sin él y `.env.example` lo lista sin valor. La cuenta temporal `verificacion014` se retira al cerrar. | ✅ |
| IV · Compatibilidad de datos y URLs | Migración aditiva sobre `0011`: tablas nuevas, columnas nuevas, un CHECK ampliado y dos `NOT NULL` relajados, sin modificar datos. Se prueba al subir y bajar sobre una base poblada. Ninguna URL existente cambia: `/verificar/{token}` y `/area-penasagra/invitacion` son nuevas y están en BASE_COMUN §4.1. `metadatos.test.ts` sigue con 11 rutas. | ✅ |
| V · Funcionalidades verificables | Recorrido completo: base, API, área y panel. pytest con PostgreSQL real (migración, fechas, estado, concurrencia, carnet, verificador, panel, planes, invitación), vitest, `verificar-area-membresia.mjs` detrás de Caddy y regresión. Nada se marca sin evidencia. | ✅ |
| VI · Alcance controlado | Sin Stripe (015) ni renovación automática (016). Planes sin importe, ni identificadores de precio inventados, y `contratable` siempre falso, con la pantalla que lo explica (FR-023, FR-040). Ventajas: el hueco vacío de la 018. Una sola feature activa. | ✅ |
| VII · Cuentas de corredor y socios | La condición de socio se **deriva** en cada petición de una anualidad vigente y no revocada y de la suspensión, sin rol guardado ni proceso programado (R1). Importes en céntimos e instantes UTC. El alta manual lleva su origen y medio y nunca se presenta como pago de Stripe (R16). El verificador no devuelve nada privado (R9). Datos mínimos en el CSV (R22). Las anualidades se conservan y se revocan sin borrarse. Nada depende de la memoria del proceso: el correo de invitación va por la cola de la 013. | ✅ |

**Re-check tras el diseño** (data-model, contratos y research): sin violaciones.

Desviaciones documentadas, sin conflicto con la constitución:

- **Condiciones de la cuenta**: `cuentas.condiciones_*` admiten nulo solo para una cuenta
  invitada pendiente (R12), para no registrar una aceptación que no ha ocurrido. Es un cambio
  de esquema, sin modificar datos. El `downgrade` suspende esas cuentas antes de restaurar
  `NOT NULL`.
- **Clave del límite del verificador**: `area:verificar-carnet:<ip>` y no `area:verificar:<ip>`,
  que la 013 ya usa para los enlaces del correo (R9). Se corrige BASE_COMUN §5.
- **Exportación con GET**: es una lectura auditada, protegida por `requiere_admin` y la cookie
  `SameSite=Strict` (R22), como fija la ficha §7.
- **Resumen con filtros**: «Socios vigentes» del resumen filtra además `estado_cuenta=activa`,
  para no contar cuentas dadas de baja con anualidad vigente. El indicador lleva su filtro
  exacto (R15).

Se actualizan en el mismo commit `docs/socios/BASE_COMUN.md`:

- §3: `contadores` en el glosario;
- §4.1: `/area-penasagra/invitacion`;
- §5: propósito `invitacion`, clave del límite del verificador y cuenta invitada;
- §9: `CARNET_SECRETO` cerrada.

## Project Structure

### Documentation (this feature)

```text
specs/014-membresia-carnet/
├── plan.md              # Este archivo
├── research.md          # R1–R24
├── data-model.md        # 5 tablas, cambios en cuentas y tokens_cuenta, derivados y validación
├── quickstart.md        # Arranque, recorrido, verificador, área apagada y pruebas
├── contracts/
│   ├── area-membresia.openapi.yaml   # /api/area: yo (membresia), planes, yo/carnet, verificar, invitacion/aceptar
│   ├── admin-socios.openapi.yaml     # /api/admin/area: resumen, socios, exportar, anualidades, planes, invitar
│   └── rutas-web.md                  # /verificar/{token}, /area-penasagra/invitacion, panel y Caddy
├── checklists/
│   ├── requirements.md
│   └── seguridad-privacidad.md       # /speckit-checklist
└── tasks.md             # /speckit-tasks
```

### Source Code (repository root)

```text
backend/
├── pyproject.toml · uv.lock                            # + segno
├── alembic/versions/0012_membresia.py                  # nuevo
├── app/
│   ├── core/config.py                                  # + carnet_secreto, secreto_carnet y validación de producción
│   ├── models/membresia.py                             # nuevo: PlanSocio, Socio, Anualidad, Carnet, Contador
│   ├── models/{__init__,cuentas}.py                    # registro; invitada_en/por, condiciones nulables, propósito
│   ├── schemas/area_membresia.py                       # nuevo: público, corredor y panel
│   ├── schemas/area_cuenta.py                          # membresia en /yo; invitación en la ficha y el listado
│   ├── services/{membresia,carnets,planes}.py          # nuevos
│   ├── services/cuentas.py                             # invitar, aceptar, reenvíos y baja que revoca el carnet
│   ├── correo/plantillas.py                            # + invitacion
│   ├── api/{area_membresia,area_verificar,admin_area_socios,admin_area_planes}.py   # nuevos
│   ├── api/{deps_area,area_cuenta,admin_area_cuentas}.py                             # requiere_socio, aceptar, invitar
│   └── main.py                                         # routers, etiquetas y filtro OcultarTokens
└── tests/
    ├── conftest.py                                     # conceder, socio_vigente y token_carnet
    └── test_membresia_{migracion,fechas,estado,concurrencia}.py, test_carnet.py, test_verificador.py,
        test_admin_socios.py, test_admin_planes.py, test_invitacion.py

frontend/
├── src/
│   ├── area/
│   │   ├── Area.tsx                                    # + ruta invitacion
│   │   ├── lib/{api,textos,formato}.ts                 # tipos, textos y número/euros/fechas
│   │   ├── componentes/Carnet.tsx                      # nuevo
│   │   └── pantallas/{Inicio (bloque de membresía), Verificador (nuevo), Invitacion (nueva)}.tsx
│   ├── components/
│   │   ├── Site.tsx                                    # case 'verificar' y sin /api/content en /verificar
│   │   └── admin/area/{AreaAdmin,secciones,Resumen,Cuentas,FichaCuenta}.tsx, lib/api.ts
│   │       + {Socios,FichaSocio,Planes,EditorPlan,FormularioAnualidad}.tsx (nuevos)
│   ├── seo/rutas.ts                                    # RUTAS_NOINDEX + /verificar
│   └── styles/area.css                                 # carnet, verificador y vistas nuevas
├── public/robots.txt                                   # Disallow: /verificar
├── tests/{area-membresia.test.tsx (nuevo), ortografia.test.tsx}
└── scripts/{verificar-area-membresia.mjs (nuevo), verificar-area-cuentas.mjs, verificar-rutas.mjs, verificar-accesibilidad.mjs}

infra/caddy/Caddyfile                                   # @verificador, 404 del resto de /verificar*, invitacion en @area
compose.yaml · compose.produccion.yaml · .env.example · deploy.sh     # CARNET_SECRETO
docs/{arquitectura,desarrollo,operacion}.md · docs/referencia/03_MAPA_PANTALLAS.md · docs/socios/BASE_COMUN.md
```

**Structure Decision**: la estructura web existente y la del área que fijó la 013 (BASE_COMUN §8).

- El backend sigue el patrón `api/`, `services/`, `models/` y `schemas/`.
- El área sigue en `frontend/src/area/`, cargada bajo demanda; el verificador es un fragmento
  propio, que la web pública no descarga.
- El panel sigue en `frontend/src/components/admin/area/`.

## Fases de implementación

1. **Base** (bloquea todo):
   - `segno`;
   - configuración `CARNET_SECRETO`;
   - migración 0012 y modelos;
   - servicios `membresia` (fechas, estado, SQL y `conceder_anualidad`), `carnets` y `planes`;
   - esquemas y routers vacíos con `area_activa`;
   - `requiere_socio`;
   - filtro de registros;
   - fixtures de pytest;
   - tipos y textos del frontend;
   - `secciones.ts` y `AreaAdmin` con las rutas nuevas;
   - Caddy, `RUTAS_NOINDEX` y `robots.txt`.
2. **MVP (US1–US4)**:
   - alta manual y de cortesía desde la ficha de la cuenta;
   - carnet en el inicio con «Ampliar QR»;
   - verificador (API, página y Caddy);
   - vencimiento exacto.

   Punto de control: pytest, vitest y el recorrido en el navegador.
3. **US5** listado, ficha y CSV → **US6** suspender, reactivar y regenerar → **US7** planes →
   **US10** crear cuenta e invitar → **US8** resumen → **US9** revocar.
4. **Pulido**:
   - documentación;
   - `verificar-area-membresia.mjs` completo y adaptación de `verificar-area-cuentas.mjs`;
   - regresión y capturas «después», también con el área apagada;
   - axe y `converge`.

## Complexity Tracking

Sin violaciones de la constitución que justificar.
