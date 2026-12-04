"""E-mail hebdomadaire après la revue du modèle publié (demande de Sacha du 3/12/2026) : entrées et sorties du portefeuille modèle,
changements de rating sur les lignes de Sacha, performance de la semaine, alerte de sous-performance sur 3 mois, signal de marché
(moyenne de 200 jours, market_signal.py). Un e-mail court part aussi le jour où ce signal change (décision de fin de mois).
La revue se fait sur la clôture du vendredi ; l'e-mail part avec la mise à jour qui la traite (samedi matin, heure de Dubaï).
L'adresse n'est jamais écrite dans le dépôt (public) : la tâche planifiée la lit dans la variable d'environnement REPORT_EMAIL.
Usage : python3 weekly_email.py build        -> ../data/email/weekly.json si une revue (ou un changement du signal 200 jours) n'a pas encore été envoyée
        python3 weekly_email.py sent <date>  -> note l'envoi (../data/email_log.json, sauvegardé dans l'état)"""
import json, os, sys, html, datetime as dt

D = '../data'; SITE = f'{D}/site'; LOG = f'{D}/email_log.json'; OUT = f'{D}/email/weekly.json'
URL = 'https://claude.ai/artifact/AqdzhVbPMrvdY54EjpsXpx'
MOIS = ['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.']
JOURS = ['lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi', 'dimanche']
RFR = {'Strong Buy': 'Achat fort', 'Buy': 'Achat', 'Hold': 'Conserver', 'Reduce': 'Alléger', 'Sell': 'Vendre', 'Short': 'À éviter', 'Not rated': 'Non noté'}
WHY = {'lost its Buy rating': 'a perdu son rating Achat', 'no longer a large liquid company': "n'est plus une grande société liquide",
       'dropped out of the top': 'est sortie du haut du classement', 'replaced by a higher score': 'remplacée par un meilleur score',
       'left the rated universe': "a quitté l'univers noté en cours de semaine (fonds, taille, liquidité ou qualité des données)",
       'accounting alert': 'alerte comptable en cours de semaine', 'score down': 'score en forte baisse en cours de semaine'}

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

TEST_NOTE = None   # texte d'un bandeau « e-mail de test » (envoi de démonstration uniquement)

# ---------------------------------------------------------------- mise en page HTML (e-mail : tableaux et styles en ligne, 600 px, lisible sur téléphone)
C = {'ink': '#0F172A', 'gold': '#D4A43A', 'bg': '#F2F3F5', 'card': '#FFFFFF', 'line': '#E6E8EC', 'text': '#1F2937', 'muted': '#6B7280',
     'pos': '#13804B', 'neg': '#C2362E', 'warn': '#B9862C'}
CHIP = {'Strong Buy': ('#FFFFFF', '#13804B'), 'Buy': ('#0F6B3D', '#DDF3E6'), 'Hold': ('#4B5563', '#ECEEF2'), 'Reduce': ('#8A5A00', '#FDEFC8'),
        'Sell': ('#A3400F', '#FFE2D3'), 'Short': ('#FFFFFF', '#C2362E'), 'Not rated': ('#6B7280', '#F3F4F6')}
FONT = "font-family:-apple-system,BlinkMacSystemFont,Segoe UI,Roboto,Helvetica,Arial,sans-serif"   # sans apostrophes : les attributs style sont entre apostrophes

def _chip(r):
    fg, bg = CHIP.get(r, CHIP['Not rated'])
    return (f"<span style=\"display:inline-block;padding:3px 9px;border-radius:999px;font-size:12px;font-weight:600;line-height:16px;"
            f"color:{fg};background:{bg};white-space:nowrap\">{html.escape(RFR.get(r, r or '—'))}</span>")

