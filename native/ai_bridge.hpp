// SPDX-License-Identifier: AGPL-3.0-only
// Included once by bridge.cpp. No credentials or callbacks survive an AI request.
#pragma once
#include <cymcp/ai.hpp>
#include <limits>

namespace {
struct AiHandle {
    Cancellation cancel;
    std::unique_ptr<Process> process;
};

struct AiHost {
    HostCallback call;
    HostRelease release;
    Json operator()(const char* method, const Json& value) const {
        auto body = value.dump(-1, ' ', false, Json::error_handler_t::replace);
        const char* response = call(method, body.c_str());
        if (!response) throw Error("Cancelled", "Host stopped the AI request");
        std::unique_ptr<const void, HostRelease> owner(response, release);
        return parse_json(response, provider_message_limit);
    }
};

ProcessOptions process_options(const Json& request) {
    ProcessOptions options;
    options.executable = std::filesystem::u8path(request.at("executable").get<std::string>());
    options.cwd = std::filesystem::u8path(request.at("cwd").get<std::string>());
    options.arguments = request.at("args").get<std::vector<std::string>>();
    options.environment = request.at("env").get<std::map<std::string, std::string>>();
    return options;
}

Json ai_http(const Json& req, AiHost host, const Cancellation& cancel) {
    HttpRequest http;
    http.url = req.at("url");
    http.method = req.at("method");
    http.headers = req.at("headers").get<std::map<std::string, std::string>>();
    http.body = req.value("body", "");
    http.max_response_bytes = provider_message_limit;
    auto timeout = std::chrono::milliseconds(req.at("timeout_ms").get<int>());
    http.timeout = timeout;
    std::string pending;
    ChunkSink stream;
    if (req.value("stream", false)) {
        http.idle_timeout = timeout;
        http.timeout = std::chrono::milliseconds(0);
        http.error_body_limit = 65536;
        http.max_response_bytes = std::numeric_limits<std::size_t>::max();
        stream = [&](const char* bytes, std::size_t n) {
            // HTTP chunk boundaries can split both JSON and UTF-8 code points.
            pending.append(bytes, n);
            std::size_t start = 0, end;
            while ((end = pending.find('\n', start)) != std::string::npos) {
                cancel.check();
                host("line", pending.substr(start, end-start+1));
                start = end+1;
            }
            pending.erase(0, start);
            if (pending.size() > provider_message_limit)
                throw Error("ResponseTooLarge", "AI stream line is too large");
            return true;
        };
    }
    auto response = HttpClient().perform(http, cancel, stream);
    if (!pending.empty() && response.status >= 200 && response.status < 300)
        host("line", pending);
    return {{"status", response.status}, {"body", response.body}};
}

Json ai_provider(const Json& req, AiHost host, const Cancellation& cancel) {
    const std::string id = req.at("provider");
    ProviderConfig config;
    config.settings = req.value("settings", Json::object());
    config.api_key = req.value("key", "");
    if (req.contains("executable")) config.process = process_options(req);
    auto messages = req.value("messages", Json::array());
    CallContext ctx;
    ctx.cancellation = cancel;
    std::string tool_id;
    ctx.events = [&](const Event& e) {
        Json data = e.data;
        if (e.type == "ToolStarted") tool_id = data.value("id","");
        if (e.type == "UsageUpdated" && !messages.empty() && messages.back().contains("_cymcp_native"))
            data = {{"usage",data},{"native",messages.back().at("_cymcp_native")}};
        host(e.type.c_str(), data);
    };
    if (req.contains("tools") && !req.at("tools").empty()) {
        // Only definitions chosen for this control are exposed. The host checks both
        // the complete schema and the live approval policy before executing anything.
        auto registry = std::make_shared<Registry>(Policy::allow_all());
        for (const auto& t : req.at("tools")) {
            Operation op;
            op.name = t.at("name");
            op.description = t.value("description","");
            op.input_schema = t.at("inputSchema");
            auto validation = std::make_shared<SchemaValidation>();
            validation->check = [](const Json& schema) {
                if (!schema.is_object()) throw Error("InvalidSchema","Tool schema must be an object");
            };
            validation->validate = [host](const Json& args, const Json& schema) {
                if (!host("validate", {{"args",args},{"schema",schema}}).get<bool>())
                    throw Error("InvalidParameters", "Invalid tool arguments");
            };
            op.schema_validation = validation;
            op.handler = [host, name=op.name, &tool_id](const Json& args, const CallContext& context) {
                context.cancellation.check();
                auto result = host("invoke", {{"name",name},{"id",tool_id},{"input",args}});
                context.cancellation.check();
                return result;
            };
            registry->add(std::move(op));
        }
        config.tools = registry;
    }
    auto provider = ProviderRegistry().create(id, config);
    // Stateless API providers authenticate the request itself. connect() is a
    // separate catalogue probe, which would require model-listing permissions
    // for every generation (and duplicate the models request).
    if (id != "openai" && id != "anthropic" && id != "ollama" &&
        id != "openrouter" && id != "llama.cpp")
        throw Error("InvalidProvider", "Unsupported API provider");
    if (id != "ollama" && id != "llama.cpp" && config.api_key.empty())
        throw Error("AuthenticationRequired", "API key required");
    if (req.at("op") == "models") return provider->list_models(ctx);
    auto session = provider->start_session(req.at("model").get<std::string>(), {}, ctx);
    auto result = provider->send(session, messages, ctx);
    return {{"text",result.text},{"reason",result.finish_reason},{"usage",result.usage}};
}

Json ai_exchange(AiHandle& h, const Json& req, AiHost host) {
    const std::string op = req.at("op");
    if (op == "providers") return ProviderRegistry().describe();
    if (op == "http") return ai_http(req,host,h.cancel);
    if (op == "send" || op == "models") return ai_provider(req,host,h.cancel);
    if (op == "spawn") {
        if (h.process) throw Error("InvalidState","Process already started");
        h.process = std::make_unique<Process>(process_options(req));
        return true;
    }
    if (!h.process) throw Error("InvalidState","Process was not started");
    if (op == "write") {
        h.process->write(req.at("text").get<std::string>(),h.cancel);
        return true;
    }
    if (op == "eof") {
        h.process->close_input();
        return true;
    }
    if (op == "pump") {
        ProcessLine line;
        try {
            while (h.process->next(line,h.cancel))
                host(line.stderr_stream ? "stderr" : "stdout",line.text);
            return h.process->wait(h.cancel);
        } catch (...) {
            h.process->terminate();
            throw;
        }
    }
    throw Error("InvalidOperation","Unknown CyAI SDK operation");
}
}

EXPORT void* cyai_ai_create() {
    try {return new AiHandle();}
    catch (...) {return nullptr;}
}
EXPORT void cyai_ai_cancel(void* handle) {static_cast<AiHandle*>(handle)->cancel.cancel();}
EXPORT void cyai_ai_destroy(void* handle) {delete static_cast<AiHandle*>(handle);}
EXPORT char* cyai_ai_exchange(void* handle, const char* input, HostCallback call, HostRelease release) {
    try {
        try {
            auto result = ai_exchange(*static_cast<AiHandle*>(handle),
                                      parse_json(input,provider_message_limit),{call,release});
            return returned({{"result",std::move(result)}});
        } catch (const Error& e) {
            return returned({{"code",e.code},{"detail",e.what()},{"provider_code",e.provider_code}});
        } catch (const std::exception&) {
            // JSON conversion errors can include the original request (and its credentials).
            return returned({{"code","InvalidRequest"},{"detail","Invalid SDK request or response"}});
        }
    } catch (...) {
        last_error = "CyMCPSDK AI bridge failure";
        return nullptr;
    }
}
