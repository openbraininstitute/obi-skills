---
name: circuit-simplification
description: Guide for simplifying a biophysically detailed SONATA circuit via the obi-one and EntityCore REST APIs — reducing its neurons to single compartments, reduced morphologies, or point neurons (LIF, AdEx, Izhikevich, GLIF, GIF) while keeping its connectivity — and registering the result as a new Circuit for NEURON, NEST, or Brian2. Use when the user wants a cheaper or point-neuron version of a circuit, to convert a detailed circuit for NEST or Brian2, or to reduce morphologies before simulating.
license: Apache-2.0
---

# Circuit Simplification: End-to-End API Flow

> **Generic skills this one builds on — follow them, don't re-derive:**
> - [[obi-sandbox-auth]] — obtain, exchange, and refresh OBI credentials. The "Authentication" section assumes a token obtained that way.
> - [[chat-obi-sandbox-bridge]] — (Claude Chat / Claude Desktop) run heavy work on the OBI sandbox and get result files back to the user.
> - [[obi-logbook]] — **mandatory.** Keep a scientific logbook for every simplification session.
> - [[obi-links]] — every entity id, sandbox file, and launched campaign goes out as a hyperlink.
> - [[obi-circuit-simulation]] — what a SONATA circuit is and where the simplified circuit goes next (simulation). Read it alongside this one.
> - [[parameter-scan]] — the shared scan → estimate → launch mechanics and the campaign-vs-config distinction.

## Overview

Circuit simplification turns a biophysically detailed circuit into a **simplified circuit with the same connectivity**: each biophysical neuron becomes a single compartment, a reduced morphology, or a point neuron. The output is registered as a new **Circuit** derived from the parent (`derivation_type: circuit_simplification`), with its own target simulator: NEURON, NEST, or Brian2, depending on the algorithm.

A campaign runs **one algorithm** and registers **one circuit** per generated config. This is a launch-system task following the standard scan → estimate → launch pattern:

1. **Generate the campaign** → `POST` to obi-one → creates task-config entities in EntityCore
2. **Find the child config ID** → `GET` EntityCore
3. **Estimate cost** → `POST` to obi-one with the child config ID
4. **Launch** → `POST` to obi-one with the child config ID → registers the simplified circuit

> **Run it as a launched task, never in the sandbox.** Configure and launch the task through the API, even if the simplification libraries can be imported in the sandbox: the task checks the output circuit and registers it with its derivation from the parent.
>
> In the web app this is **Circuit Simplification** under the **Process** activity; it is feature-flagged.

## Entity Model

```
Circuit (parent, biophysical)   ← input, from EntityCore
    │
    ▼
circuit_simplification__campaign (task-config)      ← parent, grid-scan parameters
    │
    ├── circuit_simplification__config (task-config) ← child, one per grid coordinate, LAUNCHABLE
    │       └── task_config_generator_id → campaign ID
    │
    └── task-activity (circuit_simplification__config_generation)

on launch → task-activity (circuit_simplification__execution)
         → Circuit (simplified; derivation → parent, root_circuit_id → topmost ancestor)   ← output
```

## Authentication (all requests)

- `Authorization: Bearer <keycloak_token>` — Keycloak (realm: SBO)
- `virtual-lab-id: <uuid>` — HTTP header, from `$OBI_VLAB_ID`
- `project-id: <uuid>` — HTTP header, from `$OBI_PROJECT_ID`

Read from the environment, never from memory. See [[virtual-lab-manager-api]].

Base URLs: `https://staging.cell-a.openbraininstitute.org` (staging) / `https://cell-a.openbraininstitute.org` (production).

## Pre-requisite: Find the Parent Circuit

```
GET /api/entitycore/circuit?authorized_project_id=<project-id>
```

(`project_id` is not a filter of this endpoint: EntityCore answers 422.)

Simplification works on **biophysical** neurons: pick a circuit with `has_morphologies` and `has_electrical_cell_models`. A point-neuron circuit (e.g. one that is already simplified) has nothing to simplify. Virtual populations (e.g. thalamic inputs) are kept as they are.

### Check the parent before offering an algorithm

Two properties of the parent rule algorithms out, and a job that hits either fails only after launch. Check both, without staging the circuit, and offer only the algorithms that pass.

**Morphologies, for NeuronReduce and NEAT.** `NeuronReduceAlgorithm` and `NeatReductionAlgorithm` read one morphology file per cell (SWC, ASC or H5) from the population's `morphologies_dir`. Many circuits on the platform keep their morphologies only in a merged HDF5 file (`alternate_morphologies` → `h5v1`) and leave `morphologies_dir` empty. On those, both algorithms fail at launch, after the estimate. The other algorithms work with either layout.

