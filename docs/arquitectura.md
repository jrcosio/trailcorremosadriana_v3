# Arquitectura

Estado a 2026-12-24 (features 001–011, ajustes de la 012 y features 013 a 025 del Área Peñasagra). Las decisiones detalladas y sus alternativas están en el
`research.md` de cada feature (`specs/NNN-*/`). Operación y despliegue: `docs/operacion.md`.

## Procesos

```text
Navegador ──► web (Caddy 2.11, :80 → publicado en WEB_PORT)
                ├── /api/*, /media/*  ──► api (FastAPI, :8000, red interna)
                │                           └── db (PostgreSQL 17, red interna, volumen pgdata)
                └── resto: frontend/dist (HTML por ruta + SPA)

worker (misma imagen que api, sin puertos) ──► db (cola `correos`) ──► servidor SMTP

api ──► Stripe (HTTPS, solo con los pagos configurados; feature 015)
Stripe ──► web /api/stripe/webhook ──► api (avisos firmados)

cron del servidor ──► `docker compose exec api` (procesar-avisos cada hora; conciliar-pagos y
                     limpiar-datos cada día; features 017 y 025)
```

| Servicio | Imagen | Responsabilidad | Puertos |
|---|---|---|---|
| `web` | `frontend/Dockerfile` (Node 22 build → `caddy:2.11-alpine`) | Sirve la web y hace de proxy de `/api` y `/media` (mismo origen) | `WEB_PORT` (8080) |
| `api` | `backend/Dockerfile` (`python:3.13-slim` + uv) | API, validación, permisos, contenidos | ninguno (solo red interna) |
| `db` | `postgres:17-alpine` | Persistencia relacional | ninguno (solo red interna) |
| `worker` | `backend/Dockerfile`, como `api` | Envía la cola de correo del área (`procesar-correos --continuo`; feature 013) | ninguno |
| `mailpit` | `axllent/mailpit` (solo `compose.dev.yaml`) | Buzón de desarrollo: recibe todo el correo y nunca lo entrega | `127.0.0.1:8025` (buzón web) |

`compose.dev.yaml` publica `api` y `db` solo en `127.0.0.1` para desarrollo local, activa
`/pantallas` (`PANTALLAS=si`) y define `api-test` (pytest contra PostgreSQL real).
`compose.produccion.yaml` (features 011 y 012):

- publica 80/443 con HTTPS automático para `SITE_ADDRESS`;
- fija `COOKIE_SECURE=true`, `ENTORNO=produccion` y `PANTALLAS=no`;
- exige los secretos sin valores por defecto;
- monta `infra/caddy/redireccion-www.caddy`, que el Caddyfile importa desde
  `/etc/caddy/sitios/*.caddy`: `www.<dominio>` → dominio principal con 301.

Todas las respuestas llevan `Strict-Transport-Security` y las demás cabeceras de seguridad,
también los errores que genera Caddy: el fragmento `(cabeceras_seguridad)` se importa en la ruta
principal y en `handle_errors` (feature 013, R21). Los orígenes del panel se normalizan a
*punycode* (`normalizar_origen`), así que un dominio con «ñ» funciona aunque la configuración lo
escriba con «ñ». Guía de despliegue y migración desde la web anterior: `docs/operacion.md`,
secciones 12 y 13.

## Repositorio

| Carpeta | Contenido |
|---|---|
| `frontend/` | SPA React 19 + TypeScript + Vite 8. Componentes y estilos reutilizados de la propuesta aprobada sin cambios visuales |
| `backend/` | FastAPI (`app/api`, `app/core`, `app/schemas`, `app/services`), Alembic (`alembic/`), semilla (`seed/`) y pruebas (`tests/`) |
| `infra/` | `caddy/Caddyfile` y scripts de operación (`scripts/`) |
| `docs/` | Documentación del proyecto y `referencia/` (documentación aprobada copiada) |
| `specs/` | Especificaciones Spec Kit por feature |
| `datos_iniciales/` | Fuentes de referencia de solo lectura (ignoradas por Git y Docker) |

Decisión: estructura en la raíz (`frontend/`, `backend/`, `infra/`) según el prompt de
desarrollo, en lugar del `proyecto/…` sugerido por la DOC 14 (no existe ese nivel aquí). Cada
Dockerfile vive junto a su componente para que el contexto de build no incluya el resto del
repositorio.

## Frontend

- Vite + React SPA. `src/main.tsx` renderiza `<Site path={location.pathname}>`. Se conserva el
  router interno de la propuesta, por `path` y con enlaces `<a>` de recarga completa.
- Se eliminó todo lo ligado a Vinext/Cloudflare Workers: `vinext`, `wrangler`, `@cloudflare/*`,
  `worker/`, route handlers, D1/drizzle, conectores Sites, shadcn/ui sin uso y Tailwind sin uso.
- **Metadatos**: el plugin `plugins/metadatos-rutas.ts` genera en el build:
  - un HTML por cada ruta pública estática (`dist/<ruta>/index.html`);
  - `plantilla.html` (plantilla de Caddy para los detalles y las rutas desconocidas; ver «404 y
    metadatos de detalle»);
  - `404.html` (noindex, con la marca `estado-pagina`);
  - `app.html` (genérico, respaldo con la API caída);
  - HTML con `noindex` para `/admin` y `/pantallas`.
- **Estilos**: `globals.css` se conserva idéntica a la propuesta. Los arreglos verificados van en
  `ajustes.css`, cada uno con su referencia:
  - A-001: cabecera a 360 px;
  - A-002: contraste AA por la decisión P4. Desde P9 (feature 012, US5), la frase del pie no
    tiene enlace; la regla que subraya los enlaces de esa línea se conserva por si vuelve a
    haber uno;
  - A-003: cabecera por debajo de 360 px;
  - A-004: fotos siempre completas por la decisión P6 (feature 012). Cada `<img>` de foto lleva
    `style={fondoFoto(src)}` (`lib/fotos.ts`, variable `--foto`). El marco no cambia; la foto se
    muestra con `contain` y el espacio sobrante se rellena con la misma foto bajo un velo verde.
  - A-005: logotipo nuevo de la cabecera por la decisión P7 (feature 012).
    - `Logo en="cabecera"` (`Site.tsx`) sirve `reused/logos/logo_cabecera-{480,720}.webp` con
      `srcset`/`sizes`. La imagen la genera `LogoImg` (`components/Logo.tsx`), compartido con el
      panel.
    - La altura del logotipo depende del tramo de la cabecera (80/70/68/58/49 px).
    - El enlace conserva el ancho de la marca anterior, así que nada más se mueve.
    - La barra lateral del panel siguió con `logo1.webp` en blanco hasta la decisión P11 (A-008).
  - A-006: logotipo también en el pie por la decisión P8 (feature 012).
    - `Logo en="pie"` sirve `reused/logos/logo_pie-{480,720}.webp`, la versión en negativo para el
      fondo verde oscuro, con `loading="lazy"`. `Brand`, con la silueta y el texto, se eliminó.
    - Ancho de 233 px, el de la marca anterior, o el de la columna si es menor; el alto sale de
      la proporción. Las demás columnas del pie no se mueven.
  - A-007: podio de las clasificaciones por la decisión P10 (feature 012).
    - `ClassificationTable` marca las filas con puesto 1–3 (`podium podium-N`) y pone el número
      en una medalla (`podium-medal`).
    - Fondo suave de oro, plata y bronce, con una franja interior de 4 px y la medalla en el mismo
      color más intenso (variable `--podio`).
    - La medalla no cambia el alto de la fila. Cuenta el puesto publicado, también con filtros.
  - A-007, ampliado por la decisión P12 (feature 012, US10): podio por sexo y por categoría.
    - La consulta pública devuelve `podium` por fila (`services/clasificaciones.py::_podio`,
      `rank()` por sexo sobre el grupo filtrado, sin la búsqueda).
    - El panel usa `rangosPodio` (`lib/classifications.ts`).
    - La medalla pasa a ser una etiqueta junto al nombre (`.podium-label`).
  - A-008: panel de administración (feature 012).
    - US7: la barra lateral se desplaza en vertical (`overflow-y: auto`,
      `overscroll-behavior: contain`). `Admin.tsx` muestra la opción de la sección abierta una vez
      por sección.
    - Con el menú de móvil abierto, el contenido usa `overflow-x: clip` para que «Ver web» no
      desborde la página.
    - US8 (decisión P11): `LogoImg` en negativo en la barra lateral (180 px, con
      «ADMINISTRACIÓN» debajo) y en el acceso (261 px). `logo1.webp` queda solo como favicon.
  - A-009: contraste AA del panel con la sesión iniciada (decisión P4; feature 012, US9).
    - Las cabeceras de las tablas de listados y el pie del panel pasan a `--muted`.
    - Lo vigila `scripts/verificar-panel-aa.mjs`.
  - A-010: acceso al Área Peñasagra en la cabecera (decisión P18; feature 013, US7).
    - `components/AccesoArea.tsx`: botón secundario `.nav-area` entre `<nav>` y «INSCRIPCIONES»
      por encima de 1000 px y enlace `.nav-area-movil` al final del desplegable hasta 1000 px.
      Dice «Mi área» con sesión. Con el área apagada no se pinta y la cabecera queda igual.
  - A-011: grupo «ÁREA PEÑASAGRA» de la barra lateral del panel (feature 013, US8; research R20).
    - Segundo rótulo `.sidebar-label-area`, separado 28 px del grupo principal. Con el área
      apagada no se pinta y la barra lateral queda igual.
    - El estado sale de la pista de `localStorage` y se confirma con `GET /api/area/sesion`.
    - Forma compacta (icono con nombre accesible) en 1001–1089 y 1201–1251 px, donde el texto no
      deja el hueco mínimo junto al logotipo. Lo vigila `verificar-logo.mjs --area`.
  - A-012: editor de una clasificación en el móvil (decisión P4; feature 019, US6).
    - La columna del CSV lleva `min-width: 0`: la tabla se desplaza en su zona y la página deja de
      medir 812 px a 360. De 768 px en adelante no cambia.
  - A-013: barra lateral del panel en el móvil (decisión P4; feature 025, US2).
    - Cerrada, se oculta también para el teclado y los lectores de pantalla. Al abrirse recibe el foco, y Esc la
      cierra y lo devuelve a su botón. A la vista no cambia. Lo vigila `scripts/verificar-area-pantallas.mjs`.
