# Contrato de rutas web · feature 016

No hay rutas web nuevas: Caddy, `rutas.ts` y `robots.txt` no cambian.

| Ruta | Cambio |
|---|---|
| `/area-penasagra/membresia` | Elección «Manual» o «Automática · cargo anual» con su aceptación; bloque **Renovación** |
| `/area-penasagra/membresia?actualizar=1` | Regreso de Stripe (activación diferida y portal): pide el estado real |
| `/area-penasagra` | Próximo cargo o fin de la vigencia; aviso de cobro fallido |
| `/area-penasagra/perfil` | La baja explica qué hace cada opción |
| `/area-penasagra/pagos` y `/pagos/resultado` | «Renovación automática», «Cobro fallido», reembolsos y disputas |
| `/admin/area-penasagra/socios/{id}` | Bloque de la suscripción y **Resincronizar** |
| `/admin/area-penasagra/planes/{id}` | Renovación automática y precio recurrente; aviso al cambiar el importe |
| `/admin/area-penasagra/pagos`, `/pagos/{id}` e `/incidencias` | Filtro por renovación, factura, reembolso, disputa y tipos nuevos |

- Direcciones de vuelta de Stripe: `success_url` del pago inicial, la de la 015; de la activación
  diferida y del portal, `/area-penasagra/membresia?actualizar=1`; `cancel_url` de la activación
  diferida, `/area-penasagra/membresia`.
- `destinoSeguro` admite además `/area-penasagra/membresia?actualizar=1`, para volver tras entrar.
- La salida al portal usa `window.location.assign`, como Checkout. La CSP no cambia.

## Orden de operador

`python -m app.cli conciliar-pagos [--horas 24]`: resumen sin datos personales; salida 1 si alguna
operación no se pudo comprobar o los pagos no están configurados. `revisar-pagos` sigue igual.
