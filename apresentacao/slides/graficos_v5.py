"""Gráficos do deck sem IBM e sem 2SCENT (01/12/2026): slides 3, 17 (antigo 18), 20 (antigo 21) e a reserva do wiki-talk.

Lê os dados com o mesmo leitor das figuras antigas (apresentacao/figuras/dados.py), sem número digitado à mão.
Visual do deck atual: Lato, fundo branco, azuis para a CPU e laranja para a GPU.
Saída: apresentacao/slides/fig_v5/*.png, no tamanho em pontos da caixa de imagem de cada slide.
"""
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import FixedLocator, NullLocator  # noqa: E402

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent / "figuras"))
import dados as D  # noqa: E402

SAIDA = AQUI / "fig_v5"
SAIDA.mkdir(exist_ok=True)

TINTA, TINTA2, GRADE, EIXO = "#202124", "#5f6368", "#ececec", "#9aa0a6"
AZUL_ESC, AZUL, AZUL_CLARO = "#1f4e9a", "#4a7fc1", "#6fa3de"
LARANJA, LARANJA_CLARO, CINZA = "#c8501e", "#e3a27f", "#5f6368"

plt.rcParams.update({
    "font.family": "Lato", "font.size": 12, "axes.labelsize": 13, "xtick.labelsize": 12, "ytick.labelsize": 12,
    "axes.edgecolor": EIXO, "axes.labelcolor": TINTA, "xtick.color": TINTA2, "ytick.color": TINTA2,
    "axes.spines.top": False, "axes.spines.right": False, "axes.linewidth": 0.9,
    "axes.grid": True, "grid.color": GRADE, "grid.linewidth": 0.8, "axes.axisbelow": True,
    "lines.linewidth": 2.0, "lines.markersize": 5, "mathtext.fontset": "custom", "mathtext.rm": "Lato",
    "mathtext.it": "Lato:italic", "mathtext.bf": "Lato:bold",
})


def figura(w_pt, h_pt):
    return plt.subplots(figsize=(w_pt / 72, h_pt / 72))


def salva(fig, nome):
    fig.tight_layout(pad=0.4)
    fig.savefig(SAIDA / f"{nome}.png", dpi=250, facecolor="white")
    plt.close(fig)
    print("figura:", SAIDA / f"{nome}.png")


def fmt_s(t):
    if t < 1:
        return f"{t:.2f} s".replace(".", ",")
    if t < 10:
        return f"{t:.2f} s".replace(".", ",")
    if t < 60:
        return f"{t:.1f} s".replace(".", ",")
    if t < 3600:
        m, s = divmod(round(t), 60)
        return f"{m} min {s} s"
    h, r = divmod(round(t), 3600)
    return f"{h} h {r // 60} min"


def cientifico(c):
    m, e = f"{c:.1e}".split("e+")
    return m.replace(".", ",") + r" × 10$^{" + str(int(e)) + "}$"


def mediana(arq, inst, cfg, campo="tempo_contagem_s"):
    rs = D.ok(D.sel(D.linhas(str(arq)), instancia=inst, config=cfg))
    return D.med(D.num(r.get(campo)) for r in rs)


def eixo_tempo(ax, ticks):
    nomes = {0.1: "0,1 s", 1: "1 s", 10: "10 s", 60: "1 min", 600: "10 min", 3600: "1 h"}
    ax.set_yscale("log")
    ax.yaxis.set_major_locator(FixedLocator(ticks))
    ax.set_yticklabels([nomes[t] for t in ticks])
    ax.yaxis.set_minor_locator(NullLocator())


