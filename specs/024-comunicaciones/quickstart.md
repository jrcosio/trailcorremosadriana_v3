# Quickstart: Feature 024 · Envíos masivos de correo

Parte del [quickstart de la 023](../023-asociacion/quickstart.md). Contratos en [`contracts/`](contracts/), modelo en
[`data-model.md`](data-model.md). Todos los correos van a Mailpit, <http://127.0.0.1:8025>: en desarrollo no sale ninguno.

## Arranque

```bash
dc() { docker compose -f compose.yaml -f compose.dev.yaml "$@"; }
dc build && dc up -d db
dc run --rm api alembic upgrade head     # aplica 0022_envios
dc up -d --force-recreate web worker     # el Caddyfile va montado y el worker lee una variable nueva
dc up -d
```

La información a los socios nace desactivada: se enciende en el panel, en **Ajustes del área**.

## Pruebas automáticas

```bash
dc --profile test run --rm --build api-test
cd backend && uvx ruff@0.17.6 check . && uvx ruff@0.17.6 format --check .
cd frontend && npm run typecheck && npm test && npm run build
```

## Verificación en el navegador

`ADMIN_USUARIO=… ADMIN_PASSWORD=… node scripts/verificar-area-comunicaciones.mjs`, desde `frontend/`. Usa cuentas ficticias en
`example.test` y lo deja todo como estaba. Funciona a cualquier hora: para el `worker` mientras dura y procesa la cola con un
reloj fijo dentro del horario. Comprueba:

1. redactar un borrador: sin asunto se dice en su campo; guardado, aparece en la lista y no llega nada;
2. la vista previa muestra saludo, párrafos, enlace y pie, y la prueba llega solo a la dirección escrita, con «[Prueba]»;
3. el recuento de cada audiencia, con quién queda fuera y por qué, sin nombres;
4. enviar pregunta con el número; si cambia entre tanto, avisa del nuevo y no envía;
5. a las 23:00 dice cuándo saldrá, y no sale nada hasta las 9:00;
6. llega uno a cada persona, con su nombre, sin ver a nadie más, con la cabecera de baja legible;
7. con el `worker` reiniciado a medias, ninguno se repite ni falta; una recuperación de contraseña se adelanta;
8. el enlace de baja, en un navegador sin sesión: abrirlo no cambia nada; confirmarlo, sí; el siguiente envío no llega; el
   perfil sale desmarcado; un enlace alterado se rechaza; el botón del programa de correo hace lo mismo;
9. programar, editar (vuelve a borrador), cancelar y duplicar;
10. detener a medias: no sale ninguno más y las cifras cuadran;
11. dos fallidos, con su nombre y sin dirección; al reintentar, solo salen esos;
12. información a los socios: rechazada con el ajuste apagado; encendido, llega también a quien no quiere novedades;
13. una publicación enlazada: título y enlace, nada de su texto; si se retira antes de la hora, el envío vuelve a borrador;
14. `/api/content` idéntico antes y después, y el resumen del panel sin contar los envíos;
15. axe 0 y sin desbordamiento a 360, 768, 1024 y 1440 px en las pantallas nuevas o ampliadas, y el recorrido con teclado.

## A mano, en dos minutos

En el panel: **Comunicaciones** → **Crear envío**, asunto y texto, **Guardar borrador**, **Enviar una prueba** y abrirla en
Mailpit. Después, **Enviar ahora**. Fuera de 9:00 a 21:00 se queda programado hasta la mañana siguiente.
