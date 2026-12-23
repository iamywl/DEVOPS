#!/usr/bin/env bash
# PrometheusRule(CRD) 의 spec 을 순수 룰 파일로 풀어 promtool 로 문법을 검사하고, tests/ 의 합성 입력으로 울려야 할 때 울리는지 시험한다.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
for f in slo.yaml alerts.yaml platform-stack-alerts.yaml incident-gap-alerts.yaml; do
  python3 -c "import yaml,sys; print(yaml.safe_dump(yaml.safe_load(open('$f'))['spec']))" > "$T/$f"
  promtool check rules "$T/$f"
done
cp tests/*.yaml "$T/"
promtool test rules "$T"/*_test.yaml
