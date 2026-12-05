"""Slide 16: stackoverflow 24 h — cascata do ganho (contagem) e tempo ponta a ponta (leitura + preparação/cópia + contagem).
Fontes: 2SCENT (10-contagem-completa), T1 e 16 threads (bateria 16, blocos A e E), GPU (portão 12), leitura (13)."""
import dados as D
import estilo as E

inst = "stackoverflow 24 h"
t2s = min(D.ibm_seq(inst).values())
t1, _ = D.t1_melhor(inst)
t16 = D.escala(inst)[1][16]
tg = D.gpu_justo(inst)
cop, cnt = D.gpu_partes(inst)
lei = D.leitura16(inst)

E.registra(cascAlg=E.fmt_x(t2s / t1, 0), cascCPU=E.fmt_x(t1 / t16, 1), cascGPU=E.fmt_x(t16 / tg, 1),
           leituraSO=E.fmt_s(lei), pontaCPU=E.fmt_x((lei + t1) / (lei + t16), 1),
           pontaGPU=E.fmt_x((lei + t1) / (lei + tg), 1), pontaCPUGPU=E.fmt_x((lei + t16) / (lei + tg), 1),
           t2scentSO=E.fmt_s(t2s), tumSO=E.fmt_s(t1), tdezesseisSO=E.fmt_s(t16), tgpuSO=E.fmt_s(tg),
           copiaSO=E.fmt_s(cop))
fig, (a1, a2) = E.figura(5.6, 1.9, ncols=2, gridspec_kw={"width_ratios": [1.15, 1]})
rot = ["2SCENT\n(IBM, 1 thread)", "nosso\n1 thread", "nossa CPU\n16 threads", "nossa\nGPU"]
vals = [t2s, t1, t16, tg]
cores = [E.COR_IMPL["2SCENT"], E.COR_IMPL["nosso 1t"], E.COR_IMPL["CPU 16t"], E.COR_IMPL["GPU"]]
a1.bar(range(4), vals, color=cores, width=0.62)
for i, v in enumerate(vals):
    a1.text(i, v * 1.15, E.fmt_s(v), ha="center", va="bottom", fontsize=7.5)
fatores = [t2s / t1, t1 / t16, t16 / tg]
rot = [rot[0]] + [f"{rot[i + 1]}\n÷ {E.fmt_x(f, 0 if f >= 10 else 1)}" for i, f in enumerate(fatores)]
a1.set_yscale("log")
a1.set_ylim(0.8, 6e4)
a1.set_xticks(range(4), rot, fontsize=7)
a1.set_ylabel("contagem (s, log)")
a1.minorticks_off()
# ponta a ponta
progs = [("1 thread", 0, t1), ("16 threads", 0, t16), ("GPU", cop, cnt)]
for i, (r, prep, c) in enumerate(progs):
    a2.bar(i, lei, color="#d9d9d9", width=0.6, label="leitura do arquivo (1 thread)" if i == 0 else None)
    if prep:
        a2.bar(i, prep, bottom=lei, color="#f4b183", width=0.6, label="preparação + cópia para a GPU")
    a2.bar(i, c, bottom=lei + prep, color=cores[1 + i], width=0.6)
    tot = lei + prep + c
    a2.text(i, tot + 1.2, E.fmt_s(tot), ha="center", va="bottom", fontsize=7.5)
a2.set_xticks(range(3), [p[0] for p in progs])
a2.set_ylabel("tempo ponta a ponta (s)")
a2.set_ylim(0, 62)
from matplotlib.patches import Patch  # noqa: E402
a2.legend(handles=[Patch(color="#d9d9d9", label=f"leitura do arquivo ({E.fmt_s(lei)}, 1 thread)"),
                   Patch(color="#f4b183", label="preparação + cópia para a GPU"),
                   Patch(color=E.COR_IMPL["nosso 1t"], label="contagem (cor de cada versão)")], loc="lower center", bbox_to_anchor=(0.5, 1.0), ncols=1, fontsize=6.5)
E.salva(fig, "f16_cascata")
