# Área Peñasagra · Especificación técnica de desarrollo

Esta especificación define la ampliación de la aplicación existente. La [especificación funcional y el índice de mockups](./Area_Penasagra.md) describen las personas, las pantallas y los recorridos que deben superar la aceptación. Los contratos siguientes son objetivos de desarrollo, no endpoints ya desplegados.

## 1. Integración con el repositorio

| Pieza comprobada | Cambio requerido |
|---|---|
| React 19, TypeScript y Vite 8. `main.tsx` pasa la ruta a `Site`. La navegación usa enlaces y recarga completa. | Despachar los prefijos del área antes de cargar contenido público. Recuperar la sesión en cada entrada directa. Mantener el destino de retorno limitado a rutas internas del área. |
| `Admin.tsx` separa sección e identificador por segmentos. `frontend/src/lib/api.ts` lee la cookie CSRF administrativa. | Añadir una sección que delegue el resto de la ruta a sus vistas de socios. Parametrizar el cliente de escrituras por ámbito. El panel de demostración continúa aislado de las escrituras. |
| Caddy reenvía `/api/*` y `/media/*`. El build genera HTML estático, una plantilla de detalle y un 404 real. | Generar una entrada genérica sin datos con noindex para las rutas admitidas del área y del verificador, y resolverlas antes de la plantilla pública. Conservar 404 real para rutas desconocidas, sitemap público y tratamiento existente de /admin. |
| Python 3.13, FastAPI, Pydantic, SQLAlchemy síncrono, psycopg y PostgreSQL 17. Alembic llega a `0010_reglamento_contacto`. | Extender routers, modelos, esquemas y servicios en sus paquetes actuales. Añadir revisiones incrementales sobre la cabeza vigente, índices de consulta y restricciones de integridad. |
| `administradores` y `sesiones` están unidos por FK. `requiere_admin` acepta cualquier sesión administrativa válida. | Crear cuentas y sesiones de corredor separadas. Un registro público nunca inserta un administrador. Reutilizar primitivas de contraseña, caducidad, límites persistentes, Origin y CSRF. |
| `clasificaciones`, `resultados`, `carreras_edicion` y `ediciones` alimentan resultados públicos. Sustituir un CSV borra y reinserta filas. | Referenciar la clasificación existente, revisar enlaces al sustituir filas y condicionar las descargas a la versión publicada. |
| `entidades` ya distingue colaborador y patrocinador. Las noticias y los ficheros de /media se sirven públicamente. | Extender colaboradores mediante una ficha privada relacionada. Mantener boletín, actas y tracks privados fuera de las respuestas públicas y de la caché inmutable de /media. |
| Compose ejecuta web, api y db. El contacto es mailto. Las inscripciones y el dorsal usan destinos externos. | Incorporar pagos exclusivos del área, salida de correo transaccional y proceso periódico supervisado. Delimitar esta ampliación del principio VI en la documentación de la feature al implementarla. |

Fuentes de implementación: [arquitectura](../arquitectura.md), [constitución](../../.specify/memory/constitution.md), [modelo de resultados](../../backend/app/models/clasificaciones.py), [sustitución del CSV](../../backend/app/services/clasificaciones.py), [autorización actual](../../backend/app/api/deps.py), [entrega pública de archivos](../../backend/app/api/media.py) y [Caddyfile](../../infra/caddy/Caddyfile).

## 2. Alcance y reglas de negocio

- La pasarela de pago obligatoria será **Stripe**.
- Implementar Pasaporte para cuentas gratuitas verificadas como criterio propuesto. La asociación validará el acceso antes de publicar.
- Existirán dos modalidades de socio: Base y Colaborador. Los importes se definirán posteriormente.
- La membresía será anual: el periodo comienza con un pago confirmado o con el inicio del nuevo periodo pagado y termina doce meses después.
- El usuario podrá elegir entre **renovación manual** y **renovación automática anual mediante Stripe**. No realizar cobros recurrentes sin consentimiento explícito.
- Un socio activo podrá acceder a las ventajas y funcionalidades reservadas. La existencia de una cuenta no convierte automáticamente al usuario en socio.
- Cada pago y cada periodo de membresía deberán quedar registrados en base de datos.
- Se enviarán recordatorios automáticos de vencimiento/renovación por correo electrónico, incluido al llegar la fecha de caducidad cuando el periodo no se haya renovado.
- El administrador podrá controlar usuarios, socios, pagos, caducidades, renovaciones, empresas colaboradoras y descuentos desde el panel existente.
- Las empresas y ofertas publicadas por el administrador se mostrarán automáticamente en el Área Peñasagra, sin cambios de código ni nuevos despliegues.
- Las credenciales de Stripe, precios definitivos y configuración productiva serán facilitados por el responsable del proyecto cuando el agente los solicite. No inventarlos ni asumirlos como disponibles.

## 3. Arquitectura propuesta

### 3.1. Backend

Usar servicios con transacciones SQLAlchemy y esquemas de salida Pydantic específicos de cada audiencia. En handlers asíncronos, aislar I/O síncrono de base de datos, Stripe y almacenamiento siguiendo el patrón del backend. Los nombres de entidades del documento son lógicos.

| Componente | Responsabilidad |
|---|---|
| MembershipService | Estado, periodos y permisos de membresía. |
| MembershipPaymentService | Preparación del pago y aplicación idempotente de pagos confirmados. |
| StripeGateway | Cliente backend de Stripe Checkout, Billing y Customer Portal. |
| Router / stripe_webhook_handler | Recepción de eventos con firma verificada y procesamiento fiable. |
| MembershipRenewalService | Renovaciones y cambios de modalidad sin cargos duplicados. |
| MembershipNotificationService | Avisos transaccionales y registro de envíos. |
| PartnerOfferService | Publicación, vigencia y disponibilidad de ofertas. |
| Admin routers y dependencias de autorización | Operaciones de gestión según permisos. |

La cola duradera se implementará en PostgreSQL. Un proceso separado de Uvicorn reclamará trabajos con bloqueo de filas, plazo de posesión, reintentos limitados y registro de último éxito. Integrar el SDK oficial de Stripe en el backend y fijar sus versiones de paquete y API tras la prueba en sandbox.

### 3.2. Frontend (React)

- Añadir el botón **Área Peñasagra** a la barra superior y extender el despacho de rutas de Site con acceso propio de corredores.
- Incorporar las cinco secciones del documento funcional, mediante componentes y rutas coherentes con el estilo de la web.
- Reutilizar el cliente HTTP, sistema de estado, formularios, componentes, librerías de UI y estilos existentes. Usar tipos TypeScript en formularios y respuestas.
- El frontend solicita los datos a FastAPI y presenta los estados de usuario, membresía, pagos y permisos devueltos por la API. Las guardas de rutas son de navegación, no de seguridad.
- React inicia Checkout solicitando una URL de sesión al backend y redirige al usuario a Stripe. La pantalla de retorno consulta el estado de pago al backend. No almacenar claves secretas en el bundle ni aceptar estados de pago introducidos por el usuario.
- Integrar las pantallas de socios, cuotas, empresas y ofertas en el panel React de administración existente, con formularios, tablas paginadas, filtros y confirmaciones de acciones sensibles. Invalidar o refrescar el estado de las ofertas tras su edición; los socios consultan siempre datos persistidos, no un catálogo estático.

