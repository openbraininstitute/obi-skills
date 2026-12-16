# Checking the OpenAPI specs

> Part of [obi-circuit-simulation](../SKILL.md). Read when an endpoint is unfamiliar or a request fails with an unhelpful error.

**OpenAPI specs — consult before guessing.** Both obi-one and EntityCore expose a machine-readable OpenAPI spec. Before constructing a request body for an unfamiliar endpoint, or after any request fails with an unhelpful error (422, 500, wrong param names), fetch the relevant spec and grep it. This eliminates trial-and-error on query params, schema type names, and request body shapes.
```python
import requests, os, json
env = os.environ.get("OBI_ENVIRONMENT", "staging")
host = "https://staging.cell-a.openbraininstitute.org" if env == "staging" else "https://cell-a.openbraininstitute.org"
specs = {
    "entitycore": f"{host}/api/entitycore/openapi.json",
    "obi-one":    f"{host}/api/obi-one/openapi.json",
}
for name, url in specs.items():
    r = requests.get(url)
    path = f"/tmp/{name}-openapi.json"
    with open(path, "w") as f:
        json.dump(r.json(), f)
    print(f"{name}: {len(r.json().get('paths', {}))} paths → {path}")
```
Then grep locally: `grep -i "neuron_set\|simulation_id\|ConstantCurrent" /tmp/obi-one-openapi.json | head -40`
Useful patterns: `components.schemas` for type names and field nullability; endpoint `.parameters` for query param names; `.requestBody` for request shape.
