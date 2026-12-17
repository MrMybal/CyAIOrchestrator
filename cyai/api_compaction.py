"""Per-model context policy for Responses and Messages, independent of CLI settings."""
from dataclasses import dataclass
import json
import re


# Model cards are the fallback when the models endpoint omits context limits.
# https://developers.openai.com/api/docs/models
# https://platform.claude.com/docs/en/models/overview
# https://platform.claude.com/docs/en/build-with-claude/compaction-threshold
# Keep exact IDs: gpt-5.4 and gpt-5.4-mini have different windows.
_WINDOWS = {
    'openai': {
        **dict.fromkeys(('gpt-6.3-astra','gpt-6.2-astra','gpt-6.2-sol','gpt-6.1-terra','gpt-6-luna',
                         'gpt-5.5','gpt-5.5-pro','gpt-5.4','gpt-5.4-pro'), 1_050_000),
        **dict.fromkeys(('gpt-5.4-mini','gpt-5.4-nano','gpt-5.3-codex','gpt-5.2-codex',
                         'gpt-5.2','gpt-5.2-pro','gpt-5.1','gpt-5','gpt-5-mini','gpt-5-nano'), 400_000),
        **dict.fromkeys(('gpt-4.1','gpt-4.1-mini','gpt-4.1-nano'), 1_047_576),
        **dict.fromkeys(('gpt-4o','gpt-4o-mini'), 128_000),
    },
    'anthropic': {
        **dict.fromkeys(('claude-fable-5-2','claude-fable-5-1','claude-fable-5',
                         'claude-mythos-5-2','claude-mythos-5-1','claude-mythos-5',
                         'claude-opus-5-5','claude-opus-5','claude-opus-4-8','claude-opus-4-7',
                         'claude-opus-4-6','claude-sonnet-5-5','claude-sonnet-5','claude-sonnet-4-6',
                         'claude-haiku-5-5'), 1_000_000),
        **dict.fromkeys(('claude-opus-4-5','claude-opus-4-1','claude-opus-4',
                         'claude-sonnet-4-5','claude-sonnet-4','claude-haiku-4-5'), 200_000),
    }
}
# Prefer a local continuity summary for older models unless capability is advertised.
_LOCAL = {'gpt-5.1','gpt-5','gpt-5-mini','gpt-5-nano','gpt-4.1','gpt-4.1-mini','gpt-4.1-nano',
          'gpt-4o','gpt-4o-mini','claude-opus-4-5','claude-opus-4-1','claude-opus-4',
          'claude-sonnet-4-5','claude-sonnet-4','claude-haiku-4-5'}


def _positive(value):
    return type(value) is int and value > 0


def session_state(session):
    try:
        state = json.loads(session.get('api_state') or '{}')
        return state if isinstance(state,dict) else None
    except (ValueError,TypeError):
        return None


def report(provider, mode, window, before, after, *, cost_usd=None, call_usd=None, manual=False):
    """Snapshot the model limits and costs at the time of this compaction."""
    before = before if type(before) is int and before >= 0 else None
    after = after if type(after) is int and after >= 0 else None
    freed = max(0,before-after) if before is not None and after is not None else None
    return dict(provider=provider,status='completed',mode=mode,trigger='manual' if manual else None,
                tokens=after,before_tokens=before,after_tokens=after,window=window,
                freed_percent=100*freed/window if window and freed is not None else None,
                reduction_percent=100*freed/before if before and freed is not None else None,
                cost_usd=cost_usd,call_usd=call_usd)


def _metadata(row):
    # Never confuse max_tokens (output) with the input/context capacity.
    result = {}
    for key in ('context_window','contextWindow','context_length','max_input_tokens'):
        if _positive(row.get(key)):
            result['context_window'] = row[key]
            break
    capabilities = row.get('capabilities')
    demand = capabilities.get('compaction') if isinstance(capabilities,dict) else None
    if isinstance(demand,dict) and isinstance(demand.get('supported'),bool):
        result['supports_on_demand'] = demand['supported']
    management = capabilities.get('context_management') if isinstance(capabilities,dict) else None
    compact = management.get('compact_20260112') if isinstance(management,dict) else None
    support = row.get('supports_compaction')
    if isinstance(compact,dict) and isinstance(compact.get('supported'),bool):
        support = compact['supported']
    elif isinstance(management,dict) and management.get('supported') is False:
        support = False
    if isinstance(support,bool):
        result['supports_compaction'] = support
    return result


