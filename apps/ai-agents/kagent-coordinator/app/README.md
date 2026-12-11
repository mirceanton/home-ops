# Coordinator agent (zero-code delegation pilot)

Orchestrator for the gitops domain team. A thin external app (or the Kagent UI)
talks to this one agent over A2A; it routes requests to the specialists —
cluster-doctor, repo-engineer, truenas, mikrotik — carries context between them,
and synthesizes their findings. It does no domain work itself and holds no domain
tools. Runs on `deepseek-v4.1-flash` through the LLM gateway.

This is the **zero-code** "agents as tools" architecture: the specialists are
exposed through the kagent controller's own MCP server (`invoke_agent`), not a
custom bridge. The pilot verified the full path — read delegation, gated
delegation, and the approval/rejection relay — so no custom bridge is needed.
See "Pilot results" below.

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
  `{session_id, task_id, context_id, state, text}`. When a specialist pauses for
  approval it returns `state: TASK_STATE_INPUT_REQUIRED` with the approval
  request in `text` (it does not block to the timeout).
- **get_task:** poll a task's state/answer when a turn has not settled.
- **list_agents:** discover the team.
- **list_tasks:** list a session's tasks.

**Required timeout:** the `controller` RemoteMCPServer sets `timeout: 300s`.
The CRD default is 30s, which is shorter than a real specialist turn, so a
blocking `invoke_agent` fails with `context deadline exceeded` at the default.
300s gives a full evidence chain headroom (a Flux health delegation measured
~55s warm). Bump higher if a diagnosis routinely runs longer.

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

## Pilot results (verified live)

The zero-code path works end to end; the custom bridge is **not** needed.

1. **Read delegation — works.** The coordinator picked cluster-doctor, called
   `invoke_agent`, and synthesized the returned Flux health finding. With the
   300s timeout and a warm agent it completes on the first attempt (~55s). At
   the 30s default it failed with `context deadline exceeded`; the coordinator
   correctly verified the controller was alive via `list_agents`, retried with a
   stable `message_id`, and refused to guess.
2. **Gated delegation + HITL — works.** The coordinator delegated a branch
   creation to repo-engineer, which paused on the gated `github_create_branch`.
   `invoke_agent` returned `TASK_STATE_INPUT_REQUIRED` with the exact call and
   arguments; the coordinator surfaced it verbatim and ended its turn. A
   rejection sent as a follow-up was relayed to the same specialist session via
   `invoke_agent(session_id, message=decision)`; repo-engineer cancelled the
   write and verified read-only that nothing changed. Independently confirmed:
   no `pilot-approval-test` branch, `main` unchanged. Nothing executed without
   approval.

**Approval UX for the thin app:** the coordinator surfaces the approval request
as a _completed_ turn (it does not hold a paused A2A turn). The app shows the
request, collects the decision, and sends it back as a new message in the same
context; the coordinator relays it to the paused specialist session.

**Caveats:** the first invocations right after a timeout change can still time
out until the harness reloads the MCP client config and the specialist warms up;
retries with a stable `message_id` are safe (no duplicate session). The app's
own A2A client timeout must exceed the longest delegation.
