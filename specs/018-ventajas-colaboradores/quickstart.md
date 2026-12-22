# Quickstart: Feature 018 · Empresas colaboradoras y ventajas para socios

Parte del [quickstart de la 017](../017-avisos-vencimiento/quickstart.md). Contratos en
[`contracts/`](contracts/), modelo en [`data-model.md`](data-model.md).

## Arranque

```bash
dc() { docker compose -f compose.yaml -f compose.dev.yaml "$@"; }
dc build && dc up -d db
dc run --rm api alembic upgrade head     # aplica 0016_ventajas
dc up -d
```

El área arranca sin empresas ni ventajas. No hay ninguna orden que las siembre.

## Pruebas automáticas

```bash
dc --profile test run --rm --build api-test
cd backend && uvx ruff@0.17.6 check . && uvx ruff@0.17.6 format --check .
cd frontend && npm run typecheck && npm test && npm run build
```

## Verificación en el navegador

`ADMIN_USUARIO=… ADMIN_PASSWORD=… node scripts/verificar-area-ventajas.mjs`, desde `frontend/`. Usa datos
ficticios señalados como tales y lo deja todo como estaba. Comprueba:

1. alta de una empresa nueva y de un colaborador que ya existe, con error de validación;
2. habilitar en el área sin cambiar la web pública, y publicar el logotipo sin habilitar;
3. crear una ventaja, ver la vista previa y publicarla: el socio la recibe al recargar;
4. un socio Base no recibe la de Colaborador; el de Colaborador, las dos;
5. detalle con condiciones, dirección y contacto, y el código solo tras «Ver código»;
6. retirarla por las cuatro vías: despublicar, deshabilitar, archivar y caducar;
7. conflicto de versión en dos pestañas, en la empresa y en la ventaja;
8. orden, búsqueda, filtros y los números del resumen con el mismo total que su listado;
9. borrar el colaborador desde «Colaboradores»: aviso y nada borrado;
10. cuenta gratuita y antiguo socio: invitación, y 403 sin datos si piden las ventajas;
11. si fallan las ventajas, el carnet se ve igual y «Reintentar» funciona;
12. `/api/content` idéntico antes y después;
13. axe 0 y sin desbordamiento a 360, 768, 1024 y 1440 px en las pantallas nuevas o ampliadas.

## A mano, en dos minutos

Con una cuenta socia (alta manual desde el panel): **Empresas y ventajas → Añadir empresa**, rellenarla,
**Habilitada en el área** y guardar; **Nueva ventaja**, guardar y **Guardar y publicar**. Al recargar
`/area-penasagra` con la sesión del socio, aparece bajo el carnet.
