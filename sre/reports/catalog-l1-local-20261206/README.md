# catalog-search-service L1 캐시 — 로컬 전/후 측정 (2026-12-06)

## 결론

- **캐시 히트 요청당 CPU 가 약 0.30 ms → 0.12 ms (-60%)** 로 줄었다 (list 엔드포인트, 컨테이너 `--cpus 1`, OTel+Scouter 에이전트 부착, 100 이벤트 · 응답 15,467 B).
- 같은 1 코어에서 **p95 < 50 ms 를 지키는 최대 RPS 가 ≈2,500 → ≈6,000** (측정한 격자 기준: 전 버전 2,500 통과 / 3,000 실패, 후 버전 6,000 통과 / 8,000 실패). 전 버전은 약 3.3k RPS 에서 CPU 1 코어(100%)에 닿아 더 못 받고 큐가 쌓인다(p95 1.3~1.5 s, 달성 RPS 3.3k 에 고정). 후 버전은 8,000 RPS 에서야 1 코어에 닿는다.
- 응답 본문은 **바이트 단위로 동일**(list·detail·404, `cmp` 로 확인). 오류 0%, 단계 중 `redis_error`/`fallback` 카운터 증가 0.
- **프로덕션 수치로 환산하지 말 것**: 로컬 전 버전 히트 1요청당 CPU 는 0.30 ms 인데 프로덕션 관측은 약 1 ms 였다. 로컬에는 게이트웨이·TLS·Cilium·이웃 부하·에이전트 OTLP/Scouter 전송이 없고 리스트도 더 작다(아래 한계). "-60%"는 이 하네스 안에서의 상대 효과다.
- 단건(detail, 539 B) 은 개선이 없다(1,000 RPS 에서 CPU 0.27 → 0.22 코어, p95 1.0 → 0.9 ms, run 간 편차 안쪽). 이득은 페이로드가 큰 list 에서 나온다.

```mermaid
xychart-beta
    title "list, javaagents on, 1 CPU: p95 latency (ms, log-ish cap 2000) vs offered RPS"
    x-axis ["2000", "2500", "3000", "3500", "4000", "6000", "8000"]
    y-axis "p95 ms" 0 --> 2000
    line "before" [1.9, 1.8, 239, 1323, 1339, 1497, 1504]
    line "after" [0.9, 1.0, 1.0, 1.2, 1.3, 21, 78]
```

```mermaid
xychart-beta
    title "list, javaagents on: container CPU (cores of 1.0) vs offered RPS"
    x-axis ["2000", "2500", "3000", "3500", "4000", "6000", "8000"]
    y-axis "cores" 0 --> 1
    line "before" [0.60, 0.77, 0.96, 1.00, 1.00, 1.00, 1.00]
    line "after" [0.24, 0.29, 0.36, 0.43, 0.49, 0.74, 0.98]
```

## 변경 (요약)

`CacheAside` 앞단에 경계가 있는 in-process L1(`L1Cache`: 직렬화된 JSON `byte[]` + 부정 플래그, TTL 1 s ±20%, 항목 2048 / 32 MiB) · 컨트롤러가 `ResponseEntity<byte[]>`(`application/json`) 반환 · Redis 히트 시 엔벨로프를 한 번 스트리밍 파싱해 `v` 를 raw 로 슬라이스(트리/databind 없음) · Micrometer 카운터를 생성자에서 미리 등록(요청마다 레지스트리 조회 제거). XFetch/뮤텍스/부정 캐시/폴백 세마포어 의미는 그대로. 세부는 `services/catalog-search-service/README.md` 의 "L1 (in-process) 캐시".

