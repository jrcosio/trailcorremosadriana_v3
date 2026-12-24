# Desarrollo local

Requisitos: Docker con Compose v2. Para trabajar con el frontend fuera de contenedores: Node
≥ 22.13 y npm. No hacen falta `datos_iniciales/` ni credenciales de producción.

## Arranque (flujo único)

```bash
cp .env.example .env            # opcional: Compose ya trae los mismos valores de desarrollo
docker compose build
docker compose up -d db
docker compose run --rm api alembic upgrade head    # paso explícito de esquema
docker compose run --rm api python -m app.cli importar-inicial   # datos aprobados (solo partes vacías)
docker compose up -d
curl -s localhost:8080/api/ready                     # {"estado":"disponible"}
```

La web queda en <http://localhost:8080>.

### Administrador local

```bash
docker compose run --rm api python -m app.cli crear-admin admin   # pide la contraseña dos veces
```

El panel está en <http://localhost:8080/admin>. Otros comandos de operador: `restablecer-password`,
`desactivar`, `activar`, `revocar-sesiones` y `listar-admins`
(`specs/002-administrador/contracts/cli-operador.md`).

Para desbloquear el acceso en local tras 8 intentos fallidos:
`docker compose exec db psql -U trail -c 'DELETE FROM limites_login'`. PostgreSQL y la API no publican puertos con
`compose.yaml`.

Cada vez que una feature añada migraciones hay que repetir `alembic upgrade head`. Mientras
falten, `/api/ready` responde `migraciones_pendientes`.

## Clasificaciones reales de 2026 (una vez, en local)

Los CSV contienen datos personales y no se versionan. Se importan desde los archivos originales:

```bash
D=datos_iniciales/trailcorremosadriana_v2/datos/2026
docker compose run --rm -T api python -m app.cli importar-clasificacion --carrera trail-27k --edicion 2026 \
  --titulo "Clasificación Trail Peñasagra 2026" --archivo Clasificacion_27km.csv --publicar < $D/Clasificacion_27km.csv
# Igual para speed-14k (Clasificacion_14km.csv) y familiar-7k (Clasificacion_marcha.csv)
```

## Almacenamiento S3 en desarrollo

```bash
docker compose -f compose.yaml -f compose.s3.yaml up -d   # API con ALMACENAMIENTO=s3 contra moto (s3-dev)
docker compose up -d                                       # volver al almacenamiento local
```

Los archivos subidos en un modo no están en el otro: la base guarda la referencia, pero los
bytes se quedan en su almacenamiento. En producción (Cloudflare R2) se configuran las variables
`S3_*` reales en el entorno del servidor, nunca en el repositorio.

## Frontend con recarga en caliente

```bash
docker compose -f compose.yaml -f compose.dev.yaml up -d db api   # API en 127.0.0.1:8000
cd frontend && npm ci && npm run dev                               # http://localhost:5173
```

El servidor de Vite hace proxy de `/api` y `/media` a `127.0.0.1:8000` (variable
`API_DESARROLLO`).

### Área Peñasagra en local (feature 013)

Con `compose.dev.yaml` el área está encendida (`AREA_ACTIVA=si`) y el correo va a **Mailpit**,
un buzón de desarrollo que nunca entrega correo real:

```bash
dc() { docker compose -f compose.yaml -f compose.dev.yaml "$@"; }   # zsh: función, no variable
dc up -d                                   # web, api, db, worker y mailpit
open http://127.0.0.1:8025                 # buzón: enlaces de verificación y recuperación
dc logs -f worker                          # vueltas de la cola de correo (sin direcciones)
dc run --rm api python -m app.cli correo-prueba prueba@example.test --ya
AREA_ACTIVA=no dc up -d api worker web     # revisar la web con el área apagada (404 y sin botón)
dc up -d api worker web                    # volver a encenderla
```

- El área está en <http://localhost:8080/area-penasagra> y su panel, en
  `/admin/area-penasagra` (grupo «ÁREA PEÑASAGRA» de la barra lateral).
- **Límites**: los accesos, altas, envíos y cambios con contraseña del área se cuentan en
  `limites_login`, como los del panel. La orden `DELETE FROM limites_login` de arriba los
  desbloquea todos. Para desbloquear solo el área no hay una orden aparte: las claves son
  huellas.
