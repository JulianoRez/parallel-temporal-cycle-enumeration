"""Amostra do estilo novo (slide de escala na CPU): speedup e eficiência, com menos rótulos."""
import dados as D
import estilo as E

fig, (a1, a2) = E.figura(5.6, 1.9, ncols=2, gridspec_kw={"width_ratios": [1.25, 1]})
ps = list(range(1, 17))
for ax in (a1, a2):
    ax.axvspan(8.5, 16.5, color=E.GRADE, alpha=0.7, lw=0)
    ax.set_xlim(0.5, 16.5)
    ax.set_xticks([1, 2, 4, 6, 8, 10, 12, 14, 16])
    ax.set_xlabel("threads (de 9 a 16: 2 por núcleo)")
a1.plot(ps, ps, ls="--", lw=1, color=E.TINTA2)
a1.text(13.2, 14.6, "ideal", ha="center", fontsize=7, color=E.TINTA2)
fim = []
for inst in E.NUCLEO:
    t1, ts = D.escala(inst)
    S = [t1 / ts[p] for p in ps]
    a1.plot(ps, S, color=E.COR_INST[inst], lw=1.3, marker=E.MARCA[inst], markersize=2.6)
    fim.append((S[-1], inst))
    a2.plot(ps, [s / p for s, p in zip(S, ps)], color=E.COR_INST[inst], lw=1.3, marker=E.MARCA[inst], markersize=2.6,
            label=E.CURTO[inst])
from matplotlib.lines import Line2D  # noqa: E402
a1.legend(handles=[Line2D([], [], color=E.COR_INST[i], marker=E.MARCA[i], markersize=3, lw=1.3,
                          label=f"{E.CURTO[i]}: {E.fmt_x(s_, 1)}") for s_, i in sorted(fim, reverse=True)],
          title="com 16 threads", title_fontsize=6.5, fontsize=6.5, loc="upper left", handlelength=1.4)
a1.set_ylim(0, 21)
a1.set_yticks([0, 5, 10, 15])
a1.set_ylabel("vezes mais rápido que\no melhor 1 thread")
a2.set_ylim(0, 1.05)
a2.set_ylabel("eficiência")
E.salva(fig, "a08_escala")
