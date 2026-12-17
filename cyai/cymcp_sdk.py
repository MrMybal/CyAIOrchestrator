"""CyMCPSDK C ABI adapter; application use cases remain in the Python service."""
import ctypes
from functools import lru_cache
import secrets
import time
import json
import os
from pathlib import Path
import sys
import threading
import weakref
from . import __version__

PROFILES={'free':(False,False),'local_controlled':(False,True),'token_only':(True,False),'protected_access':(True,True)}
CALLBACK=ctypes.CFUNCTYPE(ctypes.c_void_p,ctypes.c_char_p,ctypes.c_char_p)
RELEASE=ctypes.CFUNCTYPE(None,ctypes.c_void_p)


def access_config(config):
    saved=config.get('mcp',{})
    if not isinstance(saved,dict):raise ValueError('MCP settings must be an object')
    # Missing settings select Free. Explicit choices and grants are never rewritten.
    profile=saved.get('profile',config.get('mcp_access_profile',config.get('settings',{}).get('mcp_access_profile','free')))
    if 'profile' not in saved and 'mcp_access_profile' not in config and 'mcp_access_profile' not in config.get('settings',{}) and any(k in saved for k in ['require_token','control_operations']):
        flags=(bool(saved.get('require_token',False)),bool(saved.get('control_operations',saved.get('require_token',False))))
        profile=next(name for name,settings in PROFILES.items() if settings==flags)
    profile=str(profile).lower().replace('-','_')
    if profile not in PROFILES:raise ValueError('Unknown local MCP profile: '+profile)
    require_token,controlled=PROFILES[profile]
    return {**saved,'profile':profile,'require_token':require_token,'control_operations':controlled,
            'allow_write':bool(saved.get('allow_write',not controlled)),
            'allow_global':bool(saved.get('allow_global',not controlled))}


@lru_cache(maxsize=1)
def load_library():
    name='cyai_mcp.dll' if os.name=='nt' else 'libcyai_mcp.so'
    roots=[Path(os.environ['CYAI_SDK_RUNTIME'])] if os.environ.get('CYAI_SDK_RUNTIME') else [Path(getattr(sys,'_MEIPASS',Path(__file__).parent.parent))/'cyai/native',Path(__file__).parent/'native',Path(__file__).parent.parent/'build-native-sdk/runtime']
    file=next((root/name for root in roots if (root/name).is_file()),None)
    if file is None:raise RuntimeError('CyMCPSDK adapter is missing. Run python scripts/build_cymcpsdk.py or repair the installation.')
    lib=ctypes.CDLL(str(file))
    for key in ['version','revision','error']:
        fn=getattr(lib,'cyai_sdk_'+key);fn.restype=ctypes.c_char_p;fn.argtypes=[]
    lib.cyai_sdk_free.argtypes=[ctypes.c_void_p];lib.cyai_sdk_free.restype=None
    lib.cyai_mcp_create.argtypes=[ctypes.c_char_p,ctypes.c_char_p,CALLBACK,RELEASE];lib.cyai_mcp_create.restype=ctypes.c_void_p
    lib.cyai_mcp_destroy.argtypes=[ctypes.c_void_p];lib.cyai_mcp_destroy.restype=None
    lib.cyai_mcp_advertisement.argtypes=[ctypes.c_void_p];lib.cyai_mcp_advertisement.restype=ctypes.c_void_p
    lib.cyai_mcp_handle.argtypes=[ctypes.c_void_p,ctypes.c_char_p,ctypes.c_char_p];lib.cyai_mcp_handle.restype=ctypes.c_void_p
    lib.cyai_mcp_app.argtypes=[ctypes.c_void_p,ctypes.c_char_p];lib.cyai_mcp_app.restype=ctypes.c_void_p
    lib.cyai_sdk_probe.argtypes=[ctypes.c_char_p,ctypes.c_int];lib.cyai_sdk_probe.restype=ctypes.c_void_p
    lib.cyai_sdk_remote.argtypes=[ctypes.c_char_p]*4;lib.cyai_sdk_remote.restype=ctypes.c_void_p
    if lib.cyai_sdk_version()!=b'0.8.0':raise RuntimeError('Rebuild the CyMCPSDK 0.8.0 adapter before starting CyAI.')
    lib.cyai_sdk_features.argtypes=[];lib.cyai_sdk_features.restype=ctypes.c_int
    if not lib.cyai_sdk_features()&4:raise RuntimeError('Rebuild the CyMCPSDK adapter: callback ownership ABI is outdated.')
    lib.cyai_mcp_cancel.argtypes=[ctypes.c_void_p];lib.cyai_mcp_cancel.restype=None
    lib.cyai_insight_start.argtypes=[ctypes.c_char_p];lib.cyai_insight_start.restype=ctypes.c_void_p
    lib.cyai_insight_stop.argtypes=[ctypes.c_void_p];lib.cyai_insight_stop.restype=None
    return lib