- **Textos del panel por sección** (decisión P13; feature 012, US11): `src/lib/textosPanel.ts`
  da el nombre de la lista y del elemento de cada sección, con tilde, artículo y género. De ahí
  salen el buscador, el enlace de vuelta, el bloque del formulario, la lista vacía y el nombre
  accesible de las subidas. El nombre interno de la sección (`galeria`) solo se usa en rutas.
- **Fuentes**: WOFF2 real (Barlow Condensed y Manrope, OFL), servidas desde `/fonts`. Las tres
  variantes de Barlow Condensed incluyen la Ñ y las vocales con tilde: el título «TRAIL
  PEÑASAGRA» de la portada (decisión P13) se dibuja entero en esa fuente.
- **Respaldo**: `src/lib/data.ts` (semilla) se muestra si `/api/content` falla, junto con el aviso
  existente.

## Backend

- FastAPI 0.165, Pydantic 2, pydantic-settings, SQLAlchemy 2.1 síncrono con psycopg 3, Alembic 1.20.
- `GET /api/health` responde siempre que el proceso esté vivo. `GET /api/ready` exige base de
  datos accesible y esquema en la cabeza de Alembic; con la base caída responde en unos 3 s
  (timeout de conexión).
- Las migraciones se aplican solo con un paso explícito:
  `docker compose run --rm api alembic upgrade head`. El servicio nunca migra al arrancar.
- **Contrato de lectura**: `GET /api/content` es un adaptador de solo lectura que devuelve el
  `SiteData` publicado (o el privado con `?admin=1`). Desde la feature 010 todas las secciones
  proceden de PostgreSQL. `backend/seed/contenido_inicial.json` (validado al arrancar) solo se
  usa como respaldo de lo que falte en una base sin inicializar. No existe `PUT /api/content`
  (405): las escrituras son por recurso (`/api/admin/...`).
- Errores en formato `{"error": "..."}`, que es el que ya consume el frontend. Las respuestas de
  la API llevan `Cache-Control: no-store` y `X-Content-Type-Options: nosniff`.
- OpenAPI en `/api/docs` solo con `ENTORNO=desarrollo`. Los contratos versionados están en
  `specs/*/contracts/`.

## Área Peñasagra: cuentas, correo y armazón (feature 013)

Primera feature del sistema de socios (decisión P14; `docs/socios/`). Decisiones detalladas en
`specs/013-area-cuentas/research.md` (R1–R25).

- **Conmutador `AREA_ACTIVA`** (`si`/`no`; `no` por defecto y `si` en `compose.dev.yaml`):
  - Apagada: Caddy responde 404 en `/area-penasagra`, la API 404 en `/api/area` y
    `/api/admin/area`, la cabecera no muestra el acceso y el panel no muestra el grupo
    (`GET /api/session` lleva el campo `area`).
  - En producción, la configuración no arranca con `si` sin `CORREO_TRANSPORTE=smtp`,
    `SMTP_HOST`, `CORREO_REMITENTE` y `CONDICIONES_VERSION`. `deploy.sh` lo comprueba antes de
    construir.
- **Datos** (migración `0011_area_cuentas`, solo aditiva): `cuentas`, `sesiones_cuenta`,
  `tokens_cuenta`, `correos`, `procesos` y `auditoria`. Una baja conserva la fila anonimizada
  (decisión P21).
- **Sesión del corredor**, separada de la del panel:
  - cookies `penasagra_socio` y `penasagra_socio_csrf`, con 30 días fijos (P19);
  - CSRF por la cabecera `X-CSRF-Token`;
  - dependencias en `api/deps_area.py` (`requiere_cuenta`, `requiere_verificada`,
    `requiere_escritura_cuenta`). Una cookie de un ámbito no abre el otro.
- **Seguridad**:
  - contraseñas argon2 de 10 a 128 caracteres (P20);
  - enlaces de un solo uso guardados como huella y enviados por POST, nunca en la consulta de la
    API;
  - `Referrer-Policy: no-referrer` en las páginas del área;
  - límites persistentes en `limites_login` (claves `area:<ámbito>`);
  - respuestas que no revelan si un correo existe;
  - auditoría de las acciones sensibles en la misma transacción.
- **Cola de correo** (`services/correo.py`, `app/correo/`):
  - `encolar` dentro de la transacción del negocio. El `worker` reclama con `FOR UPDATE SKIP
    LOCKED` y un plazo de posesión de 5 min;
  - reintenta con esperas de 1, 5, 15, 60 y 240 min, y el sexto fallo deja el correo `fallido`;
  - al cerrar cada correo vacía sus `datos`, que pueden llevar enlaces;
  - `procesos` guarda el último intento, éxito y error;
  - transportes `smtp`, `memoria` (pruebas) y `ninguno`;
  - órdenes `procesar-correos` y `correo-prueba` (`docs/operacion.md` §15).
- **API**: 13 rutas bajo `/api/area` (corredor) y 7 bajo `/api/admin/area` (panel: resumen,
  cuentas, ficha, suspender, reactivar, reenviar la verificación y auditoría). Contratos en
  `specs/013-area-cuentas/contracts/`.
- **Frontend**:
  - `src/area/` se carga aparte (`React.lazy`) desde `Site.tsx`;
  - el acceso de la cabecera es `components/AccesoArea.tsx` (A-010);
  - el panel del área es `components/admin/area/`, también aparte (A-011);
  - estilos en `styles/area.css`;
  - `/area-penasagra` es `noindex` y `robots.txt` la excluye.
- **Verificación**: `frontend/scripts/verificar-area-cuentas.mjs` (US1–US9, en el navegador) y
  `verificar-area-worker.mjs` (US10, el `worker` en Compose).

## Área Peñasagra: membresía, carnet y verificador (feature 014)

Segunda feature del área. Decisiones detalladas en `specs/014-membresia-carnet/research.md`
(R1–R24); decisiones del propietario P15, P16 y P22–P24.

- **Datos** (migración `0012_membresia`, solo aditiva y con `downgrade`):
  - tablas `planes_socio` (Base y Colaborador, sembrados sin importe), `socios`, `anualidades`,
    `carnets` y `contadores`;
  - el número de socio sale del contador bloqueado: correlativo desde 0001 y sin huecos (P16);
  - las anualidades no revocadas de un socio no se solapan: lo garantiza la base con una
    exclusión `btree_gist` sobre `tstzrange(inicio, fin)`;
  - un carnet vigente por socio como máximo (índice único parcial);
  - en las tablas de la 013, el propósito `invitacion` de `tokens_cuenta` y
    `cuentas.invitada_en` e `invitada_por`.
- **Estado calculado** (`services/membresia.py`): la membresía (sin membresía, activa, caducada
  o suspendida) no se guarda; se calcula en cada petición, así que deja de estar activa en el
  instante exacto del fin, sin ningún proceso programado. Una anualidad revocada no cuenta. El
  carnet y el verificador exigen además que la cuenta esté activa.
- **Un solo punto de alta**: `conceder_anualidad` crea todas las anualidades (manual, de
  cortesía y, desde la 015, la del cobro confirmado por Stripe; P15). Bloquea la cuenta, crea el socio, su número y el
  primer carnet si hace falta, y encadena la renovación tras el mayor fin no revocado.
  `revocar_anualidad` la marca con fecha, motivo y quién, y nunca la borra.
