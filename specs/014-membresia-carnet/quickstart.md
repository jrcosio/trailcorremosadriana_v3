# Quickstart: Feature 014 · Planes, anualidades, carnet y verificador

Guía para comprobar la feature de principio a fin en local. Los contratos están en
[`contracts/`](contracts/), el modelo en [`data-model.md`](data-model.md) y las decisiones en
[`research.md`](research.md). Parte del [quickstart de la 013](../013-area-cuentas/quickstart.md).

## Requisitos

- Docker Desktop en marcha.
- La función de Compose (en zsh, una variable `$DC` no funciona):

  ```bash
  dc() { docker compose -f compose.yaml -f compose.dev.yaml "$@"; }
  ```

- Una cuenta del panel (`crear-admin`).
- `CARNET_SECRETO` **no** hace falta en local: fuera de producción se usa la constante de
  desarrollo (research R21).

## Arranque

```bash
dc build
dc up -d db
dc run --rm api alembic upgrade head     # aplica 0012_membresia
dc up -d                                  # api, worker, web y mailpit (AREA_ACTIVA=si en desarrollo)
dc exec db psql -U trail -c "SELECT codigo, nombre, importe_centimos, visible FROM planes_socio ORDER BY id"
# base | Base | (nulo) | t
# colaborador | Colaborador | (nulo) | t
```

## Recorrido manual

### MVP (US1–US4)

1. **Alta manual (US1)**:
   - En `/admin/area-penasagra/cuentas`, abrir una cuenta `@example.test` y pulsar «Registrar
     anualidad».
   - Rellenar: Base, «Registrada por administración», efectivo, 20,00 €, un motivo y la fecha de
     cobro de ayer.
   - La confirmación dice «Empezará ahora». Al aceptar se abre la ficha del socio con el número
     siguiente (0001 en una base vacía).
   - Repetir: la confirmación dice «Empezará el <fin de la primera>».
2. **Carnet (US2)**:
   - Entrar con esa cuenta en `/area-penasagra`. Se ve el carnet con «N.º de socio 0001», la
     modalidad, «Activa», «Válida hasta …», el QR y «Corremos por Adriana».
   - «Ampliar QR» abre el diálogo; Esc lo cierra y el foco vuelve al botón.
   - A 360 px se lee entero sin desplazamiento horizontal.
3. **Verificador (US3)**:
   - Escanear el QR con el móvil (o copiar la URL del QR con un lector) y abrir
     `http://localhost:8080/verificar/<token>`: «Socio activo — Asociación Peñasagra», el titular con
     el nombre y la inicial del primer apellido («Ana V.») y la vigencia.
   - Cambiar una letra del token: «Membresía no activa».
   - `/verificar/abc` y `/verificar` dan 404.
4. **Vencimiento exacto (US4)**:

   ```bash
   dc exec db psql -U trail -c "UPDATE anualidades SET fin = now() + interval '20 seconds' WHERE id = <id>"
   ```

   Hay que hacerlo sobre la última anualidad de la cadena. Antes de 20 s el verificador dice
   «Socio activo»; después, «Membresía no activa», sin ejecutar nada.

### Resto de historias

5. **Socios (US5)**: buscar por número o nombre y filtrar por estado. «Exportar CSV» descarga
   `socios-AAAA-MM-DD.csv`, que se abre con tildes en una hoja de cálculo. Un nombre que empiece
   por «=» aparece como texto.
6. **Suspender y regenerar (US6)**:
   - Suspender con motivo: el QR pasa a «Membresía no activa». Reactivar: vuelve a valer.
   - Regenerar el carnet: el QR anterior no vale y el nuevo sí.
   - Suspender desde dos pestañas: la segunda recibe el aviso de conflicto.
7. **Planes (US7)**:
   - `/admin/area-penasagra/planes`: dos planes, sin «Nuevo plan». Poner 20,00 € a Base: el
     «Hazte socio» de una cuenta sin membresía lo muestra, sigue sin poder contratarse y las
     anualidades ya registradas conservan su importe.
   - Guardar desde dos pestañas: conflicto.
