#!/usr/bin/env python3
"""Écrit data.json pour l'appli Sorare à partir de l'API publique de Sorare (sans connexion).
Usage : python3 -I rafraichir.py [AAAA-MM-JJ] [sortie.json]     (date des matchs, heure de l'Est)
Fichier facultatif à côté de la sortie : totaux.json = {"date":"AAAA-MM-JJ","source":"…","lignes":{"MIA-DAL":232.5}} (visiteur-receveur).
"""
import json, sys, time, os, threading, urllib.request, urllib.error
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from concurrent.futures import ThreadPoolExecutor
ET = ZoneInfo('America/Toronto')
API = 'https://api.sorare.com/graphql'

# Rythme : APPELS_MIN (par exemple 19) espace les appels ; Sorare permet 20 appels par minute sans clé.
_verrou, _suite = threading.__dict__.setdefault('_sorare', (threading.Lock(), [0.0]))
def attendre():
    n = float(os.environ.get('APPELS_MIN') or 0)
    if not n: return
    with _verrou:
        t = max(time.time(), _suite[0]); _suite[0] = t + 60 / n
    time.sleep(max(0, t - time.time()))
def q(query):
    for n in range(7):
        attendre()
        try:
            r = urllib.request.Request(API, json.dumps({'query': query}).encode(),
                {'content-type': 'application/json', 'user-agent': 'curl/8'})
            d = json.load(urllib.request.urlopen(r, timeout=60))
            if d.get('errors') and not d.get('data'):
                raise RuntimeError(d['errors'][0]['message'])
            return d['data']
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504): raise
            time.sleep(min(60, int(e.headers.get('Retry-After') or 5 * (n + 1))))
        except urllib.error.URLError:
            time.sleep(5 * (n + 1))
    raise RuntimeError('API Sorare injoignable')

STATS = [('pts','Points'),('reb','Rebounds'),('pas','Assists'),('int','Steals'),('ctr','Blocks'),
         ('t3','ThreePointsMade'),('bp','Turnovers'),('dd','DoubleDouble'),('td','TripleDouble')]
JOUEUR = ('slug displayName gameplayTierStars(gameMode:SET) l10:averageScore(type:LAST_TEN_PLAYED_SO5_AVERAGE_SCORE) '
  'season:averageScore(type:SEASON_AVERAGE_SCORE) rawPlayerGameScores(last:10) activeInjuries{kind status details expectedEndDate} '
  'anyFutureGameStats(first:2){anyGame{id} ...on PlayerGameStatsBasketball{%s playerGameScore{projectedScore}}}' % ' '.join('projected' + s for _, s in STATS))

def joueurs(slugs):
    if not slugs: return []
    try: return q('{players(slugs:%s){%s}}' % (json.dumps(slugs), JOUEUR))['players']
    except RuntimeError as e:
        if 'complexity' not in str(e) or len(slugs) == 1: raise
        m = len(slugs) // 2
        return joueurs(slugs[:m]) + joueurs(slugs[m:])

def optimum(ps, cap=32):
    t = [[None] * (cap + 1) for _ in range(6)]; t[0] = [(0, None)] * (cap + 1)
    for v, c, k in ps:
        for i in range(5, 0, -1):
            for s in range(cap, c - 1, -1):
                a = t[i - 1][s - c]
                if a and (t[i][s] is None or a[0] + v > t[i][s][0]): t[i][s] = (a[0] + v, (k, a))
    r, x = [], t[5][cap]
    while x and x[1]: r.append(x[1][0]); x = x[1][1]
    return r

