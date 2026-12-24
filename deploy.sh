#!/usr/bin/env bash
# «cond && ok … || falla …» es intencionado: ok() siempre termina bien.
# shellcheck disable=SC2015
# Trail Peñasagra — despliegue en la máquina virtual (feature 012, US12; docs/operacion.md §0).
#
# Instala o actualiza la web con una sola orden, y se puede repetir sin riesgo:
#   1. comprueba Docker y el .env;              2. descarga el código (git pull);
#   3. hace una copia si ya hay datos;          4. construye y migra la base;
#   5. carga los datos iniciales en una base vacía (nunca sobrescribe datos existentes);
#   6. crea la cuenta del panel si no hay ninguna;
#   7. para la web anterior que ocupe los puertos 80/443 (sin borrar sus datos);
#   8. arranca y espera a que la web responda por HTTPS (si falla, vuelve a la web anterior);
#   9. comprueba redirecciones, cabeceras, certificado, el servicio de correo (worker) y el área;
#  10. programa la copia diaria y, con el área encendida, los avisos, la limpieza y la conciliación.
#
# Uso, en la carpeta del repositorio y con el .env de producción copiado en ella:
#   sudo ./deploy.sh
#   sudo ./deploy.sh --volver [versión]   # vuelve a la versión anterior, o a la que se diga, sin
#                                         # tocar los datos (feature 025, research R15)
# Opciones: --sin-descargar (no hace git pull).
# Variables opcionales: DEPLOY_ESPERA (segundos de espera al arrancar; 180 por defecto).
set -euo pipefail

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$RAIZ"
ESTADO_DIR="$RAIZ/.despliegue"
ESPERA="${DEPLOY_ESPERA:-180}"
DESCARGAR=si
VOLVER=no
DESTINO=""
for arg in ${@+"$@"}; do
  case "$arg" in
    --sin-descargar) DESCARGAR=no ;;
    --volver) VOLVER=si ;;
    -h | --help) sed -n '4,23p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *)
      # Con --volver, lo que no es una opción es la versión.
      if [ "$VOLVER" = si ] && [ -z "$DESTINO" ] && [ "${arg#-}" = "$arg" ]; then DESTINO="$arg"
      else echo "Opción desconocida: $arg" >&2; exit 2; fi
      ;;
  esac
done

# --- Utilidades -------------------------------------------------------------------------------
paso() { printf '\n==> %s\n' "$*"; }
info() { printf '    %s\n' "$*"; }
aviso() { printf '    AVISO: %s\n' "$*"; }
ok() { printf '    OK     %s\n' "$*"; }
falla() { printf '    FALLO  %s\n' "$*"; FALLOS=$((FALLOS + 1)); }
error() { printf '\nERROR: %s\n' "$*" >&2; exit 1; }
FALLOS=0

