# Research: Feature 022 · Artículos exclusivos

Decisiones técnicas, con su motivo y lo que se descartó. Parte de los pagos (015), los reembolsos y la conciliación (016)
y el patrón de listado, ficha y editor del panel (018 y 021).

## R1 · Un socio, un artículo: la clave es la propia pareja

- **Decisión**: índice único parcial `(cuenta_id, articulo_id)` sobre los pedidos vivos (`pendiente_pago`, `confirmado`). La
  petición bloquea la cuenta, busca el pedido vivo y, si lo hay con la misma variante, lo devuelve (200); con otra, 409. Si
  no, lo crea (201).
- **Motivo**: P42. Con una unidad por artículo, repetir la petición es pedir lo que ya se tiene. El bloqueo ordena dos
  pestañas y el índice lo garantiza aunque la lógica falle.
- **Descartado**: `cantidad`, `maximo_por_socio`, `clave_solicitud` y `huella_solicitud` de la ficha. Resolvían la
  idempotencia y el cupo de un modelo con varias unidades; aquí serían columnas siempre iguales y otra forma de fallar.

## R2 · El precio viaja en línea a Stripe

- **Decisión**: `crear_sesion` acepta en `precio` una referencia de Stripe, como hasta ahora, o un
  `PrecioEnLinea(nombre, importe_centimos)`, que se traduce a `price_data`. El nombre es el del artículo con su variante.
- **Motivo**: los artículos cambian en cada campaña. Exigir un precio creado en Stripe por cada uno obligaría a la asociación a
  usar dos paneles y a copiar identificadores.
- **Comprobado** (2026-12-23, modo de pruebas): la clave restringida actual lo admite sin permisos nuevos; la sesión caduca a las
  24 h; 0,50 € es el mínimo (49 céntimos se rechaza) y un nombre de 250 caracteres cabe.

## R3 · Un pago de pedido es un pago más

- **Decisión**: `pagos.finalidad = 'pedido_articulo'`, admitida desde la 015, con `pedidos.pago_id` único. El pedido se crea con su
  pago en la transacción A; Stripe se llama fuera, y la C guarda la sesión. Las partes B y C salen de `pagos.iniciar` a
  `pagos.abrir_en_stripe`, que usan los dos.
- **Lo que ya funciona sin tocarlo**: el aviso firmado, la consulta del resultado, el recibo, anular un pago abierto, su
  caducidad y `revisar-pagos`: todo trabaja sobre `pagos`.
- **Lo que daba por hecho que todo pago es una cuota** y se corrige: `en_revision` (pagado sin anualidad), `concluir_cobro` (concede),
  los textos de `economia`, `_objetos_del_cobro` y `resincronizar` (un solo pago abierto por cuenta) y `anular_por_baja`.

## R4 · Del pago al pedido, en la misma transacción

- **Decisión**: cuando un pago deja de estar abierto sin cobro (anulado, caducado o no iniciado), el mismo punto que hoy descarta su
  renovación suelta su pedido: `expirado` si caducó, `cancelado` en lo demás. Cuando se cobra, `aplicar_cobro` registra el
  dinero y `pedidos.concluir_cobro` decide.
- **Motivo**: FR-016 y FR-019. Hay un único sitio por transición, así que el aviso, la página de resultado, la conciliación y el cierre
  no pueden discrepar.

## R5 · Un cobro confirma su pedido, salvo que haga falta una persona

| Situación al llegar el cobro | Pedido | Incidencia |
|---|---|---|
| Todo coincide y estaba pendiente | Confirmado | — |
| Estaba caducado o anulado, campaña sin cerrar y sin otro vivo | Confirmado | `pago_cerrado`, informativa |
| Estaba caducado o anulado, campaña cerrada u otro vivo | Sin confirmar | `pago_cerrado`: admitir o devolver |
| Importe, moneda, titular… no coinciden | Sin confirmar | La que corresponda (015) |
| Cuenta suspendida o de baja | Sin confirmar | `cuenta_no_activa` |

- **Motivo**: FR-035. Quien ha pagado a tiempo de encargarlo recibe su artículo; quien paga tras el corte no cambia un encargo ya hecho
  sin que alguien lo decida (US10). El detalle de la incidencia dice qué ha pasado con el pedido. No hace falta ningún tipo nuevo.
- **Admitir** exige el pago en `pagado`, motivo y que no haya otro vivo. No resuelve la incidencia: eso sigue siendo un acto aparte, con
  su nota, como en la 015.

## R6 · «En revisión» es pagado y sin lo que se pagaba

