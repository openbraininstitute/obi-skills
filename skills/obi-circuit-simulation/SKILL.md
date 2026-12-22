---
name: obi-circuit-simulation
description: Client-agnostic technical reference for the OBI/BBP (Open Brain Institute / Blue Brain Project) circuit and simulation stack — what a SONATA circuit is, how to find/stage/download one from EntityCore (prefer staging/symlinking over downloading, especially for large entities like circuits), how to configure and run a simulation via the obi-one API, and what simulation outputs look like. Invoke whenever a task touches circuit acquisition (staging or download) or configuring/running/polling an obi-one simulation — regardless of the scientific question behind it or which client/agent surface is in use. This is platform mechanics, not scientific workflow guidance; for disease-modeling process see [[disease-modeling]].
license: Apache-2.0
---

# OBI Circuit & Simulation — Technical Reference

This skill describes the OBI/BBP platform mechanics: what a circuit is, how to get one, simulate it, and read the results (modifying and registering a circuit: see [[data-integration-api]]). It says nothing about *why* you'd change a given parameter — that's a scientific decision made elsewhere (e.g. by [[disease-modeling]] or directly by the user).

> **Client-agnostic.** The Python/HTTP snippets below work from any environment with network access to the OBI APIs and appropriate credentials — an OBI sandbox Python execution tool, a local script, another agent surface. In a **chat client**, this compute runs via the OBI MCP connector's `execute-python`/`execute-shell` tools; getting results back to the user is a separate concern, handled by [[chat-obi-sandbox-bridge]]. Throughout this doc, `{obi}` stands for whatever that connector is named when one is in use (e.g. `{obi}:execute-python`); when no such connector exists, run the same code directly.

> **Generic skills this one builds on — follow them, don't re-derive:**
> - [[obi-sandbox-auth]] — how to obtain the credentials every snippet here assumes. In particular, **a Neurodamus/CoreNeuron simulation of more than 20 neurons requires the offline-access consent flow before launch** — obi-one routes anything above that scale to cluster resources automatically. Run that check before configuring the campaign, not after. (Brian2, NEST and inait simulations never need it.)
> - [[chat-obi-sandbox-bridge]] — getting circuits, result files, and plots back to the user.
> - [[obi-logbook]] — **mandatory** whenever this skill is used in service of a scientific question. See the Logbook section below.
> - [[obi-links]] — every entity id, sandbox file, and launched campaign handed to the user goes out as a hyperlink, never as a bare UUID or path. The "Frontend links" section below is its circuit/simulation specialisation.

> **Library docs:** Use the **`context7`** MCP server (when available) for up-to-date API documentation on `entitysdk`, `obi-one`, `bluecellulab`, `bluepyopt`, etc. Call `context7:resolve-library-id("<library>")` then `context7:query-docs(...)`.

> **OpenAPI specs — consult before guessing.** For an unfamiliar endpoint, or after an unhelpful error (422, 500, wrong param names), fetch the obi-one or EntityCore spec and grep it: see [openapi-specs.md](references/openapi-specs.md).

---

## What a circuit is

