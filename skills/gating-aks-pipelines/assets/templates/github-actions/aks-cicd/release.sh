#!/usr/bin/env bash
# Helm rolling release of every service in $MATRIX to the existing AKS namespace.
# Called by the deploy-dev and promote jobs in .github/workflows/ci-cd.yml after
# azure/login (OIDC) and aks-set-context. Reads no secrets.
#
# Env: TARGET_ENV, MATRIX (JSON from plan.py), ACR_NAME, AKS_NAMESPACE
#      CHART (default deploy/chart), VALUES (default deploy/values)
set -euo pipefail
: "${TARGET_ENV:?}" "${MATRIX:?}" "${ACR_NAME:?}" "${AKS_NAMESPACE:?}"
CHART="${CHART:-deploy/chart}"
VALUES="${VALUES:-deploy/values}"
SUMMARY="${GITHUB_STEP_SUMMARY:-/dev/stdout}"

services="$(printf '%s' "$MATRIX" | python3 -c 'import json,sys; [print(s["name"], s["image"], s["tag"]) for s in json.load(sys.stdin)]')"
[ -n "$services" ] || { echo "nothing to release"; exit 0; }

# Pre-checks: namespace, permissions, images built and scanned by CI.
kubectl get namespace "$AKS_NAMESPACE" -o name >/dev/null \
  || { echo "::error::namespace $AKS_NAMESPACE does not exist"; exit 1; }
for res in deployments services configmaps; do
  [ "$(kubectl auth can-i create "$res" -n "$AKS_NAMESPACE")" = yes ] \
    || { echo "::error::cannot create $res in $AKS_NAMESPACE"; exit 1; }
done
while read -r _ image tag; do
  az acr repository show --name "$ACR_NAME" --image "$image:$tag" -o none \
    || { echo "::error::$image:$tag is not in $ACR_NAME. Run the workflow with environment 'none' to build it."; exit 1; }
done <<< "$services"

# Rolling update per service; --atomic rolls a failed release back to its previous revision.
{ echo "## Release to $TARGET_ENV"; echo "| Service | Image | Result |"; echo "|---|---|---|"; } >> "$SUMMARY"
status=0
while read -r name image tag; do
  args=(-f "$VALUES/$name.yaml")
  if [ -f "$VALUES/$name.$TARGET_ENV.yaml" ]; then args+=(-f "$VALUES/$name.$TARGET_ENV.yaml"); fi
  if helm upgrade --install "$name" "$CHART" -n "$AKS_NAMESPACE" "${args[@]}" \
       --set image.registry="$ACR_NAME.azurecr.io" --set image.repository="$image" --set image.tag="$tag" \
       --wait --timeout 10m --atomic --history-max 10; then
    echo "| $name | $image:$tag | released |" >> "$SUMMARY"
  else
    echo "| $name | $image:$tag | FAILED (rolled back) |" >> "$SUMMARY"
    status=1
  fi
done <<< "$services"

# Post-release verification: rollout complete and ready endpoints.
while read -r name _ _; do
  kubectl rollout status "deployment/$name" -n "$AKS_NAMESPACE" --timeout 120s || status=1
  eps="$(kubectl get endpoints "$name" -n "$AKS_NAMESPACE" -o jsonpath='{.subsets[*].addresses[*].ip}')"
  [ -n "$eps" ] || { echo "::error::$name has no ready endpoints"; status=1; }
done <<< "$services"
exit "$status"
