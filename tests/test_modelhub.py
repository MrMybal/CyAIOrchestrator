"""Real C++ client integration. Opt in with CYAI_TEST_MODELHUB_SERVICE; no personal profile."""
import hashlib
import http.server
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from cyai.local_models import LocalModels
from cyai.modelhub import Client, ModelHubError, ModelHubModels, SETUP_URL


def wait_job(manager, result):
    deadline=time.monotonic()+30
    while time.monotonic()<deadline:
        job=manager.jobs[result['job_id']]
        if job['status'] not in {'queued','running'}:
            if job['status']!='succeeded':raise AssertionError(job)
            return job
        time.sleep(.02)
    raise AssertionError('local job timed out')


def service_fixture(root):
    config={'models':[],'runtime':str(root/'llama-server.exe')}
    return SimpleNamespace(config={},plugins=SimpleNamespace(persist=lambda:None),
        store=SimpleNamespace(path=root/'db',log=lambda *args:None),components=SimpleNamespace(state=lambda:[]),
        engine=SimpleNamespace(connectors={'local':SimpleNamespace(config=config)},secrets=SimpleNamespace(redact=lambda text:text)))


class ModelHubTests(unittest.TestCase):
    def test_catalogue_is_background_and_paginates_without_mutating_config(self):
        with tempfile.TemporaryDirectory() as temp:
            manager=LocalModels(service_fixture(Path(temp)))
            gate=threading.Event();threads=[]
            class Fake:
                def call(self,op,args=None):
                    threads.append(threading.get_ident());gate.wait(2)
                    if op=='connect':return {}
                    offset=args['offset'];return {'models':[{'id':str(i)} for i in range(offset,min(105,offset+100))],'total':105}
            manager.modelhub=ModelHubModels(manager,lambda:Fake())
            self.assertEqual(manager.modelhub.state()['status'],'idle')
            request=manager.modelhub.refresh();self.assertIsNotNone(request['job_id'])
            self.assertEqual(manager.modelhub.state()['status'],'loading');gate.set()
            wait_job(manager,request)
            self.assertEqual(len(manager.modelhub.state()['models']),105)
            self.assertNotIn(threading.get_ident(),threads)
            self.assertEqual(manager.config['models'],[])

    def test_absent_or_incompatible_never_stops_existing_engine(self):
        with tempfile.TemporaryDirectory() as temp:
            manager=LocalModels(service_fixture(Path(temp)))
            manager.config['models']=[{'id':'shared','modelhub':{'id':'hub-id'},'path':'stale.gguf'}]
            for status in ['absent','incompatible','invalid','incomplete']:
                fake=Mock();fake.call.return_value={'status':status,'reasons':['not usable']}
                manager.modelhub=ModelHubModels(manager,lambda:fake)
                with patch.object(manager,'stop') as stop,patch('cyai.local_models.spawn') as spawn:
                    with self.assertRaises(ModelHubError):manager.start('shared')
                    stop.assert_not_called();spawn.assert_not_called()


