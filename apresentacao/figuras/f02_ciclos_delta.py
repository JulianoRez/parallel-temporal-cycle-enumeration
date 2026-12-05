"""Slide 2: número de ciclos × δ (stackoverflow e wiki-talk). Fonte: totais das baterias 11, 16 e 14."""
import dados as D
import estilo as E

fig, ax = E.figura(3.8, 1.72)
series = {"stackoverflow": ("stackoverflow 24 h", [12, 24, 36, 48, 66, 72]),
          "wiki-talk": ("wiki-talk 72 h", [1, 12, 24, 72, 144])}
for rot, (chave, deltas) in series.items():
    pts = [(d, D.totais(f"{rot} {d} h")[0]) for d in deltas]
    pts = [(d, c) for d, c in pts if c]
    ax.plot([p[0] for p in pts], [p[1] for p in pts], color=E.COR_INST[chave], marker=E.MARCA[chave], label=rot)
    d, c = pts[-1]
    m_, e_ = f"{c:.1e}".split("e+")
    ax.annotate(m_.replace(".", ",") + r" × 10$^{" + str(int(e_)) + "}$", (d, c), xytext=(5, 0),
                textcoords="offset points", va="center", fontsize=7, color=E.TINTA2)
so12 = D.totais("stackoverflow 12 h")[0]
m_, e_ = f"{so12:.1e}".split("e+")
ax.set_yscale("log")
ax.set_xlabel("janela δ (horas)")
ax.set_ylabel("ciclos (escala log)")
ax.set_yticks([1e6, 1e9, 1e12, 1e15], ["10$^{6}$", "10$^{9}$", "10$^{12}$", "10$^{15}$"])
ax.minorticks_off()
ax.set_xticks([1, 12, 24, 48, 72, 144])
ax.set_xlim(0, 165)
ax.legend(loc="lower right")
so72 = D.totais("stackoverflow 72 h")[0]
cien = lambda c: f"{c:.1e}".replace(".", ",").split("e+")  # noqa: E731
E.registra(ciclosSOdozeM=cien(so12)[0], ciclosSOdozeE=int(cien(so12)[1]), ciclosSOsetentaM=cien(so72)[0],
           ciclosSOsetentaE=int(cien(so72)[1]), ciclosFator=cien(so72 / so12)[0] + " × 10$^{" + str(int(cien(so72 / so12)[1])) + "}$")
E.salva(fig, "f02_ciclos_delta")