8. **Resumen (US8)**: los indicadores de socios y las altas del periodo por origen. Cada enlace
   abre el listado con el mismo total.
9. **Revocar (US9)**: revocar la anualidad vigente con motivo. Queda en el historial como revocada
   y el estado cambia.
10. **Invitar (US10)**:
    - En Cuentas, «Crear cuenta e invitar» con un correo `@example.test`. En Mailpit llega la
      invitación.
    - Registrar su anualidad antes de que la active.
    - Abrir el enlace, fijar la contraseña y aceptar las condiciones: se entra en el área con el
      carnet a la vista.
    - Abrir el enlace otra vez: «Este enlace ya se ha usado.».

## Cabeceras y registros del verificador

```bash
TOKEN=<token de 43 caracteres>
curl -sI http://localhost:8080/verificar/$TOKEN | grep -iE 'referrer-policy|x-robots-tag|cache-control'
# Referrer-Policy: no-referrer · X-Robots-Tag: noindex · Cache-Control: no-store
curl -s http://localhost:8080/api/area/verificar/$TOKEN; echo
curl -sI http://localhost:8080/api/area/verificar/$TOKEN | grep -iE 'referrer-policy|x-robots-tag|cache-control'
dc logs api | grep -c "$TOKEN"     # 0: el registro de acceso muestra «/api/area/verificar/…»
```

## Área apagada

```bash
AREA_ACTIVA=no dc up -d api worker web
for ruta in /verificar/$TOKEN /area-penasagra/invitacion /api/area/verificar/$TOKEN /api/admin/area/socios; do
  curl -s -o /dev/null -w "%{http_code} $ruta\n" "http://localhost:8080$ruta"      # 404 en todas
done
dc up -d api worker web                                                              # vuelve a si
```

## Pruebas automáticas

```bash
# Backend (PostgreSQL real)
dc --profile test run --rm --build api-test
dc --profile test run --rm api-test pytest tests/test_membresia_fechas.py tests/test_verificador.py
cd backend && uvx ruff@0.17.6 check . && uvx ruff@0.17.6 format --check .

# Frontend
cd frontend && npm run typecheck && npm test && npm run build

# Navegador (Compose en marcha; deja los datos como estaban, también el contador)
cd frontend
ADMIN_USUARIO=… ADMIN_PASSWORD=… node scripts/verificar-area-membresia.mjs
ADMIN_USUARIO=… ADMIN_PASSWORD=… node scripts/verificar-area-cuentas.mjs
node scripts/verificar-rutas.mjs
node scripts/verificar-accesibilidad.mjs
ADMIN_USUARIO=… ADMIN_PASSWORD=… node scripts/verificar-panel-aa.mjs
ADMIN_USUARIO=… ADMIN_PASSWORD=… node scripts/verificar-panel.mjs --comparar capturas/panel-antes-014.json
node scripts/verificar-logo.mjs --comparar capturas/logo-antes-014.json --area
node scripts/capturas.mjs http://localhost:8080 capturas/despues-014
```

## Resultado esperado

- pytest y vitest en verde, ruff sin avisos, build correcto. El fragmento principal no crece,
  salvo el cargador del verificador.
- `verificar-area-membresia`: US1–US10 correctas a 360, 768, 1024 y 1440 px, axe 0, sin
  desbordamiento y sin datos de prueba al terminar:
  - sin cuentas, socios, anualidades, carnets ni auditoría de prueba;
  - con el contador en su valor anterior;
  - sin claves nuevas de límites ni correos en Mailpit.
- El verificador da cuerpo y cabeceras idénticos en los casos no activos, y el token no aparece en
  los registros.
- Regresión de rutas, accesibilidad, panel y cabecera en verde.
- Capturas de la web pública idénticas a `capturas/antes-014`. En el inicio del área y el resumen
  del panel solo cambian los bloques nuevos.
