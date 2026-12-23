# 022 · `articulos-exclusivos` — Campañas, pedidos y entrega

| | |
|---|---|
| Entrega | 4 · Artículos exclusivos |
| Depende de | 015 (pasarela de pago). Los reembolsos de un pedido se reflejan con lo construido en la 016 |
| Láminas | [07 · Artículos exclusivos](../imagen_mockup/07-articulos-exclusivos.png), [11 · Operaciones](../imagen_mockup/11-operaciones.png) («Artículos del club»), [12 · Editores](../imagen_mockup/12-editores.png) («Editar campaña», «Gestionar pedido») |
| Origen | Funcional §3 «Artículos exclusivos», §4 (entrega 4 y decisiones por campaña); técnica §4.5 (`exclusive_item_order`), §4.11 (campaña, pedido, confirmación, cierre), §7 (despacho por finalidad), §9.7, §10.2 (campañas y pedidos), §12 |
| Lectura obligatoria | [BASE_COMUN.md](../BASE_COMUN.md); ficha [015](015-pagos-stripe.md) §5 y §9 |

> **Decidido el 2026-12-23** (P39–P42 en `docs/referencia/DISCREPANCIAS.md`) y ya aplicado en esta ficha: un socio, **una unidad**
> de cada artículo, sin cantidades ni máximo configurable. Lo construido está en
> [`specs/022-articulos-exclusivos/`](../../../specs/022-articulos-exclusivos/spec.md); las diferencias con esta propuesta, en su
> `research.md` (R23).

## 1. Resumen y valor

La asociación ofrece a sus socios artículos físicos por campañas: una pulsera de regalo, una
sudadera de pago, unos calcetines. Decide **por artículo** si es gratuito o de pago. El socio lo
solicita o lo compra, sigue su pedido hasta la recogida, y la organización cierra la campaña con
las unidades exactas que tiene que encargar, sin datos personales en el fichero del proveedor.

## 2. Alcance

Incluye:

- `campanas`, `articulos` y `pedidos`.
- Catálogo, ficha de artículo y **Mis pedidos**.
- Solicitud gratuita (sin Stripe) y compra (con la pasarela de la 015, finalidad
  `pedido_articulo`).
- Variantes opcionales y una unidad de cada artículo por socio (P42).
- Cierre de campaña, conciliación de cobros pendientes, exportación de unidades confirmadas y
  registro de entregas.
- Panel: **Campañas** (editor de campaña y artículos), **Pedidos** (estado logístico) y
  exportación.

Fuera de alcance:

- Envío a domicilio, cálculo de portes y direcciones: la entrega es por recogida.
- Existencias en tiempo real: es un modelo de reserva por campaña, no de almacén.
- Carrito con varios artículos: cada pedido es de un artículo.
- Devoluciones y reembolsos desde el panel: se hacen en Stripe y la aplicación los refleja.
- Cupones y descuentos.

## 3. Actores

Socio vigente, antiguo socio (consulta sus pedidos) y administración.

## 4. Historias candidatas

| US | Prioridad | Historia | Prueba independiente |
|---|---|---|---|
| US1 | P1 | Como administrador creo una campaña con plazo y recogida, y sus artículos con nombre, foto, descripción, modalidad, precio y variantes. | Gratis exige precio cero y de pago exige importe positivo; se guarda en borrador y se abre. |
| US2 | P1 | Como socio veo el catálogo con foto, nombre y «Gratis» o el precio final, y en la ficha el plazo, la recogida y las condiciones. | Solo los artículos de campañas abiertas y en plazo. |
| US3 | P1 | Como socio solicito un artículo gratuito aceptando las condiciones. | Queda confirmado en Mis pedidos sin tarjeta ni Stripe, **también con los pagos desactivados**. |
| US4 | P1 | Como socio compro un artículo de pago eligiendo la variante, revisando el precio y pagando en Stripe. | El pedido queda pendiente hasta el cobro verificado y entonces aparece como reservado. |
| US5 | P1 | Como sistema no doy a un socio más de una unidad del mismo artículo. | Un reintento devuelve el mismo pedido; pedir otra variante responde 409; dos peticiones simultáneas dejan un solo pedido. |
| US6 | P1 | Como administrador cierro la campaña y exporto las unidades confirmadas por artículo y variante. | El CSV incluye regalos y compras una sola vez y no lleva datos personales. |
| US7 | P2 | Como socio sigo mi pedido desde la confirmación hasta la entrega. | Los estados logísticos se muestran en palabras; «En producción» solo si la campaña fabrica. |
| US8 | P2 | Como administrador actualizo el estado logístico de un pedido y registro la entrega. | Solo se admiten transiciones válidas; quedan actor y fecha. |
| US9 | P2 | Como antiguo socio sigo viendo mis pedidos, incluso pendientes de entrega. | No puede hacer pedidos nuevos. |
| US10 | P3 | Como administrador resuelvo un pago tardío tras el cierre y registro el ajuste. | El corte consolidado no cambia en silencio: el ajuste queda anotado. |

