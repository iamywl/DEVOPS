#!/usr/bin/env python3
"""Argo Rollouts 카나리 드릴 (prod catalog-search-service).

Usage: infra/cicd/argo-rollouts/drill.py <normal|bad|restore> <tag> [outdir]
  normal   파드 템플릿에 무해한 어노테이션을 추가 -> 정상 카나리 (20% -> 50% -> 100%)
  bad      컨테이너에 SERVER_SERVLET_CONTEXT_PATH=/drill-broken 추가 -> 파드는 Ready(관리포트 8081 정상)지만
           API(/api/catalog/events)는 404 -> 분석 실패 -> 자동 abort/롤백.  (앱 코드 변경 없음)
  unbad    bad 로 추가한 env 를 제거 (stable 템플릿과 같아지므로 Rollout 은 즉시 Healthy; 반복 측정 사이 재무장용)
  restore  git(overlay) 상태로 되돌린다 (kubectl apply -k overlays/prod)
측정: 1초 간격 폴링(kubectl json) + 게이트웨이 1초 간격 호출(probe-gateway.sh). 시각은 모두 이 호스트의 epoch(ms).
"""
import json, os, subprocess, sys, time, datetime

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
KUBECONFIG = os.environ.get("KUBECONFIG", f"{REPO}/infra/cluster/kubeconfig/prod.yaml")
ENV = dict(os.environ, KUBECONFIG=KUBECONFIG)
NS, NAME = "ticketing", "catalog-search-service"


def kc(*args, check=True):
    r = subprocess.run(["kubectl", *args], capture_output=True, text=True, env=ENV)
    if check and r.returncode:
        raise RuntimeError(f"kubectl {' '.join(args)}: {r.stderr.strip()}")
    return r.stdout


def kj(*args):
    return json.loads(kc(*args, "-o", "json"))


def now_ms():
    return int(time.time() * 1000)


def fmt(ms):
    return datetime.datetime.fromtimestamp(ms / 1000).strftime("%H:%M:%S.") + f"{ms % 1000:03d}"


MIN_AR_REV = 0  # 드릴 시작 시점에 이미 존재하던 AnalysisRun 의 최대 revision (이름 접미사)


def ar_rev(a):
    try:
        return int(a["metadata"]["name"].rsplit("-", 1)[1])
    except ValueError:
        return 0


def snapshot():
    ro = kj("-n", NS, "get", "rollout", NAME)
    st = ro.get("status", {})
    pods = kj("-n", NS, "get", "pods", "-l", f"app.kubernetes.io/name={NAME}")["items"]
    stable = st.get("stableRS", "")
    cur = st.get("currentPodHash", "")
    ars = kj("-n", NS, "get", "analysisrun")["items"]
    # 현재 리비전(currentPodHash)의 AnalysisRun 만 본다: 이름이 <rollout>-<hash>-<revision>
    ars = [a for a in ars if a["metadata"]["name"].startswith(f"{NAME}-{cur}-") and ar_rev(a) > MIN_AR_REV]
    ars.sort(key=lambda a: a["metadata"]["creationTimestamp"])
    ar = ars[-1] if ars else None

    def ready(p):
        if p["metadata"].get("deletionTimestamp"):
            return False
        return any(c["type"] == "Ready" and c["status"] == "True" for c in p.get("status", {}).get("conditions", []))

    st_pods = [p for p in pods if p["metadata"]["labels"].get("rollouts-pod-template-hash") == stable]
    ca_pods = [p for p in pods if p["metadata"]["labels"].get("rollouts-pod-template-hash") != stable]
    return {
        "t": now_ms(), "phase": st.get("phase", ""), "abort": bool(st.get("abort")), "stableRS": stable, "currentRS": cur,
        "step": st.get("currentStepIndex"), "ar": (ar or {}).get("status", {}).get("phase", ""),
        "ar_name": (ar or {}).get("metadata", {}).get("name", ""),
        "stable_ready": sum(1 for p in st_pods if ready(p)), "stable_total": len(st_pods),
        "canary_total": len(ca_pods), "canary_ready": sum(1 for p in ca_pods if ready(p)),
        "want": ro["spec"].get("replicas"), "message": st.get("message", ""),
    }


