"""Direct API token estimates, independent of subscription quotas or credit balances.

Prices are standard USD per million tokens (input, output, cached input), 2026-12-17.
https://developers.openai.com/api/docs/pricing
https://platform.claude.com/docs/en/about-claude/pricing
"""
from decimal import Decimal, ROUND_CEILING
import re

from .sdk_ai import request_json
from .store import now, uid

PRICES = {
    'openai': {
        'gpt-6.3-astra': (8, 40, .40), 'gpt-6.2-astra': (8, 40, .40),
        'gpt-6.2-sol': (2, 10, .10), 'gpt-6.1-terra': (1, 5, .05), 'gpt-6-luna': (.10, .50, .01),
        'gpt-5.5': (5, 30, .50), 'gpt-5.4': (2.5, 15, .25),
        'gpt-5.4-mini': (.75, 4.5, .075), 'gpt-5.4-nano': (.20, 1.25, .02),
        'gpt-5.2': (1.75, 14, .175), 'gpt-5': (1.25, 10, .125), 'gpt-5-mini': (.25, 2, .025),
    },
    'anthropic': {
        'claude-fable-5-2': (8, 40, .20), 'claude-mythos-5-1': (10, 50, .25),
        'claude-opus-5-5': (4, 20, .20), 'claude-sonnet-5-5': (2, 10, .10),
        'claude-haiku-5-5': (.10, .50, .01), 'claude-opus-5': (5, 25, .50),
        'claude-sonnet-5': (2, 10, .20), 'claude-fable-5-1': (10, 50, .25),
        'claude-mythos-5-2': (8, 40, .20), 'claude-fable-5': (10, 50, 1),
        'claude-opus-4-8': (5, 25, .50), 'claude-opus-4-7': (5, 25, .50),
        'claude-opus-4-6': (5, 25, .50), 'claude-opus-4-5': (5, 25, .50),
        'claude-sonnet-4-6': (3, 15, .30), 'claude-sonnet-4-5': (3, 15, .30),
        'claude-haiku-4-5': (1, 5, .10),
    }
}
LIMITS = ('agent_limit_usd', 'monthly_limit_usd')
UNIT = 1_000_000_000  # integer nanodollars in SQLite


def amount(value, *, positive=False):
    if (type(value) not in (int, float) or not 0 <= value <= 1000000 or
            ((value or positive) and value < .000001)):
        raise ValueError('Montant USD invalide.')
    return value


def options(values):
    result = {key: amount(values.get(key, 0)) for key in LIMITS}
    prices = values.get('model_prices', {})
    if not isinstance(prices, dict) or len(prices) > 500:
        raise ValueError('Catalogue de tarifs invalide.')
    for model, rates in prices.items():
        if not isinstance(model, str) or not model.strip() or len(model) > 240 or not isinstance(rates, list) or len(rates) != 3:
            raise ValueError('Chaque modèle exige trois tarifs (entrée, sortie, cache).')
        for rate in rates:
            amount(rate, positive=True)
        if rates[2] > rates[0]:
            raise ValueError('Le tarif du cache dépasse le tarif d’entrée.')
    return {**result, 'model_prices': prices}


def prices(connector, model, tokens):
    base = re.sub(r'-(?:20\d\d-\d\d-\d\d|20\d{6})$', '', model)
    override = connector.config.get('model_prices', {}).get(model)
    values = override or PRICES[connector.id].get(base)
    if not values:
        return None
    inp, out, cached = (Decimal(str(v)) for v in values)
    if not override:
        if tokens > 272000 and base in ('gpt-5.4','gpt-5.5','gpt-6.2-astra','gpt-6.3-astra',
                                        'gpt-6.2-sol','gpt-6.1-terra','gpt-6-luna'):
            inp, cached, out = inp*2, cached*2, out*Decimal('1.5')
        if tokens > 100000 and base == 'claude-haiku-5-5':
            inp, out, cached = Decimal('.50'), Decimal('2.50'), Decimal('.05')
    return inp, out, cached


def charge(connector, model, raw):
    """Use per-response deltas, never the running totals sent to the UI."""
    if raw.get('iterations'):
        costs = [charge(connector, model, item) for item in raw['iterations']]
        return None if None in costs else sum(costs)
    if raw.get('input_tokens') is None or raw.get('output_tokens') is None:
        return None
    inputs, outputs = raw['input_tokens'], raw['output_tokens']
    if connector.id == 'openai':
        reads = min(inputs, (raw.get('input_tokens_details') or {}).get('cached_tokens', 0) or 0)
        inputs -= reads
        writes = long_writes = 0
    else:
        reads = raw.get('cache_read_input_tokens') or 0
        writes = raw.get('cache_creation_input_tokens') or 0
        long_writes = (raw.get('cache_creation') or {}).get('ephemeral_1h_input_tokens') or 0
    rates = prices(connector, model, inputs+reads+writes)
    if rates is None:
        return None
    inp, out, cached = rates
    total = inp*(inputs + (writes-long_writes)*Decimal('1.25') + long_writes*2) + out*outputs + cached*reads
    return int((total*1000).to_integral_value(rounding=ROUND_CEILING))


def count(connector, body, headers, control=None):
    if connector.id == 'openai':
        url = 'https://api.openai.com/v1/responses/input_tokens'
        keys = ('model', 'instructions', 'input', 'tools')
    else:
        url = 'https://api.anthropic.com/v1/messages/count_tokens'
        keys = ('model', 'system', 'messages', 'tools')
    try:
        n = request_json(url, {k: body[k] for k in keys}, headers=headers, control=control)['input_tokens']
        if type(n) is int and n > 0:
            return n
    except (OSError, KeyError, TypeError, ValueError):
        pass
    raise RuntimeError('Comptage des tokens indisponible. Requête bloquée pour respecter le budget.')


