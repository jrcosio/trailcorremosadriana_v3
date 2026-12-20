# 013 · `area-cuentas` — Cuentas de corredor, acceso y armazón del área

| | |
|---|---|
| Entrega | 1 · Cuenta y membresía |
| Depende de | 012 (web y panel actuales) |
| Láminas | [01 · Cuenta](../imagen_mockup/01-cuenta.png), [02 · Carnet](../imagen_mockup/02-carnet.png) (solo «Editar perfil») |
| Origen | Funcional §1, §2 y §3 «Mi perfil»; técnica §1, §3.2, §4.1, §8 (transporte), §10.1, §10.2 «Cuenta», §11 |
| Lectura obligatoria | [BASE_COMUN.md](../BASE_COMUN.md) entero |

## 1. Resumen y valor

Una persona puede crear su cuenta gratuita, confirmar su correo, entrar, recuperar la contraseña
y mantener su perfil. Es la puerta de todo lo demás: sin ella no hay socios, ni Pasaporte, ni
quedadas. Esta feature construye también los **cimientos compartidos** del área: sesiones de
corredor separadas de las del panel, correo transaccional sobre una cola duradera, auditoría,
enrutado de `/area-penasagra`, el botón de la cabecera y el grupo «Área Peñasagra» del panel.

Es la feature más ancha del roadmap. Su MVP (US1–US3) es registro, verificación y acceso.

## 2. Alcance

Incluye:

- Cuentas de corredor (`cuentas`), sesiones revocables (`sesiones_cuenta`) y tokens de un solo
  uso (`tokens_cuenta`).
- Registro, verificación de correo, reenvío, acceso, cierre de sesión, recuperación y
  restablecimiento de contraseña, cambio de contraseña y de correo, baja de cuenta.
- Perfil: nombre, apellidos, teléfono, tallas de camiseta y sudadera, preferencia de
  comunicaciones y consentimiento para figurar en listados (ambos desactivados de partida).
- Correo transaccional: adaptadores SMTP, Mailpit y memoria; cola `correos`; servicio `worker`;
  registro `procesos`; órdenes `procesar-correos` y `correo-prueba`.
- Auditoría (`auditoria`) y su servicio.
- Web: entrada `noindex`, reglas de Caddy, despacho en `Site`, armazón del área con los cinco
  destinos, recuperación del destino tras acceder, botón «Área Peñasagra» en cabecera y menú
  móvil.
- Panel: delegación de `/admin/area-penasagra/...`, grupo en la barra lateral, **Cuentas**
  (lista, ficha, suspender, reactivar, reenviar verificación) y **Auditoría** (consulta).
- Conmutador `AREA_ACTIVA`: con el área apagada no aparece el botón y sus rutas dan 404, como
  `PANTALLAS`. Permite fusionar a `main` sin abrir el área en producción.

Fuera de alcance:

- Planes, cuota, carnet, número de socio y verificador → 014.
- Pagos → 015. En el inicio, «Hazte socio» explica qué habilita la cuota y avisa de que la
  contratación aún no está disponible.
- Avisos de vencimiento y la vista de la cola de correo en el panel → 017.
- Preferencias detalladas de comunicación y baja de envíos → 024.
- Varias cuentas de administrador con roles: sigue fuera de alcance.

## 3. Actores

Visitante, cuenta sin verificar, corredor verificado y administración (ver BASE_COMUN §2).

## 4. Historias candidatas

| US | Prioridad | Historia | Prueba independiente |
|---|---|---|---|
| US1 | P1 | Como visitante creo mi cuenta con nombre, apellidos, correo y contraseña y recibo un enlace de verificación. | Registrar en `/area-penasagra/registro`; el correo llega a Mailpit; la cuenta existe sin verificar. |
| US2 | P1 | Como persona registrada confirmo mi correo con el enlace, o lo reenvío si caducó. | Abrir el enlace una vez verifica; la segunda vez informa de que ya se usó; reenviar genera uno nuevo e invalida el anterior. |
| US3 | P1 | Como corredor entro, veo mi inicio y cierro sesión; si abrí un enlace privado, vuelvo a él tras entrar. | Abrir `/area-penasagra/perfil` sin sesión lleva a acceso y, tras entrar, al perfil. |
| US4 | P1 | Como corredor recupero mi contraseña con un enlace de un solo uso. | El enlace caducado o usado no cambia nada; al completar, las sesiones anteriores dejan de valer. |
| US5 | P2 | Como corredor actualizo mi perfil, mis preferencias y mi consentimiento de listados. | Guardar, recargar y ver los cambios; conflicto de versión con dos pestañas → 409 visible. |
| US6 | P2 | Como corredor cambio mi correo verificando la dirección nueva, o mi contraseña conociendo la actual. | El correo no cambia hasta confirmar el enlace enviado a la dirección nueva; la antigua recibe un aviso. |
| US7 | P2 | Como visitante veo «Área Peñasagra» en la cabecera y en el menú móvil sin que «Inscripciones» cambie. | Capturas a 320–1440 px; `verificar-logo` con la referencia nueva; `/inscripciones` igual que antes. |
| US8 | P2 | Como administrador localizo una cuenta, veo su ficha y la suspendo o reactivo con motivo. | Suspender corta la sesión de esa cuenta en la siguiente petición y queda en auditoría. |
| US9 | P3 | Como corredor doy de baja mi cuenta. | Tras la baja no se puede entrar; los datos personales quedan anonimizados; la auditoría lo registra. |
| US10 | P3 | Como operador compruebo que el correo sale y que la cola se recupera tras reiniciar el `worker`. | Parar el `worker`, registrar, arrancarlo: el correo sale una sola vez; `procesos` muestra el último éxito. |

