#!/usr/bin/env bash
# E2 재측정 4회: 300ms x2, 450ms, 700ms (주입 시점 canary-ready). 한 회가 끝나야 다음 회를 시작.
cd "$(dirname "$0")/../.." || exit 1
R=reports/e2-canary-delay-v2
export CONFIRM_CHAOS=yes
scripts/measure-mttr.sh canary-delay-300 --cluster prod --out $R/run1-300ms --timeout-s 180 --inject-when canary-ready > $R/run1.log 2>&1
scripts/measure-mttr.sh canary-delay-300 --cluster prod --out $R/run2-300ms --timeout-s 180 --inject-when canary-ready > $R/run2.log 2>&1
DELAY_MS=450 scripts/measure-mttr.sh canary-delay --cluster prod --out $R/run3-450ms --timeout-s 180 --inject-when canary-ready > $R/run3.log 2>&1
DELAY_MS=700 scripts/measure-mttr.sh canary-delay --cluster prod --out $R/run4-700ms --timeout-s 180 --inject-when canary-ready > $R/run4.log 2>&1
echo ALLDONE > $R/run-all.done
