"""E-mail hebdomadaire après la revue du modèle publié (demande de Sacha du 3/12/2026) : entrées et sorties du portefeuille modèle,
changements de rating sur les lignes de Sacha, performance de la semaine, alerte de sous-performance sur 3 mois.
La revue se fait sur la clôture du vendredi ; l'e-mail part avec la mise à jour qui la traite (samedi matin, heure de Dubaï).
L'adresse n'est jamais écrite dans le dépôt (public) : la tâche planifiée la lit dans la variable d'environnement REPORT_EMAIL.
Usage : python3 weekly_email.py build        -> ../data/email/weekly.json si une revue a eu lieu et n'a pas encore été envoyée
        python3 weekly_email.py sent <date>  -> note l'envoi (../data/email_log.json, sauvegardé dans l'état)"""
import json, os, sys, html, datetime as dt

D = '../data'; SITE = f'{D}/site'; LOG = f'{D}/email_log.json'; OUT = f'{D}/email/weekly.json'
URL = 'https://claude.ai/artifact/AqdzhVbPMrvdY54EjpsXpx'
MOIS = ['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.']
JOURS = ['lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi', 'dimanche']
RFR = {'Strong Buy': 'Achat fort', 'Buy': 'Achat', 'Hold': 'Conserver', 'Reduce': 'Alléger', 'Sell': 'Vendre', 'Short': 'À éviter', 'Not rated': 'Non noté'}
WHY = {'lost its Buy rating': 'a perdu son rating Achat', 'no longer a large liquid company': "n'est plus une grande société liquide",
       'dropped out of the top': 'est sortie du haut du classement', 'replaced by a higher score': 'remplacée par un meilleur score'}

def fdate(s):
    d = dt.date.fromisoformat(s); return f'{JOURS[d.weekday()]} {d.day} {MOIS[d.month - 1]} {d.year}'

def pct(x, nd=1): return '—' if x is None else f'{x * 100:+.{nd}f} %'.replace('.', ',')

def why_fr(w):
    for k, v in WHY.items():
        if w.startswith(k):
            if k == 'lost its Buy rating' and '(now ' in w: return f"{v} (désormais {RFR.get(w.split('(now ')[1].rstrip(')'), w)})"
            return v
    return w

def load(p, default=None):
    try: return json.load(open(p))
    except Exception: return default

def sent_dates(): return set((load(LOG, {}) or {}).get('sent', []))

