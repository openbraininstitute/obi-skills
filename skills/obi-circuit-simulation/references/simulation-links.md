# Links for campaigns, entities and files

> Part of [obi-circuit-simulation](../SKILL.md). Read when giving the user a link to a simulation or its files.

### Frontend links

Full rules in [[obi-links]]; this is the circuit/simulation specialisation of them. Nothing goes out as a bare UUID or a bare sandbox path.

To hand the user a link to view the simulation campaign in the web app instead of (or alongside) raw entity IDs:

```
https://{domain}/app/virtual-lab/{vlab_id}/{project_id}/data/view/small-microcircuit-simulation/{simulation_campaign_id}/overview
```

- `{domain}` — `staging.openbraininstitute.org` for staging, `www.openbraininstitute.org` for production. Must match whichever `OBI_ENVIRONMENT` was actually used for the API calls — don't hand out a staging link for something registered against production or vice versa.
- `{vlab_id}`, `{project_id}` — from `OBI_VLAB_ID`/`OBI_PROJECT_ID`.
- `{simulation_campaign_id}` — the **`SimulationCampaign` entity's id** (i.e. the `campaign_id` returned by `generate-grid`) — **not** the `Circuit` id. Verified the hard way: an earlier version of this doc assumed the trailing UUID was the circuit ID; it's actually the campaign ID from `generate-grid`.

For any *other* entity referenced along the way (`Circuit`, `MEModel`, `CellMorphology`, etc.) there's a simpler generic link that doesn't need the type/vlab/project path above — just the entity's own UUID:

```
https://{domain}/app/entity/{entity_id}
```

The frontend resolves this catch-all route to the correct type-specific detail page regardless of entity type. Prefer this whenever you have an entity ID but not (or don't need) the more specific `data/view/{type}/{id}/{section}` path — e.g. linking to the `Circuit` a campaign was built from.

#### Watching the launched campaign

The campaign also shows up on the workflows activity page, which is the natural "is it done yet?" link to hand over right after launching:

```
https://{domain}/app/virtual-lab/{vlab_id}/{project_id}/workflows?tactivity=simulate&ttype={simulation_type}
```

`{simulation_type}` follows the scale of the circuit being simulated: `single_neuron_circuit_simulation`, `paired_neuron_circuit_simulation`, `small_microcircuit_simulation`, `microcircuit_simulation`, `region_circuit_simulation`, `whole_brain_circuit_simulation`, or `me_model_circuit_simulation`. A circuit *extraction* campaign uses `?tactivity=extract&ttype=circuit_extraction_campaign` instead. Always send both parameters — with `ttype` alone the page stays on its default Build tab and lists nothing. The full table lives in [[obi-links]].

#### Files produced on the sandbox

Circuits, result files, and plots written under the topic directory open directly in JupyterLab:

```
https://{hub_host}/user/{username}/{server_id}/lab/tree/{absolute path, minus the leading slash}
```

Take it from the `download_url` returned by `{obi}:get-sandbox-download-url` — same URL with `/files/` swapped for `/lab/tree/` (`download_url.replace("/files/", "/lab/tree/", 1)`). The path keeps its `home/jovyan` prefix, since the Jupyter root is `/`. Link the containing directory when there are several files. The link is tied to the current sandbox instance, so hand it out in the reply and keep plain paths in the logbook. See [[obi-links]].