### 3.3. Flujo entre componentes

```mermaid
flowchart LR
    U[Socio - React] -->|API autenticada| A[FastAPI]
    AD[Administrador - React] -->|API autorizada| A
    A --> DB[(Base de datos existente)]
    A -->|Crea sesión| S[Stripe Checkout / Billing]
    U -->|Página alojada de pago| S
    S -->|Webhook firmado| A
    W[Proceso Python programado] --> DB
    W --> E[Proveedor de correo]
```

La fuente de verdad local para la vigencia es la base de datos, actualizada tras la verificación de Stripe; React nunca concede acceso por sí mismo.

## 4. Modelo de datos

Propuesta conceptual; emplear las claves y convenciones de la base de datos existente. Las fechas se almacenarán como instantes UTC y se mostrarán en Europe/Madrid. Los importes se representarán en unidades monetarias menores (céntimos), nunca en coma flotante.

### 4.1. Usuarios y perfiles

Crear cuentas de corredor con id, correo normalizado único, hash de contraseña, estado, versión y fechas. Guardar sesiones revocables y tokens de verificación y recuperación por propósito con hash, caducidad y consumo único. Al restablecer contraseña se invalidan las sesiones anteriores. Los formularios de recuperación y reenvío responden de forma uniforme. Asociar al perfil:

- Nombre, apellidos, correo y verificación del correo.
- Teléfono, tallas habituales opcionales, preferencias y consentimientos.
- Identificador de corredor verificado, solo si resulta necesario.
- Referencia a Customer de Stripe, única si está definida.
- Designación de organizador concedida desde administración con fecha, actor y revocación. La cuenta administrativa tiene su propio acceso.

La pertenencia activa a la asociación se comprobará por membresía vigente, no por una etiqueta estática de rol.

### 4.2. membership_plans

Catálogo configurable de modalidades:

- id, code (base, collaborator), name, description.
- amount_minor, currency (EUR), enabled.
- stripe_one_time_price_id, stripe_recurring_price_id, cuando estén configurados.
- Timestamps.

Los precios de Stripe deberán corresponder con sus modalidades y tipos de cobro. Si se cambia una cuota, conservar las referencias e importes históricos; no modificar retroactivamente cobros realizados. Dejar los planes sin posibilidad de compra si no hay precios válidos.

### 4.3. memberships

Identidad de socio y preferencias de renovación:

- id, user_id (único), member_number (único, asignado de forma segura), membership_plan_id.
- renewal_mode: manual | automatic.
- stripe_subscription_id (nullable, único).
- subscription_provider_status (nullable).
- cancel_at_period_end o preferencia de no renovación equivalente.
- suspended_at, suspension_reason, si procede.
- created_at, updated_at.

El número de socio se asignará al activarse por primera vez y se conservará en renovaciones. El estado actual y el vencimiento se obtendrán del periodo vigente; si se guardan como campos de consulta, serán proyecciones actualizadas de forma transaccional.

### 4.4. membership_periods

Historial de anualidades:

- id, membership_id, membership_plan_id.
- starts_at, ends_at, revocation_at (nullable).
- payment_id (único para un cobro de cuota).
- stripe_invoice_id (nullable, único cuando corresponda).
- created_at, updated_at.

El intervalo es [starts_at, ends_at): en el instante exacto de vencimiento el periodo deja de estar activo. No permitir solapamientos ni periodos duplicados para un mismo pago. Conservar los periodos antiguos.

### 4.5. payments

Registro de operaciones de pago:

- id, user_id, membership_id (nullable), membership_plan_id (nullable).
- purpose: membership_initial | membership_renewal | donation | exclusive_item_order, según vaya habilitándose cada módulo.
- renewal_mode o modalidad del pago cuando corresponda.
- amount_minor, currency, refunded_amount_minor.
- status: pending | processing | paid | failed | expired | cancelled | partially_refunded | refunded | disputed.
- provider: stripe.
- stripe_checkout_session_id, stripe_payment_intent_id, stripe_invoice_id (nullable; referencias únicas según corresponda).
- paid_at, failure_reason seguro y resumido, timestamps.

En pagos de suscripción no duplicar filas para una misma factura y su PaymentIntent, ni crear un periodo adicional por cada evento recibido. Una aportación voluntaria adicional que no sea una cuota no extenderá por sí sola el periodo de membresía.

### 4.6. stripe_webhook_events

Registro mínimo para auditoría y reprocesado:

- stripe_event_id (único), event_type, provider_object_id, livemode.
- received_at, processed_at, processing_status, attempts, last_error.

Persistir únicamente el contenido necesario o proteger y limitar la retención del payload si se necesita reprocesar. El evento no se marcará como completado hasta que la operación de negocio haya finalizado. No registrar secretos ni datos completos de medios de pago.

### 4.7. partner_companies y partner_offers

**Empresas colaboradoras:** usar FK única a entidades.id de tipo colaborador. Reutilizar nombre, logo y web. La ficha anexa añade descripción, contacto, dirección, orden y habilitación en el área. La publicación del logo en la web pública y la habilitación de beneficios se gestionan por separado. Archivar si hay ofertas referenciadas.

**Ofertas:** id, partner_company_id, title, description, benefit_type, benefit_value, conditions, starts_at, ends_at (nullable), enabled, display_order, timestamps.

Una empresa podrá tener varias ofertas. Campos opcionales: imagen, código promocional, ámbito, modalidad de socio elegible. No obligar a que todas sean descuentos porcentuales: permitir beneficios fijos, regalos o condiciones especiales.

### 4.8. membership_card_tokens

- id, membership_id, token_hash (único), created_at, revoked_at.
- Opcional: referencia a una copia cifrada del token si se necesita renderizar el mismo QR en distintos dispositivos.

El token deberá ser aleatorio, opaco y revocable; no incluir DNI ni correo. Generar un token nuevo invalidará el anterior. El QR siempre consultará la vigencia actual en el backend.

### 4.9. membership_notifications y audit_log

Registro de comunicaciones por socio y periodo:

- membership_id, membership_period_id, notification_type, due_at, status, sent_at, attempts, last_error.
- Restricción única de negocio (periodo + tipo de aviso; para incidencias de pago, pago + tipo).

Crear tablas de avisos y auditoría del área. Guardar acciones administrativas con actor, acción, entidad, fecha y motivo, evitando datos personales innecesarios.

### 4.10. Participaciones y reimportación

