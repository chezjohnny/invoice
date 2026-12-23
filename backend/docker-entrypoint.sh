#!/bin/sh
# Apply migrations, then hand over to the server.
#
# Alembic runs on every start: the operation is idempotent, and it keeps the
# `git push` deployment self-contained — no manual step after pushing a commit
# that adds a migration.
set -e

# Not as root in production: as the owner of the data directory, which needs no
# setup on the host. The database may still belong to root, from the time the API
# ran as root: hand it over first. If root owns the directory itself, stay root.
if [ "$(id -u)" = 0 ] && [ -d /data ] && [ "$(stat -c %u /data)" != 0 ]; then
    owner=$(stat -c %u:%g /data)
    find /data -maxdepth 1 -type f -name '*.db*' -user root -exec chown "$owner" {} +
    exec setpriv --reuid "${owner%:*}" --regid "${owner#*:}" --clear-groups "$0" "$@"
fi

echo "==> Applying Alembic migrations"
alembic upgrade head

echo "==> Starting: $*"
exec "$@"
