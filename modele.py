"""Projection maison pour l'appli Sorare : minutes attendues, points par minute, forme, adversaire, contexte,
combinés à la projection Sorare par une régression apprise sur les matchs passés. Python pur, sans dépendance."""
import math
from datetime import datetime, timedelta
from collections import defaultdict

NOMS = ['base', 'sorare', 'maison', 'adversaire', 'rythme', 'ecart', 'domicile', 'deux_soirs', 'forme', 'absences']
def jour(iso):  # soirée NBA (UTC moins 10 h)
    return (datetime.fromisoformat(iso.replace('Z', '+00:00')) - timedelta(hours=10)).date()

class Etat:
    """Ce qu'on sait avant un match, construit seulement avec les matchs déjà joués."""
    def __init__(s):
        s.j = {}; s.eq = defaultdict(lambda: {'d': None, 'recu': [], 'min': {}}); s.moy = []
        s.log = defaultdict(list); s.tm = defaultdict(list)   # joueur : [(équipe, no de match, minutes)] ; équipe : [joueurs utilisés]
    def absents(s, eq, dispo):
        """Minutes habituelles des joueurs réguliers de l'équipe qui ne sont pas disponibles."""
        e = s.eq[eq]; ids = set(dispo)
        return [(p, sum(l) / len(l)) for p, l in e['min'].items() if p not in ids and len(l) >= 3 and sum(l) / len(l) >= 12]
    def recents(s, eq, dispo, J):
        """Réguliers absents dont le dernier match remonte à 14 jours ou moins : leurs minutes viennent de se libérer."""
        return sorted([(p, sum(l) / len(l)) for p, l in s.eq[eq]['min'].items() if p not in dispo and len(l) >= 3 and sum(l) / len(l) >= 15
                       and p in s.j and s.j[p]['eq'] == eq and 0 < (J - s.j[p]['der']).days <= 14], key=lambda a: -a[1])
    def remplacants(s, eq, dispo):
        """Pour chaque régulier absent (20 minutes et plus), le coéquipier disponible dont les minutes montent le plus dans les matchs joués sans lui.
        Confirmé seulement avec 3 matchs avec et 3 sans, au moins 4 minutes de plus, et une hausse dans 2 matchs sur 3. Rend {joueur: [(absent, minutes en plus, matchs)]}.
        Pour affichage : essayé le 2026-12-29 dans la projection (481 cas), l'erreur augmente. Le modèle les prévoit déjà bien (21,4 points prévus, 21,3 réels)."""
        T, ids, R = s.tm[eq], set(dispo), defaultdict(list)
        for a, m in s.absents(eq, dispo):
            if m < 20: continue
            deb = next((i for i, u in enumerate(T) if a in u), None)
            if deb is None: continue
            mieux = None
            for p in ids:
                L = [(a in T[i], mi) for t, i, mi in s.log[p] if t == eq and i >= deb]
                avec, sans = [x for o, x in L if o], [x for o, x in L if not o]
                if len(avec) < 3 or len(sans) < 3: continue
                b = sum(avec) / len(avec); d = sum(sans) / len(sans) - b
                if d >= 4 and sum(x > b for x in sans) >= 2 * len(sans) / 3 and (not mieux or d > mieux[1]): mieux = (p, d, len(sans))
            if mieux: R[mieux[0]].append((a, mieux[1], mieux[2]))
        return R
    def lignes(s, m, equipes):
        """equipes : {slug équipe: [(joueur, projection Sorare, points projetés)]} pour les joueurs attendus. Rend {joueur: infos}."""
        R, J = {}, jour(m['d'])
        pts = {t: sum(x[2] or 0 for x in l) for t, l in equipes.items()}
        tot, ecart = sum(pts.values()), abs(pts.get(m['r'], 0) - pts.get(m['v'], 0))
        ligue = sum(s.moy[-300:]) / len(s.moy[-300:]) if s.moy else 0
        for t, l in equipes.items():
            adv = m['v'] if t == m['r'] else m['r']
            enc = s.eq[adv]['recu'][-20:]
            opp = ((sum(enc) + ligue * 8) / (len(enc) + 8) / ligue - 1) if ligue else 0
            d = s.eq[t]['d']; b2b = 1 if d and (J - d).days == 1 else 0
            exp = {}
            for p, pr, _ in l:
                k = s.j.get(p)
                if k and k['n']: exp[p] = k['mc'] / k['wc']
            som = sum(sorted(exp.values(), reverse=True)[:11]) or 240
            abst = s.absents(t, [x[0] for x in l]); vac = sum(a[1] for a in abst); rec = s.recents(t, {x[0] for x in l}, J)
            for p, pr, _ in l:
                k = s.j.get(p)
                if not k or k['n'] < 3: R[p] = None; continue
                mi = min(40, max(exp[p], exp[p] * (1 + .5 * (240 - som) / som)))
                ppm = (k['s'] + .9 * 60) / (k['m'] + 60)
                own = mi * ppm
                R[p] = {'x': [1, pr, own, own * opp, own * (tot - 228) / 228, own * ecart / 20, own * (t == m['r']), own * b2b,
                              k['sc'] / k['wc'] - k['tot'] / k['n'], own * min(vac, 100) / 100],
                        'min': mi, 'hab': k['mt'] / k['n'], 'ppm': ppm, 'opp': opp, 'b2b': b2b, 'dom': t == m['r'],
                        'forme': k['sc'] / k['wc'] - k['tot'] / k['n'], 'vac': vac, 'moy': k['tot'] / k['n'], 'rec': rec, 'abs': [a[0] for a in sorted(abst, key=lambda a: -a[1])], 'n': k['n']}
        return R
    def ajoute(s, m):
        J = jour(m['d']); recu = defaultdict(float); mins = defaultdict(dict)
        for p, t, mi, sc, *_ in m['j']:
            recu[t] += sc
            if mi > 0: mins[t][p] = mi
        for t in (m['r'], m['v']):
            e = s.eq[t]; e['d'] = J; e['recu'].append(recu[m['v'] if t == m['r'] else m['r']]); s.moy.append(recu[t])
            for p, mi in mins[t].items(): s.log[p].append((t, len(s.tm[t]), mi))
            s.tm[t].append(set(mins[t]))
            for p, mi in mins[t].items(): e['min'].setdefault(p, []).append(mi); e['min'][p] = e['min'][p][-10:]
        for p, t, mi, sc, *_ in m['j']:
            for t2, e in s.eq.items():
                if t2 != t and mi > 0: e['min'].pop(p, None)
            if mi <= 0: continue
            k = s.j.setdefault(p, {'n': 0, 'm': 0, 's': 0, 'mc': 0, 'sc': 0, 'wc': 0, 'tot': 0, 'mt': 0, 'res': []})
            k['der'] = J; k['eq'] = t
            k['n'] += 1; k['tot'] += sc; k['mt'] += mi
            k['m'] = k['m'] * .96 + mi; k['s'] = k['s'] * .96 + sc          # points par minute, mémoire longue
            k['mc'] = k['mc'] * .85 + mi; k['sc'] = k['sc'] * .85 + sc; k['wc'] = k['wc'] * .85 + 1   # récents

