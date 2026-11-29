"""Tabela-resumo: algoritmo da IBM na GPU (porte do -algo 4) × IBM na CPU de 16 threads × nossa GPU.

Uso: python3 scripts/resumo_ibm_gpu.py [medicoes/resultados/15-ibm-gpu/execucoes.csv] [README do GitHub]

Os tempos da IBM paralela (16 threads) e da nossa GPU vêm da tabela do README do GitHub; os da IBM na GPU, da
mediana das execuções que conferem (ou "> limite" / falha). Imprime em Markdown.
"""
import csv
import re
import statistics
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
CSV = Path(sys.argv[1]) if len(sys.argv) > 1 else RAIZ / "medicoes/resultados/15-ibm-gpu/execucoes.csv"
README = Path(sys.argv[2]) if len(sys.argv) > 2 else Path.home() / "ciclos-temporais-main/README.md"


def seg(txt):
    """'1 h 13 min', '4 min 38 s', '9,6 s' → segundos (None para '—' ou '> ...')."""
    txt = txt.strip()
    if not txt or txt.startswith(">") or txt == "—":
        return None
    t = 0.0
    for n, u in re.findall(r"([0-9]+(?:,[0-9]+)?)\s*(h|min|s)\b", txt):
        t += float(n.replace(",", ".")) * {"h": 3600, "min": 60, "s": 1}[u]
    return t


def fmt(s):
    if s is None:
        return "—"
    if s < 10:
        return f"{s:.2f} s".replace(".", ",")
    if s < 60:
        return f"{s:.1f} s".replace(".", ",")
    if s < 3600:
        return f"{int(s // 60)} min {int(s % 60)} s"
    return f"{int(s // 3600)} h {int(s % 3600 // 60)} min"


def tabela_readme():
    ref = {}
    for linha in README.read_text().splitlines():
        c = [x.strip() for x in linha.strip().strip("|").split("|")]
        if len(c) >= 6 and "δ" in c[0]:
            m = re.match(r"(.+?), δ = ([0-9]+) (h|s)", c[0])
            if m:
                ref[f"{m.group(1)} {m.group(2)} {m.group(3)}"] = {"ibm16": c[2], "gpu": c[5]}
    return ref


def main():
    ref = tabela_readme()
    por = {}
    for r in csv.DictReader(open(CSV)):
        por.setdefault(r["instancia"], []).append(r)
    print("| Instância | IBM paralelo (CPU, 16 threads) | IBM na GPU (porte do -algo 4) | Nossa GPU | IBM na GPU ÷ IBM CPU 16t |"
          " IBM na GPU ÷ nossa GPU | Busca mais longa | Tempo com < 10% das vagas ocupadas | Maior estado de uma busca |")
    print("|---|---|---|---|---|---|---|---|---|")
    for inst, rs in por.items():
        ok = [r for r in rs if r["status"] == "ok" and r["aquecimento"] == "0" and r["tempo_justo_s"]]
        ultimo = rs[-1]
        if ok:
            t = statistics.median(float(r["tempo_justo_s"]) for r in ok)
            tt = fmt(t)
        else:
            t = None
            st = ultimo["status"]
            tt = f"> {fmt(float(ultimo['relogio_s']))}" if st == "limite" else st
        chave = re.sub(r"^(.+) ([0-9]+) (h|s)$", r"\1 \2 \3", inst)
        rr = ref.get(chave, {})
        i16, g = seg(rr.get("ibm16", "")), seg(rr.get("gpu", ""))
        razao = lambda a, b: f"{a / b:.1f}×".replace(".", ",") if a and b else "—"
        base = ok or [ultimo]
        med = lambda campo: (fmt(statistics.median(float(r[campo]) for r in base if r[campo]))
                             if any(r[campo] for r in base) else "—")
        print(f"| {inst} | {rr.get('ibm16', '—')} | {tt} | {rr.get('gpu', '—')} | {razao(t, i16)} | {razao(t, g)} | "
              f"{med('busca_mais_longa_s')} | {med('s_abaixo_10pct')} | {base[-1]['max_vertices_busca'] or '—'} vértices |")


if __name__ == "__main__":
    main()
