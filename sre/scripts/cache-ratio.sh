#!/usr/bin/env bash
# 캐시 적중률 = 서비스 메트릭 catalog_cache_total{result=hit|miss} 의 시험 전/후 차이 (k6 는 캐시 상태를 모른다).
#   cache-ratio.sh snap FILE            현재 파드 합계를 FILE 에 저장 (hit=.. miss=..)
#   cache-ratio.sh diff BEFORE AFTER    구간 hit/miss/적중률 출력
# 주의: 파드가 시험 중 재시작/교체되면(HPA 확장 포함) 카운터가 리셋/신규라 합계 차이가 어긋날 수 있다 -> 파드 목록이 같은지도 함께 기록한다.
# shellcheck source=lib.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need kubectl awk
case "${1:-}" in
  snap)
    f="${2:?FILE}"
    { echo "hit=$(metric_sum catalog-search-service '^catalog_cache_total\{.*result="hit"')"
      echo "miss=$(metric_sum catalog-search-service '^catalog_cache_total\{.*result="miss"')"
      echo "pods=$(app_pods catalog-search-service | tr ' ' ',')"
      echo "ts_ms=$(now_ms)"; } > "$f"; cat "$f" ;;
  diff)
    b="${2:?BEFORE}"; a="${3:?AFTER}"
    g() { grep "^$2=" "$1" | cut -d= -f2; }
    dh=$(( $(g "$a" hit) - $(g "$b" hit) )); dm=$(( $(g "$a" miss) - $(g "$b" miss) ))
    echo "hit_delta=$dh miss_delta=$dm"
    awk -v h="$dh" -v m="$dm" 'BEGIN{ if (h+m>0) printf "cache_hit_ratio=%.4f\n", h/(h+m); else print "cache_hit_ratio=n/a" }'
    [ "$(g "$b" pods)" = "$(g "$a" pods)" ] || echo "WARN: 파드 구성이 시험 전/후 다르다(카운터 비교 신뢰도 낮음): $(g "$b" pods) -> $(g "$a" pods)" ;;
  *) echo "usage: $0 snap FILE | diff BEFORE AFTER" >&2; exit 2 ;;
esac
