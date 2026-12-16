---
name: chat-obi-sandbox-bridge
description: Transfer user uploads to the OBI sandbox or deliver OBI results as files, plots, or downloads. Use when an OBI workflow needs to move files between the OBI sandbox and the user, in any AI client. Select the matching guide before transferring bytes.
license: Apache-2.0
---

# OBI sandbox file transfers

This skill works in any AI client connected to the OBI MCP server. Pick the guide that matches the available tools before transferring any bytes:

- **Default, any client** — follow [the file-transfer guide](references/openai.md). Check the host's available tools and use its supported file delivery route.
- **Exception: `bash_tool`, `create_file`, and `present_files` are all available** (Claude Chat) — follow [the Claude Chat guide](references/claude-chat.md), which has exact steps for those tools.

If unsure, inspect the tool list. Without `present_files`, use the default guide.

> **Related generic skills:** [[obi-links]] — every bridged file should also reach the user as a link into JupyterLab. [[obi-logbook]] for the topic-directory convention every sandbox path assumes.
