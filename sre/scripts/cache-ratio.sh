#!/usr/bin/env bash
# 캐시 적중률 = 서비스 메트릭 catalog_cache_total{result=hit|miss} 의 시험 전/후 차이 (k6 는 캐시 상태를 모른다).
#   cache-ratio.sh snap FILE            현재 파드 합계를 FILE 에 저장 (hit=.. miss=..)
#   cache-ratio.sh diff BEFORE AFTER    구간 hit/miss/적중률 출력
# 의미(0.2.7~, in-process L1): result="hit" 은 여전히 "DB 를 건드리지 않고 서빙"(L1 또는 Redis) 이다 -> 적중률 정의는 불변.
#   L1 이 처리한 몫은 별도 카운터 catalog_cache_l1_total{result="hit"} (catalog_cache_total 에 포함되지 않는다 = 이중 집계 없음) -> l1=.. 로 함께 기록.
#   L1 이 켜지면 Redis 왕복이 사라지므로 "hit 중 l1 비중"이 높을수록 Redis/CPU 부하가 줄어든 것이다. 구버전 스냅샷(l1= 없음)과도 diff 가능.
# 주의: 파드가 시험 중 재시작/교체되면(HPA 확장 포함) 카운터가 리셋/신규라 합계 차이가 어긋날 수 있다 -> 파드 목록이 같은지도 함께 기록한다.
# shellcheck source=lib.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need kubectl awk
case "${1:-}" in
  snap)
    f="${2:?FILE}"
    { echo "hit=$(metric_sum catalog-search-service '^catalog_cache_total\{.*result="hit"')"
      echo "miss=$(metric_sum catalog-search-service '^catalog_cache_total\{.*result="miss"')"
      echo "l1=$(metric_sum catalog-search-service '^catalog_cache_l1_total\{.*result="hit"')"
      echo "pods=$(app_pods catalog-search-service | tr ' ' ',')"
      echo "ts_ms=$(now_ms)"; } > "$f"; cat "$f" ;;
  diff)
    b="${2:?BEFORE}"; a="${3:?AFTER}"
    g() { grep "^$2=" "$1" | cut -d= -f2; }
    gl() { v=$(g "$1" "$2"); echo "${v:-0}"; }
    dh=$(( $(g "$a" hit) - $(g "$b" hit) )); dm=$(( $(g "$a" miss) - $(g "$b" miss) ))
    echo "hit_delta=$dh miss_delta=$dm l1_delta=$(( $(gl "$a" l1) - $(gl "$b" l1) )) (l1 is a subset of hit)"
    awk -v h="$dh" -v m="$dm" 'BEGIN{ if (h+m>0) printf "cache_hit_ratio=%.4f\n", h/(h+m); else print "cache_hit_ratio=n/a" }'
    [ "$(g "$b" pods)" = "$(g "$a" pods)" ] || echo "WARN: 파드 구성이 시험 전/후 다르다(카운터 비교 신뢰도 낮음): $(g "$b" pods) -> $(g "$a" pods)" ;;
  *) echo "usage: $0 snap FILE | diff BEFORE AFTER" >&2; exit 2 ;;
esac
