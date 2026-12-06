#!/bin/sh
# k6 Job 파드 진입점 (ConfigMap k6-scripts 의 entry.sh). 이미지(grafana/k6:1.5.0, alpine)의 /bin/sh 로 실행된다.
# 모든 파드가 같은 시각(START_AT, 호스트가 정한 epoch 초)에 k6 를 시작하도록 기다린다. 파드 시계 오차는 LOADGEN_START 줄에 남겨 사후에 확인한다.
set -eu
IDX="${JOB_COMPLETION_INDEX:-0}"
now=$(date +%s)
if [ "${START_AT:-0}" -gt "$now" ]; then sleep $((START_AT - now)); fi
echo "LOADGEN_START idx=$IDX pod=${POD_NAME:-?} ip=${POD_IP:-?} node=${NODE_NAME:-?} start_at=${START_AT:-0} actual_epoch=$(date +%s) k6_script=$K6_SCRIPT"
export RUN_ID="${RUN_BASE}-${IDX}"      # 티켓 userId·멱등키가 파드마다 겹치지 않게
export HOME=/tmp
export SUMMARY_PATH=/tmp/summary.json
export SUMMARY_STDOUT=1                  # lib/summary.js 가 K6SUMMARY_JSON 한 줄을 stdout 에 출력 -> 호스트가 kubectl logs 로 수거
cd /scripts
set +e
k6 run --no-usage-report --quiet --no-color "$K6_SCRIPT"
rc=$?
echo "LOADGEN_END idx=$IDX pod=${POD_NAME:-?} k6_exit=$rc end_epoch=$(date +%s)"
# k6 의 99(threshold 위반)는 "측정 결과"이지 파드 실패가 아니다 -> Job 은 성공으로 끝내 로그를 수거하게 한다. 그 외 비정상 종료만 실패.
if [ "$rc" = 0 ] || [ "$rc" = 99 ]; then exit 0; fi
exit "$rc"
