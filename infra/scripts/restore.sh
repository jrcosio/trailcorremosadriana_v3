#!/usr/bin/env bash
# Restaura una copia creada con backup.sh, también si es de una versión anterior (feature 025, R13).
#
# La copia se comprueba, se restaura y se pone al día APARTE, con la web en marcha. Solo entonces se
# para la web unos segundos y se cambia una base por la otra. Si algo falla antes de que la nueva
# responda, todo vuelve a como estaba. Lo que haya cambiado desde la copia se pierde.
#
# Antes de usarla se prepara (`tras-restaurar`, R14): lo que había en la cola de correo se cancela,
# para que nadie reciba dos veces lo mismo, y quien se dio de baja después de la copia sigue de baja.
#
# Uso: infra/scripts/restore.sh [--conservar-cola] <archivo.dump> [media.tgz]
#      infra/scripts/restore.sh --deshacer
#   --conservar-cola   deja la copia tal cual, sin prepararla. Solo para comprobar copias.
#   --deshacer         vuelve a lo que había si una restauración se cortó, por ejemplo por un apagón.
set -euo pipefail
cd "$(dirname "$0")/../.."
# shellcheck source=infra/scripts/comun.sh
. infra/scripts/comun.sh

CONSERVAR=no; SOLO_DESHACER=no
case "${1:-}" in
  --conservar-cola) CONSERVAR=si; shift ;;
  --deshacer) SOLO_DESHACER=si; set -- - ;;
esac
dump="${1:?Indica el archivo .dump a restaurar}"
media="${2:-}"
ESPERA="${RESTAURAR_ESPERA:-90}"
no() { echo "$*" >&2; exit 1; }
[ "$SOLO_DESHACER" = si ] || [ -f "$dump" ] || no "No existe $dump"
[ -z "$media" ] || [ -f "$media" ] || no "No existe $media"
corriendo db || no "La base de datos no está en marcha: arráncala con «docker compose … up -d db»."

