# Contrato de rutas web, órdenes y tareas · feature 017

## Rutas del panel

Cuelgan de `/admin/*`, que Caddy ya sirve: el `Caddyfile`, `rutas.ts` y `robots.txt` no cambian. Las
pantallas del corredor tampoco.

| Ruta | Pantalla |
|---|---|
| `/admin/area-penasagra/avisos` | **Avisos**: pestañas «En cola», «Fallidos», «Enviados» y «Omitidos» con su total; filtros por tipo, socio y fechas; «Reintentar» |
| `/admin/area-penasagra/ajustes` | **Ajustes del área**: días de aviso, aviso de caducidad, horas para la alerta, horario y plantillas |
| `/admin/area-penasagra/ajustes/{plantilla}` | Una plantilla con datos de ejemplo, en solo lectura |
| `/admin/area-penasagra` | Resumen: alertas, «Avisos y procesos» y pagos fallidos |
| `/admin/area-penasagra/socios/{id}` | Bloque **Avisos** con el histórico y «Reenviar un aviso» |

- Los filtros viven en la dirección (`?estado=fallido&tipo=…&socio=…&q=…&desde=…&hasta=…`), como en Pagos. Sin
  `estado` se abre «En cola».
- La barra lateral gana «Avisos» y «Ajustes del área» al final del grupo «ÁREA PEÑASAGRA».
- En `/pantallas/admin`, el aviso de siempre: no se llama a la API.

## Enlaces de los correos

Solo `/area-penasagra`, `/area-penasagra/membresia` y `/area-penasagra/pagos`, sin parámetros. Exigen sesión y
no llevan a Stripe.

## Órdenes de operador

| Orden | Salida |
|---|---|
| `procesar-avisos` | «Avisos: N revisados, N creados, N omitidos, N con error.» |
| `conciliar-pagos` (016) | la de la 016 |

- 0: terminó bien, el área está apagada («El área está apagada: no hay nada que hacer.») u otra igual está en
  marcha («Ya hay otra ejecución en marcha.»).
- 1: algún aviso falló o la base no responde. Nunca imprime nombres, direcciones ni enlaces.
- `procesar-correos` añade los omitidos y aplazados a su resumen.

## Tareas del servidor

`infra/scripts/tareas.sh instalar|retirar|ver`, desde la raíz del repositorio y con el `.env` de producción:

| Marca en `crontab` | Cuándo | Orden |
|---|---|---|
| `# trail-penasagra-avisos` | minuto 5 de cada hora | `procesar-avisos` |
| `# trail-penasagra-conciliacion` | 05:35 cada día | `conciliar-pagos`, solo con Stripe configurado |

`instalar` sustituye las suyas y conserva las demás. Con `AREA_ACTIVA=no` o `TAREAS_PROGRAMADAS=no` las retira.
La salida va a `$COPIAS_DIR/tareas.log`.