- Con el entorno de desarrollo en marcha, todas las órdenes llevan los dos archivos, también `run`: sin
  `compose.dev.yaml`, Compose recrea `db` sin sus puertos y corta lo que esté usando la base, como una
  pasada de pytest.
- La suite del servidor se puede repartir entre varios `run --rm api-test pytest …` a la vez, con 8 como mucho. Cada uno
  crea sus bases y aplica todas las migraciones: con 16, PostgreSQL agota la memoria de bloqueos («out of shared memory»)
  y salen errores que no son del código.
- `compose.yaml` sin `compose.dev.yaml` deja el área apagada y el `worker` sin transporte
  (`CORREO_TRANSPORTE=ninguno`): los correos esperan en la cola.

### Membresía, carnet y verificador en local (feature 014)

- **Clave del carnet**: en local `CARNET_SECRETO` va vacía y los códigos de los carnets se
  derivan de una constante solo de desarrollo (`SECRETO_CARNET_DESARROLLO`, en
  `backend/app/core/config.py`). En producción nunca se usa: allí la clave es obligatoria con el
  área encendida.
- **Hacer socio a una cuenta**: en el panel, ficha de la cuenta → «Registrar anualidad» (manual o
  de cortesía; el pago en línea, con la 015, solo funciona con Stripe configurado). «Crear cuenta e invitar», en Cuentas, deja el
  enlace de la invitación en Mailpit.
- **Carnet y verificador**: el carnet sale en el inicio del área del socio, y el verificador
  está en `/verificar/<código>`. El código no se guarda en la base; para obtenerlo en local, a
  partir del carnet vigente del socio:

  ```bash
  dc exec db psql -U trail -c "SELECT id FROM carnets WHERE socio_id = <socio> AND revocado_en IS NULL"
  dc exec -T api python -c "from app.core.config import get_settings; from app.services.carnets import derivar_token; print(derivar_token(get_settings().secreto_carnet, <carnet>))"
  ```

  Es lo que hace `verificar-area-membresia.mjs` para abrir el verificador.

### Avisos de la cuota en local (feature 017)

- **Sin `cron`**: en local nadie lanza las tareas programadas, así que el resumen del área muestra la
  alerta «Avisos de la cuota. Todavía no se ha ejecutado bien ninguna vez.» hasta lanzarla a mano. Es lo
  previsto:

  ```bash
  dc run --rm api python -m app.cli procesar-avisos   # crea los que tocan ahora
  ```

- **Horario**: los recordatorios y el de caducidad salen de 9:00 a 21:00, hora peninsular. Fuera de ese
  horario se quedan «En cola» y no llegan a Mailpit hasta la mañana. Las confirmaciones y los reenvíos
  salen a cualquier hora.
- **Probar un recordatorio**: una anualidad manual que termine dentro de 30, 7 o 1 día (ficha de la
  cuenta → «Registrar anualidad») y la orden de arriba. El aviso sale en Avisos, en la ficha del socio y
  en Mailpit.
- **Tareas del servidor**: `bash infra/scripts/probar-tareas.sh` prueba `tareas.sh` y la parte de
  `deploy.sh` que lo llama con un `crontab` y un `docker` simulados; no toca el crontab real.
- **Ensayo del servidor** (feature 025): `infra/scripts/ensayo-area.sh` instala, actualiza, vuelve atrás, copia y
  restaura en una carpeta y un proyecto de Compose aparte, con lo que haya en tu carpeta aunque no esté
  confirmado. Dura unos tres minutos, necesita libres los puertos 80 y 443 y lo retira todo al terminar.
  Ejecútalo si cambias `deploy.sh`, los guiones de `infra/scripts/`, Compose o el Caddyfile.

### Módulos, limpieza y estado en local (feature 025)

- **Módulos**: tras `alembic upgrade head` quedan cerrados los que no se habían usado (decisión P46): en una base
  de desarrollo, casi siempre Pasaporte, Entrenamientos, Artículos exclusivos y Asociación. Se abren en
  `/admin/area-penasagra/ajustes`. Los verificadores abren los que necesitan y los dejan como estaban.
