---
name: parameter-scan
description: Generic skill — the shared parameter-scan model behind every obi-one scan-config workflow (simulations, circuit extraction, synaptome/e-model/synapse building, EM mapping, and more). Explains how a ScanConfig with list-valued parameters becomes a multi-dimensional grid of single configs, the campaign-vs-child-config distinction, and the generate → count → estimate → launch → poll REST flow. Read it once per session; every obi-one workflow skill defers to this one for scan mechanics rather than re-deriving them. Use whenever a task sweeps a parameter, runs a campaign, or mentions grid/scan coordinates.
license: Apache-2.0
---

# Parameter Scans in obi-one

> **Generic skills this one builds on — follow them, don't re-derive:**
> - [[obi-sandbox-auth]] — credentials, and the offline-access consent flow before launching long-running or >20-neuron jobs.
> - [[obi-links]] — link every campaign, config, and generated entity handed to the user.
> - [[obi-logbook]] — record the scientific design of the scan (what was varied and why), not the grid mechanics.
>
> **Workflow skills that defer to this one:** [[obi-circuit-simulation]], [[single-cell-simulation-api]], [[ion-channel-api]], [[skeletonization-api]], [[circuit-extraction]], [[build-synaptome]], [[synapse-parameterization]], [[em-synapse-mapping]], [[emodel-building]], [[connectivity-matrix-extraction]], [[ephys-efeature-extraction]].

## The core idea

obi-one is built on a small set of abstractions shared by *every* workflow:

- **Block** — a group of parameters (an `Initialize` block, a stimulus, a neuron set, a recording…).
- **ScanConfig** — a whole workflow configuration, composed of Blocks.
- **SingleConfig** — one concrete point: every parameter has a single value.
- **Scan** — the crucial rule: **any Block parameter given as a *list* becomes a dimension of a multi-dimensional grid.** The scan is the Cartesian product of all list-valued parameters; each combination is one `SingleConfig` ("coordinate").

So a simulation with `duration = [100, 200, 300]` and `input_current = [0.1, 0.2]` produces a **3 × 2 = 6** coordinate grid — six single configs generated from one scan config. This is how OBI runs parameter sweeps uniformly across simulations, extractions, e-model optimization seeds, and so on.

> **Scalar vs list is the whole trick.** A scalar is a fixed value; a list is an axis to sweep. Some fields deliberately avoid list semantics (e.g. EM synapse mapping wraps its neuron set in a *named tuple* so a set of neurons is not mistaken for a scan axis — a *list of* named tuples sweeps over different sets). When in doubt, check the workflow skill.

## Two execution styles

Not every task runs the same way. There are two families:

1. **Launch-system-backed tasks** (circuit simulation, circuit extraction, synaptome build, synapse parameterization, EM synapse mapping, e-feature extraction, e-model optimization, skeletonization, …). These generate persistent **task-config** entities in EntityCore and are launched as jobs. This skill's REST flow applies.
2. **Local-only tasks** (connectivity matrix extraction, electrophysiology metrics, morphology metrics/containerization, folder compression, …). These have **no `/task/launch` path**; you run them through the `obi_one` Python library in the sandbox. The *scan model* (lists → grid) is identical, but you drive it in-process, not via the campaign REST flow below.

Each workflow skill states which family it belongs to.

## Authentication (all requests)

- `Authorization: Bearer <keycloak_token>` — Keycloak (realm: SBO)
- `virtual-lab-id: <uuid>` / `project-id: <uuid>` — HTTP headers from `$OBI_VLAB_ID` / `$OBI_PROJECT_ID`

Read from the environment, never from memory. See [[virtual-lab-manager-api]].

Base URLs: `https://staging.cell-a.openbraininstitute.org` / `https://cell-a.openbraininstitute.org`.

## The scan REST flow (launch-system-backed tasks)

### 0. (Optional) Preview the grid size before generating

**Endpoint:** `POST /api/obi-one/declared/scan_config/grid-scan-coordinate-count`

Body: the full ScanConfig form. Returns the integer number of coordinates the sweep would produce. Use it to catch an accidental combinatorial explosion (e.g. three lists of ten → 1000 jobs) *before* creating anything.

### 1. Generate the campaign

**Endpoint:** `POST /api/obi-one/generated/<scan-config-kebab>-generate-grid`

The endpoint name is derived from the ScanConfig class name (CamelCase → kebab-case). Each workflow skill gives its exact path, e.g.:

