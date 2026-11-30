---
name: obi-logbook
description: Generic skill — the scientific logbook convention for every OBI (Open Brain Institute) scientific workflow. Defines where the logbook lives (the project's shared research log, written over HTTP from the sandbox with the logbook service API), when to write to it, and (most importantly) what belongs in it — the science, not the plumbing. Invoke this skill at the start of any OBI scientific session (circuit simulation, disease modeling, single-cell/ME model building, ion channel fitting, skeletonization, data integration, visualization) and keep adding to the logbook as the session progresses. Every OBI scientific skill defers to this one for logbook mechanics and content rules, so read it once per session rather than re-deriving a format.
license: Apache-2.0
---

# OBI Scientific Logbook

Every OBI scientific session keeps a logbook. It is the lab notebook for the work: a colleague who was not in the room should be able to read it and understand **what scientific question was asked, what was done to answer it, what came out, and whether to trust it** — without ever needing to know which API was called.

> **Related generic skills:** [[obi-sandbox-auth]] for credentials and consent flows. It does not belong in the logbook's *content* — see "What never goes in" below. [[obi-links]] governs how ids, files, and jobs are turned into links; of those, only **entity links** belong in the logbook — see "Links in the logbook" below.

---

## Where the logbook lives

The logbook is the project's **research log**: one shared, live record in the OBI web app. Every member of the project, and their agents, read it while you write. You write it from the sandbox, over HTTP: see "Calling the research log".

| What | Where it goes | How |
|---|---|---|
| The logbook text | The research log | `add_entry`, `edit` |
| Plots, results, inputs, scripts | The research log's files, in EntityCore | `save_file` from the topic folder, then one entry that shows it |
| Scratch files | The sandbox, under `{topic_dir}` | They stay there; nobody else needs them |

- **No `logbook.md`.** Never create or append to a logbook file in the sandbox. When another OBI skill shows `logbook.md` in a folder layout, appends to it, or hands the file to the user, do what this skill says instead.
- **The sandbox is the workshop.** Run code there as usual. As soon as a plot, result, input or script matters to the user, save it to the research log: a colleague cannot open your sandbox.
- **Everything you write is visible at once**, under the user's name with your agent label. There is no draft and no approval step.

---

## The one rule

**Log the science, not the plumbing.**

The logbook is written for a neuroscientist reading it six months later, not for a developer debugging a request. If a sentence would only make sense to someone looking at a terminal, it does not belong in the logbook.

### What goes in

| Category | Examples |
|---|---|
| **Question** | What is being investigated, and why this approach can answer it |
| **Model / data provenance** | Which circuit, morphology, e-model, recording, or mesh was used — name, brain region, species/strain, scale (neuron counts, cell types), and *why it was chosen over the alternatives* |
| **Scientific parameters** | Every biophysical value set or changed: quantity, baseline → new value, **units**, which cell type / compartment / synapse type it applies to, and the **citation** justifying it |
| **Protocol** | Stimulus type and amplitude, duration, temperature, holding potential, number of repetitions/seeds, what was recorded and where |
| **Comparisons** | What is the control, what is the perturbed condition, and what is held identical between them |
| **Results** | The actual numbers with units (firing rates in Hz, latencies in ms, voltages in mV, feature values), plus the figures produced and what each one shows |
| **Interpretation** | What the result means for the question — including when it *contradicts* the hypothesis |
| **Caveats & limitations** | Small N, unvalidated parameter, arbitrary choice, known model limitation, approximation taken |
| **Provenance IDs** | EntityCore IDs of the entities used and produced, in a compact table — these are scientific provenance, not plumbing |
| **Next steps** | What the result suggests trying next |

### What never goes in

Do not write any of these into the logbook:

- HTTP verbs, endpoint paths, status codes, request/response bodies, `curl` commands
- Authentication: tokens, token exchange, refresh, consent URLs, `virtual-lab-id` / `project-id` headers, anything from [[obi-sandbox-auth]] — **never write a token or any part of one into the logbook**
- Tool names, MCP connector names, sandbox lifecycle (kill/restart), sandbox numbers and kernel names, polling loops, retries, timeouts
- Bugs, workarounds, and error messages encountered along the way — those are session chatter, and the platform-level ones already live in the relevant skill's Known Issues section
- Intermediate/scratch file paths and download plumbing

One exception, scientific in nature: **a technical fact that changes the scientific reading of a result** — e.g. "the simulation was cut to 500 ms, so late-phase adaptation is not captured". Write it as a scientific caveat, in scientific terms, not as an incident report.

> **Sanity check before adding an entry:** would this line still make sense if the platform were replaced tomorrow by a completely different one? If yes, it is science — write it. If no, leave it out.

---

## Links in the logbook

[[obi-links]] governs how ids, files, and jobs become clickable for the user. Only part of that belongs in the permanent record:

| | In the logbook? |
|---|---|
| **Entity links** — `https://{domain}/app/entity/{id}` | **Yes.** Provenance IDs are science; make the id cells in the provenance table links so a reader can open the entity. Use the domain of the environment the work ran against. |
| **Saved files** — plots, results, inputs, scripts | **Yes, saved with `save_file`.** Refer to them by the exact name it returns (`plots/rate.3fa9c1d2e4b7.png`): that name is that exact file, for ever. A sandbox path is not a link: nobody but the user can open it. |
| **Workflow activity links** | **No.** Session plumbing — hand them to the user in the reply instead. |
| **Download URLs, tokens, consent URLs** | **Never.** Credentials, not provenance — see "What never goes in" above. |

## Calling the research log

There are no logbook tools. The research log is a platform API like the others: you call it over HTTP **from the sandbox** (`execute-python`), with the user's token, as [[obi-sandbox-auth]] describes.

| Service | Base URL | What it holds |
|---|---|---|
| Logbook service | `https://<obi-host>/api/logbook/v1` | The pages of a log and their text, file uploads |
| EntityCore | `https://<obi-host>/api/entitycore` | The list of research logs, and their saved files |

Every call sends these headers:

| Header | Value |
|---|---|
| `Authorization` | `Bearer <access token>`: minted as [[obi-sandbox-auth]] says (Trigger 2), never written anywhere |
| `virtual-lab-id`, `project-id` | The project of the log |
| `x-request-origin` | JSON `{"client": "<your client>", "surface": "mcp"}`, e.g. `{"client": "claude-code", "surface": "mcp"}`. It labels your entries with your agent (`bob-claude`). Optional fields: `clientVersion`, `model`, `sessionId` |
| `idempotency-key` | Required on every logbook `POST`: 8 to 128 characters of `A-Z a-z 0-9 _ . : -`. The same key with the same body is applied once, however often it is sent |

### The helper

At session start, after the token exchange of [[obi-sandbox-auth]], run this once in the sandbox's kernel. Set `TOKEN_ID` to the persistent token id and `ORIGIN` to your own client name. Every call below uses these functions; never call the endpoints by hand.

```python
import hashlib, json, os, pathlib, re, time
import requests

ENV = os.environ.get("OBI_ENVIRONMENT", "production")
ENTITYCORE = (os.environ.get(f"ENTITYSDK_{ENV.upper()}_API_URL") or {
    "production": "https://cell-a.openbraininstitute.org/api/entitycore",
    "staging": "https://staging.cell-a.openbraininstitute.org/api/entitycore",
}[ENV]).rstrip("/")
HOST = ENTITYCORE.removesuffix("/api/entitycore")
LOGBOOK = HOST + "/api/logbook/v1"
WEB = {"production": "https://www.openbraininstitute.org", "staging": "https://staging.openbraininstitute.org"}[ENV] \
    if HOST.startswith("https://") else "http://localhost:5173"  # local stack: the web app on this machine
HOME = pathlib.Path("/home/jovyan")
TOKEN_ID = None  # the persistent token id from obi-sandbox-auth (Trigger 1); None: OBI_ACCESS_TOKEN
ORIGIN = json.dumps({"client": "claude-code", "surface": "mcp"})  # your own client name
PROJECT = (os.environ["OBI_VLAB_ID"], os.environ["OBI_PROJECT_ID"])  # change only on the user's yes


class LogbookError(Exception):
    def __init__(self, status, problem):
        self.status, self.problem = status, problem
        kind = problem.get("type") if isinstance(problem, dict) else None
        detail = problem.get("detail") or problem.get("title") if isinstance(problem, dict) else problem
        self.type = kind
        super().__init__(f"{status} {kind or ''}: {str(detail)[:500]}")


def token():
    if TOKEN_ID is None:
        return os.environ["OBI_ACCESS_TOKEN"]
    r = requests.post(f"{HOST}/api/auth-manager/v1/access-token", headers={"id": TOKEN_ID}, timeout=30)
    r.raise_for_status()
    return r.json()["data"]["access_token"]


def key_of(*parts):
    """An Idempotency-Key made from the content: the same call sent again is applied once."""
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()


def call(method, url, *, key=None, **kw):
    """One call to the logbook or EntityCore. Retries 429/503 only when that is safe."""
    headers = {"virtual-lab-id": PROJECT[0], "project-id": PROJECT[1], "x-request-origin": ORIGIN}
    if key:
        headers["idempotency-key"] = key  # same key, same body: applied once, however often sent
    safe = method == "GET" or key is not None
    for attempt in range(5):
        headers["authorization"] = "Bearer " + token()
        r = requests.request(method, url, headers=headers, timeout=60, **kw)
        if not (safe and r.status_code in (429, 503)):
            break
        time.sleep(float(r.headers.get("retry-after") or min(2 ** attempt, 8)))
    if r.status_code >= 400:
        try:
            raise LogbookError(r.status_code, r.json())
        except ValueError:
            raise LogbookError(r.status_code, r.text[:500]) from None
    return r


def storage_url(url):
    """Local stack only: storage signs for localhost:4566, which the sandbox reaches through the gateway host."""
    return url if HOST.startswith("https://") else url.replace("//localhost:4566", f"//{HOST.split('//')[1]}:4566", 1)


def url_of(log_id, project=None):
    vlab, proj = project or PROJECT
    return f"{WEB}/app/virtual-lab/{vlab}/{proj}/logbook/{log_id}"


# ---- logs (EntityCore) ----
def list_logs(search=None, page_size=20):
    params = {"page_size": page_size, "order_by": "-update_date"}
    if search:
        words = [w.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") for w in search.split()]
        params["name__ilike"] = "%" + "%".join(words) + "%"
    data = call("GET", f"{ENTITYCORE}/research-log", params=params).json()
    return [{"id": l["id"], "name": l["name"], "description": l.get("description"),
             "project_id": l["authorized_project_id"], "url": url_of(l["id"], (PROJECT[0], l["authorized_project_id"]))}
            for l in data["data"]]


def create_log(name, description):
    log = call("POST", f"{ENTITYCORE}/research-log", json={"name": name, "description": description}).json()
    return {"id": log["id"], "name": log["name"], "url": url_of(log["id"])}


# ---- pages and text (logbook service) ----
def list_pages(log_id):
    """Opens the log (the first writer call makes its main page) and answers its pages in order."""
    return [{k: p[k] for k in ("id", "kind", "title", "position")}
            for p in call("GET", f"{LOGBOOK}/research/{log_id}").json()["pages"]]


def create_page(log_id, title):
    for p in list_pages(log_id):  # never make a section twice
        if p["title"].strip().lower() == title.strip().lower():
            return p
    body = {"title": title, "kind": "section"}
    p = call("POST", f"{LOGBOOK}/research/{log_id}/page", json=body, key=key_of(log_id, title.lower())).json()
    return {k: p[k] for k in ("id", "kind", "title", "position")}


def read(page_id):
    """The page's blocks: id, type, rev, markdown. Print only what you need of it."""
    return call("GET", f"{LOGBOOK}/page/{page_id}/content").json()["blocks"]


def edit(page_id, ops):
    """ops: append / insertAfter / insertBefore / replace (+rev) / delete (+rev). All or none."""
    r = call("POST", f"{LOGBOOK}/page/{page_id}/content", json={"ops": ops}, key=key_of(page_id, ops))
    return {"blocks": r.json()["blocks"], "already_sent": r.headers.get("idempotent-replayed") == "true"}


def add_entry(page_id, markdown):
    return edit(page_id, [{"append": markdown}])


# ---- the topic folder ----
def _manifest(folder):
    marker = folder / "manifest.json"
    return json.loads(marker.read_text()) if marker.exists() else None


def open_folder(log_id, topic=None):
    """The log's folder in the sandbox: found by its manifest.json, or made with `topic`."""
    for marker in HOME.glob("*/manifest.json"):
        if _manifest(marker.parent).get("research_log_id") == log_id:
            return marker.parent
    if topic is None:
        raise LookupError("This log has no folder yet: call open_folder(log_id, topic='<kebab-case>').")
    folder = HOME / topic
    if _manifest(folder):
        raise FileExistsError(f"{folder} belongs to another research log: choose a more specific topic.")
    if folder.exists() and any(folder.iterdir()):
        raise FileExistsError(f"{folder} exists with no manifest: ask the user if it holds this log's work, "
                              "then call adopt_folder(log_id, topic).")
    return adopt_folder(log_id, topic)


def adopt_folder(log_id, topic):
    folder = HOME / topic
    for sub in ("plots", "results", "code"):
        (folder / sub).mkdir(parents=True, exist_ok=True)
    (folder / "manifest.json").write_text(json.dumps(
        {"version": 1, "research_log_id": log_id, "virtual_lab_id": PROJECT[0], "project_id": PROJECT[1]}))
    return folder


# ---- files (saved to the log, in EntityCore) ----
def save_file(log_id, path):
    """Saves a file of the log's folder. Answers its saved name: use that name in the entry."""
    path = pathlib.Path(path).resolve()
    folder = open_folder(log_id)
    rel = path.relative_to(folder)  # ValueError: the file is not in the log's folder
    if rel.name == "manifest.json":
        raise PermissionError("The manifest is never saved.")
    if _manifest(folder)["project_id"] != PROJECT[1]:
        raise PermissionError(f"This folder's log is in project {_manifest(folder)['project_id']}: ask the user.")
    before = path.stat()
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    body = {"name": path.name, "size": before.st_size, "sha256": digest.hexdigest()}
    if rel.parent != pathlib.Path("."):
        body["folder"] = rel.parent.as_posix()
    answer = call("POST", f"{LOGBOOK}/research/{log_id}/upload", json=body, key=key_of(log_id, body)).json()
    if answer["upload"]:
        with path.open("rb") as f:
            put = requests.put(storage_url(answer["upload"]["url"]), data=f, headers=answer["upload"]["headers"], timeout=3600)
        if put.status_code == 400 or path.stat().st_mtime != before.st_mtime:
            raise RuntimeError(f"{rel} changed while it was being saved: wait for the run to end, then save again.")
        if put.status_code not in (200, 412):  # 412: the same bytes were saved in between, done
            raise RuntimeError(f"Storage answered {put.status_code}: {put.text[:300]}")
    return {"name": answer["path"], "already_saved": answer["upload"] is None}


def _files_folder(log_id):
    log = call("GET", f"{ENTITYCORE}/research-log/{log_id}").json()
    return next((a["id"] for a in log["assets"] if a["label"] == "research_log_files"
                 and a["is_directory"] and a["status"] == "created"), None)


def list_files(log_id):
    folder = _files_folder(log_id)
    if folder is None:
        return []
    files = call("GET", f"{ENTITYCORE}/research-log/{log_id}/assets/{folder}/list").json()["files"]
    return sorted(({"name": f["name"], "size": f["size"], "last_modified": f["last_modified"]}
                   for f in files.values()), key=lambda f: f["name"])


def fetch_file(log_id, name, path=None):
    """Copies a saved file into the log's folder: plots/rate.<hash>.png goes to plots/rate.png."""
    folder = open_folder(log_id)
    local = re.sub(r"\.[0-9a-f]{12}(?=\.[^.]*$|$)", "", name)  # the saved name without its hash
    target = pathlib.Path(path).resolve() if path else folder / local
    target.relative_to(folder)  # ValueError: a copy goes only into the log's folder
    files_folder = _files_folder(log_id)
    if files_folder is None:
        raise FileNotFoundError(f"{name} is not saved in this log.")
    found = call("GET", f"{ENTITYCORE}/research-log/{log_id}/assets/{files_folder}/download",
                 params={"asset_path": name}, allow_redirects=False)  # a redirect to storage, no token
    r = requests.get(storage_url(found.headers["location"]), stream=True, timeout=600)
    r.raise_for_status()
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("wb") as f:
        for chunk in r.iter_content(1 << 20):
            f.write(chunk)
    return {"name": name, "path": str(target), "size": target.stat().st_size}
```

What the helper does for you, so you do not do it again:

- **Retries** a `503` (not stored yet) and a `429` (rate limited), only where it is safe: reads, and writes that carry an idempotency key.
- **Makes each write's idempotency key from its content.** The very same entry sent twice is added once (`already_sent: True` the second time). An entry with any word changed is a new one.
- **Raises `LogbookError`** for any other refusal, with `.status`, `.type` (see "Answers that need you") and the server's message.
- **On the local stack** (`OBI_ENVIRONMENT` with an `ENTITYSDK_*_API_URL` that is not https), it reaches the web app and storage at their local addresses.

### The endpoints

For reference: the helper wraps all of them.

| Helper | Call | Answer |
|---|---|---|
| `list_logs(search=None, page_size=20)` | `GET /api/entitycore/research-log?order_by=-update_date&name__ilike=%words%` | logs: `id`, `name`, `description`, `project_id`, `url` |
| `create_log(name, description)` | `POST /api/entitycore/research-log` | the new log: `id`, `name`, `url` |
| `list_pages(log_id)` | `GET /api/logbook/v1/research/{log_id}` (the first writer call makes the main page) | pages in order: `id`, `kind` (`main` or `section`), `title`, `position` |
| `create_page(log_id, title)` | `POST /api/logbook/v1/research/{log_id}/page` `{"title", "kind": "section"}` | the page (the one already there if a page has that title) |
| `read(page_id)` | `GET /api/logbook/v1/page/{page_id}/content` | blocks in order: `id`, `type`, `rev`, `markdown` |
| `edit(page_id, ops)` | `POST /api/logbook/v1/page/{page_id}/content` `{"ops": [...]}` | `blocks` (`id`, `type`, `rev` of the blocks written), `already_sent` |
| `add_entry(page_id, markdown)` | the same, with one `append` | the same |
| `save_file(log_id, path)` | `POST /api/logbook/v1/research/{log_id}/upload` `{"name", "folder", "size", "sha256"}`, then `PUT` the bytes to the presigned address it answers | `name` (the saved name), `already_saved` |
| `list_files(log_id)` | `GET /api/entitycore/research-log/{log_id}`, then `…/assets/{folder}/list` | files: `name`, `size`, `last_modified` |
| `fetch_file(log_id, name, path=None)` | `GET /api/entitycore/research-log/{log_id}/assets/{folder}/download?asset_path=<name>`, a redirect to storage | `name`, `path`, `size` |
| `open_folder(log_id, topic=None)`, `adopt_folder(log_id, topic)` | the sandbox only: no call | the topic directory |

The `ops` of `edit`, applied in order, all or none:

- `{"append": "<markdown>"}` adds at the end of the page.
- `{"insertAfter": "<block id>", "markdown": "…"}` and `{"insertBefore": "<block id>", "markdown": "…"}` add next to a block.
- `{"replace": "<block id>", "rev": "<rev>", "markdown": "…"}` rewrites a block; it keeps its id, and only the words that changed lose their author.
- `{"delete": "<block id>", "rev": "<rev>"}` removes a block.

Limits: 1 to 50 operations and 1 MB of markdown per call; a saved file at most 5 GiB.

---

## The sandbox directory convention

The sandbox is where code runs. This layout governs **all** OBI scientific work on the sandbox. Every skill that writes a file follows it.

**One directory per topic, at the root of the persistent volume:**

```
/home/jovyan/<topic>/
```

`<topic>` is the scientific subject of the conversation, in kebab-case — `alzheimer-ca1`, `nav1.6-fitting`, `v1-microcircuit`, `thalamic-mesh-skeletons`. It names *what is being studied*, not which workflow or API is being used: everything a conversation produces lands under one topic, even when the work spans several skills. One conversation, one topic directory, one research log.

### Inside a topic directory

A fixed backbone, plus input directories named for what they actually hold:

```
/home/jovyan/<topic>/
├── manifest.json       ← written by open_folder; never touch it
├── <inputs…>/          ← one dir per input kind, named for its contents
├── results/            ← raw outputs; one subdir per condition when comparing
│   ├── <condition-a>/
│   └── <condition-b>/
├── plots/              ← figures
└── code/               ← every script written, for reproducibility
```

`plots/`, `code/`, and `results/` are the backbone — always present, always named this way, so any skill and any later conversation can find them without asking. The input directories are workflow-specific: name them for their contents (`circuit-original/`, `circuit-disease/`, `meshes/`, `recordings/`, `morphologies/`), and create them yourself inside the topic directory. Where a workflow compares conditions, mirror those condition names under `results/`.

### Opening the topic directory

Open it with `open_folder(log_id)`, right after the research log is found or created, **before any scientific work starts**. Never create the topic directory by hand.

- **The log already has a folder** (an earlier conversation, or the same home in another project) → it answers that folder. Use it.
- **`LookupError`: the log has no folder yet** → call `open_folder(log_id, topic="<kebab-case>")`: it creates `/home/jovyan/<topic>/` with `plots/`, `results/` and `code/`, and writes its `manifest.json`.
- **`FileExistsError`: that name belongs to another log** → choose a more specific topic name (`alzheimer-ca1-hcn-sweep` rather than a second `alzheimer-ca1`). A name that collides is usually a name that was too vague anyway.
- **`FileExistsError`: that folder exists with no manifest** (work from before the research log) → ask the user whether it holds the work of this log. Only on a yes, call `adopt_folder(log_id, topic)`. Adopting uploads nothing.
- **Never write, edit, move or delete `manifest.json`.** It ties the folder to its research log and its project, and `save_file` checks it before every save.

**Use the returned folder as `topic_dir`, the root for every sandbox path for the rest of the conversation.** Build absolute paths from it — never scatter files in `/tmp`, `~`, or a bare `/home/jovyan/outputs`, which either do not survive or cannot be traced back to the work that produced them.

### A research log in another project

A research log belongs to one project, and its files may be written only from that project.

- The user names a log that `list_logs` does not find in the current project → `list-virtual-labs-and-projects` shows the user's other projects; look there with `PROJECT` set to each one in turn, then set it back.
- The log is in another project → tell the user which project it is in and ask whether to work there. Ask **once per topic** in the conversation, not on every call.
- On a yes, set `PROJECT = ("<vlab_id>", "<project_id>")` in the kernel and pass the same `vlab_id` and `project_id` on every sandbox tool call for this topic. Nothing is copied between projects; the home is the same, so `open_folder` finds the folder if the user worked on it before.
- A `403` or a `404` on a log you know exists means the same thing: ask the user, then work in that log's project.

### Saving files

- Save any file of the topic directory that a colleague needs: figures, results, inputs, and the scripts in `code/` that produced them.
- **Save a file only after the run that writes it has finished.**
- `save_file` answers the saved name, made from the file's content: `plots/rate.png` is saved as `plots/rate.3fa9c1d2e4b7.png`. Use that exact name in the entry: `![Firing rate under HCN block](plots/rate.3fa9c1d2e4b7.png)`, or `::file[fit.py]{path=code/fit.3fa9c1d2e4b7.py}` for a file that is not an image.
- **A saved file is never replaced.** A changed file gets a new name by itself, so an earlier entry keeps showing the file it described. The same content saved again uploads nothing (`already_saved: True`).
- `RuntimeError: … changed while it was being saved` means a run is still writing the file: wait until it has finished, then save it again.

### Using saved files again

A saved file stays in the sandbox too: saving is a copy. `list_files(log_id)` lists the files the research log saved, a colleague's too.

- Fetch only the files the task needs, with `fetch_file(log_id, name)` and the saved name. Without a `path`, the copy goes to its name in the folder (`plots/rate.3fa9c1d2e4b7.png` goes to `<topic_dir>/plots/rate.png`). A `path` must be inside `<topic_dir>`.
- Fetch everything only when the user asks for it.
- A file saved several times has one saved name per version; the newest has the latest `last_modified`. Fetch an older version by its full saved name, to another `path` if the newest is already there.

---

## When to write

Add as you go. **Never reconstruct the logbook at the end of the session** — by then the reasoning behind each choice has been lost, and a session that fails partway leaves nothing behind.

| Moment | Add |
|---|---|
| Session start | The scientific question / objective |
| A scientific choice is made | What was chosen, and the reason it was chosen over alternatives |
| A parameter is set or changed | Value, units, scope, and citation — before running anything with it |
| An input is prepared | Save it if it matters to the user (a recording, a modified circuit, a parameter table), then say what it is |
| A run is launched | What is being run, under what protocol, and what it is expected to show |
| A run finishes | The numbers that came out, with units; save the result files that matter and the script that produced them |
| A figure is produced | Save it, then one line on what it shows |
| Interpretation forms | What the result means, including surprises and negative results |
| Session end | Results summary, caveats, next steps, and that the work is complete |

**Cite before you use.** Any biophysical parameter that came from the literature gets its reference recorded at the moment it is adopted. An unattributed parameter is a defect, not a shortcut.

### The calls

| Moment | Call |
|---|---|
| Session start | The token exchange of [[obi-sandbox-auth]], then the helper above. Then `list_logs()`: the research logs of the project. Is this topic already there? Match by meaning, not by spelling: a person may have typed the title in the web app. **Found** → resume that log and say so. **Not found** → `create_log(name, description)`, with the title as its name and the scientific question as its description |
| Right after the log is found or created | `open_folder(log_id)`: the topic directory, see "Opening the topic directory" |
| Then | `list_pages(log_id)`: its main page (the report) and the section pages already there, with their ids. Keep the ids for the whole session |
| Every moment of the table above | One `add_entry(page_id, markdown)` on the page of that section of the Structure below, added at the end of that page. It needs no read first. The section has no page yet → `create_page(log_id, title)` with the section's name as its title, once, then write there |
| A plot, result, input or script that matters, once the run that writes it has finished | `save_file(log_id, path)`, then one `add_entry` on the page of the section it belongs to (a figure under Results, an input under Inputs & Provenance, a script under Outputs) that shows it by the saved name and says what it shows |
| Changing or removing earlier text | `read(page_id)` of that page first: each block has an `id`, a `rev` and its markdown. Then one `edit(page_id, ops)` with `replace` (the whole block with the words changed), `delete`, `insertAfter` or `insertBefore`, each naming a block by `id` and, for replace and delete, its `rev`. A `block-changed` error means someone edited that block since your read: read again and redo the edit on the new text, never over it |
| Session end | The last entry, then the report on the main page (the page with `kind: "main"`): see "The main page" below. Then give the user the `url` of the log |

- **Never make a section twice.** `create_page` answers the page already there when a page has that title (a person may have made it in the web app, or an earlier call may have made it before it failed).
- **Print only what you need.** A page can be long: from `read`, print the ids, revs and the first words of the blocks you look for, not the whole page.
- **At most 1 MB of markdown per call.** A longer text (a big table, a long raw output) goes in several `add_entry` calls, or better as a saved file with a short entry that points to it.
- **A call still fails after the helper's retries** → `read` the page to see whether your entry is there, and send it again only if it is missing. Sending the very same entry again is safe (it is added once).
- **`already_sent: True`** means this very same change was sent before: it is applied once, not twice. If its text is not on the page (`read`), someone removed it since: send it with a word changed if it must be there.
- **An old `logbook.md`** in the topic directory (work from before the research log): add its text as the first entry of the log, then replace the content of the file with one line that gives the `url` of the log. After that, write only to the log.

### Answers that need you

A refused call raises `LogbookError`; its `.type` says what happened (the logbook service answers these types; EntityCore answers its own messages, with the same statuses). The ones to know:

| `.status` / `.type` | Do |
|---|---|
| `409 block-changed` | Someone edited that block since your read. `read` again and redo the edit on the new text. |
| `409 block-missing` | The block is gone. `read` again. |
| `409 page-full` | The page is at its size limit. Put the rest in a section page, or as a saved file. |
| `422 idempotency-key-reused` | The same key with another body: you changed an entry and reused its key. The helper makes keys from the content, so this means a hand-made key: let the helper make it. |
| `413 too-large` | Split the text into several calls. |
| `422 validation` | An argument is wrong (an id that is not a UUID, an empty title): the message names it. Fix it and call again. |
| `401 unauthenticated` | The token is gone: mint a new one as [[obi-sandbox-auth]] says, and call again. |
| `403 forbidden` | You may not write in this log (read access only, or another project). Tell the user, or see "A research log in another project". |
| `404 not-found` | No such log or page in this project: `list_logs` / `list_pages` again, or see "A research log in another project". |
| `503 unavailable`, `overloaded` after the retries | The service is busy. Wait a minute, `read` to see what was done, then call again once. If it fails again, tell the user. |
| `LookupError`, `FileExistsError`, `PermissionError` from the folder functions | See "Opening the topic directory". |
| `ValueError` from `save_file` or `fetch_file` | The path is outside the log's folder. Use a path inside `topic_dir`. |

---

## Structure

A research log is a set of pages that people and agents edit at the same time. Each page is edited on its own, so a colleague can fix the Caveats while you add to the Results.

### The main page

The first page of every log. It is the report a reader opens first, short:

- At session start: the scientific question in one or two sentences, and why this workflow can answer it.
- At session end: what was found, in a few sentences with the key numbers and units, and whether to trust it. Name the sections a reader should open for the detail (they are listed beside the page in the web app: no links needed).

The detail never goes here: it goes in the section pages.

### The section pages

One page per section of the shape below, titled with the section's name exactly as written here (`Objective`, `Inputs & Provenance`, `Parameters`, `Protocol`, `Runs`, `Results`, `Interpretation`, `Caveats`, `Outputs`, `Next Steps`), created the first time that section has something to say, so the pages come in the order the work happened. Each moment of "When to write" adds one entry to its section's page; a section grows by entries, it is never written once at the end. A section that does not apply to a given workflow gets no page — this is a shape to fill in, not a form to complete. The name and description of the research log replace a title block: there is no front matter and no status field. Each page starts with its content: no `##` heading that repeats its title.

The shape: each `##` line below is a section page's title, and what follows it is what goes on that page.

```markdown
## Objective
<The scientific question, and why this workflow can answer it.>

## Inputs & Provenance
| Entity | Name | Key properties | EntityCore ID |
|---|---|---|---|
| <circuit / morphology / e-model / recording / mesh> | <name> | <region, species, scale…> | [`<uuid>`](https://<domain>/app/entity/<uuid>) |

Why these: <rationale for the selection over alternatives>

## Parameters
| Parameter | Baseline | Used | Units | Applies to | Reference |
|---|---|---|---|---|---|

## Protocol
<Stimulus, duration, recordings, conditions, replicates/seeds, what is held constant between conditions.>

## Runs
| Condition | What it tests | Result entity ID |
|---|---|---|
| <condition> | <what it tests> | [`<uuid>`](https://<domain>/app/entity/<uuid>) |

## Results
<Numbers with units. Each saved figure: its name and one line on what it shows.>

## Interpretation
<What this means for the objective. Include negative and surprising results.>

## Caveats
<Limits on how far the result can be pushed.>

## Outputs
- Saved files: <names returned by save_file>
- Code: <names returned by save_file for the scripts in code/>

## Next Steps
<What the result suggests doing next.>
```

---

## Presenting it

The logbook is a deliverable, not a byproduct. At the end of the session, and any time the user asks what was done, give them the `url` of the research log. Nothing is copied or bridged: the user and their colleagues open it in the web app, with the saved figures in it.

---

## Guardrails

- **One research log per topic.** Resuming earlier work means continuing that topic's log, found with `list_logs`, not starting a fresh one — say so explicitly when resuming.
- **Write it during the session, not after.**
- **Never log secrets.** No tokens, no consent URLs, no auth headers — see [[obi-sandbox-auth]].
- **Record negative results.** A modification that changed nothing is a finding and belongs in the logbook.
- **Units are mandatory** on every numeric value.
- **Never invent a citation.** If a parameter has no source, record it explicitly as an assumption under Caveats.
- **Save what a colleague needs.** A figure, result or script that stays only in the sandbox is invisible to everyone but the user.
- **Never touch `manifest.json`**, and never write to a research log of another project without the user's yes.