- **Decisión**: `VistaPago` lleva el pedido del pago y `cumplido`: concedió su anualidad o su pedido está confirmado. `en_revision`,
  «Estado en palabras» y el filtro del panel usan `cumplido`.
- **Motivo**: sin esto, toda compra correcta aparecería «Pagado · en revisión».

## R7 · Orden de bloqueo

- **Decisión**: cuenta → pago → campaña → pedido. La campaña, con `FOR SHARE` al pedir y al confirmar, y con `FOR UPDATE` al
  cerrar. El cierre no bloquea cuentas ni pagos mientras tiene la campaña.
- **Motivo**: es el orden de la 015 y la 016 con dos eslabones más. Un pedido no puede colarse mientras se cierra y dos socios no se
  esperan entre sí.

## R8 · Cerrar

- **Decisión**: por vueltas (tres como máximo).
  1. Con la versión comprobada, se listan los pagos abiertos de sus pedidos.
  2. Sin transacción abierta, cada uno se cierra en Stripe con `cerrar_en_stripe`: si se pudo, queda anulado; si resulta que ya estaba
     pagado, se aplica el cobro. Los que no llegaron a abrirse se anulan aquí.
  3. Con la campaña bloqueada: si queda un cobro en revisión, 409; si queda algún pedido pendiente, otra vuelta; si no, se marca el
     corte y se cierra.
- Un fallo de Stripe da 503 y la campaña sigue abierta; lo ya aplicado es correcto. Sin pagos que cerrar no se usa la pasarela.
- **Motivo**: FR-025 y FR-026. Un corte con gente pagando no es un corte.
- **Descartado**: un estado «cerrando» (otra situación que explicar y de la que recuperarse) y esperar a que caduquen solos (un día
  más para poder encargar). La administración ve cuántos hay antes de confirmar y puede esperar si quiere.

## R9 · El corte

- **Decisión**: `pedidos.en_corte`, nulo hasta el cierre, que lo fija en todos los de la campaña: verdadero si estaba confirmado. Ajuste
  es la diferencia: confirmado fuera del corte (+1) o en el corte y ya no confirmado (−1).
- **Motivo**: FR-026. Compararlo con las fechas de confirmación y de cierre fallaría cuando dos transacciones se cruzan.
- **Descartado**: guardar los recuentos al cerrar. Duplican lo que ya dicen los pedidos y no explican de quién es un ajuste.

## R10 · El fichero

- **Decisión**: `Artículo;Variante;Unidades del corte;Ajustes posteriores;Total`, UTF-8 con BOM, `;` y CRLF, con
  `membresia.celda_segura`. Solo con la campaña cerrada. En el orden de los artículos y de sus variantes; las variantes
  que ya no se ofrecen, al final. Agrupa por artículo, con su nombre actual.
- **Motivo**: FR-027. Antes del cierre las unidades se ven en la pantalla, pero un fichero provisional acaba en manos del proveedor.

## R11 · Lo que se acepta es lo que se ha leído

- **Decisión**: la petición lleva `version` del artículo y `condiciones_version` de la campaña. Si no son las vigentes, 409 y la
  pantalla vuelve a cargar la ficha. El pedido copia nombre, variante, modalidad, precio y el texto de las condiciones.
- **Motivo**: FR-011 y FR-014. Copiar el texto evita una tabla de versiones y lo conserva aunque la campaña se edite diez veces. Son
  unos kB por pedido.

## R12 · Correos

- **Decisión**: plantillas `pedido_confirmado` y `pedido_disponible`, encoladas en la transacción con `correo.encolar` y clave única
  `pedido:{id}:confirmado|disponible`. Salen a cualquier hora. A una cuenta de baja no se le escribe.
- **Motivo**: FR-031. No van por `avisos`, que es de la cuota, igual que la cancelación de una quedada (020). Deshacer una entrega o
  repetir un paso no vuelve a escribir a nadie.

## R13 · Historial en la auditoría

- **Decisión**: sin `pedidos_movimientos`. Cada cambio deja su fila en `auditoria` (`pedido.*`), con quién, cuándo, de qué estado a cuál
  y el motivo. El pedido guarda además `confirmado_en`, `disponible_en`, `entregado_en` y `cancelado_en`, que es lo que ve el socio.
- **Motivo**: la auditoría ya tiene actor y fecha, no se borra y tiene pantalla. Una tabla propia diría lo mismo dos veces.

## R14 · Pasos de preparación

- **Decisión**: una tabla de transiciones en `services/pedidos.py`: `reservado → en_produccion` (si la campaña fabrica) o `disponible`;
  `en_produccion → disponible`; `disponible → entregado`; `entregado → disponible` con motivo. La respuesta del panel trae los pasos
  válidos de cada pedido y la pantalla solo ofrece esos.
