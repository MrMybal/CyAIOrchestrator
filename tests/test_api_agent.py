"""Offline agent integration. Real file and interpreter operations in temporary workspaces."""
import codecs
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import threading
import unittest
from sdk_server import wire_stream,server
from unittest.mock import Mock, patch

import test_core
from test_api_connectors import Secrets, openai_text, claude_text, sse
from cyai import api_agent, api_budget
from cyai.api_connectors import OpenAI, clean_options, tools
from cyai.connectors import Anthropic, Control, Cancelled

HAS_PS = bool(shutil.which('pwsh') or shutil.which('powershell'))


def tool_response(provider, name, args, index=1):
    if provider == 'openai':
        return openai_text(output=[dict(type='function_call',name=name,arguments=json.dumps(args),call_id=str(index))])
    return sse([dict(type='message_start',message={'usage':{'input_tokens':7,'output_tokens':3}}),
                dict(type='content_block_start', index=0, content_block=dict(type='tool_use', name=name, input=args, id=str(index))),
                dict(type='content_block_stop',index=0),
                dict(type='message_delta', delta=dict(stop_reason='tool_use')), dict(type='message_stop')])


class ToolTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.c = Control(0, Mock(return_value=True), Mock())
        self.c.agent_options = dict(enable_python=True, enable_powershell=True, enable_git=True,
                                    enable_check=True, test_command='exit 1', python_path=sys.executable)

    def invoke(self, name, **values):
        return api_agent.run('openai',self.root,self.c,name,values)[0]

    def test_planning_and_benchmark_never_execute(self):
        self.c.planning = True
        self.assertEqual({t['name'] for t in tools(self.c)}, {'list_files','read_file','search_code'})
        for name in ('write_file','python','powershell','apply_patch','git','check'):
            with self.assertRaises(ValueError):
                self.invoke(name)
        self.c.benchmark = True
        self.assertEqual(tools(self.c), [])
        self.c.approve.assert_not_called()

    def test_search_filters_context_page_and_confidential_paths(self):
        (self.root/'a.py').write_text('before\nTarget\ntarget_y\ntarget\n', encoding='utf-8')
        (self.root/'b.txt').write_text('target')
        (self.root/'.env').write_text('target')
        (self.root/'cy-private').mkdir()
        (self.root/'cy-private'/ 'hidden.py').write_text('target')
        self.c.protected_roots = [self.root/'cy-private']
        options = dict(query='target', whole_word=True, include=['*.py'], limit=1)
        first = json.loads(self.invoke('search_code', **options))
        self.assertEqual(first['matches'][0]['before'], ['before'])
        second = json.loads(self.invoke('search_code',offset=first['next_offset'],**options))
        self.assertEqual(second['matches'][0]['line'],4)
        self.assertEqual(len(json.loads(self.invoke('search_code',query='target'))['matches']),4)
        self.assertEqual(self.invoke('read_file',path='a.py',start_line=2,lines=1),'Target'+os.linesep)
        for path in ('../outside.py','.env','cy-private/hidden.py','.git/config'):
            with self.assertRaises(ValueError):
                self.invoke('write_file', path=path,content='blocked')
        self.c.approve.assert_not_called()

    def test_patch_preserves_bom_crlf_and_rejects_stale_or_ambiguous_edits(self):
        f = self.root/'a.py'
        original = codecs.BOM_UTF8+b'pass\r\npass\r\n'
        f.write_bytes(original)
        args = dict(path='a.py', changes=[{'old':'pass\npass','new':'one\ntwo'}])
        self.assertIn('+one',self.invoke('apply_patch',preview=True,**args))
        self.assertEqual(f.read_bytes(),original)
        with self.assertRaises(ValueError):
            self.invoke('apply_patch',path='a.py',changes=[{'old':'pass','new':'edit'}])
        self.c.approve.assert_not_called()
        self.invoke('apply_patch',**args)
        self.assertEqual(f.read_bytes(),codecs.BOM_UTF8+b'one\r\ntwo\r\n')
        self.c.approve.side_effect=lambda request:f.write_text('concurrent')
        with self.assertRaisesRegex(ValueError,'modifié'):
            self.invoke('write_file',path='a.py',content='stale')
        self.assertEqual(f.read_text(),'concurrent')

    def test_real_python_and_argument_boundaries(self):
        self.invoke('write_file', path='tools/task.py', content='import sys,os\nprint(sys.argv[1], os.getenv("OPENAI_API_KEY"))')
        with patch.dict(os.environ, OPENAI_API_KEY='fixture'):
            result = json.loads(self.invoke('python',path='tools/task.py',args=['a b; echo xyz']))
        self.assertEqual(result['exit_code'],0)
        self.assertEqual(result['output'].strip(),'a b; echo xyz None')
        approval=self.c.approve.call_args.args[0]
        self.assertTrue(approval['manual_only'])
        self.assertIn('import sys', approval['summary'])

    def test_script_change_denial_and_execution_timeout(self):
        f=self.root/'sleep.py'
        f.write_text('print(1)')
        self.c.approve.side_effect=lambda request:f.write_text('import time; time.sleep(20)')
        with self.assertRaisesRegex(ValueError,'modifié'):
            self.invoke('python',path='sleep.py')
        self.c.approve.side_effect=None
        self.c.approve.return_value=False
        with self.assertRaises(ValueError):
            self.invoke('python',path='sleep.py')
        self.c.approve.return_value=True
        self.c.agent_options['command_timeout']=1
        self.assertTrue(json.loads(self.invoke('python',path='sleep.py'))['timed_out'])
        timer=threading.Timer(.25,self.c.cancelled.set)
        timer.start()
        self.addCleanup(timer.cancel)
        with self.assertRaises(Cancelled):
            self.invoke('python',path='sleep.py')

    @unittest.skipUnless(HAS_PS, 'PowerShell unavailable')
    def test_real_powershell_and_failed_check(self):
        result=json.loads(self.invoke('powershell',command='Write-Output "ok"'))
        self.assertEqual(result['output'].strip(),'ok')
        self.assertTrue(self.c.approve.call_args.args[0]['manual_only'])
        self.assertEqual(json.loads(self.invoke('check',kind='test'))['exit_code'],1)

    def test_git_is_scoped_and_only_commits_named_files(self):
        with patch('cyai.agent_process.Path.exists', return_value=True), \
             patch('cyai.agent_process.executable',return_value='git'), \
             patch('cyai.agent_process.scoped',side_effect=lambda r,p,c,**kwargs:(Path(r)/p).resolve()), \
             patch('cyai.agent_process.capture',return_value=dict(exit_code=0,timed_out=False)) as process:
            self.invoke('git',action='commit',message='ok',paths=['-a.py'])
            self.assertEqual(process.call_args.args[0][-6:],['commit','--only','-m','ok','--','-a.py'])
            for values in (dict(action='push'),dict(action='stage',paths=['../other']),dict(action='commit',message='all')):
                with self.assertRaises(ValueError):
                    self.invoke('git',**values)
            process.assert_called_once()

    @unittest.skipUnless(HAS_PS, 'PowerShell unavailable')
    def test_repair_after_real_check_for_both_providers(self):
        for provider,cls,answer in [('openai',OpenAI,openai_text),('anthropic',Anthropic,claude_text)]:
            config=dict(enable_check=True,auto_check=True,repair_rounds=1,
                        build_command='Write-Output "build"',test_command="if ((Get-Content code.txt) -ne 'good') { Write-Output 'bad test'; exit 3 }")
            responses=[tool_response(provider,'write_file',dict(path='code.txt',content='bad')),
                       answer('premature'),tool_response(provider,'apply_patch',dict(path='code.txt',changes=[dict(old='bad',new='good')]),2),
                       answer('checked')]
            with server(*responses) as (_,requests):
                self.assertEqual(cls(provider,config,Secrets()).run('task',self.root,'fixture',None,self.c),'checked')
                self.assertIn('bad test',str(requests[2][2]))
            self.assertEqual((self.root/'code.txt').read_text(),'good')

    def test_validation_and_request_bound(self):
        for values in [dict(command_timeout=0),dict(enable_python=1),dict(monthly_limit_usd=float('nan')),
                       dict(enable_check=True),dict(model_prices={'m':[0,2,1]}),dict(repair_rounds=12)]:
            with self.assertRaises(ValueError):
                clean_options('openai',values)
        c=OpenAI('openai',dict(max_requests=1),Secrets())
        with wire_stream(return_value=tool_response('openai','list_files',dict(path='.'))) as http:
            with self.assertRaisesRegex(RuntimeError,'Limite'):
                c.run('task',self.root,'fixture',None,self.c)
            http.assert_called_once()


