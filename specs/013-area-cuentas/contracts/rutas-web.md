# Contrato de rutas web del Área Peñasagra (feature 013)

Amplía `specs/001-base-proyecto/contracts/rutas-web.md` y `specs/011-cierre/contracts/meta-y-rutas.md`.
Las rutas públicas existentes, sus metadatos y su 404 real **no cambian**.

## Rutas del área

| Petición | `AREA_ACTIVA=si` | `AREA_ACTIVA=no` (por defecto en producción) |
|---|---|---|
| `/area-penasagra`, `/area-penasagra/` | 200 · `area-penasagra/index.html` | 404 · `404.html` |
| `/area-penasagra/acceso` | 200 · ídem | 404 |
| `/area-penasagra/registro` | 200 · ídem | 404 |
| `/area-penasagra/verificacion` (con o sin `?token=`) | 200 · ídem | 404 |
| `/area-penasagra/recuperar` (con o sin `?token=`) | 200 · ídem | 404 |
| `/area-penasagra/perfil` | 200 · ídem | 404 |
| Cualquier otra `/area-penasagra/*` | 404 · `404.html` | 404 |
| `/api/area/*`, `/api/admin/area/*` | API | 404 JSON `{"error": "No encontrado."}` |

`area-penasagra/index.html`:

- lo genera el plugin de metadatos con los metadatos genéricos y
  `<meta name="robots" content="noindex, nofollow">`;
- `/area-penasagra` está en `RUTAS_NOINDEX` (`frontend/src/seo/rutas.ts`);
- no lleva datos de ninguna cuenta.

Cabeceras de las rutas admitidas, además de las globales:

- `Referrer-Policy: no-referrer`, porque las páginas de verificación y recuperación reciben un
  token en la URL;
- `Cache-Control: no-cache`, como el resto de HTML.

`robots.txt` añade `Disallow: /area-penasagra`.

## Destino de retorno

`/area-penasagra/acceso?destino=<ruta>`: la ruta se acepta solo si cumple
`^/area-penasagra(/[a-z0-9-]+)*$`. Cualquier otra se descarta y el destino es `/area-penasagra`.
Rechazos:

- `//otra-web.com`, `/\otra`, `https://…`, `javascript:…`;
- `/area-penasagra/../admin`, `/admin`;
- consultas o fragmentos dentro del destino.

## Cabecera pública (P18)

| Ancho | Sin sesión | Con sesión de corredor | Área apagada |
|---|---|---|---|
| > 1000 px | Botón secundario «Área Peñasagra» entre `<nav>` y «INSCRIPCIONES» (forma compacta con icono donde el texto no cabe, R19) | «Mi área» | Sin botón: cabecera idéntica a la anterior |
| ≤ 1000 px | Enlace «Área Peñasagra» al final del desplegable; la barra no cambia | «Mi área» | Sin enlace |

Destino del botón: `/area-penasagra`. «INSCRIPCIONES» sigue llevando a `/inscripciones`.

## Panel

| Ruta | Vista |
|---|---|
| `/admin/area-penasagra` | Resumen del área |
| `/admin/area-penasagra/cuentas` | Lista de cuentas con búsqueda, filtros y paginación |
| `/admin/area-penasagra/cuentas/{id}` | Ficha con acciones |
| `/admin/area-penasagra/auditoria` | Auditoría filtrable |
| `/pantallas/admin/area-penasagra/...` | Aviso de vista de diseño, sin llamadas a la API |

Las rutas del panel las sirve `admin/index.html`, como el resto de `/admin/*`. Con el área
apagada, el grupo no aparece y las vistas muestran «Esta sección no está disponible».