- **Carnet** (`services/carnets.py`):
  - token `base64url(HMAC-SHA256(CARNET_SECRETO, "carnet:<id>"))`, de 43 caracteres; la base
    solo guarda su huella;
  - el QR lo genera `segno` en el servidor y la API lo devuelve como un trazado SVG que React
    pinta, sin `innerHTML` ni estilos en línea;
  - regenerarlo desde el panel o dar de baja la cuenta lo revocan al instante;
  - si la clave cambia, ningún QR anterior vale y cada carnet se regenera la siguiente vez que
    su socio lo abre (auditado como acción del sistema).
- **Verificador público** (`/verificar/<token>`):
  - Caddy sirve su HTML solo con 43 caracteres base64url y el área encendida, con
    `X-Robots-Tag: noindex`, `Referrer-Policy: no-referrer` y `Cache-Control: no-store`; el resto
    de `/verificar*`, también `/verificar/index.html`, da 404;
  - `GET /api/area/verificar/{token}` responde 200 con «activo», el titular abreviado («Ana V.»,
    P24) y la vigencia, o con «no activo»: caducado, suspendido, revocado, regenerado, cuenta
    suspendida o de baja y código desconocido son idénticos en cuerpo, cabeceras y tiempo. Un
    código mal formado da 404;
  - límite de 30 resultados «no activo» cada 15 minutos por IP (`area:verificar-carnet`),
    comprobado antes de consultar;
  - el filtro `OcultarTokens` (`core/registros.py`) quita el token del registro de acceso de
    uvicorn; Caddy no lleva registro de acceso y en sus fallos lo tapa el bloque `log` del
    `Caddyfile`. Los dos cubren también el enlace de baja (024) y lo que se busca en el panel.
- **Invitación** (P22): el panel crea la cuenta y envía un enlace de 7 días; la persona elige su
  contraseña y acepta las condiciones en `/area-penasagra/invitacion` y entra con la sesión
  abierta. Hasta entonces no puede entrar, y registrarse, pedir la verificación o recuperar la
  contraseña le reenvían la invitación con la respuesta uniforme de la 013. Su anualidad se puede
  registrar antes.
- **API**: 4 rutas nuevas para el corredor y el comercio (`GET /api/area/planes`,
  `GET /api/area/yo/carnet`, `GET /api/area/verificar/{token}` y
  `POST /api/area/invitacion/aceptar`) y 13 en el panel (socios: lista, exportación CSV, ficha,
  suspender, reactivar y regenerar el carnet; conceder y revocar anualidades; invitar y reenviar
  la invitación; planes: lista, detalle y edición con `version`), además del resumen con el
  bloque de socios. `GET /api/area/yo` rellena `membresia`. Contratos en
  `specs/014-membresia-carnet/contracts/`.
- **Frontend**:
  - área: bloque de membresía del inicio (`area/componentes/Carnet.tsx` con «Ampliar QR»,
    «Hazte socio», «Renovar» o el aviso de suspensión) y `area/pantallas/Invitacion.tsx`;
  - verificador: `area/pantallas/Verificador.tsx`, en su propio fragmento, sin cabecera ni pie
    y sin pedir `/api/content`;
  - panel (`components/admin/area/`): Socios, ficha del socio, Planes y su editor, alta y
    revocación de anualidades, «Crear cuenta e invitar» y el bloque de socios del Resumen;
  - estilos solo en `styles/area.css`.
- **Verificación**: `frontend/scripts/verificar-area-membresia.mjs` (US1–US10, en el navegador).

## Área Peñasagra: cuota con pago único en Stripe (feature 015)

Tercera feature del área. Decisiones detalladas en `specs/015-pagos-stripe/research.md`
(R1–R25); decisiones del propietario P25 (solo tarjeta), P26 (retomar o anular) y P27 (hechos y
condiciones antes de pagar).

- **Pasarela** (`backend/app/pagos/`):
  - `pasarela.py` define la interfaz `Pasarela`, sus tipos (`SesionPago`, `PrecioPasarela`,
    `AvisoPasarela`) y sus errores (`PasarelaCaida`, transitorio; `OperacionRechazada`,
    `PrecioInexistente`, `SesionNoCaducable` y `FirmaInvalida`);
  - `stripe.py` es el único módulo que importa el SDK oficial (`stripe` 17.2.0, API
    `2026-12-16.endive` fijada, 10 s por llamada y 2 reintentos con la misma clave de
    idempotencia). Traduce cada error a uno propio con el mensaje resumido y sin la clave, y fija
    el registrador `stripe` en WARNING para que nunca registre los cuerpos de las peticiones y
    respuestas;
  - `obtener_pasarela(request)` devuelve `None` sin credenciales. Ninguna variable elige otra
    implementación: el doble de las pruebas vive en `backend/tests/pasarela_simulada.py` y solo
    entra por `dependency_overrides` (FR-052).
- **Datos** (migración `0013_pagos`, solo aditiva y con `downgrade`):
  - `pagos`: el importe esperado y el cobrado, la finalidad (alta o renovación), el precio y la
    sesión de Checkout, el estado, lo reembolsado y la página del recibo. Un único pago de cuota
    abierto por cuenta (índice único parcial);
  - `eventos_stripe`: un registro por aviso (identificador único), con su resultado y sin el
    cuerpo ni la firma;
  - `incidencias_pago`: lo que la asociación debe revisar, una abierta por pago y tipo;
  - `cuentas.stripe_customer_id` y la clave ajena `anualidades.pago_id`.
- **Flujo** (`services/pagos.py`):
  1. `iniciar` registra el pago pendiente, llama a Stripe fuera de la transacción (cliente y
     sesión de Checkout) y guarda la sesión. El navegador solo envía la modalidad: el importe y
     el precio salen del plan.
  2. La persona paga en la página alojada por Stripe; la web no ve la tarjeta.
  3. `POST /api/stripe/webhook` verifica la firma sobre el cuerpo en bruto (300 s de
     tolerancia), registra el aviso una vez y aplica el cobro con el pago bloqueado; responde
     2xx después del commit. Si todo coincide, concede la anualidad con `conceder_anualidad` y
     encola el correo; si algo no coincide, registra el dinero y abre una incidencia sin
     conceder nada.
  4. La página de retorno solo consulta: «Verificando el pago» espera unos 60 s a que el
     servidor confirme, y Mis pagos muestra siempre la misma operación.
- **Pago sin terminar** (P26): se retoma en la misma página de Stripe o se anula, cerrando la
  sesión en Stripe. `revisar-pagos` (orden de operador) confirma, caduca o da por fallidos los
  pendientes antiguos y completa los recibos.
- **Planes**: el precio de pago único se guarda en `planes_socio` y se comprueba en Stripe al
  guardarlo (existe, activo, de pago único, en euros, del mismo modo y con el importe del plan).
- **API**: corredor `GET /api/area/yo/membresia`, `POST /api/area/yo/checkout`,
  `GET /api/area/yo/pagos`, `GET /api/area/yo/pagos/{id}` y
  `POST /api/area/yo/pagos/{id}/anular`; Stripe `POST /api/stripe/webhook` (sin sesión, Origin
  ni CSRF: lo protege la firma); panel `GET /pagos`, `/pagos/exportar`, `/pagos/configuracion`,
  `/pagos/{id}`, `GET /incidencias` y `POST /incidencias/{id}/resolver`, más el bloque
  `cuotas` del resumen. Ninguna ruta del panel crea, cobra o cambia un pago. Contratos en
  `specs/015-pagos-stripe/contracts/`.
- **Frontend**:
  - área: Mi membresía (`area/pantallas/Membresia.tsx`), el resultado del pago
    (`ResultadoPago.tsx`) y Mis pagos (`MisPagos.tsx`), con el aviso del pago sin terminar en
    el inicio;
  - panel: «Cuotas y pagos», la ficha del pago, «Incidencias», el bloque «Cuotas del periodo»
    del resumen y el precio único en el editor del plan.
- **Verificación**: `frontend/scripts/verificar-area-pagos.mjs` (US1–US9, con credenciales
  ficticias y avisos firmados por el propio script; nunca llama a Stripe con una clave real).
  La validación con Stripe en modo de pruebas la hace el propietario (research R24).

## Área Peñasagra: renovación automática (feature 016)

Cuarta feature del área, sobre la 015. Decisiones detalladas en
`specs/016-renovacion-automatica/research.md` (R1–R24); decisiones del propietario P28 (suspender la
desactiva), P29 (cambiar la cuota la desactiva) y P30 (la devolución total revoca).

- **Principio**: la renovación (`suscripciones`) y la vigencia (`anualidades`) son cosas distintas. Una
  suscripción activa no hace socio a nadie: solo una factura pagada concede una anualidad, con las
  fechas de su periodo.
