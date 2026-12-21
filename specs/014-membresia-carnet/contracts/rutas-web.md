# Contrato de rutas web · feature 014 (verificador, invitación y panel)

Amplía `specs/013-area-cuentas/contracts/rutas-web.md`. Las rutas públicas existentes, sus
metadatos y su 404 real **no cambian**. Las del área de la 013 tampoco.

## Verificador público

| Petición | `AREA_ACTIVA=si` | `AREA_ACTIVA=no` |
|---|---|---|
| `/verificar/<token>` con `<token>` de 43 caracteres `[A-Za-z0-9_-]` | 200 · `verificar/index.html` | 404 · `404.html` |
| `/verificar`, `/verificar/` | 404 | 404 |
| `/verificar/<token>` con otra longitud u otros caracteres | 404 | 404 |
| `/verificar/<token>/algo` | 404 | 404 |
| `/verificar/index.html` pedido directamente | 404 | 404 |
| `GET /api/area/verificar/<token>` | API (contrato `area-membresia.openapi.yaml`) | 404 JSON |

Cabeceras de `/verificar/<token>` admitido, además de las globales (CSP, `nosniff`…):

| Cabecera | Valor |
|---|---|
| `Referrer-Policy` | `no-referrer` |
| `X-Robots-Tag` | `noindex` |
| `Cache-Control` | `no-store` (sustituye al `no-cache` del resto de HTML) |

Las páginas 404 de `/verificar*` llevan también `Referrer-Policy: no-referrer`.

`verificar/index.html`:

- lo genera el plugin de metadatos (`/verificar` en `RUTAS_NOINDEX`) con los metadatos genéricos y
  `<meta name="robots" content="noindex, nofollow">`;
- no lleva datos de ningún socio ni el token;
- carga solo recursos propios (el mismo `index-*.js`, que pide el fragmento `Verificador-*.js`
  bajo demanda) y no pide `/api/content`.

La pantalla:

- se ve sin la cabecera ni el pie de la web: solo el logotipo, el resultado y un enlace discreto a
  la portada (`/`);
- lee el token de `location.pathname` y pide `GET /api/area/verificar/<token>`.

`robots.txt` añade `Disallow: /verificar`.

**Registros**: Caddy no tiene registro de acceso. El de uvicorn sustituye el token por `…` en
`/api/area/verificar/` (research R10).

## Rutas nuevas del área

| Petición | `AREA_ACTIVA=si` | `AREA_ACTIVA=no` |
|---|---|---|
| `/area-penasagra/invitacion` (con o sin `?token=`) | 200 · `area-penasagra/index.html` | 404 |

Lleva las mismas cabeceras que el resto del área (`Referrer-Policy: no-referrer`). La pantalla:

- toma el token una vez y lo retira de la URL con `history.replaceState`;
- tras aceptar, va a `/area-penasagra` con la sesión abierta.

El inicio `/area-penasagra` no cambia de URL. Muestra el bloque de membresía según el estado:
carnet, «Hazte socio», «Renovar» o aviso de suspensión.

## Panel

| Ruta | Vista |
|---|---|
| `/admin/area-penasagra` | Resumen con el bloque «Socios» y el periodo |
| `/admin/area-penasagra/socios` | Listado con búsqueda y filtros; los filtros van en la consulta (`?estado=activa&estado_cuenta=activa&caducan_en_dias=7`…), para que los enlaces del resumen abran el listado filtrado |
| `/admin/area-penasagra/socios/{id}` | Ficha del socio con acciones |
| `/admin/area-penasagra/cuentas` | Listado de cuentas (013) con «Crear cuenta e invitar» |
| `/admin/area-penasagra/cuentas/{id}` | Ficha de la cuenta (013) con «Registrar anualidad», «Reenviar invitación» y «Ver socio n.º 0042» |
| `/admin/area-penasagra/planes` | Los dos planes |
| `/admin/area-penasagra/planes/{id}` | Editor del plan |
| `/admin/area-penasagra/auditoria` | Auditoría (013) |
| `/pantallas/admin/area-penasagra/...` | Aviso de vista de diseño, sin llamadas a la API |

Orden de la barra lateral del grupo «ÁREA PEÑASAGRA»: Resumen, Socios, Cuentas, Planes y
Auditoría. Las rutas del panel las sirve `admin/index.html`, como el resto de `/admin/*`. Con el
área apagada, el grupo no aparece y las vistas muestran «Esta sección no está disponible».
