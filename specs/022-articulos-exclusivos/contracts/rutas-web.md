# Rutas web: Feature 022

| Ruta | Pantalla | Cambio |
|---|---|---|
| `/area-penasagra/articulos-exclusivos` | Catálogo | Nueva; privada y verificada |
| `/area-penasagra/articulos-exclusivos/{id}` | Ficha con «Solicitar gratis» o «Reservar y pagar» | Nueva |
| `/area-penasagra/pedidos` | Mis pedidos. `desplazamiento` en la dirección | Nueva; también sin cuota |
| `/area-penasagra/pagos/resultado` | Resultado | Habla del pedido y lleva a Mis pedidos si el pago es de un artículo |
| `/area-penasagra/pagos` | Mis pagos | El concepto es el artículo |
| `/area-penasagra`, navegación del área | Destino «Artículos exclusivos» | Enlaza; antes, «Disponible próximamente» |
| `/admin/area-penasagra/campanas` | Listado. Filtros: `estado`, `desplazamiento` | Nueva |
| `/admin/area-penasagra/campanas/nueva`, `/campanas/{id}` | Alta; datos, artículos, unidades y cierre | Nuevas |
| `/admin/area-penasagra/pedidos` | Listado. Filtros: `q`, `campana`, `articulo`, `estado`, `cuenta`, `desplazamiento` | Nueva |
| `/admin/area-penasagra/pedidos/{id}` | Ficha del pedido | Nueva |
| `/admin/area-penasagra`, `/pagos`, `/pagos/{id}` | Resumen, listado y ficha de un pago | Ventas aparte; filtro «Artículos exclusivos»; enlace al pedido |

- `{id}` de un artículo es un entero de 1 a 10 cifras sin ceros a la izquierda. Caddy admite solo esas formas; cualquier otra
  dirección da 404 real. Las admitidas sirven el HTML genérico: `noindex`, sin datos.
- Sin sesión llevan a `/area-penasagra/acceso?destino=…` y vuelven.
- `/pantallas/admin/area-penasagra/campanas` y `/pedidos` muestran el aviso de demostración y no llaman a la API.
