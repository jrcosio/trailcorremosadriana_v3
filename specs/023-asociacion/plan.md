# Implementation Plan: Boletín, documentos y transparencia de la asociación

**Branch**: `023-asociacion` | **Date**: 2026-12-23 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/023-asociacion/spec.md`

## Summary

La administración escribe en el panel entradas del boletín, documentos y resúmenes económicos, y decide cuándo y quién los
ve. El socio los consulta en «Asociación», el quinto destino del área:

- `publicaciones`, con su tipo, audiencia, estado y `version`; `partidas_ejercicio`, los conceptos de un resumen;
- una sola función, `visible_sql`, decide el listado, los ejercicios, el resumen, el detalle, la foto y el PDF;
- el PDF y la foto son archivos privados de la 020. La foto se rehace al subirla: enderezada, reducida y sin metadatos;
- la vista previa usa la misma salida y el mismo componente que verá el socio;
- el reparto es un anillo SVG propio cuya leyenda es la tabla.

Decisiones técnicas en [research.md](research.md) (R1–R16).

## Technical Context

**Language/Version**: Python 3.13 y TypeScript 5.9 con React 19.2.

**Primary Dependencies**: las de la 022. Pillow 13 pasa a ser dependencia declarada: ya estaba instalada por ReportLab.

**Storage**: PostgreSQL 17, migración `0021_asociacion` (2 tablas). Archivos en el prefijo `privado/`.

**Testing**: pytest con PostgreSQL real y S3 simulado (moto); vitest; Playwright con axe.

**Target Platform**: Linux con Docker Compose.

**Project Type**: aplicación web (`frontend/`, `backend/`).

**Performance Goals**: con 500 publicaciones, menos de un segundo por consulta (SC-007).

**Constraints**:

- retirar corta el acceso en la siguiente petición, sin procesos ni memorias intermedias;
- quien no puede ver algo recibe lo mismo que si no existiera;
- ningún archivo sale por `/media`;
- `/api/content`, `/media`, `/api/upload`, `/noticias` y `/solidaridad` no cambian;
- `globals.css` y `ajustes.css` no se tocan; CSP sin cambios.

**Scale/Scope**: 8 historias; 3 operaciones nuevas del corredor y 8 del panel; 2 ampliadas (subida y descarga de
archivos); 2 pantallas nuevas del área y 3 vistas del panel.

## Constitution Check

| Principio | Cumplimiento | Estado |
|---|---|---|
| I · Preservación visual | La web pública no cambia (44 capturas y 0 px en cabecera y pie frente a `antes-023`). En el área, «Asociación» deja de decir «Disponible próximamente». En el panel, una entrada en la barra lateral. Estilos en `area.css`. | ✅ |
| II · Persistencia real | PostgreSQL y Alembic. La publicación lleva `version` y 409. | ✅ |
| III · Seguridad del administrador | Lecturas con `requiere_admin`, escrituras con `requiere_escritura`, y todo auditado. La cuenta temporal `verificacion023` se retira al cerrar. | ✅ |
| IV · Compatibilidad | Migración aditiva, probada al subir y bajar sobre una base poblada. Dos direcciones nuevas. `/api/content` y `/media`, idénticos. | ✅ |
| V · Verificable | Recorrido completo en el navegador: borrador, publicar, descargar, retirar y comprobar que el enlace ya no vale. | ✅ |
| VI · Alcance | Nada sembrado (FR-036): ni documentos ni importes. Las pruebas usan contenido ficticio, señalado como tal, que retiran. | ✅ |
| VII · Pagos y datos | Sin pagos. Importes en céntimos. Permiso comprobado en cada descarga; la foto, sin ubicación. | ✅ |

**Tras el diseño**: sin violaciones. Las diferencias con la ficha están en R16.

Cambios en `docs/socios/BASE_COMUN.md`, en el commit que los crea: §3 (tipos y categorías), §6 (cabeza `0021` y orden de
bloqueo) y §7 (publicaciones y fotos privadas).

## Project Structure

### Documentation

```text
specs/023-asociacion/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md, tasks.md
├── checklists/requirements.md, checklists/seguridad-privacidad.md
└── contracts/asociacion.openapi.yaml, contracts/asociacion-web.md
```

### Source Code

```text
backend/
├── alembic/versions/0021_asociacion.py      # nueva
├── app/models/publicaciones.py              # nuevo: Publicacion y PartidaEjercicio
├── app/services/fotos.py                    # nuevo: endereza, reduce y limpia una foto
├── app/services/publicaciones.py            # nuevo: visibilidad, sección, edición, publicación y retirada
├── app/services/archivos_privados.py        # usos `publicacion` y `foto`
├── app/schemas/area_asociacion.py           # nuevo: entradas y una salida por audiencia
├── app/api/area_asociacion.py, admin_area_publicaciones.py   # nuevos
├── app/api/area_archivos.py                 # `?para=` y permiso
├── app/main.py                              # rutas y etiquetas
├── pyproject.toml, uv.lock                  # Pillow, declarada
└── tests/test_asociacion_*.py, test_fotos.py

frontend/
├── src/area/lib/asociacion.ts                                    # nuevo: tipos, textos, anillo y peticiones
├── src/area/componentes/{Reparto,VistaPublicacion,BotonArchivo}.tsx   # nuevos
├── src/area/pantallas/{Asociacion,FichaPublicacion}.tsx          # nuevas
├── src/area/{Area.tsx,lib/textos.ts}
├── src/components/admin/area/{Publicaciones,FichaPublicacion,FormularioPublicacion,Partidas}.tsx, lib/publicaciones.ts   # nuevos
├── src/components/admin/area/{AreaAdmin,secciones}, lib/formato.ts, ../Admin.tsx
├── src/styles/area.css
├── tests/area-asociacion.test.tsx, tests/admin-publicaciones.test.tsx
└── scripts/verificar-area-asociacion.mjs                         # nuevo

infra/caddy/Caddyfile                        # las dos direcciones
```

**Structure Decision**: la del área: servicio con la lógica, rutas finas y esquemas por audiencia. `publicaciones` pregunta
a `membresia` quién es socio y a `archivos_privados` por sus archivos; ninguno de los dos sabe de publicaciones. `fotos` no
sabe de la base.

## Complexity Tracking

Sin violaciones que justificar.
