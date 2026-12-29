#!/usr/bin/env python3
"""Tient à jour historique.json : tous les matchs NBA terminés de la saison, avec le score Sorare réel,
la projection Sorare d'alors et les minutes de chaque joueur. Ne télécharge que ce qui manque.
Usage : python3 -I historique.py [historique.json]
Ligne joueur : [slug, équipe, minutes, score, projection Sorare, points, points projetés]
"""
import json, sys, time, os, threading, urllib.request, urllib.error
from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor
DEBUT = '2026-10-15'
# Rythme : APPELS_MIN (par exemple 19) espace les appels ; Sorare permet 20 appels par minute sans clé.
_verrou, _suite = threading.__dict__.setdefault('_sorare', (threading.Lock(), [0.0]))
def attendre():
    n = float(os.environ.get('APPELS_MIN') or 0)
    if not n: return
    with _verrou:
        t = max(time.time(), _suite[0]); _suite[0] = t + 60 / n
    time.sleep(max(0, t - time.time()))
def q(query):
    for n in range(8):
        attendre()
        try:
            r = urllib.request.Request('https://api.sorare.com/graphql', json.dumps({'query': query}).encode(), {'content-type': 'application/json', 'user-agent': 'curl/8'})
            d = json.load(urllib.request.urlopen(r, timeout=60))
            if d.get('errors') and not d.get('data'): raise RuntimeError(d['errors'][0]['message'])
            return d['data']
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504): raise
            time.sleep(min(60, int(e.headers.get('Retry-After') or 4 * (n + 1))))
        except urllib.error.URLError: time.sleep(4 * (n + 1))
    raise RuntimeError('API Sorare injoignable')
def main(out=None):
    out = out or os.path.join(os.path.dirname(os.path.abspath(__file__)), 'historique.json')
    H = json.load(open(out)) if os.path.exists(out) else {'matchs': {}}
    now = datetime.now(timezone.utc)
    d0 = max([m['d'] for m in H['matchs'].values()], default=DEBUT)[:10]
    d = datetime.fromisoformat(d0).replace(tzinfo=timezone.utc) - timedelta(days=3 if H['matchs'] else 0)
    fen = []
    while d < now: fen.append(d); d += timedelta(days=1)
    f = '%Y-%m-%dT%H:%M:%SZ'
    def jour(d):
        r = q('{competitionGames(sport:NBA,fromDate:"%s",toDate:"%s"){competition{slug} games{id statusTyped}}}' % (d.strftime(f), (d + timedelta(days=1)).strftime(f)))
        return [(c['competition']['slug'], g) for c in r['competitionGames'] for g in c['games']]
    with ThreadPoolExecutor(4) as ex: gs = [x for l in ex.map(jour, fen) for x in l]
    faire = {g['id']: (c, g) for c, g in gs if g['statusTyped'] == 'played' and g['id'] not in H['matchs']}
    def match(x):
        c, g = x
        r = q('{anyGame(id:"%s"){date homeTeam{slug} awayTeam{slug} playerGameScores{score projectedScore anyPlayer{slug} anyPlayerGameStats{anyTeam{slug} ...on PlayerGameStatsBasketball{minsPlayed points projectedPoints}}}}}' % g['id'])
        J, a = [], r['anyGame']
        for s in r['anyGame']['playerGameScores']:
            t = s['anyPlayerGameStats']
            J.append([s['anyPlayer']['slug'], t['anyTeam']['slug'], t.get('minsPlayed') or 0, s['score'], s['projectedScore'], t.get('points') or 0, t.get('projectedPoints')])
        return g['id'], {'d': a['date'], 'c': c, 'r': a['homeTeam']['slug'], 'v': a['awayTeam']['slug'], 'j': J}
    def garde():
        json.dump(H, open(out + '.tmp', 'w'), separators=(',', ':')); os.replace(out + '.tmp', out)
    # Garde l'avancement : Sorare limite le rythme, et la première lecture de la saison est longue.
    with ThreadPoolExecutor(6) as ex:
        try:
            for n, (i, m) in enumerate(ex.map(match, faire.values()), 1):
                H['matchs'][i] = m
                if n % 50 == 0: garde(); print(n, 'matchs lus sur', len(faire), flush=True)
        finally: garde()
    print(f"{len(faire)} matchs ajoutés, {len(H['matchs'])} au total, statuts vus : {sorted({g['statusTyped'] for _, g in gs})}, compétitions : {sorted({c for c, _ in gs})}")
if __name__ == '__main__': main(sys.argv[1] if len(sys.argv) > 1 else None)
