# Ion channel entities and fields

> Part of [ion-channel-api](../SKILL.md).

## EntityCore Entity Types Reference

| Entity Type | API Route | Description |
|-------------|-----------|-------------|
| `ion-channel-recording` | `/api/entitycore/ion-channel-recording` | Input electrophysiology traces (NWB) |
| `ion-channel-model` | `/api/entitycore/ion-channel-model` | Built model (.mod + metadata) |
| `task-config` | `/api/entitycore/task-config` | Fitting campaign (`ion_channel_modeling__campaign`) and configs (`ion_channel_modeling__config`) |
| `task-activity` | `/api/entitycore/task-activity` | Fitting config generation and fit executions |
| `ion-channel-modeling-campaign` | `/api/entitycore/ion-channel-modeling-campaign` | Legacy fitting campaign, from before the task-config entities |
| `simulation-campaign` | `/api/entitycore/simulation-campaign` | Simulation campaign |
| `simulation` | `/api/entitycore/simulation` | Individual simulation |

## Key Differences from Generic Task-Config Flow (e.g., Skeletonization)

| Aspect | Ion Channel Fitting | Ion Channel Simulation | Skeletonization |
|--------|--------------------|-----------------------|-----------------|
| Entity types | Generic (task-config) | Legacy (Simulation) | Generic (task-config) |
| Campaign entity | `task-config` (type: `ion_channel_modeling__campaign`) | `SimulationCampaign` | `task-config` (type: `skeletonization__campaign`) |
| Child config | `task-config` (type: `ion_channel_modeling__config`) | `Simulation` | `task-config` (type: `skeletonization__config`) |
| Launch via | `/declared/task/launch` with `ion_channel_fitting` | `/declared/task/launch` with `ion_channel_model_simulation_execution` | `/declared/task/launch` with `morphology_skeletonization` |
| Config ID for launch | task-config child ID | Simulation entity ID | task-config child ID |

## Ion Channel Model Fields (EntityCore)

| Field | Type | Description |
|-------|------|-------------|
| `nmodl_suffix` | string | NEURON mechanism suffix (e.g., "Kv1_custom") |
| `conductance_name` | string or null | Name of conductance RANGE variable (e.g., "gKv1_custombar") |
| `max_permeability_name` | string or null | Name of max permeability variable |
| `temperature_celsius` | float | Temperature at which model was fitted |
| `is_ljp_corrected` | bool | Whether liquid junction potential was corrected |
| `is_temperature_dependent` | bool | Whether model includes temperature dependence |
| `is_stochastic` | bool | Whether model is stochastic |
| `neuron_block` | object | NEURON block metadata (RANGE vars, useion, etc.) |
| `brain_region` | object | Brain region the recording came from |
| `subject` | object | Subject metadata |
