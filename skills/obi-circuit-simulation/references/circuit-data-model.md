# Circuit files and EntityCore entities

> Part of [obi-circuit-simulation](../SKILL.md). Read before inspecting or editing SONATA files, or querying circuit, model and simulation entities.

## Circuit and MEModel entities

**These two worlds have no automatic link.** `Circuit` (in `entitycore/app/db/model.py`) has no foreign key to `MEModel`, and only single-cell-scoped entities (`SingleNeuronSimulation`, `SingleNeuronSynaptome`, `SingleNeuronSynaptomeSimulation`) reference `me_model_id`. `obi_one.db_sdk.registration.circuit` ships `register_circuit`, not `register_emodel` — if you need the emodel/single-cell path, you must use `entitysdk` directly (manual entity creation); this is a known platform limitation as of 2026-07. This reference covers both paths.

### SONATA file layout, concretely

A circuit's `circuit_config.json` never embeds data directly — it's a manifest of references, resolved through a chain of separate files:

```
circuit_config.json
├── components.biophysical_neuron_models_dir  →  directory of .hoc files
├── components.morphologies_dir                →  directory of .swc/.asc/.h5 files
├── node_sets_file                              →  node_sets.json (named neuron/compartment groupings)
└── networks
    ├── nodes: [{ nodes_file: "nodes.h5", populations: {name: {type: "biophysical"|"virtual"|...}} }, ...]
    └── edges: [{ edges_file: "edges.h5", populations: {name: {type: "chemical"|"electrical"}} }, ...]
```

- `nodes`/`edges` are **arrays** — a circuit's full node/edge set is the *union* over every listed file, and each file can itself hold multiple named **populations**. This exists for reuse/composability (see rationale above), not because one file can't hold everything.
- A **population** is a storage-level partition inside the H5 file — its own contiguous node-ID space (0..size) and a fixed property schema. It is *not* the same thing as a **node set** (`node_sets.json`) — a node set is an arbitrary, named *query/filter* (e.g. `"Default: All Biophysical Neurons"`, or an mtype filter), evaluated against one or more populations. Simulation `inputs`/`reports` target **node sets**, never populations directly.
- Per-node columns of interest (verified by inspecting a real circuit's `nodes.h5` — inspect any given circuit's own file rather than assuming, since exact columns can vary): `x`,`y`,`z` (position) + `orientation_w/x/y/z` (quaternion — not always simple rotation angles; e.g. `orientation_w=0.986, x=-0.083, y=0.0, z=-0.146` was observed on one circuit), `mtype`,`etype`,`layer`,`region`,`synapse_class`,`morph_class` (classification), `model_type` (`biophysical`/`virtual`/...), `morphology` and `model_template` (**references, not paths** — resolved against the `components` dirs above), `me_combo` (legacy string identifying the morphology+emodel combo, predecessor to today's `MEModel` entity), and a `dynamics_params/` subgroup with per-node overrides like `holding_current`/`threshold_current` (used by BlueCelluLab's v6 HOC templates, which require these `EmodelProperties` explicitly rather than reading them off the HOC file).
- Categorical columns (`mtype`, `etype`, `layer`, `region`, ...) are stored as **integer indices into a `@library` sub-group**, not raw strings per row — e.g. `nodes/<population>/0/mtype` is a small-int array, and the actual string values live once in `nodes/<population>/0/@library/mtype`. This is the paper's "shared/type-level attributes stored once" efficiency principle applied inside the H5 file itself, not just via separate CSV type-files.
- Resolution rules (from `bluepysnap`): `morphology` name → `{morphologies_dir}/{name}.{ext}` (non-SWC formats route through a separate `alternate_morphologies` dir/container instead). `model_template` is `"<schema>:<resource>"` (e.g. real example: `"hoc:CA1_pyr_cACpyr_oh140807_A0_idF_2019030511545"`) → `{biophysical_neuron_models_dir}/{resource}.{schema}`.
- For a single ME-model's SONATA representation: the node file has exactly one row, the edge file is empty/absent — same format, degenerate case.
- Real circuits commonly mix a `biophysical` population (the actual simulated cells) with one or more `virtual` populations (external spike-source input, e.g. a projection from another region) — each in its own nodes.h5/edges.h5, which is exactly the reuse/composability pattern from the SONATA paper: the intrinsic circuit can be simulated with different external input populations swapped in without touching its own files. Population names are circuit-specific — always inspect a given circuit's own file rather than assuming a name.
- `.mod` mechanism files are **not referenced anywhere in the circuit_config.json chain** — but a downloaded circuit package does ship a `mod/` directory of them anyway (for portability/compilation), separate from `components/`. They must still be pre-compiled (`nrnivmodl`) and loaded into NEURON's shared mechanism registry ahead of time; HOC templates call them by their `nmodl_suffix` name only, trusting they're already loaded — nothing in the circuit/simulation config points at them by path.

