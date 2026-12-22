# Implementation Plan: Quedadas: entrenamientos, inscripción y archivos privados

**Branch**: `020-quedadas` | **Date**: 2026-12-22 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/020-quedadas/spec.md`

## Summary

La administración designa organizadores, estos publican quedadas desde el móvil y los socios se apuntan:

- `quedadas` e `inscripciones_quedada`: apuntarse bloquea la fila de la quedada y cuenta las plazas, así que la
  última es de una sola persona;
- `designaciones_organizador`: quién convoca, con su historial, sin relación con la cuota;
- `archivos_privados`: los tracks van con un prefijo reservado que `/media` no puede servir, y cada descarga vuelve a
  preguntar a la quedada si esa persona puede;
- una sola regla decide qué quedadas existen para cada persona, y los nombres salen solo con consentimiento;
- cancelar conserva el listado y encola un correo por inscrito en la misma transacción;
- panel: «Quedadas», «Organizadores» y un bloque en el resumen.

Decisiones técnicas en [research.md](research.md) (R1–R21).

## Technical Context

**Language/Version**: Python 3.13 y TypeScript 5.9 con React 19.2.

**Primary Dependencies**: las de la 019. Ninguna nueva.

**Storage**: PostgreSQL 17, migración `0018_quedadas` (4 tablas). Archivos en el volumen `media` o en S3, con el
prefijo `privado/`.

**Testing**: pytest con PostgreSQL real y S3 simulado (moto); vitest; Playwright con axe.

**Target Platform**: Linux con Docker Compose.

**Project Type**: aplicación web (`frontend/`, `backend/`).

**Performance Goals**: con 500 quedadas y 10.000 inscripciones, menos de un segundo por consulta (SC-009).

**Constraints**:

- las plazas confirmadas nunca superan el aforo, con cualquier combinación de altas, ediciones y cancelaciones;
- un archivo privado nunca sale por `/media` ni por contenido público;
- ningún nombre sin consentimiento llega a otro corredor;
- `/api/content`, `/media` y `/api/upload` no cambian;
- `globals.css` y `ajustes.css` no se tocan; CSP sin cambios.

**Scale/Scope**: 10 historias, 10 rutas nuevas del corredor y 1 ampliada, 11 operaciones nuevas del panel y 1
ampliada, 8 pantallas nuevas y 3 ampliadas.

## Constitution Check

| Principio | Cumplimiento | Estado |
|---|---|---|
| I · Preservación visual | La web pública no cambia (44 capturas y 0 px en cabecera y pie frente a `antes-020`). En el área, el destino «Quedadas» del inicio y una frase en la baja. En el panel, dos entradas en la barra lateral y un bloque en el Resumen. Estilos en `area.css`. | ✅ |
| II · Persistencia real | PostgreSQL y Alembic. La quedada lleva `version` y 409. Los tracks sobreviven a reinicios y a una restauración. | ✅ |
| III · Seguridad del administrador | Lecturas con `requiere_admin`, escrituras con `requiere_escritura`, y todo auditado. La cuenta temporal `verificacion020` se retira al cerrar. | ✅ |
| IV · Compatibilidad | Migración aditiva, probada al subir y bajar sobre una base poblada. Ninguna URL cambia; cuatro nuevas en el área. `/api/content` y `/media`, idénticos. | ✅ |
| V · Verificable | Recorrido completo en el navegador: designar, crear, disputar la última plaza, cancelar y consultar. Concurrencia con conexiones reales. | ✅ |
| VI · Alcance | Nada sembrado (FR-051). Las pruebas usan cuentas y quedadas ficticias que retiran. Sin rutas, calendario, fotos ni textos de seguros o responsabilidad. | ✅ |
| VII · Pagos y datos | Sin pagos. El organizador no ve correos ni teléfonos; los demás, solo nombres abreviados con consentimiento. Lo ajeno da 404 y la baja libera plazas y quita el nombre. | ✅ |

**Tras el diseño**: sin violaciones. Las diferencias con la ficha están en R21.

Cambios en `docs/socios/BASE_COMUN.md`, en el commit que los crea: §5 (límites `area:plaza` y `area:archivo`), §6
(cabeza `0018` y orden de bloqueo), §7 (quedadas, organizadores y archivos privados) y §11 (el prefijo `privado/`).

## Project Structure

### Documentation

```text
specs/020-quedadas/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md, tasks.md
├── checklists/requirements.md, checklists/seguridad-privacidad.md
└── contracts/quedadas.openapi.yaml, contracts/rutas-web.md
```

### Source Code

```text
backend/
├── alembic/versions/0018_quedadas.py        # nueva
├── app/models/quedadas.py                   # nuevo: Quedada, InscripcionQuedada, DesignacionOrganizador
├── app/models/archivos_privados.py          # nuevo: ArchivoPrivado
├── app/storage/local.py                     # admite el prefijo `privado/`
├── app/services/archivos_privados.py        # nuevo: subir, adjuntar, soltar, borrar y limpiar
├── app/services/designaciones.py            # nuevo: designar, revocar y vigencia
├── app/services/quedadas.py                 # nuevo: visibilidad, agenda, plazas, edición y cancelación
├── app/services/cuentas.py                  # la baja
├── app/correo/{plantillas,ejemplos}.py      # `quedada_cancelada`
├── app/schemas/area_quedadas.py             # nuevo: entradas y salidas de cada audiencia
├── app/api/deps_area.py                     # `requiere_organizador`
├── app/api/archivos.py                      # `leer_subida`, compartida
├── app/api/area_quedadas.py                 # nuevo: corredor
├── app/api/area_archivos.py                 # nuevo: subida y descarga del corredor y del panel
├── app/api/admin_area_quedadas.py           # nuevo: quedadas y organizadores
├── app/api/{area_cuenta,admin_area_socios}.py   # `/yo` y resumen
├── app/{main,cli}.py                        # rutas, etiquetas y `limpiar-privados`
└── tests/test_quedadas_*.py, test_archivos_privados.py, test_organizadores.py

frontend/
├── src/area/lib/quedadas.ts                                      # nuevo: tipos, textos, validación y cuerpo
├── src/area/componentes/FormularioQuedada.tsx, InscritosQuedada.tsx   # nuevos
├── src/area/pantallas/Quedadas.tsx, FichaQuedada.tsx, EditorQuedada.tsx   # nuevas
├── src/area/Area.tsx, componentes/Destinos.tsx, pantallas/Perfil.tsx, lib/textos.ts
├── src/components/admin/area/
│   ├── Quedadas.tsx, FichaQuedada.tsx, Organizadores.tsx          # nuevas
│   └── AreaAdmin.tsx, secciones.ts, Resumen.tsx, lib/
├── src/styles/area.css
├── tests/area-quedadas.test.tsx                                  # nuevo
└── scripts/verificar-area-quedadas.mjs                           # nuevo

infra/caddy/Caddyfile                        # rutas del área y tamaño de las subidas
infra/scripts/{backup,verificar-copia}.sh    # cuentan y prueban también los privados
```

**Structure Decision**: la del área: servicio con la lógica, rutas finas, esquemas por audiencia y vistas del panel
que piden sus datos sin pasar por `SiteData`. `archivos_privados` no importa `quedadas`; `quedadas` lo usa para
adjuntar, y la ruta de descarga une las dos.

## Complexity Tracking

Sin violaciones que justificar.