def _pc(x, nd=1):
    """Pourcentage coloré (vert / rouge)."""
    if x is None: return f"<span style='color:{C['muted']}'>—</span>"
    col = C['pos'] if x > 0 else C['neg'] if x < 0 else C['text']
    return f"<span style='color:{col};font-weight:600;white-space:nowrap'>{html.escape(pct(x, nd))}</span>"

def _section(title, inner, sub=''):
    return (f"<tr><td style='padding:22px 20px 4px 20px;{FONT}'>"
            f"<div style='font-size:12px;letter-spacing:.08em;text-transform:uppercase;color:{C['muted']};font-weight:600'>{html.escape(title)}</div>"
            + (f"<div style='font-size:13px;color:{C['muted']};margin-top:2px'>{sub}</div>" if sub else '') +
            f"</td></tr><tr><td style='padding:8px 20px 4px 20px;{FONT}'>{inner}</td></tr>")

def render_html(x):
    e = html.escape; info, nm, dil = x['info'], x['nm'], x['dil']; rev, al, B = x['rev'], x['al'], x['B']
    # bandeau d'alerte
    acol = {'alert': C['neg'], 'watch': C['warn'], 'ok': C['pos']}.get(al.get('status'), C['muted'])
    abg = {'alert': '#FDECEC', 'watch': '#FFF6E0', 'ok': '#E9F6EE'}.get(al.get('status'), '#F3F4F6')
    alab = {'alert': 'ALERTE DE SOUS-PERFORMANCE', 'watch': 'SOUS-PERFORMANCE À SURVEILLER', 'ok': 'PAS D\'ALERTE DE SOUS-PERFORMANCE'}.get(
        al.get('status'), 'ALERTE DE SOUS-PERFORMANCE — PAS ENCORE ACTIVE')
    alert = (f"<tr><td style='padding:18px 20px 0 20px'><table role='presentation' width='100%' cellpadding='0' cellspacing='0' "
             f"style='background:{abg};border-left:4px solid {acol};border-radius:6px'><tr><td style='padding:12px 14px;{FONT}'>"
             f"<div style='font-size:11px;letter-spacing:.08em;font-weight:700;color:{acol}'>{alab}</div>"
             f"<div style='font-size:13px;color:{C['text']};margin-top:4px;line-height:19px'>{e(x['alert_txt'].split(' : ', 1)[-1])}</div>"
             f"</td></tr></table></td></tr>")
    # chiffres clés
    w, s = x['week'], x['since']
    def kpi(lab, val, sub):
        return (f"<td width='33%' valign='top' style='padding:12px 10px;{FONT};border-right:1px solid {C['line']}'>"
                f"<div style='font-size:11px;letter-spacing:.06em;text-transform:uppercase;color:{C['muted']}'>{lab}</div>"
                f"<div style='font-size:22px;margin-top:4px'>{val}</div><div style='font-size:12px;color:{C['muted']};margin-top:2px'>{sub}</div></td>")
    kpis = (f"<table role='presentation' width='100%' cellpadding='0' cellspacing='0' style='border:1px solid {C['line']};border-radius:8px'><tr>"
            + kpi('Modèle · semaine', _pc(w['model']), f"marché mondial {_pc(w['world'])}")
            + kpi('Modèle · depuis le départ', _pc(s['model']), f"marché mondial {_pc(s['world'])}")
            + kpi('Ancien modèle', _pc(s['former']), 'depuis le départ').replace(f"border-right:1px solid {C['line']}'>", "'>", 1)
            + "</tr></table>")
    # mouvements
    def move(sym, kind, sub):
        col, lab = (C['pos'], 'ENTRÉE') if kind == 'in' else (C['neg'], 'SORTIE')
        return (f"<tr><td style='padding:10px 0;border-bottom:1px solid {C['line']};{FONT}'>"
                f"<span style='display:inline-block;font-size:10px;font-weight:700;letter-spacing:.06em;color:#fff;background:{col};"
                f"border-radius:4px;padding:2px 6px;margin-right:8px'>{lab}</span>"
                f"<b style='font-size:14px;color:{C['text']}'>{e(nm(sym))}</b> <span style='color:{C['muted']};font-size:12px'>{e(sym)}</span>"
                f"<div style='font-size:12px;color:{C['muted']};margin-top:4px'>{sub}</div></td></tr>")
    rows = []
    for sym in rev['in']:
        i = info.get(sym, {})
        bits = [f"score {(i.get('score') or 0):.0f}"] + [e(v) for v in (i.get('sector'), i.get('zone')) if v] + [f"actions 12 mois {_pc(dil.get(sym))}"]
        rows.append(move(sym, 'in', ' · '.join(bits)))
    for sym, wy in rev['out']: rows.append(move(sym, 'out', e(why_fr(wy))))
    moves = (f"<table role='presentation' width='100%' cellpadding='0' cellspacing='0'>{''.join(rows)}</table>" if rows else
             f"<div style='font-size:14px;color:{C['text']}'>Aucun mouvement : le portefeuille modèle est inchangé cette semaine.</div>")
    # portefeuille modèle
    prow = []
    for k, sym in enumerate(rev['hold']):
        i = info.get(sym, {}); bg = '#FAFBFC' if k % 2 else C['card']
        prow.append(f"<tr style='background:{bg}'><td style='padding:9px 8px;{FONT};font-size:13px;color:{C['text']}'><b>{e(nm(sym))}</b>"
                    f"<div style='font-size:11px;color:{C['muted']}'>{e(sym)}{(' · ' + e(i.get('sector'))) if i.get('sector') else ''}</div></td>"
                    f"<td style='padding:9px 6px;text-align:right'>{_chip(i.get('rating'))}</td>"
                    f"<td style='padding:9px 6px;{FONT};font-size:13px;text-align:right;color:{C['text']}'>{(i.get('score') or 0):.0f}</td>"
                    f"<td style='padding:9px 8px;{FONT};font-size:13px;text-align:right'>{_pc(dil.get(sym))}</td></tr>")
    th = lambda t, a='right': f"<th style='padding:8px;{FONT};font-size:11px;font-weight:600;color:{C['muted']};text-align:{a};border-bottom:1px solid {C['line']}'>{t}</th>"
    port = (f"<table role='presentation' width='100%' cellpadding='0' cellspacing='0' style='border:1px solid {C['line']};border-radius:8px;border-collapse:separate'>"
            f"<tr>{th('Société', 'left')}{th('Rating')}{th('Score')}{th('Actions 12 m')}</tr>{''.join(prow)}</table>")
    # tes lignes
    ch = [f"<tr><td style='padding:8px 0;border-bottom:1px solid {C['line']};{FONT};font-size:14px;color:{C['text']}'><b>{e(nm(sym))}</b>"
          f"<div style='margin-top:5px'>{_chip(a)} <span style='color:{C['muted']}'>&nbsp;→&nbsp;</span> {_chip(b)}</div></td></tr>" for sym, a, b in x['changes']]
    mine = (f"<table role='presentation' width='100%' cellpadding='0' cellspacing='0'>{''.join(ch)}</table>" if ch else
            f"<div style='font-size:14px;color:{C['text']}'>{'Aucun changement de rating depuis la revue précédente.' if x['prev'] else 'Première revue : pas encore de comparaison.'}</div>")
    if x['flagged']:
        mine += (f"<div style='font-size:13px;color:{C['muted']};margin:14px 0 6px'>À surveiller (Alléger / Vendre / À éviter)</div><div>"
                 + ' '.join(f"<span style='display:inline-block;margin:0 6px 6px 0;{FONT};font-size:13px;color:{C['text']}'>{e(nm(sym))} {_chip(r)}</span>" for sym, r in x['flagged'])
                 + "</div>")
    for ev in x['events']:
        mine += f"<div style='font-size:12px;color:{C['muted']};margin-top:6px;{FONT}'>En cours de semaine — {e(nm(ev['sym']))} : {_chip(ev['from'])} → {_chip(ev['to'])}</div>"
    nxt = fdate(B['next_review']) if B.get('next_review') else '—'
    test = x.get('test_note')
    return (f"<!doctype html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'></head>"
            f"<body style='margin:0;padding:0;background:{C['bg']}'>"
            f"<table role='presentation' width='100%' cellpadding='0' cellspacing='0' style='background:{C['bg']}'><tr><td align='center' style='padding:16px 4px'>"
            f"<table role='presentation' width='100%' cellpadding='0' cellspacing='0' style='max-width:600px;background:{C['card']};border-radius:12px;overflow:hidden'>"
            + (f"<tr><td style='padding:10px 20px;background:#FFF4D6;{FONT};font-size:13px;color:#7A5A00'><b>E-mail de test.</b> {e(test)}</td></tr>" if test else '') +
            f"<tr><td style='background:{C['ink']};padding:24px 20px;{FONT}'>"
            f"<div style='font-size:11px;letter-spacing:.12em;color:#9CA3AF;text-transform:uppercase'>Revue hebdomadaire · modèle B offensif</div>"
            f"<div style='font-size:26px;font-weight:800;color:#FFFFFF;margin-top:6px'>Sacha's <span style='color:{C['gold']}'>Portfolio</span></div>"
            f"<div style='font-size:14px;color:#D1D5DB;margin-top:6px'>Clôture du {e(fdate(rev['date']))}</div></td></tr>"
            + x.get('sig_row', '') + alert +
            f"<tr><td style='padding:18px 20px 0 20px'>{kpis}</td></tr>"
            + _section('Mouvements de la semaine', moves, f"{len(rev['in'])} entrée{'s' if len(rev['in']) > 1 else ''} · {len(rev['out'])} sortie{'s' if len(rev['out']) > 1 else ''}")
            + _section(f"Portefeuille modèle · {len(rev['hold'])} lignes à poids égal", port)
            + _section('Tes lignes', mine)
            + f"<tr><td align='center' style='padding:26px 20px 8px 20px'><table role='presentation' cellpadding='0' cellspacing='0'><tr>"
              f"<td style='background:{C['gold']};border-radius:8px'><a href='{URL}' style='display:inline-block;padding:12px 26px;{FONT};font-size:15px;"
              f"font-weight:700;color:{C['ink']};text-decoration:none'>Ouvrir le site →</a></td></tr></table>"
              f"<div style='{FONT};font-size:12px;color:{C['muted']};margin-top:10px'>Prochaine revue : {e(nxt)} (clôture)</div></td></tr>"
            + f"<tr><td style='padding:18px 20px 24px 20px;{FONT};font-size:11px;line-height:16px;color:#9CA3AF;border-top:1px solid {C['line']}'>"
              f"Performances en dollars, frais compris. Message automatique du site Sacha's Portfolio : information, pas un conseil en investissement personnalisé.</td></tr>"
            + "</table></td></tr></table></body></html>")