Read the parent's `circuit_config.json`:

```
GET /api/entitycore/circuit/<parent-circuit-uuid>
    → the asset with label "sonata_circuit"
GET /api/entitycore/circuit/<parent-circuit-uuid>/assets/<asset-id>/download?asset_path=circuit_config.json
```

For each biophysical node population, `networks.nodes[].populations.<name>.morphologies_dir`, or `components.morphologies_dir` when the population has none, must be a non-empty path. If it is empty, don't offer NeuronReduce or NEAT for this circuit.

**E-types, for the other seven.** `SingleCompartmentAlgorithm` and the six point-neuron algorithms take each cell's model from a built-in table of the 11 nbS1 e-types: `bAC`, `bIR`, `bNAC`, `bSTUT`, `cACint`, `cADpyr`, `cIR`, `cNAC`, `cSTUT`, `dNAC`, `dSTUT`. If a biophysical cell has another e-type, or none, they fail after launch, and the job is still charged. NeuronReduce and NEAT don't use the table.

```
GET /api/obi-one/declared/mapped-circuit-properties/<parent-circuit-uuid>
```

`BiophysicalNeuronalPopulation` lists the biophysical populations, and `NodePropertyUniqueValuesByPopulation.<population>.etype` the e-types of each. If one of them is not in the table, don't offer these seven algorithms for this circuit. The endpoint lists only properties stored as categories (`@library`) with at most 25 values, and small populations often store `etype` as plain strings. For a population with no `etype` there, read its node file: download it as above, with `asset_path` set to the population's `nodes_file` relative to the circuit directory (e.g. `S1nonbarrel_neurons/nodes.h5`). The e-types are in `nodes/<population>/0/etype`, as strings or as indices into `nodes/<population>/0/@library/etype`.

If neither check passes, no algorithm can simplify this circuit: tell the user.

## Choosing the Algorithm

The `algorithm` block selects the model. Its `type` is the block name in the first column.

| `type` | Model | Output simulator | Target neuron set |
|---|---|---|---|
| `SingleCompartmentAlgorithm` (default) | One compartment per cell, synapses moved to the soma, dendritic filtering kept by fitted correction filters; active and passive properties kept, from the simplified e-model of the cell's e-type | NEURON | ✓ |
| `NeuronReduceAlgorithm` | Each dendritic subtree reduced to an equivalent cylinder (Amsalem et al. 2020); synapses remapped by transfer impedance | NEURON | — |
| `NeatReductionAlgorithm` | *Experimental.* Dendrites reduced analytically to a few compartments (NEAT) | NEURON | — |
| `LifNestAlgorithm` | Leaky integrate-and-fire (`iaf_psc_alpha`) | NEST | — |
| `AdexNestAlgorithm` | Adaptive exponential integrate-and-fire (`aeif_cond_alpha`) | NEST | — |
| `AdexBrian2Algorithm` | Adaptive exponential integrate-and-fire | Brian2 | — |
| `IzhikevichNestAlgorithm` | Izhikevich (`izhikevich`) | NEST | — |
| `GlifNestAlgorithm` | Generalized LIF (`glif_psc`), GLIF3 by default | NEST | — |
| `GifNestAlgorithm` | Generalized integrate-and-fire (`gif_cond_exp`) | NEST | — |

Tell the user what each choice keeps and loses:

- **Point-neuron models are not fitted to the detailed cells.** Capacitance, reset, refractory and adaptation parameters come from literature templates. Input resistance, resting potential and a rheobase-derived threshold are those of the cell's e-type in the built-in table, not the cell's own; only the synaptic kinetics come from the circuit. Izhikevich doesn't use input resistance or resting potential at all: it takes a preset firing pattern per e-type.
- **Point-neuron models are AMPA-only:** the NMDA component of excitatory synapses (about 40% of excitatory charge at rest) is not represented.
- **Point-neuron models have no morphology:** no dendritic filtering, no synapse locations.
- `SingleCompartmentAlgorithm` keeps the most biophysics and is the most expensive: fitting the filters runs NEURON simulations of the detailed cells.
- `NeuronReduceAlgorithm` and `NeatReductionAlgorithm` need the morphologies as individual files, and the other seven need every biophysical cell to have one of the 11 nbS1 e-types: check the parent first (see above).

### SingleCompartmentAlgorithm options

