#!/bin/bash
# usage: roll.sh <kubeconfig> <node-ip> <label>; restarts catalog on dev twice while probing at ~20 rps
K=$1; IP=$2; O=/private/tmp/claude-501/s/039387451561/scratchpad/cl/roll-$3.tsv; : > $O; F=$O.stop; rm -f $F
for w in 1 2 3 4; do ( while [ ! -e $F ]; do echo "$(date +%T) $(curl -ks -m 8 -o /dev/null -w '%{http_code} %{time_total}' https://$IP:30843/api/catalog/events)" >> $O; sleep 0.2; done ) & done
for r in 1 2; do kubectl --kubeconfig $K -n ticketing rollout restart deploy/catalog-search-service deploy/edge-gateway >/dev/null; kubectl --kubeconfig $K -n ticketing rollout status deploy/catalog-search-service --timeout=120s | tail -1; kubectl --kubeconfig $K -n ticketing rollout status deploy/edge-gateway --timeout=120s | tail -1; sleep 18; done
touch $F; wait; echo "$3: $(awk '{c[$2]++} END{for(k in c)printf "%s=%d ",k,c[k]}' $O)"; awk '$2!=200' $O | head -12
