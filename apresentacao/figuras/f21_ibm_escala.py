"""Reserva: escala da própria IBM (-algo 5, 1 a 16 threads) × a nossa, wiki-talk 72 h e bitcoinotc 1000 h. Fonte: bateria final e 16."""
import dados as D
import estilo as E

fig, ax = E.figura(5.2, 1.9)
for inst in ("wiki-talk 72 h", "bitcoinotc 1000 h"):
    ps = [1, 2, 4, 8, 16]
    ibm = {p: D.mediana_cfg(D.B11, instancia=inst, config=f"ibm5c_{p}t") for p in ps}
    ax.plot(ps, [ibm[1] / ibm[p] for p in ps], color=E.COR_INST[inst], ls="--", marker=E.MARCA[inst],
            label=f"IBM -algo 5, {E.CURTO[inst]} (sobre ela mesma)")
    t1, ts = D.escala(inst)
    ax.plot(ps, [t1 / ts[p] for p in ps], color=E.COR_INST[inst], marker=E.MARCA[inst],
            label=f"nosso, {E.CURTO[inst]} (sobre o nosso T1)")
ax.plot([1, 16], [1, 16], color=E.TINTA2, lw=1, ls=":")
ax.set_xscale("log", base=2)
ax.set_xticks([1, 2, 4, 8, 16], ["1", "2", "4", "8", "16"])
ax.minorticks_off()
ax.set_xlabel("threads")
ax.set_ylabel("speedup")
ax.legend(fontsize=7)
E.salva(fig, "f21_ibm_escala")
