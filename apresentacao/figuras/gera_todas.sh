#!/usr/bin/env bash
# Gera todas as figuras e os números dos slides (com a trava: não roda junto com uma medição).
cd "$(dirname "$0")"
exec ../scripts/livre.sh bash -c 'for f in f*.py; do ~/tp2-alg2/.venv/bin/python "$f" || echo "FALHOU $f"; done; ~/tp2-alg2/.venv/bin/python gera_numeros.py'
