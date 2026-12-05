"""Portão da GPU nova: roda o ciclos_gpu (-modo dfs) em instâncias reais e confere com o kdfs.

Uso:
    python3 scripts/portao_gpu.py [--so nome1,nome2] [--rep 1] [--saida medicoes/resultados/12-gpu-dfs/portao.csv]

Para cada instância, compara o total, o hash do histograma inteiro, o avanço e o dp com a execução de referência
do kdfs na bateria final (medicoes/resultados/11-bateria-final/execucoes.csv, mesma variante b0/b1, balde 1 h).
Também mostra o tempo justo da GPU (cópia + contagem, mediana de --rep execuções) ao lado das medianas da CPU
de 16 threads, da melhor sequencial (1 thread) e da GPU antiga, tiradas do mesmo CSV.
"""

import argparse
import csv
import hashlib
import os
import re
import statistics
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
CSV_REF = RAIZ / "medicoes/resultados/11-bateria-final/execucoes.csv"
GPU = RAIZ / "build/ciclos_gpu"
DADOS = Path(os.environ.get("DADOS", Path.home() / "teste_ciclos/dados"))

# (instância como no CSV, variante b0/b1)
INSTANCIAS = [
    ("wiki-talk 1 h", "b0"), ("wiki-talk 12 h", "b0"),
    ("wiki-talk 72 h", "b0"), ("wiki-talk 72 h", "b1"),
    ("bitcoinotc 1000 h", "b0"), ("bitcoinalpha 3000 h", "b0"),
    ("stackoverflow 24 h", "b0"), ("stackoverflow 24 h", "b1"),
    ("aml-hi-medium 720 h", "b0"), ("aml-hi-medium 720 h", "b1"),
    ("grafo mínimo 91 arestas", "b1"), ("collegemsg 48 h", "b1"),
    ("email-eu 72 h", "b1"), ("email-eu 144 h", "b1"), ("higgs 72 h", "b1"),
    ("wiki-talk 144 h", "b1"), ("mathoverflow 288 h", "b1"), ("askubuntu 336 h", "b1"),
    ("superuser 168 h", "b1"), ("nlwiki 1000 s", "b1"), ("stackoverflow 66 h", "b1"),
]


def referencias():
    linhas = [r for r in csv.DictReader(open(CSV_REF))
              if r["status"] == "ok" and r["aquecimento"] not in ("1", "True", "true")
              and r["k"] in ("0", "") and r["balde_s"] in ("3600", "")]
    ref = {}
    for r in linhas:
        chave = (r["instancia"], r["variante"], r["threads"])
        ref.setdefault(chave, []).append(r)
    return ref


def mediana(rs, campo="tempo_contagem_s"):
    v = [float(r.get("tempo_gpu_justo_s") or r[campo]) for r in rs if (r.get("tempo_gpu_justo_s") or r[campo])]
    return statistics.median(v) if v else None


