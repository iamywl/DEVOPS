# TS-129 dev A/B — 요청당 CPU 의 출처 (dev, app 0.2.7, 2026-12-06)

## 결론

- **javaagent 둘을 모두 끄면 catalog 는 요청당 CPU 가 40.5% 줄고(0.370 → 0.220 ms), 게이트웨이 JVM 은 25.7% 줄었다(1.051 → 0.781 ms).** 잡음(기준선 2회 차이)은 catalog 0.002 ms, 게이트웨이 0.040 ms 이므로 둘 다 판정 기준(15% 이상, 잡음 초과)을 넘는다.
- **catalog 의 에이전트 비용은 대부분 Scouter 다.** OTel 만 남기면(V3) catalog 는 31.9% 감소(0.252 ms), 게이트웨이는 9.4% 감소(0.952 ms)라서 게이트웨이는 15% 미만이다.
- **샘플링 5%(V2), 히스토그램 끄기(V6), nginx 접근 로그 끄기(V5)는 효과가 없다.** 모두 15% 미만이고 대부분 잡음 범위다. 트레이스 export 비용이 아니라 에이전트 계측 자체(특히 Scouter)가 비용이다.
- V4(레이트리미터 끄기)는 코드 변경 없이는 불가능해서 건너뛰었다.
- 단, **dev 의 절대값은 prod 실측(catalog 약 1.2 ms/req, 게이트웨이 파드 약 3.4 ms/req)보다 훨씬 낮다**(여기서는 게이트웨이 JVM + nginx 합계 약 1.2 ms). dev 는 파드 1개·고정 500 rps·정상 상태(워밍업 후)이고 prod 수치는 램프 중 HPA 스케일아웃·콜드 파드가 섞인 값이라 같은 조건이 아니다. 이 시험은 "비중"만 말해 주며 prod 절대값을 설명하지는 못한다.

## 결과 표

조건: 파드 1개씩(catalog, edge-gateway), 평탄 **504 rps**(생성기 7파드 × 72 rps, `GET /api/catalog/events` 만, 429 0건), 60 s 워밍업 후 약 120 s 창. 변형마다 두 파드를 새로 띄워 콜드 JVM 에서 시작. CPU/req = 창 동안 cgroup `usage_usec` 증가 ÷ 같은 창의 서버 요청 수 증가(`http_server_requests_seconds_count`, actuator 제외).

| 변형 | catalog ms/req | 게이트웨이 JVM ms/req | nginx ms/req | rps(서버) | p95 서버측 게이트웨이(ms) | p95 k6 전체 구간(ms) | 오류% 창(서버) | throttled catalog / gw / nginx (창 내 건수 / 주기) | 판정 |
|---|---|---|---|---|---|---|---|---|---|
| V0a 기준선 | 0.371 | 1.031 | 0.167 | 504.0 | 3.5 | 8.8 | 0.0 | 1 / 0 / 0 (of ~1194) | |
| V0b 기준선 | 0.369 | 1.071 | 0.157 | 504.1 | 3.5 | 11.0 | 0.0 | 3 / 1 / 0 (of ~1184) | 잡음: catalog 0.002, gw 0.040 |
| V0c 기준선(마지막, 드리프트 확인용) | 0.378 | 1.099 | 0.166 | 504.0 | 2.9 | 9.1 | 0.0 | 4 / 0 / 0 | 세 번의 범위: catalog 0.009, gw 0.068 |
| V1 에이전트 둘 다 끔 | **0.220 (−40.5%)** | **0.781 (−25.7%)** | 0.158 (−2.5%) | 504.0 | 2.1 | 4.0 | 0.0 | 0 / 0 / 0 | **해당(catalog, gw)** |
| V2 샘플러 5% | 0.357 (−3.5%) | 1.098 (+4.5%) | 0.168 | 504.1 | 3.1 | 8.4 | 0.0 | 1 / 0 / 0 | 해당 없음 |
| V3 OTel 만(Scouter 제거) | **0.252 (−31.9%)** | 0.952 (−9.4%) | 0.158 | 504.0 | 2.2 | 6.0 | 0.0 | 0 / 0 / 0 | **catalog 만 해당** |
| V4 레이트리미터 끔 | 건너뜀 | | | | | | | | 코드 변경 필요 |
| V5 nginx 접근 로그 끔 | 0.355 (−4.1%) | 0.972 (−7.5%) | 0.153 (−5.6%) | 504.0 | 2.4 | 5.9 | 0.0 | 2 / 0 / 0 | 해당 없음 |
| V6 http.server.requests 히스토그램 끔 | 0.363 (−1.9%) | 1.038 (−1.2%) | 0.167 | 504.0 | (버킷 없음) | 8.2 | 0.0 | 2 / 0 / 0 | 해당 없음 |

