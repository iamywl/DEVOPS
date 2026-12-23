#!/bin/bash
# cpu.sh <outdir> <stopfile>: host + per-VM CPU every 5 s until the stop file appears
cd /Users/ywlee/sideproejct/DEVOPS; . infra/cluster/scripts/lib.sh; set +eu; O=$1; X=$2
(iostat -w 5 -n 0 | while read -r l; do echo "$(date +%s) $l"; [ -e $X ] && break; done > $O/host.txt) &
(while [ ! -e $X ]; do echo "## $(date +%s)"; ps -A -o %cpu=,comm= | awk '/Virtualization.VirtualMachine|com.apple.Virtua/{v+=$1;next}{o+=$1} END{printf "vm=%.0f other=%.0f\n",v,o}'; sleep 5; done > $O/ps.txt) &
for n in prod-cp prod-w1 prod-w2 prod-w3 dev-cp dev-w1 platform-cp platform-w1 platform-w2; do ip=$(recorded_ip $n)
 (while [ ! -e $X ]; do echo "$(date +%s) $(ssh_node $ip 'head -1 /proc/stat; cat /proc/loadavg' </dev/null 2>/dev/null | tr '\n' ' ')"; sleep 5; done > $O/vm-$n.txt) & done; wait
