# Quickstart: Feature 023 · Boletín, documentos y transparencia

Parte del [quickstart de la 020](../020-quedadas/quickstart.md). Contratos en [`contracts/`](contracts/), modelo en
[`data-model.md`](data-model.md).

## Arranque

```bash
dc() { docker compose -f compose.yaml -f compose.dev.yaml "$@"; }
dc build && dc up -d db
dc run --rm api alembic upgrade head     # aplica 0021_asociacion
dc up -d --force-recreate web            # el Caddyfile cambia y va montado
dc up -d
```

No hay nada que encender: la sección está vacía hasta que alguien publica.

## Pruebas automáticas

```bash
dc --profile test run --rm --build api-test
cd backend && uvx ruff@0.17.6 check . && uvx ruff@0.17.6 format --check .
cd frontend && npm run typecheck && npm test && npm run build
```

## Verificación en el navegador

`ADMIN_USUARIO=… ADMIN_PASSWORD=… node scripts/verificar-area-asociacion.mjs`, desde `frontend/`. Usa cuentas y contenido
ficticios, señalados como tales, y lo deja todo como estaba, también el disco. Comprueba:

1. sin nada publicado: un socio lee «Pendiente de publicación» y que no hay boletín ni documentos; «Asociación» ya enlaza desde
   el inicio;
2. crear un acta en borrador con su PDF: audiencia «Socios», y ni la sección, ni su dirección, ni el PDF existen para el socio;
3. un archivo que no es un PDF y un título vacío se rechazan en su campo, sin perder lo escrito;
4. la vista previa muestra lo mismo que verá el socio, con el aviso de que no está publicada;
5. publicar pregunta, dice quién la verá y recuerda los datos personales; el socio la ve y descarga el PDF, idéntico;
6. la misma dirección del PDF sin sesión, con una cuenta que no es socia y por `/media`: 404 o 401, nunca el archivo;
7. retirar pide el motivo; el detalle y el PDF dejan de responder con la página del socio aún abierta; volver a publicar los
   devuelve;
8. una entrada del boletín con foto: pide su descripción, se ve, y no lleva la ubicación de la original;
9. un resumen: importes «1.234,56», total, borrador invisible, publicado con anillo y tabla; un segundo del mismo año no se
   puede publicar;
10. cambiar de ejercicio, recargar sin perderlo y «Pendiente de publicación» en el que no tiene resumen;
11. un documento para todas las cuentas exige confirmarlo; quien no es socio ve solo ese y la explicación de la cuota;
12. corregir una publicada, y dos ediciones a la vez avisan del conflicto;
13. borrar un borrador y una retirada, con sus archivos;
14. `/api/content` idéntico antes y después, y `/noticias` y `/solidaridad` sin nada de esto;
15. axe 0 y sin desbordamiento a 360, 768, 1024 y 1440 px en las pantallas nuevas o ampliadas, y el recorrido con teclado.

## A mano, en dos minutos

En el panel: **Publicaciones** → **Crear publicación** → **Documento**, elegir un PDF, **Guardar borrador**, **Vista previa** y
**Publicar**. Después, como socio, `/area-penasagra/asociacion`.
