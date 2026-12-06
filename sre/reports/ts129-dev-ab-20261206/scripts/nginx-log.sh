#!/usr/bin/env bash
# usage: nginx-log.sh off|restore   -- edits the LIVE ConfigMap on dev (original saved in _orig/cm-nginx.json)
. "$(dirname "$0")/env.sh"
CM=edge-gateway-nginx-d5tdd6dmgg
if [ "$1" = off ]; then
  kubectl -n $NS get cm $CM -o json | python3 -c 'import json,sys;c=json.load(sys.stdin);c["data"]["nginx.conf"]=c["data"]["nginx.conf"].replace("access_log /dev/stdout json;","access_log off;");print(json.dumps({"data":c["data"]}))' > $OUT/_nginx-patch.json 2>/dev/null || exit 1
else
  python3 -c 'import json;c=json.load(open("'$OUT'/_orig/cm-nginx.json"));print(json.dumps({"data":c["data"]}))' > $OUT/_nginx-patch.json
fi
kubectl -n $NS patch cm $CM --type merge --patch-file $OUT/_nginx-patch.json
kubectl -n $NS get cm $CM -o jsonpath='{.data.nginx\.conf}' | grep -n "^    access_log"
