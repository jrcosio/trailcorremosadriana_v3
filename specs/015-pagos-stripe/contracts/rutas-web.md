# Contrato de rutas web · feature 015 (pago de la cuota, retorno de Stripe y panel)

Amplía `specs/014-membresia-carnet/contracts/rutas-web.md`. Las rutas públicas existentes, sus
metadatos y su 404 real **no cambian**. Las del área de la 013 y la 014 tampoco.

## Rutas nuevas del área

| Petición | `AREA_ACTIVA=si` | `AREA_ACTIVA=no` |
|---|---|---|
| `/area-penasagra/membresia` | 200 · `area-penasagra/index.html` | 404 |
| `/area-penasagra/pagos` | 200 · `area-penasagra/index.html` | 404 |
| `/area-penasagra/pagos/resultado` (con `?pago=<id>` y, en la cancelación, `&cancelado=1`) | 200 · `area-penasagra/index.html` | 404 |
| `/area-penasagra/pagos/otra-cosa`, `/area-penasagra/membresia/algo` | 404 real | 404 |
| `POST /api/stripe/webhook` | API (contrato `area-pagos.openapi.yaml`) | 404 JSON |

- Caddy añade las tres rutas a la lista `@area` del `Caddyfile`, antes de la regla `@plantilla`
  (BASE_COMUN §9). Llevan las mismas cabeceras que el resto del área (`Referrer-Policy:
  no-referrer`, `noindex`).
- `/api/stripe/webhook` entra por la regla existente de `/api/*`: Caddy no toca el cuerpo ni las
  cabeceras (`Stripe-Signature`). No hace falta ninguna regla nueva.
- `frontend/scripts/verificar-rutas.mjs` comprueba las tres rutas, los 404 de sus variantes y el
  404 del webhook con el área apagada.

## Pantallas

| Ruta | Pantalla | Privada |
|---|---|---|
| `/area-penasagra/membresia` | **Mi membresía**: bloqueos, pago abierto (Continuar o Anularlo), modalidades, resumen de FR-002 y «Continuar al pago» | sí |
| `/area-penasagra/pagos/resultado?pago=<id>` | **Resultado del pago**: «Verificando el pago» → confirmado, en revisión, no completado o pendiente de confirmar | sí |
| `/area-penasagra/pagos` | **Mis pagos**: historial paginado con estado en palabras y «Ver recibo» | sí |
| `/area-penasagra` | Inicio (013, 014): «Hazte socio» y «Renovar» llevan a Mi membresía; con un pago abierto, «Tienes un pago sin terminar» y «Consultar el estado» | — |

Retorno desde Stripe:

- `success_url`: `<origen público>/area-penasagra/pagos/resultado?pago=<id>`.
- `cancel_url`: la misma con `&cancelado=1`. Solo cambia el texto («Pago no completado»); no
  activa ni anula nada.
- `<origen público>` es `origen_publico` de la configuración (en producción, el dominio en
  *punycode*).
- **Sin sesión al volver** (FR-031): la pantalla muestra el estado «sesión caducada» con
  `destino=/area-penasagra/pagos/resultado?pago=<id>[&cancelado=1]`. Tras entrar, vuelve a la
  consulta del mismo pago. `destinoSeguro` admite ese destino con un patrón cerrado
  (`^/area-penasagra/pagos/resultado\?pago=[0-9]{1,18}(&cancelado=1)?$`); cualquier otra consulta
  sigue llevando al inicio.
- **`SameSite=Strict`**: la llegada desde `checkout.stripe.com` carga el HTML estático genérico,
  sin cookie. La primera llamada a `/api/area/yo/pagos/{id}` sale ya del propio origen y lleva la
  cookie. No hace falta relajar la cookie (BASE_COMUN §5).
- **Pago ajeno o inexistente**: «No encontramos ese pago», con enlaces a Mis pagos y al inicio.

«Continuar al pago» y «Continuar el pago» navegan a `checkout.stripe.com` con
`window.location.assign`. La CSP no cambia: no limita las navegaciones y la web no carga nada de
Stripe.

## Panel

| Ruta | Vista |
|---|---|
| `/admin/area-penasagra` | Resumen con el bloque «Cuotas» (cobradas, reembolsado, neto, por administración, pendientes e incidencias) y el estado de los pagos en línea |
| `/admin/area-penasagra/pagos` | **Cuotas y pagos**: listado con filtros en la consulta (`?finalidad=cuota&estado=cobrado&pagado_desde=…`), para que los enlaces del resumen abran el listado filtrado; «Exportar CSV» |
| `/admin/area-penasagra/pagos/{id}` | **Ficha del pago**: datos, referencias de Stripe, anualidad, avisos e incidencias. Solo lectura |
| `/admin/area-penasagra/incidencias` | **Incidencias**: primero las abiertas; «Resolver» con nota (`?estado=abierta`) |
| `/admin/area-penasagra/socios` | Listado de socios (014), con los filtros nuevos `admin_desde` y `admin_hasta` |
| `/admin/area-penasagra/socios/{id}` | Ficha del socio (014); las anualidades pagadas en línea enlazan a su pago |
| `/admin/area-penasagra/planes/{id}` | Editor del plan (014) con «Referencia de precio único» habilitada y comprobada en Stripe |
| `/pantallas/admin/area-penasagra/...` | Aviso de vista de diseño, sin llamadas a la API |

Orden de la barra lateral del grupo «ÁREA PEÑASAGRA»: Resumen, Socios, Cuentas, **Cuotas y
pagos**, **Incidencias**, Planes y Auditoría. Las opciones anteriores conservan su orden
(`verificar-panel.mjs`, `NUEVAS_015`). Con el área apagada, el grupo no aparece y las vistas
muestran «Esta sección no está disponible».
