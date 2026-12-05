# 0.2.68 — Code Mode and on-demand documentation

- Enable CyMCPSDK 0.8.0 embedded Code Mode by default when compiled in, together with the on-demand documentation index. Explicit saved opt-outs and access profiles remain in effect.
- Discover API categories, load individual schemas, chain approved APIs in-process and page native grep results without replaying commands.
- Bundle the English/French CyDoc reader, an agent guide and readable manual resources. Index discovery does not load document bodies.
- Preserve chat providers, private agent scopes, cancellation, model selection and optional downloads.
- Distribute a locally built CyInstaller Windows update with the existing publisher trust key.

## Installation and updates

Download the offline Windows x64 setup from [the release](https://github.com/MrMybal/CyAIOrchestrator/releases/tag/v0.2.68). CyInstaller manages installation, future update verification, startup confirmation and rollback. Existing configuration and project data are retained. The release includes the full payload, web setup, engine, update manifest, signature and SHA-256 checksums.

The CyInstaller update manifest/payload trust uses Ed25519; the Windows executables are not Authenticode-signed. Large models, inference runtimes and provider CLIs remain separate user downloads.

## Status and limits

**Alpha.** Windows x64 is the tested distribution. Linux/Android execution is not validated. Persistent SDK CLI sessions use Windows DPAPI; in-memory sessions remain available. Provider permissions, model context limits and billing remain those of the selected provider. Five general upstream SDK fixture tests were unresolved in the previous SDK audit; application tests are reported separately.

[Français](release-0.2.68.fr.md) · [README](../README.md)
