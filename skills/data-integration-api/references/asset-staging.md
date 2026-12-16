# Staging assets instead of downloading them

> Part of [data-integration-api](../SKILL.md). Read when fetching circuits or other large assets.

Sending raw HTTP requests directly to EntityCore is also fine for reads/simple writes. Prefer `entitysdk` for two reasons:

1. **Path-staging** — when the operation needs to resolve an asset that lives on a given filesystem, or correctly set circuit paths inside simulation configs, `entitysdk`'s [`staging`](https://github.com/openbraininstitute/entitysdk/tree/main/src/entitysdk/staging) module (`stage_circuit`, `stage_simulation`, `stage_simulation_result`, `stage_sonata_from_memodel`) handles that.
2. **Faster asset downloads in the OBI sandbox** — the sandbox has the entitycore private S3 bucket mounted locally at `/data/aws_s3_internal/private/<vlab_id>/<project_id>/assets/...`. A raw `requests.get(.../download)` always goes over the network regardless. `entitysdk`'s `fetch_*` methods (default strategy `local_or_download`) and `stage_*` methods (which call `fetch_*` internally) check that local mount first — a plain filesystem stat — and only fall back to a real download if the asset isn't there. This only works if the client is configured with a local store:
   ```python
   local_store = entitysdk.LocalAssetStore(prefix="/data")
   client = entitysdk.Client(local_store=local_store, token_manager=..., project_context=...)
   ```
   Without this, `entitysdk`'s own `download_*` methods (strategy `download_only`) get no benefit over raw HTTP either — the speedup is specific to `fetch_*`/`stage_*` + a configured `LocalAssetStore`, not `entitysdk` in general. (Source: `openbraininstitute/prod-platform-architecture#219`.)

   **Decision rule — stage over download:** with a `LocalAssetStore` configured, reach for a `stage_*` helper (or `fetch_*`) first and treat `download_*`/raw `requests.get(.../download)` as the fallback for when no local store is mounted. The `FetchFileStrategy` enum captures the spectrum: `link_or_download` (staging default — symlink from the mount, else download), `copy_or_download`, down to `download_only` (what `download_*` forces). The larger the entity, the more this matters: a circuit's `sonata_circuit` directory is effectively un-downloadable over plain HTTP (unbounded S3 prefix, times out), but `stage_circuit` resolves it as cheap symlinks regardless of size. So for circuits specifically, staging isn't just faster — it's the only reliable way to get the full SONATA tree.
