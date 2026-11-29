"""Mede o porte da IBM para a GPU (build/ibm_gpu, -algo 4 da IBM na GPU) nas instâncias da tabela do README.

Uso: python3 scripts/mede_ibm_gpu.py [--inst "nome1,nome2"] [--limite 1800] [--lanes 1] [--saida DIR]

Para cada instância confere total e hash do histograma com o kdfs da bateria final e, quando houver saída da IBM
-algo 9 nos brutos, as "Vertex visits". Protocolo da bateria final: a primeira execução é aquecimento; mediana de 5
(< 30 s) ou de 3 (30 s a 10 min); acima de 10 min fica só a primeira. Roda preso aos núcleos 2–7 (e irmãos SMT), para
não disputar núcleo com uma medição de 1 thread presa ao núcleo 0. Grava execucoes.csv, brutos/ e log em DIR.
"""
import argparse
import csv
import glob
import hashlib
import os
import re
import statistics
import subprocess
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
CSV_REF = RAIZ / "medicoes/resultados/11-bateria-final/execucoes.csv"
GPU = RAIZ / "build/ibm_gpu"
DADOS = Path(os.environ.get("DADOS", Path.home() / "teste_ciclos/dados"))
NUCLEOS = os.environ.get("NUCLEOS", "2-7,10-15")

# da mais leve para a mais pesada pelo tempo da IBM paralela (16 threads) na tabela
INSTANCIAS = ["collegemsg 48 h", "email-eu 72 h", "aml-hi-medium 720 h", "wiki-talk 72 h", "higgs 72 h",
              "email-eu 144 h", "bitcoinotc 1000 h", "askubuntu 336 h", "bitcoinalpha 3000 h", "stackoverflow 24 h",
              "mathoverflow 288 h", "nlwiki 1000 s", "superuser 168 h", "wiki-talk 144 h", "stackoverflow 66 h"]


def log(msg):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), msg, flush=True)


def referencia(inst):
    melhor = None
    for r in csv.DictReader(open(CSV_REF)):
        if (r["instancia"] == inst and r["programa"] == "kdfs" and r["status"] == "ok" and r["k"] in ("0", "")
                and r["balde_s"] in ("3600", "") and r["confere"] in ("sim", "sem_ref")):
            return r
        if r["instancia"] == inst and r["status"] == "ok" and r.get("total"):
            melhor = melhor or r
    return melhor


def visitas_ibm(inst):
    padrao = str(CSV_REF.parent / "brutos" / f"*{inst.replace(' ', '_')}_*ibm9*")
    for arq in sorted(glob.glob(padrao)):
        m = re.findall(r"Vertex visits: (\d+)", open(arq, errors="replace").read())
        if m:
            return m[-1]
    return ""


