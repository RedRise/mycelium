import json
import os
import shutil
import subprocess
import sys
from datetime import datetime
from hashlib import sha256
from pathlib import Path

from baseball import report
from memory import ChatScope, Hindsight, recalled_context


HOME = Path('/opt/data')
BUNDLE = Path('/opt/mycelium')
HERMES = '/opt/hermes/.venv/bin/hermes'
PROVIDER = 'openai-codex'
CODEX_URL = 'https://chatgpt.com/backend-api/codex'
ALLOWED_TOOLS = {'fantasy_league', 'tool_search', 'tool_describe'}


def export_auth():
    from hermes_cli.auth import AUTH_STORE_VERSION, _codex_access_token_is_expiring
    from hermes_cli.auth_codex import resolve_codex_catalog_credentials

    token, route = resolve_codex_catalog_credentials()
    if not token or route.rstrip('/') != CODEX_URL or _codex_access_token_is_expiring(token, 120):
        sys.exit('Le banc a besoin d’un jeton d’accès Codex encore valide pour ChatGPT.')
    return {
        'version': AUTH_STORE_VERSION, 'active_provider': PROVIDER, 'providers': {},
        'credential_pool': {PROVIDER: [{
            'id': 'lab', 'label': 'lab', 'auth_type': 'oauth', 'source': 'manual:device_code',
            'priority': 0, 'base_url': CODEX_URL, 'access_token': token,
        }]},
    }


def banks_for(scenario):
    banks = {}
    for row in scenario['memories']:
        scope = ChatScope(**row['scope'])
        _, notes = banks.setdefault(scope.bank_id, (scope, []))
        notes.append(row['text'])
    return banks


def verify_hindsight(store, banks):
    for scope, notes in banks.values():
        expected = set(notes)
        for index, note in enumerate(notes):
            document = f'lab-{index}'
            store.retain(scope, document, note)
            store.retain(scope, document, note)
        for note in notes:
            facts = store.recall(scope, note)
            if facts.count(note) != 1 or set(facts) - expected:
                raise ValueError('Hindsight n’a pas retrouvé la note une seule fois dans la bonne banque.')


def prepare(scenario, store):
    clock = datetime.fromisoformat(scenario['at'])
    if clock.utcoffset() is None or not scenario['turns']:
        raise ValueError('Le scénario doit fixer un fuseau horaire et au moins un message.')
    scope = ChatScope(**scenario['scope'])
    banks = banks_for(scenario)
    notes = banks.get(scope.bank_id, (scope, []))[1]
    memories = notes
    if store:
        verify_hindsight(store, banks)
        memories = store.recall(scope, scenario['turns'][0]['message'])
        if set(memories) - set(notes):
            raise ValueError('Hindsight a rappelé une note qui ne vient pas de cette conversation.')
    context = f'Horloge fictive du scénario : {clock.isoformat()}.\n{recalled_context(memories)}'
    return scope.kind, memories, context


def replay_turn(turn, model, context, previous_session):
    args = [HERMES, 'chat', '--oneshot', '--format', 'stream-json', '-t', 'mycelium',
            '--provider', PROVIDER, '--model', model, '--reasoning', 'low', '-q', turn['message']]
    if previous_session:
        args.extend(('--resume', previous_session))
    execution = subprocess.run(args, cwd=HOME, env={**os.environ, 'HERMES_EPHEMERAL_SYSTEM_PROMPT': context},
                               capture_output=True, text=True, timeout=100)
    results = []
    tools = []
    used_simulation = False
    for line in execution.stdout.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event['type'] == 'result':
            results.append(event)
        elif event['type'] == 'tool_result':
            tools.append(event['name'])
            if event['name'] == 'fantasy_league' and not event['is_error']:
                used_simulation |= 'simulation' in event['output']
    if execution.returncode or len(results) != 1 or results[0]['exit_code'] or not results[0]['text']:
        raise ValueError('Hermes n’a pas produit une réponse finale valide pour ce tour.')
    result = results[0]
    answer = result['text']
    missing = [term for term in turn['required_terms'] if term.casefold() not in answer.casefold()]
    failures = []
    if not used_simulation or set(tools) - ALLOWED_TOOLS:
        failures.append('Le scénario doit utiliser fantasy_league sur la simulation, sans autre outil métier.')
    if missing:
        failures.append('Éléments absents : ' + ', '.join(missing))
    if any(tool in answer for tool in ALLOWED_TOOLS) or '⚙' in answer:
        failures.append('Trace d’exécution visible dans la réponse finale.')
    return result['session_id'], {'message': turn['message'], 'outils_internes': tools,
                                  'reponse': answer, 'ecarts': failures}


def main():
    if sys.argv[1:] == ['--export-auth']:
        print(json.dumps(export_auth()))
        return 0

    os.umask(0o077)
    request = json.load(sys.stdin)
    scenario, soul = request['scenario'], request['soul']
    if any(HOME.iterdir()):
        sys.exit('Le banc exige un volume de travail vide.')
    hindsight_url = os.getenv('MYCELIUM_LAB_HINDSIGHT_URL')
    store = Hindsight(hindsight_url) if hindsight_url else None
    scope, memories, context = prepare(scenario, store)
    (HOME / 'SOUL.md').write_text(soul)
    shutil.copyfile(BUNDLE / 'hermes/config.yaml', HOME / 'config.yaml')
    (HOME / 'plugins').mkdir()
    (HOME / 'plugins/mycelium').symlink_to(BUNDLE / 'player', target_is_directory=True)

    fixture = report(HOME)
    result = {
        'scenario': scenario['id'], 'heure_simulee': scenario['at'], 'canal': scope,
        'empreinte_soul': sha256(soul.encode()).hexdigest(),
        'memoire_fournie': memories, 'contexte_fourni': context,
        'fixture': {'source': fixture['source'], 'proposition': fixture['proposal']},
        'mode': 'hindsight' if store else 'controle_hors_ligne', 'tours': [],
    }
    if 'auth' in request:
        result['mode'] = 'codex'
        with (HOME / 'auth.json').open('x') as file:
            json.dump(request['auth'], file)
        result['modele'] = request['model']
        previous_session = None
        for turn in scenario['turns']:
            previous_session, record = replay_turn(turn, request['model'], context, previous_session)
            result['tours'].append(record)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return int(any(turn['ecarts'] for turn in result['tours']))


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (ValueError, KeyError, TypeError, OSError, subprocess.TimeoutExpired) as exc:
        sys.exit(str(exc) if isinstance(exc, ValueError) else f'Échec du banc : {type(exc).__name__}.')
