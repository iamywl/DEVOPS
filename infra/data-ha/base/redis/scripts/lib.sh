# shellcheck shell=sh
# Shared helpers for redis / sentinel bootstrap (POSIX sh, runs in the official redis:7.4 image).
# Required env: REDIS_PASSWORD, POD_NAME, POD_NAMESPACE
MASTER_NAME="mymaster"
HEADLESS="redis-headless"
REPLICAS_TOTAL="3"
SELF_FQDN="${POD_NAME}.${HEADLESS}.${POD_NAMESPACE}.svc.cluster.local"
ORDINAL="${POD_NAME##*-}"

log() { echo "[$(date -u +%H:%M:%S)] $*"; }

peer_fqdn() { echo "redis-$1.${HEADLESS}.${POD_NAMESPACE}.svc.cluster.local"; }

# Echo the master host reported by the first answering peer sentinel (never ourselves).
# Return 1 when no sentinel answered with a master.
ask_sentinels() {
  i=0
  while [ "$i" -lt "$REPLICAS_TOTAL" ]; do
    if [ "$i" != "$ORDINAL" ]; then
      out=$(timeout 3 redis-cli -h "$(peer_fqdn "$i")" -p 26379 sentinel get-master-addr-by-name "$MASTER_NAME" || true)
      host=$(echo "$out" | head -n 1)
      if [ -n "$host" ]; then
        echo "$host"
        return 0
      fi
    fi
    i=$((i + 1))
  done
  return 1
}

# 0 when host answers PING and reports role:master
is_live_master() {
  role=$(REDISCLI_AUTH="$REDIS_PASSWORD" timeout 3 redis-cli -h "$1" -p 6379 role | head -n 1 || true)
  [ "$role" = "master" ]
}

# Decide who the master is. Echoes a FQDN.
#  1. a peer sentinel knows a master  -> follow it (wait until that node really is master;
#     never fall back to ordinal rules while sentinels disagree, to avoid split brain)
#  2. nobody answers (fresh install / full restart) -> ordinal 0 is master, others follow redis-0
discover_master() {
  attempt=0
  while [ "$attempt" -lt 20 ]; do
    if host=$(ask_sentinels); then
      if [ "$host" = "$SELF_FQDN" ]; then
        # Sentinels still believe we are master (we restarted faster than down-after). Stay master;
        # sentinel demotes us later if a failover already happened.
        echo "$host"
        return 0
      fi
      if is_live_master "$host"; then
        echo "$host"
        return 0
      fi
      log "sentinel says master=$host but it is not a live master yet (attempt $attempt)" >&2
      attempt=$((attempt + 1))
      sleep 3
      continue
    fi
    # no sentinel reachable
    if [ "$ORDINAL" = "0" ]; then
      echo "$SELF_FQDN"
    else
      peer_fqdn 0
    fi
    return 0
  done
  log "ERROR: sentinels report a master that never became live" >&2
  return 1
}