## 5. Reglas de negocio

Campaña y artículo:

- La campaña agrupa artículos y define el plazo de solicitud, la modalidad y el lugar de
  recogida y las condiciones (entrega, cancelación y, para compras, devolución).
- **Cada artículo** es gratuito o de pago, con independencia del resto. Una pulsera puede
  venderse y una sudadera puede regalarse.
- Variantes opcionales: solo se pide elegir si el artículo las tiene (una talla, un intervalo de
  números). Un artículo de modelo único se solicita directamente.
- Un socio puede tener **una unidad** de cada artículo (P42).
- Editar un artículo con pedidos no cambia los pedidos ya hechos (llevan su copia).

Pedido:

- Solo un **socio vigente**, dentro del plazo de una campaña abierta.
- Un pedido es una unidad de un artículo, con variante solo si se ofrece, y **copia** de nombre,
  modalidad, precio y condiciones aceptadas.
- Elegibilidad, plazo y unicidad se validan en una transacción **serializada para la pareja
  socio–artículo**. Un pedido confirmado o pendiente de pago ocupa la unidad; se libera si caduca,
  se anula o se devuelve.
- La propia pareja socio–artículo da la idempotencia: repetir la petición devuelve el mismo pedido.
- El socio anula solo los gratuitos, con la campaña abierta y en plazo (P39).
- Una devolución total en Stripe anula el pedido no entregado (P41).
- **Gratis**: «Solicitar gratis» → se confirma el pedido y se encola su aviso en una sola
  transacción, sin fila de pago ni llamada a Stripe.
- **De pago**: «Reservar y pagar» → el servidor fija el total, crea el pago y el Checkout; el
  pedido se confirma y se avisa al recibir el cobro verificado. El evento
  `checkout.session.completed` despacha según la finalidad del pago.
- Ningún pedido, gratuito o de pago, amplía la vigencia de la membresía.
- El socio consulta sus pedidos también después de caducar.

Estados (dos ejes independientes):

- Económico: `pendiente_pago` → `confirmado`, o `expirado` / `cancelado`. Un pedido gratuito
  nace `confirmado`.
- Logístico (solo con el económico confirmado): `reservado` → `en_produccion` (solo en campañas
  que encargan fabricación) → `disponible` (para recogida) → `entregado`. Con artículos ya
  disponibles se pasa de `reservado` a `disponible`. Cada cambio guarda actor y fecha.

Cierre y entrega:

- Al vencer el plazo se cierran las solicitudes nuevas y se concilian los pagos **iniciados en
  plazo**.
- El CSV de proveedor agrupa **cantidades confirmadas** de regalos y compras por artículo y
  variante. Sin nombres, correos ni números de socio.
- Los pagos tardíos se resuelven antes de consolidar el corte; los ajustes posteriores se
  registran.
- El registro de entregas permite comprobar si un socio ya recogió su artículo.

## 6. Modelo de datos (propuesta)

`campanas` — `id`, `titulo`, `descripcion`, `inicio`, `fin`, `recogida` (modalidad y lugar),
`recogida_fechas`, `condiciones`, `condiciones_version`, `fabricacion` (bool), `estado`
(`borrador`, `abierta`, `cerrada`), `cerrada_en`, `cerrada_por`, `version`, fechas.

`articulos` — `id`, `campana_id` (FK), `nombre`, `foto`, `descripcion`, `modalidad` (`gratis`,
`de_pago`), `precio_centimos` (`CHECK`: 0 si es gratis, positivo si es de pago), `variantes`
(lista ordenada; vacía si no hay), `orden`, `se_ofrece`, `version`, fechas.