메트릭 의미: `catalog_cache_total{result="hit"}` 는 L1 이든 Redis 든 "DB 를 건드리지 않고 서빙"을 계속 뜻한다(대시보드 · `infra/k8s/scripts/smoke.sh` · `sre/scripts/cache-ratio.sh` 불변). L1 몫은 별도 `catalog_cache_l1_total{result="hit"}` (hit 의 부분집합, 이중 집계 없음). 스테일니스: Redis TTL 60 s 위에 **최대 L1 TTL(1 s, 지터 포함 ≤1.2 s)** 추가.

## 측정 방법

| 항목 | 값 |
|---|---|
| 대상 | 컨테이너 `docker run --cpus 1 --memory 1g --read-only`, non-root(10001), 이미지 = 레포 `Dockerfile` 그대로 빌드. before = HEAD `bd79c25` 워크트리, after = 작업 트리. 로컬 태그 `local-before` / `local-after` (푸시 안 함) |
| 설정 | 프로덕션과 동일: `-XX:MaxRAMPercentage=75 -XX:+UseG1GC`, `DB_READ_POOL_MAX=6`, `DB_WRITE_POOL_MAX=2` |
| 에이전트 | **on**: OTel 2.34.0 + Scouter 2.21.3 (프로덕션 `apm-agents` 컴포넌트와 같은 옵션). OTel 은 `OTEL_TRACES_EXPORTER=none`(수집기가 없어 스팬 생성·계측 비용만 포함, **내보내기 비용 제외**), Scouter 는 `127.0.0.1:6100` UDP(서버 없음). **off**: 에이전트 없음 |
| 데이터 | Postgres 17.12 + Redis 7.4.12 컨테이너, **이벤트 100건**(시드 3 + 생성 97), 섹션 298, 상품 100. list 응답 15,467 B, detail 539 B |
| 부하 | macOS 호스트 k6 v2.4.0 (Apple M4 Max, Docker VM 16 CPU), `constant-arrival-rate` 단계당 30 s (+10 s 워밍업 `phase=warm`, 결과는 `phase=step` 만 집계). 전 단계 앞에 JIT 워밍업 40 s@500 + 15 s detail |
| 지표 | k6 `phase:step` p95/p99/오류율, 달성 RPS = 요청 수/30 s, CPU = cgroup `cpu.stat usage_usec` 델타/벽시계(≈24 s 구간) + `docker stats` 평균, ms/req = 코어/RPS |

## 결과 (javaagents on, list 엔드포인트; run1 + run2 병합)

원본: `results-raw.md` · `results-raw.csv` (run1: 500/1k/2k/4k + detail) · `results-raw-run2.md` · `results-raw-run2.csv` (run2: 2k~8k 세분 + detail). 단계별 k6 요약 `raw*/<version>-agents-on/<step>.k6.txt|json`, CPU `*.cgroup-cpu.txt`, `*.docker-stats.txt`, 캐시 카운터 `*.cache-before|after.txt`.

