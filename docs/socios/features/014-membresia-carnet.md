# 014 · `membresia-carnet` — Planes, anualidades, carnet y verificador

| | |
|---|---|
| Entrega | 1 · Cuenta y membresía |
| Depende de | 013 |
| Láminas | [02 · Carnet](../imagen_mockup/02-carnet.png), [04 · Verificación](../imagen_mockup/04-verificar.png), [09 · Gestión de socios](../imagen_mockup/09-gestion.png) (resumen, listado, ficha), [12 · Editores](../imagen_mockup/12-editores.png) («Editar plan») |
| Origen | Funcional §3 «Mi perfil, carnet y ventajas»; técnica §2, §4.2–§4.4, §4.8, §5, §9.1, §9.2, §9.4, §10.3 |
| Lectura obligatoria | [BASE_COMUN.md](../BASE_COMUN.md); ficha [013](013-area-cuentas.md) §6 y §7 |

## 1. Resumen y valor

Define **qué es ser socio**: dos modalidades (Base y Colaborador), un número estable, anualidades
de doce meses que no se solapan y un estado que se calcula en cada petición. El socio ve su
carnet con QR en el móvil y un comercio lo comprueba con una sola lectura. El administrador
gestiona socios y planes y, por la decisión P15, puede registrar una anualidad cobrada fuera de
Stripe o de cortesía.

Esta feature deja el dominio completo y comprobable **sin pasarela**: la vía de entrada es el
alta manual. La 015 añade el pago con Stripe sobre el mismo servicio.

## 2. Alcance

Incluye:

- `planes_socio` con Base y Colaborador sembrados **sin importe** (no contratables hasta que la
  asociación fije las cuotas).
- `socios` (identidad y número), `anualidades` (historial, con origen) y `carnets` (tokens).
- Servicio `services/membresia.py`: estado efectivo, concesión de anualidades con las reglas de
  fechas, suspensión, revocación. `requiere_socio` en `deps_area.py`.
- Carnet en Mi perfil: nombre, número, modalidad, estado en palabras, fin de vigencia, QR y la
  mención «Corremos por Adriana». Estados «Hazte socio» y «Renovar».
- Verificador público `/verificar/{token}` y su API, con cabeceras de privacidad y límite.
- Panel: **Resumen**, **Socios** (lista, filtros, ficha, exportar CSV), **Planes**, **alta manual
  o de cortesía**, revocar una anualidad, regenerar carnet, suspender y reactivar.

Fuera de alcance:

- Checkout, pagos, recibos y «Verificando el pago» → 015. Renovación automática → 016.
- Recordatorios y caducidad por correo → 017.
- Ventajas bajo el carnet → 018 (aquí queda el hueco con «Aún no hay ventajas publicadas»).
- Importación de socios previos: descartada (P16).
- Wallet e insignias: decisión posterior de la asociación.

## 3. Actores

Corredor verificado, socio vigente, antiguo socio, comercio (visitante) y administración.

## 4. Historias candidatas

| US | Prioridad | Historia | Prueba independiente |
|---|---|---|---|
| US1 | P1 | Como administrador registro una anualidad manual o de cortesía para una cuenta, con plan, origen, medio, importe y motivo. | La cuenta pasa a socio con el número siguiente, anualidad de doce meses y auditoría; el origen se ve en su historial. |
| US2 | P1 | Como socio veo mi carnet con mi número, modalidad, estado, vigencia y QR. | A 360 px se lee entero y el QR se puede ampliar; una cuenta gratuita ve «Hazte socio». |
| US3 | P1 | Como comercio escaneo el QR y sé al instante si el carnet está vigente. | Vigente: «Socio activo», nombre mínimo y vigencia. Caducado, suspendido, revocado o desconocido: «Membresía no activa», sin identidad. |
| US4 | P1 | Como sistema dejo de reconocer a un socio en el instante exacto en que vence su anualidad. | Con el reloj en `fin`, carnet y verificador ya no son válidos, sin ningún proceso periódico. |
| US5 | P2 | Como administrador busco y filtro socios, abro su ficha y exporto el filtro a CSV. | Totales y filtros coinciden con la base; el CSV neutraliza fórmulas de hoja de cálculo. |
| US6 | P2 | Como administrador suspendo o reactivo a un socio y regenero su carnet. | Suspender invalida carnet y permisos al momento; regenerar invalida el QR anterior. |
| US7 | P2 | Como administrador configuro los planes: nombre, descripción, importe, visibilidad y modalidades de renovación disponibles. | Cambiar el importe no altera anualidades ni pagos pasados. |
| US8 | P3 | Como administrador veo el resumen del área. | Socios activos, caducados, próximos a caducar (7 y 30 días), cuentas registradas y altas del periodo por origen, con enlace a su listado. |
| US9 | P3 | Como administrador corrijo un error revocando una anualidad con motivo. | La anualidad deja de contar, el historial la conserva y queda auditada. |