class BudgetTests(unittest.TestCase):
    def setUp(self):
        self.f=test_core.CoreTests()
        self.f.setUp()
        self.addCleanup(self.f.tearDown)
        self.connector=OpenAI('openai',dict(enabled=True,model='gpt-5.4',max_output_tokens=100),Secrets())
        self.f.engine.connectors['openai']=self.connector
        self.step={'connector':'openai','instruction':'first'}

    def test_cached_rates_and_claude_iterations(self):
        usd=lambda c,m,r: api_budget.charge(c,m,r)/api_budget.UNIT
        self.assertEqual(usd(self.connector,'gpt-5.4',dict(input_tokens=1000,output_tokens=100,
                         input_tokens_details=dict(cached_tokens=200))),.00355)
        claude=Anthropic('anthropic',{},Secrets())
        item=dict(input_tokens=1000,output_tokens=100,cache_read_input_tokens=200,cache_creation_input_tokens=100)
        self.assertEqual(usd(claude,'claude-sonnet-4-6',dict(iterations=[item,item])),.00987)

    def test_service_pricing_save_and_unknown_model_block(self):
        self.f.service.action('save_connector',dict(id='openai',mission_limit_usd=.01,model='custom',
                    enable_python=True,monthly_limit_usd=1,agent_limit_usd=.10))
        with wire_stream() as http:
            result=self.f.run_job(self.f.spec(steps=[self.step]))
            http.assert_not_called()
        self.assertIn('tarifs',result['steps'][0]['error'])
        self.assertTrue(self.f.service.config['connectors']['openai']['enable_python'])
        self.assertEqual(result['api_cost']['limit'],.01)

    def test_running_total_is_not_double_counted_and_is_backed_up(self):
        self.connector.config.update(model_prices={'gpt-5.4':[2,10,1]})
        with server(tool_response('openai','list_files',dict(path='.')),openai_text()):
            result=self.f.run_job(self.f.spec(steps=[self.step]))
        self.assertEqual(result['status'],'succeeded',result)
        self.assertEqual(result['api_cost']['usd'],.000088)
        self.assertEqual(result['api_cost']['agents'][0]['requests'],2)
        self.assertEqual(result['steps'][0]['usage']['cost_usd'],.000088)
        backup=self.f.service.action('backup',{})
        self.assertEqual(len(backup['tables']['api_costs']),2)
        self.f.service.action('restore',dict(acknowledged=True,backup=backup))
        self.assertEqual(self.f.service.mission(result['id'])['api_cost']['usd'],.000088)

    def test_sdk_limits_count_before_every_generation(self):
        self.connector.config.update(agent_limit_usd=1,model_prices={'gpt-5.4':[2,10,1]})
        count = b'{"input_tokens":100}'
        with server(count,tool_response('openai','list_files',dict(path='.')),count,openai_text()) as (_,requests):
            result=self.f.run_job(self.f.spec(steps=[self.step]))
        self.assertEqual(result['status'],'succeeded',result)
        self.assertEqual([r[0] for r in requests],['/v1/responses/input_tokens','/v1/responses']*2)
        self.assertEqual(result['api_cost']['agents'][0]['requests'],2)
        self.assertEqual(result['api_cost']['usd'],.000088)

    def test_counting_endpoint_and_limits(self):
        for limit in ('monthly_limit_usd','agent_limit_usd'):
            self.connector.config[limit]=.0001
            with patch('cyai.api_budget.request_json',return_value={'input_tokens':100}) as count, \
                 wire_stream() as http:
                result=self.f.run_job(self.f.spec(steps=[self.step]))
                http.assert_not_called()
                self.assertTrue(count.call_args.args[0].endswith('responses/input_tokens'))
            self.assertIn('Plafond',result['steps'][0]['error'])
            self.connector.config[limit]=0

    def test_automatic_compaction_budget_includes_extra_pass_near_threshold(self):
        # A single pass fits ($1.717), but a pass with compaction does not.
        self.connector.config.update(agent_limit_usd=2.5,model_prices={'gpt-5.4':[2,10,1]})
        with server(b'{"input_tokens":780000}') as (_,requests):
            result=self.f.run_job(self.f.spec(steps=[self.step]))
        self.assertEqual(result['status'],'failed')
        self.assertIn('Plafond',result['steps'][0]['error'])
        self.assertEqual([r[0] for r in requests],['/v1/responses/input_tokens'])

    def test_parallel_steps_share_a_mission_reservation(self):
        self.f.engine.mission_limit_usd=.003
        waiting=threading.Event()
        def delayed(*args, **kwargs):
            waiting.wait(1)
            return openai_text()
        with patch('cyai.api_budget.count',return_value=100),wire_stream(side_effect=delayed) as http:
            steps=[dict(self.step,depends_on=[]) for _ in range(2)]
            mission=self.f.run_job(self.f.spec(steps=steps,concurrency=2))
        self.assertEqual(http.call_count,1)
        self.assertEqual(sorted(s['status'] for s in mission['steps']),['failed','succeeded'])
        self.assertEqual(mission['api_cost']['agents'][0]['requests'],1)
        self.assertEqual(mission['api_cost']['uncertain'],0)

    def test_claude_and_openai_share_budget_and_report_separately(self):
        self.f.engine.mission_limit_usd=1
        self.f.engine.connectors['anthropic']=Anthropic('anthropic',dict(enabled=True,model='claude-sonnet-4-6'),Secrets())
        with patch('cyai.api_budget.request_json',return_value={'input_tokens':100}) as count, \
             wire_stream(side_effect=[openai_text(),claude_text()]):
            mission=self.f.run_job(self.f.spec(steps=[self.step,dict(connector='anthropic',instruction='next')]))
        self.assertEqual(mission['status'],'succeeded',mission)
        self.assertEqual(count.call_args.args[0],'https://api.anthropic.com/v1/messages/count_tokens')
        self.assertAlmostEqual(mission['api_cost']['usd'],.0001285)
        self.assertEqual(len(mission['api_cost']['agents']),2)
        self.assertEqual(api_budget.monthly(self.f.store,'anthropic')['usd'],.000066)

    def test_auto_mode_does_not_authorize_generated_scripts(self):
        self.f.engine.approval_default='auto'
        self.connector.config.update(enable_python=True,python_path=sys.executable)
        (self.f.root/'safe.py').write_text('print("review")')
        with wire_stream(side_effect=[tool_response('openai','python',dict(path='safe.py')),openai_text()]), \
             patch('cyai.agent_process.capture') as capture:
            mid=self.f.service.action('create_mission',self.f.spec(steps=[self.step]))['mission_id']
            pending=self.f.wait(mid,'awaiting_approval')
            request=next(e['data'] for e in pending['events'] if e['kind']=='approval_requested')
            self.assertTrue(request['manual_only'])
            self.f.engine.approve(request['id'],False)
            self.f.wait(mid,'succeeded')
            capture.assert_not_called()

    def test_mission_reservation_survives_interrupted_stream_and_retry(self):
        self.f.engine.mission_limit_usd=.003
        with patch('cyai.api_budget.count',return_value=100),wire_stream(return_value=sse([])) as http:
            result=self.f.run_job(self.f.spec(steps=[self.step]))
            self.assertEqual(result['api_cost']['uncertain'],1)
            self.assertAlmostEqual(result['api_cost']['usd'],.00207)
            self.f.engine.retry(result['id'],True)
            retried=self.f.wait(result['id'])
            self.assertIn('Plafond',retried['steps'][0]['error'])
            self.assertEqual(http.call_count,1)