def projette(M, E, c, res, b, matchs, js):
    noms = {p['id']: p['n'] for p in js}
    for m in matchs:
        l = {m[k + 's']: [(p['id'], p['proj'], (p['s'] or {}).get('pts')) for p in js if p['m'] == m['id'] and p['eq'] == m[k] and (p['proj'] or 0) > 0
                          and not (p['bl'] and (p['bl']['status'] or '').upper() in ('OUT', 'OFS'))] for k in ('v', 'r')}
        inf = E.lignes({'d': m['date'], 'r': m['rs'], 'v': m['vs']}, l)
        rem = {}
        for t, x in l.items(): rem.update(E.remplacants(t, [y[0] for y in x]))
        for p in js:
            i = inf.get(p['id'])
            if p['m'] != m['id'] or not i: continue
            v = M.prevoit(c, M.reduit(i['x'])); q = M.ecart_type(res.get(p['id'], []), v, b) * .84
            p['mien'] = {'v': round(v, 2), 'bas': round(max(0, v - q), 1), 'haut': round(v + q, 1), 'sd': round(q / .84, 2), 'min': round(i['min'], 1), 'hab': round(i['hab'], 1),
                         'ppm': round(i['ppm'], 2), 'opp': round(i['opp'] * 100, 1), 'b2b': i['b2b'], 'dom': i['dom'], 'forme': round(i['forme'], 1), 'moy': round(i['moy'], 1), 'rec': [noms[a[0]] for a in i['rec'] if a[0] in noms][:3], 'rv': round(sum(a[1] for a in i['rec'])), 'abs': [noms[a] for a in i['abs'] if a in noms][:4],
                         'rem': [[noms[a], round(d), n] for a, d, n in rem.get(p['id'], []) if a in noms]}
    return noms