Guardar solicitud (cuenta, clasificación, edición/prueba, dorsal, comentario privado, estado, versión y resolución) y vínculo aprobado (cuenta, clasificación, resultado actual anulable, datos mínimos contrastados, versión de origen, revisor y fecha). Índice único parcial sobre resultado vigente. Una decisión concurrente sobre una solicitud resuelta devuelve conflicto. Al sustituir o retirar la clasificación, invalidar los enlaces afectados en la misma transacción; usar FK anulable con SET NULL para conservar el expediente. La nueva importación puede reutilizar un dorsal para otra persona. El revisor debe confirmar la nueva fila antes de recuperar estadísticas y diploma.

Consultar la carrera de la edición concreta. Contar ediciones distintas con posición oficial y finalización, sumar distancias y desniveles conocidos por participación. Para tiempos interpretables, calcular ritmo en segundos/km y redondear al presentar. Definir grupo de recorrido comparable por edición antes de mostrar mejor marca o evolución. Si la categoría dispone de un orden inequívoco, calcular su puesto sobre el conjunto publicado completo, con la política oficial de empates. No deducirlo de la página visible de resultados. La generación de PDF comprueba titularidad, publicación y vínculo en cada descarga.

### 4.11. Quedadas, campañas y publicaciones

| Recurso | Persistencia y transición |
|---|---|
| Quedada e inscripción | Organizador propietario, horario y límite de inscripción, plaza, nivel, aforo positivo opcional, datos del recorrido, adjunto y estado. Una inscripción por pareja cuenta/actividad. Bloquear la quedada antes de comprobar fecha, aforo y estado y confirmar en la misma transacción. Inscribirse o cancelar dos veces devuelve el estado actual. Reducir el aforo por debajo de inscritos devuelve conflicto. |
| Campaña y artículo | La campaña agrupa artículos y define plazo y recogida. Por artículo guardar nombre, foto, descripción, modalidad (gratis o de pago), precio en céntimos, variantes opcionales y máximo opcional por socio. Exigir cero para gratis e importe positivo para de pago. |
| Pedido | Una solicitud por artículo, con cantidad positiva, variante solo si se ofrece y copia de modalidad, precio, condiciones y versión aceptadas. Validar elegibilidad, plazo y límite acumulado de unidades por socio y artículo dentro de una transacción serializada para esa pareja. Los pedidos confirmados y pendientes de pago consumen cupo. Liberar pendientes al confirmar expiración o cancelación. |
| Confirmación | Idempotencia por cuenta y clave de solicitud. Repetir la misma petición recupera el mismo pedido y reutilizar la clave con otros datos devuelve 409. Para gratis, confirmar pedido y aviso en una transacción, sin fila de pago ni llamada a Stripe. Para de pago, fijar total en servidor, crear intento de Checkout y confirmar pedido y aviso al recibir el cobro verificado. |
| Cierre y entrega | Al vencer, cerrar nuevas solicitudes y conciliar los pagos iniciados en plazo. El CSV agrupa cantidades confirmadas de regalos y compras por artículo y variante opcional. Resolver pagos tardíos antes de consolidar el corte y registrar ajustes posteriores. Separar estado logístico de estado económico: reservado → en producción (opcional) → disponible para recogida → entregado. Registrar actor y fecha. |
| Contenido de asociación | Tipo (boletín, documento, resumen económico), ejercicio, título, cuerpo, importes aprobados por concepto, fechas, audiencia, borrador/publicado/retirado y versión. Aplicar el filtro de audiencia y publicación tanto a listados como al detalle y al fichero. |
| Archivo privado | Metadatos de tipo, tamaño, propietario o recurso y clave interna en registro separado de los archivos públicos. Adaptadores local y S3 con directorio/prefijo reservado. Autorizar el GET/HEAD en FastAPI, validar contenido con los límites existentes y servir con private, no-store. Excluir las claves privadas de /media y de las respuestas de contenido público. |

## 5. Ciclo de vida de una membresía

Separar tres conceptos: **estado de la cuenta del usuario**, **vigencia de la membresía** y **estado de pagos/suscripción**.

| Estado de membresía | Significado |
|---|---|
| Sin membresía | Usuario registrado que nunca ha adquirido una cuota. |
| Pendiente de activación | Primer pago iniciado, aún no confirmado. |
| Activa | Existe un periodo pagado, no revocado y vigente. |
| Caducada | No existe periodo vigente y el usuario ya fue socio. |
| Suspendida | Acceso bloqueado por una acción administrativa autorizada o incidencia, según política aprobada. |

Un cobro pendiente o fallido de renovación no quita el acceso a un periodo que ya está pagado. La desactivación de la renovación automática tampoco cancela el periodo abonado.

### Reglas de anualidad

- Alta inicial manual: starts_at = instante del pago confirmado; ends_at = starts_at + 12 meses calendario.
- Renovación manual anticipada: el nuevo periodo comienza al terminar el ya abonado, sin perder días ni solapar anualidades.
- Renovación manual tras caducidad: empieza cuando se confirma el nuevo pago.
- Para suscripciones automáticas, utilizar los límites del periodo efectivamente facturado por Stripe y confirmar su correspondencia con el plan anual; no sumar doce meses a la fecha de llegada del webhook.
- Para cuota manual, sumar doce meses calendario en UTC ajustando al último día del mes de destino. Probar el límite exacto y el 29 de febrero.
- Los permisos de socio deben verificar el instante de vencimiento y la no revocación en cada operación protegida. No depender de que el cron de caducidades haya ejecutado correctamente.
- No borrar el perfil, historial deportivo ni registros financieros al caducar o cancelar la membresía.

## 6. Stripe: implementación del flujo de pago

### 6.1. Configuración inicial sin credenciales

Implementar la integración en entorno de desarrollo y preparar variables en .env.example, sin valores reales. Ejemplo orientativo:

```dotenv
MEMBERSHIP_PAYMENTS_ENABLED=false
STRIPE_SECRET_KEY=
STRIPE_WEBHOOK_SECRET=
STRIPE_PRICE_BASE_ONE_TIME=
STRIPE_PRICE_BASE_ANNUAL=
STRIPE_PRICE_COLLABORATOR_ONE_TIME=
STRIPE_PRICE_COLLABORATOR_ANNUAL=
```

Adaptar las variables a las convenciones del repositorio backend; evitar dos fuentes contradictorias de precios. En una integración exclusivamente con Checkout alojado no es necesario exponer la clave publicable a React; si se necesita en el futuro, exponer únicamente esa clave mediante la configuración pública del framework utilizado. Guardar secretos exclusivamente en variables de entorno o gestor de secretos. No incluirlos en Git, Markdown, HTML, logs, capturas ni respuestas del agente.

Hasta disponer de credenciales de pruebas y precios configurados:

- Desarrollar modelos, interfaz, lógica de estados, recordatorios, permisos, panel de administración y tests con dependencias simuladas.
- Mostrar un estado controlado de pago no disponible cuando el entorno no esté configurado.
- No permitir una simulación desde un entorno público para hacerse socio sin pagar.
- No dar por completada la integración real hasta probarla con Stripe en modo test.