# ------------------------------------------------------------------ slide 3: os ciclos explodem com a janela
def ciclos():
    fig, ax = figura(831.5, 270)
    series = [("stackoverflow", [12, 24, 36, 48, 66, 72], AZUL_ESC),
              ("wiki-talk", [1, 12, 24, 72, 144], LARANJA),
              ("bitcoinotc", [500, 1000], CINZA)]
    for nome, deltas, cor in series:
        pts = [(d, D.totais(f"{nome} {d} h")[0]) for d in deltas]
        pts = [(d, c) for d, c in pts if c]
        ax.plot([p[0] for p in pts], [p[1] for p in pts], color=cor, marker="o")
        d, c = pts[-1]
        ax.annotate(f"{nome}: {cientifico(c)}", (d, c), xytext=(8, 0), textcoords="offset points",
                    va="center", fontsize=13, color=cor)
        print(nome, [(d, c) for d, c in pts])
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.xaxis.set_major_locator(FixedLocator([1, 10, 100, 1000]))
    ax.set_xticklabels(["1", "10", "100", "1000"])
    ax.xaxis.set_minor_locator(NullLocator())
    ax.yaxis.set_major_locator(FixedLocator([1e6, 1e9, 1e12, 1e15]))
    ax.set_yticklabels(["10$^{6}$", "10$^{9}$", "10$^{12}$", "10$^{15}$"])
    ax.yaxis.set_minor_locator(NullLocator())
    ax.set_xlim(0.8, 9000)
    ax.set_ylim(3e5, 3e16)
    ax.set_xlabel("janela δ (horas, escala log)")
    ax.set_ylabel("ciclos temporais (escala log)")
    salva(fig, "s03_ciclos")


# ------------------------------------------------------- slide 17: stackoverflow, 1 thread × 16 threads × GPU
def stackoverflow():
    deltas = [12, 24, 36, 48, 66, 72]
    um, dez6, gpu = {}, {}, {}
    for d in deltas:
        i = f"stackoverflow {d} h"
        um[d] = mediana(D.B16, i, "seq_b1_1t")
        dez6[d] = mediana(D.B16, i, "par_b1_16t")
        gpu[d] = mediana(D.B18, i, "gpu_b1", "tempo_gpu_justo_s")
    um[24], dez6[24], gpu[24] = D.t1_melhor("stackoverflow 24 h")[0], D.cpu16("stackoverflow 24 h"), \
        D.gpu_justo("stackoverflow 24 h")
    um[66] = mediana(D.B11, "stackoverflow 66 h", "b1_1t")
    um[72] = D._p14("stackoverflow 72 h", "seq", "contagem_s")
    for d in (66, 72):
        dez6[d], gpu[d] = D.cpu16(f"stackoverflow {d} h"), D.gpu_justo(f"stackoverflow {d} h")
    fig, ax = figura(832, 280)
    for rot, s, cor in (("1 thread", um, AZUL_CLARO), ("16 threads", dez6, AZUL_ESC), ("GPU", gpu, LARANJA)):
        ax.plot(deltas, [s[d] for d in deltas], color=cor, marker="o")
        ax.annotate(rot, (72, s[72]), xytext=(10, 0), textcoords="offset points", va="center", fontsize=13,
                    color=cor)
        print(rot, {d: round(s[d], 3) for d in deltas})
    eixo_tempo(ax, [1, 10, 60, 600, 3600])
    ax.set_ylim(0.7, 4e4)
    ax.set_xticks(deltas)
    ax.set_xlim(9, 82)
    ax.set_xlabel("janela δ (horas)")
    ax.set_ylabel("tempo de contagem")
    salva(fig, "s17_stackoverflow")


