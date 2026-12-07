#!/usr/bin/env python3
"""CRD-mode parity tests: AgentGateway (apps/ai/agentgateway) vs LiteLLM config.

Usage (from anywhere, with home-cluster kubeconfig):
    KUBECONFIG=~/.kube/configs/home.yaml python3 apps/ai/agentgateway/tests/crd-tests.py

Port-forwards the CRD-provisioned proxy service in `ai`, fetches real Keycloak
tokens (client_credentials for the agentgateway-svc service identity, password
grant for test-user who is in /ai), and asserts:
  - all 8 chat models reachable with role-based allow/deny
  - image/TTS passthrough routes (DashScope native format, body-based RBAC)
  - all 17 MCP servers on their per-server endpoints /mcp/<server>
    (bearer-auth servers included), tool-name prefixes kept
  - tool-level RBAC (mcp.<target> / tool.<target>.<tool>)
  - public hostnames (llm-gw / mcp-gw) work end to end
No third-party dependencies.
"""
import base64
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

NS = "ai"
ID_NS = "ai"
TOKEN_EP = "https://auth.home.mirceanton.com/realms/Homelab/protocol/openid-connect/token"
LLM = "http://127.0.0.1:14000"
MCP_ROOT = "http://127.0.0.1:13000"
PUB_LLM = "https://llm-gw.home.mirceanton.com"
PUB_MCP_ROOT = "https://mcp-gw.home.mirceanton.com"

MODELS = [
    "deepseek-v4-pro", "deepseek-v4.1-flash", "glm-5.2", "glm-5.3",
    "qwen3.7-plus", "qwen3.8-flash", "qwen3.8-max", "qwen4-max-preview",
]
# Passthrough models (no AgentgatewayModel: CRD formats enum lacks ImageGeneration/Speech).
IMAGE_MODELS = ["qwen-image-3.0-pro", "wan2.7-image", "wan2.7-image-pro"]
IMG_PATH = "/api/v1/services/aigc/multimodal-generation/generation"
TTS_MODEL = "qwen-audio-3.0-tts-plus"
MCP_TARGETS = [
    "kubesearch", "mikrotik", "github", "truenas", "youtube-public",
    "youtube-analytics", "exa", "tavily", "streamarr", "firefly", "flux",
    "home-assistant", "modelhub", "navidrome", "grafana", "anytype", "vikunja",
]
# Servers whose upstream connection needs an injected bearer token.
AUTH_TARGETS = [
    "github", "truenas", "youtube-analytics", "exa", "tavily",
    "firefly", "modelhub", "vikunja",
]

RESULTS = []


def kubectl(*args):
    return subprocess.run(
        ["kubectl", *args], capture_output=True, text=True, check=True
    ).stdout.strip()


def b64secret(ns, name, key):
    raw = kubectl("get", "secret", name, "-n", ns, "-o", f"jsonpath={{.data.{key}}}")
    return base64.b64decode(raw).decode()


def post_form(url, fields):
    data = urllib.parse.urlencode(fields).encode()
    req = urllib.request.Request(url, data=data)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def client_credentials(client, secret):
    return post_form(
        TOKEN_EP,
        {"grant_type": "client_credentials", "client_id": client, "client_secret": secret},
    )["access_token"]


def password_grant(client, secret, username, password):
    return post_form(
        TOKEN_EP,
        {
            "grant_type": "password",
            "client_id": client,
            "client_secret": secret,
            "username": username,
            "password": password,
            "scope": "openid profile email roles groups",
        },
    )["access_token"]


def claims(token):
    payload = token.split(".")[1]
    payload += "=" * (-len(payload) % 4)
    return json.loads(base64.urlsafe_b64decode(payload))


def http(method, url, token=None, body=None, extra_headers=None):
    headers = dict(extra_headers or {})
    if token:
        headers["Authorization"] = "Bearer " + token
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        resp = urllib.request.urlopen(req, timeout=120)
        return resp.status, dict(resp.headers), resp.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read().decode()


def chat(base, token, model):
    return http(
        "POST",
        base + "/v1/chat/completions",
        token,
        {
            "model": model,
            "messages": [{"role": "user", "content": "Reply with the single word: pong"}],
            "max_tokens": 10,
        },
    )


def image_gen(base, token, model):
    """DashScope multimodal-generation native format (passthrough, no conversion)."""
    return http(
        "POST",
        base + IMG_PATH,
        token,
        {
            "model": model,
            "input": {"messages": [{"role": "user", "content": [{"text": "a blue square"}]}]},
            "parameters": {"size": "1024*1024", "n": 1},
        },
    )


