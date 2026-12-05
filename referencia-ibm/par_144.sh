#!/bin/bash
# wiki-talk, janela de 144 h, paralelo: 14 threads, fora do núcleo 0, onde roda o sequencial.
source ~/teste_ciclos/deps/tbb/bin/tbbvars.sh intel64 linux auto_tbbroot
R=~/teste_ciclos/artigo/extra; mkdir -p "$R"; cd "$R" || exit 1
( ulimit -c 0; ulimit -v 18000000; exec /usr/bin/time -v -o a5n14_144h.time taskset -c 1-7,9-15 timeout 120m ~/teste_ciclos/build/cycle -f ~/teste_ciclos/dados/wiki-talk-temporal.txt -algo 5 -tw 144 -n 14 > a5n14_144h.out 2>&1 )
echo "codigo $? fim $(date '+%d/%m %H:%M:%S')" > a5n14_144h.status
