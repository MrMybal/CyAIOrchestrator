"""Shared GGUF selection through the real CyModelHub C++ client (no Python HTTP client)."""
import ctypes
import json
import os
from pathlib import Path
import sys
import threading
import weakref

SETUP_URL='https://github.com/MrMybal/CyModelHub/releases/latest'
PROGRESS=ctypes.CFUNCTYPE(None,ctypes.c_char_p)

class ModelHubError(RuntimeError):
    def __init__(self,code,message):
        self.code=code;self.setup_url=SETUP_URL if code=='ServiceUnavailable' else ''
        super().__init__(message+(' · '+SETUP_URL if self.setup_url else ''))

class Client:
    def __init__(self,options=None):
        name='cyai_modelhub.dll' if os.name=='nt' else 'libcyai_modelhub.so'
        roots=[Path(getattr(sys,'_MEIPASS',Path(__file__).parent.parent))/'cyai/native',Path(__file__).parent/'native',Path(__file__).parent.parent/'build-native-sdk/runtime']
        file=next((root/name for root in roots if (root/name).is_file()),None)
        if not file:raise ModelHubError('ClientNotBuilt','Build the CyModelHub client adapter with python scripts/build_cymcpsdk.py, or repair CyAI.')
        self.lib=ctypes.CDLL(str(file))
        self.lib.cyai_modelhub_create.argtypes=[ctypes.c_char_p];self.lib.cyai_modelhub_create.restype=ctypes.c_void_p
        self.lib.cyai_modelhub_destroy.argtypes=[ctypes.c_void_p];self.lib.cyai_modelhub_destroy.restype=None
        self.lib.cyai_modelhub_free.argtypes=[ctypes.c_void_p];self.lib.cyai_modelhub_free.restype=None
        self.lib.cyai_modelhub_request.argtypes=[ctypes.c_void_p,ctypes.c_char_p,ctypes.c_char_p,PROGRESS];self.lib.cyai_modelhub_request.restype=ctypes.c_void_p
        self.pointer=self.lib.cyai_modelhub_create(json.dumps(options or {},ensure_ascii=False).encode('utf-8'))
        if not self.pointer:raise ModelHubError('InvalidOptions','Could not initialize the CyModelHub client')
        self.finalizer=weakref.finalize(self,self.lib.cyai_modelhub_destroy,self.pointer)
    def close(self):self.finalizer()
    def call(self,operation,arguments=None,progress=None):
        if not self.finalizer.alive:raise ModelHubError('ClientClosed','CyModelHub client is closed')
        def on_progress(raw):
            if progress:
                try:progress(json.loads(raw.decode('utf-8')))
                except Exception:pass
        callback=PROGRESS(on_progress)
        pointer=self.lib.cyai_modelhub_request(self.pointer,operation.encode('ascii'),json.dumps(arguments or {},ensure_ascii=False).encode('utf-8'),callback)
        if not pointer:raise ModelHubError('ClientError','CyModelHub client returned no response')
        try:result=json.loads(ctypes.string_at(pointer).decode('utf-8'))
        finally:self.lib.cyai_modelhub_free(pointer)
        if not result['ok']:raise ModelHubError(result['error']['code'],result['error']['message'])
        return result['value']

