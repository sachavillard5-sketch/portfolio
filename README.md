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

## Réglages qui ne sont pas dans le code

- **Clé Netlify** (plus utilisée) : « network secret » de l'environnement « portfolio » pour `api.netlify.com`, jamais écrite dans le code.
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
