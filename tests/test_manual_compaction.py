"""A manual operation is a billable, atomic change to a single API session."""
import json
import threading
import unittest

from cyai.api_connectors import OpenAI
from cyai.connectors import Anthropic
from sdk_server import server
from test_api_connectors import Secrets, openai_text, claude_text
import test_core


def wire(**fields):
    return json.dumps(fields).encode()


def claude_compaction(text):
    return wire(stop_reason='compaction',content=[dict(type='compaction',content=text,signature='keep-signed')],
                usage=dict(input_tokens=0,output_tokens=0,iterations=[
                    dict(type='compaction',input_tokens=9000,output_tokens=33)]))


OPAQUE = dict(type='compaction',encrypted_content='opaque-data')
RETAINED = dict(role='user',content='Keep all input preceding the opaque item.')
COMPACT = wire(output=[RETAINED,OPAQUE],usage=dict(input_tokens=1200,output_tokens=76))
COUNT = wire(input_tokens=181)


class ManualCompactionTests(unittest.TestCase):
    def setUp(self):
        f = self.f = test_core.CoreTests()
        f.setUp()
        self.addCleanup(f.tearDown)
        f.engine.connectors.update(
            openai=OpenAI('openai',{'enabled':True,'model':'gpt-5.4'},Secrets()),
            anthropic=Anthropic('anthropic',{'enabled':True,'model':'claude-sonnet-4-6'},Secrets()))

    def detail(self):
        return self.f.service.conversation(self.f.conversation)

    def state(self):
        return json.loads(self.f.store.one('SELECT api_state FROM sessions ORDER BY rowid DESC LIMIT 1')['api_state'])

    def turn(self, provider='openai'):
        result=self.f.run_job(self.f.spec(steps=[dict(connector=provider,instruction='turn')]))
        self.assertEqual(result['status'],'succeeded',result['steps'][0]['error'])

    def request(self):
        s=self.detail()['sessions'][-1]
        return dict(id=self.f.conversation,connector=s['connector'],model=s['model'],
                    session_id=s['id'],last_seq=s['last_seq'])

    def start(self):
        return self.f.service.action('compact_now',self.request())['mission_id']

    def compact(self, expected='succeeded'):
        result=self.f.wait(self.start())
        self.assertEqual(result['status'],expected,result['steps'][0]['error'])
        return result

    def test_openai_under_threshold_preserves_window_history_and_preference(self):
        with server(openai_text(usage=dict(input_tokens=10000,output_tokens=181)),
                    COMPACT,COUNT,openai_text(),openai_text()) as (_,requests):
            self.turn()
            self.f.service.action('chat_compaction',dict(id=self.f.conversation,connector='openai',mode='off'))
            before=self.detail()
            old=self.state()
            result=self.compact()
            self.assertEqual(requests[1][0],'/v1/responses/compact')
            self.assertEqual(requests[1][2]['input'],old['history'])
            self.assertNotIn('context_management',requests[1][2])
            self.assertEqual(requests[2][0],'/v1/responses/input_tokens')
            self.assertEqual(self.state()['history'],[RETAINED,OPAQUE])
            self.assertGreater(result['api_cost']['usd'],0)
            after=self.detail()
            self.assertEqual(before['messages'],after['messages'])
            self.assertEqual(before['agent_settings'],after['agent_settings'])
            self.assertEqual(after['sessions'][0]['context_tokens'],181)
            self.assertEqual([e['trigger'] for e in after['compactions']],['manual'])
            event=after['compactions'][0]
            self.assertEqual((event['before_tokens'],event['after_tokens']),(10181,181))
            self.assertAlmostEqual(event['freed_percent'],100*10000/1050000)
            self.assertEqual(event['cost_usd'],result['api_cost']['usd'])
            self.assertAlmostEqual(event['cost_usd'],.00414)
            self.assertNotIn('opaque-data',json.dumps(after))
            self.turn()
            self.turn()
            for request in requests[3:]:
                self.assertEqual(request[2]['input'][:2],[RETAINED,OPAQUE])
                self.assertNotIn('context_management',request[2])
            self.assertEqual(len(self.detail()['compactions']),1)

    def test_claude_signed_replay_then_automatic_refresh(self):
        self.f.engine.connectors['anthropic'].config['enable_python']=True
        with server(claude_text(),claude_compaction('First'),COUNT,claude_text(),
                    wire(input_tokens=780000),claude_compaction('Next'),COUNT,claude_text()) as (_,requests):
            self.turn('anthropic')
            result=self.compact()
            self.assertGreater(result['api_cost']['usd'],0)
            self.assertEqual(requests[1][2]['compaction'],{'type':'summarize'})
            self.assertEqual(requests[1][2]['tools'],requests[0][2]['tools'])
            self.assertEqual(requests[1][2]['system'],requests[0][2]['system'])
            self.assertEqual(self.state()['history'][0]['content'][0]['signature'],'keep-signed')
            self.turn('anthropic')
            self.turn('anthropic')
            for _,headers,body in requests[1:]:
                self.assertIn('compact-2026-09-04',headers.values())
                self.assertNotIn('context_management',body)
            self.assertEqual(requests[3][2]['messages'][0]['content'][0]['content'],'First')
            self.assertEqual(requests[-1][2]['messages'][0]['content'][0]['content'],'Next')
            self.assertEqual(requests[-1][2]['messages'][-1]['role'],'user')
            self.assertEqual([e['trigger'] for e in self.detail()['compactions']],['manual',None])
            for event in self.detail()['compactions']:
                self.assertEqual(event['after_tokens'],181)
                self.assertAlmostEqual(event['cost_usd'],.027495)

    def test_bad_or_rejected_result_keeps_history_and_has_no_marker(self):
        with server(claude_text(),wire(stop_reason='compaction',content=[dict(type='compaction',content='')]),
                    (400,b'{}')) as (_,requests):
            self.turn('anthropic')
            old=self.state()
            self.compact('failed')
            self.compact('failed')
            self.assertEqual(len(requests),3)
            self.assertEqual(self.state(),old)
            self.assertFalse(self.detail()['compactions'])

    def test_count_failure_clears_stale_gauge_and_no_double_submission(self):
        entered=threading.Event()
        release=threading.Event()
        def held(_):
            entered.set()
            release.wait(5)
            return COMPACT
        with server(openai_text(),held,(400,b'{}')) as (_,requests):
            self.turn()
            job=self.start()
            try:
                self.assertTrue(entered.wait(5))
                with self.assertRaises(ValueError):
                    self.start()
            finally:
                release.set()
            self.assertEqual(self.f.wait(job)['status'],'succeeded')
            self.assertNotIn('context_tokens',self.detail()['sessions'][0])
            event=self.detail()['compactions'][0]
            self.assertIsNone(event['after_tokens'])
            self.assertIsNone(event['freed_percent'])
            self.assertGreater(event['cost_usd'],0)
            self.assertEqual(len(requests),3)

    def test_empty_stale_and_non_api_request_rejected_without_transport(self):
        with server(openai_text()) as (_,requests):
            for provider in ('openai','codex','claude-code'):
                with self.assertRaises(ValueError):
                    self.f.service.action('compact_now',dict(id=self.f.conversation,connector=provider,model='gpt-5.4'))
            self.turn()
            for bad in (dict(session_id='wrong'),dict(last_seq=-1),dict(model='other')):
                with self.assertRaises(ValueError):
                    self.f.service.action('compact_now',{**self.request(),**bad})
            self.assertEqual(len(requests),1)

    def test_budget_blocks_before_generation(self):
        with server(openai_text(),wire(input_tokens=10000)) as (_,requests):
            self.turn()
            self.f.engine.mission_limit_usd=0.00001
            old=self.state()
            result=self.compact('failed')
            self.assertIn('Plafond',result['steps'][0]['error'])
            self.assertEqual(self.state(),old)
            self.assertEqual(len(requests),2)
            self.assertFalse(self.detail()['compactions'])

    def test_older_model_gets_a_bounded_summary_without_tools(self):
        self.f.engine.connectors['openai'].config.update(model='gpt-4o',max_output_tokens=900)
        reply=wire(status='completed',output=[dict(type='message',content=[
            dict(type='output_text',text='Keep this decision')])],usage=dict(input_tokens=4000,output_tokens=25))
        with server(openai_text(),reply,COUNT,openai_text()) as (_,requests):
            self.turn()
            self.compact()
            self.assertEqual(requests[1][0],'/v1/responses')
            self.assertEqual(requests[1][2]['max_output_tokens'],900)
            self.assertEqual(requests[1][2]['tools'],[])
            self.assertEqual(self.detail()['compactions'][0]['mode'],'summary')
            self.turn()
            self.assertIn('Keep this decision',str(requests[-1][2]['input']))

    def test_cancellation_keeps_previous_context(self):
        entered,release=threading.Event(),threading.Event()
        def held(_):
            entered.set()
            release.wait(5)
            return COMPACT
        with server(openai_text(),held) as (_,requests):
            self.turn()
            old=self.state()
            job=self.start()
            try:
                self.assertTrue(entered.wait(5))
                self.f.engine.cancel(job)
            finally:
                release.set()
            self.assertEqual(self.f.wait(job)['status'],'cancelled')
            self.assertEqual(self.state(),old)
            self.assertFalse(self.detail()['compactions'])
