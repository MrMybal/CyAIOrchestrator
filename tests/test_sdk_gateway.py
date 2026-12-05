"""Native CyMCPSDK 0.8 gateway integration; isolated data, no provider calls."""
import concurrent.futures,copy,json,tempfile,threading,time,unittest
from pathlib import Path
from unittest.mock import patch
import test_core
from cyai.cymcp_sdk import (NativeEndpoint,InsightSession,action_tools,access_config,
                           sdk_info,unwrap_result,documentation_entries)
from cyai.connectors import Control,Cancelled

INFO=sdk_info()
@unittest.skipUnless(INFO['available'],'Build the native SDK bridge first')
class GatewayTests(unittest.TestCase):
    def setUp(self):
        self.fixture=test_core.CoreTests();self.fixture.setUp();self.s=self.fixture.service
        self.endpoints=[]
    def tearDown(self):
        for endpoint in self.endpoints:endpoint.finalizer()
        self.fixture.tearDown()
    def endpoint(self,settings=None,**kwargs):
        settings=settings or {}
        settings={**settings,'discovery':{'code_mode':False,'documentation':{'enabled':False},**settings.get('discovery',{})}}
        e=NativeEndpoint(self.s,access_config({'mcp':settings}),**kwargs)
        self.endpoints.append(e);return e
    def call(self,e,name,args=None,scope=None):
        return unwrap_result(e.request('tools/call',{'name':name,'arguments':args or {}},scope=scope))
    def test_defaults_enable_code_mode_when_available_and_lazy_documentation(self):
        e=NativeEndpoint(self.s,access_config({}));self.endpoints.append(e)
        tools=e.request('tools/list')['tools']
        self.assertEqual('cy_tools_execute' in {t['name'] for t in tools},bool(INFO.get('code_mode')))
        docs=self.call(e,'cy_tools_search',{'view':'documentation','kind':'ai'})['documentation']
        self.assertTrue(docs[0]['readable'])
        self.assertNotIn('CyAI agent API guide',json.dumps(tools))

    def test_bootstrap_full_discovery_categories_and_exact_schema(self):
        e=self.endpoint();bootstrap=e.request('tools/list')['tools']
        self.assertEqual(len(bootstrap),5)
        self.assertNotIn('save_memory',json.dumps(bootstrap))
        from cyai.app_mcp import TOOLS as APP_TOOLS,ACTIONS
        from cyai.mcp import TOOLS
        groups=self.call(e,'cy_tools_search',{'view':'categories'})
        self.assertEqual(groups['total_functions'],len(action_tools())+len(APP_TOOLS)+len(TOOLS))
        self.assertEqual(next(x for x in groups['categories'] if x['name']=='memory')['functions'],
                         sum(op['domain']=='memory' for op in ACTIONS.values()))
        names=[];query={'category':'conversations'}
        while True:
            page=self.call(e,'cy_tools_search',query);names += [t['name'] for t in page['tools']]
            if 'nextCursor' not in page:break
            query['cursor']=page['nextCursor']
        self.assertEqual(set(names),{t['name'] for t in action_tools() if t['name'].startswith('conversations.')})
        schema=self.call(e,'cy_tools_describe',{'name':'memory.save_memory'})
        self.assertEqual(schema['inputSchema'],ACTIONS['save_memory']['inputSchema'])
        self.assertEqual(self.call(e,'cy_tools_search',{'category':'does-not-exist'})['tools'],[])
        # Complete descriptions, not just names, remain searchable.
        op=ACTIONS['save_memory']
        self.assertTrue(self.call(e,'cy_tools_search',{'category':'memory','query':op['description'][-10:]})['tools'])
    def test_business_calls_validate_schema_scope_and_protected_policy(self):
        e=self.endpoint({'profile':'protected_access','project_ids':[self.fixture.project]})
        reply=e.request('tools/call',{'name':'cy_tools_call','arguments':{
            'name':'memory.save_memory','arguments':{'project_id':self.fixture.project,'content':'Denied'}}})
        self.assertTrue(reply['isError']);self.assertFalse(self.s.memory(self.fixture.project))
        e=self.endpoint({'project_ids':[self.fixture.project]})
        with self.assertRaises(ValueError):
            self.call(e,'cy_tools_call',{'name':'memory.save_memory','arguments':{'project_id':self.fixture.project,'unexpected':1}})
        with self.assertRaises(ValueError):
            self.call(e,'cy_tools_call',{'name':'memory.get_memory','arguments':{'project_id':'not-authorized'}})
        self.call(e,'cy_tools_call',{'name':'memory.save_memory','arguments':{'project_id':self.fixture.project,'content':'Native SDK note'}})
        notes=self.call(e,'cy_tools_call',{'name':'memory.get_memory','arguments':{'project_id':self.fixture.project}})
        self.assertIn('Native SDK note',json.dumps(notes))
    def test_grep_pages_retained_result_once_and_owner_isolation(self):
        calls=[]
        tool={'name':'diagnostics.collect','description':'Collect diagnostics once','inputSchema':{'type':'object','additionalProperties':False}}
        def dispatch(name,args):
            calls.append(name);return '\n'.join('before\nERROR item '+str(n)+'\nafter' for n in range(7))
        e=self.endpoint(tools=[tool],dispatch=dispatch)
        options={'text':'error','ignore_case':True,'limit':2,'context_lines':1}
        page=self.call(e,'cy_tools_call',{'name':tool['name'],'grep':options},'owner-a')
        self.assertEqual(len(calls),1);self.assertEqual(len(page['matches']),2)
        self.assertTrue(page['matches'][0]['before']);self.assertTrue(page['matches'][0]['after'])
        uri=page['resource']['uri'];matches=list(page['matches'])
        with self.assertRaises(ValueError):self.call(e,'cy_resources_read',{'uri':uri},'owner-b')
        with self.assertRaises(ValueError):self.call(e,'cy_resources_grep',{**options,'uri':uri},'owner-b')
        while not page['complete']:
            page=self.call(e,'cy_resources_grep',{**options,'uri':uri,'cursor':page['nextCursor']},'owner-a')
            matches+=page['matches']
        self.assertEqual(len(matches),7);self.assertEqual(len(calls),1)
        with self.assertRaises(ValueError):
            self.call(e,'cy_tools_call',{'name':tool['name'],'grep':{'text':'error','limit':0}},'owner-a')
        self.assertEqual(len(calls),1) # Invalid filters must fail before invoking a mutation.
    def test_documentation_disabled_metadata_lazy_read_and_bundled_resources(self):
        e=self.endpoint()
        with self.assertRaises(ValueError):self.call(e,'cy_tools_search',{'view':'documentation'})
        with tempfile.TemporaryDirectory() as directory:
            file=Path(directory)/'guide.md';file.write_text('Private guide text',encoding='utf-8')
            entry={'id':'guide','title':'Agent reference','uri':'app://guide','kind':'ai','format':'markdown','read_path':str(file)}
            with patch('cyai.cymcp_sdk.documentation_entries',return_value=[entry]):
                e=self.endpoint({'discovery':{'documentation':{'enabled':True}}})
            file.write_text('Changed guide text',encoding='utf-8')
            metadata=self.call(e,'cy_tools_search',{'view':'documentation','kind':'ai'})['documentation'][0]
            self.assertTrue(metadata['readable']);self.assertNotIn('Private guide text',json.dumps(metadata))
            # The first content read detects the changed file: construction/index did not load it.
            with self.assertRaises(ValueError):self.call(e,'cy_resources_read',{'uri':'app://guide'})
        settings={'discovery':{'documentation':{'enabled':True}}}
        entries=documentation_entries(settings)
        self.assertTrue(any(x.get('format')=='cydoc' for x in entries))
        e=self.endpoint(settings)
        docs=self.call(e,'cy_tools_search',{'view':'documentation','kind':'ai'})['documentation']
        self.assertTrue(docs[0]['readable'])
        value=self.call(e,'cy_resources_read',{'uri':docs[0]['uri']})
        self.assertIn('CyAI',json.dumps(value))
        with self.assertRaises(ValueError):
            documentation_entries({'discovery':{'documentation':{'enabled':True,'entries':[{'read_path':'../config.json'}]}}})
    def test_parallel_requests_keep_independent_private_results(self):
        tool={'name':'diagnostics.echo','description':'Read concurrent diagnostics','inputSchema':{'type':'object','properties':{'text':{'type':'string'}},'required':['text']}}
        e=self.endpoint(tools=[tool],dispatch=lambda name,args:args['text'])
        def invoke(index):
            owner='parallel-'+str(index)
            page=self.call(e,'cy_tools_call',{'name':tool['name'],'arguments':{'text':'unique-'+str(index)},'grep':{'text':'unique'}},owner)
            return owner,page['resource']['uri']
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:results=list(pool.map(invoke,range(16)))
        self.assertFalse(e.callback_buffers)
        for index,(owner,uri) in enumerate(results):
            self.assertIn('unique-'+str(index),json.dumps(self.call(e,'cy_resources_read',{'uri':uri},owner)))
            with self.assertRaises(ValueError):self.call(e,'cy_resources_read',{'uri':uri},'other-owner')
    def test_agent_api_discovery_preserves_conversation_approval_and_scope(self):
        from cyai.api_connectors import tools,call_tool
        approvals=[]
        control=Control(0,lambda request:approvals.append(request) or False,lambda *_:None)
        config=self.s.plugins.native_config(self.fixture.project,control)
        token=config['cyai_plugins']['env']['CYAI_PLUGIN_TOKEN']
        def rpc(name,args):return self.s.plugins.gateway(token,{'method':'tools/call','params':{'name':name,'arguments':args}})
        control.plugin_call=rpc
        control.sdk_tools=lambda:self.s.plugins.gateway(token,{'method':'tools/list'})['tools']
        definitions=tools(control)
        self.assertIn('cy_tools_search',[x['name'] for x in definitions]);self.assertNotIn('cyai_call',[x['name'] for x in definitions])
        output,error=call_tool('fixture',self.fixture.root,control,{'id':'one','name':'cy_tools_call','input':{
            'name':'memory.save_memory','arguments':{'project_id':self.fixture.project,'content':'Must ask'}}},definitions)
        self.assertIn('isError',output);self.assertEqual(len(approvals),1);self.assertFalse(self.s.memory(self.fixture.project))
        control.approve=lambda _:True
        output,error=call_tool('fixture',self.fixture.root,control,{'id':'two','name':'cy_tools_call','input':{
            'name':'memory.save_memory','arguments':{'project_id':self.fixture.project,'content':'Granted'}}},definitions)
        self.assertFalse(error);self.assertIn('Granted',json.dumps(self.s.memory(self.fixture.project)))
        # A subsequently protected SDK profile cannot be bypassed by the agent grant.
        self.s.config['mcp']={'profile':'protected_access'}
        denied=rpc('cy_tools_call',{'name':'memory.save_memory','arguments':{'project_id':self.fixture.project,'content':'Profile denied'}})
        self.assertTrue(denied['isError'])
        self.s.plugins.grants.pop(token)

    def test_plugin_schema_refs_patterns_are_preserved_without_network_fetch(self):
        schema={'type':'object','$defs':{'asset':{'type':'string','pattern':r'^[a-z]+[.]mesh$'}},
                'properties':{'path':{'$ref':'#/$defs/asset'}},'required':['path'],'additionalProperties':False}
        tool={'name':'outil__fixture__asset','description':'Read a mesh asset','inputSchema':schema}
        calls=[]
        e=self.endpoint(tools=[tool],dispatch=lambda name,args:calls.append(args) or args)
        self.assertEqual(self.call(e,'cy_tools_describe',{'name':tool['name']})['inputSchema'],schema)
        with self.assertRaises(ValueError):
            self.call(e,'cy_tools_call',{'name':tool['name'],'arguments':{'path':'invalid.txt'}})
        self.assertFalse(calls)
        self.assertEqual(self.call(e,'cy_tools_call',{'name':tool['name'],'arguments':{'path':'asset.mesh'}}),{'path':'asset.mesh'})
        self.assertEqual(len(calls),1)
        if INFO.get('code_mode'):
            scripted=self.endpoint({'discovery':{'code_mode':True}},tools=[tool],dispatch=lambda name,args:args)
            answer=self.call(scripted,'cy_tools_execute',{'code':"return await tools.call('outil__fixture__asset',{path:'asset.mesh'});"})
            self.assertEqual(answer['result'],{'path':'asset.mesh'})
            self.assertFalse(scripted.callback_buffers)
        tool={**tool,'inputSchema':{'type':'object','properties':{'path':{'$ref':'https://example.invalid/schema'}}}}
        e=self.endpoint(tools=[tool],dispatch=lambda name,args:calls.append(args) or args)
        with patch('urllib.request.urlopen',side_effect=AssertionError('No implicit schema download')) as network:
            with self.assertRaises(ValueError):
                self.call(e,'cy_tools_call',{'name':tool['name'],'arguments':{'path':'asset.mesh'}})
            network.assert_not_called()
        self.assertEqual(len(calls),1)

    def test_large_catalogue_descriptions_remain_searchable_without_bootstrap_bloat(self):
        tool={'name':'diagnostics.large','description':'x'*(1024*1024)+' searchable-tail',
              'inputSchema':{'type':'object','properties':{'text':{'type':'string'}}}}
        e=self.endpoint(tools=[tool],dispatch=lambda name,args:len(args.get('text','')))
        bootstrap=e.request('tools/list')['tools']
        self.assertLess(len(json.dumps(bootstrap)),15000)
        page=self.call(e,'cy_tools_search',{'query':'searchable-tail'})
        self.assertEqual(page['tools'][0]['name'],tool['name'])
        self.assertLess(len(page['tools'][0]['description']),300)

    def test_native_mcp_media_and_legacy_text_are_preserved(self):
        image={'content':[{'type':'image','mimeType':'image/png','data':'Zml4dHVyZQ=='}],'isError':False}
        tool={'name':'media.preview','description':'Preview generated media','inputSchema':{'type':'object'}}
        e=self.endpoint(tools=[tool],dispatch=lambda *_:image)
        self.assertEqual(e.request('tools/call',{'name':'media.preview','arguments':{}}),image)
        self.assertEqual(e.request('tools/call',{'name':'cy_tools_call','arguments':{'name':'media.preview'}}),image)
        e=self.endpoint(tools=[tool],dispatch=lambda *_:'plain result')
        self.assertEqual(e.request('tools/call',{'name':'media.preview'})['content'][0]['text'],'plain result')

    def test_without_code_mode_and_unavailable_build_error(self):
        self.assertEqual(len(self.endpoint().request('tools/list')['tools']),5)
        if not INFO.get('code_mode'):
            with self.assertRaisesRegex(RuntimeError,'not compiled'):self.endpoint({'discovery':{'code_mode':True}})
    @unittest.skipUnless(INFO.get('code_mode'),'Code Mode was not compiled')
    def test_code_mode_real_api_chain_errors_and_no_ambient_capabilities(self):
        e=self.endpoint({'discovery':{'code_mode':True}})
        self.assertEqual(len(e.request('tools/list')['tools']),6)
        result=self.call(e,'cy_tools_execute',{'code':"""
const groups=tools.search({view:'categories'});
const schema=tools.describe('memory.save_memory');
await tools.call('memory.save_memory',{project_id:input.project,content:'Code Mode note'});
const notes=await tools.call('memory.get_memory',{project_id:input.project});
return {notes,categories:groups.total_categories,process:typeof process,require:typeof require,fetch:typeof fetch};
""",'input':{'project':self.fixture.project}})
        self.assertFalse(e.callback_buffers)
        self.assertEqual(result['calls'],2);self.assertIn('Code Mode note',json.dumps(result))
        self.assertEqual(result['result']['process'],'undefined');self.assertEqual(result['result']['require'],'undefined')
        self.assertEqual(result['result']['fetch'],'undefined')
        e=self.endpoint({'profile':'protected_access','discovery':{'code_mode':True}})
        with self.assertRaises(ValueError):
            self.call(e,'cy_tools_execute',{'code':"return await tools.call('memory.save_memory',input);",
                      'input':{'project_id':self.fixture.project,'content':'Denied'}})
        with self.assertRaises(ValueError):self.call(e,'cy_tools_execute',{'code':"return await tools.call('cy_tools_execute',{});"})
    @unittest.skipUnless(INFO.get('code_mode'),'Code Mode was not compiled')
    def test_code_mode_cancellation_reaches_vm(self):
        control=Control(0,lambda _:True,lambda *_:None)
        e=self.endpoint({'discovery':{'code_mode':True}},control=control)
        threading.Timer(.08,control.cancelled.set).start()
        start=time.monotonic()
        with self.assertRaises(Cancelled):self.call(e,'cy_tools_execute',{'code':'while(true) {}'})
        self.assertLess(time.monotonic()-start,2)
    @unittest.skipUnless(INFO.get('code_mode'),'Code Mode was not compiled')
    def test_code_mode_native_notification_cancel_and_filtered_calls(self):
        e=self.endpoint({'discovery':{'code_mode':True}})
        def cancel():
            e.request('notifications/cancelled',{'requestId':'script-wire-id'})
        timer=threading.Timer(.1,cancel);timer.start()
        start=time.monotonic()
        try:
            with self.assertRaises(ValueError):
                unwrap_result(e.request('tools/call',{'name':'cy_tools_execute','arguments':{'code':'while(true) {}'}},request_id='script-wire-id'))
        finally:timer.join()
        self.assertLess(time.monotonic()-start,2)
        tool={'name':'diagnostics.lines','description':'Native filtered lines','inputSchema':{'type':'object'}}
        calls=[]
        e=self.endpoint({'discovery':{'code_mode':True}},tools=[tool],dispatch=lambda *_:calls.append(1) or 'before\\nerror one\\nafter\\nerror two')
        value=self.call(e,'cy_tools_execute',{'code':"""
const first=await tools.call('diagnostics.lines',{}, {grep:{text:'error',limit:1,context_lines:1}});
const next=resources.grep({uri:first.resource.uri,text:'error',limit:1,context_lines:1,cursor:first.nextCursor});
return {first:first.matches,next:next.matches};
"""})
        self.assertEqual(value['calls'],1);self.assertEqual(len(calls),1)
        self.assertEqual(len(value['result']['next']),1)

    @unittest.skipUnless(INFO.get('insight'),'CyInsight was not compiled')
    def test_one_app_owned_trace_has_no_dynamic_content(self):
        with tempfile.TemporaryDirectory() as directory:
            file=Path(directory)/'capture.cytrace'
            with InsightSession(file):
                with self.assertRaises(RuntimeError):InsightSession(file)
                e=self.endpoint()
                marker='sensitive-result-cyai-080'
                self.call(e,'cy_tools_call',{'name':'memory.save_memory','arguments':{'project_id':self.fixture.project,'content':marker}})
            data=file.read_bytes()
            self.assertGreater(len(data),100);self.assertNotIn(marker.encode(),data)
            self.assertNotIn(self.fixture.project.encode(),data)

if __name__=='__main__':unittest.main()
