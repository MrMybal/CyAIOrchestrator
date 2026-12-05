"""CyMCPSDK C ABI adapter; application use cases remain in the Python service."""
import ctypes
import json
import os
from pathlib import Path
import sys
import threading
import weakref
from . import __version__

PROFILES={'free':(False,False),'local_controlled':(False,True),'token_only':(True,False),'protected_access':(True,True)}
CALLBACK=ctypes.CFUNCTYPE(ctypes.c_void_p,ctypes.c_char_p,ctypes.c_char_p)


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


def load_library():
    name='cyai_mcp.dll' if os.name=='nt' else 'libcyai_mcp.so'
    roots=[Path(getattr(sys,'_MEIPASS',Path(__file__).parent.parent))/'cyai/native',Path(__file__).parent/'native',Path(__file__).parent.parent/'build-native-sdk/runtime']
    file=next((root/name for root in roots if (root/name).is_file()),None)
    if file is None:raise RuntimeError('CyMCPSDK adapter is missing. Run python scripts/build_cymcpsdk.py or repair the installation.')
    lib=ctypes.CDLL(str(file))
    for key in ['version','revision','error']:
        fn=getattr(lib,'cyai_sdk_'+key);fn.restype=ctypes.c_char_p;fn.argtypes=[]
    lib.cyai_sdk_free.argtypes=[ctypes.c_void_p];lib.cyai_sdk_free.restype=None
    lib.cyai_mcp_create.argtypes=[ctypes.c_char_p,ctypes.c_char_p,CALLBACK];lib.cyai_mcp_create.restype=ctypes.c_void_p
    lib.cyai_mcp_destroy.argtypes=[ctypes.c_void_p];lib.cyai_mcp_destroy.restype=None
    lib.cyai_mcp_advertisement.argtypes=[ctypes.c_void_p];lib.cyai_mcp_advertisement.restype=ctypes.c_void_p
    lib.cyai_mcp_handle.argtypes=[ctypes.c_void_p,ctypes.c_char_p,ctypes.c_char_p];lib.cyai_mcp_handle.restype=ctypes.c_void_p
    lib.cyai_mcp_app.argtypes=[ctypes.c_void_p,ctypes.c_char_p];lib.cyai_mcp_app.restype=ctypes.c_void_p
    lib.cyai_sdk_probe.argtypes=[ctypes.c_char_p,ctypes.c_int];lib.cyai_sdk_probe.restype=ctypes.c_void_p
    lib.cyai_sdk_remote.argtypes=[ctypes.c_char_p]*4;lib.cyai_sdk_remote.restype=ctypes.c_void_p
    return lib


def json_result(lib,pointer):
    if not pointer:raise RuntimeError(lib.cyai_sdk_error().decode('utf-8','replace'))
    try:return json.loads(ctypes.string_at(pointer).decode('utf-8'))
    finally:lib.cyai_sdk_free(pointer)


def sdk_info():
    try:
        lib=load_library()
        return {'available':True,'version':lib.cyai_sdk_version().decode(),'revision':lib.cyai_sdk_revision().decode()}
    except (OSError,RuntimeError) as error:return {'available':False,'error':str(error)}


def probe(url,timeout_ms=1500):
    if not 1<=timeout_ms<=30000:raise ValueError('Probe timeout must be between 1 and 30000 ms')
    lib=load_library()
    return json_result(lib,lib.cyai_sdk_probe(url.encode('utf-8'),timeout_ms))


class NativeEndpoint:
    def __init__(self,service,settings):
        from .app_mcp import ACTIONS,TOOLS as APP_TOOLS
        from .mcp import TOOLS
        self.lib=load_library()
        self.settings=settings
        buffers=threading.local()
        projects=settings.get('project_ids')
        if projects is not None and (not isinstance(projects,list) or not all(isinstance(p,str) for p in projects)):
            raise ValueError('mcp.project_ids must be an array of project identifiers')
        def host(name,arguments):
            try:
                from .mcp import call_tool
                from .app_mcp import resources,resource_read
                name=name.decode('utf-8');args=json.loads(arguments)
                selected=list(projects) if projects is not None else [p['id'] for p in service.store.rows('SELECT id FROM projects')]
                if name=='resources/list':value={'resources':resources(service,selected)}
                elif name=='resources/read':value=resource_read(service,selected,args['uri'])
                else:value=call_tool(service,name,args,selected,settings['allow_write'],settings['allow_global'])
                result={'ok':True,'value':service.engine.secrets.redact(value)}
            except Exception as error:result={'ok':False,'error':service.engine.secrets.redact(str(error))}
            # The native caller copies the buffer before returning on this worker.
            buffers.result=ctypes.create_string_buffer(json.dumps(result,ensure_ascii=False).encode('utf-8'))
            return ctypes.addressof(buffers.result)
        self.callback=CALLBACK(host)
        options={**settings,'app_version':__version__,
                 'read_tools':['cyai_actions','list_projects','mission_status','mission_result','search_history'],
                 'read_actions':[name for name,op in ACTIONS.items() if not op['write']]}
        self.pointer=self.lib.cyai_mcp_create(json.dumps(APP_TOOLS+TOOLS).encode(),json.dumps(options).encode(),self.callback)
        if not self.pointer:raise RuntimeError(self.lib.cyai_sdk_error().decode('utf-8','replace'))
        # A request holds this object until the native call and callback finish.
        self.finalizer=weakref.finalize(self,self.lib.cyai_mcp_destroy,self.pointer)

    def app(self,request):return json_result(self.lib,self.lib.cyai_mcp_app(self.pointer,json.dumps(request).encode('utf-8')))
    def advertisement(self):return json_result(self.lib,self.lib.cyai_mcp_advertisement(self.pointer))
    def handle(self,request,scope):return json_result(self.lib,self.lib.cyai_mcp_handle(self.pointer,json.dumps(request,ensure_ascii=False).encode('utf-8'),scope.encode('ascii')))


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

def remote(url,tool='',arguments=None,token=''):
    lib=load_library()
    return json_result(lib,lib.cyai_sdk_remote(url.encode(),token.encode(),tool.encode(),json.dumps(arguments or {}).encode('utf-8')))
