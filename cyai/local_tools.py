"""ProviderRegistry chat for local engines and OpenRouter, with the CyAI MCP gateway."""
from referencing import Registry
from jsonschema import Draft202012Validator
from . import sdk_ai
from .app_mcp import TOOLS


def normalized_usage(data):
    return {**data, 'input_tokens':data.get('input_tokens',data.get('prompt_tokens',data.get('prompt_eval_count'))),
            'output_tokens':data.get('output_tokens',data.get('completion_tokens',data.get('eval_count')))}


def run(provider, base_url, prompt, control, model, key=''):
    control.check()
    content = [{'type':'text','text':prompt}]
    content.extend(dict(type='image',mimeType=im['mime'],data=im['data']) for im in getattr(control,'images',[]))
    definitions = []
    if not getattr(control,'benchmark',False) and hasattr(control,'plugin_call'):
        definitions = control.sdk_tools() if hasattr(control,'sdk_tools') else TOOLS
    names = {t['name'] for t in definitions}
    settings = dict(timeout_ms=120000,deferred_tools=False)
    if base_url:
        settings['base_url'] = base_url

    def event(kind,data):
        control.check()
        if kind in ('TextDelta','ThinkingDelta'):
            control.emit('delta' if kind == 'TextDelta' else 'thinking',data)
        elif kind == 'UsageUpdated':
            usage = data.get('usage', data)
            if usage:
                control.emit('usage',normalized_usage(usage))
        elif kind == 'ToolStarted' and getattr(control,'benchmark',False):
            raise ValueError('Le candidat a demandé un outil dans un exercice sans outils.')
        elif kind == 'validate':
            return Draft202012Validator(data['schema'],registry=Registry()).is_valid(data['args'])
        elif kind == 'invoke':
            if data['name'] not in names:
                raise ValueError('Outil inconnu.')
            control.emit('tool',{'tool':data['name'],'arguments':data['input']})
            return control.plugin_call(data['name'],data['input'])

    request = dict(op='send',provider=provider,settings=settings,key=key,model=model or 'local',
                   messages=[dict(role='user',content=content if len(content)>1 else prompt)],tools=definitions)
    result = sdk_ai.exchange(request,control,event)
    if result['reason'] == 'length':
        raise RuntimeError('Limite de sortie atteinte. Réponse partielle dans les événements.')
    return result['text']