# ------------------------------------------------------------------ slide 20: escada do bitcoinotc, a partir de T1
def escada():
    i = "bitcoinotc 1000 h"
    t1 = D.t1_melhor(i)[0]
    coarse = D.escala(i, "coarse")[1][16]
    tasks = D.escala(i)[1][16]
    v1 = mediana(D.B11, i, "gpu_1t", "tempo_gpu_justo_s")
    v2 = D.gpu_justo(i)
    barras = [("1 thread (T₁)", t1, AZUL_CLARO), ("16 threads, um grupo por vez", coarse, AZUL),
              ("+ doação de subárvores", tasks, AZUL_ESC), None,
              ("GPU v1: fronteira nível a nível", v1, LARANJA_CLARO), ("GPU v2: DFS por warp + ondas", v2, LARANJA)]
    fig, ax = figura(831.8, 290)
    y, ys = 0, {}
    for b in barras:
        if b is None:
            y += 0.6
            continue
        rot, t, cor = b
        ax.barh(y, t, color=cor, height=0.62, left=0.5)
        ax.text(t * 1.08, y, fmt_s(t), va="center", fontsize=13, color=TINTA)
        ys[rot] = y
        y += 1
        print(rot, round(t, 3))
    ax.set_yticks(list(ys.values()))
    ax.set_yticklabels(list(ys.keys()), fontsize=13, color=TINTA)
    ax.invert_yaxis()
    ax.set_xscale("log")
    ax.set_xlim(0.5, 20000)
    ax.xaxis.set_major_locator(FixedLocator([1, 10, 60, 600]))
    ax.set_xticklabels(["1 s", "10 s", "1 min", "10 min"])
    ax.xaxis.set_minor_locator(NullLocator())
    ax.grid(axis="y", visible=False)
    ax.tick_params(axis="y", length=0)
    ax.set_xlabel("tempo de contagem (escala log)")
    xa = 1500

    def seta(y0, y1, txt):
        ax.annotate("", (xa, y1), (xa, y0), arrowprops=dict(arrowstyle="->", color=TINTA2, lw=1.2))
        ax.text(xa * 1.25, (y0 + y1) / 2, txt, va="center", fontsize=13, color=TINTA2)

    a, b, c = ys["1 thread (T₁)"], ys["16 threads, um grupo por vez"], ys["+ doação de subárvores"]
    g2 = ys["GPU v2: DFS por warp + ondas"]
    seta(a - 0.3, b + 0.05, f"{t1 / coarse:.1f}×".replace(".", ","))
    seta(b + 0.1, c + 0.05, f"{coarse / tasks:.1f}× doação".replace(".", ","))
    seta(c + 0.1, g2 + 0.3, f"{tasks / v2:.1f}× GPU".replace(".", ","))
    print("total", round(t1 / v2, 2))
    ax.spines["left"].set_visible(False)
    salva(fig, "s20_escada")


# ---------------------------------------------------------------- reserva: wiki-talk, 1 thread × 16 threads × GPU
def wikitalk():
    deltas = [1, 12, 24, 72, 144]
    um, dez6, gpu = {}, {}, {}
    for d in (1, 12, 24):
        i = f"wiki-talk {d} h"
        um[d], dez6[d] = mediana(D.B16, i, "seq_b1_1t"), mediana(D.B16, i, "par_b1_16t")
        gpu[d] = mediana(D.B18, i, "gpu_b1", "tempo_gpu_justo_s")
    um[72], dez6[72], gpu[72] = D.t1_melhor("wiki-talk 72 h")[0], D.cpu16("wiki-talk 72 h"), D.gpu_justo("wiki-talk 72 h")
    um[144] = mediana(D.B11, "wiki-talk 144 h", "b1_1t")
    dez6[144], gpu[144] = D.cpu16("wiki-talk 144 h"), D.gpu_justo("wiki-talk 144 h")
    fig, ax = figura(832, 280)
    for rot, s, cor in (("1 thread", um, AZUL_CLARO), ("16 threads", dez6, AZUL_ESC), ("GPU", gpu, LARANJA)):
        ax.plot(deltas, [s[d] for d in deltas], color=cor, marker="o")
        ax.annotate(rot, (144, s[144]), xytext=(10, 0), textcoords="offset points", va="center", fontsize=13,
                    color=cor)
        print(rot, {d: round(s[d], 3) for d in deltas})
    eixo_tempo(ax, [0.1, 1, 10, 60, 600])
    ax.set_ylim(0.07, 1500)
    ax.set_xticks(deltas)
    ax.set_xlim(-4, 168)
    ax.set_xlabel("janela δ (horas)")
    ax.set_ylabel("tempo de contagem")
    salva(fig, "r_wikitalk")


