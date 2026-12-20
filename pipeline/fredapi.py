"""Accès commun à FRED (Réserve fédérale de St. Louis) pour tout le pipeline (20/12/2026).

Depuis la nuit du 19 au 20/12/2026, fred.stlouisfed.org/graph/fredgraph.csv refuse nos téléchargements automatiques
(403 « Access Denied » de sa protection anti-robots). La voie officielle pour les programmes est l'API FRED
(api.stlouisfed.org) avec une clé gratuite, lue dans la variable d'environnement FRED_API_KEY : Sacha la saisit lui-même dans
les réglages de l'environnement. Elle n'est jamais écrite dans un fichier, un journal, un message d'erreur ou une page publiée
(l'API la veut dans l'adresse : les erreurs levées ici ne contiennent donc jamais l'adresse appelée).
Sans clé, repli sur fredgraph.csv (souvent bloqué : les séries en échec sont alors écartées par les scripts, comme avant).
Limite de l'API : 120 requêtes par minute ; les appels sont espacés d'au moins 0,55 s dans chaque processus."""
import io, os, time, threading
import requests, pandas as pd

KEY = os.environ.get('FRED_API_KEY', '').strip()
API = 'https://api.stlouisfed.org/fred'
_lock, _last = threading.Lock(), [0.0]


class FredError(Exception):
    """Erreur FRED dont le message ne contient ni l'adresse ni la clé."""


def mode():
    return 'API FRED (clé)' if KEY else 'fredgraph.csv sans clé (souvent bloqué depuis le 20/12/2026)'


def _wait():
    with _lock:
        d = time.time() - _last[0]
        if d < 0.55: time.sleep(0.55 - d)
        _last[0] = time.time()


def _api(path, params, tries=3):
    p = dict(params, api_key=KEY, file_type='json')
    err = 'no answer'
    for a in range(tries):
        _wait()
        try:
            r = requests.get(f'{API}/{path}', params=p, timeout=(10, 60))
        except requests.RequestException as e:
            err = type(e).__name__; time.sleep(3 * (a + 1)); continue
        if r.status_code == 200:
            return r.json()
        try: msg = str(r.json().get('error_message', ''))[:120]
        except Exception: msg = ''
        err = f'HTTP {r.status_code} {msg}'.replace(KEY, '***') if KEY else f'HTTP {r.status_code} {msg}'
        if r.status_code in (400, 401, 403, 404): break   # clé refusée ou série inconnue : inutile de réessayer
        time.sleep(5 * (a + 1))                            # 429 (limite) ou 5xx : on réessaie
    raise FredError(f'FRED API {path}: {err}')


def series(sid, start=None):
    """Observations d'une série -> pd.Series (index = date, valeurs float, valeurs manquantes retirées, ordre chronologique)."""
    if KEY:
        prm = {'series_id': sid}
        if start: prm['observation_start'] = str(start)[:10]
        obs = _api('series/observations', prm).get('observations', [])
        s = pd.Series([pd.to_numeric(o.get('value'), errors='coerce') for o in obs],
                      index=pd.to_datetime([o.get('date') for o in obs]), dtype=float)
        return s.dropna().sort_index()
    _wait()
    try:
        r = requests.get(f'https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}' + (f'&cosd={str(start)[:10]}' if start else ''), timeout=(10, 60))
    except requests.RequestException as e:
        raise FredError(f'FRED {sid}: {type(e).__name__} (fredgraph, no API key)')
    if r.status_code != 200:
        raise FredError(f'FRED {sid}: HTTP {r.status_code} (fredgraph, no API key)')
    d = pd.read_csv(io.StringIO(r.text)); d.columns = ['d', 'v']
    return pd.Series(pd.to_numeric(d['v'], errors='coerce').values, index=pd.to_datetime(d['d'])).dropna().sort_index()


def release_dates(rid, start, end):
    """Dates de publication (passées et prévues) d'une publication FRED entre deux dates -> liste triée de datetime.date.
    None sans clé (l'appelant lit alors le calendrier HTML de FRED)."""
    if not KEY: return None
    j = _api('release/dates', {'release_id': rid, 'realtime_start': str(start)[:10], 'realtime_end': str(end)[:10],
                               'include_release_dates_with_no_data': 'true', 'sort_order': 'asc', 'limit': 1000})
    return sorted({pd.Timestamp(x['date']).date() for x in j.get('release_dates', []) if x.get('date')})
