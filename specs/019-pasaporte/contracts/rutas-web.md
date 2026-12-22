# Rutas web: Feature 019

| Ruta | Pantalla | Cambio |
|---|---|---|
| `/area-penasagra/pasaporte` | Pasaporte: resumen, participaciones, marcas y solicitudes | Nueva; privada y verificada |
| `/area-penasagra/pasaporte/vincular` | Vincular una participación | Nueva; privada y verificada |
| `/area-penasagra` | Inicio | El destino «Pasaporte» enlaza si está abierto; aviso si una solicitud espera respuesta |
| `/clasificaciones` | Clasificaciones | Enlace discreto en el aviso final, solo con el Pasaporte abierto |
| `/admin/area-penasagra` | Resumen del área | Bloque «Pasaporte» |
| `/admin/area-penasagra/vinculaciones` | Listado | Nueva. Filtros en la dirección: `q`, `situacion`, `desplazamiento` |
| `/admin/area-penasagra/vinculaciones/{id}` | Ficha de la solicitud | Nueva |
| `/admin/area-penasagra/ajustes` | Ajustes | Bloque «Pasaporte» |
| `/admin/clasificaciones` y su editor | Clasificaciones | Aviso, solo con el área encendida y vinculaciones |

- Caddy añade las dos rutas del corredor a su lista cerrada: `noindex`, sin datos y `Referrer-Policy:
  no-referrer`, como el resto. Cualquier otra bajo `/area-penasagra/pasaporte/` da 404.
- Con el Pasaporte cerrado las dos rutas existen y dicen «Disponible próximamente».
- Sin sesión llevan a `/area-penasagra/acceso?destino=…` y vuelven.
- `/pantallas/admin/area-penasagra/vinculaciones` muestra el aviso de demostración y no llama a la API.
