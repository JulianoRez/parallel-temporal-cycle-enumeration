"""Slide 4: a busca do 2SCENT portada para a GPU (ibm_gpu.cu, uma busca por thread ou por warp, a melhor das duas)
contra a IBM -algo 5 na CPU com 16 threads. Fontes: bateria 16 (blocos G e F), bateria final (ibm5c_16t)."""
import dados as D
import estilo as E

INST = ["collegemsg 48 h", "email-eu 72 h", "aml-hi-medium 720 h", "wiki-talk 72 h", "stackoverflow 24 h",
        "higgs 72 h", "bitcoinotc 1000 h"]
NOME = {"aml-hi-medium 720 h": "aml"}
fig, ax = E.figura(5.67, 1.9)
w = 0.36
perde = 0
for i, inst in enumerate(INST):
    tg, terminou = D.ibm_gpu(inst)
    t16 = D.ibm16(inst)
    ax.bar(i - w / 2, tg, width=w, color=E.COR_IMPL["IBM GPU"], hatch=None if terminou else "//", edgecolor="white")
    ax.bar(i + w / 2, t16, width=w, color=E.COR_IMPL["2SCENT"])
    r = tg / t16
    perde += r > 1
    rot = (f"{E.fmt_x(r, 1)} mais\nlenta" if r > 1 else f"{E.fmt_x(1 / r, 1)} mais\nrápida")
    if not terminou:
        rot = f"> {E.fmt_x(r, 0)} mais\nlenta"
    ax.text(i, max(tg, t16) * 1.25, rot, ha="center", va="bottom", fontsize=7, color=E.TINTA)
E.registra(gpu2scentPerde=perde, gpu2scentTotal=len(INST))
ax.set_yscale("log")
ax.set_yticks([1, 10, 60, 600, 1800], ["1 s", "10 s", "1 min", "10 min", "30 min"])
ax.set_ylim(0.3, 1.5e5)
ax.set_xticks(range(len(INST)), [NOME.get(i, i.rsplit(" ", 2)[0]) for i in INST])
ax.minorticks_off()
ax.grid(axis="x", visible=False)
from matplotlib.patches import Patch  # noqa: E402
ax.legend(handles=[Patch(color=E.COR_IMPL["IBM GPU"], label="2SCENT na GPU (RTX 4070)"),
                   Patch(color=E.COR_IMPL["2SCENT"], label="IBM na CPU, 16 threads (-algo 5)")],
          loc="upper left", ncols=2, fontsize=7)
E.salva(fig, "f04_2scent_gpu")
