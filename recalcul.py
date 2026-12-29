#!/usr/bin/env python3
"""Refait les projections de data.json avec les fichiers déjà enregistrés, sans aucun appel à Sorare.
Usage : python3 -I recalcul.py [dossier de data.json et historique.json]"""
import json, os, sys
ici = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, ici)
import modele as M, rafraichir as R
dos = sys.argv[1] if len(sys.argv) > 1 else ici; f = os.path.join(dos, 'data.json')
d = json.load(open(f)); H = json.load(open(os.path.join(dos, 'historique.json')))['matchs']
E, c, (res, b), _ = M.entraine([m for i, m in H.items() if i not in {x['id'] for x in d['matchs']}])
for x in (d, d.get('demain') or {}):
    if x.get('matchs'):
        avant = {p['id']: p.get('mien') for p in x['joueurs']}; fini = {m['id'] for m in x['matchs'] if m['date'] <= d['maj']}
        R.projette(M, E, c, res, b, x['matchs'], x['joueurs'])
        for p in x['joueurs']:
            if p['m'] in fini and avant[p['id']]: p['mien'] = avant[p['id']]
json.dump(d, open(f + '.tmp', 'w'), ensure_ascii=False, separators=(',', ':')); os.replace(f + '.tmp', f)
print('recalculé :', d['maj'], sum(1 for p in d['joueurs'] if (p.get('mien') or {}).get('rem')), 'remplaçants ce soir')
