# Quickstart: comprobar el cierre del área

Requisitos: Compose de desarrollo en marcha (`docs/desarrollo.md`), Node y `uv`.
`dc() { docker compose -f compose.yaml -f compose.dev.yaml "$@"; }`

## 1. Pruebas automáticas

```bash
dc --profile test run --rm --build api-test                 # incluye la matriz, el inventario, la huella y los módulos
cd backend && uvx ruff@0.17.6 check . && uvx ruff@0.17.6 format --check .
cd frontend && npm run typecheck && npm test && npm run build   # el build comprueba el peso de la portada
```

## 2. Navegador (desde `frontend/`, con `ADMIN_USUARIO` y `ADMIN_PASSWORD`)

| Guion | Historia |
|---|---|
| `node scripts/verificar-recorrido-membresia.mjs` | US1.1 y US1.2 |
| `node scripts/verificar-recorrido-pasaporte.mjs` | US1.3 |
| `node scripts/verificar-recorrido-comunidad.mjs` | US1.4 |
| `node scripts/verificar-recorrido-articulos.mjs` | US1.5 |
| `node scripts/verificar-recorrido-asociacion.mjs` | US1.6 |
| `node scripts/verificar-area-pantallas.mjs` | US2 |
| `node scripts/verificar-area-modulos.mjs` | US6 y US7 |

Cada uno termina con 0 fallos y deja la base como estaba. Después, la regresión de los demás `verificar-*.mjs` y las capturas.

## 3. Módulos a mano (US6)

1. Panel → «Ajustes del área» → «Entrenamientos»: «Abierto». Guarda.
2. En otra ventana, entra como socio: «Quedadas» ya es un enlace.
3. Ponlo «En pausa»: el diálogo dice a qué afecta. El socio ve el aviso y puede cancelar su plaza, pero no apuntarse.

## 4. Operación

```bash
dc exec api python -m app.cli limpiar-datos --simular
dc exec api python -m app.cli estado-area; echo $?
dc exec api python -m app.cli comprobar-stripe
bash infra/scripts/probar-tareas.sh
```

Esperado: la simulación no borra nada; `estado-area` termina con 1 si algo necesita atención; `comprobar-stripe` no muestra claves.

## 5. Ensayo de despliegue (US4 y US5)

```bash
infra/scripts/ensayo-area.sh /ruta/fuera/del/repositorio
```

En un clon aparte, con otro nombre de proyecto, HTTPS y sin tocar el `crontab`: instala la versión anterior al área, actualiza,
crea actividad, vuelve a la anterior, actualiza otra vez, copia, cambia, restaura y compara. Al terminar retira solo lo suyo y
comprueba que el Docker local no ha cambiado. Detalle de cada paso en [contracts/operacion.md](contracts/operacion.md).

## 6. Cobros reales (US8)

Recorrer `docs/socios/COBROS_REALES.md` con las claves de prueba. Ningún cargo real.
