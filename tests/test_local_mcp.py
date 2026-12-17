import json, unittest
from unittest.mock import Mock,patch
from sdk_server import server,frames
from cyai.local_tools import run
class LocalMCPTests(unittest.TestCase):
 def test_openai_fragmented_calls(self):
  c=Mock(spec=['benchmark','images','plugin_call','check','emit']);c.benchmark=False;c.images=[];first=[{'choices':[{'delta':{'tool_calls':[{'index':0,'id':'t','function':{'name':'cyai_call','arguments':'{"action":'}}]}}]},{'choices':[{'delta':{'tool_calls':[{'index':0,'function':{'arguments':'"local_state"}'}}]},'finish_reason':'tool_calls'}]},'[DONE]'];last=[{'choices':[{'delta':{'content':'OK'},'finish_reason':'stop'}]},'[DONE]']
  with server(frames(first),frames(last)) as (base,requests):
   c.plugin_call.return_value={'ok':True};self.assertEqual(run('llama.cpp',base,'test',c,'model'),'OK');c.plugin_call.assert_called_once_with('cyai_call',{'action':'local_state'});self.assertEqual(requests[1][2]['messages'][-1]['tool_call_id'],'t')
 def test_interruption_never_executes(self):
  c=Mock(spec=['benchmark','images','plugin_call','check','emit']);c.benchmark=False;c.images=[]
  with server(frames([{'choices':[{'delta':{'tool_calls':[{'index':0,'function':{'name':'cyai_actions','arguments':'{}'}}]}}]}])) as (base,_):
   with self.assertRaises(RuntimeError):run('llama.cpp',base,'test',c,'model')
  c.plugin_call.assert_not_called()
 def test_ollama_tools(self):
  c=Mock(spec=['benchmark','images','plugin_call','check','emit']);c.benchmark=False;c.images=[];c.plugin_call.return_value={'isError':True,'content':'denied'}
  with server(frames([{'message':{'tool_calls':[{'function':{'name':'cyai_actions','arguments':{}}}]},'done':True}],True),frames([{'message':{'content':'Denied'},'done':True}],True)) as (base,_):
   self.assertEqual(run('ollama',base,'test',c,'model'),'Denied');c.plugin_call.assert_called_once_with('cyai_actions',{})
