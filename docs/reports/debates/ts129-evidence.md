# TS-129 debate — shared evidence (prod, app 0.2.7, 2,000 RPS distributed read test, 2026-12-06 11:00)

Raw: sre/reports/raw/20261206T110019-loadgen-01/ (aggregate.txt, snapshots/{top-pods,server-req,gateway-cb,hpa}.tsv, cache-ratio.txt)
Baseline before 0.2.7 (app 0.2.6 + gateway mem fix): sre/reports/01-read-spike-after-ts124/run-2000rps-25pods-v2/

| | 0.2.6 v2 | 0.2.7 (catalog L1 cache) |
|---|---|---|
| 503 | 22,648/321,753 (7.04%) | 44,539/321,751 (13.84%) |
| p95 median / p99 median | 1,097 / 1,759 ms | 833 / 1,979 ms |
| dropped | 0 | 0 |
| gateway OOM | 0 | 0 |

Facts measured on 0.2.7:
- Prod list payload is tiny: GET /api/catalog/events = 376 bytes, 3 events. (Local bench used 15 KB/100 events; there L1 cut CPU/req 0.30 -> 0.12 ms.)
- L1 works: hit_delta 277,138, l1_delta 269,169 (97% of hits from L1), miss 13.
- Yet catalog CPU/request did NOT drop: at t=120s, 3 catalog pods used 1,463m total while serving 336+386+520 = 1,242 req/s => ~1.2 ms CPU per request. Catalog pod max CPU 861m (limit 1), requests 250m, HPA 70% => scales at 175m/pod.
- Gateway is heavier: at t=158s, 6 gateway pods used 6,933m for ~2,000 req/s => ~3.4 ms CPU per request (pod = SCG JVM + nginx sidecar + exporter). Gateway pod max 1,537m (limit 2).
- Gateway catalog bulkhead (max-concurrent-calls 100 per route per pod) available min over pods per snapshot: 100,100,100,100,100,99,93,2,2,0,50,7,56,29,84,100. So it drains during ramp (t≈120–180 s) and partially recovers after HPA scale-out (gateway 3→8, catalog 3→6→8).
- HPA timeline: desired rises at t≈120 s (catalog 3→6, gateway 3→5); new catalog pods receive ~0 req/s for ~40 s after creation (JVM start + warm-up + 2 agents), then ramp slowly.
- Per-pod catalog rps is uneven among old pods (e.g. 241 / 239 / 521 at t=139s).
- Tracing: OTel javaagent with NO sampler env set (so default parentbased_always_on = 100% of requests traced), exporting OTLP gRPC to the platform cluster collector via NodePort. Scouter javaagent also attached (per-request xlog/profile over UDP/TCP). OTEL metrics/logs exporters are "none". App stdout logs are not per-request (≈60 lines/10 min).
- Test shape: WARM 30 s at 100 rps, RAMP 60 s to 2,000, HOLD 120 s. Start replicas gateway 3, catalog 3. Nodes: 3 workers × 6 vCPU, host is one M4 Max shared by 9 VMs (36 vCPU on 16 cores).
- Gate 5 target (unchanged by user decision): reads 2,000–5,000 RPS with p95 < 50 ms.
- Run-to-run variance is unknown: each condition was run once. 7.04% vs 13.84% may be partly noise.
