"""Figuras, tabelas e números do artigo. Só lê as medições; nenhum número digitado à mão.

Uso (com o matplotlib do venv do TP2; leva segundos, mas não rode durante uma medição):
    ~/tp2-alg2/.venv/bin/python artigo/scripts/gera_figuras_tabelas.py

Fontes, pelo leitor do deck (apresentacao/figuras/dados.py): baterias 10 a 18 em ~/ciclos-temporais/medicoes/resultados,
experimentos E1 a E11 em apresentacao/medicoes/exp e, se existir, o bloco M em 19-estrategias-cpu.
Saída: artigo/figuras/fig1_exemplo.pdf, fig2_escala.pdf, fig3_gpu.pdf; artigo/tabelas/tab1_instancias.tex,
tab2_estrategias.tex, tab3_ncu.tex (Nsight Compute, 20-ncu); artigo/numeros.md (cada número citado no texto, com a fonte).

Convenções: T1 = melhor dos três sequenciais no núcleo 0 (bloco A da bateria 16); fora do bloco A, kdfs -n 1 da bateria
final (†). 16t = paralelo.cpp -modo tasks, bateria 13 na Tab. 1 e bloco E da 16 na Fig. 2. GPU = tempo justo (preparação
+ cópia + contagem) com 16 CPUs. IBM 1t = melhor sequencial medido da IBM (2SCENT corrigido, -algo 10, -algo 5 -n 1).
"""
import csv
import json
import statistics
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402

ART = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ART.parent / "apresentacao/figuras"))
import dados as D  # noqa: E402

FIG, TAB = ART / "figuras", ART / "tabelas"
FIG.mkdir(exist_ok=True)
TAB.mkdir(exist_ok=True)
B19 = D.RES / "19-estrategias-cpu/execucoes.csv"
NUM = []  # (chave, valor, fonte)


def anota(chave, valor, fonte):
    NUM.append((chave, valor, fonte))
    return valor


# ------------------------------------------------------------------------------------------------- formatação
def v(x, casas=1):
    """Número com vírgula decimal, arredondado meio para cima (16,5 → 17, não 16)."""
    q = Decimal(1).scaleb(-casas)
    return f"{Decimal(repr(float(x))).quantize(q, rounding=ROUND_HALF_UP):f}".replace(".", ",")


def vx(x, casas=1):
    return v(x, casas) + r"\x{}"


def tempo_tab(s):
    """Tempo compacto para tabela: 0,65 s; 47,7 s; 17m02s; 2h14m."""
    if s is None:
        return "---"
    if s < 10:
        return v(s, 2) + "\\,s"
    if s < 60:
        return v(s, 1) + "\\,s"
    if s < 3600 - 0.5:
        s = round(s)
        return f"{s // 60}m{s % 60:02d}s"
    m = round(s / 60)
    return f"{m // 60}h{m % 60:02d}m"


def tempo_txt(s):
    if s < 10:
        return v(s, 2) + " s"
    if s < 60:
        return v(s, 1) + " s"
    if s < 3600 - 0.5:
        s = round(s)
        return f"{s // 60} min" + (f" {s % 60} s" if s % 60 else "")
    m = round(s / 60)
    return f"{m // 60} h" + (f" {m % 60} min" if m % 60 else "")


def potencia(n):
    mant, exp = f"{n:.1e}".split("e")
    return f"${mant.replace('.', '{,}')}\\cdot 10^{{{int(exp)}}}$"


def milhoes(m):
    return v(m / 1e6, 2 if m < 1e6 else 1) + "\\,M"


# ------------------------------------------------------------------------------------------- leitura extra
def kdfs1_b11(inst):
    vv = D.var(inst)
    return D.mediana_cfg(D.B11, instancia=inst, config=f"{vv}_1t")


def m_arestas(inst):
    """m do log de leitura (Leitura: ... m=) de qualquer execução do mesmo grafo."""
    grafo = inst.rsplit(" ", 2)[0]
    for arq in (D.B16, D.B11):
        for r in D.ok(D.linhas(str(arq))):
            if r["instancia"].rsplit(" ", 2)[0] != grafo:
                continue
            p = Path(arq).parent / r["arquivo_log"]
            if p.exists():
                import re
                m = re.search(r"\bm=(\d+)", p.read_text(errors="replace"))
                if m:
                    return int(m.group(1))
    return None


def ibm16_c(inst):
    """IBM -algo 5, 16 threads, no bloco C da bateria 16 (curva de δ)."""
    rs = [r for r in D.linhas(str(D.B16)) if r["bloco"] == "C" and r["instancia"] == inst
          and r["config"] == "ibm5c_16t" and r["aquecimento"] == "0"]
    t = D.med(D.num(r["tempo_contagem_s"]) for r in rs if r["status"] == "ok")
    esg = [D.num(r["limite_s"]) for r in rs if r["status"] == "tempo_esgotado"]
    return t, (max(esg) if esg else None)


# IBM 1t/16t que não estão nas baterias com conferência (dossiê §7.1): triagem de 08/11 e medição limpa de 07/11,
# ambas com o binário original da IBM
IBM1_ORIGINAL = {"wiki-talk 144 h": (22279.6, "6-medicao-limpa/resumo.txt (IBM original, total errado por transbordamento)")}
IBM16_TRIAGEM = {"superuser 168 h": 1726.24, "nlwiki 1000 s": 1356.58}
MAIS_DE = {("ibm1", "superuser 168 h"): 3600, ("ibm1", "nlwiki 1000 s"): 3600, ("ibm1", "mathoverflow 288 h"): 3600,
           ("ibm1", "askubuntu 336 h"): 3600, ("ibm1", "stackoverflow 66 h"): 14400, ("ibm16", "stackoverflow 66 h"): 7200}


# =============================================================================================== estilo
TINTA, TINTA2, GRADE, EIXO = "#202124", "#5f6368", "#e6e6e6", "#9aa0a6"
COR = {"wiki-talk 72 h": "#1f4e9a", "stackoverflow 24 h": "#c8501e", "bitcoinotc 1000 h": "#2a8a6e",
       "higgs 72 h": "#7b4ea3", "aml-hi-medium 720 h": "#8a8a8a"}
MARCA = {"wiki-talk 72 h": "o", "stackoverflow 24 h": "s", "bitcoinotc 1000 h": "^", "higgs 72 h": "D",
         "aml-hi-medium 720 h": "v"}