- **Datos** (migración `0014_suscripciones`, aditiva y con `downgrade`):
  - `suscripciones`: una vigente y una pendiente por cuenta como mucho (índices únicos parciales), con
    el importe aceptado, el estado que da Stripe, por qué terminó y si falta cancelarla allí;
  - `aceptaciones_renovacion`: qué aceptó la persona, cuándo y con qué condiciones; nunca se modifica;
  - `pagos` añade la suscripción, el estado de la disputa y cuándo se consultó.
- **Avisos** (`POST /api/stripe/webhook`): de facturas, suscripciones, devoluciones y disputas solo se
  usan el tipo y los identificadores. Antes de aplicar nada se pide a Stripe el estado actual, fuera
  de la transacción, así que ni el orden ni las repeticiones importan. Si no se puede consultar,
  responde 500 y Stripe lo repite.
- **Servicios**:
  - `renovacion.py`: contratar (hoy o al terminar lo pagado), aplicar facturas y suscripciones,
    desactivar, reanudar, el portal y las paradas del sistema. Terminar una renovación aquí y
    cancelarla en Stripe son dos pasos: si falla el segundo, `cancelacion_pendiente` lo recuerda;
  - `economia.py`: devoluciones y disputas. Se copia lo que dice el cobro en Stripe, nunca se suma;
  - `conciliacion.py`: `conciliar-pagos` y «Resincronizar», con las mismas funciones que los avisos.
- **Orden de los bloqueos**: plan → cuenta → suscripción → pago (R8). Lo que sigue a una consulta a
  Stripe se aplica en otra transacción.
- **API**: corredor `POST /api/area/yo/renovacion` (con la versión que vio la persona; 409 si cambió),
  `POST /api/area/yo/renovacion/descartar` y `POST /api/area/yo/portal`; `POST /api/area/yo/checkout`
  admite `renovacion: automatica` con `acepta_renovacion`. Panel
  `POST /api/admin/area/socios/{id}/resincronizar`. Contratos en
  `specs/016-renovacion-automatica/contracts/`.
- **Frontend**: el bloque Renovación (`area/componentes/BloqueRenovacion.tsx`) en Mi membresía y su
  resumen en el inicio; en el panel, la renovación en la ficha del socio y el precio anual en el editor
  del plan.
- **Verificación**: `frontend/scripts/verificar-area-renovacion.mjs`.

## Área Peñasagra: avisos de la cuota y tareas programadas (feature 017)

Quinta feature del área, sobre la cola de correo de la 013. Decisiones detalladas en
`specs/017-avisos-vencimiento/research.md`; decisiones del propietario P31 (días de aviso) y P32
(horario de envío).

- **Principio**: un aviso se decide dos veces. Al crearlo, porque toca; al enviarlo, porque sigue siendo
  verdad. Entre una y otra pueden pasar horas, y la persona puede haber renovado.
- **Datos** (migración `0015_avisos`, aditiva y con `downgrade`):
  - `avisos`: uno por correo sobre la cuota, con su clave de negocio única. Es la base, y no el código,
    la que impide repetir un aviso automático. No guarda la dirección ni el texto;
  - `ajustes_area`: una sola fila con los días, el aviso de caducidad y las horas de la alerta, con
    `version`.
- **Servicios**:
  - `avisos.py`: `situacion` decide qué toca con los mismos estados que ve la persona en Mi membresía;
    `procesar` crea los de fecha; `confirmar` y `de_renovacion` crean los demás dentro de la transacción
    que los causa; el `worker` llama a `antes_de_enviar` en cada intento, que sigue, omite con motivo o
    aplaza;
  - `horario.py`: los días y la franja de envío, siempre en hora peninsular;
  - `lotes.py`: un solo proceso a la vez (*advisory lock*), el registro en `procesos` y la salud que
    pinta el resumen;
  - `avisos_panel.py`: listar, reintentar y reenviar. Las dos acciones bloquean la cuenta antes de mirar;
  - `ajustes_area.py`: leer y guardar los ajustes, con auditoría;
  - `correo/ejemplos.py`: los datos inventados con los que el panel enseña cada plantilla.
- **Orden de los bloqueos**: cuenta → correo → aviso.
- **Tareas**: `infra/scripts/tareas.sh` las escribe en el crontab entre dos marcas y conserva el resto;
  lo llama `deploy.sh`. Cada una es una orden de `app.cli` que termina: no hay otro servicio residente.
- **API**: siete rutas bajo `/api/admin/area` (`/avisos`, `/avisos/{id}/reintentar`,
  `/socios/{id}/avisos`, `/ajustes`, `/plantillas` y `/plantillas/{nombre}`), y el resumen y la ficha
  del socio llevan sus avisos. Contratos en `specs/017-avisos-vencimiento/contracts/`.
- **Frontend**: `Avisos.tsx`, `BloqueAvisos.tsx` (en la ficha del socio), `Ajustes.tsx` y `Plantilla.tsx`
  en `components/admin/area/`, y la alerta y la salud en `Resumen.tsx`.
- **Verificación**: `frontend/scripts/verificar-area-avisos.mjs` e `infra/scripts/probar-tareas.sh`.

## Área Peñasagra: empresas y ventajas para socios (feature 018)

Sexta feature del área, sobre los colaboradores de la web (006) y la membresía (014). Decisiones
detalladas en `specs/018-ventajas-colaboradores/research.md`.

- **Principio**: que una ventaja se vea se decide en cada petición, con un solo instante para las fechas y
  la membresía. No hay estados guardados que caducar ni tarea que los cambie.
- **Datos** (migración `0016_ventajas`, aditiva y con `downgrade`):
  - `fichas_colaborador`: la parte privada de una empresa, una por colaborador (`entidades`). El nombre,
    el logotipo, la web y si está publicada siguen en `entidades`; así `/api/content` no cambia. La FK es
    `RESTRICT`: un colaborador con ficha no se borra (409 con explicación);
  - `ventajas`: el beneficio con sus condiciones, fechas, modalidad (`plan_id`, vacía para todas),
    código y `version`.
- **Servicio** `ventajas.py`: `estado_sql` es la única regla de visibilidad; la usan el directorio del
  socio, los listados, los filtros, el resumen y la vista previa. Además, las altas, la edición y el
  archivado, con auditoría de los nombres de los campos, nunca del código.
- **Privacidad**: `GET /api/area/yo/ventajas` responde 403 sin datos a quien no es socio vigente. Las
  páginas públicas y los listados del panel no llevan códigos, y la búsqueda no los mira.
- **Orden de los bloqueos**: entidad → ficha → ventaja.
- **API**: `/api/area/yo/ventajas` y, bajo `/api/admin/area`, `/empresas` (con `/disponibles`) y
  `/ventajas` (con `/{id}/vista-previa`). Contratos en `specs/018-ventajas-colaboradores/contracts/`.
- **Frontend**: `area/componentes/Ventajas.tsx` pinta el directorio del socio y también la vista previa
  del panel. En `components/admin/area/`: `EmpresasVentajas.tsx`, `AltaEmpresa.tsx`, `FichaEmpresa.tsx`,
  `EditorVentaja.tsx` y `CampoImagen.tsx`. El inicio pide las ventajas aparte del carnet: si fallan, el
  carnet se ve.
- **Verificación**: `frontend/scripts/verificar-area-ventajas.mjs`.

## Área Peñasagra: Pasaporte del corredor (feature 019)

Séptima feature del área, sobre las clasificaciones (006) y las cuentas (013). Decisiones detalladas en
`specs/019-pasaporte/research.md`.

- **Principio**: solo una decisión humana crea o confirma una vinculación. Los datos deportivos no se copian:
  se leen de la clasificación publicada en cada petición. La copia que guarda el expediente sirve para
  contrastar cuando la clasificación cambia.
- **Datos** (migración `0017_pasaporte`, aditiva y con `downgrade`):
  - `solicitudes_vinculo`: quién pide qué resultado y cómo se resolvió. Apunta a la prueba de la edición
    (`carrera_edicion_id`), que sobrevive a borrar y volver a subir la clasificación;
  - `aclaraciones_vinculo`: las preguntas y sus respuestas;
  - `vinculos_resultado`: la fila adjudicada. Dos índices únicos: una fila, una cuenta; y una vinculación
    viva por cuenta y prueba. En revisión no retiene ninguna fila;
  - `ajustes_area.pasaporte_acceso`: `cerrado` (inicial), `cuentas` o `socios`.
- **Servicios**:
  - `vinculos.py`: solicitar, responder, decidir, confirmar y retirar. `invalidar` deja en revisión lo que
    apuntaba a una clasificación; `clasificaciones.py` la llama en su misma transacción al sustituir, cambiar
    de prueba o borrar, también con el área apagada;
  - `pasaporte.py`: el acceso, el historial, las estadísticas y las marcas, que se calculan en el servidor;
  - `diploma.py`: el PDF, con ReportLab y las tipografías de `app/recursos/diploma/`. No se guarda.
