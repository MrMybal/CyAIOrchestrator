"""Per-model defaults, wire payloads, local continuity and manual overrides."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cyai.api_compaction import resolve,remember_catalog,report
from cyai.api_connectors import OpenAI,public_options
from cyai.connectors import Anthropic,Control
from sdk_server import server
from test_api_connectors import Secrets,openai_text,claude_text
import test_core


class AdaptiveCompactionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.events = []
        self.control = Control(10,lambda _:False,lambda kind,data:self.events.append((kind,data)))
        self.openai = OpenAI('openai',{'model':'gpt-5.4'},Secrets())
        self.claude = Anthropic('anthropic',{},Secrets())

    def test_defaults_use_step_model_not_connector_and_do_not_persist_target(self):
        for connector in (self.openai,self.claude):
            self.assertEqual(public_options(connector)['compaction_mode'],'auto')
            self.assertFalse(public_options(connector)['compaction_threshold'])
        with server(openai_text(),openai_text(),claude_text()) as (_,requests):
            for connector,model in ((self.openai,'gpt-5.4'),(self.openai,'gpt-5.4-mini-2026-03-17'),
                                    (self.claude,'claude-sonnet-4-6')):
                connector.run('test',self.root,model,None,self.control)
                self.assertNotIn('compaction_threshold',connector.config)
            self.assertEqual(len(requests),3)
            self.assertEqual([r[2]['context_management'][0]['compact_threshold'] for r in requests[:2]],
                             [787500,300000])
            self.assertEqual(requests[2][2]['context_management']['edits'][0]['trigger']['value'],750000)
            self.assertIn('compact-2026-01-12',requests[2][1].values())
        self.assertEqual([(d['modelContextWindow'],d['compaction_threshold']) for k,d in self.events if k=='usage'],
                         [(1050000,787500),(400000,300000),(1000000,750000)])

    def test_catalogue_precedes_static_profile_and_updates_on_refresh(self):
        def catalog(size):
            return json.dumps({'data':[dict(id='claude-sonnet-4-6',max_tokens=8192,max_input_tokens=size,
                capabilities={'context_management':{'compact_20260112':{'supported':True}}})]}).encode()
        with server(catalog(200000),claude_text(),catalog(1000000),claude_text()) as (_,requests):
            for size in (200000,1000000):
                self.assertEqual(self.claude.models()[0]['context_window'],size)
                self.claude.run('test',self.root,'claude-sonnet-4-6',None,self.control)
                edit=requests[-1][2]['context_management']['edits'][0]
                self.assertEqual(edit['trigger']['value'],size*3//4)
        remember_catalog(self.openai,[{'id':'gpt-5.4','context_length':128000},{'id':'new-model','context_window':256000}])
        self.assertEqual(resolve(self.openai,'gpt-5.4').threshold,96000)
        self.assertEqual(resolve(self.openai,'new-model').threshold,192000)

    def test_minimum_output_headroom_and_explicit_unsupported_model(self):
        remember_catalog(self.claude,[{'id':'small','max_input_tokens':65000},
                                     {'id':'too-small','max_input_tokens':49000},
                                     {'id':'no-edit','max_input_tokens':200000,'supports_compaction':False},
                                     {'id':'unknown','max_tokens':128000}])
        self.assertEqual(resolve(self.claude,'small').threshold,50000)
        self.assertEqual(resolve(self.claude,'too-small').mode,'local')
        self.assertIsNone(resolve(self.claude,'unknown').window)
        self.openai.config['max_output_tokens']=120000
        self.assertEqual(resolve(self.openai,'gpt-5.4-mini').threshold,260000)
        with server(claude_text()) as (_,requests):
            self.claude.run('test',self.root,'no-edit',None,self.control)
            self.assertNotIn('context_management',requests[0][2])
            self.assertNotIn('compact-2026-01-12',requests[0][1].values())

    def test_explicit_off_and_fixed_then_cleared_override(self):
        with server(openai_text(),openai_text(),openai_text()) as (_,requests):
            self.openai.config.update(compaction_mode='off',compaction_threshold=100000)
            self.openai.run('test',self.root,'gpt-5.4',None,self.control)
            self.assertNotIn('context_management',requests[0][2])
            self.openai.config['compaction_mode']='auto'
            self.openai.run('test',self.root,'gpt-5.4',None,self.control)
            self.assertEqual(requests[1][2]['context_management'][0]['compact_threshold'],100000)
            self.openai.config.pop('compaction_threshold')
            self.openai.run('test',self.root,'gpt-5.4',None,self.control)
            self.assertEqual(requests[2][2]['context_management'][0]['compact_threshold'],787500)

    def test_clear_manual_value_survives_service_save(self):
        f=test_core.CoreTests()
        f.setUp()
        self.addCleanup(f.tearDown)
        f.engine.connectors['openai']=self.openai
        self.openai.config.update(compaction_mode='auto',compaction_threshold=100000)
        with patch('cyai.connector_health.start_probes'):
            f.service.action('save_connector',{'id':'openai','compaction_threshold':None})
        self.assertNotIn('compaction_threshold',self.openai.config)
        self.assertEqual(resolve(self.openai,'gpt-5.4').threshold,787500)

    def test_missing_or_stale_summary_never_replaces_active_session(self):
        plan = resolve(self.openai,'gpt-4o')
        session = dict(last_seq=9,api_state=json.dumps({'context_tokens':100000}))
        self.assertFalse(plan.resume_from_summary({},session,48000))
        self.assertFalse(plan.resume_from_summary(dict(summary='old',summary_seq=8),session,48000))
        self.assertTrue(plan.resume_from_summary(dict(summary='current',summary_seq=9),session,48000))
        damaged=dict(last_seq=9,api_state='invalid'*500)
        self.assertFalse(plan.resume_from_summary(dict(summary='current',summary_seq=9),damaged,100))
        unknown = resolve(self.openai,'no-window')
        self.assertFalse(unknown.resume_from_summary(dict(summary='current',summary_seq=9),session,48000))

    def test_compaction_metrics_handle_missing_window_and_zero_savings(self):
        unknown=report('openai','native',None,200,50)
        self.assertIsNone(unknown['freed_percent'])
        self.assertEqual(unknown['reduction_percent'],75)
        self.assertIsNone(unknown['cost_usd'])
        larger=report('anthropic','native',10000,300,301)
        self.assertEqual((larger['freed_percent'],larger['reduction_percent']),(0,0))
        missing=report('openai','native',10000,None,100)
        self.assertIsNone(missing['freed_percent'])
        self.assertIsNone(missing['reduction_percent'])

    def test_local_summary_only_restarts_after_measured_threshold(self):
        f=test_core.CoreTests()
        f.setUp()
        self.addCleanup(f.tearDown)
        self.openai.config['enabled']=True
        f.engine.connectors['openai']=self.openai
        summary='summary after second turn'
        second='two<cyai-continuity>'+json.dumps({'summary':summary})+'</cyai-continuity>'
        with server(openai_text('one'),openai_text(second,usage={'input_tokens':96000,'output_tokens':10}),
                    openai_text('three')) as (_,requests):
            for i in range(3):
                result=f.run_job(f.spec(steps=[dict(connector='openai',model='gpt-4o',instruction='turn '+str(i))]))
                self.assertEqual(result['status'],'succeeded',result)
            self.assertTrue(any(it.get('phase')=='final_answer' for it in requests[1][2]['input']))
            self.assertFalse(any(it.get('phase')=='final_answer' for it in requests[2][2]['input']))
            self.assertIn(summary,str(requests[2][2]['input']))
            self.assertEqual(len(f.store.rows("SELECT id FROM sessions WHERE connector='openai'")),2)
            detail=f.service.conversation(f.conversation)
            self.assertEqual([e['mode'] for e in detail['compactions']],['local'])
            event=detail['compactions'][0]
            self.assertEqual((event['before_tokens'],event['after_tokens']),(96010,7))
            self.assertEqual(event['cost_usd'],0)
