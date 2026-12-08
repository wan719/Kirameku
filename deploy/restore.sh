#!/usr/bin/env bash
set -euo pipefail
umask 077

if [[ $# != 2 || -z ${PGSERVICE:-} ]]; then
  echo 'Usage: PGSERVICE=candidate bash deploy/restore.sh BACKUP_DIRECTORY kirameku_restore_NAME' >&2
  exit 2
fi

directory=$(realpath -- "$1")
database=$2
[[ $database =~ ^kirameku_restore_[a-z0-9_]{1,46}$ ]] || { echo 'Use a new kirameku_restore_ database name.' >&2; exit 2; }
(
  cd -- "$directory"
  for file in database.dump restore.list; do
    expected=$(awk -v filename="$file" '$2 == filename {print $1}' SHA256SUMS)
    [[ $expected =~ ^[0-9a-f]{64}$ ]] || exit 2
    printf '%s  %s\n' "$expected" "$file" | sha256sum -c --status
  done
)
pg_restore --list "$directory/database.dump" >/dev/null
createdb --no-password --template=template0 -- "$database"
pg_restore --no-password --exit-on-error --single-transaction --no-owner --no-privileges \
  --dbname="$database" "$directory/database.dump"
printf 'Restored %s\n' "$database"