- **Puesto de categoría**: `clasificaciones.puesto_categoria_sql`, junto al podio y con sus mismos empates
  (P12).
- **Privacidad**: quien solicita nunca sabe si el resultado es de otra cuenta. El comentario, las preguntas y
  los motivos no van a Auditoría ni a los listados. La baja de la cuenta borra sus expedientes. `/api/content`
  no cambia.
- **Orden de los bloqueos**: cuenta → clasificación → solicitud → vinculación.
- **API**: `/api/area/pasaporte/opciones`, `/api/area/yo/pasaporte`, `/api/area/yo/vinculos` y
  `/api/area/yo/participaciones/{id}/diploma`; en `/api/admin/area`, `/vinculos` y `/vinculos-resultado`.
  `GET /api/area/sesion` dice si el Pasaporte está abierto. Contratos en `specs/019-pasaporte/contracts/`.
- **Frontend**: `area/pantallas/Pasaporte.tsx` y `VincularParticipacion.tsx`; en `components/admin/area/`,
  `Vinculaciones.tsx` y `FichaVinculacion.tsx`; y `components/admin/VinculosClasificacion.tsx`, los avisos en
  la sección de Clasificaciones, que solo pide datos con el área encendida.
- **Verificación**: `frontend/scripts/verificar-area-pasaporte.mjs`.

## Área Peñasagra: quedadas y archivos privados (feature 020)

Octava feature del área, sobre la membresía (014). Decisiones detalladas en `specs/020-quedadas/research.md`.

- **Datos** (migración `0018_quedadas`, aditiva y con `downgrade`):
  - `designaciones_organizador`: quién puede convocar, desde cuándo y, si se revoca, por qué. Un índice único
    impide dos vigentes de la misma cuenta;
  - `quedadas`: la ficha, el aforo (opcional), la audiencia (`socios` o `cuentas`) y el estado (`publicada` o
    `cancelada`). Abierta, completa, cerrada y realizada se calculan, no se guardan;
  - `inscripciones_quedada`: una fila por persona y quedada, confirmada o cancelada. El recuento se cuenta;
  - `archivos_privados`: el objeto, su huella y el recurso al que pertenece. Aparte de `archivos`, que es pública.
- **Servicios**:
  - `quedadas.py`: `visible_sql` (quién ve qué), `situacion_de`, `apuntar` y `dejar`, `editar` y `cancelar`, y lo
    del panel. La última plaza se decide con la fila de la quedada bloqueada y la hora tomada después del bloqueo;
  - `designaciones.py`: designar, revocar y `vigente`;
  - `archivos_privados.py`: subir, adjuntar, sustituir y limpiar. El track sustituido se borra tras confirmar la
    edición; si el almacenamiento falla, queda suelto, sin que nadie pueda descargarlo, hasta la limpieza.
- **Descarga**: `GET` y `HEAD /api/area/archivos/{id}` revalidan el permiso del recurso padre cada vez y responden
  con `private, no-store` y como adjunto. Lo que no existe y lo que no se puede ver dan el mismo 404. `/media`
  rechaza cualquier clave con `privado/`.
- **Correo**: `quedada_cancelada`, uno por plaza confirmada y con clave única, en la transacción de la cancelación.
- **Orden de los bloqueos**: cuenta (`FOR KEY SHARE`) → quedada → inscripción o archivo.
- **API**: `/api/area/quedadas` y `/api/area/archivos`; en `/api/admin/area`, `/quedadas`, `/organizadores` y
  `/archivos`. `GET /api/area/yo` dice si la cuenta organiza. Contratos en `specs/020-quedadas/contracts/`.
- **Frontend**: `area/pantallas/Quedadas.tsx`, `FichaQuedada.tsx` y `EditorQuedada.tsx`; en
  `components/admin/area/`, `Quedadas.tsx`, `FichaQuedada.tsx` y `Organizadores.tsx`. El formulario
  (`area/componentes/FormularioQuedada.tsx`) es el mismo en los dos sitios. Las rutas llevan el número de la
  quedada: Caddy las admite por su forma y la API dice si existe.
- **Verificación**: `frontend/scripts/verificar-area-quedadas.mjs`.

## Área Peñasagra: biblioteca de rutas (feature 021)

Novena feature del área, sobre las quedadas (020). Decisiones detalladas en `specs/021-rutas/research.md`.

- **Datos** (migración `0019_rutas`, aditiva y con `downgrade`):
  - `rutas`: el recorrido, su autor (una cuenta o un administrador), su track y el estado (`publicada` o `retirada`);
  - `quedadas.ruta_id`: el enlace a la ruta de la que partió, sin más dependencia;
  - `archivos_privados.analisis`: distancia, desnivel y perfil del track, sin coordenadas. Se calcula una vez, al
    subirlo.
- **Servicios**:
  - `rutas.py`: `_visible_sql` (qué rutas existen para cada persona), el catálogo, la edición con `version`, retirar y
    publicar, y lo del panel. Quién consulta la biblioteca lo decide `Quien.ve_biblioteca`, en `quedadas.py`;
  - `analisis_gpx.py`: lee el track con `defusedxml`, suma la distancia por tramos, suaviza la altitud para no contar
    el ruido del GPS como subida y resume el perfil en 200 puntos como máximo.
- **Independencia**: elegir una ruta copia sus datos en el formulario y su track en un archivo nuevo, a nombre de quien
  organiza (`rutas.copiar_track`). Una quedada nunca lee de su ruta más que el título del enlace.
- **Descarga**: la de la 020, con su propio permiso para el recurso `ruta`.
- **Orden de los bloqueos**: cuenta (`FOR KEY SHARE`) → quedada → ruta → archivo.
- **API**: `/api/area/rutas` y `/api/admin/area/rutas`; `POST …/{id}/copiar-track` da la copia, y la subida admite
  `?para=ruta`. Contratos en `specs/021-rutas/contracts/`.
- **Frontend**: `area/pantallas/Rutas.tsx`, `FichaRuta.tsx` y `EditorRuta.tsx`; en `components/admin/area/`,
  `Rutas.tsx` y `FichaRuta.tsx`. El área y el panel comparten `FormularioRuta.tsx`, `SelectorRuta.tsx` (elegir una
  ruta en una quedada) y `PerfilAltitud.tsx`, un SVG propio sin librerías. `componentes/envio.tsx` reúne lo que
  comparten los formularios de una quedada y de una ruta: errores, envío y sesión caducada.
- **Verificación**: `frontend/scripts/verificar-area-rutas.mjs`.

## Área Peñasagra: artículos exclusivos (feature 022)

Décima feature del área, sobre los pagos (015 y 016). Decisiones detalladas en `specs/022-articulos-exclusivos/research.md`.

- **Datos** (migración `0020_articulos`, aditiva y con `downgrade`):
  - `campanas`: el plazo, la recogida, las condiciones con su versión y el estado (`borrador`, `abierta` o `cerrada`);
  - `articulos`: foto, modalidad, precio en céntimos y variantes, cada uno con su `version`;
  - `pedidos`: copia de lo que se aceptó, estado económico y logístico, `en_corte` y su pago, si lo tiene. Un índice único
    parcial sobre la cuenta y el artículo garantiza una unidad por socio (P42).
- **Servicios**:
  - `campanas.py`: el catálogo (una sola regla de qué se ofrece, `en_plazo`), lo que falta para abrir, el cierre y el fichero;
  - `pedidos.py`: pedir, anular, avanzar, admitir y lo que hace un cobro, una caducidad o una devolución.
- **Un pago más**: la compra es una fila de `pagos` con `finalidad = 'pedido_articulo'`. El aviso firmado, la consulta del
  resultado, el recibo, la caducidad y `revisar-pagos` son los de la cuota. `pagos` llama a `pedidos.concluir_cobro`,
  `soltar` y el resto en la misma transacción, así que un pedido y su pago no pueden discrepar. El precio va en línea a
  Stripe (`PrecioEnLinea`), sin crear nada en su panel.
- **Corte**: cerrar fija `en_corte` en todos los pedidos. Las unidades del encargo son esas; lo admitido o anulado después
  es la diferencia y se muestra aparte.
- **Orden de los bloqueos**: cuenta → suscripción → pago → campaña → pedido.
- **API**: `/api/area/campanas`, `/articulos/{id}` y `/yo/pedidos`; en el panel, `/campanas`, `/articulos` y `/pedidos`.
  Contratos en `specs/022-articulos-exclusivos/contracts/`.
- **Frontend**: `area/pantallas/Articulos.tsx`, `FichaArticulo.tsx` y `MisPedidos.tsx`; en `components/admin/area/`,
  `Campanas.tsx`, `FichaCampana.tsx`, `Pedidos.tsx` y `FichaPedido.tsx`.