Al llegar a la integración efectiva, solicitar de forma segura los valores de pruebas, los identificadores de Price de cada modalidad y modalidad de renovación, y el secreto de firma del endpoint de pruebas. No solicitar un login ni datos de tarjetas. Los valores de producción se configurarán de manera separada tras aprobación del responsable.

### 6.2. Creación de Checkout

1. El usuario autenticado y con correo verificado selecciona modalidad de socio y renovación manual o automática.
2. FastAPI valida que el plan está habilitado, es compatible con el modo elegido y tiene un precio configurado.
3. Se comprueba que no hay otro Checkout o renovación activa incompatible con la operación.
4. El backend crea un registro local pendiente y prepara la sesión Stripe Checkout. El importe y el Price se obtienen del servidor, nunca del navegador.
5. Se usa una clave de idempotencia estable para la misma operación lógica, y metadatos mínimos (payment_id local, purpose, identificador interno). Conservar las referencias en base de datos.
6. El navegador se redirige a la página alojada por Stripe.
7. El retorno de éxito muestra una pantalla de confirmación o «Verificando el pago» hasta que el backend confirme el resultado real. El retorno cancelado no activa la membresía.

**Regla de seguridad:** ni una URL de éxito, ni un parámetro de la petición, ni una captura del recibo, ni un botón del frontend habilitarán una membresía.

### 6.3. Modalidad manual

Crear Stripe Checkout en modo payment con el precio de pago único correspondiente.

Tras confirmar el pago, aplicar el periodo de doce meses. El usuario podrá renovar desde su perfil cuando corresponda. En caso de renovación anticipada se conserva la fecha de inicio del siguiente periodo conforme a las reglas de anualidad.

No se crearán suscripciones automáticas ni obligaciones de cobro futuro en esta modalidad.

### 6.4. Modalidad automática

Crear Stripe Checkout en modo subscription con el precio anual recurrente correspondiente, previa aceptación explícita de la renovación recurrente, importe y condiciones.

Mantener sincronizada la referencia de suscripción y su estado. Conceder cada anualidad únicamente cuando se confirme la factura válida de esa anualidad y se identifique el pago correspondiente. No se concederán anualidades adicionales por recibir una actualización de suscripción.

Integrar Stripe Customer Portal o una operación backend equivalente autorizada para consultar datos de facturación, actualizar el método de pago y cancelar la renovación al final del periodo abonado. Configurar el portal para que no permita cambios de plan/cobros que no estén soportados por el dominio de membresía.

Si Stripe no logra cobrar la siguiente anualidad, registrar la incidencia, avisar al socio y no ampliar la vigencia. Se conservará cualquier periodo anterior aún válido. Si posteriormente se confirma el pago válido, reconciliar la nueva anualidad según el periodo facturado.

### 6.5. Cambio entre modos de renovación

El socio verá su modalidad actual y las acciones disponibles.

- Automática → manual: cancelar la renovación al fin del periodo, verificar la operación con Stripe y conservar el acceso hasta el vencimiento. No permitir un nuevo pago manual si existe un cobro automático programado para el mismo periodo sin resolver.
- Manual → automática: activar la suscripción al finalizar el periodo manual ya pagado, o durante el proceso de renovación siguiente. No iniciar una suscripción que cobre de inmediato y duplique la cuota ya abonada. Si el método adoptado requiere programación, validar su compatibilidad con Stripe y consentimiento expreso.
- Evitar dos suscripciones activas para el mismo usuario y procesar los cambios con bloqueo y comprobaciones de concurrencia.

Mostrar información inequívoca sobre la fecha del próximo cargo, cuándo termina el periodo y si se ha desactivado o está pendiente el cambio de renovación.

## 7. Webhooks, confirmación y reconciliación

Crear o reutilizar un endpoint POST de webhook público HTTPS en FastAPI. Recibir el objeto Request, leer el cuerpo original como bytes antes de deserializarlo y verificar la cabecera Stripe-Signature con el SDK oficial de Stripe y el secreto propio del entorno. No autenticar este endpoint con el JWT o cookie de los socios: su autenticación es la firma Stripe. Si hay middleware CSRF por el mecanismo de sesiones, excluir únicamente el webhook; las rutas autenticadas mantienen todas sus protecciones. Mantener el endpoint fuera de la navegación React y utilizar la URL pública del backend configurada en Stripe.

### Eventos a contemplar

| Evento de Stripe | Comportamiento |
|---|---|
| checkout.session.completed | Para pago único, verificar el cobro y despachar según su finalidad: confirmar el pedido de un artículo o aplicar la cuota correspondiente. Para suscripción, vincular referencias; la factura pagada gobierna la concesión del periodo. |
| checkout.session.async_payment_succeeded | Confirmar pago diferido si se admiten métodos asíncronos. |
| checkout.session.async_payment_failed | Registrar fallo sin conceder una cuota. |
| checkout.session.expired | Marcar la sesión pendiente como vencida; no invalidar un pago confirmado. |
| invoice.paid | Para una factura de cuota anual elegible, validar asociación, importe y periodo pagado; aplicar una anualidad una sola vez. No tratar facturas gratuitas ajenas a una cuota como pagos. |
| invoice.payment_failed | Registrar incidencia y enviar el aviso correspondiente. |
| customer.subscription.created / updated / deleted | Sincronizar la suscripción y las preferencias de renovación sin conceder anualidades por sí solas. |
| Eventos de reembolso y disputa aplicables | Actualizar el registro económico, abrir incidencia y aplicar la política de revocación aprobada cuando corresponda. |

Confirmar los nombres, formatos y versión de API concretos en la documentación de Stripe que use el proyecto. Utilizar solo los eventos necesarios para los medios de pago habilitados.

### Validaciones del servidor

- Firma y entorno (test/live).
- Identidad del Customer, pago local y pertenencia al usuario.
- Importes y moneda esperados, plan y finalidad correctos.
- Estado realmente abonado, incluidos pagos diferidos si están habilitados.
- Para facturas recurrentes, validar la suscripción y que la línea elegible corresponda al precio de la cuota y periodo facturado; separar ajustes, prorrateos u otros conceptos no equivalentes a una anualidad.
- Rechazar activaciones si existen discrepancias y enviarlas a revisión administrativa.

### Idempotencia y consistencia

