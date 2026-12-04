#!/bin/sh
# redis container entrypoint. Re-evaluates the master on every (re)start so that a former master
# that comes back (container restart) joins as replica instead of accepting writes.
set -eu
# shellcheck source=lib.sh
. /scripts/lib.sh

MASTER_HOST=$(discover_master)
if [ "$MASTER_HOST" = "$SELF_FQDN" ]; then
  log "starting as master"
  exec redis-server /conf/redis.conf
fi
log "starting as replica of $MASTER_HOST"
exec redis-server /conf/redis.conf --replicaof "$MASTER_HOST" 6379
