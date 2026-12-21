#!/usr/bin/env bash
set -euo pipefail
umask 077

if [[ $# != 2 || -z ${PGSERVICE:-} ]]; then
  echo 'Usage: PGSERVICE=source bash deploy/backup.sh DATABASE BACKUP_DIRECTORY' >&2
  exit 2
fi

database=$1
destination=$2
[[ $database =~ ^[a-z][a-z0-9_]{0,62}$ ]] || { echo 'Invalid database name.' >&2; exit 2; }
mkdir -p -- "$destination"
directory=$(mktemp -d -- "$destination/kirameku-$(date -u +%Y%m%dT%H%M%SZ)-XXXXXXXX")

pg_dump --no-password --format=custom --file="$directory/database.dump.partial" --dbname="$database"
pg_restore --list "$directory/database.dump.partial" > "$directory/restore.list"
mv -- "$directory/database.dump.partial" "$directory/database.dump"
(
  cd -- "$directory"
  sha256sum database.dump restore.list > SHA256SUMS
)
printf '%s\n' "$directory"
