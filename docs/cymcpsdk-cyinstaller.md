# CyMCPSDK and CyInstaller integration

The 0.2.68 release adds a native CyMCPSDK adapter and delegates desktop updates to CyInstaller. All generation, builds and acceptance checks run locally; no GitHub workflow is required or dispatched.

## SDK source and build

CyMCPSDK **0.8.0** is pinned to **721df76c33e49d7d7b05bb55dc388e2b2207184b**. `scripts/build_cymcpsdk.py` first uses the local checkout supplied by `--source`. If the checkout is missing, it clones the official repository into the ignored build directory. It checks the exact revision and clean tracked sources before configuring CMake. It builds Core, Platform, Http, MCP, AI and Local, the SDK examples/CLI and offline tests. The application adapter links CyMCP::AI alongside MCP, HTTP, Core and Platform. See the [provider integration notes](cymcpsdk-ai.md) for SDK requirements and host-side permissions.

```powershell
.\.desktop-venv\Scripts\python.exe scripts/build_cymcpsdk.py --test
# Other checkout/toolchain, if needed:
python scripts/build_cymcpsdk.py --source C:/src/CyMCPSDK --curl-root C:/deps/curl --cmake C:/tools/cmake.exe
```

Requires CMake 3.24+, C11/C++20, and libcurl. Code Mode is compiled by default, but enabled per application configuration only; --no-code-mode removes the VM dependency entirely. The Windows helper selects Visual Studio 2022 x64; on other platforms CMake uses the native toolchain and system CURL. SDK build outputs stay in `build-native-sdk/`. `runtime/sdk-build.json` records the actual revision, version and selected modules; runtime notices accompany the adapter. Model weights, inference engines and GPU runtimes are not included.

## Existing HTTP host

The C ABI in `native/bridge.cpp` attaches the SDK's `LocalMcpEndpoint`, operation registry and MCP handler to the Python server through `cyai/cymcp_sdk.py` and `cyai/mcp_http.py`. It does not start another listener. The existing host serves:

| Route | Access |
| --- | --- |
| `GET /.well-known/cymcp` | Public loopback identity only: protocol, `/mcp`, application name/version and active `requiresToken`. No catalogue or credentials. |
| `/mcp` | MCP modern discovery and requests; legacy initialize/session/delete remain available. Profile controls token/operation policy. |
| `POST /v1` | SDK `describe` and `invoke`, with the application bearer token independently of MCP profile. |
| `/api/*` | Existing UI/service authentication; unchanged by MCP Free. |

Loopback Host checks and rejection of browser Origin requests remain active for the SDK endpoints. CyMCPHub owns local port scanning; CyAI's probe command probes only the explicitly supplied URL. Original stdio project selection, write/global flags, tools, resources and provider permissions remain available.

A missing `mcp.profile` defaults to `free`. Explicit profiles, project filters, write/global grants and disabled endpoints are preserved. Legacy profile settings are recognized; an unknown explicit profile fails instead of silently becoming Free.

| Profile | Token | SDK operation policy |
| --- | --- | --- |
| `free` | None | Exposed operations allowed |
| `local_controlled` | None | Read-only by default; explicit host grants apply |
| `token_only` | Required | Exposed operations allowed |
| `protected_access` | Required | Read-only by default; explicit host grants apply |

Example of a deliberately restricted configuration:

```json
{"mcp":{"profile":"protected_access","project_ids":["PROJECT_ID"],"allow_write":false,"allow_global":false}}
```

The default Free configuration needs no added record. Exposed application business rules, scopes, user-only decisions and provider/OS permissions remain authoritative. Profile changes in Settings → MCP preserve unrelated settings.

```powershell
python -m cyai sdk
python -m cyai sdk --url http://127.0.0.1:8766/mcp
python -m cyai sdk --url http://127.0.0.1:8766/mcp --list-tools
python -m cyai sdk --url http://127.0.0.1:8766/mcp --tool cyai_actions --arguments '{"domain":"projects"}'
```

The last two use the native SDK MCP client. Protected endpoints can receive an existing credential from `CYAI_MCP_TOKEN`; never put it in source or a command argument. Desktop packages include `CyAI-CLI.exe` for `serve`, `mcp`, `sdk` and `update`. Generated external MCP configuration points at this console entry, with the same installed resources as the GUI.

## CyInstaller contract

The permanent app ID is `mrmybal.cyaiorchestrator`. `.cyinstaller/cyinstaller.json` preserves the existing LocalAppData configuration/data locations and uses a distinct, stable `Programs/CyAIOrchestrator-CyInstaller` installation root for the initial migration. Project files and configured external storage are not payload files. Only Windows x64/user-scope installation is declared. WebView2 and the x64 VC++ runtime are the actual prerequisites.

`cyai/updates.py` is the single adapter used by the desktop, tray, settings and CLI. It runs the engine from the actual installation root, never PATH. It checks the receipt/app identity, parses the last JSON `result`, distinguishes 0/100/102/103, serializes requests, reports failures, and cancels its read-only query child when the application closes. It does not select releases, download payloads or replace application files itself.

