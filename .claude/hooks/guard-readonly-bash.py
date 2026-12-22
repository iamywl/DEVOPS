#!/usr/bin/env python3
"""PreToolUse guard for Bash: keep gate-verifier read-only.

The verifier has no Edit/Write tools, but Bash can still mutate the repo and
the clusters. This guard blocks the commands that do. Exit 2 blocks the call
and returns stderr to the agent. Unparseable input is allowed (fail open).

Test:  echo '{"tool_input":{"command":"kubectl delete pod x"}}' | guard-readonly-bash.py
"""
import json
import re
import sys

RULES = [
    (r"\bgit\s+(-C\s+\S+\s+)?(commit|push|add|reset|checkout|switch|restore|merge|rebase|stash|tag|clean|rm|mv|apply|cherry-pick|revert)\b",
     "git 으로 작업 트리나 원격을 바꾸는 명령"),
    (r"\bkubectl\b[^|;&]*\s(delete|patch|edit|scale|annotate|label|replace|cordon|uncordon|drain|taint|set|autoscale|expose|cp)\b",
     "kubectl 변경 명령"),
    (r"\bkubectl\b[^|;&]*\srollout\s+(restart|undo|pause|resume)\b", "kubectl rollout 변경"),
    (r"\bkubectl\b[^|;&]*\s(apply|create|run)\b(?![^|;&]*--dry-run=(server|client))",
     "--dry-run 없는 kubectl apply/create/run (거부 실증은 --dry-run=server 로 한다)"),
    (r"\bkubectl\s+argo\s+rollouts\s+(promote|abort|retry|restart|undo|set)\b", "Argo Rollouts 변경"),
    (r"\bhelm\b[^|;&]*\s(install|upgrade|uninstall|rollback|delete)\b", "helm 변경 명령"),
    (r"\bterraform\b[^|;&]*\s(apply|destroy|import|taint|state\s+(rm|mv|push))\b", "terraform 변경 명령"),
    (r"\bansible-playbook\b(?![^|;&]*--(syntax-check|check|list-tasks|list-hosts))", "검사 옵션 없는 ansible-playbook"),
    (r"\bargocd\s+app\s+(sync|delete|set|rollback|terminate-op)\b", "ArgoCD 변경 명령"),
    (r"\bvault\s+(write|delete|kv\s+(put|delete|patch)|operator|secrets|auth|policy\s+write|lease\s+revoke)\b", "Vault 변경 명령"),
    (r"\btart\s+(run|stop|delete|clone|set|create|suspend)\b", "Tart VM 조작"),
    (r"infra/cluster/scripts/(up|stop|destroy|01-vms-up|02-ssh-bootstrap|03-k8s-bootstrap|04-cilium|05-addons|fix-clock|host-awake)\.sh",
     "클러스터 수명주기 스크립트"),
    (r"(infra/data-ha/scripts/(deploy|create-secrets)\.sh|infra/cicd/(push-images|pipeline)\.sh|infra/cicd/argocd/(build-snapshot|register-cluster)\.sh|observability/platform/install-platform\.sh|secops/vault/scripts/(configure|init-unseal|gen-tls|demo)\.sh|portfolio/(roles/)?build\.sh)",
     "배포·설치·산출물 재생성 스크립트"),
    (r"\bCONFIRM_(LOAD|CHAOS)=yes\b", "부하·카오스 실행 (재측정이 필요하면 FAIL 사유로 보고한다)"),
    (r"\bdocker\s+(push|rm|rmi|system\s+prune|compose\s+(up|down))\b", "docker 변경 명령"),
    (r"\b(rm|mv|cp|chmod|chown|ln|truncate|touch|mkdir)\s+(?![^|;&]*(/tmp/|/private/tmp/|\$TMPDIR|\$\(mktemp))", "임시 디렉토리 밖 파일 변경"),
    (r"\bsed\s+(-[a-zA-Z]*i|--in-place)", "sed -i 제자리 수정"),
    (r"\btee\s+(?!-a\s+/tmp/|/tmp/|/private/tmp/|/dev/)", "임시 디렉토리 밖으로 tee"),
]

REDIRECT = re.compile(r"(?<![0-9&>=<-])>>?\s*([A-Za-z_.~$/\"'][^\s;|&)]*)")
SAFE_TARGETS = ("/dev/", "/tmp/", "/private/tmp/", "$TMP", "\"$TMP", "\"/tmp/", "'/tmp/", "\"/private/tmp/")


def strip_heredocs(command: str) -> str:
    return re.sub(r"<<-?\s*['\"]?(\w+)['\"]?.*?\n\1\b", "", command, flags=re.S)


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except Exception:
        return 0
    command = (event.get("tool_input") or {}).get("command") or ""
    if not command:
        return 0
    command = strip_heredocs(command)

    reason = None
    for pattern, label in RULES:
        if re.search(pattern, command):
            reason = label
            break
    if reason is None:
        for match in REDIRECT.finditer(command):
            target = match.group(1)
            if not target.startswith(SAFE_TARGETS):
                reason = f"임시 디렉토리 밖으로 출력 리다이렉트 ({target})"
                break
    if reason is None:
        return 0

    sys.stderr.write(
        f"차단: gate-verifier 는 읽기 전용이다. 걸린 규칙: {reason}\n"
        "관측만 하는 명령으로 바꾸거나(임시 출력은 /tmp), 이 검증이 변경 없이는 불가능하면 "
        "해당 항목을 '미검증' 으로 두고 사유를 보고한다.\n"
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