def json_result(lib,pointer):
    if not pointer:raise RuntimeError(lib.cyai_sdk_error().decode('utf-8','replace'))
    try:return json.loads(ctypes.string_at(pointer).decode('utf-8'))
    finally:lib.cyai_sdk_free(pointer)


def sdk_info():
    try:
        lib=load_library()
        return {'available':True,'version':lib.cyai_sdk_version().decode(),'revision':lib.cyai_sdk_revision().decode(),'code_mode':bool(lib.cyai_sdk_features()&1),'ai':bool(lib.cyai_sdk_features()&8),'insight':bool(lib.cyai_sdk_features()&2)}
    except (OSError,RuntimeError) as error:return {'available':False,'error':str(error)}


def probe(url,timeout_ms=1500):
    if not 1<=timeout_ms<=30000:raise ValueError('Probe timeout must be between 1 and 30000 ms')
    lib=load_library()
    return json_result(lib,lib.cyai_sdk_probe(url.encode('utf-8'),timeout_ms))


def action_tools():
    """All registered functions, searchable by their existing domain, with exact schemas."""
    from .app_mcp import ACTIONS
    return [{'name':op['domain']+'.'+name,'description':op['description'],'inputSchema':op['inputSchema'],
             'annotations':{'readOnlyHint':not op['write']}} for name,op in ACTIONS.items()]



def discovery_config(settings,code_mode_available=True):
    """Effective defaults; explicit user choices and custom documentation links survive."""
    saved=settings.get('discovery',{})
    if not isinstance(saved,dict):raise ValueError('MCP discovery settings must be an object')
    docs=saved.get('documentation',{})
    if not isinstance(docs,dict):raise ValueError('MCP documentation settings must be an object')
    enabled=saved.get('code_mode',bool(code_mode_available))
    if not isinstance(enabled,bool) or not isinstance(docs.get('enabled',True),bool):
        raise ValueError('MCP discovery switches must be boolean')
    return {**saved,'code_mode':enabled,'documentation':{'enabled':True,**docs}}


def documentation_entries(settings):
    config=discovery_config(settings)['documentation']
    if not config['enabled']:return []
    from .documentation import help_root
    root=help_root()
    entries=config.get('entries')
    if entries is None:
        entries=[{'id':'ai-guide','title':'CyAI agent API guide','uri':'cyai://documentation/agent-api','kind':'ai',
                  'format':'markdown','mime_type':'text/markdown','language':'en','read_path':'AgentAPI.md'},
                 {'id':'manual-en','title':'CyAI manual (English)','uri':(root/'Documentation.html').as_uri()+'#/en/start','format':'cydoc','language':'en'},
                 {'id':'manual-fr','title':'Manuel CyAI (français)','uri':(root/'Documentation.html').as_uri()+'#/fr/start','format':'cydoc','language':'fr'}]
        for locale in ('en','fr'):
            for page in sorted((root/'DocData/text'/locale).glob('*.md')):
                entries.append({'id':locale+'-'+page.stem,'title':locale+' / '+page.stem,
                                'uri':'cyai://documentation/'+locale+'/'+page.stem,'kind':'app','format':'markdown',
                                'language':locale,'mime_type':'text/markdown','read_path':str(page.relative_to(root))})
    if not isinstance(entries,list):raise ValueError('MCP documentation entries must be an array')
    result=[]
    for entry in entries:
        item={**entry,'version':entry.get('version',__version__)}
        if 'read_path' in item:
            path=(root/item['read_path']).resolve()
            if not path.is_relative_to(root) or not path.is_file():
                raise ValueError('Readable MCP documentation must be a bundled Documentation file')
            item['read_path']=str(path)
        result.append(item)
    return result


