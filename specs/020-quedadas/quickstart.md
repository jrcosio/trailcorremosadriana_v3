# Quickstart: Feature 020 · Quedadas

Parte del [quickstart de la 019](../019-pasaporte/quickstart.md). Contratos en [`contracts/`](contracts/), modelo en
[`data-model.md`](data-model.md).

## Arranque

```bash
dc() { docker compose -f compose.yaml -f compose.dev.yaml "$@"; }
dc build && dc up -d db
dc run --rm api alembic upgrade head     # aplica 0018_quedadas
dc up -d
```

No hay nada que encender: la agenda está vacía hasta que se designa a alguien en **Área Peñasagra →
Organizadores**, o se crea una quedada desde **Quedadas**.

## Pruebas automáticas

```bash
dc --profile test run --rm --build api-test
cd backend && uvx ruff@0.17.6 check . && uvx ruff@0.17.6 format --check .
cd frontend && npm run typecheck && npm test && npm run build
```

## Verificación en el navegador

`ADMIN_USUARIO=… ADMIN_PASSWORD=… node scripts/verificar-area-quedadas.mjs`, desde `frontend/`. Usa cuentas
ficticias y lo deja todo como estaba, también el disco. Comprueba:

1. sin quedadas: la agenda lo dice, y a quien no es socio le explica la cuota;
2. designar desde el panel a una cuenta que no es socia; aparece «Organizar quedada»;
3. crear una quedada a 360 px con todos los campos y un GPX, sin desplazamiento horizontal, y verla en la agenda;
4. un archivo que no es GPX y una fecha pasada se rechazan en su campo, sin perder lo escrito;
5. dos socios pulsan «Me apunto» a la vez en la última plaza: uno entra y el otro lee «Completa»;
6. cancelar la plaza con confirmación; el otro la ocupa;
7. la ficha muestra dos nombres abreviados y «1 persona más»;
8. descargar el GPX: idéntico al subido; la misma dirección sin sesión, con otra cuenta y por `/media`, 404;
9. un antiguo socio con plaza la ve y la cancela, sin nombres ni track;
10. plazo terminado, completa, cancelada y realizada: cada una con su texto y sin «Me apunto»;
11. editar: aforo por debajo de los inscritos y versión anticuada, 409; sustituir el track borra el anterior;
12. el listado operativo; otro organizador no lo ve;
13. cancelar con motivo: ficha, agenda y un correo por inscrito en Mailpit;
14. revocar al organizador: el resumen lo cuenta y el panel edita, libera una plaza y cancela;
15. `/api/content` idéntico antes y después;
16. axe 0 y sin desbordamiento a 360, 768, 1024 y 1440 px en las pantallas nuevas o ampliadas.

## Copia de seguridad

`infra/scripts/verificar-copia.sh`, en un clon aparte con su propio `COMPOSE_PROJECT_NAME`: con un track subido, lo
borra del disco, restaura y compara las huellas (SC-007).

## A mano, en dos minutos

En el panel: **Organizadores** → buscar una cuenta verificada → **Designar**. Con esa cuenta:
`/area-penasagra/entrenamientos` → **Organizar quedada** → rellenar y **Publicar**. Con un socio: abrirla y **Me
apunto**.
