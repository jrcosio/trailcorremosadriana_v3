# Área Peñasagra · Base común de todas las features

Este documento fija lo que **todas** las features del área (013–025) deben respetar. Cada feature
se desarrolla en una sesión distinta; sin estas reglas, trece sesiones inventarían trece
convenciones. Se lee siempre junto con la ficha de la feature (`features/NNN-*.md`) y el
[roadmap del área](ROADMAP.md).

Orden de autoridad dentro del área: propietario (decisiones P#) > constitución > este documento >
ficha de la feature > [especificación funcional](Area_Penasagra.md) y
[técnica](Area_Penasagra_Especificacion_Tecnica_React_FastAPI.md) > láminas. Si una feature
necesita cambiar algo de aquí, lo cambia **en este documento** en el mismo commit y lo anota en
su `research.md`.

## 1. Decisiones del propietario

| # | Decisión | Efecto |
|---|---|---|
| P14 | El Área Peñasagra entra en alcance. | Constitución 1.1.0: pagos propios con Stripe alojado, correo transaccional, proceso periódico y cuentas de corredor. Inscripciones y Dorsal Solidario siguen en su circuito externo; el contacto sigue con `mailto`. |
| P15 | Stripe + alta manual. | El administrador registra anualidades cobradas fuera de Stripe (efectivo, Bizum, transferencia) o de cortesía. Cada anualidad lleva su origen; nunca se presenta como pago confirmado por Stripe y se contabiliza aparte. |
| P16 | Se empieza de cero. | No hay importación de socios. El primer socio recibe el número 0001; la numeración es correlativa y estable. |
| P17 | Extras de las láminas. | Entran los envíos masivos de correo (024) y la biblioteca de rutas (021). **No** entran los planes de pago para empresas. |

**Láminas frente a especificación.** Las doce láminas se generaron con GPT: ilustran el recorrido,
no el diseño. Sus cabeceras, menús, colores, logotipos, nombres de pruebas, precios, fechas y
personas son inventados. Mandan los campos, permisos y textos de la especificación y los estilos
reales de la web. Cada ficha lista las divergencias de sus láminas ya resueltas.

**No se inventan datos** (constitución VI): ni cuotas, ni identificadores de Price, ni empresas,
ni ventajas, ni importes de transparencia, ni textos legales. Lo que falte se deja sin configurar
y la pantalla lo dice.

## 2. Personas y permisos

La condición de socio **se deriva** de tener una anualidad vigente y no estar suspendido; no es
un rol guardado. Se comprueba en el servidor en cada operación protegida.

| Persona | Cómo se reconoce en el servidor | Puede |
|---|---|---|
| Visitante o comercio | Sin sesión | Web pública, crear cuenta, verificar un carnet. |
| Cuenta invitada (014, P22) | Sin sesión posible: `condiciones_aceptadas_en` nulo | Solo activarse con el enlace de invitación (contraseña y condiciones). Puede recibir anualidades antes. |
| Cuenta sin verificar | Sesión de corredor, `correo_verificado_en` nulo | Ver su inicio, reenviar el enlace, cambiar el correo (confirmando la dirección nueva), darse de baja, cerrar sesión. |
| Corredor verificado | Sesión de corredor con correo verificado | Perfil, Pasaporte, contratar la cuota, ver sus operaciones. |
| Socio vigente | Lo anterior + anualidad vigente + no suspendido | Carnet, ventajas, quedadas, biblioteca de rutas, artículos y publicaciones de su audiencia. |
| Antiguo socio | Fue socio y no tiene anualidad vigente | Conserva perfil, Pasaporte, recibos y pedidos propios; puede renovar y cancelar su plaza en una quedada. |
| Organizador | Corredor con designación vigente (independiente de la cuota) | Crear quedadas y rutas y gestionar las suyas; consultar la biblioteca de rutas, aunque no sea socio (P35). |
| Administración | Sesión del panel (`penasagra_admin`) | Todo el panel. Hay un único nivel de administrador; lo sensible queda en la auditoría. |

Dependencias de FastAPI que crea la 013 y reutilizan las demás (en `backend/app/api/deps_area.py`):

- `cuenta_actual` → sesión de corredor o `None`.
- `requiere_cuenta` → 401 sin sesión.
- `requiere_verificada` → 403 si el correo no está verificado.
- `requiere_escritura_cuenta` → Origin (403) → sesión (401) → CSRF (403), en ese orden.
- `requiere_socio` (la crea la 014) → 403 si no hay anualidad vigente o está suspendido.
- `requiere_organizador` (la crea la 020) → 403 sin designación vigente.

Una cookie de corredor **nunca** abre `/api/admin/...` y una de administrador nunca abre
`/api/area/...`. Las dos sesiones pueden convivir en el mismo navegador; cerrar una no cierra la
otra.

## 3. Glosario: nombres de la especificación → nombres del repositorio

El repositorio está entero en español. Los nombres en inglés de la especificación técnica son
«lógicos» y se traducen así. El nombre definitivo de cada columna se cierra en el `data-model.md`
de su feature, pero las tablas, los estados y los prefijos de esta sección no se cambian.

| Especificación | Repositorio | Feature |
|---|---|---|
| users / profiles | `cuentas` | 013 |
| sesiones y tokens de corredor | `sesiones_cuenta`, `tokens_cuenta` | 013 |
| cola de correo / jobs | `correos`, `procesos` | 013 |
| audit_log | `auditoria` | 013 |
| membership_plans | `planes_socio` | 014 |
| memberships | `socios` | 014 |
| membership_periods | `anualidades` | 014 |
| membership_card_tokens | `carnets` | 014 |
| contador del número de socio | `contadores` (fila `socios`) | 014 |
| payments | `pagos` | 015 |
| stripe_webhook_events | `eventos_stripe` | 015 |
| incidencias de pago | `incidencias_pago` | 015 |
| campos de suscripción de memberships | `suscripciones` (tabla propia, una fila por contrato) | 016 |
| consentimiento de la renovación | `aceptaciones_renovacion` (solo inserción) | 016 |
| membership_notifications | `avisos` | 017 |
| configuración del área | `ajustes_area` (fila única) | 017 |
| partner_companies | `fichas_colaborador` (FK única a `entidades`) | 018 |
| partner_offers | `ventajas` | 018 |
| solicitud de participación | `solicitudes_vinculo`, con sus preguntas y respuestas en `aclaraciones_vinculo` | 019 |
| vínculo aprobado | `vinculos_resultado` | 019 |
| archivo privado | `archivos_privados` | 020 |
| quedada, inscripción | `quedadas`, `inscripciones_quedada` | 020 |
| designación de organizador | `designaciones_organizador` | 020 |
| ruta (P17) | `rutas` | 021 |
| campaña, artículo, pedido | `campanas`, `articulos`, `pedidos` | 022 |
| contenido de asociación | `publicaciones`, `partidas_ejercicio` | 023 |
| envío masivo (P17) | `envios` | 024 |

Estados (texto en minúsculas, con `CHECK` en la tabla):

| Concepto | Valores |
|---|---|
| Cuenta | `activa`, `suspendida`, `baja` |
| Membresía (estado efectivo, calculado) | `sin_membresia`, `pendiente`, `activa`, `caducada`, `suspendida` |
| Modalidad | código del plan: `base`, `colaborador` |
| Renovación | `manual`, `automatica` |
| Suscripción | `pendiente`, `vigente`, `terminada`, `descartada` |
| Origen de una anualidad | `stripe`, `manual`, `cortesia` |
| Medio de una anualidad manual | `efectivo`, `bizum`, `transferencia` |
| Propósito de un enlace de cuenta | `verificar_correo`, `restablecer`, `cambiar_correo`, `invitacion` (014) |
| Pago | `pendiente`, `procesando`, `pagado`, `fallido`, `expirado`, `cancelado`, `reembolsado_parcial`, `reembolsado`, `disputado` |
| Finalidad de un pago | `cuota_alta`, `cuota_renovacion`, `pedido_articulo` (`aportacion` queda reservada, sin implementar) |
| Aviso | `pendiente`, `enviado`, `fallido`, `omitido` |
| Tipo de aviso (017) | `alta`, `renovacion`, `vencimiento`, `proximo_cargo`, `caducada`, `cobro_fallido`, `renovacion_activada`, `renovacion_desactivada`, `cuota_cambiada` |
| Ventaja (018, calculado) | `borrador`, `programada`, `visible`, `oculta` (la empresa no está habilitada), `caducada` |
| Empresa del área (018, calculado) | `habilitada`, `deshabilitada`, `archivada` |
| Tipo de beneficio (018) | `porcentaje`, `importe`, `regalo`, `condicion` |
| Solicitud de vínculo | `pendiente`, `requiere_informacion`, `aprobada`, `rechazada` |
| Vínculo | `vigente`, `en_revision` |
| Acceso al Pasaporte (019, ajuste) | `cerrado` (por defecto), `cuentas`, `socios` |
| Quedada | `publicada`, `cancelada` (completa, plazo cerrado y realizada se derivan) |
| Ruta de la biblioteca (021) | `publicada`, `retirada` (se puede volver a publicar) |
| Campaña (022) | `borrador`, `abierta`, `cerrada`. Se calculan `programada` (abierta sin empezar) y `terminada` (abierta con el plazo vencido) |
| Modalidad de un artículo (022) | `gratis`, `de_pago` |
| Pedido, estado económico | `pendiente_pago`, `confirmado`, `expirado`, `cancelado` |
| Pedido, estado logístico | `reservado`, `en_produccion`, `disponible`, `entregado` |
| Publicación (023) | `borrador`, `publicada`, `retirada` (se puede corregir y volver a publicar) |
| Tipo de publicación (023) | `boletin`, `documento`, `resumen_economico` |
| Categoría de un documento (023) | `estatutos`, `acta`, `convocatoria`, `memoria`, `otro` |
| Audiencia | `socios` (por defecto), `cuentas` |
| Envío masivo (024) | `borrador`, `programado`, `enviando`, `enviado`, `detenido` (a medias, no se reanuda), `cancelado` (no llegó a empezar) |
| Tipo de envío (024) | `novedades` (solo con la casilla), `informacion` (a los socios, con o sin ella; P43) |
| Destinatarios de un envío (024) | `socios`, `modalidad`, `antiguos`, `cuentas` |
| Módulo del área (025, ajuste) | `abierto`, `pausa`, `cerrado`; sin pausa, los que no admiten nada de las personas: ver `services/modulos.py` |
| Por qué se omite un correo de un envío (024) | `cuenta_no_activa`, `sin_verificar`, `fuera_de_audiencia`, `sin_consentimiento`, `detenido` |

Textos visibles: el estado se muestra **en palabras** («Activa», «Caducada», «Pendiente de
pago»), nunca con el código.

## 4. Rutas

### 4.1. Web

Todo cuelga de `/area-penasagra`, más el verificador público. Las URLs públicas existentes no
cambian (constitución I y IV).

| Ruta | Pantalla | Feature |
|---|---|---|
| `/area-penasagra` | Inicio: Mi perfil y carnet (o invitación a acceder) | 013, 014 |
| `/area-penasagra/acceso`, `/registro`, `/verificacion`, `/recuperar` | Cuenta | 013 |
| `/area-penasagra/perfil` | Editar perfil, correo, contraseña y baja | 013 |
| `/area-penasagra/invitacion` | Activar una cuenta creada por el panel (con token) | 014 |
| `/area-penasagra/membresia` | Contratar, renovar y gestionar la renovación | 015, 016 |
| `/area-penasagra/pagos`, `/pagos/resultado` | Mis pagos y retorno de Stripe | 015 |
| `/area-penasagra/pasaporte`, `/pasaporte/vincular` | Historial y solicitud | 019 |
| `/area-penasagra/entrenamientos`, `/entrenamientos/{id}`, `/entrenamientos/nueva`, `/entrenamientos/{id}/editar` | Quedadas | 020 |
| `/area-penasagra/entrenamientos/rutas`, `/rutas/{id}`, `/rutas/nueva`, `/rutas/{id}/editar` | Biblioteca de rutas | 021 |
| `/area-penasagra/articulos-exclusivos`, `/articulos-exclusivos/{id}`, `/pedidos` | Catálogo, ficha y Mis pedidos | 022 |
| `/area-penasagra/asociacion`, `/asociacion/{id}` | Transparencia, boletín y documentos | 023 |
| `/area-penasagra/comunicaciones/baja` | Baja de los envíos (con token) | 024 |
| `/verificar/{token}` | Verificador público del carnet | 014 |
| `/admin/area-penasagra/{sección}/{id}` | Panel | todas |

Los cinco destinos estables del área, en este orden: **Mi perfil y carnet**, **Artículos
exclusivos**, **Pasaporte**, **Quedadas**, **Asociación**. La 013 crea la navegación con los
cinco; el destino cuya feature aún no existe muestra «Disponible próximamente», sin enlace roto.

### 4.2. API

- Corredor: `/api/area/...` (lo propio bajo `/api/area/yo/...`).
- Panel: `/api/admin/area/...`, con `requiere_admin` en lectura y `requiere_escritura` en
  escritura, como el resto de `admin_*`.
- Stripe: `POST /api/stripe/webhook`, autenticado solo por la firma.
- Público: `GET /api/area/verificar/{token}` y la baja de comunicaciones.

Cada feature escribe su contrato en `specs/NNN-*/contracts/*.openapi.yaml`. Reglas comunes:

- Errores `{"error": "…"}` en español y con el nombre del campo que ve el usuario. La validación
  de entrada responde **400** (no 422): se registra la etiqueta de cada campo nuevo en
  `ETIQUETAS_POR_RUTA` de `backend/app/main.py`.
- 401 sin sesión, 403 sin permiso, **404 para un recurso privado ajeno** (no se revela que
  existe), 409 por conflicto de versión, aforo o estado, 429 con `Retry-After` por límite.
- Las fichas editables reciben `version` y la devuelven incrementada; ante conflicto, 409 sin
  sobrescribir (`services/errores.py:Conflicto`).
- Listados: `limite` (máximo 100), `desplazamiento`, respuesta con `total` y orden estable con
  desempate por `id`. **Nunca** se envía un listado completo al navegador para filtrarlo allí.
- Respuestas con esquemas Pydantic propios de cada audiencia: un esquema público, uno de
  corredor y uno de panel. Nunca se devuelve la entidad completa.
- `/api/*` ya lleva `Cache-Control: no-store` por el middleware de `main.py`.
- `GET /api/content` **no cambia** y no recibe nada del área: ni ventajas, ni documentos, ni
  quedadas.

## 5. Sesiones y seguridad

| | Panel (existe) | Corredor (013) |
|---|---|---|
| Cookie de sesión | `penasagra_admin` | `penasagra_socio` |
| Cookie CSRF | `penasagra_csrf` | `penasagra_socio_csrf` |
| Cabecera | `X-CSRF-Token` | `X-CSRF-Token` |
| Tabla | `sesiones` | `sesiones_cuenta` |

- Se reutiliza sin cambios `backend/app/core/seguridad.py`: `hash_password`,
  `verificar_password`, `necesita_rehash`, `HASH_FICTICIO` (para igualar tiempos), `nuevo_token`,
  `huella` y `huellas_iguales`. En base de datos solo se guarda la huella de cada token.
- Se reutilizan `comprobar_origen` y `comprobar_csrf` de `backend/app/api/deps.py`. **No** se
  reutilizan `sesion_actual`, `requiere_admin` ni `services/sesiones.py`: están atados a
  `administradores`. El servicio de sesiones de corredor es nuevo y paralelo.
- Cookies `HttpOnly` (la de sesión), `SameSite=Strict`, `Secure` en producción, `path=/`.
  `SameSite=Strict` **no** rompe los retornos de Stripe ni los enlaces de los correos: el HTML de
  entrada es estático y genérico, y la sesión se recupera con la primera llamada a la API desde
  la página ya cargada. Se comprueba en las pruebas de la 013 y la 015.
- Límites persistentes con `backend/app/services/limites.py`. La tabla `limites_login` no tiene
  columna de ámbito: la clave lleva prefijo, por ejemplo `huella("area:acceso:" + ip)`,
  `huella("area:registro:" + ip)`, `huella("area:reenvio:" + correo)`,
  `huella("area:verificar:" + ip)` (enlaces del correo, 013), `huella("area:verificar-carnet:" + ip)`
  (verificador del carnet, 014) y `huella("area:pago:" + cuenta_id)` (inicio de pagos, 10 por
  hora, 015) y `huella("area:renovacion:" + cuenta_id)` (desactivar, reanudar y abrir el portal,
  20 por hora, 016), `huella("area:vinculo:" + cuenta_id)` (solicitudes y respuestas del
  Pasaporte, 10 por hora, 019), `huella("area:diploma:" + cuenta_id)` (descargas, 30 por hora,
  019), `huella("area:plaza:" + cuenta_id)` (apuntarse y cancelar la plaza, 60 por hora, 020) y
  `huella("area:archivo:" + cuenta_id)` (subidas de archivos privados, 20 por hora, 020; copiar el
  track de una ruta cuenta como una subida, 021) y `huella("area:pedido:" + cuenta_id)` (pedir un
  artículo o anularlo, 20 por hora, 022). `huella("area:prueba-envio:" + administrador_id)` limita las
  pruebas de un envío masivo a 10 por hora (024) y `huella("area:datos:" + cuenta_id)`, la descarga de
  los datos propios a 5 (025). El registro cuenta también en el límite de envíos de esa dirección de correo
  (025). La clave del panel (`huella(ip)`) no se toca.
- La dirección de quien llama sale siempre de `ip_cliente` (`backend/app/api/deps.py`, 025): en IPv6 cuenta la red
  /64, porque una sola conexión dispone de miles de millones de direcciones.
- Tamaño máximo de lo que llega (025, en el `Caddyfile`): 11 MB en las tres subidas, 5 MB en `/api/admin/*` y 512 KB
  en lo demás. Una ruta nueva que reciba archivos se añade a la lista de subidas en sus tres sitios.
- Sesiones y enlaces se conservan 30 días desde que caducan, se cierran o se usan (P47), y después los
  borra la limpieza diaria (025). Una cuenta que no confirma su correo se borra a los 30 días si no tiene
  nada asociado (P48).
- Las respuestas de registro, reenvío y recuperación son **uniformes**: no revelan si un correo
  existe.
- Tokens de un solo uso (`tokens_cuenta`): por propósito (`verificar_correo`, `restablecer`,
  `cambiar_correo` e `invitacion`, de 7 días, que añade la 014), con huella, caducidad y consumo
  único. Restablecer la contraseña invalida todas las sesiones de la cuenta.
- Cambiar o recuperar la contraseña, cambiar el correo y suspender una cuenta anulan sus enlaces pendientes de
  recuperación y de cambio de correo (`cuentas.anular_enlaces`, 025). Las peticiones de un enlace buscan la cuenta
  después de responder, para que el tiempo no diga si existe.
- Un correo a una dirección sin confirmar no saluda por el nombre: lo escribe quien se registra, que puede no ser
  su dueña (025). Los errores de la base no llevan al registro los datos de la fila (`app/core/db.py`, 025).
- Una cuenta creada por el panel (014, P22) no puede entrar hasta aceptar la invitación: el
  acceso la trata como un correo inexistente y la recuperación o el registro con su correo le
  reenvían la invitación, con la respuesta uniforme de siempre.
- El token del carnet (014) se deriva con HMAC de `CARNET_SECRETO` y el identificador del carnet;
  solo se guarda su huella y nunca se escribe en registros.
- El enlace para dejar las novedades (024) lleva un código derivado con HMAC de `CARNET_SECRETO`, con
  otro prefijo que el del carnet. No caduca, no se guarda y solo sirve para eso. `services/baja.py` es
  el único que lo hace y lo comprueba. Sus dos rutas no piden Origin, CSRF ni límite: las llama el
  programa de correo, y la autorización es el código.
- Nada de DNI. El correo nunca aparece en páginas públicas, tokens ni metadatos de Stripe.
- Ningún secreto en Git, Markdown, registros, capturas ni respuestas. Las claves van en variables
  de entorno (`.env` fuera de Git; `.env.example` sin valores).
- La decisión de pago es **solo** del backend: ni la URL de retorno, ni un parámetro, ni un botón
  activan nada.

## 6. Datos

- Claves primarias enteras con `Identity()` (`BigInteger` en tablas que crecen: sesiones,
  correos, pagos, eventos, auditoría, pedidos, inscripciones). Convención de nombres de
  `backend/app/models/base.py`. Modelos registrados en `backend/app/models/__init__.py`.
- Fechas: `DateTime(timezone=True)`, columnas `*_en` (`creado_en`, `actualizado_en`). Se guardan
  como instantes UTC y se muestran en Europe/Madrid (`Intl` en el frontend,
  `services/fechas.py` en el backend).
- Dinero: `importe_centimos` entero y `moneda` (`EUR`). Nunca coma flotante.
- Recursos editables: `version` entera con `server_default="1"`.
- Migraciones Alembic a mano, `NNNN_nombre.py`, sobre la cabeza vigente
  (`0011_area_cuentas` tras la 013; `0012_membresia` tras la 014; `0013_pagos` tras la 015;
  `0014_suscripciones` tras la 016; `0015_avisos` tras la 017; `0016_ventajas` tras la 018;
  `0017_pasaporte` tras la 019; `0018_quedadas` tras la 020; `0019_rutas` tras la 021;
  `0020_articulos` tras la 022; `0021_asociacion` tras la 023; `0022_envios` tras la 024; `0023_modulos` tras la 025), con
  `downgrade` completo y nombres con `op.f(...)`. Solo aditivas: ninguna migración del área modifica ni borra datos de las tablas existentes. Se prueban sobre
  una base **poblada**.
- No se borra historial: perfil, resultados vinculados, pagos, anualidades, pedidos y auditoría
  se conservan al caducar o cancelar. La baja de cuenta anonimiza lo personal y conserva lo
  económico (013). Un texto libre sobre una persona se vacía en `services/huella.py`, también el
  motivo de sus filas de auditoría (025): un módulo nuevo que guarde uno lo añade allí.
- Concurrencia: `SELECT … FOR UPDATE` sobre la fila que manda (el socio, la quedada, el artículo)
  **antes** de comprobar el estado, y un único `commit`. Las pruebas de concurrencia usan
  PostgreSQL real con dos conexiones.
- En los pagos de la cuota, el orden de bloqueo es siempre cuenta → suscripción → pago (016): dos
  órdenes distintos acaban en interbloqueos. En las ventajas: colaborador (`entidades`) → ficha →
  ventaja (018). En el Pasaporte: cuenta → clasificación → solicitud → vínculo (019). En las
  quedadas y las rutas: cuenta → quedada → ruta → inscripción o archivo (020 y 021); la cuenta, con
  `FOR KEY SHARE`, para que dos personas que coinciden en la misma quedada no se esperen entre sí. En
  los artículos: cuenta → suscripción → pago → campaña → pedido (022); la campaña, con `FOR SHARE` al
  pedir o cambiar un pedido y con `FOR UPDATE` al editarla o cerrarla. En lo que publica la asociación:
  publicación → archivo (023). En los envíos masivos: cuenta o publicación → envío → correos (024);
  quien reclama un correo no bloquea su envío, solo lo lee.
- Los `id` de `resultados` **cambian en cada importación**. Nada los guarda como referencia
  estable: quien apunte a una fila pasa por `services/vinculos.py`, que la suelta en la misma
  transacción que la sustituye (019).
- Un día de calendario se guarda como el instante en que empieza (`services/fechas.py:inicio_de_dia`) y su
  fin, como el inicio del día siguiente (018). Nunca se suman 24 horas.
- Los handlers son `def` (síncronos) como en el resto del backend; si uno es `async`, la base de
  datos, Stripe y el almacenamiento van por `run_in_threadpool`.

## 7. Servicios transversales

Cada uno lo crea una feature y los demás lo **reutilizan**; nadie crea un segundo.

| Servicio | Lo crea | Contrato |
|---|---|---|
| Correo y cola | 013 | `services/correo.py:encolar(db, plantilla, destinatario, datos, clave_unica=None)` inserta una fila en `correos` **dentro de la transacción de negocio**. El servicio `worker` de Compose (`python -m app.cli procesar-correos --continuo`) reclama filas con `FOR UPDATE SKIP LOCKED` y plazo de posesión, envía tras el commit, reintenta con espera creciente y deja el último éxito en `procesos`. Transporte por adaptador: SMTP (producción), Mailpit (desarrollo), memoria (pruebas). No se usa `BackgroundTasks` para nada que deba sobrevivir a un reinicio. |
| Plantillas de correo | 013 | Texto plano + HTML, identidad del Trail Peñasagra, nombre del destinatario, fechas en Europe/Madrid y enlace al área. Sin datos de tarjeta. Cada feature añade sus plantillas al mismo registro. |
| Auditoría | 013 | `services/auditoria.py:registrar(db, actor, accion, entidad, entidad_id, motivo=None, datos=None)` en la misma transacción. Actor: administrador, cuenta o sistema. Datos mínimos, sin secretos. |
| Membresía | 014 | `services/membresia.py:estado(db, cuenta_id, ahora)` y `conceder_anualidad(...)`: el único sitio que crea anualidades. Lo llaman el alta manual (014), el pago único (015) y la factura (016). |
| Pasarela de pago | 015 | `app/pagos/pasarela.py`: `Protocol` `Pasarela` (`crear_cliente`, `crear_sesion`, `obtener_sesion`, `caducar_sesion`, `obtener_precio`, `verificar_aviso`) con tipos propios (`SesionPago`, `PrecioPasarela`, `AvisoPasarela`) y errores propios (`PasarelaNoDisponible`, `PasarelaCaida`, `OperacionRechazada`, `SesionNoCaducable`, `PrecioInexistente`, `FirmaInvalida`). `app/pagos/stripe.py` es el único módulo que importa `stripe` (SDK 17.2, API `2026-12-16.endive`, 10 s y 2 reintentos). `app/pagos/__init__.py:obtener_pasarela(settings)` es también la dependencia de FastAPI. El doble vive en `backend/tests/pasarela_simulada.py`: fuera de `app/`, no entra en la imagen `runtime` ni lo activa ninguna variable. Los servicios reciben la pasarela como argumento. `services/pagos.py:aplicar_cobro` es el único que da por cobrado un pago. Finalidades por `pagos.finalidad`. La 022 la reutiliza para `pedido_articulo`: `crear_sesion` admite también un `PrecioEnLinea(nombre, importe_centimos)`, `services/pagos.py:abrir_en_stripe` abre cualquier pago y `VistaPago.cumplido` dice si se dio lo que se pagaba. |
| Renovación automática | 016 | `services/renovacion.py`: `aplicar_factura` es el único que concede por una factura, con el periodo facturado; `desactivar_por_sistema(db, cuenta_id, motivo)` marca el fin en la transacción de quien lo causa y `completar_cancelaciones` lo confirma en Stripe tras el commit. Los avisos se aplican siempre con el estado actual del objeto en Stripe. La pasarela gana suscripciones, facturas, cobros, disputas y portal. |
| Reembolsos y disputas | 016 | `services/economia.py`: copia de Stripe el importe reembolsado y la disputa y calcula el estado económico. La 022 lo reutiliza con su propia regla para los pedidos. |
| Conciliación | 016 | `services/conciliacion.py`: `conciliar` (orden `conciliar-pagos`, que la 017 programa) y `resincronizar(socio)`. Solo consultan lo que tiene algo pendiente y aplican las mismas funciones que los avisos. |
| Avisos | 017 | `services/avisos.py`: todo correo a un socio sobre su cuota pasa por aquí y deja una fila en `avisos`, con una clave de negocio única en la base (`crear`). `situacion` decide con `membresia.estado` y `estado_renovacion`. El `worker` llama a `antes_de_enviar` en cada intento: seguir, omitir con motivo o aplazar. `services/horario.py` tiene la franja de 9:00 a 21:00 (P32). `services/avisos_panel.py` los lista, reintenta y reenvía desde el panel, y `correo/ejemplos.py` da los datos inventados de la vista de cada plantilla: una plantilla nueva añade allí el suyo. Las features nuevas con avisos a una persona añaden su tipo; los envíos masivos (024) no van aquí. |
| Envíos masivos | 024 | `services/envios.py` (panel), `services/salida_envios.py` (lo que hace el `worker`) y `services/audiencias.py`, cuya `motivo_sql` es la única regla de quién recibe un envío: la usan el recuento, la generación y la comprobación de cada correo. Cada destinatario es una fila de `correos` con `envio_id`, sin dirección ni texto: se componen al entregarlo. La cola atiende primero todos los demás correos y después los de los envíos, de uno en uno, dentro del horario y del ritmo de `CORREO_MAX_POR_MINUTO`. Quien añada un correo a una persona usa `encolar`, como siempre: nunca espera por un envío. |
| Ajustes del área | 017 | `services/ajustes_area.py` sobre `ajustes_area` (una fila, con `version`): `leer(db)` y `guardar(db, cambios, version, admin_id)`, con auditoría. Pantalla `Ajustes.tsx`. Una feature con ajustes propios añade su columna y su bloque allí. |
| Proceso periódico | 017 | Órdenes por lotes en `app.cli` (`procesar-avisos`, `conciliar-pagos`, `limpiar-datos`) lanzadas por `cron` en el host. Las instala `infra/scripts/tareas.sh`, que llama `deploy.sh`. `services/lotes.py` da el bloqueo entre ejecuciones (*advisory lock*), el registro en `procesos` y la salud del resumen; una orden nueva lo reutiliza y añade allí su línea. |
| Inventario de datos | 025 | `services/inventario.py`: una entrada por tabla con qué guarda de una persona, para qué, cuánto, qué hace la baja y en qué sección del archivo de datos propios sale, o por qué no. Una tabla sin entrada hace fallar `test_inventario.py`; el texto se repite en `docs/socios/DATOS_PERSONALES.md`, y otra prueba comprueba que coinciden. Los plazos (`RASTRO`, 30 días; `REGISTRO_MESES`, 13) solo están ahí. |
| Módulos | 025 | `services/modulos.py`: qué secciones están abiertas, en pausa o cerradas (P46), sobre `ajustes_area`. Las aplica la dependencia de `api/deps_area.py`, que se pone en el *router*: un módulo nuevo añade su entrada en `MODULOS`, su columna y su opción en `BloqueModulos.tsx`. Las pantallas lo reciben con la sesión y usan `area/componentes/Modulo.tsx`. |
| Matriz de permisos | 025 | `backend/tests/test_permisos.py`: a qué personas responde cada operación del área, del panel y de Stripe. Una operación nueva se clasifica allí; hasta entonces fallan las pruebas. |
| Limpieza diaria | 025 | `services/limpieza.py` (orden `limpiar-datos`, con `--simular`): una función por parte, cada una en su transacción. Una tabla nueva que apunte a `cuentas` ya cuenta como «algo asociado» y conserva una cuenta sin confirmar. Lo nuevo que tenga plazo añade allí su parte. |
| Tras restaurar una copia | 025 | `services/restauracion.py` (orden `tras-restaurar`, que lanza `restore.sh`): aparta los números que salen fuera (`CON_NUMERO_FUERA`), cierra sesiones, repite lo que quitó acceso después de la copia (bajas, permisos, suspensiones, organizadores, carnets y contraseñas), concilia y vacía la cola con el motivo `copia_restaurada`. Lo lee `services/situacion.py`, con SQL, en la base que se sustituye. Si no puede leerla o repetir algo, termina con error y no se restaura. Una tabla cuyo número acabe en un QR, un enlace o Stripe se añade a `CON_NUMERO_FUERA`; una forma nueva de quitar un acceso, a `situacion.py` y `_repetir`; un correo que salga por otra vía, a la parte que vacía la cola. |
| Si Stripe está listo | 025 | `services/comprobacion_stripe.py` (orden `comprobar-stripe`): solo lee, y usa `planes.problema_del_precio`, el mismo criterio que el editor de modalidades. Lo que se decide y se autoriza antes de cobrar está en `COBROS_REALES.md` |
| Ventajas | 018 | `services/ventajas.py`: `estado_sql(ahora)` es la única regla que decide si una ventaja se ve. La usan los listados, los recuentos, la vista previa y `directorio(db, cuenta_id, ahora)`, lo único que sale hacia un socio. `fichas_colaborador` se apoya en `entidades` sin copiar nada, así que un colaborador con ficha no se borra. Nada de esto sale por la API pública. |
| Pasaporte | 019 | `services/vinculos.py`: solicitudes, decisiones y vinculaciones. Solo una decisión humana crea o confirma una, e `invalidar` las deja en revisión desde `services/clasificaciones.py` cuando se sustituye, se borra o se cambia de prueba una clasificación; quien añada otra forma de tocar sus filas la llama. `services/pasaporte.py`: `acceso(db, cuenta_id, ahora)` (el ajuste `pasaporte_acceso`), `historial` y `para_diploma`. `services/diploma.py` dibuja el PDF con ReportLab, sin guardarlo. |
| Archivos privados | 020 | `services/archivos_privados.py` sobre la tabla `archivos_privados` y el prefijo `privado/` del almacenamiento: `subir`, `adjuntar` (en la transacción del recurso padre), `soltar`, `borrar_sustituido` (tras el commit) y `huerfanos` (orden `limpiar-privados`). `GET /api/area/archivos/{id}` **revalida el permiso del recurso padre** en cada descarga y responde `Cache-Control: private, no-store`; lo que no se puede ver es un 404. Nunca pasan por `/media` ni por `archivos`. Un recurso nuevo añade su entrada en `ADMITIDOS`, con los tipos que acepta, y su regla de permiso en `api/area_archivos.py`. Lo que se calcule al subirlo se declara en `ANALISIS`; `copiar` crea otro archivo, suelto y de quien lo pide (021). `adjuntar` recibe el tipo de contenido que espera el hueco: un PDF no vale como foto (023). Los reutilizan 021 y 023. |
| Fotos privadas | 023 | `services/fotos.py:preparar(datos)`: endereza, reduce a 1600 px y codifica de nuevo en JPEG, sin ningún dato de la original (ni ubicación, ni fecha, ni comentario). `archivos_privados.subir(..., para="foto")` guarda esa versión, sin nombre y con sus medidas. Rechaza lo que pasa de 50 megapíxeles. |
| Publicaciones | 023 | `services/publicaciones.py`: `visible_sql(es_socio)` es la única regla de quién ve una publicación; la usan la sección, los ejercicios que se ofrecen, el detalle y la descarga. `lo_que_falta` dice qué impide publicarla y también se aplica al corregir una publicada. Un índice único impide dos resúmenes publicados del mismo ejercicio. Nada de esto sale por la API pública. |
| Quedadas | 020 | `services/quedadas.py`: `visible_sql(quien)` es la única regla de quién ve una quedada, `situacion_de` la única que decide su situación, y `apuntar`, la única que da una plaza, con la fila de la quedada bloqueada. El recuento nunca se guarda: se cuenta. |
| Biblioteca de rutas | 021 | `services/rutas.py`: `Quien.ve_biblioteca` (socio vigente u organizador) decide quién la consulta y `_visible_sql`, qué rutas existen para cada persona. Una quedada solo guarda el enlace (`ruta_id`): los datos los copia el formulario y el track, `copiar_track`, en un archivo nuevo. `services/analisis_gpx.py` calcula distancia, desnivel y perfil al subir el track. |
| Campañas | 022 | `services/campanas.py`: `ofrecido_sql(ahora)` es la única regla de qué se puede pedir (catálogo, ficha y petición). `cerrar` termina antes en Stripe los pagos a medias y fija el corte (`pedidos.en_corte`), que ya no cambia: lo posterior sale como ajuste en `unidades` y en el fichero. `bloquear(db, id, compartida=True)` impide cerrar la campaña mientras cambia un pedido suyo. |
| Pedidos | 022 | `services/pedidos.py`: `pedir` es la única que crea uno, con la cuenta bloqueada (una unidad de cada artículo, P42). El dinero lo lleva `pagos`: `aplicar_cobro` llama a `concluir_cobro` y cualquier cierre sin cobro, a `soltar`; `economia` llama a `por_reembolso`. `en_revision_sql()` dice qué cobros esperan a una persona. Nada de esto toca la membresía. |
| Organizadores | 020 | `services/designaciones.py`: `vigente(db, cuenta_id)` y su versión SQL. Es una designación con fecha y motivo de revocación, independiente de la cuota; `requiere_organizador` (`api/deps_area.py`) la comprueba en cada petición. |

## 8. Frontend

Hechos del código actual que condicionan todo:

- No hay librería de rutas, formularios ni estado: solo `react` y `lucide-react`. El enrutado es
  un `switch` sobre `path.split('/')` en `frontend/src/components/Site.tsx:41`, con enlaces `<a>`
  que recargan la página. **No se añade un router**: el área usa el mismo patrón.
- `Site.tsx` y `components/admin/Admin.tsx` son el código compacto de la propuesta (un
  componente por línea). Se tocan lo mínimo: un `case` nuevo y el botón de la cabecera.
- `globals.css` no se toca. Los arreglos de pantallas aprobadas van en `ajustes.css`, con su
  referencia (el último es A-013, la barra lateral del panel en el móvil, de la 025).

Estructura nueva:

```text
frontend/src/area/            código del área, legible y con tipos
  Area.tsx                    entrada; despacha por ruta; se carga con import() dinámico
  lib/api.ts                  cliente del ámbito corredor (cookie penasagra_socio_csrf)
  lib/sesion.ts               recupera la sesión en cada entrada directa
  componentes/                formularios, estados, diálogo, tabla paginada, carnet…
  pantallas/                  una por ruta
frontend/src/components/admin/area/
  AreaAdmin.tsx               entrada del panel; despacha el resto de la ruta
  lib/api.ts                  cliente del panel con paginación
frontend/src/styles/area.css  estilos nuevos del área y de sus vistas de panel
```

Reglas:

- El área se carga **bajo demanda** (`import()`): la web pública no crece.
- `frontend/src/lib/api.ts` se generaliza para recibir el nombre de la cookie CSRF, sin cambiar
  el comportamiento del panel (`tests/api.test.ts` sigue en verde).
- Las guardas de ruta del cliente son de navegación, no de seguridad. Al abrir un enlace privado
  sin sesión se va a `/area-penasagra/acceso?destino=…`; el destino se acepta solo si es una
  ruta interna del área.
- Estilos: variables y clases existentes (`--forest`, `--orange-dark`, `--muted`, `--line`,
  `--paper`, `.container`, `.button`, `.page-head`, `.pill`, `.empty-state`,
  `.success-message`, `.error-message`); tipografías locales Barlow Condensed y Manrope;
  logotipo con `LogoImg` (`components/Logo.tsx`). Botón principal en `#b64b24` (decisión P4).
  Iconos de `lucide-react`.
- CSP: sin scripts ni estilos en línea y sin recursos externos. Los estilos dinámicos, por la
  prop `style` de React. El QR y los gráficos son SVG propios o imágenes servidas por la API.
- Cada pantalla resuelve cinco estados: vacío, carga, error recuperable (con Reintentar), sesión
  caducada (permite volver a la misma operación) y acceso denegado.
- Accesibilidad: orden de teclado igual al de lectura, foco visible, diálogos con foco atrapado
  que lo devuelven al cerrar y se cierran con Esc, errores y cambios de estado anunciados
  (`role="alert"`, `aria-live`), contraste AA.
- A 360 px se lee el carnet entero, se muestra el QR y se confirma una plaza sin desplazamiento
  horizontal.
- Ortografía española completa; `frontend/tests/ortografia.test.tsx` se amplía con los textos
  del área.

Panel:

- `Admin.tsx:17` solo lee dos segmentos tras `/admin`. Para `/admin/area-penasagra/...` delega
  toda la ruta en `AreaAdmin`, que lee `sección` e `id`.
- La barra lateral gana un grupo «ÁREA PEÑASAGRA» bajo «GESTIONA TU CARRERA», con una entrada
  por sección a medida que cada feature la crea. El grupo se muestra si `GET /api/session`
  devuelve `area: true` (campo añadido por la 013). `verificar-panel-aa.mjs` recoge las rutas de
  `.admin-sidebar nav a`, así que las revisa solas.
- Las vistas del área **no** usan `SiteData` ni `guardarCambios`: piden sus datos paginados a
  `/api/admin/area/...` y guardan recurso a recurso. Patrón lista → ficha o editor, con las
  clases `admin-card`, `admin-table`, `admin-editor`, `status-pill`, `confirm-modal`.
- Las acciones sensibles (suspender, alta manual, regenerar carnet, exportar, cerrar campaña,
  retirar publicación) piden confirmación y motivo.
- En la vista de demostración (`/pantallas/admin`) las secciones del área muestran un aviso y no
  llaman a la API.

## 9. Infraestructura

- **Caddy** (`infra/caddy/Caddyfile`): las rutas admitidas del área y del verificador se
  reescriben a su entrada genérica **antes** de la regla `@plantilla`; una ruta del área que no
  esté en la lista sigue dando 404 real. Cada feature que añade rutas amplía la lista y
  `frontend/scripts/verificar-rutas.mjs`.
- **Entradas HTML**: `/area-penasagra` y `/verificar` se añaden a `RUTAS_NOINDEX` de
  `frontend/src/seo/rutas.ts`; el plugin `frontend/plugins/metadatos-rutas.ts` ya genera el HTML
  `noindex` sin datos. `frontend/public/robots.txt` las excluye. `tests/metadatos.test.ts` exige
  exactamente 11 rutas públicas: no se toca esa lista.
- **Verificador**: además, `Referrer-Policy: no-referrer`, `Cache-Control: no-store` y
  `X-Robots-Tag: noindex`, sin recursos externos, y el token fuera de registros y analítica.
- **Compose**: servicio `worker` (misma imagen que `api`) en `compose.yaml`; Mailpit solo en
  `compose.dev.yaml`. `compose.produccion.yaml` exige las variables nuevas cuando el área esté
  activa.
- **Variables** (nombres orientativos; se cierran en la feature que las crea). La 013 cerró
  `AREA_ACTIVA=si|no` (como `PANTALLAS`; `no` por defecto, `si` en `compose.dev.yaml`), el
  correo (`CORREO_TRANSPORTE=smtp|memoria|ninguno`, `SMTP_*`, `CORREO_REMITENTE`),
  `CONDICIONES_VERSION` y los límites `AREA_*`. La 014 cerró `CARNET_SECRETO`: al menos 32
  caracteres (`openssl rand -hex 32`), obligatorio en producción con el área encendida; fuera de
  producción se usa una constante de desarrollo. Cambiarlo invalida todos los QR (cada carnet se
  regenera al abrirlo), así que solo se cambia ante un compromiso. La 015 cerró los pagos:
  `PAGOS_ACTIVOS=si|no` (`no` por defecto), `STRIPE_SECRET_KEY` (`sk_…` o, mejor, una clave
  restringida `rk_…`; el prefijo `_live_` marca el modo real) y `STRIPE_WEBHOOK_SECRET`
  (`whsec_…`), solo en el servicio `api` y como `SecretStr`. Sin clave o sin secreto, los pagos
  quedan «sin configurar» y el alta en línea, indisponible; `PAGOS_ACTIVOS=no` cierra los pagos
  nuevos pero no la recepción de avisos. Para la validación en modo de pruebas, las tres van en
  `.env.stripe-pruebas` (raíz, permisos 600, ignorado por Git y Docker) y se cargan con
  `--env-file`. En producción, la API no arranca con el área encendida si falta el correo, la
  versión de las condiciones o `CARNET_SECRETO`, ni con los pagos activos si faltan las claves
  de Stripe o no tienen su prefijo. La 024 añade `CORREO_MAX_POR_MINUTO` (30 por defecto, de 1 a 600):
  cuenta todos los correos, pero solo hace esperar a los envíos masivos. Lista original: `AREA_ACTIVA`,
  `CORREO_TRANSPORTE`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USUARIO`, `SMTP_PASSWORD`,
  `SMTP_SEGURIDAD`, `CORREO_REMITENTE`, `PAGOS_ACTIVOS`, `STRIPE_SECRET_KEY`,
  `STRIPE_WEBHOOK_SECRET`, `CARNET_SECRETO`. Los identificadores de Price **no** van en variables:
  viven en `planes_socio` y se comprueban contra Stripe al guardarlos.
- **`deploy.sh`** (bash 3.2) arranca el `worker` (013) e instala las tareas programadas (017);
  `TAREAS_PROGRAMADAS=no` en el `.env` las retira, como `COPIAS_PROGRAMADAS` con la copia. No
  se ejecuta nada en producción sin que el propietario lo pida.

## 10. Pruebas y definición de terminado

Una feature del área está terminada cuando, además de lo que pide su ficha:

1. `pytest` contra PostgreSQL real pasa, con pruebas de migración (subir y bajar sobre una base
   poblada), de restricciones y de concurrencia.
2. `ruff check` y `ruff format --check` pasan.
3. `npm run typecheck`, `npm test` y `npm run build` pasan.
4. Hay un `frontend/scripts/verificar-area-<nombre>.mjs` con Playwright que recorre el camino de
   la ficha por URL directa detrás de Caddy y **deja los datos como estaban**.
5. `verificar-area-pantallas.mjs` (025) sabe abrir cada pantalla, diálogo y formulario nuevos y pasa: revisa el
   teclado, el foco y los errores. axe con 0 incumplimientos AA y sin desbordamiento a 360, 768, 1024 y 1440 px (más 320 si toca
   la cabecera), con capturas de antes y después donde cambie una pantalla existente.
6. La regresión de la web pública y del panel sigue en verde (`verificar-rutas`,
   `verificar-accesibilidad`, `verificar-panel-aa`, `verificar-logo`).
7. `/api/content` y las respuestas públicas no contienen nada privado (prueba explícita). Cada
   escritura nueva del corredor es de un módulo, en su *router*, o figura en `services/modulos.py` como
   salida o como propia de la cuenta (025): si no, `tests/test_modulos.py` falla.
8. `docs/socios/ROADMAP.md`, `docs/ROADMAP.md` y el punto de continuidad de
   `docs/ESTADO_PROYECTO.md` están al día, con las pruebas ejecutadas y sus resultados.
9. Commits `feat(NNN): …` o `fix(NNN): …` en la rama de la feature y merge `--no-ff` a `main`.
   Sin push hasta que el propietario lo pida.

Las pruebas con Stripe simulado **no** sustituyen a la validación con Stripe en modo de pruebas.
Nunca se hace un cargo real como prueba.

## 11. Trampas ya detectadas

- **`resultados.id` cambia en cada sustitución de CSV** (`services/clasificaciones.py:_sustituir`
  borra y reinserta) y una fila no identifica a una persona. El vínculo del Pasaporte guarda una
  copia de los datos contrastados y se invalida en la misma transacción (019).
- **`/media` sirve cualquier fila de `archivos` sin autenticación y con caché de un año.** Nada
  privado puede guardarse ahí. `limpiar-archivos` considera huérfano lo que no aparece como
  `/media/<clave>` en alguna tabla: los archivos privados viven en otra tabla y otro prefijo.
- **`storage/local.py` solo acepta claves planas** (`^[0-9a-f]{32}\.(jpg|png|webp|pdf|gpx)$`),
  con el prefijo `privado/` delante si el archivo es reservado (020). Otro prefijo exige ampliar el
  adaptador, no saltarse la validación.
- **`archivos.subido_por` e `importaciones_csv.sesion_id` apuntan a tablas del panel**: una
  subida de un corredor no puede reutilizar `guardar_subida` tal cual.
- **La cabecera está ajustada al píxel**: `verificar-logo.mjs` exige 0 px de diferencia en
  `.nav-cta` y `.menu-toggle`. Añadir el botón «Área Peñasagra» obliga a una referencia nueva y a
  capturas de antes y después (013).
- **`api/contenido.py:25` lee la cookie del panel con un literal**, no con la constante.
- **La validación responde 400, no 422**, y necesita la etiqueta del campo.
- **Vitest corre en `node`, sin jsdom**: los componentes se prueban con `renderToStaticMarkup`,
  que no ejecuta efectos; la lógica con efectos va en funciones puras o en Playwright.
- **El modo demostración solo aísla `save`**: las vistas nuevas del panel no deben llamar a la
  API cuando `previewOnly` está activo.
- **No hay `sitemap`** y `robots.txt` no declara ninguno: nada que mantener, pero tampoco hay
  que crearlo para el área.
- **Tras 8 accesos fallidos al panel en local** hay que vaciar `limites_login`; con las claves
  con prefijo, el área tiene su propio contador.
