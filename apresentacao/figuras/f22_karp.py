"""Reserva: Karp–Flatt e(p) = (1/S − 1/p)/(1 − 1/p), p = 2..8 (núcleos físicos). Fonte: bateria 16, blocos A e E."""
import dados as D
import estilo as E

fig, ax = E.figura(5.2, 1.9)
for inst in E.NUCLEO:
    t1, ts = D.escala(inst)
    ps = list(range(2, 9))
    ax.plot(ps, [((ts[p] / t1) - 1 / p) / (1 - 1 / p) for p in ps], color=E.COR_INST[inst], marker=E.MARCA[inst],
            label=E.CURTO[inst])
ax.set_xlabel("threads (só núcleos físicos)")
ax.set_ylabel("fração serial estimada e(p)")
ax.set_ylim(0, None)
ax.legend(ncols=3, fontsize=7)
E.salva(fig, "f22_karp")
