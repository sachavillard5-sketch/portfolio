# Sacha's Portfolio

Site qui note chaque jour environ 10 000 actions cotées dans le monde, en tire des recommandations et suit le portefeuille
réel de Sacha face au S&P 500 et au MSCI World.

- Site de référence (claude.ai) : https://claude.ai/artifact/AqdzhVbPMrvdY54EjpsXpx
- Copie publique (Netlify) : https://sacha-villard-portfolio.netlify.app

## Contenu du dépôt

| Dossier / fichier | Rôle |
|---|---|
| `index.html` | la page du site (onglets News, Fundamentals, Universe, Recommendations, Portfolio) |
| `pipeline/` | le programme Python de mise à jour : collecte, calculs, contrôles, export, envoi sur Netlify |
| `pipeline/rating.py`, `pipeline/scoring.py` | **le moteur de rating** (poids des blocs, filtres, objectifs, stops, règles des ratings) |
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
SEC, Kenneth French, Shiller, BFM Bourse, stockanalysis.com) et Netlify.

## Réglages qui ne sont pas dans le code

- **Clé Netlify** : enregistrée comme « network secret » de l'environnement « portfolio » pour `api.netlify.com`. Le proxy
  l'ajoute aux envois ; elle n'est écrite ni dans le code, ni dans les tâches.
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
