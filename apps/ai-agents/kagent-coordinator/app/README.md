# Coordinator agent (zero-code delegation pilot)

Orchestrator for the gitops domain team. A thin external app (or the Kagent UI)
talks to this one agent over A2A; it routes requests to the specialists —
cluster-doctor, repo-engineer, truenas, mikrotik — carries context between them,
and synthesizes their findings. It does no domain work itself and holds no domain
tools. Runs on `deepseek-v4.1-flash` through the LLM gateway.

This is the **zero-code pilot** of the "agents as tools" architecture: the
specialists are exposed through the kagent controller's own MCP server
(`invoke_agent`), not a custom bridge. If the approval-elicitation chain proves
unworkable, the fallback is a custom bridge MCP with per-specialist delegate
tools and a gated approval relay; this app's structure survives that swap (only
the RemoteMCPServer and tool bindings change).

It runs on the Substrate platform (`apps/substrate-system/substrate`) and lives
in `ai-agents`: the WorkerPool's worker pods run here, the kagent controller in
`ai-system` watches this namespace, and Substrate's credential provider may read
only Secrets here that are explicitly granted per agent. The
`kagent.dev/worker-pool-namespace` label must match this namespace.

## Tools

4 tools, all from the kagent controller MCP, no approval gates on this agent
(the specialists own their own gates):

- **invoke_agent:** start a session with a specialist (`agent={namespace,name}`)
  or continue one (`session_id`); blocks to turn end and returns
  `{session_id, task_id, context_id, state, text}`.
- **get_task:** poll a task's state/answer when a turn has not settled.
- **list_agents:** discover the team.
- **list_tasks:** list a session's tasks.

## Binding choice (pilot)

The `controller` RemoteMCPServer points **directly** at
`http://kagent-controller.ai-system:8083/mcp` — the controller MCP is internal
and unauthenticated (insecure mode), so there is no token header and no
AgentGateway route. This deliberately removes the gateway hop so the pilot
isolates the one unverified mechanic: whether a specialist's approval pause
surfaces as an answerable MCP elicitation through the coordinator's harness.
Production may route this through AgentGateway with a target allowlist; the
controller itself enforces no caller auth today, so any in-cluster caller can
invoke any agent.

## Identity and tokens

A Keycloak client (`kagent-coordinator`), the `model.deepseek-v4.1-flash` client
role, and the token generator (24-hour access token refreshed every 12 hours).
No per-tool MCP roles: the controller MCP is bound directly and checks no token.
The Keycloak client, password generator and token Secrets are annotated
`prune: disabled` so a rollback does not destroy the identity.

Token/role race: after first apply (or role changes), force a refresh:
`kubectl annotate externalsecret -n ai-agents kagent-coordinator-token force-sync=$(date +%s) --overwrite`.

## DependsOn

`kagent`, `substrate`, `agentgateway-app`, `agentgateway-models`,
`external-secrets-operator-cluster-secret-store`, `keycloak-homelab`, and all
four specialists (so the team exists before the coordinator reconciles). Star
topology holds: coordinator → specialists, no specialist depends on the
coordinator.

## Pilot test plan

1. **Read delegation:** ask the coordinator a cluster question; it should
   `invoke_agent` cluster-doctor and return the synthesized diagnosis. Proven
   directly: `invoke_agent` blocks ~8s and returns the specialist's text.
2. **Gated delegation (the open question):** ask the coordinator to have
   repo-engineer open a trivial PR. repo-engineer pauses on the gated write.
   Observe whether the pause surfaces answerably through the coordinator (MCP
   elicitation → harness → A2A input-required) or stalls. **Always reject; never
   approve a real write.** If it stalls unanswerably, the zero-code gated path is
   blocked and the custom bridge is justified.