# Lee una variable del .env sin ejecutarlo (la última aparición manda; sin comillas exteriores).
leer_env() {
  local valor
  valor="$(sed -n "s/^[[:space:]]*$1[[:space:]]*=[[:space:]]*//p" .env | tail -n 1 | sed 's/[[:space:]]*$//')"
  valor="${valor#\"}"; valor="${valor%\"}"; valor="${valor#\'}"; valor="${valor%\'}"
  printf '%s' "$valor"
}
dc() { docker compose -f compose.yaml -f compose.produccion.yaml "$@"; }
# psql dentro del contenedor de la base, con sus propias variables.
# shellcheck disable=SC2016  # las variables se expanden dentro del contenedor
sql() { dc exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tAc "$0"' "$1"; }
corriendo() { [ -n "$(dc ps -q --status running "$1" 2>/dev/null)" ]; }
# La versión que funciona y la anterior, para --volver (feature 025, R15).
anotada() { sed -n "s/^$1=//p" "$ESTADO_DIR/version" 2>/dev/null | tail -n 1; }
anotar_version() { # anotar_version <actual> <anterior>
  { echo "actual=$1"; echo "anterior=$2"; echo "fecha=$(date '+%Y-%m-%d %H:%M:%S')"; } >"$ESTADO_DIR/version"
}
https_() { # https_ <host> <ruta> [opciones de curl…]
  local host="$1" ruta="$2"; shift 2
  curl -s $CURL_TLS --max-time 10 --resolve "$host:443:127.0.0.1" "$@" "https://$host$ruta"
}
# `web` se recrea siempre: el Caddyfile va montado como archivo y, si solo cambia él, Compose no
# tocaría el contenedor y Caddy seguiría con el antiguo.
arrancar() {
  local otros
  otros="$(dc config --services | grep -vx web | tr '\n' ' ')" || return 1
  # shellcheck disable=SC2086
  dc up -d --remove-orphans $otros && dc up -d --no-deps --force-recreate web
}
puerto_ocupado() { (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null; }

# --- 1. Comprobaciones previas ----------------------------------------------------------------
paso "1/10 Comprobaciones previas"
command -v docker >/dev/null || error "Docker no está instalado (docs/operacion.md §1)."
docker info >/dev/null 2>&1 || error "No hay acceso a Docker. Ejecuta el script con sudo."
version="$(docker compose version --short 2>/dev/null || true)"
[ -n "$version" ] || error "Falta Docker Compose v2 (docker compose)."
mayor="${version%%.*}"; resto="${version#*.}"; menor="${resto%%.*}"
if [ "$mayor" -lt 2 ] || { [ "$mayor" -eq 2 ] && [ "$menor" -lt 24 ]; }; then
  error "Docker Compose $version es antiguo: hace falta la 2.24 o posterior."
fi
for orden in git curl; do command -v "$orden" >/dev/null || error "Falta la orden «${orden}»."; done
[ -f .env ] || error "Falta el archivo .env en $RAIZ. Copia aquí el .env de producción."
chmod 600 .env
# Sin tubería: con pipefail, `grep -q` puede cortarla y la comprobación se saltaría (SC2337).
grep -qE '(CAMBIAR|<[a-z_-]+>)' < <(grep -vE '^[[:space:]]*(#|$)' .env) && error "El .env tiene valores sin rellenar (CAMBIAR o <…>)."
DOMINIO="$(leer_env SITE_ADDRESS)"
ORIGEN="$(leer_env PUBLIC_ORIGIN)"
PROYECTO="$(leer_env COMPOSE_PROJECT_NAME)"; PROYECTO="${PROYECTO:-trail-penasagra}"
COPIAS_DIR="$(leer_env COPIAS_DIR)"; COPIAS_DIR="${COPIAS_DIR:-/srv/copias-trail}"
CURL_TLS=""
case "$DOMINIO" in *.localhost) CURL_TLS="-k" ;; esac # solo ensayos: certificado de la CA interna
case "$DOMINIO" in "" | :* | *://*) error "SITE_ADDRESS debe ser el dominio, sin https:// (ahora: «${DOMINIO}»)." ;; esac
[ "$ORIGEN" = "https://$DOMINIO" ] || aviso "PUBLIC_ORIGIN ($ORIGEN) no es https://$DOMINIO."
# Área Peñasagra (feature 013, US10): la API y el worker no arrancan con el área encendida sin
# correo ni condiciones (validación de la configuración). Se avisa aquí, antes de construir.
AREA="$(leer_env AREA_ACTIVA)"; AREA="${AREA:-no}"
case "$AREA" in si | no) ;; *) error "AREA_ACTIVA debe ser «si» o «no» (ahora: «${AREA}»)." ;; esac
if [ "$AREA" = si ]; then
  faltan=""
  { [ "$(leer_env CORREO_TRANSPORTE)" = smtp ] && [ -n "$(leer_env SMTP_HOST)" ]; } || faltan="$faltan CORREO_TRANSPORTE=smtp y SMTP_HOST,"
  [ -n "$(leer_env CORREO_REMITENTE)" ] || faltan="$faltan CORREO_REMITENTE,"
  [ -n "$(leer_env CONDICIONES_VERSION)" ] || faltan="$faltan CONDICIONES_VERSION,"
  # Feature 014 (research R21): clave del QR del carnet, de 32 caracteres o más.
  secreto_carnet="$(leer_env CARNET_SECRETO)"
  [ "${#secreto_carnet}" -ge 32 ] || faltan="$faltan CARNET_SECRETO de 32 caracteres o más (genérala con «openssl rand -hex 32» y no la cambies salvo compromiso: invalida todos los QR),"
  unset secreto_carnet
  [ -z "$faltan" ] || error "Con AREA_ACTIVA=si hace falta en el .env:${faltan%,}."
