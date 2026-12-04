#!/bin/sh
# Graceful failover: if this pod is the master, ask the local sentinel to promote a replica first.
set -eu
role=$(REDISCLI_AUTH="$REDIS_PASSWORD" redis-cli -p 6379 role | head -n 1 || true)
if [ "$role" = "master" ]; then
  echo "master is terminating -> requesting sentinel failover"
  redis-cli -p 26379 sentinel failover mymaster || echo "failover request failed (no healthy replica?)"
  n=0
  while [ "$n" -lt 15 ]; do
    role=$(REDISCLI_AUTH="$REDIS_PASSWORD" redis-cli -p 6379 role | head -n 1 || true)
    [ "$role" = "master" ] || break
    n=$((n + 1))
    sleep 1
  done
fi
