# Implementation Plan: Cierre del Área Peñasagra

**Branch**: `025-cierre-area` | **Date**: 2026-12-24 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/025-cierre-area/spec.md`

## Summary

El área está construida; esta feature la deja lista para abrirse por partes y para operarla:

- **módulos**: el estado de cada sección vive en `ajustes_area` y lo aplica una dependencia por *router*, así que una
  escritura nueva queda protegida sin acordarse de ella;
- **datos personales**: un inventario en el código, del que salen la exportación, la limpieza diaria y las pruebas que
  obligan a declarar cada tabla nueva;
- **operación**: vuelta atrás con una orden, restauración en una base aparte que solo sustituye a la actual si vale, y
  dos órdenes de solo lectura (estado del área y configuración de Stripe);
- **comprobación**: matriz de autorización sobre todas las rutas, cinco recorridos de principio a fin, accesibilidad de
  todas las pantallas sacadas del código, y un límite al peso de la portada.

Decisiones técnicas en [research.md](research.md) (R1–R19).

## Technical Context

**Language/Version**: Python 3.13, TypeScript 5.9 con React 19.2 y bash 3.2 en los guiones.

**Primary Dependencies**: las de la 024. Ninguna nueva.

**Storage**: PostgreSQL 17, migración `0023_modulos` (7 columnas en `ajustes_area` y un motivo de omisión). Sin tablas nuevas.

**Testing**: pytest con PostgreSQL real; vitest; Playwright con axe; Mailpit; ensayo con HTTPS en un clon aparte.

**Target Platform**: Linux con Docker Compose. El ensayo, en macOS con dominios `.localhost`.

**Project Type**: aplicación web (`frontend/`, `backend/`), su servicio `worker` y sus guiones de operación.

**Performance Goals**: datos propios en menos de 5 s (SC-008); portada con un máximo de +2 % de JS y CSS comprimidos (SC-009).

**Constraints**:

- con todos los módulos abiertos, el área se comporta igual que en la 024;
- `/api/content`, `/media`, las URLs, la CSP, `globals.css` y `ajustes.css` no cambian;
- la limpieza no toca lo económico ni la auditoría;
- ningún ensayo toca el Docker local, su base ni el `crontab` de este equipo;
- no se despliega, no se activan cobros y no se inventan textos legales.

**Scale/Scope**: 10 historias; 1 operación nueva del corredor; 5 órdenes de operador; 1 pantalla del panel ampliada y 1 sección
nueva en el perfil; 7 guiones del navegador; 4 guiones del servidor.

## Constitution Check

| Principio | Cumplimiento | Estado |
|---|---|---|
| I · Preservación visual | La web pública no cambia (44 capturas idénticas). En el panel, solo «Ajustes del área», el resumen y un aviso en las secciones cerradas. El panel pasa a cargarse aparte: se ve igual y la portada pesa menos. Estilos en `area.css`. | ✅ |
| II · Persistencia real | El estado de los módulos lleva `version` y 409. La restauración se prueba tabla a tabla y archivo a archivo. | ✅ |
| III · Seguridad del administrador | Todas las rutas quedan clasificadas y probadas con cada sesión. La cuenta temporal `verificacion025` se retira al cerrar. | ✅ |
| IV · Compatibilidad | Migración aditiva, probada al subir y bajar sobre una base poblada. Lo que ya se usa sigue abierto (FR-019). La versión anterior funciona sobre la base nueva, y se ensaya. | ✅ |
| V · Verificable | Cada historia tiene su guion; el ensayo cubre instalar, actualizar, volver y restaurar. | ✅ |
| VI · Alcance | Aprobada por el propietario (P17, P46–P48). Sin funcionalidad nueva para las personas, salvo obtener sus datos. Lo que depende de la asociación queda marcado como pendiente. | ✅ |
| VII · Pagos y datos | Con la contratación cerrada siguen avisos, conciliación y pagos empezados. Nunca un cargo real. Conservación con plazo y baja comprobada en todas las tablas. | ✅ |

**Tras el diseño**: sin violaciones. Las diferencias con la ficha están en R19.

Cambios en `docs/socios/BASE_COMUN.md`, en el commit que los crea: §3 (módulos y salidas), §5 (límite de la exportación y plazos
de conservación), §6 (cabeza `0023`), §7 (limpieza diaria), §9 (matriz de autorización y accesibilidad) y §10 (módulos).

## Project Structure

### Documentation

```text
specs/025-cierre-area/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md, tasks.md
├── checklists/requirements.md, checklists/seguridad-privacidad.md
└── contracts/cierre.openapi.yaml, contracts/operacion.md, contracts/pantallas.md

docs/socios/
├── DATOS_PERSONALES.md      # nuevo: inventario, plazos y baja
├── COBROS_REALES.md         # nuevo: lista de comprobación
└── TRAZABILIDAD.md          # nuevo: caso de aceptación → prueba
```

### Source Code

```text
backend/
├── alembic/versions/0023_modulos.py          # nueva
├── app/services/modulos.py                   # nuevo: estados, textos y contratación cerrada
├── app/services/inventario.py                # nuevo: qué guarda cada tabla, plazos y qué se exporta
├── app/services/mis_datos.py                 # nuevo: archivo de datos propios
├── app/services/limpieza.py                  # nuevo: la limpieza diaria
├── app/services/restauracion.py              # nuevo: qué hacer con la cola tras restaurar
├── app/services/estado_area.py               # nuevo: lo que mira el operador
├── app/services/comprobacion_stripe.py       # nuevo: solo lectura
├── app/services/{ajustes_area,cuentas,lotes,avisos,correo,esquema,envios}.py
├── app/api/{deps_area,area_*}.py, app/schemas/area_avisos.py, app/cli.py
└── tests/test_modulos*.py, test_permisos.py, test_mis_datos.py, test_limpieza.py, test_huella_baja.py,
    test_inventario.py, test_restauracion.py, test_estado_area.py, test_comprobacion_stripe.py

frontend/
├── src/components/Site.tsx                                       # el panel, en carga diferida
├── plugins/peso-portada.ts                                       # el límite de peso, en cada construcción
├── src/area/{Area.tsx,lib/{sesion,textos,modulos}.ts,componentes/Modulo.tsx,pantallas/*}
├── src/components/admin/area/{Ajustes,AreaAdmin,Resumen}.tsx, AvisoModulo.tsx, lib/modulos.ts
├── src/styles/area.css
├── tests/area-modulos.test.tsx, tests/admin-modulos.test.tsx, tests/documentos-area.test.ts
└── scripts/verificar-recorrido-{membresia,pasaporte,comunidad,articulos,asociacion}.mjs,
    verificar-area-pantallas.mjs, verificar-area-modulos.mjs, verificar-limites.mjs, recorridos.mjs

infra/scripts/{backup,restore,verificar-copia,tareas,probar-tareas}.sh, comun.sh (nuevo), ensayo-area.sh (nuevo)
deploy.sh                                     # versión anterior, --volver, limpieza y módulos
```

**Structure Decision**: la del área. `modulos` solo sabe de estados y textos; quién puede hacer qué sigue en cada servicio. Lo
que obliga a declarar (rutas y tablas) está en el código y no en un documento, para que una omisión haga fallar las pruebas.

## Complexity Tracking

Sin violaciones que justificar.
