#!/usr/bin/env bash
# Teste do PC-stable na rede Link (724 variáveis, 5000 amostras):
#   - Fast-BNS sequencial (1 thread), o melhor código sequencial publicado
#   - GPUCSL, se houver GPU NVIDIA
#
# São três fases, rodadas com: bash teste_pcstable.sh <fase>
#
#   preparar  (agora, uns 20 a 30 min)
#     Compila o FastPGM (o Fast-BNS foi incorporado a ele), roda o exemplo
#     padrão (Alarm, 1 thread), baixa a Link e gera as amostras com o R.
#     No fim, mostra o formato do arquivo de treino do Alarm ao lado do
#     arquivo da Link: os dois precisam estar no mesmo formato e com o mesmo
#     tipo de nome antes da fase "rodar". Se não estiverem, mande as
#     primeiras linhas dos dois.
#
#   gpu  (hoje à tarde ou à noite, só no PC com GPU NVIDIA; limite de 2 h)
#     Roda o GPUCSL na mesma amostra. Antes, instale:
#       python3 -m venv ~/venv-gpucsl && . ~/venv-gpucsl/bin/activate
#       pip install cupy-cuda12x gpucsl     # use o cupy da sua versão do CUDA
#     e rode a fase com o venv ativado.
#
#   rodar  (à noite, até 12 h)
#     systemd-inhibit --what=sleep:idle nohup bash teste_pcstable.sh rodar > teste_pcstable.log 2>&1 &
#     De manhã: tail -n 20 teste_pcstable.log
#
# Opcional: DIR (padrão ~/teste_pc), LIMITE (padrão 12h),
#           TREINO (padrão link/link_s5000), o caminho passado ao -f2.

set -uo pipefail
DIR="${DIR:-$HOME/teste_pc}"
LIMITE="${LIMITE:-12h}"
TREINO="${TREINO:-link/link_s5000}"
FASE="${1:-}"
PASTA_SCRIPT="$(cd "$(dirname "$0")" && pwd)"   # onde estão este script e o gerar_link.R

falha() { echo "ERRO: $*"; exit 1; }
[ -x /usr/bin/time ] || falha "falta o /usr/bin/time (sudo apt install -y time)"
mkdir -p "$DIR" && cd "$DIR" || falha "não consegui entrar em $DIR"

medir() {  # $1 = nome, $2 = limite, resto = comando
  local nome=$1 lim=$2; shift 2
  local ini; ini=$(date +%s)
  /usr/bin/time -v -o "$DIR/$nome.time" timeout "$lim" "$@" > "$DIR/$nome.out" 2>&1
  local cod=$?
  local dur=$(( $(date +%s) - ini ))
  local pico
  pico=$(awk -F: '/Maximum resident set size/{gsub(/ /, "", $2); printf "%.2f", $2 / 1048576}' "$DIR/$nome.time")
  local st
  case $cod in
    0)   st="terminou" ;;
    124) st="NÃO terminou em $lim" ;;
    137) st="morto (provável falta de memória)" ;;
    *)   st="erro (código $cod; veja $DIR/$nome.out)" ;;
  esac
  printf '%s: %s | tempo %dh%02dm%02ds | pico de RAM %s GB\n' "$nome" "$st" \
    $((dur / 3600)) $((dur % 3600 / 60)) $((dur % 60)) "$pico" | tee -a "$DIR/resumo.txt"
}