def unwrap_result(result):
    """Preserve native MCP errors, rather than turning a denial into a successful value."""
    if result.get('isError'):raise ValueError(next((b['text'] for b in result.get('content',[]) if b.get('type')=='text'),'MCP operation failed'))
    if 'structuredContent' in result:return result['structuredContent']
    content=result.get('content',[])
    if len(content)==1 and content[0].get('type')=='text':
        try:return json.loads(content[0]['text'])
        except ValueError:return content[0]['text']
    return result


class NativeEndpoint:
    def __init__(self,service,settings,*,tools=None,dispatch=None,control=None):
        from .app_mcp import ACTIONS,TOOLS as APP_TOOLS
        from .mcp import TOOLS
        self.lib=load_library();self.settings=settings;self.control=control
        self.owner=secrets.token_hex(24)
        buffers={};buffer_lock=threading.Lock()
        projects=settings.get('project_ids')
        if projects is not None and (not isinstance(projects,list) or not all(isinstance(p,str) for p in projects)):
            raise ValueError('mcp.project_ids must be an array of project identifiers')
        aliases={op['domain']+'.'+name:name for name,op in ACTIONS.items()}
        def host(name,arguments):
            try:
                from .mcp import call_tool
                from .app_mcp import resources,resource_read
                name=name.decode('utf-8');args=json.loads(arguments)
                if control:control.check()
                if name in aliases:name,args='cyai_call',{'action':aliases[name],'arguments':args}
                selected=list(projects) if projects is not None else [p['id'] for p in service.store.rows('SELECT id FROM projects')]
                if name in {'__schema_check','__schema_validate'}:
                    from jsonschema import Draft202012Validator
                    from referencing import Registry
                    if name=='__schema_check':Draft202012Validator.check_schema(args['schema'])
                    else:Draft202012Validator(args['schema'],registry=Registry()).validate(args['instance'])
                    value={}
                elif dispatch:value=dispatch(name,args)
                elif name=='resources/list':value={'resources':resources(service,selected)}
                elif name=='resources/read':value=resource_read(service,selected,args['uri'])
                else:value=call_tool(service,name,args,selected,settings['allow_write'],settings['allow_global'])
                if control:control.check()
                result={'ok':True,'value':service.engine.secrets.redact(value)}
            except Exception as error:result={'ok':False,'error':service.engine.secrets.redact(str(error))}
            # Foreign SDK worker threads have transient Python thread states:
            # retain each buffer until the C++ caller explicitly releases it.
            buffer=ctypes.create_string_buffer(json.dumps(result,ensure_ascii=False).encode('utf-8'))
            pointer=ctypes.addressof(buffer)
            with buffer_lock:buffers[pointer]=buffer
            return pointer
        def release(pointer):
            with buffer_lock:buffers.pop(pointer,None)
        self.callback=CALLBACK(host);self.release=RELEASE(release)
        self.callback_buffers=buffers
        definitions=action_tools()+(APP_TOOLS+TOOLS if tools is None else tools)
        # Preserve the full host JSON Schema dialect for declared external tools.
        definitions=[{**tool,'hostSchemaValidation':True} if tool['name'].startswith('outil__') else tool for tool in definitions]
        discovery=discovery_config(settings,bool(self.lib.cyai_sdk_features()&1))
        if discovery.get('code_mode',False) and not self.lib.cyai_sdk_features()&1:
            raise RuntimeError('Code Mode was not compiled. Disable mcp.discovery.code_mode or rebuild with --code-mode.')
        options={**settings,'app_version':__version__,'code_mode':bool(discovery.get('code_mode',False)),
                 'documentation':documentation_entries(settings),'page_size':20,
                 'read_tools':[t['name'] for t in definitions if t.get('annotations',{}).get('readOnlyHint')]+['list_projects','mission_status','mission_result','search_history'],
                 'read_actions':[name for name,op in ACTIONS.items() if not op['write']]}
        self.pointer=self.lib.cyai_mcp_create(json.dumps(definitions).encode(),json.dumps(options).encode(),self.callback,self.release)
        if not self.pointer:raise RuntimeError(self.lib.cyai_sdk_error().decode('utf-8','replace'))
        self.finalizer=weakref.finalize(self,self.lib.cyai_mcp_destroy,self.pointer)

    def app(self,request):return json_result(self.lib,self.lib.cyai_mcp_app(self.pointer,json.dumps(request).encode('utf-8')))
    def advertisement(self):return json_result(self.lib,self.lib.cyai_mcp_advertisement(self.pointer))
    def cancel(self):self.lib.cyai_mcp_cancel(self.pointer)
    def handle(self,request,scope=None):
        done=threading.Event()
        def watch():
            while not done.wait(.025):
                try:self.control.check()
                except Exception:self.cancel();return
        if self.control:
            self.control.check()
            watcher=threading.Thread(target=watch,name='CyAI-SDK-cancellation',daemon=True);watcher.start()
        try:
            result=json_result(self.lib,self.lib.cyai_mcp_handle(self.pointer,json.dumps(request,ensure_ascii=False).encode('utf-8'),(scope or self.owner).encode('ascii')))
            if self.control:self.control.check()
            return result
        finally:
            done.set()
            if self.control:watcher.join()
    def request(self,method,params=None,request_id=None,scope=None):
        # Internal/API connections use stateless MCP; wire IDs are preserved for CLI cancellation.
        params={**(params or {})}
        params.setdefault('_meta',{'io.modelcontextprotocol/protocolVersion':'2026-07-28',
                                   'io.modelcontextprotocol/clientCapabilities':{}})
        request={'jsonrpc':'2.0','method':method,'params':params}
        if not method.startswith('notifications/'):request['id']=request_id if request_id is not None else secrets.token_hex(12)
        result=self.handle(request,scope)
        if result is None:return {}
        if 'error' in result:raise ValueError(result['error']['message'])
        return result['result']


