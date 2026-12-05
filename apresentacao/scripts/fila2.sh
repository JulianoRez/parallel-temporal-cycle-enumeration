#!/usr/bin/env bash
# Segunda fila: espera a primeira (E7,E3c,E3g,E8,E4a) terminar e roda os experimentos que usam as cópias validadas.
cd "$(dirname "$0")/../.."
while pgrep -f "[e]xperimentos.py E7," > /dev/null; do sleep 30; done
exec python3 apresentacao/scripts/experimentos.py E2,E1,E9,E6,E4b,E11 apresentacao/medicoes/exp
