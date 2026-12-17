# 0.2.69 — API agents and context management

**Alpha · Windows x64 · 17 December 2026**

- Use OpenAI and Claude API agents through CyMCPSDK. With the appropriate permissions, agents can search code, apply patches, inspect Git changes, run PowerShell, create and execute Python scripts, build projects and run tests.
- Track estimated spending in USD by agent and mission. Set spending limits and check the configured model rates before starting a task.
- Open the context gauge in chat to see how much of the model window is in use. Automatic compaction is enabled by default and targets 75% of the known window, adjusted for output space, tool use and provider limits.
- Set a percentage or token threshold, disable automatic compaction or compact manually. Chat shows tokens before and after the operation, the percentage of the window freed and the estimated cost when available.

## Installation and updates

[Download the offline Windows x64 installer](https://github.com/MrMybal/CyAIOrchestrator/releases/download/v0.2.69/CyAIOrchestrator-0.2.69-win-x64-setup.exe) or use the update command in a CyInstaller-managed installation. The [release](https://github.com/MrMybal/CyAIOrchestrator/releases/tag/v0.2.69) includes the web installer, payload, engine, manifests, detached signature and SHA-256 checksums. The update manifest uses the existing Ed25519 publisher key. The Windows executables have no Authenticode signature.

## Limits

API access and billing depend on the provider account. Compaction may omit details and consume tokens. Some models use a local resume summary. A provider may report only the cost of the whole request. Budget estimates depend on usage data and configured rates. Review tool permissions before running commands. Large models, provider CLIs and optional inference runtimes are separate downloads.

[Français](release-0.2.69.fr.md) · [README](../README.md)
