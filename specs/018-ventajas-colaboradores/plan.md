# Implementation Plan: Empresas colaboradoras y ventajas para socios

**Branch**: `018-ventajas-colaboradores` | **Date**: 2026-12-22 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/018-ventajas-colaboradores/spec.md`

## Summary

La asociación publica ventajas desde el panel y cada socio ve las suyas bajo el carnet:

- `fichas_colaborador` añade a un colaborador de la web lo que solo ve el área; `ventajas` cuelga de ella;
- una única regla en SQL decide si una ventaja se ve, y la usan el panel y el socio;
- el socio las recibe de `GET /api/area/yo/ventajas`, que comprueba la membresía en cada petición;
- quien no es socio ve una invitación fija, sin datos;
- panel: «Empresas y ventajas» con dos listados, la ficha, el editor con vista previa y dos números en el
  resumen;
- la web pública y `/api/content` no cambian.

Decisiones técnicas en [research.md](research.md) (R1–R20).

## Technical Context

**Language/Version**: Python 3.13 y TypeScript 5.9 con React 19.2.

**Primary Dependencies**: las de la 017. **Ninguna nueva.**

**Storage**: PostgreSQL 17. Migración `0016_ventajas`: 2 tablas.

**Testing**: pytest con PostgreSQL real y reloj explícito; vitest; Playwright con axe.

**Target Platform**: Linux con Docker Compose.

**Project Type**: aplicación web (`frontend/`, `backend/`).

**Performance Goals**: 100 empresas y 500 ventajas en menos de un segundo (SC-008).

**Constraints**:

- la visibilidad se calcula en cada consulta; sin caché ni estado guardado;
- un código solo sale hacia un socio vigente y elegible o hacia el panel;
- `entidades`, `/api/content` y la sección «Colaboradores» no cambian, salvo el 409 al borrar;
- `globals.css` y `ajustes.css` no se tocan; CSP y Caddy sin cambios.

**Scale/Scope**: 7 historias, 1 ruta del corredor, 10 operaciones nuevas del panel y 1 ampliada, 4 pantallas
nuevas y 2 ampliadas.

## Constitution Check

| Principio | Cumplimiento | Estado |
|---|---|---|
| I · Preservación visual | La web pública no cambia (44 capturas y 0 px en cabecera y pie frente a `antes-018`). En el área cambia el hueco de las ventajas que dejó la 014; en el panel, el Resumen y una entrada en la barra lateral. Estilos en `area.css`. | ✅ |
| II · Persistencia real | PostgreSQL y Alembic. Ficha, entidad y ventaja llevan `version` y 409. Una empresa nueva nace sin publicar y una ventaja, en borrador. | ✅ |
| III · Seguridad del administrador | Lecturas con `requiere_admin`, escrituras con `requiere_escritura`, y todo auditado. La cuenta temporal `verificacion018` se retira al cerrar. | ✅ |
| IV · Compatibilidad | Migración aditiva, probada al subir y bajar sobre una base poblada. Ninguna URL cambia. `/api/content`, idéntico con y sin ventajas. | ✅ |
| V · Verificable | Recorrido completo en el navegador: del alta de la empresa a la retirada de la ventaja. Las 72 combinaciones de visibilidad, probadas. | ✅ |
| VI · Alcance | Ninguna empresa ni ventaja sembrada (FR-035). Las pruebas usan datos ficticios que retiran. Sin planes de empresa (P17), canje, estadísticas ni avisos. | ✅ |
| VII · Pagos y datos | La condición de socio se deriva de la anualidad vigente en cada petición. Lo reservado no sale por la API pública. No se guardan datos personales nuevos de corredores. | ✅ |

**Tras el diseño**: sin violaciones. Las diferencias con la ficha están en R19.

Cambios en `docs/socios/BASE_COMUN.md`, en el mismo commit que los crea: §3 (estados de ventaja y tipos de
beneficio), §6 (cabeza `0016` y orden de bloqueo) y §7 (servicio de ventajas).

## Project Structure

### Documentation

```text
specs/018-ventajas-colaboradores/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md, tasks.md
├── checklists/requirements.md, checklists/seguridad-privacidad.md
└── contracts/ventajas.openapi.yaml, contracts/rutas-web.md
```

### Source Code

```text
backend/
├── alembic/versions/0016_ventajas.py        # nueva
├── app/models/ventajas.py                   # nuevo: FichaColaborador y Ventaja
├── app/schemas/area_ventajas.py             # nuevo: entradas y salidas de cada audiencia
├── app/services/ventajas.py                 # nuevo: la regla, el directorio, las empresas y las ventajas
├── app/services/entidades.py                # 409 al borrar un colaborador con ficha
├── app/services/fechas.py                   # `inicio_de_dia`; lo usan auditoria.py y avisos_panel.py
├── app/api/area_ventajas.py                 # nuevo: GET /api/area/yo/ventajas
├── app/api/admin_area_ventajas.py           # nuevo: panel
├── app/api/admin_area_socios.py             # bloque `ventajas` del resumen
├── app/main.py                              # rutas y etiquetas de los campos
└── tests/test_ventajas_*.py                 # migración, visibilidad, panel, concurrencia y privacidad

frontend/
├── src/area/componentes/Ventajas.tsx        # nuevo: directorio y vista previa
├── src/area/pantallas/Inicio.tsx            # directorio e invitación
├── src/area/lib/ventajas.ts, lib/textos.ts  # tipos, vigencia y textos
├── src/components/admin/area/
│   ├── EmpresasVentajas.tsx                 # nuevo: los dos listados
│   ├── FichaEmpresa.tsx, AltaEmpresa.tsx    # nuevos
│   ├── EditorVentaja.tsx                    # nuevo: editor y vista previa
│   ├── CampoImagen.tsx                      # nuevo: subir y quitar una imagen
│   └── AreaAdmin.tsx, secciones.ts, Resumen.tsx, FichaCuenta.tsx, lib/
├── src/styles/area.css
├── tests/area-ventajas.test.tsx             # nuevo
└── scripts/verificar-area-ventajas.mjs      # nuevo
```

**Structure Decision**: la del área: servicio con la lógica, rutas finas, esquemas por audiencia y vistas del
panel que piden sus datos sin pasar por `SiteData`.

## Complexity Tracking

Sin violaciones que justificar.
