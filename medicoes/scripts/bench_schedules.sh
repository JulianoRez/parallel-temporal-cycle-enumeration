#!/bin/bash
# Comparação de schedules OpenMP (static, dynamic com vários chunks, guided), modo seeds (mid-grained)
# e batching de grupos em tasks (-chunk 1, 16, 64) sobre src/cpu/paralelo.cpp.
set -euo pipefail

export OMP_PROC_BIND=true
export OMP_PLACES=cores

OUT_CSV="${1:-build/bench_schedules.csv}"
mkdir -p "$(dirname "$OUT_CSV")"
echo "graph,tw_h,bundles,label,mode,sched,chunk,threads,total_cycles,read_s,enum_s,wall_s,peak_rss_mb,t_min_s,t_avg_s,t_max_s,imbalance,tasks_donated,lb_groups" > "$OUT_CSV"

declare -A REF_TOTAL

run_cfg() {
  local g=$1 tw=$2 b=$3 label=$4 mode=$5 sched=$6 chunk=$7 n=$8
  local key="${g}_${tw}_${b}"
  local tmp_out=/tmp/sch.out tmp_err=/tmp/sch.err tmp_time=/tmp/sch.time

  if [ "$mode" = "seq" ]; then
    /usr/bin/time -v -o "$tmp_time" ./build/sequencial -f "dados/$g.txt" -tw "$tw" -bundles "$b" > "$tmp_out" 2> "$tmp_err"
  else
    /usr/bin/time -v -o "$tmp_time" ./build/paralelo -f "dados/$g.txt" -tw "$tw" -bundles "$b" \
      -n "$n" -modo "$mode" -sched "$sched" -chunk "$chunk" > "$tmp_out" 2> "$tmp_err"
  fi

  local tot read_s enum_s wall_s rss_mb tmin tavg tmax imbal td lbg
  tot=$(awk -F', ' '/^Total, /{print $2}' "$tmp_out")
  read_s=$(awk '/^Leitura:/{print $2}' "$tmp_err")
  enum_s=$(awk '/^Contagem:/{print $2}' "$tmp_err")
  wall_s=$(awk '/Elapsed \(wall clock\)/{ n=split($NF,p,":"); s=0; for(i=1;i<=n;i++) s=s*60+p[i]; printf "%.3f", s }' "$tmp_time")
  rss_mb=$(awk '/Maximum resident/{ printf "%.1f", $NF/1024.0 }' "$tmp_time")

  if [ "$mode" = "seq" ]; then
    REF_TOTAL["$key"]="$tot"
    tmin="$enum_s"; tavg="$enum_s"; tmax="$enum_s"; imbal="1.000"; td="0"; lbg="0"
  else
    if [ -n "${REF_TOTAL[$key]:-}" ] && [ "$tot" != "${REF_TOTAL[$key]}" ]; then
      echo "ERROR: mismatch on $key $label n=$n: got $tot expected ${REF_TOTAL[$key]}" >&2
      exit 1
    fi
    tmin=$(sed -n 's/.*t_min=\([0-9.]*\) s.*/\1/p' "$tmp_err")
    tavg=$(sed -n 's/.*t_avg=\([0-9.]*\) s.*/\1/p' "$tmp_err")
    tmax=$(sed -n 's/.*t_max=\([0-9.]*\) s.*/\1/p' "$tmp_err")
    imbal=$(sed -n 's/.*imbalance=\([0-9.]*\)x.*/\1/p' "$tmp_err")
    td=$(sed -n 's/.*tarefas_doadas=\([0-9]*\).*/\1/p' "$tmp_err")
    lbg=$(sed -n 's/.*lb_groups=\([0-9]*\).*/\1/p' "$tmp_err")
  fi

  printf "%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s\n" \
    "$g" "$tw" "$b" "$label" "$mode" "$sched" "$chunk" "$n" "$tot" "$read_s" "$enum_s" "$wall_s" \
    "$rss_mb" "$tmin" "$tavg" "$tmax" "$imbal" "$td" "$lbg" | tee -a "$OUT_CSV"
}

sweep_workload() {
  local g=$1 tw=$2 b=$3
  echo "=== Schedule sweep: $g tw=${tw}h bundles=$b ==="
  run_cfg "$g" "$tw" "$b" "seq"             seq    none    0   1
  for n in 6 12; do
    run_cfg "$g" "$tw" "$b" "static_blk"    coarse static  0   "$n"
    run_cfg "$g" "$tw" "$b" "static_64"     coarse static  64  "$n"
    run_cfg "$g" "$tw" "$b" "dynamic_1"     coarse dynamic 1   "$n"
    run_cfg "$g" "$tw" "$b" "dynamic_16"    coarse dynamic 16  "$n"
    run_cfg "$g" "$tw" "$b" "dynamic_64"    coarse dynamic 64  "$n"
    run_cfg "$g" "$tw" "$b" "dynamic_256"   coarse dynamic 256 "$n"
    run_cfg "$g" "$tw" "$b" "guided_1"      coarse guided  1   "$n"
    run_cfg "$g" "$tw" "$b" "guided_16"     coarse guided  16  "$n"
    run_cfg "$g" "$tw" "$b" "seeds_dyn16"   seeds  dynamic 16  "$n"
    run_cfg "$g" "$tw" "$b" "tasks_blk1"    tasks  dynamic 1   "$n"
    run_cfg "$g" "$tw" "$b" "tasks_blk16"   tasks  dynamic 16  "$n"
    run_cfg "$g" "$tw" "$b" "tasks_blk64"   tasks  dynamic 64  "$n"
  done
}

sweep_workload wiki-talk-temporal 72 1
sweep_workload collegemsg         64 1
sweep_workload bitcoinotc         800 0
sweep_workload email-eu           84 1

echo "=== Extreme straggler spot check (12T): bitcoinotc tw=1000h bundles=0 ==="
# seq já conhecido = 237.732 s, Total = 1165283683
REF_TOTAL["bitcoinotc_1000_0"]="1165283683"
run_cfg bitcoinotc 1000 0 "static_blk"  coarse static  0  12
run_cfg bitcoinotc 1000 0 "dynamic_1"   coarse dynamic 1  12
run_cfg bitcoinotc 1000 0 "dynamic_64"  coarse dynamic 64 12
run_cfg bitcoinotc 1000 0 "guided_1"    coarse guided  1  12
run_cfg bitcoinotc 1000 0 "seeds_dyn16" seeds  dynamic 16 12
run_cfg bitcoinotc 1000 0 "tasks_blk1"  tasks  dynamic 1  12
run_cfg bitcoinotc 1000 0 "tasks_blk16" tasks  dynamic 16 12

echo "DONE! Results saved to $OUT_CSV"
