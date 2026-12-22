# Quickstart: Feature 015 · Cuota anual con pago único en Stripe

Guía para comprobar la feature de principio a fin en local. Los contratos están en
[`contracts/`](contracts/), el modelo en [`data-model.md`](data-model.md) y las decisiones en
[`research.md`](research.md). Parte del [quickstart de la 014](../014-membresia-carnet/quickstart.md).

Hay dos niveles:

1. **Sin Stripe**: todo lo que no exige la cuenta de Stripe (indisponibilidad, alta manual,
   pantallas con pagos sembrados, panel, rutas). No sustituye a la validación.
2. **Con Stripe en modo de pruebas**: la validación obligatoria (SC-010, research R24). Nunca un
   cargo real.

## Requisitos

- Docker Desktop en marcha.
- La función de Compose (en zsh, una variable `$DC` no funciona):

  ```bash
  dc() { docker compose -f compose.yaml -f compose.dev.yaml "$@"; }
  ```

- Una cuenta del panel (`crear-admin`) y una cuenta de corredor verificada `@example.test`.
- Para el nivel 2, lo que prepara el propietario (research R24):
  - dos precios de pago único en euros en el **modo de pruebas** de su cuenta de Stripe;
  - Stripe CLI instalado y con `stripe login` hecho;
  - `.env.stripe-pruebas` en la raíz, con permisos 600 y fuera de Git, con `PAGOS_ACTIVOS=si`,
    `STRIPE_SECRET_KEY=sk_test_…` (o `rk_test_…`) y `STRIPE_WEBHOOK_SECRET=whsec_…`.

  **El contenido de ese archivo no se muestra en el chat, ni en capturas ni en registros.**

## Arranque

```bash
dc build
dc up -d db
dc run --rm api alembic upgrade head     # aplica 0013_pagos
dc up -d                                  # sin Stripe: pagos indisponibles
```

## Nivel 1 · Sin Stripe

1. **Indisponible (US9)**:
   - Con la cuenta de corredor, abrir `/area-penasagra/membresia`. Se ve «El alta en línea está
     temporalmente indisponible», sin errores ni botón de pago, y la explicación de que la
     asociación puede registrar la cuota a mano.
   - `POST /api/area/yo/checkout` con `{"plan":"base","renovacion":"manual"}` responde 409 con el
     mismo motivo y no crea ninguna fila en `pagos`.
   - El mismo `POST` con `"importe_centimos": 1` responde 400 «Revisa el campo «importe».».
   - El alta manual del panel (014) sigue funcionando.
   - En el panel, el Resumen y el editor del plan dicen «Pagos en línea: desactivados».
2. **Pantallas con datos sembrados** (`verificar-area-pagos.mjs` recrea la API con credenciales
   ficticias, siembra pagos por SQL, firma él mismo los avisos con el secreto ficticio y lo deja
   todo como estaba al terminar):
   - `/area-penasagra/pagos/resultado?pago=<pendiente>` muestra «Verificando el pago» y, al
     agotar la espera, «Sigue pendiente de confirmar» con el enlace a Mis pagos.
   - `…?pago=<cobrado con anualidad>` muestra «Pago confirmado» con el número de socio.
   - `…?pago=<cobrado en revisión>` muestra «Pagado · en revisión», sin presentar a la persona
     como socia.
   - `…&cancelado=1` muestra «Pago no completado», sin activar nada.
   - `…?pago=<de otra cuenta>` muestra «No encontramos ese pago» (la API responde 404).
   - `/area-penasagra/pagos` lista los pagos con su estado en palabras.
   - El inicio y Mi membresía muestran «Tienes un pago sin terminar» con el pendiente sembrado.
3. **Panel (US7)**:
   - «Cuotas y pagos»: filtros combinados con el total real, detalle con referencias, avisos e
     incidencias, y «Exportar CSV».
   - «Incidencias»: resolver una con nota; el pago no cambia.
   - No hay ningún botón para crear un pago, marcarlo como cobrado ni cambiar un importe.
4. **Retorno sin sesión (FR-031)**: cerrar la sesión y abrir el resultado desde un enlace de
   otra página. Se pide entrar y, tras entrar, se vuelve a la consulta del mismo pago.

## Nivel 2 · Con Stripe en modo de pruebas (validación obligatoria)

```bash
# Terminal 1: reenvía a la API, a través de Caddy, los dos avisos del endpoint de producción y en
# la versión de la API que fija la web (--latest; sin él llegan en la de la cuenta)
stripe listen --latest --events checkout.session.completed,checkout.session.expired \
  --forward-to localhost:8080/api/stripe/webhook

# Terminal 2: la API con las variables de pruebas (Compose las interpola en el servicio api)
dc --env-file .env.stripe-pruebas up -d api
dc exec api python -c "from app.core.config import get_settings as g; print(g().estado_pagos)"
# activos_pruebas
```

