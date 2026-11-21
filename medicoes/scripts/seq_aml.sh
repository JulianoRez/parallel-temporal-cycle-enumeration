#!/bin/bash
# AML HI-Medium, janela de 144 h, em 1 thread: 2SCENT com e sem source detection.
source ~/teste_ciclos/deps/tbb/bin/tbbvars.sh intel64 linux auto_tbbroot
R=~/teste_ciclos/varredura_aml/sequencial; mkdir -p "$R"; cd "$R" || exit 1
for algo in 9 10; do
  ( ulimit -c 0; ulimit -v 18000000; exec /usr/bin/time -v -o a$algo.time timeout 60m ~/teste_ciclos/build/cycle -f ~/teste_ciclos/dados/aml-hi-medium.txt -algo $algo -tw 144 -n 1 > a$algo.out 2>&1 )
  echo "algo $algo: codigo $? | $(grep -E 'Elapsed' a$algo.time | awk '{print $NF}') | pico $(awk '/Maximum resident/{printf "%.0f MB", $NF/1024}' a$algo.time) | $(grep -E '^Graph read|^Preprocessing|^Total time|^Total,' a$algo.out | tr '\n' ' ')" >> resumo.txt
done
echo FIM >> resumo.txt
