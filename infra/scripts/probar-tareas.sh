#!/usr/bin/env bash
# Pruebas de tareas.sh con un crontab falso y una carpeta temporal (feature 017, SC-010). No toca el
# crontab ni el .env reales.
# Uso: bash infra/scripts/probar-tareas.sh
set -euo pipefail
AQUI="$(cd "$(dirname "$0")" && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
FALLOS=0
TOTAL=0

mkdir -p "$TMP/bin" "$TMP/web prueba/infra/scripts"
cp "$AQUI/tareas.sh" "$TMP/web prueba/infra/scripts/"
cat >"$TMP/bin/crontab" <<'FALSO'
#!/usr/bin/env bash
case "$1" in
  -l)
    [ ! -f "$TABLA.rota" ] || { echo "crontab: permiso denegado" >&2; exit 1; }
    [ -f "$TABLA" ] || { echo "no crontab for prueba" >&2; exit 1; }
    cat "$TABLA" ;;
  -r) rm -f "$TABLA" ;;
  -) cat >"$TABLA" ;;
esac
FALSO
chmod +x "$TMP/bin/crontab"
export TABLA="$TMP/tabla"
export PATH="$TMP/bin:$PATH"
unset COPIAS_DIR

entorno() { printf '%s\n' "$@" >"$TMP/web prueba/.env"; }
tareas() { bash "$TMP/web prueba/infra/scripts/tareas.sh" "$@"; }
cuantas() { if [ -f "$TABLA" ]; then grep -cF -- "$1" "$TABLA" || true; else echo 0; fi; }
comprobar() { # comprobar <qué> <esperado> <obtenido>
  TOTAL=$((TOTAL + 1))
  if [ "$2" = "$3" ]; then echo "OK    $1"; else echo "FALLO $1: se esperaba «$2» y hay «$3»"; FALLOS=$((FALLOS + 1)); fi
}

AJENA="0 4 * * * /usr/bin/copia --todo # trail-penasagra-copias"
OTRA="@daily echo 'avisos de otro' >/dev/null"
STRIPE="STRIPE_SECRET_KEY=rk_test_x"
AVISOS="STRIPE_WEBHOOK_SECRET=whsec_x"

entorno AREA_ACTIVA=si "$STRIPE" "$AVISOS"
tareas instalar >/dev/null
comprobar "sin tabla previa: la crea con las tres" "1 1 1 3" "$(cuantas procesar-avisos) $(cuantas conciliar-pagos) $(cuantas limpiar-datos) $(wc -l <"$TABLA" | tr -d ' ')"

printf '%s\n%s\n' "$AJENA" "$OTRA" >"$TABLA"
tareas instalar >/dev/null
primera="$(cat "$TABLA")"
tareas instalar >/dev/null
comprobar "repetir deja la tabla idéntica" "$primera" "$(cat "$TABLA")"
comprobar "una de cada" "1 1 1" "$(cuantas procesar-avisos) $(cuantas conciliar-pagos) $(cuantas limpiar-datos)"
comprobar "las ajenas siguen, iguales y en su orden" "$AJENA
$OTRA" "$(head -2 "$TABLA")"
comprobar "los avisos, cada hora" 1 "$(grep -c '^5 \* \* \* \* .*procesar-avisos.*# trail-penasagra-avisos$' "$TABLA")"
comprobar "la conciliación, cada día" 1 "$(grep -c '^35 5 \* \* \* .*conciliar-pagos.*# trail-penasagra-conciliacion$' "$TABLA")"
comprobar "la limpieza, cada día y antes de la conciliación" 1 "$(grep -c '^20 5 \* \* \* .*limpiar-datos.*# trail-penasagra-limpieza$' "$TABLA")"
comprobar "ninguna credencial en la tabla" 0 "$(cuantas rk_test_x)"
comprobar "«ver» muestra solo las suyas" 3 "$(tareas ver | wc -l | tr -d ' ')"

# La orden de la tabla la interpreta /bin/sh, y la carpeta tiene un espacio.
# shellcheck disable=SC2016  # las variables las resuelve la orden, no este script
grep procesar-avisos "$TABLA" | sed 's/^5 \* \* \* \* //; s/export PATH=[^ ]*/export PATH="$FALSOS:$PATH"/' >"$TMP/orden"
printf '#!/bin/sh\necho "docker $*"\n' >"$TMP/bin/docker"; chmod +x "$TMP/bin/docker"
FALSOS="$TMP/bin" sh "$TMP/orden"
comprobar "la línea es una orden válida" 1 "$(grep -c 'exec -T api python -m app.cli procesar-avisos$' "$TMP/web prueba/copias/tareas.log")"

entorno AREA_ACTIVA=si "$STRIPE"
tareas instalar >/dev/null
comprobar "sin Stripe completo, los avisos y la limpieza" "1 0 1" "$(cuantas procesar-avisos) $(cuantas conciliar-pagos) $(cuantas limpiar-datos)"

# Una instalación anterior a la 025 tiene solo dos: al actualizar gana la limpieza sin repetir nada.
entorno AREA_ACTIVA=si "$STRIPE" "$AVISOS"
tareas instalar >/dev/null
actual="$(cat "$TABLA")"
grep -v limpiar-datos <<<"$actual" >"$TABLA"
tareas instalar >/dev/null
comprobar "al actualizar desde las dos de antes, quedan las tres" "$actual" "$(cat "$TABLA")"

for apagado in "AREA_ACTIVA=no" "OTRA=1" "AREA_ACTIVA=si TAREAS_PROGRAMADAS=no"; do
  entorno AREA_ACTIVA=si "$STRIPE" "$AVISOS"; tareas instalar >/dev/null
  # shellcheck disable=SC2086  # una variable por palabra
  entorno $apagado "$STRIPE" "$AVISOS"; tareas instalar >/dev/null
  comprobar "con «${apagado}» se retiran y quedan las ajenas" "$AJENA
$OTRA" "$(cat "$TABLA")"
done

entorno AREA_ACTIVA=si; tareas instalar >/dev/null; tareas retirar >/dev/null
comprobar "«retirar» deja las ajenas" "$AJENA
$OTRA" "$(cat "$TABLA")"
rm -f "$TABLA"; tareas instalar >/dev/null; tareas retirar >/dev/null
comprobar "si solo estaban las suyas, no queda tabla" no "$([ -f "$TABLA" ] && echo si || echo no)"

printf '%s\n' "$AJENA" >"$TABLA"; touch "$TABLA.rota"
codigo=0; tareas instalar >/dev/null 2>&1 || codigo=$?
rm -f "$TABLA.rota"
comprobar "si no se puede leer la tabla, falla sin tocarla" "1 $AJENA" "$codigo $(cat "$TABLA")"
codigo=0; tareas otra >/dev/null 2>&1 || codigo=$?
comprobar "opción desconocida" 2 "$codigo"

echo "$((TOTAL - FALLOS)) de $TOTAL"
[ "$FALLOS" -eq 0 ]