def build():
    T = load(f'{SITE}/track.json'); U = load(f'{SITE}/universe_large.json')
    if not T or not T.get('b'): return None, "pas de bloc du modèle publié dans track.json"
    B = T['b']; rl = B.get('review_log') or []
    if not rl or B.get('last_review') != B.get('asof') or rl[-1]['date'] != B.get('last_review'):
        return None, f"pas de revue sur la dernière clôture ({B.get('asof')}) — prochaine revue le {B.get('next_review')}"
    rev = rl[-1]; prev = rl[-2] if len(rl) > 1 else None
    if rev['date'] in sent_dates(): return None, f"revue du {rev['date']} déjà envoyée"
    info = {}
    if U:
        c = U['cols']; i = {k: c.index(k) for k in ('sym', 'name', 'rating', 'score', 'sector', 'zone', 'mcap_usd', 'dilution_12m') if k in c}
        for r in U['rows']: info[r[i['sym']]] = {k: r[j] for k, j in i.items()}
    nm = lambda s: (info.get(s) or {}).get('name') or s
    dil = B.get('dilution') or {}
    # performance : depuis la revue précédente et depuis le départ
    dates = B['dates']; k0 = dates.index(prev['date']) if prev and prev['date'] in dates else 0
    w = (B.get('ref') or {}).get('ACWI'); alt = B.get('alt')
    week = {'model': B['long'][-1] / B['long'][k0] - 1 if len(dates) > 1 else None,
            'world': (w[-1] / w[k0] - 1) if w and len(dates) > 1 else None, 'former': (alt[-1] / alt[k0] - 1) if alt and len(dates) > 1 else None}
    st = B.get('stats') or {}; tot = lambda k: (st.get(k) or {}).get('total')
    since = {'model': tot('long'), 'world': tot('ACWI'), 'universe': tot('UNIV'), 'former': tot('alt')}
    # changements de rating sur les lignes de Sacha
    port_now = rev.get('port') or {}; port_prev = (prev or {}).get('port') or {}
    changes = [(s, port_prev[s], r) for s, r in port_now.items() if s in port_prev and port_prev[s] != r]
    flagged = [(s, r) for s, r in port_now.items() if r in ('Reduce', 'Sell', 'Short')]
    events = [e for e in (B.get('events') or []) if (not prev or e['date'] > prev['date']) and (e['sym'] in port_now or e['sym'] in rev['hold'])]
    al = B.get('alert') or {}
    if al.get('status') == 'waiting':
        alert_txt = f"Alerte de sous-performance : pas encore active (3 mois d'historique nécessaires, à partir du {fdate(al['active_from'])})" if al.get('active_from') else "Alerte de sous-performance : pas encore active"
    else:
        lab = {'ok': 'pas d\'alerte', 'watch': 'à surveiller', 'alert': 'ALERTE'}[al['status']]
        alert_txt = (f"Alerte de sous-performance ({lab}) : sur 3 mois, modèle {pct(al['model'])} contre {pct(al['world'])} pour le marché mondial, "
                     f"soit un écart de {pct(al['gap'])} (seuil d'alerte −{al['threshold'] * 100:.0f} points)")
    n_in, n_out = len(rev['in']), len(rev['out'])
    subject = (f"Portfolio — revue du {fdate(rev['date'])} : {n_in} entrée{'s' if n_in > 1 else ''}, {n_out} sortie{'s' if n_out > 1 else ''}"
               + (" — ALERTE sous-performance" if al.get('status') == 'alert' else ""))
    # --- texte brut
    L = [f"Revue hebdomadaire du modèle B offensif — clôture du {fdate(rev['date'])}", ""]
    L.append("ENTRÉES DANS LE PORTEFEUILLE MODÈLE" if rev['in'] else "ENTRÉES : aucune")
    for s in rev['in']:
        x = info.get(s, {}); parts = [f"score {x.get('score', 0) or 0:.0f}"] + [v for v in (x.get('sector'), x.get('zone')) if v] + [f"actions sur 12 mois {pct(dil.get(s))}"]
        L.append(f"  + {nm(s)} ({s}) — " + ", ".join(parts))
    L.append("SORTIES" if rev['out'] else "SORTIES : aucune")
    for s, wy in rev['out']: L.append(f"  − {nm(s)} ({s}) — {why_fr(wy)}")
    L += ["", f"PORTEFEUILLE MODÈLE ({len(rev['hold'])} lignes à poids égal)"]
    for s in rev['hold']:
        x = info.get(s, {}); L.append(f"  • {nm(s)} ({s}) — {RFR.get(x.get('rating'), x.get('rating'))}, score {x.get('score', 0) or 0:.0f}")
    L += ["", "TES LIGNES"]
    if changes: L += [f"  {nm(s)} ({s}) : {RFR.get(a, a)} → {RFR.get(b, b)}" for s, a, b in changes]
    else: L.append("  Aucun changement de rating depuis la revue précédente." if prev else "  Première revue : pas de comparaison possible.")
    if flagged: L.append("  Notées Alléger / Vendre / À éviter : " + ", ".join(f"{nm(s)} ({RFR.get(r, r)})" for s, r in flagged))
    for e in events: L.append(f"  Changement en cours de semaine — {nm(e['sym'])} : {RFR.get(e['from'], e['from'])} → {RFR.get(e['to'], e['to'])} ({e['why']})")
    L += ["", "PERFORMANCE (en dollars, frais compris)",
          f"  Depuis la revue précédente : modèle {pct(week['model'])}, marché mondial {pct(week['world'])}, ancien modèle {pct(week['former'])}",
          f"  Depuis le départ ({fdate(B['start'])}) : modèle {pct(since['model'])}, marché mondial {pct(since['world'])}, univers {pct(since['universe'])}, ancien modèle {pct(since['former'])}",
          "", alert_txt, "", f"Prochaine revue : {fdate(B['next_review'])} (clôture)." if B.get('next_review') else "",
          f"Site : {URL}", "", "Message automatique du site Sacha's Portfolio — information, pas un conseil en investissement personnalisé."]
    body = "\n".join(L)
    # --- HTML
    e = html.escape
    li = lambda xs: "<ul>" + "".join(f"<li>{x}</li>" for x in xs) + "</ul>" if xs else "<p>Aucune.</p>"
    color = {'alert': '#C2362E', 'watch': '#B9862C', 'ok': '#13804B', 'waiting': '#6B7280'}.get(al.get('status'), '#6B7280')
    H = [f"<h2 style='font-family:sans-serif'>Revue du modèle B offensif — clôture du {e(fdate(rev['date']))}</h2>",
         f"<p style='font-family:sans-serif;color:{color}'><b>{e(alert_txt)}</b></p>",
         "<h3 style='font-family:sans-serif'>Entrées</h3>" + li([f"<b>{e(nm(s))}</b> ({e(s)}) — " + e(", ".join([f"score {(info.get(s, {}).get('score') or 0):.0f}"] + [v for v in (info.get(s, {}).get('sector'),) if v] + [f"actions 12 mois {pct(dil.get(s))}"])) for s in rev['in']]),
         "<h3 style='font-family:sans-serif'>Sorties</h3>" + li([f"<b>{e(nm(s))}</b> ({e(s)}) — {e(why_fr(wy))}" for s, wy in rev['out']]),
         f"<h3 style='font-family:sans-serif'>Portefeuille modèle ({len(rev['hold'])} lignes à poids égal)</h3>" + li([f"{e(nm(s))} ({e(s)}) — {e(RFR.get(info.get(s, {}).get('rating'), ''))}" for s in rev['hold']]),
         "<h3 style='font-family:sans-serif'>Tes lignes</h3>" + li([f"<b>{e(nm(s))}</b> : {e(RFR.get(a, a))} → {e(RFR.get(b, b))}" for s, a, b in changes] or
                                                               [e("Aucun changement de rating depuis la revue précédente." if prev else "Première revue : pas de comparaison possible.")])
         + (f"<p style='font-family:sans-serif'>Notées Alléger / Vendre / À éviter : {e(', '.join(f'{nm(s)} ({RFR.get(r, r)})' for s, r in flagged))}</p>" if flagged else ""),
         "<h3 style='font-family:sans-serif'>Performance (dollars, frais compris)</h3>"
         + li([e(f"Depuis la revue précédente : modèle {pct(week['model'])}, marché mondial {pct(week['world'])}, ancien modèle {pct(week['former'])}"),
               e(f"Depuis le départ ({fdate(B['start'])}) : modèle {pct(since['model'])}, marché mondial {pct(since['world'])}, univers {pct(since['universe'])}, ancien modèle {pct(since['former'])}")]),
         f"<p style='font-family:sans-serif'><a href='{URL}'>Ouvrir le site</a> · prochaine revue : {e(fdate(B['next_review'])) if B.get('next_review') else '—'}</p>",
         "<p style='font-family:sans-serif;color:#6B7280;font-size:12px'>Message automatique du site Sacha's Portfolio — information, pas un conseil en investissement personnalisé.</p>"]
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    msg = {'review_date': rev['date'], 'subject': subject, 'body': body, 'html': "\n".join(H)}
    json.dump(msg, open(OUT, 'w'), ensure_ascii=False, indent=1)
    return msg, None

if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'sent':
        d = sys.argv[2]; S = load(LOG, {}) or {}; S.setdefault('sent', [])
        if d not in S['sent']: S['sent'].append(d)
        S['sent'] = S['sent'][-104:]; json.dump(S, open(LOG, 'w')); print('envoi noté pour la revue du', d)
    else:
        if os.path.exists(OUT): os.remove(OUT)
        msg, why = build()
        if msg: print(f"E-MAIL À ENVOYER : revue du {msg['review_date']} — sujet « {msg['subject']} » — fichier {os.path.abspath(OUT)}")
        else: print('PAS D\'E-MAIL :', why)
