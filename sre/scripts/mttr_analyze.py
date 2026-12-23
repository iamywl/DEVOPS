#!/usr/bin/env python3
"""measure-mttr.sh 가 남긴 프로브 TSV(호스트 epoch ms)에서 MTTR 구간을 계산한다. 입력 파일에 없는 값은 만들지 않는다(없으면 null).

사용: mttr_analyze.py --exp <was-kill|canary-delay|cnpg-kill|redis-kill|kafka-kill|redis-partition> --dir DIR --t0 EPOCH_MS
                     [--consecutive 5] [--old-primary NAME] [--old-master NAME] [--want-instances 3]
정의(모든 시각은 호스트 시계, 프로브 해상도 = 폴링 간격 ± 호출 지연):
  사용자 체감 중단 = T0 이후 첫 실패 프로브를 보낸 때 ~ 연속 N 회 성공의 첫 응답을 받은 때   (outage_answered_s, 보고에는 이 값을 쓴다)
  outage_s 는 첫 성공 요청을 "보낸" 때까지라 그 요청이 기다린 시간만큼 짧다(TS-144). 옛 기록과 비교할 때만 쓴다.
  T0 대비 지연     = 각 이벤트 시각 - T0
"""
import argparse, json, os, sys


def rows(path, ncols=None):
    out = []
    if not os.path.exists(path):
        return out
    with open(path) as f:
        for line in f:
            p = line.rstrip("\n").split("\t")
            if len(p) < 2 or not p[0].isdigit():
                continue
            out.append([int(p[0])] + p[1:])
    out.sort(key=lambda r: r[0])
    return out


def took(r):
    """프로브 한 건의 응답 시간(초). 기록이 없으면 0."""
    try:
        return float(r[2])
    except (IndexError, ValueError):
        return 0.0


def outage(rs, t0, ok_codes, consecutive):
    """rs: [ts, code, time]. 반환: 사용자 체감 중단 요약."""
    win = [r for r in rs if r[0] >= t0]
    if not win:
        return None
    ok = [r[1] in ok_codes for r in win]
    codes = {}
    for r in win:
        codes[r[1]] = codes.get(r[1], 0) + 1
    first_fail = next((i for i, o in enumerate(ok) if not o), None)
    res = {"probes_after_t0": len(win), "codes_after_t0": codes}
    if first_fail is None:
        res.update({"user_visible_failure": False})
        return res
    rec = None
    for i in range(first_fail, len(ok) - consecutive + 1):
        if all(ok[i:i + consecutive]):
            rec = i
            break
    last_fail = max((i for i in range(first_fail, rec if rec is not None else len(ok)) if not ok[i]), default=first_fail)
    res.update({
        "user_visible_failure": True,
        "first_fail_ms": win[first_fail][0],
        "first_fail_after_t0_s": round((win[first_fail][0] - t0) / 1000, 2),
        "last_fail_ms": win[last_fail][0],
        "recovered_ms": win[rec][0] if rec is not None else None,
        "outage_s": round((win[rec][0] - win[first_fail][0]) / 1000, 2) if rec is not None else None,
        "first_ok_took_s": round(took(win[rec]), 2) if rec is not None else None,
        "outage_answered_s": round((win[rec][0] - win[first_fail][0]) / 1000 + took(win[rec]), 2) if rec is not None else None,
        "failed_probes_in_episode": sum(1 for i in range(first_fail, rec if rec is not None else len(ok)) if not ok[i]),
        "recovered": rec is not None,
    })
    return res


def first_ts(rs, t0, pred, after=None):
    lo = max(t0, after) if after else t0
    for r in rs:
        if r[0] >= lo and pred(r):
            return r[0]
    return None


