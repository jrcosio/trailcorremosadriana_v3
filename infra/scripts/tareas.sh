#!/usr/bin/env bash
# Tareas programadas del Área Peñasagra en el crontab del servidor (feature 017, research R12):
#   - cada hora, los avisos de la cuota (procesar-avisos);
#   - cada día a las 05:20, la limpieza de datos que han cumplido su plazo (limpiar-datos, 025);
#   - cada día a las 05:35, la conciliación con Stripe (conciliar-pagos), si Stripe está configurado.
# Lo llama deploy.sh y se puede repetir: sustituye sus líneas y conserva las demás. Con
# AREA_ACTIVA=no o TAREAS_PROGRAMADAS=no en el .env, las retira.
# Uso: infra/scripts/tareas.sh instalar|retirar|ver
set -euo pipefail
RAIZ="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$RAIZ"
MARCA_AVISOS="# trail-penasagra-avisos"
MARCA_CONCILIACION="# trail-penasagra-conciliacion"
MARCA_LIMPIEZA="# trail-penasagra-limpieza"

leer_env() {
  local valor
  valor="$(sed -n "s/^[[:space:]]*$1[[:space:]]*=[[:space:]]*//p" .env 2>/dev/null | tail -n 1 | sed 's/[[:space:]]*$//')" || true
  valor="${valor#\"}"; valor="${valor%\"}"; valor="${valor#\'}"; valor="${valor%\'}"
  printf '%s' "$valor"
}

# La tabla actual. «No hay tabla» es una tabla vacía; cualquier otro error detiene la orden: seguir
# borraría las tareas de los demás.
tabla() {
  local salida
  if salida="$(crontab -l 2>&1)"; then
    printf '%s' "$salida"
  else
    case "$salida" in
      *"no crontab"*) ;;
      *) echo "No se puede leer el crontab: ${salida}" >&2; return 1 ;;
    esac
  fi
}
ajenas() { { grep -vF -e "$MARCA_AVISOS" -e "$MARCA_CONCILIACION" -e "$MARCA_LIMPIEZA" <<<"$1" || true; } | sed '/./,$!d'; }

linea() { # linea <cuándo> <orden> <marca>
  local ruta="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
  echo "$1 cd '$RAIZ' && export PATH=$ruta && { date; docker compose -f compose.yaml -f compose.produccion.yaml exec -T api python -m app.cli $2; } >>'$COPIAS_DIR/tareas.log' 2>&1 $3"
}

escribir() { # escribir <líneas propias>
  local actual resto
  actual="$(tabla)"
  resto="$(ajenas "$actual")"
  if [ -z "$resto$1" ]; then
    [ -z "$actual" ] || crontab -r
  else
    { [ -z "$resto" ] || printf '%s\n' "$resto"; [ -z "$1" ] || printf '%s\n' "$1"; } | crontab -
  fi
}

command -v crontab >/dev/null || { echo "No hay crontab en este servidor (docs/operacion.md §19)." >&2; exit 1; }
COPIAS_DIR="${COPIAS_DIR:-$(leer_env COPIAS_DIR)}"
COPIAS_DIR="${COPIAS_DIR:-$RAIZ/copias}"

case "${1:-}" in
  instalar)
    if [ "$(leer_env AREA_ACTIVA)" != si ]; then
      escribir ""
      echo "Área apagada: sin tareas programadas."
    elif [ "$(leer_env TAREAS_PROGRAMADAS)" = no ]; then
      escribir ""
      echo "Tareas programadas desactivadas (TAREAS_PROGRAMADAS=no)."
    else
      mkdir -p "$COPIAS_DIR"
      propias="$(linea "5 * * * *" procesar-avisos "$MARCA_AVISOS")
$(linea "20 5 * * *" limpiar-datos "$MARCA_LIMPIEZA")"
      hechas="avisos cada hora, limpieza de datos a las 05:20"
      if [ -n "$(leer_env STRIPE_SECRET_KEY)" ] && [ -n "$(leer_env STRIPE_WEBHOOK_SECRET)" ]; then
        propias="$propias
$(linea "35 5 * * *" conciliar-pagos "$MARCA_CONCILIACION")"
        hechas="$hechas, conciliación con Stripe a las 05:35"
      fi
      escribir "$propias"
      echo "Programado: ${hechas}. Registro: ${COPIAS_DIR}/tareas.log"
    fi
    ;;
  retirar)
    escribir ""
    echo "Tareas programadas retiradas."
    ;;
  ver)
    actual="$(tabla)"
    grep -F -e "$MARCA_AVISOS" -e "$MARCA_CONCILIACION" -e "$MARCA_LIMPIEZA" <<<"$actual" || echo "Sin tareas programadas."
    ;;
  *)
    echo "Uso: $0 instalar|retirar|ver" >&2
    exit 2
    ;;
esac
