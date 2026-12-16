# Path distances along the dendrite

> Part of [morphology-with-spines](../SKILL.md). `m` is the morphology loaded in its Step 4.

### Path distances (spine↔spine, spine↔soma)

Path distances **along the dendritic tree** — between two spines, or from a spine to the soma — are computed with the **`conntility.subcellular.MorphologyPathDistanceCalculator`** class from the [ConnectomeUtilities](https://github.com/openbraininstitute/ConnectomeUtilities) package. This is a graph/tree distance along the neurite, not the straight-line Euclidean distance between spine positions.

Instantiate the calculator with the **plain neuron morphology** (a `morphio.Morphology` — the neurite skeleton of the loaded morphology). This can be constructed from the `.morphology` property of the morphology with spines using `.to_morphio()`. The spine table's placement columns are exactly the input format `path_distances` expects, so you feed it **rows of the spine table** directly.

```python
import pandas as pd
from conntility.subcellular import MorphologyPathDistanceCalculator

# `m` is the morphology-with-spines that is to be analyzed
morph = m.morphology.to_morphio()
calc = MorphologyPathDistanceCalculator(morph)

# Rows of the spine table locate each spine on the arbor via
# afferent_section_id / afferent_segment_id / afferent_segment_offset —
# the column names path_distances() reads by default.
spine_locs = m.spines.spine_table   # confirm accessor name in-session

# Pairwise path distances between all spines → 2-D numpy array (n_spines × n_spines)
d_spine_spine = calc.path_distances(spine_locs)

# Path distance from each spine to the SOMA.
# The soma is represented as a one-row DataFrame at the soma point:
soma = pd.DataFrame({
    "afferent_section_id": [0],
    "afferent_segment_id": [0],
    "afferent_segment_offset": [0.0],
})
d_spine_soma = calc.path_distances(spine_locs, soma)   # shape (n_spines, 1)
```

Notes:
- **Section id is base-1**: `afferent_section_id = 0` is the soma, `1` is the first real section. That is why the soma row uses section/segment `0` and offset `0.0`; the soma is treated as a point, so path distance is measured as if from the root of a root section.
- `path_distances(locs_from, locs_to=None)` is **pairwise within `locs_from`** when `locs_to` is omitted, and **cross** between the two sets otherwise (`spines → soma` here). It returns a 2-D `numpy` array; index it with the row order of the input frames.
- The default column names (`afferent_section_id`, `afferent_segment_id`, `afferent_segment_offset`) match both the spine table and bluepysnap afferent-synapse output, so no `str_*` overrides are needed. Override them only if your frame uses different names.
- Building the calculator precomputes section-to-section tables; it pays off when looking up many distances on **one** morphology. Reinstantiate per neuron for a multi-neuron file.
- ConnectomeUtilities also exposes `calc.nearest_neighbor_distances(...)` for clustering analyses of grouped locations (e.g. spines by type), with optional random-control normalization.

Install if missing: `pip install git+https://github.com/openbraininstitute/ConnectomeUtilities` (or the packaged `connectome-utilities`/`conntility` distribution available in your environment).
