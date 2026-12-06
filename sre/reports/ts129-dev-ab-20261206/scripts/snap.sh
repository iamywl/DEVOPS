#!/usr/bin/env bash
# usage: snap.sh <dir>   -- cpu.stat of 3 containers + actuator prometheus of both apps; epoch recorded
. "$(dirname "$0")/env.sh"
D=$1; mkdir -p $D
GP=$(kubectl -n $NS get pod -l app.kubernetes.io/name=$GW -o jsonpath='{.items[0].metadata.name}')
CP=$(kubectl -n $NS get pod -l app.kubernetes.io/name=$CAT -o jsonpath='{.items[0].metadata.name}')
echo "$GP $CP" > $D/pods.txt
t0=$(python3 -c 'import time;print(time.time())')
kubectl -n $NS exec $GP -c $GW -- cat /sys/fs/cgroup/cpu.stat > $D/cpu-gateway-jvm.txt &
kubectl -n $NS exec $GP -c nginx -- cat /sys/fs/cgroup/cpu.stat > $D/cpu-nginx.txt &
kubectl -n $NS exec $CP -c $CAT -- cat /sys/fs/cgroup/cpu.stat > $D/cpu-catalog.txt &
kubectl get --raw /api/v1/namespaces/$NS/pods/$GP:9090/proxy/actuator/prometheus | grep -E '^(http_server_requests_seconds_(count|bucket|sum)|process_cpu|jvm_gc_pause_seconds_(count|sum))' > $D/metrics-gateway.txt &
kubectl get --raw /api/v1/namespaces/$NS/pods/$CP:8081/proxy/actuator/prometheus | grep -E '^(http_server_requests_seconds_(count|bucket|sum)|process_cpu|jvm_gc_pause_seconds_(count|sum))' > $D/metrics-catalog.txt &
wait
t1=$(python3 -c 'import time;print(time.time())')
echo "$t0 $t1" > $D/epoch.txt