fi
# Feature 015 (research R3): pagos de la cuota con Stripe. Las credenciales se comprueban por su
# prefijo y nunca se muestran; la API tampoco arranca sin ellas con los pagos activos.
PAGOS="$(leer_env PAGOS_ACTIVOS)"; PAGOS="${PAGOS:-no}"
case "$PAGOS" in si | no) ;; *) error "PAGOS_ACTIVOS debe ser «si» o «no» (ahora: «${PAGOS}»)." ;; esac
if [ "$PAGOS" = si ] && [ "$AREA" = si ]; then
  faltan=""
  clave_stripe="$(leer_env STRIPE_SECRET_KEY)"
  case "$clave_stripe" in
    sk_live_* | rk_live_*) MODO_PAGOS="real" ;;
    sk_* | rk_*) MODO_PAGOS="pruebas" ;;
    *) faltan="$faltan STRIPE_SECRET_KEY (clave secreta sk_… o, mejor, restringida rk_…)," ;;
  esac
  case "$(leer_env STRIPE_WEBHOOK_SECRET)" in
    whsec_?*) ;;
    *) faltan="$faltan STRIPE_WEBHOOK_SECRET (whsec_…, del alta del webhook en Stripe)," ;;
  esac
  unset clave_stripe
  [ -z "$faltan" ] || error "Con PAGOS_ACTIVOS=si hace falta en el .env:${faltan%,}."
  info "Pagos con Stripe en modo ${MODO_PAGOS}. El webhook debe estar dado de alta en"
  info "https://${DOMINIO}/api/stripe/webhook (docs/operacion.md §17)."
elif [ "$PAGOS" = si ]; then
  aviso "PAGOS_ACTIVOS=si no tiene efecto con el área apagada (AREA_ACTIVA=no)."
fi
mkdir -p "$COPIAS_DIR" "$ESTADO_DIR"
if [ -z "${DEPLOY_LOG:-}" ]; then
  DEPLOY_LOG="$COPIAS_DIR/despliegue-$(date +%Y%m%d-%H%M%S).log"
  export DEPLOY_LOG
fi
# En la relanzada tras descargar, la salida ya pasa por el registro.
[ "${DEPLOY_RELANZADO:-}" = 1 ] || exec > >(tee -a "$DEPLOY_LOG") 2>&1
info "Docker Compose $version · proyecto $PROYECTO · dominio $DOMINIO · área $AREA · pagos $PAGOS"
info "Registro: $DEPLOY_LOG"
dc config >/dev/null || error "La configuración de Compose no es válida (revisa el .env)."
ok "configuración válida"

git_() { git -c safe.directory="$RAIZ" -c advice.detachedHead=false "$@"; }
corta() { git_ log -1 --format='%h (%cd) %s' --date=format:%d/%m/%Y "$1" | cut -c1-90; }

