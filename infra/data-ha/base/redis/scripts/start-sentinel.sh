#!/bin/sh
set -eu
exec redis-sentinel /conf/sentinel.conf