## 5. Reglas de negocio

- El correo se normaliza (sin espacios, en minúsculas) y es único.
- Registro con un correo ya registrado: **misma respuesta** que un alta nueva; a esa dirección se
  le envía un aviso «ya tienes una cuenta» con el enlace de acceso.
- Acceso: mensaje genérico ante cualquier fallo; se verifica contra `HASH_FICTICIO` si la cuenta
  no existe. Límite persistente por IP con prefijo de ámbito. Una cuenta sin verificar **puede
  entrar**, pero solo ve su inicio con el aviso de verificación. Una cuenta suspendida no puede
  entrar y recibe un mensaje claro tras acertar la contraseña.
- Verificación: token de un solo uso con caducidad. Emitir uno nuevo invalida los anteriores del
  mismo propósito.
- Restablecer la contraseña revoca **todas** las sesiones de la cuenta. Cambiarla desde el perfil
  revoca las demás.
- Cambio de correo: la dirección nueva no sustituye a la actual hasta que se confirma; si en ese
  intervalo otra cuenta la registra, la confirmación falla con mensaje.
- Perfil: tallas de una lista cerrada; teléfono opcional con formato laxo; las dos casillas de
  consentimiento parten desactivadas y se guardan con fecha.
- Suspensión administrativa: con motivo obligatorio, auditada; revoca las sesiones activas.
- Baja: confirma con contraseña; revoca sesiones; anonimiza nombre, apellidos, teléfono y correo
  (este pasa a un valor único no utilizable); conserva la fila para la integridad del historial.
  Las features posteriores añaden sus condiciones (suscripción activa, pedidos pendientes).
- Cola de correo: insertar en la transacción de negocio; enviar tras el commit; reintentos con
  espera creciente y máximo de intentos; un correo marcado como enviado no se reenvía; tras el
  envío se **vacían los datos** de la fila que contengan enlaces con token.
- Destino de retorno: solo rutas que empiecen por `/area-penasagra/`; cualquier otro valor se
  descarta.

## 6. Modelo de datos (propuesta)

`cuentas`
- `id`, `correo` (único, `CHECK` en minúsculas), `correo_verificado_en`, `hash_password`,
  `nombre`, `apellidos`, `telefono`, `talla_camiseta`, `talla_sudadera`,
  `acepta_comunicaciones` + `acepta_comunicaciones_en`, `visible_en_listados` +
  `visible_en_listados_en`, `condiciones_version` + `condiciones_aceptadas_en`,
  `estado` (`activa`, `suspendida`, `baja`), `suspendida_en`, `motivo_suspension`,
  `password_cambiada_en`, `ultimo_acceso_en`, `version`, `creado_en`, `actualizado_en`.
- Índice de búsqueda para el panel sobre nombre, apellidos y correo.

`sesiones_cuenta` — espejo de `sesiones`: `id` (BigInt), `cuenta_id` (FK `CASCADE`, índice),
`token_hash` (único), `csrf_hash`, `creada_en`, `expira_en` (índice), `revocada_en`,
`ultimo_uso_en`.

`tokens_cuenta` — `id`, `cuenta_id` (FK `CASCADE`), `proposito` (`verificar_correo`,
`restablecer`, `cambiar_correo`), `token_hash` (único), `dato` (correo nuevo, si procede),
`expira_en`, `usado_en`, `creado_en`. Índice `(cuenta_id, proposito)`.