## 5. Reglas de negocio

**Tres conceptos separados**: estado de la cuenta, vigencia de la membresía y estado de pagos o
suscripción. Ninguno se deduce de otro.

Estado efectivo (calculado, nunca guardado como verdad):

| Estado | Condición |
|---|---|
| `sin_membresia` | La cuenta nunca tuvo una anualidad. |
| `pendiente` | Primer pago iniciado y aún sin confirmar (a partir de la 015). |
| `activa` | Existe una anualidad con `inicio ≤ ahora < fin`, no revocada, y el socio no está suspendido. |
| `caducada` | Tuvo anualidades y ninguna está vigente. |
| `suspendida` | Suspensión administrativa en vigor, aunque haya anualidad vigente. |

Anualidades:

- Intervalo `[inicio, fin)`: en el instante exacto de `fin` deja de estar vigente.
- `fin = inicio + 12 meses de calendario`, en UTC, ajustando al último día del mes de destino
  (del 29 de febrero se pasa al 28). Se prueban el límite exacto, fin de mes y año bisiesto.
- Alta: `inicio` = instante de la confirmación. Renovación con anualidad vigente: `inicio` = `fin`
  de la vigente (no se pierden días ni se solapan). Renovación tras caducar: `inicio` = ahora.
- Sin solapes para un mismo socio (restricción en base de datos) y sin dos anualidades para un
  mismo pago o factura.
- Las anualidades antiguas se conservan. Una revocación no borra: marca `revocada_en` y motivo.
- `conceder_anualidad` es el **único** punto que crea anualidades; bloquea la fila del socio (o
  de la cuenta, si aún no es socio) antes de calcular fechas.

Número de socio: se asigna al concederse la primera anualidad y no cambia nunca. Correlativo
desde 1 (P16), mostrado con cuatro cifras («0042»).

Alta manual (P15): origen `manual` (con medio `efectivo`, `bizum` o `transferencia` e importe
cobrado) o `cortesia` (importe 0). Motivo obligatorio, administrador y fecha registrados,
auditoría. Aplica las mismas reglas de fechas. En el panel y en los totales aparece como
«Registrada por administración», separada de Stripe.

Carnet:

- Token aleatorio, opaco y revocable, sin datos personales; en base de datos solo su huella. Un
  único carnet vigente por socio; regenerar revoca el anterior.
- El QR codifica la URL pública del verificador. El socio debe poder mostrarlo en cualquier
  dispositivo y en cualquier momento.
- El carnet muestra el estado en palabras y el fin de vigencia en fecha de Europe/Madrid.

Verificador:

- Siempre consulta la vigencia **actual**. Una captura antigua lleva a una comprobación al día.
- Vigente → «Socio activo — Asociación Peñasagra», nombre mínimo de cotejo (nombre e inicial del
  apellido) y vigencia.
- Caducado, suspendido, revocado o token desconocido → un único mensaje neutro, «Membresía no
  activa», **idéntico** en los cuatro casos y sin identidad.
- Servicio caído → «No se ha podido verificar» y **Reintentar**.

Planes: exactamente dos (`base`, `colaborador`); no hay «Nuevo plan». Un plan sin importe o sin
precio válido no se puede contratar y la pantalla lo explica. Cambiar un importe conserva los
históricos.

## 6. Modelo de datos (propuesta)

`planes_socio` — `id`, `codigo` (único: `base`, `colaborador`), `nombre`, `descripcion`,
`importe_centimos` (anulable), `moneda`, `visible`, `renovacion_manual`, `renovacion_automatica`
(disponibilidad de cada modalidad), `stripe_price_unico`, `stripe_price_recurrente` (anulables;
los usan la 015 y la 016), `version`, fechas.

`socios` — `id`, `cuenta_id` (FK `RESTRICT`, única), `numero` (único, `> 0`), `plan_id`,
`renovacion` (`manual`, `automatica`), `suspendido_en`, `motivo_suspension`, `version`, fechas.
La 016 añade los campos de suscripción.

`anualidades` — `id`, `socio_id` (FK), `plan_id`, `inicio`, `fin` (`CHECK fin > inicio`),
`origen` (`stripe`, `manual`, `cortesia`), `medio` (solo `manual`), `importe_centimos`,
`motivo`, `registrada_por` (FK a `administradores`, `SET NULL`), `pago_id` (único, anulable; la
FK la añade la 015), `revocada_en`, `motivo_revocacion`, fechas. Restricción de exclusión sobre
`(socio_id, tstzrange(inicio, fin))` para las no revocadas (extensión `btree_gist`). `CHECK`:
`manual` y `cortesia` exigen motivo; `cortesia` exige importe 0.