- Registrar el evento y asegurar que cada stripe_event_id se procesa de forma segura.
- Usar además restricciones únicas de negocio sobre la sesión, el PaymentIntent o la factura y la relación periodo/pago. Diferentes eventos pueden referirse al mismo pago.
- En una transacción de base de datos, bloquear el registro pertinente, comprobar si ya se aplicó el pago, guardar el pago confirmado, crear el periodo si corresponde y actualizar la membresía.
- Registrar el evento como procesado únicamente si la transacción concluye. Insertar el aviso pendiente en la misma transacción y enviarlo después del commit.
- Si se procesa asíncronamente, asegurar persistencia duradera y recuperación de jobs pendientes antes de devolver 2xx. Alternativamente responder 2xx tras el commit y devolver error recuperable ante fallos transitorios.
- Admite reintentos, concurrencia y eventos desordenados: un fallo antiguo no puede convertir un pago confirmado en impagado; una actualización de suscripción no equivale a un pago. Si hay duda, consultar el estado actualizado en Stripe.
- Un evento inválido se rechaza; uno válido ya procesado será una operación sin efectos adicionales.

### Reconciliación

Crear un comando o script Python del propio proyecto, reutilizando sus servicios backend y su configuración, ejecutable de forma segura que revise operaciones pendientes antiguas, facturas, suscripciones y discrepancias. Consultará Stripe solo cuando sea necesario y reutilizará la misma lógica idempotente.

El administrador podrá consultar incidencias y solicitar una resincronización. No podrá marcar «pagado por Stripe» manualmente, fabricar una confirmación o editar el importe histórico. Cualquier excepción administrativa deberá tener un tipo, motivo y auditoría independientes, si la asociación autoriza esa posibilidad.

## 8. Correos automáticos y tareas programadas

La asociación debe disponer de comunicaciones transaccionales automáticas para reducir la gestión manual. Configurar un transporte transaccional para las altas, recuperación y avisos. Probar primero contra un buzón de desarrollo.

| Aviso | Cuándo se envía |
|---|---|
| Confirmación de alta | Tras el primer pago confirmado. |
| Confirmación de renovación | Tras confirmar una nueva anualidad. |
| Próximo vencimiento / próximo cargo | Propuesta inicial: 30, 7 y 1 día antes del fin del periodo o próximo cargo, según modalidad. |
| Membresía caducada | Al llegar o superar el vencimiento sin una anualidad posterior válida. |
| Pago automático fallido | Ante una incidencia de cobro, con enlace seguro para resolverla. |
| Renovación automática cancelada | Tras confirmar la cancelación, indicando hasta cuándo sigue activo. |

Los días de recordatorio serán configurables. Los de renovación manual incluirán un enlace a Mi perfil para iniciar Checkout; los de automática informarán de la fecha de cobro prevista y cómo gestionar la suscripción. Nunca afirmar que el cargo se ha efectuado antes de su confirmación. Si existe una siguiente anualidad ya pagada, omitir avisos de impago/caducidad que no correspondan.

Los correos incluirán la identidad del Trail Peñasagra, nombre del socio, fechas relevantes y acceso seguro a su área privada. No incluirán datos de tarjetas, DNI ni enlaces capaces de autorizar cobros sin autenticación.

### Programación de tareas en Python

- Exponer en app.cli un comando de ejecución por lote y programarlo desde un único timer del host que invoque Compose. Registrar la hora de la última ejecución correcta y alertar de retrasos.
- Proceso sugerido: `python -m app.jobs.process_membership_renewals`, ejecutado al menos cada hora, con los nombres adaptados al repositorio. Genera avisos debidos y detecta vencimientos; no realiza cobros directos.
- Proceso sugerido: `python -m app.jobs.reconcile_membership_payments`, para operaciones que requieran contrastar estados con Stripe. Evitar consultar todas las suscripciones innecesariamente.
- Enviar los mensajes mediante el servicio SMTP/proveedor de correo existente, usando un registro persistente de notificaciones como cola sencilla o la infraestructura de colas que ya tenga el backend. Confirmar los estados y reintentar de manera controlada.
- No utilizar FastAPI BackgroundTasks como único mecanismo de persistencia para avisos anuales, pagos o webhooks: esos trabajos deben sobrevivir reinicios, caídas y despliegues.
- Evitar duplicados mediante restricciones únicas de negocio por periodo/tipo, estados de envío y control de concurrencia; usar idempotencia del proveedor de correo si existe. No prometer entrega exactamente una vez por SMTP.
- Revalidar la vigencia antes de enviar un recordatorio pendiente, para no avisar de caducidad tras haber renovado.
- Si el scheduler estuvo caído, recuperar avisos esenciales pendientes sin enviar todos los avisos atrasados a la vez.
- Registrar resultado del job, último éxito y errores; mostrar incidencias al administrador.
- No iniciar un scheduler independiente en cada worker de Uvicorn/Gunicorn o cada réplica. Elegir un proceso programado externo o aplicar coordinación global mediante la base de datos, con recuperación de bloqueos abandonados y de tareas interrumpidas.
- Confirmar que el entorno de despliegue ejecuta el proceso periódico y, si existe, el worker supervisado. No basta con definir tareas en el código.

El plan de despliegue deberá incluir monitorización de fallos de los procesos y del correo. Configurar SMTP/proveedor, remitente y dominio posteriormente; probar envíos en staging a destinatarios de prueba.

## 9. Panel de administración: Área Peñasagra

Dentro del panel de administrador existente, incorporar una nueva sección denominada **Área Peñasagra**. No requerirá acceder directamente al Dashboard de Stripe para los controles habituales.

### 9.1. Dashboard

Indicadores calculados desde la base de datos:

- Usuarios registrados.
- Socios activos, caducados y pendientes de activación.
- Altas y renovaciones en el periodo seleccionado.
- Socios próximos a caducar (7 y 30 días).
- Importe bruto de cuotas confirmadas, reembolsos y total neto de reembolsos en el periodo; no confundirlo con el saldo liquidado por Stripe ni con el beneficio.
- Pagos pendientes, fallidos y operaciones con incidencias.
- Total de empresas activas y ofertas publicadas.
- Última ejecución correcta del scheduler y avisos pendientes o fallidos.

Añadir filtros temporales y enlaces a los listados correspondientes. No sumar aportaciones, ventas de artículos exclusivos y cuotas como si fueran un mismo concepto sin desglosarlos.

### 9.2. Usuarios y socios

Listado paginado con búsqueda por nombre, correo y número de socio, y filtros de estado, modalidad, renovación, fecha de alta y vencimiento.

Columnas: nombre, número de socio, modalidad, estado actual, alta inicial, fecha de vencimiento, tipo de renovación y último pago confirmado.

Ficha de detalle:

- Datos de contacto y perfil.
- Identidad del socio y estado efectivo de membresía.
- Historial de anualidades, pagos y recibos disponibles.
- Referencias de Stripe útiles para soporte (sin datos de tarjeta).
- Próxima fecha de vencimiento o renovación.
- Histórico de avisos y resultado de los envíos.
- Incidencias y acciones administrativas realizadas.

Acciones autorizadas: editar datos permitidos, reenviar aviso, resincronizar estado con Stripe, regenerar el QR, consultar historial, exportar CSV filtrado y suspender/reactivar el acceso con motivo y auditoría. Una reactivación administrativa no sustituye un pago. Las altas o periodos de cortesía sin Stripe requieren aprobación expresa y un concepto independiente, nunca «pago confirmado».