- **Verificación**: `frontend/scripts/verificar-area-articulos.mjs`, también con `--stripe`.

## Área Peñasagra: boletín, documentos y transparencia (feature 023)

Undécima feature del área, sobre los archivos privados (020). Decisiones detalladas en `specs/023-asociacion/research.md`.

- **Datos** (migración `0021_asociacion`, aditiva y con `downgrade`):
  - `publicaciones`: boletín, documento o resumen económico, con su audiencia (`socios` o `cuentas`), su estado
    (`borrador`, `publicada` o `retirada`), su PDF y su foto. Un índice único parcial impide dos resúmenes publicados del
    mismo ejercicio;
  - `partidas_ejercicio`: los conceptos de un resumen, en céntimos y en su orden. El total no se guarda: se suma.
- **Servicios**:
  - `publicaciones.py`: `visible_sql` es la única regla de quién ve qué. La usan la sección, los ejercicios que se ofrecen,
    el detalle y la descarga, así que retirar una publicación o perder la cuota corta el acceso en la petición siguiente.
    `lo_que_falta` decide si se puede publicar y si una publicada admite un cambio;
  - `fotos.py`: rehace la foto a partir de sus píxeles (Pillow). No quita los datos que conoce: no copia ninguno.
- **Archivos**: los de la 020, con el recurso `publicacion`. La subida admite `?para=publicacion` (PDF) y `?para=foto`, y
  solo desde el panel.
- **Orden de los bloqueos**: publicación → archivo.
- **API**: `/api/area/asociacion`, `/publicaciones` y `/{id}`; en el panel, `/api/admin/area/publicaciones`. La vista previa
  responde con la misma salida que recibe un corredor. Contratos en `specs/023-asociacion/contracts/`.
- **Frontend**: `area/pantallas/Asociacion.tsx` y `FichaPublicacion.tsx`; en `components/admin/area/`, `Publicaciones.tsx`,
  `FichaPublicacion.tsx`, `FormularioPublicacion.tsx` y `Partidas.tsx`. El área y la vista previa del panel comparten
  `VistaPublicacion.tsx` y `Reparto.tsx`: una tabla con un anillo en SVG propio, sin librerías. `BotonArchivo.tsx` y
  `CampoArchivo.tsx` son la descarga y la subida de cualquier archivo privado, también las del track.
- **Verificación**: `frontend/scripts/verificar-area-asociacion.mjs`.

## Área Peñasagra: envíos masivos de correo (feature 024)

Duodécima feature del área, sobre la cola de correo (013) y el horario de los avisos (017). Decisiones detalladas en
`specs/024-comunicaciones/research.md`.

- **Datos** (migración `0022_envios`, aditiva y con `downgrade`):
  - `envios`: el asunto, el texto, el tipo (`novedades` o `informacion`), la audiencia, su estado (`borrador`, `programado`,
    `enviando`, `enviado`, `detenido` o `cancelado`) y sus fechas. Las cifras no se guardan: se cuentan de sus correos;
  - `correos`: el envío al que pertenece cada uno, por qué se omitió y cuándo se intentó. La clave única `envio:<envío>:<cuenta>`
    impide dos correos del mismo envío a una persona. La fila no guarda la dirección ni el texto;
  - `ajustes_area.informacion_a_socios`, apagado.
- **Servicios**:
  - `audiencias.py`: `motivo_sql` es la única regla de quién lo recibe. Con ella se cuenta, se generan los correos y se
    comprueba cada uno justo antes de entregarlo;
  - `envios.py`: redactar, confirmar con el número que se ha visto, programar, cancelar, detener y reintentar;
  - `salida_envios.py`: empezar un envío, reclamar el siguiente correo y componerlo en ese momento, y cerrar los terminados;
  - `baja.py`: el código del enlace, derivado de `CARNET_SECRETO` con su propio prefijo. No se guarda.
- **Cola**: `correo.procesar_lote` atiende primero los correos de siempre y, si no queda ninguno, los de los envíos de uno en
  uno, mirando antes de cada uno si ha llegado otro. Un cerrojo de la base y la hora de cada intento limitan el ritmo
  (`CORREO_MAX_POR_MINUTO`), también con dos procesos. Si uno muere, su correo vuelve a la cola a los cinco minutos.
- **Orden de los bloqueos**: publicación → envío → correos.
- **API**: en el panel, `/api/admin/area/envios`; sin sesión, `/api/area/comunicaciones/baja` y `/baja/un-clic`, a la que llama
  el programa de correo (`List-Unsubscribe`, RFC 8058). Contratos en `specs/024-comunicaciones/contracts/`.
- **Frontend**: `area/pantallas/BajaComunicaciones.tsx`; en `components/admin/area/`, `Comunicaciones.tsx`, `FichaEnvio.tsx`,
  `FormularioEnvio.tsx`, `ConfirmarEnvio.tsx` y `Recuento.tsx`. `CorreoCompuesto.tsx` enseña un correo con las mismas partes
  con las que se compone, también en las plantillas de los Ajustes.
- **Verificación**: `frontend/scripts/verificar-area-comunicaciones.mjs`, con la cola procesada a una hora fija.

## Área Peñasagra: abrir por partes, datos personales y operación (feature 025)

Última feature del área. No añade secciones: la deja lista para abrirse por partes y para operarla. Decisiones detalladas
en `specs/025-cierre-area/research.md`.

- **Datos** (migración `0023_modulos`, aditiva y con `downgrade`): el estado de cada módulo en `ajustes_area` y un motivo más
  por el que se omite un correo (`copia_restaurada`). Sin tablas nuevas.
- **Módulos** (decisión P46): `services/modulos.py` tiene los estados (`abierto`, `pausa` o `cerrado`) y sus textos.
  - Los aplica una dependencia por *router* (`api/deps_area.py`): una escritura nueva queda protegida sin acordarse de ella.
  - En pausa se consulta, pero no se escribe. Lo que alguien puede hacer siempre para dejar de participar (cancelar una
    plaza, anular un pedido, darse de baja) está en `SALIDAS`. Cerrar la cuota no detiene los pagos empezados, los avisos de
    Stripe ni las renovaciones contratadas.
  - El estado se lee en cada petición: un cambio en «Ajustes del área» vale desde la siguiente.
- **Datos personales** (decisiones P47 y P48):
  - `services/inventario.py` dice qué guarda cada tabla de una persona, cuánto tiempo y qué pasa con la baja. De ahí salen la
    descarga de los datos propios (`mis_datos.py`), la limpieza diaria (`limpieza.py`) y las pruebas que obligan a declarar
    cada tabla nueva. El mismo contenido, para leerlo, en `docs/socios/DATOS_PERSONALES.md`;
  - `services/huella.py` vacía con la baja los textos libres que hablan de la persona.
- **Operación**:
  - `services/restauracion.py` prepara una copia recién restaurada para que no repita correos ni números y no devuelva bajas
    ni accesos cortados. Los lee `situacion.py` en la base que se sustituye. `restore.sh` la restaura en una base aparte, que
    solo sustituye a la actual si vale;
  - `services/estado_area.py` y `services/comprobacion_stripe.py` responden a dos órdenes de solo lectura: `estado-area` y
    `comprobar-stripe`;
  - `deploy.sh --volver` regresa a la versión anterior sin tocar la base (`docs/operacion.md`, secciones 8 y 28).
- **Permisos**: `backend/tests/test_permisos.py` clasifica todas las operaciones del área, de su panel y de Stripe por quién
  puede usarlas, y prueba cada una con cada tipo de sesión. Una operación sin clasificar hace fallar las pruebas.
- **Tamaño de las peticiones**: lo limita Caddy antes de que lleguen a la API (véase «Archivos»).
- **Peso de la portada**: el panel se carga aparte, como el área. `frontend/plugins/peso-portada.ts` hace fallar la
  construcción si la portada pasa del límite o si le entra código del panel o del área.
- **Frontend**: `area/pantallas/ModuloSinAbrir.tsx` y `area/componentes/Modulo.tsx`; en `components/admin/area/`,
  `BloqueModulos.tsx` y `AvisoModulo.tsx`.
- **Verificación**: `verificar-area-modulos.mjs`, los cinco `verificar-recorrido-*.mjs`, `verificar-area-pantallas.mjs`,
  `verificar-limites.mjs` e `infra/scripts/ensayo-area.sh`. Qué prueba demuestra cada caso de aceptación:
  `docs/socios/TRAZABILIDAD.md`.

## Cierre para el lanzamiento (feature 011)