# --- Volver a la versión anterior (feature 025, research R15) ---------------------------------
# Las migraciones solo añaden: el código anterior funciona con la base nueva y no se pierde nada.
# Está entera en funciones porque cambia los archivos del repositorio, este incluido.
# Si algo falla o se corta (Ctrl-C, conexión perdida), el código, las imágenes y las tareas vuelven a
# ser los de la versión instalada: así la orden se puede repetir cuando se corrija la causa.
REPONER=""    # rama o versión instalada, mientras la vuelta no haya terminado
ARRANCADA=no  # si ya se ha empezado a arrancar la otra
reponer() { # reponer <rama o versión>
  # `-f`, por si el cambio se cortó con archivos a medias: al empezar no había cambios locales.
  git_ checkout -q -f "$1" ||
    [ "$(git_ rev-parse HEAD) $(git_ status --porcelain --untracked-files=no)" = "$(git_ rev-parse "$1") " ] ||
    aviso "no se ha podido reponer el código de la versión instalada: git checkout -f $1"
  dc build >/dev/null 2>&1 || aviso "no se han podido reponer las imágenes de la versión instalada."
  if command -v crontab >/dev/null && [ -f infra/scripts/tareas.sh ]; then
    COPIAS_DIR="$COPIAS_DIR" infra/scripts/tareas.sh instalar >/dev/null || aviso "no se han podido reponer las tareas programadas."
  fi
}
al_salir() {
  local codigo=$?
  trap - EXIT
  [ -n "$REPONER" ] || exit "$codigo"
  # Ni otra señal ni un terminal que ya no está detienen lo que queda por hacer.
  trap '' INT TERM HUP PIPE
  set +e
  info "Se repone la versión instalada…"
  reponer "$REPONER"
  [ "$ARRANCADA" = no ] || arrancar || aviso "la instalada tampoco arranca: mira arriba el motivo."
  exit "$codigo"
}
volver() {
  local instalada destino rama intento r ruta bien repetir=no
  paso "Vuelta a la versión anterior"
  [ -z "$(git_ status --porcelain --untracked-files=no)" ] ||
    error "Hay cambios locales en archivos del repositorio (git status). Deshazlos antes de volver."
  instalada="$(git_ rev-parse HEAD)"
  rama="$(git_ symbolic-ref --short -q HEAD || true)"
  destino="$DESTINO"
  if [ -z "$destino" ] && [ "$(anotada volviendo)" = "$instalada" ]; then
    # La vuelta anterior arrancó, pero falló alguna comprobación: se repite a la misma.
    destino="$instalada"; repetir=si
  elif [ -z "$destino" ]; then
    # Si la última actualización no llegó a funcionar, la que lo hacía es la «actual» anotada.
    destino="$(anotada actual)"
    [ "$destino" != "$instalada" ] || destino="$(anotada anterior)"
    [ -n "$destino" ] || destino="$(git_ rev-parse -q --verify ORIG_HEAD || true)"
    [ -n "$destino" ] || error "No consta ninguna versión anterior. Dila tú: git log --oneline y sudo ./deploy.sh --volver <versión>."
  fi
  destino="$(git_ rev-parse -q --verify "$destino^{commit}" || true)"
  [ -n "$destino" ] || error "Esa versión no está en el repositorio."
  [ "$destino" != "$instalada" ] || [ "$repetir" = si ] || error "Esa es la versión instalada."
  git_ merge-base --is-ancestor "$destino" "$instalada" || error "Esa versión no es anterior a la instalada."
  info "De  $(corta "$instalada")"
  info "a   $(corta "$destino")"
  info "Los datos no se tocan: se conserva todo lo que ha ocurrido hasta ahora."
  paso "Copia de seguridad"
  infra/scripts/backup.sh "$COPIAS_DIR"
  ok "copia en $COPIAS_DIR"
  REPONER="${rama:-$instalada}"
  trap al_salir EXIT
  trap 'exit 130' INT TERM HUP
  if command -v crontab >/dev/null && [ -f infra/scripts/tareas.sh ]; then
    # Las retira la versión que las conoce todas; la de destino pone las suyas.
    infra/scripts/tareas.sh retirar >/dev/null || aviso "no se han podido retirar las tareas programadas."
  fi
  paso "Construcción y arranque"
  git_ checkout -q --detach "$destino"
  dc build || error "No se ha podido construir esa versión. La web sigue con la instalada."
  ARRANCADA=si
  arrancar ||
    error "Esa versión no arranca. Los datos siguen igual. Corrige lo que dice arriba y repite la orden."
  # Hasta que las comprobaciones pasen, la vuelta no está terminada: repetir la orden sigue aquí.
  echo "volviendo=$destino" >>"$ESTADO_DIR/version"
  if command -v crontab >/dev/null && [ -f infra/scripts/tareas.sh ]; then
    r="$(COPIAS_DIR="$COPIAS_DIR" infra/scripts/tareas.sh instalar 2>&1)" && ok "$r" || falla "tareas del área: ${r}"
  fi
  REPONER=""
  for ruta in / /api/health /api/content; do
    bien=no; intento=$SECONDS
    while [ $((SECONDS - intento)) -lt "$ESPERA" ]; do
      r="$(https_ "$DOMINIO" "$ruta" -o /dev/null -w '%{http_code}' || true)"
      [ "$r" = 200 ] && { bien=si; break; }
      sleep 2
    done
    [ "$bien" = si ] && ok "https://$DOMINIO$ruta → 200" || falla "https://$DOMINIO$ruta → ${r}"
  done
  [ "$FALLOS" -gt 0 ] || anotar_version "$destino" ""
  echo
  if [ "$FALLOS" -eq 0 ]; then echo " La web funciona con la versión $(corta "$destino")."
  else
    echo " La versión anterior ha arrancado con $FALLOS comprobación(es) fallida(s): revisa arriba."
    ! grep -q '^volver()' deploy.sh || echo " Para repetirlo: sudo ./deploy.sh --volver"
  fi
  echo " Para actualizar otra vez cuando esté arreglada: git switch ${rama:-main} && sudo ./deploy.sh"
  [ "$FALLOS" -eq 0 ]
}
if [ "$VOLVER" = si ]; then
  volver
  exit
fi

# --- 2. Código --------------------------------------------------------------------------------
paso "2/10 Código"
HABIA_WEB=no
corriendo web && HABIA_WEB=si
if [ "$DESCARGAR" = si ] && ! git_ symbolic-ref -q HEAD >/dev/null; then
  error "El código está en una versión fija, tras un --volver. Para actualizar: git switch main && sudo ./deploy.sh"
fi
if [ "$DESCARGAR" = si ] && [ "${DEPLOY_RELANZADO:-}" != 1 ]; then
  [ -z "$(git_ status --porcelain --untracked-files=no)" ] ||
    error "Hay cambios locales en archivos del repositorio (git status). Deshazlos antes de desplegar."
  antes="$(git_ rev-parse HEAD)"
  git_ pull --ff-only || error "No se ha podido descargar el código (git pull)."
  if ! git_ diff --quiet "$antes" HEAD -- deploy.sh; then
    info "deploy.sh ha cambiado: se relanza la versión nueva."
    DEPLOY_ANTES="$antes" DEPLOY_RELANZADO=1 exec "$RAIZ/deploy.sh" ${@+"$@"}
  fi
