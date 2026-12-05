"""Roda uma instância pesada nos três programas do repositório (CPU 16 threads, GPU, CPU 1 thread), em sequência.

Uso: python3 scripts/mede_pesada.py ARQUIVO JANELA_H [SAIDA_DIR]
     (roda desacoplado: setsid nohup python3 scripts/mede_pesada.py ... > log 2>&1 < /dev/null &)

Ordem: paralelo.cpp com 16 threads (OMP_PROC_BIND=true OMP_PLACES=cores), ciclos_gpu, sequencial.cpp; todos com
-bundles 1. Cada um tem um limite de tempo (variáveis LIMITE_CPU16_H, LIMITE_GPU_H, LIMITE_SEQ_H; padrão 24, 24 e
72 h); quem passa do limite fica registrado como "> limite". No fim confere se os histogramas, o avanço e o dp
batem entre os programas que terminaram. Grava execucoes.csv e a saída completa de cada um em SAIDA_DIR.
"""
import csv
import hashlib
import os
import re
import subprocess
import sys
import time

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.expanduser("~/ciclos-temporais-main")
ARQ, JANELA = sys.argv[1], sys.argv[2]
SAIDA = sys.argv[3] if len(sys.argv) > 3 else f"{RAIZ}/medicoes/resultados/14-instancia-pesada"
os.makedirs(SAIDA, exist_ok=True)
nome = os.path.basename(ARQ).replace(".txt", "")
lim = {k: float(os.environ.get(v, d)) * 3600 for k, v, d in
       (("cpu16", "LIMITE_CPU16_H", 24), ("gpu", "LIMITE_GPU_H", 24), ("seq", "LIMITE_SEQ_H", 72))}
PROGS = [
    ("cpu16", [f"{RAIZ}/build/paralelo_miguel", "-n", "16"], {"OMP_PROC_BIND": "true", "OMP_PLACES": "cores"}),
    ("gpu", [f"{REPO}/build/ciclos_gpu"], {}),
    ("seq", [f"{RAIZ}/build/sequencial_repo"], {}),
]


def log(msg):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), msg, flush=True)


def extrai(t):
    hist = re.findall(r"^(\d+), (\d+)$", t, re.M)
    tot = re.findall(r"^Total, (\d+)$", t, re.M)
    b = lambda p: (re.findall(p, t, re.M) or [""])[-1]
    return {"total": tot[-1] if tot else "",
            "hash": hashlib.sha256("\n".join(f"{x},{c}" for x, c in hist).encode()).hexdigest()[:16] if hist else "",
            "avanco": b(r"avanco=(\d+)"), "dp": b(r"dp=(\d+)"),
            "contagem": b(r"^Contagem: ([0-9.]+)") or b(r"\| contagem: ([0-9.]+)"),
            "copia": b(r"copia para a GPU: ([0-9.]+)"), "maior": hist[-1][0] if hist else ""}


csvf = f"{SAIDA}/execucoes.csv"
novo = not os.path.exists(csvf)
f = open(csvf, "a", newline="")
w = csv.writer(f)
if novo:
    w.writerow(["inicio", "instancia", "janela_h", "programa", "status", "codigo", "relogio_s", "contagem_s", "copia_s",
                "tempo_justo_s", "total", "hash_hist", "avanco", "dp", "maior_ciclo", "comando"])
res = {}
for rot, cmd, env in PROGS:
    cmd = cmd + ["-f", ARQ, "-tw", JANELA, "-bundles", "1"]
    ini = time.strftime("%Y-%m-%d %H:%M:%S")
    log(f"{rot}: começando ({' '.join(cmd)}), limite {lim[rot] / 3600:.0f} h")
    t0 = time.time()
    with open(f"{SAIDA}/{nome}_{JANELA}h_{rot}.txt", "w") as saida:
        try:
            p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                               env=dict(os.environ, **env), timeout=lim[rot])
            texto, cod, status = p.stdout, p.returncode, "ok" if p.returncode == 0 else f"codigo {p.returncode}"
        except subprocess.TimeoutExpired as e:
            texto = (e.stdout or b"").decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
            cod, status = -1, "passou do limite"
        saida.write(texto)
    rel = time.time() - t0
    x = extrai(texto)
    justo = float(x["copia"] or 0) + float(x["contagem"] or 0) if (rot == "gpu" and x["contagem"]) else ""
    w.writerow([ini, nome, JANELA, rot, status, cod, f"{rel:.1f}", x["contagem"], x["copia"],
                f"{justo:.3f}" if justo else "", x["total"], x["hash"], x["avanco"], x["dp"], x["maior"], " ".join(cmd)])
    f.flush()
    res[rot] = (status, x)
    log(f"{rot}: {status} em {rel:.1f} s de relógio | contagem {x['contagem']} s"
        + (f" | tempo justo {justo:.3f} s" if justo else "") + f" | total {x['total']} | maior ciclo {x['maior']}")
ok = [r for r, (st, _) in res.items() if st == "ok"]
for chave in ("hash", "avanco", "dp"):
    vals = {r: res[r][1][chave] for r in ok}
    log(f"conferência {chave}: {'iguais' if len(set(vals.values())) <= 1 else 'DIFERENTES'} {vals}")
log("fim")
