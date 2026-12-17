// SPDX-License-Identifier: AGPL-3.0-only
// Python owns callbacks, sessions and lifetime. SDK gateways own results/VMs.
#include <cymcp/mcp.hpp>
#include <cymcp/insight.hpp>
#ifdef CYMCP_HAS_CODE_MODE
#include <cymcp/code_mode.hpp>
#endif
#if CYMCP_INSIGHT_ENABLED
#include <CyInsightLib/CyInsight.hpp>
#endif
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <optional>
using namespace cymcp;
#ifdef _WIN32
#define EXPORT extern "C" __declspec(dllexport)
#else
#define EXPORT extern "C" __attribute__((visibility("default")))
#endif
using HostCallback = const char* (*)(const char*, const char*);
using HostRelease = void (*)(const void*);
namespace {
thread_local std::string last_error;
char* returned(const Json& value) {
    const auto text=value.dump();
    auto* bytes=static_cast<char*>(std::malloc(text.size()+1));
    if(!bytes) throw std::bad_alloc();
    std::memcpy(bytes,text.c_str(),text.size()+1);return bytes;
}
LocalAccessProfile profile(const std::string& name) {
    if(name=="free") return LocalAccessProfile::free;
    if(name=="local_controlled") return LocalAccessProfile::local_controlled;
    if(name=="token_only") return LocalAccessProfile::token_only;
    if(name=="protected_access") return LocalAccessProfile::protected_access;
    throw Error("InvalidProfile","Unknown local MCP access profile");
}
// Host-authorised documents only. No document is opened until resources.read/grep.
// First read creates a bounded immutable snapshot, shared across chunk reads.
struct Document {
    std::filesystem::path path;
    std::uintmax_t size;
    std::filesystem::file_time_type modified;
    std::mutex mutex;
    std::optional<std::string> bytes;
    explicit Document(const std::string& file):path(std::filesystem::u8path(file)),
        size(std::filesystem::file_size(path)),modified(std::filesystem::last_write_time(path)) {
        if(size>64*1024*1024) throw Error("DocumentTooLarge","Documentation snapshot exceeds 64 MiB");
    }
    std::string read(std::size_t offset,std::size_t length,const CallContext& context) {
        context.cancellation.check();std::lock_guard lock(mutex);
        if(!bytes) {
            if(std::filesystem::file_size(path)!=size || std::filesystem::last_write_time(path)!=modified)
                throw Error("DocumentChanged","Documentation changed; recreate the gateway");
            std::ifstream input(path,std::ios::binary);
            if(!input) throw Error("DocumentUnavailable","Documentation cannot be opened");
            std::string data(static_cast<std::size_t>(size),'\0');
            if(size && !input.read(data.data(),static_cast<std::streamsize>(size)))
                throw Error("DocumentUnavailable","Documentation could not be read completely");
            bytes=std::move(data);
        }
        context.cancellation.check();return offset<bytes->size()?bytes->substr(offset,length):std::string();
    }
};
struct Endpoint {
    HostCallback host;
    HostRelease release;
    LocalAccessSettings access;
    LocalMcpEndpoint endpoint;
    Cancellation lifetime;
    std::shared_ptr<Registry> operations;
    std::shared_ptr<const Registry> exposed;
    std::shared_ptr<ResourceRegistry> resources;
    std::unique_ptr<ToolGateway> gateway;
#ifdef CYMCP_HAS_CODE_MODE
    std::unique_ptr<CodeModeGateway> code_gateway;
#endif
    std::unique_ptr<McpServer> mcp,legacy;
    Endpoint(const Json& tools,const Json& options,HostCallback callback,HostRelease free_result)
      :host(callback),release(free_result),access(local_access_settings(profile(options.value("profile","free")))) {
        if(!host || !release) throw Error("InvalidHost","Host callback required");
        operations=std::make_shared<Registry>(Policy([options,settings=access](const CallContext&,const std::string& name,const Json& args){
            if(!settings.control_operations || options.value("allow_write",false)) return Decision::allow;
            const auto reads=options.value("read_tools",std::vector<std::string>{});
            if(std::find(reads.begin(),reads.end(),name)!=reads.end()) return Decision::allow;
            if(name=="cyai_call") {
                const auto actions=options.value("read_actions",std::vector<std::string>{});
                if(std::find(actions.begin(),actions.end(),args.value("action",std::string()))!=actions.end()) return Decision::allow;
            }
            return Decision::deny;
        }));
        endpoint.name="CyAI Orchestrator";endpoint.version=options.at("app_version");
        endpoint.requires_token=[this]{return access.require_token;};
        for(const auto& tool:tools) {
            Operation op;op.name=tool.at("name");op.description=tool.value("description","");
            op.input_schema=tool.at("inputSchema");
            op.read_only=tool.value("annotations",Json::object()).value("readOnlyHint",false);
            if(tool.value("hostSchemaValidation",false)) {
                auto validation=std::make_shared<SchemaValidation>();
                validation->check=[this](const Json& schema){call_host("__schema_check",{{"schema",schema}});};
                validation->validate=[this](const Json& instance,const Json& schema){
                    try {call_host("__schema_validate",{{"schema",schema},{"instance",instance}});}
                    catch(const Error& error){throw Error("InvalidParameters",error.what());}
                };
                op.schema_validation=validation;
            }
            const auto name=op.name;
            op.handler=[this,name](const Json& args,const CallContext& context){
                CYMCP_INSIGHT_SCOPE("CyAI/HostCall");
                context.cancellation.check();auto value=call_host(name,args);
                context.cancellation.check();return value;
            };
            operations->add(std::move(op));
        }
        resources=std::make_shared<ResourceRegistry>(Policy::allow_all());
        ToolGatewayOptions discovery;discovery.page_size=options.value("page_size",20U);
        for(const auto& entry:options.value("documentation",Json::array())) {
            DocumentationLink link;link.id=entry.at("id");link.title=entry.at("title");link.uri=entry.at("uri");
            link.kind=entry.value("kind","app");link.format=entry.value("format","link");
            link.mime_type=entry.value("mime_type","");link.description=entry.value("description","");
            link.language=entry.value("language","");link.version=entry.value("version","");
            if(entry.contains("read_path")) {
                auto document=std::make_shared<Document>(entry.at("read_path"));
                Resource resource;resource.uri=link.uri;resource.name=link.title;resource.description=link.description;
                resource.mime_type=link.mime_type.empty()?"text/plain":link.mime_type;
                resource.size=static_cast<std::size_t>(document->size);
                resource.read=[document](std::size_t offset,std::size_t length,const CallContext& context){return document->read(offset,length,context);};
                resources->add(std::move(resource));
            }
            discovery.documentation.push_back(std::move(link));
        }
#ifdef CYMCP_HAS_CODE_MODE
        if(options.value("code_mode",false)) {
            CodeModeOptions code;code.gateway=discovery; // Native writes stay sequential.
            code_gateway=std::make_unique<CodeModeGateway>(operations,code,resources);exposed=code_gateway->tools();
        } else
#endif
        {gateway=std::make_unique<ToolGateway>(operations,discovery,resources);exposed=gateway->tools();}
        McpServerOptions server_options;server_options.resources=resources;
        mcp=std::make_unique<McpServer>(*exposed,endpoint.name,server_options);
        McpServerOptions legacy_options;
        legacy_options.result_text=[](const Json& value){return value.is_string()?value.get<std::string>():value.dump();};
        legacy=std::make_unique<McpServer>(*operations,endpoint.name,legacy_options);
        endpoint.handler=[this](const Json& request,const CallContext& context){
            CYMCP_INSIGHT_SCOPE("CyAI/McpRequest");
            const auto method=request.value("method",std::string());Json reply;
            const auto params=request.value("params",Json::object());
            // Legacy names stay callable without inflating the discovery bootstrap.
            if(method=="tools/call" && !params.value("name",std::string()).starts_with("cy_tools_") &&
                 !params.value("name",std::string()).starts_with("cy_resources_")) reply=legacy->handle(request,context);
            else if(method=="resources/read" && params.value("uri",std::string()).starts_with("cyai://project/")) {
                try {reply={{"jsonrpc","2.0"},{"id",request.value("id",Json())},{"result",call_host(method,params)}};}
                catch(const std::exception& e){reply={{"jsonrpc","2.0"},{"id",request.value("id",Json())},{"error",{{"code",-32602},{"message",e.what()}}}};}
            } else {
                if(method=="notifications/cancelled" || method=="initialize" || method=="notifications/initialized") legacy->handle(request,context);
                reply=mcp->handle(request,context);
                if(method=="resources/list" && reply.contains("result")) {
                    const auto old=call_host(method,params);
                    for(const auto& item:old.value("resources",Json::array())) reply["result"]["resources"].push_back(item);
                }
            }
            // Preserve a trusted native MCP media envelope after policy/schema enforcement.
            // In particular, images from declared tool packs remain image content for agents.
            if(method=="tools/call" && reply.contains("result")) {
                auto& result=reply["result"];
                if(result.contains("structuredContent")) {
                    const auto value=result["structuredContent"];
                    if(value.is_object() && value.contains("content") && value["content"].is_array() &&
                       std::all_of(value["content"].begin(),value["content"].end(),[](const Json& block){
                           return block.is_object() && block.contains("type") && block["type"].is_string();
                       })) result=value;
                }
            }
            if(reply.is_object() && reply.contains("result") && (method=="initialize" || method=="server/discover")) {
                auto& result=reply["result"];result["capabilities"]["resources"]=Json::object();
                if(method=="initialize") result["serverInfo"]["version"]=endpoint.version;
                else result["_meta"]["io.modelcontextprotocol/serverInfo"]["version"]=endpoint.version;
            }
            return reply;
        };
    }
    Json call_host(const std::string& name,const Json& args) {
        const char* raw=host(name.c_str(),args.dump().c_str());
        if(!raw) throw Error("HostError","Host returned no result");
        std::unique_ptr<const char,HostRelease> owned(raw,release);
        auto result=parse_json(owned.get(),provider_message_limit);
        if(!result.value("ok",false)) throw Error("HostError",result.value("error","Host operation failed"));
        return result.at("value");
    }
    void cancel() {lifetime.cancel();mcp->cancel_all();legacy->cancel_all();}
};
}
EXPORT const char* cyai_sdk_error() {return last_error.c_str();}
EXPORT const char* cyai_sdk_version() {return cymcp::version;}
EXPORT const char* cyai_sdk_revision() {return CYAI_SDK_REVISION;}
EXPORT int cyai_sdk_features() {
    return 4 | 8 // owned callback buffers, AI provider/HTTP/process bridge
#ifdef CYMCP_HAS_CODE_MODE
    | 1
#endif
#if CYMCP_INSIGHT_ENABLED
    | 2
#endif
    ;
}
EXPORT void cyai_sdk_free(void* bytes) {std::free(bytes);}
#include "ai_bridge.hpp"
EXPORT void* cyai_mcp_create(const char* tools,const char* options,HostCallback callback,HostRelease release) {
    try {last_error.clear();return new Endpoint(parse_json(tools,provider_message_limit),parse_json(options,provider_message_limit),callback,release);}
    catch(const std::exception& e){last_error=e.what();return nullptr;}
}
EXPORT void cyai_mcp_destroy(void* instance) {delete static_cast<Endpoint*>(instance);}
EXPORT void cyai_mcp_cancel(void* instance) {static_cast<Endpoint*>(instance)->cancel();}
EXPORT char* cyai_mcp_advertisement(void* instance) {
    try {const auto& e=static_cast<Endpoint*>(instance)->endpoint;
        return returned({{"protocol","mcp"},{"path","/mcp"},{"name",e.name},{"version",e.version},{"requiresToken",e.requires_token()}});
    } catch(const std::exception& e){last_error=e.what();return nullptr;}
}
EXPORT char* cyai_mcp_handle(void* instance,const char* request,const char* scope) {
    try {auto* e=static_cast<Endpoint*>(instance);CallContext context;
        context.principal=scope;context.transport_scope=scope;context.cancellation=e->lifetime.child();
        return returned(e->endpoint.handler(parse_json(request,provider_message_limit),context));
    } catch(const std::exception& e){last_error=e.what();return nullptr;}
}
EXPORT char* cyai_mcp_app(void* instance,const char* request) {
    try {return returned(dispatch_app(*static_cast<Endpoint*>(instance)->operations,parse_json(request,provider_message_limit)));}
    catch(const std::exception& e){last_error=e.what();return nullptr;}
}
EXPORT char* cyai_sdk_probe(const char* url,int timeout_ms) {
    try {auto result=probe_local_mcp(url,{},std::chrono::milliseconds(timeout_ms));
        const auto state=result.status==LocalMcpStatus::active?"active":result.status==LocalMcpStatus::authentication_required?"authentication_required":"unverified";
        return returned({{"status",state},{"name",result.name},{"version",result.version},{"protocol",result.protocol},{"summary",result.summary},{"advertised",result.advertised}});
    } catch(const std::exception& e){last_error=e.what();return nullptr;}
}
EXPORT char* cyai_sdk_remote(const char* url,const char* token,const char* tool,const char* arguments) {
    try {McpClient remote(url,token);remote.connect();if(std::string(tool).empty()) return returned(remote.list_tools());
        const std::string name=tool;
        if(name.starts_with("cy_tools_") || name.starts_with("cy_resources_")) return returned(remote.call_tool(name,parse_json(arguments,provider_message_limit)));
        return returned(remote.call_tool("cy_tools_call",{{"name",name},{"arguments",parse_json(arguments,provider_message_limit)}}));}
    catch(const std::exception& e){last_error=e.what();return nullptr;}
}
// One session explicitly owned and stopped by Python, never a DLL static.
EXPORT void* cyai_insight_start(const char* file) {
#if CYMCP_INSIGHT_ENABLED
    try {auto session=std::make_unique<cyi::Session>();cyi::Config config;config.file=file;std::string error;
        if(!session->Start(config,error)) throw Error("TraceUnavailable",error);
        return session.release();
    } catch(const std::exception& e){last_error=e.what();return nullptr;}
#else
    (void)file;last_error="CyInsight instrumentation was not compiled";return nullptr;
#endif
}
EXPORT void cyai_insight_stop(void* instance) {
#if CYMCP_INSIGHT_ENABLED
    auto* session=static_cast<cyi::Session*>(instance);session->Stop();delete session;
#else
    (void)instance;
#endif
}