class InsightSession:
    """One app-owned shared native session. Stop only after all producers join."""
    _lock=threading.Lock()
    _active=False
    def __init__(self,file):
        self.lib=load_library();self.pointer=None
        with self._lock:
            if self._active:raise RuntimeError('CyAI already owns a CyInsight session')
            self.pointer=self.lib.cyai_insight_start(str(Path(file).resolve()).encode('utf-8'))
            if not self.pointer:raise RuntimeError(self.lib.cyai_sdk_error().decode('utf-8','replace'))
            type(self)._active=True
    def close(self):
        with self._lock:
            if self.pointer:self.lib.cyai_insight_stop(self.pointer);self.pointer=None;type(self)._active=False
    def __enter__(self):return self
    def __exit__(self,*_):self.close()


class LocalMcpEndpoint:
    """Attach the SDK endpoint to CyAI's existing loopback HTTP listener."""
    def __init__(self,service):
        self.service=service;self.current=None;self.key=None;self.lock=threading.Lock()
    def endpoint(self):
        settings=access_config(self.service.config)
        key=json.dumps(settings,sort_keys=True)
        with self.lock:
            if key!=self.key or self.current is None:
                self.current=NativeEndpoint(self.service,settings);self.key=key
            return self.current
    def close(self):
        with self.lock:self.current=None;self.key=None