def ma_projection(matchs, js, dossier, jour, now, matchs2=(), js2=()):
    """Ajoute p['mien'] à chaque joueur, tient suivi.json et rend le bilan à afficher."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import historique, modele as M
    hp = os.path.join(dossier, 'historique.json'); historique.main(hp)
    H = json.load(open(hp))['matchs']
    # Un match de ce soir déjà terminé ne doit pas servir à le prédire.
    E, c, (res, b), bilan = M.entraine([m for i, m in H.items() if i not in {x['id'] for x in matchs}])
    noms = projette(M, E, c, res, b, matchs, js)
    projette(M, E, c, res, b, matchs2, js2)
    # Suivi : dernière projection écrite avant chaque match, puis comparaison au vrai score.
    sp = os.path.join(dossier, 'suivi.json'); S = json.load(open(sp)) if os.path.exists(sp) else {}
    j = S.setdefault(jour, {'p': {}, 'eq': {}})
    avant = [m['id'] for m in matchs if m['date'] > now]
    # Joueurs déjà recommandés plus tôt aujourd'hui, pour signaler ceux qui sont devenus absents ou incertains.
    reco = j['reco'] = list(dict.fromkeys(j.get('reco', []) + [x[0] for x in j['eq'].get('mienne', [])]))
    for p in js:
        if p['m'] in avant and p.get('mien'): j['p'][p['id']] = [p['m'], p['proj'], p['mien']['v']]
    if matchs and len(avant) == len(matchs):
        ok = [p for p in js if (p['proj'] or 0) > 0 and p['et'] and not p['bl']]
        for n, f in (('mienne', lambda p: p['mien']['v'] if p.get('mien') else p['proj']), ('sorare', lambda p: p['proj'])):
            t = optimum([(f(p), int(p['et'] * 2), p['id']) for p in ok]); j['eq'][n] = [[i, noms[i], next(p['m'] for p in ok if p['id'] == i), round(next(f(p) for p in ok if p['id'] == i), 2)] for i in t]
        L = [(p['mien']['v'] if p.get('mien') else p['proj'], p['mien']['sd'] if p.get('mien') else max(5, p['proj']) ** .5 * b, int(p['et'] * 2), p) for p in ok]
        # Objectif du suivi : 260 pour l'appli privée depuis le 2027-01-01 (230 la veille) ; la version publique passe CIBLE=210.
        but = int(os.environ.get('CIBLE') or 260); j['chance'] = {'cible': but}
        for n, t in (('mienne', M.optimum(L, lambda x: x[0])), ('chance', M.meilleure_chance(L, but))):
            j['chance'][n] = round(M.chance(t, but), 3)
            if n == 'chance': j['eq'][n] = [[x[3]['id'], x[3]['n'], x[3]['m'], round(x[0], 2)] for x in t]
        j['sleep'] = [[x[0], next(p['m'] for p in ok if p['id'] == x[0]), round(x[4], 1)] for x in M.sleepers([(p['id'], p['et'], p['mien']['v'], p['mien']['sd'], p['mien']['moy'], p['mien']['min'] - p['mien']['hab'], p['mien']['rv']) for p in ok if p.get('mien')])]
    vrai = {i: {x[0]: x for x in m['j']} for i, m in H.items()}
    soirs = []
    for d, z in sorted(S.items()):
        if d >= jour or not z['p'] or any(x[0] not in vrai for x in z['p'].values()): continue
        l = [(x[1], x[2], vrai[x[0]][k][3]) for k, x in z['p'].items() if k in vrai[x[0]] and vrai[x[0]][k][2] > 0]
        s = {'jour': d, 'n': len(l), 'sorare': sum(abs(a - y) for a, _, y in l), 'mienne': sum(abs(b - y) for _, b, y in l), 'eq': {}, 'chance': z.get('chance', {})}
        for n, e in z['eq'].items(): s['eq'][n] = {'prevu': sum(x[3] for x in e), 'reel': sum(vrai[x[2]].get(x[0], [0] * 4)[3] for x in e), 'noms': [x[1] for x in e]}
        sl = [(vrai[i][k][3], m) for k, i, m in z.get('sleep', []) if k in vrai[i]]
        if sl: s['sleep'] = [len(sl), sum(y > m for y, m in sl), sum(y >= m + 10 for y, m in sl)]
        soirs.append(s)
    json.dump(S, open(sp + '.tmp', 'w'), ensure_ascii=False, separators=(',', ':')); os.replace(sp + '.tmp', sp)
    return {'essai': bilan, 'reco': reco, 'base': round(b, 3), 'loi': {'q': M.ABSENCE, 'k': M.ECHELLE, 'lam': M.LAMBDAS}, 'coef': [round(x, 3) for x in c[:3]], 'soirs': soirs[-14:], 'total': {k: sum(s[k] for s in soirs) for k in ('n', 'sorare', 'mienne')}}

def main():
    now = datetime.now(ET)
    # Dès minuit, heure de l'Est, prépare les matchs de la journée qui commence (demandé le 2027-01-01 : prêt à 1 h).
    jour = sys.argv[1] if len(sys.argv) > 1 else now.strftime('%Y-%m-%d')
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.abspath(os.environ.get('SORTIE') or os.path.dirname(os.path.abspath(__file__))), 'data.json')
    iso = lambda d: d.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    jour2 = (datetime.fromisoformat(jour) + timedelta(days=1)).strftime('%Y-%m-%d')
    fx = q('{so5{featuredSo5Fixtures(sport:NBA,first:8){slug startDate endDate}}}')['so5']['featuredSo5Fixtures']
    def soiree(j):
        debut = datetime.fromisoformat(j).replace(hour=6, tzinfo=ET); fin = debut + timedelta(hours=23); vus = {}
        for f in fx:
            if f['startDate'] > iso(fin) or f['endDate'] < iso(debut - timedelta(hours=12)): continue
            r = q('{so5{so5Fixture(slug:"%s"){anyGames(fromDate:"%s",toDate:"%s"){id date statusTyped homeTeam{slug name ...on Club{code}} awayTeam{slug name ...on Club{code}}}}}}' % (f['slug'], iso(debut), iso(fin)))
            for g in r['so5']['so5Fixture']['anyGames']: vus[g['id']] = g
        return sorted(vus.values(), key=lambda g: g['date'])
    s1, s2 = soiree(jour), soiree(jour2)
    def equipe(slug):
        slugs = [n['slug'] for n in q('{team(slug:"%s"){anyActivePlayers(first:25){nodes{slug}}}}' % slug)['team']['anyActivePlayers']['nodes']]
        lot = []
        for i in range(0, len(slugs), 4): lot += joueurs(slugs[i:i + 4])
        return lot
    codes = list(dict.fromkeys(t['slug'] for g in s1 + s2 for t in (g['awayTeam'], g['homeTeam'])))
    with ThreadPoolExecutor(5) as ex: lots = dict(zip(codes, ex.map(equipe, codes)))
    def range_(gs):
        matchs, js = [], []
        for g in gs:
            v, h = g['awayTeam'], g['homeTeam']
            matchs.append({'id': g['id'], 'date': g['date'], 'etat': g['statusTyped'], 'vs': v['slug'], 'rs': h['slug'], 'v': v['code'], 'vn': v['name'], 'r': h['code'], 'rn': h['name']})
            for t in (v, h):
                for p in lots[t['slug']]:
                    fs = next((s for s in p['anyFutureGameStats'] if s['anyGame']['id'] == g['id']), None)
                    inj = (p['activeInjuries'] or [None])[0]
                    js.append({'id': p['slug'], 'n': p['displayName'], 'eq': t['code'], 'm': g['id'], 'et': p['gameplayTierStars'],
                        'l10': p['l10'], 'sai': p['season'], 'raw': [x for x in p['rawPlayerGameScores'] if x is not None],
                        'proj': fs and (fs.get('playerGameScore') or {}).get('projectedScore'),
                        's': fs and {k: fs.get('projected' + s) for k, s in STATS},
                        'bl': inj and {k: inj.get(k) for k in ('kind', 'status', 'details', 'expectedEndDate')}})
        return matchs, js
    (matchs, js), (matchs2, js2) = range_(s1), range_(s2)
    tot = os.path.join(os.path.dirname(out), 'totaux.json')
    if os.path.exists(tot):
        t = json.load(open(tot))
        if t.get('date') == jour:
            for m in matchs: m['ligne'] = t['lignes'].get(m['v'] + '-' + m['r'])
    maj = iso(now); commence = {m['id'] for m in matchs if m['date'] <= maj}
    # Une fois un match commencé (ou l'API muette), garder la projection lue avant.
    old = json.load(open(out)) if os.path.exists(out) else {}
    ref = {p['id']: p for p in old.get('joueurs', [])} if old.get('jour') == jour else {}
    for p in js:
        o = ref.get(p['id'])
        if o and o['m'] == p['m'] and o['proj'] is not None and (p['proj'] is None or p['m'] in commence): p['proj'], p['s'] = o['proj'], o['s']
    d = {'jour': jour, 'maj': maj, 'matchs': matchs, 'joueurs': js}
    try: d['modele'] = ma_projection(matchs, js, os.path.dirname(os.path.abspath(out)), jour, maj, matchs2, js2)
    except Exception as e: print('ATTENTION : ma projection a échoué, celle de Sorare reste seule :', repr(e))
    for p in js:
        o = ref.get(p['id'])
        if o and p['m'] in commence and o.get('mien'): p['mien'] = o['mien']
    d['demain'] = {'jour': jour2, 'matchs': matchs2, 'joueurs': js2}
    json.dump(d, open(out + '.tmp', 'w'), ensure_ascii=False, separators=(',', ':')); os.replace(out + '.tmp', out)
    print(f"{jour} : {len(matchs)} matchs, {len(js)} joueurs, {sum(p['proj'] is not None for p in js)} projections Sorare, {sum('mien' in p for p in js)} projections combinées, {sum(p['et'] is not None for p in js)} étoiles")
    print(f"Lendemain {jour2} : {len(matchs2)} matchs, {len(js2)} joueurs, {sum(p['proj'] is not None for p in js2)} projections Sorare, {sum('mien' in p for p in js2)} combinées")
    if 'modele' in d: print('Essai :', d['modele']['essai'], 'soirs suivis :', len(d['modele']['soirs']))
if __name__ == '__main__': main()
