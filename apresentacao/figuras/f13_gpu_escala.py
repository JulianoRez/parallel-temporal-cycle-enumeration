"""Slide 13: escala da GPU até saturar. Fase 1: tempo de contagem × warps ativos (E4a); fase 2: × blocos das ondas (E4b)."""
import re

import dados as D
import estilo as E

fig, (a1, a2) = E.figura(5.6, 1.9, ncols=2)
planos = {"stackoverflow 24 h": "warp", "wiki-talk 72 h": "warp", "aml-hi-medium 720 h": "bloco"}
tem1 = tem2 = False
for inst, modo in planos.items():
    v = D.var(inst)
    pts = []
    for r in D.exp_linhas(bloco="E4a", instancia=inst):
        m = re.match(rf"gpu_{v}_{modo}_v(\d+|max)$", r["config"])
        if not m:
            continue
        txt = (D.EXP / r["arquivo_log"]).read_text(errors="replace")
        s = re.findall(r"vagas S = (\d+)", txt)
        if s:
            pts.append((int(s[-1]) * (4 if modo == "bloco" else 1), float(r["tempo_contagem_s"])))
    if pts:
        tem1 = True
        porw = {}
        for w, t in pts:
            porw.setdefault(w, []).append(t)
        ws = sorted(porw)
        ts = [D.med(porw[w]) for w in ws]
        a1.plot(ws, ts, color=E.COR_INST[inst], marker=E.MARCA[inst], label=f"{E.CURTO[inst]} ({modo})")
        k = min(range(len(ts)), key=ts.__getitem__)
        E.registra(**{f"fase1{E.CURTO[inst].replace('-', '')}": f"{ws[0]}:{E.fmt_s(ts[0])};{ws[k]}:{E.fmt_s(ts[k])};max{ws[-1]}"})
        a1.plot(ws, [ts[0] * ws[0] / w for w in ws], color=E.COR_INST[inst], lw=1, ls=":")
for inst in ("bitcoinotc 1000 h", "higgs 72 h"):
    v = D.var(inst)
    pts = []
    for r in D.exp_linhas(bloco="E4b", instancia=inst):
        txt = (D.EXP / r["arquivo_log"]).read_text(errors="replace")
        g = re.findall(r"grid_onda=(\d+)", txt)
        if g and r["config"].startswith("gpu_onda"):
            pts.append((int(g[-1]), float(r["tempo_contagem_s"])))
    if pts:
        tem2 = True
        porg = {}
        for g, t in pts:
            porg.setdefault(g, []).append(t)
        gs = sorted(porg)
        ts = [D.med(porg[g]) for g in gs]
        a2.plot(gs, ts, color=E.COR_INST[inst], marker=E.MARCA[inst], label=E.CURTO[inst])
        E.registra(**{f"onda{E.CURTO[inst]}": f"{gs[0]}:{E.fmt_s(ts[0])};{gs[-1]}:{E.fmt_s(ts[-1])};"
                      f"{E.fmt_x(ts[0] / ts[-1], 1)}"})
        a2.plot(gs, [ts[0] * gs[0] / g for g in gs], color=E.COR_INST[inst], lw=1, ls=":")
for ax, xl, tem, msg in ((a1, "warps ativos na fase 1 (log)", tem1, "[E4, fase 1, em execução]"),
                         (a2, "blocos das ondas da fase 2 (log)", tem2, "[E4, fase 2, em execução]")):
    ax.set_xscale("log", base=2)
    ax.set_yscale("log")
    ax.set_xlabel(xl)
    ax.set_ylabel("contagem (s, log)")
    if tem:
        ax.legend(fontsize=7, loc="upper right")
        if ax is a1:
            ax.set_ylim(0.08, 3000)
            ax.set_yticks([0.1, 1, 10, 100], ["0,1", "1", "10", "100"])
            ax.minorticks_off()
    else:
        ax.text(0.5, 0.5, msg, transform=ax.transAxes, ha="center", fontsize=8.5, color=E.TINTA2)
if tem2:
    a2.set_xticks([46, 92, 184, 368], ["46\n(1 por SM)", "92", "184", "368\n(8 por SM)"])
    a2.set_yticks([5, 10, 20, 50], ["5", "10", "20", "50"])
    a2.minorticks_off()
    a2.set_xlabel("blocos nas ondas da fase 2 (log)")
a1.set_xlabel("buscas ao mesmo tempo na fase 1 (warps, log)")
E.salva(fig, "f13_gpu_escala")