- **404 y metadatos de detalle**:
  - Las rutas con HTML estático no cambian. El resto se reescribe a `plantilla.html` con
    `templates`, que pide `GET /api/meta?ruta=…` mediante `httpInclude`.
  - La API responde siempre 200 (`text/plain`): el marcador `<!-- meta -->` seguido de las
    etiquetas escapadas (título, descripción, `og:*`, `twitter:*` y canónica), o `no-encontrada`.
  - Con `no-encontrada`, la plantilla llama a `httpError 404` y `handle_errors` sirve `404.html`
    con estado 404. El SPA ve la marca `estado-pagina` y muestra «Este sendero no está en el
    mapa.».
  - Si la plantilla falla (API caída), `handle_errors` sirve `app.html` con 200 y el SPA muestra
    su aviso de respaldo. En ese caso tampoco se puede distinguir una ruta inexistente.
  - Detalles con metadatos propios: noticias, álbumes, pruebas (`/carreras` y `/recorridos`) y
    `/clasificaciones/{año}` con clasificaciones publicadas.
  - Los 404 y 405 genéricos de la API salen en español.
- **Cabeceras**:
  - Caddy añade una CSP por defecto (`?Content-Security-Policy`): solo `self`, imágenes `https:`
    y `data:`, y `frame-src` de Wikiloc. `/media` conserva su CSP propia (`default-src 'none';
    sandbox`).
  - `X-Frame-Options`, `Referrer-Policy` y `nosniff` siguen igual.
- **`/pantallas`** (decisión P5): `PANTALLAS=si|no` en el servicio `web`; con `no` (producción y
  valor por defecto), `error 404`.
- **Operación**:
  - `infra/scripts/verificar-copia.sh` comprueba la restauración tabla a tabla y archivo a archivo.
  - `python -m app.cli limpiar-archivos [--horas N] [--borrar]` lista o borra (tras escribir
    «BORRAR») los archivos sin referencias `/media/<clave>` en ninguna tabla con más de N horas.
  - El almacenamiento tiene `borrar` (local y S3).
- **Pruebas**: pytest usa `httpx2` (sin avisos).

## Persistencia del panel por recursos (desde la feature 004)

`Admin.tsx` guarda siempre un `SiteData` completo con `save()`. `frontend/src/lib/persistencia.ts`
(`guardarCambios`) compara el estado anterior con el nuevo y reparte los cambios:

| Cambio | Destino |
|---|---|
| `settings.edition`, `date`, `countdown` | `PUT /api/admin/evento` |
| prueba nueva o editada | `PUT /api/admin/carreras/{id}` (con `version`) |
| prueba borrada | `DELETE /api/admin/carreras/{id}?version=N` |
| `settings.registrationsOpen`, `registrationMessage`, `solidarityRegistration` | `PUT /api/admin/inscripciones` (después de las pruebas y del evento) |
| `news[]` | `PUT/DELETE /api/admin/noticias/{id}` (007) |
| `albums[]` | `PUT/DELETE /api/admin/albumes/{id}` (008) |
| `sponsors[]` y `collaborators[]` | `PUT/DELETE /api/admin/entidades/patrocinadores/{id}` y `…/colaboradores/{id}` (009) |
| `regulation` | `PUT /api/admin/reglamento` (010; después de las inscripciones, con la versión de la edición) |
| `settings.email`, `phone`, `instagram` | `PUT /api/admin/contacto` (010; con `contactVersion`) |
| cualquier otro cambio | Se rechaza en el cliente con «Esta sección del panel todavía no guarda cambios.», sin llamar al servidor |

Después se relee `GET /api/content?admin=1`, así que el panel muestra lo que confirmó el
servidor, con sus versiones. Cada feature siguiente añade su recurso a este módulo.

## Evento y carreras (feature 004)

- **Tablas**:
  - `ediciones`: año único, `fecha_hora` timestamptz nula, contador, `es_actual` (índice único
    parcial) y `version`.
  - `carreras`: el `slug` es la URL estable.
  - `carreras_edicion`: UNIQUE por carrera y edición, con los datos de la prueba, `publicada` y
    `version`.
- **Ficha mostrada**: la web enseña la ficha *publicada* de año más alto; el panel, la de año más
  alto en cualquier estado. Cambiar la edición de una prueba crea otra ficha y la anterior queda
  como histórico.
- **Fechas**: la API acepta ISO con zona o una hora local interpretada en Europe/Madrid (`fold=0`)
  y devuelve ISO UTC `…Z` (`app/services/fechas.py`).
- **Errores**: 409 con «Otra persona ha modificado estos datos…» ante una versión obsoleta; 400
  con «Revisa el campo «…».» ante un dato no válido.
- **Importación**: `python -m app.cli importar-inicial` carga las ediciones 2026 (11/07/2026 09:00)
  y 2027 (actual, sin fecha) y las 3 pruebas con datos de 2026. Solo rellena las partes vacías;
  `--reemplazar` exige confirmación escrita.
- **`/api/content`**: `settings.edition`, `date`, `countdown` y `races` salen de PostgreSQL. Sin
  ediciones ni pruebas (base sin inicializar), se sirve la semilla.

## Reglamento y contacto (feature 010)

- **Reglamento**:
  - Columna `ediciones.reglamento` (hasta 200 000 caracteres). Comparte la versión de la edición
    con el evento y las inscripciones.
  - La web y el editor muestran el de la edición actual o, si no tiene, el de la edición más
    reciente que lo tenga (hoy, la referencia de 2026). Si ninguna edición tiene reglamento, se
    sirve el de la semilla, como en una base sin inicializar, para que `/reglamento` nunca quede
    vacío.
  - Se normalizan los saltos de línea y se recortan los espacios exteriores; el resto se guarda
    íntegro.
- **Contacto**: tabla `configuracion` de fila única (`id = 1`), con correo, teléfono, Instagram
  (`https://` en `instagram.com`) y `version`. `/contacto` deriva el usuario de Instagram del
  enlace (`lib/contacto.ts`). «Imanol» y «Plaza de Cosío» siguen fijos (DISCREPANCIAS C2).
- **Formulario de contacto**: sigue preparando un `mailto` al correo configurado, sin envío por
  servidor.
- **Importación**:
  - El reglamento de la semilla se asocia a la edición 2026 si ninguna edición tiene reglamento.
  - El contacto se importa si no hay configuración.

## Patrocinadores y colaboradores (feature 009)

- **Tabla** `entidades`: `tipo` (`patrocinador` o `colaborador`), `slug` único dentro del tipo,
  nombre, logotipo obligatorio, `web` (vacía o https sin credenciales), `orden`, `publicada` y
  `version`. El mismo identificador en las dos secciones son dos entidades distintas.
- **Endpoints**: `PUT` y `DELETE` en `/api/admin/entidades/{seccion}/{id}`, con `seccion` =
  `patrocinadores` o `colaboradores`. Borrar no borra el archivo del logotipo.
- **Orden público**: `orden` y, en caso de empate, fecha de alta. Solo se publican las visibles.
  Con web, el logo se enlaza en una pestaña nueva; sin web, es informativo.
- **Mensajes**: los errores de validación usan los nombres del formulario de la sección
  («logotipo», «web de la entidad»; `ETIQUETAS_POR_RUTA` en `app/main.py`).
- **Importación**: los 8 patrocinadores aprobados, sin web, si la tabla está vacía. Colaboradores
  vacíos (D3).

## Galería (feature 008)

- **Tablas**:
  - `albumes`: `slug`, título, año, portada obligatoria, `url_externa` (https), `publicado`,
    `orden` y `version`.
  - `fotografias`: `album_id`, imagen, `alt` y `orden`.
- **Endpoints**: `PUT` y `DELETE` en `/api/admin/albumes/{id}`. El `PUT` sustituye la lista de
  fotos en la misma transacción. Quitar fotos o borrar álbumes no borra archivos.
- **Contrato**: `albums[]` añade `photoAlts`, que por defecto es «{título} · fotografía N»
  (DISCREPANCIAS M7). Orden público: año descendente y después `orden`.
- **Visor**: el foco queda atrapado (Tab/Mayús+Tab), Escape cierra y el foco vuelve a la miniatura.
  Sin cambios visuales.
- **Importación**: los 3 álbumes históricos con sus enlaces de Google Fotos, si la tabla está vacía.

## Noticias (feature 007)

- **Tabla**: `noticias` con `slug` (URL), título, categoría, `fecha` (día, nula), imagen, extracto,
  cuerpo de texto plano, `publicada` y `version`.
- **Orden**: `fecha DESC NULLS FIRST, creado_en DESC`. Las noticias sin fecha son anuncios
  vigentes y van arriba.
- **Endpoints**: `PUT` y `DELETE` en `/api/admin/noticias/{id}`, con versión (409), mediante
  `persistencia.ts` (`recursoSimple`). Las nuevas son borradores.
- **Importación**: `importar-inicial` carga la noticia de la semilla y la de producción
  (`gracias-trail-2026`, con su imagen en `/reused/noticias/`) si la tabla está vacía.

