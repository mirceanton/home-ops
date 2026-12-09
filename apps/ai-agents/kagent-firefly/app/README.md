# Firefly finance agent

Interactive personal-finance assistant for Firefly III, built on the
`kagent-streamarr` pattern (Keycloak service-account identity, rotating token,
per-agent credential-provider Role, gVisor WorkerPool). Ported from the Hermes
`homelab` / `finance-bro` personas, with their prompt-only rules turned into
structural controls:

| Hermes rule (prompt text)                             | Enforcement here                                                                                                                                          |
| ----------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------- |
| No web search / third-party tools during finance work | No such tools are bound; kagent egress defaults to the model and MCP integrations only                                                                    |
| Financial data must stay private                      | Model is `qwen4-35b-a3b-compact` on the local gaming PC; the identity has **only** that model role, so AgentGateway refuses any cloud model. No fallback. |
| Default read-only, confirm writes                     | Write tools sit in a separate binding with `requireApproval: true`: every change pauses until approved in the kagent UI                                   |
| (new) No deletions                                    | No `delete_*` tool roles are granted, so AgentGateway hides and refuses them; the prompt links objects for manual deletion instead                        |

Tool access is granted per tool (`tool.firefly.<name>` realm roles in
`identity.yaml`), not through the broad `mcp.firefly` role. The agent allowlist
uses the gateway-prefixed `firefly_<name>` names. 35 of the server's 137 tools are
exposed (~9k tokens of tool schema vs ~29k for all), which matters for the local
model's context window.

To add a tool: add its `KeycloakRole` + `KeycloakRoleMapping` in `identity.yaml`
**and** its `firefly_<name>` entry in the right binding in `agent.yaml` (read vs
`requireApproval`).

Caveats:

- The agent is unavailable while the gaming PC is off (intentional, no cloud fallback).
- Dates and arithmetic come from the `utils` MCP (`apps/ai/utils-mcp`): the prompt makes
  the model call `utils_get_current_datetime` / `utils_resolve_period` instead of guessing
  today's date, and `utils_calculate` for all money arithmetic.
- Sessions live in kagent's Postgres and snapshots in Garage on the NAS: both
  on-prem, but they are additional copies of financial data.
- The Firefly UI deep links in the prompt assume Firefly III's standard routes
  (`/transactions/show/<group id>`, `/budgets/show/<id>`, ...).
- First deploy race: the token ExternalSecret can mint a token in the same second the
  Keycloak role mappings are created, so it carries no roles (every model and tool
  call is denied). Force a refresh once:
  `kubectl annotate externalsecret -n ai-agents kagent-firefly-token force-sync=$(date +%s) --overwrite`.
  The same applies to any new agent identity, and after granting new tool roles
  (otherwise they apply at the next 12h refresh).
