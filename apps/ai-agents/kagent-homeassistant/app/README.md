# Home Assistant agent

Interactive smart home engineer: helps design, build, debug, and maintain Home
Assistant automations, scripts, scenes, helpers, dashboards, areas, and devices.
Ports the Hermes `home-assistant-helper` persona and runs on the same model,
`deepseek-v4.1-flash`, through the LLM gateway.

It runs on the Substrate platform (`apps/substrate-system/substrate`) and lives
in `ai-agents`: the WorkerPool's worker pods run here, the kagent controller in
`ai-system` watches this namespace, and Substrate's credential provider may read
only Secrets here that are explicitly granted per agent. The
`kagent.dev/worker-pool-namespace` label must match this namespace.

## Tools

The upstream `ha-mcp` 9.4.0 exposes 77 tools (~86k tokens of schema). This agent
binds a curated 46-tool setup-focused subset (~42k tokens):

- **Reads (free, 20):** overview, states, entity/device registry, search,
  floors/areas, services, automation/script/scene/dashboard reads, helper and
  group lists, categories, labels, zones, automation traces, template evaluation,
  operation status.
- **Changes (approval-gated, 13):** automation/script/scene/dashboard/
  dashboard-resource/helper/group/category/label set, device and area/floor and
  zone set, and `ha_call_service` (physical actions and automation tests).
- **Deletions (approval-gated, 13):** the matching remove/delete tools
  for all of the above, plus entity/device/area/zone removal and helper/integration
  removal.

Every gated call pauses in the Kagent UI for explicit approval of the exact
arguments. The prompt additionally requires presenting the full config before
invoking a change, and extra caution advice for locks, alarms, garage doors,
covers, and energy-risky climate calls.

Deliberately not granted (add later if needed): `ha_restart`, `ha_reload_core`,
`ha_get_logs`, `ha_get_history`, `ha_set_entity`, `ha_manage_blueprints`,
`ha_call_event`, `ha_bulk_control`, integration/app/HACS/backup/update/radio/
theme/pipeline/energy management, camera images, todo, calendar, and the
`ha_get_skill_guide`/`ha_get_hacs_info` reads. The broad `mcp.home-assistant`
role is intentionally absent.

Supporting MCPs: **utils** (all 5 pure-function tools, via the shared `mcp.utils`
role) for clock/period/exact-math reasoning, and **Exa** (`web_search_exa`,
`web_fetch_exa`) for integration and device research. The Exa tool roles are
defined in `apps/ai-agents/kagent-streamarr`; this app only maps them. The
`ha-utils`/`ha-exa` RemoteMCPServers are per-agent copies because the shared
`utils`/`exa` servers in this namespace carry other agents' tokens.

## Identity and tokens

Per-tool `tool.home-assistant.*` KeycloakRoles plus mappings, the
`model.deepseek-v4.1-flash` client role, and the shared utils/Exa mappings. The
token generator follows the existing pattern: a 24-hour Keycloak access token
refreshed every 12 hours. The model receives the raw token; MCP receives a
Bearer header. The Keycloak client, password generator and token Secrets are
annotated `prune: disabled` so a rollback of this app does not destroy the
identity.

Token/role race: a freshly minted token can predate the role mappings. After
first apply (or role changes), force a refresh:
`kubectl annotate externalsecret -n ai-agents kagent-homeassistant-token force-sync=$(date +%s) --overwrite`.

Keycloak operator gotcha: role `definition.description` values must not contain
commas (the operator builds invalid JSON and the role fails with 400). Keep
descriptions comma-free, like every other role in this file.

## Testing

Real conversations only work through the Kagent UI
(https://kagent.home.mirceanton.com); the account must be in the `ai-system`
Keycloak group. Good first checks: "what's in my setup" (reads), "build me an
automation that ..." (approval pause on the set call), and a deletion request
(approval pause, exact arguments shown).
