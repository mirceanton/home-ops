# MikroTik agent

Read-only network investigator for the MikroTik routers: routing, DNS, DHCP,
VLANs, WireGuard, interfaces, and logs. Fully autonomous — every tool is a
read, nothing is approval-gated. The MCP server exposes no configuration-write
tools at all, and its service account is read-only. Produces change plans
(exact RouterOS commands or UI steps), never reconfigures. Runs on
`deepseek-v4.1-flash` through the LLM gateway. Part of the gitops domain-agent
team (cluster-doctor, repo-engineer, truenas, mikrotik); a coordinator may
later delegate to it over A2A or the controller's `invoke_agent` MCP tool.

It runs on the Substrate platform (`apps/substrate-system/substrate`) and lives
in `ai-agents`: the WorkerPool's worker pods run here, the kagent controller in
`ai-system` watches this namespace, and Substrate's credential provider may read
only Secrets here that are explicitly granted per agent. The
`kagent.dev/worker-pool-namespace` label must match this namespace.

## Tools

37 tools (~10k tokens of schema), all free, curated from 78 upstream:

- **MikroTik reads (30):** interfaces, IP addresses, routes/routing table, DNS
  settings/static/cache, DHCP servers/leases, VLANs, WireGuard
  interfaces/peers, logs (get/search/by-severity/by-topic), ARP, system
  events, device list, config export, and the active probes
  `test_dns_query`/`check_route_path`.
- **utils (5):** clock, period resolution, date math, exact calculator
  (shared `mcp.utils` role).
- **Exa (2):** `web_search_exa`, `web_fetch_exa` for RouterOS research. Roles
  defined in `apps/ai-agents/kagent-streamarr`; mapped here.

Deliberately not granted: `mikrotik_clear_logs` (destructive),
`mikrotik_monitor_logs` (long-running stream),
`mikrotik_scan_wireless_networks` (active radio scan), and
wireless/user/PoE/queue/firewall-detail reads (add later if needed). The broad
`mcp.mikrotik` role is intentionally absent.

The `mikrotik-utils`/`mikrotik-exa` RemoteMCPServers are per-agent copies
because the shared servers in this namespace carry other agents' tokens.

## Identity and tokens

Per-tool `tool.mikrotik.*` KeycloakRoles plus mappings (this app owns the
definitions; they were previously owned by the removed `kagent-infra` app),
the `model.deepseek-v4.1-flash` client role, and the shared utils/Exa mappings.
The token generator follows the existing pattern: a 24-hour Keycloak access
token refreshed every 12 hours. The model receives the raw token; MCP receives
a Bearer header. The Keycloak client, password generator and token Secrets are
annotated `prune: disabled` so a rollback of this app does not destroy the
identity.

Token/role race: a freshly minted token can predate the role mappings. After
first apply (or role changes), force a refresh:
`kubectl annotate externalsecret -n ai-agents kagent-mikrotik-token force-sync=$(date +%s) --overwrite`.

Keycloak operator gotcha: role `definition.description` values must not contain
commas (the operator builds invalid JSON and the role fails with 400). Keep
descriptions comma-free, like every other role in this file.

## Testing

Real conversations only work through the Kagent UI
(https://kagent.home.mirceanton.com); the account must be in the `ai-system`
Keycloak group. Good first checks: "why can't <pod> resolve <host>" (DNS reads
and probes) and "show me the WireGuard peers" — no approval pauses expected.