- 감소율은 V0a·V0b 평균(catalog 0.370, 게이트웨이 1.051, nginx 0.162) 대비다. "해당" = 15% 이상 감소 **그리고** 잡음 초과.
- 컨테이너 평균 사용 코어(창): 기준선 catalog 0.19, 게이트웨이 JVM 0.52~0.55, nginx 0.08. 한도(1 / 2 / 0.5 코어)의 38% 이하라서 포화·스로틀 영향은 없다. nr_throttled 는 모두 창 주기 1,184~1,195 개 중 0~4 개다.
- p95 서버측은 히스토그램 버킷 선형 보간 근사다. k6 열은 워밍업(콜드 JVM)을 포함한 182 s 전체의 파드별 p95 가중 평균이라 창 값이 아니다. k6 전체 구간의 5xx 는 0.00~0.13%(최대 120건)이고, 창(서버측 4xx/5xx)은 모든 변형에서 0건이다. 5xx 는 워밍업 구간에서만 관측된다고 추정되지만, 구간별로 분리해 확인하지는 않았다.
- 파드 재시작 0회(모든 변형), 모든 변형에서 OOMKilled 없음.

```mermaid
xychart-beta
  title "catalog CPU ms/request (dev, 504 rps, 1 pod)"
  x-axis ["V0a","V0b","V0c","V1 no-agent","V2 5%","V3 OTel only","V5 nginx log off","V6 hist off"]
  y-axis "ms/req" 0 --> 0.45
  bar [0.371,0.369,0.378,0.220,0.357,0.252,0.355,0.363]
```

```mermaid
xychart-beta
  title "gateway JVM CPU ms/request (dev, 504 rps, 1 pod)"
  x-axis ["V0a","V0b","V0c","V1 no-agent","V2 5%","V3 OTel only","V5 nginx log off","V6 hist off"]
  y-axis "ms/req" 0 --> 1.3
  bar [1.031,1.071,1.099,0.781,1.098,0.952,0.972,1.038]
```

## 시험 구성 (기준선이 dev 기본값과 다른 점)

dev 의 기존 설정은 에이전트가 꺼져 있고(`JVM_AGENT_OPTS=-Dagents.enabled=false`), JIT 가 `TieredStopAtLevel=1`(C1 만)이며, 서비스→플랫폼 수집기 egress 가 default-deny 로 막혀 있다. 그대로 재면 "기준선"이 이미 에이전트 없는 바닥값이므로, **기준선을 prod 와 같게 만들어서** 측정했다(`scripts/set-variant.sh`).

- JAVA_TOOL_OPTIONS 를 prod 값으로 직접 지정(catalog: `MaxRAMPercentage=75`, 게이트웨이: `55 / MaxDirectMemorySize=128m / ReservedCodeCacheSize=96m`, `TieredStopAtLevel` 없음) + OTel 과 Scouter javaagent(옵션은 `infra/k8s/components/apm-agents` 와 동일, `-Dobj_name`) + `OTEL_EXPORTER_OTLP_ENDPOINT=http://192.168.67.28:30317`, `OTEL_METRICS_EXPORTER=none`, `OTEL_LOGS_EXPORTER=none`, `MANAGEMENT_TRACING_ENABLED=false`.
- 게이트웨이 리소스를 prod 값(requests 300m/768Mi, limits 2 CPU/1Gi)으로 임시 변경. catalog 는 dev 값(limits 1 CPU/1Gi) 그대로.
- 에이전트 export 가 실제로 나가도록 `observability/policies/30-ticketing-egress-to-platform-observability.yaml` 을 dev 에 임시 적용(종료 후 삭제). 마지막 변형(V5) 파드 로그에서만 export 실패 메시지 0건을 확인했다(다른 변형 파드는 삭제돼 로그 없음).
- HPA 는 maxReplicas 를 1 로 임시 변경(min 은 원래 1).
- 변형별 차이: V1 은 `-javaagent` 둘 제거, V2 는 `OTEL_TRACES_SAMPLER=parentbased_traceidratio` + `OTEL_TRACES_SAMPLER_ARG=0.05`(두 배포 모두), V3 은 Scouter 의 `-javaagent` 와 관련 `-D` 옵션 제거(두 배포 모두), V5 는 라이브 ConfigMap 의 `access_log /dev/stdout json;` → `access_log off;` 후 파드 재시작(`V5-nginx-conf-check.txt`), V6 은 `SPRING_APPLICATION_JSON` 으로 `management.metrics.distribution.percentiles-histogram.http.server.requests=false`(메트릭 출력에 `_bucket` 0줄로 확인).
- 부하: `sre/scripts/loadgen.sh run --cluster dev --test 01 --pods 7 --div PEAK_RPS=500 --div START_RPS=500 --set WARM_S=60 --set RAMP_S=1 --set HOLD_S=120 --set DOWN_S=1 --set DETAIL_PCT=0 --no-collect`(생성기 기본 한도 CPU 300m / 메모리 256Mi, 7파드). 7파드 × 72 rps = 504 rps 이고 모든 변형에서 429 는 0건.
- 스냅샷: `scripts/snap.sh` 가 워밍업 60 s 직후(`before/`)와 그 뒤 약 119 s(`after/`)에 `cpu.stat` 3개(catalog, edge-gateway, nginx)와 두 앱의 actuator prometheus 를 저장. `scripts/analyze.py` 가 `result.json` 생성. 창 길이(118~119 s)는 스냅샷 시각의 중간값으로 계산했다.