### 9.3. Cuotas y pagos

Listado específico de operaciones:

- Usuario, número de socio, plan y concepto.
- Tipo de renovación.
- Importe, moneda, fecha de creación y fecha de confirmación.
- Estado del pago, importe reembolsado y alertas.
- Identificadores de sesión, PaymentIntent o factura cuando correspondan.

Filtros por fecha, usuario, concepto, modalidad, estado e incidencias. Mostrar el historial completo aunque el socio haya caducado. Permitir exportación CSV con permisos y protección frente a fórmulas de hoja de cálculo.

Ofrecer acceso al detalle de Stripe o a los recibos disponibles según permisos y configuración; no denominar factura fiscal a un justificante sin comprobar su naturaleza. No ejecutar reembolsos desde el panel salvo implementación y autorización expresas posteriores.

### 9.4. Planes y configuración de membresía

Gestionar la visibilidad de los planes Base y Colaborador, descripción, precios configurados y disponibilidad de cada modalidad de renovación.

Los cambios de precios no modificarán pagos pasados ni suscripciones existentes de manera silenciosa. Los identificadores de Price deben verificarse frente a Stripe. La edición de secretos queda fuera del panel.

Permitir configurar días de aviso y revisar las plantillas de correo autorizadas. Cambios de condiciones comerciales que afecten a suscripciones activas exigirán un flujo específico aprobado.

### 9.5. Empresas colaboradoras

CRUD completo de empresas:

- Crear y editar nombre, logotipo, descripción, web, ubicación y contacto.
- Activar/desactivar o archivar.
- Ordenar su presentación.
- Gestionar ofertas relacionadas.

La subida de logotipos deberá validar el tipo, tamaño y almacenamiento. No permitir contenido activo arbitrario.

### 9.6. Ofertas y ventajas

CRUD de ofertas desde el mismo panel:

- Seleccionar empresa colaboradora.
- Título, descripción, descuento o ventaja y condiciones.
- Fecha de inicio, vencimiento opcional, visibilidad y orden.
- Posibilidad de limitar por modalidad, si procede.
- Vista previa y publicación/despublicación.

**Resultado automático:** las ofertas publicadas aparecerán en el directorio situado bajo el carnet de Mi perfil, sin desplegar la web. Solo serán visibles las ofertas que estén activas, dentro de su vigencia, asociadas a una empresa activa y accesibles para el tipo de membresía correspondiente. Las caducadas o despublicadas dejarán de mostrarse automáticamente.

Proteger las ofertas para socios en el servidor. Un usuario registrado no socio podrá ver una invitación a hacerse socio, pero no códigos o condiciones reservadas.

### 9.7. Otras funcionalidades administrativas

Implementar los módulos de operaciones de las láminas 11 y 12 con las entidades del apartado 4 y los contratos del apartado 10. En Clasificaciones se conserva el importador CSV existente y se añade acceso a las solicitudes de vinculación.

Reutilizar la infraestructura de pago para artículos de pago con finalidad exclusive_item_order. Las solicitudes gratuitas solo generan un pedido y su aviso. Ambas modalidades mantienen intacta la vigencia de la membresía.

## 10. Interfaz del socio y endpoints

### 10.1. Rutas frontend (React)

Añadir las rutas siguientes según las convenciones del router existente. Reutilizar la navegación y componentes actuales, con registro y login de corredor; el hosting o reverse proxy debe resolver correctamente los accesos directos a rutas React, sin interceptar las llamadas a la API.

| Ruta orientativa | Pantalla |
|---|---|
| /area-penasagra | Mi perfil y carnet; redirigir a login/registro si no está autenticado. |
| /area-penasagra/articulos-exclusivos | Catálogo de artículos exclusivos, detalle y pedidos gratuitos o de pago. |
| /area-penasagra/pasaporte | Historial deportivo y diplomas. |
| /area-penasagra/entrenamientos | Quedadas, inscripciones y tracks. |
| /area-penasagra/asociacion | Transparencia, noticias y documentos. |
| /area-penasagra/pagos/resultado | Resultado del retorno de Stripe; consulta real al backend. |
| /verificar/{token} | Verificación pública del carnet. |
| /admin/area-penasagra/... | Dashboard y módulos de administración. |

### 10.2. Endpoints backend (FastAPI)

Publicar estos contratos bajo /api en el mismo origen. Las rutas administrativas de empresas gestionan la ficha asociada a la entidad existente. Documentar los contratos de entrada/salida en OpenAPI mediante esquemas Pydantic, sin devolver entidades de base de datos completas ni campos privados.

| Método | Endpoint orientativo | Acceso |
|---|---|---|
| GET | /api/members/me | Usuario autenticado; datos propios, estado y vigencia. |
| PATCH | /api/members/me/profile | Usuario propietario; datos permitidos. |
| GET | /api/members/plans | Usuario autenticado; planes disponibles. |
| POST | /api/members/me/checkout | Usuario elegible. |
| GET | /api/members/me/payments | Usuario propietario; historial. |
| GET | /api/members/me/payments/{id} | Usuario propietario; estado de una operación. |
| POST | /api/members/me/portal | Usuario propietario y Customer válido. |
| POST | /api/members/me/renewal-mode | Usuario propietario; cambio validado. |
| GET | /api/members/me/offers | Socio vigente. |
| GET | /api/members/verify/{token} | Público, con limitación de peticiones. |
| POST | /api/stripe/webhook | Stripe mediante firma verificada. |
| GET | /api/admin/members/dashboard | Administrador autorizado. |
| GET | /api/admin/members | Administrador autorizado; búsqueda y filtros. |
| GET | /api/admin/members/{id} | Administrador autorizado; detalle. |
| GET | /api/admin/membership-payments | Administrador autorizado. |
| GET/POST | /api/admin/partner-companies | Administrador autorizado. |
| PATCH | /api/admin/partner-companies/{id} | Administrador autorizado. |
| GET/POST | /api/admin/partner-offers | Administrador autorizado. |
| PATCH | /api/admin/partner-offers/{id} | Administrador autorizado. |

El endpoint de Checkout aceptará el identificador de plan y el modo de renovación, no el importe, el user_id ni el estado de pago aportados por el cliente. Devolverá payment_id y checkout_url de la sesión creada. El endpoint de estado devolverá el estado confirmado y, si procede, el periodo vigente. El retorno de Stripe no concederá acceso: React mostrará «Verificando el pago» y consultará dicho endpoint hasta la confirmación, con un límite razonable de espera y alternativa para volver al perfil.

Los listados administrativos tendrán paginación, búsqueda y filtros en backend. Usar los códigos HTTP y formato de errores del proyecto. No tratar la ausencia de membresía como un error en el perfil: devolver el estado sin membresía y permitir iniciar un alta.