CURTO = {"aml-hi-medium 720 h": "aml 720 h"}
plt.rcParams.update({
    "font.family": "TeX Gyre Termes", "font.size": 9, "axes.labelsize": 9, "xtick.labelsize": 8,
    "ytick.labelsize": 8, "legend.fontsize": 8, "axes.edgecolor": EIXO, "axes.labelcolor": TINTA,
    "xtick.color": TINTA2, "ytick.color": TINTA2, "axes.spines.top": False, "axes.spines.right": False,
    "axes.linewidth": 0.7, "axes.grid": True, "grid.color": GRADE, "grid.linewidth": 0.6, "axes.axisbelow": True,
    "lines.linewidth": 1.4, "lines.markersize": 3.5, "mathtext.fontset": "stix", "pdf.fonttype": 3,
})
LARG = 15 / 2.54  # 15 cm


def nome(inst):
    return CURTO.get(inst, inst)


# ============================================================================================ Fig. 1
def fig1():
    """Exemplo da poda por tempo (pedido do Juliano em 02/12; o deck segue com o exemplo antigo): δ = 4, aresta
    inicial (s, a, 1), janela (1, 5]; ciclos s→a→b→s (1, 2, 5) e s→a→c→s (1, 3, 4). c volta a s, mas só saindo até
    4: R∞(a) = 3, R∞(b) = 5, R∞(c) = 4. Conferido com build/sequencial e build/kdfs -tws 4 ("3, 2"; "Total, 2").
    2SCENT: o tempo de fechamento de um vértice é o instante de chegada; (u, x, t) só entra em x se t < ct(x).
    K4 sem cruzamentos: s, a e b no triângulo, c dentro."""
    pos = {"s": (0.0, 0.0), "a": (1.35, 1.75), "b": (3.4, 0.0), "c": (1.35, 0.8)}
    arestas = [("s", "a", 1), ("a", "b", 2), ("b", "s", 5), ("a", "c", 3), ("c", "s", 4), ("b", "c", 4)]
    ciclos = {("s", "a"), ("a", "b"), ("b", "s"), ("a", "c"), ("c", "s")}
    rot = {("s", "a"): (-0.14, 0.1), ("a", "b"): (0.14, 0.1), ("b", "s"): (0, -0.2), ("a", "c"): (-0.12, 0.0),
           ("c", "s"): (-0.06, 0.15), ("b", "c"): (0.04, 0.15)}
    fig, axs = plt.subplots(1, 2, figsize=(LARG, 1.6))
    titulos = ["(a) poda do 2SCENT: escrita pela própria busca", "(b) R$_\\infty$: calculada antes, só lida"]
    for k, ax in enumerate(axs):
        ax.set_axis_off()
        ax.set_xlim(-0.45, 4.35)
        ax.set_ylim(-0.45, 2.05)
        ax.set_title(titulos[k], fontsize=9, loc="left", color=TINTA)
        for u, w, t in arestas:
            ciclo = (u, w) in ciclos
            podada = k == 1 and (u, w) == ("b", "c")
            cor = "#1f4e9a" if ciclo else TINTA2
            (x0, y0), (x1, y1) = pos[u], pos[w]
            ax.add_patch(FancyArrowPatch((x0, y0), (x1, y1), arrowstyle="-|>", mutation_scale=9, color=cor,
                                         lw=1.6 if ciclo else 1.0, linestyle="--" if podada else "-",
                                         shrinkA=9, shrinkB=9))
            mx, my = (x0 + x1) / 2, (y0 + y1) / 2
            dx, dy = rot[(u, w)]
            ax.text(mx + dx, my + dy, str(t), ha="center", va="center", fontsize=8, color=cor)
        for n_, (x, y) in pos.items():
            ax.scatter([x], [y], s=170, color="white", edgecolor=TINTA, lw=1.0, zorder=3)
            ax.text(x, y, n_, ha="center", va="center", fontsize=9, color=TINTA, zorder=4, style="italic")
        if k == 0:
            ax.text(1.5, 0.36, "inútil a partir de 4", fontsize=7.5, color="#c8501e", ha="center", va="center")
        else:
            for n_, txt, dx, dy in (("a", "R$_\\infty$ = 3", -0.62, 0.05), ("b", "R$_\\infty$ = 5", 0.58, 0.0),
                                    ("c", "R$_\\infty$ = 4", 0.63, 0.06)):
                x, y = pos[n_]
                ax.text(x + dx, y + dy, txt, fontsize=7.5, ha="center", va="center", color=TINTA)
            ax.text(2.0, 0.32, "podada", fontsize=7.5, color="#c8501e", ha="center", va="center")
            ax.text(4.3, -0.38, "janela do grupo: (1, 5]", fontsize=7.5, ha="right", color=TINTA2)
    fig.subplots_adjust(left=0.01, right=0.99, top=0.86, bottom=0.02, wspace=0.05)
    fig.savefig(FIG / "fig1_exemplo.pdf")
    plt.close(fig)


# ============================================================================================ Fig. 2
ESCALA = ["wiki-talk 72 h", "stackoverflow 24 h", "bitcoinotc 1000 h", "higgs 72 h", "aml-hi-medium 720 h"]