`correos` — `id` (BigInt), `cuenta_id` (FK `SET NULL`), `destinatario`, `plantilla`, `datos`
(JSONB), `clave_unica` (única, anulable: evita duplicados de negocio), `estado` (`pendiente`,
`enviando`, `enviado`, `fallido`), `intentos`, `disponible_en`, `reclamado_hasta`, `enviado_en`,
`ultimo_error`, `creado_en`. Índice parcial `(disponible_en) WHERE estado = 'pendiente'`.

`procesos` — `nombre` (PK), `ultimo_intento_en`, `ultimo_exito_en`, `ultimo_error`, `detalle`
(JSONB).

`auditoria` — `id` (BigInt), `creado_en` (índice), `actor_tipo` (`administrador`, `cuenta`,
`sistema`), `actor_id`, `accion`, `entidad`, `entidad_id`, `motivo`, `datos` (JSONB mínimo).
Índice `(entidad, entidad_id)`.

Migración: `0011_area_cuentas` sobre `0010_reglamento_contacto`.

## 7. API

Corredor (`/api/area`):

| Método y ruta | Acceso | Entrada → salida |
|---|---|---|
| `POST /cuentas` | Público, Origin, límite por IP | `nombre`, `apellidos`, `correo`, `password`, `acepta_condiciones` → 201 uniforme |
| `POST /sesion` | Público, Origin, límite por IP | `correo`, `password` → 200 con resumen de la cuenta y cookies; 401 genérico; 429 |
| `GET /sesion` | Cualquiera | `{autenticada, cuenta?}`; reemite la cookie CSRF si falta |
| `POST /sesion/cerrar` | Sesión, Origin, CSRF | Revoca y borra las cookies |
| `POST /correo/verificar` | Público, Origin | `token` → 200; 400 si es inválido, caducado o usado |
| `POST /correo/reenviar` | Sesión o `correo`, límite | 200 uniforme |
| `POST /password/solicitar` | Público, Origin, límite | `correo` → 200 uniforme |
| `POST /password/restablecer` | Público, Origin | `token`, `password` → 200; revoca sesiones |
| `GET /yo` | `requiere_cuenta` | Perfil, verificación, `membresia: {estado: "sin_membresia"}` y lo que la cuenta puede hacer |
| `PATCH /yo/perfil` | `requiere_escritura_cuenta` | Campos permitidos + `version` → perfil; 409 |
| `POST /yo/correo` | Verificada, escritura | `correo_nuevo`, `password` → 200 |
| `POST /yo/password` | Escritura | `actual`, `nueva` → 200 |
| `POST /yo/baja` | Escritura | `password`, `motivo?` → 200 y cierre de sesión |

`GET /yo` es el contrato que las demás features **amplían** (nunca rompen): la 014 rellena
`membresia`, la 020 añade `organizador`, etc.

Panel (`/api/admin/area`):

| Método y ruta | Entrada → salida |
|---|---|
| `GET /cuentas` | `q`, `estado`, `verificada`, `limite`, `desplazamiento` → página con `total` |
| `GET /cuentas/{id}` | Ficha con sesiones activas (número) y últimas acciones auditadas |
| `POST /cuentas/{id}/suspender`, `/reactivar` | `motivo`, `version` → ficha; auditoría |
| `POST /cuentas/{id}/reenviar-verificacion` | → 200; auditoría |
| `GET /auditoria` | `entidad`, `entidad_id`, `actor`, fechas, paginación |
| `GET /resumen` | Cuentas registradas y verificadas, correos pendientes y fallidos, último éxito del `worker` (la 014 y siguientes amplían este recurso) |

## 8. Pantallas

| Ruta | Contenido |
|---|---|
| `/area-penasagra` sin sesión | Qué es el área, **Acceder** y **Crear cuenta**. |
| `/area-penasagra` con sesión | Saludo, aviso «Confirma tu correo» con Reenviar si procede, resumen del perfil, bloque «Hazte socio» (explica qué habilita la cuota) y navegación a los cinco destinos. |
| `/acceso` | Correo, contraseña con mostrar/ocultar, «¿Has olvidado tu contraseña?», «Crear cuenta». |
| `/registro` | Nombre, apellidos, correo, contraseña con su regla, aceptación de condiciones; al enviar, «Revisa tu correo». |
| `/verificacion` | Sin token: «Te hemos enviado un enlace», Reenviar y «Usar otro correo». Con `?token=`: verifica y muestra el resultado. |
| `/recuperar` | Sin token: pedir el enlace. Con `?token=`: nueva contraseña y confirmación. |
| `/perfil` | Datos, tallas, preferencias, cambio de correo, cambio de contraseña y baja. |
| `/admin/area-penasagra/cuentas` | Lista con búsqueda y filtros → ficha con acciones. |
| `/admin/area-penasagra/auditoria` | Lista filtrable. |

