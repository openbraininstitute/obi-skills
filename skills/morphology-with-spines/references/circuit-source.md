# Spiny morphologies from a Circuit

> Part of [morphology-with-spines](../SKILL.md). Step numbers refer to that file.

## Alternative source — a Circuit with segmented spines

This skill also applies to **`Circuit`** entities whose `has_segmented_spines` property is `True`. In that case there is no separate `morphology_with_spines` asset to download — the circuit's **SONATA asset already contains the spiny morphologies in a single merged `.h5` file**, and `circuit_config.json` points to it. You locate that file instead of doing Steps 1–3, then join the single-morphology flow at Step 4.

First materialize the circuit's SONATA directory (prefer staging/symlink over download — see [[obi-circuit-simulation]]), which gives you a `circuit_config.json`. Then read the path with **bluepysnap**: the spiny-morphology `.h5` is listed **per node population** under `alternate_morphologies.h5v1`.

```python
from bluepysnap import Circuit

network = Circuit("<path>/circuit_config.json")

# Pick a biophysical node population (the one carrying morphologies).
# network.nodes.population_names lists them; it is a biophysical node
# population if its .type is "biophysical"
pop_name = "biophysical_neurons"
pop = network.nodes[pop_name]
if pop.type != "biophysical":
    raise ValueError("Non-biophysical node population selected")
cfg = network.nodes[pop].config
h5_path = cfg["alternate_morphologies"]["h5v1"]   # merged spiny morphologies .h5
print("spiny morphologies:", h5_path)
```

Notes:
- `alternate_morphologies.h5v1` lives **inside a node population's config**, not at the top level of the file. Only `biophysical` populations have it; virtual populations do not — so iterate `network.nodes.population_names` and skip populations where the key is absent.
- bluepysnap resolves the SONATA `$BASE_DIR` manifest for you, so `cfg["alternate_morphologies"]["h5v1"]` comes back as a usable path rather than the raw `$BASE_DIR/...` string stored in the JSON.
- The referenced `.h5` is one **merged** morph-with-spines file holding **all** the circuit's neurons, each keyed by its node name (see [Multiple neurons in one file](../SKILL.md#multiple-neurons-in-one-file)). This is the same format `load_morphology_with_spines()` reads — so continue at Step 4 with this `h5_path`, then select the neuron(s) you care about by key.
- The circuit also carries plain per-cell morphologies under `morphologies_dir` (`.h5`/`.swc`); those have **no** spine data. The spiny data is only in the `alternate_morphologies.h5v1` merged file.

For reference, the raw `circuit_config.json` entry looks like this (node population → `alternate_morphologies.h5v1`):

```json
"nodes": [
  {
    "nodes_file": "$BASE_DIR/synaptome-nodes.h5",
    "populations": {
      "biophysical_neurons": {
        "type": "biophysical",
        "morphologies_dir": "$BASE_DIR/morphologies",
        "alternate_morphologies": {
          "h5v1": "$BASE_DIR/morphologies/merged_spiny_morphologies.h5"
        }
      }
    }
  }
]
```

### Innervation of spines
This part is only relevant for the case of Circuit entities. In that case, an edge population may contain a property "spine_id" that specifies which spine is innervated by the synapse. The value can be directly used to load the corresponding spine with morph-spines as described above. A "spine_id" of -1 indicates innervation of a shaft instead of a spine.

```python
edge_pop = network.edges[<edgepop_name>]
 if "spine_id" in edge_pop.property_names:
    innervated_spines = edge_pop.afferent_edges(<neuron id>, properties="spine_id")
    print(f"{(innervated_spines == -1).sum()} synapses are on shafts")
    syns_per_spine = innervated_spines.value_counts().drop(-1)  # Drop -1 -> shafts
    syns_per_spine_dist = syns_per_spine.value_counts()  # Distribution of synapses per spine
    print(syns_per_spine_dist)  
```
