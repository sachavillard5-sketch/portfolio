#!/usr/bin/env bash
# Prépare une session de mise à jour : dépendances Python du pipeline et dossiers de travail (data/ n'est pas versionné).
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PKGS="yfinance pandas numpy scipy requests statsmodels xlrd"
# python3 -m pip : installe pour l'interpréteur qui lance le pipeline (pip seul peut viser une autre version de Python)
python3 -m pip --version >/dev/null 2>&1 || python3 -m ensurepip -q 2>/dev/null || true
python3 -m pip install -q $PKGS 2>/dev/null || python3 -m pip install -q --break-system-packages $PKGS
mkdir -p "$ROOT/data/site"
python3 -c "import yfinance, pandas, numpy, scipy, statsmodels, xlrd, requests" && echo "setup OK ($ROOT)"
