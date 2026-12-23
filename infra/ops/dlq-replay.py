#!/usr/bin/env python3
"""실패 메시지(DLQ)를 다시 처리하게 한다. 기본은 목록만 보여 주고, --apply 를 줘야 보낸다.
실행: infra/ops/dlq-replay.py prod --since 2026-12-23T11:00 [--topic payment.failed] [--apply]
같은 eventId 는 한 번만 보낸다. 소비자가 멱등이라 두 번 보내도 결과는 같다. DLQ 의 원래 메시지는 지우지 않는다.
"""
import argparse
import collections
import datetime
import json
import os
import subprocess
import sys

ap = argparse.ArgumentParser()
ap.add_argument("cluster", choices=["dev", "prod"])
ap.add_argument("--since", required=True, help="이 시각(로컬) 이후의 메시지만. 예: 2026-12-23T11:00")
ap.add_argument("--topic", action="append", help="원래 토픽 이름. 생략하면 전부")
ap.add_argument("--apply", action="store_true")
a = ap.parse_args()
since = datetime.datetime.fromisoformat(a.since).timestamp() * 1000
root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
K = ["kubectl", "--kubeconfig", f"{root}/infra/cluster/kubeconfig/{a.cluster}.yaml", "-n", "data", "exec", "-i", "kafka-main-dual-0", "--"]
BIN, BS = "/opt/kafka/bin/", ["--bootstrap-server", "localhost:9092"]


def run(args, **kw):
    return subprocess.run(K + args, capture_output=True, check=True, **kw).stdout.decode("utf-8", "replace")


topics = set(run([BIN + "kafka-topics.sh", *BS, "--list"]).split())
names = a.topic or sorted(t[:-4] for t in topics if t.endswith(".dlq"))
offsets = collections.Counter()
for line in run([BIN + "kafka-get-offsets.sh", *BS, "--topic-partitions", ",".join(f"{n}.dlq" for n in names)]).split():
    t, _, o = line.rsplit(":", 2)
    offsets[t] += int(o)
for name in names:
    dlq = name + ".dlq"
    if not offsets[dlq]:
        continue
    out = subprocess.run(K + [BIN + "kafka-console-consumer.sh", *BS, "--topic", dlq, "--from-beginning", "--timeout-ms", "8000",
                              "--formatter-property", "print.timestamp=true", "--formatter-property", "print.key=true"],
                         capture_output=True).stdout.decode("utf-8", "replace")
    seen, records, skipped = {}, 0, 0
    for line in out.splitlines():
        parts = line.split("\t", 2)
        if len(parts) != 3 or not parts[0].startswith("CreateTime:"):
            continue
        records += 1
        if int(parts[0].split(":")[1]) < since:
            continue
        try:
            seen[json.loads(parts[2])["eventId"]] = f"{parts[1]}\t{parts[2]}"
        except (ValueError, KeyError, TypeError):
            skipped += 1
    target = name + ".retry" if name + ".retry" in topics else name
    print(f"{dlq}: 읽음 {records}, 대상 {len(seen)}, 형식 오류 {skipped} -> {target}")
    if records == 0:
        sys.exit(f"{dlq} 를 읽지 못함")
    if a.apply and seen:
        run([BIN + "kafka-console-producer.sh", *BS, "--topic", target, "--reader-property", "parse.key=true", "--command-property", "acks=all"],
            input=("\n".join(seen.values()) + "\n").encode())
        print(f"  보냄 {len(seen)}")
if not a.apply:
    print("(목록만 확인함. 보내려면 --apply)")
