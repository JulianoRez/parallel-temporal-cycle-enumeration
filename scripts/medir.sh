#!/usr/bin/env bash
# Mede CPU (kdfs) × GPU (ciclos_gpu) no wiki-talk e confere cada total com o histograma da IBM.
#   scripts/medir.sh [saida]      (padrão: medicoes/resultados/9-gpu-cpu)
#   SO='gpu_lb|gpu_lb_poda' scripts/medir.sh   roda só essas configurações (a linha antiga é substituída)
# Cada linha do CSV: instância, δ (h), k, configuração, tempo da contagem (s), total, confere, arestas no avanço.
set -u
cd "$(dirname "$0")/.."
SAIDA=${1:-medicoes/resultados/9-gpu-cpu}
DADOS=${DADOS:-$HOME/teste_ciclos/dados}
W=$DADOS/wiki-talk-temporal.txt
LIMITE=${LIMITE:-1800}  # segundos por execução
SO=${SO:-}              # regex das configurações a rodar (vazio = todas)
mkdir -p "$SAIDA/brutos"
CSV=$SAIDA/resultados.csv
[ -f "$CSV" ] || echo "instancia,delta_h,k,config,tempo_s,total,confere,arestas_avanco" > "$CSV"

declare -A IBM=([72]=medicoes/resultados/3-janelas-do-artigo/extra/a7n16_72h.out
                [144]=medicoes/resultados/6-medicao-limpa/wiki-talk-temporal_tw144h_algo_n.out)
esperado() { awk -F', ' -v k="$2" '/^[0-9]+, /{ if ($1 <= k) s += $2 } END { print s }' "${IBM[$1]}"; }

roda() {  # roda <δ> <k> <nome> <comando...>
    local h=$1 k=$2 nome=$3; shift 3
    [ -n "$SO" ] && ! [[ $nome =~ ^($SO)$ ]] && return 0
    local base=$SAIDA/brutos/wiki-talk_${h}h_k${k}_${nome}
    echo ">> ${h} h, k = ${k}, ${nome}" >&2
    timeout "$LIMITE" "$@" -f "$W" -tw "$h" -k "$k" > "$base.out" 2> "$base.err"
    local st=$? total tempo arestas
    total=$(awk -F', ' '/^Total/{print $2}' "$base.out")
    # kdfs: "Contagem: X s (... avanco=N ...)"; ciclos_gpu: "... contagem: X s" e "Arestas examinadas no avanço: N"
    tempo=$(grep -oE '([Cc]ontagem): [0-9.]+' "$base.err" | grep -oE '[0-9.]+$' | tail -1)
    arestas=$(grep -oE 'avanco=[0-9]+|avanço: [0-9]+' "$base.err" | grep -oE '[0-9]+$' | tail -1)
    local ok=nao
    [ "$st" -eq 124 ] && { tempo=">$LIMITE"; total=""; ok=tempo_esgotado; }
    [ -n "$total" ] && [ "$total" = "$(esperado "$h" "$k")" ] && ok=sim
    local linha="wiki-talk,$h,$k,$nome,${tempo:-},${total:-},$ok,${arestas:-}"
    echo "$linha" >&2
    # mesma instância e configuração: substitui a linha no lugar; senão, acrescenta no fim
    awk -F, -v h="$h" -v k="$k" -v c="$nome" -v l="$linha" \
        '$2 == h && $3 == k && $4 == c { print l; f = 1; next } { print } END { if (!f) print l }' \
        "$CSV" > "$CSV.tmp" && mv "$CSV.tmp" "$CSV"
}

for hk in "72 8" "72 10" "72 12" "144 8" "144 10" "144 12"; do
    set -- $hk; h=$1; k=$2
    roda "$h" "$k" gpu_lb_poda      build/ciclos_gpu -modo lb -poda 1
    roda "$h" "$k" gpu_ingenuo_poda build/ciclos_gpu -modo ingenuo -poda 1
    roda "$h" "$k" cpu16_poda       build/kdfs -n 16 -poda 1
    if [ "$h" = 72 ] || [ "$k" -le 10 ]; then
        roda "$h" "$k" cpu1_poda    build/kdfs -n 1 -poda 1
    fi
    if [ "$h" = 72 ]; then  # sem poda só onde cabe no tempo
        roda "$h" "$k" gpu_lb       build/ciclos_gpu -modo lb -poda 0
        roda "$h" "$k" gpu_ingenuo  build/ciclos_gpu -modo ingenuo -poda 0
        roda "$h" "$k" cpu16        build/kdfs -n 16 -poda 0
    fi
done
