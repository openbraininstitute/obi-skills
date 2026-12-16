# Simulating an ME model in the sandbox with bluecellulab

> Part of [single-cell-simulation-api](../SKILL.md). "Part" numbers and "Working directory" refer to that file.

## Part 4: Sandbox Simulation with bluecellulab

Simulate the ME model directly in the Python sandbox with bluecellulab when you need something the scan config cannot express (custom protocols, access to NEURON sections). Nothing is registered and there is no activity: results stay in the sandbox. This is not the route for a failed launch; for that, see [[parameter-scan]] → "When /task/launch returns 500".

### Step 1: Stage the ME model (verified on production, 2026-12-08)

```python
import os, subprocess
from pathlib import Path
from entitysdk.client import Client
from entitysdk.common import ProjectContext
from entitysdk.models import MEModel
from entitysdk.staging.memodel import stage_sonata_from_memodel

me_dir = Path("/home/jovyan/<topic>/me-model")   # not /tmp — see "Working directory"
me_dir.mkdir(parents=True, exist_ok=True)

# Client() with no arguments raises TypeError: token_manager is required.
client = Client(
    api_url="https://cell-a.openbraininstitute.org/api/entitycore",  # staging: https://staging.cell-a.openbraininstitute.org/api/entitycore
    project_context=ProjectContext(
        virtual_lab_id=os.environ["OBI_VLAB_ID"], project_id=os.environ["OBI_PROJECT_ID"]
    ),
    token_manager=os.environ["OBI_ACCESS_TOKEN"],
)
memodel = client.get_entity(entity_id="<memodel-uuid>", entity_type=MEModel)
stage_sonata_from_memodel(client=client, memodel=memodel, output_dir=me_dir)

# The mechanisms arrive as uncompiled .mod files: compile them once, together with
# bluecellulab's helper MODs. It prints the path of the compiled libnrnmech.
subprocess.run(["bluecellulab", "compile-mods",
                "--input-dir", str(me_dir / "mechanisms"),
                "--output-dir", str(me_dir),
                "--with-internal-mods"], check=True)
```

Staging writes only a SONATA **circuit**: `circuit_config.json`, `node_sets.json`, `All/nodes.h5` (population `All`), `hocs/<emodel>.hoc`, `morphologies/{swc,asc,h5}/` and `mechanisms/*.mod`. There is **no simulation config**, so `CircuitSimulation` cannot load it as is; build the cell from the hoc template and morphology instead (Step 2).

### Step 2: Simulate

Run the script as its own background process with `me-model/` as working directory, so NEURON picks up the compiled mechanisms and the run is not cut off by the ~30 s tool-call limit. Start it from execute-python with `Popen` (a plain `nohup … &` from execute-shell is killed when the call returns; see [[virtual-lab-manager-api]]):

```python
import subprocess
topic = "/home/jovyan/<topic>"
log = f"{topic}/results/<run>/run.log"   # create results/<run>/ first
subprocess.Popen(["python", f"{topic}/code/run_bcl.py"], cwd=f"{topic}/me-model",
                 stdout=open(log, "w"), stderr=subprocess.STDOUT, start_new_session=True)
```

```python
# /home/jovyan/<topic>/code/run_bcl.py
from pathlib import Path
import h5py
import numpy as np
from bluecellulab import Cell, EmodelProperties, Simulation
from bluecellulab.simulation.neuron_globals import NeuronGlobals

me = Path("/home/jovyan/<topic>/me-model")
out = Path("/home/jovyan/<topic>/results/<run>")

hoc = next((me / "hocs").glob("*.hoc"))
morph = next((me / "morphologies/asc").glob("*.asc"))

# Staged templates are "v6": init(gid, morphology_dir, morphology_name), which needs
# the calibrated currents. Read them from the staged SONATA nodes file.
with h5py.File(me / "All/nodes.h5") as f:
    dp = f["nodes/All/0/dynamics_params"]
    props = EmodelProperties(threshold_current=float(dp["threshold_current"][0]),
                             holding_current=float(dp["holding_current"][0]))
cell = Cell(str(hoc), str(morph), template_format="v6", emodel_properties=props)

# bluecellulab starts at -65 mV and Simulation.run takes no v_init: set it here.
NeuronGlobals.get_instance().v_init = -80.0

cell.add_step(start_time=200.0, stop_time=800.0, level=2 * props.threshold_current)   # nA

sim = Simulation()
sim.add_cell(cell)
sim.run(1000.0, cvode=False, dt=0.025)   # cvode defaults to True; pass False for a fixed step

t, v = cell.get_time(), cell.get_soma_voltage()
np.savez(out / "soma_v.npz", t=t, v=v)
print("spikes:", int(np.sum(np.diff((v > -20).astype(int)) == 1)))
```

`Cell(str(hoc), str(morph))` alone fails with `hoc_execerror: init not enough arguments`, and `template_format="v6"` without `emodel_properties` fails with "EmodelProperties must be provided for v6 template". Set the step relative to the threshold current: a fixed amplitude such as 0.2 nA can be below threshold and give no spikes.

The ME model's calibrated holding current (Part 1, Step 4) is not applied automatically: if it is non-zero, add it as a step covering the whole run.

Run end to end on production on 2026-12-09 (bluecellulab 2.6.114, NEURON 9.0.2). With `v_init` set, results match the platform (Part 3) within ~1 ms spike timing. For reference, C060110A5 + EM__sscxrat__cADpyr_L5TPC__0 at 0.5 nA gave rest −77 mV, first spike ~25 ms after step onset and ISIs ~42/98/139 ms, in both Part 3 and Part 4.

### Key bluecellulab API

| Method | Description |
|--------|-------------|
| `Cell(template_path, morphology_path, cell_id=None, record_dt=None, template_format="v5", emodel_properties=None)` | Construct a cell from a **hoc template + morphology file**. It takes neither a circuit config nor a `node_id`. |
| `CircuitSimulation(simulation_config, …)` | Loads a SONATA **simulation** config. Staging produces none, so it does not apply to a staged ME model. |
| `cell.add_step(start_time, stop_time, level, section=None, segx=0.5)` | Current clamp step (nA) |
| `cell.add_ramp(start_time, stop_time, start_level, stop_level, section=None, segx=0.5)` | Ramp injection |
| `cell.add_voltage_recording(section=None, segx=0.5, dt=None)` | Record voltage at another location |
| `sim.run(tstop, cvode=True, dt=0.025, …)` | Run simulation |
| `cell.get_time()` / `cell.get_soma_voltage()` | Time and soma voltage arrays (soma is always recorded) |
| `cell.get_voltage_recording(section=None, segx=0.5)` | Trace from `add_voltage_recording` |