A **circuit** in this stack is a [SONATA](https://sonata-extension.readthedocs.io/) (Scalable Open Network Architecture) format description of a network of biophysically detailed neuron models — node populations (cell positions, morphologies, biophysics) and edge populations (synaptic connectivity), plus simulation-ready config. See the [SONATA spec](https://sonata-extension.readthedocs.io/) for the on-disk format details, and the [SONATA paper](https://doi.org/10.1371/journal.pcbi.1007696) for design rationale (binary HDF5 for large per-node/per-edge data, human-readable CSV/JSON for shared/type-level attributes and config; populations exist so a node/edge set can be reused across multiple circuit configs without duplication — e.g. simulate region V1 alone, V2 alone, or V1+V2 together from the same underlying files).

Two disconnected "worlds" exist in this platform, and it matters which one you're in:

- **`Circuit` entities** — a full or partial network (any brain region/cell composition; pick one that fits the task at hand rather than defaulting to a familiar example). Simulated via `CircuitSimulationScanConfig`. Each node's morphology+biophysics pairing lives only inside the circuit's SONATA files (see below) — it is not a queryable entity.
- **`MEModel` (morpho-electrical model) entities** — a single cell's morphology + electrical model, tracked as its own row in EntityCore. Simulated via a separate `MEModelSimulationScanConfig`.

**These two worlds have no automatic link** in EntityCore; details in [circuit-data-model.md](references/circuit-data-model.md#circuit-and-memodel-entities).

### SONATA file layout, concretely

`circuit_config.json` is a manifest pointing to node, edge, morphology and HOC files. Simulation `inputs`/`reports` target **node sets**, never populations directly, and population names differ per circuit, so inspect the files rather than assuming. **Before reading or editing a circuit's files, read [circuit-data-model.md](references/circuit-data-model.md).**

---

## EntityCore entity map (single-cell + circuit pipeline)

`generate-grid` creates 1 `SimulationCampaign` and N `Simulation` entities, and runs nothing. Launching creates a `SimulationExecution` per simulation, then a `SimulationResult` on completion. **For entity fields, foreign keys and asset labels, read [circuit-data-model.md](references/circuit-data-model.md#entitycore-entity-map-single-cell--circuit-pipeline).**

---

## Finding and acquiring a circuit from EntityCore

> **Stage, don't download — especially for large entities.** When a `LocalAssetStore` is available (always the case in the OBI sandbox, where the entitycore S3 bucket is mounted at `/data`), **prefer `entitysdk`'s `stage_circuit` over downloading `circuit.tar.gz`.** Staging fetches the `sonata_circuit` directory with strategy `link_or_download`: it checks the local mount first and **symlinks** the already-present files instead of transferring any bytes. For a circuit this is the difference between an instant filesystem `symlink` and copying/transferring gigabytes — the cost of staging is independent of circuit size, so the larger the entity, the more decisive the win. Download `circuit.tar.gz` only as a fallback when **no** local store is mounted (e.g. a local script with network-only access). The same rule applies to every large directory-backed entity (circuits, staged simulations, SONATA-from-ME-model) — reach for the matching `stage_*` helper before any `download_*`/`requests.get(.../download)` path. See [Staging a circuit](references/getting-circuits.md#staging-a-circuit-preferred) and the "Decision rule — stage over download" note in [[data-integration-api]] ("Registering a (modified) circuit to EntityCore").

**Read [getting-circuits.md](references/getting-circuits.md) before listing, staging or downloading a circuit.** It has the tested code for filtering circuits, `stage_circuit`, and the archive fallback. Filter by `number_neurons`, not asset `size`, and copy any staged file before editing it: staged files can be symlinks into a read-only mount.

The snippets below use these variables:

```python
import os, requests

env = os.environ.get("OBI_ENVIRONMENT", "staging")
host = f"https://{'staging.' if env == 'staging' else ''}cell-a.openbraininstitute.org"   # not the bare domain: see Known Issues
headers = {
    "Authorization": f"Bearer {os.environ['OBI_ACCESS_TOKEN']}",
    "virtual-lab-id": os.environ["OBI_VLAB_ID"],
    "project-id": os.environ["OBI_PROJECT_ID"],
}
```

---

## Configuring and running a simulation (obi-one)

The obi-one API drives simulations via a config object → validate → generate-grid → estimate → launch → poll pipeline. Prefer calling these existing obi-one endpoints over reimplementing simulation logic from scratch in a sandbox — obi-one's `CircuitSimulationScanConfig` is the supported, reproducible path. For a standalone `MEModel` instead of a `Circuit`, the equivalent type is `MEModelSimulationScanConfig` (`initialize.circuit` takes an ME-model ID; `stimuli`/`recordings`/`neuronal_manipulations` follow the same dict-of-blocks shape) — its generate endpoint is `/generated/me-model-simulation-scan-config-generate-grid`.

**The platform simulates circuits with four simulators: NEURON (Neurodamus), NEST, Brian2 and inait.** Pick the scan config from the circuit's `target_simulator` field (`GET /circuit/{id}`; filterable with `target_simulator=` on `GET /circuit`). Never tell the user a circuit can't be simulated because of its simulator before checking this table; if in doubt, look for the generate endpoint in the obi-one OpenAPI spec.

| `target_simulator` | Scan config `type` | Generate endpoint (`/generated/...`) | `circuit_simulation` resolves to |
|---|---|---|---|
| `NEURON`, `CORENEURON` | `CircuitSimulationScanConfig` | `circuit-simulation-scan-config-generate-grid` | `circuit_simulation_neurodamus_machine` (≤ 20 neurons) or `..._cluster` (above) |
| `NEST` (simplified point-neuron circuits) | `NestCircuitSimulationScanConfig` | `nest-circuit-simulation-scan-config-generate-grid` | `circuit_simulation_nest_machine` |
| `Brian2` | `Brian2CircuitSimulationScanConfig` | `brian-2-circuit-simulation-scan-config-generate-grid` | `circuit_simulation_brian2_machine` |
| `LearningEngine` (inait) | `LearningEngineCircuitSimulationScanConfig` | `learning-engine-circuit-simulation-scan-config-generate-grid` | `circuit_simulation_inait_machine` |

Whatever the simulator, launch each simulation with `task_type: "circuit_simulation"` (see [Estimate and launch](#list-simulations-in-a-campaign-estimate-and-launch)); obi-one picks the machine from the generated config's `target_simulator`.

> **Limit: 300,000 neurons for NEURON/CORENEURON circuits, at any scale.** Read `number_neurons` of the circuit you will simulate before building a config. It is the whole circuit's count: a smaller `neuron_set` or `initialize.node_set`, or choosing CoreNEURON in the config, doesn't lift the limit. Above it, don't generate or launch, even if asked: give the user the limit and the circuit's size, and offer a smaller circuit or a sub-circuit ([[circuit-extraction]]). obi-one doesn't enforce this limit, so a valid config, an estimate or an accepted launch doesn't mean the run is allowed.

NEST and Brian2 simulations run on one machine whatever the circuit size, at a flat price, and never need offline consent.

> **`scale=single` circuits are synaptomes — use [[synaptome-simulation-api]], not `CircuitSimulationScanConfig`.** A synaptome is registered as a `Circuit`, but the generic config here produces a campaign that runs yet won't open in the UI. Route off `scale`: `single` → [[synaptome-simulation-api]]; all other scales → `CircuitSimulationScanConfig` below.

**Stimulus/recording targeting:** stimuli default to the soma of **every** biophysical cell. To drive or record specific cells, or non-soma points, read [targeting-and-pairs.md](references/targeting-and-pairs.md).

### Config shape

> Multi-neuron circuits only. If `Circuit.scale == "single"` (a synaptome), stop and use [[synaptome-simulation-api]] — this shape produces a campaign the UI cannot open (see the routing note above).

```python
def make_config(circuit_id, campaign_name, amplitude=0.4):
    return {
        "type": "CircuitSimulationScanConfig",
        "info": {
            "campaign_name": campaign_name,
            "campaign_description": "..."
        },
        "initialize": {
            "type": "CircuitSimulationScanConfig.Initialize",
            "circuit": {"type": "CircuitFromID", "id_str": circuit_id},
            "simulation_length": 1000.0,
            "v_init": -80.0,
            "random_seed": 1
        },
        "recordings": {"soma_voltage": {"type": "SomaVoltageRecording"}},
        "stimuli": {
            "current_step": {
                "type": "ConstantCurrentClampSomaticStimulus",
                "amplitude": amplitude,
                "duration": 600.0,
                "timestamp_offset": 200.0
                # no "delay" field — use timestamp_offset for start time (see Known Issues)
                # no neuron_set → every biophysical cell gets this current
            }
        },
        "timestamps": {},
        "synaptic_manipulations": {}
    }
```

**Always include a real stimulus** — an empty `"stimuli": {}` silently runs a simulation with no injected current, producing no spikes and no meaningful output.

#### Example: paired neuron (stimulate pre, record both)

For a `pair` circuit, or to study any connection, don't use the template as is: it makes the postsynaptic cell fire too and hides the connection. Stimulate only the pre cell at 1.5–2× its own `threshold_current`, starting at ≥ 1000 ms. **Follow the tested example in [targeting-and-pairs.md](references/targeting-and-pairs.md#example-paired-neuron-stimulate-pre-record-both).**

#### Point-neuron circuits (NEST, Brian2)

These need their own config type, `PointNeuronSetReference` neuron sets, and simulator-specific stimuli and recordings. **Before configuring one, read [point-neuron-circuits.md](references/point-neuron-circuits.md)**, which includes a full NEST config.

### Validate, then smoke-test generate

```python
base_obi = f"{host}/api/obi-one"

resp = requests.post(f"{base_obi}/config-validation/validate",
                     headers={**headers, "Content-Type": "application/json"},
                     json={"state": config})
result = resp.json()
print(f"valid={result['valid']}  errors={result['errors']}")
```

**Validate passing ≠ generate-grid will succeed.** `/config-validation/validate` only checks schema/types; it does not catch generate-grid failures (e.g. a deprecated `NeuronSetReference`, which validates but 422s at generate — see Known Issues). Always smoke-test `generate-grid` on a real circuit — e.g. by sweeping stimulus amplitude on a control circuit — before committing to a full campaign, since a generate failure here means every dependent campaign will fail too.

```python
resp = requests.post(
    f"{base_obi}/generated/circuit-simulation-scan-config-generate-grid",
    headers={**headers, "Content-Type": "application/json"}, json=config)
resp.raise_for_status()
campaign_id = resp.json()  # plain string
```

### Frontend links

Never hand over a bare UUID or sandbox path (see [[obi-links]]). Any entity: `https://{domain}/app/entity/{entity_id}`. **For campaign, activity-page and JupyterLab links, read [simulation-links.md](references/simulation-links.md).** The campaign link takes the campaign id, not the circuit id.

### List simulations in a campaign, estimate, and launch

**Do the token exchange in [[obi-sandbox-auth]] (Trigger 1) before launching — best at session start.** Without it no login token is stored for the session and every launch fails, whatever the simulator (staging, 2026-12-11: a NEST launch returned 500, then 200 right after the exchange).

The children of a simulation campaign are `Simulation` entities, not task-configs — list them by `simulation_campaign_id`. Estimate and launch each simulation id with `task_type: "circuit_simulation"`, whatever the simulator; obi-one resolves it from the simulator and, for NEURON, the circuit's neuron count (≤ 20 → `circuit_simulation_neurodamus_machine`, e.g. 10 credits for a pair or a 10-cell circuit; > 20 → the cluster variant, which needs offline consent first, see [[obi-sandbox-auth]]; NEST, Brian2 and inait → their own machine task, see the [table](#configuring-and-running-a-simulation-obi-one)). Estimating with the **campaign** id returns a 500.

**This is the only launch route for a circuit simulation campaign; it is the one the web app uses.** Do not launch through `small-scale-simulator` endpoints such as `/circuit/simulation/run-batch`: they serve the web app's interactive viewers, not campaigns, and a failure there says nothing about the config.

```python
base_ec = f"{host}/api/entitycore"

resp = requests.get(f"{base_ec}/simulation", headers=headers,
                    params={"simulation_campaign_id": campaign_id, "page_size": 50})
simulation_ids = [s["id"] for s in resp.json().get("data", [])]

for sim_id in simulation_ids:
    body = {"task_type": "circuit_simulation", "config_id": sim_id}
    est = requests.post(f"{base_obi}/declared/task/estimate", headers=headers, json=body).json()
    print(sim_id, est["cost"], est["parameters"])

# NEURON circuit above 300,000 neurons: stop, don't launch (also for an existing campaign).
# Show the user the total cost and wait for their go-ahead (and, above 20 neurons,
# their offline-access consent) before launching.
for sim_id in simulation_ids:
    body = {"task_type": "circuit_simulation", "config_id": sim_id}
    launched = requests.post(f"{base_obi}/declared/task/launch", headers=headers, json=body)
    print(launched.status_code, launched.text[:300])       # → {task_type, config_id, activity_id, job_id}
```

A launch 500 `"Failed to submit task job"` is the missing token exchange above, not a config error — see [[parameter-scan]], section "When /task/launch returns 500" (`#when-tasklaunch-returns-500`).
### Poll until done

```python
# Correct query param is used__id (not simulation_id) — confirmed from EntityCore OpenAPI spec.
# The wrong param silently returns records with sim_id=None.
resp = requests.get(f"{base_ec}/simulation-execution", headers=headers,
                    params={"used__id": sim_id, "page_size": 20})
for e in resp.json().get("data", []):   # one per launch attempt
    print(f"status={e['status']}  ended={e.get('end_time')}  generated={len(e.get('generated') or [])}")
```

Call this repeatedly (as separate calls, not in a loop with `time.sleep()` — many sandbox execution environments cap a single call at ~30s, and a `sleep(20)` will hit that) until one execution has status `done`. A simulation can have several executions: failed launch attempts leave `status: error` executions with empty `generated`. A 9-neuron, 1000ms NEURON simulation typically takes 3–10 minutes wall-clock; an 8-neuron, 1000 ms NEST simulation took 15 s to 1 min on staging, and a Brian2 one about 2 min including about 1 min queued.

---

## Simulation outputs

Results are `simulation-result` entities found through the `done` execution's `generated` field, not on the simulation. They hold SONATA HDF5 files: `spikes.h5` and `soma_voltage.h5`. **To download and read them, follow [simulation-outputs.md](references/simulation-outputs.md).**

---

## Known Issues (as of 2026-12, staging and production)

- **NEST, Brian2 and inait circuits are supported**, each with its own scan config and generate endpoint; see the [simulator table](#configuring-and-running-a-simulation-obi-one). Check the circuit's `target_simulator` before saying a simulation can't be run.
- **A launch 500 is not a bad config.** `/declared/task/launch` returning 500 "Failed to submit task job" almost always means the token exchange in [[obi-sandbox-auth]] was skipped: do it and launch again (see [Estimate and launch](#list-simulations-in-a-campaign-estimate-and-launch)). Each failed attempt leaves a `simulation-execution` with `status: error`; ignore those once a later one is `done`. Never switch to another endpoint to work around it.
- **`scale=single` circuits use the synaptome endpoint, not this one** — a `CircuitSimulationScanConfig` campaign for one runs but won't open in the UI, and `/config-validation/validate` won't catch it. See [[synaptome-simulation-api]] and the routing note above.
- **`neuron_set` must be a `BiophysicalNeuronSetReference`** (NEURON circuits; point-neuron circuits use `PointNeuronSetReference`, see [Point-neuron circuits](#point-neuron-circuits-nest-brian2)) to a block in the top-level `neuron_sets` dict (verified on prod 2026-12-08, generate-grid 200, config gets `"node_set": "<block>"`). The deprecated `NeuronSetReference` passes `/config-validation/validate` but fails `generate-grid` with 422. Never put an inline neuron set in a stimulus or recording.
- **Use the `cell-a` API host.** `https://openbraininstitute.org/api/...` 302-redirects to `www.`, and `requests` drops the `Authorization` header on that redirect → 401.
- **No `delay` field on `ConstantCurrentClampSomaticStimulus`.** Use `timestamp_offset` (ms) instead; `delay` causes a 422 `extra_forbidden` error.
- **Poll with `used__id`, not `simulation_id`.** The correct EntityCore query param on `/simulation-execution` is `used__id=<sim_id>`. The wrong name silently returns all records with `sim_id=None` rather than erroring.
- **No `register_emodel` helper.** `obi_one.db_sdk.registration.circuit` ships `register_circuit` but not an emodel equivalent — use `entitysdk` directly for that entity type.
- **Empty `stimuli: {}` is a silent no-op**, not an error — always include a real stimulus.
- **Don't `sleep()` inside a single tool/execution call** if the environment has a short per-call timeout (commonly ~30s) — poll via repeated separate calls instead.

---

## Working directory

When this runs on the OBI sandbox, all files go under the conversation's topic directory on the persistent volume, per the convention in [[obi-logbook]] — one directory per scientific topic (`v1-microcircuit`, `alzheimer-ca1`), created before any work starts, reused if it already exists:

```
/home/jovyan/<topic>/
├── logbook.md
├── circuit-original/   ← the downloaded circuit, unmodified
├── circuit-modified/   ← the modified copy (+ modifications.json sidecar)
├── results/            ← spikes.h5, soma_voltage.h5; one subdir per condition
├── plots/
└── code/
```

`logbook.md`, `results/`, `plots/`, and `code/` are fixed by [[obi-logbook]]; the circuit directories are this workflow's inputs. **Keep `circuit-original/` untouched** — modify a copy, never the download, so the baseline stays reproducible and the diff stays inspectable.

## Logbook

This skill is platform mechanics, but it is almost always used in service of a scientific question — and that session gets a logbook, per [[obi-logbook]]. Read that skill for the location, format, and content rules; the split is:

- **Everything on this page is plumbing and stays out of the logbook** — endpoints, config JSON shapes, `generate-grid`/estimate/launch calls, polling params, the Known Issues above, auth.
- **The scientific decisions made while using it go in** — see below.

Record, as the session goes:

- **Circuit selection** — name, brain region, species/strain, neuron count, cell types and populations present, and why this circuit fits the question (in particular, why this scale).
- **Modifications** — every parameter changed: quantity, baseline → new value, **units**, which population / cell type / compartment / synapse type it applies to, and the **citation or reasoning** justifying it. Log this *before* running with it.
- **Simulation protocol** — stimulus type, amplitude, timing, target cells, duration, timestep, temperature, recorded variables and locations, seeds/repetitions. State explicitly what is held identical between conditions being compared.
- **Conditions** — what is the control, what is perturbed, and what each is testing.
- **Results** — firing rates, spike counts, latencies, voltage amplitudes with units; figures and what each shows.
- **Interpretation and caveats** — what the outcome means for the question, including negative results, and the limits of the model (network size, missing afferents, short duration).
- **Provenance table** — source circuit ID, registered modified-circuit ID, campaign IDs, simulation IDs.

A technical fact only enters the logbook when it changes how a result should be read — and then it is written as a scientific caveat ("simulation run for 500 ms, so late adaptation is not captured"), never as an incident report.
