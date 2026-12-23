#!/usr/bin/env python3
"""결제 도중 주문 서비스를 SIGKILL 로 죽이고, 끊긴 주문이 환불되는지 본다(TS-146, 한계 4).

  sre/scripts/refund-drill.py --cluster prod --out DIR [--rounds 4] [--kill 4] [--no-abandon]

순서: 전용 공연에 재고 적재 -> 동시 주문 중 파드 강제 종료 -> 끊긴 주문을 DB 에서 찾음 -> 예약 만료 뒤 매진시킴
      -> 절반은 같은 키로 재시도, 나머지는 버려 둠 -> 자동 환불을 기다림 -> 돈·좌석·장부 대조.
부하는 동시 --workers 개뿐이라 메모리 기준과 무관하다. 전용 공연만 쓰고 다른 재고는 건드리지 않는다.
종료 코드 0 = 모든 대조 통과.
"""
import argparse, collections, json, pathlib, subprocess, sys, threading, time, urllib.error, urllib.request

ap = argparse.ArgumentParser()
ap.add_argument("--cluster", required=True, choices=["prod"], help="Chaos Mesh 가 있는 prod 만")
ap.add_argument("--out", required=True)
ap.add_argument("--rounds", type=int, default=4)
ap.add_argument("--kill", type=int, default=4, help="한 번에 죽일 주문 파드 수")
ap.add_argument("--stock", type=int, default=900)
ap.add_argument("--workers", type=int, default=24)
ap.add_argument("--no-abandon", action="store_true", help="자동 환불을 기다리지 않고 전부 재시도한다")
a = ap.parse_args()
ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = pathlib.Path(a.out); OUT.mkdir(parents=True, exist_ok=True)
KC = ["kubectl", "--request-timeout=30s", "--kubeconfig", str(ROOT / f"infra/cluster/kubeconfig/{a.cluster}.yaml")]
IP = dict(l.strip().split("=", 1) for l in open(ROOT / "infra/cluster/.state/ips.env") if "=" in l)[f"{a.cluster}-w1"]
RUN = time.strftime("%m%d%H%M%S"); EVENT = f"evt-refund-{RUN}"; PRICE = 1000
LOG = open(OUT / "run.log", "a")

def log(m):
    line = time.strftime("%H:%M:%S ") + m; print(line, flush=True); LOG.write(line + "\n"); LOG.flush()
def kc(*args, stdin=None):
    return subprocess.run(KC + list(args), input=stdin, capture_output=True, text=True, check=True).stdout.strip()
def primary():
    return kc("-n", "data", "get", "cluster.postgresql.cnpg.io", "pg-main", "-o", "jsonpath={.status.currentPrimary}")
def sql(db, q):
    out = kc("-n", "data", "exec", primary(), "-c", "postgres", "--", "psql", "-U", "postgres", "-d", db, "-Atq", "-v", "ON_ERROR_STOP=1", "-c", q)
    return [r.split("|") for r in out.splitlines()]