def monthly(store, provider):
    rows = store.rows(
        """SELECT agent,label,SUM(amount) AS total,SUM(state<>'final') AS uncertain, COUNT(*) AS requests
           FROM api_costs WHERE provider=? AND created_at>=? GROUP BY agent,label ORDER BY total DESC""",
        (provider, now()[:7]))
    return dict(usd=sum(row['total'] for row in rows)/UNIT, uncertain=sum(row['uncertain'] for row in rows),
                agents=[dict(name=row['label'], usd=row['total']/UNIT, requests=row['requests'],
                             uncertain=row['uncertain']) for row in rows])


def summary(store, mission):
    rows = store.rows('SELECT agent, label, provider, model, step_id, SUM(amount) AS total, '
                      "SUM(state<>'final') AS uncertain, COUNT(*) AS requests FROM api_costs "
                      'WHERE mission_id=? GROUP BY agent,label,provider,model,step_id ORDER BY MIN(created_at)', (mission,))
    agents, steps = {}, {}
    total = uncertain = 0
    for row in rows:
        key = row['agent']
        group = agents.setdefault(key, dict(name=row['label'], usd=0, requests=0, uncertain=0))
        group['requests'] += row['requests']
        group['uncertain'] += row['uncertain']
        group['usd'] += row['total']/UNIT
        step = row['step_id']
        steps[step] = steps.get(step, 0) + row['total']/UNIT
        total += row['total']
        uncertain += row['uncertain']
    return dict(usd=total/UNIT, uncertain=uncertain, agents=list(agents.values()), steps=steps)


class Budget:
    """Reserve before sending. Keep uncertain reservations on stream loss or process exit."""
    def __init__(self, connector, model, control):
        self.connector, self.model, self.control = connector, model, control
        self.store = getattr(control, 'cost_store', None)
        self.mission_limit = getattr(control, 'mission_limit_usd', 0)
        self.agent_limit = connector.config.get('agent_limit_usd', 0)
        self.month_limit = connector.config.get('monthly_limit_usd', 0)
        self.limited = bool(self.mission_limit or self.agent_limit or self.month_limit)
        self.current = None
        self.total = 0

    def begin(self, body, headers):
        provider = self.connector.id
        reserve = 0
        tokens = None
        if self.limited:
            if self.store is None or prices(self.connector, self.model, 0) is None:
                raise RuntimeError('Budget actif. Configurez les tarifs de ce modèle avant de continuer.')
            tokens = count(self.connector, body, headers, self.control)
            self.control.check()
            # Cache misses, tool serialization and count estimation. Include a safety allowance.
            upper = tokens + max(128, (tokens+9)//10)
            max_out = body.get('max_output_tokens') or body.get('max_tokens')
            if not max_out:
                raise RuntimeError('Budget actif. Indiquez une limite de sortie.')
            reserve = charge(self.connector, self.model, dict(input_tokens=upper, output_tokens=max_out))
            # Reserve for a second pass only when this request can reach its
            # compaction trigger. The wire payload includes computed defaults.
            management = body.get('context_management')
            if management:
                threshold = (management[0]['compact_threshold'] if provider == 'openai'
                             else management['edits'][0]['trigger']['value'])
                if upper + max_out >= threshold:
                    reserve *= 2
        if self.store is None:
            return
        c = self.control
        key = uid()
        stamp = now()
        with self.store.transaction() as db:
            for limit, scope, clause, args in (
                (self.mission_limit, 'mission', 'mission_id=?', (c.mission_id,)),
                (self.agent_limit, 'agent', 'mission_id=? AND agent=?', (c.mission_id, c.cost_agent)),
                (self.month_limit, 'mois UTC', 'provider=? AND created_at>=?', (provider, stamp[:7])),
            ):
                if limit:
                    spent = db.execute('SELECT COALESCE(SUM(amount),0) FROM api_costs WHERE '+clause, args).fetchone()[0]
                    if spent+reserve > round(limit*UNIT):
                        raise RuntimeError(f'Plafond API ({scope}) de {limit:g} USD. '
                                           f'Déjà compté {spent/UNIT:.6f} USD, demande estimée {reserve/UNIT:.6f} USD. '
                                           'Réduisez les tokens de sortie ou ajustez le plafond.')
            db.execute('INSERT INTO api_costs VALUES(?,?,?,?,?,?,?,?,?,?)',
                       (key,c.mission_id,c.step_id,c.cost_agent,c.cost_label,provider,self.model,reserve,'reserved',stamp))
        self.current = key
        return tokens

    def rejected(self):
        if self.current:
            self.store.execute('DELETE FROM api_costs WHERE id=?', (self.current,))
            self.current = None

    def settle(self, raw):
        cost = charge(self.connector, self.model, raw)
        if cost is None:
            if self.current and not self.limited:
                self.store.execute("UPDATE api_costs SET state='unpriced' WHERE id=?", (self.current,))
                self.current = None
            if self.limited:
                raise RuntimeError('Usage API incomplet. Réservation conservée et poursuite bloquée.')
            return {}
        self.total += cost
        if self.current:
            self.store.execute("UPDATE api_costs SET amount=?,state='final' WHERE id=?", (cost,self.current))
            self.current = None
        return {'cost_usd': self.total/UNIT, 'request_usd': cost/UNIT}
