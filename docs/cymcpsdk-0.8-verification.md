# CyMCPSDK 0.8.0 local acceptance — 2026-12-05

CyAI uses the clean SDK checkout at 721df76c33e49d7d7b05bb55dc388e2b2207184b, compiled from D:/_Project/CyMCPSDK. Windows x64 Release / Visual Studio 2022 was exercised. The independent ModelHub client was retained from the previous CyAI build: its own checkout was changing during compilation, and this migration does not update that client.

## Application checks

- 80 unittest modules, **609 tests**, **8 skipped**, **zero failures**, executed with two isolated module workers (four-worker runs were also exercised). See scripts/test_parallel.py; local reports are ignored under test-results/sdk080-parallel-final.
- 11 JavaScript UI suites passed, including 18 asynchronous UI regression cases.
- 14 native gateway acceptance tests passed with Code Mode and CyInsight compiled. The same 14 tests passed with Code Mode absent (three VM-only cases skipped).
- The acceptance cases cover small bootstrap, all registered actions/category counts, exact schemas (including local refs/patterns), large catalogues/arguments, filtered searches, native grep/context/cursors with one execution, owner isolation, 16 parallel requests, lazy bundled documentation, real memory writes/reads, protected profiles, conversation approvals, multi-API scripts, missing ambient capabilities, media/text compatibility, cancellation notifications and host cancellation, buffer ownership and opt-in private traces.
- 16 HTTP/CLI acceptance tests passed: public announcement/probe, Free tokenless writes, protected profiles, explicit grants, project scopes, independent /v1/UI authentication, modern private-result capability and legacy sessions. The real Node stdio relay test also passed.
- The bilingual CyDoc export was regenerated and validated. Its visual reader remains local and unchanged; the additional agent guide and text copies are bundled for explicit MCP reads.

## SDK checks

Six relevant native CTest suites passed concurrently with Code Mode: core, resources, documentation, code_mode, insight, insight_capture. Six passed without Code Mode: core, resources, documentation, optional_core, insight, insight_capture.

The initial **complete upstream SDK suite** (17 tests, Code Mode/instrumentation off) had **five failures**: mcp_discovery, integration, providers, extensions, conversations. A serial retry reproduced them. Reported issues included modern fixture discovery, cancellation/recovery expectations and provider/extension timeouts. These are not reported as passing or proved to be upstream defects: this machine's fixture/process environment may contribute. Raw reports remain under test-results/sdk080-without-code-build.log and sdk080-without-code-sdk-retry.log. CyAI's own probe, real stdio path and business calls passed. The pinned SDK checkout was not modified.

## Remaining platform/distribution checks

Linux and Android builds/device execution were not performed for this Python/Windows host. The bridge uses portable C++20 SDK gateways, a C11 embedded interpreter and a relative Linux runtime search path; enabling Code Mode does not port WebView2, credentials or installers to Android. Normal operation needs no Node/shell for JavaScript execution; existing CLI MCP relays may use Node as transport.

No paid model generation, GitHub workflow, remote push or public release was used for this acceptance. Code Mode and documentation are runtime opt-ins in Settings → MCP; saved access profiles and grants are retained. Gitleaks 8.30.1 scanned the candidate sources and all available history, with zero findings. Narrow fingerprint exceptions cover only verified 64-hex SHA-256 records in the generated documentation build manifest.

The rebuilt 633-file Windows package (86,351,032 bytes) passed payload and documentation validation. Its frozen SDK server and client executed a two-API JavaScript chain, read the bundled guide, paged a retained grep result across separate CLI invocations through a DPAPI-protected session, and denied another client's read. The packaged native DLLs matched the validated runtime byte-for-byte. The latest executable is retained under dist-next/CyAIOrchestrator; intermediates are removed after promotion.

Persistent CLI --session-dir currently uses Windows DPAPI. In-memory RemoteSession works without that option; Linux/Android execution remains unverified. Business calls are not replayed for session negotiation or pagination.
