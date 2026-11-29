#!/usr/bin/env bash
# Step 12: read-only post-deployment verification.
#
# Usage: post-deploy-check.sh --namespace <ns> --release <name>[:<health-path>]...
#          [--dependency <from>:<to>:<port>:<path>]... [--ingress-url https://host/path]...
#          [--timeout 180s] [--restart-threshold 3] [--report <file.md>]
# Release names are the Helm release names (the chart names Deployment/Service after them).
# Exit: 0 healthy, 1 one or more checks failed.
set -euo pipefail
. "$(dirname "$0")/_env.sh"

NS="${AKS_NAMESPACE:-}"; TIMEOUT="180s"; RESTARTS=3; REPORT=""
RELEASES=(); DEPS=(); INGRESS=()
while [ $# -gt 0 ]; do
  case "$1" in
    --namespace) NS="$2"; shift 2 ;;
    --release) RELEASES+=("$2"); shift 2 ;;
    --dependency) DEPS+=("$2"); shift 2 ;;
    --ingress-url) INGRESS+=("$2"); shift 2 ;;
    --timeout) TIMEOUT="$2"; shift 2 ;;
    --restart-threshold) RESTARTS="$2"; shift 2 ;;
    --report) REPORT="$2"; shift 2 ;;
    *) err "unknown arg $1"; exit 64 ;;
  esac
done
[ -n "$NS" ] && [ ${#RELEASES[@]} -gt 0 ] || { err "usage: post-deploy-check.sh --namespace ns --release name[:/health]..."; exit 64; }
have kubectl || { err "kubectl required"; exit 64; }

errors=0; warns=0; LINES=()
rec() { LINES+=("| $2 | $3 | $1 | $4 |"); log "[$1] $2 $3 $4"; }
fail() { rec FAIL "$@"; errors=$((errors+1)); }
warn() { rec WARN "$@"; warns=$((warns+1)); }
pass() { rec PASS "$@"; }

for item in "${RELEASES[@]}"; do
  r="${item%%:*}"; hp=""; [ "$item" != "$r" ] && hp="${item#*:}"
  sel="app.kubernetes.io/instance=$r"

  if kubectl rollout status "deployment/$r" -n "$NS" --timeout "$TIMEOUT" >/dev/null 2>&1; then
    pass "$r" rollout "deployment/$r rolled out"
  else
    fail "$r" rollout "rollout did not complete within $TIMEOUT"
  fi

  pods="$(kubectl get pods -n "$NS" -l "$sel" -o json 2>/dev/null || echo '{"items":[]}')"
  summary="$(printf '%s' "$pods" | "$PY" -c 'import json,sys
items=json.load(sys.stdin).get("items",[])
total=len(items); ready=0; restarts=0; reasons=set(); images=set()
for p in items:
    cs=p.get("status",{}).get("containerStatuses",[]) or []
    if cs and all(c.get("ready") for c in cs): ready+=1
    for c in cs:
        restarts+=c.get("restartCount",0); images.add(c.get("image",""))
        w=(c.get("state",{}) or {}).get("waiting") or {}
        if w.get("reason"): reasons.add(w["reason"])
print("%d %d %d %s %s" % (total, ready, restarts, ",".join(sorted(reasons)) or "-", ",".join(sorted(images)) or "-"))')"
  set -- $summary
  total=$1; ready=$2; rs=$3; reasons=$4; images=$5
  if [ "$total" -eq 0 ]; then fail "$r" pods "no pods found for $sel"
  elif [ "$ready" -lt "$total" ]; then fail "$r" pods "$ready/$total ready (waiting: $reasons)"
  else pass "$r" pods "$ready/$total ready; image $images"; fi
  if [ "$rs" -gt "$RESTARTS" ]; then fail "$r" restarts "$rs restarts (> $RESTARTS)"
  elif [ "$rs" -gt 0 ]; then warn "$r" restarts "$rs restarts"
  else pass "$r" restarts "0 restarts"; fi

  eps="$(kubectl get endpoints "$r" -n "$NS" -o json 2>/dev/null | "$PY" -c 'import json,sys
d=json.load(sys.stdin); print(sum(len(s.get("addresses",[]) or []) for s in d.get("subsets",[]) or []))' 2>/dev/null || echo 0)"
  [ "$eps" -gt 0 ] && pass "$r" service "$eps ready endpoint(s)" || fail "$r" service "service has no ready endpoints"

  if [ -n "$hp" ]; then
    if kubectl get --raw "/api/v1/namespaces/$NS/services/$r:http/proxy$hp" >/dev/null 2>&1; then
      pass "$r" health "GET $hp OK"
    else
      fail "$r" health "GET $hp failed"
    fi
  fi

  errs="$(kubectl logs -n "$NS" -l "$sel" --all-containers --tail=200 2>/dev/null | grep -ciE 'error|exception|fatal|panic' || true)"
  [ "${errs:-0}" -gt 0 ] && warn "$r" logs "$errs error-like lines in last 200 log lines" || pass "$r" logs "no error-like lines"

  ing="$(kubectl get ingress -n "$NS" -l "$sel" -o json 2>/dev/null | "$PY" -c 'import json,sys
items=json.load(sys.stdin).get("items",[])
if not items: print("none")
else:
    i=items[0]; lb=(i.get("status",{}).get("loadBalancer",{}).get("ingress") or [{}])[0]
    print((lb.get("ip") or lb.get("hostname") or "pending"))' 2>/dev/null || echo none)"
  case "$ing" in none) ;; pending) warn "$r" ingress "ingress has no address yet" ;; *) pass "$r" ingress "address $ing" ;; esac
done

for d in ${DEPS[@]+"${DEPS[@]}"}; do
  IFS=: read -r from to port path <<EOF
$d
EOF
  url="http://$to:$port$path"
  if kubectl exec -n "$NS" "deploy/$from" -- sh -c "wget -q -T 5 -O /dev/null '$url' || curl -fsS -m 5 -o /dev/null '$url'" >/dev/null 2>&1; then
    pass "$from->$to" connectivity "$url reachable"
  else
    fail "$from->$to" connectivity "$url not reachable from $from (or no wget/curl in image)"
  fi
done

for u in ${INGRESS[@]+"${INGRESS[@]}"}; do
  code="$(curl -sk -o /dev/null -w '%{http_code}' -m 10 "$u" || echo 000)"
  case "$code" in 2*|3*) pass ingress external "$u -> $code" ;; *) fail ingress external "$u -> $code" ;; esac
done

if [ -n "$REPORT" ]; then
  mkdir -p "$(dirname "$REPORT")"
  {
    echo "# Post-deployment validation ($NS)"; echo
    echo "Generated: $(date -u +%Y-%m-%dT%H:%M:%SZ)"; echo
    echo "| Component | Check | Result | Detail |"; echo "|---|---|---|---|"
    printf '%s\n' "${LINES[@]}"
    echo; echo "Result: $([ $errors -eq 0 ] && echo HEALTHY || echo UNHEALTHY) (failures=$errors warnings=$warns)"
  } > "$REPORT"
  log "REPORT: $REPORT"
fi
if [ $errors -gt 0 ]; then log "RESULT: FAIL failures=$errors warnings=$warns"; exit 1; fi
log "RESULT: PASS failures=0 warnings=$warns"