### Contratos adicionales por recorrido

Los sufijos de corredor de esta tabla cuelgan de `/api/members`; la gestión administrativa de `/api/admin`. Las fichas editables reciben `version` y la devuelven actualizada. Usar el formato de error JSON del proyecto, 401 por ausencia de sesión, 403 por permisos, 404 para recursos privados ajenos y 409 por conflicto de versión, aforo o estado. Listados con límite, desplazamiento, total y orden estable. Nunca enviar la lista completa de socios al navegador para filtrar.

| Actor y operación | Entrada → salida / regla |
|---|---|
| Cuenta · POST /accounts, /session, /session/logout, /email/verify, /email/resend, /password/request y /password/reset | Registro, acceso y recuperación. Verificación y reset consumen token con vencimiento. Login crea cookies de corredor. Solicitud de correo con respuesta genérica y límite de frecuencia. |
| Corredor · GET /me/passport, POST /me/claims, GET /me/claims, GET /me/results/{id}/diploma | Resumen + participaciones propias; solicitud de revisión devuelve id y estado; descarga autorizada en PDF. |
| Admin · GET /claims, PATCH /claims/{id} | Filtrar por estado; resolver con decisión, resultado, versión y motivo. Rechazar doble adjudicación. |
| Socio · GET /activities y /activities/{id}, PUT o DELETE /activities/{id}/me | Ficha con aforo e inscripción propia. Alta/baja devuelve recuento tras commit. Sesión del antiguo socio puede cancelar su propia plaza. |
| Organizador · POST /activities, PATCH /activities/{id}, GET /activities/{id}/participants | Aceptar solo responsables designados para crear y propietarios para gestionar. Cancelación con motivo. Administración usa rutas equivalentes en su propio ámbito. |
| Socio · GET /campaigns y /campaigns/{id}, POST /me/orders, GET /me/orders | Recibir artículo, variante opcional, cantidad y clave de idempotencia. Validar socio vigente y derivar modalidad y precio del catálogo en servidor. Gratis devuelve order_id, modalidad y estado confirmado. De pago devuelve order_id, estado pendiente, payment_id y checkout_url. La consulta de pedidos propios sigue disponible tras caducar. |
| Admin · POST/PATCH /campaigns (PATCH por id), POST /campaigns/{id}/close, GET /campaigns/{id}/export, PATCH /orders/{id} | Editar campaña, conciliar cierre, descargar lote y actualizar estado logístico. Comprobar transición y versión. |
| Socio · GET /association y /association/{id}, GET /files/{id} | Filtrar por ejercicio y audiencia. Revalidar autorización del recurso padre al descargar GPX, PDF o adjunto. |
| Admin · GET/POST /association, PATCH /association/{id}, GET/PATCH /membership-plans/{id}, GET /notifications | Publicar, retirar, configurar planes y revisar entregas. Reenvíos, resincronización, regeneración del QR y suspensión exigen POST autenticado y auditoría. |

Las rutas de cuenta en la web serán `/area-penasagra/acceso`, `/registro`, `/verificacion` y `/recuperar` bajo el mismo prefijo del área. Contratación e historial se abren en `/area-penasagra/membresia` y `/area-penasagra/pagos`. El detalle y el editor de quedadas y campañas se resuelven bajo su sección; las solicitudes de resultados y los artículos se abren dentro de Pasaporte y Asociación. En administración, el prefijo /admin/area-penasagra admite resumen, socios, pagos, planes, ventajas, avisos, vinculaciones, quedadas, campañas y publicaciones. Cada sección usa el patrón lista → ficha o editor del panel. Véase el índice visual del documento funcional.

### 10.3. Comportamiento visual y verificador público

En Mi perfil se mostrarán carnet, modalidad, estado, fechas, tipo de renovación, historial de pagos y ofertas. Incluir estados de carga, error y pago pendiente; nunca mostrar «pagado» antes de la confirmación backend.

El verificador público React consultará a FastAPI y mostrará «Socio activo — Asociación Peñasagra» o un mensaje de no vigencia, nombre del socio únicamente cuando sea necesario y un identificador parcialmente enmascarado si procede. Ante token revocado/inválido, devolver un mensaje neutral sin enumerar usuarios. Evitar indexación pública, almacenamiento en caché y exposición del token en logs, analítica o referers externos. Configurar las cabeceras de privacidad tanto en la página como en la respuesta API. No precargar recursos externos en dicha pantalla que puedan divulgar la URL.

## 11. Seguridad, integridad y permisos

- Reutilizar las primitivas de seguridad del panel con sesiones específicas de corredor; comprobar autorización en servidor en todas las rutas y operaciones, no solo ocultar botones.
- Roles: usuario, organizador, administrador; la condición de socio activo se deriva de la vigencia.
- Verificar correo antes de iniciar pagos.
- Mismo origen a través de Caddy. Cookies específicas penasagra_socio (HttpOnly) y penasagra_socio_csrf, SameSite restrictivo y Secure en producción. En escrituras comprobar origen, sesión y cabecera CSRF en ese orden. Aplicar también control de propiedad y límites persistentes a registro, correo, acceso y verificación pública.
- La web no manejará directamente números de tarjeta ni CVC; usar Stripe Checkout alojado.
- No incluir DNI completo ni email en páginas públicas, tokens o metadatos de Stripe.
- No almacenar secretos o información sensible en logs.
- Mantener historiales de pagos y periodos aunque cambie la modalidad.
- Auditar operaciones administrativas sensibles y limitar acceso a exportaciones.
- Definir conservación y supresión de información personal conforme a las obligaciones aplicables, sin borrar datos económicos que deban conservarse.
- Validar y proteger ficheros, GPX, PDF y logotipos; controlar visibilidad según lo definido en el documento funcional.

Antes de publicar, la asociación validará condiciones de socio, renovaciones, aportaciones, privacidad, devoluciones y obligaciones documentales con los responsables correspondientes. Este documento no fija una política jurídica o fiscal.

## 12. Pruebas y criterios de aceptación

Usar pytest contra PostgreSQL real para migraciones, restricciones y concurrencia. Vitest cubre formularios y estados. Playwright recorre las entradas directas detrás de Caddy, incluidos 360 px y escritorio. Verificar teclado, foco en errores y diálogos, anuncios de estado y contraste con las herramientas de accesibilidad del proyecto.

