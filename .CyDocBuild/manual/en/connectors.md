---
id: connectors
title: Connectors & models
description: Connect an account, API or local engine.
section: Getting started
parent: start
order: 3
revision: 2
---


1. Open Settings → Connectors. Enable the integration and configure its model, executable or endpoint.
2. For a native CLI, install it and authenticate with the provider. For an API, enter the key in the dedicated field.
3. Check the connection, refresh its model catalogue if needed, then choose the connector and model in the composer.

| Connector | Behaviour |
| --- | --- |
| Codex | App Server, native sessions, streaming and supported tool approvals. |
| Claude Code | Local CLI/SDK; sessions are separate from Claude Desktop. CLI is an optional download. |
| OpenCode | Local server; approved file tools, with shell/delegation restricted by this adapter. |
| OpenAI · API / Claude · API | Direct Responses / Messages requests with your API key. Streaming, images, scoped file tools, CyAI plugin tools, local resumable context and optional provider compaction. No CLI. |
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

**Automatic compaction** is opt-in. OpenAI uses Responses `context_management` with the threshold you supply; Claude uses the `compact-2026-01-12` beta and a threshold of at least 50,000 tokens (blank uses Claude's default). Support depends on the selected model. Provider errors are displayed without silently disabling compaction or retrying as a different billed mode.

Returned compaction blocks, signatures, reasoning items and message phases are retained for the next request. Additional API system instructions and current project instructions are sent separately from the compactable history. Compaction can lose details and consumes API tokens. Logs show compaction events; usage includes reported compaction iterations and tool-loop requests, with current context shown separately from cumulative consumption.

The direct adapters expose scoped file reading/listing/writing and the existing CyAI plugin/MCP gateway. Writes follow CyAI approvals; planning and tool-free evaluations keep their restrictions. Native CLI shell/sandbox features are not automatically provided by an API key. Interrupted streams do not execute partial tool calls; when an interrupted tool has no saved result, the resumed context reports that uncertainty rather than claiming success or repeating it silently.

References: [OpenAI API credit eligibility](https://developers.openai.com/api/docs/guides/chatgpt-api-credits), [OpenAI compaction](https://developers.openai.com/api/docs/guides/compaction), [Claude threshold compaction](https://platform.claude.com/docs/en/build-with-claude/compaction-threshold).

## Related chapters {#related}

- [Local models & memory](doc:local-models)
- [Permissions & launch decisions](doc:permissions)
- [Logs, resources & usage](doc:diagnostics)