Managed startup runs `startup`. Code 103 opens the installed UI's `startup` rollback relay before exiting. The desktop confirms after the local service and UI load; the headless service confirms after its initialization. Automatic checks use `check --auto`; explicit checks omit that flag. Development builds disable automatic checks. The installed UI is launched with `update ui --wait-pid <actual PID> --relaunch`. It can stay open while CyAI continues working. An accepted update closes the application normally, preserving drafts and existing active-mission confirmation. The engine relaunch flag `--cy-updated-from` is accepted by both entry points.

The legacy installer implementation remains only for old 0.2.66 packages and their transition support. New `scripts/build_release.py` packaging exclusively uses CyInstaller; there is no runtime fallback to the old updater. An unmanaged installation needs the first setup, and a managed installation missing its engine/receipt needs setup or repair. No receipt is fabricated by the application.

## Local release generation

Build the desktop payload, then produce the complete signed release:

```powershell
.\Build-Desktop.ps1
.\.desktop-venv\Scripts\python.exe scripts/build_release.py --engine-dir ../CyInstaller/build/bin/Release
# Subsequent release, with the same app ID and publisher trust:
python scripts/build_release.py --engine-dir C:/tools/CyInstaller --key C:/private/publisher.key --previous C:/releases/v0.2.67/update.json
```

The first integration's signing key is stored outside this checkout under the current user's LocalAppData `CyInstallerSigning/CyAIOrchestrator/`. Only its public key is in the manifest. Preserve and securely back up that private key; future releases must use it, or the engine's explicit publisher-key rotation protocol. The packaging command refuses an in-repository key and an incomplete payload. It validates the current manual and SDK provenance and includes the console CLI, native adapter and notices. CyInstaller creates `_cyinstall` and its receipt during installation; the build never fabricates those files.

The output `releases/v0.2.68/` contains offline setup, payload, online setup, engine archive, application manifest, `update.json`, detached signature and checksums. Keep the complete generated set together. The EXE is not Authenticode-signed. Release 0.2.68 is built and published locally through the GitHub API, with commit-level workflow skipping; no GitHub Actions build is used. Online checks need a public signed release in `source.github`; the old 0.2.66 release is not that signed update feed.

For an existing installation, stop its work and use the offline setup in the new empty directory. Existing configuration pointers and external project/data paths remain valid. No old uninstaller or destructive migration hook runs automatically. Back up configuration and projects independently, and keep the old program directory until the new installation is verified.

## Checks

```powershell
python -m unittest discover -s tests -p test_cymcp_sdk.py -v
python -m unittest discover -s tests -p test_updates.py -v
python -m unittest discover -s tests -p test_*.py -v
python scripts/build_documentation.py --check
```

SDK fixtures exercise actual HTTP/native discovery, native MCP client connection, all four profiles, authenticated UI and `/v1`, resources, memory writes, an existing chat provider, and legacy sessions. CyInstaller host tests cover serial requests, exact process arguments, startup/confirm/103 and error handling. End-to-end Windows acceptance uses isolated installation/configuration/project fixtures, never the user's working installation. Online update discovery/download, UAC cancellation and other OS builds require separate distribution/platform testing.

## 0.8 gateway and configuration

All registered CyAI actions are available with their exact schemas and full searchable descriptions as domain.action names. Five native gateway schemas replace the full initial catalogue; a sixth is exposed only when Code Mode is enabled. Legacy action/mission names remain callable (the native SDK CLI helper routes them through cy_tools_call), and authenticated /v1 retains describe/invoke.

The existing MCP settings form has Code Mode and on-demand documentation checkboxes. Advanced, user-owned config.json options:

    {
      "mcp": {
        "profile": "free",
        "discovery": {
          "code_mode": true,
          "documentation": {"enabled": true}
        }
      }
    }

Omitted profile still means Free; no saved profile/grant is rewritten. Both discovery options default to enabled in 0.2.68; explicit opt-outs are preserved. Code Mode defaults off automatically in a build compiled without the interpreter. Search and categories remain available regardless. Agent grants combine the active SDK policy with conversation approvals, planning/benchmark restrictions and project scopes. Existing CLI connections use native MCP through the stdio relay; direct APIs use gateway function tools, local models use their supported function-calling transport. No unsupported dynamic-tool attachment is substituted for a CLI.

With documentation enabled, omitting entries selects the bundled agent guide, the English/French visual CyDoc reader links, and readable text copies of manual pages. Custom entries use the SDK fields id/title/uri/kind/format/mime_type/description/language/version. Supported format labels include cydoc, markdown, html, pdf, openapi and custom labels. The SDK indexes links, not remote contents. An optional read_path explicitly authorizes a bundled Documentation file; outside files are rejected. No guide body is loaded by bootstrap or index discovery. Text snapshots are loaded lazily, checked for changes and read through the shared ResourceRegistry. Empty entries disables the index.