fi
if [ "$HABIA_WEB" = si ] && [ -z "$(anotada actual)" ]; then
  # Primera vez con esta versión del guion: la que está en marcha es la de antes de descargar. Si lo
  # ha relanzado un deploy.sh antiguo, que no la dice, la guarda `git pull`.
  antes="${DEPLOY_ANTES:-${antes:-}}"
  [ -n "$antes" ] || [ "${DEPLOY_RELANZADO:-}" != 1 ] || antes="$(git_ rev-parse -q --verify ORIG_HEAD || true)"
  [ -z "$antes" ] || anotar_version "$antes" ""
fi
ok "versión $(git_ log -1 --format='%h %s' | cut -c1-90)"

# Web anterior: otros contenedores que publican los puertos 80 o 443 (no los de este proyecto).
ANTERIOR_PROYECTO=""; ANTERIOR_DIR=""; ANTERIOR_SUELTOS=""
while IFS='|' read -r id proyecto carpeta puertos; do
  [ -n "$id" ] || continue
  [ "$proyecto" = "$PROYECTO" ] && continue
  grep -Eq ':(80|443)->' <<<"$puertos" || continue
  if [ -n "$proyecto" ]; then ANTERIOR_PROYECTO="$proyecto"; ANTERIOR_DIR="$carpeta"
  else ANTERIOR_SUELTOS="$ANTERIOR_SUELTOS $id"; fi
done <<EOF
$(docker ps --format '{{.ID}}|{{.Label "com.docker.compose.project"}}|{{.Label "com.docker.compose.project.working_dir"}}|{{.Ports}}')
EOF
manual="$(leer_env WEB_ANTERIOR_DIR)"
[ -n "$manual" ] && ANTERIOR_DIR="$manual"
if [ -n "$ANTERIOR_PROYECTO$ANTERIOR_SUELTOS" ]; then
  info "Web anterior en 80/443: ${ANTERIOR_PROYECTO:-contenedores$ANTERIOR_SUELTOS} ${ANTERIOR_DIR:+($ANTERIOR_DIR)}"
fi

# --- 3. Copia previa --------------------------------------------------------------------------
paso "3/10 Copia de seguridad previa"
if corriendo db && [ "$(sql "SELECT to_regclass('public.ediciones') IS NOT NULL" 2>/dev/null)" = t ]; then
  infra/scripts/backup.sh "$COPIAS_DIR"
  ok "copia en $COPIAS_DIR"
else
  info "No hay una base en marcha: no hace falta copia."
fi

# --- 4. Construcción y esquema ----------------------------------------------------------------
paso "4/10 Construcción y esquema de la base"
dc build
dc up -d --wait db
dc run --rm -T api alembic upgrade head
ok "esquema al día"

# --- 5. Datos iniciales (solo en una base vacía) ----------------------------------------------
paso "5/10 Datos iniciales"
ediciones="$(sql 'SELECT count(*) FROM ediciones')"
if [ "$ediciones" = 0 ]; then
  dc run --rm -T api python -m app.cli importar-inicial
  csv_dir="$(leer_env CSV_2026_DIR)"
  if [ -z "$csv_dir" ] && [ -n "$ANTERIOR_DIR" ]; then
    encontrado="$(find "$ANTERIOR_DIR" -maxdepth 4 -name Clasificacion_27km.csv -path '*2026*' 2>/dev/null | head -n 1 || true)"
    [ -z "$encontrado" ] || csv_dir="$(dirname "$encontrado")"
  fi
  if [ -n "$csv_dir" ] && [ -d "$csv_dir" ]; then
    info "Clasificaciones de 2026 desde $csv_dir"
    while IFS='|' read -r carrera archivo titulo; do
      if [ -f "$csv_dir/$archivo" ]; then
        dc run --rm -T api python -m app.cli importar-clasificacion --carrera "$carrera" --edicion 2026 \
          --titulo "$titulo" --archivo "$archivo" --publicar <"$csv_dir/$archivo"
      else
        aviso "no está $csv_dir/$archivo: súbela desde el panel (Clasificaciones)."
      fi
    done <<'EOF'
trail-27k|Clasificacion_27km.csv|Clasificación Trail Peñasagra 2026
speed-14k|Clasificacion_14km.csv|Clasificación Speed Trail 2026
familiar-7k|Clasificacion_marcha.csv|Clasificación Familiar Peñasagra 2026
EOF
  else
    aviso "no se encuentran los CSV de 2026 (define CSV_2026_DIR en el .env o súbelos desde el panel)."
  fi
  ok "datos iniciales cargados"
