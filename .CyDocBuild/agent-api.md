# CyAI Orchestrator agent API

Use the application's scoped MCP connection or the function tools supplied to the API connector. Do not edit the database or config files to perform an action that has an API.

1. Call cy_tools_search with {"view":"categories"} to see category counts.
2. Search one category, optionally with query. Follow nextCursor with the same filters.
3. Load only the required schemas with cy_tools_describe({"name":"memory.get_memory"}).
4. Invoke cy_tools_call with name and arguments. Names use domain.action, e.g. memory.get_memory, projects.get_project. The complete descriptions remain searchable. Legacy cyai_actions, cyai_call and mission tool names remain callable for compatibility.
5. For big results use grep on the FIRST call. Continue with cy_resources_grep using resource.uri, nextCursor and exactly the same search options. Do not replay a mutation to read another page. Read chunks through cy_resources_read and firstUri/nextUri.

Example:

    cy_tools_call({
      "name":"application.get_logs",
      "arguments":{"project_id":"PROJECT_ID"},
      "grep":{"text":"error","ignore_case":true,"limit":20,"context_lines":1}
    })

Names and project IDs are examples: discover the actual schema and authorised IDs.

If cy_tools_execute is exposed, Code Mode is enabled. Its code is an async JavaScript function body executed inside CyAI's native SDK, without Node.js, shell, filesystem, network or environment APIs. Use tools.search, tools.describe, await tools.call, resources.read and resources.grep. Return only useful data. A fresh VM is used for each call; application permissions, schemas and cancellation still apply. Code Mode does not roll back completed operations. Native operations are sequential inside a script.

    const schema = tools.describe('memory.get_memory');
    const notes = await tools.call('memory.get_memory', {project_id: input.project});
    const project = await tools.call('projects.get_project', {project_id: input.project});
    return {notes, projectName: project.name};

The host validates project scopes and applies the active MCP profile. Writes still require the conversation's approval policy. Planning and benchmark runs retain their restrictions; the agent cannot approve itself or change the MCP profile.

If documentation is enabled, cy_tools_search({"view":"documentation"}) discovers metadata only. kind:"ai" returns this guide; kind:"app" returns the CyDoc reader links and bundled English/French page resources. readable:true explicitly indicates that cy_resources_read can read the resource. Other URLs need an appropriate client reader; the index never downloads them. Source/build guidance remains in Documentation/DocAI.md, outside the human manual.

Follow asynchronous jobs through the discovered job_status operation and downloads through local_state. Respect terminal failed/cancelled states. Do not launch paid provider calls merely to verify connectivity.

Results belong to the current grant and expire (normally five minutes). Another conversation cannot read them. On the modern public HTTP endpoint, preserve the returned CyAI-Mcp-Client header on subsequent requests to continue reading private results. Legacy MCP sessions and the stdio relay retain their owner automatically. Do not log/share capability headers, arguments, scripts, credentials or result bodies. An expired result requires an explicit new operation, never an automatic retry of a mutation.

The bundled native SDK client uses RemoteSession for a private owner. For several SDK CLI invocations, pass --session-dir PATH (one folder per client; Windows DPAPI). This permits paging a retained result without sharing a principal or replaying the operation. Without a persisted session, a new one-shot CLI invocation starts a separate client.