def remember_catalog(connector, rows):
    # Replace atomically. Retain only public capability fields, never provider objects.
    models = {row['id']:_metadata(row) for row in rows
              if isinstance(row,dict) and isinstance(row.get('id'),str)}
    connector.api_models = models
    return models


def catalog(connector, rows):
    models = remember_catalog(connector,rows)
    result = []
    for row in rows:
        model = row['id']
        name = row.get('display_name') if connector.id == 'anthropic' else model
        result.append(dict(id=model,name=name,**models[model]))
    return result


@dataclass(frozen=True)
class Plan:
    mode: str
    window: int | None
    threshold: int | None

    @property
    def native(self):
        return self.mode in ('auto','manual')

    def resume_from_summary(self, conversation, session, char_limit):
        # A partial or missing continuity note must never discard the active history.
        if not conversation.get('summary') or conversation['summary_seq'] < session['last_seq']:
            return False
        raw = session.get('api_state') or '{}'
        state = session_state(session)
        if state is None:
            return False
        if self.threshold:
            used = state.get('context_tokens')
            if _positive(used):
                return used >= self.threshold
        # Measure the active session, not the entire lifetime of the conversation.
        return len(raw) >= int(char_limit)*.7


def resolve(connector, model, preference=None):
    """Use the step's actual model. Never persist an inferred threshold as a user override."""
    cfg = connector.config
    base = re.sub(r'-(?:\d{4}-\d{2}-\d{2}|\d{8}|latest)$','',model or '')
    catalog = getattr(connector,'api_models',{})
    meta = catalog.get(model,catalog.get(base,{}))
    window = meta.get('context_window') or _WINDOWS[connector.id].get(base)
    choice = preference or {}
    if choice.get('mode',cfg.get('compaction_mode','auto')) == 'off':
        return Plan('off',window,None)
    override = choice.get('tokens') if choice else cfg.get('compaction_threshold')
    # A conversation can switch to a smaller model between two turns.
    if choice and override and window and override >= window:
        override = None
    supported = meta.get('supports_compaction',base not in _LOCAL)
    if override and supported:
        return Plan('manual',window,int(override))
    if not window:
        return Plan('local',None,None)
    # Leave the requested output plus 5% for tool overhead in percentage mode.
    maximum = window - int(cfg.get('max_output_tokens') or 4096) - (window+19)//20
    minimum = 50_000 if connector.id == 'anthropic' else 1
    requested = window * choice.get('percent',75) // 100
    target = min(maximum,max(minimum,requested))
    if target < minimum or not supported:
        return Plan('local',window,max(1,min(override or requested,maximum)))
    return Plan('auto',window,target)


def preference_for(connector, model, data):
    """Validate a chat setting independently of API keys and connector configuration."""
    mode = data.get('mode')
    if mode == 'inherit':
        return None
    if mode == 'off':
        return {'mode':'off'}
    value = data.get(mode) if mode in ('percent','tokens') else None
    if not _positive(value):
        raise ValueError('Le seuil doit être un entier positif.')
    if mode == 'percent' and value > 95:
        raise ValueError('Le seuil doit être compris entre 1 et 95 %.')
    if mode == 'tokens':
        if connector.id == 'anthropic' and value < 50000:
            raise ValueError('Claude impose un seuil de compactage d’au moins 50 000 tokens.')
        window = resolve(connector,model).window
        if window and value >= window:
            raise ValueError('Le seuil doit être inférieur à la capacité du modèle.')
    return {'mode':mode,mode:value}


def chat_plans(connectors, settings, sessions):
    """Only public limits go to the composer. The same resolver drives execution."""
    result = {}
    for provider in _WINDOWS:
        connector = connectors.get(provider)
        if not connector or getattr(connector,'api_direct',False) is not True:
            continue
        choice = settings.get('api_compaction',{}).get(provider)
        models = set(_WINDOWS[provider]) | set(getattr(connector,'api_models',{}))
        models.update(s['model'] for s in sessions if s['connector']==provider)
        models.update(('',connector.config.get('model') or ''))

        def display(model):
            plan = resolve(connector,model,choice)
            if not choice and plan.mode == 'local' and not settings.get('auto_compact',True):
                plan = Plan('off',plan.window,None)
            # The slider previews the same bounds even when the current setting
            # is off or a fixed threshold. Model limits stay on the server.
            if not plan.window:
                return vars(plan)
            return dict(vars(plan),
                        floor=resolve(connector,model,{'mode':'percent','percent':1}).threshold,
                        ceiling=resolve(connector,model,{'mode':'percent','percent':95}).threshold)

        result[provider] = {
            'choice':choice,
            'models':{model:display(model) for model in sorted(models)}
        }
    return result
