#!/usr/bin/env bash
# Gera slides/apresentacao_google_slides.pptx a partir do PDF do Beamer (páginas em 300 dpi), com a trava das medições.
set -e
cd "$(dirname "$0")"
mkdir -p png && rm -f png/p-*.png
../scripts/livre.sh pdftoppm -r 300 -png apresentacao.pdf png/p
python3 gera_pptx.py
../scripts/livre.sh node gera_pptx.js
# o Drive não abre .pptx com entradas de pasta dentro do ZIP
zip -dq apresentacao_google_slides.pptx '*/' || true
