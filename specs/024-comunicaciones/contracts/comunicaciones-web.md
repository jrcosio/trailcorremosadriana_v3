# Rutas web: Feature 024

| Ruta | Pantalla | Cambio |
|---|---|---|
| `/area-penasagra/comunicaciones/baja?token=…` | Dejar de recibir novedades | Nueva; sin sesión |
| `/area-penasagra/perfil` | La casilla de comunicaciones explica qué se recibe con ella y qué no depende de ella | Ampliada |
| `/admin/area-penasagra/comunicaciones` | Listado. Filtros: `q`, `estado`, `categoria`, `desplazamiento` | Nueva |
| `/admin/area-penasagra/comunicaciones/nueva` | Alta | Nueva |
| `/admin/area-penasagra/comunicaciones/{id}` | Ficha, edición, vista previa, progreso y acciones | Nueva |
| `/admin/area-penasagra/ajustes` | «Información a los socios» | Ampliada |
| `/admin/area-penasagra/avisos` | Una plantilla más en la lista | Ampliada |

- La página de baja sirve el HTML genérico del área: `noindex`, sin datos y con `Referrer-Policy: no-referrer`. Con el área
  apagada, 404. Su código se quita de la barra de direcciones al cargar, como en los demás enlaces de los correos.
- `token=prueba`, el de los correos de prueba, explica que ese enlace no hace nada y no llama a la API.
- `/pantallas/admin/area-penasagra/comunicaciones` muestra el aviso de demostración y no llama a la API.
