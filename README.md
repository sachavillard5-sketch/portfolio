# Sacha's Portfolio

Site qui note chaque jour environ 10 000 actions cotées dans le monde, en tire des recommandations et suit le portefeuille
réel de Sacha face au S&P 500 et au MSCI World.

- Site (claude.ai, lien partageable) : https://claude.ai/artifact/AqdzhVbPMrvdY54EjpsXpx
  (la copie Netlify n'est plus mise à jour depuis le 28/11/2026 : crédits gratuits insuffisants ; `pipeline/netlify_deploy.py` est gardé si besoin)

## Contenu du dépôt

| Dossier / fichier | Rôle |
|---|---|
| `index.html` | la page du site (onglets News, Fundamentals, Universe, Recommendations, Portfolio) |
| `pipeline/` | le programme Python de mise à jour : collecte, calculs, contrôles, export |
| `pipeline/model_b.py` | **le moteur de rating publié depuis le 3/12/2026 : modèle B offensif** (50 % momentum, 25 % valeur, 15 % nombre d'actions, 10 % qualité du cash ; ratings hebdomadaires ; portefeuille modèle de 10 grandes sociétés liquides ; ancien modèle suivi en parallèle) |
| `pipeline/shares.py` | nombre d'actions sur 12 mois (rachats / émissions), avec correction des divisions d'actions |
| `pipeline/rating.py`, `pipeline/scoring.py` | l'ancien moteur de rating (7 blocs), toujours calculé : comparaison, filtres comptables, niveaux indicatifs |
| `research/` | le banc de test (backtests, dont la base sans biais des survivants de Kenneth French) |
| `automation/` | les instructions suivies par les 5 tâches planifiées, et `setup.sh` qui prépare une session |

Les données ne sont pas dans le dépôt : l'état du pipeline (`state/*`) et les données du site (`data/*`) vivent dans les fichiers
publiés du site claude.ai. Chaque tâche les restaure, fait sa mise à jour, contrôle, puis republie.

## Mises à jour automatiques (heure de Dubaï)

| Jour | Heure | Tâche | Instructions |
|---|---|---|---|
| Mardi → samedi | 4h40 | cours et ratings des ~10 000 sociétés (clôture de la veille), 1/5 des fondamentaux, portefeuille, track record | `automation/daily.md` |
| Dimanche | 5h05 | idem + nouvelles sociétés, analyse approfondie complète, seconde source | `automation/weekly.md` |
| Lundi → vendredi | 10h05 | news du matin + tableau des marchés | `automation/news_morning.md` |
| Lundi → vendredi | 17h35 | news complétées avec les newsletters américaines | `automation/news_afternoon.md` |
| Samedi | 9h05 | synthèse de la semaine | `automation/news_weekly.md` |

Les tâches tournent dans l'environnement Claude Code « portfolio », qui autorise les sources de données (Yahoo Finance, FRED,
SEC, Kenneth French, Shiller, BFM Bourse, stockanalysis.com).

## Accès à FRED par l'API officielle (20/12/2026)

- Depuis la nuit du 19 au 20/12/2026, `fred.stlouisfed.org/graph/fredgraph.csv` refuse nos téléchargements automatiques : erreur 403 « Access Denied » de sa protection anti-robots.
- Tout le pipeline passe désormais par `pipeline/fredapi.py` :
  - il appelle l'API officielle `api.stlouisfed.org` (accès réseau ajouté à l'environnement) ;
  - la clé gratuite est lue dans la variable d'environnement `FRED_API_KEY`, que Sacha saisit dans les réglages de l'environnement ;
  - la clé n'est jamais écrite dans un fichier, un journal ou une page, et les messages d'erreur ne contiennent jamais l'adresse appelée ;
  - les appels sont espacés d'au moins 0,55 s, pour rester sous la limite de 120 requêtes par minute.
