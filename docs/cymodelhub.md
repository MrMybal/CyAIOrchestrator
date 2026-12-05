# CyModelHub client integration

CyAI is a Python application with a browser interface and a CMake-built native backend. It calls the actual C++20 `cymodelhub::Client` through a small C ABI (`native/modelhub_bridge.cpp`) and `ctypes` (`cyai/modelhub.py`). There is no second implementation of discovery, authentication or HTTP in Python.

## Sources and build

The existing native build now adds CyModelHub as a subproject and links only `CyModelHub::Client`. `CYMODELHUB_BUILD_SERVICE`, `CYMODELHUB_BUILD_APP` and `CYMODELHUB_BUILD_TESTS` are OFF. Neither the service nor the CyModelHub UI is distributed with CyAI. Existing CyMCPSDK targets and CLI operations remain enabled.

Preferred source: `D:/_Project/CyModelHub`. Otherwise the builder clones the official repository with Git and checks out the fallback revision recorded in `scripts/modelhub_sources.py`.

Sources used for this integration: **0.1.3**, base revision **bda477b76f563fef6b02213fe630a87530399c9f**. The preferred local checkout already had changes to `CMakeLists.txt`, `src/client.cpp`, `src/platform.cpp` and `src/platform.hpp`. These were preserved and compiled. This is therefore a build of that local working tree, not a claim that it equals the clean upstream commit. `native/modelhub-source.json` records its client source SHA-256 values. Every build creates `build-native-sdk/runtime/modelhub-build.json`, rechecks those source hashes after compilation, and distributes that manifest with the MIT client and JSON notices.

```powershell
# Build both native adapters, plus the existing offline SDK tests.
.desktop-venv/Scripts/python.exe scripts/build_cymcpsdk.py --test
# Override the preferred source only when needed:
# ... scripts/build_cymcpsdk.py --modelhub-source D:/other/CyModelHub

# Regenerate the English/French offline manual.
.desktop-venv/Scripts/python.exe scripts/build_documentation.py

# Standard desktop build also compiles and bundles the client.
./Build-Desktop.ps1
```

The PyInstaller specification requires and bundles `cyai_modelhub.dll` alongside the existing SDK adapter, its provenance and notices. The native client does not require a Python package or an additional heavyweight ML environment.

## Selection and loading

1. Open **Settings → Local models → CyModelHub shared catalogue**. Loading the screen queues catalogue discovery; search/refresh uses `Client::list()` with the GGUF filter and reads all result pages.
2. **Add to CyAI models** checks the exact catalogue ID with a `Requirement` for GGUF/text/model and integrity evidence. Previously unverified files are verified through the Hub before checking again.
3. A `ready` result supplies `entry` (or `path`), which is opened read-only by llama.cpp or PrismML. CyAI retains the Hub ID, architecture, quantization, revision and variant for another strict check at load time. If the Hub has moved a model, the returned entry replaces the old saved path.
4. Selecting the same Hub ID again preserves the CyAI model ID and per-model settings. Existing private models, runtime settings and manual imports are retained. A failed strict check does not unload an already-running engine.

The Hub service manages its endpoint, port, token and startup. The existing `software_paths.cymodelhub` setting can supply `Options::service_executable`; the Local models screen edits it through `software_path_set`. An empty setting lets the native client use its normal discovery and `CYMODELHUB_SERVICE`. No descriptor/token is read by the Python adapter or exposed in the UI. A connection failure includes the [official setup link](https://github.com/MrMybal/CyModelHub/releases/latest).

New SDK/MCP actions are `local_modelhub_refresh` (background catalogue read) and `local_modelhub_select` (selection mutation). They retain the application's existing read/write permissions. `local_state` returns cached catalogue state and job progress without a blocking service query. The executable override remains a user setting.

## Installation and lifecycle

The existing `local_model_install` action now resolves the selected Hugging Face revision and expected file metadata, builds a one-file package contract, and calls `Client::install()` / `wait()`. A compatible artifact already installed is reused. An installation in progress is joined rather than downloaded privately again. Final strict checking must succeed before it enters CyAI's model list.

Only single-file GGUF engines are supported by this integration. Sharded GGUF selections keep their existing explicit rejection. Other model formats and speech engines retain their current managers; listing them in CyModelHub does not make them compatible with llama.cpp.

The local job worker performs blocking catalogue, verification and installation calls. Inference startup already runs on a background worker. Shared weights are not copied, moved, written or deleted by CyAI. Runtime unload stops only CyAI's inference process. Closing a native client or CyAI does not stop the resident Hub or its installations.

## Verification

```powershell
# Isolated real service tests, using the local built service as a test dependency.
$env:CYAI_TEST_MODELHUB_SERVICE='D:/_Project/CyModelHub/build/release/CyModelHubService.exe'
.desktop-venv/Scripts/python.exe -m unittest discover -s tests -p test_modelhub.py -v

# App regression suite; the integration tests skip their real-service section if
# CYAI_TEST_MODELHUB_SERVICE is not supplied.
.desktop-venv/Scripts/python.exe -m unittest discover -s tests
node tests/optional-components-ui.cjs
node tests/i18n.cjs
```

`tests/test_modelhub.py` creates temporary profiles and fabricated GGUF bytes served only over loopback. It covers native connection, resolution, absent/incompatible models, install/wait task joining, the app's installation and selection flow, preservation of existing settings, exact shared runtime arguments, no private copy, service unavailability with setup link, environment-based autostart and survival after client close. It also checks worker execution and catalogue pagination. Test cleanup stops only service processes started by the tests. No real model inference or multi-gigabyte download is performed.

The real catalogue UI was exercised in English and French against an isolated service, including adding a fake model and displaying its shared path. Native builds and desktop packaging are verified on Windows x64. Linux/macOS builds and inference with an actual model remain outside these local checks. No GitHub workflow or push is involved.

### Local Windows validation (2026-11-27)

- Native Release build succeeded; the existing SDK's 14 offline CTests passed.
- All six ModelHub tests passed with the real isolated service (four native/service cases and two worker/compatibility cases).
- The complete app suite executed 573 tests, with two optional tests skipped. The combined run reported four Windows temporary-folder cleanup errors and one Git subprocess timeout. All five affected tests passed when rerun separately; the combined run is not recorded as a clean pass.
- The JavaScript suites passed, including optional component progress after the new catalogue rendering guard.
- The frozen Windows CLI/app payload connected to the real isolated Hub, selected a fictitious model, used its exact shared path without a private copy and left the Hub alive after app exit.
- Payload validation checked 571 files (84,607,469 bytes): native clients, provenance and notices included; no CyModelHub service/UI/CLI or model weights bundled. Packaged catalogue JavaScript matched the current source.
- CyDoc export freshness, source provenance consistency and Git whitespace checks passed. No workflow ran and nothing was pushed.
