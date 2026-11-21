#!/bin/bash
# Varredura de instâncias: para cada grafo, sobe a janela até uma execução não terminar.
# Triagem de decisão: 12 threads (algo 5), fora dos núcleos 0 e 1, ao lado do lote sequencial.
# Resultados em ~/teste_ciclos/varredura/resumo.txt

BASE=~/teste_ciclos
R=${R:-$BASE/varredura}
D=${D:-$BASE/dados}
LIM=${LIM:-30m}
CAP_KB=${CAP_KB:-14000000}
FATORES=${FATORES:-0.5 1 2 4 8}
THREADS=${THREADS:-12}
CPUS=${CPUS:-2-7,10-15}
EXE=$BASE/build/cycle
VENV=$BASE/.venv-dados

source "$BASE/deps/tbb/bin/tbbvars.sh" intel64 linux auto_tbbroot
mkdir -p "$R/execucoes" "$D"
RES=$R/resumo.txt
[ -s "$RES" ] || echo "grafo, vertices, arestas, periodo_dias, janela_h, threads, status, tempo_relogio_s, pico_ram_mb, ciclos, leitura_s, enumeracao_s, inicio" > "$RES"
nota() { echo "$(date '+%d/%m %H:%M') $*" >> "$R/NOTAS.txt"; }

disco_ok() { [ "$(df --output=avail -k "$D" | tail -n 1)" -gt 2000000 ]; }

# Converte para: origem destino timestamp, sem laços. Apaga o arquivo baixado no fim.
preparar() {
  local nome=$1 tipo=$2 url=$3 saida="$D/$nome.txt" arq tmp="$D/$nome.tmp"
  [ -s "$saida" ] && return 0
  disco_ok || { nota "$nome: pulado, menos de 2 GB livres"; return 1; }
  arq="$D/$nome.baixado"
  curl -L --fail -s -A 'Mozilla/5.0' -o "$arq" "$url" || { nota "$nome: download falhou"; rm -f "$arq"; return 1; }
  case $tipo in
    snap)    zcat "$arq" | tr -d '\r' | awk '!/^#/ && NF>=3 && $1!=$2 {print $1, $2, $3}' > "$tmp" ;;
    bitcoin) zcat "$arq" | tr -d '\r' | awk -F, 'NF>=4 && $1!=$2 {printf "%s %s %d\n", $1, $2, $4}' > "$tmp" ;;
    konect)  tar -xOjf "$arq" --wildcards '*/out.*' | awk '!/^%/ && NF>=4 && $1!=$2 {print $1, $2, $4}' > "$tmp" ;;
    parquet)
      if [ ! -x "$VENV/bin/python" ]; then
        python3 -m venv "$VENV" > "$R/pip.log" 2>&1 && "$VENV/bin/pip" install -q pyarrow >> "$R/pip.log" 2>&1 \
          || { nota "$nome: pyarrow nao instalou, veja pip.log"; rm -f "$arq"; return 1; }
      fi
      "$VENV/bin/python" -I "$BASE/parquet_para_txt.py" "$arq" "$tmp" 2>> "$R/pip.log" \
        || { nota "$nome: conversao do parquet falhou, veja pip.log"; rm -f "$arq" "$tmp"; return 1; }
      ;;
  esac
  [ -s "$tmp" ] || { nota "$nome: conversao vazia"; rm -f "$arq" "$tmp"; return 1; }
  mv "$tmp" "$saida"
  rm -f "$arq"
}