BASE="$(dc exec -T db printenv POSTGRES_DB </dev/null | tr -d '\r')"
NUEVA="${BASE}_restaurada"
VIEJA="${BASE}_anterior"
# psql como administrador, sobre la base que se diga. La orden llega por la entrada.
# shellcheck disable=SC2016
sql() { dc exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$0" -qtAX -v ON_ERROR_STOP=1' "$1"; }
existe() { [ "$(sql postgres <<<"SELECT count(*) FROM pg_database WHERE datname = '$1'")" = 1 ]; }
# Una orden de la API contra la base restaurada y sus archivos, no contra los actuales.
# shellcheck disable=SC2016
en_nueva() { en_api sh -c 'export DATABASE_URL="${DATABASE_URL%/*}/$0"; exec "$@"' "$NUEVA" "$@"; }

# --- Cambiar y deshacer el cambio ------------------------------------------------------------
# Los nombres de dos bases, en una sola transacción: o los dos o ninguno.
cambiar_bases() { # cambiar_bases <la que está en su sitio> <adónde va> <la que ocupa su sitio>
  sql postgres <<SQL
SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname IN ('$1', '$3') \g /dev/null
BEGIN;
ALTER DATABASE "$1" RENAME TO "$2";
ALTER DATABASE "$3" RENAME TO "$1";
COMMIT;
SQL
}
# Los archivos se mueven dentro del mismo volumen, sin copiarlos. `.cambio` dice que los actuales ya
# están todos apartados: deshacerlo no puede confundir unos con otros, se corte donde se corte.
# shellcheck disable=SC2016
MOVER='mover() { find "$1" -mindepth 1 -maxdepth 1 ! -name .restaurada ! -name .anterior ! -name .cambio -exec mv -t "$2" {} +; }
  cd /data/media'
cambiar_archivos() {
  en_api sh -euc "$MOVER"'
    mkdir .anterior; mover . .anterior; touch .cambio
    mover .restaurada .; rmdir .restaurada' </dev/null
}
deshacer_archivos() {
  en_api sh -euc "$MOVER"'
    [ -d .anterior ] || exit 0
    if [ -e .cambio ]; then mkdir -p .restaurada; mover . .restaurada; rm .cambio; fi
    mover .anterior .; rmdir .anterior' </dev/null
}
arrancar() {
  [ "$API" = no ] || dc start api
  [ "$WORKER" = no ] || dc start worker
}
borrar_nueva() {
  sql postgres <<<"SET client_min_messages = warning; DROP DATABASE IF EXISTS \"$NUEVA\" WITH (FORCE)" &&
    en_api rm -rf /data/media/.restaurada </dev/null
}
# Mira lo que hay, no lo que se iba a hacer: vale se cortara donde se cortara.
deshacer() {
  dc stop api worker
  if existe "$VIEJA"; then cambiar_bases "$BASE" "$NUEVA" "$VIEJA" || return 1; fi
  deshacer_archivos && borrar_nueva
}
API=no; WORKER=no; PARADA=no; TERMINADA=no
if [ "$SOLO_DESHACER" = si ]; then
  existe "$VIEJA" || echo "No queda ninguna base de antes: solo se revisan los archivos."
  read -r -p "Se vuelve a lo que había antes de restaurar. Lo que haya cambiado después se pierde. Escribe DESHACER para continuar: " respuesta
  [ "$respuesta" = "DESHACER" ] || no "Cancelado."
  API=si; WORKER=si
  deshacer
  arrancar
  echo "La web vuelve a funcionar con los datos de antes de restaurar."
  exit 0
fi
al_salir() {
  local codigo=$?
  trap - EXIT
  [ "$TERMINADA" = no ] || exit "$codigo"
  set +e
  echo "La restauración no ha terminado: se deja todo como estaba…" >&2
  if [ "$PARADA" = si ]; then deshacer; else borrar_nueva; fi
  # shellcheck disable=SC2181
  if [ $? = 0 ]; then echo "La web sigue con los datos que tenía." >&2
  else echo "ATENCIÓN: no se ha podido deshacer. Ejecuta: infra/scripts/restore.sh --deshacer" >&2; fi
  [ "$PARADA" = no ] || arrancar
  exit "$codigo"
}

# --- 1. La copia vale ------------------------------------------------------------------------
if existe "$VIEJA"; then
  no "Queda «${VIEJA}», la base de antes de una restauración que se cortó. Mira docs/operacion.md §7, «Si se corta a medias»."
fi
echo "Comprobando la copia…"
volcado_legible "$dump" || no "La copia no se puede leer: $dump. No se ha cambiado nada."
if [ -n "$media" ]; then
  archivos_legibles "$media" || no "Los archivos de la copia no se pueden leer: $media. No se ha cambiado nada."
  [ "$(almacenamiento)" = local ] || no "Con S3/R2 los archivos se recuperan en el bucket: repite la orden sin $media."
fi
read -r -p "Esto reemplazará la base de datos actual con $dump. Lo que haya cambiado desde esa copia se pierde. Escribe RESTAURAR para continuar: " respuesta
[ "$respuesta" = "RESTAURAR" ] || no "Cancelado."
trap al_salir EXIT
trap 'exit 130' INT TERM

# --- 2. Restaurar aparte, con la web en marcha -----------------------------------------------
echo "Restaurando la base aparte…"
# De una restauración cortada puede quedar algo: los archivos de antes vuelven a su sitio.
deshacer_archivos
borrar_nueva
sql postgres <<<"CREATE DATABASE \"$NUEVA\" TEMPLATE template0"
# shellcheck disable=SC2016
dc exec -T db sh -c 'pg_restore -U "$POSTGRES_USER" -d "$0" --no-owner --exit-on-error' "$NUEVA" <"$dump" ||
  no "La copia no se puede restaurar."
revision="$(sql "$NUEVA" <<<'SELECT version_num FROM alembic_version')"
en_api alembic show "$revision" </dev/null >/dev/null 2>&1 ||
  no "La copia es de una versión más nueva que la instalada ($revision): actualiza antes la web."
en_nueva alembic upgrade head </dev/null >/dev/null 2>&1 || no "La copia no se ha podido poner al día."
if [ -n "$media" ]; then
  en_api sh -euc 'cd /data/media; mkdir .restaurada; exec tar xzf - -C .restaurada' <"$media" ||
    no "Los archivos de la copia no se han podido extraer."
fi

# --- 3. Cambiar, con la web parada -------------------------------------------------------------
corriendo api && API=si
corriendo worker && WORKER=si
PARADA=si
dc stop api worker
if [ "$CONSERVAR" = no ]; then
  # Cómo está cada cuenta ahora, sin nombre ni dirección: las bajas y los permisos retirados
  # después de la copia se repiten. Sin la base actual (servidor nuevo) no hay nada que mirar.
  situaciones=""
  if [ "$(sql "$BASE" <<<"SELECT to_regclass('public.cuentas') IS NOT NULL" 2>/dev/null)" = t ]; then
    situaciones="$(sql "$BASE" <<<"SELECT id, creado_en, estado = 'baja', acepta_comunicaciones, visible_en_listados FROM cuentas ORDER BY id")"
  fi
  en_nueva python -m app.cli tras-restaurar --situaciones <<<"$situaciones" ||
    no "La copia no se ha podido preparar."
fi
[ -z "$media" ] || cambiar_archivos
cambiar_bases "$BASE" "$VIEJA" "$NUEVA"
[ "$API" = no ] || dc start api
if [ "$API" = si ]; then
  lista=no; inicio=$SECONDS
  while [ $((SECONDS - inicio)) -lt "$ESPERA" ]; do
    if dc exec -T api python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/ready', timeout=4)" </dev/null >/dev/null 2>&1; then
      lista=si; break
    fi
    sleep 1
  done
  [ "$lista" = si ] || no "La web no responde con la copia restaurada."
fi
TERMINADA=si
[ "$WORKER" = no ] || dc start worker

# --- 4. Lo sustituido ya no hace falta ---------------------------------------------------------
sql postgres <<<"DROP DATABASE \"$VIEJA\" WITH (FORCE)"
[ -z "$media" ] || en_api rm -rf /data/media/.anterior /data/media/.cambio </dev/null
if [ "$API" = si ]; then echo "Restauración completada: la web ya funciona con la copia."
else echo "Restauración completada. La web estaba parada: arráncala cuando quieras."; fi
