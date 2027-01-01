# AGENTS.md

## Environment & Tooling

- **Tool Management**: Use `mise` to manage all tools (kubectl, kustomize, flux, helm, talosctl, task, sops, age, yq, etc.).
- **Secrets**: Managed via **SOPS** + **age**. The key is `age.key`. `SOPS_AGE_KEY_FILE` is set in `.mise.toml`.

## Infrastructure Patterns

- **Managed Databases**: Dragonfly instances use the `dragonfly` Helm chart from `mirceanton/helm-charts`; CNPG/Postgres instances are typically injected via Kustomize components in `app.ks.yaml`.
- **Configuration**: Use Flux `postBuild` variables within `app.ks.yaml` to configure these components.

## Key Tasks

- **Linting**: Use `task lint:check` to verify or `task lint` to auto-fix.
- **SOPS**: Use `task sops:encrypt` or `task sops:decrypt` for managing secrets.

## Repository Structure

This repository manages the home cluster.

- `apps/`: FluxCD resources for that cluster (organized by domain, typically with `kustomization.yaml` and an `app/` sub-directory). This is the cluster's Flux sync path.
- `bootstrap/`: Cluster bootstrapping (Helmfile).
- `components/`: Reusable Kustomize components, used by applications.
- `talos/`: Talos Linux configuration (`talstomize.yaml` + `patches/`).
- `.scripts/`: Operational scripts (SOPS, VolSync).
- `.agents/skills/`: Step-by-step skills for common tasks. Read the relevant skill before starting.

## Skills

- **Deploy a new app**: `.agents/skills/deploy-app.md` — adds a new application to the cluster using the bjw-s-labs app-template chart.
- **Unlock a stuck VolSync backup**: `.agents/skills/volsync-unlock.md` — clears a stale restic repo lock (usually from apiserver flakiness killing the mover pod mid-`forget`) that otherwise loops backup Jobs forever.

## Critical Operational Notes

- **Secrets**: Always ensure secrets are encrypted before committing.
- **Validation**: Run `task lint:check` before submitting changes.

## App access control (Keycloak)

Every Keycloak-backed app can be restricted to chosen users. Each app has a client role `access`; one `KeycloakGroup`
per namespace bundles the `access` role of every app in it; Mircea assigns users to groups in the Keycloak UI.

- Add `components/keycloak-access/` and `KEYCLOAK_ACCESS_GROUP: <group>` to the app's `app.ks.yaml`, and make it depend
  on `keycloak-homelab` in `security-system`.
- The group lives in `apps/<namespace>/keycloak-group.yaml` and is included in the namespace-level kustomization.
  Install the Keycloak operator CRDs from `bootstrap/crds/helmfile.yaml` before Flux reconciles a fresh cluster.
  The prune-disabled annotation preserves group resources and memberships when Flux ownership changes.
- Enforcement: apps behind `components/oidc` are checked at the gateway (`resource_access.<app>.roles` in the access
  token). Native-OIDC apps check the `groups` claim where the app can deny login (Grafana, Home Assistant).
- Access is the client role; the group only grants it. Full flow, resource names and checklists:
  `.agents/skills/keycloak-access.md`.

## Dashboard catalogue

App clients are hidden from the dashboard by default. Opt user-facing applications in with `KEYCLOAK_DASHBOARD_ENABLED: '"true"'` (the embedded quotes preserve the Keycloak string attribute through Flux substitution). The shared client component writes `dashboard.enabled` and `dashboard.icon` (from `KEYCLOAK_DASHBOARD_ICON`); these affect presentation only. Leave service clients and the dashboard itself hidden. When patching client attributes, patch individual keys so visibility metadata is retained.
