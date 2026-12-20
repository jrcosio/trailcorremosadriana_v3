# 024 · `comunicaciones` — Envíos masivos de correo (decisión P17)

| | |
|---|---|
| Entrega | 5 · Asociación |
| Depende de | 013 (cola de correo y preferencias), 014 (audiencias de socios) y 017 (sección de avisos del panel). Opcional: 023 (enlazar una publicación) |
| Láminas | [10 · Configuración](../imagen_mockup/10-configuracion.png) («Comunicaciones») |
| Origen | Decisión P17. No figura en las especificaciones funcional ni técnica: esta ficha es su única definición |
| Lectura obligatoria | [BASE_COMUN.md](../BASE_COMUN.md) §7; fichas [013](013-area-cuentas.md) §5 y [017](017-avisos-vencimiento.md) §5 |

## 1. Resumen y valor

La asociación escribe a sus socios desde el panel: la convocatoria de la asamblea, la apertura
de una campaña de artículos, las novedades del trimestre. Redacta, previsualiza, elige a quién
va, lo programa y ve qué se envió y qué falló, sin exportar listas de correos a otra herramienta.

Los avisos automáticos de la 017 son transaccionales y salen solos; estos son **envíos manuales
a muchos destinatarios**, con consentimiento y con baja en cada correo. `clarify` es obligatorio:
el alcance sale de una lámina y de una decisión del propietario.

## 2. Alcance

Incluye:

- `envios`: asunto, cuerpo, categoría, audiencia, programación y estado.
- Vista previa y envío de prueba a la dirección del propio administrador.
- Audiencias calculadas a partir de las cuentas del área.
- Enlace de baja en cada correo y página de baja sin necesidad de iniciar sesión.
- Envío troceado por la cola de la 013, con ritmo limitado, reintentos y reintento de fallidos.
- Panel: **Comunicaciones** (borradores, programados, enviados; detalle con recuentos).

Fuera de alcance:

- Importar listas de contactos externos o de inscritos: en esta web no existe una lista de
  inscritos (las inscripciones son externas).
- Editor visual, plantillas de diseño libres, imágenes incrustadas y adjuntos.
- Estadísticas de apertura y de clics (rastreo).
- SMS, notificaciones en el móvil y mensajería.
- Segmentación avanzada.

## 3. Actores

Administración (redactor), destinatario (cuenta del área) y sistema (`worker`).

## 4. Historias candidatas

| US | Prioridad | Historia | Prueba independiente |
|---|---|---|---|
| US1 | P1 | Como administrador redacto un envío, lo previsualizo y me mando una prueba. | La prueba llega solo a mi dirección y no cambia el estado del envío. |
| US2 | P1 | Como administrador elijo la audiencia y veo cuántas personas lo recibirán antes de confirmar. | El recuento coincide con el número de correos generados. |
| US3 | P1 | Como administrador lo envío ahora o lo programo, y puedo cancelarlo mientras no haya empezado. | Un envío programado no sale antes de su hora; cancelado, no sale. |
| US4 | P1 | Como destinatario encuentro en cada correo un enlace para darme de baja que funciona sin iniciar sesión. | Tras la baja no recibo el siguiente envío de novedades; mi cuenta sigue intacta. |
| US5 | P1 | Como sistema envío cada correo una sola vez, a un ritmo controlado, y sobrevivo a un reinicio a mitad de envío. | Reiniciar el `worker` a medias no duplica ni pierde destinatarios. |
| US6 | P2 | Como administrador veo el progreso, los enviados y los fallidos de cada envío y reintento los fallidos. | Reintentar no reenvía a quienes ya lo recibieron. |
| US7 | P2 | Como sistema respeto las preferencias en el momento de enviar, no en el de programar. | Quien se da de baja entre la programación y el envío no lo recibe. |
| US8 | P3 | Como administrador enlazo en el envío una publicación del boletín. | El correo lleva el título y un enlace al área; nunca el contenido reservado ni el adjunto. |

## 5. Reglas de negocio

Categorías y consentimiento:

- **Novedades**: solo a cuentas verificadas y activas que tengan marcada la casilla de
  comunicaciones del perfil (013), que parte desactivada.
- **Información de la asociación a sus socios** (convocatorias, cambios de condiciones): a los
  socios vigentes, por su relación con la asociación. Qué entra en esta categoría lo valida la
  asociación antes de usarla (ver §13).
