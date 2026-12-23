# Implementation Plan: Biblioteca de rutas

**Branch**: `021-rutas` | **Date**: 2026-12-23 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/021-rutas/spec.md`

## Summary

Los recorridos que el grupo repite se guardan una vez, con su track. Los socios los consultan y los descargan, y el
organizador crea una quedada eligiendo uno:

- `rutas`: datos, autor, enlace a Wikiloc y track, publicada o retirada, con `version`;
- la ven los socios vigentes y los organizadores; una sola función lo decide para el listado, la ficha y la descarga;
- el track usa los archivos privados de la 020, con su propia regla de permiso;
- al subirlo se calculan distancia, desnivel y perfil, y se guardan con el archivo;
- `quedadas.ruta_id` recuerda de qué ruta partió. Los datos los copia el formulario y el track, el servidor, en un
  archivo nuevo: a partir de ahí no comparten nada;
- panel: sección «Rutas», y el mismo selector al crear o editar una quedada.

Decisiones técnicas en [research.md](research.md) (R1–R18).

## Technical Context

**Language/Version**: Python 3.13 y TypeScript 5.9 con React 19.2.

**Primary Dependencies**: las de la 020. Ninguna nueva: el GPX se lee con `defusedxml`, que ya está.

**Storage**: PostgreSQL 17, migración `0019_rutas` (1 tabla y 2 columnas). Tracks en el prefijo `privado/`.

**Testing**: pytest con PostgreSQL real y S3 simulado (moto); vitest; Playwright con axe.

**Target Platform**: Linux con Docker Compose.

**Project Type**: aplicación web (`frontend/`, `backend/`).

**Performance Goals**: con 500 rutas y 500 quedadas, menos de un segundo por consulta (SC-007); un track de casi
10 MB, subido y calculado en menos de 10 s (SC-006).

**Constraints**:

- cambiar o retirar una ruta no cambia ninguna quedada, y al revés;
- un track nunca sale por `/media` ni a quien no puede ver la biblioteca;
- ningún nombre de autor sin consentimiento llega a un corredor;
- `/api/content`, `/media`, `/api/upload` y `/carreras` no cambian;
- `globals.css` y `ajustes.css` no se tocan; CSP sin cambios y sin peticiones a terceros.

**Scale/Scope**: 6 historias; 7 operaciones nuevas del corredor y 7 del panel; 8 ampliadas (alta, ficha y
edición de quedadas, y subida de archivos, en los dos ámbitos); 4 pantallas nuevas del área y 3 del panel; 4 ampliadas.

## Constitution Check

| Principio | Cumplimiento | Estado |
|---|---|---|
| I · Preservación visual | La web pública no cambia (44 capturas y 0 px en cabecera y pie frente a `antes-021`). En el área, una pestaña en la agenda, un bloque en el formulario y un enlace en la ficha de la quedada. En el panel, una entrada en la barra lateral. Estilos en `area.css`. | ✅ |
| II · Persistencia real | PostgreSQL y Alembic. La ruta lleva `version` y 409. | ✅ |
| III · Seguridad del administrador | Lecturas con `requiere_admin`, escrituras con `requiere_escritura`, y todo auditado. La cuenta temporal `verificacion021` se retira al cerrar. | ✅ |
| IV · Compatibilidad | Migración aditiva, probada al subir y bajar sobre una base poblada. Ninguna URL cambia; cuatro nuevas en el área. `/api/content`, `/media` y `/carreras`, idénticos. | ✅ |
| V · Verificable | Recorrido completo en el navegador: crear, filtrar, descargar, usar en una quedada, cambiar, retirar y consultar. | ✅ |
| VI · Alcance | Nada sembrado (FR-033). Las pruebas usan rutas ficticias que retiran. Sin mapa, fotos, valoraciones ni avisos sobre el estado de los caminos. | ✅ |
| VII · Pagos y datos | Sin pagos. El autor, abreviado y solo con consentimiento. Lo ajeno da 404. | ✅ |

**Tras el diseño**: sin violaciones. Las diferencias con la ficha están en R18.

Cambios en `docs/socios/BASE_COMUN.md`, en el commit que los crea: §2 (quién consulta la biblioteca), §3 (estados de
una ruta), §4.1 (alta y edición), §5 (copiar un track cuenta en `area:archivo`), §6 (cabeza `0019` y orden de
bloqueo) y §7 (rutas y análisis de los tracks).

## Project Structure

### Documentation

```text
specs/021-rutas/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md, tasks.md
├── checklists/requirements.md, checklists/seguridad-privacidad.md
└── contracts/rutas.openapi.yaml, contracts/rutas-web.md
```

### Source Code

```text
backend/
├── alembic/versions/0019_rutas.py           # nueva
├── app/models/rutas.py                      # nuevo: Ruta
├── app/models/{quedadas,archivos_privados}.py   # `ruta_id` y `analisis`
├── app/services/analisis_gpx.py             # nuevo: distancia, desnivel y perfil
├── app/services/rutas.py                    # nuevo: permiso, listado, ficha, edición, retirada y copia
├── app/services/archivos_privados.py        # admite `ruta`, analiza al subir y `copiar`
├── app/services/quedadas.py                 # `ruta_id`: elegir, conservar y enlazar
├── app/schemas/area_rutas.py                # nuevo: entradas y salidas de cada audiencia
├── app/schemas/area_quedadas.py             # `ruta_id` y `ruta`
├── app/api/area_rutas.py, admin_area_rutas.py   # nuevos
├── app/api/area_archivos.py                 # `?para=ruta` y permiso
├── app/main.py                              # rutas y etiquetas
└── tests/test_rutas_*.py, test_analisis_gpx.py, caminos.py

frontend/
├── src/area/lib/rutas.ts                                         # nuevo: tipos, textos, filtros, validación y cuerpo
├── src/area/componentes/{FormularioRuta,PerfilAltitud,SelectorRuta,FiltrosRutas}.tsx   # nuevos
├── src/area/componentes/{CampoTrack,BotonTrack}.tsx              # salen del formulario y la ficha de la quedada
├── src/area/pantallas/{Rutas,FichaRuta,EditorRuta}.tsx           # nuevas
├── src/area/{Area.tsx,lib/quedadas.ts,lib/destino.ts}, componentes/FormularioQuedada.tsx
├── src/area/pantallas/{Quedadas,FichaQuedada,EditorQuedada}.tsx
├── src/components/admin/area/{Rutas,FichaRuta}.tsx, lib/rutas.ts   # nuevas
├── src/components/admin/area/{AreaAdmin,secciones,FichaQuedada}, lib/{formato,quedadas}.ts
├── src/styles/area.css
├── tests/area-rutas.test.tsx                                     # nuevo
└── scripts/verificar-area-rutas.mjs                              # nuevo

infra/caddy/Caddyfile                        # direcciones de la biblioteca
```

**Structure Decision**: la del área: servicio con la lógica, rutas finas y esquemas por audiencia. `rutas` importa
`quedadas` (quién es la persona y qué quedadas ve); `quedadas` solo mira el modelo `Ruta`, sin importar su servicio.
`analisis_gpx` no sabe de rutas ni de la base.

## Complexity Tracking

Sin violaciones que justificar.
