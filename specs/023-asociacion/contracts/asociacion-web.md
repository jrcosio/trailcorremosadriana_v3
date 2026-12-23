# Rutas web: Feature 023

| Ruta | Pantalla | Cambio |
|---|---|---|
| `/area-penasagra/asociacion` | Sección. El ejercicio, en la dirección: `?ejercicio=2026` | Nueva; privada y verificada |
| `/area-penasagra/asociacion/{id}` | Entrada, documento o resumen | Nueva |
| `/area-penasagra` | Inicio del área | «Asociación» enlaza con la sección |
| `/admin/area-penasagra/publicaciones` | Listado. Filtros: `q`, `tipo`, `estado`, `ejercicio`, `desplazamiento` | Nueva |
| `/admin/area-penasagra/publicaciones/nueva` | Alta: primero, el tipo | Nueva |
| `/admin/area-penasagra/publicaciones/{id}` | Ficha, edición, vista previa y acciones | Nueva |

- `{id}` es un entero de 1 a 10 cifras sin ceros a la izquierda. Caddy admite solo esas formas; cualquier otra dirección da
  404 real. Las admitidas sirven el HTML genérico: `noindex`, sin datos y con `Referrer-Policy: no-referrer`.
- Sin sesión llevan a `/area-penasagra/acceso?destino=…` y vuelven, también al ejercicio elegido.
- `/pantallas/admin/area-penasagra/publicaciones` muestra el aviso de demostración y no llama a la API.