`pedidos` — `id` (BigInt), `cuenta_id` (FK), `articulo_id` (FK `RESTRICT`), `articulo_nombre`,
`variante` (anulable), `modalidad`, `precio_centimos`, `condiciones`, `estado_economico`,
`estado_logistico` (anulable), `en_corte`, `pago_id` (FK, anulable), `confirmado_en`,
`disponible_en`, `entregado_en`, `cancelado_en`, `version`, fechas. Única parcial
`(cuenta_id, articulo_id)` mientras el pedido está vivo.

Historial logístico: la auditoría común.

Migración: `0020_articulos` (el número depende del orden real).

## 7. API

| Método y ruta | Acceso | Entrada → salida |
|---|---|---|
| `GET /api/area/campanas` | `requiere_socio` | Campañas abiertas con sus artículos |
| `GET /api/area/campanas/{id}`, `GET /api/area/articulos/{id}` | `requiere_socio` | Ficha con plazo, recogida, condiciones, variantes y mi pedido, si lo hay |
| `POST /api/area/yo/pedidos` | `requiere_socio`, escritura | `articulo`, `variante?`, versiones leídas, `acepta_condiciones` → gratis: `{pedido_id, modalidad, estado: confirmado}`; de pago: `{pedido_id, estado: pendiente_pago, pago_id, checkout_url}` |
| `GET /api/area/yo/pedidos`, `GET /yo/pedidos/{id}` | `requiere_cuenta` | Mis pedidos, también tras caducar |
| `GET`, `POST /api/admin/area/campanas`; `PATCH /campanas/{id}` | Panel | Campaña y artículos + `version` |
| `POST /api/admin/area/campanas/{id}/cerrar` | Panel, escritura, auditado | Conciliar y cerrar |
| `GET /api/admin/area/campanas/{id}/exportar` | Panel, auditado | CSV de unidades |
| `GET /api/admin/area/pedidos` | Panel | Filtros por campaña, artículo, estado y socio |
| `PATCH /api/admin/area/pedidos/{id}` | Panel, escritura | Transición logística + `version` |

El precio y la modalidad se derivan **siempre** del catálogo en el servidor.

## 8. Pantallas

- `/area-penasagra/articulos-exclusivos`: catálogo.
- `/area-penasagra/articulos-exclusivos/{id}`: ficha con **Solicitar gratis** o **Reservar y
  pagar**.
- `/area-penasagra/pedidos`: Mis pedidos, con la línea de progreso.
- El retorno del pago usa `/area-penasagra/pagos/resultado` (015) y lleva a Mis pedidos.
- `/admin/area-penasagra/campanas`, `/campanas/{id}`, `/pedidos`, `/pedidos/{id}`.

Divergencias de las láminas ya resueltas:

- **07**: la barra «Inicio, Artículos exclusivos, Mis pedidos, Ayuda» no existe. Los pasos
  «Confirmado / Pagado → En preparación → Lista para recoger → Recogida» se sustituyen por
  reservado → en producción (opcional) → disponible para recogida → entregado. El botón «Ver y
  reservar» lleva a la ficha, donde el botón es «Reservar y pagar». Los precios, las fechas y el
  formato «#TP-1028» son de muestra. El catálogo queda abierto a cualquier artículo físico.
- **11 «Artículos del club»**: el nombre es «Artículos exclusivos».
- **12 «Editar campaña»**: en la lámina la campaña tiene un único artículo; en realidad agrupa
  varios, cada uno con su modalidad. Faltan precio, plazo y descripción.
- **12 «Gestionar pedido»**: el rótulo «Inscripción / Merchandising» es erróneo; el desplegable
  de logística respeta las transiciones válidas.

## 9. Integración con el código existente

- Reutiliza de la 015: `Pasarela`, `services/pagos.py` (nueva finalidad `pedido_articulo`),
  `api/stripe_webhook.py` (despacho por finalidad), «Verificando el pago» y Mis pagos.
- Reutiliza `requiere_socio` (014), `services/correo.encolar` y `services/auditoria.registrar`.
- La foto de un artículo es una imagen pública como las demás (`/api/upload` y `/media`): el
  catálogo es reservado, pero la foto no es un dato sensible.
- Backend nuevo: `models/articulos.py`, `services/campanas.py`, `services/pedidos.py`,
  `api/area_articulos.py`, `api/admin_area_campanas.py`.
- La exportación reutiliza la protección frente a fórmulas de las exportaciones de la 014.