| Field | Type | Default | Description |
|---|---|---|---|
| `filter_poles` | `int` 1–4, or a list to sweep | `1` | Exponential poles of each correction filter; more poles capture several dendritic time constants |
| `filter_method` | `"timedomain"` \| `"impedance"` | `"timedomain"` | `timedomain` simulates the detailed cell; `impedance` is a much faster passive approximation |
| `strict_filters` | `bool` | `true` | Fail the task when a filter cannot be computed, instead of using pass-through filters (no dendritic correction) |

The other algorithms take no options.

## Step 1: Generate the Campaign

**Endpoint:** `POST /api/obi-one/generated/circuit-simplification-scan-config-generate-grid`

**Request body** (`CircuitSimplificationScanConfig`), simplifying the whole circuit to LIF point neurons for NEST:

```json
{
  "type": "CircuitSimplificationScanConfig",
  "info": {
    "type": "Info",
    "campaign_name": "LIF NEST",
    "campaign_description": "LIF point-neuron version for network simulations"
  },
  "initialize": {
    "type": "CircuitSimplificationScanConfig.Initialize",
    "circuit": { "type": "CircuitFromID", "id_str": "<parent-circuit-uuid>" }
  },
  "algorithm": { "type": "LifNestAlgorithm" }
}
```

Single-compartment simplification of the whole circuit, sweeping the filter poles:

```json
{
  "type": "CircuitSimplificationScanConfig",
  "info": {
    "type": "Info",
    "campaign_name": "Single compartment",
    "campaign_description": "Single-compartment cells with 1- and 2-pole dendritic filters"
  },
  "initialize": {
    "type": "CircuitSimplificationScanConfig.Initialize",
    "circuit": { "type": "CircuitFromID", "id_str": "<parent-circuit-uuid>" }
  },
  "algorithm": {
    "type": "SingleCompartmentAlgorithm",
    "filter_poles": [1, 2],
    "filter_method": "timedomain",
    "strict_filters": true
  }
}
```

- A list in `filter_poles` generates one config per value, each registering its own circuit. So does a list of circuits in `initialize.circuit`; with both, every combination gets a config. See [[parameter-scan]].
- Without `target_neuron_set`, every biophysical neuron is simplified.

### Simplifying only some neurons

Only `SingleCompartmentAlgorithm` accepts a `target_neuron_set`; with any other algorithm the config is rejected. Add the set to `initialize` and define it in `neuron_sets`, e.g. the layer-5 excitatory cells:

```json
"initialize": {
  "type": "CircuitSimplificationScanConfig.Initialize",
  "circuit": { "type": "CircuitFromID", "id_str": "<parent-circuit-uuid>" },
  "target_neuron_set": {
    "type": "BiophysicalNeuronSetReference",
    "block_dict_name": "neuron_sets",
    "block_name": "l5_exc"
  }
},
"neuron_sets": {
  "l5_exc": {
    "type": "BiophysicalPopulationPropertyNeuronSet",
    "population": "<biophysical-node-population>",
    "property_filter": {
      "type": "NeuronPropertyFilter",
      "filter_dict": { "layer": ["5"], "synapse_class": ["EXC"] }
    }
  }
}
```

> **Broken in sonata-simplify 0.4.1 and earlier:** a target set that selects only part of a population fails at launch, after the estimate, with `ValueError: zip() argument 2 is longer than argument 1`. Tell the user before launching one. Offer to simplify the whole circuit instead or, if the other neurons aren't needed, to extract the cells with [[circuit-extraction]] and simplify the extracted circuit.

### Response

`200 OK` with the **campaign ID** as a plain string.

## Step 2: Find the Child Config ID

```
GET /api/entitycore/task-config?task_config_type=circuit_simplification__config&task_config_generator_id=<campaign-id>
```

## Step 3: Estimate Cost

`POST /api/obi-one/declared/task/estimate` with `{ "task_type": "circuit_simplification", "config_id": "<child-config-uuid>" }`. Show the user the estimated cost and get their go-ahead before launching (see [[parameter-scan]]).

The response gives `cost` in credits and `parameters`: `count`, the number of neurons simplified (the target neuron set, or all biophysical neurons), and `service_subtype`, the price tier:

| Tier | Algorithms |
|---|---|
| `circuit-simplification-small` | the point-neuron algorithms (NEST and Brian2) |
| `circuit-simplification-medium` | `NeuronReduceAlgorithm`; `SingleCompartmentAlgorithm` with `filter_method: "impedance"` |
| `circuit-simplification-large` | `SingleCompartmentAlgorithm` with `"timedomain"`; `NeatReductionAlgorithm` |

