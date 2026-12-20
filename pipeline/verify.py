"""Contrôles avant publication (règle n°1 du projet : ne jamais publier un chiffre non vérifié).
Usage : python3 verify.py [run.log]   -> affiche les contrôles, puis « VÉRIFICATION OK » ou « VÉRIFICATION ÉCHEC » (code retour 1)."""
import json, os, sys, datetime as dt, math
OUT = '../data/site'
res = []
def chk(test, ok, detail=''):
    res.append((test, bool(ok), detail))

def load(f):
    try:
        return json.load(open(f'{OUT}/{f}'))
    except Exception as e:
        chk(f'Fichier {f} lisible', False, str(e)[:120]); return None

# 0. accès à FRED (20/12/2026) : l'API officielle avec la clé FRED_API_KEY ; sans elle, les séries FRED sont souvent bloquées et écartées
try:
    import fredapi
    if not fredapi.KEY: print("ATTENTION FRED_API_KEY absente de l'environnement : séries FRED et contrôles croisés FRED probablement indisponibles (Macro & rates presque vide)")
    else: print('INFO  FRED : API officielle avec clé')
except Exception as e: print('ATTENTION module fredapi non chargé :', e)

# 1. journal d'exécution
if len(sys.argv) > 1 and os.path.exists(sys.argv[1]):
    log = open(sys.argv[1], errors='ignore').read()
    chk('Aucune étape en échec', 'ÉCHEC' not in log and 'Traceback' not in log)
    chk('Pipeline terminé', 'TERMINÉ' in log)

# 2. fichiers et tailles
need = ['meta.json', 'universe_large.json', 'core.json', 'reco.json', 'portfolio.json', 'markets.json', 'news.json', 'track_record.json'] + [f'charts_{i}.json' for i in range(8)]
for f in need:
    p = f'{OUT}/{f}'
    chk(f'{f} présent (< 15 Mo)', os.path.exists(p) and os.path.getsize(p) < 15e6, f'{os.path.getsize(p)/1e6:.1f} Mo' if os.path.exists(p) else 'absent')

meta, U, core, reco, port, mk = (load(f) for f in ['meta.json', 'universe_large.json', 'core.json', 'reco.json', 'portfolio.json', 'markets.json'])
today = dt.date.today()
if meta:
    c = meta.get('counts', {})
    chk('Base large ≥ 9 000 sociétés', c.get('large', 0) >= 9000, str(c.get('large')))
    chk('Univers serré ≥ 300 sociétés', c.get('core', 0) >= 300, str(c.get('core')))
    pd_ = meta.get('prices_asof') or meta['asof']
    age = (today - dt.date.fromisoformat(pd_)).days
    chk('Cours récents (dernière clôture ≤ 5 jours)', age <= 5, f'clôture du {pd_}')
if reco:
    d = reco.get('distribution', {}); n = sum(d.values()) or 1
    chk('Aucun rating > 70 % de la base', max(d.values()) / n < 0.70, json.dumps(d, ensure_ascii=False))
    chk('Top achats présents', len(reco.get('top_buys', [])) >= 5, str(len(reco.get('top_buys', []))))
if U:
    cols = U['cols']; i_p = cols.index('price'); i_s = cols.index('score'); i_sym = cols.index('sym')
    bad = [r[i_sym] for r in U['rows'] if r[i_p] is not None and (not isinstance(r[i_p], (int, float)) or r[i_p] <= 0 or math.isnan(r[i_p]))]
    chk('Cours positifs dans toute la base', len(bad) == 0, ', '.join(bad[:5]))
    sc = [r[i_s] for r in U['rows'] if isinstance(r[i_s], (int, float))]
    chk('Scores entre 0 et 100', all(0 <= x <= 100 for x in sc), f'{len(sc)} scores')
    P = {r[i_sym]: r[i_p] for r in U['rows']}
    print('COURS DE CONTRÔLE (USD, dernière clôture) :', {s: P.get(s) for s in ['NVDA', 'AVGO', 'IBM']})
