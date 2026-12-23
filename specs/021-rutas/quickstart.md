# Quickstart: Feature 021 · Biblioteca de rutas

Parte del [quickstart de la 020](../020-quedadas/quickstart.md). Contratos en [`contracts/`](contracts/), modelo en
[`data-model.md`](data-model.md).

## Arranque

```bash
dc() { docker compose -f compose.yaml -f compose.dev.yaml "$@"; }
dc build && dc up -d db
dc run --rm api alembic upgrade head     # aplica 0019_rutas
dc up -d --force-recreate web            # el Caddyfile cambia y va montado
dc up -d
```

No hay nada que encender: la biblioteca está vacía hasta que un organizador o el panel crea una ruta.

## Pruebas automáticas

```bash
dc --profile test run --rm --build api-test
cd backend && uvx ruff@0.17.6 check . && uvx ruff@0.17.6 format --check .
cd frontend && npm run typecheck && npm test && npm run build
```

## Verificación en el navegador

`ADMIN_USUARIO=… ADMIN_PASSWORD=… node scripts/verificar-area-rutas.mjs`, desde `frontend/`. Usa cuentas y rutas
ficticias y lo deja todo como estaba, también el disco. Comprueba:

1. sin rutas: la biblioteca lo dice; a quien no es socio ni organiza le explica la cuota;
2. un organizador sin cuota crea una ruta a 360 px con un GPX: distancia y desnivel propuestos, y la ve publicada;
3. un archivo que no es GPX y un enlace que no es de Wikiloc se rechazan en su campo, sin perder lo escrito;
4. con la distancia ya escrita, el track no la cambia: la ofrece;
5. un socio filtra por dificultad y distancia, recarga sin perder el filtro y lo quita;
6. la ficha: datos, perfil con su texto, autor abreviado y, sin consentimiento, «Organización»;
7. descarga el GPX, idéntico al subido; la misma dirección sin sesión, con otra cuenta y por `/media`, 404;
8. crear una quedada eligiendo la ruta: se rellena, se ajusta un dato y se publica;
9. elegirla con el recorrido ya escrito pregunta antes;
10. la ficha de la quedada enlaza con la ruta y la de la ruta, con la quedada;
11. cambiar los datos y el track de la ruta, y retirarla: la quedada y su GPX siguen iguales, y ya no hay enlace;
12. editar esa quedada conserva la ruta retirada; «Mis rutas» la muestra y se vuelve a publicar;
13. otro organizador no la edita; dos ediciones a la vez avisan del conflicto;
14. el panel crea, busca, filtra, edita y retira cualquiera;
15. `/api/content` idéntico antes y después;
16. axe 0 y sin desbordamiento a 360, 768, 1024 y 1440 px en las pantallas nuevas o ampliadas.

## A mano, en dos minutos

Con una cuenta designada: `/area-penasagra/entrenamientos` → **Rutas** → **Crear ruta**, elegir un GPX y **Publicar**.
Después, **Organizar quedada** → **Elegir una ruta**.
