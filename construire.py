#!/usr/bin/env python3
"""Fabrique site/index.html (version publique, sans Claude) à partir de ../appli/index.html.
Usage : python3 -I construire.py [index source]. Arrête si un passage attendu a changé."""
import os, re, sys
ici = os.path.dirname(os.path.abspath(__file__))
s = open(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ici, '../appli/index.html'), encoding='utf-8').read()
def r(a, b):
    global s
    assert s.count(a) == 1, (s.count(a), a[:80]); s = s.replace(a, b)
s, n = re.subn(r'<meta name="claude:search"[^>]*>', '<meta name="description" content="Équipe NBA du soir pour Sorare : cinq joueurs sous la limite d\'étoiles, options, sleepers et top 20."><meta name="robots" content="noindex">', s); assert n == 1
r('<meta name="viewport" content="width=device-width,initial-scale=1">', '''<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<link rel="manifest" href="manifest.webmanifest"><link rel="icon" href="icone-192.png"><link rel="apple-touch-icon" href="icone-180.png">
<meta name="apple-mobile-web-app-title" content="Équipe Sorare"><meta name="mobile-web-app-capable" content="yes"><meta name="apple-mobile-web-app-capable" content="yes">
<meta name="theme-color" content="#ffffff" media="(prefers-color-scheme: light)"><meta name="theme-color" content="#1a1022" media="(prefers-color-scheme: dark)">''')
r('body{margin:0;', 'body{margin:0;padding:env(safe-area-inset-top,0px) env(safe-area-inset-right,0px) 0 env(safe-area-inset-left,0px);')
i = s.index('<section data-s="plus" id="verif"'); j = s.index('</section>', i) + 10
s = s[:i] + '<section id="verif" hidden><button id="chercher"></button><p id="vmsg"></p><div id="vres"></div></section>' + s[j:]
r("Connecte-toi à ton compte Claude, puis rouvre l'appli pour voir l'équipe du jour.", "La prochaine mise à jour n'est pas encore arrivée.")
r(" Sur iPhone, ils peuvent s'effacer quand tu fermes Safari.", " Ils n'ont pas de copie ailleurs.")
r('<p id="sauve"', '''<p id="inst" style="max-width:70ch;margin-top:8px"><b>Ajoute d'abord l'appli à ton écran d'accueil</b>, puis fais tes réglages à partir de l'icône. Sur iPhone : dans Safari, touche Partager, puis « Sur l'écran d'accueil ». Sur Android : dans Chrome, touche le menu, puis « Ajouter à l'écran d'accueil ». Sans icône, Safari peut effacer tes réglages après 7 jours sans visite.</p><p id="sauve"''')
r('<footer><div class="w sub">', '<footer><div class="w sub">Appli indépendante, faite par un amateur, sans lien avec Sorare ni la NBA. ')
r('let vu=0,pret=false,ou=null,proprio=false;', "let vu=0,pret=false,ou=null,proprio=false;if(navigator.standalone||matchMedia('(display-mode: standalone)').matches)$('inst').hidden=true;navigator.storage?.persist?.().catch(()=>{});")
open(os.path.join(ici, 'site/index.html'), 'w', encoding='utf-8').write(s)
print('site/index.html', len(s))
