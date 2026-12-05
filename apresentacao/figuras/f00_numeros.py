"""Números de texto dos slides que não vêm de uma figura (corretude, base sequencial, balanceamento)."""
import csv
import collections

import dados as D
import estilo as E

# base sequencial: paralelo.cpp com 1 thread ÷ melhor 1 thread (bloco A da bateria 16)
razoes = []
for inst in ["collegemsg 48 h", "email-eu 72 h", "wiki-talk 72 h", "aml-hi-medium 720 h", "stackoverflow 24 h",
             "higgs 72 h", "bitcoinotc 1000 h", "nlwiki 1000 s"]:
    t1, _ = D.t1_melhor(inst)
    tp = D.mediana_cfg(D.B16, bloco="A", instancia=inst, config=f"par_{D.var(inst)}_1t")
    razoes.append(tp / t1)
E.registra(par1tMin=E.pct(min(razoes) - 1), par1tMax=E.pct(max(razoes) - 1))
# corretude: hash do histograma igual em todas as execuções de cada instância (baterias 16, 17 e 18 e a da apresentação)
hashes, n, progs = collections.defaultdict(set), 0, set()
for arq in (D.B16, D.B17, D.B18, D.EXP / "execucoes.csv"):
    for r in D.linhas(str(arq)):
        if r["status"] == "ok" and r["hash_hist"] and r.get("k", "0") in ("0", ""):
            hashes[r["instancia"]].add(r["hash_hist"])
            n += 1
            progs.add(r["programa"].split("_")[0] if r["programa"].startswith(("par_", "seq_")) else r["programa"])
divergentes = [i for i, h in hashes.items() if len(h) > 1]
assert not divergentes, divergentes
E.registra(execucoes=f"{n:,}".replace(",", "."), instanciasHash=len(hashes), programasHash=len(progs))
# balanceamento (bateria 16, bloco E): grosso × tarefas no bitcoinotc com 16 threads
inst = "bitcoinotc 1000 h"
t1, ts = D.escala(inst)
_, tc = D.escala(inst, "coarse")
im_t, im_c = D.imbalance(inst), D.imbalance(inst, "coarse")
doadas = D.mediana_cfg(D.B16, "tarefas_doadas", bloco="E", instancia=inst, config="par_b0_16t")
E.registra(grossoS=E.fmt_x(t1 / tc[16], 2), grossoImb=E.fmt_n(im_c[16]), tarefasS=E.fmt_x(t1 / ts[16], 2),
           tarefasImb=E.fmt_n(im_t[16]), doadas=f"{int(doadas):,}".replace(",", "."))
# piso do ganho algorítmico no stackoverflow 24 h: os 16 min com interferência dados como perdidos
t2s = min(D.ibm_seq("stackoverflow 24 h").values())
E.registra(pisoSO=E.fmt_x((t2s - 16 * 60) / D.t1_melhor("stackoverflow 24 h")[0], 0))
print("números de texto ok")