- **Órdenes**, con `dc exec api python -m app.cli …`:
  - `estado-area` dice qué módulos están abiertos y qué necesita atención, y termina con 1 si hay algo. En local
    avisa de los procesos que en el servidor lanza `cron`, hasta que los ejecutas;
  - `limpiar-datos --simular` cuenta lo que borraría;
  - `comprobar-stripe` comprueba las claves, los avisos y los precios, sin cobrar.
- **Una tabla o una operación nueva** hace fallar las pruebas hasta que se declara: la tabla, en
  `services/inventario.py` y en `docs/socios/DATOS_PERSONALES.md`; la operación, en `tests/test_permisos.py` y, si
  escribe, en un *router* con módulo o en `services/modulos.py`.
- **Peso de la portada**: `npm run build` falla si crece más de un 2 % sobre lo que pesaba antes del área, o si le
  entra código del panel o del área. Lo nuevo se carga con `lazy`, como el resto.

### Pagos con Stripe en local (feature 015)

- **Por defecto, sin Stripe**: `compose.dev.yaml` no da valor a `PAGOS_ACTIVOS`,
  `STRIPE_SECRET_KEY` ni `STRIPE_WEBHOOK_SECRET`. Mi membresía dice «El alta está
  temporalmente indisponible», no se crea ningún pago y el alta manual del panel funciona.
- **Pruebas automáticas**: pytest usa el doble `backend/tests/pasarela_simulada.py`, que solo
  entra por `app.dependency_overrides` (no hay variable ni opción que lo active en la
  aplicación, y la imagen de producción no lleva `tests/`). Los avisos se firman de verdad con
  `firmar_aviso` (`tests/conftest.py`). `test_pagos_privacidad.py` recorre el pago con el SDK
  real y un cliente HTTP falso, sin red.
- **En el navegador**: `ADMIN_USUARIO=… ADMIN_PASSWORD=… node scripts/verificar-area-pagos.mjs`
  recrea solo `api` sin credenciales y con unas ficticias (`sk_test_verificacion`, que Stripe
  rechaza), siembra pagos por SQL, firma los avisos con el secreto ficticio y deja los datos y
  la API como estaban.
- **Con Stripe en modo de pruebas** (la validación obligatoria; nunca un cargo real):
  1. En el modo de pruebas (o un *sandbox*) de la cuenta de Stripe:
     - dos precios de pago único en euros con los apodos «Cuota Base (pruebas)» y «Cuota
       Colaborador (pruebas)»; con la CLI, por ejemplo:

       ```bash
       stripe prices create -d currency=eur -d unit_amount=1000 \
         -d "product_data[name]=Cuota Base (pruebas)" -d "nickname=Cuota Base (pruebas)"
       ```

     - una clave restringida de pruebas (`rk_test_…`): «Crea tu propia integración» →
       «Permisos personalizados», con los permisos de `docs/operacion.md` §17. Ha de empezar por
       `rk_test_`: una `rk_live_` es del modo real.
  2. Stripe CLI instalado (`brew install stripe/stripe-cli/stripe`) y con `stripe login`.
  3. En la raíz, `.env.stripe-pruebas` con permisos 600, ignorado por Git (`.env.*`) y fuera de
     los contextos de Docker. El secreto de los avisos es el de `stripe listen` en ese equipo,
     el mismo en cada sesión:

     ```bash
     umask 077 && touch .env.stripe-pruebas && chmod 600 .env.stripe-pruebas
     printf 'PAGOS_ACTIVOS=si\n' >> .env.stripe-pruebas
     printf 'STRIPE_WEBHOOK_SECRET=%s\n' "$(stripe listen --print-secret)" >> .env.stripe-pruebas
     # y, con un editor: STRIPE_SECRET_KEY=rk_test_…
     ```

     **Nunca** se muestra en el chat, en capturas ni en registros.
  4. **Automático** (desde `frontend/`):

     ```bash
     ADMIN_USUARIO=… ADMIN_PASSWORD=… node scripts/verificar-area-pagos.mjs --stripe
     ```

     Comprueba el archivo sin leerlo y recrea `api` con él. Solo sigue si la API dice
     `activos_pruebas`. Lanza `stripe listen --latest` con los dos avisos del endpoint de
     producción y hace el recorrido del nivel 2 de `specs/015-pagos-stripe/quickstart.md`.
     Al terminar, lo deja todo como estaba y la API, sin el archivo. En Stripe quedan los pagos
     y clientes de prueba.
  5. **A mano**: en otra terminal,
     `stripe listen --latest --events checkout.session.completed,checkout.session.expired
     --forward-to localhost:8080/api/stripe/webhook`. `--latest` envía los avisos con la versión
     de la API que fija la web, como el endpoint de producción; sin él llegan con la versión por
     defecto de la cuenta. Después, recrear `api` con el archivo (con un `.env` local, se pasan
     los dos: `--env-file .env --env-file .env.stripe-pruebas`):

     ```bash
     dc --env-file .env.stripe-pruebas up -d api
     dc exec api python -c "from app.core.config import get_settings as g; print(g().estado_pagos)"
     # activos_pruebas
     ```

     En el panel, fijar el importe de cada plan y guardar la referencia de su precio de pruebas
     (se comprueba en Stripe). Pagar con la tarjeta de pruebas `4242 4242 4242 4242`, cualquier
     fecha futura y cualquier CVC. Al terminar: devolver los planes a como estaban, retirar los
     datos de prueba y recrear `api` sin `--env-file` (`dc up -d api`).
  6. Lo que se ve en la página de Stripe:
     - el formulario de tarjeta, más Apple Pay, Google Pay y Link, que también pagan con
       tarjeta;
     - la primera vez pide el correo y Stripe lo guarda en su cliente. La web no se lo envía; la
       segunda vez ya no lo pide.

