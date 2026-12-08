# Streamarr inspection agent

This agent is interactive and read-only. No alert automation or write tools are
configured. See `../substrate/README.md` for platform prerequisites.

The four granted realm roles correspond to the upstream Streamarr v0.40.16
tool names `list_attention_media`, `get_media_attention_reasons`, `run_ffprobe`,
and `get_job_status`. AgentGateway authorizes `mcp.tool.target` and the
unprefixed upstream `mcp.tool.name` before prefixing tool names for clients;
the Agent allowlist uses the exposed `streamarr_` names. The broad
`mcp.streamarr` role is intentionally absent. Validate discovery and both
allowed and denied calls with the dedicated identity before use. In particular,
verify no inherited or composite role supplies broader access.

The token generator follows the existing Hermes pattern: a 24-hour Keycloak
access token refreshed every 12 hours. The model receives the raw token; MCP
receives a Bearer header. Verify actual token lifespan, client role and realm
role claims, ESO refresh, and that running kagent sessions pick up rotated
secrets without interruption; otherwise arrange a tested restart/recreation
strategy before use. Do not disable TLS verification. Verify DNS, trust and
egress from the sandbox to both HTTPS gateway origins.

The WorkerPool and Harness follow the kagent 1.0.1 chart's default kagent
runtime shape; the worker image matches the prepared substrate 1.0.0 version.
The configured snapshot bucket, gVisor runtime and credential provider must
exist and work first. Confirm sandbox network isolation prevents bypassing the
gateway to reach Streamarr directly; prompt and tool allowlists alone are not a
network security boundary. Server-side dry-run only validates API admission,
not any of these prerequisites or end-to-end behavior.
