---
id: local-models
title: Local models & memory
description: Install a runtime, choose a GGUF and configure its context.
section: Models & speech
order: 19
revision: 2
---


1. Open Settings → Local models. Choose the llama.cpp runtime appropriate to the CPU/GPU, or configure a separate Ollama connector.
2. In **CyModelHub shared catalogue**, search or refresh, then **Add to CyAI models**. Selection verifies compatibility and references the shared path without copying weights. To install a GGUF from Hugging Face, use the download control: CyModelHub owns the installation and joins an existing task when available. Manual private imports remain available.
3. Configure CPU/GPU/hybrid execution, GPU layers, threads and context. Per-model overrides can replace global defaults.
4. Start the installed model, follow its loading state, then select CyAI local and the model in the composer. Stop/unload it to release memory when finished.

Context is a configured local token capacity, distinct from generated output length. The model’s architecture and runtime still constrain usable context. A larger context can need substantially more KV-cache memory. Check actual load/generation errors rather than assuming a file size equals required RAM or VRAM.

```callout
{"type": "info", "title": "Keep in mind", "body": "Resource estimates are guidance. Orange indicates limited available margin; it is not by itself a ban on trying to load. Red indicates that total VRAM is below the stated estimate, not proof of every runtime’s behaviour. Actual loading can still fail. The integrated engine serves one request at a time."}
```


[Open local models](doc:local-models?app-settings=local)

## Shared catalogue {#shared-catalogue}

Install [CyModelHub using its official setup](https://github.com/MrMybal/CyModelHub/releases/latest). The native C++ client discovers its local endpoint and authentication and starts the service when necessary. If automatic discovery cannot find the executable, expand **CyModelHub service path (optional)** in Local models, or set `CYMODELHUB_SERVICE` before starting CyAI. No port or token needs to be entered in CyAI.

Catalogue loading, selection, verification and installation run in background jobs; Downloads shows progress and errors. Only a strict `ready` result is loaded. Missing, incomplete, ambiguous or incompatible models report an error. This screen supports the single-file GGUF engines used by CyAI (llama.cpp / PrismML); other Hub formats are not made compatible by being listed in the shared catalogue.

CyAI opens the returned entry path read-only. It does not copy, move or delete Hub weights, and stopping CyAI or unloading its inference engine leaves CyModelHub running. Existing private models and per-model settings remain available. The manual import folder does not change the Hub's shared storage location.

## Related chapters {#related}

- [Downloads & optional components](doc:downloads)
- [Context, memory & usage](doc:context)
- [Logs, resources & usage](doc:diagnostics)
