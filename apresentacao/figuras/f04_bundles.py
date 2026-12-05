"""Slide 4: ganho isolado dos bundles na CPU (paralelo.cpp, 16 threads), tempo b0 ÷ tempo b1. Fonte: bateria 17, bloco Q."""
import dados as D
import estilo as E

fig, ax = E.figura(3.8, 1.68)
xs = range(len(E.NUCLEO))
for i, inst in enumerate(E.NUCLEO):
    v1 = D.mediana_cfg(D.B17, bloco="Q", instancia=inst, config="par_b1_16t")
    v0 = D.mediana_cfg(D.B17, bloco="Q", instancia=inst, config="par_b0_16t")
    if v0 is None:  # higgs b0 passou do teto
        teto = max(float(r["limite_s"]) for r in D.linhas(str(D.B17)) if r["instancia"] == inst
                   and r["config"] == "par_b0_16t" and r["status"] == "tempo_esgotado")
        g, rot = teto / v1, f"> {E.fmt_x(teto / v1, 0)}"
        ax.bar(i, g, color=E.COR_INST[inst], hatch="//", edgecolor="white", width=0.6)
    else:
        g = v0 / v1
        rot = E.fmt_x(g, 2 if g < 1.5 else 1)
        ax.bar(i, g, color=E.COR_INST[inst], width=0.6)
    ax.text(i, max(g, 1) * 1.12, rot, ha="center", va="bottom", fontsize=8, color=E.TINTA)
    if inst == "higgs 72 h":
        E.registra(bundlesHiggsSem=E.fmt_s(teto), bundlesHiggsCom=E.fmt_s(v1), bundlesHiggsGanho=rot)
    if inst == "bitcoinotc 1000 h":
        E.registra(bundlesBitcoinCusto=E.pct(v1 / v0 - 1))
ax.axhline(1, color=E.TINTA2, lw=1.2, ls="--")
ax.set_yscale("log")
ax.set_xticks(list(xs), [E.CURTO[i] for i in E.NUCLEO])
ax.set_ylabel("vezes mais rápido")
ax.set_ylim(0.5, 120)
ax.set_yticks([0.5, 1, 2, 5, 10, 50, 100], ["0,5×", "1×", "2×", "5×", "10×", "50×", "100×"])
ax.minorticks_off()
E.salva(fig, "f04_bundles")