def fig2():
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(LARG, 1.8))
    for i in ESCALA:
        t1, ts = D.escala(i)
        ps = sorted(ts)
        s = [t1 / ts[p] for p in ps]
        e = [t1 / ts[p] / p for p in ps]
        a1.plot(ps, s, color=COR[i], marker=MARCA[i], label=nome(i))
        a2.plot(ps, e, color=COR[i], marker=MARCA[i])
        s8, s16 = t1 / ts[8], t1 / ts[16]
        kf = (1 / s8 - 1 / 8) / (1 - 1 / 8)
        anota(f"S(8) {i}", round(s8, 2), "16-bateria-0010 bloco E (T1 do bloco A)")
        anota(f"S(16) {i}", round(s16, 2), "16-bateria-0010 bloco E")
        anota(f"E(8) {i}", round(s8 / 8, 3), "16-bateria-0010 bloco E")
        anota(f"Karp-Flatt e(8) {i}", round(kf, 4), "16-bateria-0010 bloco E")
        anota(f"ganho SMT T(8)/T(16) {i}", round(ts[8] / ts[16], 3), "16-bateria-0010 bloco E")
        anota(f"desbalanceamento 16t {i}", D.imbalance(i).get(16), "16-bateria-0010 bloco E, coluna imbalance")
    t1, tc = D.escala("bitcoinotc 1000 h", "coarse")
    ps = sorted(tc)
    a1.plot(ps, [t1 / tc[p] for p in ps], color=COR["bitcoinotc 1000 h"], ls="--", marker="^", mfc="white",
            label="bitcoinotc, grosso")
    anota("S(16) grosso bitcoinotc", round(t1 / tc[16], 2), "16-bateria-0010 bloco E, par_coarse")
    imb_c = D.imbalance("bitcoinotc 1000 h", "coarse")
    anota("desbalanceamento grosso bitcoinotc por p", {p: round(x, 2) for p, x in imb_c.items()},
          "16-bateria-0010 bloco E")
    for ax in (a1, a2):
        ax.axvspan(8.5, 16.5, color="#f4f4f4", zorder=0)
        ax.set_xlim(0.5, 16.5)
        ax.set_xticks([1, 4, 8, 12, 16])
        ax.set_xlabel("threads $p$ (fundo cinza: SMT)")
    a1.plot([1, 8], [1, 8], color="#b5b5b5", ls=":", lw=1.0)
    a1.text(6.4, 7.4, "ideal", fontsize=7.5, color="#9a9a9a", rotation=38)
    a1.set_ylabel("speedup $S(p) = T_1/T(p)$")
    a1.set_ylim(0, 10.5)
    a2.set_ylabel("eficiência $E(p) = S(p)/p$")
    a2.set_ylim(0, 1.05)
    a2.yaxis.set_major_formatter(FuncFormatter(lambda y, _: v(y, 1)))
    a1.set_title("(a) speedup", loc="left", fontsize=8.5, color=TINTA)
    a2.set_title("(b) eficiência", loc="left", fontsize=8.5, color=TINTA)
    a1.set_yticks([0, 2, 4, 6, 8, 10])
    a2.set_yticks([0, .2, .4, .6, .8, 1])
    h, l_ = a1.get_legend_handles_labels()
    h, l_ = zip(*[(hh, ll) for hh, ll in zip(h, l_) if ll != "bitcoinotc, grosso"])  # o tracejado só existe no (a)
    a2.legend(h, l_, loc="lower left", ncol=2, frameon=False, handlelength=1.8, columnspacing=1.0, fontsize=7.5,
              borderaxespad=0.2)
    fig.subplots_adjust(left=0.075, right=0.985, top=0.9, bottom=0.21, wspace=0.28)
    fig.savefig(FIG / "fig2_escala.pdf")
    plt.close(fig)


# ============================================================================================ Fig. 3
PERFIL = ["wiki-talk 72 h", "stackoverflow 24 h", "aml-hi-medium 720 h", "higgs 72 h", "bitcoinotc 1000 h",
          "email-eu 144 h", "nlwiki 1000 s", "stackoverflow 66 h"]


def perfil(inst):
    if inst == "higgs 72 h":
        rs = D.exp_linhas(bloco="E6", instancia=inst, config="gpu_perfil_b1")
        fonte = "apresentacao/medicoes/exp E6 (gpu_perfil)"
    else:
        rs = D.ok(D.sel(D.linhas(str(D.B16)), bloco="D", instancia=inst, config=f"gpu_perfil_{D.var(inst)}"))
        fonte = "16-bateria-0010 bloco D (gpu_perfil)"
    ex = [json.loads(r["extra"]) for r in rs if r["extra"]]
    f1 = D.med(float(e["fase1_s"]) for e in ex)
    f2 = D.med(float(e["fase2_s"]) for e in ex)
    la = D.med(float(e["lanes_pct"]) for e in ex)
    return f1, f2, la, fonte


def fig3():
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(LARG, 1.85), gridspec_kw={"width_ratios": [1.05, 1]})
    deltas = [12, 24, 36, 48, 66, 72]
    um, dez6, gpu, ibm, teto = {}, {}, {}, {}, {}
    for d in deltas:
        i = f"stackoverflow {d} h"
        um[d] = D.mediana_cfg(D.B16, instancia=i, config="seq_b1_1t")
        dez6[d] = D.mediana_cfg(D.B16, instancia=i, config="par_b1_16t")
        gpu[d] = D.mediana_cfg(D.B18, "tempo_gpu_justo_s", instancia=i, config="gpu_b1")
        t, lim = ibm16_c(i)
        if t:
            ibm[d] = t
        if lim:
            teto[d] = lim
    um[24], dez6[24], gpu[24] = D.t1_melhor("stackoverflow 24 h")[0], D.cpu16("stackoverflow 24 h"), \
        D.gpu_justo("stackoverflow 24 h")
    ibm[24] = D.ibm16("stackoverflow 24 h")
    um[66] = kdfs1_b11("stackoverflow 66 h")
    um[72] = D._p14("stackoverflow 72 h", "seq", "contagem_s")
    for d in (66, 72):
        dez6[d], gpu[d] = D.cpu16(f"stackoverflow {d} h"), D.gpu_justo(f"stackoverflow {d} h")
    series = (("IBM, 16 threads", ibm, "#8a8a8a", "s"), ("nosso, 1 thread", um, "#6fa3de", "o"),
              ("nosso, 16 threads", dez6, "#1f4e9a", "o"), ("GPU", gpu, "#c8501e", "D"))
    for rot, s, cor, mk in series:
        ds = [d for d in deltas if s.get(d)]
        a1.plot(ds, [s[d] for d in ds], color=cor, marker=mk, label=rot)
        anota(f"stackoverflow tempo × δ: {rot}", {d: round(s[d], 2) for d in ds}, "bloco C da 16, 18, 13, 14, 11")
    for d in deltas:
        anota(f"stackoverflow {d} h: 16t ÷ GPU", round(dez6[d] / gpu[d], 2), "idem")
        anota(f"stackoverflow {d} h: 1t ÷ GPU", round(um[d] / gpu[d], 2), "idem")
    for d, lim in teto.items():
        a1.scatter([d], [lim], marker="^", color="#8a8a8a", s=14)
        a1.text(d + 1.5, lim, f"IBM > {round(lim / 60)} min", fontsize=7.5, color="#8a8a8a", va="center")
        anota(f"IBM 16t stackoverflow {d} h passou do teto (s)", lim, "16-bateria-0010 bloco C")
    a1.set_yscale("log")
    a1.set_ylim(0.6, 2.2e5)
    a1.set_yticks([1, 10, 60, 600, 3600, 18000])
    a1.set_yticklabels(["1 s", "10 s", "1 min", "10 min", "1 h", "5 h"])
    a1.set_xticks(deltas)
    a1.set_xlabel("janela $\\delta$ (horas), stackoverflow")
    a1.set_ylabel("tempo")  # a série da GPU inclui preparação e cópia (legenda da Tab. 1)
    a1.legend(loc="upper left", frameon=False, borderaxespad=0.1, ncol=2, columnspacing=0.8, handlelength=1.6)
    # (b) perfil da GPU
    linhas = []
    for i in PERFIL:
        f1, f2, la, fonte = perfil(i)
        linhas.append((i, f1, f2, la))
        anota(f"GPU perfil {i}: fase1, fase2 (s), lanes (%)", (round(f1, 3), round(f2, 3), la), fonte)
    ys = range(len(linhas))
    for y, (i, f1, f2, la) in zip(ys, linhas):
        fr = f2 / (f1 + f2)
        a2.barh(y, 1 - fr, color="#6fa3de", height=0.62)
        a2.barh(y, fr, left=1 - fr, color="#c8501e", height=0.62)
        a2.text(1.03, y, f"{v(la, 0)}%", va="center", fontsize=7.5, color=TINTA)
    a2.set_yticks(list(ys))
    a2.set_yticklabels([nome(i) for i, *_ in linhas])
    a2.invert_yaxis()
    a2.set_xlim(0, 1)
    a2.set_xticks([0, 0.5, 1])
    a2.set_xticklabels(["0", "50%", "100%"])
    a2.grid(axis="y", visible=False)
    a2.set_xlabel("fase 1 (azul) × ondas da fase 2 (laranja)")
    a1.set_title("(a) tempo conforme a janela", loc="left", fontsize=8.5, color=TINTA)
    a2.set_title("(b) perfil da GPU", loc="left", fontsize=8.5, color=TINTA)
    a2.set_title("lanes ativas", loc="right", fontsize=7.5, color=TINTA2)
    a2.spines["left"].set_visible(False)
    a2.tick_params(axis="y", length=0)
    fig.subplots_adjust(left=0.095, right=0.95, top=0.9, bottom=0.215, wspace=0.45)
    fig.savefig(FIG / "fig3_gpu.pdf")
    plt.close(fig)


