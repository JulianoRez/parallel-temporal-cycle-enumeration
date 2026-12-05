"""Reserva: tamanho do balde da R∞ (tempo ÷ tempo com balde de 1 h), CPU 16 threads.
Fonte: E8 (paralelo.cpp, mesmo binário oficial) se já medido; senão a bateria 17 (kdfs)."""
import dados as D
import estilo as E

fig, ax = E.figura(5.2, 1.9)
usa_e8 = all(D.exp_linhas(bloco="E8", instancia=i) for i in E.NUCLEO) and "experimento E8 concluído" in (D.EXP / "bateria.log").read_text()
for inst in E.NUCLEO:
    v = D.var(inst)
    _, delta = None, int(D.linhas(str(D.B17))[0]["delta_s"]) if False else None
    pts = []
    for b in (60, 600, 3600, 14400, 86400):
        t = (D.exp(bloco="E8", instancia=inst, config=f"par_{v}_16t_B{b}") if usa_e8 else
             D.mediana_cfg(D.B17, bloco="B", instancia=inst, config=f"kdfs_{v}_16t_B{b}"))
        if t:
            pts.append((b / 3600, t))
    bs = sorted({int(r["balde_s"]) for r in (D.exp_linhas(bloco="E8", instancia=inst) if usa_e8 else
                                               D.ok(D.sel(D.linhas(str(D.B17)), bloco="B", instancia=inst)))})
    if bs and bs[-1] > 86400:
        b = bs[-1]
        t = (D.exp(bloco="E8", instancia=inst, config=f"par_{v}_16t_B{b}") if usa_e8 else
             D.mediana_cfg(D.B17, bloco="B", instancia=inst, config=f"kdfs_{v}_16t_B{b}"))
        if t:
            pts.append((b / 3600, t))
    if not pts:
        continue
    base = dict(pts).get(1.0)
    ax.plot([p[0] for p in pts], [p[1] / base for p in pts], color=E.COR_INST[inst], marker=E.MARCA[inst],
            label=E.CURTO[inst])
ax.axhline(1, color=E.TINTA2, lw=1, ls="--")
ax.set_xscale("log")
ax.set_yscale("log")
ax.set_xticks([1 / 60, 1 / 6, 1, 4, 24, 72, 720], ["1 min", "10 min", "1 h", "4 h", "1 dia", "72 h", "720 h"])
ax.minorticks_off()
ax.set_xlabel("tamanho do balde (o último ponto de cada curva é o balde = δ)")
ax.set_ylabel("tempo ÷ tempo com balde de 1 h")
ax.set_title("CPU com 16 threads", fontsize=8)
ax.legend(ncols=3, fontsize=7)
E.salva(fig, "f23_balde")
