# Repo Engineer agent

GitOps repository engineer for `mirceanton/home-ops` and
`mirceanton/cloud-terraform`: reads the repo, drafts changes, opens PRs through
approval-gated GitHub tools, and verifies reconciliation with Flux reads.
Ports the change-making half of the Hermes `gitops-engineer` persona and runs
on the same model, `deepseek-v4.1-flash`, through the LLM gateway. Part of the
gitops domain-agent team (cluster-doctor, repo-engineer, truenas, mikrotik); a
coordinator may later delegate to it over A2A or the controller's
`invoke_agent` MCP tool.

It runs on the Substrate platform (`apps/substrate-system/substrate`) and lives
in `ai-agents`: the WorkerPool's worker pods run here, the kagent controller in
`ai-system` watches this namespace, and Substrate's credential provider may read
only Secrets here that are explicitly granted per agent. The
`kagent.dev/worker-pool-namespace` label must match this namespace.

## Tools

48 tools (~27k tokens of schema), curated from GitHub (50 upstream),
Kubesearch (11), and Flux (17):

- **GitHub reads (free, 14):** file contents, code search, branches, commits,
  PR read/list/search, Actions runs/jobs/logs, releases and tags.
- **GitHub writes (approval-gated, 10):** create branch, push files,
  create/update/delete file, create/update/merge PR, update PR branch, submit
  review, trigger workflow.
- **Kubesearch (free, 11):** all tools — release search/get, values grep,
  image search, status, and server-side reference-repo clone/grep/read.
- **Flux reads (free, 10):** same read set as cluster-doctor, to verify a
  merged PR reconciled (instance, trace, events, logs, resources, diff, docs).
- **Flux reconcile (approval-gated, 1):** speed up post-merge verification.
- **Exa (free, 2):** `web_search_exa`, `web_fetch_exa` for chart and docs
  research. Roles defined in `apps/ai-agents/kagent-streamarr`; mapped here.

Deliberately not granted: `github_get_me` (the GitHub MCP authenticates as
a GitHub App installation; `/user` is user-only and returns 403), repository
creation/forking, Copilot assignment/review, teams/collaborators/users
discovery, issue tools (Vikunja is the task system), and the remaining Flux
control tools (cluster-doctor is a pure investigator with no control tools at
all; apply/patch/delete/install are excluded by doctrine everywhere). The
broad `mcp.github`/`mcp.kubesearch`/`mcp.flux` roles are intentionally absent.

Workflow constraint: the sandbox has **no Git credentials** (Alpine runtime
with git but no PAT). All repo access goes through the GitHub MCP; bash and
file tools are scratch space only. There is no kustomize/helm locally —
validation is `flux_diff_kubernetes_manifest` for plain YAML and Kubesearch
reference values for Helm, with post-merge Flux verification. The prompt
forbids `git push` from bash and pushes to main.

The `repo-flux`/`re-exa` RemoteMCPServers are per-agent copies because the
shared servers in this namespace carry other agents' tokens. The Flux and
GitHub tool role definitions live in `apps/ai-agents/kagent-cluster-doctor`
(which grants itself only the read subsets); this app maps the same realm
roles by name, and its Flux Kustomization `dependsOn` `kagent-cluster-doctor`
so the definitions exist first.

## Identity and tokens

Per-tool `tool.kubesearch.*` KeycloakRoles plus mappings (owned here), the
`model.deepseek-v4.1-flash` client role, and the shared Flux/GitHub/Exa
mappings.
The token generator follows the existing pattern: a 24-hour Keycloak access
token refreshed every 12 hours. The model receives the raw token; MCP receives
a Bearer header. The Keycloak client, password generator and token Secrets are
annotated `prune: disabled` so a rollback of this app does not destroy the
identity.

Token/role race: a freshly minted token can predate the role mappings. After
first apply (or role changes), force a refresh:
`kubectl annotate externalsecret -n ai-agents kagent-repo-engineer-token force-sync=$(date +%s) --overwrite`.

Keycloak operator gotcha: role `definition.description` values must not contain
commas (the operator builds invalid JSON and the role fails with 400). Keep
descriptions comma-free, like every other role in this file.

## Testing

Real conversations only work through the Kagent UI
(https://kagent.home.mirceanton.com); the account must be in the `ai-system`
Keycloak group. Good first checks: "how is <app> configured in the repo"
(reads), and "bump <image> to <version>" (approval pauses on branch, push, and
PR calls, exact arguments shown). Never test merges without intending one.