| 오퍼드 RPS | 버전 | 달성 RPS | p95 ms | p99 ms | 오류 % | CPU 코어 (cgroup) | docker stats CPU % | CPU ms/req | 출처 |
|--:|---|--:|--:|--:|--:|--:|--:|--:|---|
| 500 | before | 500 | 2.37 | 7.87 | 0 | 0.37 | 38 | 0.73 | run1 |
| 500 | after | 500 | 2.31 | 3.53 | 0 | 0.21 | 22 | 0.43 | run1 |
| 1,000 | before | 1,000 | 1.73 | 4.64 | 0 | 0.39 | 40 | 0.39 | run1 |
| 1,000 | after | 1,000 | 1.35 | 3.62 | 0 | 0.25 | 25 | 0.25 | run1 |
| 2,000 | before | 2,000 | 1.49 / 1.92 | 7.07 / 23.70 | 0 | 0.59 / 0.60 | 59 / 61 | 0.29 / 0.30 | run1 / run2 |
| 2,000 | after | 2,000 | 0.99 / 0.91 | 1.92 / 2.67 | 0 | 0.22 / 0.24 | 22 / 24 | 0.11 / 0.12 | run1 / run2 |
| 2,500 | before | 2,500 | 1.83 | 22.03 | 0 | 0.77 | 79 | 0.31 | run2 |
| 2,500 | after | 2,500 | 1.00 | 3.82 | 0 | 0.29 | 29 | 0.12 | run2 |
| 3,000 | before | 3,000 | **238.76** | 375.10 | 0 | 0.96 | 99 | 0.32 | run2 |
| 3,000 | after | 3,000 | 0.97 | 3.35 | 0 | 0.36 | 37 | 0.12 | run2 |
| 3,500 | before | **3,302** | 1,322.93 | 1,824.77 | 0 | 1.00 | 102 | 0.30 | run2 |
| 3,500 | after | 3,500 | 1.23 | 4.56 | 0 | 0.43 | 44 | 0.12 | run2 |
| 4,000 | before | **3,051 / 3,393** | 1,894.60 / 1,338.57 | 2,796.76 / 1,880.10 | 0 | 1.00 | 103 | 0.33 / 0.29 | run1 / run2 |
| 4,000 | after | 4,000 | 1.25 / 1.28 | 7.30 / 7.72 | 0 | 0.49 | 51 | 0.12 | run1 / run2 |
| 6,000 | before | **3,264** | 1,497.41 | 2,070.56 | 0 | 1.00 | 102 | 0.31 | run2 |
| 6,000 | after | 6,000 | **21.12** | 72.55 | 0 | 0.74 | 78 | 0.12 | run2 |
| 8,000 | before | **3,266** | 1,503.87 | 2,280.76 | 0 | 1.00 | 102 | 0.31 | run2 |
| 8,000 | after | 8,000 | 78.12 | 101.17 | 0 | 0.98 | 105 | 0.12 | run2 |
| detail 1,000 | before | 1,000 | 0.97 / 1.03 | 2.98 / 2.53 | 0 | 0.23 / 0.27 | 23 / 27 | 0.23 / 0.27 | run1 / run2 |
| detail 1,000 | after | 1,000 | 1.48 / 0.94 | 3.94 / 3.11 | 0 | 0.29 / 0.22 | 29 / 23 | 0.29 / 0.22 | run1 / run2 |

- "달성 RPS" 가 오퍼드보다 작으면 서버가 못 따라가 k6 가 VU 를 늘렸지만 도착률을 못 채운 것이다(`dropped_iterations` 는 maxVUs 4000 안에서 0 이라 큐잉이 지연시간으로 나타남). 오류율은 모든 단계에서 0 %(타임아웃/5xx 없음; 느릴 뿐).
- **p95 < 50 ms 최대 RPS (격자 기준)**: before ≈ **2,500** (3,000 에서 239 ms) / after ≈ **6,000** (21 ms; 8,000 에서 78 ms). 격자 사이 값(예: 전 2,500~3,000, 후 6,000~8,000)은 측정하지 않았다.
- L1 비중(run2 after): list 단계의 hit 중 99~100%, detail(100 키, TTL 1 s) 90%. run1 의 "L1 share 0%" 는 run1 하네스가 L1 카운터를 스크랩하지 않았기 때문이다(코드 동작이 아니라 측정 스크립트 누락, run2 에서 수정).
- 에이전트 off(run1 만, 500~4,000): `results-raw.md` 하단. before 는 500/1k 통과, 2,000 에서 p95 83 ms(에이전트 on 에서는 1.5~1.9 ms 였음 -> 단일 실행 잡음으로 보이나 원인은 미조사), 4,000 에서 3,896 RPS·p95 890 ms; after 는 4,000 까지 p95 ≤ 2.4 ms, CPU 0.34 코어(0.09 ms/req). 에이전트 off 의 세분 격자(2.5k/3k/…)와 8k 는 측정하지 않았다.

## 한계 (읽을 때 반드시)