`carnets` — `id`, `socio_id` (FK), `token_hash` (único), `creado_en`, `revocado_en`. Índice único
parcial `(socio_id) WHERE revocado_en IS NULL`.

Contador del número de socio: fila única bloqueada en la misma transacción (sin huecos).

Migración: `0012_membresia`.

## 7. API

| Método y ruta | Acceso | Entrada → salida |
|---|---|---|
| `GET /api/area/planes` | `requiere_cuenta` | Planes visibles: nombre, descripción, importe, modalidades y `contratable` |
| `GET /api/area/yo` (ampliado) | `requiere_cuenta` | `membresia`: estado, número, plan, renovación, `vigente_hasta` |
| `GET /api/area/yo/carnet` | `requiere_socio` | Datos del carnet y QR |
| `GET /api/area/verificar/{token}` | Público, límite por IP | `{resultado: "activo", titular, valido_hasta}` o `{resultado: "no_activo"}`; siempre 200 |
| `GET /api/admin/area/resumen` | Panel | Indicadores con filtro temporal |
| `GET /api/admin/area/socios` | Panel | `q` (nombre, correo, número), `estado`, `plan`, `renovacion`, fechas de alta y vencimiento, paginación |
| `GET /api/admin/area/socios/exportar` | Panel, auditado | CSV del filtro |
| `GET /api/admin/area/socios/{id}` | Panel | Ficha: contacto, estado efectivo, anualidades, auditoría |
| `POST /api/admin/area/cuentas/{id}/anualidades` | Panel, escritura | `plan`, `origen`, `medio?`, `importe_centimos`, `motivo` → ficha del socio |
| `POST /api/admin/area/anualidades/{id}/revocar` | Panel, escritura | `motivo` |
| `POST /api/admin/area/socios/{id}/suspender`, `/reactivar` | Panel, escritura | `motivo`, `version` |
| `POST /api/admin/area/socios/{id}/carnet/regenerar` | Panel, escritura | → nuevo carnet; el anterior, revocado |
| `GET /api/admin/area/planes`, `PATCH /planes/{id}` | Panel | Campos del plan + `version` |

## 8. Pantallas

- `/area-penasagra` (socio): tarjeta de carnet, botón para ampliar el QR, hueco de ventajas.
  Cuenta gratuita: «Hazte socio» con lo que habilita la cuota. Caducada: «Renovar».
- `/verificar/{token}`: una sola pantalla de resultado, pensada para móvil, sin cabecera de
  navegación ni recursos externos.
- `/admin/area-penasagra` (resumen), `/socios`, `/socios/{id}`, `/planes`, `/planes/{id}`.

Divergencias de las láminas ya resueltas:

- **02**: «Socia n.º 0042» exige conocer el género, que no se guarda: se escribe «N.º de socio
  0042». Falta la mención «Corremos por Adriana», que es obligatoria. Los accesos «Ventajas»,
  «Comercio colaborador» y «Ver condiciones» son de la 018.
- **04**: el texto «Este socio no tiene una membresía activa» confirma que el token es de un
  socio: se usa el mensaje neutro. El botón «ASOCIACIÓN PEÑASAGRA» pasa a ser un enlace discreto
  a la web. Falta el estado «No se ha podido verificar» con Reintentar.
- **09**: la barra lateral es la real del panel con el grupo nuevo. El listado lleva además
  estado, alta inicial y tipo de renovación. La ficha añade el origen de cada anualidad y la
  acción de alta manual.
- **12 «Editar plan»**: la renovación no es una opción excluyente sino dos disponibilidades
  independientes, y hay dos referencias de precio (pago único y recurrente), que se activan en la
  015 y la 016.
- **10 «Planes y renovación»**: los importes «0 € / 150 €» y el botón «Nuevo plan» son
  inventados; no se usan.

## 9. Integración con el código existente

- Backend nuevo: `models/membresia.py`, `services/membresia.py`, `services/carnets.py`,
  `api/area_membresia.py`, `api/area_verificar.py`, `api/admin_area_socios.py`,
  `api/admin_area_planes.py`, `schemas/area_membresia.py`. Se amplía `deps_area.py`
  (`requiere_socio`) y el recurso `resumen` de la 013.
- Frontend: `src/area/pantallas/` (inicio con carnet, verificador), componente `Carnet`;
  `Site.tsx` gana `case 'verificar'`; panel en `components/admin/area/`.
- Infraestructura: regla de Caddy y cabeceras para `/verificar/*`; `RUTAS_NOINDEX`;
  `robots.txt`.
- Reutiliza: `services/auditoria.py`, `services/limites.py`, `services/fechas.py`.

