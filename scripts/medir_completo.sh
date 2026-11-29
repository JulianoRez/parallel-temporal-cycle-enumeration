#!/usr/bin/env bash
# Contagem completa (todos os ciclos): IBM × nossa CPU × nossa GPU, com o total conferido.
#   scripts/medir_completo.sh [saida]          (padrão: medicoes/resultados/10-contagem-completa)
#   SO='ibm9' scripts/medir_completo.sh        só essas configurações (regex); a linha antiga é substituída
#   INST='bitcoin' scripts/medir_completo.sh   só as instâncias cujo nome casa com a regex
# Configurações: gpu (ciclos_gpu -k 0), cpu16 e cpu1 (kdfs -k 0), cpu16b e cpu1b (kdfs -k 0 -bundles 1),
# ibm5 (Johnson fino, 16 threads) e ibm9 (2SCENT, 1 thread, a referência sequencial). O tempo é o da contagem,
# sem a leitura do arquivo. INCLUI_144=1 acrescenta o wiki-talk 144 h (4 × 10¹² ciclos: só com bundles).
# Antes de medir, confere se outra medição (de outro trabalho) não está rodando: as duas se contaminam.
set -u
cd "$(dirname "$0")/.."
SAIDA=${1:-medicoes/resultados/10-contagem-completa}
DADOS=${DADOS:-$HOME/teste_ciclos/dados}
IBM=${IBM:-$HOME/teste_ciclos/build/cycle}
export LD_LIBRARY_PATH=$HOME/teste_ciclos/deps/tbb/lib/intel64/gcc4.8${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}
LIMITE=${LIMITE:-3600}
LIMITE_IBM9=${LIMITE_IBM9:-14400}
SO=${SO:-gpu|cpu16|cpu1|ibm5}
INST=${INST:-.}
if pgrep -f '[r]un_all.sh|[r]un_experiments.py|[p]rofile_scaling.py|[a]udit_naive.py|[r]un_synthetic.py' >/dev/null; then
    echo "Outra medição está rodando (pgrep achou run_all/run_experiments/...): espere ela terminar." >&2
    exit 3
fi
mkdir -p "$SAIDA/brutos"
CSV=$SAIDA/resultados.csv
[ -f "$CSV" ] || echo "instancia,janela_h,config,tempo_s,total,confere,maior_ciclo" > "$CSV"

roda() {  # roda <nome> <arquivo> <janela_h> <esperado> <config> <limite> <comando...>
    local nome=$1 arq=$2 h=$3 esp=$4 cfg=$5 lim=$6; shift 6
    [[ $cfg =~ ^($SO)$ ]] || return 0
    [[ $nome =~ $INST ]] || return 0
    # 144 h só com bundles (sem eles, horas): as outras configurações só com FORCA_144=1
    [ "$h" = 144 ] && [[ ! $cfg =~ b$ ]] && [ "${FORCA_144:-0}" != 1 ] && return 0
    local base=$SAIDA/brutos/${nome}_${h}h_${cfg}
    echo ">> $nome ${h} h, $cfg" >&2
    timeout "$lim" "$@" -f "$DADOS/$arq" -tw "$h" > "$base.out" 2> "$base.err"
    local st=$? total tempo maior ok=nao
    total=$(awk -F', ' '/^Total,/{print $2}' "$base.out" | tail -1)
    maior=$(grep -E '^[0-9]+, [0-9]+$' "$base.out" | tail -1 | cut -d, -f1)
    # nossos: "Contagem: X s" (kdfs) ou "contagem: X s" (GPU); IBM: "Total time: X s" (sem a leitura)
    tempo=$(cat "$base.out" "$base.err" | grep -oE '([Cc]ontagem|Total time): [0-9.]+' | grep -oE '[0-9.]+$' | tail -1)
    [ "$st" -eq 124 ] && { tempo=">$lim"; total=""; ok=tempo_esgotado; }
    [ "$st" -eq 2 ] && ok=inconclusivo
    [ -n "$total" ] && [ "$total" = "$esp" ] && ok=sim
    local linha="$nome,$h,$cfg,${tempo:-},${total:-},$ok,${maior:-}"
    echo "$linha" >&2
    awk -F, -v n="$nome" -v h="$h" -v c="$cfg" -v l="$linha" \
        '$1 == n && $2 == h && $3 == c { print l; f = 1; next } { print } END { if (!f) print l }' \
        "$CSV" > "$CSV.tmp" && mv "$CSV.tmp" "$CSV"
}

# nome, arquivo, janela (h), total da IBM
INSTANCIAS=(
    "wiki-talk wiki-talk-temporal.txt 1 1024678"
    "wiki-talk wiki-talk-temporal.txt 12 2061369"
    "bitcoinalpha bitcoinalpha.txt 1500 4481361"
    "bitcoinotc bitcoinotc.txt 500 3462859"
    "wiki-talk wiki-talk-temporal.txt 72 227846710"
    "bitcoinotc bitcoinotc.txt 1000 1165283683"
    "bitcoinalpha bitcoinalpha.txt 3000 4422919194"
    "stackoverflow stackoverflow.txt 24 115234480"
)
[ "${INCLUI_144:-0}" = 1 ] && INSTANCIAS+=("wiki-talk wiki-talk-temporal.txt 144 4055510786485")
for linha in "${INSTANCIAS[@]}"; do
    set -- $linha; nome=$1; arq=$2; h=$3; esp=$4
    roda "$nome" "$arq" "$h" "$esp" gpu   "$LIMITE"     build/ciclos_gpu
    roda "$nome" "$arq" "$h" "$esp" cpu16 "$LIMITE"     build/kdfs -n 16
    roda "$nome" "$arq" "$h" "$esp" cpu1  "$LIMITE"     build/kdfs -n 1
    roda "$nome" "$arq" "$h" "$esp" cpu16b "$LIMITE"    build/kdfs -n 16 -bundles 1
    roda "$nome" "$arq" "$h" "$esp" cpu1b  "$LIMITE"    build/kdfs -n 1 -bundles 1
    roda "$nome" "$arq" "$h" "$esp" ibm5  "$LIMITE"     "$IBM" -algo 5 -n 16
    roda "$nome" "$arq" "$h" "$esp" ibm9  "$LIMITE_IBM9" "$IBM" -algo 9 -n 1
done