# ============================================================================================ Tab. 1
ORDEM = ["collegemsg 48 h", "email-eu 72 h", "email-eu 144 h", "bitcoinotc 1000 h", "bitcoinalpha 3000 h",
         "higgs 72 h", "mathoverflow 288 h", "askubuntu 336 h", "superuser 168 h", "wiki-talk 72 h", "wiki-talk 144 h",
         "nlwiki 1000 s", "aml-hi-medium 720 h", "stackoverflow 24 h", "stackoverflow 66 h", "stackoverflow 72 h"]


def tab1():
    linhas, s16s, razoes = [], {}, {}
    for i in ORDEM:
        tot, _ = D.totais(i)
        t1, prog = D.t1_melhor(i)
        adaga = ""
        if not t1:
            t1 = D._p14(i, "seq", "contagem_s") if i == "stackoverflow 72 h" else kdfs1_b11(i)
            adaga = "$^\\dagger$"
        seqs = D.ibm_seq(i)
        ibm1 = min(seqs.values()) if seqs else None
        marca1 = ""
        if i in IBM1_ORIGINAL:
            ibm1, marca1 = IBM1_ORIGINAL[i][0], "$^\\ddagger$"
        ibm16 = D.ibm16(i) or IBM16_TRIAGEM.get(i)
        marca16 = "$^\\ddagger$" if i in IBM16_TRIAGEM else ""
        c16, g = D.cpu16(i), D.gpu_justo(i)
        s16 = t1 / c16
        s16s[i], razoes[i] = s16, c16 / g

        def cel_ibm(t, chave, marca):
            if t:
                return tempo_tab(t) + marca
            lim = MAIS_DE.get((chave, i))
            return f"$>${tempo_tab(lim)}" if lim else "---"
        linhas.append(" & ".join([
            nome(i).replace(" h", "\\,h").replace(" s", "\\,s"), milhoes(m_arestas(i) or 0), potencia(tot),
            cel_ibm(ibm1, "ibm1", marca1), cel_ibm(ibm16, "ibm16", marca16), tempo_tab(t1) + adaga, tempo_tab(c16),
            tempo_tab(g), vx(s16), vx(c16 / g, 2)]) + r" \\")
        anota(f"Tab1 {i}", {"ciclos": tot, "IBM1t": ibm1, "IBM16t": ibm16, "T1": round(t1, 2), "T1_fonte":
                            prog or ("seq 14" if i == "stackoverflow 72 h" else "kdfs B11"), "16t": c16, "GPU": g,
                            "S16": round(s16, 2), "16t/GPU": round(c16 / g, 2)}, "ver docstring")
    anota("S(16) faixa Tab1", (round(min(s16s.values()), 2), round(max(s16s.values()), 2)), "Tab1")
    ganha = [i for i, r in razoes.items() if r > 1]
    anota("GPU ganha dos 16t em", (len(ganha), "de", len(razoes), "faixa",
                                   round(min(razoes[i] for i in ganha), 2), round(max(razoes.values()), 2)), "Tab1")
    corpo = "\n".join(linhas)
    (TAB / "tab1_instancias.tex").write_text(
        "% gerado por artigo/scripts/gera_figuras_tabelas.py; não editar à mão\n"
        "\\begin{tabular}{@{}lrrrrrrrrr@{}}\n\\toprule\n"
        "Grafo, $\\delta$ & $m$ & ciclos & IBM 1t & IBM 16t & $T_1$ & 16t & GPU & $S(16)$ & 16t/GPU \\\\\n"
        "\\midrule\n" + corpo + "\n\\bottomrule\n\\end{tabular}\n")


# ============================================================================================ Tab. 2
NUCLEO = ["wiki-talk 72 h", "stackoverflow 24 h", "bitcoinotc 1000 h", "higgs 72 h", "aml-hi-medium 720 h"]
LINHAS_M = [("static_bloco", "static, bloco"), ("guided_1", "guided, 1"), ("dynamic_1", "dynamic, 1"),
            ("dynamic_256", "dynamic, 256"), ("lpt", "LPT, 1"), ("tarefas_16", "tarefas, lote 16 (padrão)")]
