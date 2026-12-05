"""Slide 7: ganho algorítmico (melhor IBM 1t ÷ nosso T1) e passos da IBM ÷ arestas nossas. Fontes: baterias 10, 11, 16.
Barras horizontais: os nomes dos grafos ficam legíveis sem girar."""
import dados as D
import estilo as E

fig, (a1, a2) = E.figura(5.67, 1.85, ncols=2, sharey=True)
ordem = list(reversed(E.NUCLEO))  # wiki-talk no topo
for y, inst in enumerate(ordem):
    t1, _ = D.t1_melhor(inst)
    ibm = D.ibm_seq(inst)
    g = min(ibm.values()) / t1
    a1.barh(y, g, color=E.COR_INST[inst], height=0.62)
    rot = E.fmt_x(g, 0 if g >= 10 else 1)
    extra = " (≥ 161×)" if inst == "stackoverflow 24 h" else ""
    a1.text(g * 1.12, y, rot + extra, ha="left", va="center", fontsize=8)
    av, rv = D.contadores(inst)
    p = D.passos_ibm(inst)
    if p and av is not None:
        r = p / (av + rv)
        a2.barh(y, r, color=E.COR_INST[inst], height=0.62)
        a2.text(r * 1.12, y, E.fmt_x(r, 0 if r >= 10 else 1), ha="left", va="center", fontsize=8)
    else:
        a2.text(1.2, y, "sem dado", ha="left", va="center", fontsize=7.5, color=E.TINTA2)
    E.registra(**{f"salg{E.CURTO[inst].replace('-', '')}": rot})
a1.set_yticks(range(len(ordem)), [E.CURTO[i] for i in ordem])
for ax, xl in ((a1, "IBM com 1 thread ÷ nosso com 1 thread"), (a2, "passos da IBM ÷ arestas que olhamos")):
    ax.set_xscale("log")
    ax.set_xlabel(xl)
    ax.axvline(1, color=E.TINTA2, lw=1.0, ls="--")
    ax.minorticks_off()
    ax.grid(axis="y", visible=False)
    ax.tick_params(axis="y", length=0)
E.registra(passosWiki=E.fmt_x(D.passos_ibm("wiki-talk 72 h") / sum(D.contadores("wiki-talk 72 h")), 0),
           passosSO=E.fmt_x(D.passos_ibm("stackoverflow 24 h") / sum(D.contadores("stackoverflow 24 h")), 0),
           passosAml=E.fmt_x(D.passos_ibm("aml-hi-medium 720 h") / sum(D.contadores("aml-hi-medium 720 h")), 1))
a1.set_xlim(0.8, 3000)
a1.set_xticks([1, 10, 100, 1000], ["1×", "10×", "100×", "1000×"])
a2.set_xlim(0.05, 30000)
a2.set_xticks([0.1, 1, 10, 100, 1000], ["0,1×", "1×", "10×", "100×", "1000×"])
E.salva(fig, "f07_salg")
