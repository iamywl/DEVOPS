# 런북: 결제 도중 끊긴 주문

**결론**: 보통은 **아무것도 하지 않아도 된다.** 주문 서비스(0.2.15 이상)가 마지막 시도에서 15분이 지난 열린 결제를 찾아 환불하고 좌석을 돌려놓는다. 20분이 지나도 남아 있는 것만 사람이 본다.

```mermaid
flowchart TB
  A["열린 결제가 있나<br/>(아래 1번)"] -->|"없음"| Z["끝"]
  A -->|"20분 안 지남"| W["기다린다"]
  A -->|"20분 지남"| B{"멱등키가 있나"}
  B -->|"없음<br/>0.2.13 이하가 만든 것"| C["고객이 같은 키로 재시도<br/>아니면 담당자에게"]
  B -->|"있음"| D["로그를 본다<br/>(아래 2번)"]
  D -->|"refund it by hand"| C
  D -->|"not refunded yet"| E["결제·DB 장애를 먼저 푼다<br/>그 뒤 자동으로 다시 시도"]
  style Z fill:#d5f5e3,stroke:#1e8449,color:#1f2933
```

## 1. 열린 결제 찾기 (읽기만 한다)

```bash
K="$PWD/infra/cluster/kubeconfig/prod.yaml"      # 저장소 루트에서
P=$(kubectl --kubeconfig "$K" -n data get cluster.postgresql.cnpg.io pg-main -o jsonpath='{.status.currentPrimary}')
kubectl --kubeconfig "$K" -n data exec "$P" -c postgres -- psql -U postgres -d orders -c "
select p.order_id, p.status, coalesce(o.status,'주문 없음') as order_status,
       p.idempotency_key is not null as has_key, now() - p.created_at as age, now() - p.updated_at as last_try
from payments p left join orders o on o.id = p.order_id
where p.status in ('INITIATED','REFUNDING') order by p.created_at"
```

**`age` 로 판단한다.** 자동 환불이 실패할 때마다 `updated_at` 이 지금 시각으로 바뀌므로, `last_try` 만 보면 계속 실패하는 결제가 새것처럼 보인다. `age` 가 20분을 넘으면 2번을 본다.

prod 에는 키가 없는 옛 시험 데이터 4건(2026-12-04 ~ 12-22)이 늘 나온다. 새 문제가 아니다.

## 2. 자동 환불이 도는지 보기

```bash
kubectl --kubeconfig "$K" -n ticketing logs -l app.kubernetes.io/name=order-payment-service --since=30m --tail=-1 | grep -iE 'abandoned|refund it by hand'
```

지표는 `orders_abandoned_total{result=...}` 다. 이 지표에 걸린 경보는 아직 없다.

| `result` | 뜻 | 할 일 |
|---|---|---|
| `refunded` | 환불하고 끝냈다 | 없음 |
| `already_finished` | 주문은 이미 끝나 있었다. 열린 결제가 남아 있으면 이때 환불한다 | 없음 |
| `busy` | 고객의 재시도나 다른 파드가 처리 중 | 계속 늘면 1번을 다시 본다 |
| `mismatch` | 키가 다른 내용의 주문에 다시 쓰였다 | 담당자에게 넘긴다. 자동으로 환불하지 않는다 |
| `error` | 환불이나 DB 저장에 실패했다 | 장애를 푼다. 15분 뒤 다시 시도한다 |

## 3. 설정

| 환경 변수 | 기본값 | 주의 |
|---|---|---|
| `ORDER_RECOVERY_ENABLED` | `true` | 끄면 재시도하지 않은 고객의 돈이 돌아오지 않는다 |
| `ORDER_RECOVERY_AFTER` | `15m` | 예약 300초와 인계 기준 60초보다 충분히 길어야 한다 |

찾는 간격 2분과 한 번에 50건은 `application.yml` 의 `orders.recovery` 에 있다.

## 하지 말 것

- **`payments` 를 손으로 `REFUNDED` 로 바꾸지 않는다.** 결제사 취소와 좌석 반환이 빠진다.
- 주문 파드를 한꺼번에 지우지 않는다. 끊긴 주문이 더 생긴다.

확인한 실험: [E7](../reports/e7-refund-drill/README.md) · 원인과 수정: [TS-146](../../docs/troubleshooting/README.md) · 설계: [분산 트랜잭션 §3.2](../../docs/guide/expert/transactions.md)