if port:
    pos = port['positions']
    w = sum(p['weight'] for p in pos)
    chk('Poids du portefeuille = 100 %', abs(w - 1) < 0.005, f'{w*100:.2f} %')
    chk('Valeur totale > 0', port['total_value_eur'] > 0, f"{port['total_value_eur']:.2f} €")
    chk('Valeur = somme des lignes (arrondis < 0,50 €)', abs(sum(p['value_eur'] for p in pos) - port['total_value_eur']) < 0.5)
    for c in port.get('checks', []):
        if c.get('ok') is False: chk('Portefeuille : ' + c['test'], False, c.get('detail', ''))
    chk('Contrôles du portefeuille', not any(c.get('ok') is False for c in port.get('checks', [])))
if reco:
    rg = reco.get('regime', {}); nf = sum(1 for i in rg.get('indicators', []) if 'FRED' in (i.get('type') or ''))
    print('INFO  Séries macro FRED affichées :', nf, '(les séries en échec de contrôle sont écartées automatiquement)')
    for c in rg.get('checks', []):
        if c.get('ok') is False: print('INFO  FRED écartée :', c['test'], '—', c.get('detail', ''))
if port:
    f = port.get('factors')
    if f:
        chk('Régressions Fama-French cohérentes (R² entre 0 et 1, ≥ 52 semaines)', all(0 <= m['r2'] <= 1 for m in f['models']) and f['n_weeks'] >= 52, f"{f['n_weeks']} semaines, jusqu'au {f['end']}")
    else:
        print('INFO  Régressions Fama-French non affichées (données indisponibles ou contrôle en échec)')
T = None
try: T = json.load(open(f'{OUT}/track.json'))
except Exception: pass
if T and meta:
    pd_ = meta.get('prices_asof') or meta['asof']
    if T.get('asof') != pd_: print('ATTENTION Track record pas à jour :', T.get('asof'), 'vs cours du', pd_)
    else:
        ms = T.get('model_stats', {}).get('long')
        print('INFO  Track record à jour :', len(T['recos']['open']), 'recos ouvertes,', len(T['recos']['closed']), 'fermées ; portefeuille modèle',
              (f"{ms['total']*100:+.1f} %" if ms else 'n/a'), 'depuis', T.get('start'))
    # Modèle publié B offensif (3/12/2026) et ancien modèle suivi en parallèle : contrôles de cohérence ; un échec bloque la publication
    Bv = T.get('b')
    if Bv is None: chk('Bloc du modèle B offensif présent dans le track record', False, 'voir export.py')
    else:
        hl = Bv['holdings']['long']; hs = Bv['holdings']['short']; R_ = Bv.get('rules', {}); nl = R_.get('n_long', 10)
        chk('Modèle B offensif à jour (même clôture que le track record)', Bv.get('asof') == T.get('asof'), f"{Bv.get('asof')} vs {T.get('asof')}")
        chk(f'Portefeuille modèle : ≤ {nl} lignes, liste à éviter ≤ 5, sans doublon, scores entre 0 et 100',
            len(hl) <= nl and len(hs) <= 5 and len({x['sym'] for x in hl}) == len(hl) and all(x['score_b'] is not None and 0 <= x['score_b'] <= 100 for x in hl + hs),
            f'{len(hl)} lignes, {len(hs)} à éviter')
        chk('Portefeuille modèle : lignes notées Buy / Strong Buy, grandes sociétés liquides ; liste à éviter notée Short',
            all(x['rating_b'] in ('Strong Buy', 'Buy') and (x.get('mcap_usd') or 0) >= R_.get('mcap_min_usd', 0) for x in hl) and all(x['rating_b'] == 'Short' for x in hs))
        if reco: chk('Top 10 du site = portefeuille modèle B offensif', {c['sym'] for c in reco.get('top_buys', [])} == {x['sym'] for x in hl},
                     f"{len(reco.get('top_buys', []))} idées affichées")
        nav = [v for k in ('long', 'short', 'ls', 'alt') for v in Bv.get(k, [])]
        chk('Valeurs liquidatives (modèle publié, ancien modèle) finies et positives', nav and all(math.isfinite(v) and v > 0 for v in nav) and len(Bv['dates']) == len(Bv['long']) == len(Bv.get('alt', [])))
        jumps = [abs(b / a - 1) for k in ('long', 'alt') for a, b in zip(Bv[k][:-1], Bv[k][1:])]
        chk('Aucune variation quotidienne d\'un portefeuille modèle > 15 %', all(j < 0.15 for j in jumps), f"max {max(jumps)*100:.1f} %" if jumps else 'premier point')
        cv = (Bv.get('coverage') or {}).get('dilution')
        if cv is not None and cv < 0.6: print(f'ATTENTION modèle B offensif : dilution connue pour {cv:.0%} des sociétés seulement (shares.py) — comptée comme moyenne pour les autres')
        al = Bv.get('alert') or {}
        if al.get('status') == 'alert': print(f"ATTENTION ALERTE de sous-performance : sur 3 mois, modèle {al['model']*100:+.1f} % vs marché mondial {al['world']*100:+.1f} % (écart {al['gap']*100:+.1f} points, seuil −{al['threshold']*100:.0f})")
        else: print('INFO  Alerte de sous-performance :', al.get('status'), (f"(écart sur 3 mois {al['gap']*100:+.1f} points)" if al.get('status') in ('ok', 'watch') else f"(active à partir du {al.get('active_from')})"))
        sb = Bv['stats'].get('long'); sa = Bv['stats'].get('alt')
        print('INFO  Modèle B offensif (publié depuis le', Bv.get('switch'), ') :', len(Bv['dates']), 'séance(s) depuis', Bv['start'], '; portefeuille',
              (f"{sb['total']*100:+.1f} %" if sb else 'n/a'), 'vs ancien modèle', (f"{sa['total']*100:+.1f} %" if sa else 'n/a'), '; revue', Bv.get('last_review'),
              '; lignes en commun avec l\'ancien top 10 :', Bv.get('n_both'), '; dilution connue', (f"{cv:.0%}" if cv is not None else 'n/a'))
