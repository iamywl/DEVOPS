#!/usr/bin/env bash
# Usage: scripts/deploy.sh <platform|dev|staging|prod>
#   platform      : MinIO (namespace backup)
#   dev|staging|prod : operators -> secrets -> kustomize apply -> wait
# 실행 순서(prod 포함): deploy.sh platform  ->  deploy.sh dev|staging|prod  ->  verify.sh <cluster>
set -euo pipefail
# shellcheck source=_common.sh
. "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/_common.sh"

require_cluster "${1:-}"
need_cmd kubectl helm openssl

if [ "$CLUSTER" = "platform" ]; then
  echo "== [platform] namespace + secrets"
  kc apply -f "$DATA_HA_DIR/minio/namespace.yaml"
  "$DATA_HA_DIR/scripts/create-secrets.sh" platform
  echo "== [platform] MinIO"
  # Job 템플릿은 불변 -> 재적용 전에 삭제 (멱등)
  kc -n backup delete job minio-init --ignore-not-found
  kc apply -k "$DATA_HA_DIR/minio"
  kc -n backup rollout status statefulset/minio --timeout=300s
  kc -n backup wait --for=condition=Complete job/minio-init --timeout=300s
  echo "OK MinIO deployed (S3 API: http://192.168.64.200:9000)"
  exit 0
fi

echo "== [$CLUSTER] 1/4 operators"
"$DATA_HA_DIR/operators/install.sh" "$CLUSTER"

echo "== [$CLUSTER] 2/4 secrets"
"$DATA_HA_DIR/scripts/create-secrets.sh" "$CLUSTER"

echo "== [$CLUSTER] 3/4 kustomize apply overlays/$CLUSTER"
kc apply -k "$DATA_HA_DIR/overlays/$CLUSTER"

echo "== [$CLUSTER] 4/4 wait"
kc -n data wait --for=condition=Ready cluster.postgresql.cnpg.io/pg-main --timeout=900s
kc -n data rollout status statefulset/redis --timeout=600s
kc -n data wait --for=condition=Ready kafka/kafka-main --timeout=900s
kc -n data wait --for=condition=Ready kafkatopic --all --timeout=300s
echo "OK data layer deployed on $CLUSTER (next: scripts/verify.sh $CLUSTER)"