else
  info "La base ya tiene datos: no se importa nada (no se sobrescribe)."
fi

# --- 6. Cuenta del panel ----------------------------------------------------------------------
paso "6/10 Cuenta del panel"
ADMIN_USUARIO="$(leer_env ADMIN_USUARIO)"
cuentas="$(dc run --rm -T api python -m app.cli listar-admins)"
if grep -q 'No hay administradores' <<<"$cuentas"; then
  ADMIN_PASSWORD="$(leer_env ADMIN_PASSWORD)"
  if [ -n "$ADMIN_USUARIO" ] && [ -n "$ADMIN_PASSWORD" ]; then
    printf '%s\n' "$ADMIN_PASSWORD" |
      dc run --rm -T api python -m app.cli crear-admin "$ADMIN_USUARIO" --password-stdin
    ok "cuenta «${ADMIN_USUARIO}» creada (la contraseña está en ADMIN_PASSWORD del .env)"
  else
    aviso "no hay cuentas y faltan ADMIN_USUARIO o ADMIN_PASSWORD en el .env."
    aviso "créala con: docker compose -f compose.yaml -f compose.produccion.yaml run --rm api python -m app.cli crear-admin <usuario>"
  fi
else
  info "Ya hay cuentas del panel: no se cambia ninguna."
fi

# --- 7. Web anterior --------------------------------------------------------------------------
paso "7/10 Web anterior"
PARADA=no
volver_a_la_anterior() {
  if [ -n "$ANTERIOR_PROYECTO" ]; then
    if [ -d "$ANTERIOR_DIR" ]; then (cd "$ANTERIOR_DIR" && docker compose -p "$ANTERIOR_PROYECTO" up -d)
    else docker compose -p "$ANTERIOR_PROYECTO" up -d; fi
  fi
  if [ -n "$ANTERIOR_SUELTOS" ]; then
    # shellcheck disable=SC2086
    docker start $ANTERIOR_SUELTOS >/dev/null
  fi
}
if [ -n "$ANTERIOR_PROYECTO$ANTERIOR_SUELTOS" ]; then
  {
    echo "proyecto=$ANTERIOR_PROYECTO"; echo "carpeta=$ANTERIOR_DIR"; echo "contenedores=$ANTERIOR_SUELTOS"
    echo "parada=$(date '+%Y-%m-%d %H:%M:%S')"
  } >"$ESTADO_DIR/web-anterior"
  if [ -n "$ANTERIOR_PROYECTO" ]; then
    info "Parando «${ANTERIOR_PROYECTO}» (sin borrar sus datos)…"
    if [ -d "$ANTERIOR_DIR" ]; then (cd "$ANTERIOR_DIR" && docker compose -p "$ANTERIOR_PROYECTO" down)
    else docker compose -p "$ANTERIOR_PROYECTO" down; fi
  fi
  if [ -n "$ANTERIOR_SUELTOS" ]; then
    # shellcheck disable=SC2086
    docker stop $ANTERIOR_SUELTOS >/dev/null
  fi
  PARADA=si
  ok "web anterior parada; datos en $ESTADO_DIR/web-anterior"
else
  info "Ninguna otra web ocupa los puertos 80/443."
fi
if ! corriendo web; then
  for p in 80 443; do
    if puerto_ocupado "$p"; then
      [ "$PARADA" = si ] && volver_a_la_anterior
      error "El puerto $p está ocupado por un programa que no es Docker. Libéralo y repite."
    fi
  done
fi

# --- 8. Arranque ------------------------------------------------------------------------------
paso "8/10 Arranque"
arrancar
info "Esperando a https://$DOMINIO/api/ready (hasta $ESPERA s; la primera vez Caddy pide el certificado)…"
inicio=$SECONDS; listo=no
while [ $((SECONDS - inicio)) -lt "$ESPERA" ]; do
  r="$(https_ "$DOMINIO" /api/ready || true)"
  case "$r" in *'"disponible"'*) listo=si; break ;; esac
  sleep 3
done
if [ "$listo" != si ]; then
  echo; echo "---- Últimas líneas de web y api ----"
  dc logs --tail 40 web api || true
  if [ "$PARADA" = si ]; then
    paso "Vuelta atrás: la web nueva no responde; se recupera la anterior"
    dc down
    volver_a_la_anterior
    error "La web nueva no respondió en $ESPERA s. La web anterior vuelve a estar en marcha; los datos de la nueva se conservan."
  fi
  consejo=""
  [ -z "$(anotada actual)" ] || consejo=" Para volver a la versión que funcionaba, sin perder datos: sudo ./deploy.sh --volver"
  error "La web no respondió en $ESPERA s. Revisa los registros: docker compose -f compose.yaml -f compose.produccion.yaml logs web api.$consejo"
