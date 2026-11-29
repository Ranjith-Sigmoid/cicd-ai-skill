#!/usr/bin/env bash
# Blocks shell commands that provision/destroy infrastructure or delete cluster
# resources. Two ways to use it:
#   guard-command.sh "<command>"          -> exit 2 + reason if blocked, else 0
#   As a Claude Code PreToolUse hook on Bash (reads the hook JSON on stdin);
#   exit 2 makes Claude Code block the call and show the reason to the model.
set -euo pipefail
. "$(dirname "$0")/_env.sh"

if [ $# -gt 0 ]; then
  CMD="$*"
else
  CMD="$("$PY" -c 'import json,sys
try: print(json.load(sys.stdin).get("tool_input",{}).get("command",""))
except Exception: print("")')"
fi

block() {
  err "BLOCKED by aks-cicd-skill guard: $1."
  err "This skill works on an existing AKS cluster only and never runs this itself."
  err "If the user really wants it, they must run it themselves outside this session."
  exit 2
}
c="$(printf '%s' "$CMD" | tr '\n' ' ')"
echo "$c" | grep -Eq '\baz +aks +create\b'                                   && block "creating an AKS cluster"
echo "$c" | grep -Eq '\baz +aks +(delete|stop|update|scale|upgrade|rotate-certs)\b' && block "changing/deleting AKS infrastructure"
echo "$c" | grep -Eq '\baz +aks +nodepool +(add|delete|update|scale|upgrade)\b' && block "changing AKS node pools"
echo "$c" | grep -Eq '\baz +group +(create|delete)\b'                          && block "creating/deleting a resource group"
echo "$c" | grep -Eq '\baz +acr +(create|delete)\b'                            && block "creating/deleting a container registry"
echo "$c" | grep -Eq '\baz +role +assignment +(create|delete)\b'               && block "changing Azure RBAC"
echo "$c" | grep -Eq '\baz +deployment +(group|sub|mg|tenant) +(create|delete)\b' && block "deploying ARM/Bicep infrastructure"
echo "$c" | grep -Eq '\bterraform +(apply|destroy)\b'                          && block "applying Terraform"
echo "$c" | grep -Eq '\bkubectl +delete +(ns|namespace|namespaces)\b'         && block "deleting a namespace"
echo "$c" | grep -Eq '\bkubectl +delete\b.*(--all\b|-A\b|--all-namespaces)'   && block "bulk-deleting Kubernetes resources"
echo "$c" | grep -Eq '\bhelm +(uninstall|delete)\b'                            && block "uninstalling a Helm release"
echo "$c" | grep -Eq '\bkubectl +(create|apply)\b.*\b(clusterrole|clusterrolebinding)\b' && block "creating cluster-wide RBAC"
exit 0