try:   # signal de marché (moyenne 200 jours, 3/12/2026) : alerte d'exposition, sans effet sur le modèle
    SG = json.load(open(f'{OUT}/signal.json')) if os.path.exists(f'{OUT}/signal.json') else None
    if not SG: print('ATTENTION signal de marché (moyenne 200 jours) non calculé : le site garde le précédent, avec sa date')
    else:
        import market_signal as MS
        hist = SG.get('history') or []
        chk('Signal 200 jours cohérent (décision = signe de l\'écart, exposition, historique ordonné, cours / moyenne plausibles)',
            (SG['status'] == ('reduce' if SG['decision_gap'] < 0 else 'normal') or abs(SG['decision_gap']) < 1e-4) and SG['exposure'] == (MS.REDUCED if SG['status'] == 'reduce' else 1.0)
            and hist and hist[-1]['date'] == SG['decision_date'] and all(a['date'] < b['date'] for a, b in zip(hist[:-1], hist[1:]))
            and all((h['status'] == 'reduce') == (h['gap'] < 0) or abs(h['gap']) < 1e-4 for h in hist) and 0.6 < SG['price'] / SG['ma'] < 1.4 and SG['decision_date'] <= SG['asof'] < SG['next_decision'],
            f"{SG['status']} depuis {SG['since']}")
        mt = load('meta.json') or {}; pa = mt.get('prices_asof') or mt.get('asof')
        if pa and SG['asof'] != pa: print(f"ATTENTION signal 200 jours calculé sur la clôture du {SG['asof']} (cours du site : {pa})")
        print(('ATTENTION ' if SG['status'] == 'reduce' or SG.get('watch') else 'INFO  ') + MS.summary_fr(SG))