def extrai(t):
    hist = re.findall(r"^(\d+), (\d+)$", t, re.M)
    tot = re.findall(r"^Total, (\d+)$", t, re.M)

    def b(p):
        m = re.findall(p, t, re.M)
        return m[-1] if m else ""
    return {"total": tot[-1] if tot else "",
            "hash": hashlib.sha256("\n".join(f"{x},{c}" for x, c in hist).encode()).hexdigest()[:16] if hist else "",
            "copia": b(r"copia para a GPU: ([0-9.]+)"), "contagem": b(r"\| contagem: ([0-9.]+)"),
            "visitas": b(r"Vertex visits: (\d+)"), "passadas": b(r"passadas (\d+)"), "refeitas": b(r"refeitas (\d+)"),
            "max_v": b(r"até (\d+) vértices"), "max_p": b(r"vértices, (\d+) pares"),
            "mais_longa": b(r"busca mais longa ([0-9.]+) s"), "abaixo50": b(r"([0-9.]+) s com menos de 50%"),
            "abaixo10": b(r"([0-9.]+) s com menos de 10%"), "vagas": b(r"Passada 1: \d+ arestas iniciais \| (\d+) vagas"),
            "mb_vaga": b(r"Passada 1: .* vagas de ([0-9.]+) MB"),
            "erro": (re.findall(r"^(INCONCLUSIVO|LIMITE DE TEMPO|TRANSBORDOU|MEMÓRIA INSUFICIENTE|CUDA ).*$", t, re.M)
                     or [""])[-1]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--inst", default="")
    ap.add_argument("--limite", type=int, default=1800)
    ap.add_argument("--lanes", type=int, default=1)
    ap.add_argument("--saida", default=str(RAIZ / "medicoes/resultados/15-ibm-gpu"))
    a = ap.parse_args()
    insts = [x.strip() for x in a.inst.split(",") if x.strip()] or INSTANCIAS
    saida = Path(a.saida)
    (saida / "brutos").mkdir(parents=True, exist_ok=True)
    csvf = saida / "execucoes.csv"
    novo = not csvf.exists()
    f = open(csvf, "a", newline="")
    w = csv.writer(f)
    if novo:
        w.writerow(["inicio", "instancia", "lanes", "rep", "aquecimento", "status", "codigo", "confere", "relogio_s",
                    "copia_s", "contagem_s", "tempo_justo_s", "visitas", "visitas_ibm9", "passadas", "refeitas",
                    "vagas", "mb_por_vaga", "max_vertices_busca", "max_pares_busca", "busca_mais_longa_s",
                    "s_abaixo_50pct", "s_abaixo_10pct", "total", "hash_hist", "total_ref", "erro", "comando"])
    for inst in insts:
        r = referencia(inst)
        if not r:
            log(f"{inst}: sem referência, pulada")
            continue
        arq = r["arquivo"] if r["arquivo"].startswith("/") else str(DADOS / r["arquivo"])
        vib = visitas_ibm(inst)
        cmd = ["taskset", "-c", NUCLEOS, str(GPU), "-f", arq, "-tws", r["delta_s"], "-limite", str(a.limite),
               "-lanes", str(a.lanes)]
        tempos, nrep, rep = [], None, 0
        while nrep is None or rep <= nrep:
            ini = time.strftime("%Y-%m-%d %H:%M:%S")
            t0 = time.time()
            try:
                p = subprocess.run(cmd, capture_output=True, text=True, timeout=a.limite + 600)
                texto, cod = p.stdout + p.stderr, p.returncode
            except subprocess.TimeoutExpired as e:
                texto, cod = (e.stdout or b"").decode(errors="replace") if isinstance(e.stdout, bytes) else "", -1
            rel = time.time() - t0
            (saida / "brutos" / f"{inst.replace(' ', '_')}_l{a.lanes}_r{rep}.txt").write_text(texto)
            x = extrai(texto)
            justo = float(x["copia"]) + float(x["contagem"]) if cod == 0 and x["contagem"] else None
            ok = cod == 0 and x["total"] == r["total"] and x["hash"] == r["hash_hist"]
            status = "ok" if ok else {3: "limite", 2: "inconclusivo", 4: "transbordou", 5: "memoria"}.get(
                cod, "NAO CONFERE" if cod == 0 else f"codigo {cod}")
            aquec = False
            if rep == 0:
                dur = justo if justo else rel
                nrep = 0 if (not ok or dur > 600) else (3 if dur > 30 else 5)
                aquec = nrep > 0
            w.writerow([ini, inst, a.lanes, rep, int(aquec), status, cod, int(ok), f"{rel:.1f}", x["copia"],
                        x["contagem"], f"{justo:.3f}" if justo else "", x["visitas"], vib, x["passadas"], x["refeitas"],
                        x["vagas"], x["mb_vaga"], x["max_v"], x["max_p"], x["mais_longa"], x["abaixo50"],
                        x["abaixo10"], x["total"], x["hash"], r["total"], x["erro"], " ".join(cmd)])
            f.flush()
            log(f"{inst} r{rep}{' (aquecimento)' if aquec else ''}: {status} | relógio {rel:.1f} s"
                + (f" | justo {justo:.3f} s" if justo else "") + f" | visitas {x['visitas']} (IBM -algo 9: {vib or '?'})"
                + f" | passadas {x['passadas']}, refeitas {x['refeitas']} | maior busca {x['max_v']} vértices"
                + f" | mais longa {x['mais_longa']} s | <10% ocupadas {x['abaixo10']} s"
                + (f" | {x['erro']}" if x["erro"] else ""))
            if not aquec and justo:
                tempos.append(justo)
            rep += 1
            if not ok:
                break
        if tempos:
            log(f"{inst}: mediana {statistics.median(tempos):.3f} s ({len(tempos)} rep.)")
    log("fim")


if __name__ == "__main__":
    main()