## 10. Seguridad y privacidad

- El verificador no enumera: misma respuesta y mismo tiempo para token inexistente, revocado,
  caducado o suspendido. Límite persistente por IP.
- Página y respuesta del verificador con `noindex`, `no-store` y `Referrer-Policy: no-referrer`;
  sin analítica ni recursos de terceros; el token no se escribe en registros.
- El QR no contiene nombre, correo ni número de socio.
- Exportaciones solo desde el panel, auditadas, con protección frente a fórmulas (prefijo en
  celdas que empiecen por `=`, `+`, `-` o `@`).
- Reactivar no sustituye a un pago; el alta manual nunca se etiqueta como pago confirmado.

## 11. Aceptación

Casos de la técnica §12 que cierra:

- Usuario registrado sin pago: sin ventajas de socio.
- Vencimiento exacto: beneficios y QR dejan de valer sin esperar a ningún proceso.
- QR revocado, inválido o caducado: no devuelve una validación activa ni información sensible.
- Panel: totales y filtros coinciden con los registros; exportaciones autorizadas (parte de
  socios).
- Fechas de fin de mes y años bisiestos.

Propios: dos altas simultáneas para la misma cuenta crean un solo socio y un solo número; la
restricción impide anualidades solapadas; regenerar el carnet invalida el anterior al instante.

## 12. Configuración y operación

- `CARNET_SECRETO` si el token se deriva (ver §13). Sin valor en `.env.example`.
- Orden de operador `listar-socios` (opcional) para soporte.

## 13. Decisiones para `clarify` y datos pendientes

| Decisión | Recomendación |
|---|---|
| Cómo mostrar el mismo QR en varios dispositivos guardando solo la huella | Derivar el token con HMAC de un secreto del servidor y el identificador del carnet; no guardar el token cifrado. |
| Dónde se genera el QR | En el servidor, como SVG (una dependencia pura de Python), para no añadir librerías al navegador y cumplir la CSP. |
| ¿Puede el administrador crear la cuenta de un vecino que no se registra solo? | Sí: «Crear cuenta e invitar», que envía un enlace para fijar la contraseña (tokens de la 013). |
| ¿Puede el alta manual llevar una fecha de inicio anterior a hoy? | No: aplica las reglas de fechas; la fecha de cobro se anota como dato. |
| Nombre mostrado al comercio | Nombre e inicial del primer apellido. |
| Formato del número | Cuatro cifras con ceros a la izquierda. |

Pendiente de la asociación: **importes de Base y Colaborador** y **qué diferencia a cada
modalidad**. Sin ellos los planes quedan visibles y no contratables.

## 14. Texto para `/speckit-specify`

```text
Feature 014 «membresia-carnet»: planes, anualidades, carnet y verificador del Área Peñasagra.

La asociación tiene dos modalidades de socio, Base y Colaborador, de cuota anual. Una cuenta se
convierte en socio cuando se le concede su primera anualidad: recibe un número de socio estable y
correlativo y un periodo de doce meses. Las anualidades no se solapan, se conservan siempre y una
renovación anticipada empieza cuando termina la vigente. Tener cuenta no convierte a nadie en
socio. El estado (sin membresía, pendiente, activa, caducada o suspendida) se comprueba en cada
operación: en el instante exacto del vencimiento el socio deja de serlo, sin depender de ningún
proceso programado.

El socio ve en su perfil un carnet con su nombre, número, modalidad, estado en palabras, fin de
vigencia, un código QR y la mención «Corremos por Adriana», legible entero en un móvil de 360 px.
Una cuenta gratuita ve «Hazte socio» y una caducada, «Renovar». Un comercio escanea el QR y, con
una sola lectura y sin cuenta, ve «Socio activo» con el nombre mínimo para cotejar y la vigencia,
o «Membresía no activa» sin ninguna identidad si el carnet está caducado, suspendido, revocado o
es desconocido; si el servicio falla, «No se ha podido verificar» y Reintentar.

El administrador, desde el panel, ve un resumen del área, busca y filtra socios, abre su ficha
con el historial de anualidades, exporta el filtro, suspende o reactiva con motivo, regenera el
carnet y configura los dos planes. Además puede registrar una anualidad cobrada fuera de la
pasarela (efectivo, Bizum o transferencia) o de cortesía, con motivo obligatorio y auditoría,
que nunca se presenta como un pago confirmado por la pasarela (decisión P15). No hay socios
previos que importar: la numeración empieza en 0001 (decisión P16).

El pago con Stripe llega en la feature siguiente; hasta entonces los planes sin importe no se
pueden contratar y la pantalla lo explica.

Detalle: docs/socios/features/014-membresia-carnet.md y docs/socios/BASE_COMUN.md.
```
