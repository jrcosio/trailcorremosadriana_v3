# Implementation Plan: Envíos masivos de correo desde el panel

**Branch**: `024-comunicaciones` | **Date**: 2026-12-23 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/024-comunicaciones/spec.md`

## Summary

La administración escribe un correo en el panel, elige a quién va, lo prueba y lo envía o lo programa. Sale por la cola que
ya existe, detrás de los correos de cuenta y de la cuota:

- `envios`, con su contenido, audiencia, estado y `version`; cada destinatario es una fila de `correos` con su `envio_id`;
- una sola expresión SQL, `audiencias.motivo_sql`, decide el recuento, los correos que se generan y si cada uno sigue
  procediendo justo antes de salir;
- un solo camino de salida: «Enviar» es programar para ahora. El `worker` empieza, reparte y termina los envíos, de 9:00 a
  21:00 y sin pasar de un ritmo por minuto;
- el enlace de baja se deriva de una clave que ya existe, no caduca y no necesita sesión.

Decisiones técnicas en [research.md](research.md) (R1–R18).

## Technical Context

**Language/Version**: Python 3.13 y TypeScript 5.9 con React 19.2.

**Primary Dependencies**: las de la 023. Ninguna nueva.

**Storage**: PostgreSQL 17, migración `0022_envios` (1 tabla; 3 columnas en `correos` y 1 en `ajustes_area`).

**Testing**: pytest con PostgreSQL real; vitest; Playwright con axe; Mailpit para los correos.

**Target Platform**: Linux con Docker Compose.

**Project Type**: aplicación web (`frontend/`, `backend/`) y su servicio `worker`.

**Performance Goals**: con 5.000 cuentas y 200 envíos, menos de un segundo por consulta (SC-008).

**Constraints**:

- los correos que ya existen se componen y salen igual que antes, byte a byte;
- ningún correo de un envío sale antes que uno de cuenta que ya pueda salir;
- ninguna dirección ni código de baja en registros, errores, auditoría o respuestas del panel;
- `/api/content`, `/media` y las URLs públicas no cambian;
- `globals.css` y `ajustes.css` no se tocan; CSP sin cambios.

**Scale/Scope**: 10 historias; 4 operaciones públicas de baja y 16 del panel; 1 página nueva del área y 3 vistas del panel;
1 ajuste y 1 variable de entorno.

## Constitution Check

| Principio | Cumplimiento | Estado |
|---|---|---|
| I · Preservación visual | La web pública no cambia (44 capturas y 0 px en cabecera y pie frente a `antes-024`). En el área, una explicación bajo la casilla del perfil. En el panel, una entrada en la barra, un bloque en Ajustes y una plantilla más en la lista. Estilos en `area.css`. | ✅ |
| II · Persistencia real | PostgreSQL y Alembic. El envío lleva `version` y 409. Un correo por persona y envío, garantizado por la base. | ✅ |
| III · Seguridad del administrador | Lecturas con `requiere_admin`, escrituras con `requiere_escritura`, y todo auditado. La cuenta temporal `verificacion024` se retira al cerrar. | ✅ |
| IV · Compatibilidad | Migración aditiva, probada al subir y bajar sobre una base poblada. Direcciones nuevas; las existentes, iguales. | ✅ |
| V · Verificable | Recorrido completo con Mailpit: redactar, probar, enviar, reiniciar el `worker`, darse de baja y comprobar que no llega el siguiente. | ✅ |
| VI · Alcance | Aprobada por el propietario (P17, P43–P45). Arranca sin envíos y sin texto legal inventado (FR-039). Todas las pruebas van al buzón de desarrollo. | ✅ |
| VII · Pagos y datos | Sin pagos. Consentimiento comprobado al enviar; baja sin contraseña; direcciones solo en la cola. | ✅ |

**Tras el diseño**: sin violaciones. Las diferencias con la ficha están en R18.

Cambios en `docs/socios/BASE_COMUN.md`, en el commit que los crea: §3 (estados, tipos y audiencias), §5 (límite de pruebas y
código de baja), §6 (cabeza `0022` y orden de bloqueo), §7 (envíos y prioridad de la cola) y §9 (variable).

## Project Structure

### Documentation

```text
specs/024-comunicaciones/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md, tasks.md
├── checklists/requirements.md, checklists/seguridad-privacidad.md
└── contracts/comunicaciones.openapi.yaml, contracts/comunicaciones-web.md
```

### Source Code

```text
backend/
├── alembic/versions/0022_envios.py          # nueva
├── app/models/envios.py                     # nuevo: Envio
├── app/models/{correo,avisos}.py            # columnas
├── app/services/audiencias.py               # nuevo: la regla de quién recibe
├── app/services/envios.py                   # nuevo: edición, estados y consultas del panel
├── app/services/salida_envios.py            # nuevo: lo que hace el `worker`
├── app/services/baja.py                     # nuevo: código del enlace y baja
├── app/services/{correo,ajustes_area,publicaciones}.py
├── app/correo/{plantillas,ejemplos,transporte}.py   # plantilla `envio`, párrafos con enlaces y cabeceras
├── app/schemas/area_envios.py               # nuevo
├── app/api/admin_area_envios.py, area_baja.py       # nuevos
├── app/core/{config,registros}.py, app/main.py, app/cli.py
└── tests/test_envios_*.py, test_baja.py

frontend/
├── src/area/pantallas/BajaComunicaciones.tsx                     # nueva
├── src/area/{Area.tsx,lib/textos.ts,pantallas/Perfil.tsx}
├── src/components/admin/area/{Comunicaciones,FichaEnvio,FormularioEnvio,ConfirmarEnvio,CorreoCompuesto}.tsx, lib/envios.ts
├── src/components/admin/area/{AreaAdmin,secciones,Ajustes,Plantilla}, lib/formato.ts, ../Admin.tsx
├── src/styles/area.css
├── tests/area-baja.test.tsx, tests/admin-envios.test.tsx
└── scripts/verificar-area-comunicaciones.mjs                     # nuevo

infra/caddy/Caddyfile                        # la página de baja
compose.yaml, .env.example                   # CORREO_MAX_POR_MINUTO
```

**Structure Decision**: la del área: servicio con la lógica, rutas finas y esquemas por audiencia. `correo` sigue siendo el
único que habla con el transporte; pregunta a `salida_envios` igual que ya pregunta a `avisos`. `audiencias` no sabe de
correos ni de envíos: responde quién recibe y por qué no.

## Complexity Tracking

Sin violaciones que justificar.
