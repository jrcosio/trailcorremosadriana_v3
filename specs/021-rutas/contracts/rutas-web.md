# Rutas web: Feature 021

| Ruta | Pantalla | Cambio |
|---|---|---|
| `/area-penasagra/entrenamientos/rutas` | Biblioteca. Filtros en la dirección: `dificultad`, `distancia`; `ver=mias` para quien organiza | Nueva; privada y verificada |
| `/area-penasagra/entrenamientos/rutas/{id}` | Ficha, track, perfil y próximas quedadas | Nueva |
| `/area-penasagra/entrenamientos/rutas/nueva` | Crear una ruta | Nueva; explica el motivo a quien no es organizador |
| `/area-penasagra/entrenamientos/rutas/{id}/editar` | Editar una ruta | Nueva; solo su autor |
| `/area-penasagra/entrenamientos` | Agenda | Pestaña «Rutas», si la persona puede consultarla |
| `/area-penasagra/entrenamientos/nueva`, `/{id}/editar` | Formulario de la quedada | Bloque para elegir una ruta; `nueva?ruta={id}`, desde la ficha de una ruta, empieza con ella |
| `/area-penasagra/entrenamientos/{id}` | Ficha de la quedada | Enlace a su ruta |
| `/admin/area-penasagra/rutas` | Listado. Filtros: `q`, `estado`, `dificultad`, `distancia`, `desplazamiento` | Nueva |
| `/admin/area-penasagra/rutas/nueva`, `/rutas/{id}` | Alta y ficha | Nuevas |

- `{id}` es un entero de 1 a 10 cifras sin ceros a la izquierda, como en las quedadas. Caddy admite solo esas formas;
  cualquier otra dirección da 404 real. Las admitidas sirven el HTML genérico: `noindex`, sin datos y con
  `Referrer-Policy: no-referrer`.
- Sin sesión llevan a `/area-penasagra/acceso?destino=…` y vuelven, también a la biblioteca filtrada.
- `/pantallas/admin/area-penasagra/rutas` muestra el aviso de demostración y no llama a la API.
