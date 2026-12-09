# TrueNAS agent

Read-only storage investigator for TrueNAS: pools, datasets, snapshots,
installed apps, shares, filesystem, jobs, and alerts. Fully autonomous — every
tool is a read, nothing is approval-gated. The MCP server itself runs with
`TRUENAS_MCP_ENABLE_WRITES=false` against a read-only API key, and its
`call_method` allowlist only exposes read-only middleware methods (verified
live: even `api_key.create` and `update.config` are marked `read_only: true`
by the server). Produces change plans, never reconfigures. Runs on
`deepseek-v4.1-flash` through the LLM gateway. Part of the gitops domain-agent
team (cluster-doctor, repo-engineer, truenas, mikrotik); a coordinator may
later delegate to it over A2A or the controller's `invoke_agent` MCP tool.

It runs on the Substrate platform (`apps/substrate-system/substrate`) and lives
in `ai-agents`: the WorkerPool's worker pods run here, the kagent controller in
`ai-system` watches this namespace, and Substrate's credential provider may read
only Secrets here that are explicitly granted per agent. The
`kagent.dev/worker-pool-namespace` label must match this namespace.

## Tools

22 tools (~12k tokens of schema), all free:

- **TrueNAS (15, all of them):** system info/alerts/services, inventory,
  storage (pools/datasets/snapshots), apps, catalog, sharing (SMB/NFS),
  filesystem, jobs, backup tasks, virtualization, server info, the method
  discovery/describe pair, and `call_method` (read-only allowlist).
- **utils (5):** clock, period resolution, date math, exact calculator
  (shared `mcp.utils` role).
- **Exa (2):** `web_search_exa`, `web_fetch_exa` for TrueNAS/ZFS research.
  Roles defined in `apps/ai-agents/kagent-streamarr`; mapped here.

Nothing is excluded upstream; the server is read-only by construction, so no
gates are needed. The prompt still requires describe-first and dedicated-tool
preference for `call_method`, and reporting refusals instead of routing around
them. The broad `mcp.truenas` role is intentionally absent.

The `truenas-utils`/`truenas-exa` RemoteMCPServers are per-agent copies because
the shared servers in this namespace carry other agents' tokens.

## Identity and tokens

Per-tool `tool.truenas.*` KeycloakRoles plus mappings (this app owns the
definitions; they were previously owned by the removed `kagent-infra` app),
the `model.deepseek-v4.1-flash` client role, and the shared utils/Exa mappings.
The token generator follows the existing pattern: a 24-hour Keycloak access
token refreshed every 12 hours. The model receives the raw token; MCP receives
a Bearer header. The Keycloak client, password generator and token Secrets are
annotated `prune: disabled` so a rollback of this app does not destroy the
identity.

Token/role race: a freshly minted token can predate the role mappings. After
first apply (or role changes), force a refresh:
`kubectl annotate externalsecret -n ai-agents kagent-truenas-token force-sync=$(date +%s) --overwrite`.

Keycloak operator gotcha: role `definition.description` values must not contain
commas (the operator builds invalid JSON and the role fails with 400). Keep
descriptions comma-free, like every other role in this file.

## Testing

Real conversations only work through the Kagent UI
(https://kagent.home.mirceanton.com); the account must be in the `ai-system`
Keycloak group. Good first checks: "any alerts on TrueNAS" and "how full is
<pool>" — both should run end to end with no approval pauses.