| Workflow | Generate endpoint |
|----------|-------------------|
| Circuit simulation | `/generated/circuit-simulation-scan-config-generate-grid` |
| Single-neuron (ME-model) simulation | `/generated/me-model-simulation-scan-config-generate-grid` |
| Synaptome simulation | `/generated/me-model-with-synapses-circuit-simulation-scan-config-generate-grid` |
| Ion channel model simulation | `/generated/ion-channel-model-simulation-scan-config-generate-grid` |
| Circuit extraction | `/generated/circuit-extraction-scan-config-generate-grid` |
| ME-model build | `/generated/me-model-build-scan-config-generate-grid` |
| Ion channel fitting | `/generated/ion-channel-fitting-scan-config-generate-grid` |
| Build synaptome | `/generated/me-model-synaptic-model-placement-scan-config-generate-grid` |
| Synapse parameterization | `/generated/synapse-parameterization-scan-config-generate-grid` |
| EM synapse mapping | `/generated/em-synapse-mapping-scan-config-generate-grid` |
| E-feature extraction | `/generated/e-model-e-feature-extraction-scan-config-generate-grid` |
| E-model optimization | `/generated/e-model-optimization-scan-config-generate-grid` |

The body carries an `info` block (`campaign_name`, `campaign_description`), an `initialize` block (the primary input), and the workflow's parameter blocks. **Returns the campaign ID** as a plain string.

> **Generating runs nothing — for every launch-system task, simulations included.** generate-grid only creates the campaign and its child configs (verified on prod 2026-12-08: a simulation generate created 1 `Simulation` and 0 executions). You always estimate and launch afterwards.

### 2. Find the launchable child config IDs

The generate endpoint returns the **campaign** ID, not the launchable configs. Query EntityCore for the children:

```
GET /api/entitycore/task-config?task_config_type=<workflow>__config&task_config_generator_id=<campaign-id>
```

Each child has `task_config_generator_id` = the campaign ID. There is one child per grid coordinate.

**Simulations are different:** their children are `Simulation` entities, not task-configs. Find them with:

```
GET /api/entitycore/simulation?simulation_campaign_id=<campaign-id>
```

and pass each **simulation id** as `config_id` below.

### 3. Estimate cost and ask

**Endpoint:** `POST /api/obi-one/declared/task/estimate`

```json
{ "task_type": "<task_type>", "config_id": "<child-config-uuid>" }
```

Returns `{ task_type, config_id, cost, parameters: { service_subtype, count } }`. Show the user the cost and wait for their go-ahead before launching: this applies to every launch, in every workflow. Sanity-check `count` against what you meant to run (e.g. the number of neurons in a circuit extraction). Estimate does not reliably catch a campaign ID passed by mistake (for a simulation campaign it returned a cost), so always pass the child ID.

### 4. Launch each child config

**Endpoint:** `POST /api/obi-one/declared/task/launch`

```json
{ "task_type": "<task_type>", "config_id": "<child-config-uuid>" }
```

