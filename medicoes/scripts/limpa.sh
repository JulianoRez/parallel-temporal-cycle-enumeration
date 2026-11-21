#!/bin/bash
# Medição limpa: espera os outros testes acabarem e roda a comparação sozinha na máquina.
# Resultados em $R/resumo.txt; carga da máquina a cada 5 min em $R/carga.txt.

BASE=~/teste_ciclos
R=${R:-$BASE/limpa}
GRAFO=${GRAFO:-wiki-talk-temporal}
JANELA=${JANELA:-144}
# JANELA_S: janela em segundos, para janelas menores que 1 h (o -tw só aceita horas inteiras).
JANELA_S=${JANELA_S:-}
if [ -n "$JANELA_S" ]; then
  JANELA=$(awk -v s="$JANELA_S" 'BEGIN { printf "%.2f", s / 3600 }')
  TW=(-tws "$JANELA_S")
else
  TW=(-tw "$JANELA")
fi
LIM_PAR=${LIM_PAR:-2h}
LIM_SEQ=${LIM_SEQ:-14h}
CAP_KB=${CAP_KB:-25000000}
ESPERAR=${ESPERAR:-1}
EXE=$BASE/build/cycle

source "$BASE/deps/tbb/bin/tbbvars.sh" intel64 linux auto_tbbroot
mkdir -p "$R"
RES=$R/resumo.txt
[ -s "$RES" ] || echo "grafo, janela_h, algoritmo, threads, status, tempo_relogio_s, pico_ram_mb, ciclos, leitura_s, enumeracao_s, inicio, carga_no_inicio" > "$RES"
nota() { echo "$(date '+%d/%m %H:%M') $*" >> "$R/NOTAS.txt"; }

outros_rodando() {
  # Ancorado no início: só conta os scripts em si, não comandos que citam o nome deles.
  pgrep -f '^bash [^ ]*teste_ciclos/(noite|varredura|varredura_aml|seq_aml|par_144)\.sh' > /dev/null || pgrep -x cycle > /dev/null
}

if [ "$ESPERAR" = 1 ]; then
  nota "aguardando os outros testes"
  while outros_rodando; do sleep 60; done
  sleep 120   # deixa a máquina assentar
  while outros_rodando; do sleep 60; done
fi
nota "comecou"

( while :; do echo "$(date '+%d/%m %H:%M') $(cut -d' ' -f1-3 /proc/loadavg) | $(who | wc -l) sessoes"; sleep 300; done >> "$R/carga.txt" ) &
AMOSTRADOR=$!
trap 'kill "$AMOSTRADOR" 2>/dev/null' EXIT

# executa ALGO THREADS LIMITE NOME_DO_ALGORITMO
executa() {
  local algo=$1 threads=$2 limite=$3 nome=$4
  # base em linha separada: no mesmo "local", $algo e $threads ainda estariam vazios
  local base="$R/${GRAFO}_tw${JANELA}h_algo${algo}_n${threads}" inicio carga cod o0 o1 status rel pico cic lei enu
  inicio=$(date '+%d/%m %H:%M:%S')
  carga=$(cut -d' ' -f1 /proc/loadavg)
  o0=$(awk '/^oom_kill /{print $2}' /proc/vmstat)
  (
    ulimit -c 0
    ulimit -v "$CAP_KB"
    exec /usr/bin/time -v -o "$base.time" timeout "$limite" \
      "$EXE" -f "$BASE/dados/$GRAFO.txt" -algo "$algo" "${TW[@]}" -n "$threads" > "$base.out" 2>&1
  )
  cod=$?
  o1=$(awk '/^oom_kill /{print $2}' /proc/vmstat)
  case $cod in
    0) if grep -q '^Total, ' "$base.out"; then status=terminou; else status=erro_sem_total; fi ;;
    124) status=timeout ;;
    134) status=sem_memoria_teto ;;
    137) if [ "$o1" != "$o0" ]; then status=sem_memoria_oom; else status=morto_de_fora; fi ;;
    *) status=erro_$cod ;;
  esac
  rel=$(awk '/Elapsed \(wall clock\)/{ n = split($NF, p, ":"); s = 0; for (i = 1; i <= n; i++) s = s * 60 + p[i]; print s }' "$base.time")
  pico=$(awk '/Maximum resident/{ printf "%.0f", $NF / 1024 }' "$base.time")
  cic=$(awk -F', ' '/^Total, /{print $2}' "$base.out")
  lei=$(awk '/^Graph read time/{print $(NF-1)}' "$base.out")
  enu=$(awk '/^Total time:/{print $3}' "$base.out")
  echo "$GRAFO, $JANELA, $nome, $threads, $status, ${rel:-NA}, ${pico:-NA}, ${cic:-NA}, ${lei:-NA}, ${enu:-NA}, $inicio, $carga" >> "$RES"
  ULTIMO_REL=${rel:-}
  ULTIMO_CIC=${cic:-}
}

# Paralelo primeiro: em cerca de 1 h já dá o tempo limpo, mesmo que o sequencial demore.
executa 5 16 "$LIM_PAR" "Johnson temporal fino (algo 5)"
REL_PAR=$ULTIMO_REL
CIC_PAR=$ULTIMO_CIC
executa 9 1 "$LIM_SEQ" "2SCENT sem source detection (algo 9)"
REL_SEQ=$ULTIMO_REL
CIC_SEQ=$ULTIMO_CIC

if [ -n "$CIC_PAR" ] && [ -n "$CIC_SEQ" ]; then
  if [ "$CIC_PAR" = "$CIC_SEQ" ]; then echo "contagem igual: $CIC_SEQ ciclos" >> "$RES"; else echo "CONTAGEM DIFERENTE: sequencial $CIC_SEQ, paralelo $CIC_PAR" >> "$RES"; fi
fi
if [ -n "$REL_PAR" ] && [ -n "$REL_SEQ" ]; then
  awk -v s="$REL_SEQ" -v p="$REL_PAR" 'BEGIN { if (p > 0) printf "ganho no tempo de relogio: %.2fx\n", s / p }' >> "$RES"
fi
echo "FIM $(date '+%d/%m %H:%M:%S')" >> "$RES"