| Caso | Resultado esperado |
|---|---|
| Usuario registrado sin pago | No tiene ventajas de socio; puede consultar su historial deportivo. |
| Primer pago manual confirmado | Pago persistido, periodo anual, número de socio y carnet activos; correo de confirmación. |
| Primer pago automático confirmado | Factura y suscripción vinculadas; una sola anualidad activa. |
| Checkout cancelado, pendiente o rechazado | No se concede acceso; se registra el estado correspondiente. |
| Retorno de éxito falsificado | No activa la membresía. |
| Webhook sin firma válida | Rechazado. |
| Duplicados y eventos desordenados | No duplican pagos, periodos ni avisos; no degradan indebidamente el estado. |
| Importe o propietario no coincidente | Sin activación; incidencia registrada. |
| Renovación manual anticipada | Conserva los días ya pagados. |
| Renovación automática pagada | Nuevo periodo correcto basado en la factura. |
| Cobro automático fallido | Aviso de incidencia; no amplía vigencia. |
| Cancelación de renovación | No hay nuevo cargo automático; acceso hasta vencimiento. |
| Cambio de modo | No crea dos cobros por el mismo periodo. |
| Vencimiento exacto | Beneficios y QR dejan de ser válidos sin esperar al scheduler. |
| Recordatorios | Se generan en las fechas configuradas sin repetir cada ejecución. |
| Renovación antes de aviso encolado | No envía un aviso de caducidad incorrecto. |
| Reembolso/disputa | Pago actualizado y acción según política aprobada, con auditoría. |
| Oferta publicada | Aparece en el perfil de socios elegibles sin nuevo despliegue. |
| Oferta desactivada/caducada o empresa inactiva | No aparece en el directorio. |
| Acceso a otro pago o panel por un socio normal | Denegado. |
| QR revocado, inválido o caducado | No devuelve una validación activa ni información sensible. |
| Panel del administrador | Totales y filtros coinciden con registros y estados reales; exportaciones autorizadas. |
| Credenciales ausentes | Funcionalidad no configurada de manera controlada, sin cobros ni altas ficticias. |

| Caso de integración con la web | Evidencia de aceptación |
|---|---|
| Sesiones simultáneas de administrador y socio | El cierre de una conserva la otra. Una cookie de corredor nunca abre /api/admin. |
| Recuperación y enlaces | Un token vencido o ya usado no permite cambio; completar el reset invalida las sesiones de esa cuenta. |
| Histórico, sustitución y retirada de CSV | Se mantiene el expediente, desaparece el resultado del cómputo y se deniega el diploma hasta nueva aprobación. |
| Dos solicitudes para la última plaza | Una sola confirmada y recuento correcto; cancelar y reintentar recupera el cupo. |
| Pedido duplicado o confirmación tardía | Una pulsera gratis de modelo único se confirma sin Stripe, incluso con pagos deshabilitados. Un reintento devuelve el mismo pedido. Una sudadera de pago exige su variante y confirmación de cobro. El CSV incluye ambas cantidades una sola vez. Ningún pedido amplía la vigencia. |
| Archivo privado y audiencia | Copiar el enlace en otra sesión o intentar usar /media no descarga el acta. Retirarla corta el acceso inmediatamente. |
| Regresión de URLs y contenidos | El menú ofrece ambos accesos, la inscripción y el dorsal conservan sus destinos, /api/content y sitemap carecen de información privada, y una URL inexistente sigue devolviendo 404. |

Probar también fechas de fin de mes, años bisiestos, concurrencia, caída de Stripe, reintentos después de fallo del worker y recuperación tras caída del scheduler.

Realizar pruebas end-to-end con Stripe en modo test y Stripe CLI/sandbox cuando el responsable facilite la configuración. Las pruebas simuladas no sustituyen esa validación. Nunca realizar un cargo de producción como prueba.

## 13. Plan de ejecución recomendado

1. **Cuenta y membresía.** Migraciones aditivas, sesiones de corredor, correo, planes, Stripe test, renovaciones, ficha, QR, verificador y administración de cuotas y ventajas. Validar reintentos y recuperación de trabajos antes de abrir altas.
2. **Pasaporte.** Vinculación revisada, sustitución de resultados, estadísticas y diploma privado.
3. **Comunidad.** Alta y gestión móvil de quedadas, aforo concurrente, cancelaciones y GPX privado.
4. **Artículos exclusivos.** Catálogo configurable, solicitudes gratuitas y pedidos de pago, control de variantes opcionales, cierre de campaña y entrega.
5. **Asociación.** Publicación por audiencia y ejercicio, boletín, resúmenes y documentación privada.

Desplegar cada entrega con copia de seguridad comprobada, migración sobre una base poblada y prueba de accesos por URL directa. Ante incidencia, cerrar nuevas contrataciones o escrituras del módulo y conservar la recepción de confirmaciones de pagos iniciados. Reconciliar Stripe y la base antes de reabrir. Una reversión del frontend no debe borrar el histórico. El paso a cobros reales requiere validación de staging y autorización de la asociación.

## 14. Decisiones y datos pendientes del responsable

La renovación en ambos modos está confirmada; no preguntar de nuevo por esa elección. El resto puede avanzar con configuración pendiente, sin inventar datos ni activar funcionalidades dependientes.

| Decisión o dato | Cuándo solicitarlo |
|---|---|
| Cuota de socio Base y Colaborador, y si existe aportación extra independiente | Antes de configurar los Products/Prices de Stripe. |
| Identificadores de Price manual y recurrente para cada modalidad | Antes de la prueba real de Checkout. |
| Credenciales restringidas/apropiadas y secreto del webhook de pruebas | Al comenzar la integración real con Stripe, por canal seguro. |
| Credenciales de producción y autorización para habilitar cobros | Tras validar staging y antes de puesta en producción. |
| Remitente y servicio SMTP/proveedor de email | Antes de las pruebas de correos reales. |
| Días de aviso (propuesta 30, 7 y 1 antes y aviso al caducar) | Confirmar antes de activar envíos a socios. |
| Política de reembolso, fraude y revocación; periodos de cortesía, si se desean | Antes de activar esas operaciones. |
| Gestión de cambios de plan y altas anticipadas automáticas | Antes de habilitar combinaciones de cambio con impacto en cobros. |
| Requisitos exactos de descuento/documentos para cada modalidad y confirmación de acceso gratuito al Pasaporte | Antes de cerrar los permisos y publicar ventajas y documentación. |

El agente deberá detener únicamente los pasos bloqueados por falta de un dato, continuar con el resto y comunicar claramente lo que queda pendiente. No solicitar secretos en el repositorio ni escribirlos en este documento.

## 15. Referencias oficiales de integración

Consultar la documentación correspondiente a las versiones del proyecto; las referencias orientan la implementación y la validación en sandbox.

- Stripe Checkout y confirmación de pagos: https://docs.stripe.com/checkout/fulfillment
- Stripe webhooks y validación de eventos: https://docs.stripe.com/webhooks
- Stripe facturación y suscripciones: https://docs.stripe.com/billing/subscriptions/webhooks
- Claves de Stripe: https://docs.stripe.com/keys
- FastAPI: organización por routers: https://fastapi.tiangolo.com/tutorial/bigger-applications/
- FastAPI: tareas en segundo plano y sus límites: https://fastapi.tiangolo.com/tutorial/background-tasks/
- FastAPI: pruebas: https://fastapi.tiangolo.com/tutorial/testing/

**Fin de la especificación.**
