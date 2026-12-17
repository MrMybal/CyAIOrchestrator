'use strict';

// Context belongs to one API session. Billing totals may include many tool calls.
function chatContext(){
 const provider=$('agent').value, policy=state.detail?.context_plans?.[provider];
 if(!state.conversation || !['openai','anthropic'].includes(provider) || !policy)return null;
 const connector=state.data.connectors.find(c=>c.id===provider);
 const model=$('model').value.trim()||connector?.model||'';
 const base=model.replace(/-(?:\d{4}-\d{2}-\d{2}|\d{8}|latest)$/,'');
 const lookup=id=>Object.hasOwn(policy.models,id)?policy.models[id]:null;
 const next=lookup(model)||lookup(base)||policy.models[''];
 const matches=s=>s.connector===provider && s.model===model;
 const session=state.detail.sessions?.findLast(s=>matches(s)&&s.purpose==='execution');
 const mission=state.mission?.conversation_id===state.conversation?state.mission:null;
 const step=mission?.steps.findLast(s=>matches(s)&&active(s.status));
 let tokens=session?.context_tokens??(session?null:0), estimated=false, plan=next;
 // A non-reusable session has no stored API history. Keep the final measurement
 // from the latest turn without resurrecting a pinned or unrelated mission.
 if(!step && mission && !state.pinnedMission && connector?.api_options?.reuse_session===false){
  const last=mission.steps.findLast(s=>matches(s)&&s.status==='succeeded');
  const usage=last && mission.events.findLast(e=>e.step_id===last.id && e.kind==='context_usage');
  if(usage && !usage.data.estimated)tokens=usage.data.tokens;
 }
 if(step){
  // Only count streamed text after the latest measurement for this step.
  let chars=0;
  for(let i=mission.events.length-1;i>=0;i--){
   const event=mission.events[i];
   if(event.step_id!==step.id)continue;
   if(event.kind==='context_usage'){
    plan=event.data;
    tokens=plan.tokens;
    if(tokens!=null)tokens+=Math.ceil(chars/4);
    estimated=tokens!=null && (plan.estimated||chars>0);
    break;
   }
   if(event.kind==='context_compaction'){tokens=null;break;}
   if(event.kind==='delta'||event.kind==='thinking')chars+=(event.data.text||'').length;
  }
 }
 return {id:state.conversation,provider,model,choice:policy.choice,next,plan,tokens,estimated,session,connector};
}

function contextNumber(value){
 return value.toLocaleString(CYAI_FORMAT_LOCALE,{maximumFractionDigits:1});
}
function contextPercent(value,total){
 const percent=100*value/total;
 return (percent>0 && percent<.1?'< '+contextNumber(.1):contextNumber(percent))+' %';
}
function contextReadout({tokens,estimated,plan}){
 const count=tokens==null?'—':contextNumber(tokens);
 const percent=tokens!=null && plan.window?contextPercent(tokens,plan.window):'—';
 const amount=plan.window?count+' / '+contextNumber(plan.window)+' tokens':count+' tokens · '+ui('Capacité inconnue');
 const threshold=plan.threshold;
 const target=threshold && plan.window?contextPercent(threshold,plan.window):null;
 const limit=plan.mode==='off'?ui('Compactage désactivé'):threshold?
  ui('Seuil')+' '+(target||contextNumber(threshold)+' tokens'):ui('Résumé de reprise local');
 const status=tokens==null?ui('En attente d’une mesure'):estimated?ui('Estimation pendant la génération'):tokens===0?ui('Nouvelle session'):ui('Dernière mesure de l’API');
 return {amount:(estimated && !plan.window?'≈ ':'')+amount,limit,status,percent:(estimated && plan.window?'≈ ':'')+percent};
}