The **simulation config** is a separate JSON that *references* a circuit config (via `network`, a file path — not embedded) and adds the dynamic/experiment layer: `run` (dt, tstop, random_seed), `conditions` (v_init, spike_location), `inputs` (stimuli, keyed by name, each with a `node_set` target + `module`/`input_type`), `reports` (recordings, keyed by name — each report gets its own output file named after its key), `output` (only controls `output_dir`/`spikes_file`/optional `log_file` — not per-report filenames).

## EntityCore entity map (single-cell + circuit pipeline)

Confirmed from `entitycore`'s `app/db/model.py` (relationships) and `app/db/types.py` (asset labels). Useful for constructing correct queries/FKs instead of guessing.

**Model-definition entities:**

| Entity | Key FKs | Assets |
|---|---|---|
| `CellMorphology` | — | `morphology`: `.asc`/`.swc`/`.h5` |
| `IonChannelModel` | — | `neuron_mechanisms`: `.mod` (channel kinetics); figures/thumbnails |
| `EModel` | `exemplar_morphology_id → CellMorphology`; M2M `ion_channel_models → IonChannelModel[]` (via `ion_channel_model__emodel`) | `emodel_optimization_output`: JSON (fitted params + scores — **source of truth**); `neuron_hoc`: `.hoc` (**derived, runnable artifact**, exported from the JSON via templates — regenerate the HOC from JSON, don't hand-edit HOC to change the model) |
| `MEModel` | `morphology_id → CellMorphology`; `emodel_id → EModel` | — (pure pairing entity) |
| `MEModelCalibrationResult` | `calibrated_entity_id → MEModel` | holding current / threshold calibration |

**Single-cell simulation entities** (all `me_model_id → MEModel` — this is the "MEModel world"):
`SingleNeuronSimulation`, `SingleNeuronSynaptome` (ME-model + synthetic synapses), `SingleNeuronSynaptomeSimulation`.

**Circuit/campaign entities** (the "Circuit world" — no link to `MEModel`, see above):

| Entity | Kind | Notes |
|---|---|---|
| `Circuit` | Entity | `root_circuit_id → Circuit` (self-referential: the **topmost** ancestor in the derivation hierarchy, not the direct predecessor — the direct **parent** is a `Derivation` link, `used` = parent, `generated` = this circuit; when registering a derived circuit pass only the parent and the root is derived from it, see [[data-integration-api]]); `atlas_id → BrainAtlas`; fields: `build_category`, `scale`, `has_morphologies`/`has_point_neurons`/`has_electrical_cell_models`/`has_spines` (bools), `number_neurons`, `number_synapses`, `number_connections`. Real assets (verified on a live circuit): `circuit.tar.gz` (single archive — the **download fallback**; older circuits may name it `circuit.gz`), `sonata_circuit` (directory asset — **stage this with `stage_circuit`, never download directly**: over raw HTTP it's an unbounded S3 prefix that times out, but staging resolves it as symlinks from the mounted store at any size), plus visualization extras (`main.png`, `circuit_visualization.webp`, `network_stats_*.webp`, `node_stats.webp`, `circuit_connectivity_matrices` (directory)). No FK to `MEModel` (see [What a circuit is](../SKILL.md#what-a-circuit-is)) — a circuit's per-neuron biophysics lives only in its SONATA files. |
| `SimulationCampaign` | Entity | overall campaign spec/config asset |
| `SimulationGeneration` | Activity (not Entity) | provenance: "the config-generation process ran" |
| `Simulation` | Entity | one grid point's SONATA simulation config; `simulation_campaign_id → SimulationCampaign`; carries `scan_parameters` (JSON, e.g. which amplitude this one is) |
| `SimulationExecution` | Activity (not Entity) | provenance: run status/timing, polled via `used__id` |
| `SimulationResult` | Entity | `simulation_id → Simulation`; the actual output data (see below) |

`generate-grid` creates: 1× `SimulationCampaign` + 1× `SimulationGeneration` (activity) + N× `Simulation` (one per grid point) — **pure config generation, nothing has run yet.**
Launching (see [Estimate and launch](../SKILL.md#list-simulations-in-a-campaign-estimate-and-launch)) creates: 1× `SimulationExecution` (activity) per simulation, and on completion, 1× `SimulationResult` per execution (found via the execution's `generated` field).
