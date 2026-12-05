#!/usr/bin/env bash
# Intensidade aritmética e gargalo da GPU, medidos com o Nsight Compute (contadores de hardware).
# Precisa de sudo, porque nesta máquina os contadores da GPU são só para administrador (RmProfilingAdminOnly: 1):
#     sudo bash scripts/mede_ncu.sh
# Perfila poucos lançamentos de kernel em três instâncias (a GPU tem de estar parada, sem outra medição junto):
#   wiki-talk 72 h (b1): fase 1 (kernels fase1/fase1w), o caso comum;
#   bitcoinotc 1000 h (b0): ondas da fase 2 (kernel onda), onde está quase todo o tempo das instâncias pesadas;
#   aml-hi-medium 720 h (b1): fase 1 dominada pela BFS reversa (o limite 2 do slide de limites).
# Saída: medicoes/resultados/20-ncu/*.ncu-rep (lidos depois, sem sudo, com ncu --import).
set -euo pipefail
RAIZ=/home/juliano/ciclos-temporais
NCU=$RAIZ/.venv-cuda/nsight_compute/ncu
GPU=$RAIZ/build/ciclos_gpu
DADOS=/home/juliano/teste_ciclos/dados
OUT=$RAIZ/medicoes/resultados/20-ncu
mkdir -p "$OUT"

SECOES=(--section SpeedOfLight --section MemoryWorkloadAnalysis --section Occupancy --section WarpStateStats
        --section SchedulerStats --section LaunchStats)
METRICAS=smsp__sass_thread_inst_executed_op_integer_pred_on.sum,smsp__sass_thread_inst_executed_op_bit_pred_on.sum,\
smsp__sass_thread_inst_executed_op_fp32_pred_on.sum,smsp__thread_inst_executed.sum,smsp__inst_executed.sum,\
dram__bytes_read.sum,dram__bytes_write.sum,lts__t_bytes.sum,l1tex__t_bytes.sum

perfila() {  # nome, filtro de kernel, pulos, quantos, comando...
    local nome=$1 filtro=$2 pula=$3 quantos=$4; shift 4
    echo "== $nome ($(date +%H:%M:%S))"
    "$NCU" --kernel-name "$filtro" --launch-skip "$pula" --launch-count "$quantos" "${SECOES[@]}" \
        --metrics "$METRICAS" --export "$OUT/$nome" --force-overwrite "$@" > "$OUT/$nome.log" 2>&1 \
        || echo "   falhou (veja $OUT/$nome.log)"
    tail -3 "$OUT/$nome.log"
}

perfila wikitalk72_fase1 'regex:^fase1' 0 4 "$GPU" -f "$DADOS/wiki-talk-temporal.txt" -tws 259200 -bundles 1
perfila bitcoinotc_onda onda 5 3 "$GPU" -f "$DADOS/bitcoinotc.txt" -tws 3600000
perfila aml720_fase1 'regex:^fase1' 0 2 "$GPU" -f "$DADOS/aml-hi-medium.txt" -tws 2592000 -bundles 1

chown -R "${SUDO_USER:-juliano}:${SUDO_USER:-juliano}" "$OUT"
echo "pronto: $OUT"
