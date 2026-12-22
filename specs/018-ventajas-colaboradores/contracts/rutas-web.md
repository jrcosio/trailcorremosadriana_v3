# Rutas web: Feature 018

Ninguna URL pública ni del área cambia, y Caddy no se toca: `/admin/*` ya sirve el panel.

| Ruta | Pantalla | Cambio |
|---|---|---|
| `/area-penasagra` | Inicio | El hueco «Aún no hay ventajas publicadas» pasa a ser el directorio; quien no es socio ve la invitación |
| `/admin/area-penasagra` | Resumen del área | Bloque «Empresas y ventajas» |
| `/admin/area-penasagra/ventajas` | Empresas | Nueva. Filtros en la dirección: `q`, `estado`, `desplazamiento` |
| `/admin/area-penasagra/ventajas?vista=ventajas` | Todas las ventajas | Nueva. Los mismos filtros |
| `/admin/area-penasagra/ventajas/nueva` | Alta de empresa | Nueva |
| `/admin/area-penasagra/ventajas/{empresa}` | Ficha de la empresa y sus ventajas | Nueva |
| `/admin/area-penasagra/ventajas/{empresa}/nueva` | Ventaja nueva | Nueva |
| `/admin/area-penasagra/ventajas/{empresa}/{ventaja}` | Editor y vista previa | Nueva |

- Una ventaja abierta con el número de otra empresa muestra «No se encuentra lo que buscas».
- `/admin/colaboradores` no cambia, salvo el mensaje al borrar un colaborador con ficha en el área.
- `/pantallas/admin/area-penasagra/ventajas` muestra el aviso de demostración y no llama a la API.
