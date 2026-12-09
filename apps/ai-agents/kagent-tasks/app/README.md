# Tasks agent

Task manager for Vikunja: projects, tasks, labels, comments, and assignees for
homelab work. Reads freely; every create, update, and deletion waits for
approval. Runs on `deepseek-v4.1-flash` through the LLM gateway. Part of the
gitops domain-agent team (cluster-doctor, repo-engineer, infra, tasks); a
coordinator may later delegate to it over A2A or the controller's
`invoke_agent` MCP tool.

It runs on the Substrate platform (`apps/substrate-system/substrate`) and lives
in `ai-agents`: the WorkerPool's worker pods run here, the kagent controller in
`ai-system` watches this namespace, and Substrate's credential provider may read
only Secrets here that are explicitly granted per agent. The
`kagent.dev/worker-pool-namespace` label must match this namespace.

## Tools

32 tools (~9k tokens of schema): all 27 Vikunja tools, split by effect, plus
utils.

- **Reads (free, 12):** projects list/read, tasks list/read, labels list/read,
  task comments list/read, assignees list, user search, filter-syntax
  reference, and `find_action` discovery.
- **Writes and deletions (approval-gated, 15):** projects create/update/delete,
  tasks create/update/delete, labels create/update/delete, comments
  create/update/delete, assignees create/delete, and the generic `do_action`.
- **utils (free, 5):** clock, period resolution, date math, exact calculator
  (shared `mcp.utils` role) — due dates are computed, never guessed.

Nothing is excluded upstream; the split is purely by effect. The broad
`mcp.vikunja` role is intentionally absent. The prompt requires reading current
state before updates (Vikunja updates replace fields) and dedicated-tool
preference over `do_action`.

The `tasks-utils` RemoteMCPServer is a per-agent copy because the shared
`utils` server in this namespace carries other agents' tokens.

## Identity and tokens

Per-tool `tool.vikunja.*` KeycloakRoles plus mappings, the
`model.deepseek-v4.1-flash` client role, and the shared utils mapping. The
token generator follows the existing pattern: a 24-hour Keycloak access token
refreshed every 12 hours. The model receives the raw token; MCP receives a
Bearer header. The Keycloak client, password generator and token Secrets are
annotated `prune: disabled` so a rollback of this app does not destroy the
identity.

Token/role race: a freshly minted token can predate the role mappings. After
first apply (or role changes), force a refresh:
`kubectl annotate externalsecret -n ai-agents kagent-tasks-token force-sync=$(date +%s) --overwrite`.

Keycloak operator gotcha: role `definition.description` values must not contain
commas (the operator builds invalid JSON and the role fails with 400). Keep
descriptions comma-free, like every other role in this file.

## Testing

Real conversations only work through the Kagent UI
(https://kagent.home.mirceanton.com); the account must be in the `ai-system`
Keycloak group. Good first checks: "what's on my board" (reads), "add a task
to ..." (approval pause on the create call), and a deletion request (approval
pause, exact arguments shown).
