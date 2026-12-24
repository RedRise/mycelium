import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener


SLOTS = ('C', '1B', '2B', '3B', 'SS', 'OF', '2B/SS', '1B/3B', 'LF', 'CF',
         'RF', 'DH', 'UTIL', 'P', 'SP', 'RP')
BENCH = 16
ESPN = 'https://lm-api-reads.fantasy.espn.com/apis/v3/games/flb'


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


@dataclass(frozen=True)
class Player:
    id: int
    name: str
    slot: int
    eligible: frozenset[int]
    injured: bool
    available: bool
    movable: bool

    @classmethod
    def from_espn(cls, entry):
        pool = entry['playerPoolEntry']
        player = pool['player']
        return cls(
            entry['playerId'], player['fullName'], entry['lineupSlotId'],
            frozenset(player['eligibleSlots']), player.get('injured') is True,
            player.get('active') is True and player.get('injured') is False
            and player.get('injuryStatus') == 'ACTIVE',
            pool.get('lineupLocked') is False and entry.get('pendingTransactionIds') == [],
        )


def propose(roster: list[Player], active_slots: frozenset[int]) -> dict | None:
    bench = sorted((p for p in roster if p.slot == BENCH and p.available and p.movable),
                   key=lambda p: p.id)
    for starter in sorted(roster, key=lambda p: (p.slot, p.id)):
        if starter.slot not in active_slots or not starter.injured or not starter.movable:
            continue
        if BENCH not in starter.eligible:
            continue
        for replacement in bench:
            if starter.slot in replacement.eligible:
                return {
                    'action': 'swap_starter_and_bench',
                    'slot': SLOTS[starter.slot],
                    'starter': starter.name,
                    'replacement': replacement.name,
                    'reason': 'Titulaire blessé, remplaçant actif et admissible au poste. Vérifier la feuille de match.',
                }
    return None


def summarize(data: dict, team_id: int, source: str) -> dict:
    settings = data['settings']
    status = data['status']
    period = data['scoringPeriodId']
    team = next((t for t in data['teams'] if t['id'] == team_id), None)
    if team is None:
        raise ValueError('Équipe absente de la réponse ESPN.')
    roster = [Player.from_espn(entry) for entry in team['roster']['entries']]
    slot_counts = settings['rosterSettings']['lineupSlotCounts']
    active_slots = frozenset(slot for slot in range(len(SLOTS)) if slot_counts.get(str(slot), 0) > 0)
    in_season = status['isActive'] is True and 0 < period <= status['finalScoringPeriod']
    matchup_period = status['currentMatchupPeriod']
    opponents = []
    for game in data.get('schedule', []):
        if game['matchupPeriodId'] == matchup_period:
            home = (game.get('home') or {}).get('teamId')
            away = (game.get('away') or {}).get('teamId')
            opponent = away if home == team_id else home if away == team_id else None
            if opponent is not None:
                opponents.append(opponent)
    return {
        'source': source, 'read_only': True, 'league': settings['name'], 'season': data['seasonId'],
        'team': team.get('name') or f"{team.get('location', '')} {team.get('nickname', '')}".strip() or f'Équipe {team_id}',
        'scoring': settings['scoringSettings']['scoringType'], 'in_season': in_season,
        'scoring_period': period, 'matchup_period': matchup_period, 'opponents': opponents,
        'roster_size': len(roster), 'proposal': propose(roster, active_slots) if in_season else None,
    }


def report(home: Path) -> dict:
    config = home / 'espn.json'
    if not config.exists():
        data = json.loads(Path(__file__).with_name('espn-demo.json').read_text())
        return summarize(data, team_id=1, source='simulation')

    settings = json.loads(config.read_text())
    season, league, team = (settings[key] for key in ('season', 'league_id', 'team_id'))
    if any(type(value) is not int or value <= 0 for value in (season, league, team)):
        raise ValueError('Identifiants ESPN invalides.')
    query = urlencode([('view', view) for view in ('mSettings', 'mRoster', 'mMatchup')])
    headers = {'Accept': 'application/json'}
    cookies = [settings.get(key) for key in ('espn_s2', 'SWID')]
    if any(cookies):
        if not all(isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9_.{}%+/=-]+', value) for value in cookies):
            raise ValueError('Fournir les deux cookies ESPN ou aucun.')
        headers['Cookie'] = f'espn_s2={cookies[0]}; SWID={cookies[1]}'
    request = Request(f'{ESPN}/seasons/{season}/segments/0/leagues/{league}?{query}', headers=headers)
    with build_opener(NoRedirect()).open(request, timeout=8) as response:
        data = json.load(response)
    if data['id'] != league or data['seasonId'] != season:
        raise ValueError('La réponse ESPN ne correspond pas à la ligue et la saison configurées.')
    return summarize(data, team, source='ESPN')


if __name__ == '__main__':
    try:
        print(json.dumps(report(Path(__file__).resolve().parent.parent), ensure_ascii=False))
    except (OSError, ValueError, KeyError, TypeError):
        sys.exit('Lecture ESPN impossible. Vérifier la configuration et les accès. Aucune action exécutée.')
