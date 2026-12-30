#!/bin/sh
set -eu
umask 077
while :; do
    target="/backups/career-$(date -u +%Y%m%dT%H%M%SZ).dump"
    pg_dump -Fc --no-owner --no-acl --file="$target.partial"
    pg_restore --list "$target.partial" >/dev/null
    mv "$target.partial" "$target"
    echo '{"event":"backup_completed"}'
    sleep 86400
done
