# Quickstart: Feature 019 · Pasaporte

Parte del [quickstart de la 018](../018-ventajas-colaboradores/quickstart.md). Contratos en
[`contracts/`](contracts/), modelo en [`data-model.md`](data-model.md).

## Arranque

```bash
dc() { docker compose -f compose.yaml -f compose.dev.yaml "$@"; }
dc build && dc up -d db
dc run --rm api alembic upgrade head     # aplica 0017_pasaporte
dc up -d
```

El Pasaporte nace **cerrado**: se abre en **Área Peñasagra → Ajustes → Pasaporte**.

## Pruebas automáticas

```bash
dc --profile test run --rm --build api-test
cd backend && uvx ruff@0.17.6 check . && uvx ruff@0.17.6 format --check .
cd frontend && npm run typecheck && npm test && npm run build
```

## Verificación en el navegador

`ADMIN_USUARIO=… ADMIN_PASSWORD=… node scripts/verificar-area-pasaporte.mjs`, desde `frontend/`. Crea una
edición, una prueba y una clasificación ficticias, señaladas como tales, y lo deja todo como estaba, también el
ajuste. Comprueba:

1. cerrado: «Disponible próximamente» en el destino y en las dos pantallas, y clasificaciones sin enlace;
2. abrirlo desde Ajustes; el enlace de clasificaciones lleva al acceso y vuelve al Pasaporte;
3. solicitar: dorsal inexistente, solicitud correcta y segunda para la misma prueba;
4. pedir una aclaración, verla en el inicio, responderla y encontrarla en la ficha del panel;
5. aprobar: sin casilla no deja; con ella, la participación aparece con sus datos y suma;
6. descargar el diploma y leer su texto; la misma dirección desde otra cuenta da 404;
7. otra cuenta pide el mismo dorsal: el revisor ve el conflicto, no se puede aprobar y se rechaza con motivo;
8. avisos en Clasificaciones antes de sustituir; sustituir el CSV: en revisión, fuera del resumen y sin diploma;
9. confirmar la fila de quien sigue siendo la misma persona, con sus diferencias, y retirar otra con motivo;
10. un abandono: aparece como tal, con rayas y sin diploma;
11. despublicar y volver a publicar;
12. «solo socios»: quien no lo es ve la explicación;
13. los números del resumen, con el mismo total que su listado;
14. `/api/content` y la clasificación pública, idénticos antes y después de vincular;
15. axe 0 y sin desbordamiento a 360, 768, 1024 y 1440 px en las pantallas nuevas o ampliadas.

## A mano, en dos minutos

Abrir el Pasaporte en Ajustes. Con una cuenta verificada: `/area-penasagra/pasaporte` → **Vincular una
participación**, elegir edición y prueba y escribir un dorsal. En el panel: **Vinculaciones** → la solicitud →
elegir la fila, marcar la casilla y **Aprobar**. Al recargar el Pasaporte aparece con su diploma.
