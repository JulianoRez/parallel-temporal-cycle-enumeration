#!/bin/bash
# Fila de medições: para cada instância, paralelo (16 threads) e depois sequencial (1 thread),
# sozinhas na máquina, com contagem conferida e ganho calculado. Usa limpa.sh.
# Resultados em ~/teste_ciclos/medicao/<instancia>/resumo.txt

BASE=~/teste_ciclos
M=$BASE/medicao
mkdir -p "$M"
LIM_PAR=${LIM_PAR:-12h}
LIM_SEQ=${LIM_SEQ:-48h}

# medir NOME GRAFO JANELA_EM_HORAS [JANELA_EM_SEGUNDOS]
medir() {
  local nome=$1 grafo=$2 janela=$3 janela_s=${4:-}
  echo "$(date '+%d/%m %H:%M') comecou $nome" >> "$M/fila.txt"
  env R="$M/$nome" GRAFO="$grafo" JANELA="$janela" JANELA_S="$janela_s" LIM_PAR="$LIM_PAR" LIM_SEQ="$LIM_SEQ" \
    bash "$BASE/limpa.sh"
  echo "$(date '+%d/%m %H:%M') terminou $nome" >> "$M/fila.txt"
}

# Ordem: tgb-coin primeiro (pedido); depois as curtas, para ter números logo; por fim as mais longas.
medir tgb-coin_24h       tgb-coin      24
medir superuser_168h     superuser     168
medir nlwiki_1000s       nlwiki        0 1000
medir stackoverflow_66h  stackoverflow 66
medir tgb-comment_24h    tgb-comment   24
medir frwiki_500s        frwiki        0 500

echo "$(date '+%d/%m %H:%M') FIM" >> "$M/fila.txt"
