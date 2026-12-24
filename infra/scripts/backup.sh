#!/usr/bin/env bash
# Copia de seguridad: PostgreSQL (pg_dump, formato custom) y archivos subidos (volumen `media`: los
# públicos y, en su carpeta `privado/`, los tracks de las quedadas, feature 020)
# cuando ALMACENAMIENTO=local. Con S3/R2 la copia de objetos se gestiona en el bucket.
# Lleva datos personales: solo la puede leer quien la hace. Toma su nombre definitivo cuando se ha
# comprobado que se lee entera; si algo falla, termina con error y no queda nada a medias (025).
# Uso: infra/scripts/backup.sh [carpeta-destino]   (por defecto ./copias)
set -euo pipefail
cd "$(dirname "$0")/../.."
# shellcheck source=infra/scripts/comun.sh
. infra/scripts/comun.sh
umask 077
destino="${1:-copias}"
mkdir -p "$destino"
marca="$(date +%Y%m%d-%H%M%S)"
dump="$destino/trail-$marca.dump"
media="$destino/media-$marca.tgz"
trap 'rm -f "$dump.parcial" "$media.parcial"' EXIT

# shellcheck disable=SC2016  # las variables se expanden dentro del contenedor
dc exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --format=custom --no-owner' </dev/null >"$dump.parcial"
volcado_legible "$dump.parcial" || { echo "La copia de la base no se puede leer: no se guarda." >&2; exit 1; }

donde="$(almacenamiento)"
if [ "$donde" = local ]; then
  # Sin lo que una restauración pueda tener a medias (restore.sh).
  en_api tar czf - -C /data/media --exclude=./.restaurada --exclude=./.anterior --exclude=./.cambio . </dev/null >"$media.parcial"
  archivos_legibles "$media.parcial" || { echo "La copia de los archivos no se puede leer: no se guarda." >&2; exit 1; }
  mv "$media.parcial" "$media"
fi
mv "$dump.parcial" "$dump"
echo "Base de datos: $dump ($(wc -c <"$dump" | tr -d ' ') bytes)"
if [ "$donde" = local ]; then
  echo "Archivos: $media ($(tar tzf "$media" | grep -vc '/$' || true) archivos)"
else
  echo "Archivos: almacenamiento S3/R2 — copia gestionada en el bucket."
fi
