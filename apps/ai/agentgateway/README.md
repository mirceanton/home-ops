# AgentGateway (CRD mode)

Production replacement for the LiteLLM deployment, built on **AgentGateway**
(Envoy-style gateway with native LLM / MCP / A2A support) driven entirely by
CRDs — the controller provisions the proxy from the `Gateway` resource, no
standalone Helm proxy, no config files. Auth is Keycloak OIDC; access control
is fine-grained (per-model, per-server, per-tool), not a single gateway role.

## Layout

```
agentgateway/
├── operator/            # agentgateway-operator KS: operator + CRDs (agentgateway-system)
├── app/                 # agentgateway-app KS (ai): the gateway itself
│   ├── gateway.yaml     #   Gateway: llm :4000, mcp :3000, a2a :3001 (reserved for kagent)
│   ├── parameters.yaml  #   proxy Deployment template (tiny requests; node pn64 is memory-bound)
│   ├── identities/      #   Keycloak client `agentgateway` + audience scope/mapper,
│   │                    #   agentgateway-svc (restricted service identity), test-user
│   ├── keycloak/mcp/    #   mcp.<server> roles (+ tool.kubesearch.kubesearch_status),
│   │                    #   granted to group /ai — one file per MCP server
│   ├── mcps/            #   gateway-level backends only: qwencloud-aigc (image/TTS
│   │                    #   passthrough) + external SaaS servers exa/tavily
│   ├── policies/        #   jwt (Keycloak validation, all listeners), aigc-authz
│   ├── httproutes.yaml  #   image/TTS routes, MCP OAuth metadata route, public hostnames
│   └── secrets/         #   session secret (SOPS)
└── models/              # agentgateway-models KS (ai): one folder per provider
    └── qwencloud/
        ├── provider.yaml    # shared provider config (baseURL, API key, model RBAC CEL)
        │                    #   — kustomize-merged into every model in this folder
        └── <model>/         # model.yaml (chat models) + role.yaml + rolemapping.yaml
```