# todas as estratégias do bloco M (para os números do texto, não para a tabela)
GROSSAS_M = ["static_bloco", "static_64", "dynamic_1", "dynamic_16", "dynamic_64", "dynamic_256", "guided_1",
             "guided_16", "lpt", "sementes", "hibrido_lb"]
TAREFAS_M = ["tarefas_1", "tarefas_16", "tarefas_64"]
LINHAS_E2 = [("coarse_static", "static, 1"), ("coarse_guided", "guided, 1"), ("coarse_dynamic", "dynamic, 1"),
             ("tasks", "tarefas, lote 16 (padrão)")]


def tab2():
    usa_m = B19.exists() and any(r["bloco"] == "M" and r["status"] == "ok" for r in D.linhas(str(B19)))
    linhas = []
    if usa_m:
        fonte, regras = "19-estrategias-cpu (bloco M)", LINHAS_M

        def med(i, rot, campo):
            return D.mediana_cfg(B19, campo, bloco="M", instancia=i, config=f"par_{rot}_{D.var(i)}_16t")
    else:
        fonte, regras = "apresentacao/medicoes/exp E2 (sem E2|bitcoinotc|coarse_static|r1)", LINHAS_E2

        def med(i, rot, campo):
            return D.exp(campo, bloco="E2", instancia=i, config=f"par_tempos_{D.var(i)}_{rot}")
    melhor = {}
    cel = {}
    for i in NUCLEO:
        t1 = D.t1_melhor(i)[0]
        for rot, _ in regras:
            t, imb = med(i, rot, "tempo_contagem_s"), med(i, rot, "imbalance")
            cel[(i, rot)] = (t1 / t if t else None, imb)
        melhor[i] = max(s for s, _ in (cel[(i, r)] for r, _ in regras) if s)
    for rot, rotulo in regras:
        cs = []
        for i in NUCLEO:
            s, imb = cel[(i, rot)]
            if s is None:
                cs.append("---")
                continue
            txt = vx(s)
            if abs(s - melhor[i]) < 1e-9:
                txt = f"\\textbf{{{txt}}}"
            cs.append(f"{txt} ({v(imb, 2)})")
        linhas.append(f"{rotulo} & " + " & ".join(cs) + r" \\")
        anota(f"Tab2 {rot}", {i: (round(cel[(i, rot)][0], 2) if cel[(i, rot)][0] else None, cel[(i, rot)][1])
                              for i in NUCLEO}, fonte)
    if usa_m:
        legenda = ("Estratégias da CPU com 16 threads: $S(16)$ e, entre parênteses, o desbalanceamento (thread mais "
                   "lenta ÷ média). As cinco primeiras distribuem grupos inteiros (LPT: maior estimativa de trabalho antes, até "
                   "1,90\\x{} mais lento que sem ordenar, em 1 thread); a última doa subárvores. Em negrito, a melhor de cada coluna.")
    else:
        legenda = ("Grupos inteiros contra doação de subárvores, com 16 threads: $S(16)$ sobre $T_1$ e, entre "
                   "parênteses, o desbalanceamento (tempo ativo da thread mais lenta dividido pela média). static, guided e "
                   "dynamic distribuem grupos com lote 1. Em negrito, a melhor de cada instância.")
    (TAB / "tab2_estrategias.tex").write_text(
        f"% gerado por artigo/scripts/gera_figuras_tabelas.py a partir de {fonte}; não editar à mão\n"
        "\\begin{table}[t]\n\\centering\n\\caption{" + legenda + "}\n\\label{tab:estrategias}\n"
        "\\footnotesize\n\\setlength{\\tabcolsep}{3.5pt}\n"
        "\\begin{tabular}{@{}lccccc@{}}\n\\toprule\n"
        "Estratégia & " + " & ".join(nome(i).replace(" h", "\\,h") for i in NUCLEO) + " \\\\\n\\midrule\n"
        + "\n".join(linhas) + "\n\\bottomrule\n\\end{tabular}\n\\end{table}\n")
    return fonte


# ============================================================================================ Tab. 3
NCU = D.RES / "20-ncu"
CASOS_NCU = [("wikitalk72_fase1", "wiki-talk, fase 1", "wiki-talk 72 h"),
             ("aml720_fase1", "aml, fase 1", "aml-hi-medium 720 h"),
             ("bitcoinotc_onda", "bitcoinotc, ondas", "bitcoinotc 1000 h")]
ESCALA_BYTES = {"byte": 1, "Kbyte": 1e3, "Mbyte": 1e6, "Gbyte": 1e9, "Tbyte": 1e12}


def ncu(arq):
    """Lançamentos de um *.raw.csv do Nsight Compute: lista de dicionários {métrica: valor}, bytes em bytes."""
    with open(NCU / f"{arq}.raw.csv") as f:
        rs = list(csv.reader(f))
    cab, uni = rs[0], rs[1]
    out = []
    for r in rs[2:]:
        d = {}
        for c, u, x in zip(cab, uni, r):
            try:
                d[c] = float(x.replace(",", "")) * ESCALA_BYTES.get(u, 1)
            except ValueError:
                d[c] = x
        out.append(d)
    return out


def faixa(xs, fmt):
    a, b = fmt(min(xs)), fmt(max(xs))
    return a if a == b else f"{a}\\,a\\,{b}"


def f_pct(x):
    """< 10: uma casa; acima de 95 (acerto na L2): uma casa; senão inteiro."""
    return v(x, 1) if x < 10 or x >= 95 else v(x, 0)


def f_num(x):
    return v(x, 1) if x < 10 else v(x, 0)


def f_ipb(x):
    if x < 10:
        return v(x, 1)
    if x < 1000:
        return v(x, 0)
    return f"{round(x, -2):,.0f}".replace(",", ".")


