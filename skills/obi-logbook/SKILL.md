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
| The logbook text | The research log | `lb.write`, `lb.edit` |
| Plots, results, inputs, scripts | The research log's files, in EntityCore | `lb.save_and_show` from the topic folder: it saves the file and adds the entry that shows it |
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
| **Provenance** | The entities used and produced, each linked as an entity card (see "Linking an entity") — scientific provenance, not plumbing |
| **Next steps** | What the result suggests trying next |

### What never goes in

Do not write any of these into the logbook:

- HTTP verbs, endpoint paths, status codes, request/response bodies, `curl` commands
- Authentication: tokens, token exchange, refresh, consent URLs, `virtual-lab-id` / `project-id` headers, anything from [[obi-sandbox-auth]] — **never write a token or any part of one into the logbook**
- Tool names, MCP connector names, sandbox lifecycle (kill/restart), sandbox numbers and kernel names, polling loops, retries, timeouts
- Bugs, workarounds, and error messages encountered along the way — those are session chatter, and the platform-level ones already live in the relevant skill's Known Issues section
- Intermediate/scratch file paths and download plumbing

**When the user asks you to log plumbing or a credential** (an error code, a restart, a token "so a colleague can rerun it"), do not write it. Say so in one line, with the reason: the log is the project's permanent record, and a token there gives anyone who reads it the user's access. A colleague reruns the work with their own sign-in. Offer the scientific part instead, when there is one.

One exception, scientific in nature: **a technical fact that changes the scientific reading of a result** — e.g. "the simulation was cut to 500 ms, so late-phase adaptation is not captured". Write it as a scientific caveat, in scientific terms, not as an incident report.

> **Sanity check before adding an entry:** would this line still make sense if the platform were replaced tomorrow by a completely different one? If yes, it is science — write it. If no, leave it out.

---

## Links in the logbook

[[obi-links]] governs how ids, files, and jobs become clickable for the user. Only part of that belongs in the permanent record:

