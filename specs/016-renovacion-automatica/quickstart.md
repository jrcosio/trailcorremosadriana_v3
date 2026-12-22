# Quickstart: Feature 016 · Renovación automática

Parte del [quickstart de la 015](../015-pagos-stripe/quickstart.md) (Compose, cuentas y
`.env.stripe-pruebas`). Contratos en [`contracts/`](contracts/), modelo en
[`data-model.md`](data-model.md).

## Arranque

```bash
dc() { docker compose -f compose.yaml -f compose.dev.yaml "$@"; }
dc build && dc up -d db
dc run --rm api alembic upgrade head     # aplica 0014_suscripciones
dc up -d
```

## Pruebas automáticas

```bash
dc --profile test run --rm --build api-test
cd backend && uvx ruff@0.17.6 check . && uvx ruff@0.17.6 format --check .
cd frontend && npm run typecheck && npm test && npm run build
```

## Nivel 1 · Sin Stripe

`ADMIN_USUARIO=… ADMIN_PASSWORD=… node scripts/verificar-area-renovacion.mjs` siembra los estados por
SQL, firma avisos con un secreto ficticio y lo deja todo como estaba. Comprueba:

- la elección de renovación, la casilla sin marcar y el resumen, con cobro hoy y con cobro diferido;
- el bloque Renovación en sus seis estados, el inicio y la explicación de la baja;
- la ficha del socio, el editor del plan con su aviso, los pagos reembolsados y en disputa;
- axe 0 y sin desbordamiento a 320, 360, 768, 1024 y 1440 px.

## Nivel 2 · Stripe en modo de pruebas (SC-010)

Requisitos, además de los de la 015:

- la clave restringida, con escritura en Suscripciones, Facturas y Portal de clientes y lectura de
  Disputas y Reembolsos;
- dos precios anuales en euros («Cuota Base anual» y «Cuota Colaborador anual» de pruebas);
- la configuración del portal, sin cambios de plan ni pausas y con cancelación al final del periodo.

`node scripts/verificar-area-renovacion.mjs --stripe` recorre, con relojes de prueba:

1. precios recurrentes guardados desde el panel;
2. alta automática con la tarjeta 4242 y dos renovaciones: tres anualidades contiguas;
3. activación diferida: hoy 0 €, primer cargo en el fin exacto de la anualidad;
4. desactivar, reanudar y comprobar que no hay cargo tras desactivar;
5. portal: cambio de tarjeta y cancelación;
6. cobro fallido, y recuperado después;
7. reembolso parcial y total, y disputa;
8. suspensión, cambio de cuota y baja: cero cargos futuros en Stripe;
9. avisos perdidos recuperados con `conciliar-pagos`, dos veces.

Nunca un cargo real. Los relojes se borran al terminar, con sus clientes y suscripciones.

## Área apagada

Con `AREA_ACTIVA=no`, las rutas nuevas dan 404 y la web y el panel no cambian.
