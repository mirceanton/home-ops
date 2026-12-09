# Cluster Doctor agent

Cluster diagnostician for the Flux-managed homelab: reconciliation state,
Kubernetes events and logs, Grafana metrics/dashboards/alerts. Ports the
diagnostic half of the Hermes `gitops-engineer` persona and runs on the same
model, `deepseek-v4.1-flash`, through the LLM gateway. Part of the gitops
domain-agent team (cluster-doctor, repo-engineer, infra, tasks); a coordinator
may later delegate to it over A2A or the controller's `invoke_agent` MCP tool.

It runs on the Substrate platform (`apps/substrate-system/substrate`) and lives
in `ai-agents`: the WorkerPool's worker pods run here, the kagent controller in
`ai-system` watches this namespace, and Substrate's credential provider may read
only Secrets here that are explicitly granted per agent. The
`kagent.dev/worker-pool-namespace` label must match this namespace.

## Tools

45 tools (~16k tokens of schema), curated from Flux (17 upstream) and Grafana
(81 upstream):

- **Flux reads (free, 10):** instance state, API versions, events, logs,
  metrics, resources, docs search/read, resource trace, manifest diff.
- **Flux reconciliation control (approval-gated, 3):** reconcile, resume,
  suspend.
- **Grafana reads (free, 25):** Prometheus and Loki queries (incl. histogram,
  patterns, stats, label discovery, label analysis), dashboard search/read/
  summary/panel queries, datasources list/health, alert rules/silences/groups
  reads, annotations, deeplinks, panel images, Grafana docs search/read.
- **utils (free, 5):** clock, period resolution, date math, exact calculator
  (shared `mcp.utils` role).
- **Exa (free, 2):** `web_search_exa`, `web_fetch_exa` for error and docs
  research. Roles defined in `apps/ai-agents/kagent-streamarr`; mapped here.

Deliberately not granted (doctrine: Git is the only source of truth):
`flux_apply_kubernetes_manifest`, `flux_patch_kubernetes_resource`,
`flux_delete_kubernetes_resource`, `flux_install_flux_instance`. Fixes leave
this agent as a written plan for the repo-engineer agent or Mircea. Also
excluded: all Grafana writes (dashboards, alerts, annotations, incidents,
oncall, datasources, plugins, snapshots, provisioning), Tempo/Pyroscope
queries, and the generic `grafana_grafana_api_request` escape hatch. Add later
if needed. The broad `mcp.flux`/`mcp.grafana` roles are intentionally absent.

The `cd-utils`/`cd-exa` RemoteMCPServers are per-agent copies because the
shared `utils`/`exa` servers in this namespace carry other agents' tokens.

## Identity and tokens

Per-tool `tool.flux.*` and `tool.grafana.*` KeycloakRoles plus mappings (this
app owns the flux role definitions; `kagent-repo-engineer` maps the same realm
roles by name), the `model.deepseek-v4.1-flash` client role, and the shared
utils/Exa mappings. The token generator follows the existing pattern: a
24-hour Keycloak access token refreshed every 12 hours. The model receives the
raw token; MCP receives a Bearer header. The Keycloak client, password
generator and token Secrets are annotated `prune: disabled` so a rollback of
this app does not destroy the identity.

Token/role race: a freshly minted token can predate the role mappings. After
first apply (or role changes), force a refresh:
`kubectl annotate externalsecret -n ai-agents kagent-cluster-doctor-token force-sync=$(date +%s) --overwrite`.

Keycloak operator gotcha: role `definition.description` values must not contain
commas (the operator builds invalid JSON and the role fails with 400). Keep
descriptions comma-free, like every other role in this file.

## Testing

Real conversations only work through the Kagent UI
(https://kagent.home.mirceanton.com); the account must be in the `ai-system`
Keycloak group. Good first checks: "why is <app> not reconciling" (reads,
evidence chain), and "force a reconcile of <kustomization>" (approval pause on
the exact call).
