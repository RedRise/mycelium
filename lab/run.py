import argparse
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[1]
IMAGE = 'mycelium-hermes-lab'
PYTHON = '/opt/hermes/.venv/bin/python'
REPLAY = '/opt/mycelium/lab/replay.py'


def run_replay(compose, request):
    return subprocess.run([*compose, 'run', '--rm', '--no-deps', '-T', 'hermes-lab'],
                          cwd=ROOT, input=json.dumps(request), text=True).returncode


def run_hindsight(compose, request):
    project = f'mycelium-memory-lab-{uuid4().hex[:12]}'
    stack = [*compose, '-p', project, '-f', 'compose.hindsight-lab.yaml', '--profile', 'memory', '--profile', 'lab']
    try:
        try:
            subprocess.run([*stack, 'up', '-d', '--wait', '--wait-timeout', '90', 'hindsight'],
                           cwd=ROOT, stdout=sys.stderr, check=True)
        except subprocess.CalledProcessError:
            subprocess.run([*stack, 'logs', '--tail', '30', 'hindsight'], cwd=ROOT, stdout=sys.stderr)
            raise
        return run_replay(stack, request)
    finally:
        subprocess.run([*stack, 'down', '--volumes', '--timeout', '15'],
                       cwd=ROOT, stdout=sys.stderr, check=True)


def main():
    parser = argparse.ArgumentParser(description='Rejouer un scénario fictif de Georges sans ouvrir WhatsApp ni ESPN.')
    parser.add_argument('--scenario', type=Path, default=ROOT / 'lab/third-base.json')
    parser.add_argument('--soul', type=Path, default=ROOT / 'hermes/SOUL.md')
    parser.add_argument('--model', default='gpt-6-luna')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--codex-volume', help='Volume autorisé contenant un accès Codex.')
    mode.add_argument('--hindsight', action='store_true', help='Tester le rappel sur une instance Hindsight jetable.')
    args = parser.parse_args()

    request = {'scenario': json.loads(args.scenario.read_text()), 'soul': args.soul.read_text(), 'model': args.model}
    compose = shlex.split(os.environ.get('MYCELIUM_COMPOSE', 'docker compose'))
    compose += ['-f', 'compose.yaml']
    if args.codex_volume:
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', args.codex_volume):
            parser.error('Nom de volume Docker invalide.')
        subprocess.run(['docker', 'volume', 'inspect', args.codex_volume], stdout=subprocess.DEVNULL, check=True)
        compose += ['-f', 'compose.lab.yaml']
    subprocess.run([*compose, 'build', 'hermes-lab'], cwd=ROOT, stdout=sys.stderr, check=True)
    if args.hindsight:
        return run_hindsight(compose, request)
    if args.codex_volume:
        auth = subprocess.check_output([
            'docker', 'run', '--rm', '--init', '--network', 'none', '--read-only', '--log-driver', 'none',
            '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges', '-e', 'HOME=/opt/data',
            '-e', 'HERMES_HOME=/opt/data', '-e', 'PYTHONPATH=/opt/mycelium/player',
            '--mount', f'type=volume,source={args.codex_volume},target=/opt/data,readonly',
            '--entrypoint', PYTHON, IMAGE, REPLAY, '--export-auth',
        ], cwd=ROOT)
        request['auth'] = json.loads(auth)
    return run_replay(compose, request)


if __name__ == '__main__':
    try:
        sys.exit(main())
    except subprocess.CalledProcessError as exc:
        sys.exit(f'Préparation du banc interrompue (code {exc.returncode}).')
