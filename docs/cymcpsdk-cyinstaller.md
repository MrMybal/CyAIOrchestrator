# CyMCPSDK and CyInstaller integration

The 0.2.67 source preview adds a native CyMCPSDK adapter and delegates desktop updates to CyInstaller. All generation, builds and acceptance checks run locally; no GitHub workflow is required or dispatched.

## SDK source and build

CyMCPSDK **0.7.5** is pinned to **35d2d4fd85982d3d0ba278594e85fa37f325b4f2**. `scripts/build_cymcpsdk.py` first uses the local checkout supplied by `--source` (default `D:/_Project/CyMCPSDK`); if absent, it clones the official repository into the ignored build directory. It checks the exact revision and clean tracked sources before configuring CMake. It builds Core, Platform, Http, MCP, AI and Local, the SDK examples/CLI and offline tests. The application adapter links MCP/Http/Core/Platform; existing Python chat providers remain in place.

```powershell
.\.desktop-venv\Scripts\python.exe scripts/build_cymcpsdk.py --test
# Other checkout/toolchain, if needed:
python scripts/build_cymcpsdk.py --source C:/src/CyMCPSDK --curl-root C:/deps/curl --cmake C:/tools/cmake.exe
```

Requires CMake 3.24+, C++20, and libcurl. The Windows helper selects Visual Studio 2022 x64; on other platforms CMake uses the native toolchain and system CURL. SDK build outputs stay in `build-native-sdk/`. `runtime/sdk-build.json` records the actual revision, version and selected modules; runtime notices accompany the adapter. Model weights, inference engines and GPU runtimes are not included.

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
.\.desktop-venv\Scripts\python.exe scripts/build_release.py --engine-dir D:/_Project/CyInstaller/build/bin/Release
# Subsequent release, with the same app ID and publisher trust:
python scripts/build_release.py --engine-dir C:/tools/CyInstaller --key C:/private/publisher.key --previous C:/releases/v0.2.67/update.json
```

The first integration's signing key is stored outside this checkout under the current user's LocalAppData `CyInstallerSigning/CyAIOrchestrator/`. Only its public key is in the manifest. Preserve and securely back up that private key; future releases must use it, or the engine's explicit publisher-key rotation protocol. The packaging command refuses an in-repository key and an incomplete payload. It validates the current manual and SDK provenance and includes the console CLI, native adapter and notices. CyInstaller creates `_cyinstall` and its receipt during installation; the build never fabricates those files.

The output `releases/v0.2.67/` contains offline setup, payload, online setup, engine archive, application manifest, `update.json`, detached signature and checksums. Keep the complete generated set together. The EXE is not Authenticode-signed. Publishing and running a workflow are separate actions: this integration does neither. Online checks need a public signed release in `source.github`; the old 0.2.66 release is not that signed update feed.

For an existing installation, stop its work and use the offline setup in the new empty directory. Existing configuration pointers and external project/data paths remain valid. No old uninstaller or destructive migration hook runs automatically. Back up configuration and projects independently, and keep the old program directory until the new installation is verified.

## Checks

```powershell
python -m unittest discover -s tests -p test_cymcp_sdk.py -v
python -m unittest discover -s tests -p test_updates.py -v
python -m unittest discover -s tests -p test_*.py -v
python scripts/build_documentation.py --check
```

SDK fixtures exercise actual HTTP/native discovery, native MCP client connection, all four profiles, authenticated UI and `/v1`, resources, memory writes, an existing chat provider, and legacy sessions. CyInstaller host tests cover serial requests, exact process arguments, startup/confirm/103 and error handling. End-to-end Windows acceptance uses isolated installation/configuration/project fixtures, never the user's working installation. Online update discovery/download, UAC cancellation and other OS builds require separate distribution/platform testing.