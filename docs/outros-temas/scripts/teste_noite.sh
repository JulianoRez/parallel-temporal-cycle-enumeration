#!/usr/bin/env bash
# Roda os testes em sequência no mesmo PC, um de cada vez, para um não
# atrapalhar a medição do outro:
#   1. GPUCSL na Link, se houver GPU NVIDIA e o gpucsl estiver instalado (até 2 h)
#   2. Fast-BNS sequencial na Link (até 3 h: basta saber se passa de 3 h)
#   3. PLL no LiveJournal, e no Pokec se o LiveJournal for rápido (até 12 h)
#
# Antes, uma vez: bash teste_pcstable.sh preparar   (e conferir o formato)
# Se for usar o GPUCSL, ative o venv dele antes da linha abaixo.
# Rodar:
#   systemd-inhibit --what=sleep:idle nohup bash teste_noite.sh > teste_noite.log 2>&1 &
# De manhã: tail -n 60 teste_noite.log

cd "$(dirname "$0")" || exit 1
echo "=== Início: $(date)"

if command -v nvidia-smi >/dev/null && python3 -c "import gpucsl" 2>/dev/null; then
  bash teste_pcstable.sh gpu
else
  echo "GPUCSL pulado (sem GPU NVIDIA ou gpucsl não instalado)."
fi

echo
LIMITE=3h bash teste_pcstable.sh rodar

echo
bash teste_pll.sh

echo
echo "=== Fim: $(date)"