case "$FASE" in
preparar)
  for cmd in git cmake make g++ curl gunzip Rscript timeout; do
    command -v "$cmd" >/dev/null || falha "falta '$cmd' (sudo apt install -y git cmake build-essential curl r-base)"
  done
  echo "=== Máquina"
  echo "CPU: $(lscpu | awk -F: '/Model name/{gsub(/^ +/,"",$2); print $2; exit}') | núcleos: $(nproc)"
  free -h | awk '/Mem:/'
  command -v nvidia-smi >/dev/null && nvidia-smi --query-gpu=name,memory.total --format=csv,noheader

  if [ ! -d FastPGM ]; then
    git clone --recursive https://github.com/jjiantong/FastPGM.git || falha "git clone do FastPGM"
  fi
  mkdir -p FastPGM/build && cd FastPGM/build || falha "pasta build"
  { cmake -DCMAKE_BUILD_TYPE=Release .. && make -j"$(nproc)"; } > build.log 2>&1 \
    || { tail -20 build.log; falha "compilação do FastPGM"; }
  [ -x ./fastpgm ] || falha "não achei o executável BayesianNetwork"

  echo; echo "=== Exemplo padrão (PC-stable, 1 thread, Alarm)"
  medir alarm 30m ./fastpgm

  echo; echo "=== Rede Link"
  mkdir -p ../dataset/link && cd ../dataset/link || falha "pasta dataset/link"
  [ -s link.bif ] || { curl -L --fail -s -o link.bif.gz https://www.bnlearn.com/bnrepository/link/link.bif.gz && gunzip -f link.bif.gz; } \
    || falha "download da Link (procure link.bif em https://www.bnlearn.com/bnrepository/)"
  cp "$PASTA_SCRIPT/gerar_link.R" . 2>/dev/null || true
  [ -f gerar_link.R ] || falha "deixe o gerar_link.R na mesma pasta deste script"
  Rscript gerar_link.R || falha "geração das amostras no R"

  echo; echo "=== Formato do treino do Alarm (o da Link precisa ficar igual)"
  ls -l ../alarm
  for f in ../alarm/alarm_s5000*; do echo "--- $f"; head -c 400 "$f"; echo; done
  echo "--- link_s5000_nomes.csv"; head -c 400 link_s5000_nomes.csv; echo
  echo "--- link_s5000.csv"; head -c 400 link_s5000.csv; echo
  cat <<EOF

Próximo passo: deixe em dataset/link um arquivo no mesmo formato e com o
mesmo tipo de nome do alarm_s5000 (mesma extensão, separador, cabeçalho e
estados por nome ou por número). Se o alarm_s5000 tiver extensão, use
TREINO=link/<nome sem ou com extensão, igual ao padrão do alarm> na fase rodar.
EOF
  ;;

gpu)
  command -v nvidia-smi >/dev/null || falha "sem GPU NVIDIA nesta máquina"
  python3 -c "import gpucsl" 2>/dev/null || falha "gpucsl não instalado (veja o topo do script)"
  CSV="$DIR/FastPGM/dataset/link/link_s5000.csv"
  [ -s "$CSV" ] || falha "não achei $CSV (rode a fase preparar ou copie o arquivo)"
  mkdir -p "$DIR/saida_gpucsl"
  echo "=== GPUCSL na Link ($(date +%H:%M))"
  medir gpucsl 2h python3 -m gpucsl --discrete -d "$CSV" -o "$DIR/saida_gpucsl" -a 0.05
  ;;

rodar)
  cd "$DIR/FastPGM/build" 2>/dev/null || falha "rode antes: bash teste_pcstable.sh preparar"
  echo "=== Fast-BNS sequencial na Link ($(date +%H:%M)), treino: $TREINO"
  medir fastbns_link "$LIMITE" ./fastpgm -j 0 -m 0 -t 1 -a 0.05 \
    -f1 link/link.bif -f2 "$TREINO"
  echo
  echo "=== Resumo ($(date))"
  cat "$DIR/resumo.txt"
  cat <<'EOF'

Regra de decisão:
- Fast-BNS na Link passou de 3 h: o PC-stable se sustenta na pergunta "precisa?".
- Terminou em menos de 3 h: o PC-stable perde esse argumento.
- GPUCSL resolveu a Link em minutos: sem MPI ou o híbrido CPU+GPU, o projeto
  fica perto de refazer o GPUCSL.
Confiram também no .out que o Fast-BNS leu as 724 variáveis e 5000 amostras.
EOF
  ;;

*)
  echo "Uso: bash teste_pcstable.sh preparar | gpu | rodar"
  exit 1
  ;;
esac
