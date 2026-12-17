---
name: obi-sandbox-auth
description: >-
  Authentication against the OBI (Open Brain Institute) auth-manager API from inside the OBI sandbox: exchanging the short-lived OBI_ACCESS_TOKEN once per session for a persistent token id, minting fresh access tokens from it, and getting offline-access consent before a job that runs on cluster resources (a Neurodamus/CoreNeuron simulation of more than 20 neurons, or an e-model optimization). Use whenever a task touches the OBI sandbox (execute-python, execute-shell), auth-manager endpoints, or a simulation launch; ordering and header format matter, so consult it before calling these endpoints.
license: Apache-2.0
---

# OBI Sandbox Authentication

> **Related generic skills:** [[obi-links]] — nothing from this skill is ever shown to the user, but the vlab/project ids used in the headers here are the same ones that go into a workflow link. Tokens, token ids, and consent URLs are never linked or displayed.

This skill governs how to authenticate against OBI's `auth-manager` API (base path `/api/auth-manager/v1/...` on the relevant OBI environment, e.g. `https://staging.cell-a.openbraininstitute.org`) from inside the OBI sandbox. The sandbox always exposes a short-lived bearer token as the `OBI_ACCESS_TOKEN` environment variable — never hardcode a token value, always read it from the environment.

**Tokens and token ids stay in the sandbox.** Whatever a tool call prints becomes part of the conversation, so never print a token, a token id, or the raw response of an auth-manager call. Use the helper below for every auth-manager call: it keeps the values in the kernel's memory and prints only the outcome.

## The model: exchange once, then mint on demand

**`OBI_ACCESS_TOKEN` is an ordinary Keycloak access token: it is fixed when the sandbox starts and expires an hour later.** New calls and new kernels get the same token; it is not refreshed. Do not treat it as a session-long credential, and do not try to keep it alive — access tokens are not designed to be extended. Only the *refresh* token can be long-lived, and auth-manager already vaults that for you.

So the whole scheme is two steps:

1. **Once, at session start:** exchange `OBI_ACCESS_TOKEN` for a vaulted refresh token. The helper keeps the **persistent token id** that comes back.
2. **Every time you need a credential after that:** mint a fresh access token from that id. `POST /v1/access-token` requires **no bearer token at all** — only the `id` header — so it works regardless of whether `OBI_ACCESS_TOKEN` has expired.

There is no expiry bookkeeping to do, and nothing to poll. If you find yourself tracking elapsed time to decide whether a token is still good, you are on the wrong path — just mint a new one.

## The helper

Run this once with `execute-python`, in the kernel you will work in, and replace `<obi-host>`:

```python
import os, requests

AUTH = "https://<obi-host>/api/auth-manager/v1"

class Hidden(str):
    """A string that shows as <hidden> if a cell echoes it. print() still reveals it."""
    def __repr__(self):
        return "<hidden>"

def _auth(method, path, headers=None):
    headers = headers or {"Authorization": f"Bearer {os.environ['OBI_ACCESS_TOKEN']}"}
    r = requests.request(method, f"{AUTH}/{path}", headers=headers, timeout=30)
    try:
        body = r.json()
    except ValueError:
        body = {}
    return r.status_code, body.get("data") or {}, f"{body.get('code')}: {body.get('error') or body.get('message')}"

def obi_exchange():
    """Trigger 1: store a login and keep its id in this kernel."""
    status, data, problem = _auth("POST", "token-exchange")
    if status == 200 and data.get("id"):
        os.environ["OBI_TOKEN_ID"] = data["id"]
        print("HTTP 200: login stored")
    else:
        print(f"HTTP {status}: {problem}")

def obi_token(offline=False):
    """Trigger 2: return a fresh access token. Assign it or pass it on; never print it."""
    token_id = os.environ["OBI_OFFLINE_TOKEN_ID" if offline else "OBI_TOKEN_ID"]
    status, data, problem = _auth("POST", "access-token", {"id": token_id})
    if status != 200 or not data.get("access_token"):
        raise RuntimeError(f"HTTP {status}: {problem}")
    return Hidden(data["access_token"])

def obi_consent_url():
    """Trigger 3a: print the link the user must open. It is the only value here meant to be shown."""
    status, data, problem = _auth("GET", "offline-token")
    print(data["consent_url"].replace(" ", "%20") if data.get("consent_url") else f"HTTP {status}: {problem}")

def obi_offline_login():
    """Trigger 3c: after the user has consented, keep the offline login's id in this kernel."""
    status, data, problem = _auth("POST", "offline-token-id")
    if status == 200 and data.get("persistent_token_id"):
        os.environ["OBI_OFFLINE_TOKEN_ID"] = data["persistent_token_id"]
        print("HTTP 200: offline login stored")
    else:
        print(f"HTTP {status}: {problem}")
```