fi
ok "https://$DOMINIO/api/ready → disponible ($((SECONDS - inicio)) s)"
instalada="$(git_ rev-parse HEAD)"
if [ "$(anotada actual)" != "$instalada" ]; then
  anotar_version "$instalada" "$(anotada actual)"
elif [ -n "$(anotada volviendo)" ]; then
  anotar_version "$instalada" "$(anotada anterior)"
fi

# --- 9. Comprobaciones ------------------------------------------------------------------------
paso "9/10 Comprobaciones (docs/operacion.md §6)"
r="$(curl -s -o /dev/null --max-time 10 --resolve "$DOMINIO:80:127.0.0.1" -w '%{http_code} %{redirect_url}' "http://$DOMINIO/" || true)"
[ "$r" = "308 https://$DOMINIO/" ] && ok "HTTP → HTTPS ($r)" || falla "HTTP → HTTPS: «${r}»"
r=""
for _ in 1 2 3 4 5 6 7 8 9 10; do
  r="$(https_ "www.$DOMINIO" /noticias -o /dev/null -w '%{http_code} %{redirect_url}' || true)"
  [ "$r" = "301 https://$DOMINIO/noticias" ] && break
  sleep 3
done
[ "$r" = "301 https://$DOMINIO/noticias" ] && ok "www → dominio principal ($r)" || falla "www.$DOMINIO: «${r}»"
cabeceras="$(https_ "$DOMINIO" / -I | tr '[:upper:]' '[:lower:]' || true)"
for c in content-security-policy strict-transport-security x-content-type-options referrer-policy; do
  grep -q "^$c:" <<<"$cabeceras" && ok "cabecera $c" || falla "falta la cabecera $c"
done
ocultas="/no-existe /pantallas"
[ "$AREA" = si ] || ocultas="$ocultas /area-penasagra /api/area/sesion" # área apagada: 404
for ruta in $ocultas; do
  r="$(https_ "$DOMINIO" "$ruta" -o /dev/null -w '%{http_code}' || true)"
  [ "$r" = 404 ] && ok "$ruta → 404" || falla "$ruta → $r (se esperaba 404)"
done
if [ "$AREA" = si ]; then
  for ruta in /area-penasagra /api/area/sesion; do
    r="$(https_ "$DOMINIO" "$ruta" -o /dev/null -w '%{http_code}' || true)"
    [ "$r" = 200 ] && ok "$ruta → 200 (área encendida)" || falla "$ruta → $r (se esperaba 200)"
  done
fi
# El worker deja constancia de cada vuelta en `procesos` (cada 5 s; research R13).
vuelta=no
for _ in 1 2 3 4 5 6 7 8 9 10; do
  r="$(sql "SELECT count(*) FROM procesos WHERE nombre = 'correos' AND ultimo_intento_en > now() - interval '1 minute'" 2>/dev/null || true)"
  [ "$r" = 1 ] && { vuelta=si; break; }
  sleep 3
done
if [ "$vuelta" = si ]; then
  ok "servicio worker atendiendo la cola de correo"
  [ "$(leer_env CORREO_TRANSPORTE)" = smtp ] || info "Sin transporte de correo (CORREO_TRANSPORTE no es smtp): los correos esperan en la cola."
else
  falla "el servicio worker no atiende la cola: docker compose -f compose.yaml -f compose.produccion.yaml logs worker"
fi
actual="$(dc run --rm -T api alembic current 2>/dev/null || true)"
grep -q '(head)' <<<"$actual" && ok "base en la última versión del esquema" || falla "alembic current no está en head"
if command -v openssl >/dev/null; then
  emisor="$(echo | openssl s_client -connect 127.0.0.1:443 -servername "$DOMINIO" 2>/dev/null | openssl x509 -noout -issuer 2>/dev/null || true)"
  info "Certificado: ${emisor:-no se ha podido leer}"
fi

# --- 10. Tareas programadas y limpieza -------------------------------------------------------
paso "10/10 Tareas programadas y limpieza"
if [ "$(leer_env COPIAS_PROGRAMADAS)" = no ]; then
  info "Copias programadas desactivadas (COPIAS_PROGRAMADAS=no)."
