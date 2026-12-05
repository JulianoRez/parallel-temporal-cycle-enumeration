"""Resumo da bateria de análise (P1): tabelas em markdown e figuras.

Uso: python3 scripts/resumo_0010.py [pasta_saida]

Sem rodar nada: lê medicoes/resultados/16-bateria-0010/execucoes.csv e completa a curva de δ com as medições
anteriores (10, 11, 12, 13 e 14). As figuras só saem se o matplotlib estiver instalado no Python usado, por exemplo
~/tp2-alg2/.venv/bin/python scripts/resumo_0010.py.

Definições:
- T1 = melhor dos três programas com 1 thread no núcleo 0 (sequencial.cpp, paralelo.cpp com -n 1, kdfs -n 1; bloco A).
- S(p) = T1 / T(p) com o paralelo.cpp (-modo tasks) e p threads, núcleos físicos primeiro (CPUs 0..7, depois 8..15).
- E(p) = S(p) / p. Karp–Flatt e(p) = (1/S − 1/p) / (1 − 1/p). Ganho do SMT = T(8) / T(16).
- Tempo da GPU = cópia + contagem (tempo justo).
"""
import csv
import json
import re
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
RES = RAIZ / "medicoes/resultados"
B16 = RES / "16-bateria-0010"
B18 = RES / "18-gpu-16cpus"
ESCALA = ["wiki-talk 72 h", "stackoverflow 24 h", "bitcoinotc 1000 h", "higgs 72 h", "aml-hi-medium 720 h"]
BASE = ["collegemsg 48 h", "email-eu 72 h", "wiki-talk 72 h", "aml-hi-medium 720 h", "stackoverflow 24 h",
        "higgs 72 h", "bitcoinotc 1000 h", "nlwiki 1000 s"]
IBM_GPU = ["collegemsg 48 h", "email-eu 72 h", "wiki-talk 72 h", "aml-hi-medium 720 h", "stackoverflow 24 h",
           "higgs 72 h", "bitcoinotc 1000 h"]
PERFIL = ["wiki-talk 72 h", "aml-hi-medium 720 h", "nlwiki 1000 s", "email-eu 144 h", "stackoverflow 66 h",
          "stackoverflow 24 h", "bitcoinotc 1000 h"]


def var(inst):
    return "b0" if inst.startswith("bitcoin") else "b1"


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def med(xs):
    xs = [x for x in xs if x is not None]
    return st.median(xs) if xs else None


def tempo(s):
    """Formata segundos como na tabela do README."""
    if s is None:
        return "—"
    if s < 10:
        return f"{s:.2f} s".replace(".", ",")
    if s < 60:
        return f"{s:.1f} s".replace(".", ",")
    if s < 3600 - 0.5:
        s = round(s)
        return f"{s // 60} min" + (f" {s % 60} s" if s % 60 else "")
    m = round(s / 60)
    return f"{m // 60} h" + (f" {m % 60} min" if m % 60 else "")


def ciclos(n):
    """1,02 × 10⁶ em vez de 1.02e+06."""
    if n is None:
        return "—"
    mant, exp = f"{n:.2e}".split("e")
    sup = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")
    return f"{mant.replace('.', ',')} × 10{str(int(exp)).translate(sup)}"


def x(v, casas=2):
    return "—" if v is None else f"{v:.{casas}f}×".replace(".", ",")


def d(v, casas=2):
    return "—" if v is None else f"{v:.{casas}f}".replace(".", ",")


# ---------------------------------------------------------------- leitura

def le16():
    """Execuções medidas (sem aquecimento) da bateria 16, por (bloco, instância, config). As execuções da GPU que a
    18 remediu com as 16 CPUs (a 16 prendeu a GPU a um núcleo, o que só atrasa a preparação no host) entram no lugar
    das da 16."""
    ok, esg = defaultdict(list), set()
    for r in csv.DictReader(open(B16 / "execucoes.csv")):
        if r["aquecimento"] == "1":
            continue
        chave = (r["bloco"], r["instancia"], r["config"])
        if r["status"] == "ok":
            ok[chave].append(r)
        elif r["status"] == "tempo_esgotado":
            esg.add(chave)
    if (B18 / "execucoes.csv").exists():
        novas = defaultdict(list)
        for r in csv.DictReader(open(B18 / "execucoes.csv")):
            if r["aquecimento"] == "0" and r["status"] == "ok" and r["balde_s"] == "3600":
                novas[(r["bloco"], r["instancia"], r["config"])].append(r)
        for chave, rs in novas.items():
            if chave in ok:
                ok[chave] = rs
    return ok, esg


