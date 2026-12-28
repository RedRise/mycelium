import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

from baseball import report, summarize
from memory import ChatScope, Hindsight


FIXTURE = Path(__file__).resolve().parents[1] / 'player' / 'espn-demo.json'


class BaseballTest(unittest.TestCase):
    def test_simulation_selects_eligible_bench_player(self):
        with tempfile.TemporaryDirectory() as home:
            output = report(Path(home))
        self.assertEqual(output['source'], 'simulation')
        self.assertEqual(output['opponents'], [2])
        self.assertEqual(output['proposal']['replacement'], 'Lou Bergame')

    def test_skips_unsafe_swaps(self):
        for case in ('locked', 'missing_lock', 'pending', 'offseason', 'not_eligible', 'injured'):
            with self.subTest(case=case):
                data = json.loads(FIXTURE.read_text())
                valid_bench = data['teams'][0]['roster']['entries'][2]
                pool = valid_bench['playerPoolEntry']
                if case == 'locked':
                    pool['lineupLocked'] = True
                elif case == 'missing_lock':
                    del pool['lineupLocked']
                elif case == 'pending':
                    valid_bench['pendingTransactionIds'] = ['pending']
                elif case == 'offseason':
                    data['scoringPeriodId'] = 0
                elif case == 'not_eligible':
                    pool['player']['eligibleSlots'] = [16]
                elif case == 'injured':
                    pool['player']['injured'] = True
                self.assertIsNone(summarize(data, 1, 'simulation')['proposal'])

    def test_reads_matching_live_snapshot_and_never_falls_back_to_fixture(self):
        calls = []
        data = json.loads(FIXTURE.read_text())
        redirect = False

        class EspnHandler(BaseHTTPRequestHandler):
            def do_GET(self):
                calls.append((self.path, self.headers.get('Cookie')))
                if redirect and self.path != '/redirected':
                    self.send_response(302)
                    self.send_header('Location', '/redirected')
                    self.end_headers()
                    return
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(data).encode())

            def log_message(self, *_):
                pass

        server = ThreadingHTTPServer(('127.0.0.1', 0), EspnHandler)
        worker = threading.Thread(target=server.serve_forever)
        worker.start()
        try:
            with tempfile.TemporaryDirectory() as home, patch('baseball.ESPN', f'http://127.0.0.1:{server.server_port}'):
                config = Path(home) / 'espn.json'
                config.write_text(json.dumps({'season': 2026, 'league_id': 251, 'team_id': 1,
                                              'espn_s2': 'fake', 'SWID': '{synthetic}'}))
                self.assertEqual(report(Path(home))['source'], 'ESPN')
                url = urlsplit(calls[0][0])
                self.assertEqual(url.path, '/seasons/2026/segments/0/leagues/251')
                self.assertEqual(set(parse_qs(url.query)['view']), {'mSettings', 'mRoster', 'mMatchup'})
                self.assertEqual(calls[0][1], 'espn_s2=fake; SWID={synthetic}')
                data['id'] = 252
                with self.assertRaises(ValueError):
                    report(Path(home))
                redirect = True
                with self.assertRaises(HTTPError) as error:
                    report(Path(home))
                self.assertEqual(error.exception.code, 302)
                self.assertFalse(any(path == '/redirected' for path, _ in calls))
        finally:
            server.shutdown()
            worker.join()
            server.server_close()


class MemoryTest(unittest.TestCase):
    def test_group_and_two_private_conversations_are_isolated_and_import_is_repeatable(self):
        banks = {}

        class HindsightHandler(BaseHTTPRequestHandler):
            def do_POST(self):
                prefix, version, tenant, banks_path, bank, memories, *recall = self.path.split('/')
                if (prefix, version, tenant, banks_path, memories) != ('', 'v1', 'default', 'banks', 'memories'):
                    self.send_error(404)
                    return
                payload = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                if recall == ['recall'] and bank not in banks:
                    self.send_error(404)
                    return
                if recall == ['recall']:
                    response = {'results': [{'text': text} for text in banks[bank].values()]}
                else:
                    for item in payload['items']:
                        banks.setdefault(bank, {})[item['document_id']] = item['content']
                    response = {'success': True}
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(response).encode())

            def log_message(self, *_):
                pass

        server = ThreadingHTTPServer(('127.0.0.1', 0), HindsightHandler)
        worker = threading.Thread(target=server.serve_forever)
        worker.start()
        try:
            hindsight = Hindsight(f'http://127.0.0.1:{server.server_port}')
            group = ChatScope('group', '123@g.us')
            alice = ChatScope('dm', '123@s.whatsapp.net')
            bob = ChatScope('dm', '123@lid')
            hindsight.retain(group, 'note', 'Le groupe utilise la règle du phare.')
            hindsight.retain(alice, 'note', 'Alice préfère les joueurs rapides.')
            hindsight.retain(alice, 'note', 'Alice préfère les lanceurs.')
            self.assertEqual(hindsight.recall(group, 'Quelle préférence ?'), ['Le groupe utilise la règle du phare.'])
            self.assertEqual(hindsight.recall(ChatScope('dm', '123'), 'Quelle préférence ?'), ['Alice préfère les lanceurs.'])
            self.assertEqual(hindsight.recall(bob, 'Quelle préférence ?'), [])
            with self.assertRaises(ValueError):
                ChatScope('dm', '123@g.us')
        finally:
            server.shutdown()
            worker.join()
            server.server_close()
