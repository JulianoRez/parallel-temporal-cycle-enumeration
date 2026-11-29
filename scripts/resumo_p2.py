"""Resumo da segunda bateria de análise: ablações da GPU, bundles, poda e tamanho do balde.

Uso: python3 scripts/resumo_p2.py [pasta]   (padrão medicoes/resultados/17-bateria-p2)

Lê o execucoes.csv da pasta e escreve resumo.md e figuras/balde.{png,svg} (a figura só sai com matplotlib).
Tempos são medianas das repetições sem aquecimento. Da GPU usa só o tempo de contagem: na bateria 17 o programa
da GPU rodou preso a um núcleo (taskset -c 0) e a preparação no host, que entra na cópia, ficou mais lenta que no
portão (12); a contagem não muda (medido em 29/11: stackoverflow 24 h 1,45 s nos dois casos).
"""
import csv
import statistics
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from resumo_0010 import RES, d, tempo, x  # noqa: E402

GPU_ABL = ["wiki-talk 72 h", "stackoverflow 24 h", "aml-hi-medium 720 h", "bitcoinotc 1000 h", "nlwiki 1000 s",
           "email-eu 144 h", "higgs 72 h"]
BUNDLES = ["email-eu 72 h", "higgs 72 h", "wiki-talk 72 h", "stackoverflow 24 h", "aml-hi-medium 720 h",
           "bitcoinotc 1000 h", "bitcoinalpha 3000 h"]
PODA = ["wiki-talk 1 h", "wiki-talk 12 h", "bitcoinotc 500 h"]
BALDE = ["aml-hi-medium 720 h", "wiki-talk 72 h", "stackoverflow 24 h", "bitcoinotc 1000 h"]
NOME_B = {60: "1 min", 600: "10 min", 3600: "1 h", 14400: "4 h", 86400: "1 dia"}


def le(pasta):
    ok, esg, uma = defaultdict(list), {}, {}
    for r in csv.DictReader(open(pasta / "execucoes.csv")):
        if r["aquecimento"] == "1":
            continue
        chave = (r["bloco"], r["instancia"], int(r["balde_s"]), r["config"])
        if r["status"] == "ok":
            ok[chave].append(r)
            uma[chave] = r
        else:
            esg[chave] = r["limite_s"]
    return ok, esg, uma


def mediana(rs, campo):
    v = [float(r[campo]) for r in rs if r[campo] != ""]
    return statistics.median(v) if v else None


def g(n):
    """Contador grande em notação curta."""
    if n in (None, ""):
        return "—"
    n = float(n)
    for lim, suf in ((1e12, " T"), (1e9, " G"), (1e6, " M"), (1e3, " mil")):
        if n >= lim:
            return f"{n / lim:.1f}{suf}".replace(".", ",")
    return f"{n:.0f}"


def t3(v):
    """Tempo com milissegundos abaixo de 1 s (a poda mexe em dezenas de ms)."""
    return f"{v:.3f} s".replace(".", ",") if v is not None and v < 1 else tempo(v)


def xg(v):
    return x(v, 1 if v >= 10 else 2)


def nome_b(b, delta_s):
    return NOME_B.get(b, "") + (" = δ" if b == delta_s else "") if b in NOME_B else (f"δ ({b // 3600} h)")