# ---------------------------------------------------------------- signal de marché : moyenne de 200 jours (3/12/2026, market_signal.py)
def ecart(x):
    if x is None: return '—'
    return f"{abs(x) * 100:.1f} %".replace('.', ',') + (' au-dessus de sa moyenne' if x >= 0 else ' sous sa moyenne')

SIG_WHY = ("Pourquoi : sur les données US sans biais 1963-2026, cette règle a ramené la pire baisse du modèle de −55 % à −33 % et sa pire année "
           "de −48 % à −26 %, pour environ 0,8 point de rendement en moins par an (elle coûte surtout lors des fausses alertes, comme en 2018-19). "
           "Le portefeuille modèle du site reste investi à 100 % : ce signal concerne ton exposition réelle.")

def signal_due(SIG):
    """Clé d'un changement de signal pas encore envoyé (décision prise après la mise en service), sinon None."""
    if not SIG or not SIG.get('changed') or SIG['decision_date'] <= SIG.get('live', ''): return None
    k = 'signal:' + SIG['decision_date']
    return None if k in sent_dates() else k

def signal_text(SIG):
    """(niveau reduce / watch / ok, titre, texte) en français."""
    nm, dd, nx = SIG['index_name'], fdate(SIG['decision_date']), fdate(SIG['next_decision'])
    g, gd, wg = SIG['gap'], SIG['decision_gap'], (SIG.get('world') or {}).get('gap')
    new = SIG.get('changed') and SIG['decision_date'] > SIG.get('live', '')
    if SIG['status'] == 'reduce':
        lvl = 'reduce'
        title = "SIGNAL DE MARCHÉ : RÉDUIRE L'EXPOSITION À 50 %" if new else f"SIGNAL DE MARCHÉ : EXPOSITION RÉDUITE (50 %) DEPUIS LE {fdate(SIG['since']).upper()}"
        txt = (f"Le {nm} a terminé le mois {ecart(gd)} des 200 dernières séances (clôture du {dd}). La règle conseille de garder environ la moitié "
               f"du portefeuille en actions et le reste en liquidités, jusqu'à ce que le {nm} termine un mois au-dessus de sa moyenne. Prochaine décision : {nx}.")
        if g >= 0: txt += f" Le {nm} est repassé au-dessus : s'il y est encore à la clôture du {nx}, le signal reviendra à 100 %."
    else:
        lvl = 'watch' if (g < 0 or SIG.get('near')) else 'ok'
        title = ("SIGNAL DE MARCHÉ : RETOUR À L'EXPOSITION NORMALE (100 %)" if new else
                 "SIGNAL DE MARCHÉ : EXPOSITION NORMALE (100 %)" + (' — À SURVEILLER' if g < 0 else ' — PROCHE DE LA LIGNE' if SIG.get('near') else ''))
        txt = (f"Le {nm} a terminé le mois {ecart(gd)} des 200 dernières séances (clôture du {dd})" +
               (" : la règle repasse à 100 % en actions." if new else " : exposition normale conseillée.") + f" Prochaine décision : {nx}.")
        if g < 0: txt += f" À surveiller : s'il est encore sous sa moyenne à la clôture du {nx}, le signal passera à 50 % en actions."
        elif SIG.get('near'): txt += " Il en est tout près : un changement reste possible à la prochaine décision."
    txt += f" Dernière clôture ({fdate(SIG['asof'])}) : {nm} {ecart(g)}, marché mondial {ecart(wg)} (pour information)."
    return lvl, title, txt

