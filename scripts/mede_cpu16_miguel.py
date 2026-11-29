"""Mede a CPU de 16 threads com o paralelo.cpp do Miguel (-modo tasks, como está no GitHub) nas 15 instâncias da tabela.

Uso: python3 scripts/mede_cpu16_miguel.py BIN_PARALELO [SAIDA_CSV]

Protocolo da bateria final: OMP_PROC_BIND=true OMP_PLACES=cores, 16 threads; um aquecimento descartado e mediana de 5
repetições abaixo de 30 s, 3 entre 30 s e 10 min e 1 acima. Tempo = "Contagem" (sem a leitura do arquivo), como na
coluna "Nosso sequencial". Cada execução confere total, hash do histograma, avanço e dp com a referência do kdfs da
bateria final (medicoes/resultados/11-bateria-final/execucoes.csv).
"""
import csv
import hashlib
import os
import re
import statistics
import subprocess
import sys
import time

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DADOS = os.environ.get("DADOS", os.path.expanduser("~/teste_ciclos/dados"))
BIN = sys.argv[1]
SAIDA = sys.argv[2] if len(sys.argv) > 2 else f"{RAIZ}/medicoes/resultados/13-cpu16-miguel/execucoes.csv"
# (instância como no CSV de referência, variante usada na coluna "Nosso sequencial" do README do GitHub)
INST = [("wiki-talk 72 h", "b1"), ("bitcoinotc 1000 h", "b0"), ("bitcoinalpha 3000 h", "b0"),
        ("stackoverflow 24 h", "b1"), ("stackoverflow 66 h", "b1"), ("wiki-talk 144 h", "b1"),
        ("superuser 168 h", "b1"), ("nlwiki 1000 s", "b1"), ("mathoverflow 288 h", "b1"), ("askubuntu 336 h", "b1"),
        ("higgs 72 h", "b1"), ("email-eu 144 h", "b1"), ("email-eu 72 h", "b1"), ("collegemsg 48 h", "b1"),
        ("aml-hi-medium 720 h", "b1")]
so = [x for x in os.environ.get("SO", "").split(",") if x]

ref = {}
for r in csv.DictReader(open(f"{RAIZ}/medicoes/resultados/11-bateria-final/execucoes.csv")):
    if r["status"] == "ok" and r["k"] in ("0", "") and r["balde_s"] in ("3600", "") and r["variante"] in ("b0", "b1"):
        ref.setdefault((r["instancia"], r["variante"]), r)


def extrai(t):
    hist = re.findall(r"^(\d+), (\d+)$", t, re.M)
    tot = re.findall(r"^Total, (\d+)$", t, re.M)
    b = lambda p: (re.findall(p, t, re.M) or [""])[-1]
    return {"total": tot[-1] if tot else "",
            "hash": hashlib.sha256("\n".join(f"{x},{c}" for x, c in hist).encode()).hexdigest()[:16] if hist else "",
            "avanco": b(r"avanco=(\d+)"), "dp": b(r"dp=(\d+)"), "t": b(r"^Contagem: ([0-9.]+)"),
            "leitura": b(r"^Leitura: ([0-9.]+)"), "imb": b(r"imbalance=([0-9.]+)x"), "doadas": b(r"tarefas_doadas=(\d+)")}


def roda(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True,
                       env=dict(os.environ, OMP_PROC_BIND="true", OMP_PLACES="cores"))
    return p.returncode, extrai(p.stdout + p.stderr)


os.makedirs(os.path.dirname(SAIDA), exist_ok=True)
novo = not os.path.exists(SAIDA)
f = open(SAIDA, "a", newline="")
w = csv.writer(f)
if novo:
    w.writerow(["inicio", "instancia", "variante", "repeticao", "aquecimento", "codigo", "confere", "tempo_contagem_s",
                "tempo_leitura_s", "total", "hash_hist", "avanco", "dp", "imbalance", "tarefas_doadas", "comando"])
falhas = 0
for inst, var in INST:
    if so and not any(s in inst for s in so):
        continue
    r0 = ref[(inst, var)]
    arq = r0["arquivo"] if r0["arquivo"].startswith("/") else f"{DADOS}/{r0['arquivo']}"
    cmd = [BIN, "-f", arq, "-tws", r0["delta_s"], "-bundles", "1" if var == "b1" else "0", "-n", "16"]

    def uma(rep, aquec):
        global falhas
        ini = time.strftime("%Y-%m-%d %H:%M:%S")
        st, x = roda(cmd)
        ok = (st == 0 and x["total"] == r0["total"] and x["hash"] == r0["hash_hist"] and x["avanco"] == r0["avanco"]
              and (var == "b0" or x["dp"] == r0["dp"]))
        w.writerow([ini, inst, var, rep, int(aquec), st, int(ok), x["t"], x["leitura"], x["total"], x["hash"],
                    x["avanco"], x["dp"], x["imb"], x["doadas"], " ".join(cmd)])
        f.flush()
        if not ok:
            falhas += 1
            print(f"  {inst} {var}: NÃO CONFERE (código {st}, total {x['total']} × {r0['total']})", flush=True)
            return None
        return float(x["t"])

    t_aq = uma(0, True)
    if t_aq is None:
        continue
    reps = 5 if t_aq < 30 else 3 if t_aq < 600 else 1
    ts = [t for t in (uma(i + 1, False) for i in range(reps)) if t is not None]
    if ts:
        print(f"{inst} {var}: mediana {statistics.median(ts):.3f} s ({len(ts)} rep.; min {min(ts):.3f}, "
              f"max {max(ts):.3f})", flush=True)
print(f"falhas: {falhas}")
sys.exit(1 if falhas else 0)