def regression(L, lam=20.0):
    """Moindres carrés régularisés vers « projection = 0,5 Sorare + 0,5 maison ». L : [(x, y, poids)]."""
    n = len(NOMS); prior = [0, .5, .5] + [0] * (n - 3)
    ech = [max(1e-9, (sum(x[i] ** 2 for x, _, _ in L) / max(1, len(L))) ** .5) for i in range(n)]
    A = [[0.0] * n for _ in range(n)]; b = [0.0] * n
    for x, y, w in L:
        z = [x[i] / ech[i] for i in range(n)]
        for i in range(n):
            b[i] += w * z[i] * y
            for j in range(i, n): A[i][j] += w * z[i] * z[j]
    for i in range(n):
        for j in range(i): A[i][j] = A[j][i]
        A[i][i] += lam; b[i] += lam * prior[i] * ech[i]
    for i in range(n):
        p = max(range(i, n), key=lambda r: abs(A[r][i])); A[i], A[p] = A[p], A[i]; b[i], b[p] = b[p], b[i]
        for r in range(i + 1, n):
            f = A[r][i] / A[i][i]
            if f:
                for c in range(i, n): A[r][c] -= f * A[i][c]
                b[r] -= f * b[i]
    c = [0.0] * n
    for i in reversed(range(n)): c[i] = (b[i] - sum(A[i][j] * c[j] for j in range(i + 1, n))) / A[i][i]
    return [c[i] / ech[i] for i in range(n)]
def prevoit(c, x): return max(0.0, sum(a * b for a, b in zip(c, x)))
def rejoue(matchs):
    """Parcourt la saison dans l'ordre. Rend l'état final et, par match, les lignes connues avant le match."""
    E, H = Etat(), []
    for g in sorted(matchs, key=lambda g: g['d']):
        eq = defaultdict(list)
        for p, t, mi, sc, pr, _, pp in g['j']:
            if pr and pr > 0: eq[t].append((p, pr, pp))
        inf = E.lignes(g, eq); H.append((g, {x[0]: (inf[x[0]], x) for x in g['j'] if inf.get(x[0])})); E.ajoute(g)
    return E, H
GARDE = {0, 1, 2}   # Testé le 2026-12-29 : adversaire, rythme, écart, domicile, deux soirs, forme et absences n'ajoutaient rien.
def exemples(H): return [(i['x'], x[3], 1.0) for _, r in H for i, x in r.values() if x[2] > 0]

