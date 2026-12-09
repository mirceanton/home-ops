# Streamarr remediation agent

This agent inspects and fixes flagged media files (audio/subtitle track jobs and
preference overrides), porting the Hermes `media-managearr` persona. Writes are
deliberately **not** approval-gated: media files are re-downloadable at worst, and
Streamarr's own guards refuse to remove all audio tracks or run concurrent jobs on
one file. The prompt keeps the stop-and-ask rules (unclear original language,
zero-audio risk, work beyond flagged files, twice-failed jobs). It will eventually
replace the hermano → Hermes alert webhook; that wiring is not configured yet. It runs on the Substrate platform (`apps/substrate-system/substrate`) and
lives in `ai-agents`, the namespace for kagent agents: the WorkerPool's worker
pods run here, the kagent controller in `ai-system` watches this namespace, and
Substrate's credential provider may read only Secrets here that are explicitly
granted per agent. The `kagent.dev/worker-pool-namespace` label must match this
namespace.

Eleven realm roles grant the upstream Streamarr v0.40.16 tool names: reads `list_attention_media`, `get_media_attention_reasons`,
`run_ffprobe`, `get_job_status`; writes `trigger_track_job`,
`set_language_preference`, `clear_language_preference`,
`set_subtitle_format_preference`, `clear_subtitle_format_preference`,
`set_audio_preference`, `clear_audio_preference` (music tools are granted but the
prompt keeps music out of scope unless explicitly asked).

Two more roles grant Exa research tools (`tool.exa.web_search_exa`,
`tool.exa.web_fetch_exa`) via the shared `/mcp/exa` route, so the agent can look
up a title's original language instead of guessing or always asking. Queries and
page URLs go to the Exa cloud service, as they did under Hermes. The expensive
Exa agent-run and Tavily tools are deliberately not granted. AgentGateway authorizes `mcp.tool.target` and the
unprefixed upstream `mcp.tool.name` before prefixing tool names for clients;
the Agent allowlist uses the exposed `streamarr_` names. The broad
`mcp.streamarr` role is intentionally absent.

The token generator follows the existing Hermes pattern: a 24-hour Keycloak
access token refreshed every 12 hours. The model receives the raw token; MCP
receives a Bearer header. The Keycloak client, password generator and token
Secrets are annotated `prune: disabled` so a rollback of this app does not
destroy the agent's identity. Verify that running kagent sessions pick up
rotated secrets without interruption; otherwise arrange a tested
restart/recreation strategy before long-lived use.

`credential-access.yaml` grants Substrate's credential provider get-only
access to this agent's token Secret — the per-agent pattern to copy for future
agents.

The WorkerPool and Harness follow the kagent 1.0.1 chart's default kagent
runtime shape; the worker image matches substrate 1.0.1. Sandbox network
isolation must prevent bypassing the gateway to reach Streamarr directly;
prompt and tool allowlists alone are not a network security boundary.

Keycloak operator gotcha: role `definition.description` values must not contain
commas (the operator builds invalid JSON and the role fails with 400). Keep
descriptions comma-free, like every other role in this file.
