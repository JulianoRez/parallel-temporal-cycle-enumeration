#!/bin/bash
# Benchmark justo das estratégias OpenMP (coarse, lpt, hybrid_lb, tasks) contra src/cpu/sequencial.cpp.
# Mede tempo de leitura, tempo de enumeração, tempo de relógio, pico de RAM (RSS), balanceamento (t_max/t_avg)
# e confere igualdade exata da contagem total de ciclos em todas as execuções.
set -euo pipefail

export OMP_PROC_BIND=true
export OMP_PLACES=cores

OUT_CSV="${1:-build/bench_openmp.csv}"
mkdir -p "$(dirname "$OUT_CSV")"
echo "graph,tw_h,bundles,mode,threads,total_cycles,read_s,enum_s,wall_s,peak_rss_mb,t_min_s,t_avg_s,t_max_s,imbalance,tasks_donated,lb_groups,lb_max_f2" > "$OUT_CSV"

declare -A REF_TOTAL

run_one() {
  local g=$1 tw=$2 b=$3 mode=$4 n=$5
  local key="${g}_${tw}_${b}"
  local tmp_out=/tmp/bench_one.out
  local tmp_err=/tmp/bench_one.err
  local tmp_time=/tmp/bench_one.time

  if [ "$mode" = "seq" ]; then
    /usr/bin/time -v -o "$tmp_time" ./build/sequencial -f "dados/$g.txt" -tw "$tw" -bundles "$b" > "$tmp_out" 2> "$tmp_err"
  else
    /usr/bin/time -v -o "$tmp_time" ./build/paralelo -f "dados/$g.txt" -tw "$tw" -bundles "$b" -n "$n" -modo "$mode" > "$tmp_out" 2> "$tmp_err"
  fi

  local tot read_s enum_s wall_s rss_mb tmin tavg tmax imbal td lbg lbf2
  tot=$(awk -F', ' '/^Total, /{print $2}' "$tmp_out")
  read_s=$(awk '/^Leitura:/{print $2}' "$tmp_err")
  enum_s=$(awk '/^Contagem:/{print $2}' "$tmp_err")
  wall_s=$(awk '/Elapsed \(wall clock\)/{ n=split($NF,p,":"); s=0; for(i=1;i<=n;i++) s=s*60+p[i]; printf "%.3f", s }' "$tmp_time")
  rss_mb=$(awk '/Maximum resident/{ printf "%.1f", $NF/1024.0 }' "$tmp_time")

  if [ "$mode" = "seq" ]; then
    REF_TOTAL["$key"]="$tot"
    tmin="$enum_s"; tavg="$enum_s"; tmax="$enum_s"; imbal="1.000"; td="0"; lbg="0"; lbf2="0"
  else
    if [ -n "${REF_TOTAL[$key]:-}" ] && [ "$tot" != "${REF_TOTAL[$key]}" ]; then
      echo "ERROR: mismatch on $key mode=$mode n=$n: got $tot expected ${REF_TOTAL[$key]}" >&2
      exit 1
    fi
    tmin=$(sed -n 's/.*t_min=\([0-9.]*\) s.*/\1/p' "$tmp_err")
    tavg=$(sed -n 's/.*t_avg=\([0-9.]*\) s.*/\1/p' "$tmp_err")
    tmax=$(sed -n 's/.*t_max=\([0-9.]*\) s.*/\1/p' "$tmp_err")
    imbal=$(sed -n 's/.*imbalance=\([0-9.]*\)x.*/\1/p' "$tmp_err")
    td=$(sed -n 's/.*tarefas_doadas=\([0-9]*\).*/\1/p' "$tmp_err")
    lbg=$(sed -n 's/.*lb_groups=\([0-9]*\).*/\1/p' "$tmp_err")
    lbf2=$(sed -n 's/.*lb_max_f2=\([0-9]*\).*/\1/p' "$tmp_err")
  fi

  printf "%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s\n" \
    "$g" "$tw" "$b" "$mode" "$n" "$tot" "$read_s" "$enum_s" "$wall_s" "$rss_mb" \
    "$tmin" "$tavg" "$tmax" "$imbal" "$td" "$lbg" "$lbf2" | tee -a "$OUT_CSV"
}

echo "=== [1/6] bitcoinotc tw=800h bundles=0 (full scaling 1,2,4,6,12) ==="
run_one bitcoinotc 800 0 seq 1
for m in coarse lpt hybrid_lb tasks; do
  for n in 1 2 4 6 12; do
    run_one bitcoinotc 800 0 "$m" "$n"
  done
done

echo "=== [2/6] collegemsg tw=64h bundles=1 (full scaling 1,2,4,6,12) ==="
run_one collegemsg 64 1 seq 1
for m in coarse lpt hybrid_lb tasks; do
  for n in 1 2 4 6 12; do
    run_one collegemsg 64 1 "$m" "$n"
  done
done

echo "=== [3/6] email-eu tw=84h bundles=1 (seq + 6T + 12T) ==="
run_one email-eu 84 1 seq 1
for m in coarse lpt hybrid_lb tasks; do
  for n in 6 12; do
    run_one email-eu 84 1 "$m" "$n"
  done
done

echo "=== [4/6] wiki-talk-temporal tw=72h bundles=1 (seq + 1T + 6T + 12T) ==="
run_one wiki-talk-temporal 72 1 seq 1
for m in coarse lpt hybrid_lb tasks; do
  for n in 1 6 12; do
    run_one wiki-talk-temporal 72 1 "$m" "$n"
  done
done

echo "=== [5/6] wiki-talk-temporal tw=72h bundles=0 (full scaling 1,2,4,6,12) ==="
run_one wiki-talk-temporal 72 0 seq 1
for m in coarse lpt hybrid_lb tasks; do
  for n in 2 4 6 12; do
    run_one wiki-talk-temporal 72 0 "$m" "$n"
  done
done

echo "=== [6/6] bitcoinotc tw=1000h bundles=0 (heavy straggler stress test: seq + 6T + 12T) ==="
run_one bitcoinotc 1000 0 seq 1
for m in coarse lpt hybrid_lb tasks; do
  for n in 6 12; do
    run_one bitcoinotc 1000 0 "$m" "$n"
  done
done

echo "DONE! Results written to $OUT_CSV"
