#!/usr/bin/env bash
# Teste noturno do hub labeling: PLL sequencial (1 thread) no LiveJournal e,
# se ele terminar em menos de 3 h, também no Pokec.
# Mede o tempo de relógio e o pico de memória (RAM) de cada um.
#
# Rodar (Linux; no Windows, use o WSL2), num terminal:
#   sudo apt install -y git build-essential curl time      # se faltar algo
#   systemd-inhibit --what=sleep:idle nohup bash teste_pll.sh > teste_pll.log 2>&1 &
# O systemd-inhibit impede o PC de suspender durante a noite.
# Pode fechar o terminal depois. De manhã: tail -n 30 teste_pll.log
#
# Opcional: LIMITE (padrão 12h) e DIR (padrão ~/teste_hub), por exemplo
#   LIMITE=10h bash teste_pll.sh

set -uo pipefail
LIMITE="${LIMITE:-12h}"
DIR="${DIR:-$HOME/teste_hub}"
TRES_HORAS=$((3 * 3600))

falha() { echo "ERRO: $*"; exit 1; }

for cmd in git make g++ curl awk sort zcat timeout; do
  command -v "$cmd" >/dev/null || falha "falta o comando '$cmd' (sudo apt install -y git build-essential curl)"
done
[ -x /usr/bin/time ] || falha "falta o /usr/bin/time (sudo apt install -y time)"

mkdir -p "$DIR" && cd "$DIR" || falha "não consegui entrar em $DIR"

echo "=== Máquina ($(date))"
echo "CPU: $(lscpu | awk -F: '/Model name/{gsub(/^ +/,"",$2); print $2; exit}') | núcleos: $(nproc)"
free -h | awk '/Mem:|Swap:/'
command -v nvidia-smi >/dev/null && nvidia-smi --query-gpu=name,memory.total --format=csv,noheader
echo

# 1. Compilar o PLL (código público dos autores, Akiba, Iwata e Yoshida, 2013)
if [ ! -d pruned-landmark-labeling ]; then
  git clone https://github.com/iwiwi/pruned-landmark-labeling.git || falha "git clone do PLL"
fi
make -C pruned-landmark-labeling > make.log 2>&1 || { tail make.log; falha "make do PLL"; }
BIN="$DIR/pruned-landmark-labeling/bin/construct_index"
QRY="$DIR/pruned-landmark-labeling/bin/query_distance"
[ -x "$BIN" ] || { ls pruned-landmark-labeling/bin; falha "não achei bin/construct_index; veja o README do repositório"; }

# 2. Teste num grafo minúsculo (ciclo 0-1-2-3-0) para conferir o formato de entrada
printf '0\t1\n1\t2\n2\t3\n3\t0\n' > mini.tsv
"$BIN" mini.tsv mini.idx > mini.out 2>&1 || { cat mini.out; falha "o PLL não rodou no grafo de teste"; }
if [ -x "$QRY" ]; then
  resp=$(echo "0 2" | "$QRY" mini.idx 2>&1)
  echo "Teste: distância(0, 2) no ciclo de 4 vértices deveria ser 2. O PLL respondeu: $resp"
fi
echo "PLL compilado e testado."
echo

# 3. Baixar e preparar os grafos do SNAP: tira comentários e laços e deixa
#    cada aresta uma vez só (o PLL trata o grafo como não direcionado)
preparar() {  # $1 = nome, $2 = URL
  [ -s "$1.tsv" ] && return
  echo "Baixando e preparando $1..."
  curl -L --fail -s -o "$1.txt.gz" "$2" || falha "download de $1"
  zcat "$1.txt.gz" | tr -d "\r" \
    | awk '!/^#/ && NF >= 2 && $1 != $2 { if ($1 + 0 < $2 + 0) print $1 "\t" $2; else print $2 "\t" $1 }' \
    | LC_ALL=C sort -u -S 25% -T "$DIR" > "$1.tsv" || falha "preparo de $1"
  echo "$1: $(wc -l < "$1.tsv") arestas"
}

# 4. Rodar o PLL com limite de tempo, medindo tempo e pico de memória.
#    O índice é descartado (/dev/null) para não encher o disco.
rodar() {  # $1 = nome
  echo "=== $1: início $(date +%H:%M)"
  ( while sleep 600; do
      echo "$(date +%H:%M) $(free -m | awk '/Mem:/{printf "RAM usada: %s de %s MB", $3, $2} /Swap:/{printf " | swap usada: %s MB", $3}')"
    done ) > "$1.mem" &
  local mon=$!
  local ini; ini=$(date +%s)
  /usr/bin/time -v -o "$1.time" timeout "$LIMITE" "$BIN" "$1.tsv" /dev/null > "$1.out" 2>&1
  local cod=$?
  local dur=$(( $(date +%s) - ini ))
  kill "$mon" 2>/dev/null
  local pico
  pico=$(awk -F: '/Maximum resident set size/{gsub(/ /, "", $2); printf "%.1f", $2 / 1048576}' "$1.time")
  local st
  case $cod in
    0)   st="terminou" ;;
    124) st="NÃO terminou em $LIMITE" ;;
    137) st="morto (provável falta de memória)" ;;
    *)   st="erro (código $cod; veja $DIR/$1.out)" ;;
  esac
  printf '%s: %s | tempo %dh%02dm | pico de RAM %s GB\n' "$1" "$st" $((dur / 3600)) $((dur % 3600 / 60)) "$pico" | tee -a resumo.txt
  echo "$cod $dur" > "$1.status"
}

preparar livejournal https://snap.stanford.edu/data/soc-LiveJournal1.txt.gz
preparar pokec https://snap.stanford.edu/data/soc-pokec-relationships.txt.gz
echo

: > resumo.txt
rodar livejournal
read -r cod dur < livejournal.status
if [ "$cod" -eq 0 ] && [ "$dur" -lt "$TRES_HORAS" ]; then
  rodar pokec
else
  echo "Pokec não foi rodado: o LiveJournal já decide." | tee -a resumo.txt
fi

echo
echo "=== Resumo ($(date))"
cat resumo.txt
echo "Uso de RAM e swap ao longo da noite: $DIR/livejournal.mem"
cat <<'EOF'

Regra de decisão:
- LiveJournal ou Pokec passou de 12 h, ou foi morto por falta de memória
  (ou a swap cresceu muito no .mem): o hub labeling se sustenta.
- LiveJournal e Pokec terminaram em menos de 3 h, com pico de RAM abaixo da
  RAM do PC: o hub labeling cai.
- Entre 3 e 12 h: necessidade fraca; comparem com o PC-stable.
EOF
