#!/usr/bin/env bash
# One-shot cluster bootstrap: renders the HelmReleases already defined in apps/ with
# `flate` and applies them with kubectl, so versions and values have a single source of truth.
#
#   bootstrap.sh crds   - pre-install CRDs that would otherwise deadlock the first Flux sync
#   bootstrap.sh apps   - cilium -> flux-operator -> flux-instance (Flux then takes over)
#   bootstrap.sh        - both, CRDs first
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

APPLY=(kubectl apply --server-side --force-conflicts -f -)

# flate omits Secrets and CRDs by default. Cilium's chart generates TLS Secrets and the
# flux-operator chart ships its CRDs, so render everything (empty --skip-kinds).
render() { # <name> <namespace>
  flate build hr "$1" -n "$2" --no-progress --skip-kinds=
}

crds() {
  local release
  for release in envoy-gateway keda grafana-operator kube-prometheus-stack; do
    echo ">> CRDs: ${release}"
    # CRDs only; --only-kinds takes precedence over the default --skip-kinds.
    flate build hr "$release" --no-progress --only-kinds CustomResourceDefinition | "${APPLY[@]}"
  done
  kubectl wait --for=condition=Established crd --all --timeout=120s
}

apps() {
  echo ">> cilium"
  render cilium kube-system | "${APPLY[@]}"
  kubectl -n kube-system rollout status daemonset/cilium --timeout=600s
  kubectl -n kube-system rollout status deployment/cilium-operator --timeout=600s

  echo ">> flux-operator"
  kubectl create namespace flux-system --dry-run=client -o yaml | kubectl apply -f -
  render flux-operator flux-system | "${APPLY[@]}"
  kubectl wait --for=condition=Established crd/fluxinstances.fluxcd.controlplane.io --timeout=120s
  kubectl -n flux-system rollout status deployment/flux-operator --timeout=300s

  echo ">> flux-instance"
  render flux-instance flux-system | "${APPLY[@]}"
}

case "${1:-all}" in
  crds) crds ;;
  apps) apps ;;
  all) crds && apps ;;
  *) echo "usage: $0 [crds|apps|all]" >&2; exit 2 ;;
esac