## Clasificaciones CSV (feature 006)

- **Tablas**:
  - `clasificaciones`: `identificador` único y `carrera_edicion_id` UNIQUE con FK RESTRICT, que
    impide borrar una prueba clasificada.
  - `resultados`: `orden`, `posicion` (NULL o 1–100000), dorsal y tiempo como texto, `busqueda`
    sin tildes, e índice único `(clasificacion_id, lower(dorsal)) WHERE dorsal <> ''`.
  - `importaciones_csv`: importación temporal por sesión.
- **Lector**: `app/services/csv_clasificaciones.py` adapta el lector TS de la propuesta con los
  mismos límites, alias (incluido `meta`) y mensajes por fila.
- **Flujo del panel**: lectura, mapeo y vista previa en el cliente. Después:
  1. `POST /api/admin/clasificaciones/vista-previa` valida en el servidor y guarda la importación
     temporal; devuelve un token.
  2. `PUT /api/admin/clasificaciones/{id}` con `importToken` sustituye las filas en una
     transacción. Cualquier fallo deja la clasificación anterior.
- **Web**: `GET /api/clasificaciones/{id}/participantes?q=&categoria=&sexo=&pagina=` (páginas de
  50; solo clasificaciones publicadas). `/api/content` público solo envía metadatos y
  `participants`. `ClassificationTable` consulta al servidor con el mismo marcado.
  `/clasificaciones/{año}` fija el año.
- **Operador**: `python -m app.cli importar-clasificacion --carrera … --edicion … --titulo …
  [--publicar] [--sustituir] < archivo.csv` (UTF-8 o Windows-1252).
- **Dorsal**: obligatorio solo para clasificados (decisión P3).

## Inscripciones y Dorsal Solidario (feature 005)

- **Datos**: columnas `inscripciones_abiertas`, `mensaje_inscripciones` (1–2000 caracteres al
  escribir) y `url_dorsal_solidario` en `ediciones`. La versión es la misma de la edición
  (compartida con el evento).
- **Endpoint**: `GET` y `PUT` en `/api/admin/inscripciones`. No se pueden abrir sin un destino
  válido: URL del dorsal válida o alguna prueba cuya ficha publicada más reciente tenga enlace.
  En caso contrario, 400.
- **Destinos externos** (`url_externa_segura`): vacío o `https://` con host, sin credenciales ni
  espacios, de hasta 2200 caracteres. Se aplica a la URL del dorsal y a `races[].registration`.
- **Web**: el componente aprobado `DorsalSolidario` aplica la matriz. Con las inscripciones
  cerradas, `/inscripciones` muestra su estado cerrado en lugar del bloque.
- **Importación**: `importar-inicial` rellena estos campos en la edición actual solo si siguen en
  sus valores por defecto.

## Archivos (feature 003)

- **Subida**: `POST /api/upload` con la protección de escritura de la 002. Acepta JPEG, PNG, WebP,
  PDF y GPX.
  - El tipo se detecta por los bytes mágicos.
  - El GPX se analiza con `defusedxml`: sin DTD ni entidades, raíz `gpx`.
  - SVG, HTML y cualquier otro formato se rechazan.
  - Límite de 10 MB (`UPLOAD_MAX_BYTES`): Caddy corta a 11 MB y la API a 10 MB, ambos con 413 en
    JSON. Fuera de las subidas, Caddy admite 5 MB en `/api/admin/*` y 512 KB en el resto de la API (025);
    lo comprueba `frontend/scripts/verificar-limites.mjs`.
  - Clave aleatoria `uuid4().hex.<ext>`. Primero se guarda el objeto y después la fila en
    `archivos` (tipo, tamaño, sha256, nombre saneado, quién lo subió y cuándo). Si falla el
    almacenamiento: 503 sin fila.
- **Entrega**: `GET` y `HEAD` de `/media/{clave}` son públicos (la clave no se puede adivinar).
  Cualquier otra ruta bajo `/media/` devuelve el mismo 404 genérico.
  - Cabeceras: caché inmutable de 1 año, ETag = sha256 (con 304), `nosniff` y
    `CSP default-src 'none'; sandbox`.
  - Los GPX se descargan con nombre saneado.
  - Una clave no válida o inexistente devuelve 404 genérico.
- **Almacenamiento** (`app/storage/`): se elige con `ALMACENAMIENTO`.
  - `local`: volumen `media` en `/data/media`, con escritura atómica.
  - `s3`: `boto3` con `endpoint_url`, para Cloudflare R2 en producción.
  - Las credenciales solo existen en el servidor.
  - En desarrollo y pruebas, el servidor S3 es moto (`motoserver/moto:5.2.5`, servicio `s3-dev`);
    la imagen pública de MinIO ya no está disponible.
  - `compose.s3.yaml` arranca la API completa en modo S3, sin publicar puertos.
- **Referencias de contenido** (`app/core/referencias.py`): se aceptan valores vacíos,
  `/reused/…` (sin `..`), `/media/<clave>` o `https://` sin credenciales, de hasta 2200
  caracteres. Las features 004–010 las validan con esta regla.
- **Recursos estáticos**: `/reused/`, `/images/`, `/fonts/` y `/templates/` siguen sirviéndose
  desde `frontend/public` sin cambios.
- **Archivos privados** (020 y 021): los tracks de las quedadas y las rutas no pasan por aquí. Tienen su tabla, su prefijo
  (`privado/`) y su descarga con permiso; `/media` los responde con el 404 genérico.
- **Sin borrado físico**: retirar contenido no borra archivos. La limpieza de archivos sin uso
  llega en la 011.

## Seguridad del panel (feature 002)

- **Cuentas**:
  - Solo se crean con el comando de operador `python -m app.cli`: `crear-admin`,
    `restablecer-password`, `desactivar`, `activar`, `revocar-sesiones` y `listar-admins`. No hay
    registro público.
  - Contraseñas en Argon2id (`argon2-cffi`), de 12 a 128 caracteres y distintas del usuario.
  - La contraseña se introduce de forma oculta o por `--password-stdin`, nunca como argumento.
- **Sesión**:
  - Token opaco de 256 bits en la cookie `penasagra_admin`, con `HttpOnly`, `SameSite=Strict` y
    `Path=/`. El atributo `Secure` depende de `COOKIE_SECURE`, que es `true` por defecto y
    `false` solo en el Compose de desarrollo por HTTP.
  - Caduca a las 8 h exactas (`SESSION_HOURS`). En PostgreSQL solo se guarda la huella SHA-256.
  - Se revoca al cerrar sesión, desactivar la cuenta, restablecer la contraseña o mediante
    `revocar-sesiones`.
- **Escrituras**: se comprueban por este orden.
  1. **Origin** ∈ {`PUBLIC_ORIGIN`} ∪ `ORIGENES_PERMITIDOS`; si no, 403.
  2. **Sesión** válida; si no, 401.
  3. **CSRF** de doble envío vinculado a la sesión: la cookie legible `penasagra_csrf` debe ir
     también en la cabecera `X-CSRF-Token`; si no, 403.

  El panel usa `frontend/src/lib/api.ts` (`apiFetch`). `/api/session` vuelve a emitir el
  comprobante si falta.
- **Límite de acceso**:
  - Máximo de 8 fallos en 15 minutos por IP (`LOGIN_MAX_INTENTOS`, `LOGIN_VENTANA_MINUTOS`), con
    respuesta 429 y `Retry-After`.
  - Se guarda en la tabla `limites_login` (clave = huella de la IP) con `SELECT … FOR UPDATE`.
  - La IP real llega en el `X-Forwarded-For` que pone Caddy, que ignora el del cliente. Uvicorn
    usa `--proxy-headers` y confía en él (`FORWARDED_ALLOW_IPS=*`) solo porque la API no es
    accesible fuera de la red interna. Uvicorn lee esa variable del entorno, así que el
    Dockerfile no la fija. Comprobado: la clave es la huella de la IP real del cliente, no la de
    Caddy ni la de un `X-Forwarded-For` falsificado.
- **Errores**:
  - Mensaje genérico idéntico para usuario inexistente, contraseña errónea y cuenta inactiva.
  - Tiempo igualado con un hash ficticio.
  - Con la base caída: 503 genérico. Si la API no responde, Caddy devuelve 503 en JSON
    (`handle_errors`).
- **Escrituras**: todas son recursos reales con la protección completa. `PUT /api/content` y el
  501 transitorio se retiraron en la feature 010; las pruebas de protección usan
  `PUT /api/admin/contacto`.
- **Otras cabeceras**: Caddy añade `nosniff`, `Referrer-Policy` y `X-Frame-Options: SAMEORIGIN`.
  La CSP completa se define en la feature 011 (iframe de Wikiloc).
- **Sin secretos en el repositorio**: `.env` está ignorado y `.env.example` solo contiene valores
  de desarrollo.