- Nunca se envía a cuentas sin verificar, suspendidas o dadas de baja.
- Cada correo lleva un **enlace de baja** y la cabecera estándar de baja. La baja desactiva las
  novedades; no afecta a los avisos transaccionales ni a la información obligatoria a socios.

Audiencias (calculadas, no listas guardadas a mano): socios vigentes; socios de una modalidad;
antiguos socios; todas las cuentas con consentimiento. Sobre ellas se aplica el filtro de la
categoría.

Ciclo de un envío:

- `borrador` → `programado` → `enviando` → `enviado`; `cancelado` desde borrador o programado.
- Los destinatarios se **calculan al empezar a enviar**, no al programar, y cada correo vuelve a
  comprobar el consentimiento justo antes de salir.
- Cada destinatario genera una fila en la cola `correos` con una clave única por envío y cuenta:
  no hay duplicados aunque el proceso se repita.
- Ritmo máximo configurable, para respetar los límites del proveedor de correo y no bloquear los
  avisos transaccionales, que tienen prioridad.
- Un envío en curso no se edita. Un envío terminado no se reenvía: se duplica como borrador.
- El cuerpo es texto con párrafos y enlaces; se saludan por el nombre; sin HTML libre.
- Redactar, programar, cancelar y enviar quedan auditados con su autor.

## 6. Modelo de datos (propuesta)

`envios` — `id`, `asunto`, `cuerpo`, `categoria` (`novedades`, `asociacion`), `audiencia`,
`plan_id` (anulable), `publicacion_id` (anulable, FK `SET NULL`), `estado`, `programado_para`,
`iniciado_en`, `terminado_en`, `destinatarios`, `enviados`, `fallidos`, `omitidos`, `autor_id`
(FK a `administradores`, `SET NULL`), `version`, fechas.

Cambios en `correos` (013): `envio_id` (FK `SET NULL`, índice) y una prioridad que deje pasar
antes los transaccionales.

Tokens de baja: derivados con HMAC de un secreto del servidor y el identificador de la cuenta, o
una columna de token en `cuentas` (se decide en el plan). No caducan.

Migración: `0022_envios` (el número depende del orden real).

## 7. API

| Método y ruta | Acceso | Entrada → salida |
|---|---|---|
| `GET`, `POST /api/admin/area/envios` | Panel | Lista por estado; alta en borrador |
| `GET /api/admin/area/envios/{id}`, `PATCH /envios/{id}` | Panel, escritura | Editor + `version` |
| `GET /api/admin/area/envios/{id}/audiencia` | Panel | Recuento de destinatarios con el filtro actual |
| `POST /api/admin/area/envios/{id}/prueba` | Panel, escritura | Envío de prueba al administrador |
| `POST /api/admin/area/envios/{id}/programar`, `/enviar`, `/cancelar` | Panel, escritura, auditado | Cambios de estado |
| `POST /api/admin/area/envios/{id}/reintentar-fallidos` | Panel, escritura | Vuelve a encolar los fallidos |
| `GET /api/area/comunicaciones/baja` | Público, con token | Estado actual |
| `POST /api/area/comunicaciones/baja` | Público, con token, Origin | Confirma la baja (un solo paso, sin sesión) |

## 8. Pantallas

- `/admin/area-penasagra/comunicaciones`: pestañas de la 017 («Avisos», «Fallidos») más
  «Envíos»; editor con vista previa, selector de audiencia con recuento, programación y detalle
  con progreso.
- `/area-penasagra/comunicaciones/baja?token=…`: confirma la baja y enlaza a las preferencias
  del perfil.
- `/area-penasagra/perfil`: la casilla de comunicaciones existente explica qué se recibe.

Divergencias de la lámina ya resueltas:

- **10 «Comunicaciones»**: las audiencias «358 inscritos», «1.245 contactos» y «12 empresas» no
  existen: solo hay cuentas del área. «Renovación de colaboración» y «Gracias por colaborar» son
  envíos a empresas, que no entran. Los estados «En cola», «Programado» y «Enviado» y las
  acciones «Cancelar», «Editar» y «Ver» se conservan. «5 envíos fallidos · Reintentar fallidos»
  se refiere a destinatarios fallidos de un envío.

## 9. Integración con el código existente

- Reutiliza `services/correo.py` y el `worker` de la 013 (sin crear otra cola),
  `services/auditoria.py`, y la sección de avisos del panel de la 017.