def ablacoes(ok, uma):
    cfg = ["f1auto", "f1bloco", "f1warp", "orcinf", "orcinf_prazo1s"]
    s = ["## 1. Ablações da GPU (bloco P)", "",
         "Tempo de contagem da GPU (mediana; entre parênteses, a razão contra o padrão `auto`). `auto` é o padrão: "
         "fase 1 por bloco ou por warp conforme a instância, orçamento de 2¹⁵ passos por grupo e prazo de 100 ms "
         "por lançamento. \"Sem orçamento\" tira o limite de passos (`CICLOS_ORC` = 10⁹) e fica só o prazo; "
         "\"prazo 1 s\" também alonga o prazo (`CICLOS_PRAZO_MS=1000`).", "",
         "| Instância | auto | só bloco | só warp | sem orçamento | sem orçamento, prazo 1 s | ondas (auto → prazo 1 s) |",
         "|---|---:|---:|---:|---:|---:|---:|"]
    piores = defaultdict(list)
    for inst in GPU_ABL:
        v = "b0" if "bitcoin" in inst else "b1"
        ts = {c: mediana(ok[("P", inst, 3600, f"gpu_{v}_{c}")], "tempo_contagem_s") for c in cfg}
        base = ts["f1auto"]
        cel = [tempo(base)]
        for c in cfg[1:]:
            cel.append(f"{tempo(ts[c])} ({x(ts[c] / base)})")
            piores[c].append((ts[c] / base, inst))
        o1 = uma[("P", inst, 3600, f"gpu_{v}_f1auto")]["extra"]
        o2 = uma[("P", inst, 3600, f"gpu_{v}_orcinf_prazo1s")]["extra"]
        ondas = lambda e: __import__("json").loads(e).get("ondas", "—") if e else "—"  # noqa: E731
        s.append(f"| {inst} ({v}) | " + " | ".join(cel) + f" | {ondas(o1)} → {ondas(o2)} |")
    s += [""]
    for c, rot in (("f1bloco", "Só bloco"), ("f1warp", "Só warp"), ("orcinf", "Sem orçamento"),
                   ("orcinf_prazo1s", "Prazo 1 s")):
        pior = max(piores[c])
        melhor = min(piores[c])
        s.append(f"- {rot}: de {x(melhor[0])} ({melhor[1]}) a {x(pior[0])} ({pior[1]}).")
    s += ["- O `auto` amostra os 4 primeiros lançamentos alternando bloco e warp e fica com o de maior vazão. "
          "Nas instâncias curtas a amostragem pesa: no wiki-talk 72 h e no stackoverflow 24 h ele escolhe warp "
          "e ainda fica 0,07 s atrás do warp forçado.",
          "- Nas instâncias abaixo de 1 s (wiki-talk 72 h) a amplitude entre repetições chega a 15%: a GPU também "
          "desenha o desktop.", ""]
    return s


