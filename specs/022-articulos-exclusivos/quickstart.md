# Quickstart: Feature 022 · Artículos exclusivos

Parte del [quickstart de la 015](../015-pagos-stripe/quickstart.md). Contratos en [`contracts/`](contracts/), modelo en
[`data-model.md`](data-model.md).

## Arranque

```bash
dc() { docker compose -f compose.yaml -f compose.dev.yaml "$@"; }
dc build && dc up -d db
dc run --rm api alembic upgrade head     # aplica 0020_articulos
dc up -d --force-recreate web            # el Caddyfile cambia y va montado
dc up -d
```

No hay nada que encender: no hay campañas hasta que el panel crea una. Los regalos funcionan con los pagos desactivados.

## Pruebas automáticas

```bash
dc --profile test run --rm --build api-test
cd backend && uvx ruff@0.17.6 check . && uvx ruff@0.17.6 format --check .
cd frontend && npm run typecheck && npm test && npm run build
```

## Verificación en el navegador

`ADMIN_USUARIO=… ADMIN_PASSWORD=… node scripts/verificar-area-articulos.mjs`, desde `frontend/`. Usa cuentas, campañas y fotos
ficticias y lo deja todo como estaba, también el disco. Comprueba:

1. sin campañas, el catálogo lo dice; a quien no es socio le explica la cuota y le lleva a Mis pedidos;
2. el panel crea una campaña, le pide todo lo que falta al abrirla, y rechaza un precio de 0,49 €;
3. en borrador y programada no se ve; abierta, sí, con «Gratis» y el precio;
4. un socio solicita la pulsera a 360 px con los pagos desactivados y la ve reservada, con su correo en la cola;
5. repetir y pedirla desde dos pestañas deja un pedido; otra variante de un artículo ya pedido se rechaza;
6. la anula, vuelve a pedirla y ya no puede cuando vence el plazo;
7. un artículo de pago con los pagos desactivados lo explica; con un pago pendiente se puede continuar y anular;
8. un pedido pagado aparece reservado, dice a quién escribir para anularlo y no cambia la cuota;
9. el panel cierra, exporta y el fichero coincide con lo confirmado, sin datos personales;
10. marca todos disponibles (un correo a cada uno), entrega uno, lo deshace y lo vuelve a entregar;
11. dos cambios a la vez avisan del conflicto; un cobro tardío se admite como ajuste y el fichero lo separa;
12. un antiguo socio ve sus pedidos y no puede pedir;
13. las ventas constan aparte de las cuotas en el Resumen y en Pagos;
14. `/api/content` idéntico antes y después;
15. axe 0 y sin desbordamiento a 360, 768, 1024 y 1440 px en las pantallas nuevas o ampliadas.

Con `--stripe` (`.env.stripe-pruebas`, `docs/desarrollo.md`), además: compra real en el modo de pruebas con la tarjeta 4242, devolución
total desde la CLI y el pedido anulado; y un cierre que cancela una página de pago abierta. Ningún cargo real.

## A mano, en dos minutos

En el panel: **Campañas** → **Nueva campaña** → artículo gratuito → **Abrir**. Con una cuenta de socio:
`/area-penasagra/articulos-exclusivos` → **Solicitar gratis** → **Mis pedidos**.