def http(method, path, body=None, headers=None, base=None):
    r = urllib.request.Request((base or f"http://{IP}:30880") + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                               headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(r, timeout=30) as x: return x.status, x.read().decode()
    except urllib.error.HTTPError as e: return e.code, e.read().decode()
    except Exception as e: return 0, type(e).__name__

token = {"v": None, "at": 0.0}; tlock = threading.Lock()
def admission():
    with tlock:
        if time.time() - token["at"] < 200: return token["v"]
        t = json.loads(http("POST", f"/api/queue/{EVENT}/enter", {"userId": "drill"})[1])["ticketId"]
        for _ in range(60):
            s = json.loads(http("GET", f"/api/queue/{EVENT}/status?ticketId={t}")[1])
            if s.get("admitted"): token.update(v=s["admissionToken"], at=time.time()); return token["v"]
            time.sleep(1)
        raise SystemExit("입장 토큰을 받지 못했다")
def order(key, qty=1):
    return http("POST", "/api/orders", {"eventId": EVENT, "sku": "VIP", "quantity": qty, "amount": PRICE * qty, "currency": "KRW", "userId": "drill"},
                {"Idempotency-Key": key, "X-Admission-Token": admission()})
def order_pods():
    return kc("-n", "ticketing", "get", "pods", "-l", "app.kubernetes.io/name=order-payment-service", "--field-selector=status.phase=Running", "-o", "jsonpath={.items[*].metadata.name}").split()
def sigkill(pods, n):
    """Chaos Mesh container-kill = 즉시 SIGKILL. `kubectl delete --force` 는 진행 중 주문을 끝내고 죽어 끊긴 주문이 생기지 않았다."""
    name = f"refund-drill-{RUN}-{n}"
    y = {"apiVersion": "chaos-mesh.org/v1alpha1", "kind": "PodChaos", "metadata": {"name": name, "namespace": "chaos-mesh"},
         "spec": {"action": "container-kill", "mode": "all", "containerNames": ["order-payment-service"], "selector": {"pods": {"ticketing": pods}}}}
    kc("apply", "-f", "-", stdin=json.dumps(y))
    try: kc("-n", "chaos-mesh", "wait", "--for=condition=AllInjected", f"podchaos/{name}", "--timeout=25s"); time.sleep(1)
    finally: kc("-n", "chaos-mesh", "delete", "podchaos", name, "--wait=false")
def wait_ready():
    time.sleep(4)
    for _ in range(80):
        r = kc("-n", "ticketing", "get", "deploy", "order-payment-service", "-o", "jsonpath={.spec.replicas} {.status.readyReplicas} {.status.updatedReplicas}").split()
        if len(r) == 3 and r[0] == r[1] == r[2]: return
        time.sleep(3)
    raise SystemExit("주문 서비스가 정상으로 돌아오지 않았다")
def stock_api(method, path, body=None):
    p = subprocess.Popen(KC[:1] + KC[2:] + ["-n", "ticketing", "port-forward", "svc/inventory-lock-service", "28083:8080"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    try:
        p.stdout.readline(); return http(method, path, body, base="http://127.0.0.1:28083")
    finally: p.terminate(); p.wait()
def available(): return json.loads(stock_api("GET", f"/internal/inventory/stock/{EVENT}/VIP")[1])["available"]
IDS = {}  # key -> order id
def oid(key):
    import hashlib, uuid
    d = bytearray(hashlib.md5(("order|" + key).encode()).digest()); d[6] = d[6] & 15 | 0x30; d[8] = d[8] & 63 | 128
    return str(uuid.UUID(bytes=bytes(d)))
def states(keys):
    """key -> (주문 상태, 실패 이유, 결제 상태)"""
    ids = {oid(k): k for k in keys}; lst = ",".join(f"'{i}'" for i in ids)
    if not ids: return {}
    rows = sql("orders", f"select x.id, coalesce(o.status,'-'), coalesce(o.failure_reason,'-'), coalesce(p.status,'-') from unnest(array[{lst}]::uuid[]) x(id) left join orders o on o.id=x.id left join payments p on p.order_id=x.id")
    return {ids[r[0]]: tuple(r[1:]) for r in rows}
def sell_out():
    n = 0
    for i in range(400):
        c, b = order(f"fill-{RUN}-{time.time_ns()}", 1 if i % 8 else 5); n += c == 201
        if c == 409 and "SOLD_OUT" in b and order(f"fill1-{RUN}-{time.time_ns()}")[0] == 409: return n
        time.sleep(0.05)
    raise SystemExit("매진시키지 못했다")

image = kc("-n", "ticketing", "get", "deploy", "order-payment-service", "-o", "jsonpath={.spec.template.spec.containers[0].image}")
log(f"cluster={a.cluster} event={EVENT} order image={image.rsplit('/', 1)[-1]}")
wait_ready()
c, b = stock_api("POST", "/internal/inventory/stock", {"eventId": EVENT, "sku": "VIP", "quantity": a.stock, "unitPrice": PRICE})
assert c == 200, (c, b)
admission()

sent = {}; lock = threading.Lock()
for rnd in range(a.rounds):
    stop = threading.Event()
    def worker(w):
        i = 0
        while not stop.is_set():
            k = f"drill-{RUN}-{rnd}-{w}-{i}"; i += 1
            r = order(k)
            with lock: sent[k] = r[0]
            if r[0] != 201: time.sleep(0.3)
            time.sleep(0.15)
    ts = [threading.Thread(target=worker, args=(w,)) for w in range(a.workers)]
    [t.start() for t in ts]; time.sleep(3)
    victims = order_pods()[:a.kill]
    sigkill(victims, rnd)
    stop.set(); [t.join() for t in ts]
    log(f"round {rnd + 1}: 파드 {len(victims)}개 강제 종료, 응답 {dict(collections.Counter(sent.values()))}")
    wait_ready()
killed_at = time.time()
st = states(sent)
cut = sorted(k for k, s in st.items() if s[2] in ("INITIATED", "REFUNDING"))
log(f"보낸 주문 {len(sent)}, 결제 도중 끊긴 주문 {len(cut)}")
if len(cut) < 2: raise SystemExit("끊긴 주문이 2건보다 적다. 다시 실행한다")

wait = 365 - (time.time() - killed_at)
log(f"예약이 만료되도록 {wait:.0f}초 기다린다"); time.sleep(max(0, wait))
log(f"매진시킴: 추가 판매 {sell_out()}건, 남은 좌석 {available()}")
half = cut if a.no_abandon else cut[::2]; gone = [] if a.no_abandon else cut[1::2]
res = {}
for k in half:
    c, b = order(k); res[k] = c
log(f"재시도 {len(half)}건 응답 {dict(collections.Counter(res.values()))}")
after = states(half)
log("재시도 뒤 (주문, 이유, 결제): " + str({" / ".join(k): v for k, v in collections.Counter(after.values()).items()}))
if gone:
    end = killed_at + 15 * 60 + 5 * 60
    while time.time() < end:
        left = [k for k, s in states(gone).items() if s[2] in ("INITIATED", "REFUNDING")]
        if not left: break
        time.sleep(15)
    log(f"재시도하지 않은 {len(gone)}건: 끊긴 지 {(time.time() - killed_at) / 60:.1f}분 뒤 " + str({" / ".join(k): v for k, v in collections.Counter(states(gone).values()).items()}))
time.sleep(45)  # 이벤트 소비와 재고 감시 작업(30초)

fail = 0
def check(name, want, got):
    global fail; ok = str(want) == str(got); fail += not ok
    log(f"{'PASS' if ok else 'FAIL'} {name}: 기대 {want}, 실제 {got}")
paid, qty = sql("orders", f"select count(*), coalesce(sum(quantity),0) from orders where event_id='{EVENT}' and status='PAID'")[0]
final = states(cut)
check("끊긴 주문 중 결제가 열린 채 남은 것", 0, sum(s[2] in ("INITIATED", "REFUNDING") for s in final.values()))
check("표도 환불도 없는 주문", 0, sum(not ((s[0] == "PAID" and s[2] == "SUCCEEDED") or (s[0] != "PAID" and s[2] in ("REFUNDED", "FAILED"))) for s in final.values()))
allst = states(sent)
check("환불했는데 PAID 인 주문", 0, sum(s[0] == "PAID" and s[2] != "SUCCEEDED" for s in allst.values()))
total, sold = sql("inventory", f"select sum(capacity), sum(sold) from inventory_bucket where event_id='{EVENT}'")[0]
check("재고 DB 판매 수 = PAID 수량", qty, sold)
check("남은 좌석 = 총 좌석 - 판매", int(total) - int(sold), available())
ids = [r[0] for r in sql("orders", f"select id from orders where event_id='{EVENT}' and status='PAID'")]
check("장부 분개 수 = PAID 주문 수", paid, sql("ledger", "select count(*) from journal_entry where order_id in (" + ",".join(f"'{i}'" for i in ids) + ")")[0][0])
json.dump({"event": EVENT, "image": image, "interrupted": {k: final[k] for k in cut}, "retried": res, "abandoned": gone}, open(OUT / "orders.json", "w"), ensure_ascii=False, indent=1)
log(f"RESULT {'FAIL' if fail else 'PASS'}")
sys.exit(1 if fail else 0)
