// SPDX-License-Identifier: AGPL-3.0-only
// C ABI for the Python host. All service discovery/auth/startup stays in CyModelHub::Client.
#include <cymodelhub/client.hpp>
#include <cstdlib>
#include <cstring>
using namespace cymodelhub;
#ifdef _WIN32
#define EXPORT extern "C" __declspec(dllexport)
#else
#define EXPORT extern "C" __attribute__((visibility("default")))
#endif
using Progress=void(*)(const char*);
namespace {
std::string path_text(const std::filesystem::path& path){auto value=path.u8string();return {value.begin(),value.end()};}
std::filesystem::path path_of(const std::string& value){return std::filesystem::path(std::u8string(value.begin(),value.end()));}
char* returned(const Json& value){auto text=value.dump();auto* p=static_cast<char*>(std::malloc(text.size()+1));if(!p)throw std::bad_alloc();std::memcpy(p,text.c_str(),text.size()+1);return p;}
ModelFile file_of(const Json& j){ModelFile f;f.path=j.at("path");if(j.contains("size")&&!j["size"].is_null())f.size=j["size"].get<std::uint64_t>();f.sha256=j.value("sha256","");f.role=j.value("role","");f.required=j.value("required",true);return f;}
Requirement requirement(const Json& j){Requirement r;
#define FIELD(name) r.name=j.value(#name,std::string());
 FIELD(id) FIELD(repository) FIELD(name) FIELD(file) FIELD(sha256) FIELD(revision) FIELD(variant) FIELD(format) FIELD(architecture) FIELD(quantization) FIELD(type) FIELD(modality)
#undef FIELD
 r.integrity=j.value("integrity","sizes");for(const auto& f:j.value("files",Json::array()))r.files.push_back(file_of(f));return r;}
Package package(const Json& j){Package p;
#define FIELD(name) p.name=j.value(#name,std::string());
 FIELD(name) FIELD(repository) FIELD(revision) FIELD(variant) FIELD(source) FIELD(url) FIELD(application) FIELD(format) FIELD(type) FIELD(modality) FIELD(architecture) FIELD(quantization) FIELD(entry)
#undef FIELD
 for(const auto& f:j.at("files"))p.files.push_back(file_of(f));p.dependencies=j.value("dependencies",Json::array());return p;}
Json model_json(const Model& m){auto j=m.raw;j["path"]=path_text(m.path);return j;}
Json installation_json(const Installation& i){auto j=i.raw;j["job"]=i.job;j["ticket"]=i.ticket;j["idempotencyKey"]=i.idempotency_key;j["joined"]=i.joined;j["destination"]=path_text(i.destination);return j;}
}
EXPORT void* cyai_modelhub_create(const char* raw){try{auto j=Json::parse(raw);Options options;options.service_executable=path_of(j.value("service_executable",""));options.data_directory=path_of(j.value("data_directory",""));options.start_service=j.value("start_service",true);options.start_timeout=std::chrono::milliseconds(j.value("start_timeout_ms",15000));options.request_timeout=std::chrono::milliseconds(j.value("request_timeout_ms",60000));return new Client(options);}catch(...){return nullptr;}}
EXPORT void cyai_modelhub_destroy(void* client){delete static_cast<Client*>(client);}
EXPORT void cyai_modelhub_free(void* p){std::free(p);}
EXPORT char* cyai_modelhub_request(void* pointer,const char* method,const char* arguments,Progress progress){
 try{
  auto& client=*static_cast<Client*>(pointer);auto args=Json::parse(arguments);const std::string operation(method);Json value;
  if(operation=="connect"){client.connect();value={{"connected",true},{"endpoint",client.endpoint()}};}
  else if(operation=="list"){
   Query q;q.text=args.value("text","");q.format=args.value("format","");q.type=args.value("type","");q.modality=args.value("modality","");q.architecture=args.value("architecture","");q.offset=args.value("offset",0U);q.limit=args.value("limit",100U);
   std::size_t total=0;auto models=client.list(q,&total);auto items=Json::array();for(const auto& m:models)items.push_back(model_json(m));value={{"models",items},{"total",total}};
  }else if(operation=="resolve"){auto m=client.resolve(args.at("wanted"),args.value("type",""),args.value("modality",""));value=m?model_json(*m):Json();}
  else if(operation=="check"){
   auto found=client.check(requirement(args));value=found.raw;value["status"]=found.status_name;value["path"]=path_text(found.path);value["entry"]=path_text(found.entry);value["root"]=path_text(found.root);value["reasons"]=found.reasons;value["problems"]=found.problems;if(found.model)value["model"]=model_json(*found.model);
  }else if(operation=="install"){
   InstallRequest request;request.repository=args.value("repository","");request.file=args.value("file","");request.revision=args.value("revision","");request.variant=args.value("variant","");request.sha256=args.value("sha256","");request.url=args.value("url","");request.token=args.value("token","");request.idempotency_key=args.value("idempotencyKey","");request.base_url=args.value("base_url","");if(args.contains("package"))request.package=package(args["package"]);
   value=installation_json(client.install(std::move(request)));
  }else if(operation=="verify"){value=installation_json(client.verify(args.at("id"),args.value("hashes",true)));}
  else if(operation=="wait"){
   Installation installation;installation.job=args.at("job");installation.ticket=args.value("ticket","");installation.raw=args;
   value=model_json(client.wait(installation,std::chrono::milliseconds(args.value("timeout_ms",21600000LL)),[progress](const Json& event){if(progress)progress(event.dump().c_str());}));
  }else throw Error("UnknownOperation","Unsupported application client operation");
  return returned({{"ok",true},{"value",value}});
 }catch(const Error& error){return returned({{"ok",false},{"error",{{"code",error.code},{"message",error.what()}}}});}
 catch(const std::exception& error){return returned({{"ok",false},{"error",{{"code","ClientError"},{"message",error.what()}}}});}
}