def extrai(texto):
    hist = re.findall(r"^(\d+), (\d+)$", texto, re.M)
    tot = re.findall(r"^Total, (\d+)$", texto, re.M)

    def b(p):
        m = re.findall(p, texto, re.M)
        return m[-1] if m else ""
    return {
        "total": tot[-1] if tot else "",
        "hash_hist": hashlib.sha256("\n".join(f"{a},{c}" for a, c in hist).encode()).hexdigest()[:16] if hist else "",
        "avanco": b(r"avanco=(\d+)"), "dp": b(r"dp=(\d+)"),
        "copia": b(r"copia para a GPU: ([0-9.]+)"), "contagem": b(r"\| contagem: ([0-9.]+)"),
        "fase1": b(r"fase 1 ([0-9.]+) s"), "fase2": b(r"fase 2 ([0-9.]+) s"),
        "lanes": b(r"lanes ativas ([0-9.]+)%"), "ocio_f1": b(r"ociosidade ([0-9.]+)%"),
        "quentes": b(r"grupos quentes (\d+)"), "ondas": b(r"ondas (\d+)"), "vram": b(r"em uso: ([0-9.]+) GB"),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--so", default="")
    ap.add_argument("--rep", type=int, default=1)
    ap.add_argument("--saida", default=str(RAIZ / "medicoes/resultados/12-gpu-dfs/portao.csv"))
    ap.add_argument("--limite", type=int, default=3600)
    a = ap.parse_args()
    ref = referencias()
    so = [x.strip() for x in a.so.split(",") if x.strip()]
    Path(a.saida).parent.mkdir(parents=True, exist_ok=True)
    novo = not Path(a.saida).exists()
    f = open(a.saida, "a", newline="")
    w = csv.writer(f)
    if novo:
        w.writerow(["inicio", "instancia", "variante", "rep", "status", "confere", "total", "hash_hist", "avanco", "dp",
                    "tempo_copia_s", "tempo_contagem_s", "tempo_gpu_justo_s", "fase1_s", "fase2_s", "lanes_pct",
                    "ocio_f1_pct", "quentes", "ondas", "vram_gb", "cpu16_s", "seq_s", "gpu_antiga_s", "comando"])
    falhas = 0
    for inst, var in INSTANCIAS:
        if so and not any(s in f"{inst} {var}" for s in so):
            continue
        r16 = ref.get((inst, var, "16")) or ref.get((inst, var, "1"))
        if not r16:
            print(f"{inst} {var}: sem referência no CSV, pulado")
            continue
        r0 = r16[0]
        arq = r0["arquivo"] if r0["arquivo"].startswith("/") else str(DADOS / r0["arquivo"])
        if not Path(arq).exists():  # arquivos gerados pela bateria (o grafo mínimo) ficam junto do CSV
            arq = str(CSV_REF.parent / r0["arquivo"])
        cmd = [str(GPU), "-f", arq, "-tws", r0["delta_s"], "-bundles", "1" if var == "b1" else "0"]
        cpu16 = mediana(ref.get((inst, var, "16"), []))
        seq = min([m for m in (mediana(ref.get((inst, v, "1"), [])) for v in ("b0", "b1")) if m] or [None]) \
            if any(ref.get((inst, v, "1")) for v in ("b0", "b1")) else None
        gant = mediana(ref.get((inst, "gpu", "1"), [])) if var == "b0" else None
        tempos = []
        for rep in range(a.rep):
            ini = time.strftime("%Y-%m-%d %H:%M:%S")
            try:
                p = subprocess.run(cmd, capture_output=True, text=True, timeout=a.limite)
                texto, st = p.stdout + p.stderr, p.returncode
            except subprocess.TimeoutExpired:
                texto, st = "", -1
            x = extrai(texto)
            ok = (st == 0 and x["total"] == r0["total"] and x["hash_hist"] == r0["hash_hist"]
                  and x["avanco"] == r0["avanco"] and (var == "b0" or x["dp"] == r0["dp"]))
            justo = float(x["copia"] or 0) + float(x["contagem"] or 0) if st == 0 else None
            if justo:
                tempos.append(justo)
            w.writerow([ini, inst, var, rep, "ok" if st == 0 else f"codigo {st}", int(ok), x["total"], x["hash_hist"],
                        x["avanco"], x["dp"], x["copia"], x["contagem"], f"{justo:.3f}" if justo else "", x["fase1"],
                        x["fase2"], x["lanes"], x["ocio_f1"], x["quentes"], x["ondas"], x["vram"],
                        f"{cpu16:.3f}" if cpu16 else "", f"{seq:.3f}" if seq else "", f"{gant:.3f}" if gant else "",
                        " ".join(cmd)])
            f.flush()
            if not ok:
                falhas += 1
                print(f"{inst} {var}: FALHOU (código {st}; total {x['total']} × {r0['total']}, hash {x['hash_hist']} × "
                      f"{r0['hash_hist']}, avanço {x['avanco']} × {r0['avanco']}, dp {x['dp']} × {r0['dp']})")
                break
        if tempos:
            t = statistics.median(tempos)
            print(f"{inst} {var}: confere | GPU {t:.2f} s | CPU16 {cpu16 or float('nan'):.2f} s ({(cpu16 or 0) / t:.2f}×)"
                  f" | 1 thread {seq or float('nan'):.1f} s ({(seq or 0) / t:.1f}×)"
                  + (f" | GPU antiga {gant:.2f} s" if gant else ""), flush=True)
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
