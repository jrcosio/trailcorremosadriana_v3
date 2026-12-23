# Implementation Plan: Artículos exclusivos

**Branch**: `022-articulos-exclusivos` | **Date**: 2026-12-23 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/022-articulos-exclusivos/spec.md`

## Summary

La asociación abre campañas con artículos gratuitos o de pago. Cada socio puede tener una unidad de cada uno, la sigue hasta
recogerla y la organización encarga las unidades exactas:

- `campanas`, `articulos` y `pedidos`; un índice único impide dos pedidos vivos del mismo socio y artículo;
- un regalo se confirma en una transacción, sin pasarela; una compra es un pago de la 015 con otra finalidad y se confirma solo con
  el cobro verificado;
- cerrar resuelve en Stripe los pagos a medias, fija el corte y permite exportarlo sin datos personales; lo que cambie después queda
  como ajuste;
- un reembolso total anula el pedido no entregado; un cobro fuera de tiempo queda a decisión de la administración si la campaña ya
  se cerró;
- dos correos: pedido confirmado y disponible para recogida;
- panel: «Campañas» y «Pedidos», y las ventas aparte de las cuotas.

Decisiones técnicas en [research.md](research.md) (R1–R23).

## Technical Context

**Language/Version**: Python 3.13 y TypeScript 5.9 con React 19.2.

**Primary Dependencies**: las de la 021. Ninguna nueva.

**Storage**: PostgreSQL 17, migración `0020_articulos` (3 tablas). Fotos, en `/media` como las demás imágenes públicas.

**Testing**: pytest con PostgreSQL real y la pasarela simulada; vitest; Playwright con axe; y Stripe en modo de pruebas.

**Target Platform**: Linux con Docker Compose.

**Project Type**: aplicación web (`frontend/`, `backend/`).

**Performance Goals**: con 20 campañas, 100 artículos y 5.000 pedidos, menos de un segundo por consulta (SC-008).

**Constraints**:

- solo el servidor confirma, con el cobro verificado, y una sola vez;
- los regalos no dependen de la pasarela ni de que los pagos estén activos;
- ningún pedido toca una anualidad, una renovación ni un aviso de la cuota;
- ni el fichero del proveedor ni Stripe reciben datos personales;
- `/api/content`, `/media` y `/api/upload` no cambian; `globals.css` y `ajustes.css` no se tocan; CSP sin cambios.

**Scale/Scope**: 10 historias; 5 operaciones nuevas del corredor y 16 del panel; 3 pantallas nuevas del área y 4 del panel; 5
ampliadas (inicio y navegación, Mis pagos, resultado, Resumen y Pagos del panel).

## Constitution Check

| Principio | Cumplimiento | Estado |
|---|---|---|
| I · Preservación visual | La web pública no cambia (44 capturas y 0 px en cabecera y pie frente a `antes-022`). En el área, el destino «Artículos exclusivos» pasa a enlazar. En el panel, dos entradas en la barra lateral y un bloque en el Resumen. Estilos en `area.css`. | ✅ |
| II · Persistencia real | PostgreSQL y Alembic. Campaña, artículo y pedido llevan `version` y 409. | ✅ |
| III · Seguridad del administrador | Lecturas con `requiere_admin`, escrituras con `requiere_escritura` y todo auditado. La cuenta temporal `verificacion022` se retira al cerrar. | ✅ |
| IV · Compatibilidad | Migración aditiva, probada al subir y bajar sobre una base poblada. Ninguna URL cambia; tres nuevas en el área. Los contratos de pagos solo ganan campos. | ✅ |
| V · Verificable | Recorrido completo en el navegador, sin Stripe y con Stripe en modo de pruebas. | ✅ |
| VI · Alcance | Ninguna campaña sembrada (FR-045). Las pruebas usan artículos ficticios que retiran. Sin carrito, envíos, existencias ni cupones. Condiciones, precios y plazos los escribe la asociación. | ✅ |
| VII · Pagos y datos | Página alojada por Stripe; confirma el backend con la firma; céntimos enteros. Lo ajeno da 404. Se conserva el historial económico tras la baja. | ✅ |

**Tras el diseño**: sin violaciones. Las diferencias con la ficha están en R23.

Cambios en `docs/socios/BASE_COMUN.md`, en el commit que los crea: §3 (situaciones de una campaña), §5 (`area:pedido`), §6 (cabeza
`0020` y orden de bloqueo) y §7 (pasarela con precio en línea, campañas y pedidos).

## Project Structure

### Documentation

```text
specs/022-articulos-exclusivos/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md, tasks.md
├── checklists/requirements.md, seguridad-privacidad.md, pagos.md
└── contracts/articulos.openapi.yaml, contracts/rutas-web.md
```

### Source Code

```text
backend/
├── alembic/versions/0020_articulos.py       # nueva
├── app/models/articulos.py                  # nuevo: Campana, Articulo, Pedido
├── app/services/campanas.py                 # nuevo: catálogo, edición, apertura, cierre, unidades y fichero
├── app/services/pedidos.py                  # nuevo: pedir, confirmar, anular, preparar, admitir y listados
├── app/services/pagos.py                    # `abrir_en_stripe`, despacho por finalidad, `cumplido`, ventas
├── app/services/{economia,conciliacion,cuentas}.py   # reembolsos de pedidos, varios pagos abiertos, baja
├── app/pagos/{pasarela,stripe}.py           # `PrecioEnLinea`
├── app/correo/{plantillas,ejemplos}.py      # `pedido_confirmado` y `pedido_disponible`
├── app/schemas/area_articulos.py            # nuevo: entradas y salidas de cada audiencia
├── app/schemas/area_pagos.py                # `pedido` en el resultado y en la ficha del panel
├── app/api/area_articulos.py, admin_area_campanas.py, admin_area_pedidos.py   # nuevos
├── app/main.py                              # rutas y etiquetas
└── tests/test_articulos_*.py, tienda.py

frontend/
├── src/area/lib/articulos.ts                                     # nuevo: tipos, textos y reglas de pantalla
├── src/area/componentes/{ProgresoPedido,PestanasArticulos}.tsx   # nuevos
├── src/area/pantallas/{Articulos,FichaArticulo,MisPedidos}.tsx   # nuevas
├── src/area/{Area.tsx,lib/{destino,textos,pagos}.ts}, pantallas/{ResultadoPago,MisPagos}.tsx
├── src/components/admin/area/{Campanas,FichaCampana,EditorArticulo,Pedidos,FichaPedido}.tsx, lib/articulos.ts   # nuevas
├── src/components/admin/area/{AreaAdmin,secciones,Resumen,Pagos,FichaPago}, lib/formato.ts
├── src/styles/area.css
├── tests/area-articulos.test.tsx                                 # nuevo
└── scripts/verificar-area-articulos.mjs                          # nuevo

infra/caddy/Caddyfile                        # direcciones del catálogo y de Mis pedidos
```

**Structure Decision**: la del área: servicio con la lógica, rutas finas y esquemas por audiencia. `campanas` no sabe de pagos salvo al
cerrar. `pedidos` usa `pagos`; `pagos` llama a `pedidos` en dos puntos (al cobrarse y al soltar un pago), con importación local, como ya
hace con `renovacion`.

## Complexity Tracking

Sin violaciones que justificar.