def bundles(ok, esg):
    s = ["## 2. Bundles: `-bundles 0` × `-bundles 1` (bloco Q)", "",
         "CPU: paralelo.cpp com 16 threads. GPU: tempo de contagem. Ganho = tempo b0 ÷ tempo b1 (acima de 1, o "
         "bundle ajuda).", "",
         "| Instância | avanço b0 | avanço b1 | DP (b1) | CPU b0 | CPU b1 | ganho CPU | GPU b0 | GPU b1 | ganho GPU |",
         "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for inst in BUNDLES:
        c = {k: ok[("Q", inst, 3600, k)] for k in ("par_b0_16t", "par_b1_16t", "gpu_b0_1t", "gpu_b1_1t")}
        t = {k: mediana(v, "tempo_contagem_s") for k, v in c.items()}
        for k in t:
            if t[k] is None and ("Q", inst, 3600, k) in esg:
                t[k] = ("esg", float(esg[("Q", inst, 3600, k)]))

        def fmt(v):
            return f"> {tempo(v[1])}" if isinstance(v, tuple) else tempo(v)

        def ganho(a, b):
            if isinstance(a, tuple):
                return f"> {x(a[1] / b, 0)}"
            return xg(a / b) if a and b else "—"
        av0 = c["gpu_b0_1t"][0]["avanco"] if c["gpu_b0_1t"] else ""
        av1 = c["gpu_b1_1t"][0]["avanco"] if c["gpu_b1_1t"] else ""
        dp = c["gpu_b1_1t"][0]["dp"] if c["gpu_b1_1t"] else ""
        s.append(f"| {inst} | {g(av0)} | {g(av1)} | {g(dp)} | {fmt(t['par_b0_16t'])} | {fmt(t['par_b1_16t'])} | "
                 f"{ganho(t['par_b0_16t'], t['par_b1_16t'])} | {fmt(t['gpu_b0_1t'])} | {fmt(t['gpu_b1_1t'])} | "
                 f"{ganho(t['gpu_b0_1t'], t['gpu_b1_1t'])} |")
    s += ["", "- Nos dois bitcoins a DP nunca dispara (DP = 0, avanço igual): não há arestas paralelas entre o mesmo "
          "par de vértices, e o bundle só custa o agrupamento.", ""]
    return s


def poda(ok):
    s = ["## 3. Poda R∞ ligada × desligada (bloco Q)", "",
         "CPU: kdfs com 16 threads. GPU: tempo de contagem. Trabalho = arestas examinadas no avanço (DFS) e no "
         "reverso (BFS da R∞).", "",
         "| Instância | avanço sem poda | avanço com poda | reverso | CPU sem poda | CPU com poda | GPU sem poda | "
         "GPU com poda |", "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for inst in PODA:
        v = "b0" if "bitcoin" in inst else "b1"
        k = {c: ok[("Q", inst, 3600, c)] for c in (f"kdfs_{v}_16t_poda0", f"kdfs_{v}_16t_poda1", f"gpu_{v}_poda0",
                                                    f"gpu_{v}_poda1")}
        t = {c: mediana(r, "tempo_contagem_s") for c, r in k.items()}
        a0 = k[f"kdfs_{v}_16t_poda0"][0]
        a1 = k[f"kdfs_{v}_16t_poda1"][0]
        s.append(f"| {inst} ({v}) | {g(a0['avanco'])} | {g(a1['avanco'])} | {g(a1['reverso'])} | "
                 f"{t3(t[f'kdfs_{v}_16t_poda0'])} | {t3(t[f'kdfs_{v}_16t_poda1'])} | "
                 f"{t3(t[f'gpu_{v}_poda0'])} | {t3(t[f'gpu_{v}_poda1'])} |")
    s += [""]
    return s


def balde(ok):
    s = ["## 4. Tamanho do balde da R∞ (bloco B)", "",
         "O grupo é (s, balde de B segundos): a R∞ é calculada uma vez por grupo. Balde menor deixa a poda mais "
         "justa (menos avanço) e repete mais BFS reversas (mais reverso). CPU: kdfs com 16 threads. GPU: tempo "
         "de contagem. Em negrito, o melhor B de cada coluna.", ""]
    curvas = {}
    for inst in BALDE:
        v = "b0" if "bitcoin" in inst else "b1"
        bs = sorted({k[2] for k in ok if k[0] == "B" and k[1] == inst})
        delta_s = max(bs)
        linhas = []
        for b in bs:
            kc, kg = ok[("B", inst, b, f"kdfs_{v}_16t_B{b}")], ok[("B", inst, b, f"gpu_{v}_B{b}")]
            linhas.append((b, kc[0]["avanco"], kc[0]["reverso"], mediana(kc, "tempo_contagem_s"),
                           mediana(kg, "tempo_contagem_s")))
        curvas[inst] = (delta_s, linhas)
        mc = min(l[3] for l in linhas)
        mg = min(l[4] for l in linhas)
        t1h = next(l for l in linhas if l[0] == 3600)
        s += [f"### {inst} ({v})", "", "| B | avanço | reverso | CPU 16t | GPU (contagem) |", "|---|---:|---:|---:|---:|"]
        for b, av, rv, tc, tg in linhas:
            fc = f"**{tempo(tc)}**" if tc == mc else tempo(tc)
            fg = f"**{tempo(tg)}**" if tg == mg else tempo(tg)
            s.append(f"| {nome_b(b, delta_s)} | {g(av)} | {g(rv)} | {fc} | {fg} |")
        bc = next(l for l in linhas if l[3] == mc)
        bg = next(l for l in linhas if l[4] == mg)
        if t1h[3] / mc < 1.02 and t1h[4] / mg < 1.02:
            s += ["", "B = 1 h já está a menos de 2% do melhor nas duas colunas.", ""]
        else:
            s += ["", f"Contra B = 1 h: CPU {x(t1h[3] / mc)} mais rápida com B = {nome_b(bc[0], delta_s)}; GPU "
                  f"{x(t1h[4] / mg)} mais rápida com B = {nome_b(bg[0], delta_s)}.", ""]
    return s, curvas


def remedicao(pasta):
    """Cópia e contagem da GPU presa a um núcleo (16 e 17) × com as 16 CPUs (18), mesmas configurações, B = 1 h."""
    b18 = pasta.parent / "18-gpu-16cpus" / "execucoes.csv"
    if not b18.exists():
        return []
    antes, depois = defaultdict(list), defaultdict(list)
    for arq, dest in ((pasta.parent / "16-bateria-0010" / "execucoes.csv", antes), (pasta / "execucoes.csv", antes),
                      (b18, depois)):
        for r in csv.DictReader(open(arq)):
            if r["programa"] == "gpu" and r["status"] == "ok" and r["aquecimento"] == "0" and r["balde_s"] == "3600":
                dest[(r["bloco"], r["instancia"], r["config"])].append(r)
    por_inst = defaultdict(lambda: ([], []))
    for k in depois:
        if k in antes:
            por_inst[k[1]][0].extend(antes[k])
            por_inst[k[1]][1].extend(depois[k])
    s = ["## 5. GPU com as 16 CPUs (remedição, 18-gpu-16cpus)", "",
         "Mesmas configurações dos blocos C, Q e B (só a GPU, B = 1 h), nas instâncias em que a cópia pesa. "
         "Medianas de todas as execuções da instância.", "",
         "| Instância | execuções (antes / depois) | cópia, 1 núcleo | cópia, 16 CPUs | contagem, 1 núcleo | "
         "contagem, 16 CPUs |", "|---|---:|---:|---:|---:|---:|"]
    for inst in sorted(por_inst, key=lambda i: (i.split()[0], float(i.split()[1]))):
        a, dd = por_inst[inst]
        s.append(f"| {inst} | {len(a)} / {len(dd)} | {t3(mediana(a, 'tempo_copia_gpu_s'))} | "
                 f"{t3(mediana(dd, 'tempo_copia_gpu_s'))} | {t3(mediana(a, 'tempo_contagem_s'))} | "
                 f"{t3(mediana(dd, 'tempo_contagem_s'))} |")
    s += [""]
    return s


def figura(pasta, curvas):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.ticker import NullFormatter
    except ImportError:
        print("matplotlib ausente: figura não gerada", file=sys.stderr)
        return []
    cores = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100"]
    tinta, tinta2, grade, fundo = "#0b0b0b", "#52514e", "#e4e3df", "#fcfcfb"
    plt.rcParams.update({"font.size": 11, "axes.edgecolor": tinta2, "axes.labelcolor": tinta, "xtick.color": tinta2,
                         "ytick.color": tinta2, "axes.spines.top": False, "axes.spines.right": False,
                         "figure.facecolor": fundo, "axes.facecolor": fundo, "savefig.facecolor": fundo})
    fig, eixos = plt.subplots(1, 2, figsize=(11, 4.6), sharey=True)
    for ax, col, titulo in zip(eixos, (3, 4), ("CPU, kdfs 16 threads", "GPU, tempo de contagem")):
        ax.axhline(1, color=tinta2, lw=1, ls="--")
        for cor, inst in zip(cores, BALDE):
            delta_s, linhas = curvas[inst]
            base = next(l[col] for l in linhas if l[0] == 3600)
            xs = [l[0] / 3600 for l in linhas]
            ys = [l[col] / base for l in linhas]
            ax.plot(xs, ys, lw=2, color=cor, marker="o", ms=5, label=inst)
            ax.scatter([xs[-1]], [ys[-1]], s=90, facecolors="none", edgecolors=cor, lw=1.6, zorder=3)
            if delta_s > 720 * 3600:  # fora dos rótulos do eixo
                ax.annotate(f"δ = {delta_s // 3600} h", (xs[-1], ys[-1]), xytext=(-8, 0), textcoords="offset points",
                            ha="right", va="center", fontsize=9, color=tinta2)
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_xticks([1 / 60, 1 / 6, 1, 4, 24, 72, 720])
        ax.set_xticklabels(["1 min", "10 min", "1 h", "4 h", "1 dia", "72 h", "720 h"], rotation=35)
        ax.xaxis.set_minor_formatter(NullFormatter())
        ax.set_yticks([0.1, 0.2, 0.5, 1, 2, 5])
        ax.set_yticklabels(["0,1×", "0,2×", "0,5×", "1×", "2×", "5×"])
        ax.yaxis.set_minor_formatter(NullFormatter())
        ax.set_xlabel("tamanho do balde B (escala log)")
        ax.set_title(titulo, color=tinta)
        ax.grid(axis="y", color=grade, lw=0.8)
    eixos[0].set_ylabel("tempo ÷ tempo com B = 1 h (log)")
    alcas, rots = eixos[0].get_legend_handles_labels()
    fig.legend(alcas, rots, frameon=False, loc="lower center", ncol=4, fontsize=9)
    fig.suptitle("Tamanho do balde da R∞ (círculo aberto: B = δ; abaixo de 1×, mais rápido que o padrão)",
                 color=tinta)
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    pasta.mkdir(parents=True, exist_ok=True)
    feitas = []
    for ext in ("png", "svg"):
        arq = pasta / f"balde.{ext}"
        fig.savefig(arq, dpi=200)
        feitas.append(arq)
    plt.close(fig)
    return feitas


def main():
    pasta = Path(sys.argv[1]) if len(sys.argv) > 1 else RES / "17-bateria-p2"
    ok, esg, uma = le(pasta)
    linhas = list(csv.DictReader(open(pasta / "execucoes.csv")))
    n_ok = sum(r["status"] == "ok" for r in linhas)
    n_conf = sum(r["confere"] == "sim" for r in linhas)
    falhas = [f"{r['instancia']} {r['config']} ({r['status']}, limite {r['limite_s']} s)" for r in linhas
              if r["status"] != "ok"]
    s = ["# Segunda bateria de análise", "",
         f"Gerado por `scripts/resumo_p2.py` a partir de `{pasta.relative_to(RES.parent.parent)}/execucoes.csv`. "
         f"{len(linhas)} execuções; {n_ok} terminaram e as {n_conf} conferem com o total e o histograma de "
         "referência. Não terminaram: " + ("; ".join(falhas) if falhas else "nenhuma") + ".", "",
         "**Fixação da GPU.** Nesta bateria (e nas execuções da GPU da bateria 16) o programa da GPU rodou com "
         "`taskset -c 0`. A preparação no host (compactação e montagem dos grupos, com OpenMP) rodou com uma "
         "thread e entrou no tempo de cópia: 1,09 s em vez de 0,59 s no stackoverflow 24 h e 0,27 s em vez de "
         "0,23 s no wiki-talk 72 h (medido em 29/11, as duas formas lado a lado). A contagem não muda. Por isso "
         "as tabelas da GPU abaixo usam só o tempo de contagem. A coluna da GPU na tabela do README vem do "
         "portão (12), que rodou sem taskset, e não é afetada. `bateria_0010.py` agora dá à GPU as 16 CPUs, e a "
         "seção 5 compara com a remedição (18-gpu-16cpus).", "",
         "**perf stat (bloco S).** Não rodou: `kernel.perf_event_paranoid` = 4.", ""]
    s += ablacoes(ok, uma)
    s += bundles(ok, esg)
    s += poda(ok)
    tb, curvas = balde(ok)
    s += tb
    feitas = figura(pasta / "figuras", curvas)
    if feitas:
        s += ["![Tamanho do balde](figuras/balde.svg)", ""]
    s += remedicao(pasta)
    (pasta / "resumo.md").write_text("\n".join(s))
    print("\n".join(s))
    for f in feitas:
        print("figura:", f, file=sys.stderr)


if __name__ == "__main__":
    main()
