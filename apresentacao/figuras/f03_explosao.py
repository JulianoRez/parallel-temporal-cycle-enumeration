"""Slide 3: os ciclos e o tempo do 2SCENT (1 thread) explodem com a janela δ.
Fontes: totais (baterias 11, 14, 16); 2SCENT: bateria 16 bloco C (ibm9c_1t) e 10-contagem-completa (ibm9)."""
import dados as D
import estilo as E

fig, (a1, a2) = E.figura(5.67, 1.9, ncols=2)
series = {"stackoverflow": ("stackoverflow 24 h", [12, 24, 36, 48, 66, 72]),
          "wiki-talk": ("wiki-talk 72 h", [1, 12, 24, 72, 144])}
for rot, (chave, deltas) in series.items():
    pts = [(d, D.totais(f"{rot} {d} h")[0]) for d in deltas]
    pts = [(d, c) for d, c in pts if c]
    a1.plot([p[0] for p in pts], [p[1] for p in pts], color=E.COR_INST[chave], marker=E.MARCA[chave], label=rot)
    d, c = pts[-1]
    m_, e_ = f"{c:.1e}".split("e+")
    a1.annotate(m_.replace(".", ",") + r" × 10$^{" + str(int(e_)) + "}$", (d, c), xytext=(4, 0),
                textcoords="offset points", va="center", fontsize=7, color=E.TINTA2)
a1.set_yscale("log")
a1.set_yticks([1e6, 1e9, 1e12, 1e15], ["10$^{6}$", "10$^{9}$", "10$^{12}$", "10$^{15}$"])
a1.set_ylabel("ciclos (escala log)")
a1.legend(loc="lower right")

# tempo do 2SCENT: bloco C da bateria 16 quando existe; senão a medida da contagem completa
for rot, (chave, deltas) in series.items():
    pts, teto = [], []
    for d in deltas:
        inst = f"{rot} {d} h"
        rs = D.sel(D.linhas(str(D.B16)), bloco="C", instancia=inst, config="ibm9c_1t")
        t = D.med(D.num(r["tempo_contagem_s"]) for r in D.ok(rs))
        if t is None:
            t = D.ibm_seq(inst).get("2SCENT (-algo 9)")
        if t is None and any(r["status"] == "tempo_esgotado" for r in rs):
            teto.append((d, max(D.num(r["limite_s"]) for r in rs)))
        elif t is not None:
            pts.append((d, t))
    a2.plot([p[0] for p in pts], [p[1] for p in pts], color=E.COR_INST[chave], marker=E.MARCA[chave])
    for d, t in pts[-1:]:
        a2.annotate(E.fmt_s(t), (d, t), xytext=(5, 0), textcoords="offset points", va="center", fontsize=7,
                    color=E.TINTA2)
    for d, t in teto:
        a2.scatter([d], [t], marker="^", s=30, color=E.COR_INST[chave], zorder=3)
        a2.annotate(f"> {E.fmt_s(t)}", (d, t), xytext=(5, -2), textcoords="offset points", va="top", fontsize=7,
                    color=E.TINTA2)
    E.registra(**{f"t2scent{chave.split()[0].replace('-', '')}": ";".join(f"{d}:{E.fmt_s(t)}" for d, t in pts)})
a2.set_yscale("log")
a2.set_yticks([10, 60, 600, 3600], ["10 s", "1 min", "10 min", "1 h"])
a2.set_ylim(5, 2.4e4)
a2.set_ylabel("tempo do 2SCENT")
for ax in (a1, a2):
    ax.set_xlabel("janela δ (horas)")
    ax.set_xticks([1, 24, 48, 72, 144])
    ax.set_xlim(-4, 168)
    ax.minorticks_off()
E.salva(fig, "f03_explosao")
# números da frase do slide: o bitcoinotc com a janela dobrada (10-contagem-completa, 2SCENT -algo 9)
b5, b10 = D.ibm_seq("bitcoinotc 500 h").get("2SCENT (-algo 9)"), D.ibm_seq("bitcoinotc 1000 h").get("2SCENT (-algo 9)")
E.registra(t2scentBtc500=E.fmt_s(b5), t2scentBtc1000=E.fmt_s(b10), t2scentSO24=E.fmt_s(D.ibm_seq("stackoverflow 24 h")["2SCENT (-algo 9)"]))