class RemoteSession:
    """One SDK client's private retained-result owner, never a shared anonymous identity.

    An optional session directory uses the existing OS-protected SecretStore.
    No business command is retried when transport or validation fails.
    """
    def __init__(self,url,token='',session_dir=None):
        import hashlib
        from urllib.parse import urlsplit
        parsed=urlsplit(url)
        if parsed.scheme not in {'http','https'} or not parsed.netloc:raise ValueError('MCP URL must use HTTP or HTTPS')
        self.url=url;self.token=token;self.capability=None;self.lock=threading.Lock()
        self.store=None
        if session_dir is not None:
            from .security import SecretStore
            directory=Path(session_dir).expanduser().resolve();directory.mkdir(parents=True,exist_ok=True)
            self.store=SecretStore(directory)
        self.key='sdk-mcp-'+hashlib.sha256((url+'\\0'+token).encode()).hexdigest()

    def _identity(self):
        import urllib.request,urllib.error
        from urllib.parse import parse_qsl,urlsplit
        if any(key=='cyai_mcp_client' for key,_ in parse_qsl(urlsplit(self.url).query)):
            raise ValueError('Use --session-dir rather than putting an MCP capability in the configured URL')
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self,*_):return None
        headers={'Content-Type':'application/json','MCP-Protocol-Version':'2026-07-28','Mcp-Method':'server/discover'}
        if self.token:headers['Authorization']='Bearer '+self.token
        saved=self.store.get(self.key) if self.store else None
        if saved:headers['CyAI-Mcp-Client']=saved
        request={'jsonrpc':'2.0','id':'cyai-sdk-client','method':'server/discover','params':{
            '_meta':{'io.modelcontextprotocol/protocolVersion':'2026-07-28',
                     'io.modelcontextprotocol/clientCapabilities':{}}}}
        opener=urllib.request.build_opener(NoRedirect())
        def discover():
            req=urllib.request.Request(self.url,data=json.dumps(request).encode(),headers=headers)
            with opener.open(req,timeout=10) as response:
                # Identity is in the headers; never load a peer's documents/body.
                return response.headers.get('CyAI-Mcp-Client','')
        try:self.capability=discover()
        except urllib.error.HTTPError as error:
            if saved and error.code==404:
                # An expired endpoint/session can be renegotiated BEFORE a call.
                headers.pop('CyAI-Mcp-Client');self.capability=discover()
            else:self.capability=''
        except urllib.error.URLError:self.capability=''
        if self.store and self.capability:self.store.set(self.key,self.capability)

    def call(self,tool='',arguments=None):
        from urllib.parse import urlsplit,urlunsplit,parse_qsl,urlencode
        with self.lock:
            if self.capability is None:self._identity()
            url=self.url
            if self.capability:
                parts=urlsplit(url);query=parse_qsl(parts.query,keep_blank_values=True)
                query.append(('cyai_mcp_client',self.capability))
                url=urlunsplit((parts.scheme,parts.netloc,parts.path,urlencode(query),parts.fragment))
            lib=load_library()
            try:return json_result(lib,lib.cyai_sdk_remote(url.encode(),self.token.encode(),tool.encode(),json.dumps(arguments or {}).encode('utf-8')))
            except RuntimeError as error:
                message=str(error)
                if self.capability:message=message.replace(self.capability,'[MCP client]')
                raise RuntimeError(message) from None


def remote(url,tool='',arguments=None,token='',session_dir=None):
    return RemoteSession(url,token,session_dir).call(tool,arguments)


class ScopedEndpoints:
    """Authenticated stdio relays get private owners and never wider grants than the host."""
    def __init__(self,service):
        self.service=service;self.entries={};self.lock=threading.Lock()
    def handle(self,data):
        import re
        client=data.get('client_id','')
        if not isinstance(client,str) or not re.fullmatch(r'[0-9a-f]{48}',client):
            raise ValueError('Invalid SDK relay identity')
        settings=access_config(self.service.config)
        settings={**settings,'project_ids':data.get('project_ids',[]),
                  'allow_write':settings['allow_write'] and bool(data.get('allow_write',False)),
                  'allow_global':settings['allow_global'] and bool(data.get('allow_global',False))}
        key=(client,json.dumps(settings,sort_keys=True))
        with self.lock:
            now=time.monotonic()
            self.entries={k:v for k,v in self.entries.items() if now-v[0]<1800}
            if key not in self.entries:
                if len(self.entries)>=128:self.entries.pop(min(self.entries,key=lambda k:self.entries[k][0]))
                self.entries[key]=(now,NativeEndpoint(self.service,settings))
            endpoint=self.entries[key][1];self.entries[key]=(now,endpoint)
        return endpoint.handle(data['sdk_request'])
    def close(self):
        with self.lock:self.entries.clear()


def start_insight(service):
    file=os.environ.get('CYAI_SDK_TRACE_FILE') or service.config.get('mcp',{}).get('insight',{}).get('trace_file')
    if not file:return None
    try:return InsightSession(file)
    except (OSError,RuntimeError):
        # No path, script, arguments or exception content enters this diagnostic.
        service.store.log('warning','sdk.trace','CyInsight capture could not be started.')
        return None