def t_de(rs, justo=False):
    campo = "tempo_gpu_justo_s" if justo else "tempo_contagem_s"
    return med(num(r[campo]) for r in rs)


def antigos():
    """Tempos das medições anteriores, por (instância, rótulo)."""
    t = defaultdict(list)
    for r in csv.DictReader(open(RES / "11-bateria-final/execucoes.csv")):
        if r["status"] != "ok" or r["aquecimento"] not in ("0", ""):
            continue
        if r["total"] and r["k"] in ("0", ""):
            t[(r["instancia"], "ciclos")].append(num(r["total"]))
            t[(r["instancia"], "maior")].append(num(r["maior_ciclo"]))
        if r["programa"] == "kdfs" and r["config"] == f"{var(r['instancia'])}_1t":
            t[(r["instancia"], "kdfs1")].append(num(r["tempo_contagem_s"]))
        elif r["programa"] == "ibm_corrigida" and r["config"] == "ibm5c_16t":
            t[(r["instancia"], "ibm16")].append(num(r["tempo_contagem_s"]))
        elif r["programa"] == "ibm" and r["config"] == "ibm9_1t":
            t[(r["instancia"], "ibm9")].append(num(r["tempo_contagem_s"]))
    for r in csv.DictReader(open(RES / "10-contagem-completa/resultados.csv")):
        if r["config"] == "ibm9":
            t[(f"{r['instancia']} {r['janela_h']} h", "ibm9")].append(num(r["tempo_s"]))
    for r in csv.DictReader(open(RES / "13-cpu16-miguel/execucoes.csv")):
        if r["aquecimento"] == "0" and r["variante"] == var(r["instancia"]):
            t[(r["instancia"], "par16")].append(num(r["tempo_contagem_s"]))
    for r in csv.DictReader(open(RES / "12-gpu-dfs/portao.csv")):
        if r["status"] == "ok" and r["variante"] == var(r["instancia"]):
            t[(r["instancia"], "gpu")].append(num(r["tempo_gpu_justo_s"]))
    nomes = ["inicio", "instancia", "janela_h", "programa", "status", "codigo", "relogio_s", "contagem_s", "copia_s",
             "tempo_justo_s", "total", "hash_hist", "avanco", "dp", "maior_ciclo", "comando"]
    for r in csv.DictReader(open(RES / "14-instancia-pesada/execucoes.csv"), fieldnames=nomes):
        if r["status"] != "ok":
            continue
        inst = f"{r['instancia']} {r['janela_h']} h"
        rot = {"seq": "seq1", "cpu16": "par16", "gpu": "gpu"}[r["programa"]]
        t[(inst, rot)].append(num(r["tempo_justo_s"] if rot == "gpu" else r["contagem_s"]))
        t[(inst, "ciclos")].append(num(r["total"]))
        t[(inst, "maior")].append(num(r["maior_ciclo"]))
    return {k: med(v) for k, v in t.items()}


# ---------------------------------------------------------------- seções

def base_sequencial(ok):
    linhas = ["| Instância | sequencial.cpp | paralelo.cpp, 1 thread | kdfs, 1 thread | Melhor (T1) | "
              "paralelo.cpp 1t ÷ T1 | Mesmo trabalho? |", "|---|---|---|---|---|---|---|"]
    t1 = {}
    for inst in BASE:
        v = var(inst)
        rs = {p: ok.get(("A", inst, f"{p}_{v}_1t"), []) for p in ("seq", "par", "kdfs")}
        ts = {p: t_de(r) for p, r in rs.items()}
        melhor = min(t for t in ts.values() if t)
        t1[inst] = melhor
        avs = {r[0]["avanco"] for r in rs.values() if r}
        nome = min((p for p in ts if ts[p]), key=lambda p: ts[p])
        cel = {p: (f"**{tempo(ts[p])}**" if p == nome else tempo(ts[p])) for p in ts}
        linhas.append(f"| {inst} ({v}) | {cel['seq']} | {cel['par']} | {cel['kdfs']} | {tempo(melhor)} | "
                      f"{x(ts['par'] / melhor)} | {'sim' if len(avs) == 1 else 'NÃO'} |")
    nl = {c: t_de(ok.get(("A", "nlwiki 1000 s", c), [])) for c in ("par_b1_16t", "par_chunk1_b1_16t", "kdfs_b1_16t")}
    texto = "\n".join(linhas) + "\n\n"
    texto += ("nlwiki com 16 threads: paralelo.cpp (lote 16) " + tempo(nl["par_b1_16t"]) + ", lote 1 "
              + tempo(nl["par_chunk1_b1_16t"]) + ", kdfs " + tempo(nl["kdfs_b1_16t"]) + ".\n")
    return texto, t1