cy_tools_call accepts grep:{text,ignore_case,limit,context_lines}. It validates the filter before execution, retains the complete result once, and returns bounded matches. Continue with cy_resources_grep using resource.uri and the identical options/nextCursor, or read firstUri/nextUri chunks with cy_resources_read. Handles are principal-private, quota-bounded and normally expire in five minutes. Never replay a mutation to page a result. Modern HTTP clients preserve the returned CyAI-Mcp-Client capability header (30-minute inactivity expiry); legacy MCP sessions and authenticated stdio relays retain their owner automatically. Generic stateless HTTP clients which discard this header cannot resume a private result in another request.

Code Mode uses QuickJS-NG 0.18.0 (d7215b0ad3fc2c562e8317fd9bca058fd4863804) statically linked through CyMCP::CodeMode. cy_tools_execute accepts an async function body, input, and native tools/resources helpers. Its fresh VM has no Node, shell, std/os, environment or network API. Existing Node-based MCP relays transport JSON only. Per-script native operations remain sequential; independent requests run concurrently. Cancellation notifications preserve wire IDs, and a per-grant watchdog propagates the host cancellation/deadline to the VM and native handlers. Native calls are cooperative: no forced thread kill, rollback or automatic mutation retry.

## Optional CyInsight capture

Build instrumentation with --insight. CyMCP::Insight links a single shared CyInsightLib 0.1.1 runtime, pinned by the SDK to bc844721f2c1be0d037cc506be4f7d0d921329a4. --insight-source supplies an explicit local checkout; without it the SDK resolves its pinned dependency. Disabled builds need no runtime or headers. The Windows package includes the common DLL and MIT notice when enabled.

Capture is opt-in via CYAI_SDK_TRACE_FILE or mcp.insight.trace_file. Its parent directory must exist. Desktop Runtime / serve own one InsightSession, starting before native producers and stopping after engine shutdown. Libraries never start their own sessions. A failed capture emits only a static warning and does not prevent app startup. Trace scopes use static CyAI/McpRequest and CyAI/HostCall names; scripts, tool names, URLs, arguments, credentials and result bodies are excluded. Captures are local diagnostics and are not published or bundled.

## Local verification and platforms

    python scripts/build_cymcpsdk.py --no-code-mode --test
    python -m unittest discover -s tests -p test_sdk_gateway.py -v
    python scripts/build_cymcpsdk.py --code-mode --insight --test
    python scripts/test_parallel.py --workers 4 --reports test-results/parallel
    python -m unittest discover -s tests -p "test_*.py"
    python scripts/build_documentation.py --check
    python scripts/check_repository.py --download-gitleaks

SDK CTest runs with four workers; gateway tests exercise parallel requests, owner isolation, exact schemas, no replay during grep, metadata-only documentation, real memory writes/reads, VM isolation and cancellation. The public HTTP tests exercise Free without token, protected profiles, independent /v1 authentication, discovery/probe and legacy sessions. No paid provider generation is needed.

The native bridge uses C++20 and the portable SDK resource/Code Mode APIs on Windows/Linux/Android. The host remains a Python application with a Windows desktop distribution: adding a VM does not port its WebView2 window, credential store or installer to Android. Windows is the locally tested platform; Linux/Android cross-builds and device tests require their toolchains and a host application port. Full upstream test failures, if any, must be reported separately from successful CyAI gateway acceptance tests.


For a SDK-only rebuild while retaining the existing independent ModelHub client, pass --preserve-modelhub-runtime PATH_TO_PREVIOUS_CYAI_NATIVE_RUNTIME. This validates and copies that client's binary, provenance and notices; it neither changes nor rebuilds the ModelHub checkout. --runtime-dir PATH stages an alternate adapter for isolated acceptance; CYAI_SDK_RUNTIME selects that runtime in a source/test process. The normal packaged runtime remains build-native-sdk/runtime.

The native callback bridge explicitly transfers buffer ownership: Python retains each callback response until C++ has parsed it and invokes the release callback, including on exceptions. It does not depend on thread-local Python state surviving callbacks from foreign Code Mode workers.

Declared external tool packs retain their original JSON Schemas, including local $defs/$ref and pattern constraints. They use the SDK's explicit SchemaValidation host dialect backed by Draft 2020-12; validation occurs before approval/execution. No remote schema retrieval is enabled: external references need self-contained definitions or an explicit host resource adapter. This does not strip schemas or prevent the rest of the catalogue from being discovered.

Native SDK transport uses a private RemoteSession adapter: it obtains its own opaque client capability with read-only discovery, then carries it on a private MCP transport URL. Clients never share an anonymous principal. remote() remains a one-shot helper; RemoteSession.call() supports paging within a process. For several CLI invocations, use sdk --session-dir PATH with one folder per logical client. On Windows this folder contains a DPAPI-encrypted capability, never a plaintext credential. Other platforms can use in-memory sessions; persistent --session-dir currently requires Windows DPAPI. The adapter does not follow redirects, disclose its private transport URL in results, or retry a business command.
