# Substrate

Agent Substrate runtime: gVisor sandbox workers (atelet), the actor API
(control plane), egress credential injection and snapshot storage. Everything
Substrate needs lives in `substrate-system`, including its own CNPG database
(via `components/cnpg`) and its durable identity pools (`identity/`).

## Layout

One folder per component:

- `crds/` — Substrate CRDs (kept on uninstall via postRenderer).
- `atelet/` — the gVisor sandbox worker daemon.
- `control-plane/` — the actor API chart, its authentication config and the
  ingress network policy.
- `identity/` — SOPS-encrypted actor-id and egress-mitm CA/JWT pools.
- `storage/` — snapshot-storage credentials shared by atelet and the
  control-plane plugin.

The dedicated CNPG cluster comes from `components/cnpg` (wired in `app.ks.yaml`);
`cnpg-patch.yaml` at the app root marks the durable database resources
`prune: disabled`. Both migrations and runtime use the CNPG-generated
`substrate-postgres-app` owner — no custom roles, bootstrap SQL or externally
sourced passwords.

## Storage

Snapshots use the dedicated `kagent-snapshots` Garage bucket with a scoped
read/write key from the `Kagent Substrate Snapshot Storage` 1Password item
(`substrate-snapshot-storage` Secret). Both storage clients use `us-east-1`
and path-style S3 access; keep the atelet values and the control-plane plugin
env consistent. Harnesses store snapshots under `s3://kagent-snapshots/kagent/`.

## Identity

`identity/` holds the SOPS-encrypted actor-id and egress-mitm CA/JWT pools;
they are annotated `prune: disabled` and must never be regenerated on
reconcile. The pod-certificate signer they pair with runs separately as
`substrate-podcert` in `podcertificate-controller-system`.

## Upstream chart gaps (postRenderers)

One patch in `control-plane/helm-release.yaml` works around a verified 1.0.1
chart gap: the unconditional cluster-wide Secret-reader ClusterRoleBinding is
deleted (per-agent namespaced grants live with each agent in `ai-agents`).
Re-check it on every chart upgrade.

## Boundary

The kagent controller in `ai-system` is the only ingress caller allowed to reach the
ate API (`control-plane/network-policy.yaml`), authenticated by its SPIFFE
identity. The credential provider's `namespacePolicies` confine Secret reads
to `ai-agents`, and only to Secrets explicitly granted per agent.