Use the token without showing it:

```python
headers = {
    "Authorization": f"Bearer {obi_token()}",
    "virtual-lab-id": os.environ["OBI_VLAB_ID"],
    "project-id": os.environ["OBI_PROJECT_ID"],
}
```

For a `curl` example that uses `$TOKEN`, pass it through the environment:

```python
import subprocess
out = subprocess.run(["bash", "-c", command], env={**os.environ, "TOKEN": obi_token()}, capture_output=True, text=True)
print(out.stdout)
```

- **Don't print or echo** `headers`, `os.environ`, or a request object: they contain the token. Don't use `curl -v` or `set -x`.
- **Other kernels don't have the helper or the ids**, including the temporary kernel used when the default one is busy. Run the helper and `obi_exchange()` again there. If `OBI_ACCESS_TOKEN` has expired by then, wait for the original kernel instead. A background job started from this kernel inherits both ids.

## Trigger 1 — Session start: exchange the token

**When:** The first time the OBI sandbox is used in a session (first `execute-python`/`execute-shell` call), before anything else that needs auth. `OBI_ACCESS_TOKEN` is still fresh at this point; that window is short, so do this early.

**Action:** run `obi_exchange()`.

**Expected:** `HTTP 200: login stored`.

The id it keeps is **the UUID of the stored refresh token**, not a session identifier. It is the credential that matters for the rest of the session: `obi_token()` uses it whenever you need a usable token. The endpoint exchanges your bearer token with Keycloak, stores the resulting refresh token in auth-manager's vault, and returns this id.

**If it instead prints `token_not_active: Token is not active`:** the sandbox's token has already expired. Call the `kill-sandbox` tool to tear down and recreate the sandbox — this issues a fresh `OBI_ACCESS_TOKEN` automatically — then run the helper again and retry the exchange once. Pass the same `vlab_id`/`project_id`/`sandbox_number` as the code that hit the error; if it refuses because kernels are busy, stop yours with `interrupt-kernel` first (see [[obi-sandbox]]).

