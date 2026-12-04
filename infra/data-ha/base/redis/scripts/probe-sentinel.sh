#!/bin/sh
set -eu
redis-cli -p 26379 ping | grep -q '^PONG$'
