# Streamarr inspection agent

This agent is interactive and read-only. No alert automation or write tools are
configured. It runs on the Substrate platform (`apps/substrate-system/substrate`) and
lives in `ai-agents`, the namespace for kagent agents: the WorkerPool's worker
pods run here, the kagent controller in `ai-system` watches this namespace, and
Substrate's credential provider may read only Secrets here that are explicitly
granted per agent. The `kagent.dev/worker-pool-namespace` label must match this
namespace.

The four granted realm roles correspond to the upstream Streamarr v0.40.16
tool names `list_attention_media`, `get_media_attention_reasons`, `run_ffprobe`,
and `get_job_status`. AgentGateway authorizes `mcp.tool.target` and the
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
