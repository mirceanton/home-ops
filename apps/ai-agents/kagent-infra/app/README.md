# Infra agent

Infrastructure engineer for the systems beside the Kubernetes cluster:
TrueNAS (storage, datasets, snapshots, apps, shares) and MikroTik (routing,
DNS, DHCP, VLANs, WireGuard). Read-only posture: it investigates and produces
change plans, never reconfigures directly. Ports the infra half of the Hermes
`gitops-engineer` persona and runs on the same model, `deepseek-v4.1-flash`,
through the LLM gateway. Part of the gitops domain-agent team (cluster-doctor,
repo-engineer, infra, tasks); a coordinator may later delegate to it over A2A
or the controller's `invoke_agent` MCP tool.

It runs on the Substrate platform (`apps/substrate-system/substrate`) and lives
in `ai-agents`: the WorkerPool's worker pods run here, the kagent controller in
`ai-system` watches this namespace, and Substrate's credential provider may read
only Secrets here that are explicitly granted per agent. The
`kagent.dev/worker-pool-namespace` label must match this namespace.

## Tools

52 tools (~19k tokens of schema), curated from TrueNAS (15 upstream) and
MikroTik (78 upstream):

- **TrueNAS reads (free, 14):** system info/alerts/services, inventory,
  storage (pools/datasets/snapshots), apps, catalog, sharing (SMB/NFS),
  filesystem, jobs, backup tasks, virtualization, server info, and the
  method discovery/describe pair.
- **TrueNAS `call_method` (approval-gated, 1):** the generic middleware
  escape hatch; only server-allowlisted methods are callable, and the prompt
  requires describe-first and dedicated-tool preference.
- **MikroTik reads (free, 30):** interfaces, IP addresses, routes/routing
  table, DNS settings/static/cache, DHCP servers/leases, VLANs, WireGuard
  interfaces/peers, logs (get/search/by-severity/by-topic), ARP, system
  events, device list, config export, and the active probes
  `test_dns_query`/`check_route_path`.
- **utils (free, 5):** clock, period resolution, date math, exact calculator
  (shared `mcp.utils` role).
- **Exa (free, 2):** `web_search_exa`, `web_fetch_exa` for RouterOS/TrueNAS
  research. Roles defined in `apps/ai-agents/kagent-streamarr`; mapped here.

Deliberately not granted: `mikrotik_clear_logs` (destructive),
`mikrotik_monitor_logs` (long-running stream), `mikrotik_scan_wireless_networks`
(active radio scan), wireless/user/PoE/queue/firewall-detail reads (add later
if needed). The MikroTik server exposes no configuration-write tools at all.
The broad `mcp.truenas`/`mcp.mikrotik` roles are intentionally absent.

The `infra-utils`/`infra-exa` RemoteMCPServers are per-agent copies because the
shared `utils`/`exa` servers in this namespace carry other agents' tokens.

## Identity and tokens

Per-tool `tool.truenas.*` and `tool.mikrotik.*` KeycloakRoles plus mappings, the
`model.deepseek-v4.1-flash` client role, and the shared utils/Exa mappings. The
token generator follows the existing pattern: a 24-hour Keycloak access token
refreshed every 12 hours. The model receives the raw token; MCP receives a
Bearer header. The Keycloak client, password generator and token Secrets are
annotated `prune: disabled` so a rollback of this app does not destroy the
identity.

Token/role race: a freshly minted token can predate the role mappings. After
first apply (or role changes), force a refresh:
`kubectl annotate externalsecret -n ai-agents kagent-infra-token force-sync=$(date +%s) --overwrite`.

Keycloak operator gotcha: role `definition.description` values must not contain
commas (the operator builds invalid JSON and the role fails with 400). Keep
descriptions comma-free, like every other role in this file.

## Testing

Real conversations only work through the Kagent UI
(https://kagent.home.mirceanton.com); the account must be in the `ai-system`
Keycloak group. Good first checks: "any alerts on TrueNAS" (reads), "why can't
<pod> resolve <host>" (MikroTik DNS reads and probes), and a `call_method`
request (approval pause on the exact method and arguments).