## 한계

- dev 는 4 vCPU/10 GB 워커 **1대**에 앱 전체, 부하 생성기 7파드, 모든 변형이 함께 있다. 파드는 각 1개이고, 호스트(맥북 1대)도 9개 VM 이 공유하므로 steal 은 측정하지 못했다. 생성기와 대상이 같은 노드라 네트워크 경로가 prod 와 다르다.
- 표본: 기준선 3회(0.369~0.378 / 1.031~1.099), 나머지 변형은 **1회씩**이다. 게이트웨이 잡음 폭은 0.040(두 번) ~ 0.068(세 번) ms 이므로 게이트웨이의 5~10% 차이(V3 −9.4%, V5 −7.5%)는 단정할 수 없다. V1 의 효과(−25.7%)는 잡음의 6배 이상이다.
- 500 rps 한 단계만 측정했다. 한도 대비 38% 이하라서 prod 의 포화·스로틀·HPA 램프 상황(콜드 파드, 연결 재분배)은 재현하지 않는다. 그래서 prod 의 3.4 ms/req 중 에이전트 몫을 이 표로 환산하면 안 된다.
- V4 건너뜀 이유: 게이트웨이 `RequestRateLimiter` 는 `application.yml` 의 라우트 필터로 고정돼 있고 env 로 조절되는 것은 `RATE_CATALOG_RPS`/`RATE_CATALOG_BURST` 수치뿐이다(Redis 왕복은 그대로). 리스트를 env 로 통째로 대체하면 라우트 전체를 다시 써야 하므로 코드/설정 변경 없이는 끌 수 없다고 판단했다.
- `MANAGEMENT_TRACING_ENABLED` 는 `platform-common.yml` 의 `${MANAGEMENT_TRACING_ENABLED:true}` 플레이스홀더라 env 로 토글된다(기준선은 prod 와 같이 false). true 의 비용은 측정하지 않았다. 히스토그램은 env 로 직접 키를 줄 수 없어 `SPRING_APPLICATION_JSON` 으로 껐다.
- 에이전트 export 가 실제로 platform Tempo/Scouter 까지 도달했는지(수신 측)는 확인하지 않았다. 송신 측 로그에 실패가 없다는 것만 확인했다.

## 파일

`V0a V0b V0c V1 V2 V3 V5 V6/` 각각: `before/` `after/`(cpu-*.txt, metrics-*.txt, epoch.txt), `result.json`, `loadgen-raw/`(k6 집계·파드별 로그), `top-mid.txt`, `run-info.txt`, `pods-*.txt`, `restarts.txt`. `_orig/` 는 변경 전 dev 상태, `_after-all-deploy-env.json` 은 복원 후 상태, `_pilot-invalid-snapshot-timing/` 는 스냅샷 시각 파싱 버그로 무효가 된 첫 시도(부하는 정상 실행: 502 rps, 429 0건), `smoke-dev-after.txt` 는 복원 후 smoke. 같은 원본이 `sre/reports/raw/20261206T11*-loadgen-01/` 에도 있다.