function renderContextGauge(){
 const button=$('context-gauge');
 if(!button)return;
 const info=chatContext();
 $('context-strip').hidden=!info;
 button.hidden=!info;
 if(!info)return;
 renderCompactNow(info);
 const {plan,tokens}=info, {amount,limit,status,percent}=contextReadout(info);
 const ratio=plan.window && tokens!=null?Math.min(100,tokens*100/plan.window):0;
 const mark=plan.window && plan.threshold?Math.min(100,plan.threshold*100/plan.window):null;
 const tone=ratio>=(mark??100)?'high':ratio>=(mark??100)*.85?'near':'normal';
 const label=[ui('Contexte'),percent,amount,status,limit,ui('Régler le compactage')].join(' · ');
 button.title=label;
 button.setAttribute('aria-label',label);
 button.dataset.tone=tone;
 htmlIfChanged('context-gauge',`<span class="context-label">${ui('Contexte')} <strong>${esc(percent)}</strong></span>
  <span class="context-count">${tokens==null?status:amount}</span>
  <svg class="context-track" aria-hidden="true" viewBox="0 0 100 10" preserveAspectRatio="none">
   <rect y="3" width="100" height="4"/><rect class="context-fill" y="3" width="${ratio}" height="4"/>
   ${mark==null?'':`<line x1="${mark}" y1="0" x2="${mark}" y2="10" vector-effect="non-scaling-stroke"/>`}
  </svg>
  <span class="context-limit">${esc(limit)} <svg width="15" height="15" viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.4"><path d="M1 5h3m4 0h7M1 11h7m4 0h3"/><circle cx="6" cy="5" r="2"/><circle cx="10" cy="11" r="2"/></svg></span>`);
 button.onclick=()=>openContextSettings(info);
}

const pendingCompactions=new Set();
function renderCompactNow({id,provider,model,session,connector}){
 const button=$('compact-now');
 const mission=state.mission?.conversation_id===id?state.mission:null;
 const running=m=>m.conversation_id===id && (active(m.status)||m.status==='paused');
 const pending=pendingCompactions.has(id)||Boolean(mission?.spec?.compact_session && running(mission));
 const busy=(mission && running(mission))||state.data.missions?.some(running);
 const unavailable=!session?.native_id||connector?.api_options?.reuse_session===false||connector?.enabled===false||state.detail.archived;
 button.disabled=Boolean(pending||busy||unavailable);
 button.setAttribute('aria-busy',String(pending));
 const text=pending?ui('Compactage en cours…'):ui('Compacter maintenant');
 $('compact-now-label').textContent=text;
 button.setAttribute('aria-label',text);
 button.title=pending?text:busy?ui('Disponible à la fin de la mission.'):unavailable?
  ui('Une session API réutilisable est nécessaire pour compacter.'):
  ui('Compacter maintenant sans changer le seuil. Cet appel API peut être facturé.');
 button.onclick=async()=>{
  if(button.disabled||pendingCompactions.has(id))return;
  pendingCompactions.add(id);
  renderContextGauge();
  try{
   const result=await action('compact_now',{id,connector:provider,model,session_id:session.id,last_seq:session.last_seq});
   if(state.conversation===id){
    state.pinnedMission=null;
    state.missionId=result.mission_id;
    await refresh(true);
   }
  }catch(error){fail(error);}
  finally{
   pendingCompactions.delete(id);
   if(state.conversation===id)renderContextGauge();
  }
 };
}

function contextMarker(event){
 const source=event.mode==='local'?ui('Résumé de reprise local'):agentName(event.connector);
 const label=event.trigger==='manual'?ui('Contexte compacté manuellement'):ui('Contexte compacté');
 return `<div class="context-marker"><div class="context-heading"><strong>${label}</strong>
  <span>${esc(source)} · ${esc(event.model)}</span><time>${date(event.created_at)}</time></div>
  ${compactionStats(event)}</div>`;
}