def _signal_row(SIG):
    if not SIG: return ''
    lvl, title, txt = signal_text(SIG)
    col = {'reduce': C['neg'], 'watch': C['warn'], 'ok': C['pos']}[lvl]; bg = {'reduce': '#FDECEC', 'watch': '#FFF6E0', 'ok': '#E9F6EE'}[lvl]
    return (f"<tr><td style='padding:18px 20px 0 20px'><table role='presentation' width='100%' cellpadding='0' cellspacing='0' "
            f"style='background:{bg};border-left:4px solid {col};border-radius:6px'><tr><td style='padding:12px 14px;{FONT}'>"
            f"<div style='font-size:11px;letter-spacing:.08em;font-weight:700;color:{col}'>{html.escape(title)}</div>"
            f"<div style='font-size:13px;color:{C['text']};margin-top:4px;line-height:19px'>{html.escape(txt)}</div></td></tr></table></td></tr>")

def build_signal(SIG, key):
    """E-mail court envoyé le jour où le signal change (décision de fin de mois), si aucune revue n'est envoyée ce jour-là."""
    lvl, title, txt = signal_text(SIG); dd = fdate(SIG['decision_date'])
    subject = (f"Portfolio — SIGNAL DE MARCHÉ : réduire l'exposition à 50 % (clôture du {dd})" if SIG['status'] == 'reduce'
               else f"Portfolio — signal de marché : retour à l'exposition normale (clôture du {dd})")
    hist = SIG.get('history', [])[-6:]
    body = "\n".join([title, "", txt, "", SIG_WHY, "", "DERNIÈRES DÉCISIONS (fin de mois)"] +
                     [f"  {fdate(h['date'])} : {SIG['index_name']} {ecart(h['gap'])} → {'50 %' if h['status'] == 'reduce' else '100 %'}" for h in hist] +
                     ["", f"Site : {URL}", "", "Message automatique du site Sacha's Portfolio — information, pas un conseil en investissement personnalisé."])
    e = html.escape
    rows = ''.join(f"<tr><td style='padding:7px 8px;{FONT};font-size:13px;color:{C['text']};border-bottom:1px solid {C['line']}'>{e(fdate(h['date']))}</td>"
                   f"<td style='padding:7px 8px;{FONT};font-size:13px;text-align:right;border-bottom:1px solid {C['line']}'>{_pc(h['gap'])}</td>"
                   f"<td style='padding:7px 8px;{FONT};font-size:13px;text-align:right;font-weight:600;border-bottom:1px solid {C['line']};"
                   f"color:{C['neg'] if h['status'] == 'reduce' else C['pos']}'>{'50 %' if h['status'] == 'reduce' else '100 %'}</td></tr>" for h in hist)
    th = lambda t, a='right': f"<th style='padding:8px;{FONT};font-size:11px;font-weight:600;color:{C['muted']};text-align:{a};border-bottom:1px solid {C['line']}'>{t}</th>"
    table = (f"<table role='presentation' width='100%' cellpadding='0' cellspacing='0' style='border:1px solid {C['line']};border-radius:8px;border-collapse:separate'>"
             f"<tr>{th('Fin de mois', 'left')}{th(e(SIG['index_name']) + ' vs moyenne 200 j')}{th('Exposition')}</tr>{rows}</table>")
    test = TEST_NOTE
    H = (f"<!doctype html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'></head>"
         f"<body style='margin:0;padding:0;background:{C['bg']}'>"
         f"<table role='presentation' width='100%' cellpadding='0' cellspacing='0' style='background:{C['bg']}'><tr><td align='center' style='padding:16px 4px'>"
         f"<table role='presentation' width='100%' cellpadding='0' cellspacing='0' style='max-width:600px;background:{C['card']};border-radius:12px;overflow:hidden'>"
         + (f"<tr><td style='padding:10px 20px;background:#FFF4D6;{FONT};font-size:13px;color:#7A5A00'><b>E-mail de test.</b> {e(test)}</td></tr>" if test else '') +
         f"<tr><td style='background:{C['ink']};padding:24px 20px;{FONT}'>"
         f"<div style='font-size:11px;letter-spacing:.12em;color:#9CA3AF;text-transform:uppercase'>Signal de marché · moyenne de 200 jours</div>"
         f"<div style='font-size:26px;font-weight:800;color:#FFFFFF;margin-top:6px'>Sacha's <span style='color:{C['gold']}'>Portfolio</span></div>"
         f"<div style='font-size:14px;color:#D1D5DB;margin-top:6px'>Décision de fin de mois · clôture du {e(dd)}</div></td></tr>"
         + _signal_row(SIG)
         + _section('Dernières décisions', table)
         + f"<tr><td style='padding:14px 20px 0 20px;{FONT};font-size:12px;line-height:18px;color:{C['muted']}'>{e(SIG_WHY)}</td></tr>"
         + f"<tr><td align='center' style='padding:22px 20px 8px 20px'><table role='presentation' cellpadding='0' cellspacing='0'><tr>"
           f"<td style='background:{C['gold']};border-radius:8px'><a href='{URL}' style='display:inline-block;padding:12px 26px;{FONT};font-size:15px;"
           f"font-weight:700;color:{C['ink']};text-decoration:none'>Ouvrir le site →</a></td></tr></table></td></tr>"
         + f"<tr><td style='padding:18px 20px 24px 20px;{FONT};font-size:11px;line-height:16px;color:#9CA3AF;border-top:1px solid {C['line']}'>"
           f"Message automatique du site Sacha's Portfolio : information, pas un conseil en investissement personnalisé.</td></tr>"
         + "</table></td></tr></table></body></html>")
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    msg = {'review_date': key, 'signal_key': key, 'subject': subject, 'body': body, 'html': H}
    json.dump(msg, open(OUT, 'w'), ensure_ascii=False, indent=1)
    return msg

