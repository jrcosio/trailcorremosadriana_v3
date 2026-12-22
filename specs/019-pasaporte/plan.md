# Implementation Plan: Pasaporte: vinculación revisada, historial y diploma

**Branch**: `019-pasaporte` | **Date**: 2026-12-22 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/019-pasaporte/spec.md`

## Summary

Una persona pide que un resultado oficial sea suyo, la organización lo revisa y el Pasaporte lo suma:

- `solicitudes_vinculo` y `aclaraciones_vinculo` guardan el expediente; `vinculos_resultado`, la adjudicación,
  con índices únicos que impiden dos dueños;
- sustituir, borrar o reasignar una clasificación deja en revisión sus vinculaciones en la misma transacción;
- el historial, las sumas, el ritmo, el puesto de categoría y las marcas se calculan en cada consulta sobre la
  clasificación publicada;
- el diploma se dibuja en el servidor en cada descarga, tras comprobarlo todo;
- panel: «Vinculaciones», con listado y ficha, avisos en Clasificaciones, un ajuste y dos números en el
  resumen;
- el Pasaporte nace **cerrado** y se abre desde Ajustes.

Decisiones técnicas en [research.md](research.md) (R1–R22).

## Technical Context

**Language/Version**: Python 3.13 y TypeScript 5.9 con React 19.2.

**Primary Dependencies**: las de la 018 y **`reportlab` 5.2** (R14), que trae Pillow. En desarrollo, `pypdf`.

**Storage**: PostgreSQL 17. Migración `0017_pasaporte`: 3 tablas y 1 columna.

**Testing**: pytest con PostgreSQL real; vitest; Playwright con axe.

**Target Platform**: Linux con Docker Compose.

**Project Type**: aplicación web (`frontend/`, `backend/`).

**Performance Goals**: con 1.000 solicitudes y 500 vinculaciones, menos de un segundo por consulta y menos de
dos por diploma (SC-009).

**Constraints**:

- ninguna atribución automática: solo una decisión humana crea o confirma una vinculación;
- la invalidación va en la transacción de la clasificación, también con el área apagada;
- el PDF no se guarda ni pasa por `/media`;
- `/api/content` y `/api/clasificaciones` no cambian;
- `globals.css` y `ajustes.css` no se tocan; CSP sin cambios.

**Scale/Scope**: 9 historias, 6 rutas nuevas del corredor y 2 ampliadas, 7 operaciones nuevas del panel y 2
ampliadas, 4 pantallas nuevas y 5 ampliadas.

## Constitution Check

| Principio | Cumplimiento | Estado |
|---|---|---|
| I · Preservación visual | Con el Pasaporte cerrado o el área apagada, la web pública es idéntica (44 capturas y 0 px en cabecera y pie frente a `antes-019`). Abierto, solo cambia el aviso final de Clasificaciones. En el panel, una entrada en la barra lateral, un bloque en el Resumen y otro en Ajustes, y un aviso en Clasificaciones si hay vinculaciones. Estilos en `area.css`. | ✅ |
| II · Persistencia real | PostgreSQL y Alembic. Solicitudes y vinculaciones llevan `version` y 409. La invalidación es transaccional. | ✅ |
| III · Seguridad del administrador | Lecturas con `requiere_admin`, escrituras con `requiere_escritura`, y toda decisión auditada. La cuenta temporal `verificacion019` se retira al cerrar. | ✅ |
| IV · Compatibilidad | Migración aditiva, probada al subir y bajar sobre una base poblada. Ninguna URL cambia; dos nuevas. `/api/content` y las clasificaciones públicas, idénticas con y sin vinculaciones. | ✅ |
| V · Verificable | Recorrido completo en el navegador: solicitar, revisar, historial, diploma, reimportar y confirmar. Concurrencia con dos conexiones. | ✅ |
| VI · Alcance | Nada sembrado (FR-048). Las pruebas usan una edición ficticia que retiran. Sin insignias, resultados ajenos, documentos de evidencia ni plantillas inventadas: el diploma no lleva firmas ni cargos. | ✅ |
| VII · Pagos y datos | Sin pagos. El comentario privado solo lo ven su autor y la administración, no se piden documentos, y la baja lo borra. Los datos ajenos dan 404. | ✅ |

**Tras el diseño**: sin violaciones. Las diferencias con la ficha están en R21.

Cambios en `docs/socios/BASE_COMUN.md`, en el mismo commit que los crea: §3 (`aclaraciones_vinculo` y acceso al
Pasaporte), §5 (límites `area:vinculo` y `area:diploma`), §6 (cabeza `0017` y orden de bloqueo) y §7 (servicio
del Pasaporte).

## Project Structure

### Documentation

```text
specs/019-pasaporte/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md, tasks.md
├── checklists/requirements.md, checklists/seguridad-privacidad.md
└── contracts/pasaporte.openapi.yaml, contracts/rutas-web.md
```

### Source Code

```text
backend/
├── alembic/versions/0017_pasaporte.py       # nueva
├── app/models/pasaporte.py                  # nuevo: SolicitudVinculo, AclaracionVinculo, VinculoResultado
├── app/models/avisos.py                     # AjustesArea: `pasaporte_acceso`
├── app/schemas/area_pasaporte.py            # nuevo: entradas y salidas de cada audiencia
├── app/services/vinculos.py                 # nuevo: solicitar, responder, decidir, confirmar, retirar, invalidar y listar
├── app/services/pasaporte.py                # nuevo: acceso, historial, resumen y marcas
├── app/services/diploma.py                  # nuevo: el PDF
├── app/recursos/diploma/                    # nuevo: tipografías TTF con su licencia y logotipo
├── app/services/clasificaciones.py          # llama a `invalidar`; puesto de categoría
├── app/services/{ajustes_area,cuentas}.py   # el ajuste y la baja
├── app/api/area_pasaporte.py                # nuevo: corredor
├── app/api/admin_area_vinculos.py           # nuevo: panel
├── app/api/{area_cuenta,admin_area_socios,admin_area_avisos}.py   # sesión, /yo, resumen y ajustes
├── app/main.py                              # rutas y etiquetas
└── tests/test_pasaporte_*.py                # migración, solicitudes, decisiones, historial, diploma,
                                             # invalidación, concurrencia y privacidad

frontend/
├── src/area/pantallas/Pasaporte.tsx, VincularParticipacion.tsx   # nuevas
├── src/area/componentes/SolicitudesVinculo.tsx                   # nuevo: mis solicitudes y respuesta
├── src/area/lib/pasaporte.ts, lib/sesion.ts, lib/textos.ts
├── src/area/Area.tsx, pantallas/Inicio.tsx, componentes/Destinos.tsx
├── src/components/Results.tsx                                    # enlace del aviso final
├── src/components/admin/ClassificationManager.tsx                # avisos
├── src/components/admin/area/
│   ├── Vinculaciones.tsx, FichaVinculacion.tsx                   # nuevas
│   └── AreaAdmin.tsx, secciones.ts, Resumen.tsx, Ajustes.tsx, lib/
├── src/styles/area.css
├── tests/area-pasaporte.test.tsx                                 # nuevo
└── scripts/verificar-area-pasaporte.mjs                          # nuevo

infra/caddy/Caddyfile                        # dos rutas en `@area`
```

**Structure Decision**: la del área: servicio con la lógica, rutas finas, esquemas por audiencia y vistas del
panel que piden sus datos sin pasar por `SiteData`. `vinculos` no importa `clasificaciones`, que la llama;
`pasaporte` usa las dos.

## Complexity Tracking

Sin violaciones que justificar.
