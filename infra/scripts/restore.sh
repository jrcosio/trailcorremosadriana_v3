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
# Uso: infra/scripts/restore.sh [opciones] <archivo.dump> [media.tgz]
#      infra/scripts/restore.sh --deshacer | --terminar
#   --conservar-cola      deja la copia tal cual, sin prepararla. Solo para comprobar copias.
#   --sin-repetir-bajas   no mira quién se dio de baja después de la copia: hay que repasarlo a mano. Solo
#                         si la base actual está dañada o si repetir una baja falla siempre.
# Si una restauración se cortó, por ejemplo por un apagón:
#   --deshacer            vuelve a lo que había.
#   --terminar            se queda con la copia, si llegó a ponerse, y borra lo que había antes.
set -euo pipefail
cd "$(dirname "$0")/../.."
# shellcheck source=infra/scripts/comun.sh
. infra/scripts/comun.sh

CONSERVAR=no; REPETIR=si; ACCION=restaurar
while [ $# -gt 0 ]; do
  case "$1" in
    --conservar-cola) CONSERVAR=si ;;
    --sin-repetir-bajas) REPETIR=no ;;
    --deshacer) ACCION=deshacer ;;
    --terminar) ACCION=terminar ;;
    -*) echo "Opción desconocida: $1" >&2; exit 2 ;;
    *) break ;;
  esac
  shift
done
dump="${1:-}"
media="${2:-}"
ESPERA="${RESTAURAR_ESPERA:-90}"
no() { echo "$*" >&2; exit 1; }
if [ "$ACCION" = restaurar ]; then
  [ -n "$dump" ] || no "Indica el archivo .dump a restaurar."
  [ -f "$dump" ] || no "No existe $dump"
  [ -z "$media" ] || [ -f "$media" ] || no "No existe $media"
fi
corriendo db || no "La base de datos no está en marcha: arráncala con «docker compose … up -d db»."

BASE="$(dc exec -T db printenv POSTGRES_DB </dev/null | tr -d '\r')"
NUEVA="${BASE}_restaurada"
VIEJA="${BASE}_anterior"
# psql como administrador, sobre la base que se diga. La orden llega por la entrada.
# shellcheck disable=SC2016
sql() { dc exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$0" -qtAX -v ON_ERROR_STOP=1' "$1"; }
existe() { # existe <base> → 0 sí, 1 no, 2 no se ha podido preguntar
  local n
  n="$(sql postgres <<<"SELECT count(*) FROM pg_database WHERE datname = '$1'")" || return 2
  [ "$n" = 1 ]
}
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
# Dónde se quedó la última. Los archivos se cambian antes que las bases, así que:
#   - si está la base de antes, la copia llegó a ponerse y falta recoger, o se cortó al comprobarla;
#   - si está la base aparte y hay archivos apartados, se cortó entre los archivos y las bases;
#   - si no queda ninguna de las dos bases, terminó: los archivos apartados sobran y NO se devuelven,
#     porque los de ahora son los buenos.
# Si no se puede saber, no se sigue: de esto depende qué archivos se borran.
hay_base() {
  local r=0
  existe "$1" || r=$?
  [ "$r" -lt 2 ] || no "No se ha podido consultar la base de datos. No se ha cambiado nada."
  return "$r"
}
hay_apartados() {
  local r
  r="$(en_api sh -c '[ ! -d /data/media/.anterior ] || echo si' </dev/null)" ||
    no "No se han podido mirar los archivos. No se ha cambiado nada."
  [ "$r" = si ]
}
# Lo de antes de una restauración que terminó.
borrar_apartados() { en_api rm -rf /data/media/.anterior /data/media/.cambio </dev/null; }
borrar_vieja() {
  sql postgres <<<"SET client_min_messages = warning; DROP DATABASE IF EXISTS \"$VIEJA\" WITH (FORCE)" &&
    borrar_apartados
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
  local r=0
  dc stop api worker
  existe "$VIEJA" || r=$?
  [ "$r" -lt 2 ] || return 1
  if [ "$r" = 0 ]; then cambiar_bases "$BASE" "$NUEVA" "$VIEJA" || return 1; fi
  deshacer_archivos && borrar_nueva
}
API=no; WORKER=no; PARADA=no; TERMINADA=no
if [ "$ACCION" != restaurar ]; then
  API=si; WORKER=si
  if hay_base "$VIEJA"; then puesta=si; else puesta=no; fi
  if [ "$puesta" = no ] && ! hay_base "$NUEVA"; then
    [ "$ACCION" = deshacer ] || borrar_apartados
    arrancar
    echo "No hay ninguna restauración a medias: la web sigue con los datos que tiene."
    exit 0
  fi
fi
if [ "$ACCION" = deshacer ]; then
  read -r -p "Se vuelve a lo que había antes de restaurar. Lo que haya cambiado después se pierde. Escribe DESHACER para continuar: " respuesta
  [ "$respuesta" = "DESHACER" ] || no "Cancelado."
  deshacer || no "No se ha podido deshacer. Corrige lo que dice arriba y repite la orden."
  arrancar
  echo "La web vuelve a funcionar con los datos de antes de restaurar."
  exit 0
fi
if [ "$ACCION" = terminar ]; then
  [ "$puesta" = si ] || no "La copia no llegó a ponerse. Vuelve a lo que había: infra/scripts/restore.sh --deshacer"
  read -r -p "La web se queda con la copia y se borra lo que había antes de restaurar. Escribe TERMINAR para continuar: " respuesta
  [ "$respuesta" = "TERMINAR" ] || no "Cancelado."
  borrar_vieja
  arrancar
  echo "Restauración terminada: la web se queda con la copia."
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
if hay_base "$VIEJA" || { hay_base "$NUEVA" && hay_apartados; }; then
  no "Hay una restauración que se cortó. Decide antes qué hacer con ella: docs/operacion.md §7, «Si se corta a medias»."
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
# De otra que terminó, o que se cortó antes de cambiar nada, puede quedar algo que ya no hace falta.
borrar_apartados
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
  if [ "$REPETIR" = si ] && [ "$(sql "$BASE" <<<"SELECT to_regclass('public.cuentas') IS NOT NULL" 2>/dev/null)" = t ]; then
    situaciones="$(sql "$BASE" <<<"SELECT id, creado_en, estado = 'baja', acepta_comunicaciones, visible_en_listados FROM cuentas ORDER BY id")"
  fi
  en_nueva python -m app.cli tras-restaurar --situaciones <<<"$situaciones" ||
    no "La copia no se ha podido preparar: arriba dice por qué (docs/operacion.md §7)."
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
borrar_vieja
if [ "$API" = si ]; then echo "Restauración completada: la web ya funciona con la copia."
else echo "Restauración completada. La web estaba parada: arráncala cuando quieras."; fi