Returns `{ task_type, config_id, activity_id, job_id }`. Launch each coordinate you want to run. If it returns 500 `"Failed to submit task job"`, see [When /task/launch returns 500](#when-tasklaunch-returns-500).

### 5. Poll / stream

- `GET /api/obi-one/declared/task/<job_id>` — job status
- `GET /api/obi-one/declared/task/<job_id>/stream` — NDJSON progress stream

## Critical: Campaign ID ≠ Launchable Config ID

This is the single most common mistake:

| ID | Returned by | Use for |
|----|-------------|---------|
| **Campaign ID** | the `…-generate-grid` endpoint | querying EntityCore for children; tracking the campaign |
| **Child config ID** | the EntityCore `task-config` query (step 2) | `/task/estimate` and `/task/launch` |

**Passing the campaign ID to `/task/launch` fails with a 500** — the launcher tries to parse the campaign's grid-scan JSON (a `GridScanGenerationTask`) as a single config and fails validation. Always launch the *child* config.

## `task_type` values (for estimate / launch)

| Workflow | `task_type` | Family |
|----------|-------------|--------|
| Circuit simulation | `circuit_simulation` (obi-one resolves it from the neuron count: ≤ 20 → `circuit_simulation_neurodamus_machine`, > 20 → `circuit_simulation_neurodamus_cluster`) | launch |
| Single-neuron (ME-model) simulation | `single_neuron_simulation_execution` | launch |
| Synaptome simulation | `single_neuron_synaptome_simulation_execution` | launch |
| Ion channel model simulation | `ion_channel_model_simulation_execution` | launch |
| Circuit extraction | `circuit_extraction` | launch |
| ME-model build | `memodel_build` | launch |
| Ion channel fitting | `ion_channel_fitting` | launch |
| Build synaptome | `circuit_single_build` | launch |
| Synapse parameterization | `circuit_synaptic_physiology_assignment` | launch |
| EM synapse mapping | `em_synapse_mapping` | launch |
| E-feature extraction | `efeature_extraction` | launch |
| E-model optimization | `emodel_optimization` | launch (optional extra) |
| Skeletonization | `morphology_skeletonization` | launch |
| Connectivity matrix extraction | `connectivity_matrix_extraction` | local-only |
| Electrophysiology metrics | `electrophysiology_metrics` | local-only |

## When /task/launch returns 500

**Symptom:** `POST /declared/task/launch` returns `500 {"error_code":"INTERNAL_ERROR","message":"Failed to submit task job"}`. Estimate works, and each attempt still leaves an execution record with `status: error` and no job: a `task-activity` for build tasks, a `simulation-execution` (`GET /api/entitycore/simulation-execution?used__id=<simulation-id>`) for simulations. There are no job logs to read.

**Why:** to run the job on your behalf, launch-system looks up a stored login (refresh) token for the session of your bearer token. When auth-manager has none for that session, obi-one returns this generic 500.

**Confirm it:**

```bash
curl -s -w '\nHTTP %{http_code}\n' -X POST -H "Authorization: Bearer $OBI_ACCESS_TOKEN" \
  https://cell-a.openbraininstitute.org/api/auth-manager/v1/refresh-token-id
```

If it returns `200` and the task runs on cluster resources (an e-model optimization, or a circuit simulation of more than 20 neurons), the login is fine and the missing piece is the user's offline-access consent: follow [[obi-sandbox-auth]], Trigger 3, then retry.

`404` with `token_not_found` means no login token is stored for this session. In that state `/token-exchange` (see [[obi-sandbox-auth]]) also fails, with 400 "creating a new session is needed".

**What to do, in this order:**

1. **Ask the user to log in again:** disconnect and reconnect the OBI connector in their client. If no login page appears, the connector reused its stored offline login (signing out of the platform or JupyterHub does not end it): ask them to remove `obi-mcp` under Applications in their account page (`https://cell-a.openbraininstitute.org/auth/realms/SBO/account`), then reconnect and log in. Killing the sandbox alone does not help; restart it only after the new login, so it picks up the new token.
2. **Retry the launch once.**
3. **Only if it fails again,** tell the user it is a platform/auth issue to report, and offer the sandbox method below. It still runs the task, so start it only with the user's OK.

The usual cause on production was a connector login made while Keycloak still advertised `offline_access` (until 2026-12-09): such a login is an offline session and fails this way until the user removes `obi-mcp` access and logs in again, as in step 1. Verified 2026-12-09: after that, `/token-exchange` returned 200 and launch accepted the job (200 with a `job_id`).

**Sandbox method: run the same task in the sandbox.** obi-one's `run_task_type` runs a launchable config in-process. It uses sandbox compute only and charges no credits.

- **Build tasks** (task configs) register their outputs to EntityCore as the platform job would, but record no execution activity: the run does not appear on the workflows page, and the new entity's id is in the run log. Hand the user links to the registered entities.
- **NEURON tasks** (simulations, and builds that compile mechanisms such as `memodel_build`) run on the platform with neurodamus and MPI, which the sandbox does not have. The script runs obi-one's bluecellulab backend in one process and compiles mechanisms with `bluecellulab compile-mods --with-internal-mods`, which adds the helper mechanisms neurodamus adds (vecevent, the TTX switch, …).
- **Simulations** register their result only when given an execution activity, so the script creates a `SimulationExecution`, which ends up `done` (or `error`) with the SimulationResult in `generated`, as after a platform run.

```python
# code/run_task_local.py
# usage: python run_task_local.py <task_type> <task_config|simulation> <config_or_simulation_id> <out_dir>
import logging, os, subprocess, sys
from datetime import UTC, datetime
from pathlib import Path

from entitysdk import LocalAssetStore, models
from entitysdk.client import Client
from entitysdk.common import ProjectContext
from obi_one.core.run_tasks import run_task_type
from obi_one.types import TaskType


def use_sandbox_neuron():
    from obi_one.scientific.library.simulation.neuron import process
    from obi_one.scientific.tasks.simulation_execution.neuron.task import NeuronSimulationExecutionTask
    from obi_one.types import SimulationBackend

    NeuronSimulationExecutionTask.simulation_backend = SimulationBackend.bluecellulab
    run_and_log = process.run_and_log  # drop the "mpiexec -n N" prefix: run in one process
    process.run_and_log = lambda cmd, *a, **k: run_and_log(cmd[3:] if cmd[0] == "mpiexec" else cmd, *a, **k)

    def compile_mods(*, output_dir, mechanisms_dirs, **_):
        dirs = [arg for d in mechanisms_dirs for arg in ("--input-dir", str(d))]
        out = subprocess.run(["bluecellulab", "compile-mods", *dirs, "--output-dir", str(output_dir),
                              "--with-internal-mods"], check=True, capture_output=True, text=True).stdout
        return process.NeuronMechanismBuild(libnrnmech_path=Path(out.strip().splitlines()[-1]))

    process._compile_neuron_mechanisms = compile_mods
    process._compile_neurodamus_mechanisms = compile_mods  # e.g. memodel_build's calibration


def main():
    logging.basicConfig(level=logging.INFO)
    task_type, kind, entity_id, out_dir = sys.argv[1:5]
    if task_type == "circuit_simulation":  # the launch alias; the sandbox needs the executor type
        task_type = "circuit_simulation_neurodamus_machine"
    client = Client(api_url="https://cell-a.openbraininstitute.org/api/entitycore",  # staging.cell-a… on staging
                    project_context=ProjectContext(virtual_lab_id=os.environ["OBI_VLAB_ID"],
                                                   project_id=os.environ["OBI_PROJECT_ID"]),
                    token_manager=os.environ["OBI_ACCESS_TOKEN"],
                    local_store=LocalAssetStore(prefix="/data"))  # stage mounted assets as symlinks
    out = Path(out_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    os.chdir(out)  # simulations write ./data and ./outputs in the working directory
    use_sandbox_neuron()

    if kind == "task_config":
        run_task_type(TaskType[task_type], models.TaskConfig, entity_id, str(out), db_client=client)
    else:
        simulation = client.get_entity(entity_id=entity_id, entity_type=models.Simulation)
        execution = client.register_entity(models.SimulationExecution(
            used=[simulation], start_time=datetime.now(UTC), status="running"))
        status = "error"
        try:
            run_task_type(TaskType[task_type], models.Simulation, entity_id, str(out),
                          db_client=client, execution_activity_id=str(execution.id))
            status = "done"
        finally:
            client.update_entity(entity_id=execution.id, entity_type=models.SimulationExecution,
                                 attrs_or_entity={"status": status, "end_time": datetime.now(UTC).isoformat()})
    print("DONE")


if __name__ == "__main__":
    main()
```

- **The `if __name__ == "__main__":` guard is mandatory.** Some tasks (e.g. ME-model calibration after e-model optimization) start subprocesses with the `spawn` method, which re-imports the main script. Without the guard, each subprocess re-runs the whole task: entities are registered twice and calibration fails.
- Pass the **child** config id (a task-config) with the `task_type` you launched, or, for simulations, the **simulation** id. For circuit simulations the script maps `circuit_simulation` to `circuit_simulation_neurodamus_machine` (the type estimate returns for ≤ 20 neurons); larger circuits are not for the sandbox.
- Start it in the background from execute-python with `subprocess.Popen(..., start_new_session=True)` and poll the log, per the long-running section of [[virtual-lab-manager-api]].
- `OBI_ACCESS_TOKEN` is fixed when the sandbox starts and expires an hour later; new calls and new kernels get the same token. Check its `exp` claim before starting a long job (see [[obi-sandbox-auth]]).
- Find build outputs from the log (e.g. `Circuit '<name>' registered under ID <uuid>`, `Output Circuit ID: <uuid>`) or through `GET /api/entitycore/derivation?used__id=<input-id>`.
- Not available for everything. `circuit_extraction` needs `brainbuilder`: `pip install brainbuilder` first (pip installs are lost when the sandbox restarts). `ion_channel_fitting` needs `ion_channel_builder`, which cannot be installed in the sandbox, so ion-channel fitting has no sandbox method.
- Don't install neurodamus in the sandbox to get the platform's path: it is not enough to run (no MPI, and the CoreNEURON build fails), and compiling it in a 2 GB sandbox restarted the sandbox, killing every kernel in it.

## Logbook

Per [[obi-logbook]], the scan's **scientific design** belongs in the logbook: what parameters were swept, over what ranges, and **why** — what each axis controls biologically and what the sweep is meant to reveal. Record the resulting coordinate count and which coordinates were actually launched. Do **not** log the campaign-vs-config mechanics, endpoint paths, job polling, or the 500-on-campaign-id gotcha — those are plumbing.

## Linking

Per [[obi-links]], link the campaign, the launched jobs, and every generated entity. Launched campaigns resolve to the workflows activity page: `https://{domain}/app/virtual-lab/{vlab_id}/{project_id}/workflows?tactivity=<activity>&ttype=<campaign_type>` — the workflow skill gives the right `tactivity` (Build / Extract / Simulate / …) and `ttype`. `{domain}` matches the environment the calls ran against.
