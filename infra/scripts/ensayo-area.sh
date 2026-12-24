#!/usr/bin/env bash
# «cond && bien … || mal …» es intencionado: bien() siempre termina bien.
# shellcheck disable=SC2015
# Ensaya la operación del servidor de principio a fin, en una instalación aparte (feature 025, US4;
# FR-043, SC-004 y SC-005), con las mismas órdenes que se usan en producción:
#   1. instala la versión anterior al Área Peñasagra;      2. actualiza a la de esta carpeta;
#   3. crea actividad;                                     4. vuelve a la anterior sin perder nada;
#   5. actualiza otra vez;                                 6. una actualización que no arranca;
#   7. copia y restaura: actual, dañada, más nueva y antigua;
#   8. restauraciones cortadas a medias;                   9. lo retira todo.
#
# Ensaya lo que hay en la carpeta, esté confirmado en Git o no. No toca la instalación local ni la de
# producción: tiene su clon, su proyecto de Compose, su base, su buzón de correo y un crontab falso, y
# no usa Stripe. Necesita libres los puertos 80 y 443, y unos 3 GB de disco mientras dura.
#
# Uso: infra/scripts/ensayo-area.sh [--conservar] [versión anterior]
#   --conservar   no lo retira al terminar, para mirarlo; dice cómo hacerlo.
set -euo pipefail
RAIZ="$(cd "$(dirname "$0")/../.." && pwd)"
ANTERIOR=6c9512e # la última versión de main antes de la feature 013
CONSERVAR=no
for arg in ${@+"$@"}; do
  case "$arg" in
    --conservar) CONSERVAR=si ;;
    -*) echo "Opción desconocida: $arg" >&2; exit 2 ;;
    *) ANTERIOR="$arg" ;;
  esac
done
export COMPOSE_PROJECT_NAME=trail-ensayo-area
DOMINIO=ensayo-area.localhost
BUZON=trail-ensayo-area-correo
no() { echo "$*" >&2; exit 1; }

for orden in docker git curl openssl python3; do command -v "$orden" >/dev/null || no "Falta la orden «${orden}»."; done
[ -z "$(docker ps -aq --filter "label=com.docker.compose.project=$COMPOSE_PROJECT_NAME")" ] ||
  no "Ya hay un ensayo: retíralo con «docker compose -p $COMPOSE_PROJECT_NAME down -v»."
for p in 80 443; do
  # deploy.sh pararía la web que los ocupe.
  ! (exec 3<>"/dev/tcp/127.0.0.1/$p") 2>/dev/null || no "El puerto $p está ocupado: el ensayo lo necesita libre."
done

TMP="$(cd "$(mktemp -d)" && pwd -P)"
WEB="$TMP/web"; ORIGEN="$TMP/origen.git"; COPIAS="$TMP/copias"; REGISTRO="$TMP/registro.log"
mkdir -p "$TMP/bin" "$COPIAS"
DOCKER="$(command -v docker)"
retirar() {
  local codigo=$?
  if [ "$CONSERVAR" = si ]; then
    echo "Se conserva en ${TMP}. Para retirarlo:"
    echo "  docker rm -f $BUZON; docker compose -p $COMPOSE_PROJECT_NAME -f $WEB/compose.yaml down -v --rmi local; rm -rf $TMP"
    exit "$codigo"
  fi
  "$DOCKER" rm -f "$BUZON" >/dev/null 2>&1 || true
  [ ! -f "$WEB/compose.yaml" ] || (cd "$WEB" && "$DOCKER" compose down -v --remove-orphans --rmi local) >>"$REGISTRO" 2>&1 || true
  if [ "$codigo" -ne 0 ] && [ -f "$REGISTRO" ]; then
    cp "$REGISTRO" "${TMPDIR:-/tmp}/ensayo-area.log" && echo "Registro completo: ${TMPDIR:-/tmp}/ensayo-area.log"
  fi
  rm -rf "$TMP"
  exit "$codigo"
}
trap retirar EXIT
trap 'exit 130' INT TERM

# --- Lo que se sustituye: el crontab y la limpieza de imágenes, que son de toda la máquina ------
cat >"$TMP/bin/crontab" <<FALSO
#!/usr/bin/env bash
case "\$1" in
  -l) [ -f "$TMP/crontab" ] || { echo "no crontab for ensayo" >&2; exit 1; }; cat "$TMP/crontab" ;;
  -r) rm -f "$TMP/crontab" ;;
  -) cat >"$TMP/crontab" ;;