def algoritmo():
    """Slide do ganho do algoritmo em 1 thread: tempo (original ÷ T1) e passos (original ÷ avanço + reverso)."""
    inst = ["stackoverflow 24 h", "wiki-talk 72 h", "bitcoinotc 1000 h", "email-eu 72 h", "collegemsg 48 h",
            "higgs 72 h", "aml-hi-medium 720 h"]
    linhas = []
    for i in inst:
        orig = D.ibm_seq(i)["2SCENT (-algo 9)"]
        t1 = D.t1_melhor(i)[0]
        av, rv = D.contadores(i)
        p = D.passos_ibm(i)
        passos = p / (av + rv) if (p and av is not None) else None
        linhas.append((i, orig / t1, passos))
        print(i, round(orig, 2), round(t1, 3), round(orig / t1, 2), None if passos is None else round(passos, 2))
    fig, ax = figura(832, 240)
    ys = list(range(len(linhas)))
    for y, (i, tg, ps) in zip(ys, linhas):
        ax.plot([1, tg], [y, y], color=GRADE, lw=6, solid_capstyle="round", zorder=1)
        ax.scatter([tg], [y], s=70, color=AZUL_ESC, zorder=3)
        if ps is not None:
            ax.scatter([ps], [y], s=60, marker="D", facecolor="white", edgecolor=LARANJA, linewidth=1.6, zorder=3)
        ax.text(9000, y, f"{tg:.0f}×" if tg >= 100 else f"{tg:.1f}×".replace(".", ","), va="center", ha="right",
                fontsize=13, color=AZUL_ESC)
        txt = "—" if ps is None else (f"{ps:,.0f}×".replace(",", ".") if ps >= 100 else f"{ps:.1f}×".replace(".", ","))
        ax.text(40000, y, txt, va="center", ha="right", fontsize=13, color=LARANJA)
    ax.text(9000, -0.9, "tempo", va="center", ha="right", fontsize=12, color=TINTA2)
    ax.text(40000, -0.9, "passos", va="center", ha="right", fontsize=12, color=TINTA2)
    ax.axvline(1, color=EIXO, lw=1, ls="--", zorder=0)
    ax.text(1.12, -0.9, "empate", fontsize=11, color=TINTA2, va="center")
    nomes = {"stackoverflow 24 h": "stackoverflow 24 h", "wiki-talk 72 h": "wiki-talk 72 h",
             "bitcoinotc 1000 h": "bitcoinotc 1000 h", "email-eu 72 h": "email-eu 72 h",
             "collegemsg 48 h": "collegemsg 48 h", "higgs 72 h": "higgs 72 h", "aml-hi-medium 720 h": "aml 720 h"}
    ax.set_yticks(ys)
    ax.set_yticklabels([nomes[l[0]] for l in linhas], fontsize=13, color=TINTA)
    ax.invert_yaxis()
    ax.set_ylim(len(linhas) - 0.4, -1.4)
    ax.set_xscale("log")
    ax.set_xlim(0.05, 45000)
    ax.xaxis.set_major_locator(FixedLocator([0.1, 1, 10, 100, 1000]))
    ax.set_xticklabels(["0,1×", "1×", "10×", "100×", "1000×"])
    ax.xaxis.set_minor_locator(NullLocator())
    ax.grid(axis="y", visible=False)
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)
    ax.set_xlabel("original ÷ nosso, em 1 thread (escala log)")
    from matplotlib.lines import Line2D
    ax.legend(handles=[Line2D([], [], marker="o", ls="", color=AZUL_ESC, markersize=8, label="tempo"),
                       Line2D([], [], marker="D", ls="", markerfacecolor="white", markeredgecolor=LARANJA,
                              markeredgewidth=1.6, markersize=7, label="passos examinados")],
              loc="center", bbox_to_anchor=(0.5, 0.93), ncol=2, frameon=False, fontsize=12)
    salva(fig, "s09_algoritmo")


