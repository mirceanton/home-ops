# Harness generic chat agent

Kagent BYO agent behind the Harness "chat with a model" feature. The backend
calls it over A2A as the signed-in user; per turn it picks the model and MCP
servers from the message, exchanges the user's token at Keycloak as the
`harness-generic-agent` client (`act.sub` = the agent) and calls `llm-gw` /
`mcp-gw` with the exchanged token. Hidden from the Harness agent catalog.

- Image: private `ghcr.io/mirceanton/a2a-harness/generic-agent`, pinned by the
  multi-arch index digest. atelet pulls it with a repository-scoped credential
  provider (`apps/substrate-system/substrate/app/atelet`).
- Sandbox egress: only Keycloak (client credentials injected by the egress
  policy), `llm-gw` and `mcp-gw`.
- Allowlists: `GENERIC_AGENT_ALLOWED_MODELS` / `_MCP_SERVERS` in `runtime.yaml`
  must be a superset of `HARNESS_GENERIC_MODELS` / `HARNESS_GENERIC_MCP_SERVERS`
  in `apps/ai/harness/app/helm-release.yaml`; change both in the same PR. The
  gateway's `model.*` / `mcp.*` role checks still apply on top.
- Identity (Keycloak client, secret generator) lives in `../identity`; the
  `agent.ai-agents.generic-agent` role is in `apps/ai-agents/a2a-access`; the
  login-client audience mapper is in `apps/ai/harness/auth`.
