"""Copie du site sur Netlify (décision de Sacha du 3/10/2026 : une vraie adresse internet, https://sacha-villard-portfolio.netlify.app).

Le site publié sur claude.ai reste la référence ; ce script envoie la page et les fichiers de données sur Netlify par l'API
« deploy par empreintes » : on déclare la liste complète des fichiers (chemin -> SHA-1), Netlify ne demande que les fichiers
qu'il n'a pas déjà. Les fichiers qu'on ne fournit pas sont repris tels quels du déploiement en ligne (ex. une tâche news
n'envoie que news.json et markets.json, le reste du site est conservé).

Clé d'accès : variable d'environnement NETLIFY_TOKEN (jamais écrite dans le code ni dans les données publiées).
Usage :
  NETLIFY_TOKEN=... python3 netlify_deploy.py SITE_ID page.html [--dir dossier_data] [--exclude a.json,b.json] [data/x.json=/chemin/x.json ...]
  NETLIFY_TOKEN=... python3 netlify_deploy.py SITE_ID --check
Contrôles : JSON valides avant envoi ; après envoi, chaque fichier envoyé est relu sur le site en ligne et comparé (SHA-1).
"""
import sys, os, json, hashlib, time, glob, requests

API = 'https://api.netlify.com/api/v1'
# Squelette identique à celui qu'ajoute claude.ai à la publication (mêmes styles de base -> même rendu)
HEAD = ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">'
        '<meta name="robots" content="noindex,nofollow">'
        '<style>:root{color-scheme:light;box-sizing:border-box;padding-top:env(safe-area-inset-top,0px);padding-bottom:env(safe-area-inset-bottom,0px)}'
        'html{scroll-padding-top:env(safe-area-inset-top,0px)}body{margin:0;padding:0;font:14px -apple-system,BlinkMacSystemFont,sans-serif;background:#faf9f5;color:#141413}'
        'img{max-width:100%}[hidden]:not([hidden=until-found i]){display:none!important}</style></head><body>\n')
TAIL = '\n</body></html>\n'
HEADERS_FILE = b'/*\n  X-Robots-Tag: noindex, nofollow\n  Cache-Control: public, max-age=0, must-revalidate\n'

def sess():
    tok = os.environ.get('NETLIFY_TOKEN')
    if not tok:
        p = os.path.expanduser('~/.netlify_token')
        tok = open(p).read().strip() if os.path.exists(p) else None
    if not tok: sys.exit('ÉCHEC Netlify : clé NETLIFY_TOKEN absente')
    s = requests.Session(); s.headers['Authorization'] = f'Bearer {tok}'; return s

def sha1(b): return hashlib.sha1(b).hexdigest()

def local_files(page=None, data_dir=None, exclude=(), pairs=()):
    f = {}
    if page:
        f['/index.html'] = (HEAD + open(page, encoding='utf-8').read() + TAIL).encode('utf-8')
        f['/_headers'] = HEADERS_FILE
    if data_dir:
        for p in sorted(glob.glob(f'{data_dir}/*.json')):
            if os.path.basename(p) not in exclude: f[f'/data/{os.path.basename(p)}'] = open(p, 'rb').read()
    for pr in pairs:
        k, v = pr.split('=', 1); f['/' + k.lstrip('/')] = open(v, 'rb').read()
    for k, v in f.items():
        if k.endswith('.json'): json.loads(v)  # contrôle : JSON valide avant envoi
    return f

def deploy(site, files, title=''):
    s = sess()
    r = s.get(f'{API}/sites/{site}'); r.raise_for_status(); info = r.json(); url = info.get('ssl_url') or info.get('url')
    cur = s.get(f'{API}/sites/{site}/files'); online = {x['path']: x['sha'] for x in cur.json()} if cur.ok else {}
    digest = dict(online); digest.update({k: sha1(v) for k, v in files.items()})
    if '/index.html' not in digest: sys.exit('ÉCHEC Netlify : la page index.html manque (premier envoi : fournir la page)')
    changed = [k for k, v in files.items() if online.get(k) != sha1(v)]
    if not changed:
        print(f'Netlify : rien à envoyer (site déjà à jour) — {url}'); return url
    d = s.post(f'{API}/sites/{site}/deploys', json={'files': digest, 'title': title or 'Mise à jour automatique'})
    if not d.ok: sys.exit(f'ÉCHEC Netlify : création du déploiement refusée (HTTP {d.status_code}) — réponse : {d.text[:300]}')
    d = d.json()
    need = set(d.get('required') or []); by_sha = {}
    for k, v in files.items(): by_sha.setdefault(sha1(v), (k, v))
    for h in need:
        if h not in by_sha: sys.exit(f'ÉCHEC Netlify : fichier demandé introuvable localement ({h})')
        k, v = by_sha[h]
        for attempt in range(4):
            u = s.put(f'{API}/deploys/{d["id"]}/files{k}', data=v, headers={'Content-Type': 'application/octet-stream'}, timeout=300)
            if u.ok: break
            time.sleep(5 * (attempt + 1))
        u.raise_for_status()
    for _ in range(90):
        st = s.get(f'{API}/deploys/{d["id"]}').json()
        if st.get('state') == 'ready': break
        if st.get('state') == 'error': sys.exit(f'ÉCHEC Netlify : {st.get("error_message")}')
        time.sleep(4)
    else:
        sys.exit('ÉCHEC Netlify : déploiement non terminé après 6 min')
    # Contrôle : le déploiement publié contient exactement nos fichiers (empreintes relues sur Netlify). L'environnement cloud
    # n'a accès qu'à api.netlify.com (réglage réseau du compte), pas au site lui-même : le contrôle passe donc par l'API.
    pub = s.get(f'{API}/sites/{site}').json().get('published_deploy') or {}
    if pub.get('id') != d['id']: sys.exit(f'ÉCHEC Netlify : le déploiement {d["id"]} n\'est pas celui publié ({pub.get("id")})')
    now = {x['path']: x['sha'] for x in s.get(f'{API}/sites/{site}/files').json()}
    bad = [k for k, v in files.items() if now.get(k) != sha1(v)]
    if bad: sys.exit('ÉCHEC Netlify : empreinte en ligne différente pour ' + ', '.join(bad))
    print(f'Netlify OK : {len(changed)} fichier(s) mis à jour ({len(need)} envoyé(s), le reste déjà présent) ; '
          f'{len(files)} fichier(s) contrôlés sur le déploiement publié — {url}')
    return url

if __name__ == '__main__':
    a = sys.argv[1:]; site = a[0]
    if '--check' in a:
        s = sess(); r = s.get(f'{API}/sites/{site}'); r.raise_for_status(); i = r.json()
        fl = s.get(f'{API}/sites/{site}/files').json()
        print('Site :', i['name'], i.get('ssl_url'), '| fichiers en ligne :', len(fl), '| dernier déploiement :', (i.get('published_deploy') or {}).get('published_at'))
        sys.exit(0)
    page = a[1] if len(a) > 1 and not a[1].startswith('--') and '=' not in a[1] else None
    data_dir = a[a.index('--dir') + 1] if '--dir' in a else None
    excl = a[a.index('--exclude') + 1].split(',') if '--exclude' in a else ()
    pairs = [x for x in a if '=' in x and not x.startswith('--')]
    deploy(site, local_files(page, data_dir, excl, pairs), title=os.environ.get('DEPLOY_TITLE', ''))
