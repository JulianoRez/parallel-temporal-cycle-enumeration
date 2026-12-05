"""Slide 11: o porte fiel do -algo 4 da IBM na GPU × IBM -algo 5 com 16 threads × nossa GPU (tempo justo).
Fontes: bateria 16 (blocos G e F), bateria final (ibm5c_16t), portão da GPU (12)."""
import dados as D
import estilo as E

fig, ax = E.figura(5.6, 1.9)
w = 0.26
for i, inst in enumerate(E.NUCLEO):
    tg, terminou = D.ibm_gpu(inst)
    t16, nossa = D.ibm16(inst), D.gpu_justo(inst)
    for k, (t, cor) in enumerate(((tg, E.COR_IMPL["IBM GPU"]), (t16, E.COR_IMPL["IBM 16t"]), (nossa, E.COR_IMPL["GPU"]))):
        ax.bar(i + (k - 1) * w, t, width=w, color=cor, hatch=None if (k or terminou) else "//", edgecolor="white")
    rot = E.fmt_x(tg / nossa, 0) if tg / nossa >= 2 else f"IBM ganha\n({E.fmt_x(nossa / tg, 2)})"
    if not terminou:
        rot = f"> {int(tg / nossa)}×\n(> 30 min)"
    topo = max(tg, t16, nossa) if tg / nossa < 2 else tg
    ax.text(i - w if tg / nossa >= 2 else i, topo * 1.18, rot, ha="center", va="bottom", fontsize=7)
    E.registra(**{f"ibmgpu{E.CURTO[inst].replace('-', '')}": rot.replace(chr(10), " ") if tg / nossa >= 2 else E.fmt_x(nossa / tg, 2)})
ax.set_yscale("log")
ax.set_ylim(0.2, 1.2e4)
ax.set_xticks(range(len(E.NUCLEO)), [E.CURTO[i] for i in E.NUCLEO])
ax.set_ylabel("tempo (s, escala log)")
from matplotlib.patches import Patch  # noqa: E402
ax.legend(handles=[Patch(color=E.COR_IMPL["IBM GPU"], label="IBM -algo 4 portado para a GPU"),
                   Patch(color=E.COR_IMPL["IBM 16t"], label="IBM -algo 5, CPU 16 threads"),
                   Patch(color=E.COR_IMPL["GPU"], label="nossa GPU")], loc="lower center", bbox_to_anchor=(0.5, 1.0), ncols=3, fontsize=7)
ax.minorticks_off()
E.salva(fig, "f11_ibm_gpu")