- **En bloque**: `POST /campanas/{id}/avanzar` con el estado y, si acaso, el artículo. Bloquea las cuentas (`FOR KEY SHARE`, por
  orden) y después los pedidos.
- **Descartado**: entregar en bloque. Es lo que demuestra que esa persona recogió lo suyo.

## R15 · Reembolsos y disputas

- **Decisión**: `economia` calcula igual el estado del pago y pregunta a `pedidos.por_reembolso` qué ha pasado. Total y sin entregar:
  anulado. Total y entregado, o parcial: no cambia. Siempre queda la incidencia `reembolso`, como en las cuotas (P30, P41). Una
  disputa no toca el pedido.
- Un reembolso total de un pedido sin confirmar también lo anula: es una de las dos salidas de la revisión.
- **Reembolso que falla después**: el pago vuelve a `pagado` y el pedido sigue anulado, así que queda en revisión y se puede admitir.

## R16 · Campaña visible

- **Decisión**: una sola condición SQL, `campanas.ofrecido_sql(ahora)`: abierta, `inicio <= ahora < fin` y `se_ofrece`. La usan el
  catálogo, la ficha y la petición. La situación que ve el panel (borrador, programada, abierta, plazo terminado, cerrada) se
  calcula con la misma hora.
- **Motivo**: FR-024: nada depende de un proceso programado.

## R17 · Borrador incompleto, abierta completa

- **Decisión**: en borrador solo el título es obligatorio. `abrir` devuelve en un solo mensaje todo lo que falta y un `CHECK` impide que
  una campaña fuera de borrador se quede sin ello. Borrar, solo un borrador, que nunca tiene pedidos.

## R18 · Baja

- **Decisión**: `dar_de_baja` anula en su transacción los regalos sin entregar de campañas sin cerrar. Tras el `commit`,
  `anular_por_baja` cierra en Stripe **todos** los pagos abiertos de la cuenta, no solo el de la cuota.
- Lo pagado y lo ya encargado se conserva, con el número de pedido y sin nombre (FR-046).

## R19 · Límite

- **Decisión**: `area:pedido:<cuenta>`, 20 por hora, para pedir y anular. Sustituye en las compras a `area:pago`.
- **Motivo**: FR-020. Un socio normal hace uno o dos pedidos por campaña.

## R20 · Pantallas y direcciones

- **Decisión**: catálogo, ficha y Mis pedidos, con dos pestañas («Catálogo» y «Mis pedidos»). El destino «Artículos exclusivos» del
  área deja de decir «Disponible próximamente». Caddy admite `/articulos-exclusivos`, `/articulos-exclusivos/{id}` y `/pedidos`.
- En el panel, «Campañas» y «Pedidos» después de «Ventajas». Una campaña es una sola pantalla: sus datos, sus artículos, sus unidades y
  el cierre.
- La página de resultado de un pago recibe `pedido` y, si lo hay, habla de él.

## R21 · Ventas aparte

- **Decisión**: `pagos.resumen_articulos` da al Resumen lo cobrado, lo devuelto, el neto y lo pendiente, con el filtro que lo
  reproduce, igual que `resumen_cuotas`, que no cambia porque ya filtra por finalidad. El filtro de Pagos gana «Artículos exclusivos».

## R22 · Rendimiento

- **Decisión**: índices de `pedidos` por `(cuenta_id, creado_en)`, `(articulo_id, estado_economico)` y el único parcial. Las unidades se
  cuentan con una sola consulta agrupada. Se mide con el volumen de SC-008.

## R23 · Diferencias con la ficha

| Ficha | Aquí | Motivo |
|---|---|---|
| `cantidad`, `maximo_por_socio`, `total_centimos` | No existen | P42 |
| `clave_solicitud`, `huella_solicitud` | No existen | R1 |
| `entregado_por`, `pedidos_movimientos` | Auditoría | R13 |
| `condiciones_version` en el pedido | El texto aceptado | R11 |
| `GET /campanas/{id}` y `GET /yo/pedidos/{id}` del corredor | No existen | Ninguna pantalla los necesita: el catálogo y Mis pedidos ya lo traen todo |
| `PATCH /campanas/{id}` con sus artículos | Un recurso por artículo, con su `version` | Editar un artículo no choca con editar otro |
| — | `se_ofrece`, borrar borradores y artículos sin pedidos | Un artículo mal creado o agotado tiene que poder quitarse |
| — | Avanzar en bloque, deshacer una entrega, anular un regalo desde el panel y admitir un cobro tardío | US8 y US10 con más de unos pocos pedidos |