def escalabilidade(ok, t1):
    curvas = {}
    linhas = ["| Instância | T1 | S(1) | S(2) | S(4) | S(8) | S(12) | S(16) | E(8) | E(16) | Ganho do SMT "
              "T(8)/T(16) | Karp–Flatt e(8) | e(16) | Maior amplitude |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for inst in ESCALA:
        v = var(inst)
        tp, amp = {}, []
        for p in range(1, 17):
            rs = ok.get(("E", inst, f"par_{v}_{p}t"), [])
            ts = [num(r["tempo_contagem_s"]) for r in rs]
            tp[p] = med(ts)
            if len(ts) > 1:
                amp.append((max(ts) - min(ts)) / tp[p])
        base = t1[inst]
        S = {p: base / tp[p] for p in tp}
        kf = {p: (1 / S[p] - 1 / p) / (1 - 1 / p) for p in (8, 16)}
        curvas[inst] = S
        linhas.append(f"| {inst} ({v}) | {tempo(base)} | " + " | ".join(d(S[p]) for p in (1, 2, 4, 8, 12, 16))
                      + f" | {d(S[8] / 8)} | {d(S[16] / 16)} | {x(tp[8] / tp[16])} | {d(kf[8], 3)} | "
                      f"{d(kf[16], 3)} | {max(amp) * 100:.1f}% |".replace(".", ","))
    texto = "\n".join(linhas) + "\n\n"
    texto += "Escalonamento: paralelismo grosso (`-modo coarse`, dynamic) contra tarefas em ordem CSR (`-modo tasks`), S(p):\n\n"
    texto += "| Instância | Modo | S(2) | S(4) | S(6) | S(8) | S(12) | S(16) |\n|---|---|---|---|---|---|---|---|\n"
    for inst, cfg, nome in (("bitcoinotc 1000 h", "par_coarse_b0", "grosso"), ("bitcoinotc 1000 h", "par_b0", "tarefas"),
                            ("wiki-talk 72 h", "par_coarse_b1", "grosso"), ("wiki-talk 72 h", "par_b1", "tarefas"),
                            ("wiki-talk 72 h", "kdfs_b1", "kdfs (dinâmico por grupo)")):
        cel = []
        for p in (2, 4, 6, 8, 12, 16):
            t = t_de(ok.get(("E", inst, f"{cfg}_{p}t"), []))
            cel.append(d(t1[inst] / t) if t else "—")
        texto += f"| {inst} | {nome} | " + " | ".join(cel) + " |\n"
    return texto, curvas


def ibm_na_gpu(ok, esg, ant):
    linhas = ["| Instância | IBM na GPU, 1 busca por thread | IBM na GPU, 1 busca por warp | IBM -algo 4, 16 threads | "
              "IBM -algo 5, 16 threads | Nosso, 16 threads | Nossa GPU | Nossa GPU ÷ melhor IBM na GPU | Passadas | "
              "Maior busca (vértices) | Busca mais longa | Tempo com < 10% das vagas ocupadas |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for inst in IBM_GPU:
        bl = "G" if ("G", inst, "ibm_gpu_l1") in ok else "F"
        l1 = ok.get((bl, inst, "ibm_gpu_l1"), [])
        l32 = ok.get(("G", inst, "ibm_gpu_l32"), [])
        a4 = t_de(ok.get(("G", inst, "ibm4c_16t"), []))
        t_l1, t_l32 = t_de(l1), t_de(l32)
        if not l1 and (bl, inst, "ibm_gpu_l1") in esg:
            r_esg = [r for r in csv.DictReader(open(B16 / "execucoes.csv"))
                     if r["instancia"] == inst and r["config"] == "ibm_gpu_l1"][0]
            e = json.loads(r_esg["extra"]) if r_esg["extra"] else {}
            c_l1 = f"> {tempo(num(r_esg['limite_s']))} (teto)"
        else:
            e = json.loads(l1[0]["extra"]) if l1 and l1[0]["extra"] else {}
            c_l1 = tempo(t_l1)
        melhor_ibm = min(t for t in (t_l1, t_l32) if t) if (t_l1 or t_l32) else None
        g = ant.get((inst, "gpu"))
        razao = f"{melhor_ibm / g:.0f}× mais rápida" if melhor_ibm and g and melhor_ibm > g else (
            f"{g / melhor_ibm:.1f}× mais lenta".replace(".", ",") if melhor_ibm and g else "—")
        if not melhor_ibm and g:
            razao = f"> {num(r_esg['limite_s']) / g:.0f}× mais rápida"
        linhas.append(
            f"| {inst} | {c_l1} | {tempo(t_l32) if l32 else '·'} | {tempo(a4) if a4 else '·'} | "
            f"{tempo(ant.get((inst, 'ibm16')))} | {tempo(ant.get((inst, 'par16')))} | {tempo(g)} | {razao} | "
            f"{e.get('passadas', '—')} | {e.get('max_vertices_busca', '—')} | "
            f"{tempo(num(e.get('busca_mais_longa_s')))} | {tempo(num(e.get('s_abaixo_10pct')))} |")
    return "\n".join(linhas) + "\n\n· = não medido nessa instância (o bloco G cobre só as quatro rápidas).\n"


def curva_delta(ok, esg, ant, t1, curvas_e):
    """Tempo × δ no wiki-talk e no stackoverflow."""
    series = {}
    for base, deltas in (("wiki-talk", [1, 12, 24, 72, 144]), ("stackoverflow", [12, 24, 36, 48, 66, 72])):
        pts = []
        for dl in deltas:
            inst = f"{base} {dl} h"
            p = {"δ": dl}
            p["seq1"] = t_de(ok.get(("C", inst, "seq_b1_1t"), [])) or t1.get(inst) or ant.get((inst, "seq1")) \
                or ant.get((inst, "kdfs1"))
            p["par16"] = t_de(ok.get(("C", inst, "par_b1_16t"), [])) or t_de(ok.get(("E", inst, "par_b1_16t"), [])) \
                or ant.get((inst, "par16"))
            p["gpu"] = t_de(ok.get(("C", inst, "gpu_b1"), []), justo=True) or ant.get((inst, "gpu")) \
                or t_de(ok.get(("D", inst, "gpu_b1"), []), justo=True)
            p["ibm16"] = t_de(ok.get(("C", inst, "ibm5c_16t"), [])) or ant.get((inst, "ibm16"))
            p["ibm16_esg"] = ("C", inst, "ibm5c_16t") in esg
            p["ibm9"] = t_de(ok.get(("C", inst, "ibm9c_1t"), [])) or ant.get((inst, "ibm9"))
            p["ibm9_esg"] = ("C", inst, "ibm9c_1t") in esg
            tot = [r for k, v in ok.items() if k[1] == inst for r in v]
            p["ciclos"] = num(tot[0]["total"]) if tot else ant.get((inst, "ciclos"))
            p["maior"] = num(tot[0]["maior_ciclo"]) if tot else ant.get((inst, "maior"))
            pts.append(p)
        series[base] = pts
    texto = ""
    for base, pts in series.items():
        texto += f"\n**{base}**\n\n| δ | Ciclos | Maior ciclo | 2SCENT (1 thread) | IBM -algo 5, 16 threads | " \
                 "Nosso, 1 thread | Nosso, 16 threads | Nossa GPU | GPU ÷ 1 thread | IBM 16t ÷ nosso 16t |\n" \
                 "|---|---|---|---|---|---|---|---|---|---|\n"
        for p in pts:
            i9 = "> 30 min (teto)" if p["ibm9_esg"] and not p["ibm9"] else tempo(p["ibm9"])
            i16 = "> 30 min (teto)" if p["ibm16_esg"] and not p["ibm16"] else tempo(p["ibm16"])
            gs = p["seq1"] / p["gpu"] if p["seq1"] and p["gpu"] else None
            ib = p["ibm16"] / p["par16"] if p["ibm16"] and p["par16"] else None
            texto += (f"| {p['δ']} h | {ciclos(p['ciclos'])} | {p['maior']:.0f} | {i9} | {i16} | {tempo(p['seq1'])} | "
                      f"{tempo(p['par16'])} | {tempo(p['gpu'])} | {x(gs, 1)} | {x(ib, 0)} |\n")
    texto += ("\nNosso 1 thread: sequencial.cpp (bloco A ou C); em stackoverflow 66 h e wiki-talk 144 h é o kdfs com "
              "1 thread (bateria final), os mesmos contadores de trabalho. Nossa GPU: tempo justo (cópia + contagem); "
              "nos pontos do bloco C vem da remedição com as 16 CPUs (18-gpu-16cpus), nos outros do portão (12) ou "
              "do bloco D.\n")
    return texto, series


def perfil_gpu(ok):
    linhas = ["| Instância | Lanes ativas | Fase 1 | Fase 2 | Ociosidade na fase 1 | Grupos quentes | Ondas |",
              "|---|---|---|---|---|---|---|"]
    for inst in PERFIL:
        rs = ok.get(("D", inst, f"gpu_perfil_{var(inst)}"), [])
        if not rs:
            continue
        e = json.loads(rs[0]["extra"])
        linhas.append(f"| {inst} | {e.get('lanes_pct', '—')}% | {tempo(num(e.get('fase1_s')))} | "
                      f"{tempo(num(e.get('fase2_s')))} | {e.get('ocio_f1_pct', '—')}% | {e.get('quentes', '—')} | "
                      f"{e.get('ondas', '—')} |".replace(".", ","))
    return "\n".join(linhas) + "\n"


# ---------------------------------------------------------------- figuras

def figuras(pasta, curvas, series):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib ausente: figuras não geradas", file=sys.stderr)
        return []
    pasta.mkdir(parents=True, exist_ok=True)
    cores = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4"]
    tinta, tinta2, grade, fundo = "#0b0b0b", "#52514e", "#e4e3df", "#fcfcfb"
    plt.rcParams.update({"font.size": 11, "axes.edgecolor": tinta2, "axes.labelcolor": tinta, "xtick.color": tinta2,
                         "ytick.color": tinta2, "axes.spines.top": False, "axes.spines.right": False,
                         "figure.facecolor": fundo, "axes.facecolor": fundo, "savefig.facecolor": fundo})
    feitas = []

    # Escalabilidade forte: S(p) e E(p) lado a lado, mesmo eixo x.
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4.4))
    ps = list(range(1, 17))
    for ax in (a1, a2):
        ax.axvspan(8.5, 16.5, color=grade, alpha=0.5, lw=0)
        ax.set_xlim(0.5, 16.5)
        ax.set_xticks([1, 2, 4, 6, 8, 10, 12, 14, 16])
        ax.set_xlabel("threads (1–8: núcleos físicos; 9–16: SMT)")
        ax.grid(axis="y", color=grade, lw=0.8)
    a1.plot(ps, ps, ls="--", lw=1, color=tinta2)
    a1.text(11.4, 13, "ideal", color=tinta2, ha="right", va="center")
    for cor, inst in zip(cores, ESCALA):
        S = curvas[inst]
        a1.plot(ps, [S[p] for p in ps], lw=2, color=cor, marker="o", ms=4, label=inst)
        a2.plot(ps, [S[p] / p for p in ps], lw=2, color=cor, marker="o", ms=4, label=inst)
    # Rótulos do fim das curvas, afastados para não se sobreporem.
    ys, ult = [], None
    for inst in sorted(ESCALA, key=lambda i: curvas[i][16]):
        y = curvas[inst][16] if ult is None else max(curvas[inst][16], ult + 0.55)
        ys.append((inst, y))
        ult = y
    for inst, y in ys:
        a1.annotate(f"{curvas[inst][16]:.1f}×".replace(".", ","), (16, curvas[inst][16]), xytext=(16.35, y),
                    textcoords="data", va="center", color=tinta, fontsize=9, annotation_clip=False)
    a1.set_ylim(0, 16.5)
    a1.set_ylabel("speedup S(p) contra o melhor 1 thread")
    a2.set_ylim(0, 1.05)
    a2.set_ylabel("eficiência E(p) = S(p) / p")
    a2.legend(frameon=False, loc="lower left", fontsize=9)
    fig.suptitle("Escalabilidade forte do paralelo.cpp (-modo tasks), Ryzen 7 7800X3D", color=tinta)
    fig.tight_layout()
    for ext in ("png", "svg"):
        arq = pasta / f"escalabilidade.{ext}"
        fig.savefig(arq, dpi=200)
        feitas.append(arq)
    plt.close(fig)

    # Tempo × δ: um painel por grafo, eixo y em log, mesmas séries nos dois.
    fig, eixos = plt.subplots(1, 2, figsize=(11, 4.6))
    nomes = [("ibm9", "2SCENT (IBM, 1 thread)"), ("ibm16", "IBM -algo 5, 16 threads"), ("seq1", "nosso, 1 thread"),
             ("par16", "nosso, 16 threads"), ("gpu", "nossa GPU")]
    for ax, (base, pts) in zip(eixos, series.items()):
        for cor, (k, rot) in zip(cores, nomes):
            xs = [p["δ"] for p in pts if p[k]]
            ys = [p[k] for p in pts if p[k]]
            ax.plot(xs, ys, lw=2, color=cor, marker="o", ms=5, label=rot)
            teto = [p["δ"] for p in pts if p.get(f"{k}_esg") and not p[k]]
            if teto:
                ax.scatter(teto, [1800] * len(teto), marker="^", s=60, color=cor, zorder=3)
                ax.annotate("> 30 min", (teto[0], 1800), xytext=(6, 6), textcoords="offset points", fontsize=8,
                            color=tinta2)
        ax.set_yscale("log")
        ax.set_xlabel("δ (horas)")
        ax.set_title(base, color=tinta)
        ax.grid(axis="y", color=grade, lw=0.8, which="major")
        ax.set_xticks([p["δ"] for p in pts])
    eixos[0].set_ylabel("tempo de contagem (s, escala log)")
    alcas, rots = eixos[0].get_legend_handles_labels()
    fig.legend(alcas, rots, frameon=False, loc="lower center", ncol=5, fontsize=9)
    fig.suptitle("Tempo × janela δ (todos contam o mesmo total de ciclos; ▲ = passou do teto)", color=tinta)
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    for ext in ("png", "svg"):
        arq = pasta / f"tempo_delta.{ext}"
        fig.savefig(arq, dpi=200)
        feitas.append(arq)
    plt.close(fig)
    return feitas