class ModelHubModels:
    def __init__(self,local,client_factory=None):
        self.local=local;self.service=local.service;self.client_factory=client_factory
        self.lock=threading.Lock();self.client=None;self.client_key=None
        self.snapshot={'status':'idle','models':[],'total':0,'setup_url':SETUP_URL}
    def connection(self):
        config=getattr(self.service,'config',{})
        paths=config.get('software_paths',{})
        executable=paths.get('cymodelhub') or paths.get('cymodelhubservice') or ''
        with self.lock:
            if self.client is None or self.client_key!=executable:
                # Empty options let the C++ client own address, credentials and startup discovery.
                self.client=self.client_factory() if self.client_factory else Client({'service_executable':executable})
                self.client_key=executable
            return self.client
    def state(self):
        with self.lock:return {**self.snapshot,'service_executable':getattr(self.service,'config',{}).get('software_paths',{}).get('cymodelhub','')}
    def refresh(self,text=''):
        with self.lock:self.snapshot={**self.snapshot,'status':'loading','error':''}
        def work(progress):
            try:
                client=self.connection();client.call('connect')
                page={'models':[],'total':0}
                while True:
                    batch=client.call('list',{'format':'gguf','text':text,'limit':100,'offset':len(page['models'])})
                    page['models'].extend(batch['models']);page['total']=batch['total']
                    if not batch['models'] or len(page['models'])>=page['total']:break
                with self.lock:self.snapshot={'status':'ready',**page,'text':text,'setup_url':SETUP_URL}
            except Exception as error:
                with self.lock:self.snapshot={**self.snapshot,'status':'error','error':str(error),'error_code':getattr(error,'code','ClientError')}
                raise
        return self.local.job('Catalogue CyModelHub'+(' · '+text if text else ''),work)
    @staticmethod
    def requirement(model):
        need={'id':model['id'],'format':'gguf','type':'model','modality':'text','integrity':'sizes'}
        for key in ['architecture','quantization','revision','variant']:
            if model.get(key):need[key]=model[key]
        return need
    def ready(self,need,progress=None):
        client=self.connection();found=client.call('check',need)
        if found['status']=='unverified' and found.get('model'):
            installation=client.call('verify',{'id':found['model']['id'],'hashes':True})
            client.call('wait',installation,progress)
            found=client.call('check',need)
        if found['status']!='ready':
            reason='; '.join(found.get('reasons',[])) or json.dumps(found.get('problems',[]),ensure_ascii=False)
            raise ModelHubError(found['status'],'CyModelHub: '+found['status']+(' · '+reason if reason!='[]' else ''))
        path=Path(found.get('entry') or found['path'])
        if not path.is_file() or path.suffix.lower()!='.gguf':raise ModelHubError('incompatible','The local engine needs a single GGUF file')
        return found,path
    def select(self,identifier):
        def work(progress):
            need={'id':identifier,'format':'gguf','type':'model','modality':'text','integrity':'sizes'}
            found,path=self.ready(need)
            self.local.add(path,found['model']['name'],found['model'].get('sha256',''),shared=found['model'])
        return self.local.job('Sélection CyModelHub · '+identifier,work)
    def load_path(self,model):
        return self.ready(self.requirement(model['modelhub']))[1]
    def install(self,repo,filename):
        def work(progress):
            info=self.local.remote_files(repo)
            file=next((f for f in info['files'] if f['name']==filename),None)
            if not file:raise ValueError('Fichier GGUF absent du dépôt.')
            need={'repository':repo,'revision':info['revision'],'file':filename,'format':'gguf','type':'model','modality':'text','integrity':'hashes' if file.get('sha256') else 'sizes'}
            if file.get('sha256'):need['sha256']=file['sha256']
            if file.get('bytes'):need['files']=[{'path':filename,'size':file['bytes'],**({'sha256':file['sha256']} if file.get('sha256') else {})}]
            client=self.connection();found=client.call('check',need)
            def update(event):progress(event.get('received',event.get('done',0)),event.get('total',0))
            if found['status'] in {'absent','installing','incomplete'}:
                package={'name':repo.replace('/','--')+'--'+Path(filename).name,'repository':repo,'revision':info['revision'],'format':'gguf','type':'model','modality':'text','application':'CyAIOrchestrator','entry':filename,'files':[{'path':filename,**({'size':file['bytes']} if file.get('bytes') else {}),**({'sha256':file['sha256']} if file.get('sha256') else {}),'role':'weights'}]}
                ticket=client.call('install',{'package':package})
                if ticket.get('joined'):progress(0,0,'Installation CyModelHub déjà en cours : suivi partagé.')
                client.call('wait',ticket,update)
            found,path=self.ready(need,update)
            self.local.add(path,found['model']['name'],found['model'].get('sha256',''),shared=found['model'])
        return self.local.job('Installation partagée · '+repo+' / '+filename,work)