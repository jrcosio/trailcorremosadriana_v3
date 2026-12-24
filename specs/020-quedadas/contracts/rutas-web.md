# Rutas web: Feature 020

| Ruta | Pantalla | Cambio |
|---|---|---|
| `/area-penasagra/entrenamientos` | Agenda: próximas y pasadas (`?ver=pasadas`) | Nueva; privada y verificada |
| `/area-penasagra/entrenamientos/{id}` | Ficha, plaza, inscritos y, para su organizador, listado operativo | Nueva |
| `/area-penasagra/entrenamientos/nueva` | Organizar quedada | Nueva; explica el motivo a quien no es organizador |
| `/area-penasagra/entrenamientos/{id}/editar` | Editar quedada | Nueva; solo su organizador |
| `/area-penasagra` | Inicio | El destino «Quedadas» enlaza con la agenda |
| `/area-penasagra/perfil` | Mi perfil | La baja explica qué pasa con las plazas |
| `/admin/area-penasagra` | Resumen del área | Bloque «Quedadas» |
| `/admin/area-penasagra/quedadas` | Listado | Nueva. Filtros en la dirección: `q`, `situacion`, `desplazamiento` |
| `/admin/area-penasagra/quedadas/nueva`, `/quedadas/{id}` | Alta y ficha con edición, participantes y cancelación | Nuevas |
| `/admin/area-penasagra/organizadores` | Designar y revocar | Nueva. Filtro: `estado` |

- `{id}` es un entero de 1 a 10 cifras sin ceros a la izquierda. Caddy admite solo esas formas; cualquier otra
  dirección bajo `/area-penasagra/entrenamientos/` da 404 real. Las admitidas sirven el HTML genérico: `noindex`,
  sin datos y con `Referrer-Policy: no-referrer`.
- Que exista el HTML de `/entrenamientos/123` no dice que exista la quedada: la pantalla lo pregunta con la sesión.
- Sin sesión llevan a `/area-penasagra/acceso?destino=…` y vuelven.
- `/api/area/archivos` y `/api/admin/area/archivos` tienen en Caddy el máximo de 11 MB de `/api/upload`. El resto de la
  API tiene desde la 025 un máximo menor (`specs/025-cierre-area/research.md` R12).
- `/pantallas/admin/area-penasagra/quedadas` y `/organizadores` muestran el aviso de demostración y no llaman a la
  API.
