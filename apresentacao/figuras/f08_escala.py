"""Slide 8: S(p) e E(p) do paralelo.cpp (-modo tasks) contra o melhor 1 thread, p = 1..16; e(8) de Karp–Flatt.
Fonte: bateria 16, blocos A e E."""
import dados as D
import estilo as E

fig, (a1, a2) = E.figura(5.6, 1.65, ncols=2, gridspec_kw={"width_ratios": [1.35, 1]})
ps = list(range(1, 17))
for ax in (a1, a2):
    ax.axvspan(8.5, 16.5, color=E.GRADE, alpha=0.6, lw=0)
    ax.set_xlim(0.5, 16.5)
    ax.set_xticks([1, 2, 4, 6, 8, 10, 12, 14, 16])
    ax.set_xlabel("threads")
a1.plot(ps, ps, ls="--", lw=1.2, color=E.TINTA2)
a1.text(11.6, 13.4, "ideal", color=E.TINTA2, fontsize=7)
a1.text(12.5, 1.4, "SMT\n(2 threads por núcleo)", ha="center", color=E.TINTA2, fontsize=7)
fim = []
for inst in E.NUCLEO:
    t1, ts = D.escala(inst)
    S = {p: t1 / t for p, t in ts.items()}
    a1.plot(ps, [S[p] for p in ps], color=E.COR_INST[inst], marker=E.MARCA[inst], ms=3, label=E.CURTO[inst])
    a2.plot(ps, [S[p] / p for p in ps], color=E.COR_INST[inst], marker=E.MARCA[inst], ms=5)
    e8 = (1 / S[8] - 1 / 8) / (1 - 1 / 8)
    fim.append((S[16], inst, e8))
ult = None
for s16, inst, e8 in sorted(fim):
    y = s16 if ult is None else max(s16, ult + 1.25)
    a1.annotate(f"{E.fmt_x(s16)} {E.CURTO[inst]}", (16, s16), xytext=(16.4, y), textcoords="data", va="center", fontsize=6.5,
                color=E.COR_INST[inst], annotation_clip=False)
    ult = y
e8s = {i: e for _, i, e in fim}
s16 = {i: s for s, i, _ in fim}
E8 = {i: D.escala(i)[0] / D.escala(i)[1][8] / 8 for i in E.NUCLEO}
smt = {i: D.escala(i)[1][8] / D.escala(i)[1][16] for i in E.NUCLEO}
outros = [i for i in E.NUCLEO if i != "stackoverflow 24 h"]
t16so = D.escala("stackoverflow 24 h")[1][16]
tmaxso = D.t_max_extra("stackoverflow 24 h")
E.registra(sdezesseisMinN=E.fmt_n(min(s16.values()), 1), sdezesseisMaxN=E.fmt_n(max(s16.values()), 1),
           smtMinPct=E.pct(min(smt.values()) - 1), smtMaxPct=E.pct(max(smt.values()) - 1))
E.registra(eoitoMin=E.fmt_n(min(E8[i] for i in outros)), eoitoMax=E.fmt_n(max(E8[i] for i in outros)),
           eoitoSO=E.fmt_n(E8["stackoverflow 24 h"]), smtMin=E.fmt_x(min(smt.values()), 2),
           smtMax=E.fmt_x(max(smt.values()), 2), sdezesseisMin=E.fmt_x(min(s16.values())),
           sdezesseisMax=E.fmt_x(max(s16.values())), serialSO=E.fmt_n(t16so - tmaxso, 2),
           kfMin=E.fmt_n(min(e8s.values()), 3), kfMax=E.fmt_n(max(e8s.values()), 3))
a1.set_ylim(0, 16.5)
a1.set_ylabel("speedup S(p)")
a2.set_ylim(0, 1.08)
a2.set_ylabel("eficiência E(p)")
E.salva(fig, "f08_escala")
