'use strict';
const agentFlags=['enable_powershell','enable_python','enable_git','enable_check','auto_check','trust_checks'];
const agentText=['powershell_path','python_path','build_command','test_command'];
const agentNumbers=['command_timeout','repair_rounds','max_requests','mission_limit_usd','agent_limit_usd','monthly_limit_usd'];
function apiDollars(value){
 return Number(value).toLocaleString(CYAI_FORMAT_LOCALE,{minimumFractionDigits:2,maximumFractionDigits:8})+' USD';
}
function apiAgentCosts(agents){
 return agents.map(a=>`<div class="context-row"><span>${esc(['openai','anthropic'].includes(a.name)?agentName(a.name):a.name)} · ${a.requests}×</span><b>${a.uncertain&&!a.usd?'—':apiDollars(a.usd)}${a.uncertain?' *':''}</b></div>`).join('');
}
function apiMissionCosts(cost){
 if(!cost?.agents?.length)return '';
 return ui`<section class="inspector-section api-cost"><h3>COÛT API ESTIMÉ</h3>
 <div class="context-row"><strong>Mission</strong><strong>${apiDollars(cost.usd)}${cost.limit?' / '+apiDollars(cost.limit):''}</strong></div>
 ${cost.limit?`<progress max="${cost.limit}" value="${Math.min(cost.limit,cost.usd)}"></progress>`:''}
 ${apiAgentCosts(cost.agents)}
 ${cost.uncertain?ui('<p class="context-info">* Estimation partielle. Des appels sont en cours, sans tarif ou sans usage confirmé.</p>'):''}</section>`;
}
function apiAgentFields(connector){
 const o=connector.api_options||{},custom=o.model_prices||{};
 const toggle=(key,label)=>`<label class="api-context-reuse"><input type="checkbox" name="${key}" ${o[key]?'checked':''}>${ui(label)}</label>`;
 const field=(key,label,min,max,base,step=1)=>`<label>${ui(label)}<input type="number" name="${key}" min="${min}" max="${max}" step="${step}" value="${esc(o[key]??base)}" required></label>`;
 const cap=(key,label)=>field(key,label,0,1000000,0,'any');
 const prices={...connector.api_prices,...custom};
 return ui`<fieldset class="api-connector-options api-agent"><legend>Agent de développement</legend>
 <p>La recherche et les patchs sont intégrés. Les commandes locales ont les droits de ton compte et peuvent sortir du projet. Active-les uniquement pour des projets de confiance.</p>
 ${toggle('enable_powershell','Terminal PowerShell')}
 ${toggle('enable_python','Exécuter des scripts Python')}
 ${toggle('enable_git','Git local et commits ciblés')}
 <p>Chaque commande, script et opération Git demande une confirmation individuelle.</p>
 <details><summary>Exécutables et délais</summary>
 <label>PowerShell (.exe)<input name="powershell_path" value="${esc(o.powershell_path)}" placeholder="pwsh / powershell"></label>
 <label>Python (.exe)<input name="python_path" value="${esc(o.python_path)}" placeholder="python / python3"></label>
 <p>Chemin absolu facultatif. Pour un environnement virtuel, sélectionne son interpréteur Python.</p>
 ${field('command_timeout','Délai par commande (s)',1,3600,120)}</details>
 <details><summary>Compilation, tests et corrections</summary>
 ${toggle('enable_check','Autoriser les contrôles PowerShell configurés')}
 <label>Compilation<input name="build_command" placeholder="dotnet build" value="${esc(o.build_command)}"></label>
 <label>Tests<input name="test_command" placeholder="python -m unittest discover -s tests" value="${esc(o.test_command)}"></label>
 ${toggle('auto_check','Vérifier après modification et corriger les échecs')}
 ${field('repair_rounds','Tentatives de correction',0,10,2)}
 ${toggle('trust_checks','Suivre l’approbation automatique de la conversation pour ces contrôles')}
 <p>Ces commandes s’appliquent à tous les projets du connecteur. Les tests peuvent exécuter du code modifié par l’agent.</p>
 </details>
 ${field('max_requests','Requêtes API maximum par exécution',1,500,48)}
 </fieldset>
 <fieldset class="api-connector-options api-agent"><legend>Budget API en dollars</legend>
 <div class="context-row"><span>Mois en cours (UTC)</span><b>${apiDollars(connector.api_month?.usd||0)}${connector.api_month?.uncertain?' *':''}</b></div>
 ${connector.api_month?.agents?.length?ui`<details class="api-cost"><summary>Dépenses par agent</summary>${apiAgentCosts(connector.api_month.agents)}${connector.api_month.uncertain?ui('<p>* Estimation partielle. Des appels sont en cours, sans tarif ou sans usage confirmé.</p>'):''}</details>`:''}
 <p>Estimations locales, hors abonnements. Les montants incluent les réservations. Un plafond à zéro désactive cette limite.</p>
 ${cap('mission_limit_usd','Par mission, toutes API directes confondues')}
 <div class="two-fields">${cap('agent_limit_usd','Par agent et mission')}${cap('monthly_limit_usd','Par mois pour ce fournisseur')}</div>
 <p>Avec un plafond actif, CyAI compte les tokens et réserve une marge avant chaque requête. Un tarif inconnu bloque la requête.</p>
 <details><summary>Tarifs par million de tokens</summary>
 <p>Tarifs standard en USD. Un tarif personnalisé remplace le tarif intégré pour cet identifiant exact.</p>
 <div class="api-price-grid"><b>Modèle</b><b>Entrée</b><b>Sortie</b><b>Cache</b>${Object.entries(prices).map(([m,r])=>`<span>${esc(m)}${Object.hasOwn(custom,m)?' *':''}</span>${r.map(n=>`<span>${esc(n)}</span>`).join('')}`).join('')}</div>
 <label>Modèle à personnaliser<input name="rate_model" placeholder="${esc(connector.model||'')}"></label>
 <div class="api-prices"><label>Entrée<input name="rate_input" type="number" min="0.000001" step="any"></label><label>Sortie<input name="rate_output" type="number" min="0.000001" step="any"></label><label>Cache<input name="rate_cache" type="number" min="0.000001" step="any"></label></div>
 <p>Pour retirer un tarif personnalisé, indique uniquement le modèle et laisse les trois prix vides.</p>
 </details></fieldset>`;
}
function agentSettings(form,id){
 const result={};
 if(!form.has('max_requests'))return result;
 for(const key of agentFlags)result[key]=form.has(key);
 for(const key of agentText)result[key]=(form.get(key)||'').trim();
 for(const key of agentNumbers)result[key]=Number(form.get(key));
 const model=(form.get('rate_model')||'').trim();
 const rates=['rate_input','rate_output','rate_cache'].map(k=>form.get(k)||'');
 if(rates.some(Boolean)&&(!model||!rates.every(Boolean)))throw Error(ui('Indique le modèle et les trois tarifs.'));
 if(model){
   const connector=state.data.connectors.find(c=>c.id===id);
   result.model_prices={...connector.api_options?.model_prices,[model]:rates.map(Number)};
   if(!rates.some(Boolean))delete result.model_prices[model];
 }
 return result;
}
function apiConnectorFields(connector){
 const o=connector.api_options||{},openai=connector.id==='openai';
 return ui`<fieldset class="api-connector-options"><legend>Options API directes</legend><p>Appels directs avec votre clé API. La facturation et les crédits dépendent du projet API sélectionné. Aucun CLI n’est nécessaire.</p>${openai?ui`<div class="two-fields"><label>Projet OpenAI (facultatif)<input name="project_id" value="${esc(o.project_id||'')}" placeholder="proj_…"></label><label>Organisation OpenAI (facultatif)<input name="organization_id" value="${esc(o.organization_id||'')}" placeholder="org-…"></label></div><p><a href="https://developers.openai.com/api/docs/guides/chatgpt-api-credits" target="_blank" rel="noopener">Crédits API liés à votre offre ChatGPT</a></p>`:''}
 ${openai?ui`<p><a target="_blank" rel="noopener" href="https://chatgpt.com/settings/billing">Activer les crédits</a> · <a target="_blank" rel="noopener" href="https://platform.openai.com/settings/organization/billing/credit-grants">Vérifier le solde</a> · <a target="_blank" rel="noopener" href="https://platform.openai.com/api-keys">Créer une clé API</a></p>`:ui`<p><a target="_blank" rel="noopener" href="https://platform.claude.com/docs/en/about-claude/api-credits-for-subscribers">Activer les crédits</a> · <a target="_blank" rel="noopener" href="https://platform.claude.com/spending/billing">Vérifier le solde</a></p>`}
 <label>Tokens de sortie maximum<input name="max_output_tokens" type="number" min="1" step="1" value="${esc(o.max_output_tokens??4096)}"></label><p>Valeur demandée au fournisseur ; les capacités du modèle restent applicables.</p><label>Effort de raisonnement (facultatif)<input name="reasoning_effort" value="${esc(o.reasoning_effort||'')}" placeholder="low, medium, high…"></label><p>Laissez vide pour le défaut du modèle. Choisissez une valeur acceptée par ce modèle.</p>
 <label>Compactage du contexte<select name="compaction_mode"><option value="auto" ${o.compaction_mode!=='off'?'selected':''}>Automatique</option><option value="off" ${o.compaction_mode==='off'?'selected':''}>Désactivé</option></select></label>
 <label>Seuil de compactage (tokens)<input name="compaction_threshold" type="number" min="${openai?1:50000}" step="1" placeholder="${esc(ui('Adapté au modèle'))}" value="${esc(o.compaction_threshold||'')}"></label>
 <p>Laissez le champ vide pour viser 75 % du contexte de chaque modèle. CyAI réserve de la place pour la réponse. Une valeur saisie fixe le seuil pour ce connecteur.</p>
 ${openai?'':'<p>'+ui('Claude impose un seuil de compactage d’au moins 50 000 tokens.')+'</p>'}
 <p>Le compactage consomme des tokens. Si la capacité ou la compatibilité est inconnue, CyAI peut reprendre la conversation avec un résumé local.</p>
 <label class="api-context-reuse"><input type="checkbox" name="reuse_session" ${o.reuse_session!==false?'checked':''}> Reprendre le contexte API de cette conversation</label><p>L’historique API reste dans la base locale CyAI, isolé par conversation, modèle et tâche. Une sélection manuelle de messages démarre un nouveau contexte.</p><label>Consignes système API supplémentaires<textarea name="system_prompt" rows="3">${esc(o.system_prompt||'')}</textarea></label><p>Ces consignes et les consignes du projet sont renvoyées séparément de l’historique compactable.</p></fieldset>${apiAgentFields(connector)}`;
}
function apiConnectorSettings(form,id){
 const result={...agentSettings(form,id),reuse_session:form.has('reuse_session'),compaction_mode:form.get('compaction_mode')||'auto',reasoning_effort:(form.get('reasoning_effort')||'').trim(),system_prompt:form.get('system_prompt')||''};
 for(const name of ['max_output_tokens','compaction_threshold']){const raw=form.get(name);if(raw!==null&&raw!=='')result[name]=Number(raw);else result[name]=null;}
 if(id==='openai')for(const name of ['project_id','organization_id'])result[name]=(form.get(name)||'').trim();
 return result;
}

function rememberApiConnector(connector,data){
 // Update the visible DTO before the dialog closes; background refresh may still be pending.
 connector.model=data.model;connector.enabled=data.enabled;connector.api_options??={};
 for(const name of [...agentFlags,...agentNumbers,...agentText,'model_prices','max_output_tokens','compaction_mode','compaction_threshold','reasoning_effort','reuse_session','system_prompt','project_id','organization_id'])if(Object.hasOwn(data,name))connector.api_options[name]=data[name];
 if(Object.hasOwn(data,'mission_limit_usd'))for(const item of state.data.connectors){
   if(item.api_options)item.api_options.mission_limit_usd=data.mission_limit_usd;
 }
}
