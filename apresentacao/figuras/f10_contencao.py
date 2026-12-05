"""Slide 10: contenção na fila de grupos da CPU: tempo com 16 threads × grupos pegos por fetch_add (E3c)."""
import dados as D
import estilo as E

fig, ax = E.figura(4.6, 1.85)
cs = [1, 4, 16, 64, 256]
tem = False
for inst in ("stackoverflow 24 h", "wiki-talk 72 h"):
    v = D.var(inst)
    ts = [D.exp(bloco="E3c", instancia=inst, config=f"par_{v}_16t_chunk{c}") for c in cs]
    if not all(ts):
        continue
    tem = True
    base = ts[cs.index(16)]
    E.registra(**{f"lote{E.CURTO[inst].replace('-', '')}Um": E.fmt_s(ts[0]), f"lote{E.CURTO[inst].replace('-', '')}Dez": E.fmt_s(base),
                  f"lote{E.CURTO[inst].replace('-', '')}Ganho": E.pct(1 - base / ts[0])})
    ax.plot(cs, [t / base for t in ts], color=E.COR_INST[inst], marker=E.MARCA[inst], label=E.CURTO[inst])
ax.set_xscale("log", base=2)
ax.set_xticks(cs, [str(c) for c in cs])
ax.minorticks_off()
ax.set_xlabel("grupos que uma thread pega da fila de uma vez")
ax.set_ylabel("tempo ÷ tempo com 16")
ax.axhline(1, color=E.TINTA2, lw=1, ls="--")
ax.legend()
if not tem:
    ax.text(0.5, 0.5, "[E3 em execução]", transform=ax.transAxes, ha="center", fontsize=10, color=E.TINTA2)
E.salva(fig, "f10_contencao")
