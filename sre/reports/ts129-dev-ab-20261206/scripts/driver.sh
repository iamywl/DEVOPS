#!/usr/bin/env bash
. "$(dirname "$0")/env.sh"; H="$(cd "$(dirname "$0")" && pwd)"
RPS=500
$H/fresh.sh;                                     $H/run-variant.sh V0b $RPS >/dev/null 2>&1
$H/set-variant.sh V1 >/dev/null 2>&1; $H/fresh.sh; $H/run-variant.sh V1 $RPS >/dev/null 2>&1
$H/set-variant.sh V2 >/dev/null 2>&1; $H/fresh.sh; $H/run-variant.sh V2 $RPS >/dev/null 2>&1
$H/set-variant.sh V3 >/dev/null 2>&1; $H/fresh.sh; $H/run-variant.sh V3 $RPS >/dev/null 2>&1
$H/set-variant.sh V6 >/dev/null 2>&1; $H/fresh.sh; $H/run-variant.sh V6 $RPS >/dev/null 2>&1
$H/set-variant.sh V0 >/dev/null 2>&1; $H/fresh.sh; $H/run-variant.sh V0c $RPS >/dev/null 2>&1
$H/nginx-log.sh off > $OUT/V5-nginx-conf-check.txt 2>&1; $H/fresh.sh; $H/run-variant.sh V5 $RPS >/dev/null 2>&1
$H/nginx-log.sh restore > $OUT/V5-nginx-conf-restored.txt 2>&1
echo DONE > $OUT/driver.done