def tab3():
    linhas = []
    for arq, rot, inst in CASOS_NCU:
        ks = ncu(arq)
        bloco = [k for k in ks if k["Kernel Name"].startswith("void fase1<")]
        regs = {k["launch__registers_per_thread"] for k in ks}
        ocup = {round(k["sm__maximum_warps_per_active_cycle_pct"], 1) for k in ks}
        assert len(regs) == 1 and len(ocup) == 1, arq
        fp = sum(k["smsp__sass_thread_inst_executed_op_fp32_pred_on.sum"] for k in ks)
        ipb = [k["smsp__thread_inst_executed.sum"] / (k["dram__bytes_read.sum"] + k["dram__bytes_write.sum"]) for k in ks]
        col = {
            "dram": [k["gpu__dram_throughput.avg.pct_of_peak_sustained_elapsed"] for k in ks],
            "sm": [k["sm__throughput.avg.pct_of_peak_sustained_elapsed"] for k in ks],
            "emissao": [k["sm__issue_active.avg.pct_of_peak_sustained_elapsed"] for k in ks],  # mesma base (elapsed) de DRAM e SM
            "prontas": [k["smsp__warps_eligible.avg.per_cycle_active"] for k in ks],
            "l2": [k["lts__t_sector_hit_rate.pct"] for k in ks],
            "lanes": [k["smsp__thread_inst_executed_pred_on_per_inst_executed.ratio"] / 32 * 100 for k in ks],
            "mem": [k["smsp__average_warps_issue_stalled_long_scoreboard_per_issue_active.ratio"] for k in ks],
            "barreira": [k["smsp__average_warps_issue_stalled_barrier_per_issue_active.ratio"] for k in (bloco or ks)],
            "barreira_warp": [k["smsp__average_warps_issue_stalled_barrier_per_issue_active.ratio"] for k in ks
                              if k["Kernel Name"].startswith("void fase1w<")],
        }
        anota(f"Nsight {arq}: registradores, ocupação teórica (%), instruções fp32", (int(regs.pop()), ocup.pop(), fp),
              "20-ncu/*.raw.csv")
        anota(f"Nsight {arq}: instruções de thread por byte da DRAM (mín., máx.)", (round(min(ipb), 2), round(max(ipb), 1)),
              "20-ncu/*.raw.csv")
        for c, xs in col.items():
            if xs:
                anota(f"Nsight {arq}: {c} (mín., méd., máx.)", (round(min(xs), 3), round(statistics.mean(xs), 3),
                                                              round(max(xs), 3)), "20-ncu/*.raw.csv")
        r0 = ks[0]
        celulas = [rot, f"{int(r0['launch__registers_per_thread'])} ({v(r0['sm__maximum_warps_per_active_cycle_pct'], 1)})",
                   faixa(ipb, f_ipb), faixa(col["dram"], f_pct), faixa(col["sm"], f_pct), faixa(col["emissao"], f_pct),
                   faixa(col["prontas"], lambda x: v(x, 2)), faixa(col["l2"], f_pct), faixa(col["lanes"], f_pct),
                   faixa(col["mem"], f_num),
                   faixa(col["barreira"], f_num) + ("$^*$" if bloco else "")]
        linhas.append(" & ".join(celulas) + r" \\")
    (TAB / "tab3_ncu.tex").write_text(
        "% gerado por artigo/scripts/gera_figuras_tabelas.py a partir de 20-ncu/*.raw.csv e do perfil instrumentado;"
        " não editar à mão\n"
        "\\begin{tabular}{@{}lrrrrrrrrrr@{}}\n\\toprule\n"
        " & Regs. & Instr./ & \\multicolumn{3}{c}{\\% do pico} & Warps & Acerto & Lanes & "
        "\\multicolumn{2}{c@{}}{Espera} \\\\\n\\cmidrule(lr){4-6}\\cmidrule(l){10-11}\n"
        "Caso & (ocup. teór.) & byte & DRAM & SM & Emissão & prontos & L2 (\\%) & exec. (\\%) & memória & barreira \\\\\n"
        "\\midrule\n" + "\n".join(linhas) + "\n\\bottomrule\n\\end{tabular}\n")


def vagas_e4a():
    """Fase 1 do wiki-talk 72 h conforme as vagas (modo warp), bloco E4a."""
    for vg in (16, 256, 512, "max"):
        rs = D.exp_linhas(bloco="E4a", instancia="wiki-talk 72 h", config=f"gpu_b1_warp_v{vg}")
        f1 = [float(json.loads(r["extra"])["fase1_s"]) for r in rs if r["extra"] and r["status"] == "ok"]
        if f1:
            anota(f"E4a wiki-talk 72 h, fase 1 com {vg} vagas (modo warp): mediana (s), repetições",
                  (round(statistics.median(f1), 3), len(f1)), "apresentacao/medicoes/exp E4a")


def perfil_sequencial():
    """Etapas do sequencial_perfil (contador de ciclos do processador), E1, mediana de 3 repetições."""
    import glob
    import re
    for inst, chave in (("wiki-talk 72 h", "wiki-talk_72_h"), ("stackoverflow 24 h", "stackoverflow_24_h"),
                        ("aml-hi-medium 720 h", "aml-hi-medium_720_h"), ("higgs 72 h", "higgs_72_h"),
                        ("bitcoinotc 1000 h", "bitcoinotc_1000_h")):
        rev, dfs = [], []
        for arq in sorted(glob.glob(str(ART.parent / f"apresentacao/medicoes/exp/brutos/E1_{chave}_3600_seq_perfil_*.txt"))):
            m = re.search(r"Perfil TSC: (.*)", Path(arq).read_text())
            d = {k: int(x) for k, x in re.findall(r"(\w+)=(\d+)", m.group(1))}
            rev.append((d["bfs"] + d["limpa"]) / d["total"] * 100)
            dfs.append(d["dfs_com_dp"] / d["total"] * 100)
        anota(f"sequencial por etapa {inst}: busca reversa + limpeza (%), busca em profundidade (%), repetições",
              (round(statistics.median(rev), 2), round(statistics.median(dfs), 2), len(rev)),
              "apresentacao/medicoes/exp/brutos E1 seq_perfil (TSC)")


