"""Slide 12: modo da fase 1 da GPU: auto, só bloco e só warp, divididos pelo melhor modo fixo (tempo de contagem).
Fonte: bateria 17, bloco P."""
import dados as D
import estilo as E

fig, ax = E.figura(2.9, 1.6)
nucleo_p = [i for i in E.NUCLEO]
w = 0.26
cores = {"f1auto": E.COR_IMPL["GPU"], "f1bloco": "#bdbdbd", "f1warp": "#737373"}
rots = {"f1auto": "auto", "f1bloco": "só bloco", "f1warp": "só warp"}
piores, autos = [], []
for i, inst in enumerate(nucleo_p):
    v = D.var(inst)
    t = {c: D.mediana_cfg(D.B17, bloco="P", instancia=inst, config=f"gpu_{v}_{c}") for c in cores}
    melhor = min(t["f1bloco"], t["f1warp"])
    for k, c in enumerate(cores):
        ax.bar(i + (k - 1) * w, t[c] / melhor, width=w, color=cores[c], label=rots[c] if i == 0 else None)
    piores.append(max(t["f1bloco"], t["f1warp"]) / melhor)
    autos.append(t["f1auto"] / melhor)
E.registra(autoMax=E.fmt_x(max(autos), 2), fixoErradoMax=E.fmt_x(max(piores), 2))
ax.axhline(1, color=E.TINTA2, lw=1, ls="--")
ax.set_ylim(0.9, 1.6)
ax.set_xticks(range(len(nucleo_p)), [("\n" if k % 2 else "") + E.CURTO[i] for k, i in enumerate(nucleo_p)], fontsize=7)
ax.set_ylabel("tempo ÷ melhor fixo", fontsize=8)
ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.0), ncols=3, fontsize=7)
E.salva(fig, "f12_gpu_auto")
