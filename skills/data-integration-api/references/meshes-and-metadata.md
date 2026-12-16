# Registering meshes, subjects, contributors and publications

> Part of [data-integration-api](../SKILL.md). Endpoints are relative to the obi-one base URL given there.

## EM Cell Mesh Registration

### Upload a Mesh to an Existing Entity

**Endpoint:** `POST /declared/{entity_id}/register-mesh`

**Content-Type:** `multipart/form-data`

| Field | Type | Description |
|-------|------|-------------|
| `file` | file | GLB mesh file |
| `lod_mesh_format` | string | Source format for LOD generation (default: "obj") |

**Response:**
```json
{
  "entity_id": "<uuid>",
  "glb_asset_id": "<uuid>",
  "task_job_id": "<uuid>",
  "status": "pending"
}
```

Automatically triggers an async LOD (Level of Detail) generation job.

### Generate LOD from Existing Mesh

**Endpoint:** `POST /declared/{entity_id}/generate-lod`

Triggers LOD generation for an entity that already has a mesh asset. Prefers OBJ; falls back to GLB.

## Metadata Registration

### Contributors (Persons & Organizations)

**Look up:** `GET /declared/contributor?identifier=<orcid-or-ror-url>`

Resolves metadata from ORCID (persons) or ROR (organizations). Returns whether already registered.

**Register:** `POST /declared/contributor?identifier=<orcid-or-ror-url>`

Creates the person/organization entity from the resolved metadata.

**Identifier formats:**
- ORCID: `https://orcid.org/0000-0002-1234-5678`
- ROR: `https://ror.org/03yrm5c26`

**Response (person):**
```json
{
  "id": "<uuid>",
  "pref_label": "Jean-Denis Courcol",
  "given_name": "Jean-Denis",
  "family_name": "Courcol",
  "orcid": "https://orcid.org/..."
}
```

### Subjects (Species/Strain)

**Search:** `GET /declared/subject?name=<name>`

**Register:** `POST /declared/subject`

```json
{
  "name": "Average Rat",
  "description": "Average adult Wistar rat",
  "sex": "male",
  "weight": 300.0,
  "age_value": 7776000,
  "age_period": "postnatal",
  "species_id": "<species-uuid>",
  "strain_id": "<strain-uuid>"
}
```

**Required:** `name`, `description`, `species_id`, `sex`, `age_value`, `age_period`. `strain_id` and `weight` are optional.

> **`age_value` is a duration, not a plain number of days.** The underlying model is a `timedelta` (EntityCore's `SubjectUserUpdate` types it as an ISO-8601 `duration` string), and obi-one's schema exposes it as a bare `number` — which is interpreted as **seconds**. So a 90-day-old rat is `7776000` (90 × 86400), *not* `90`. Passing `90` will not fail validation; it will silently register a 90-second-old animal. Convert explicitly, and state the age in the logbook in the units a reader expects.

**Other fields:** `weight` is in **grams**. `age_min` / `age_max` exist on the entity for expressing an age range instead of a point value.

**Note:** Duplicate detection normalizes names (case-insensitive, strips punctuation).

### Publications

**Register:** `POST /declared/publication/register`

```json
{
  "DOI": "10.1038/s41586-024-07487-2"
}
```

Fetches metadata (title, authors, year, abstract) from Crossref and creates the entity. Returns 409 if already registered.