def estrategias_texto():
    """Números da Seção 6.2 tirados do bloco M (todas as estratégias, não só as linhas da Tab. 2)."""
    if not (B19.exists() and any(r["bloco"] == "M" and r["status"] == "ok" for r in D.linhas(str(B19)))):
        return
    F = "19-estrategias-cpu (bloco M)"
    sete = ["collegemsg 48 h", "email-eu 72 h", "wiki-talk 72 h", "aml-hi-medium 720 h", "stackoverflow 24 h",
            "higgs 72 h", "bitcoinotc 1000 h"]

    def m(i, rot, p, campo="tempo_contagem_s"):
        return D.mediana_cfg(B19, campo, bloco="M", instancia=i, config=f"par_{rot}_{D.var(i)}_{p}t")

    def s(i, rot, p=16):
        t = m(i, rot, p)
        return D.t1_melhor(i)[0] / t if t else None

    todas = GROSSAS_M + TAREFAS_M
    for p in (16, 8):
        atras = {}
        for i in sete:
            melhor = max(todas, key=lambda r: s(i, r, p) or 0)
            atras[i] = (melhor, round(s(i, melhor, p), 2), round(s(i, "tarefas_16", p), 2),
                        round(s(i, melhor, p) / s(i, "tarefas_16", p), 3))
        anota(f"M {p}t: melhor estratégia, S, S tarefas 16, melhor ÷ tarefas", atras, F)
        anota(f"M {p}t: tarefas 16 fica a até (melhor ÷ tarefas)", max(a[3] for a in atras.values()), F)
    for i in ("wiki-talk 72 h", "stackoverflow 24 h", "aml-hi-medium 720 h"):
        anota(f"M 16t {i}: dynamic 256 × tarefas 16", (round(s(i, "dynamic_256"), 2), round(s(i, "tarefas_16"), 2)), F)
    for i in ("bitcoinotc 1000 h", "higgs 72 h"):
        g = max(GROSSAS_M, key=lambda r: s(i, r) or 0)
        imbs = [m(i, r, 16, "imbalance") for r in GROSSAS_M]
        anota(f"M 16t {i}: melhor grossa, S, tarefas 16, razão", (g, round(s(i, g), 2), round(s(i, "tarefas_16"), 2),
                                                                  round(s(i, "tarefas_16") / s(i, g), 2)), F)
        anota(f"M 16t {i}: desbalanceamento das grossas (mín, máx); tarefas 16",
              (round(min(imbs), 2), round(max(imbs), 2), m(i, "tarefas_16", 16, "imbalance")), F)
        anota(f"M 16t {i}: guided 1 e 16, static bloco", (round(s(i, "guided_1"), 2), round(s(i, "guided_16"), 2),
                                                          round(s(i, "static_bloco"), 2)), F)
    anota("M 16t: static bloco (mín, máx) nas 7", (round(min(s(i, "static_bloco") for i in sete), 2),
                                                   round(max(s(i, "static_bloco") for i in sete), 2)), F)
    anota("M 16t: desbalanceamento máximo das tarefas 16 no núcleo",
          max(m(i, "tarefas_16", 16, "imbalance") for i in NUCLEO), F)
    anota("M 16t: subárvores doadas (tarefas 16, mediana)",
          {i: m(i, "tarefas_16", 16, "tarefas_doadas") for i in NUCLEO}, F)
    for i in ("wiki-talk 72 h", "stackoverflow 24 h"):
        t_d, t_l = m(i, "dynamic_1", 1), m(i, "lpt", 1)
        anota(f"M 1t {i}: LPT ÷ dynamic 1 (tempos)", (round(t_l / t_d, 2), round(t_l, 2), round(t_d, 2)), F)
        cont = {(r["avanco"], r["reverso"]) for r in D.ok(D.sel(D.linhas(str(B19)), bloco="M", instancia=i))
                if r["config"] in (f"par_lpt_{D.var(i)}_1t", f"par_dynamic_1_{D.var(i)}_1t")}
        anota(f"M 1t {i}: (avanço, reverso) iguais no LPT e no dynamic 1", cont, F)
        anota(f"M 16t {i}: LPT, híbrido, tarefas 16", (round(s(i, "lpt"), 2), round(s(i, "hibrido_lb"), 2),
                                                       round(s(i, "tarefas_16"), 2)), F)
    smt = {i: round(m(i, "tarefas_16", 8) / m(i, "tarefas_16", 16), 2) for i in sete}
    anota("M SMT T(8)/T(16) tarefas 16", smt, F)
    anota("M SMT T(8)/T(16) dynamic 1", {i: round(m(i, "dynamic_1", 8) / m(i, "dynamic_1", 16), 2) for i in sete}, F)


# ===================================================================================== números do texto
def corretude():
    """Execuções completas (status ok, com total e hash do histograma, k = 0) das baterias 16, 17, 18, dos
    experimentos e, se existir, do bloco M; separa os nossos programas da IBM e confere um hash por instância."""
    from collections import defaultdict
    fontes = [D.B16, D.B17, D.B18, D.EXP / "execucoes.csv", B19]
    nossos = ibm = 0
    hashes, insts = defaultdict(set), set()
    for arq in fontes:
        for r in D.linhas(str(arq)):
            if r.get("status") != "ok" or not r.get("total") or not r.get("hash_hist") or r.get("k", "0") not in ("0", ""):
                continue
            insts.add(r["instancia"])
            hashes[r["instancia"]].add(r["hash_hist"])
            if r["programa"].startswith("ibm") and r["programa"] != "ibm_gpu":  # ibm_gpu é o nosso porte
                ibm += 1
            else:
                nossos += 1
    divergentes = [i for i, h in hashes.items() if len(h) > 1]
    anota("corretude: execuções completas (nossos, IBM, instâncias, instâncias com mais de um hash)",
          (nossos, ibm, len(insts), divergentes), "16, 17, 18, exp e 19 (se houver)")
    mutacao = (ART.parent / "apresentacao/medicoes/E5/mutacao.txt").read_text().splitlines()
    anota("mutação (E5)", " / ".join(l.strip() for l in mutacao[1:]), "apresentacao/medicoes/E5/mutacao.txt")
    maior = 0
    for arq in sorted((D.RES / "14-instancia-pesada").glob("stackoverflow_72h_*.txt")):
        for ln in arq.read_text(errors="replace").splitlines():
            p = [x.strip() for x in ln.split(",")]
            if len(p) == 2 and p[0].isdigit() and p[1].isdigit() and int(p[1]) > 0:
                maior = max(maior, int(p[0]))
    anota("maior ciclo das instâncias reais (arestas), stackoverflow 72 h", maior,
          "14-instancia-pesada/stackoverflow_72h_*.txt (histograma) e maior_ciclo do execucoes.csv")
    tam = (Path.home() / "teste_ciclos/dados/stackoverflow.txt").stat().st_size
    anota("tamanho do arquivo do stackoverflow (GB)", round(tam / 1e9, 2), "~/teste_ciclos/dados")