def main():
    pasta = Path(sys.argv[1]) if len(sys.argv) > 1 else B16
    ok, esg = le16()
    ant = antigos()
    t_base, t1 = base_sequencial(ok)
    t_esc, curvas = escalabilidade(ok, t1)
    t_ibm = ibm_na_gpu(ok, esg, ant)
    t_delta, series = curva_delta(ok, esg, ant, t1, curvas)
    t_perf = perfil_gpu(ok)
    versoes = {r["versao"] for r in csv.DictReader(open(B16 / "execucoes.csv"))}
    texto = (f"# Bateria de análise (P1)\n\nGerado por `scripts/resumo_0010.py` a partir de "
             f"`execucoes.csv` (versão {', '.join(sorted(versoes))}). Todas as execuções com status ok conferem com a "
             "referência ou, sem referência, têm o mesmo total e o mesmo hash do histograma entre os programas.\n\n"
             "## 1. Base sequencial (bloco A, núcleo 0)\n\n" + t_base +
             "\n## 2. Escalabilidade forte (bloco E)\n\n" + t_esc +
             "\n## 3. O algoritmo da IBM na GPU (blocos G e F)\n\n" + t_ibm +
             "\n## 4. Tempo × δ (bloco C e medições anteriores)\n" + t_delta +
             "\n## 5. Perfil da nossa GPU (bloco D)\n\n" + t_perf)
    (pasta / "resumo.md").write_text(texto)
    print(texto)
    for arq in figuras(pasta / "figuras", curvas, series):
        print("figura:", arq.relative_to(RAIZ))


if __name__ == "__main__":
    main()