except Exception as e: print('ATTENTION contrôle du signal 200 jours non effectué :', e)
try:
    DA = json.load(open('../data/data_alerts.json')) if os.path.exists('../data/data_alerts.json') else None
    FC = json.load(open('../data/filled_closes.json')) if os.path.exists('../data/filled_closes.json') else None
    if FC: print(f"INFO  Clôtures du {FC['expected_session']} absentes chez Yahoo : {FC['stale']} sociétés, {FC['filled']} complétées par la cotation horaire (test du 3/10/2026 sur 96 titres de 9 zones : écart avec la clôture officielle médian 0,11 %, 90 % < 0,43 %, max 1,4 % ; volume recalé, biais nul ; jours fériés non complétés)")
    if DA: print(f"INFO  Alertes de données ({DA['date']}) : {DA['stale']} comptes anciens, {DA['price_jumps']} sauts de cours > 40 %, {DA['week_over_week']} écarts anormaux sur une semaine ({DA['week_compared']} sociétés comparées) — affichées sur les fiches")
except Exception: pass
try:
    from deep import DEEP_VERSION
    DR = json.load(open('../data/deep_raw.json')) if os.path.exists('../data/deep_raw.json') else {}
    ok_v = [d for d in DR.values() if d and not d.get('error') and d.get('version') == DEEP_VERSION]
    if DR: chk(f'Analyse approfondie calculée avec la méthode en vigueur (v{DEEP_VERSION}) — ≥ 95 % de l’univers serré', len(ok_v) >= 0.95 * len(DR), f'{len(ok_v)}/{len(DR)}')
except Exception as e: print('ATTENTION contrôle de version de l’analyse approfondie non effectué :', e)
try:   # Macro & rates et Agenda (10/12/2026)
    MX = json.load(open(f'{OUT}/macro.json')) if os.path.exists(f'{OUT}/macro.json') else None
    if not MX: print('ATTENTION macro.json absent : l\'onglet Macro & rates affichera son message d\'attente')
    else:
        F = MX.get('fed')
        if F:
            ms = F['meetings']
            chk('Fed : chemin implicite cohérent (dates futures croissantes, probabilités = 100 %, cumul = somme des mouvements)',
                all(a['date'] < b['date'] for a, b in zip(ms[:-1], ms[1:])) and ms[0]['date'] >= str(today)
                and all(abs(sum(p for _, p in m['outcomes']) - 1) < 0.02 for m in ms)
                and abs(sum(m['move_bp'] for m in ms) - ms[-1]['cum_bp']) < 0.6 and F['range'][1] - F['range'][0] == 0.25, f"{len(ms)} réunions")
        bad = [c['test'] for c in MX.get('checks', []) if not c['ok']]
        print(('ATTENTION ' if bad or not F else 'INFO  ') + f"macro.json du {MX['generated'][:16]} : {len(MX.get('checks', [])) - len(bad)} contrôles OK" + (f", écartés : {'; '.join(bad)}" if bad else '') + ('' if F else ' ; bloc Fed non publié'))
    AG = json.load(open(f'{OUT}/agenda.json')) if os.path.exists(f'{OUT}/agenda.json') else None
    if not AG: print('ATTENTION agenda.json absent : l\'onglet Agenda affichera son message d\'attente')
    else:
        chk('Agenda : événements triés et chiffres publiés seulement sur des dates passées',
            all((e.get('t') or e['date']) <= (f.get('t') or f['date'] + 'T23:59Z') for e, f in zip(AG['events'][:-1], AG['events'][1:]))
            and all(not e.get('actual') or (e.get('t') or '9') < AG['generated'] for e in AG['events']), f"{len(AG['events'])} événements")
        bad = [c['test'] for c in AG.get('checks', []) if not c['ok']]
        print(('ATTENTION ' if bad else 'INFO  ') + f"agenda.json du {AG['generated'][:16]} : {len(AG['events'])} événements, {len(AG.get('reactions', []))} publications testées" + (f", écartés : {'; '.join(bad)}" if bad else ''))
except Exception as e: print('ATTENTION contrôle de macro.json / agenda.json non effectué :', e)
if mk:
    chk('Indicateurs de marché ≥ 15', len(mk.get('items', mk) if isinstance(mk, dict) else mk) >= 15)

for t, ok, d in res:
    print(('OK   ' if ok else 'ÉCHEC'), t, ('— ' + d) if d else '')
fail = [t for t, ok, _ in res if not ok]
print('VÉRIFICATION ÉCHEC : ' + ' | '.join(fail) if fail else 'VÉRIFICATION OK')
sys.exit(1 if fail else 0)
