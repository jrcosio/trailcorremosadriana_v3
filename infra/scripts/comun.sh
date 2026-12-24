# shellcheck shell=bash
# Lo que comparten backup.sh, restore.sh y verificar-copia.sh (feature 025, research R13). No se
# ejecuta: lo cargan ellos, ya situados en la raíz del repositorio.

# `dc` usa los archivos de Compose con los que se creó la base: en producción, también
# compose.produccion.yaml. Sin ellos, una orden suelta usaría los valores de desarrollo.
ARCHIVOS_COMPOSE=()
if [ -z "${COMPOSE_FILE:-}" ]; then
  _base="$(docker compose ps -aq db 2>/dev/null | head -n 1 || true)"
  _lista=""
  [ -z "$_base" ] || _lista="$(docker inspect --format '{{index .Config.Labels "com.docker.compose.project.config_files"}}' "$_base" 2>/dev/null || true)"
  while [ -n "$_lista" ]; do
    _uno="${_lista%%,*}"
    case "$_lista" in *,*) _lista="${_lista#*,}" ;; *) _lista="" ;; esac
    # Si la carpeta se ha movido, los de siempre: mejor eso que unos que ya no están.
    [ -f "$_uno" ] || { ARCHIVOS_COMPOSE=(); break; }
    ARCHIVOS_COMPOSE+=(-f "$_uno")
  done
  unset _base _lista _uno
fi
dc() { docker compose --progress quiet ${ARCHIVOS_COMPOSE[@]+"${ARCHIVOS_COMPOSE[@]}"} "$@"; }

# Una orden con la imagen de la API, esté en marcha o no. Con entrada propia o sin ninguna.
en_api() { dc run --rm --no-deps -T api "$@"; }

corriendo() { [ -n "$(dc ps -q --status running "$1" 2>/dev/null)" ]; }

almacenamiento() { en_api printenv ALMACENAMIENTO </dev/null | tr -d '\r'; }

# Lee la copia entera, no solo su índice: una cortada a medias tiene el índice bien.
volcado_legible() {
  dc exec -T db pg_restore --file=/dev/null <"$1" 2>/dev/null &&
    dc exec -T db pg_restore --list <"$1" 2>/dev/null | grep -c 'TABLE DATA public alembic_version' >/dev/null
}
archivos_legibles() { tar tzf "$1" >/dev/null 2>&1; }
