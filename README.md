# obi-skills

Agent Skills for the Open Brain Institute (OBI) platform — reusable instructions that teach AI agents how to authenticate, link results, keep scientific logbooks, and drive OBI APIs (data integration, circuit simulation, single-cell / ion-channel modeling, skeletonization, visualization, and related workflows).

Skills follow the [Agent Skills](https://agentskills.io/) format and live under [`skills/`](./skills/). Install or symlink them into your agent’s skills directory (e.g. `.cursor/skills/`, `.claude/skills/`, `.kiro/skills/`), or point your tool at this folder.

| Skill | Purpose |
| --- | --- |
| [`build-synaptome`](./skills/build-synaptome/SKILL.md) | Place synaptic models on an ME-model → single-neuron synaptome circuit |
| [`chat-obi-sandbox-bridge`](./skills/chat-obi-sandbox-bridge/SKILL.md) | Move files between the OBI sandbox and the user, in any AI client |
| [`circuit-customization`](./skills/circuit-customization/SKILL.md) | Derive a customized circuit from a parent by uploading override files |
| [`circuit-extraction`](./skills/circuit-extraction/SKILL.md) | Extract a simulatable sub-circuit from a larger SONATA circuit |
| [`connect-obi`](./skills/connect-obi/SKILL.md) | Sign in to OBI and verify access to a Virtual Lab project |
| [`connectivity-matrix-extraction`](./skills/connectivity-matrix-extraction/SKILL.md) | Extract a ConnectomeUtilities connectivity matrix from a circuit (in-sandbox) |
| [`data-integration-api`](./skills/data-integration-api/SKILL.md) | Ingest morphologies, circuits (incl. modifying and registering them), and metadata via obi-one |
| [`disease-modeling`](./skills/disease-modeling/SKILL.md) | End-to-end disease / condition modeling on a microcircuit |
| [`emodel-building`](./skills/emodel-building/SKILL.md) | Build e-models: e-feature extraction + BluePyEModel optimization |
| [`em-synapse-mapping`](./skills/em-synapse-mapping/SKILL.md) | Map EM-reconstructed afferent synapses onto morphologies → circuit |
| [`ephys-efeature-extraction`](./skills/ephys-efeature-extraction/SKILL.md) | Compute eFEL e-feature metrics from an intracellular recording |
| [`ion-channel-api`](./skills/ion-channel-api/SKILL.md) | Fit and simulate ion channel models |
| [`morphology-with-spines`](./skills/morphology-with-spines/SKILL.md) | Load & analyze spiny morphologies from a CellMorphology or a segmented-spines Circuit (entitysdk / bluepysnap + morph-spines + ConnectomeUtilities) |
| [`ngv-metabolism`](./skills/ngv-metabolism/SKILL.md) | Run the NGV unit metabolism model and plot neuronal ATP |
| [`obi-circuit-simulation`](./skills/obi-circuit-simulation/SKILL.md) | SONATA circuit download (staging) and simulation |
| [`obi-links`](./skills/obi-links/SKILL.md) | Hyperlink entities, sandbox paths, and launched jobs |
| [`obi-logbook`](./skills/obi-logbook/SKILL.md) | Scientific logbook convention for OBI workflows |
| [`obi-sandbox`](./skills/obi-sandbox/SKILL.md) | Sandboxes, kernels, sizing, startup, timeouts, and background jobs |
| [`obi-sandbox-auth`](./skills/obi-sandbox-auth/SKILL.md) | Auth-manager token exchange and offline consent |
| [`parameter-scan`](./skills/parameter-scan/SKILL.md) | Shared parameter-scan model behind every obi-one scan-config workflow |
| [`single-cell-simulation-api`](./skills/single-cell-simulation-api/SKILL.md) | ME-model building and single-neuron simulation |
| [`skeletonization-api`](./skills/skeletonization-api/SKILL.md) | Skeletonization campaigns via obi-one / EntityCore |
| [`synapse-parameterization`](./skills/synapse-parameterization/SKILL.md) | Assign synaptic physiology to a circuit's connections |
| [`synaptome-simulation-api`](./skills/synaptome-simulation-api/SKILL.md) | Simulate a single-neuron synaptome (ME-model with synapses) circuit |
| [`virtual-lab-manager-api`](./skills/virtual-lab-manager-api/SKILL.md) | Virtual labs, projects, and credits |

Example install with the skills CLI (if you use it):

```bash
npx skills add openbraininstitute/obi-skills
```

# Sign-in and data

The plugin is a client for your own OBI account. It contains instructions (Markdown) and one connection, to OBI's hosted MCP server. It has no hooks, scripts or programs that run on your computer.

| What | Where it goes |
| --- | --- |
| Sign-in | You sign in on OBI's own page with OAuth (client ID `obi-mcp`). The plugin never asks for a password or API key. |
| Your requests to OBI tools | OBI's MCP server at `cell-a.openbraininstitute.org`, with your account's permissions |
| Code, files, results and logbooks | Your OBI sandbox and project. Models and results you register are stored in the project you are working in. |
| Files moved between the chat and OBI | OBI's file host, `jupyterhub.openbrainplatform.com`, through a link for one file that expires after about five minutes. Only files used in your task are moved. |
| Literature and documentation searches | The search tools of your AI assistant, and the `context7` documentation server if you have connected it. These are not OBI services. |
| Missing Python packages | Installed inside the OBI sandbox from PyPI or OBI's GitHub repositories |

**Access tokens.** OBI gives its sandbox an access token that lasts one hour. The skills exchange it for a login stored by OBI's authentication service, so that longer work can continue. The tokens and the ID of the stored login are used inside the sandbox. The skills tell the assistant never to print them in the conversation or write them to a file or logbook.

**Long-lived access.** Circuit simulations of more than 20 neurons in NEURON, and e-model optimization, run on OBI's cluster and can outlast your login. Before the first one, you are asked to allow offline access on OBI's sign-in page. The assistant cannot do this for you. You can review and remove the access you have granted under Applications in your [OBI account page](https://cell-a.openbraininstitute.org/auth/realms/SBO/account).

**Credits.** Simulations and other jobs use the credits of your OBI project. The skills tell the assistant to show you the estimated cost and wait for your go-ahead before every launch.

See OBI's [privacy policy](https://www.openbraininstitute.org/privacy) and [terms](https://www.openbraininstitute.org/terms).

# Google Antigravity and Gemini CLI

Install from [`openbraininstitute/obi-skills-antigravity`](https://github.com/openbraininstitute/obi-skills-antigravity), which packages these skills for both.

# Claude plugin

The `open-brain-institute` plugin bundles all skills above with the production OBI MCP server, registered as `obi` (`https://cell-a.openbraininstitute.org/api/agent-ts/mcp`). (You may also see this server called `neuroagent`; it is the same server.) The plugin is distributed through this repository, which doubles as a plugin marketplace named `obi`.

## Install in Claude Code

```
/plugin marketplace add openbraininstitute/obi-skills
/plugin install open-brain-institute@obi
```

Or in one step: `/plugin install open-brain-institute --marketplace openbraininstitute/obi-skills`. Skills then appear as `/open-brain-institute:<skill>`, e.g. `/open-brain-institute:obi-logbook`.

## Install in Claude Desktop / Cowork

1. Open **Customize** in the sidebar and select **Plugins**.
2. Select **Add marketplace** and enter `openbraininstitute/obi-skills`.
3. Find **Open Brain Institute** in the list and click **Install**.
4. Open the installed plugin, go to its **Connectors** tab, and connect `obi`. Installing does not sign you in. Sign-in opens in your browser.

## Updating

Third-party marketplaces do not auto-update by default.

- **Claude Code:** run `/plugin`, open the **Marketplaces** tab, select `obi`, and choose **Update marketplace** (or **Enable auto-update**).
- **Claude Desktop / Cowork:** select **Check for updates** on the marketplace, or turn on **Sync automatically**.

## Maintainers

Whenever a skill or the MCP config changes, bump `version` in [`.claude-plugin/plugin.json`](./.claude-plugin/plugin.json) in the same PR; installed copies are cached by version. Keep the plugin name `open-brain-institute` so an update replaces the old version instead of adding a second plugin.

Use the same version in the root `plugin.json` (the OpenAI package).

Keep files for other AI tools out of this repository: the Claude plugin directory refuses a version that contains file types or settings files it does not accept. The Google files live in [`obi-skills-antigravity`](https://github.com/openbraininstitute/obi-skills-antigravity), which copies the skills and version from `main` every hour.

Keep the body of each `SKILL.md` (everything after the frontmatter) under 24,000 bytes: Google Antigravity ignores the rest. Move detail into `skills/<name>/references/*.md`, and say in `SKILL.md` when to read it. The sync to `obi-skills-antigravity` stops if a skill is over the limit.

To test a branch before merging, run `claude --plugin-dir .` from a checkout, or `/plugin marketplace add openbraininstitute/obi-skills#<branch>`.

## Public OpenAI package

From the repository root, build the ZIP with Git.

```sh
mkdir -p dist
git archive --format=zip -o dist/open-brain-institute.zip HEAD -- \
  plugin.json mcp.json LICENSE assets \
  ':(glob)skills/*/SKILL.md' ':(glob)skills/*/references/*.md'
```

This builds `dist/open-brain-institute.zip` from **committed files at HEAD**. The ZIP contains the portable manifests, license, shared skill guides and references, and the OBI icon from `assets/`. The root `mcp.json` declares the production endpoint with Streamable HTTP. The package uses the repository's plugin name and release version. Keep the version in `plugin.json` in sync with the Claude manifest.

### Before directory submission

- **Publisher and availability.** OBI must select its verified publisher identity, confirm supported countries, and declare any payments, including where they occur.
- **Policy coverage.** The listing links to OBI's published contact, privacy, and terms pages. Confirm coverage of sign-in, data sent through ChatGPT and MCP, research files, and sandbox storage and deletion.
- **Reviewer access and evidence.** Prepare a dedicated account and project with sample data. Verify five positive and three negative cases against the submitted tools and record a reviewer-accessible walkthrough. The example prompts in the manifest describe workflows. Review credentials belong in the portal's secure fields.
- **Connection and portal checks.** Configure OAuth in the portal with the existing public client ID `obi-mcp` from `.mcp.json` and the scopes advertised by the endpoint (`openid profile email`). Verify domain ownership, the OpenAI redirect, a read-only project lookup, tool annotations and scans, and the imported listing. Complete the required attestations before submitting.

# Licence

Licensed under the Apache License, Version 2.0. See [LICENSE](./LICENSE).

# Acknowledgements

Copyright © 2025-2026 Open Brain Institute