1. **Precios (US9.6)**: en el editor de cada plan, fijar un importe de pruebas y guardar la
   referencia de su precio de pruebas. Un precio con otro importe, recurrente o archivado se
   rechaza con su motivo.
2. **Alta (US1, US2, US3)**:
   - Mi membresía → Base → revisar el resumen (concepto, total, periodicidad, inicio, Stripe y
     condiciones) → «Continuar al pago».
   - En Stripe, tarjeta de pruebas `4242 4242 4242 4242`, cualquier fecha futura y cualquier
     CVC.
   - De vuelta: «Verificando el pago» → «Pago confirmado» con el número de socio en menos de 10 s
     (SC-002). Llega el correo de alta a Mailpit. Mis pagos muestra «Ver recibo».
3. **Aviso repetido (US2)**: `stripe events resend <evt_…>` varias veces. Sigue habiendo un pago,
   una anualidad y un correo; `eventos_stripe` registra el aviso una vez.
4. **Renovación anticipada (US4)**: pagar otra vez. La anualidad nueva empieza exactamente en el
   fin de la anterior y llega el correo de renovación. Un tercer intento se rechaza con «Ya
   tienes pagada la cuota hasta el …».
5. **Abandono y anulación (US6)**: con otra cuenta, iniciar el pago y volver con «Atrás» de
   Stripe. Se ve «Pago no completado» con «Continuar el pago» (misma página) y «Anularlo».
   Anular → «Anulado» y se puede empezar otro.
6. **Caducidad (US6.6)**: iniciar otro pago y caducarlo con
   `stripe checkout sessions expire <cs_…>`. El pago queda «Caducado» y no se concede nada.
7. **Revisión de pendientes (US6.8)**: `dc run --rm api python -m app.cli revisar-pagos --horas 0`
   dos veces. La segunda no cambia nada.
8. **Al terminar**:
   - devolver los planes a su estado anterior (sin importe y sin precio);
   - retirar los datos de prueba;
   - arrancar la API otra vez sin `.env.stripe-pruebas`;
   - anotar en `research.md` (R1) las versiones confirmadas.

Todo el recorrido lo automatiza `verificar-area-pagos.mjs --stripe` (research R23). El script lanza
y para `stripe listen` él mismo, y busca los precios por sus apodos, «Cuota Base (pruebas)» y
«Cuota Colaborador (pruebas)». También prueba el aviso perdido: con la escucha parada y la vuelta a
la web interceptada, el pago solo se confirma con `revisar-pagos --horas 0`. La preparación está en
`docs/desarrollo.md`.

## Cabeceras, registros y secretos

```bash
curl -s -o /dev/null -w '%{http_code}\n' -X POST localhost:8080/api/stripe/webhook -d '{}'
# 400 (firma no válida) con los pagos configurados; 503 sin configurar
dc logs api | grep -c -E 'sk_(test|live)_|rk_(test|live)_|whsec_'
# 0
```

## Área apagada

Con `AREA_ACTIVA=no`:

- `/area-penasagra/membresia`, `/pagos` y `/pagos/resultado` dan 404;
- `POST /api/stripe/webhook` da 404;
- el panel no muestra el grupo del área;
- la web pública y el resto del panel quedan como antes.

## Pruebas automáticas

```bash
dc --profile test run --rm --build api-test                    # pytest (PostgreSQL real, doble de Stripe)
cd backend && uvx ruff@0.17.6 check . && uvx ruff@0.17.6 format --check .
cd frontend && npm run typecheck && npm test && npm run build
cd frontend && ADMIN_USUARIO=… ADMIN_PASSWORD=… node scripts/verificar-area-pagos.mjs
cd frontend && ADMIN_USUARIO=… ADMIN_PASSWORD=… node scripts/verificar-area-pagos.mjs --stripe   # nivel 2
```

Regresión: `verificar-rutas`, `verificar-accesibilidad`,
`verificar-panel --comparar capturas/panel-antes-015.json`, `verificar-panel-aa`,
`verificar-logo --comparar capturas/logo-antes-015.json`, `verificar-area-membresia`,
`verificar-area-cuentas` y las capturas `despues-015` frente a `antes-015`.

## Resultado esperado

- pytest, ruff, typecheck, vitest y build en verde.
- `verificar-area-pagos.mjs` deja los datos como estaban, con axe en 0 y sin desbordamiento a
  360, 768, 1024 y 1440 px.
- La web pública idéntica (44/44 capturas) y la cabecera a 0 px.
- El recorrido del nivel 2 completo con 0 cargos reales. Sin él, la feature queda «a falta de la
  validación en modo de pruebas».
