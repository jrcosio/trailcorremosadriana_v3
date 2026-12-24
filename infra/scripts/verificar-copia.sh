#!/usr/bin/env bash
# Verifica de extremo a extremo una copia de seguridad (feature 011, FR-008; feature 025, FR-039):
#   1. huellas de la base (una por tabla) y de los archivos locales;
#   2. backup.sh;
#   3. cambio controlado: se modifica el teléfono de contacto, se borran un archivo público y otro
#      privado, si los hay, y se añade uno que no está en la copia;
#   4. restore.sh (con la confirmación RESTAURAR), sin preparar la cola: se compara tal cual;
#   5. nuevas huellas: deben coincidir con las del paso 1.
# El servicio de correo se para mientras tanto: anota cada vuelta en la base y cambiaría las huellas.
# SOLO para entornos de prueba o ensayo: modifica datos temporalmente y los recupera de la copia.
# Uso: infra/scripts/verificar-copia.sh [carpeta-destino]   (por defecto ./copias)
set -euo pipefail
cd "$(dirname "$0")/../.."
# shellcheck source=infra/scripts/comun.sh
. infra/scripts/comun.sh
destino="${1:-copias}"

read -r -p "Este script modifica datos y restaura una copia. Escribe VERIFICAR para continuar: " respuesta
[ "$respuesta" = "VERIFICAR" ] || { echo "Cancelado."; exit 1; }
LOCAL="$(almacenamiento)"

huellas() {
  # Una línea «tabla|md5» por tabla del esquema public (filas ordenadas por su texto).
  # shellcheck disable=SC2016
  dc exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tA -v ON_ERROR_STOP=1' <<'SQL'
SELECT format(
  'SELECT %L || ''|'' || md5(coalesce(string_agg(t::text, ''§'' ORDER BY t::text), '''')) FROM %I t',
  tablename, tablename)
FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename
\gexec
SQL
  if [ "$LOCAL" = local ]; then
    en_api sh -c 'cd /data/media && find . -type f -exec sha256sum {} + | sort -k2' </dev/null
  fi
}

antes="$(mktemp)"; despues="$(mktemp)"; salida="$(mktemp)"
WORKER=no
corriendo worker && WORKER=si
al_salir() {
  rm -f "$antes" "$despues" "$salida"
  [ "$WORKER" = no ] || dc start worker
}
trap al_salir EXIT
[ "$WORKER" = no ] || dc stop worker

huellas >"$antes"
echo "Huellas tomadas: $(grep -c '|' "$antes") tablas y $(grep -vc '|' "$antes" || true) archivos."

infra/scripts/backup.sh "$destino" | tee "$salida"
dump="$(sed -n 's/^Base de datos: \(.*\.dump\) .*/\1/p' "$salida")"
media="$(sed -n 's/^Archivos: \(.*\.tgz\) .*/\1/p' "$salida")"
[ -f "$dump" ] || { echo "No se encontró el volcado de la copia." >&2; exit 1; }

echo "Cambio controlado..."
# shellcheck disable=SC2016
dc exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tA -c "UPDATE configuracion SET telefono = '\''000000000'\''"' </dev/null >/dev/null
if [ "$LOCAL" = local ]; then
  # Un archivo público y otro privado (feature 020), si los hay: los dos tienen que volver. El que se
  # añade no estaba en la copia: no puede quedar.
  borrados="$(en_api sh -c '
    for carpeta in /data/media /data/media/privado; do
      [ -d "$carpeta" ] || continue
      archivo="$(find "$carpeta" -maxdepth 1 -type f | sort | head -1)"
      [ -z "$archivo" ] || { rm -f "$archivo" && echo "$carpeta"; }
    done
    echo prueba >/data/media/posterior-a-la-copia.txt' </dev/null | tr -d '\r' | tr '\n' ' ')"
  echo "Borrado un archivo en: ${borrados:-ninguna carpeta (no hay archivos)}"
fi
huellas >"$despues"
if cmp -s "$antes" "$despues"; then
  echo "El cambio controlado no ha modificado las huellas." >&2
  exit 1
fi

echo "RESTAURAR" | infra/scripts/restore.sh --conservar-cola "$dump" ${media:+"$media"}

huellas >"$despues"
if diff -u "$antes" "$despues"; then
  echo "OK: la restauración deja las $(grep -c '|' "$antes") tablas y los $(grep -vc '|' "$antes" || true) archivos idénticos a la copia."
else
  echo "FALLO: la restauración no coincide con la copia (ver diferencias arriba)." >&2
  exit 1
fi