# ------------------------------------------------------------------ slide 11: escala de cada estratégia no bitcoinotc
def estrategias():
    """bitcoinotc 1000 h, speedup sobre T1 × threads. Tarefas e dynamic (1): bloco E da bateria 16 (curva inteira,
    como no slide 11 antigo). static (bloco), guided (1), dynamic (256) e LPT: 1, 2 e 4 threads do bloco X e 8 e 16
    do bloco M (19-estrategias-cpu). T1 = melhor sequencial do bloco A. Só pontos medidos."""
    import csv
    from collections import defaultdict
    sys.path.insert(0, str(Path.home() / "ciclos-temporais/scripts"))
    import resumo_0010 as r0
    inst, v = "bitcoinotc 1000 h", "b0"
    ok16, _ = r0.le16()
    t1 = r0.base_sequencial(ok16)[1][inst]
    m = defaultdict(list)
    for r in csv.DictReader(open(r0.RES / "19-estrategias-cpu/execucoes.csv")):
        if r["instancia"] == inst and r["aquecimento"] == "0" and r["status"] == "ok" and r["bloco"] in "MX":
            m[r["config"]].append(r)

    def curva_e(prefixo):
        ps = sorted(p for p in range(1, 17) if ok16.get(("E", inst, f"{prefixo}_{v}_{p}t")))
        return ps, [t1 / r0.t_de(ok16[("E", inst, f"{prefixo}_{v}_{p}t")]) for p in ps]

    def curva_m(rot):
        ps = [p for p in (1, 2, 4, 8, 16) if m.get(f"par_{rot}_{v}_{p}t")]
        return ps, [t1 / r0.t_de(m[f"par_{rot}_{v}_{p}t"]) for p in ps]

    def imb(rot):
        return r0.med(r0.num(r["imbalance"]) for r in m[f"par_{rot}_{v}_16t"])

    fig, ax = figura(832, 280)
    ax.axvspan(8.5, 16.6, color="#f1f3f4", zorder=0, lw=0)
    ax.text(12.5, 5.6, "SMT", ha="center", va="center", color=TINTA2, fontsize=11)
    ax.plot([1, 16], [1, 16], ls=(0, (4, 3)), color=TINTA2, lw=1.1)
    ax.text(14.2, 14.6, "ideal", color=TINTA2, fontsize=11, ha="right")
    CINZA_CLARO = "#9aa0a6"
    series = [  # (rótulo da legenda, (ps, ss), cor, marcador)
        ("static, um bloco por thread", curva_m("static_bloco"), CINZA_CLARO, "s"),
        ("guided", curva_m("guided_1"), CINZA_CLARO, "^"),
        ("dynamic, 256 grupos por vez", curva_m("dynamic_256"), CINZA_CLARO, "D"),
        ("LPT, maior grau antes", curva_m("lpt"), CINZA, "v"),
        ("dynamic, 1 grupo por vez", curva_e("par_coarse"), CINZA, "o"),
        ("tarefas com doação de subárvores", curva_e("par"), AZUL_ESC, "o"),
    ]
    for rot, (ps, ss), cor, mk in series:
        ax.plot(ps, ss, color=cor, marker=mk, markersize=5.5 if mk != "o" else 4.5, lw=2.2 if cor == AZUL_ESC else 1.6,
                label=rot, zorder=3 if cor == AZUL_ESC else 2)
    s = {rot: ss[-1] for rot, (ps, ss), *_ in series if ps and ps[-1] == 16}
    x = 16.4
    x1 = lambda v_: f"{v_:.1f}×".replace(".", ",")  # noqa: E731
    ax.text(x, s["tarefas com doação de subárvores"], "doação de subárvores: "
            + x1(s["tarefas com doação de subárvores"]) + "\ndesbalanceamento 1,01",
            color=AZUL_ESC, fontsize=12, va="center")
    grosso = [s[k] for k in ("LPT, maior grau antes", "dynamic, 1 grupo por vez") if k in s]
    if grosso:
        ax.text(x, max(grosso) + 0.35, "1 grupo por vez (dynamic, LPT): "
                + " a ".join(dict.fromkeys(x1(g) for g in sorted(grosso))), color=CINZA, fontsize=12, va="center")
    lotes = [k for k in ("static, um bloco por thread", "guided", "dynamic, 256 grupos por vez") if k in s]
    if lotes:
        vals = sorted(s[k] for k in lotes)
        imbs = sorted(imb(r) for r in ("static_bloco", "guided_1", "dynamic_256") if m.get(f"par_{r}_{v}_16t"))
        ax.text(x, vals[0] - 0.2, "lotes grandes (static, guided, dynamic 256): "
                + " a ".join(dict.fromkeys(x1(g) for g in (vals[0], vals[-1])))
                + "\ndesbalanceamento " + " a ".join(dict.fromkeys(x1(i).rstrip("×") for i in (imbs[0], imbs[-1]))),
                color=CINZA_CLARO, fontsize=12, va="center")
    ax.set_xlim(0.6, 16.6)
    ax.set_ylim(0, 16.5)
    ax.set_xticks([1, 2, 4, 6, 8, 10, 12, 14, 16])
    ax.set_yticks([0, 4, 8, 12, 16])
    ax.set_xlabel("threads")
    ax.set_ylabel("speedup sobre T$_1$")
    ax.grid(axis="x", visible=False)
    ax.legend(loc="upper left", ncol=1, frameon=False, fontsize=10.5, handlelength=2.2, labelspacing=0.35)
    fig.subplots_adjust(left=0.07, right=0.62, bottom=0.17, top=0.97)
    fig.savefig(SAIDA / "s11_estrategias.png", dpi=250, facecolor="white")
    plt.close(fig)
    print("figura:", SAIDA / "s11_estrategias.png")
    for rot, (ps, ss), *_ in series:
        print(f"  {rot}: " + ", ".join(f"{p}t {r0.x(v_)}" for p, v_ in zip(ps, ss)))


