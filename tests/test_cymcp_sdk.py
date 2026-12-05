"""Real HTTP, SDK discovery and business calls against an isolated CyAI service."""
import copy,json,os,re,subprocess,sys,threading,unittest,urllib.error,urllib.request,urllib.parse
import test_core
from cyai.cymcp_sdk import access_config,probe,remote,sdk_info
from cyai.server import make_server

@unittest.skipUnless(sdk_info()['available'],'Build the native CyMCPSDK adapter first')
class SdkHttpTests(unittest.TestCase):
    def setUp(self):
        self.fixture=test_core.CoreTests();self.fixture.setUp()
        self.service=self.fixture.service
        self.server,self.token=make_server(self.service,0)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.url='http://127.0.0.1:'+str(self.server.server_port)
    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.thread.join();self.fixture.tearDown()
    def request(self,path,body=None,headers=None,method=None):
        raw=json.dumps(body).encode() if body is not None else None
        request=urllib.request.Request(self.url+path,data=raw,headers={'Content-Type':'application/json',**(headers or {})},method=method)
        try:response=urllib.request.urlopen(request,timeout=10)
        except urllib.error.HTTPError as error:response=error
        with response:
            content=response.read()
            return response.status,json.loads(content) if content else None,dict(response.headers)
    def rpc(self,method,params=None,token=False,client=None):
        metadata={'io.modelcontextprotocol/protocolVersion':'2026-07-28','io.modelcontextprotocol/clientCapabilities':{}}
        params={**(params or {}),'_meta':metadata}
        headers={'MCP-Protocol-Version':'2026-07-28','Mcp-Method':method}
        if method=='tools/call':headers['Mcp-Name']=params['name']
        if method=='resources/read':headers['Mcp-Name']=params['uri']
        if token:headers['Authorization']='Bearer '+self.token
        if client:headers['CyAI-Mcp-Client']=client
        return self.request('/mcp',{'jsonrpc':'2.0','id':1,'method':method,'params':params},headers)
    def call(self,action,args,token=False):
        return self.rpc('tools/call',{'name':'cyai_call','arguments':{'action':action,'arguments':args}},token)
    def test_every_entrypoint_script_is_served_including_the_close_guard(self):
        with urllib.request.urlopen(self.url+'/',timeout=10) as response:html=response.read().decode()
        scripts=re.findall(r'<script[^>]+src="([^"]+)"',html)
        self.assertIn('app-lifecycle.js',scripts)
        for source in scripts:
            with self.subTest(source=source),urllib.request.urlopen(urllib.parse.urljoin(self.url+'/',source),timeout=10) as response:
                self.assertEqual(response.status,200)
                self.assertIn('javascript',response.headers['Content-Type'])

    def test_free_discovery_and_native_probe(self):
        code,ad,_=self.request('/.well-known/cymcp')
        self.assertEqual(code,200);self.assertEqual(set(ad),{'protocol','path','name','version','requiresToken'})
        self.assertFalse(ad['requiresToken']);self.assertEqual(ad['path'],'/mcp')
        result=probe(self.url+'/mcp',3000)
        self.assertEqual(result['status'],'active');self.assertEqual(result['name'],'CyAI Orchestrator');self.assertEqual(result['protocol'],'2026-07-28')
        code,result,_=self.rpc('tools/list');self.assertEqual(code,200)
        self.assertIn('cy_tools_call',[t['name'] for t in result['result']['tools']])
    def test_free_executes_real_business_write_without_token(self):
        code,result,_=self.call('save_memory',{'project_id':self.fixture.project,'content':'SDK integration decision','category':'Architecture','validated':True})
        self.assertEqual(code,200);self.assertFalse(result['result'].get('isError'),result)
        self.assertEqual(self.service.memory(self.fixture.project)[0]['content'],'SDK integration decision')
    def test_protected_advertisement_is_public_but_tools_require_token(self):
        self.service.config['mcp']={'profile':'protected_access'}
        before=copy.deepcopy(self.service.config)
        code,ad,_=self.request('/.well-known/cymcp');self.assertEqual(code,200);self.assertTrue(ad['requiresToken'])
        self.assertEqual(self.rpc('tools/list')[0],401)
        self.assertEqual(probe(self.url+'/mcp',3000)['status'],'authentication_required')
        self.assertEqual(self.rpc('tools/list',token=True)[0],200)
        _,result,_=self.call('save_memory',{'project_id':self.fixture.project,'content':'Forbidden'},token=True)
        self.assertTrue(result['result']['isError']);self.assertFalse(self.service.memory(self.fixture.project))
        self.assertEqual(self.service.config,before)
    def test_local_controlled_and_explicit_grants_are_preserved(self):
        self.service.config['mcp']={'profile':'local_controlled','project_ids':[self.fixture.project]}
        self.assertFalse(self.request('/.well-known/cymcp')[1]['requiresToken'])
        self.assertFalse(self.call('get_project',{'project_id':self.fixture.project})[1]['result'].get('isError'))
        self.assertTrue(self.call('save_memory',{'project_id':self.fixture.project,'content':'Denied'})[1]['result']['isError'])
        self.service.config['mcp']['allow_write']=True
        self.assertFalse(self.call('save_memory',{'project_id':self.fixture.project,'content':'Explicit grant'})[1]['result'].get('isError'))
    def test_token_only_permits_business_write_after_authentication(self):
        self.service.config['mcp']={'profile':'token_only'}
        self.assertEqual(self.rpc('tools/list')[0],401)
        self.assertFalse(self.call('save_memory',{'project_id':self.fixture.project,'content':'Token grant'},True)[1]['result'].get('isError'))
    def test_sdk_native_client_connects_and_calls_real_operation_in_free(self):
        tools=remote(self.url+'/mcp')
        self.assertIn('cy_tools_call',[t['name'] for t in tools])
        result=remote(self.url+'/mcp','cyai_call',{'action':'save_memory','arguments':{'project_id':self.fixture.project,'content':'Native SDK client'}})
        self.assertFalse(result.get('isError'),result)
        self.assertEqual(self.service.memory(self.fixture.project)[0]['content'],'Native SDK client')

    def test_http_api_and_sdk_v1_remain_authenticated(self):
        self.assertEqual(self.request('/api/state')[0],403)
        self.assertEqual(self.request('/v1',{'method':'describe'})[0],401)
        code,result,_=self.request('/v1',{'method':'describe'},{'Authorization':'Bearer '+self.token})
        self.assertEqual(code,200);self.assertEqual(result['sdkVersion'],'0.8.0')
        self.assertEqual(self.request('/api/state',headers={'Authorization':'Bearer '+self.token})[0],200)
    def test_resources_and_existing_chat_provider_still_work(self):
        _,result,_=self.rpc('resources/list');self.assertTrue(result['result']['resources'])
        uri='cyai://project/'+self.fixture.project+'/memory'
        _,result,_=self.rpc('resources/read',{'uri':uri});self.assertEqual(result['result']['contents'][0]['mimeType'],'application/json')
        _,result,_=self.rpc('tools/call',{'name':'continue_conversation','arguments':{'conversation_id':self.fixture.conversation,'connector':'alpha','instruction':'SDK business test','request_key':'sdk-http-chat'}})
        self.assertFalse(result['result'].get('isError'),result)
        mission=result['result']['structuredContent']['mission_id']
        self.fixture.wait(mission,'succeeded')
        self.assertTrue(self.fixture.connectors['alpha'].calls)
    def test_cli_json_is_utf8_on_a_legacy_windows_codepage(self):
        result=subprocess.run([sys.executable,'-m','cyai','sdk','--url',self.url+'/mcp','--list-tools'],capture_output=True,env={**os.environ,'PYTHONIOENCODING':'cp1252'},timeout=20)
        self.assertEqual(result.returncode,0,result.stderr.decode('utf-8','replace'))
        tools=json.loads(result.stdout.decode('utf-8'))
        self.assertIn('cy_tools_search',[t['name'] for t in tools])

    def test_modern_result_capability_retains_private_owner_between_requests(self):
        for index in range(3):self.service.action('save_memory',{'project_id':self.fixture.project,'content':'private-result-'+str(index)})
        _,reply,headers=self.rpc('tools/call',{'name':'cy_tools_call','arguments':{
            'name':'memory.get_memory','arguments':{'project_id':self.fixture.project},
            'grep':{'text':'private-result','limit':1}}})
        page=reply['result']['structuredContent'];uri=page['resource']['uri']
        owner=headers['CyAI-Mcp-Client']
        _,denied,_=self.rpc('tools/call',{'name':'cy_resources_read','arguments':{'uri':uri}})
        self.assertTrue(denied['result']['isError'])
        code,allowed,_=self.rpc('tools/call',{'name':'cy_resources_read','arguments':{'uri':uri}},client=owner)
        self.assertEqual(code,200);self.assertFalse(allowed['result']['isError'])
        self.assertEqual(self.rpc('tools/list',client='not-a-valid-client')[0],404)
        _,next_page,_=self.rpc('tools/call',{'name':'cy_resources_grep','arguments':{
            'uri':uri,'text':'private-result','limit':1,'cursor':page['nextCursor']}},client=owner)
        self.assertEqual(len(next_page['result']['structuredContent']['matches']),1)

    def test_native_client_can_page_its_own_result_without_replaying(self):
        from cyai.cymcp_sdk import RemoteSession
        for index in range(3):self.service.action('save_memory',{'project_id':self.fixture.project,'content':'sdk-page-'+str(index)})
        session=RemoteSession(self.url+'/mcp')
        first=session.call('cy_tools_call',{'name':'memory.get_memory','arguments':{
            'project_id':self.fixture.project},'grep':{'text':'sdk-page','limit':1}})['structuredContent']
        page_args={'uri':first['resource']['uri'],'text':'sdk-page','limit':1,'cursor':first['nextCursor']}
        next_page=session.call('cy_resources_grep',page_args)
        self.assertFalse(next_page.get('isError'),next_page)
        self.assertEqual(len(next_page['structuredContent']['matches']),1)
        self.assertEqual(len(self.service.memory(self.fixture.project)),3)
        self.assertTrue(RemoteSession(self.url+'/mcp').call('cy_resources_grep',page_args)['isError'])
        if os.name=='nt':
            directory=self.fixture.root/'sdk-session'
            saved=RemoteSession(self.url+'/mcp',session_dir=directory)
            first=saved.call('cy_tools_call',{'name':'memory.get_memory','arguments':{
                'project_id':self.fixture.project},'grep':{'text':'sdk-page','limit':1}})['structuredContent']
            follow=RemoteSession(self.url+'/mcp',session_dir=directory).call('cy_resources_grep',{
                'uri':first['resource']['uri'],'text':'sdk-page','limit':1,'cursor':first['nextCursor']})
            self.assertFalse(follow.get('isError'),follow)
            self.assertEqual(len(self.service.memory(self.fixture.project)),3)

    def test_native_helper_keeps_large_application_arguments(self):
        # Trusted host/provider frames use the SDK message guard, not the small
        # default JSON parser limit. No generation or write is needed for this.
        result=remote(self.url+'/mcp','cyai_actions',{'domain':'x'*(1024*1024+32)})
        self.assertFalse(result.get('isError'),result)
        self.assertEqual(result['structuredContent']['actions'],[])

    def test_explicit_disabled_endpoint_is_preserved(self):
        self.service.config['mcp']={'enabled':False,'profile':'protected_access'}
        self.assertEqual(self.request('/.well-known/cymcp')[0],404)
        self.assertEqual(self.rpc('tools/list',token=True)[0],404)
        self.assertEqual(self.request('/api/state',headers={'Authorization':'Bearer '+self.token})[0],200)

    def test_legacy_sessions_and_browser_boundaries(self):
        initialize={'jsonrpc':'2.0','id':1,'method':'initialize','params':{'protocolVersion':'2025-11-25','capabilities':{},'clientInfo':{'name':'test','version':'1'}}}
        code,reply,headers=self.request('/mcp',initialize)
        self.assertEqual(code,200);session=headers['Mcp-Session-Id']
        self.assertEqual(self.request('/mcp',{'jsonrpc':'2.0','id':2,'method':'tools/list'},{'Mcp-Session-Id':session})[0],200)
        self.assertEqual(self.request('/mcp',headers={'Mcp-Session-Id':session},method='DELETE')[0],204)
        self.assertEqual(self.request('/mcp',{'jsonrpc':'2.0','id':3,'method':'tools/list'},{'Mcp-Session-Id':session})[0],404)
        self.assertEqual(self.request('/.well-known/cymcp',headers={'Origin':'https://example.org'})[0],403)
        self.assertEqual(self.request('/.well-known/cymcp',headers={'Host':'attacker.example'})[0],403)

class ProfileTests(unittest.TestCase):
    def test_discovery_defaults_preserve_saved_choices_and_compiled_out_mode(self):
        from cyai.cymcp_sdk import discovery_config
        self.assertTrue(discovery_config({})['code_mode'])
        self.assertTrue(discovery_config({})['documentation']['enabled'])
        self.assertFalse(discovery_config({},False)['code_mode'])
        saved={'discovery':{'code_mode':False,'documentation':{'enabled':False,'entries':[]}}}
        before=copy.deepcopy(saved)
        self.assertEqual(discovery_config(saved),saved['discovery'])
        self.assertEqual(saved,before)

    def test_defaults_and_legacy_explicit_profile(self):
        self.assertEqual(access_config({})['profile'],'free')
        saved={'mcp_access_profile':'protected_access','unrelated':{'x':1}}
        before=copy.deepcopy(saved);self.assertTrue(access_config(saved)['require_token']);self.assertEqual(saved,before)
        self.assertEqual(access_config({'mcp':{'require_token':True}})['profile'],'protected_access')
        with self.assertRaises(ValueError):access_config({'mcp':{'profile':'unknown'}})

if __name__=='__main__':unittest.main()