### Renovación automática en local (feature 016)

Todo lo de los pagos vale igual; esto es lo que se añade.

- **Pruebas automáticas**: `test_renovacion_*.py`, `test_reembolsos.py` y `test_conciliacion.py`, con el
  mismo doble (`pasarela_simulada.py`), que ahora guarda suscripciones, facturas, devoluciones y
  disputas y puede fallar en cualquier llamada.
- **En el navegador, sin Stripe**:
  `ADMIN_USUARIO=… ADMIN_PASSWORD=… node scripts/verificar-area-renovacion.mjs`. Siembra por SQL una
  cuenta en cada estado, recorre el área y el panel a 320, 360, 768, 1024 y 1440 px y lo deja todo
  como estaba, en medio minuto.
- **Con Stripe en modo de pruebas** hace falta, además de lo de la 015:
  - la clave restringida con los permisos de la 016 (`docs/operacion.md` §17);
  - dos precios anuales en euros con los apodos «Cuota Base anual (pruebas)» y «Cuota Colaborador
    anual (pruebas)», por el mismo importe que los de pago único;
  - el portal de clientes como en `docs/operacion.md` §18.
- **Relojes de prueba**: un año de renovaciones se simula en Stripe con un *test clock*
  (`stripe test_helpers test_clocks …`), creando el cliente dentro del reloj **antes** de contratar y
  guardándolo en `cuentas.stripe_customer_id`. La aplicación no tiene ningún ajuste para ello. Un
  reloj avanza como mucho dos periodos cada vez, y la factura anual es un borrador durante una hora:
  hay que pasar de ella para verla pagada.

## Pruebas