**If it prints `HTTP 400` with `validation_error` and Keycloak's "Refresh token not valid as requested_token_type because creating a new session is needed":** the access token is still valid, but Keycloak will not mint a refresh token from it. Seen on production with MCP-connector tokens (`azp` claim `obi-mcp`) whose `scope` includes `offline_access`: the connector login is an offline session, which Keycloak will not exchange. Production advertised that scope until 2026-12-09, so connector logins from before then are affected; a token from a current login has scope `openid profile email`:
1. **Do not kill the sandbox** for this — the new sandbox gets its token from the same connector session and the exchange fails the same way.
2. Ask the user to sign in again: disconnect and reconnect the OBI connector in their client. If no login page appears, the connector reused its stored offline login: ask them to remove `obi-mcp` under Applications in their account page (`https://cell-a.openbraininstitute.org/auth/realms/SBO/account`), reconnect and log in, then restart the sandbox (`kill-sandbox`, with their OK) so it gets the new token. Run the helper again and retry the exchange once. (Verified 2026-12-09: after removing the grant and logging in again, the exchange returned 200 and `/task/launch` accepted the job.)
3. If it still fails, carry on with `OBI_ACCESS_TOKEN`, read from the environment, as the bearer for EntityCore and obi-one calls. It expires an hour after the sandbox started and is not refreshed; after that every call returns 401 until the sandbox is restarted (`kill-sandbox`, with the user's OK), which issues a new token. Without a persistent token id, Trigger 2 is unavailable and `/api/obi-one/declared/task/launch` will fail with 500 "Failed to submit task job" — see [[parameter-scan]] → "When /task/launch returns 500".

## Trigger 2 — Any time you need a usable access token

**When:** Before any call that needs a bearer credential — an auth-manager call, a simulation launch, a downstream API request. There is no time threshold to track: mint one whenever you need one, and mint a new one rather than reusing an old one.

**Action:** call `obi_token()` where the token is needed, as in the `headers` example above.

There is **no `Authorization` header** on this call — the endpoint is unauthenticated by design and mints from the vaulted refresh token. That is precisely why it keeps working after `OBI_ACCESS_TOKEN` has expired, and why no keep-alive mechanism is needed.

**If this fails**, the vaulted refresh token or the underlying SSO session is gone — not a matter of elapsed time since the last call. Recover as in Trigger 1: kill and recreate the sandbox, then run the helper and redo the exchange to vault a new refresh token. (If Trigger 1 itself failed with the 400 above, you never had a persistent token id; there is nothing to recover here.)

### What *not* to do

- **Don't poll `refresh-token-id` on a timer as a keep-alive.** `POST /v1/refresh-token-id` requires a valid `Authorization: Bearer` header, so once `OBI_ACCESS_TOKEN` has expired — an hour after the sandbox started — it just returns 401. A scheme that checks in every couple of hours would 401 on every attempt while appearing to be a working refresh loop. It also does not extend the SSO session's idle timer or the vaulted token's lifetime; there is no call here that buys you more time.
- **Don't infer token validity from elapsed time.** If you genuinely need to test a token rather than just mint a new one, `GET /v1/validate-token` (with `Authorization: Bearer <token>`; POST returns 405) introspects it with Keycloak and returns `{"data":{"valid":true|false}}`. Minting is almost always simpler.

## Trigger 3 — Offline-access consent before a cluster job

**When:** About to launch a job that runs on **cluster resources**: a **Neurodamus/CoreNeuron** circuit simulation of **more than 20 neurons**, or an **e-model optimization** (`emodel_optimization`, always a cluster job). Do this check before the launch, not after. launch-system asks auth-manager for an *offline* token for every cluster job, so without consent the launch returns 500 "Failed to submit task job" even though `/v1/refresh-token-id` returns 200 and other launches work (production, 2026-12-09: `/v1/offline-token-id` returned 404 `token_not_found`).

Why 20: obi-one derives a circuit's *scale* from its neuron count — `single` (1), `pair` (2), `small` (≤ 20, `MAX_SMALL_MICROCIRCUIT_SIZE`), and `microcircuit` above that. For the NEURON/CoreNeuron simulators, `single`/`pair`/`small` route to `circuit_simulation_neurodamus_machine`, which is session-scoped and needs no offline token; anything larger routes to `circuit_simulation_neurodamus_cluster`, which runs on cluster resources and does require consent. **The routing is automatic** — the caller does not pick machine vs cluster, obi-one derives it from the circuit, so the neuron count is the only thing to check.

**Scope — among simulations, this applies to Neurodamus/CoreNeuron only.** Brian2, NEST and inait (LearningEngine) simulations have no cluster variant at all, so they never need the offline flow regardless of neuron count.

> Not to be confused with the `max_neurons=100` in obi-one's cluster instance table: that picks the `small` vs `large` instance size *once a job is already on the cluster path*. It is not the machine-vs-cluster cutoff and has nothing to do with whether consent is needed.

This is a multi-step flow because it needs a human in the loop:

**Step 3a — Request the consent URL:** run `obi_consent_url()`. It prints the link, with the spaces in its `scope` parameter already encoded.

**Step 3b — Show the user the consent URL.** This is required — do not skip or try to complete consent on the user's behalf. Present it as an actual clickable link, not truncated. Explain in one line what it's for: authorizing offline access so the simulation can keep running without the user staying logged in. **Tell the user to open the consent URL in their operating system's default browser** — the one already signed in to their OBI/SSO session — rather than an incognito window or a different browser, so the consent completes against the active session. Then wait for the user to confirm they've completed it before continuing — do not poll or guess.

**Step 3c — Confirm the offline login was stored:** run `obi_offline_login()`. It should print `HTTP 200: offline login stored`. Otherwise the user likely hasn't finished the consent step — ask them to confirm rather than proceeding.

**Step 3d — Launch with a token from the offline login:** use `obi_token(offline=True)` as the bearer credential for the simulation launch call.

The difference between the two ids is *what got vaulted*, not how you use them: Trigger 1 vaults an ordinary refresh token tied to the user's SSO session, while the consent flow vaults an **offline** token that outlives it — which is why a long-running simulation needs this path. Either way, mint fresh whenever you need a credential (step 3d again); never restart the consent flow from 3a just because a token aged out.

## Handling secrets

- Never print any part of an access token, of `OBI_ACCESS_TOKEN`, or of a token id, and never write one to a file. If asked to log or save output from these calls, keep only endpoint paths, HTTP status codes, and error codes.
- If the user asks whether a token exists, report the helper's status line, not the value.
- If a token or token id does get printed, tell the user.
- The `consent_url` itself must be shown in full and unredacted to the user (Step 3b) — it's meant for them to click — but treat it as a one-time, session-bound link and don't forward it anywhere else (e.g. don't paste it into a shared doc).
- **Nothing from this skill belongs in a session logbook** — not tokens, not consent URLs, not the endpoints or status codes, not the fact that a token was minted. Authentication is plumbing; see the "What never goes in" list in [[obi-logbook]].
- **The persistent token id is itself a credential.** Anyone holding it can mint access tokens without authenticating, since `/v1/access-token` takes no bearer. Treat it like a token: the helper keeps it in the kernel's memory, and it never goes into the conversation or a file.

## Quick reference

The helper makes these calls. Responses marked † contain credentials: never print them.

| Step | Endpoint | Method | Auth header | Returns |
|---|---|---|---|---|
| 1. Token exchange (once, at session start) | `/token-exchange` | POST | `Authorization: Bearer $OBI_ACCESS_TOKEN` | † `data.id` — the persistent token id (on 400 "creating a new session is needed": see Trigger 1) |
| 2. Mint an access token (every time one is needed) | `/access-token` | POST | `id: <persistent token id>` — **no bearer** | † `data.access_token`, `data.expires_in` |
| 3a. Offline consent URL | `/offline-token` | GET | `Authorization: Bearer $OBI_ACCESS_TOKEN` | `data.consent_url`, `data.session_state_id` |
| 3c. Offline token id | `/offline-token-id` | POST | `Authorization: Bearer $OBI_ACCESS_TOKEN` | † `data.persistent_token_id` |
| 3d. Mint from the offline id | `/access-token` | POST | `id: <persistent_token_id>` — **no bearer** | † `data.access_token`, `data.expires_in` |

`/v1/refresh-token-id` and `/v1/refresh-token` also exist and return a new persistent token id, but both require a valid `Authorization: Bearer` header — so neither is usable once `OBI_ACCESS_TOKEN` has expired, and neither is a keep-alive. `/v1/refresh-token-id` looks up the refresh token vaulted for the bearer's session (`session_state_id`) and returns 404 `token_not_found` when there is none; launch-system calls it on every `/task/launch`, which is why launch fails after a failed Trigger 1. `GET /v1/validate-token` introspects a token with Keycloak and returns `data.valid` (POST returns 405).
