# Listing, staging and downloading circuits

> Part of [obi-circuit-simulation](../SKILL.md). Prefer staging to downloading whenever the asset store is mounted, as it is in the OBI sandbox.

### List/filter circuits

Filter server-side by name pattern and size rather than pulling everything and filtering client-side. The `size` field in asset metadata is unreliable (`-1` or `0` for many circuits even when a real file exists) — don't use it to pre-screen; sort/filter by `number_neurons` instead. To simulate a NEURON circuit, stay within the [300,000-neuron limit](../SKILL.md#configuring-and-running-a-simulation-obi-one).

```python
import os, requests

token = os.environ.get("OBI_ACCESS_TOKEN", "")
vlab = os.environ.get("OBI_VLAB_ID", "")
project = os.environ.get("OBI_PROJECT_ID", "")
headers = {
    "Authorization": f"Bearer {token}",
    "virtual-lab-id": vlab,
    "project-id": project,
}
env = os.environ.get("OBI_ENVIRONMENT", "staging")
# Use the cell-a API host. The bare openbraininstitute.org domain 302-redirects to www.,
# and requests drops the Authorization header on that redirect → 401.
host = f"https://{'staging.' if env == 'staging' else ''}cell-a.openbraininstitute.org"
base = f"{host}/api/entitycore"

# Filter server-side for what THIS task actually needs — brain region, scale, name pattern —
# don't default to a specific circuit name/family just because it's familiar or was used before.
# Pick filters from the user's request and/or a quick browse of what's available; number_neurons
# is a reasonable knob for "small enough to iterate quickly" but should stay in the low tens, not a fixed circuit.
resp = requests.get(f"{base}/circuit", headers=headers, params={
    "name__ilike": "%<PATTERN_RELEVANT_TO_THIS_TASK>%",  # e.g. a brain region or circuit family from the user's ask
    "number_neurons__lte": 20,
    "page_size": 20,
})
circuits = resp.json().get("data", [])
for c in circuits:
    gz = next((a for a in c.get("assets", []) if a.get("path") in ("circuit.tar.gz", "circuit.gz") and not a.get("is_directory")), None)
    if gz:
        print(f"{c['name']}  neurons={c.get('number_neurons')}  circuit_id={c['id']}  asset_id={gz['id']}")
```

### Staging a circuit (preferred)

This is the default way to materialise a circuit on the OBI sandbox. `stage_circuit` resolves the `sonata_circuit` directory asset and writes a ready-to-use circuit tree (returning the `circuit_config.json` path) **without downloading** when a `LocalAssetStore` is configured — it symlinks each file from the mounted `/data` bucket. That sidesteps the exact problem that makes the raw directory asset unusable over HTTP (an unbounded S3 prefix that times out): staging never enumerates it over the network, it stats and links the local mount. Cost is independent of circuit size.

```python
import os
from pathlib import Path
import entitysdk
from entitysdk.client import Client
from entitysdk.token_manager import TokenFromEnv
from entitysdk.common import ProjectContext
from entitysdk import models
from entitysdk.staging import stage_circuit

client = Client(
    token_manager=TokenFromEnv("OBI_ACCESS_TOKEN"),
    project_context=ProjectContext(
        virtual_lab_id=os.environ["OBI_VLAB_ID"],
        project_id=os.environ["OBI_PROJECT_ID"],
    ),
    environment=os.environ.get("OBI_ENVIRONMENT", "staging"),
    # The mounted entitycore bucket — this is what turns staging into a symlink
    # instead of a download. Without it, stage_circuit still works but falls back
    # to a real download (strategy link_or_download).
    local_store=entitysdk.LocalAssetStore(prefix="/data"),
)

circuit = client.get_entity(entity_id="<CIRCUIT_ID>", entity_type=models.Circuit)
circuit_config_path = stage_circuit(
    client,
    model=circuit,
    output_dir=Path("<LOCAL_DIR>/circuit"),
)
# circuit_config_path -> <LOCAL_DIR>/circuit/circuit_config.json, ready for bluecellulab / Neurodamus.
```

Inspect the staged tree before assuming file layout — it varies by circuit. For single-neuron circuits, the key file is typically a `.hoc` biophysical model under `components/biophysical_neuron_models/`. Because staged files may be symlinks into the read-only mount, **copy any file you intend to edit** before modifying it (see "Modifying a circuit" in [[data-integration-api]]).

### Download `circuit.tar.gz` — fallback when no local store is mounted

Use this only when staging is not available (e.g. a local script with network-only access and no mounted `/data` bucket). **If you do download, always take the archive asset (`circuit.tar.gz`; `circuit.gz` on some older circuits) — never the `sonata_circuit` directory asset.** The directory is an unbounded S3 prefix that will time out; the archive is a single file. The download endpoint returns a 307 redirect to a signed S3 URL — follow it (most HTTP clients do this by default with `allow_redirects=True`).

```python
circuit_id = "<CIRCUIT_ID>"
asset_id   = "<circuit.tar.gz ASSET_ID>"
out_path   = "<LOCAL_PATH>/circuit.tar.gz"

resp = requests.get(
    f"{base}/circuit/{circuit_id}/assets/{asset_id}/download",
    headers=headers, allow_redirects=True, stream=True
)
resp.raise_for_status()
with open(out_path, "wb") as f:
    for chunk in resp.iter_content(chunk_size=65536):
        f.write(chunk)
```

Then extract with `tar -xzf circuit.tar.gz -C <dest>/` and inspect the extracted tree before assuming file layout — it varies by circuit. For single-neuron circuits, the key file is typically a `.hoc` biophysical model under `components/biophysical_neuron_models/`.
