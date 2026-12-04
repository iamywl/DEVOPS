# edge-gateway

Spring Cloud Gateway (WebFlux). **SERVER_PORT 8081**, Actuator **9090** (동일 Pod의 Nginx가 앞단).

| 기능 | 구현 |
|---|---|
| 라우팅 | `/api/catalog/**`, `/api/queue/**`, `/api/orders[/**]`, `/api/ledger/**` → `CATALOG_URI`/`QUEUE_URI`/`ORDER_URI`/`LEDGER_URI` (`/internal/**` 미노출) |
| Rate limit | `RequestRateLimiter`(Redis token bucket), 키 = 입장 티켓(주문) 또는 클라이언트 IP (`X-Forwarded-For`는 Nginx가 덮어쓰므로 신뢰). Redis 장애 시 fail-open |
| 입장 토큰 | `AdmissionTokenFilter`: `POST /api/orders`에서 HMAC-SHA256 + 만료 + 본문 `eventId` 바인딩 검증, 실패 **403**; 검증된 `ticketId`를 `X-Ticket-Id`로 전달(클라이언트 값은 항상 제거) |
| 복원력 | Resilience4j CircuitBreaker + `/fallback/{service}` 503 (주문 TimeLimiter 20s, 그 외 5s) |
| Nginx | `nginx/nginx.conf` (TLS 8443 / HTTP 8080 → SCG, `/nginx_status`), `nginx/gen-local-cert.sh` (자체 서명, gitignored `nginx/certs/`) |

환경변수: `ADMISSION_HMAC_SECRET`(queue-service와 동일), `REDIS_*`, `*_URI`. 이미지는 SCG만 포함하고 Nginx는 별도 컨테이너.