function compactionStats(event){
 const {before_tokens:before,after_tokens:after,freed_percent:freed,reduction_percent:reduction,cost_usd:cost,call_usd:call}=event;
 // Historical markers have no measurement. Never turn an absent price into zero.
 if(![event.window,before,after,freed,reduction,cost,call].some(Number.isFinite))return '';
 const tokens=n=>Number.isFinite(n)?contextNumber(n):'—';
 const percent=n=>{
  if(!Number.isFinite(n))return '—';
  return (n>0&&n<.01?'&lt; '+contextNumber(.01):n.toLocaleString(CYAI_FORMAT_LOCALE,{maximumFractionDigits:2}))+' %';
 };
 let price=ui('Coût indisponible');
 if(Number.isFinite(cost)){
  price=(event.mode==='local'?ui('Coût supplémentaire'):ui('Coût estimé'))+' <b>'+apiDollars(cost)+'</b>';
 }else if(Number.isFinite(call)){
  price=ui('Coût non isolé')+' · '+ui('Appel complet estimé')+' <b>'+apiDollars(call)+'</b>';
 }
 return `<div class="context-stats">
   <span>${ui('Avant')} <b>${tokens(before)}</b> → ${ui('Après')} <b>${tokens(after)}</b> tokens</span>
   ${Number.isFinite(reduction)?`<span>${ui('Réduction')} <b>${percent(reduction)}</b></span>`:''}
   <span title="${ui('Part libérée dans la capacité totale du modèle')}">${ui('Fenêtre libérée')} <b>${percent(freed)}</b></span>
   <span>${price}</span>
  </div>`;
}

function openContextSettings({id,provider,model,choice,next}){
 const mode=choice?.mode||'inherit', windowSize=next.window;
 const options=[['inherit',ui('Réglage du connecteur')],['percent',ui('Pourcentage du contexte')],['tokens',ui('Nombre de tokens')],['off',ui('Désactiver le compactage')]];
 const minimum=provider==='anthropic'?50000:1;
 const defaultTokens=choice?.tokens??next.threshold??(windowSize?Math.floor(windowSize*.75):'');
 openDialog(ui('Régler le compactage'),`<div class="fields context-settings">
  <strong>${esc(agentName(provider))} · ${esc(model)}</strong>
  <p>${ui('Ce réglage concerne cette API dans cette conversation. Il s’applique dès le prochain tour.')}</p>
  <label>${ui('Compactage automatique')}<select id="context-mode" name="mode">
   ${options.map(([value,label])=>`<option value="${value}" ${value===mode?'selected':''}>${label}</option>`).join('')}
  </select></label>
  <div id="context-percent-fields">
   <label>${ui('Seuil en pourcentage')}<input id="context-percent" type="number" min="1" max="95" step="1" required name="percent" value="${esc(choice?.percent??75)}"></label>
   <input type="range" id="context-range" min="1" max="95" step="1" aria-label="${ui('Seuil en pourcentage')}">
   <output id="context-preview" for="context-percent context-range"></output>
   <p>${ui('Le seuil suit la capacité du modèle et tient compte de la place nécessaire pour la réponse.')}</p>
  </div>
  <label id="context-token-fields">${ui('Seuil de compactage (tokens)')}<input id="context-tokens" name="tokens" type="number" min="${minimum}" ${windowSize?`max="${windowSize-1}"`:''} required step="1" value="${esc(defaultTokens)}"></label>
  <p>${ui('Le symbole ≈ signale une estimation. Les mesures de l’API la remplacent dès réception.')}</p>
 </div>`,async form=>{
  const mode=form.get('mode'), data={id,connector:provider,model,mode};
  if(mode==='tokens'||mode==='percent')data[mode]=Number(form.get(mode));
  await action('chat_compaction',data);
 });
 const select=$('context-mode'), percent=$('context-percent'), slider=$('context-range'), tokens=$('context-tokens');
 const sync=()=>{
  $('context-percent-fields').hidden=percent.disabled=slider.disabled=select.value!=='percent';
  $('context-token-fields').hidden=tokens.disabled=select.value!=='tokens';
  slider.value=percent.value;
  const requested=Math.floor(windowSize*Number(percent.value)/100);
  const target=Math.min(next.ceiling,Math.max(next.floor,requested));
  $('context-preview').textContent=!windowSize?ui('Capacité inconnue'):!percent.validity.valid?'':
   contextNumber(target)+' / '+contextNumber(windowSize)+' tokens';
 };
 slider.oninput=()=>{percent.value=slider.value;sync();};
 select.onchange=percent.oninput=sync;
 sync();
}