1. **로컬 Docker, 단일 호스트, 단일 실행(run1 + 일부 단계 run2 반복)**. 반복 간 편차: 전 버전 4,000 단계 달성 RPS 3,051 vs 3,393, p99 7 → 24 ms(2,000 단계). 개선 폭은 편차보다 크지만 신뢰구간은 없다. 부하 생성기·Postgres·Redis·대상 컨테이너가 같은 Mac 의 Docker VM 을 공유하며 8,000 RPS 에서 k6 자체가 병목이었는지는 분리 측정하지 않았다(대상 CPU 는 0.98 코어에 닿아 대상 포화로 보임).
2. **에이전트**: OTel 내보내기(OTLP gRPC 배치)와 Scouter 서버 전송 비용은 없다. 프로덕션은 요청당 0.3 ms 가 아니라 약 1 ms 를 썼으므로, 에이전트 내보내기·게이트웨이/TLS·Cilium·이웃 파드 CPU 경합·노드 CPU 경합 등 로컬에 없는 비용이 있다. L1 이 줄이는 몫(Redis 왕복·파싱·재직렬화)이 프로덕션 1 ms 중 얼마인지는 **측정하지 않았다** — 배포 후 같은 2,000 RPS 시험(`sre/k6/01-read-spike.js`)으로만 알 수 있다.
3. **데이터**: 이벤트 100건 → list 15 KB. 프로덕션은 부하 시험마다 이벤트가 늘어 더 크다(미측정이지만 이 방식은 payload 가 클수록 이득이 커진다). 반대로 L1 은 파드당 메모리를 쓴다(list 1건 × 본문 크기; `catalog_cache_l1_bytes` 로 확인, 최대 32 MiB).
4. **캐시 상태**: 전 단계가 L1/Redis 모두 따뜻한 정상 상태(히트율 ≈ 1.0)다. 콜드 스타트 · 만료 직후 · Redis 장애 · 부정 항목 폭주는 부하 측정하지 않았다(정합성은 `CacheStampedeIT` 가 검증).
5. before 의 첫 하네스 시험(버려진 smoke)에서 JVM 콜드 상태 첫 1 s 에 Redis 읽기 타임아웃(`QueryTimeoutException`)이 관찰됐다 — 워밍업 없이 곧바로 부하를 줄 때의 현상이며 본 측정은 워밍업 뒤 단계 구간의 `redis_error`/`fallback` 증가가 0 임을 확인했다.
6. 응답 헤더: after 는 `Content-Length` 를 보내고 before 는 `Transfer-Encoding: chunked` 였다(본문·`Content-Type: application/json` 동일). JSON 숫자 표기: before 의 Redis 히트 경로는 `220000.0`, 미스 경로는 `220000.00` 이었고(`evidence-before-number-format.txt`), after 는 항상 `220000.00`(수치 동일).

## 재현

```bash
# 이미지: before 는 `git worktree add --detach <dir> <커밋>` 으로 만든 서비스 디렉터리에서, after 는 현재 트리에서
cd services && docker build -f catalog-search-service/Dockerfile -t ticketing/catalog-search-service:local-after .
# 의존 컨테이너(l1bench 네트워크): postgres:17.12-alpine(+ catalog 역할/DB), redis:7.4.12-alpine --requirepass benchpw, 시드 이벤트 100건
RAWDIR=raw-run2 STEPS="list:2000 list:2500 list:3000 list:3500 list:4000 list:6000 list:8000 detail:1000" ./run-bench.sh after on
python3 analyze.py raw-run2
```

`bench.js`(k6), `run-bench.sh`(컨테이너 기동·단계 실행·CPU 샘플), `analyze.py`(표 생성), `run-all.log` · `run2.log`(진행 로그). 시드 SQL 은 위 표의 "데이터" 행과 같은 규칙(`evt-load-0001..0097`, 섹션 3개·상품 1개씩)이며 세션에서 직접 실행했고 스크립트 파일로는 저장하지 않았다.
