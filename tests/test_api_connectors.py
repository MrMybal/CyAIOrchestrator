import copy,io,json,tempfile,unittest,urllib.error
from pathlib import Path
from unittest.mock import patch,Mock
import test_core
from cyai.api_connectors import OpenAI,clean_options,can_resume,History
from cyai.connectors import Anthropic,Control,Cancelled,registry

class Secrets:
    def get(self,name):return 'test-api-key'
    def set(self,name,value):pass

def sse(events):return io.BytesIO(b''.join(('data: '+json.dumps(event)+'\n\n').encode() for event in events))
def openai_text(text='Done',output=None,usage=None,status='completed'):
    output=output if output is not None else [{'type':'message','id':'msg-final','role':'assistant','phase':'final_answer','content':[{'type':'output_text','text':text}]}]
    return sse([{'type':'response.output_text.delta','delta':text},{'type':'response.'+('completed' if status=='completed' else 'incomplete'),'response':{'id':'response-test','status':status,'output':output,'usage':usage or {'input_tokens':7,'output_tokens':3},'incomplete_details':{'reason':'max_output_tokens'}}}])
def claude_text(text='Done',compaction=None,usage=None,reason='end_turn'):
    events=[]
    if compaction is not None:
        events.extend([{'type':'content_block_start','index':0,'content_block':{'type':'compaction','content':None,'signature':'opaque-signature'}},{'type':'content_block_delta','index':0,'delta':{'type':'compaction_delta','content':compaction}}])
    events.extend([{'type':'content_block_start','index':1,'content_block':{'type':'text','text':text}},{'type':'message_delta','delta':{'stop_reason':reason},'usage':usage or {'input_tokens':7,'output_tokens':3}},{'type':'message_stop'}])
    return sse(events)

class DirectApiTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.events=[];self.saved=[]
        self.control=Control(0,lambda _:False,lambda kind,data:self.events.append((kind,copy.deepcopy(data))))
        self.control.api_session_id='api-test';self.control.api_instructions='Keep these essential instructions.'
        self.control.save_api_state=lambda state:self.saved.append(copy.deepcopy(state))
    def tearDown(self):self.temp.cleanup()
    def test_registry_and_key_headers_are_direct(self):
        c=registry({},Secrets())['openai'];self.assertFalse(c.config['enabled']);self.assertTrue(c.api_direct)
        c.config.update(project_id='proj-test',organization_id='org-test')
        headers=c.headers();self.assertEqual(headers['OpenAI-Project'],'proj-test');self.assertEqual(headers['Authorization'],'Bearer test-api-key')
        with patch('cyai.connectors.request_json',return_value={'data':[{'id':'future-api-model'}]}) as request:
            self.assertEqual(c.models(),[{'id':'future-api-model','name':'future-api-model'}]);self.assertEqual(request.call_args.args[0],'https://api.openai.com/v1/models')
    def test_openai_responses_options_images_and_usage(self):
        c=OpenAI('openai',{'max_output_tokens':8192,'reasoning_effort':'high','compaction_mode':'auto','compaction_threshold':100000},Secrets())
        self.control.images=[{'mime':'image/png','data':'Zml4dHVyZQ=='}]
        with patch('urllib.request.urlopen',return_value=openai_text()) as request:
            self.assertEqual(c.run('Hello',self.root,'test-model',None,self.control),'Done')
        req=request.call_args.args[0];body=json.loads(req.data)
        self.assertEqual(req.full_url,'https://api.openai.com/v1/responses');self.assertFalse(body['store']);self.assertEqual(body['max_output_tokens'],8192)
        self.assertEqual(body['reasoning'],{'effort':'high'});self.assertEqual(body['context_management'],[{'type':'compaction','compact_threshold':100000}])
        self.assertIn(self.control.api_instructions,body['instructions']);self.assertEqual(body['input'][0]['content'][1]['type'],'input_image')
        self.assertIn(('usage',{'input_tokens':7,'output_tokens':3}),self.events)
    def test_openai_preserves_compaction_phase_and_resumes(self):
        c=OpenAI('openai',{'compaction_mode':'auto','compaction_threshold':100000},Secrets())
        opaque={'type':'compaction','id':'compact-1','encrypted_content':'opaque-preserved'}
        answer={'type':'message','id':'message-1','role':'assistant','phase':'final_answer','content':[{'type':'output_text','text':'one'}]}
        with patch('urllib.request.urlopen',return_value=openai_text(output=[opaque,answer])):c.run('old text',self.root,'model',None,self.control)
        self.assertEqual(self.saved[-1]['history'],[opaque,answer]);self.assertTrue(any(kind=='context_compaction' for kind,_ in self.events))
        self.control.api_state=self.saved[-1]
        with patch('urllib.request.urlopen',return_value=openai_text('two')) as request:c.run('new text',self.root,'model','api-test',self.control)
        body=json.loads(request.call_args.args[0].data);self.assertEqual(body['input'][:2],[opaque,answer]);self.assertEqual(body['input'][-1]['content'][0]['text'],'new text');self.assertNotIn('old text',str(body))
    def test_openai_tool_approval_and_loop(self):
        c=OpenAI('openai',{},Secrets());call={'type':'function_call','call_id':'call-1','name':'write_file','arguments':json.dumps({'path':'output.txt','content':'data'})}
        with patch('urllib.request.urlopen',side_effect=[openai_text(output=[call]),openai_text()]) as request:c.run('work',self.root,'model',None,self.control)
        self.assertFalse((self.root/'output.txt').exists());body=json.loads(request.call_args_list[1].args[0].data);self.assertEqual(body['input'][-1]['type'],'function_call_output');self.assertIn('error',body['input'][-1]['output'])
        self.assertEqual([data for kind,data in self.events if kind=='usage'][-1]['input_tokens'],14)
    def test_openai_project_plugins_use_host_gateway(self):
        c=OpenAI('openai',{},Secrets());self.control.plugin_call=Mock(return_value={'ok':True});call={'type':'function_call','call_id':'call-1','name':'cyai_call','arguments':json.dumps({'action':'get_state'})}
        with patch('urllib.request.urlopen',side_effect=[openai_text(output=[call]),openai_text()]):c.run('work',self.root,'model',None,self.control)
        self.control.plugin_call.assert_called_once_with('cyai_call',{'action':'get_state'})
    def test_incomplete_stream_never_executes_tools(self):
        c=OpenAI('openai',{},Secrets());self.control.approve=Mock(return_value=True)
        with patch('urllib.request.urlopen',return_value=sse([{'type':'response.output_item.done','item':{'type':'function_call','name':'write_file','call_id':'t','arguments':'{}'}}])):
            with self.assertRaisesRegex(RuntimeError,'interrompu'):c.run('work',self.root,'model',None,self.control)
        self.control.approve.assert_not_called();self.assertEqual(self.saved,[])
    def test_partial_openai_tool_is_never_executed(self):
        c=OpenAI('openai',{},Secrets());self.control.approve=Mock(return_value=True)
        with patch('urllib.request.urlopen',return_value=openai_text(output=[{'type':'function_call','call_id':'call-1','name':'write_file','arguments':'{'}],status='incomplete')):
            with self.assertRaisesRegex(RuntimeError,'partiel'):c.run('work',self.root,'model',None,self.control)
        self.control.approve.assert_not_called()
    def test_credit_error_is_explicit_and_not_retried(self):
        error=urllib.error.HTTPError('https://api.openai.com/v1/responses',429,'credits exhausted',{},io.BytesIO(b'{"error":{"code":"credit_balance_exhausted","message":"No credits remain"}}'))
        c=OpenAI('openai',{},Secrets())
        with patch('urllib.request.urlopen',side_effect=error) as request:
            with self.assertRaisesRegex(RuntimeError,'credit_balance_exhausted'):c.run('work',self.root,'model',None,self.control)
        self.assertEqual(request.call_count,1)
    def test_cancellation_precedes_network(self):
        self.control.cancelled.set()
        with patch('urllib.request.urlopen') as request:
            with self.assertRaises(Cancelled):OpenAI('openai',{},Secrets()).run('work',self.root,'model',None,self.control)
        request.assert_not_called()
    def test_claude_threshold_beta_replay_signature_and_usage(self):
        c=Anthropic('anthropic',{'compaction_mode':'auto','compaction_threshold':50000,'max_output_tokens':9000,'reasoning_effort':'high'},Secrets())
        usage={'input_tokens':10,'output_tokens':2,'iterations':[{'type':'compaction','input_tokens':80,'output_tokens':9},{'type':'message','input_tokens':10,'output_tokens':2}]}
        with patch('urllib.request.urlopen',return_value=claude_text(compaction='keep summary',usage=usage)) as request:c.run('old text',self.root,'model',None,self.control)
        req=request.call_args.args[0];body=json.loads(req.data)
        self.assertEqual(req.get_header('Anthropic-beta'),'compact-2026-01-12');self.assertEqual(body['context_management']['edits'][0]['trigger']['value'],50000)
        self.assertEqual(body['output_config'],{'effort':'high'});self.assertIn(self.control.api_instructions,body['system']);self.assertEqual(body['max_tokens'],9000)
        summary=self.saved[-1]['history'][0]['content'][0];self.assertEqual(summary,{'type':'compaction','content':'keep summary','signature':'opaque-signature'})
        recorded=[data for kind,data in self.events if kind=='usage'][-1];self.assertEqual((recorded['input_tokens'],recorded['output_tokens'],recorded['context_input_tokens']),(90,11,10))
        self.control.api_state=self.saved[-1];c.config['compaction_mode']='off'
        with patch('urllib.request.urlopen',return_value=claude_text()) as request:c.run('next',self.root,'model','api-test',self.control)
        self.assertEqual(json.loads(request.call_args.args[0].data)['messages'][0]['content'][0],summary)
        self.assertEqual(request.call_args.args[0].get_header('Anthropic-beta'),'compact-2026-01-12')
    def test_claude_compaction_pause_continues(self):
        c=Anthropic('anthropic',{'compaction_mode':'auto'},Secrets())
        first=[{'type':'content_block_start','index':0,'content_block':{'type':'compaction','content':'summary'}},{'type':'message_delta','delta':{'stop_reason':'compaction'}},{'type':'message_stop'}]
        with patch('urllib.request.urlopen',side_effect=[sse(first),claude_text()]) as request:self.assertEqual(c.run('work',self.root,'model',None,self.control),'Done')
        self.assertEqual(request.call_count,2)
    def test_history_isolation_and_reuse_switch(self):
        c=OpenAI('openai',{},Secrets())
        with patch('urllib.request.urlopen',return_value=openai_text()):c.run('private',self.root,'model',None,self.control)
        state=self.saved[-1];self.assertTrue(can_resume(c,'api-test',state,self.root,'model',self.control.api_instructions))
        for model,root,essential in [('other',self.root,self.control.api_instructions),('model',self.root/'other',self.control.api_instructions),('model',self.root,'changed')]:self.assertFalse(can_resume(c,'api-test',state,root,model,essential))
        c.config['reuse_session']=False;self.assertFalse(can_resume(c,'api-test',state,self.root,'model',self.control.api_instructions))
    def test_pending_call_recovery_records_interruption_not_fake_success(self):
        c=OpenAI('openai',{},Secrets())
        with patch('urllib.request.urlopen',return_value=openai_text()):c.run('private',self.root,'model',None,self.control)
        self.control.api_state=self.saved[-1];self.control.api_state['history'].append({'type':'function_call','call_id':'not-recorded','name':'write_file','arguments':'{}'})
        history=History(c,self.root,'model','api-test',self.control)
        self.assertEqual(history.items[-1]['type'],'function_call_output');self.assertIn('interrupted',history.items[-1]['output'])
        self.assertTrue(any(kind=='api_recovery' for kind,_ in self.events))
    def test_invalid_configuration_rejected(self):
        for identifier,settings in [('openai',{'compaction_mode':'auto'}),('anthropic',{'compaction_mode':'auto','compaction_threshold':49999}),('openai',{'max_output_tokens':-1}),('codex',{'compaction_mode':'auto'}),('openai',{'project_id':'bad\nheader'}),('openai',{'reuse_session':'true'})]:
            with self.subTest(settings=settings),self.assertRaises((ValueError,TypeError)):clean_options(identifier,settings)

