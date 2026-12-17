"""Context measurements, chat overrides and persisted timeline entries."""
import json
import unittest

from cyai.api_connectors import OpenAI, Usage
from cyai.connectors import Anthropic, Control
from sdk_server import server
from test_api_connectors import Secrets, openai_text, claude_text
import test_core


class ChatContextTests(unittest.TestCase):
    def setUp(self):
        self.f = test_core.CoreTests()
        self.f.setUp()
        self.addCleanup(self.f.tearDown)
        self.f.engine.connectors.update(
            openai=OpenAI('openai',{'enabled':True,'model':'gpt-5.4'},Secrets()),
            anthropic=Anthropic('anthropic',{'enabled':True,'model':'claude-sonnet-4-6'},Secrets()))

    def change(self, mode, provider='openai', **fields):
        model = self.f.engine.connectors[provider].config['model']
        return self.f.service.action('chat_compaction',dict(id=self.f.conversation,connector=provider,
                                                            model=model,mode=mode,**fields))

    def detail(self):
        return self.f.service.conversation(self.f.conversation)

    def run_turn(self, provider='openai'):
        model = self.f.engine.connectors[provider].config['model']
        result = self.f.run_job(self.f.spec(steps=[dict(connector=provider,model=model,instruction='turn')]))
        self.assertEqual(result['status'],'succeeded',result)
        return self.f.service.mission(result['id'])['events']

    def test_scoped_settings_preview_and_inheritance(self):
        self.change('percent',percent=60)
        self.change('tokens','anthropic',tokens=70000)
        plans = self.detail()['context_plans']
        self.assertEqual(plans['openai']['models']['gpt-5.4']['threshold'],630000)
        self.assertEqual(plans['openai']['models']['gpt-5.4-mini']['threshold'],240000)
        claude = plans['anthropic']['models']['claude-sonnet-4-6']
        self.assertEqual((claude['floor'],claude['ceiling'],claude['threshold']),(50000,945904,70000))
        self.f.service.action('agent_settings',dict(scope='conversation',id=self.f.conversation,
                                                    settings={'instructions':'other setting'}))
        self.assertEqual(self.detail()['context_plans'],plans)
        other = self.f.service.action('create_conversation',dict(project_id=self.f.project,title='Other'))['id']
        self.assertIsNone(self.f.service.conversation(other)['context_plans']['openai']['choice'])
        self.change('off')
        self.assertEqual(self.detail()['context_plans']['openai']['models']['gpt-5.4']['mode'],'off')
        self.change('inherit')
        self.assertEqual(self.detail()['context_plans']['openai']['models']['gpt-5.4']['threshold'],787500)
        self.assertEqual(self.detail()['context_plans']['anthropic'],plans['anthropic'])
        self.change('inherit','anthropic')
        self.assertEqual(json.loads(self.detail()['agent_settings']),{'instructions':'other setting'})

    def test_invalid_thresholds_do_not_change_settings(self):
        for value in (0,-1,None,96,True,6.5,'70'):
            with self.assertRaises(ValueError):
                self.change('percent',percent=value)
        with self.assertRaises(ValueError):
            self.change('tokens',tokens=1050000)
        with self.assertRaises(ValueError):
            self.change('tokens','anthropic',tokens=49999)
        with self.assertRaises(ValueError):
            self.change('other')
        self.assertIsNone(self.detail()['context_plans']['openai']['choice'])

    def test_measurement_persists_but_billed_input_is_not_replayed_after_compaction(self):
        compact = [{'type':'compaction','encrypted_content':'private-data'},
                   {'type':'message','role':'assistant','content':[{'type':'output_text','text':'Done'}]}]
        self.change('percent',percent=60)
        with server(openai_text(usage={'input_tokens':630001,'output_tokens':10}),
                    openai_text(output=compact,usage={'input_tokens':650000,'output_tokens':200}),
                    (400,b'{}'),
                    openai_text()) as (_,requests):
            events = self.run_turn()
            measures = [e['data'] for e in events if e['kind']=='context_usage']
            self.assertTrue(measures[0]['estimated'])
            self.assertFalse(measures[-1]['estimated'])
            self.assertEqual(measures[-1]['tokens'],630011)
            detail = self.detail()
            self.assertEqual(detail['sessions'][-1]['context_tokens'],630011)
            self.assertFalse(detail['compactions'])
            self.change('tokens',tokens=620000)
            self.assertEqual(self.detail()['sessions'],detail['sessions'])
            events = self.run_turn()
            self.assertIsNone([e['data'] for e in events if e['kind']=='context_usage'][-1]['tokens'])
            detail = self.detail()
            self.assertNotIn('context_tokens',detail['sessions'][-1])
            self.assertNotIn('private-data',json.dumps(detail))
            self.assertEqual([e['mode'] for e in detail['compactions']],['native'])
            event=detail['compactions'][0]
            self.assertEqual(event['before_tokens'],650000)
            self.assertIsNone(event['after_tokens'])
            self.assertIsNone(event['freed_percent'])
            self.assertIsNone(event['cost_usd'])
            self.assertAlmostEqual(event['call_usd'],3.2545)
            self.assertEqual(requests[2][0],'/v1/responses/input_tokens')
            self.run_turn()
            self.assertEqual(self.detail()['sessions'][-1]['context_tokens'],10)
            self.assertEqual(self.detail()['compactions'],detail['compactions'])
            self.assertEqual([r[2]['context_management'][0]['compact_threshold'] for r in requests if r[0]=='/v1/responses'],
                             [630000,620000,620000])

    def test_claude_counts_cache_and_uses_post_compaction_iteration(self):
        usage = dict(input_tokens=120,cache_read_input_tokens=40,cache_creation_input_tokens=60,output_tokens=10)
        iterations = [dict(type='compaction',input_tokens=900000,output_tokens=1500),dict(type='message',**usage)]
        self.change('percent','anthropic',percent=1)
        with server(claude_text(compaction='summary',usage=dict(iterations=iterations,**usage))) as (_,requests):
            events = self.run_turn('anthropic')
            self.assertEqual(requests[0][2]['context_management']['edits'][0]['trigger']['value'],50000)
        self.assertEqual(self.detail()['sessions'][-1]['context_tokens'],230)
        self.assertEqual(len(self.detail()['compactions']),1)
        event=self.detail()['compactions'][0]
        self.assertEqual((event['before_tokens'],event['after_tokens']),(900000,220))
        self.assertAlmostEqual(event['freed_percent'],89.978)
        self.assertAlmostEqual(event['cost_usd'],2.7225)
        self.assertIsNone(event['call_usd'])
        self.assertEqual([e['data']['tokens'] for e in events if e['kind']=='context_usage'][-1],230)

    def test_openai_compaction_only_has_its_own_cost_and_correct_denominators(self):
        compact=[dict(type='compaction',encrypted_content='opaque')]
        with server(openai_text(output=compact,usage=dict(input_tokens=210000,output_tokens=200)),
                    b'{"input_tokens":52500}',openai_text()) as (_,requests):
            events=self.run_turn()
            self.assertEqual(requests[1][2]['input'],compact)
        event=self.detail()['compactions'][0]
        self.assertEqual((event['before_tokens'],event['after_tokens']),(210000,52500))
        self.assertEqual((event['window'],event['freed_percent'],event['reduction_percent']),(1050000,15,75))
        self.assertAlmostEqual(event['cost_usd'],.528)
        self.assertEqual(len([e for e in events if e['kind']=='usage']),2)
        self.assertEqual(len(self.f.store.rows('SELECT id FROM api_costs')),2)
        self.f.engine.connectors['openai'].config['model_prices']={'gpt-5.4':[90,120,10]}
        self.assertEqual(self.detail()['compactions'][0],event)

    def test_followup_estimate_excludes_previous_output_and_opaque_history(self):
        events = []
        control = Control(10,lambda _:False,lambda kind,data:events.append((kind,data)))
        usage = Usage(control,self.f.engine.connectors['openai'],'gpt-5.4')
        body = {'input':[{'role':'user','content':'hello'}]}
        usage.start(body)
        usage.record({'input_tokens':100,'output_tokens':80})
        body['input'].append({'role':'assistant','content':'x'*320})
        usage.start(body)
        self.assertTrue(events[-1][1]['estimated'])
        self.assertTrue(180 <= events[-1][1]['tokens'] < 200)
        for item in ({'content':[{'type':'input_image'}]},{'encrypted_content':'opaque'}):
            usage.start({'input':[item]})
            self.assertIsNone(events[-1][1]['tokens'])
        usage.start(body,1234)
        self.assertEqual(events[-1][1]['tokens'],1234)
        self.assertFalse(events[-1][1]['estimated'])
        usage.record({})
        self.assertIsNone(control.api_context_tokens)
