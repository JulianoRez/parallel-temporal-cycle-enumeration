#!/bin/bash
# Espera o paralelo do tgb-coin acabar e grava o resultado no formato do resumo de limpa.sh.
R=~/teste_ciclos/medicao/tgb-coin_24h
B=$R/tgb-coin_tw24h_algo_n
while pgrep -x cycle > /dev/null; do sleep 30; done
sleep 5
cod=$(awk '/Exit status/{print $NF}' "$B.time")
case $cod in 0) st=terminou ;; 124) st=timeout ;; 134) st=sem_memoria_teto ;; *) st=erro_$cod ;; esac
grep -q '^Total, ' "$B.out" || [ "$st" != terminou ] || st=erro_sem_total
rel=$(awk '/Elapsed \(wall clock\)/{ n = split($NF, p, ":"); s = 0; for (i = 1; i <= n; i++) s = s * 60 + p[i]; print s }' "$B.time")
pico=$(awk '/Maximum resident/{ printf "%.0f", $NF / 1024 }' "$B.time")
cic=$(awk -F', ' '/^Total, /{print $2}' "$B.out"); lei=$(awk '/^Graph read time/{print $(NF-1)}' "$B.out"); enu=$(awk '/^Total time:/{print $3}' "$B.out")
echo "tgb-coin, 24, Johnson temporal fino (algo 5), 16, $st, ${rel:-NA}, ${pico:-NA}, ${cic:-NA}, ${lei:-NA}, ${enu:-NA}, 08/11 18:55, NA" >> "$R/resumo.txt"
echo "FIM $(date '+%d/%m %H:%M:%S') (sequencial cancelado a pedido)" >> "$R/resumo.txt"
