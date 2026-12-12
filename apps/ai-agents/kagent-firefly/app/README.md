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
| (new) No deletions                                    | No `delete_*` tool is in the route allowlist or the agent bindings; the prompt links objects for manual deletion instead                                  |

The agent acts **as the calling user** (Checkpoint 5 / S7): both RemoteMCPServers
set `tokenPassthrough: true`, so the runtime forwards the caller's user JWT and
the gateway's credential hook swaps it for that user's own Firefly PAT
(connected on harness Profile → Connected apps). A user who has not connected
gets no tools. The `utils` server passes the user token too — Kagent rejects
mixing passthrough and static-header servers on one origin — and users hold
`mcp.utils` through the `/ai` group.

Tool access on the user-mode route is a static CEL allowlist in
`apps/finance/firefly/mcp/agentgateway-user.yaml` (the agent's `tool.firefly.*`
roles no longer apply to passthrough calls; they remain for the static
`/mcp/firefly` route). The agent allowlist uses the gateway-prefixed
`firefly-user_<name>` names. 35 of the server's 137 tools are exposed (~9k tokens
of tool schema vs ~29k for all), which matters for the local model's context
window.

To add a tool: add its name to the route allowlist in
`finance/firefly/mcp/agentgateway-user.yaml` **and** its `firefly-user_<name>`
entry in the right binding in `agent.yaml` (read vs `requireApproval`).

Caveats:

- Only callers that send a user JWT get tools: the harness chat works; the Kagent
  UI in insecure mode and Hermes get none (fail closed, by design — the harness
  is the front door).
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
