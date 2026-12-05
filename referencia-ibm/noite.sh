#!/bin/bash
# Medição dos ciclos temporais: uma execução por vez, resultado gravado a cada execução.
# Resultados em $R/resumo.txt; saída de cada execução em $R/execucoes/.

BASE=~/teste_ciclos
R=${R:-$BASE}
LIM=${LIM:-2h}
CAP_KB=${CAP_KB:-25000000}   # 25 GB: falha limpa em vez de horas de swap ou OOM do sistema
EXE=$BASE/build/cycle

source "$BASE/deps/tbb/bin/tbbvars.sh" intel64 linux auto_tbbroot

mkdir -p "$R/execucoes"
RESUMO=$R/resumo.txt
[ -s "$RESUMO" ] || echo "grafo, janela, algoritmo, threads, status, tempo_relogio_s, pico_ram_mb, ciclos, leitura_grafo_s, enumeracao_s, inicio" > "$RESUMO"

nome_algo() {
  case $1 in
    10) echo "2SCENT com source detection" ;;
    9)  echo "2SCENT sem source detection" ;;
    5)  echo "Johnson temporal fino (algo 5)" ;;
  esac
}

ULTIMO_STATUS=
# executa GRAFO ARQUIVO JANELA_H ALGO THREADS
executa() {
  local grafo=$1 arq=$2 janela=$3 algo=$4 threads=$5
  local base="$R/execucoes/${grafo}_tw${janela}h_algo${algo}_n${threads}"
  local inicio cod oom0 oom1 status relogio pico ciclos leitura enum
  inicio=$(date '+%d/%m %H:%M:%S')
  oom0=$(awk '/^oom_kill /{print $2}' /proc/vmstat)
  cat /proc/loadavg > "$base.carga"
  (
    ulimit -c 0
    ulimit -v "$CAP_KB"
    exec /usr/bin/time -v -o "$base.time" timeout "$LIM" \
      "$EXE" -f "$arq" -algo "$algo" -tw "$janela" -n "$threads" > "$base.out" 2>&1
  )
  cod=$?
  oom1=$(awk '/^oom_kill /{print $2}' /proc/vmstat)
  case $cod in
    0) if grep -q '^Total, ' "$base.out"; then status=terminou; else status=erro_sem_total; fi ;;
    124) status=timeout ;;
    134) status=sem_memoria_teto ;;
    137) if [ "$oom1" != "$oom0" ]; then status=sem_memoria_oom; else status=morto_de_fora; fi ;;
    *) status=erro_$cod ;;
  esac
  relogio=$(awk '/Elapsed \(wall clock\)/{ n = split($NF, p, ":"); s = 0; for (i = 1; i <= n; i++) s = s * 60 + p[i]; print s }' "$base.time")
  pico=$(awk '/Maximum resident/{ printf "%.0f", $NF / 1024 }' "$base.time")
  ciclos=$(awk -F', ' '/^Total, /{print $2}' "$base.out")
  leitura=$(awk '/^Graph read time/{print $(NF-1)}' "$base.out")
  enum=$(awk '/^Total time:/{print $3}' "$base.out")
  echo "$grafo, ${janela}h, $(nome_algo "$algo"), $threads, $status, ${relogio:-NA}, ${pico:-NA}, ${ciclos:-NA}, ${leitura:-NA}, ${enum:-NA}, $inicio" >> "$RESUMO"
  ULTIMO_STATUS=$status
}

declare -A MAIOR_JANELA MAIOR_ARQ NAO_TERMINOU

# rodar_grafo GRAFO ARQUIVO JANELAS...: da menor para a maior, para na primeira que não terminar.
rodar_grafo() {
  local grafo=$1 arq=$2 algo=10 janela
  shift 2
  for janela in "$@"; do
    executa "$grafo" "$arq" "$janela" "$algo" 1
    case $ULTIMO_STATUS in
      sem_memoria_*)
        if [ "$algo" = 10 ]; then
          echo "$(date '+%d/%m %H:%M') $grafo ${janela}h: algo 10 sem memoria, repetindo com algo 9, que nao guarda os conjuntos da source detection" >> "$R/NOTAS.txt"
          algo=9
          executa "$grafo" "$arq" "$janela" "$algo" 1
        fi
        ;;
    esac
    if [ "$ULTIMO_STATUS" != terminou ]; then
      echo "$(date '+%d/%m %H:%M') $grafo: janela ${janela}h nao terminou ($ULTIMO_STATUS), janelas maiores puladas" >> "$R/NOTAS.txt"
      if [ "$ULTIMO_STATUS" = timeout ]; then
        NAO_TERMINOU[$grafo]=$janela
        MAIOR_ARQ[$grafo]=$arq
      fi
      break
    fi
    MAIOR_JANELA[$grafo]=$janela
    MAIOR_ARQ[$grafo]=$arq
  done
}

if [ -n "${TESTE:-}" ]; then
  rodar_grafo amostra "$BASE/data/sample.txt" 1 3
  rodar_grafo fatia "$BASE/calib/wt120d.txt" ${TESTE_JANELAS:-1 3}
else
  rodar_grafo wiki-talk "$BASE/dados/wiki-talk-temporal.txt" ${JANELAS_WIKI:-1 3 6 12}
  rodar_grafo stackoverflow "$BASE/dados/sx-stackoverflow.txt" ${JANELAS_SO:-1 3 6}
fi

# Item 9: maior janela que terminou de cada grafo, com 16 threads,
# e também a janela que estourou o limite no sequencial, se houver.
for grafo in "${!MAIOR_ARQ[@]}"; do
  [ -n "${MAIOR_JANELA[$grafo]:-}" ] && executa "$grafo" "${MAIOR_ARQ[$grafo]}" "${MAIOR_JANELA[$grafo]}" 5 16
  [ -n "${NAO_TERMINOU[$grafo]:-}" ] && executa "$grafo" "${MAIOR_ARQ[$grafo]}" "${NAO_TERMINOU[$grafo]}" 5 16
done

echo "FIM $(date '+%d/%m %H:%M:%S')" >> "$RESUMO"
