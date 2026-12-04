#!/bin/sh
set -eu
REDISCLI_AUTH="$REDIS_PASSWORD" redis-cli -p 6379 ping | grep -q '^PONG$'