Divergencias de las láminas ya resueltas:

- **01**: la cabecera («Inicio, La carrera, Inscripciones, Contacto, Acceder») no es la de la web;
  se usa la real. El texto «gestionar tu inscripción» es incorrecto: las inscripciones siguen en
  su plataforma externa. El registro pide **nombre y apellidos** por separado. La recuperación son
  dos pantallas enlazadas por correo, no dos pestañas. La regla de contraseña de la lámina no es
  vinculante (ver §13).
- **02**: «Preferencias» no es un texto libre: son dos casillas (comunicaciones y listados). El
  botón «Guardar» usa el botón principal de la web. El carnet y los accesos a ventajas son de la
  014 y la 018.

**Botón de la cabecera.** `Header` (`Site.tsx:17`) tiene dos puntos de inserción: dentro de
`<nav>` (visible en escritorio y en el desplegable móvil) o junto a `.nav-cta` (fijo en la barra
a todos los anchos). La cabecera está ajustada al píxel por A-001, A-003 y A-005. Recomendación:
por encima de 1000 px, botón secundario junto a «INSCRIPCIONES»; hasta 1000 px, dentro del
desplegable, de modo que la barra móvil no cambie. Con sesión iniciada el texto pasa a «Mi
área». Es un cambio visual de una pantalla aprobada, autorizado por P14: exige capturas de antes
y después y una referencia nueva para `verificar-logo.mjs`.

## 9. Integración con el código existente

Backend (nuevo salvo que se indique):

- `models/cuentas.py`, `models/correo.py`, `models/auditoria.py` (registrados en
  `models/__init__.py`).
- `services/cuentas.py`, `services/sesiones_cuenta.py` (paralelo a `services/sesiones.py`),
  `services/correo.py`, `services/auditoria.py`; `correo/` con los adaptadores y las plantillas.
- `api/deps_area.py`, `api/area_cuenta.py`, `api/admin_area_cuentas.py`; `schemas/area_cuenta.py`.
- **Se tocan**: `core/config.py` (variables), `main.py` (routers y etiquetas de validación),
  `cli.py` (órdenes), `tests/conftest.py` (fixtures `crear_cuenta`, `entrar_cuenta`,
  `cliente_cuenta`, transporte de correo en memoria).
- **Se reutilizan sin tocar**: `core/seguridad.py`, `services/limites.py`,
  `deps.comprobar_origen`, `deps.comprobar_csrf`, `services/errores.py`.

Frontend:

- **Se tocan**: `components/Site.tsx` (botón en `Header`; `case 'area-penasagra'` con carga
  dinámica), `components/admin/Admin.tsx` (delegar la sección y grupo en la barra lateral),
  `lib/api.ts` (cookie CSRF por ámbito), `seo/rutas.ts` (`RUTAS_NOINDEX`),
  `public/robots.txt`, `styles/ajustes.css` (solo el ajuste de la cabecera, A-010).
- **Nuevo**: `src/area/` y `src/components/admin/area/` (BASE_COMUN §8), `styles/area.css`,
  `tests/area-cuentas.test.tsx`, `scripts/verificar-area-cuentas.mjs`.
- **Se amplían**: `scripts/verificar-rutas.mjs`, `verificar-accesibilidad.mjs`,
  `verificar-logo.mjs` y `tests/ortografia.test.tsx`.

Infraestructura y documentación: `infra/caddy/Caddyfile`, `compose.yaml` (`worker`),
`compose.dev.yaml` (Mailpit), `compose.produccion.yaml`, `.env.example`, `docs/arquitectura.md`,
`docs/desarrollo.md`, `docs/operacion.md`, `docs/referencia/03_MAPA_PANTALLAS.md`.

## 10. Seguridad y privacidad

- Todo lo de BASE_COMUN §5.
- Enumeración: registro, reenvío y recuperación responden igual exista o no la cuenta, y con
  tiempos comparables.
- Los enlaces de los correos llevan el token en la URL: la página que lo recibe lo envía por
  `POST`, lo quita de la barra de direcciones (`history.replaceState`) y no carga recursos
  externos.
- La ficha de una cuenta en el panel no muestra el hash ni los tokens.
- Una cookie de corredor contra `/api/admin/...` responde 401; una de administrador contra
  `/api/area/yo` responde 401.

## 11. Aceptación

Casos de la especificación técnica §12 que cierra esta feature:

- Sesiones simultáneas de administrador y corredor: cerrar una conserva la otra; una cookie de
  corredor nunca abre `/api/admin`.
- Recuperación y enlaces: un token vencido o usado no permite el cambio; completar el
  restablecimiento invalida las sesiones.
- Regresión de URLs y contenidos: el menú ofrece ambos accesos; inscripción y dorsal conservan
  sus destinos; `/api/content` no tiene información privada; una URL inexistente sigue dando 404.
- Acceso al panel por un corredor: denegado.

Propios: estados vacío, carga, error, sesión caducada y acceso denegado en cada pantalla;
teclado y foco; 360 px sin desbordamiento; el correo sale una sola vez tras reiniciar el
`worker`; con `AREA_ACTIVA` apagada, el botón no aparece y las rutas dan 404.

## 12. Configuración y operación

- Variables: `AREA_ACTIVA`, `CORREO_TRANSPORTE` (`smtp`, `memoria`, `ninguno`), `SMTP_HOST`,
  `SMTP_PORT`, `SMTP_USUARIO`, `SMTP_PASSWORD`, `SMTP_SEGURIDAD`, `CORREO_REMITENTE`, duración de
  la sesión de corredor y límites de registro y acceso.
- Compose: servicio `worker`; Mailpit en desarrollo con su buzón web en `127.0.0.1`.
- Documentar en `docs/desarrollo.md` cómo leer los correos de desarrollo y cómo vaciar los
  límites del área.

## 13. Decisiones para `clarify` y datos pendientes

| Decisión | Recomendación |
|---|---|
| Política de contraseña del corredor (la lámina dice 8 con letra y número; el panel usa 12–128) | 10–128 caracteres, sin reglas de composición, distinta del correo. |
| Duración de la sesión de corredor (el panel usa 8 h fijas) | 30 días, sin renovación deslizante, revocable. |
| Caducidad de los enlaces | Verificación 48 h; restablecer 1 h; cambio de correo 24 h. |
| Colocación del botón «Área Peñasagra» | La de §8. |
| ¿Puede entrar una cuenta sin verificar? | Sí, con acceso limitado a su inicio. |
| Baja de cuenta | Inmediata, con contraseña; anonimiza y conserva el historial. |
| Tallas | Lista cerrada XS–XXL, opcional. |

Pendiente de la asociación (no bloquea el desarrollo; sí la apertura): **textos legales**
(política de privacidad y condiciones del área) y **remitente y servicio de correo** de
producción. Sin textos aprobados, `AREA_ACTIVA` permanece apagada en producción.

## 14. Texto para `/speckit-specify`

```text
Feature 013 «area-cuentas»: cuentas de corredor, acceso y armazón del Área Peñasagra.

Una persona debe poder crear una cuenta gratuita en la web del Trail Peñasagra con su nombre,
apellidos, correo y contraseña; confirmar su correo con un enlace (y reenviarlo); entrar y salir;
recuperar la contraseña con un enlace de un solo uso; y mantener su perfil (teléfono, tallas
opcionales de camiseta y sudadera, preferencia de comunicaciones y consentimiento para figurar en
listados, ambos desactivados de partida), cambiar su correo verificando la dirección nueva,
cambiar su contraseña y darse de baja. Al abrir un enlace privado sin sesión, la web pide acceso
y devuelve a ese destino al entrar. La confirmación del correo es la condición para lo que
vendrá después (Pasaporte y contratación de la cuota).

La web gana un acceso «Área Peñasagra» en la cabecera y en el menú móvil; «Inscripciones»
conserva su destino. El área presenta cinco destinos estables (Mi perfil y carnet, Artículos
exclusivos, Pasaporte, Quedadas y Asociación); los que aún no existen lo indican. Con sesión
gratuita se explica qué habilita la cuota.

Las cuentas de corredor son independientes de las del panel: un registro público nunca crea un
administrador, las dos sesiones conviven y ninguna abre el ámbito de la otra. Los formularios de
registro, reenvío y recuperación no revelan si un correo existe. El sistema envía correos
transaccionales que sobreviven a reinicios y no se duplican.

El administrador, desde una sección nueva «Área Peñasagra» del panel actual, localiza cuentas,
ve su ficha, las suspende o reactiva con motivo y consulta el registro de acciones sensibles.

El área puede mantenerse apagada por configuración hasta que la asociación apruebe su apertura.

Detalle funcional y técnico: docs/socios/features/013-area-cuentas.md y docs/socios/BASE_COMUN.md.
Decisiones del propietario: P14 a P17 en docs/referencia/DISCREPANCIAS.md.
```
