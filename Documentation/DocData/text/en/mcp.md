---
id: mcp
title: Local MCP servers & AI access
description: Register tools, expose them deliberately and follow their jobs.
section: Files, media & integrations
parent: extensions
order: 18
revision: 5
---


1. In Settings → MCP, register an existing server, such as Blender, with its transport and command/arguments or HTTP endpoint. Import a supported configuration where available.
2. Check the required software/runtime and credentials. Registering the configuration alone does not prove the server works.
3. Expose the integration to the intended project/profile and tool assignment. Read-only and write tools follow their declared permissions and the conversation policy.
4. Run a small tool call and inspect MCP operations in Logs. Follow asynchronous jobs to a terminal state.

```diagram
{"type": "flow", "title": "An MCP operation", "nodes": [{"id": "node-0", "label": "Agent", "x": 0, "y": 0, "w": 220, "h": 72}, {"id": "node-1", "label": "Exposed tool", "x": 260, "y": 0, "w": 220, "h": 72}, {"id": "node-2", "label": "Permissions", "x": 520, "y": 0, "w": 220, "h": 72}, {"id": "node-3", "label": "MCP server", "x": 780, "y": 0, "w": 220, "h": 72}, {"id": "node-4", "label": "Job / result", "x": 1040, "y": 0, "w": 220, "h": 72}], "edges": [{"from": "node-0", "to": "node-1"}, {"from": "node-1", "to": "node-2"}, {"from": "node-2", "to": "node-3"}, {"from": "node-3", "to": "node-4"}]}
```


The agent sees assigned tools. Supported requests pass through their permission policy, reach the server and return a result or a job to follow.

CyAI also exposes its own MCP bridge to the running local service. Generate client configuration in MCP settings, select project scope and read/write access, and use the generated command in the external agent. The bridge requires CyAI’s service to be running. Scope prevents a project client from implicitly accessing every project.

```callout
{"type": "info", "title": "Keep in mind", "body": "Installing Blender or finding an MCP folder does not automatically expose its tools to an active session. Check registration, assignment, server availability and the session’s refreshed tool list. Never paste credential values into a conversation to configure a server."}
```


[Open MCP settings](doc:mcp?app-settings=mcp)

## CyAI HTTP endpoint and access profiles {#access-profiles}

CyMCPSDK **0.8.0**, discovery revision **721df76c**, serves CyAI’s registered operations through `/mcp` on the existing loopback port. The public `/.well-known/cymcp` advertisement contains only application name, application version, `/mcp` and `requiresToken`. It never includes credentials or the tool catalogue. CyMCPHub handles local port scanning.

Choose the profile under **Settings → MCP**. A missing saved choice means **Free**: no token and no additional SDK operation gate. **Local controlled** needs no token and applies configured operation rights; **Token only** requires a token and allows exposed operations; **Protected** requires both token and configured rights. Existing saved profiles, write grants and project filters are retained. Exposed business rules and provider/OS rights still apply. The UI APIs and SDK `/v1` endpoint remain authenticated independently. The existing project-scoped stdio bridge and its explicit write flags remain available.

## On-demand tools, results and documentation {#discovery}

In **Settings → MCP**, enable **Code Mode** to expose optional embedded JavaScript, or **On-demand documentation** to expose guide and manual links. Both options are enabled by default in 0.2.68; saved opt-outs are preserved. Code Mode is unavailable in builds compiled without it; the ordinary five-tool gateway remains usable.

Agents receive five discovery tools instead of every full schema. Search categories with cy_tools_search and view:categories, then restrict category and load an individual schema with cy_tools_describe. Business functions use domain.action names; the original scopes and access profile still apply. Legacy tool names remain callable.

cy_tools_call accepts a native literal grep filter with text, ignore_case, limit and context_lines. The full result is retained privately; continue with cy_resources_grep and the same options and cursor, without re-executing the command. Result handles normally expire after five minutes. Modern HTTP clients must preserve the returned CyAI-Mcp-Client header; the stdio relay and legacy sessions keep their owner automatically.

With Code Mode enabled, cy_tools_execute can call several discovered APIs and return a small summary. The JavaScript VM runs within CyAI, has no ambient filesystem/network access and follows the same permissions and cancellation. Completed operations are never rolled back or retried automatically.

Documentation search uses view:documentation, optionally kind:ai or kind:app. The index loads metadata only. readable:true marks an explicitly registered text resource readable through cy_resources_read. The full visual CyDoc manual remains available offline in English and French.

## Related chapters {#related}

- [Plugins & CyTools](doc:extensions)
- [Permissions & launch decisions](doc:permissions)
- [Logs, resources & usage](doc:diagnostics)

[Integration API and short examples](doc:api-integration)

The bundled SDK CLI can preserve a private client across commands with sdk --session-dir PATH (one folder per logical client, protected with Windows DPAPI). This allows paging without replay. In-memory SDK sessions remain available without persistence.