A target neuron set that selects no neuron fails here ("target neuron set resolved to 0 neurons").

## Step 4: Launch the Job

`POST /api/obi-one/declared/task/launch` with `{ "task_type": "circuit_simplification", "config_id": "<child-config-uuid>" }` → `{ task_type, config_id, activity_id, job_id }`.

Do the token exchange of [[obi-sandbox-auth]] before the first launch of the session. The launch system refreshes the user's token from the one that exchange stores; if the stored one is stale, the launch returns `500 "Failed to submit task job"`, which doesn't say why. Exchange the token and launch again. If it still returns 500, see [[parameter-scan]], section "When /task/launch returns 500" (`#when-tasklaunch-returns-500`), but don't use its sandbox method: simplification runs only as a launched task.

## Step 5: Monitor and Collect

- **Poll:** `GET /api/obi-one/declared/task/<job-id>`
- **Stream:** `GET /api/obi-one/declared/task/<job-id>/stream`

On success a new **Circuit** is registered and listed in the execution activity's `generated` entities (`GET /api/entitycore/task-activity/<activity-id>`). It is named `<parent name>__<campaign name, spaces as dashes>__<algorithm>`, with the export model appended for NEST and Brian2 (e.g. `…__lif_nest_nest_iaf_psc_alpha`). Its `target_simulator` says which simulator runs it, and its description records the algorithm and the software versions used.

On failure the job's `status` is `error`. Near the end of its `logs.stream`, an `ERROR` message "Task execution failed: …" holds the task's stderr, traceback included. Known causes:

| Error in the logs | Cause |
|---|---|
| `zip() argument 2 is longer than argument 1` | A target neuron set that selects part of a population (see "Simplifying only some neurons") |
| `biophysical_neuron_models_dir / morphologies_dir not set` | NeuronReduce or NEAT on a circuit whose morphologies are only in an HDF5 file (see "Check the parent before offering an algorithm") |
| `Preflight etype-coverage check failed` or `No simplified model registered for etype(s)`, with the missing e-types | Single compartment or a point-neuron algorithm on a circuit with e-types outside the built-in table (see "Check the parent before offering an algorithm") |

## Simulating the Result

The simplified circuit is simulated like any other circuit; see [[obi-circuit-simulation]]. Choose the simulation by the circuit's `target_simulator`: NEURON circuits use the usual circuit simulation, NEST circuits obi-one's `NestCircuitSimulationScanConfig`, and Brian2 circuits `Brian2CircuitSimulationScanConfig`.

## Critical: Campaign ID ≠ Launchable Config ID

The generate endpoint returns the campaign ID; estimate/launch need the child config ID from Step 2. See [[parameter-scan]].

---

## Working directory

```
/home/jovyan/<topic>/
├── logbook.md
├── results/            ← simplified circuit(s); one subdir per algorithm / parameter setting
├── plots/              ← comparisons of the simplified circuit with its parent
└── code/
```

## Logbook

Every simplification session is logged per [[obi-logbook]].

Record, as the session goes:

- **Objective** — what the simplified circuit is for, and what it must preserve (e.g. population rates, dendritic integration, run time).
- **Parent circuit** — its provenance: source model, brain region, scale, neuron and synapse counts.
- **Model choice** — the algorithm and its options, the target neuron set if any, and why this level of detail fits the question.
- **Result** — the simplified circuit's neuron count, target simulator, and how it relates to the parent.
- **Caveats** — what the model leaves out: untuned point-neuron parameters, no NMDA, no morphology, filter approximations, an experimental algorithm.

Do **not** log endpoints, campaign-vs-config mechanics, cost estimates, job polling, or auth — see [[obi-logbook]].

## Linking

**Link everything.** Per [[obi-links]], `{domain}` matches the environment the calls ran against (`staging.openbraininstitute.org` / `www.openbraininstitute.org`).

- **Entities** — `https://{domain}/app/entity/{id}`. Link the parent circuit and the simplified circuit; link id cells in the provenance table (parent in → simplified circuit out).
- **Sandbox files** — comparison plots: `download_url` from `{obi}:get-sandbox-download-url` with `/files/` → `/lab/tree/`.
- **Launched campaigns** — simplification lives under the **Process** activity: `https://{domain}/app/virtual-lab/{vlab_id}/{project_id}/workflows?tactivity=process&ttype=circuit_simplification_campaign`.
