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
  1. En el modo de pruebas de la cuenta de Stripe: dos precios de pago único en euros (Base y
     Colaborador) y una clave secreta o, mejor, restringida de pruebas (`sk_test_…` o
     `rk_test_…`; permisos en `docs/operacion.md` §17).
  2. Stripe CLI instalado y con `stripe login`. En otra terminal, y mientras dure la prueba:

     ```bash
     stripe listen --forward-to localhost:8080/api/stripe/webhook
     ```

     Muestra el secreto de los avisos de esa sesión (`whsec_…`).
  3. En la raíz, `.env.stripe-pruebas` con permisos 600 (`chmod 600`), ignorado por Git
     (`.env.*`) y fuera de los contextos de Docker:

     ```dotenv
     PAGOS_ACTIVOS=si
     STRIPE_SECRET_KEY=sk_test_…
     STRIPE_WEBHOOK_SECRET=whsec_…
     ```

     **Nunca** se muestra en el chat, en capturas ni en registros.
  4. Recrear solo `api` con esas variables (si hay un `.env` local, se pasan los dos:
     `--env-file .env --env-file .env.stripe-pruebas`):

     ```bash
     dc --env-file .env.stripe-pruebas up -d api
     dc exec api python -c "from app.core.config import get_settings as g; print(g().estado_pagos)"
     # activos_pruebas
     ```

  5. En el panel, fijar el importe de cada plan y guardar la referencia de su precio de
     pruebas (se comprueba en Stripe). Pagar con la tarjeta de pruebas `4242 4242 4242 4242`,
     cualquier fecha futura y cualquier CVC. El recorrido completo está en
     `specs/015-pagos-stripe/quickstart.md` (nivel 2).
  6. Al terminar: devolver los planes a como estaban, retirar los datos de prueba y recrear
     `api` sin `--env-file` (`dc up -d api`).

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
# Una verificación por feature (cada una restaura los datos al terminar):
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
```

Copia y restauración (solo en un entorno de pruebas): `infra/scripts/verificar-copia.sh`.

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