def main():
    mode, tag = sys.argv[1], sys.argv[2]
    out = sys.argv[3] if len(sys.argv) > 3 else f"{REPO}/docs/evidence/phase3/cicd"
    os.makedirs(out, exist_ok=True)
    pre = f"{out}/drill-{tag}"
    global MIN_AR_REV
    MIN_AR_REV = max([ar_rev(a) for a in kj("-n", NS, "get", "analysisrun")["items"]] or [0])
    s0 = snapshot()
    if s0["phase"] != "Healthy" and mode != "unbad":
        sys.exit(f"Rollout 이 Healthy 가 아님: {s0['phase']} {s0['message']}")
    probe = subprocess.Popen([f"{REPO}/infra/cicd/argo-rollouts/probe-gateway.sh", f"{pre}-gateway.log"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(3)
    log = open(f"{pre}-poll.csv", "w")
    log.write("epoch_ms,phase,abort,step,analysis,stableRS,currentRS,stable_ready,canary_total,canary_ready\n")

    t0 = now_ms()
    print(f"[{tag}] mode={mode} T0(patch)={fmt(t0)} initial stableRS={s0['stableRS']}", flush=True)
    if mode == "normal":
        patch = [{"op": "add", "path": "/spec/template/metadata/annotations/drill.ticketing~1revision", "value": tag}]
        kc("-n", NS, "patch", "deployment", NAME, "--type=json", "-p", json.dumps(patch))
    elif mode == "bad":
        patch = [{"op": "add", "path": "/spec/template/spec/containers/0/env/-",
                  "value": {"name": "SERVER_SERVLET_CONTEXT_PATH", "value": "/drill-broken"}}]
        kc("-n", NS, "patch", "deployment", NAME, "--type=json", "-p", json.dumps(patch))
    elif mode == "unbad":
        d = kj("-n", NS, "get", "deployment", NAME)
        env = d["spec"]["template"]["spec"]["containers"][0]["env"]
        idx = [i for i, e in enumerate(env) if e["name"] == "SERVER_SERVLET_CONTEXT_PATH"][0]
        kc("-n", NS, "patch", "deployment", NAME, "--type=json", "-p",
           json.dumps([{"op": "remove", "path": f"/spec/template/spec/containers/0/env/{idx}"}]))
    elif mode == "restore":
        # kubectl apply 는 last-applied 에 없던 필드(드릴이 patch 로 넣은 어노테이션)를 지우지 못하므로 먼저 명시적으로 제거한다
        d = kj("-n", NS, "get", "deployment", NAME)
        if "drill.ticketing/revision" in d["spec"]["template"]["metadata"].get("annotations", {}):
            kc("-n", NS, "patch", "deployment", NAME, "--type=json", "-p",
               json.dumps([{"op": "remove", "path": "/spec/template/metadata/annotations/drill.ticketing~1revision"}]))
        kc("apply", "-k", f"{REPO}/infra/k8s/overlays/prod")
    else:
        sys.exit("mode?")
    t_patched = now_ms()
    print(f"[{tag}] patch applied at {fmt(t_patched)} (+{t_patched - t0} ms)", flush=True)

    rows, detect, back_stable, back_clean, first_canary_ready, done_at, snap_taken = [], None, None, None, None, None, False
    last_key = None
    deadline = time.time() + 420
    while time.time() < deadline:
        s = snapshot()
        if mode == "bad" and s["currentRS"] == s0["currentRS"]:
            # 아직 컨트롤러가 새 리비전을 인식하기 전 — 이전 리비전의 AnalysisRun/abort 상태가 보이므로 무시
            s["ar"], s["abort"] = "", False
        rows.append(s)
        log.write(f"{s['t']},{s['phase']},{s['abort']},{s['step']},{s['ar']},{s['stableRS']},{s['currentRS']},"
                  f"{s['stable_ready']},{s['canary_total']},{s['canary_ready']}\n"); log.flush()
        key = (s["phase"], s["abort"], s["step"], s["ar"], s["stable_ready"], s["canary_total"], s["canary_ready"])
        if key != last_key:
            print(f"[{tag}] {fmt(s['t'])} phase={s['phase']} abort={s['abort']} step={s['step']} analysis={s['ar'] or '-'} "
                  f"stable_ready={s['stable_ready']}/{s['want']} canary_pods={s['canary_total']}(ready {s['canary_ready']})", flush=True)
            last_key = key
        if first_canary_ready is None and s["canary_ready"] > 0:
            first_canary_ready = s["t"]
        if mode == "bad":
            if detect is None and (s["ar"] == "Failed" or s["abort"]):
                detect = s["t"]
                with open(f"{pre}-at-detect-rollout-get.txt", "w") as f:
                    f.write(subprocess.run(["kubectl", "argo", "rollouts", "get", "rollout", NAME, "-n", NS, "--no-color"],
                                           capture_output=True, text=True, env=ENV).stdout)
            if detect and back_stable is None and s["stable_ready"] >= s["want"]:
                back_stable = s["t"]
            if detect and back_clean is None and s["stable_ready"] >= s["want"] and s["canary_total"] == 0:
                back_clean = s["t"]
            if back_clean and done_at is None:
                done_at = s["t"]
            if done_at and s["t"] - done_at > 15000:
                break
        else:  # normal / restore: 새 리비전이 stable 이 되고 Healthy (unbad: stable 이 바뀌지 않으므로 Healthy 만 확인)
            if done_at is None and s["phase"] == "Healthy" and (s["stableRS"] != s0["stableRS"] or mode == "unbad") and s["canary_total"] == 0:
                done_at = s["t"]
            if done_at and s["t"] - done_at > 10000:
                break
        time.sleep(0.5)
    probe.terminate(); probe.wait()
    with open(f"{pre}-rollout-get-final.txt", "w") as f:
        f.write(subprocess.run(["kubectl", "argo", "rollouts", "get", "rollout", NAME, "-n", NS, "--no-color"],
                               capture_output=True, text=True, env=ENV).stdout)
    with open(f"{pre}-events.txt", "w") as f:
        f.write(kc("-n", NS, "get", "events", "--sort-by=.lastTimestamp",
                   "--field-selector", f"involvedObject.kind!=HorizontalPodAutoscaler", check=False))
    with open(f"{pre}-analysisruns.yaml", "w") as f:
        f.write(kc("-n", NS, "get", "analysisrun", "-o", "yaml", check=False))
    with open(f"{pre}-probe-job-logs.txt", "w") as f:
        f.write(kc("-n", NS, "logs", "-l", "app.kubernetes.io/name=catalog-canary-probe", "--tail=5", "--prefix", "--ignore-errors", check=False))

    gw = [l.split() for l in open(f"{pre}-gateway.log") if len(l.split()) == 3]
    gw = [(int(a), b, float(c)) for a, b, c in gw]
    end = back_clean or done_at or now_ms()
    win = [g for g in gw if t0 <= g[0] <= end]
    bad_w = [g for g in win if g[1] != "200"]
    codes = {}
    for g in win:
        codes[g[1]] = codes.get(g[1], 0) + 1
    summ = {"tag": tag, "mode": mode, "T0": fmt(t0), "first_canary_ready": fmt(first_canary_ready) if first_canary_ready else None,
            "gateway_total_in_window": len(win), "gateway_non200_in_window": len(bad_w), "codes": codes,
            "gateway_total_all": len(gw), "gateway_non200_all": sum(1 for g in gw if g[1] != "200")}
    if mode == "bad":
        summ.update({"analysis_failed_observed": fmt(detect) if detect else None,
                     "stable_full_ready": fmt(back_stable) if back_stable else None,
                     "recovered_canary_gone": fmt(back_clean) if back_clean else None,
                     "sec_detect_to_stable_full": round((back_stable - detect) / 1000, 1) if detect and back_stable else None,
                     "sec_detect_to_canary_gone": round((back_clean - detect) / 1000, 1) if detect and back_clean else None,
                     "sec_deploy_to_detect": round((detect - t0) / 1000, 1) if detect else None,
                     "sec_deploy_to_recovered": round((back_clean - t0) / 1000, 1) if back_clean else None})
    else:
        summ.update({"promoted_healthy": fmt(done_at) if done_at else None,
                     "sec_total": round((done_at - t0) / 1000, 1) if done_at else None})
    json.dump(summ, open(f"{pre}-summary.json", "w"), ensure_ascii=False, indent=1)
    print(json.dumps(summ, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