def reduit(x): return [v if i in GARDE else 0.0 for i, v in enumerate(x)]
def apprend(L): return regression([(reduit(x), y, w) for x, y, w in L])
def entraine(matchs):
    """Rend (état, coefficients, incertitude, bilan). Le bilan rejoue la saison semaine par semaine, sans jamais voir l'avenir."""
    E, H = rejoue(matchs); par = defaultdict(list)
    for g, r in H:
        for p, (i, x) in r.items():
            if x[2] > 0: par[jour(g['d'])].append((i['x'], x[3], 1.0, p))
    D = sorted(par); c = None; soirs = []; res = defaultdict(list); tous = []; couv = [0, 0]
    for k, d in enumerate(D):
        if (d - D[0]).days >= 21 and (c is None or d.weekday() == 0): c = apprend([z[:3] for e in D[:k] for z in par[e]])
        if not c: continue
        a = b = 0
        for x, y, _, p in par[d]:
            v = prevoit(c, reduit(x)); a += abs(v - y); b += abs(x[1] - y)
            if len(tous) > 500:
                q = ecart_type(res[p], v, base(tous)) * .84; couv[0] += max(0, v - q) <= y <= v + q; couv[1] += 1
            res[p].append((v, y)); tous.append((v, y))
        soirs.append((a, b, len(par[d])))
    n = sum(s[2] for s in soirs); m, o = sum(s[0] for s in soirs), sum(s[1] for s in soirs)
    dif = [s[0] - s[1] for s in soirs]; mu = sum(dif) / len(dif)
    bilan = {'n': n, 'soirs': len(soirs), 'mienne': m / n, 'sorare': o / n, 'marge': sum((z - mu) ** 2 for z in dif) ** .5 / n, 'couverture': couv[0] / max(1, couv[1])}
    return E, apprend([z[:3] for d in D for z in par[d]]), (res, base(tous)), bilan
def base(t):
    """Erreur type générale, proportionnelle à la racine de la projection."""
    t = t[-4000:]; return (sum((v - y) ** 2 / max(5, v) for v, y in t) / len(t)) ** .5
def ecart_type(r, v, b):
    r = r[-30:]; return max(5, v) ** .5 * ((sum((a - y) ** 2 / max(5, a) for a, y in r) + 15 * b * b) / (len(r) + 15)) ** .5

# --- Chances d'atteindre un objectif. Mesuré le 2026-12-29 : scores d'un même match non liés (corrélation -0,005 sur 17 930 paires).
ABSENCE, ECHELLE = .023, .91   # part des joueurs projetés qui ne jouent pas ; écart réel / écart type calculé
def loi(e, q=ABSENCE, k=ECHELLE):
    """e : [(projection, écart type, …)]. Moyenne et écart type du total."""
    return sum(x[0] * (1 - q) for x in e), sum((1 - q) * (k * x[1]) ** 2 + q * (1 - q) * x[0] ** 2 for x in e) ** .5
def chance(e, T, q=ABSENCE, k=ECHELLE):
    m, s = loi(e, q, k); return .5 * math.erfc((T - m) / s / 2 ** .5)
def optimum(ps, f, cap=32):
    """ps : [(projection, écart type, coût en demi-étoiles, …)]. Cinq joueurs, somme de f la plus haute."""
    t = [[None] * (cap + 1) for _ in range(6)]; t[0] = [(0, None)] * (cap + 1)
    for x in ps:
        w = f(x)
        for i in range(5, 0, -1):
            for s in range(cap, x[2] - 1, -1):
                a = t[i - 1][s - x[2]]
                if a and (t[i][s] is None or a[0] + w > t[i][s][0] + 1e-9): t[i][s] = (a[0] + w, (x, a))
    r, x = [], t[5][cap]
    while x and x[1]: r.append(x[1][0]); x = x[1][1]
    return r
def meilleure_chance(ps, T, cap=32):
    """Moyenne + λ × variance : le meilleur λ donne l'équipe la plus probable (scores indépendants)."""
    v = lambda x: (1 - ABSENCE) * (ECHELLE * x[1]) ** 2 + ABSENCE * (1 - ABSENCE) * x[0] ** 2
    C = [optimum(ps, lambda x: x[0] * (1 - ABSENCE) + l * v(x), cap) for l in LAMBDAS]
    return max(C, key=lambda e: chance(e, T) if e else -1)
LAMBDAS = [i / 100 for i in (0, .5, 1, 1.5, 2, 3, 4, 5, 7, 10, 14, 20, 30, 50, -.5, -1, -1.5, -2, -3, -4, -5, -7, -10, -14, -20)]

def sleepers(L, n=10):
    """L : [(id, étoiles, projection, écart type, moyenne, minutes en plus, minutes libérées récemment)]. Au plus 2,5 étoiles, au moins 15 points projetés
    et 2 minutes de plus que d'habitude ; d'abord ceux qui profitent d'une absence récente, classés par chance de dépasser leur moyenne de 10 points."""
    c = [x for x in L if x[1] <= 2.5 and x[2] >= 15 and x[5] >= 2]
    return sorted(c, key=lambda x: (x[6] < 20, -(x[2] - x[4] - 10) / x[3]))[:n]
