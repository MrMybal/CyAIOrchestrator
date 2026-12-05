// SPDX-License-Identifier: AGPL-3.0-only
// C ABI for the Python host; CyMCPSDK owns MCP tools, schemas and access presets.
#include <cymcp/mcp.hpp>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <set>
using namespace cymcp;
#ifdef _WIN32
#define EXPORT extern "C" __declspec(dllexport)
#else
#define EXPORT extern "C" __attribute__((visibility("default")))
#endif
using HostCallback = const char* (*)(const char*, const char*);
namespace {
thread_local std::string last_error;
char* returned(const Json& value) {
    const auto text = value.dump();
    auto* bytes = static_cast<char*>(std::malloc(text.size()+1));
    if (!bytes) throw std::bad_alloc();
    std::memcpy(bytes,text.c_str(),text.size()+1); return bytes;
}
LocalAccessProfile profile(const std::string& name) {
    if(name=="free") return LocalAccessProfile::free;
    if(name=="local_controlled") return LocalAccessProfile::local_controlled;
    if(name=="token_only") return LocalAccessProfile::token_only;
    if(name=="protected_access") return LocalAccessProfile::protected_access;
    throw Error("InvalidProfile","Unknown local MCP access profile");
}
struct Endpoint {
    HostCallback host;
    LocalAccessSettings access;
    LocalMcpEndpoint endpoint;
    Registry operations;
    std::unique_ptr<McpServer> mcp;
    Endpoint(const Json& tools,const Json& options,HostCallback callback)
      :host(callback),access(local_access_settings(profile(options.value("profile","free")))),
       operations(Policy([options,settings=access](const CallContext&,const std::string& name,const Json& args){
           if(!settings.control_operations || options.value("allow_write",false)) return Decision::allow;
           const auto reads=options.value("read_tools",std::vector<std::string>{});
           if(std::find(reads.begin(),reads.end(),name)!=reads.end()) return Decision::allow;
           if(name=="cyai_call") {
               const auto actions=options.value("read_actions",std::vector<std::string>{});
               const auto action=args.value("action",std::string());
               if(std::find(actions.begin(),actions.end(),action)!=actions.end()) return Decision::allow;
           }
           return Decision::deny;
       })) {
        if(!host) throw Error("InvalidHost","Host callback required");
        endpoint.name="CyAI Orchestrator";
        endpoint.version=options.at("app_version");
        endpoint.requires_token=[this]{return access.require_token;};
        for(const auto& tool:tools) {
            Operation op; op.name=tool.at("name");op.description=tool.value("description","");
            op.input_schema=tool.at("inputSchema");
            const auto name=op.name;
            op.handler=[this,name](const Json& args,const CallContext& context){
                context.cancellation.check();return call_host(name,args);
            };
            operations.add(std::move(op));
        }
        mcp=std::make_unique<McpServer>(operations,endpoint.name);
        endpoint.handler=[this](const Json& request,const CallContext& context){
            const auto method=request.value("method",std::string());
            Json reply;
            if(method=="resources/list" || method=="resources/read") {
                try {reply={{"jsonrpc","2.0"},{"id",request.value("id",Json())},{"result",call_host(method,request.value("params",Json::object()))}};}
                catch(const std::exception& e){reply={{"jsonrpc","2.0"},{"id",request.value("id",Json())},{"error",{{"code",-32602},{"message",e.what()}}}};}
            } else reply=mcp->handle(request,context);
            if(reply.is_object() && reply.contains("result") && (method=="initialize" || method=="server/discover")) {
                auto& result=reply["result"];
                result["capabilities"]["resources"]=Json::object();
                if(method=="initialize") result["serverInfo"]["version"]=endpoint.version;
                else result["_meta"]["io.modelcontextprotocol/serverInfo"]["version"]=endpoint.version;
            }
            return reply;
        };
    }
    Json call_host(const std::string& name,const Json& args) {
        const char* raw=host(name.c_str(),args.dump().c_str());
        if(!raw) throw Error("HostError","Host returned no result");
        auto result=parse_json(raw);
        if(!result.value("ok",false)) throw Error("HostError",result.value("error","Host operation failed"));
        return result.at("value");
    }
};
}
EXPORT const char* cyai_sdk_error() { return last_error.c_str(); }
EXPORT const char* cyai_sdk_version() { return "0.7.5"; }
EXPORT const char* cyai_sdk_revision() { return CYAI_SDK_REVISION; }
EXPORT void cyai_sdk_free(void* bytes) { std::free(bytes); }
EXPORT void* cyai_mcp_create(const char* tools,const char* options,HostCallback callback) {
    try {last_error.clear();return new Endpoint(parse_json(tools),parse_json(options),callback);}
    catch(const std::exception& e) {last_error=e.what();return nullptr;}
}
EXPORT void cyai_mcp_destroy(void* instance) {delete static_cast<Endpoint*>(instance);}
EXPORT char* cyai_mcp_advertisement(void* instance) {
    try {const auto& e=static_cast<Endpoint*>(instance)->endpoint;
        return returned({{"protocol","mcp"},{"path","/mcp"},{"name",e.name},{"version",e.version},{"requiresToken",e.requires_token()}});
    } catch(const std::exception& e){last_error=e.what();return nullptr;}
}
EXPORT char* cyai_mcp_handle(void* instance,const char* request,const char* scope) {
    try {CallContext context;context.transport_scope=scope;return returned(static_cast<Endpoint*>(instance)->endpoint.handler(parse_json(request),context));}
    catch(const std::exception& e){last_error=e.what();return nullptr;}
}
EXPORT char* cyai_sdk_probe(const char* url,int timeout_ms) {
    try {auto result=probe_local_mcp(url,{},std::chrono::milliseconds(timeout_ms));
        const auto state=result.status==LocalMcpStatus::active?"active":result.status==LocalMcpStatus::authentication_required?"authentication_required":"unverified";
        return returned({{"status",state},{"name",result.name},{"version",result.version},{"protocol",result.protocol},{"summary",result.summary},{"advertised",result.advertised}});
    } catch(const std::exception& e){last_error=e.what();return nullptr;}
}
EXPORT char* cyai_mcp_app(void* instance,const char* request) {
    try {return returned(dispatch_app(static_cast<Endpoint*>(instance)->operations,parse_json(request)));}
    catch(const std::exception& e){last_error=e.what();return nullptr;}
}

EXPORT char* cyai_sdk_remote(const char* url,const char* token,const char* tool,const char* arguments) {
    try {McpClient remote(url,token);remote.connect();
        return returned(std::string(tool).empty()?remote.list_tools():remote.call_tool(tool,parse_json(arguments)));
    } catch(const std::exception& e){last_error=e.what();return nullptr;}
}
