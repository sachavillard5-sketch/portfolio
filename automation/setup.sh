#!/usr/bin/env bash
# Prépare une session de mise à jour : dépendances Python du pipeline et dossiers de travail (data/ n'est pas versionné).
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PKGS="yfinance pandas numpy scipy requests statsmodels xlrd"
pip install -q $PKGS 2>/dev/null || pip install -q --break-system-packages $PKGS
mkdir -p "$ROOT/data/site"
python3 -c "import yfinance, pandas, numpy, scipy, statsmodels, xlrd, requests" && echo "setup OK ($ROOT)"
