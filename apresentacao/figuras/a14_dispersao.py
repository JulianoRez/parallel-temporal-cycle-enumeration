"""Amostra do estilo novo (slide CPU × GPU): só a dispersão, maior e com menos rótulos."""
import dados as D
import estilo as E

fig, ax = E.figura(5.6, 1.95)
for inst in D.TABELA:
    c, g = D.cpu16(inst), D.gpu_justo(inst)
    nucleo = inst in E.NUCLEO
    ax.scatter(c, c / g, s=34 if nucleo else 18, color=E.COR_IMPL["GPU"] if c / g > 1 else E.COR_IMPL["CPU 16t"],
               zorder=3, edgecolor="white", linewidth=0.6)
    if inst in ("collegemsg 48 h", "aml-hi-medium 720 h", "stackoverflow 72 h", "higgs 72 h", "wiki-talk 72 h"):
        nome = inst.replace("-hi-medium 720 h", "").replace(" 48 h", "").replace(" 72 h", "")
        nome = {"stackoverflow": "stackoverflow 72 h"}.get(nome, nome)
        ax.annotate(nome, (c, c / g), xytext=(5, -2), textcoords="offset points", fontsize=7.5, color=E.TINTA2)
ax.axhline(1, color=E.TINTA2, lw=1, ls="--")
ax.text(0.012, 0.97, "acima da linha tracejada, a GPU é mais rápida", transform=ax.transAxes, va="top", fontsize=7.5, color=E.TINTA2)
ax.set_xscale("log")
ax.set_xlabel("quanto a CPU com 16 threads leva (s, escala log)")
ax.set_ylabel("vezes mais rápida na GPU")
ax.set_ylim(0, 4.3)
E.salva(fig, "a14_dispersao")
