const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
for(const lang of ['fr','en']){
 const connector={id:'openai',model:'gpt-5.4',api_options:{enable_python:true,model_prices:{before:[1,2,1]}},api_month:{usd:1.6,agents:[{name:'a<b',usd:1.6,requests:3}]}};
 const anthropic={id:'anthropic',api_options:{}};
 const c=vm.createContext({state:{data:{connectors:[connector,anthropic]}},esc:x=>String(x??'').replaceAll('<','&lt;'),agentName:id=>id});
 require('./ui-locale.cjs')(c,lang);
 vm.runInContext(fs.readFileSync('cyai/web/api-connectors.js','utf8'),c);
 const html=c.apiConnectorFields(connector);
 for(const api of [connector,anthropic]){
  const options=c.apiConnectorFields(api);
  assert.match(options,/value="auto" selected/);
  assert.match(options,/name="compaction_threshold"[^>]+value=""/);
  assert.ok(options.includes(lang==='en'?'Based on the model':'Adapté au modèle'));
  assert.ok(options.includes(lang==='en'?'75% of each model':'75 % du contexte'));
  assert.match(c.apiConnectorFields({...api,api_options:{compaction_mode:'off'}}),/value="off" selected/);
 }
 assert.match(html,/name="enable_python" checked/);
 assert.ok(html.includes('https://chatgpt.com/settings/billing'));
 assert.ok(html.includes('a&lt;b'));
 assert.ok(html.includes(lang==='en'?'Run Python scripts':'Exécuter des scripts Python'));
 assert.ok(!c.apiConnectorFields(anthropic).includes('chatgpt.com'));
 const form=new Map(Object.entries({enable_check:'on',enable_git:'on',command_timeout:'60',max_requests:'20',
    test_command:'python -m unittest',auto_check:'on',repair_rounds:'3',mission_limit_usd:'0.3',
    agent_limit_usd:'0.2',monthly_limit_usd:'180',rate_input:'1',rate_output:'5',rate_cache:'0.1',rate_model:'custom'}));
 const data=c.apiConnectorSettings(form,'openai');
 assert.equal(data.enable_python,false);
 assert.equal(data.enable_check,true);
 assert.equal(data.trust_checks,false);
 assert.equal(data.repair_rounds,3);
 assert.deepEqual([...data.model_prices.custom],[1,5,.1]);
 assert.ok(data.model_prices.before);
 c.rememberApiConnector(connector,data);
 assert.equal(anthropic.api_options.mission_limit_usd,.3);
 assert.ok(!Object.hasOwn(anthropic.api_options,'enable_git'));
 const summary=c.apiMissionCosts({usd:.2,limit:.3,agents:[{name:'Developer',usd:.2,requests:2}]});
 assert.match(summary,/Developer/);
 assert.match(summary,/progress max="0.3"/);
 assert.ok(summary.includes(lang==='en'?'ESTIMATED API COST':'COÛT API ESTIMÉ'));
}
console.log('PASS: agent controls, shared budget, local rates, spend and localization.');
