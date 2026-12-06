#!/usr/bin/env bash
# 추가 2회: 카나리 Ready 후 3s / 8s 뒤 300ms 주입 (첫 측정과 주입이 겹치던 위상 편향 제거 시도)
cd "$(dirname "$0")/../.." || exit 1
R=reports/e2-canary-delay-v2; export CONFIRM_CHAOS=yes
scripts/measure-mttr.sh canary-delay-300 --cluster prod --out $R/run5-300ms-post3s --timeout-s 180 --post-ready-wait-s 3 > $R/run5.log 2>&1
scripts/measure-mttr.sh canary-delay-300 --cluster prod --out $R/run6-300ms-post8s --timeout-s 180 --post-ready-wait-s 8 > $R/run6.log 2>&1
echo done > $R/run-extra.done
