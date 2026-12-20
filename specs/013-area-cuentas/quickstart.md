# Quickstart: Feature 013 · Cuentas de corredor

Guía para comprobar la feature de principio a fin en local. Los contratos están en
[`contracts/`](contracts/) y el modelo en [`data-model.md`](data-model.md).

## Requisitos

- Docker Desktop en marcha.
- Una función para los dos archivos de Compose (en zsh, una variable `$DC` no funciona):

  ```bash
  dc() { docker compose -f compose.yaml -f compose.dev.yaml "$@"; }
  ```

- Una cuenta del panel (`crear-admin`) para las verificaciones del panel.

## Arranque

```bash
dc build
dc up -d db
dc run --rm api alembic upgrade head     # aplica 0011_area_cuentas
dc up -d                                  # api, worker, web y mailpit (AREA_ACTIVA=si en desarrollo)
```

- Web: <http://localhost:8080/area-penasagra>.
- Buzón de desarrollo (Mailpit): <http://127.0.0.1:8025>.
- `/api/ready` debe responder `ok`; con la migración pendiente responde
  `migraciones_pendientes`.

## Recorrido manual (MVP: US1–US3)

1. Abrir `/area-penasagra/registro`, rellenar nombre, apellidos, un correo `@example.test`, una
   contraseña de 10 caracteres o más y aceptar las condiciones. Se ve «Revisa tu correo».
2. En Mailpit llega «Confirma tu correo». Al abrir el enlace, la página dice que el correo está
   confirmado y la barra de direcciones ya no muestra el token.
3. Abrir `/area-penasagra/perfil` en una ventana privada. Lleva a
   `/area-penasagra/acceso?destino=/area-penasagra/perfil` y, tras entrar, al perfil.
4. En la cabecera, a más de 1000 px, se ve «Mi área» junto a «INSCRIPCIONES». A 360 px, en el
   desplegable.
5. «Cerrar sesión»: las páginas privadas vuelven a pedir acceso. Una sesión del panel abierta en
   la misma ventana sigue abierta.

## Correo y `worker` (US10)

```bash
dc stop worker
# registrar una cuenta en /area-penasagra/registro
dc exec db psql -U trail -c "SELECT estado, count(*) FROM correos GROUP BY estado"   # 1 pendiente
dc start worker
# a los pocos segundos: 1 mensaje en Mailpit, y la fila en «enviado» con datos vacíos
dc exec db psql -U trail -c "SELECT nombre, ultimo_exito_en, detalle FROM procesos"
dc run --rm api python -m app.cli correo-prueba prueba@example.test --ya
```

Todo lo anterior, más la caída del servidor de correo y la limpieza, en una sola orden (unos
2 minutos):

```bash
cd frontend && node scripts/verificar-area-worker.mjs
```

La caída se simula con `dc pause mailpit` y no con `stop`: Mailpit no tiene volumen y `stop`
vaciaría el buzón. El `worker` registra un error temporal, programa el reintento a 1 minuto y,
tras `dc unpause mailpit`, el correo sale una sola vez.

## Área apagada

```bash
AREA_ACTIVA=no dc up -d api worker web
curl -s -o /dev/null -w '%{http_code}\n' http://localhost:8080/area-penasagra         # 404
curl -s -o /dev/null -w '%{http_code}\n' http://localhost:8080/api/area/sesion        # 404
dc up -d api worker web                                                                # vuelve a si
```

Con el área apagada, la cabecera pública no muestra el botón. `verificar-logo --comparar` contra
la referencia previa da 0 px de diferencia.

## Pruebas automáticas

```bash
# Backend (PostgreSQL real, transporte de correo en memoria)
dc --profile test run --rm --build api-test
dc --profile test run --rm api-test pytest tests/test_area_registro.py tests/test_correo.py
cd backend && uvx ruff@0.17.6 check . && uvx ruff@0.17.6 format --check .

# Frontend
cd frontend && npm run typecheck && npm test && npm run build

# Navegador (Compose en marcha; deja los datos como estaban)
cd frontend
ADMIN_USUARIO=… ADMIN_PASSWORD=… node scripts/verificar-area-cuentas.mjs
node scripts/verificar-rutas.mjs
node scripts/verificar-accesibilidad.mjs
ADMIN_USUARIO=… ADMIN_PASSWORD=… node scripts/verificar-panel-aa.mjs
node scripts/verificar-logo.mjs --comparar capturas/logo-antes-013.json            # área apagada: 0 px
node scripts/verificar-logo.mjs --comparar capturas/logo-antes-013.json --area     # área encendida
```

## Límites del área en local

Las claves de `limites_login` son huellas y no se pueden filtrar por prefijo. Para desbloquear
el registro, el acceso o los envíos tras muchas pruebas (vacía también los del panel):

```bash
docker compose exec db psql -U trail -c 'DELETE FROM limites_login'
```

## Resultado esperado

- pytest y vitest en verde, ruff sin avisos y build correcto.
- `verificar-area-cuentas`: US1–US9 correctas a 360, 768, 1024 y 1440 px, axe 0, sin
  desbordamiento y sin datos de prueba al terminar.
- Regresión de rutas, accesibilidad, panel y cabecera en verde.