def rel(ts, t0):
    return None if ts is None else round((ts - t0) / 1000, 2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exp", required=True)
    ap.add_argument("--dir", required=True)
    ap.add_argument("--t0", type=int, required=True)
    ap.add_argument("--consecutive", type=int, default=5)
    ap.add_argument("--old-primary", default="")
    ap.add_argument("--old-master", default="")
    ap.add_argument("--want-instances", type=int, default=3)
    a = ap.parse_args()
    d, t0, n = a.dir, a.t0, a.consecutive
    R = {"experiment": a.exp, "t0_epoch_ms": t0, "consecutive_ok_required": n}

    # 게이트웨이 사용자 관점 프로브(모든 실험 공통)
    R["gw_catalog_read"] = outage(rows(f"{d}/probe-gw-catalog.tsv"), t0, {"200"}, n)
    R["gw_order_write"] = outage(rows(f"{d}/probe-gw-order.tsv"), t0, {"201"}, n)
    R["gw_queue_enter"] = outage(rows(f"{d}/probe-gw-queue.tsv"), t0, {"200"}, n)

    if a.exp == "was-kill":
        dep = rows(f"{d}/state-deploy.tsv")  # ts ready want
        t_down = first_ts(dep, t0, lambda r: int(r[1] or 0) < int(r[2] or 0))
        t_up = first_ts(dep, t0, lambda r: int(r[1] or 0) == int(r[2] or 0) and int(r[2] or 0) > 0, after=t_down) if t_down else None
        R["deploy"] = {"ready_dropped_after_t0_s": rel(t_down, t0), "ready_restored_after_t0_s": rel(t_up, t0),
                       "note": "ready 가 한 번도 떨어지지 않았다면 null(폴링 1초보다 빨리 복구되었거나 영향 없음)"}
    elif a.exp == "canary-delay":
        ro = rows(f"{d}/state-rollout.tsv")  # ts phase abort canary_total canary_ready stable_ready want analysis
        t_detect = first_ts(ro, t0, lambda r: r[2] == "true" or r[7] == "Failed")
        t_done = first_ts(ro, t0, lambda r: int(r[3] or 0) == 0 and int(r[5] or 0) >= int(r[6] or 1), after=t_detect) if t_detect else None
        t_promoted = first_ts(ro, t0, lambda r: r[1] == "Healthy" and int(r[3] or 0) == 0 and r[2] != "true") if not t_detect else None
        R["rollout"] = {"rollback_detected_after_inject_s": rel(t_detect, t0), "rollback_completed_after_inject_s": rel(t_done, t0),
                        "rolled_back": t_detect is not None,
                        "promoted_without_rollback_after_inject_s": rel(t_promoted, t0)}
    elif a.exp == "cnpg-kill":
        cg = rows(f"{d}/state-cnpg.tsv")  # ts primary phase ready rw_endpoints
        old = a.old_primary
        t_prom = first_ts(cg, t0, lambda r: r[1] and r[1] != old)
        new = next((r[1] for r in cg if r[0] == t_prom), "") if t_prom else ""
        t_rw = first_ts(cg, t0, lambda r: new and r[4] == new) if new else None
        t_healthy = first_ts(cg, t_prom, lambda r: r[2] == "Cluster in healthy state" and r[3] == str(a.want_instances)) if t_prom else None
        t_notready = first_ts(cg, t0, lambda r: r[2] != "Cluster in healthy state")
        R["cnpg"] = {"old_primary": old, "new_primary": new or None, "phase_left_healthy_after_t0_s": rel(t_notready, t0),
                     "currentPrimary_changed_after_t0_s": rel(t_prom, t0), "rw_endpoint_is_new_primary_after_t0_s": rel(t_rw, t0),
                     "cluster_healthy_again_after_t0_s": rel(t_healthy, t0)}
    elif a.exp in ("redis-kill", "redis-partition"):
        rd = rows(f"{d}/state-redis.tsv")  # ts master
        old = a.old_master
        t_sw = first_ts(rd, t0, lambda r: r[1] and r[1] != old)
        R["redis"] = {"old_master": old, "sentinel_master_changed_after_t0_s": rel(t_sw, t0),
                      "new_master": next((r[1] for r in rd if r[0] == t_sw), None) if t_sw else None}
    elif a.exp == "kafka-kill":
        kf = rows(f"{d}/state-kafka.tsv")  # ts under_replicated offline
        ob = rows(f"{d}/state-outbox.tsv")  # ts unsent
        t_urp = first_ts(kf, t0, lambda r: r[1].isdigit() and int(r[1]) > 0)
        t_isr = first_ts(kf, t_urp, lambda r: r[1] == "0" and r[2] == "0") if t_urp else None
        peak = max((int(r[1]) for r in ob if r[0] >= t0 and r[1].isdigit()), default=None)
        t_peak = first_ts(ob, t0, lambda r: r[1].isdigit() and peak is not None and int(r[1]) == peak and peak > 0)
        t_ob0 = first_ts(ob, t_peak, lambda r: r[1] == "0") if t_peak else None
        R["kafka"] = {"under_replicated_first_seen_after_t0_s": rel(t_urp, t0), "isr_restored_after_t0_s": rel(t_isr, t0),
                      "outbox_unsent_peak": peak, "outbox_drained_after_t0_s": rel(t_ob0, t0)}
    json.dump(R, open(f"{d}/mttr.json", "w"), ensure_ascii=False, indent=1)
    print(json.dumps(R, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    sys.exit(main())
