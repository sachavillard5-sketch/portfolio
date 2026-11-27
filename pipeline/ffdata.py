"""Bibliothèque de Kenneth French (Dartmouth) — fichiers à plusieurs sections (portefeuilles sectoriels, portefeuilles B/M, facteurs).
Sert au top-down (niveaux 1 et 2) : valorisation du marché et des secteurs US depuis 1926, écart de valorisation value / growth.
Sections lues par leur titre ; valeurs -99.99 / -999 = manquantes ; rendements et B/M publiés en pourcentage ou en ratio selon la section."""
import io, zipfile, time, requests
import numpy as np, pandas as pd

BASE = 'https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/'

def fetch(name, tries=3):
    for a in range(tries):
        try:
            r = requests.get(BASE + name, timeout=120); r.raise_for_status()
            z = zipfile.ZipFile(io.BytesIO(r.content)); return z.read(z.namelist()[0]).decode('latin-1')
        except Exception:
            time.sleep(5 * (a + 1))
    return None

def sections(txt):
    """{titre de section: DataFrame} ; index = période (AAAAMM -> fin de mois, AAAA -> année)."""
    out, title, cols, rows = {}, None, None, []
    def flush():
        if title and cols and rows:
            d = pd.DataFrame(rows, columns=['k'] + cols).set_index('k')
            d = d.replace([-99.99, -999.0], np.nan)
            out[title] = d
    for line in txt.splitlines():
        p = [x.strip() for x in line.split(',')]
        s = line.strip()
        if not s: continue
        if p[0] == '' and len(p) > 2 and any(p[1:]):          # ligne d'en-tête des colonnes
            cols = p[1:]; rows = []; continue
        if p[0].isdigit() and cols and len(p) == len(cols) + 1:
            try: rows.append([p[0]] + [float(x) if x not in ('', '.') else np.nan for x in p[1:]])
            except ValueError: pass
            continue
        if not p[0].isdigit():                                   # titre d'une nouvelle section
            flush(); title, cols, rows = s.split(',')[0].strip(), None, []
    flush()
    for k, d in out.items():
        idx = pd.Index(d.index.astype(str)); L = set(len(x) for x in idx)
        if L == {6}: d.index = pd.to_datetime(idx, format='%Y%m') + pd.offsets.MonthEnd(0)
        elif L == {4}: d.index = idx.astype(int)
    return out

def industries12():
    """Rendements mensuels pondérés (décimaux), taille (nb de sociétés x taille moyenne, M$), B/M annuel (somme BE / somme ME)."""
    S = sections(fetch('12_Industry_Portfolios_CSV.zip'))
    ret = S['Average Value Weighted Returns -- Monthly'] / 100
    me = S['Number of Firms in Portfolios'] * S['Average Firm Size']
    bm = S['Sum of BE / Sum of ME']
    return ret, me, bm

def bm_deciles():
    """Portefeuilles triés sur BE/ME : rendements mensuels VW (décimaux) et BE/ME moyen pondéré (annuel) par décile."""
    S = sections(fetch('Portfolios_Formed_on_BE-ME_CSV.zip'))
    ret = S['Value Weight Returns -- Monthly'] / 100
    bm = S['Value Weight Average of BE / ME']
    return ret, bm

def factors_monthly():
    S = sections(fetch('F-F_Research_Data_Factors_CSV.zip'))
    k = [k for k in S if isinstance(S[k].index, pd.DatetimeIndex)][0]
    return S[k] / 100