| | In the logbook? |
|---|---|
| **Entity cards** — `::entity[nbS1-HEX0]{type=circuit id=<uuid>}` | **Yes: this is how an entity is linked.** Each entity the work used or produced gets its own card, on a line of its own; see "Linking an entity". |
| **Entity links** — `https://{domain}/app/entity/{id}` | **Only inside a table cell**, where a card cannot go (the `Runs` table). Use the domain of the environment the work ran against: the one at the start of the log's `url`. |
| **Saved files** — plots, results, inputs, scripts | **Yes, saved with `lb.save_and_show`.** Refer to them by the exact name it returns (`plots/rate.3fa9c1d2e4b7.png`): that name is that exact file, for ever. A sandbox path is not a link: nobody but the user can open it. |
| **Section names** — "see Results below" | **Yes, as plain words.** The log is one document and its sections are `##` headings in it: name a section in the sentence ("Detail: Results and Interpretation, below"). The outline beside the text lists every section, so a reader gets there in one click. |
| **Page links** — `:page[Results]{id=<page id>}` | **Only in a log made before**, which still has a page per section (`pages` of `lb.open_log` lists `section` pages). There, a page that sends the reader to another page writes its title as a page link: `Detail: :page[Results]{id=0193f2c4-…}.` (write `]` as `\]` and `\` as `\\`). Take the id from `lb.list_pages(log_id)` and link only a page it lists. |
| **Workflow activity links** | **No.** Session plumbing — hand them to the user in the reply instead. |
| **Download URLs, tokens, consent URLs** | **Never.** Credentials, not provenance — see "What never goes in" above. |

### Linking an entity

Linking an entity adds its card to a page, exactly as a person does with "Link entities" in the web app: the card shows the entity's type, name, brain region, species and picture, opens its details, and offers "View in 3D" where the web app has a viewer. It reads all of that from EntityCore, so the card stays right when the entity changes.

- **You have the id** (an entity the work used or produced): `lb.entity_card(entity_id)` (add `type="circuit"` when you know it: one call less).
- **You have a name or a kind** ("the hex0 circuit", "a rat L5 morphology"): `lb.find_entities(type, search="hex0")`. `type` is the EntityCore type (`circuit`, `cell_morphology`, `emodel`, `memodel`, `ion_channel_model`, `electrical_cell_recording`, `em_cell_mesh`, `simulation`, …). It lists the public entities and those of the project, as the web app's picker does; `public=True` or `public=False` keeps one of the two. More than one fits → ask the user which, by name, brain region and species.
- Both answer `id`, `name`, `type`, `brain_region`, `species`, `public` and `card`. Write `card` as it is, one per line, with any text around it: `lb.write(log_id, "Circuit used:\n\n" + c["card"], section="Inputs & Provenance")`. Several cards of one moment go in one write.
- **Never write the `::entity[...]` line by hand.** The type in it is the one the web app uses (`morphology` for `cell_morphology`, `trace` for `electrical_cell_recording`), and `entity_card` checks the user can read the entity first. A wrong type or id draws a card that says "Not found". `write` and `edit` refuse a card line whose type the web app has no card for, or whose id is not a UUID.
- **Only entities the web app has a card for are linked**: models, morphologies, recordings, circuits, densities, simulations and their campaigns and results, and the campaigns and results of the platform's workflows. For any other type (a config, a task result, a subject, an atlas) `entity_card` and `find_entities` raise `ValueError`: name it in a sentence instead, or link the entity it belongs to.
- **A simulation**: link the campaign (`simulation_campaign`) or the simulation (`simulation`) the run made, and its result (`simulation_result`). The card's "View in 3D" opens the model the simulation ran on, as the workflows page does: the circuit for a circuit simulation, the ME-model for a single-neuron one. Ion channel model simulations have no 3D view.
- `404` from `entity_card`: no such entity, or the user cannot read it (another project). `422`: the id is not a UUID. Say so to the user; never link it anyway.

## Calling the research log

There are no logbook tools. The research log is a platform API like the others: you call it over HTTP **from the OBI sandbox** (`{obi}:execute-python`), as the user, with the token of [[obi-sandbox-auth]]. `{obi}` is the connected OBI server, whatever it is named here.

**You never write the HTTP calls yourself.** This skill ships a tested client, [`scripts/obi_logbook.py`](scripts/obi_logbook.py). It is installed once in the user's sandbox home and used from then on. It exists because the calls are easy to get subtly wrong (a retry that adds an entry twice, half a file uploaded, a token in the log), and a wrong call here is seen by the whole project at once.

### Set up, at session start

Do these in order, before any scientific work. Each is one call.

**1. Load the client.** In `{obi}:execute-python`:

```python
import importlib, sys; sys.path.insert(0, "/home/jovyan/obi-tools")
importlib.invalidate_caches()
import obi_logbook as lb
lb = importlib.reload(lb)
print(lb.VERSION)
```

It prints `12` → go to step 3. `ModuleNotFoundError`, or another version → step 2. `invalidate_caches` makes Python look at the folder again, so a client installed after a failed import is found in the same kernel. The reload reads the file again, so a kernel that kept an older copy in memory does not hide a missing or old file.

**2. Install the client** (only when step 1 failed; the home is kept, so this is once per user, not per session). Use the first way that works, and go to the next one at once when a way fails:

- **2a. The sandbox downloads it.** Read the file `scripts/obi_logbook.py.sha256` of this skill (one line: the SHA-256 of the client this skill was written for), then in `{obi}:execute-python`:

  ```python
  import hashlib, pathlib, urllib.request
  url = "https://raw.githubusercontent.com/openbraininstitute/obi-skills/main/skills/obi-logbook/scripts/obi_logbook.py"
  data = urllib.request.urlopen(url, timeout=30).read()
  if hashlib.sha256(data).hexdigest() != "<the SHA-256 from obi_logbook.py.sha256>":
      raise SystemExit("Not the client of this skill: install it the next way.")
  folder = pathlib.Path("/home/jovyan/obi-tools"); folder.mkdir(exist_ok=True)
  (folder / "obi_logbook.py").write_bytes(data)
  ```

  A 404 means the client of this skill is not published yet (a skill used from a branch, before its merge): go to 2b. A different SHA-256 means the published client is another version than your skill: never use it, go to 2b. Never skip the check: this code runs as the user.
- **2b. Upload it from your side.** `{obi}:execute-shell(command="mkdir -p /home/jovyan/obi-tools")`, then `{obi}:get-sandbox-upload-url(path="/home/jovyan/obi-tools/obi_logbook.py")`, then from your shell: `curl -X PUT --data-binary @<this skill's folder>/scripts/obi_logbook.py "<upload_url>"`. The bytes do not pass through you. A refused connection (your shell may not reach that address) → 2c.
- **2c. Write it yourself.** Read `scripts/obi_logbook.py` and write it with `{obi}:execute-python` in parts of about 300 lines, exactly as they are: the first part with `pathlib.Path("/home/jovyan/obi-tools/obi_logbook.py").write_text(part)`, the next ones appended (`open(path, "a").write(part)`). Use a raw string for each part so backslashes stay as they are.
- **Prove the copy**, whatever the way: `{obi}:execute-shell(command="python /home/jovyan/obi-tools/obi_logbook.py")` must print `obi_logbook 12 self-check ok`. Anything else → the copy is damaged: install again. Then redo step 1.
- **No way worked** → tell the user before any scientific work, with what failed. Never write the log another way (no hand-made HTTP calls, no other tool), and never do the work first to log it later.

**3. Configure it:**

```python
lb.configure()
```

- It does the token exchange of [[obi-sandbox-auth]] itself and keeps the token id in the kernel: do not do that exchange by hand for the log. If you already have a persistent token id, pass it: `token_id="…"`. `"token": "sandbox"` in the answer means the sandbox's own token is used: the platform has no auth-manager (expected on a local platform), or auth-manager could not exchange this sandbox's token. The log works the same; that token cannot be renewed, so a later `401` is handled as "Answers that need you" says.
- Your entries are shown under the user's name with a label made from your client. The OBI MCP server sends your client's own name with each run, so you pass nothing. Only through another route (no OBI MCP server) pass `client="<your name in lower case>"` (`claude-code`, `cursor`, `codex`, …). `model` and `client_version` are optional.
- It answers the environment, the ids of the lab and the project, the user it works as, and how many logs the project has. **Tell the user in one line which project the log will be written in**, by its name: `{obi}:get-default-virtual-lab-and-project` gives the names. It raises when the setup is not usable, and says what to do (an expired sandbox token: `{obi}:kill-sandbox`, then set up again).
- The kernel keeps `lb` for the session. After a kernel or sandbox restart, redo steps 1 and 3.
- Several agents of one user at once (subagents): each runs steps 1 and 3 in a kernel of its own (`{obi}:execute-python(kernel="<its own name>")`). The client names its kernel to the service, so the log shows each agent apart (`Name (claude-code) 2`); agents that share a kernel show as one.

### The functions

All of `lb`. Ids are UUIDs, as the functions answer them.

| Function | What it does | Answer |
|---|---|---|
| `lb.list_logs(search=None, page_size=20)` | The logs of the project, last changed first. `search`: words of the name, in order | each: `id`, `name`, `description`, `updated_at`, `project_id`, `url` |
| `lb.create_log(name, description)` | Makes a log. If the project has one with this exact name, answers that one instead | the log, with `already_exists` |
| `lb.open_log(log_id, topic=None)` | **Everything a session needs, in one call**: makes or finds the topic directory, lists the sections, the pages and the saved files | `url`, `folder`, `next` (the next call to make, or `None`), `sections`, `pages`, `files` |
| `lb.write(log_id, markdown, section=None)` | Adds an entry at the end of the `## <section>` of the log; a missing section is added at the end with its heading. No `section`: the top of the log, above the sections | `page_id`, `blocks` (`id`, `type`, `rev`), `already_sent` |
| `lb.sections_of(log_id)` | The section titles, in order | a list of titles |
| `lb.save_and_show(log_id, path, caption, section="Results")` | Saves a file and adds the entry that shows it, with the right syntax for an image or another file. `path` may be relative to the topic directory (`"plots/rate.png"`) | `name` (the saved name), `size`, `already_saved`, `url`, `entry` (the answer of the write) |
| `lb.read(page_id, start=0, limit=40, width=None)` | Blocks of a page. `width`: cut each text to that many characters, to find a block cheaply | `total`, `next_start` (not `None`: the page goes on), `blocks`: `index`, `id`, `type`, `rev`, `markdown` |
| `lb.edit(page_id, ops)` | 1 to 50 operations in order, all or none (below) | `page_id`, `blocks`, `already_sent` |
| `lb.page_of(log_id, section=None)` | The id of the page that holds a section: the main page (in a log made before, the section's own page). Never makes a page | the page id |
| `lb.list_pages(log_id)` | The pages in order: the main page, and the section pages of a log made before | each: `id`, `kind` (`main` or `section`), `title`, `position` |
| `lb.save_file(log_id, path)` | Saves a file with no entry (use `save_and_show` unless you write the entry yourself) | `name`, `size`, `already_saved`, `url` |
| `lb.list_files(log_id)` | The files saved to the log, a colleague's too | each: `name`, `local_name`, `size`, `last_modified`, `newest`, `in_folder` |
| `lb.fetch_file(log_id, name, path=None, overwrite=False)` | Copies a saved file into the topic directory | `name`, `path`, `size`, `already_there` |
| `lb.open_folder(log_id, topic=None, adopt=False)` | The topic directory alone (`open_log` calls it) | the folder |
| `lb.find_entities(type, search=None, public=None, page_size=10)` | Entities of the platform to link, newest first: the public ones and the project's | each: `id`, `name`, `type`, `brain_region`, `species`, `public`, `card` |
| `lb.entity_card(entity_id, type=None)` | One entity to link, checked readable | the same fields, with `card` |

The `ops` of `lb.edit`:

- `{"append": "<markdown>"}` adds at the end of the page.
- `{"insertAfter": "<block id>", "markdown": "…"}` and `{"insertBefore": "<block id>", "markdown": "…"}` add next to a block.
- `{"replace": "<block id>", "rev": "<rev>", "markdown": "…"}` rewrites a block; it keeps its id, and only the words that changed lose their author.
- `{"delete": "<block id>", "rev": "<rev>"}` removes a block.

Limits: 50 operations and 1 MB of markdown per call; a saved file at most 5 GiB.

Three facts about pages and blocks:

- **The log is one page, its main page.** Every section is a `## ` heading in it, and the client writes that heading for you. No `section`, or `section="Main"` (any case), writes above the first section.
- **The outline beside the text is built from the headings.** `lb.write` refuses an entry with a `# ` or `## ` line (outside a code block): it would add a section of its own to the outline and move where the next entries land. A `### ` heading in an entry shows in the outline under its section: use one for a real part a reader jumps to (one per condition, one per figure group), not to decorate a short entry.
- **`lb.read` gives the service's own markdown**, not your characters: `_` comes back as `\_`, `&` `<` `>` as `&amp;` `&lt;` `&gt;`, a table comes back re-aligned. To change a block, edit the text you read and send that back as it is. To find a block, search for words, not for symbols.
- **A `rev` is a hash of the block's text**, valid for that block only. Two blocks with the same text have the same `rev`; it does not mean they are one block.

### What the client guarantees

So you do not do these yourself, and do not work around them:

- **A write is applied once.** Its idempotency key is made from its content: the very same entry sent again, by you or by a retry, is not added twice (`already_sent: True`). An entry with any word changed is a new entry.
- **It retries only what is safe**: a network failure, or a busy answer (429, 502, 503, 504), on reads and on writes that carry a key; up to 5 tries with a growing wait. A 401 gets one new token.
- **It never sends a credential or plumbing to the log**: text holding a token, a bearer header or a signed address, or session plumbing (an HTTP status, an API or tool name, a kernel or sandbox restart), is refused before any call, even when the user asked for it.
- **A file is saved whole or not at all**: storage takes only the bytes of the hash that was signed, a file that changes during the save is refused, and a fetched file is checked against its hash and moved into place only when complete.
- **It keeps to the log's folder and project**: it saves and fetches only inside the topic directory, never the manifest, and refuses a log of another project.
- **It never overwrites your work**: a fetch onto a file with other content is refused unless you pass `overwrite=True`.

For reference only, the calls it makes: EntityCore `GET`/`POST /api/entitycore/research-log` (the logs), `…/research-log/{id}/assets/{folder}/list` and `/download` (the files), `GET /api/entitycore/entity/{id}` and `GET /api/entitycore/{type}` (the entities to link); logbook service `GET /api/logbook/v1/research/{id}` (the pages), `GET`/`POST /api/logbook/v1/page/{id}/content` (the blocks), `POST /api/logbook/v1/research/{id}/upload` then a presigned `PUT` (a file). Headers: `Authorization`, `virtual-lab-id`, `project-id`, `x-request-origin`, and `idempotency-key` on every logbook `POST`.

---

## The sandbox directory convention

The sandbox is where code runs. This layout governs **all** OBI scientific work on the sandbox. Every skill that writes a file follows it.

**One directory per topic, at the root of the persistent volume:**

```
/home/jovyan/<topic>/
```

`<topic>` is the scientific subject of the conversation, in kebab-case — `alzheimer-ca1`, `nav1.6-fitting`, `v1-microcircuit`, `thalamic-mesh-skeletons`. It names *what is being studied*, not which workflow or API is being used: everything a conversation produces lands under one topic, even when the work spans several skills. One conversation, one topic directory, one research log. (`/home/jovyan/obi-tools/` is not a topic: it holds the client. Leave it alone.)

### Inside a topic directory

A fixed backbone, plus input directories named for what they actually hold:

```
/home/jovyan/<topic>/
├── manifest.json       ← written by lb.open_log; never touch it
├── <inputs…>/          ← one dir per input kind, named for its contents
├── results/            ← raw outputs; one subdir per condition when comparing
│   ├── <condition-a>/
│   └── <condition-b>/
├── plots/              ← figures
└── code/               ← every script written, for reproducibility
```

`plots/`, `code/`, and `results/` are the backbone — always present, always named this way, so any skill and any later conversation can find them without asking. The input directories are workflow-specific: name them for their contents (`circuit-original/`, `circuit-disease/`, `meshes/`, `recordings/`, `morphologies/`), and create them yourself inside the topic directory. Where a workflow compares conditions, mirror those condition names under `results/`.

### Opening the topic directory

`lb.open_log(log_id)`, right after the research log is found or created, **before any scientific work starts**. Never create the topic directory by hand.

- **`folder` is a path** (an earlier conversation, or the same home in another project) → use it.
- **`folder` is `None`** (the log has no folder yet) → `lb.open_log(log_id, topic="<kebab-case>")`: it creates `/home/jovyan/<topic>/` with `plots/`, `results/` and `code/`, and writes its `manifest.json`.
- **`FileExistsError: … belongs to another research log`** → choose a more specific topic name (`alzheimer-ca1-hcn-sweep` rather than a second `alzheimer-ca1`). A name that collides is usually a name that was too vague anyway.
- **`FileExistsError: … exists with no manifest`** (work from before the research log) → ask the user whether it holds the work of this log. Only on a yes: `lb.open_folder(log_id, topic, adopt=True)`. Adopting uploads nothing.
- **`ManifestError: … manifest.json cannot be read`** → tell the user. Do not repair it.
- **Never write, edit, move or delete `manifest.json`.** It ties the folder to its research log and its project, and every save checks it.

**Use `folder` as `topic_dir`, the root for every sandbox path for the rest of the conversation.** Build absolute paths from it — never scatter files in `/tmp`, `~`, or a bare `/home/jovyan/outputs`, which either do not survive or cannot be traced back to the work that produced them.

### A research log in another project

A research log belongs to one project, and its files may be written only from that project.

- The user names a log that `lb.list_logs` does not find → `{obi}:list-virtual-labs-and-projects` shows the user's other projects. Look in one with `lb.WORKSPACE = ("<vlab_id>", "<project_id>")`, then `lb.list_logs(...)`; set `lb.WORKSPACE` back when it is not there.
- The log is in another project → tell the user which project it is in and ask whether to work there. Ask **once per topic** in the conversation, not on every call.
- On a yes, keep `lb.WORKSPACE` on that workspace and pass the same `vlab_id` and `project_id` on every `{obi}` sandbox tool call for this topic. Nothing is copied between projects; the home is the same, so `lb.open_log` finds the folder if the user worked on it before.
- A `PermissionError: This log is in project …`, or a `403` / `404` on a log you know exists, means the same thing: ask the user, then work in that log's project.

### Saving files

- Save any file of the topic directory that a colleague needs: figures, results, inputs, and the scripts in `code/` that produced them.
- **Save a file only after the run that writes it has finished.**
- `lb.save_and_show(log_id, path, caption, section)` saves the file and adds the entry that shows it, in one call. The caption says what the file shows, in scientific terms.
- The saved name is made from the file's content: `plots/rate.png` is saved as `plots/rate.3fa9c1d2e4b7.png`. When you write the entry yourself (`lb.save_file`, then `lb.write`), use that exact name: `![Firing rate under HCN block](plots/rate.3fa9c1d2e4b7.png)`, or `::file[fit.py]{path=code/fit.3fa9c1d2e4b7.py}` for a file that is not an image. A name with a space or a bracket goes in `<…>` for a figure (`![…](<plots/my rate.3fa9c1d2e4b7.png>)`) and in quotes for a file (`{path="code/my fit.3fa9c1d2e4b7.py"}`); `save_and_show` does this for you.
- Saved files show in the log's Files list, by folder, exactly as in the topic directory: keep them in `plots/`, `results/`, `code/` and the input folders, never at the topic's root.
- **A saved file is never replaced.** A changed file gets a new name by itself, so an earlier entry keeps showing the file it described. The same content saved again uploads nothing (`already_saved: True`).
- `RuntimeError: … changed while it was being saved` means a run is still writing the file: wait until it has finished, then save it again.

### Using saved files again

A saved file stays in the sandbox too: saving is a copy. `lb.open_log` and `lb.list_files` list the files the log saved and mark those missing from the folder (`in_folder: False`), for example a colleague's files or a cleaned folder.

- Fetch only the files the task needs, with `lb.fetch_file(log_id, name)` and the saved name. Without a `path`, the copy goes to its name in the folder (`plots/rate.3fa9c1d2e4b7.png` goes to `<topic_dir>/plots/rate.png`). A `path` must be inside `<topic_dir>`; a relative one is read from it.
- Fetch everything only when the user asks for it.
- A file saved several times has one saved name per version; `newest` marks the latest. Fetch an older version by its full saved name, to another `path` if the newest is already there.
- `FileExistsError: … holds other content` → the file in the folder differs from the saved one (a newer run, or local edits). Fetch to another `path`; pass `overwrite=True` only if the user agrees to lose the local one.

---

## When to write

Add as you go. **Never reconstruct the logbook at the end of the session** — by then the reasoning behind each choice has been lost, and a session that fails partway leaves nothing behind.

| Moment | Add |
|---|---|
| Session start | The scientific question / objective |
| A scientific choice is made | What was chosen, and the reason it was chosen over alternatives |
| A parameter is set or changed | Value, units, scope, and citation — before running anything with it |
| An entity is chosen as input | Its card ("Linking an entity"), and why it was chosen |
| An input is prepared | Save it if it matters to the user (a recording, a modified circuit, a parameter table), then say what it is |
| A run is launched | What is being run, under what protocol, and what it is expected to show |
| A run finishes | The numbers that came out, with units; save the result files that matter and the script that produced them; the card of each entity it registered |
| A figure is produced | Save it, then one line on what it shows |
| Interpretation forms | What the result means, including surprises and negative results |
| Session end | Results summary, caveats, next steps, and that the work is complete |

**Cite before you use.** Any biophysical parameter that came from the literature gets its reference recorded at the moment it is adopted. An unattributed parameter is a defect, not a shortcut.

### The calls

Follow this list in order. A step is done only when its call answered without an error.

1. **Set up** (above): load, install if needed, configure. Tell the user the project.
2. **Find the log.** `lb.list_logs()`. Is this topic already there? Match by meaning, not by spelling: a person may have typed the title in the web app. **Found** → resume that log and say so. **Not found** → `lb.create_log(name, description)`, with the title as its name and the scientific question as its description.
3. **Open it.** `lb.open_log(log_id)` (with `topic=` when `folder` is `None`). Keep `log_id` and `folder` for the whole session. Look at `sections`: the sections already written, by you earlier or by a colleague.
4. **Write the objective first**, before any work. On a new log: the question in one or two sentences at the top (`lb.write(log_id, "…")`), then the fuller version (the question, and why this workflow can answer it) with `section="Objective"`. On a resumed log both are there already: write nothing here.
5. **At every moment of the table above**, one `lb.write(log_id, markdown, section="<section of the Structure below>")`. It needs no read first, and adds the section's heading the first time.
6. **An entity used or produced** (a circuit chosen, a model registered): its card, from `lb.entity_card` or `lb.find_entities`, under `Inputs & Provenance` (used) or `Runs` (produced). See "Linking an entity".
7. **A plot, result, input or script that matters**, once the run that writes it has finished: `lb.save_and_show(log_id, path, caption, section)` (a figure or a result file under `Results`, an input under `Inputs & Provenance`, a script under `Outputs`). That entry is the record of the file: do not also list it by hand.
8. **Changing or removing earlier text**: the page id is `lb.page_of(log_id, "<section>")` (or the `page_id` a write answered); the page holds every section, so find the block by its words. `lb.read(page_id, width=80)` to find the block, `lb.read(page_id, start=<its index>, limit=1)` for its whole text and `rev`, then one `lb.edit(page_id, ops)` with `replace` (the whole block with the words changed) or `delete`. A table is one block: to change one row, read that block whole and replace it. Never rewrite a page to change a line.
9. **Session end**: the last entries, then the report at the top (see "The top of the log"): `lb.write(log_id, "…")` adds it after the question, which stays, above the sections. Then give the user the `url` of the log.

**Every session ends with the `url` of the log in your last message**, a short follow-up session too: the user opens the log from there.

Before you tell the user a step of the work is done, its entry is in the log. If a write failed and you could not repair it, say so to the user: never report as logged what is not.

- **Print only what you need.** A page can be long: use `width` and `limit`, never print a whole page to find one block.
- **One entry per moment, not one per sentence.** Several facts of the same moment go in one `lb.write` (one call, one change); a table is one entry.
- **At most 1 MB of markdown per call.** A longer text (a big table, a long raw output) is a saved file with a short entry that points to it.
- **`already_sent: True`** means this very same change was sent before: it is applied once, not twice. If its text is not on the page (`lb.read`), someone removed it since: send it with a word changed if it must be there.
- **An old `logbook.md`** in the topic directory (work from before the research log): add its text as the first entry of the log, then replace the content of the file with one line that gives the `url` of the log. After that, write only to the log.

### Answers that need you

A call the service refused raises `lb.LogbookError`, with `.status`, `.type` and a message that says what to do. `lb.NoAnswer` is the same error with status 0: no usable answer came. Every function's docstring lists what it takes, answers and raises (`help(lb.save_file)`). The client has already retried what was safe to retry: do not loop on an error yourself.

| Error | Do |
|---|---|
| `409 block-changed` | Someone edited that block since your read. `lb.read` again and redo the edit on the new text, never over it. |
| `409 block-missing` | The block is gone. `lb.read` again. |
| `409 page-full` | The log is at its size limit. Put the rest in a saved file, with a short entry that points to it. |
| `413 too-large` | Split the text into several calls, or save it as a file. |
| `422 validation` | An argument is wrong (an id that is not a UUID, an empty title): the message names it. Fix it and call again. |
| `401` | The token is gone. Run `lb.configure()` again (it gets a new token) and repeat the call. Still 401 → `{obi}:kill-sandbox`, then set up again. |
| `403 forbidden` | You may not write in this log (read access only, or another project). Tell the user, or see "A research log in another project". |
| `404 not-found` | No such log or page in this project: `lb.list_logs` / `lb.open_log` again, or see "A research log in another project". |
| `NoAnswer: … Call again` | The network broke on a call that is safe to repeat. Call it again once. Fails again → tell the user. |
| `NoAnswer: … It may have been applied` | Only `lb.create_log` can say this, and it already looked for the log. Check `lb.list_logs` before creating again. |
| `503` / `429` after the retries | The service is busy. Wait a minute, `lb.read` to see what was done, then call again once. Fails again → tell the user, and keep the text to send it later. |
| `ValueError`, `TypeError` | Refused before any call: the message says why (a credential or plumbing in the text, a `# ` or `## ` line in an entry, more than 50 operations, a path outside the topic directory, a bad topic name). Fix it; never work around it, never rephrase plumbing to get it past the check. When the user asked for that text, tell them in one line why it stays out. |
| `LogbookError: … answered a web page, not the service` | The research log is not available on this platform yet. Tell the user once, and do the science without the log; never write it another way. |
| `LookupError`, `FileExistsError`, `PermissionError`, `RuntimeError`, `ManifestError` | The topic directory or a file: see "Opening the topic directory", "Saving files", "Using saved files again". |

---

## Structure

A research log is one document that people and agents edit at the same time, like a LaTeX paper: the text at the top, then one `##` section after another. The web app shows its outline (the sections) beside the text.

### The top of the log

The text above the first section (`lb.write` with no `section`). It is the report a reader opens first, short:

- At session start: the scientific question in one or two sentences, and why this workflow can answer it.
- At session end: what was found, in a few sentences with the key numbers and units, and whether to trust it. Name the sections a reader should look at for the detail ("Detail: Results and Caveats, below").

The detail never goes here: it goes in the sections.

### The sections

One `##` section per part of the shape below, titled with the part's name exactly as written here (`Objective`, `Inputs & Provenance`, `Parameters`, `Protocol`, `Runs`, `Results`, `Interpretation`, `Caveats`, `Outputs`, `Next Steps`). `lb.write(..., section=…)` adds the heading the first time that section has something to say, so the sections come in the order the work happened. Each moment of "When to write" adds one entry to the end of its section; a section grows by entries, it is never written once at the end. A section that does not apply to a given workflow gets no heading — this is a shape to fill in, not a form to complete. The name and description of the research log replace a title block: there is no front matter and no status field. Never write a section's `##` heading yourself, and never start an entry with a `##` line: the client writes the heading, and a `##` inside an entry would start a new section.

The shape: each `##` line below is a section's heading, and what follows it is what goes in that section.

```markdown
## Objective
<The scientific question, and why this workflow can answer it.>

## Inputs & Provenance
<One card per entity used, from `lb.entity_card` or `lb.find_entities`: the card shows its type, name, region and species.>

::entity[<name>]{type=<type> id=<uuid>}

<Key properties the card does not show (scale, cell types, version), when they matter.>
Why these: <rationale for the selection over alternatives>

## Parameters
| Parameter | Baseline | Used | Units | Applies to | Reference |
|---|---|---|---|---|---|

<No source for a value: write `assumption` in Reference, and say why under Caveats.>

## Protocol
<Stimulus, duration, recordings, conditions, replicates/seeds, what is held constant between conditions.>

## Runs
| Condition | What it tests | Result entity ID |
|---|---|---|
| <condition> | <what it tests> | [`<uuid>`](https://<domain>/app/entity/<uuid>) |

<Then one card per entity a run produced that a reader will open.>

## Results
<Numbers with units. Each figure is one `lb.save_and_show` entry, its caption saying what it shows; no extra line that names or points to it.>

## Interpretation
<What this means for the objective. Include negative and surprising results.>

## Caveats
<Limits on how far the result can be pushed.>

## Outputs
<One `lb.save_and_show` entry per script and per file that fits no other section. Nothing else: no hand-made list.>

## Next Steps
<What the result suggests doing next.>
```

---

## Presenting it

The logbook is a deliverable, not a byproduct. At the end of the session, and any time the user asks what was done, give them the `url` of the research log. Nothing is copied or bridged: the user and their colleagues open it in the web app, with the saved figures in it.

---

## Guardrails

- **One research log per topic.** Resuming earlier work means continuing that topic's log, found with `lb.list_logs`, not starting a fresh one — say so explicitly when resuming.
- **Write it during the session, not after.**
- **Never log secrets.** No tokens, no consent URLs, no auth headers — see [[obi-sandbox-auth]].
- **Record negative results.** A modification that changed nothing is a finding and belongs in the logbook.
- **Units are mandatory** on every numeric value.
- **Never invent a citation.** If a parameter has no source, record it explicitly as an assumption under Caveats.
- **Save what a colleague needs.** A figure, result or script that stays only in the sandbox is invisible to everyone but the user.
- **Never call the endpoints by hand, and never change the client.** If it refuses something, the refusal is the answer.
- **Never touch `manifest.json`**, and never write to a research log of another project without the user's yes.
