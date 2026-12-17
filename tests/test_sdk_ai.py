"""Real CyMCPSDK DLL, loopback providers, disposable processes and no account access."""
import asyncio
import copy
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch,Mock


from cyai import sdk_ai
from cyai.api_connectors import OpenAI
from cyai.connectors import Anthropic,Cancelled,Control,OpenCode,Ollama,JsonProcess,spawn
from cyai.cymcp_sdk import sdk_info
from cyai.extra_connectors import OpenRouter
from sdk_server import server,frames
from test_api_connectors import Secrets,openai_text,claude_text
from test_api_agent import tool_response


class BridgeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.events = []
        self.saved = []
        self.control = Control(10,Mock(return_value=False),lambda k,d:self.events.append((k,d)))
        self.control.save_api_state = lambda item:self.saved.append(copy.deepcopy(item))
        self.control.api_session_id = 'resume'
        no_python_network = patch('urllib.request.urlopen',side_effect=AssertionError('unexpected Python HTTP'))
        no_python_network.start()
        self.addCleanup(no_python_network.stop)

    def test_feature_flag_and_no_old_dll_fallback(self):
        self.assertTrue(sdk_info()['ai'])
        self.assertTrue(sdk_ai.exchange(dict(op='providers')))
        sdk_ai.library.cache_clear()
        with patch('cyai.sdk_ai.load_library') as lib:
            lib.return_value.cyai_sdk_features.return_value = 7
            with self.assertRaisesRegex(RuntimeError,'adaptateur IA'):
                sdk_ai.models('openai','fake')

    def test_catalogues_use_one_sdk_request(self):
        for provider,cls in [('openai',OpenAI),('anthropic',Anthropic),('ollama',Ollama),('openrouter',OpenRouter)]:
            reply = b'{"models":[{"name":"demo"}]}' if provider=='ollama' else b'{"data":[{"id":"demo"}]}'
            with self.subTest(provider=provider),server(reply) as (_,requests):
                self.assertEqual(cls(provider,{},Secrets()).models()[0]['id'],'demo')
                self.assertEqual(len(requests),1)

    def test_tool_denial_usage_and_resume_in_both_protocols(self):
        for provider,cls,answer in [('openai',OpenAI,openai_text),('anthropic',Anthropic,claude_text)]:
            self.control.api_state = {}
            self.control.approve.reset_mock()
            call = tool_response(provider,'write_file',dict(path='denied.txt',content='blocked'))
            with self.subTest(provider=provider),server(call,answer('Été'),answer('Suite')) as (_,requests):
                c = cls(provider,{},Secrets())
                self.assertEqual(c.run('first',self.root,'fixture',None,self.control),'Été')
                self.assertFalse((self.root/'denied.txt').exists())
                self.control.approve.assert_called_once()
                self.assertIn('error',str(requests[1][2].get('input') or requests[1][2]['messages']))
                self.assertEqual([d for k,d in self.events if k=='usage'][-1]['input_tokens'],14)
                self.control.api_state = self.saved[-1]
                self.assertEqual(c.run('next',self.root,'fixture','resume',self.control),'Suite')
                self.assertIn('Été',str(requests[2][2]))
                self.assertEqual(len(requests),3)

    def test_plugin_gateway_and_no_replay_after_failure(self):
        self.control.plugin_call = Mock(return_value={'ok':True})
        call = tool_response('openai','cyai_call',{'action':'get_state'})
        with server(call,(429,b'{"error":{"code":"rate_limit","message":"slow down"}}')) as (_,requests):
            with self.assertRaises(sdk_ai.SDKError):
                OpenAI('openai',{},Secrets()).run('query',self.root,'fixture',None,self.control)
            self.control.plugin_call.assert_called_once_with('cyai_call',{'action':'get_state'})
            self.assertEqual(len(requests),2)
            self.assertEqual(self.saved[-1]['history'][-1]['type'],'function_call_output')

    def test_partial_tool_stream_never_runs(self):
        call = dict(type='function_call',name='write_file',arguments='{}',call_id='c')
        with server(frames([dict(type='response.output_item.done',item=call)])) as (_,requests):
            with self.assertRaises(sdk_ai.SDKError):
                OpenAI('openai',{},Secrets()).run('test',self.root,'fixture',None,self.control)
            self.control.approve.assert_not_called()
            self.assertEqual(len(requests),1)

    def test_request_limit_stops_native_tool_loop(self):
        c = OpenAI('openai',{'max_requests':1},Secrets())
        with server(tool_response('openai','list_files',dict(path='.'))) as (_,requests):
            with self.assertRaisesRegex(RuntimeError,'Limite de requêtes'):
                c.run('test',self.root,'fixture',None,self.control)
            self.assertEqual(len(requests),1)

    def test_extensions_stream_and_api_error(self):
        raw = frames([{'type':'response.output_text.delta','delta':'été 🍂'},
                      {'type':'response.completed','response':{'status':'completed','output':[
                          {'type':'message','content':[{'type':'output_text','text':'été 🍂'}]}]}}])
        with server(raw,(429,b'{"error":{"message":"quota test-api-key"}}')) as (base,requests):
            c = OpenAI('openai',dict(project_id='proj-1',reasoning_effort='high'),Secrets())
            self.assertEqual(c.run('test',self.root,'fixture',None,self.control),'été 🍂')
            self.assertEqual(requests[0][2]['reasoning']['effort'],'high')
            self.assertIn('proj-1',requests[0][1].values())
            with self.assertRaisesRegex(RuntimeError,'429') as error:
                c.run('test',self.root,'fixture',None,self.control)
            self.assertNotIn('test-api-key',str(error.exception))
            self.assertEqual(len(requests),2)

    def test_cancel_silent_provider_and_sdk_http(self):
        def silent(waiting):
            self.control.cancelled.set()
            waiting.wait(5)
            return b'{}'
        for native in (True,False):
            self.control.cancelled.clear()
            with self.subTest(native=native),server(silent) as (base,_):
                start = time.monotonic()
                with self.assertRaises(Cancelled):
                    if native:
                        OpenAI('openai',{},Secrets()).run('test',self.root,'fixture',None,self.control)
                    else:
                        with sdk_ai.open_stream(base,{},'{}',timeout=10,control=self.control) as stream:
                            list(stream)
                self.assertLess(time.monotonic()-start,3)

    def test_masking_and_stdio(self):
        code = ('import os,json,sys\n'
                'd=json.loads(sys.stdin.readline())\n'
                'print(json.dumps([d,any(os.getenv(k) for k in ("CYAI_TEST","DEMO_API_KEY","DEMO_AUTH_TOKEN"))]))')
        with patch.dict(os.environ,{'DEMO_API_KEY':'private','CYAI_TEST':'private'}):
            proc = spawn([sys.executable,'-X','utf8','-c',code],self.root,{'DEMO_AUTH_TOKEN':'private'})
            proc.stdin.write('{"prompt":"été"}\n')
            proc.stdin.close()
            self.assertEqual(proc.wait(5),0)
            self.assertEqual(json.loads(next(iter(proc.stdout))),[{'prompt':'été'},False])
        self.assertEqual(sdk_ai.capture([sys.executable,'-c','print(42)']).stdout.strip(),'42')

    def test_codex_rpc_transport(self):
        code = ('import sys,json\n'
                'for line in sys.stdin:\n'
                ' d=json.loads(line); print(json.dumps({"id":d["id"],"result":{"method":d["method"]}}),flush=True)')
        rpc = JsonProcess([sys.executable,'-c',code],self.root,self.control)
        try:
            self.assertEqual(rpc.request('initialize',{}),{'method':'initialize'})
        finally:
            rpc.close()
        self.assertEqual(rpc.proc.poll(),0)

    def test_opencode_uses_sdk_http_and_preserves_denial(self):
        replies = [b'{}',b'{"id":"s"}',b'[]',b'{}',b'[{"sessionID":"s","id":"p"}]',b'{}',
                   b'[{"info":{"id":"m","role":"assistant","finish":"stop"},"parts":[{"id":"v","type":"text","text":"ok"}]}]',b'{}']
        self.control.conversation_title = 'fixture'
        with server(*replies) as (_,requests),patch('cyai.connectors.executable',return_value=[sys.executable]), \
                patch('cyai.connectors.spawn',return_value=spawn([sys.executable,'-c','import time; time.sleep(8)'],self.root)):
            self.assertEqual(OpenCode('opencode',{},None).run('hey',self.root,'p/m',None,self.control),'ok')
            self.assertEqual(requests[1][2],{'title':'fixture'})
            self.assertEqual(requests[5][2],{'reply':'reject'})
            self.assertEqual(requests[-1][0],'/session/s/abort')

    def test_claude_transport_stdio_and_permission_prompt(self):
        from cyai.sdk_claude import ClaudeTransport
        from claude_agent_sdk import ClaudeAgentOptions

        async def interact():
            tr = ClaudeTransport(ClaudeAgentOptions(cli_path='claude.exe',cwd=self.root,can_use_tool=Mock()))
            code = 'import sys; print(sys.stdin.readline().strip(),flush=True)'
            def fake_cli(command,root,env):
                self.assertIn('--permission-prompt-tool',command)
                self.assertIn('stdio',command)
                return spawn([sys.executable,'-c',code],root,env)
            with patch('cyai.sdk_claude.spawn',side_effect=fake_cli):
                await tr.connect()
                try:
                    await tr.write('{"type":"fixture"}\n')
                    self.assertEqual([m async for m in tr.read_messages()],[{'type':'fixture'}])
                finally:
                    await tr.close()
        asyncio.run(interact())