class ApiServiceTests(unittest.TestCase):
    def setUp(self):
        self.f=test_core.CoreTests();self.f.setUp();self.f.engine.connectors['openai']=OpenAI('openai',{'enabled':False},Secrets())
    def tearDown(self):self.f.tearDown()
    def test_saved_options_are_public_but_keys_and_state_are_not(self):
        with patch.object(self.f.engine,'secrets',Secrets()):self.f.service.action('save_connector',{'id':'openai','model':'api-model','max_output_tokens':8192,'compaction_mode':'auto','compaction_threshold':100000,'project_id':'proj-test','api_key':'test-api-key'})
        config=self.f.engine.connectors['openai'].config;self.assertNotIn('api_key',config);self.assertEqual(config['compaction_threshold'],100000)
        state=next(c for c in self.f.service.state()['connectors'] if c['id']=='openai');self.assertEqual(state['api_options']['project_id'],'proj-test');self.assertNotIn('test-api-key',str(state))
    def test_invalid_options_do_not_partly_save_model(self):
        c=self.f.engine.connectors['openai'];before=copy.deepcopy(c.config)
        with self.assertRaises(ValueError):self.f.service.action('save_connector',{'id':'openai','model':'bad','compaction_mode':'auto'})
        self.assertEqual(c.config,before)
    def test_api_state_survives_database_reopen(self):
        from cyai.store import Store
        from cyai.engine import Engine
        from cyai.service import Service
        f=self.f;connectors=f.engine.connectors;connectors['openai'].config['enabled']=True
        with patch('urllib.request.urlopen',return_value=openai_text('saved')):self.assertEqual(f.run_job(f.spec(steps=[{'connector':'openai','model':'api-model','instruction':'first'}]))['status'],'succeeded')
        f.engine.shutdown();f.store.close();f.store=Store(f.root/'db.sqlite3');f.engine=Engine(f.store,connectors,f.policy,test_core.TestSecrets());f.service=Service(f.store,f.engine,{},f.root/'config.json')
        with patch('urllib.request.urlopen',return_value=openai_text('resumed')) as request:self.assertEqual(f.run_job(f.spec(steps=[{'connector':'openai','model':'api-model','instruction':'second'}]))['status'],'succeeded')
        body=json.loads(request.call_args.args[0].data);self.assertTrue(any(i.get('phase')=='final_answer' for i in body['input']))

    def test_real_engine_resumes_and_manual_selection_is_fresh(self):
        f=self.f;f.engine.connectors['openai'].config['enabled']=True
        with patch('urllib.request.urlopen',side_effect=[openai_text('one'),openai_text('two'),openai_text('three')]) as request:
            for i,context in enumerate([{}, {}, {'message_ids':[]}]):
                result=f.run_job(f.spec(steps=[{'connector':'openai','model':'api-model','instruction':'turn '+str(i)}],context=context));self.assertEqual(result['status'],'succeeded',result)
        bodies=[json.loads(call.args[0].data) for call in request.call_args_list]
        self.assertTrue(any(i.get('type')=='message' and i.get('phase')=='final_answer' for i in bodies[1]['input']))
        self.assertEqual(len(bodies[2]['input']),1)
        rows=f.store.rows("SELECT * FROM sessions WHERE connector='openai'");self.assertEqual(len(rows),2);self.assertTrue(json.loads(rows[0]['api_state'])['history'])
        self.assertTrue(all('api_state' not in row for row in f.service.conversation(f.conversation)['sessions']))