ULTIMO_STATUS=
# rodar NOME VERTICES ARESTAS DIAS JANELA_S
rodar() {
  local nome=$1 v=$2 e=$3 dias=$4 tws=$5 horas base inicio cod o0 o1 status rel pico cic lei enu espera=0
  horas=$(awk -v s="$tws" 'BEGIN { printf "%.2f", s / 3600 }')
  base="$R/execucoes/${nome}_tws${tws}_n${THREADS}"
  # O lote sequencial pode usar até 25 GB: espera sobrar memória antes de começar.
  while [ "$(awk '/MemAvailable/{print $2}' /proc/meminfo)" -lt $((CAP_KB + 2000000)) ] && [ "$espera" -lt 240 ]; do
    sleep 60; espera=$((espera + 1))
  done
  inicio=$(date '+%d/%m %H:%M:%S')
  o0=$(awk '/^oom_kill /{print $2}' /proc/vmstat)
  (
    ulimit -c 0
    ulimit -v "$CAP_KB"
    exec /usr/bin/time -v -o "$base.time" taskset -c "$CPUS" nice -n 5 timeout "$LIM" \
      "$EXE" -f "$D/$nome.txt" -algo 5 -tws "$tws" -n "$THREADS" > "$base.out" 2>&1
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
  echo "$nome, $v, $e, $dias, $horas, $THREADS, $status, ${rel:-NA}, ${pico:-NA}, ${cic:-NA}, ${lei:-NA}, ${enu:-NA}, $inicio" >> "$RES"
  ULTIMO_STATUS=$status
}

# instancia NOME TIPO URL JANELA_BASE_S
instancia() {
  local nome=$1 tipo=$2 url=$3 base_s=$4 stats v e dias span f tws
  preparar "$nome" "$tipo" "$url" || return
  stats=$(awk '{ a[$1]; a[$2]; n++; if (mi == "" || $3 < mi) mi = $3; if ($3 > ma) ma = $3 } END { c = 0; for (x in a) c++; print c, n, ma - mi }' "$D/$nome.txt")
  read -r v e span <<< "$stats"
  dias=$((span / 86400))
  for f in $FATORES; do
    tws=$(awk -v b="$base_s" -v f="$f" 'BEGIN { printf "%d", b * f }')
    [ "$tws" -lt 1 ] && tws=1
    rodar "$nome" "$v" "$e" "$dias" "$tws"
    [ "$ULTIMO_STATUS" = terminou ] || { nota "$nome: janela de $tws s nao terminou ($ULTIMO_STATUS)"; break; }
    [ "$tws" -ge "$span" ] && { nota "$nome: janela cobre o periodo inteiro"; break; }
  done
}

SNAP=https://snap.stanford.edu/data
HF=https://huggingface.co/datasets/stanford-star/tgb/resolve/main

if [ -n "${TESTE:-}" ]; then
  instancia collegemsg snap "$SNAP/CollegeMsg.txt.gz" $((96 * 3600))
else
  # Janela base: a do artigo (Tabela 4), quando o grafo está nele.
  instancia bitcoinalpha  bitcoin "$SNAP/soc-sign-bitcoinalpha.csv.gz"   $((3000 * 3600))
  instancia bitcoinotc    bitcoin "$SNAP/soc-sign-bitcoinotc.csv.gz"     $((1000 * 3600))
  instancia collegemsg    snap    "$SNAP/CollegeMsg.txt.gz"              $((96 * 3600))
  instancia email-eu      snap    "$SNAP/email-Eu-core-temporal.txt.gz"  $((144 * 3600))
  instancia mathoverflow  snap    "$SNAP/sx-mathoverflow.txt.gz"         $((288 * 3600))
  instancia higgs         snap    "$SNAP/higgs-activity_time.txt.gz"     $((72 * 3600))
  instancia askubuntu     snap    "$SNAP/sx-askubuntu.txt.gz"            $((336 * 3600))
  instancia superuser     snap    "$SNAP/sx-superuser.txt.gz"            $((168 * 3600))
  instancia nlwiki        konect  http://konect.cc/files/download.tsv.link-dynamic-nlwiki.tar.bz2 1000
  # Fora do artigo: janela base de 6 h, escolha minha.
  instancia tgb-coin      parquet "$HF/tgbl-coin/db/events.parquet"      $((6 * 3600))
  instancia tgb-comment   parquet "$HF/tgbl-comment/db/events.parquet"   $((6 * 3600))
  instancia frwiki        konect  http://konect.cc/files/download.tsv.link-dynamic-frwiki.tar.bz2 1000
fi

echo "FIM $(date '+%d/%m %H:%M:%S')" >> "$RES"