@unittest.skipUnless(os.environ.get('CYAI_TEST_MODELHUB_SERVICE'),'set CYAI_TEST_MODELHUB_SERVICE for isolated real service tests')
class NativeModelHubTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory(prefix='cyai-hub-');cls.root=Path(cls.temp.name)
        cls.data=cls.root/'isolated-data';cls.data.mkdir()
        cls.service_exe=Path(os.environ['CYAI_TEST_MODELHUB_SERVICE']).resolve()
        cls.proc=subprocess.Popen([str(cls.service_exe),'--data',str(cls.data),'--port','0','--no-scan'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        cls.options={'data_directory':str(cls.data),'start_service':False,'request_timeout_ms':3000}
        cls.client=Client(cls.options)
        for attempt in range(100):
            try:cls.client.call('connect');break
            except ModelHubError:
                if cls.proc.poll() is not None:raise RuntimeError('isolated service exited')
                time.sleep(.05)
        else:raise RuntimeError('isolated service did not start')
        def string(text):
            raw=text.encode();return struct.pack('<Q',len(raw))+raw
        pairs=[string('general.architecture')+struct.pack('<I',8)+string('llama'),string('general.name')+struct.pack('<I',8)+string('CyAI test fixture'),string('tokenizer.ggml.model')+struct.pack('<I',8)+string('gpt2')]
        cls.weights=b'GGUF'+struct.pack('<IQQ',3,0,len(pairs))+b''.join(pairs)+bytes(20000)
        cls.gate=threading.Event();cls.gate.set();cls.started=threading.Event()
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_GET(self):
                cls.started.set();cls.gate.wait(10)
                self.send_response(200);self.send_header('Content-Length',str(len(cls.weights)));self.end_headers();self.wfile.write(cls.weights)
        cls.http=http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler)
        threading.Thread(target=cls.http.serve_forever,daemon=True).start()
        cls.base='http://127.0.0.1:'+str(cls.http.server_port)

    @classmethod
    def tearDownClass(cls):
        cls.gate.set();cls.client.close()
        # Stop only the subprocess owned by this test, never the user's resident service.
        subprocess.run([str(cls.service_exe.with_name('CyModelHubCli.exe')),'--data',str(cls.data),'stop'],capture_output=True,timeout=10)
        try:cls.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:cls.proc.terminate();cls.proc.wait(timeout=5)
        cls.http.shutdown();cls.http.server_close();cls.temp.cleanup()

    def test_01_connect_resolve_absent_install_join_and_shared_loading(self):
        client=self.client
        self.assertTrue(client.call('connect')['connected'])
        self.assertIsNone(client.call('resolve',{'wanted':'cyai-not-installed-fixture'}))
        self.assertEqual(client.call('check',{'repository':'cyai/absent-fixture','format':'gguf'})['status'],'absent')
        request={'base_url':self.base,'package':{'name':'CyAI fictional fixture','repository':'cyai/fictitious-model','revision':'a'*40,'format':'gguf','type':'model','modality':'text','architecture':'llama','entry':'fixture.gguf','files':[{'path':'fixture.gguf','size':len(self.weights),'sha256':hashlib.sha256(self.weights).hexdigest(),'role':'weights'}]}}
        self.gate.clear();self.started.clear()
        first=client.call('install',request);self.assertTrue(self.started.wait(5))
        second=client.call('install',request)
        self.assertTrue(second['joined']);self.assertEqual(first['job'],second['job'])
        self.gate.set();model=client.call('wait',second)
        self.assertEqual(model['state'],'ready')
        page=client.call('list',{'format':'gguf'});self.assertIn(model['id'],[m['id'] for m in page['models']])
        resolved=client.call('resolve',{'wanted':model['id']});self.assertEqual(resolved['id'],model['id'])
        strict=client.call('check',{'id':model['id'],'format':'gguf','architecture':'llama','integrity':'hashes'})
        self.assertEqual(strict['status'],'ready')
        wrong=client.call('check',{'id':model['id'],'architecture':'whisper'})
        self.assertEqual(wrong['status'],'incompatible')
        shared=Path(strict.get('entry') or strict['path']);self.assertEqual(shared.read_bytes(),self.weights)
        app_root=self.root/'app';app_root.mkdir()
        service=service_fixture(app_root);manager=LocalModels(service);manager.modelhub=ModelHubModels(manager,lambda:client)
        original={'id':'legacy','path':'keep.gguf','settings':{'context':8192}};manager.config['models'].append(original)
        wait_job(manager,manager.action('local_modelhub_refresh',{}))
        wait_job(manager,manager.action('local_modelhub_select',{'id':model['id']}))
        selected=manager.config['models'][-1];selected['settings']={'context':2048}
        wait_job(manager,manager.action('local_modelhub_select',{'id':model['id']}))
        self.assertEqual(len(manager.config['models']),2);self.assertEqual(selected['settings'],{'context':2048})
        self.assertEqual(selected['path'],str(shared));self.assertEqual(original['settings']['context'],8192)
        Path(manager.config['runtime']).touch()
        process=Mock(stdout=[],stderr=[]);process.poll.return_value=None
        with patch('cyai.local_models.spawn',return_value=process) as spawn,patch('cyai.local_models.request_json',return_value={}):
            manager.start(selected['id'])
            args=spawn.call_args.args[0];self.assertEqual(args[args.index('-m')+1],str(shared))
        process.poll.return_value=0
        with patch('cyai.local_models.stop_process'):manager.stop()
        self.assertTrue(client.call('connect')['connected']);self.assertIsNone(self.proc.poll())
        self.assertEqual(shared.read_bytes(),self.weights);self.assertFalse(manager.folder().exists())

    def test_02_existing_install_flow_uses_hub(self):
        app_root=self.root/'install-app';app_root.mkdir()
        manager=LocalModels(service_fixture(app_root));actual=self.client;seen=[]
        class Adapter:
            def call(self,op,args=None,progress=None):
                if op=='install':args={**args,'base_url':NativeModelHubTests.base};seen.append(op)
                return actual.call(op,args,progress)
        manager.modelhub=ModelHubModels(manager,lambda:Adapter())
        manager.remote_files=lambda repo:{'revision':'b'*40,'files':[{'name':'flow.gguf','bytes':len(self.weights),'sha256':hashlib.sha256(self.weights).hexdigest()}]}
        wait_job(manager,manager.install_model('cyai/install-flow','flow.gguf'))
        self.assertEqual(seen,['install']);self.assertEqual(len(manager.config['models']),1)
        self.assertIn('modelhub',manager.config['models'][0]);self.assertFalse(manager.folder().exists())

    def test_03_autostart_and_client_close_leave_service_running(self):
        data=self.root/'autostart-data';home=self.root/'autostart-home';home.mkdir()
        environment={key:str(home/key) for key in ['HF_HUB_CACHE','OLLAMA_MODELS','HF_HOME']}
        environment.update(USERPROFILE=str(home),HOME=str(home),CYMODELHUB_SERVICE=str(self.service_exe))
        try:
            with patch.dict(os.environ,environment):
                # Exercise the official environment override, with no app-side port or token.
                client=Client({'data_directory':str(data),'start_timeout_ms':10000})
                self.assertTrue(client.call('connect')['connected']);client.close()
                observer=Client({'data_directory':str(data),'start_service':False})
                try:self.assertTrue(observer.call('connect')['connected'])
                finally:observer.close()
        finally:
            subprocess.run([str(self.service_exe.with_name('CyModelHubCli.exe')),'--data',str(data),'stop'],capture_output=True,timeout=10)

    def test_04_service_unavailable_has_official_setup_link(self):
        client=Client({'data_directory':str(self.root/'unavailable'),'start_service':False,'request_timeout_ms':200})
        try:
            with self.assertRaises(ModelHubError) as raised:client.call('connect')
            self.assertEqual(raised.exception.code,'ServiceUnavailable');self.assertIn(SETUP_URL,str(raised.exception))
        finally:client.close()