- Usa `cuentas.acepta_comunicaciones` (013) y `services/membresia.estado` (014).
- Backend nuevo: `models/envios.py`, `services/envios.py`, `api/admin_area_envios.py`,
  `api/area_bajas.py`; orden en `cli.py` o paso del proceso periódico de la 017 que inicia los
  envíos programados.
- Caddy y `seo/rutas.ts`: la ruta de baja se añade a las admitidas del área.

## 10. Seguridad y privacidad

- Ningún destinatario ve la dirección de otro: un correo por persona.
- El token de baja solo sirve para la baja; no da acceso a la cuenta.
- La página de baja no revela el correo completo.
- No hay píxeles de seguimiento ni enlaces reescritos.
- Enviar a toda una audiencia pide confirmación explícita mostrando el recuento.

## 11. Aceptación

No hay casos en la técnica §12 (feature añadida por P17). Propios:

- Un envío a N destinatarios genera exactamente N correos y, tras reiniciar el `worker` a
  medias, se entregan los N una sola vez.
- Una cuenta sin la casilla marcada no recibe un envío de novedades.
- La baja funciona sin sesión y surte efecto en el siguiente envío.
- Un envío programado y cancelado no sale.
- Un aviso transaccional encolado durante un envío masivo sale antes que el resto del envío.
- La vista previa y la prueba no alteran recuentos ni estados.

## 12. Configuración y operación

- Ritmo máximo de envío (por ejemplo, `CORREO_MAX_POR_MINUTO`) y, si se deriva, el secreto de
  los tokens de baja.
- `docs/operacion.md`: límites del proveedor de correo, cómo pausar un envío y qué mirar si los
  correos se marcan como no deseados (registros SPF, DKIM y DMARC del dominio, que configura el
  propietario).

## 13. Decisiones para `clarify` (obligatorio)

| Decisión | Recomendación |
|---|---|
| ¿Dos categorías (novedades con consentimiento; información de la asociación a socios)? | Sí, y la segunda solo se activa cuando la asociación confirme su base legal. |
| ¿Audiencia «empresas colaboradoras»? | No: no son cuentas del área. |
| ¿Formato? | Texto con párrafos y enlaces; sin editor visual. |
| ¿Estadísticas de apertura? | No. |
| ¿Programación mínima? | Fecha y hora en Europe/Madrid; sin envíos recurrentes. |
| ¿Token de baja con caducidad? | Sin caducidad. |

Pendiente de la asociación: **validación legal** de los envíos (consentimiento, base para
escribir a socios, texto del pie con la identidad del remitente) y **configuración del dominio de
correo** para envíos numerosos. Hasta entonces la feature se desarrolla y se prueba contra el
buzón de desarrollo.

## 14. Texto para `/speckit-specify`

```text
Feature 024 «comunicaciones»: envíos masivos de correo desde el panel (decisión P17).

La asociación necesita escribir a sus socios y a las personas con cuenta desde el panel, sin
exportar listas a otra herramienta. El administrador redacta un envío con asunto y texto, lo
previsualiza, se manda una prueba, elige la audiencia (socios vigentes, socios de una modalidad,
antiguos socios o todas las cuentas que lo hayan consentido), ve cuántas personas lo recibirán y
lo envía en el momento o lo programa. Puede cancelarlo mientras no haya empezado. Después ve el
progreso, cuántos se enviaron y cuántos fallaron, y puede reintentar los fallidos sin reenviar a
quien ya lo recibió.

Los envíos de novedades solo llegan a quien ha marcado en su perfil que quiere recibir
comunicaciones; esa preferencia se comprueba en el momento de enviar. Cada correo incluye un
enlace de baja que funciona sin iniciar sesión. Nunca se escribe a cuentas sin verificar,
suspendidas o dadas de baja, y nadie ve la dirección de otra persona. Los avisos automáticos de
la cuota no dependen de esa preferencia y tienen prioridad sobre un envío masivo.

Los envíos sobreviven a reinicios y no se duplican. Los destinatarios son siempre cuentas del
área: no se importan listas externas ni existe una lista de inscritos. No hay seguimiento de
aperturas ni editor visual.

Esta feature no figura en las especificaciones originales: su alcance debe cerrarse en clarify.

Detalle: docs/socios/features/024-comunicaciones.md y docs/socios/BASE_COMUN.md.
```