class MCP:
    def __init__(self, url, token=None):
        self.url, self.token, self.session, self.id = url, token, None, 0

    def post(self, method, params=None, notify=False):
        self.id += 1
        body = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            body["params"] = params
        if not notify:
            body["id"] = self.id
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self.token:
            headers["Authorization"] = "Bearer " + self.token
        if self.session:
            headers["mcp-session-id"] = self.session
        req = urllib.request.Request(self.url, data=json.dumps(body).encode(), headers=headers)
        try:
            resp = urllib.request.urlopen(req, timeout=90)
        except urllib.error.HTTPError as e:
            return {"http_error": e.code, "body": e.read().decode()[:300],
                    "www_authenticate": e.headers.get("WWW-Authenticate")}
        sid = resp.headers.get("mcp-session-id")
        if sid:
            self.session = sid
        raw = resp.read().decode()
        if notify:
            return {"http": resp.status}
        if "text/event-stream" in resp.headers.get("content-type", ""):
            for line in raw.splitlines():
                if line.startswith("data: "):
                    return json.loads(line[6:])
            return {"raw": raw[:300]}
        return json.loads(raw) if raw else {"http": resp.status}

    def initialize(self):
        r = self.post("initialize", {
            "protocolVersion": "2025-06-18", "capabilities": {},
            "clientInfo": {"name": "crd-tests", "version": "1.0"},
        })
        self.post("notifications/initialized", notify=True)
        return r

    def tools(self):
        r = self.post("tools/list")
        return [t["name"] for t in r.get("result", {}).get("tools", [])]

    def call(self, name, args=None):
        return self.post("tools/call", {"name": name, "arguments": args or {}})


def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond)))
    print(("PASS  " if cond else "FAIL  ") + name + ("" if cond else "  :: " + str(detail)[:300]))


