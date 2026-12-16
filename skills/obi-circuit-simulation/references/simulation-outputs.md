# Downloading and reading simulation outputs

> Part of [obi-circuit-simulation](../SKILL.md). Uses `base_ec`, `headers` and `sim_id` from its launch and polling steps.

## Simulation outputs

Once execution completes, results are stored as `simulation-result` entities linked to the `done` execution's `generated` field — not on the simulation itself:

```python
resp = requests.get(f"{base_ec}/simulation-execution", headers=headers,
                    params={"used__id": sim_id, "page_size": 20})
e = next(x for x in resp.json().get("data", []) if x.get("status") == "done")   # skip `error` attempts
result_id = next((g["id"] for g in (e.get("generated") or []) if g.get("type") == "simulation_result"), None)

resp = requests.get(f"{base_ec}/simulation-result/{result_id}", headers=headers)
assets = resp.json().get("assets", [])
for a in assets:
    if a.get("is_directory"):
        continue
    dl = requests.get(f"{base_ec}/simulation-result/{result_id}/assets/{a['id']}/download",
                      headers=headers, allow_redirects=True, stream=True)
    dl.raise_for_status()
    with open(f"<OUT_DIR>/{a['path']}", "wb") as f:
        for chunk in dl.iter_content(chunk_size=65536):
            f.write(chunk)
```

Output files are HDF5 in SONATA report format. **Population names are circuit-specific — always inspect the file's groups (e.g. `list(f["spikes"].keys())`) rather than assuming a name.**

- **`spikes.h5`** — `spikes/<population>/timestamps` (spike times) + `spikes/<population>/node_ids` (which neuron fired).
- **`soma_voltage.h5`** — `report/<population>/data`, shape `[timesteps, n_neurons]`; the time axis is in `report/<population>/mapping/time` as `[t_start, t_stop, dt]`.

```python
import h5py
with h5py.File("spikes.h5") as f:
    population = next(iter(f["spikes"].keys()))  # don't hardcode a population name
    spike_times = f[f"spikes/{population}/timestamps"][:]
    spike_nodes = f[f"spikes/{population}/node_ids"][:]
with h5py.File("soma_voltage.h5") as f:
    population = next(iter(f["report"].keys()))
    voltage = f[f"report/{population}/data"][:]
    t_start, t_stop, dt = f[f"report/{population}/mapping/time"][:]
```

For structured access instead of raw HDF5 indexing (filtering by population/node IDs/time window, or built-in plotting), `bluepysnap` provides `SpikeReport`/`PopulationSpikeReport` (`bluepysnap/spike_report.py`) and `CompartmentReport`/`SomaReport` (`bluepysnap/frame_report.py`) on top of the same files — worth reaching for once analysis gets more involved than a couple of array slices.

What you do with these arrays (plotting, statistics) is presentation/analysis, not platform mechanics — see [[disease-modeling]] or the task at hand for that.
