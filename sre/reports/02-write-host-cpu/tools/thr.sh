#!/bin/bash
# thr.sh <outdir> <run dir glob wait> : 부하 시작 40초 뒤 30초 동안 prod 워커 3대의 스레드별 CPU
cd /Users/ywlee/sideproejct/DEVOPS; S=/private/tmp/claude-501/s/039387451561/scratchpad; . infra/cluster/scripts/lib.sh; set +eu; O=$1; mkdir -p $O
for n in prod-w1 prod-w2 prod-w3; do ssh_node $(recorded_ip $n) 'sudo python3 - 30' < $S/thr.py > $O/thr-$n.txt 2>$O/thr-$n.err & done; wait
kubectl --kubeconfig infra/cluster/kubeconfig/prod.yaml get pods -A -o json | jq -r '.items[]|[.metadata.uid,.metadata.namespace,.metadata.name]|@tsv' > $O/pods-uid.tsv