esac
FALSO
cat >"$TMP/bin/docker" <<FALSO
#!/usr/bin/env bash
[ "\$1 \$2" != "image prune" ] || exit 0
# Con este archivo, el siguiente arranque falla una vez, como con un puerto ocupado.
case " \$* " in *" up "*) if [ -f "$TMP/no-arranca" ]; then rm "$TMP/no-arranca"; echo "puerto ocupado (ensayo)" >&2; exit 1; fi ;; esac
# Con este, el siguiente «build» se queda sin terminal, como si se perdiera la conexión.
case " \$* " in *" build "*) if [ -f "$TMP/se-corta" ]; then rm "$TMP/se-corta"; kill -HUP "\$PPID"; exit 0; fi ;; esac
exec "$DOCKER" "\$@"
FALSO
chmod +x "$TMP/bin/crontab" "$TMP/bin/docker"
export PATH="$TMP/bin:$PATH"
unset COMPOSE_FILE COPIAS_DIR DEPLOY_LOG DEPLOY_RELANZADO DEPLOY_ANTES

# --- Utilidades ---------------------------------------------------------------------------------
FALLOS=0; TOTAL=0
paso() { printf '\n%s\n' "$*"; echo "######## $*" >>"$REGISTRO"; }
bien() { TOTAL=$((TOTAL + 1)); echo "  OK    $*"; }
mal() { TOTAL=$((TOTAL + 1)); FALLOS=$((FALLOS + 1)); echo "  FALLO $*"; }
es() { [ "$2" = "$3" ] && bien "$1" || mal "$1: se esperaba «$2» y hay «$3»"; } # es <qué> <esperado> <obtenido>
contiene() { case "$3" in *"$2"*) bien "$1" ;; *) mal "$1: falta «$2»" ;; esac; }
en_web() { (cd "$WEB" && "$@") >>"$REGISTRO" 2>&1 </dev/null; }
codigo() { local c=0; "$@" || c=$?; echo "$c"; }
dc() { (cd "$WEB" && docker compose -f compose.yaml -f compose.produccion.yaml "$@"); }
# shellcheck disable=SC2016
sql() { dc exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -qtAX -v ON_ERROR_STOP=1 -c "$0"' "$1" </dev/null; }
web() { local ruta="$1"; shift; curl -sk --max-time 10 --resolve "$DOMINIO:443:127.0.0.1" "$@" "https://$DOMINIO$ruta"; }
estado() { web "$1" -o /dev/null -w '%{http_code}' || true; }
espera_estado() { # espera_estado <código> <dirección>: el último que da, en 40 s como mucho
  local r=""
  for _ in $(seq 20); do r="$(estado "$2")"; [ "$r" != "$1" ] || break; sleep 2; done
  echo "$r"
}
buzon() { docker exec "$BUZON" wget -qO- http://127.0.0.1:8025/api/v1/messages | python3 -c 'import json,sys; print(json.load(sys.stdin)["total"])'; }
cuantas() { if [ -f "$TMP/crontab" ]; then grep -c "$1" "$TMP/crontab" || true; else echo 0; fi; }
# Lo que nadie puede perder: las personas, sus cuotas, sus carnets, lo publicado y los archivos.
huella() {
  sql "SELECT md5(concat((SELECT string_agg(t::text, '' ORDER BY id) FROM cuentas t), (SELECT string_agg(t::text, '' ORDER BY id) FROM socios t), (SELECT string_agg(t::text, '' ORDER BY id) FROM anualidades t), (SELECT string_agg(t::text, '' ORDER BY id) FROM carnets t), (SELECT string_agg(t::text, '' ORDER BY id) FROM correos t)))"
  dc exec -T api sh -c 'cd /data/media && find . -type f | sort | xargs cat | md5sum' </dev/null
}
# Publica una noticia desde el panel, como la administración: con su sesión y su comprobante.
noticia() { # noticia <dirección> → código de la respuesta
  local tarro="$TMP/sesion" clave
  rm -f "$tarro"
  web /api/login -c "$tarro" -o /dev/null -H "Origin: https://$DOMINIO" -H 'Content-Type: application/json' \
    -d "{\"username\": \"ensayo\", \"password\": \"$CLAVE_PANEL\"}"
  clave="$(awk '$6 == "penasagra_csrf" { print $7 }' "$tarro")"
  web "/api/admin/noticias/$1" -b "$tarro" -o /dev/null -w '%{http_code}' -X PUT -H "Origin: https://$DOMINIO" \
    -H "X-CSRF-Token: $clave" -H 'Content-Type: application/json' \
    -d "{\"title\": \"Prueba $1\", \"body\": \"Texto de prueba\", \"published\": true}"
}

# --- Preparación --------------------------------------------------------------------------------
git clone -q --bare "$RAIZ" "$ORIGEN"
g() { git --git-dir="$ORIGEN" -c user.name=Ensayo -c user.email=ensayo@example.test "$@"; }
ANTERIOR="$(g rev-parse "$ANTERIOR^{commit}")"
ACTUAL="$(git -C "$RAIZ" rev-parse HEAD)"
g read-tree "$ACTUAL"
# Con lo que aún no está confirmado: así se ensaya antes de confirmarlo.
(cd "$RAIZ" && git ls-files -z -co --exclude-standard) |
  g --work-tree="$RAIZ" add -A --pathspec-from-file=- --pathspec-file-nul
ARBOL="$(g write-tree)"
[ "$ARBOL" = "$(g rev-parse "$ACTUAL^{tree}")" ] ||
  ACTUAL="$(g commit-tree "$ARBOL" -p "$ACTUAL" -m "Ensayo: lo que hay en la carpeta")"
g symbolic-ref HEAD refs/heads/main
publicar() { g update-ref refs/heads/main "$1"; }
publicar "$ANTERIOR"
git clone -q "$ORIGEN" "$WEB"

CLAVE_PANEL="$(openssl rand -hex 16)"
cat >"$WEB/.env" <<ENTORNO
COMPOSE_PROJECT_NAME=$COMPOSE_PROJECT_NAME
POSTGRES_DB=trail
POSTGRES_USER=trail
POSTGRES_PASSWORD=$(openssl rand -hex 16)
SITE_ADDRESS=$DOMINIO
PUBLIC_ORIGIN=https://$DOMINIO
ADMIN_USUARIO=ensayo
ADMIN_PASSWORD=$CLAVE_PANEL
COPIAS_DIR=$COPIAS
ENTORNO
echo "Ensayo en $TMP (registro: $REGISTRO)"
INICIO=$SECONDS

# --- 1. La versión anterior ---------------------------------------------------------------------
paso "1. Instalar la versión anterior al área"
es "deploy.sh termina bien" 0 "$(codigo en_web ./deploy.sh)"
es "la portada responde" 200 "$(estado /)"
es "el área no existe" 404 "$(estado /area-penasagra)"
es "se publica una noticia" 200 "$(noticia ensayo-1)"
[ "$FALLOS" -eq 0 ] || exit 1

# --- 2. Actualizar ------------------------------------------------------------------------------
paso "2. Actualizar a esta versión, con el área encendida"
docker run -d --name "$BUZON" --network "${COMPOSE_PROJECT_NAME}_interna" --network-alias correo-ensayo \
  "$(sed -n 's/^ *image: *\(axllent\/mailpit.*\)$/\1/p' "$RAIZ/compose.dev.yaml")" >/dev/null
cat >>"$WEB/.env" <<ENTORNO
AREA_ACTIVA=si
CONDICIONES_VERSION=ensayo
CARNET_SECRETO=$(openssl rand -hex 32)
CORREO_TRANSPORTE=smtp
SMTP_HOST=correo-ensayo
SMTP_PORT=1025
SMTP_SEGURIDAD=ninguna
CORREO_REMITENTE=Ensayo <no-responder@example.test>
ENTORNO
publicar "$ACTUAL"
es "deploy.sh termina bien" 0 "$(codigo en_web ./deploy.sh)"
es "la web está disponible" '{"estado":"disponible"}' "$(web /api/ready)"
es "el área responde" 200 "$(estado /area-penasagra)"
contiene "la noticia sigue publicada" ensayo-1 "$(web /api/content)"
es "lo que se abre después nace cerrado (P46)" "abierto abierto abierto cerrado cerrado cerrado cerrado" \
  "$(sql "SELECT concat_ws(' ', registro_estado, cuota_estado, ventajas_estado, pasaporte_acceso, entrenamientos_estado, articulos_estado, asociacion_estado) FROM ajustes_area")"
es "tareas: copia, avisos y limpieza; sin Stripe, no la conciliación" "1 1 1 0" \
  "$(cuantas backup.sh) $(cuantas procesar-avisos) $(cuantas limpiar-datos) $(cuantas conciliar-pagos)"
es "anota la versión anterior" "$ANTERIOR" "$(sed -n 's/^anterior=//p' "$WEB/.despliegue/version")"
ANTIGUA="$(find "$COPIAS" -name 'trail-*.dump' | sort | tail -n 1)"
[ -n "$ANTIGUA" ] && bien "deja una copia de la versión anterior" || mal "no hay copia de la versión anterior"

# --- 3. Actividad -------------------------------------------------------------------------------
paso "3. Actividad: dos socios, un correo entregado, otro en espera y dos archivos"
dc exec -T api python - >>"$REGISTRO" 2>&1 <<'PYTHON'
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import crear_engine
from app.core.seguridad import hash_password
from app.models import Correo, Cuenta
from app.services import correo, membresia

ajustes = get_settings()
ahora = datetime.now(UTC)
with Session(crear_engine(ajustes.database_url)) as db:
    for n in (1, 2):
        cuenta = Cuenta(
            correo=f"ensayo{n}@example.test",
            hash_password=hash_password("clave de ensayo"),
            nombre=f"Persona {n}",
            apellidos="Ficticia",
            condiciones_version="ensayo",
            correo_verificado_en=ahora,
        )
        db.add(cuenta)
        db.flush()
        membresia.conceder_anualidad(
            db,
            cuenta.id,
            plan="base",
            origen="cortesia",
            importe_centimos=0,
            secreto=ajustes.carnet_secreto,
            motivo="Ensayo de la operación",
        )
    for espera in (timedelta(0), timedelta(days=1)):
        clave = correo.encolar(db, "ensayo1@example.test", "prueba", {"fecha": ahora.isoformat()})
        db.get(Correo, clave).disponible_en = ahora + espera
    db.commit()
PYTHON
dc exec -T api sh -c 'cd /data/media && mkdir -p privado && echo público >ensayo.txt && echo privado >privado/ensayo.gpx' </dev/null
for _ in $(seq 20); do [ "$(sql "SELECT count(*) FROM correos WHERE estado = 'enviado'")" = 0 ] || break; sleep 1; done
es "dos socios con carnet" "2 2" "$(sql "SELECT (SELECT count(*) FROM socios) || ' ' || (SELECT count(*) FROM carnets)")"
es "un correo entregado y otro en la cola" "1 enviado,pendiente" "$(buzon) $(sql "SELECT string_agg(estado, ',' ORDER BY estado) FROM correos")"
ANTES="$(huella)"

# --- 4. Volver ----------------------------------------------------------------------------------
paso "4. Volver a la versión anterior, sin tocar los datos"
no_vuelve() { # no_vuelve <qué> <código>: termina con ese código y todo queda como estaba
  es "$1" "$2" "$(codigo en_web ./deploy.sh --volver)"
  rm -f "$WEB/.git/index.lock"
  es "  el código sigue siendo el instalado" "main $ACTUAL " \
    "$(git -C "$WEB" symbolic-ref --short HEAD) $(git -C "$WEB" rev-parse HEAD) $(git -C "$WEB" status --porcelain --untracked-files=no)"
  es "  la web responde, con sus tareas" "200 1 1 1" "$(espera_estado 200 /area-penasagra) $(cuantas backup.sh) $(cuantas procesar-avisos) $(cuantas limpiar-datos)"
}
touch "$WEB/.git/index.lock"
no_vuelve "si no se puede cambiar el código, termina con error" 128
touch "$TMP/se-corta"
no_vuelve "si se pierde la conexión a medias, lo deshace" 130
touch "$TMP/no-arranca"
no_vuelve "si no arranca, lo dice y termina con error" 1
es "deploy.sh --volver termina bien" 0 "$(codigo en_web ./deploy.sh --volver)"
es "es la versión anterior" "$ANTERIOR" "$(git -C "$WEB" rev-parse HEAD)"
es "la portada responde" 200 "$(estado /)"
es "el área ya no existe" 404 "$(estado /area-penasagra)"
es "el código anterior publica sobre la base nueva" 200 "$(noticia ensayo-2)"
es "solo queda la tarea de las copias" "1 0 0" "$(cuantas backup.sh) $(cuantas procesar-avisos) $(cuantas limpiar-datos)"
es "no se ha perdido nada" "$ANTES" "$(huella)"

# --- 5. Actualizar otra vez ---------------------------------------------------------------------
paso "5. Actualizar otra vez"
en_web git switch main
es "deploy.sh termina bien" 0 "$(codigo en_web ./deploy.sh)"
es "el área responde" 200 "$(estado /area-penasagra)"
contiene "está lo publicado con la versión anterior" ensayo-2 "$(web /api/content)"
es "vuelven las tareas" "1 1 1" "$(cuantas backup.sh) $(cuantas procesar-avisos) $(cuantas limpiar-datos)"
es "los socios, sus carnets, los correos y los archivos siguen igual" "$ANTES" "$(huella)"

# --- 6. Una versión que no arranca --------------------------------------------------------------
paso "6. Una actualización que no arranca"
echo 'raise RuntimeError("Fallo del ensayo")' >"$TMP/roto"
g read-tree "$ACTUAL"
g update-index --cacheinfo "100644,$(g hash-object -w "$TMP/roto"),backend/app/main.py"
publicar "$(g commit-tree "$(g write-tree)" -p "$ACTUAL" -m "Ensayo: versión que no arranca")"
es "deploy.sh lo dice y termina con error" 1 "$(codigo en_web env DEPLOY_ESPERA=15 ./deploy.sh)"
es "la web no responde" 503 "$(estado /api/content)"
es "si al volver falla una comprobación, termina con error" 1 "$(codigo en_web env DEPLOY_ESPERA=0 ./deploy.sh --volver)"
es "y repetirlo termina bien" 0 "$(codigo en_web ./deploy.sh --volver)"
es "vuelve a la que funcionaba" "$ACTUAL" "$(git -C "$WEB" rev-parse HEAD)"
es "la web está disponible" '{"estado":"disponible"}' "$(web /api/ready)"
es "con sus tareas" "1 1 1" "$(cuantas backup.sh) $(cuantas procesar-avisos) $(cuantas limpiar-datos)"
es "no se ha perdido nada" "$ANTES" "$(huella)"

# --- 7. Copias ----------------------------------------------------------------------------------
paso "7. Copiar y restaurar"
restaurar() { (cd "$WEB" && echo RESTAURAR | infra/scripts/restore.sh "$@") >"$TMP/salida" 2>&1; }
verificar() { (cd "$WEB" && echo VERIFICAR | infra/scripts/verificar-copia.sh "$COPIAS/verificar") >"$TMP/salida" 2>&1; }
es "todas las tablas y los archivos vuelven idénticos" 0 "$(codigo verificar)"
cat "$TMP/salida" >>"$REGISTRO"
en_web infra/scripts/backup.sh "$COPIAS/actual"
DUMP="$(find "$COPIAS/actual" -name '*.dump')"; ARCHIVOS="$(find "$COPIAS/actual" -name '*.tgz')"
# Lo que pasa después de la copia: sale el correo que esperaba y se suspende a una persona.
sql "UPDATE correos SET disponible_en = now() WHERE estado = 'pendiente'"
sql "UPDATE cuentas SET estado = 'suspendida', suspendida_en = now(), motivo_suspension = 'Ensayo' WHERE correo = 'ensayo2@example.test'"
for _ in $(seq 20); do [ "$(buzon)" = 1 ] || break; sleep 1; done
es "copia actual" 0 "$(codigo restaurar "$DUMP" "$ARCHIVOS")"
cat "$TMP/salida" >>"$REGISTRO"
es "la web está disponible" '{"estado":"disponible"}' "$(web /api/ready)"
es "con sus socios" 2 "$(sql "SELECT count(*) FROM socios")"
es "a quien se suspendió después sigue suspendido" "activa,suspendida" "$(sql "SELECT string_agg(estado, ',' ORDER BY id) FROM cuentas")"
contiene "  y lo dice" "Accesos cortados otra vez: 1." "$(cat "$TMP/salida")"
sleep 8 # una vuelta del servicio de correo
es "nadie recibe el correo otra vez" "2 cancelado,enviado" "$(buzon) $(sql "SELECT string_agg(estado, ',' ORDER BY estado) FROM correos")"
ANTES="$(huella)"
rechaza() { # rechaza <qué> <texto> <copia>
  es "$1: se rechaza" 1 "$(codigo restaurar "$3")"
  cat "$TMP/salida" >>"$REGISTRO"
  contiene "  y dice por qué" "$2" "$(cat "$TMP/salida")"
  es "  sin cambiar nada" "200 $ANTES" "$(estado /) $(huella)"
}
head -c "$(($(wc -c <"$DUMP") / 2))" "$DUMP" >"$COPIAS/danada.dump"
rechaza "copia dañada" "La copia no se puede leer" "$COPIAS/danada.dump"
REVISION="$(sql "SELECT version_num FROM alembic_version")"
sql "UPDATE alembic_version SET version_num = '9999_futura'"
# shellcheck disable=SC2016
dc exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --format=custom --no-owner' </dev/null >"$COPIAS/futura.dump"
sql "UPDATE alembic_version SET version_num = '$REVISION'"
rechaza "copia de una versión más nueva" "versión más nueva que la instalada" "$COPIAS/futura.dump"
sql "ALTER TABLE cuentas RENAME COLUMN motivo_suspension TO ilegible"
rechaza "sin poder leer quién se dio de baja o fue suspendido después" "--sin-repetir-bajas" "$DUMP"
sql "ALTER TABLE cuentas RENAME COLUMN ilegible TO motivo_suspension"
es "copia antigua, anterior al área" 0 "$(codigo restaurar "$ANTIGUA")"
cat "$TMP/salida" >>"$REGISTRO"
es "queda al día y disponible" "$REVISION {\"estado\":\"disponible\"}" "$(sql "SELECT version_num FROM alembic_version") $(web /api/ready)"
es "como era entonces, sin socios" 0 "$(sql "SELECT count(*) FROM socios")"
contiene "con lo publicado entonces" ensayo-1 "$(web /api/content)"
es "el área responde" 200 "$(estado /area-penasagra)"

# --- 8. Restauraciones cortadas -----------------------------------------------------------------
# Cada caso deja el servidor como lo habría dejado un apagón en ese momento.
paso "8. Restauraciones que se cortaron"
en_disco() { dc exec -T api sh -euc "cd /data/media; $1" </dev/null; }
postgres() { dc exec -T db sh -c 'psql -U "$POSTGRES_USER" -d postgres -qtAX -v ON_ERROR_STOP=1 -c "$0"' "$1" </dev/null; }
responder() { (cd "$WEB" && echo "$1" | infra/scripts/restore.sh "$2") >"$TMP/salida" 2>&1; }
# shellcheck disable=SC2016
apartados() { en_disco 'for d in .anterior .cambio .restaurada; do [ ! -e $d ] || printf "%s " $d; done; cat ensayo.txt'; }

en_disco 'echo actual >ensayo.txt; mkdir .anterior; echo antiguo >.anterior/ensayo.txt; touch .cambio'
es "terminada sin recoger: restaurar otra vez funciona" 0 "$(codigo restaurar "$ANTIGUA")"
cat "$TMP/salida" >>"$REGISTRO"
es "  y los archivos de ahora se quedan" actual "$(apartados)"

en_disco 'mkdir .anterior; mv ensayo.txt .anterior/; echo copia >ensayo.txt; touch .cambio'
postgres "CREATE DATABASE trail_restaurada"
es "cortada antes de cambiar la base: no deja restaurar encima" 1 "$(codigo restaurar "$ANTIGUA")"
es "  ni quedarse con ella" 1 "$(codigo responder TERMINAR --terminar)"
es "  se deshace" 0 "$(codigo responder DESHACER --deshacer)"
es "  y vuelven los archivos de antes" "200 actual" "$(espera_estado 200 /api/ready) $(apartados)"

en_disco 'mkdir .anterior; mv ensayo.txt .anterior/; echo copia >ensayo.txt; touch .cambio'
postgres "CREATE DATABASE trail_anterior"
es "cortada con la copia puesta: se puede quedar" 0 "$(codigo responder TERMINAR --terminar)"
es "  con los archivos de la copia y sin restos" "copia 0" \
  "$(apartados) $(postgres "SELECT count(*) FROM pg_database WHERE datname IN ('trail_anterior', 'trail_restaurada')")"
es "sin nada a medias, deshacer no cambia nada" "0 200 copia" "$(codigo responder DESHACER --deshacer) $(espera_estado 200 /api/ready) $(apartados)"

echo
if [ "$FALLOS" -eq 0 ]; then echo "Ensayo terminado: $TOTAL comprobaciones, todas correctas ($((SECONDS - INICIO)) s)."
else echo "Ensayo terminado: $FALLOS de $TOTAL comprobaciones han fallado ($((SECONDS - INICIO)) s)."; fi
[ "$FALLOS" -eq 0 ]