# ------------------------------------------------------------------ slide 19 (novo): speedup sobre T1, 16 threads e GPU
def speedups():
    """Speedup sobre T1 nas 16 instâncias: 16 threads (paralelo.cpp, tarefas) e GPU (cópia + contagem).
    T1: melhor de três sequenciais (bloco A da bateria 16) nas 8 da base; nas outras 8, o nosso sequencial com 1 thread
    (kdfs da bateria final; sequencial.cpp no stackoverflow 72 h). 16 threads: bloco E quando existe (os números do
    slide 12), senão as baterias 13/14. GPU: portão (12), remedição 18 e bateria 14, como em resumo_0010.antigos()."""
    sys.path.insert(0, str(Path.home() / "ciclos-temporais/scripts"))
    import resumo_0010 as r0
    a = r0.antigos()
    ok16, _ = r0.le16()
    t1 = r0.base_sequencial(ok16)[1]
    linhas = []
    for i in sorted({k[0] for k in a if k[1] == "gpu"}):
        seq = t1.get(i) or a.get((i, "kdfs1")) or a.get((i, "seq1"))
        e16 = r0.t_de(ok16.get(("E", i, f"par_{r0.var(i)}_16t"), []))
        linhas.append((i.replace("aml-hi-medium", "aml"), seq / (e16 or a[(i, "par16")]), seq / a[(i, "gpu")]))
    linhas.sort(key=lambda l: l[2])
    x1 = lambda v_: f"{v_:.1f}×".replace(".", ",")  # noqa: E731
    fig, ax = figura(832, 305)
    ys = range(len(linhas))
    for y, (nome, sc, sg) in zip(ys, linhas):
        ax.plot([sc, sg], [y, y], color="#c9ced6", lw=1.6, zorder=1, solid_capstyle="round")
    ax.scatter([l[1] for l in linhas], ys, s=34, color=AZUL_ESC, zorder=3, label="16 threads (CPU)")
    ax.scatter([l[2] for l in linhas], ys, s=34, color=LARANJA, zorder=3, label="GPU (cópia + contagem)")
    ax.set_yticks(list(ys), [l[0] for l in linhas], fontsize=11)
    ax.set_ylim(-0.7, len(linhas) - 0.3)
    ax.set_xlim(0, 36)
    ax.set_xticks([0, 4, 8, 16, 24, 32])
    ax.set_xticklabels(["0", "4×", "8×", "16×", "24×", "32×"])
    ax.set_xlabel("speedup sobre T$_1$")
    ax.grid(axis="y", visible=False)
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)
    # coluna de valores à direita, como uma tabela
    tr = ax.get_yaxis_transform()
    ax.text(1.03, len(linhas) - 0.25, "16 threads", transform=tr, ha="left", va="bottom", fontsize=10.5,
            color=AZUL_ESC, fontweight="bold")
    ax.text(1.15, len(linhas) - 0.25, "GPU", transform=tr, ha="left", va="bottom", fontsize=10.5, color=LARANJA,
            fontweight="bold")
    for y, (nome, sc, sg) in zip(ys, linhas):
        ax.text(1.03, y, x1(sc), transform=tr, ha="left", va="center", fontsize=10.5, color=TINTA)
        ax.text(1.15, y, x1(sg), transform=tr, ha="left", va="center", fontsize=10.5,
                color=TINTA, fontweight="bold" if sg > sc else "normal")
    ax.legend(loc="lower right", frameon=False, fontsize=11, handletextpad=0.3)
    fig.subplots_adjust(left=0.165, right=0.80, bottom=0.14, top=0.94)
    fig.savefig(SAIDA / "s19_speedups.png", dpi=250, facecolor="white")
    plt.close(fig)
    print("figura:", SAIDA / "s19_speedups.png")
    for nome, sc, sg in linhas:
        print(f"  {nome}: 16t {x1(sc)}, GPU {x1(sg)}")


if __name__ == "__main__" and len(sys.argv) > 1:
    globals()[sys.argv[1]]()
    sys.exit()

if __name__ == "__main__":
    ciclos()
    stackoverflow()
    escada()
    wikitalk()
