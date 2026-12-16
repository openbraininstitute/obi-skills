# Mesh and metrics endpoints for morphologies

> Part of [data-integration-api](../SKILL.md). Not needed for a new morphology: its Step 2 does all of this in one call.

### Step 3: Generate a 3D Mesh from the Morphology

**Endpoint:** `POST /declared/convert-morphology-to-registered-mesh/{cell_morphology_id}`

Converts the SWC asset on an existing `cell-morphology` entity to an annotated GLB mesh and uploads it as a new asset.

**Response:**
```json
{
  "asset_id": "<glb-asset-uuid>",
  "status": "success"
}
```

**Errors:**
- 404 — Morphology not found
- 409 — GLB asset already exists
- 422 — No SWC asset on the morphology

### Step 4: Compute and Register Morphology Metrics

**Endpoint:** `POST /declared/neuron-morphology-metrics/{cell_morphology_id}/register`

Computes morphology metrics (neurite lengths, branching, etc.) and registers them as a measurement entity linked to the morphology.

**Response:**
```json
{
  "measurement_entity_id": "<uuid>",
  "measurement_kinds": [...],
  "status": "success"
}
```

### Optional: Preview Metrics Without Registering

**Endpoint:** `GET /declared/neuron-morphology-metrics/{cell_morphology_id}/measurement-kinds?morphology_format=swc`

Returns the computed measurement kinds without persisting anything.

### Optional: Get Morphology Metrics (after registration)

**Endpoint:** `GET /declared/neuron-morphology-metrics/{cell_morphology_id}`

Returns the computed metrics for a morphology.
