---
id: connectors
title: Connectors & models
description: Connect an account, API or local engine.
section: Getting started
parent: start
order: 3
revision: 3
---


1. Open Settings → Connectors. Enable the integration and configure its model, executable or endpoint.
2. For a native CLI, install it and authenticate with the provider. For an API, enter the key in the dedicated field.
3. Check the connection, refresh its model catalogue if needed, then choose the connector and model in the composer.

| Connector | Behaviour |
| --- | --- |
| Codex | App Server, native sessions, streaming and supported tool approvals. |
| Claude Code | Local CLI/SDK; sessions are separate from Claude Desktop. CLI is an optional download. |
| OpenCode | Local server; approved file tools, with shell/delegation restricted by this adapter. |
| OpenAI · API / Claude · API | CyMCPSDK uses your API key for Responses or Messages. Stream replies, send images, use agent tools, resume local history and compact context without a CLI. |
| OpenRouter | API key and model required; chat-completions adapter. |
| Ollama / CyAI local | Local generation. CyAI local uses a downloaded llama.cpp runtime and GGUF model. |
| Other native adapters | Command Code, CodeBuddy, Antigravity and Devin need their own CLI setup. Antigravity and Devin do not prepare orchestrator plans in this integration. |

```callout
{"type": "info", "title": "Keep in mind", "body": "Installed or configured does not mean verified. API use is billed to the API account/project. Eligible plans can provide credits after the benefit is activated; use a key from the receiving API project. Quotas, available models and reasoning/speed settings depend on the provider."}
```


[Open connectors](doc:connectors?app-settings=connectors)

## Direct API options {#direct-api}

Open Settings → Connectors → **OpenAI · API** or **Claude · API** → Configure. Enter your API key, choose an API model and set maximum output tokens. Optional reasoning effort must be supported by that model. OpenAI project/organization fields select the account context for the key; they do not activate credits. Use the provider's [API billing](https://platform.openai.com/settings/organization/billing/overview) or [Claude Console](https://platform.claude.com/) to manage credit grants and balance. Ordinary model responses do not supply a remaining balance, so CyAI does not invent one.

**Resume API context** keeps the protocol history in the existing local database, isolated per conversation, model, task and working directory. Selecting messages manually, changing the model/account scope or essential system instructions rebuilds a fresh context. API blocks are not native Codex/Claude Code sessions and cannot be opened with a CLI resume command. Existing CLI connections remain available separately.

**Automatic compaction** is on by default. The threshold targets 75% of the known model window and reserves space for the reply and tools. Provider limits may adjust the effective threshold. When native compaction is unavailable, the gauge may show a local resume summary.

Open the **context gauge** in chat to set a percentage or token threshold, turn off automatic compaction or compact manually. Chat shows token counts before and after compaction, the share of the window freed and the estimated cost in USD when available. The total request cost may include other operations.

Returned compaction blocks, signatures, reasoning items and message phases are retained for the next request. Additional API system instructions and current project instructions are sent separately from the compactable history. Compaction can lose details and consumes API tokens. Logs show compaction events; usage includes reported compaction iterations and tool-loop requests, with current context shown separately from cumulative consumption.

API agents can search code, apply patches, use Git, run Python scripts or PowerShell commands and launch tests. Tool permissions and task restrictions still apply. Check your rates and spending limits before starting a mission.

References: [OpenAI API credit eligibility](https://developers.openai.com/api/docs/guides/chatgpt-api-credits), [OpenAI compaction](https://developers.openai.com/api/docs/guides/compaction), [Claude threshold compaction](https://platform.claude.com/docs/en/build-with-claude/compaction-threshold).

## Related chapters {#related}

- [Local models & memory](doc:local-models)
- [Permissions & launch decisions](doc:permissions)
- [Logs, resources & usage](doc:diagnostics)