```bash
# Backend contra PostgreSQL real (bases temporales trail_test_*) y S3 real por HTTP (moto, s3-dev)
docker compose -f compose.yaml -f compose.dev.yaml --profile test run --rm --build api-test

# Frontend
cd frontend && npm run typecheck && npm test && npm run build

# Verificaciones en navegador (con el entorno arrancado; requiere `npx playwright install chromium`)
node scripts/verificar-rutas.mjs          # todas las rutas, al abrir y al recargar
node scripts/verificar-admin.mjs          # acceso erróneo genérico; vistas de diseño sin escritura
ADMIN_USUARIO=admin ADMIN_PASSWORD=… node scripts/verificar-acceso.mjs --bloqueo   # acceso real de extremo a extremo
node scripts/capturas.mjs http://localhost:8080 capturas/local   # 360/768/1024/1440 + desbordamiento
ADMIN_USUARIO=admin ADMIN_PASSWORD=… node scripts/verificar-subida.mjs   # subida real desde el panel
# Una verificación por feature (cada una restaura los datos al terminar, también los archivos que sube):
#   verificar-evento-carreras, verificar-inscripciones, verificar-clasificaciones,
#   verificar-noticias, verificar-galeria, verificar-entidades, verificar-reglamento-contacto
ADMIN_USUARIO=admin ADMIN_PASSWORD=… node scripts/verificar-reglamento-contacto.mjs
# Cierre (011): 404 reales, metadatos, respaldo, CSP (con el panel si hay credenciales), /pantallas
ADMIN_USUARIO=admin ADMIN_PASSWORD=… node scripts/verificar-cierre.mjs
node scripts/verificar-accesibilidad.mjs   # axe WCAG 2.1 A/AA a 360/1440 y desbordamiento a 6 anchos
# Área Peñasagra (013), con compose.dev.yaml: cuentas en el navegador (US1–US9, con Mailpit) y
# el worker en Compose (US10: lo para, pausa Mailpit y lo deja todo como estaba; unos 2 min)
ADMIN_USUARIO=admin ADMIN_PASSWORD=… node scripts/verificar-area-cuentas.mjs
node scripts/verificar-area-worker.mjs
# Membresía, carnet y verificador (014), con compose.dev.yaml: US1–US10 en el navegador. Calcula
# los códigos con `docker compose exec api` y deja los datos, el contador de socios y Mailpit
# como estaban
ADMIN_USUARIO=admin ADMIN_PASSWORD=… node scripts/verificar-area-membresia.mjs
# Avisos, ajustes y salud (017), con compose.dev.yaml: siembra socios y avisos por SQL, recorre el
# panel y deja los datos y la API como estaban (1 min)
ADMIN_USUARIO=admin ADMIN_PASSWORD=… node scripts/verificar-area-avisos.mjs
# Empresas y ventajas (018), con compose.dev.yaml: crea empresas y ventajas ficticias desde el panel,
# las mira como socio y lo deja todo como estaba, también los archivos subidos. Reinicia la API: no se
# lanza a la vez que otra verificación (40 s)
ADMIN_USUARIO=admin ADMIN_PASSWORD=… node scripts/verificar-area-ventajas.mjs
# Pasaporte (019), con compose.dev.yaml: crea una prueba ficticia en dos ediciones con su clasificación, la
# vincula, la corrige y la borra, y deja los datos como estaban. Reinicia la API: no se lanza a la vez que
# otra verificación (1 min). Con CAPTURAS=<carpeta> guarda además cada pantalla a 360 y 1440 px
ADMIN_USUARIO=admin ADMIN_PASSWORD=… node scripts/verificar-area-pasaporte.mjs
# Quedadas (020), con compose.dev.yaml: seis cuentas ficticias que designan, convocan, se apuntan y cancelan,
# con sus tracks y sus correos en Mailpit; deja los datos y el disco como estaban. Reinicia la API: no se lanza
# a la vez que otra verificación (1 min). Con CAPTURAS=<carpeta> guarda cada pantalla a 360 y 1440 px
ADMIN_USUARIO=admin ADMIN_PASSWORD=… node scripts/verificar-area-quedadas.mjs
# Biblioteca de rutas (021), con compose.dev.yaml: cuentas ficticias que crean rutas con sus tracks, las filtran,
# las eligen en una quedada y las retiran; deja los datos y el disco como estaban. Reinicia la API: no se lanza a
# la vez que otra verificación (1 min). Con CAPTURAS=<carpeta> guarda cada pantalla a 360 y 1440 px
ADMIN_USUARIO=admin ADMIN_PASSWORD=… node scripts/verificar-area-rutas.mjs
# Artículos exclusivos (022), con compose.dev.yaml: cinco cuentas ficticias, una campaña de principio a fin, los
# cobros con Stripe simulado y el panel; deja los datos y el disco como estaban. Reinicia la API: no se lanza a la
# vez que otra verificación (1 min). Con CAPTURAS=<carpeta> guarda cada pantalla a 360 y 1440 px. Con --stripe,
# contra Stripe en modo de pruebas: compra, devolución y cierre con una página de pago abierta (30 s)
ADMIN_USUARIO=admin ADMIN_PASSWORD=… node scripts/verificar-area-articulos.mjs
# Asociación (023), con compose.dev.yaml: una entrada, un acta y un resumen ficticios, de borrador a borrados, con su
# PDF y su foto, vistos con cuota y sin ella; deja los datos y el disco como estaban. Reinicia la API: no se lanza a
# la vez que otra verificación (1 min). Con CAPTURAS=<carpeta> guarda cada pantalla a 360 y 1440 px
ADMIN_USUARIO=admin ADMIN_PASSWORD=… node scripts/verificar-area-asociacion.mjs
# Comunicaciones (024), con compose.dev.yaml: trece cuentas ficticias y siete envíos a Mailpit, con un corte a medias, la
# baja sin sesión, los fallidos y el horario; deja los datos y el buzón como estaban. Funciona a cualquier hora: para el
# `worker` mientras dura y procesa la cola con un reloj fijo. Reinicia la API: no se lanza a la vez que otra
# verificación (1 min). Con CAPTURAS=<carpeta> guarda cada pantalla a 360 y 1440 px
ADMIN_USUARIO=admin ADMIN_PASSWORD=… node scripts/verificar-area-comunicaciones.mjs
# Módulos y datos propios (025), con compose.dev.yaml: abre, pausa y cierra cada sección, y descarga los datos de una
# cuenta. Con CAPTURAS=<carpeta> guarda cada vista a 360 y 1440 px
ADMIN_USUARIO=admin ADMIN_PASSWORD=… node scripts/verificar-area-modulos.mjs
# Los cinco recorridos completos (025), con compose.dev.yaml: cada uno cuenta la historia entera de una persona solo por
# la pantalla. `membresia` y `articulos` pagan en Stripe en modo de pruebas: necesitan Stripe CLI y `.env.stripe-pruebas`
for r in membresia pasaporte comunidad articulos asociacion; do
  ADMIN_USUARIO=admin ADMIN_PASSWORD=… node scripts/verificar-recorrido-$r.mjs || break
done
# Todas las pantallas del área y de su panel (025), con compose.dev.yaml: axe, desbordamiento, teclado, diálogos y errores
# de los formularios (1 min). Saca la lista del código: una pantalla, un diálogo o un formulario nuevos hacen que falle
# hasta que se le enseña a abrirlos. Con --solo=<parte de la dirección> revisa solo esas
ADMIN_USUARIO=admin ADMIN_PASSWORD=… node scripts/verificar-area-pantallas.mjs
# Tamaño máximo de cada petición, a través de Caddy (025). No necesita cuenta
node scripts/verificar-limites.mjs
```

