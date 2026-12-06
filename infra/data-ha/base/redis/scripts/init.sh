#!/bin/sh
# initContainer: render /conf/redis.conf and /conf/sentinel.conf (both rewritten at runtime by
# CONFIG REWRITE / sentinel, hence a writable in-memory emptyDir, regenerated on every pod start).
set -eu
# shellcheck source=lib.sh
. /scripts/lib.sh

MASTER_HOST=$(discover_master)
log "pod=$POD_NAME self=$SELF_FQDN master=$MASTER_HOST"

cat > /conf/redis.conf <<EOF
port 6379
bind * -::*
protected-mode no
dir /data
appendonly yes
appendfsync everysec
auto-aof-rewrite-percentage 100
auto-aof-rewrite-min-size 64mb
save ""
maxmemory ${REDIS_MAXMEMORY}
maxmemory-policy noeviction
tcp-keepalive 60
requirepass "${REDIS_PASSWORD}"
masterauth "${REDIS_PASSWORD}"
replica-announce-ip ${SELF_FQDN}
replica-serve-stale-data yes
replica-read-only yes
min-replicas-to-write ${REDIS_MIN_REPLICAS_TO_WRITE:-0}
min-replicas-max-lag ${REDIS_MIN_REPLICAS_MAX_LAG:-10}
EOF

cat > /conf/sentinel.conf <<EOF
port 26379
bind * -::*
protected-mode no
dir /conf
sentinel resolve-hostnames yes
sentinel announce-hostnames yes
sentinel announce-ip ${SELF_FQDN}
sentinel monitor ${MASTER_NAME} ${MASTER_HOST} 6379 2
sentinel auth-pass ${MASTER_NAME} ${REDIS_PASSWORD}
sentinel down-after-milliseconds ${MASTER_NAME} 5000
sentinel failover-timeout ${MASTER_NAME} 30000
sentinel parallel-syncs ${MASTER_NAME} 1
EOF
chmod 0600 /conf/redis.conf /conf/sentinel.conf
log "config rendered"
