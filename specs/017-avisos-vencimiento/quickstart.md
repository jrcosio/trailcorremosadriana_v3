# Quickstart: Feature 017 · Avisos de vencimiento y proceso periódico

Parte del [quickstart de la 016](../016-renovacion-automatica/quickstart.md). Contratos en
[`contracts/`](contracts/), modelo en [`data-model.md`](data-model.md).

## Arranque

```bash
dc() { docker compose -f compose.yaml -f compose.dev.yaml "$@"; }
dc build && dc up -d db
dc run --rm api alembic upgrade head     # aplica 0015_avisos
dc up -d
```

En desarrollo no hay tarea programada: el resumen del panel muestra la alerta hasta que se lanza la orden.

```bash
dc exec api python -m app.cli procesar-avisos
```

## Pruebas automáticas

```bash
dc --profile test run --rm --build api-test
cd backend && uvx ruff@0.17.6 check . && uvx ruff@0.17.6 format --check .
cd frontend && npm run typecheck && npm test && npm run build
bash infra/scripts/probar-tareas.sh                         # crontab falso
uv run --with shellcheck-py shellcheck deploy.sh infra/scripts/*.sh
```

## Verificación en el navegador

`ADMIN_USUARIO=… ADMIN_PASSWORD=… node scripts/verificar-area-avisos.mjs`, desde `frontend/`. Siembra los
socios por SQL, lee los correos en Mailpit y lo deja todo como estaba. Comprueba:

1. un socio manual a 7 días y uno automático a 7 días: cada uno recibe su correo, y repetir la orden no
   manda nada;
2. renovar con el aviso en la cola (`worker` parado): queda «Omitido · Ya había renovado»;
3. una anualidad terminada: un solo aviso de caducidad;
4. 30 y 7 días perdidos: un solo correo y el de 30 omitido;
5. un aviso fallido: verlo, reintentarlo y recibirlo;
6. reenviar desde la ficha del socio, con su registro en la auditoría;
7. cambiar los días de aviso, con error de validación y conflicto de versión en dos pestañas;
8. las plantillas con datos de ejemplo;
9. la alerta del resumen aparece con el último éxito de hace cuatro horas y desaparece al ejecutar la orden;
10. registrar una cuota en efectivo y otra de cortesía: cada una con su confirmación;
11. axe 0 y sin desbordamiento a 360, 768, 1024 y 1440 px en las pantallas nuevas o ampliadas.

El recorrido exige estar dentro del horario de envío. Fuera de él lo dice y comprueba solo lo que no depende
de la hora; las pruebas con reloj cubren el resto.

## Área apagada

Con `AREA_ACTIVA=no`: `procesar-avisos` termina con 0 sin hacer nada, las rutas nuevas dan 404 y la web y el
panel no cambian.
