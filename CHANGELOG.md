# Changelog

## [0.2.69] - 2026-12-17
<!-- cyinstaller: severity=recommended -->

- Use OpenAI and Claude API agents through CyMCPSDK to search code, review patches, run Python and PowerShell, use Git and test changes with scoped permissions.
- Monitor the context gauge, adjust the model-aware compaction threshold or compact manually. Chat reports token counts, space freed and estimated cost when available.
- Track estimated spending in USD per agent and mission and configure spending limits.

## [0.2.68] - 2026-12-05
<!-- cyinstaller: severity=recommended -->

- Enable embedded Code Mode and the on-demand documentation index by default; retain explicit opt-outs and access profiles.
- Include CyMCPSDK 0.8.0, native result grep, category discovery, private CLI sessions and shared CyInsight instrumentation.
- Publish the Windows update through a locally built, signed CyInstaller release; no GitHub Actions build is used.


## [0.2.67] - 2026-11-27
<!-- cyinstaller: severity=recommended -->

- Upgrade CyMCPSDK to 0.8.0 (721df76c), with on-demand schemas, category discovery and native paginated result grep.
- Add optional in-process Code Mode and a lazy, readable documentation index; retain plain gateway and legacy MCP clients.
- Share an application-owned CyInsight session, preserve media responses and propagate conversation/MCP cancellation.
- Default new local MCP configurations to Free; preserve saved profiles, grants and project scopes.
- Keep public identity discovery separate from MCP tools and authenticated application APIs.
- Integrate CyInstaller update controls, startup confirmation and local signed release packaging.
- Preserve existing configuration, project files, chat providers and the scoped stdio MCP bridge.
- Add direct OpenAI Responses API and Claude Messages API options, local resumable context and optional provider compaction.

## [0.2.66] - 2026-11-06

- See docs/release-0.2.66.md for the previous desktop release and its limitations.