def main():
    pf = subprocess.Popen(
        ["kubectl", "port-forward", "-n", NS, "svc/agentgateway",
         "14000:4000", "13000:3000"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    time.sleep(3)
    try:
        run()
    finally:
        pf.terminate()
    failed = [n for n, ok in RESULTS if not ok]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} passed")
    sys.exit(1 if failed else 0)


def run():
    agw_id = b64secret(ID_NS, "agentgateway-oidc-secret", "client-id")
    agw_secret = b64secret(ID_NS, "agentgateway-oidc-secret", "client-secret")
    svc_id = b64secret(ID_NS, "agentgateway-svc-oidc-secret", "client-id")
    svc_secret = b64secret(ID_NS, "agentgateway-svc-oidc-secret", "client-secret")
    user_pass = b64secret(ID_NS, "keycloak-user-test-user", "password")

    svc_tok = client_credentials(svc_id, svc_secret)
    user_tok = password_grant(agw_id, agw_secret, "test-user", user_pass)

    # --- token shape -------------------------------------------------------
    uc = claims(user_tok)
    user_roles = set(uc.get("resource_access", {}).get("agentgateway", {}).get("roles", []))
    expected = ({f"model.{m}" for m in MODELS + IMAGE_MODELS + [TTS_MODEL]}
                | {f"mcp.{t}" for t in MCP_TARGETS})
    check("user token carries all 29 parity roles", expected <= user_roles,
          sorted(expected - user_roles))

    # --- LLM ---------------------------------------------------------------
    s, _, b = chat(LLM, None, "qwen3.8-flash")
    check("LLM no token -> 401", s == 401, (s, b))
    s, _, b = chat(LLM, "invalid.jwt.token", "qwen3.8-flash")
    check("LLM invalid token -> 401", s == 401, (s, b))
    s, _, b = chat(LLM, svc_tok, "qwen3.8-flash")
    check("LLM svc allowed model -> 200", s == 200, (s, b))
    s, _, b = chat(LLM, svc_tok, "qwen4-max-preview")
    check("LLM svc denied model -> 403", s == 403, (s, b))
    for m in MODELS:
        s, _, b = chat(LLM, user_tok, m)
        check(f"LLM user model {m} -> 200", s == 200, (s, b))
    s, _, b = http("GET", LLM + "/v1/models", user_tok)
    listed = {x["id"] for x in json.loads(b).get("data", [])} if s == 200 else set()
    check("LLM /v1/models lists all 8 models", s == 200 and set(MODELS) <= listed, (s, sorted(listed)))

    # --- image/TTS passthrough ----------------------------------------------
    s, _, b = image_gen(LLM, "invalid-token", "wan2.7-image")
    check("image no token -> 401", s == 401, (s, b))
    s, _, b = image_gen(LLM, svc_tok, "wan2.7-image")
    check("image svc (no image role) -> 403", s == 403, (s, b))
    s, _, b = image_gen(LLM, user_tok, "not-a-real-model")
    check("image unknown model in body -> 403", s == 403, (s, b))
    for m in IMAGE_MODELS:
        s, _, b = image_gen(LLM, user_tok, m)
        check(f"image user {m} -> 200", s == 200 and '"image"' in b, (s, b[:150]))
    tts_body = {"model": TTS_MODEL, "input": "Hello", "voice": "Cherry"}
    s, _, b = http("POST", LLM + "/v1/audio/speech", svc_tok, tts_body)
    check("tts svc (no tts role) -> 403", s == 403, (s, b))
    s, _, b = http("POST", LLM + "/v1/audio/speech", user_tok, tts_body)
    #? Upstream /compatible-mode/v1/audio/speech is 404 today (TTS is equally
    #? broken on LiteLLM). Parity = request passes gateway authn+authz unchanged.
    check("tts user passes gateway (upstream 404 parity)", s not in (401, 403), (s, b))

    # --- MCP: per-server endpoints /mcp/<target> -----------------------------
    s, h, b = http("POST", MCP_ROOT + "/mcp/kubesearch", None,
                   {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                    "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                               "clientInfo": {"name": "x", "version": "1"}}})
    check("MCP no token -> 401 + WWW-Authenticate", s == 401 and "www-authenticate" in
          {k.lower(): v for k, v in h.items()}, (s, h, b))
    s, _, b = http("GET", MCP_ROOT + "/.well-known/oauth-protected-resource/mcp/kubesearch")
    check("MCP protected-resource metadata -> 200", s == 200 and "authorization_servers" in b
          and "auth.home.mirceanton.com" in b, (s, b))

    # svc identity: only its one granted tool on kubesearch, nothing elsewhere.
    m = MCP(MCP_ROOT + "/mcp/kubesearch", svc_tok)
    init = m.initialize()
    check("MCP svc initialize ok", "result" in init, init)
    tools = m.tools()
    check("MCP svc sees ONLY kubesearch_kubesearch_status",
          tools == ["kubesearch_kubesearch_status"], tools)
    r = m.call("kubesearch_kubesearch_status")
    check("MCP svc allowed tool call ok", "result" in r, r)
    r = m.call("kubesearch_search_releases", {"query": "litellm"})
    denied = "error" in r or (r.get("http_error") == 400 and "-32602" in r.get("body", ""))
    check("MCP svc denied tool call rejected", denied, r)
    m = MCP(MCP_ROOT + "/mcp/mikrotik", svc_tok)
    m.initialize()
    check("MCP svc ungranted server sees no tools", m.tools() == [], m.tools())

    # user identity: every server reachable, prefixes kept, tools non-empty.
    total = 0
    for t in MCP_TARGETS:
        m = MCP(MCP_ROOT + "/mcp/" + t, user_tok)
        init = m.initialize()
        tools = m.tools() if "result" in init else []
        prefixes = {x.split("_")[0] for x in tools}
        ok = "result" in init and len(tools) > 0 and prefixes == {t}
        check(f"MCP user {t} tools/list ok ({len(tools)} tools)", ok,
              {"init": init, "prefixes": sorted(prefixes)})
        total += len(tools)
    check("MCP user total tool count sane (>700)", total > 700, total)
    m = MCP(MCP_ROOT + "/mcp/kubesearch", user_tok)
    m.initialize()
    r = m.call("kubesearch_kubesearch_status")
    check("MCP user kubesearch call ok", "result" in r, r)
    m = MCP(MCP_ROOT + "/mcp/mikrotik", user_tok)
    m.initialize()
    r = m.call("mikrotik_does_not_exist", {})
    #? Upstreams may reject via JSON-RPC error OR result.isError (mikrotik).
    denied = ("error" in r or r.get("result", {}).get("isError") is True
              or (r.get("http_error") == 400 and "-32602" in r.get("body", "")))
    check("MCP unknown tool rejected", denied, r)

    # --- public hostnames ----------------------------------------------------
    s, _, b = http("GET", PUB_LLM + "/v1/models", user_tok)
    check("public llm-gw /v1/models -> 200", s == 200, (s, b))
    s, _, b = chat(PUB_LLM, user_tok, "qwen3.8-flash")
    check("public llm-gw chat -> 200", s == 200, (s, b))
    s, _, b = image_gen(PUB_LLM, user_tok, "wan2.7-image")
    check("public llm-gw image -> 200", s == 200 and '"image"' in b, (s, b[:150]))
    pm = MCP(PUB_MCP_ROOT + "/mcp/kubesearch", user_tok)
    init = pm.initialize()
    check("public mcp-gw initialize ok", "result" in init, init)
    ptools = pm.tools()
    check("public mcp-gw tools/list non-empty", len(ptools) > 5, len(ptools))


if __name__ == "__main__":
    main()