elif command -v crontab >/dev/null; then
  marca="# trail-penasagra-copias"
  linea="0 4 * * * cd $RAIZ && PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin infra/scripts/backup.sh $COPIAS_DIR >>$COPIAS_DIR/copias.log 2>&1 && find $COPIAS_DIR -maxdepth 1 -type f \\( -name 'trail-*.dump' -o -name 'media-*.tgz' \\) -mtime +14 -delete $marca"
  # Las antiguas se borran solo si la de hoy ha salido bien: si no, tras 14 días de fallos no
  # quedaría ninguna (025, R13).
  # Se lee la tabla entera antes de escribirla: conserva las demás tareas y sustituye la nuestra.
  actual="$(crontab -l 2>/dev/null || true)"
  { [ -z "$actual" ] || grep -vF "$marca" <<<"$actual" || true; echo "$linea"; } | crontab -
  ok "copia diaria a las 04:00 en $COPIAS_DIR (se conservan 14 días)"
else
  aviso "no hay crontab: programa la copia a mano (docs/operacion.md §7)."
fi
# Feature 017: avisos de la cuota cada hora y conciliación con Stripe cada día. Feature 025: limpieza
# diaria de los datos que han cumplido su plazo.
if ! command -v crontab >/dev/null; then
  [ "$AREA" != si ] || aviso "no hay crontab: programa las tareas del área a mano (docs/operacion.md §19)."
elif r="$(COPIAS_DIR="$COPIAS_DIR" infra/scripts/tareas.sh instalar 2>&1)"; then
  ok "$r"
else
  falla "tareas del área: ${r}"
fi
if [ "$AREA" = si ] && [ "$(leer_env TAREAS_PROGRAMADAS)" != no ]; then
  # Una vez ahora: comprueba que funcionan y deja la primera ejecución que mira el panel.
  if r="$(dc exec -T api python -m app.cli procesar-avisos 2>&1)"; then ok "$r"; else falla "procesar-avisos: ${r}"; fi
  if r="$(dc exec -T api python -m app.cli limpiar-datos 2>&1)"; then ok "limpieza de datos. ${r}"
  else aviso "la limpieza de datos no ha terminado bien: revisa el Resumen del área."; fi
  if [ -n "$(leer_env STRIPE_SECRET_KEY)" ] && [ -n "$(leer_env STRIPE_WEBHOOK_SECRET)" ]; then
    if dc exec -T api python -m app.cli conciliar-pagos >/dev/null 2>&1; then ok "conciliación con Stripe"
    else aviso "la conciliación con Stripe no ha terminado bien: revisa el Resumen del área."; fi
  fi
fi
if [ "$AREA" = si ]; then
  # Qué está abierto y si algo necesita atención (feature 025, R16). No es un fallo del despliegue.
  estado="$(dc exec -T api python -m app.cli estado-area 2>&1)" || aviso "el área tiene algo pendiente:"
  while IFS= read -r l; do info "$l"; done <<<"$estado"
fi
docker image prune -f >/dev/null && ok "imágenes sin uso eliminadas"

echo
echo "=============================================================="
if [ "$FALLOS" -eq 0 ]; then echo " Despliegue terminado: todo correcto."
else echo " Despliegue terminado con $FALLOS comprobación(es) fallida(s): revisa arriba."; fi
echo
echo " Web:    https://$DOMINIO"
echo " Panel:  https://$DOMINIO/admin  (usuario: ${ADMIN_USUARIO:-el que ya existía})"
echo "         La contraseña inicial está en ADMIN_PASSWORD del .env."
echo " Copias: $COPIAS_DIR   ·   Registro: $DEPLOY_LOG"
if [ "$AREA" = si ]; then
  echo " Correo: prueba de envío con"
  echo "   docker compose -f compose.yaml -f compose.produccion.yaml run --rm api python -m app.cli correo-prueba <dirección> --ya"
fi
if [ -n "$(anotada anterior)" ]; then
  echo
  echo " Volver a la versión anterior sin perder datos: sudo ./deploy.sh --volver"
fi
if [ -f "$ESTADO_DIR/web-anterior" ]; then
  echo
  ant_proyecto="$(sed -n 's/^proyecto=//p' "$ESTADO_DIR/web-anterior")"
  ant_carpeta="$(sed -n 's/^carpeta=//p' "$ESTADO_DIR/web-anterior")"
  ant_sueltos="$(sed -n 's/^contenedores=//p' "$ESTADO_DIR/web-anterior")"
  echo " Volver a la web anterior si hiciera falta (sus datos se conservan):"
  echo "   cd $RAIZ && docker compose -f compose.yaml -f compose.produccion.yaml down"
  [ -z "$ant_proyecto" ] || echo "   cd $ant_carpeta && docker compose -p $ant_proyecto up -d"
  [ -z "$ant_sueltos" ] || echo "   docker start$ant_sueltos"
fi
echo "=============================================================="
[ "$FALLOS" -eq 0 ]