def numeros_texto():
    corretude()
    # ganho do algoritmo, 7 instâncias do slide 9
    sete = ["collegemsg 48 h", "email-eu 72 h", "wiki-talk 72 h", "aml-hi-medium 720 h", "stackoverflow 24 h",
            "higgs 72 h", "bitcoinotc 1000 h"]
    ganhos = {}
    for i in sete:
        seqs = D.ibm_seq(i)
        melhor = min(seqs, key=seqs.get)
        t1 = D.t1_melhor(i)[0]
        ganhos[i] = seqs[melhor] / t1
        av, rv = D.contadores(i)
        anota(f"ganho do algoritmo {i}", (round(ganhos[i], 1), melhor, round(seqs[melhor], 1), round(t1, 2)),
              "melhor IBM 1t (10, 11, E7, E11) ÷ T1 bloco A")
        ibm16 = D.ibm16(i)
        anota(f"IBM S(16) sobre o próprio melhor sequencial {i}", round(seqs[melhor] / ibm16, 2), "11-bateria-final")
        anota(f"IBM 16t ÷ nosso 16t (tempo) {i}", round(ibm16 / D.cpu16(i), 1), "11 e 13")
        anota(f"nosso S(16) Tab1 {i}", round(t1 / D.cpu16(i), 2), "bloco A e 13")
        anota(f"contadores kdfs {i} (avanço, reverso)", (av, rv), "11-bateria-final")
        p = D.passos_ibm(i)
        if p and av is not None:
            anota(f"passos do porte fiel da IBM por aresta nossa {i} (passos, passos ÷ arestas, arestas ÷ passos, fração no reverso)",
                  (p, round(p / (av + rv), 3), round((av + rv) / p, 1), round(rv / (av + rv), 4)), "16 (ibm_gpu_l1, úteis) e 11-bateria-final")
    anota("ganho do algoritmo mediana (7)", round(statistics.median(ganhos.values()), 1), "acima")
    # pré-filtro (-algo 10)
    for i in ("wiki-talk 1 h", "wiki-talk 12 h", "wiki-talk 24 h", "stackoverflow 12 h"):
        seqs = D.ibm_seq(i)
        t1 = D.mediana_cfg(D.B16, bloco="C", instancia=i, config="seq_b1_1t") or kdfs1_b11(i)
        if seqs.get("-algo 10") and t1:
            anota(f"-algo 10 ÷ nosso 1t {i}", round(seqs["-algo 10"] / t1, 1), "11 e bloco C/kdfs")
    # E8: balde e poda com o paralelo.cpp, 16 threads
    for i, cfgs in (("aml-hi-medium 720 h", ("B3600", "B2592000", "poda0")), ("wiki-talk 72 h", ("B3600", "B86400",
                    "B259200", "poda0")), ("bitcoinotc 1000 h", ("B3600", "B3600000")), ("higgs 72 h", ("B3600",
                    "B259200")), ("stackoverflow 24 h", ("B3600", "B14400"))):
        for c in cfgs:
            cfg = f"par_{D.var(i)}_16t_{c}"
            rs = D.exp_linhas(bloco="E8", instancia=i, config=cfg)
            anota(f"E8 {i} {c}: tempo, avanço, reverso", (D.exp(bloco="E8", instancia=i, config=cfg),
                                                          rs[0]["avanco"], rs[0]["reverso"]), "exp E8")
    # E3c, E3g, E9: contenção
    for i in ("stackoverflow 24 h", "wiki-talk 72 h"):
        for c in (1, 4, 16, 64, 256):
            anota(f"E3c {i} lote {c}", D.exp(bloco="E3c", instancia=i, config=f"par_b1_16t_chunk{c}"), "exp E3c")
        for c in (1, 16):
            anota(f"E3g {i} GPU lote {c}", D.exp("tempo_gpu_justo_s", bloco="E3g", instancia=i,
                                                 config=f"gpu_b1_lote{c}"), "exp E3g")
        for c in ("par_b1_16t_oficial", "par_alinhado_b1_16t"):
            anota(f"E9 {i} {c}", D.exp(bloco="E9", instancia=i, config=c), "exp E9")
    # leitura e ponta a ponta (leitura da bateria 13)
    for i in ("stackoverflow 24 h", "wiki-talk 72 h", "aml-hi-medium 720 h"):
        le, t1, c16, g = D.leitura16(i), D.t1_melhor(i)[0], D.cpu16(i), D.gpu_justo(i)
        anota(f"ponta a ponta {i}: leitura, 16t {v(t1 / c16, 2)}→, T1/GPU {v(t1 / g, 1)}→",
              (round(le, 2), round((le + t1) / (le + c16), 2), round((le + t1) / (le + g), 2),
               round((le + c16) / (le + g), 2)), "13 (leitura), bloco A, 12")
    # escada do bitcoinotc
    i = "bitcoinotc 1000 h"
    t1 = D.t1_melhor(i)[0]
    c16, t16 = D.escala(i, "coarse")[1][16], D.escala(i)[1][16]
    g = D.gpu_justo(i)
    anota("escada bitcoinotc (T1, grosso16, tarefas16, GPU)", (round(t1, 1), round(c16, 1), round(t16, 2),
                                                             round(g, 2)), "bloco A/E, 12")
    # porte da IBM para a GPU
    for i in ("collegemsg 48 h", "email-eu 72 h", "wiki-talk 72 h", "aml-hi-medium 720 h", "stackoverflow 24 h",
              "higgs 72 h", "bitcoinotc 1000 h"):
        t, terminou = D.ibm_gpu(i)
        g = D.gpu_justo(i)
        if t:
            anota(f"IBM na GPU {i}", (round(t, 2), terminou, round(t / g, 1) if g else None), "16-bateria bloco G/F")
    # T1: paralelo 1t ÷ T1 e diferença bloco E × bateria 13
    for i in ESCALA:
        t1, ts = D.escala(i)
        anota(f"16t bloco E × bateria 13 {i}", (round(ts[16], 3), D.cpu16(i)), "16 E e 13")


def main():
    fig1()
    fig2()
    fig3()
    tab1()
    fonte2 = tab2()
    tab3()
    perfil_sequencial()
    vagas_e4a()
    estrategias_texto()
    numeros_texto()
    with open(ART / "numeros.md", "w") as f:
        f.write("# Números do artigo (gerado por scripts/gera_figuras_tabelas.py)\n\n"
                f"Tab. 2: {fonte2}.\n\n| Chave | Valor | Fonte |\n|---|---|---|\n")
        for k, val, fonte in NUM:
            f.write(f"| {k} | {val} | {fonte} |\n")
    print(f"{len(NUM)} números; Tab. 2 de {fonte2}")


if __name__ == "__main__":
    main()