def build_weekly(SIG=None):
    T = load(f'{SITE}/track.json'); U = load(f'{SITE}/universe_large.json')
    if not T or not T.get('b'): return None, "pas de bloc du modèle publié dans track.json"
    B = T['b']; rl = B.get('review_log') or []
    if not rl or B.get('last_review') != B.get('asof') or rl[-1]['date'] != B.get('last_review'):
        return None, f"pas de revue sur la dernière clôture ({B.get('asof')}) — prochaine revue le {B.get('next_review')}"
    rev = dict(rl[-1]); prev = rl[-2] if len(rl) > 1 else None
    # sorties entre deux revues (ligne devenue inéligible, alerte comptable…) : absentes du journal de la revue, ajoutées ici avec leur raison
    if prev:
        known = set(rev['hold']) | {o[0] for o in rev['out']}
        evw = {e['sym']: e['why'] for e in (B.get('events') or []) if e['date'] > prev['date']}
        rev['out'] = list(rev['out']) + [[x, evw.get(x, 'replaced by a higher score')] for x in prev['hold'] if x not in known]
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
    sk = signal_due(SIG)
    if SIG and SIG['status'] == 'reduce': subject += " — SIGNAL MARCHÉ : exposition 50 %"
    elif sk: subject += " — signal marché : retour à 100 %"
    # --- texte brut
    L = [f"Revue hebdomadaire du modèle B offensif — clôture du {fdate(rev['date'])}", ""]
    if SIG: L += list(signal_text(SIG)[1:]) + [""]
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
    # --- HTML (mise en page aux couleurs du site)
    H = render_html({'info': info, 'nm': nm, 'dil': dil, 'rev': rev, 'prev': prev, 'al': al, 'B': B, 'alert_txt': alert_txt, 'week': week,
                     'since': since, 'changes': changes, 'flagged': flagged, 'events': events, 'test_note': TEST_NOTE, 'sig_row': _signal_row(SIG)})
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    msg = {'review_date': rev['date'], 'signal_key': sk, 'subject': subject, 'body': body, 'html': H}
    json.dump(msg, open(OUT, 'w'), ensure_ascii=False, indent=1)
    return msg, None

def build():
    SIG = load(f'{SITE}/signal.json')
    msg, why = build_weekly(SIG)
    if msg: return msg, None
    k = signal_due(SIG)
    if k: return build_signal(SIG, k), None
    return None, why

if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'sent':
        d = sys.argv[2]; S = load(LOG, {}) or {}; S.setdefault('sent', [])
        sk = (load(OUT, {}) or {}).get('signal_key')   # changement du signal 200 jours inclus dans cet e-mail
        for k in (d, sk):
            if k and k not in S['sent']: S['sent'].append(k)
        S['sent'] = S['sent'][-104:]; json.dump(S, open(LOG, 'w')); print('envoi noté pour la revue du', d)
    else:
        if os.path.exists(OUT): os.remove(OUT)
        msg, why = build()
        if msg: print(f"E-MAIL À ENVOYER : revue du {msg['review_date']} — sujet « {msg['subject']} » — fichier {os.path.abspath(OUT)}")
        else: print('PAS D\'E-MAIL :', why)