**MCP servers are wired where they are deployed.** Each server's Flux
Kustomization contains its own `AgentgatewayBackend` + `AgentgatewayPolicy`
(tool RBAC, upstream bearer auth) + `HTTPRoute` (`/mcp/<server>` on the shared
gateway's `mcp` listener), e.g.:

| Server                                                                   | KS location                                | Wiring file                  |
| ------------------------------------------------------------------------ | ------------------------------------------ | ---------------------------- |
| kubesearch, mikrotik, github, truenas, youtube-public, youtube-analytics | `apps/ai/litellm/app/mcps/`                | `<server>-agentgateway.yaml` |
| exa, tavily (external SaaS)                                              | `agentgateway/app/mcps/`                   | `<server>.yaml`              |
| streamarr                                                                | `apps/downloads/streamarr/app/`            | `agentgateway.yaml`          |
| firefly                                                                  | `apps/finance/firefly/mcp/`                | `agentgateway.yaml`          |
| flux                                                                     | `apps/flux-system/flux-mcp/app/`           | `agentgateway.yaml`          |
| home-assistant                                                           | `apps/home-automation/home-assistant/mcp/` | `agentgateway.yaml`          |
| modelhub                                                                 | `apps/maker/modelhub/app/`                 | `agentgateway.yaml`          |
| navidrome                                                                | `apps/media/navidrome/mcp/`                | `agentgateway.yaml`          |
| grafana                                                                  | `apps/monitoring-system/grafana/app/`      | `agentgateway.yaml`          |
| anytype                                                                  | `apps/productivity/anytype-headless/mcp/`  | `agentgateway.yaml`          |
| vikunja                                                                  | `apps/productivity/vikunja/app/`           | `agentgateway.yaml`          |

Each server KS `dependsOn: agentgateway-app` (CRDs + Gateway must exist first).
The gateway's `mcp` listener allows routes `from: All` namespaces.

## Endpoints

| URL                                                                                        | What                                      |
| ------------------------------------------------------------------------------------------ | ----------------------------------------- |
| `https://llm-gw.home.mirceanton.com/v1/chat/completions`                                   | chat models (OpenAI format)               |
| `https://llm-gw.home.mirceanton.com/v1/models`                                             | model listing (any valid token)           |
| `https://llm-gw.home.mirceanton.com/api/v1/services/aigc/multimodal-generation/generation` | image models, DashScope native format     |
| `https://llm-gw.home.mirceanton.com/v1/audio/speech`                                       | TTS (upstream 404 today — LiteLLM parity) |
| `https://mcp-gw.home.mirceanton.com/mcp/<server>`                                          | one endpoint per MCP server               |
| `https://a2a-gw.home.mirceanton.com`                                                       | A2A listener — reserved for kagent agents |

Tool names keep their server prefix (`kubesearch_kubesearch_status`,
`grafana_list_dashboards`, …) — `prefixMode: Always` on every backend.

## Access control

One Keycloak client (`agentgateway`, audience via the `agentgateway-audience`
scope). Roles on that client, checked by CEL at the gateway:

- `model.<name>` — one chat/image/TTS model (models KS, per-model folder)
- `mcp.<server>` — all tools of one MCP server (app KS, `keycloak/mcp/`)
- `tool.<server>.<tool>` — a single tool (app KS)

Denied tools are hidden from `tools/list` AND rejected on direct `tools/call`;
unauthorized models 403. Expressions are unguarded on purpose: missing claims
error → fail closed. Group `/ai` carries all 29 parity roles; add users to it
in the Keycloak UI. `agentgateway-svc` is the restricted machine identity
(flash model + one kubesearch tool); `test-user` exercises the human path.

Model RBAC lives in `models/qwencloud/provider.yaml` (`llmRequest.model` —
NOT `llm.requestModel`, which is unpopulated at model level); image/TTS RBAC
in `app/policies/aigc-authz.yaml` (`json(request.body).model`); tool RBAC in
each server's backend policy (`mcp.tool.target` / `mcp.tool.name`).

## Adding things

**New chat model (same provider):** create `models/qwencloud/<model>/` with
`model.yaml` (name, `provider: Custom`, `formats: [Completions]`, parentRef
llm), `role.yaml`, `rolemapping.yaml`; add the three files to
`models/qwencloud/kustomization.yaml`. Provider config merges in automatically.

**New provider:** new folder under `models/` with its own `provider.yaml`
(baseURL + key + the same authorization CEL) and patch stanza.

**New MCP server:** in the server's own KS, add a file with
`AgentgatewayBackend` (`spec.mcp.targets`, `prefixMode: Always`),
`AgentgatewayPolicy` (tool-RBAC CEL + optional `backend.auth.secretRef`), and
an `HTTPRoute` `/mcp/<server>` → the backend, parentRef the gateway's `mcp`
listener (`namespace: ai`). Add `mcp.<server>` role + `/ai` mapping in
`app/keycloak/mcp/`, and `dependsOn: agentgateway-app` to the server KS.
Copy any existing server's file — they are deliberately uniform.

**Agent (A2A):** `AgentgatewayBackend` with `spec.a2a` + route on the `a2a`
listener. Reserved for kagent (needs Agent Substrate / K8s ≥1.37).

## Hard-won constraints (verified live on v1.8.1)

- One policy = one targetRef **kind**; `backend.*` sections target
  Gateway/Backend, `traffic.*` target Gateway/HTTPRoute — never mixed.
- Policies are namespace-local to their targets; backends reference secrets
  in their own namespace (hence per-server wiring, no ai-ns secret replicas).
- `spec.mcp` policies need an MCP backend target, not a Service.
- Multiple MCP backendRefs on one route load-balance (NOT federation); a
  selector-mode Virtual MCP exists but renames targets to `<service>-<port>`
  (parity-breaking) — per-server routes chosen instead.
- Host-rewrite (`traffic.hostRewrite.mode: Auto`) needed where the upstream
  validates Host: navidrome (alias Service), grafana, exa, tavily. Exa/tavily
  also get UA normalization (`backend.transformation`) — exa's WAF blocks
  script User-Agents.
- The Model CRD `formats` enum has no ImageGeneration/Speech → image/TTS are
  plain passthrough routes with body-model RBAC.

## Tests

```bash
KUBECONFIG=~/.kube/configs/home.yaml python3 apps/ai/agentgateway/tests/crd-tests.py
```

Port-forwards the proxy, gets real Keycloak tokens, and asserts: 8 chat models
allow/deny, image/TTS passthrough + RBAC, all 17 per-server MCP endpoints
(tools/list, prefixes, bearer-auth servers), tool-level RBAC for the
restricted identity, public hostnames. No third-party dependencies.

## Migration notes (vs LiteLLM)

Still missing upstream: spend/budget tracking, fallback chains. TTS upstream
endpoint is broken on both gateways. LiteLLM keeps running until cutover.
