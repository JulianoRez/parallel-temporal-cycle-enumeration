"""Reserva: tabela das 16 instâncias gerada dos CSV (escreve tabela.tex)."""
from pathlib import Path

import dados as D
import estilo as E

IBM_ORIGINAL = {"email-eu 144 h", "wiki-talk 144 h"}  # 2SCENT só com a IBM original (total errado por overflow)
linhas = []
for inst in D.TABELA:
    tot, _ = D.totais(inst)
    ibm = D.ibm_seq(inst)
    m = min(ibm.values()) if ibm else None
    t16, cpu, gpu = D.ibm16(inst), D.cpu16(inst), D.gpu_justo(inst)
    nome = inst.replace("aml-hi-medium", "aml")
    ibm_txt = E.fmt_s(m) if m else "—"
    if inst == "stackoverflow 24 h":
        ibm_txt += "*"
    mant, ex = f"{tot:.2e}".split("e+")
    linhas.append(f"{nome} & {mant.replace('.', ',')} × 10^{{{int(ex)}}}"
                  + f" & {ibm_txt} & {E.fmt_s(t16) if t16 else '—'} & {E.fmt_s(cpu)} & {E.fmt_s(gpu)} & "
                  + f"{E.fmt_x(cpu / gpu, 2)} \\\\")
tex = ["\\begin{tabular}{lrrrrrr}", "\\toprule",
       "instância & ciclos & melhor IBM 1t & IBM 16t & CPU 16t & GPU & CPU16 ÷ GPU \\\\", "\\midrule"]
tex += [l.replace("10^{", "10\\textsuperscript{") for l in linhas]
tex += ["\\bottomrule", "\\end{tabular}"]
(Path(__file__).resolve().parent / "tabela.tex").write_text("\n".join(tex) + "\n")
print("tabela.tex")

# a mesma tabela como imagem, para o Google Slides (slide de reserva)
cab = ["instância", "ciclos", "melhor IBM 1t", "IBM 16t", "CPU 16t", "GPU", "CPU 16t ÷ GPU"]
celulas = []
for l in linhas:
    c = [x.strip() for x in l.rstrip("\\ ").split("&")]
    m_, e_ = c[1].split(" × 10^")
    c[1] = m_ + r" × 10$^{" + e_.strip("{}") + "}$"
    celulas.append(c)
fig, ax = E.figura(5.67, 2.3)
ax.axis("off")
xs = [0.0, 0.33, 0.47, 0.60, 0.72, 0.82, 1.0]
n = len(celulas) + 1
passo = 1 / n
for j, t in enumerate(cab):
    ax.text(xs[j], 1 - passo / 2, t, ha="left" if j == 0 else "right", va="center", fontsize=7, fontweight="bold",
            color=E.TINTA, transform=ax.transAxes)
ax.plot([0, 1], [1 - passo, 1 - passo], color=E.TINTA2, lw=0.8, transform=ax.transAxes, clip_on=False)
for i, c in enumerate(celulas):
    y = 1 - passo * (i + 1.5)
    for j, t in enumerate(c):
        ax.text(xs[j], y, t, ha="left" if j == 0 else "right", va="center", fontsize=7,
                color=E.TINTA, transform=ax.transAxes)
    ax.plot([0, 1], [y - passo / 2, y - passo / 2], color=E.GRADE, lw=0.5, transform=ax.transAxes, clip_on=False)
E.salva(fig, "f20_tabela")
