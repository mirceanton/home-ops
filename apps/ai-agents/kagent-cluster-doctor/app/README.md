# Cluster Doctor agent

Autonomous, read-only cluster diagnostician for the Flux-managed homelab:
reconciliation state, Kubernetes events and logs, Grafana
metrics/dashboards/alerts, and the GitOps repo itself. Ports the diagnostic
half of the Hermes `gitops-engineer` persona and runs on the same model,
`deepseek-v4.1-flash`, through the LLM gateway. Part of the gitops
domain-agent team (cluster-doctor, repo-engineer, truenas, mikrotik); a
coordinator may later delegate to it over A2A or the controller's
`invoke_agent` MCP tool.

It runs on the Substrate platform (`apps/substrate-system/substrate`) and lives
in `ai-agents`: the WorkerPool's worker pods run here, the kagent controller in
`ai-system` watches this namespace, and Substrate's credential provider may read
only Secrets here that are explicitly granted per agent. The
`kagent.dev/worker-pool-namespace` label must match this namespace.

## Tools

56 tools (~26k tokens of schema), all reads, **no approval gates anywhere**:

- **Flux reads (10):** instance state, API versions, events, logs, metrics,
  resources, docs search/read, resource trace, manifest diff.
- **Grafana reads (25):** Prometheus and Loki queries (incl. histogram,
  patterns, stats, label discovery, label analysis), dashboard search/read/
  summary/panel queries, datasources list/health, alert rules/silences/groups
  reads, annotations, deeplinks, panel images, Grafana docs search/read.
- **GitHub reads (14):** file contents, code search, branches, commits, PR
  read/list/search, Actions runs/jobs/logs, releases and tags — to reference
  the repo when the cause may be configuration ("what changed lately").
- **utils (5):** clock, period resolution, date math, exact calculator
  (shared `mcp.utils` role).
- **Exa (2):** `web_search_exa`, `web_fetch_exa` for error and docs
  research. Roles defined in `apps/ai-agents/kagent-streamarr`; mapped here.

Deliberately not granted (doctrine: Git is the only source of truth, and this
agent is a pure investigator): `flux_reconcile/suspend/resume`,
`flux_apply/patch/delete/install`, all GitHub writes, all Grafana writes,
Tempo/Pyroscope queries, and the generic `grafana_grafana_api_request` escape
hatch. Fixes leave this agent as a written plan for the repo-engineer agent or
Mircea. The broad `mcp.flux`/`mcp.grafana`/`mcp.github` roles are intentionally
absent.

## Role ownership

This app owns the realm role **definitions** for `tool.flux.*` (all 13,
including the control tools), `tool.grafana.*` (25), and `tool.github.*`
(all 24, reads and writes). It grants itself only the read subsets above.
`kagent-repo-engineer` maps the flux and github roles it needs by name and
`dependsOn` this app, so the definitions exist first. The write/control role
definitions here carry no mapping for this agent — they exist solely for
repo-engineer.

The `cd-github`/`cd-utils`/`cd-exa` RemoteMCPServers are per-agent copies
because the shared servers in this namespace carry other agents' tokens.

## Identity and tokens

Per-tool KeycloakRoles plus mappings as described above, the
`model.deepseek-v4.1-flash` client role, and the shared utils/Exa mappings. The
token generator follows the existing pattern: a 24-hour Keycloak access token
refreshed every 12 hours. The model receives the raw token; MCP receives a
Bearer header. The Keycloak client, password generator and token Secrets are
annotated `prune: disabled` so a rollback of this app does not destroy the
identity.

Token/role race: a freshly minted token can predate the role mappings. After
first apply (or role changes), force a refresh:
`kubectl annotate externalsecret -n ai-agents kagent-cluster-doctor-token force-sync=$(date +%s) --overwrite`.

Keycloak operator gotcha: role `definition.description` values must not contain
commas (the operator builds invalid JSON and the role fails with 400). Keep
descriptions comma-free, like every other role in this file.

## Testing

Real conversations only work through the Kagent UI
(https://kagent.home.mirceanton.com); the account must be in the `ai-system`
Keycloak group. Good first checks: "why is <app> not reconciling" (autonomous
evidence chain across Flux, Grafana, and the repo, no approval pauses), and
confirming it refuses to reconcile or change anything itself.