Los verificadores del área van **de uno en uno**. Los recorridos y `verificar-area-pantallas.mjs` comparan al terminar
toda la base y los archivos con lo que había al empezar: cualquier otro cambio a la vez los hace fallar.
`recorridos.mjs` y `comun.mjs` no se ejecutan: son lo que comparten.

Qué prueba demuestra cada caso de aceptación del área: `docs/socios/TRAZABILIDAD.md`.

Copia y restauración (solo en un entorno de pruebas): `infra/scripts/verificar-copia.sh`. Para el `worker` mientras
compara y lo vuelve a arrancar.

`/pantallas` solo está activa con `PANTALLAS=si`: `compose.dev.yaml` la activa y
`compose.yaml` la deja desactivada. `verificar-rutas.mjs` y `verificar-admin.mjs` se adaptan al
modo activo. `verificar-cierre.mjs` cambia temporalmente `PANTALLAS` para comprobar los dos modos
y deja el valor que había.

`verificar-respaldo.mjs` se ejecuta con la API detenida (`docker compose stop api`).
`verificar-reglamento-contacto.mjs` reinicia la API y usa `docker compose exec db` para restaurar
el reglamento, así que se lanza desde `frontend/` con Compose en marcha.

## Comandos útiles

| Tarea | Comando |
|---|---|
| Estado de los servicios | `docker compose ps` |
| Registros de la API | `docker compose logs -f api` |
| Registros del envío de correo | `docker compose logs -f worker` |
| Revisión de esquema aplicada | `docker compose run --rm api alembic current` |
| Copia de seguridad (base y archivos locales) | `infra/scripts/backup.sh` |
| Restaurar una copia | `infra/scripts/restore.sh <archivo.dump> [media.tgz]` |
| Parar sin borrar datos | `docker compose down` |
| Borrar también los datos (¡destructivo!) | `docker compose down -v` |

## Lint del backend

```bash
cd backend && uvx ruff@0.17.6 check . && uvx ruff@0.17.6 format --check .
```