## 10. Seguridad y privacidad

- Un pedido ajeno responde 404.
- El fichero de proveedor no contiene datos personales.
- Ni el precio ni la modalidad llegan del navegador.
- El panel de administración muestra ventas de artículos **separadas** de las cuotas.

## 11. Aceptación

Caso de la técnica §12 que cierra: pedido duplicado o confirmación tardía (una pulsera gratis de
modelo único se confirma sin Stripe, incluso con los pagos deshabilitados; un reintento devuelve
el mismo pedido; una sudadera de pago exige su variante y la confirmación del cobro; el CSV
incluye ambas cantidades una sola vez; ningún pedido amplía la vigencia).

Del recorrido de la entrega 4: solicitar una pulsera gratuita sin talla y comprar una sudadera
con talla → comprobar ambas en Mis pedidos → cerrar la campaña → exportar las unidades
confirmadas → registrar la recogida.

Propios: límite exacto del plazo; un Checkout expirado libera la unidad; dos pestañas dejan un solo
pedido; un antiguo socio no puede pedir pero ve sus pedidos.

## 12. Configuración y operación

Sin variables nuevas. La conciliación de la 016 y el proceso periódico de la 017, si existen,
incluyen los pagos de pedidos.

## 13. Decisiones y datos pendientes

| Decisión | Respuesta |
|---|---|
| ¿Puede el socio cancelar un pedido gratuito? | Sí, mientras la campaña esté abierta y en plazo (P39). |
| ¿Y uno de pago ya cobrado? | No desde la web: se remite a la organización y se devuelve en Stripe (P39). |
| ¿Se avisa cuando se puede recoger? | Sí, con un correo con el lugar y las fechas (P40). |
| ¿Qué pasa con el pedido si se devuelve el dinero? | Se anula solo si no se ha entregado; si no, se avisa en el panel (P41). |
| ¿Cuántas unidades por socio? | Una de cada artículo (P42). |
| Identificador visible del pedido | El número interno, sin prefijo inventado. |
| ¿Tope total de unidades por artículo? | No en esta feature (modelo de reserva). |
| ¿Varias campañas abiertas a la vez? | Sí. |
| Caducidad de un pedido pendiente de pago | La del Checkout de Stripe. |

Pendiente de la asociación, **por cada campaña**: artículos, modalidad, variantes, plazos y
condiciones de entrega y cancelación; para las compras, las **condiciones de
devolución**. Son datos de operación: no bloquean el desarrollo.

## 14. Texto para `/speckit-specify`

```text
Feature 022 «articulos-exclusivos»: campañas de artículos para socios, pedidos y entrega.

La asociación ofrece a sus socios artículos físicos mediante campañas: una pulsera de regalo, una
sudadera de pago, unos calcetines o cualquier otro. Al publicar una campaña decide qué ofrece,
el plazo de solicitud, cómo y dónde se recoge y las condiciones, y para cada artículo, si es
gratuito o de pago y sus variantes opcionales (una talla, un intervalo de números). Un socio puede
tener una unidad de cada artículo.

El socio ve un catálogo con foto, nombre y «Gratis» o el precio final. En la ficha ve el plazo,
la recogida y las condiciones, y solo elige variante si el artículo tiene opciones. Para un
artículo gratuito pulsa «Solicitar gratis», acepta las condiciones y la solicitud queda
confirmada en Mis pedidos sin tarjeta, recibo ni paso por la pasarela. Para uno de pago elige la
variante si corresponde, revisa el precio y pulsa «Reservar y pagar»: el pedido queda pendiente
hasta que se confirma el cobro y entonces aparece como reservado. Cada pedido corresponde a un
artículo y conserva variante, modalidad, precio y condiciones aceptadas. Repetir la misma petición
no crea otro pedido. Ningún pedido
amplía la vigencia de la membresía. El socio sigue regalos y compras desde la confirmación hasta
la entrega, también cuando ya no es socio.

Al cerrar una campaña, la organización concilia los cobros pendientes y exporta las unidades
confirmadas por artículo y variante, regalos incluidos, en un fichero para el proveedor sin datos
personales. Gestiona el estado de cada pedido (reservado, en producción solo si se encarga
fabricación, disponible para recogida y entregado) y registra las entregas.

Detalle: docs/socios/features/022-articulos-exclusivos.md y docs/socios/BASE_COMUN.md.
```
