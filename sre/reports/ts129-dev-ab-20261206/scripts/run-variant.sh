#!/usr/bin/env bash
# usage: run-variant.sh <dirname> <rps>   -- variant must already be applied and pods Ready.
# Flow: 7 generator pods (flat rate), 60 s warm-up, then snapshot A, 120 s window, snapshot B.
. "$(dirname "$0")/env.sh"
HERE="$(cd "$(dirname "$0")" && pwd)"
NAME=$1; RPS=$2; D=$OUT/$NAME; mkdir -p $D
PODS=${PODS:-7}
kubectl -n $NS get pods -o wide > $D/pods-before.txt
M=$(date +%s)
( cd $REPO && CONFIRM_LOAD=yes sre/scripts/loadgen.sh run --cluster dev --test 01 --pods $PODS --div PEAK_RPS=$RPS --div START_RPS=$RPS \
   --set WARM_S=60 --set RAMP_S=1 --set HOLD_S=120 --set DOWN_S=1 --set DETAIL_PCT=0 --no-collect --lead 40 ) > $D/loadgen-stdout.txt 2>&1 &
for i in $(seq 1 90); do
  J=$(ls -dt $REPO/sre/reports/raw/*-loadgen-01 2>/dev/null | head -1)
  if [ -n "$J" ] && [ -f $J/job.yaml ] && [ $(stat -f %m $J/job.yaml) -ge $M ]; then break; fi; sleep 1
done
SA=$(grep 'name: START_AT' $J/job.yaml | grep -o '"[0-9]*"' | tr -d '"')
echo "rawdir=$J start_at=$SA rps=$RPS pods=$PODS" > $D/run-info.txt
sleep_until() { now=$(date +%s); [ "$1" -gt "$now" ] && sleep $(( $1 - now )); return 0; }
sleep_until $((SA+60));  $HERE/snap.sh $D/before
sleep_until $((SA+120)); kubectl -n $NS top pods --containers > $D/top-mid.txt 2>&1; kubectl top nodes >> $D/top-mid.txt 2>&1
sleep_until $((SA+60+120-1)); $HERE/snap.sh $D/after
wait
cp -r $J $D/loadgen-raw
python3 $HERE/analyze.py $D > $D/result-line.txt
cat $D/result-line.txt
kubectl -n $NS get pods -o wide > $D/pods-after.txt
kubectl -n $NS get pods -o json | jq -r '.items[]|select(.metadata.name|test("edge-gateway|catalog"))|.metadata.name+" restarts="+([.status.containerStatuses[].restartCount]|add|tostring)+" "+([.status.containerStatuses[]|.name+":"+(.lastState.terminated.reason//"-")]|join(","))' > $D/restarts.txt
$REPO/sre/scripts/loadgen.sh clean --cluster dev >/dev/null 2>&1
