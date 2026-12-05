#!/usr/bin/env bash
# Roda um comando pesado (compilar, gerar figuras, LaTeX) só quando nenhuma medição está em andamento:
# pega a mesma trava que apresentacao/scripts/experimentos.py segura durante cada execução.
#   apresentacao/scripts/livre.sh latexmk -lualatex slides.tex
mkdir -p "$(dirname "$0")/../medicoes"
exec flock "$(dirname "$0")/../medicoes/.trava" "$@"
