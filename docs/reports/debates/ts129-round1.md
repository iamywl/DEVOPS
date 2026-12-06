# TS-129 debate — round 1 positions (summarized by the main session, 2026-12-06)

Additional measured facts gathered after round 1 started:
- Prometheus, test window (observability): peak 1-min CFS throttled ratio — gateway pods 0–9% (most < 4%); catalog pods 0–53% (plp5t 53%, s66dm 29%, ltn84 17%, vxnch 14%; catalog limit 1 CPU). GC pause peak 0.058 s/s gateway, ≤ 0.007 s/s catalog. Live threads: gateway 37–42, catalog 82–132. OTel collector peak 112m of 500m. Span rate/drops NOT measurable (collector/Tempo self-metrics not scraped).
- cgroup cpu.stat (main session): catalog pod 4887r nr_throttled 181 / nr_periods 3882, throttled 13.9 s total.
- nginx.conf: `upstream scg {keepalive 64}` is defined but unused (proxy_pass goes to 127.0.0.1:8081 directly); JSON access log to stdout per request.
- SCG httpclient pool: no max-life-time / max-idle-time set (Reactor Netty defaults → long-lived connections to catalog pods).
- catalog route has RequestRateLimiter (one Redis Lua round trip per request) + CircuitBreaker + bulkhead + TimeLimiter.
- platform-common.yml: percentiles-histogram for http.server.requests is on.

## INFRA (infra-mw-engineer)
- Cause ranking: (a) ramp drain = capacity at ramp start (3+3 pods at HPA min; HPA reacts at ~120 s; new pods take ~40 s) — gateway at 3.4 ms/req ≈ 590 rps/core so 3 pods are over capacity at 2,000 rps; (b) uneven/no traffic to new pods = long-lived Reactor Netty connections + Cilium per-connection balancing; (c) CPU/req = 100% OTel sampling + Scouter + Redis rate limiter + resilience4j + nginx JSON log.
- Fix: HPA min 6 for gateway+catalog (or lower CPU target to 50% / raise requests), SCG pool max-life-time 30s + max-idle-time 10s, OTel sampler 1–5%, gate Scouter, startupProbe + readiness period 2s, drop/sample nginx access log.
- Risk: min 6 on both ≈ +6 pods × 0.5–1Gi; workers already 63–70% memory requests → will not fit without trimming elsewhere. Does not reach p95 < 50 ms.
- Predicts others will propose more caching/code trimming, which cannot help at 376 B.

## BACKEND (backend-tx-engineer)
- Cause ranking, catalog: (1) both javaagents ≈ fixed ~1 ms/req (best explanation for L1 having no effect; local no-export bench was 0.12–0.30 ms), (2) Micrometer histogram + Boot tracing bridge, (3) MVC chain, (4) cold JIT at 1-core limit. Gateway: (1) agents, (2) RequestRateLimiter Redis Lua round trip per request, (3) resilience4j CB+bulkhead+TimeLimiter (a timer per call), (4) admission filter (cheap), (5) nginx sidecar access log + TLS ≈ 0.3–0.5 ms.
- Experiments: A = agents off (or sampler 0.01 + Scouter profile off) on dev, compare CPU/req; B = rate limiter off on dev; cross-check per-container CPU split.
- Fix: sampler 1–5%, Scouter off on read paths, MANAGEMENT_TRACING_ENABLED=false, fewer histogram buckets, nginx access log off/buffered for /api/catalog. Expected −30–50% CPU/req (guess). Does not fix late HPA / cold pods / uneven load / the 50 ms target.
- Predicts infra will just pre-scale (headroom, not cost) and warns any change < 5–6 points of 503 is within unknown run-to-run noise.

## OBSERVABILITY (observability-engineer)
- Telemetry share is a guess: 15–35% of gateway 3.4 ms; < 0.4 ms of catalog 1.2 ms. "Plausible but not dominant"; bulk is likely Netty/Reactor/SCG filter work + nginx sidecar.
- Experiments: sampling-off A/B, Scouter-off A/B, no-agent floor on dev; scrape collector :8888 and Tempo :3200 to get span rates/drops.
- Fix: parent-based head sampling, 100% kept for order/payment, 1–5% (or drop) for GET /api/catalog/* and actuator spans; Scouter only on non-edge services or xlog sampling. Expected −10–25% gateway CPU/req. Gate 4 risk low if order path stays 100% (propagation through gateway must be retested).
- Predicts others will raise CPU limits/HPA aggressiveness — pointless on an oversubscribed host (36 vCPU on 16 cores); measure steal first.