- Scripts concernés : `macro_dash.py`, `agenda.py` (dates de publication via `release/dates`, à l'heure officielle de chaque agence), `macro_fred.py`, `fxrates.py`, `topdown.py`, `market_snapshot.py`.
- Sans clé, repli sur l'ancienne adresse. Les séries bloquées sont alors écartées, et `verify.py` affiche « ATTENTION FRED_API_KEY absente ».

## Onglet News en trois parties (20/12/2026)

- Chaque édition est maintenant structurée en trois blocs (en anglais et en français) :
  1. **marchés mondiaux** : 4 à 6 points (États-Unis, Europe, Asie et émergents, taux, devises, matières premières, crypto) ;
  2. **géopolitique** : 2 à 4 points, chacun avec une phrase « pourquoi c'est important pour les marchés » ;
  3. **votre portefeuille** : effet net du jour et impact ligne par ligne, uniquement les titres détenus.
- Repères chiffrés ajoutés par la page, à partir des fichiers de données (aucun texte rédigé) :
  - tuiles des marchés mondiaux (markets.json) ;
  - séance du portefeuille contre le S&P 500 et le MSCI World (portfolio.json, en sautant les jours sans cotation) ;
  - prochains rendez-vous à fort impact (agenda.json).
- Les anciennes éditions (key_points / impact) gardent leur affichage d'origine.
- Consignes des tâches mises à jour : `automation/news_morning.md`, `news_afternoon.md` et `news_weekly.md`.

## Onglets ajoutés le 10/12/2026 : Macro & rates, Agenda

- **Macro & rates** (`pipeline/macro_dash.py` → `data/site/macro.json`) :
  - ce que le marché attend de la Fed, calculé avec les contrats Fed funds du CBOT (méthode FedWatch) :
    - taux implicite après chaque décision, probabilités des deux issues voisines, variations sur 1 et 5 séances ;
  - courbe des taux US (aujourd'hui, 1 semaine, 1 mois, 1 an) et carte de 3 ans ;
  - pentes 2s10s, 3m10y et 5s30s ;
  - écarts US − Allemagne (Bundesbank) et US − Japon / Royaume-Uni (OCDE) ;
  - synthèse : liquidité de la Fed, régime de courbe, énergie, métaux, actions ;
  - banques centrales ;
  - détail des séries (CSV / copier) et corrélations.
  - Contrôles :
    - fraîcheur et bornes de chaque série ;
    - 10 ans FRED contre ^TNX ;
    - contrat du mois contre le taux effectif constaté ;
    - taux de départ implicite contre le taux actuel ;
    - fourchette Fed lue par l'IORB (+0,10) quand FRED n'a pas encore reporté la décision.
- **Agenda** (`pipeline/agenda.py` → `data/site/agenda.json`) :
  - Catalysts :
    - publications internationales de la semaine (ForexFactory : importance, consensus, précédent) ;
    - calendrier officiel FRED des publications US ;
    - décisions Fed / BCE / BoE / BoJ (`pipeline/cb_calendar.json`, relu sur les sites officiels le 10/12/2026 et recoupé chaque semaine avec ForexFactory) ;
    - dates de résultats du portefeuille, du portefeuille modèle et de la watchlist.
    - Chiffre publié US rattaché seulement après contrôle de la période de référence et du chiffre précédent.
  - Releases :
    - variation du S&P 500 et du 10 ans les jours de publication contre les jours ordinaires ;
    - test de Mann-Whitney, p corrigée de Holm ;
    - S&P 500 Yahoo recoupé avec FRED.
- Accès réseau ajouté à l'environnement : `nfs.faireconomy.media` (export public du calendrier ForexFactory).
- Mise à jour :
  - les deux scripts tournent dans `run.py daily` (non bloquants : une série en échec est simplement écartée) ;
  - ils tournent aussi dans les tâches news du matin et de l'après-midi, pour que les chiffres publiés apparaissent le jour même.

## Onglets ajoutés le 4/12/2026

- **Markets** : carte du marché (les 100 à 500 plus grosses sociétés de l'univers, par secteur, taille = capitalisation, couleur = variation
  sur 1 jour à 1 an ou notre rating), performance des secteurs, plus fortes hausses et baisses, nuage croissance du chiffre d'affaires vs P/E
  coloré par notre rating. Les variations 1 jour / 1 semaine / 1 mois viennent de `features.py` (`ret_1d`, `ret_1w`, `ret_1m`).
- **Watchlist** et **Reports** : enregistrées dans la base de données de l'artifact (capacité `db`, lecture et écriture réservées au
  propriétaire), pas dans le dépôt. Les notes des Reports sont rédigées par Claude dans la page (capacité `sample`, usage Claude du lecteur)
  à partir des seuls chiffres du site, et téléchargeables (capacité `downloads`). Les capacités sont déclarées une fois à la publication ;
  les tâches planifiées republient sans les redéclarer, ce qui les conserve.

## Réglages qui ne sont pas dans le code

- **Clé Netlify** (plus utilisée) : « network secret » de l'environnement « portfolio » pour `api.netlify.com`, jamais écrite dans le code.
- **Adresse de l'e-mail hebdomadaire** : variable d'environnement `REPORT_EMAIL` de l'environnement « portfolio » (jamais dans le
  dépôt, qui est public). Le samedi matin, après la revue du vendredi, la tâche quotidienne envoie avec Gmail le récapitulatif préparé
  par `pipeline/weekly_email.py` (entrées / sorties du portefeuille modèle, changements de rating sur les lignes de Sacha, performance,
  alerte de sous-performance) ; les revues envoyées sont notées dans `state/email_log.json` (jamais deux fois le même e-mail).
- **Alerte de sous-performance** : affichée en tête de l'onglet Track record (modèle vs marché mondial sur 3 mois, alerte au-delà de
  10 points de retard, « à surveiller » au-delà de 5) ; active quand le modèle a 3 mois d'historique.
- **Signal de marché (moyenne de 200 jours)** : `pipeline/market_signal.py`, testé dans `research/bt_regime200.py` (données sans biais
  1927-2026, critères fixés avant le test). À la dernière clôture de chaque mois, si le S&P 500 (rendement total) termine sous sa moyenne
  des 200 dernières séances, l'exposition conseillée passe à 50 % en actions jusqu'à la décision suivante. Alerte seulement : le portefeuille
  modèle et son track record restent investis à 100 %. Affiché en tête des onglets Recommendations et Portfolio (bandeau en haut du site
  quand il faut surveiller ou réduire) et dans l'e-mail du samedi ; un e-mail court part le jour où la décision change. Décisions notées une
  fois pour toutes dans `state/signal_log.json`.
- **Contact SEC** : la SEC exige un nom et un e-mail dans les requêtes. Ils sont lus dans la variable d'environnement
  `SEC_USER_AGENT` (ex. `Prénom Nom adresse@exemple.com`), à régler dans l'environnement « portfolio ». Sans elle, le
  recoupement SEC des sociétés américaines est sauté.

## Lancer une mise à jour à la main

```bash
bash automation/setup.sh
cd pipeline
python3 state_io.py paths          # fichiers d'état à télécharger depuis le site claude.ai
python3 state_io.py unpack <dossier>/state
python3 run.py daily               # ou : python3 run.py weekly
python3 verify.py run.log          # doit finir par « VÉRIFICATION OK » avant toute publication
```
