"""Eficiência de trabalho : de onde vem o S_alg = T(2SCENT) / T(nosso 1 thread).

Uso: python3 scripts/eficiencia_trabalho.py [saida.md]

Sem rodar nada: cruza os contadores já gravados.
- IBM: "Vertex visits" (chamadas de cycles2scentBundled) dos brutos da bateria final (-algo 9 com 1 thread; senão
  -algo 5) e os passos do porte fiel para a GPU (pares examinados + passos do unblock, só das buscas que terminaram;
  bateria 16, senão a exploratória 15).
- Nosso: arestas examinadas no avanço (DFS) e no reverso (BFS da R∞) do kdfs com 1 thread na mesma variante da tabela.
Unidades: um passo da IBM examina um par (vizinho com todas as suas arestas paralelas); uma aresta do nosso avanço é
uma aresta temporal. As duas medem trabalho de busca, não são idênticas, e a tabela diz isso.
"""
import csv
import glob
import json
import re
import statistics
import sys
from collections import defaultdict
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
RES = RAIZ / "medicoes/resultados"
VAR = {"bitcoinotc 1000 h": "b0", "bitcoinalpha 3000 h": "b0"}
ORDEM = ["collegemsg 48 h", "email-eu 72 h", "wiki-talk 72 h", "aml-hi-medium 720 h", "higgs 72 h",
         "email-eu 144 h", "bitcoinotc 1000 h", "bitcoinalpha 3000 h", "stackoverflow 24 h", "askubuntu 336 h",
         "mathoverflow 288 h", "nlwiki 1000 s", "superuser 168 h", "wiki-talk 144 h", "stackoverflow 66 h"]


def med(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def nosso():
    d = defaultdict(list)
    for r in csv.DictReader(open(RES / "11-bateria-final/execucoes.csv")):
        if (r["programa"] == "kdfs" and r["threads"] == "1" and r["status"] == "ok" and r["k"] in ("0", "")
                and r["balde_s"] in ("3600", "") and r["aquecimento"] in ("0", "")):
            d[(r["instancia"], r["variante"])].append(r)
    return d


def ibm_tempos():
    t = defaultdict(list)
    for r in csv.DictReader(open(RES / "11-bateria-final/execucoes.csv")):
        if r["programa"] == "ibm" and r["config"] == "ibm9_1t" and r["status"] == "ok":
            t[r["instancia"]].append(num(r["tempo_contagem_s"]))
    for r in csv.DictReader(open(RES / "10-contagem-completa/resultados.csv")):
        if r["config"] == "ibm9":
            t[f"{r['instancia']} {r['janela_h']} h"].append(num(r["tempo_s"]))
    return {k: med(v) for k, v in t.items()}


def ibm_visitas(inst):
    base = RES / "11-bateria-final/brutos"
    chave = re.sub(r"[^A-Za-z0-9_.-]+", "_", inst)
    for padrao in (f"*_{chave}_*ibm9_1t_r1*", f"*_{chave}_*ibm5c_1t_r1*", f"*_{chave}_*ibm5c_16t_r1*"):
        for arq in sorted(glob.glob(str(base / padrao))):
            m = re.findall(r"Vertex visits: (\d+)", open(arq, errors="replace").read())
            if m:
                return int(m[-1]), "-algo 9" if "ibm9" in arq else "-algo 5"
    return None, ""


def ibm_passos(inst):
    csv16 = RES / "16-bateria-0010/execucoes.csv"
    if csv16.exists():
        for r in csv.DictReader(open(csv16)):
            if r["instancia"] == inst and r["config"] == "ibm_gpu_l1" and r["status"] == "ok" and r["extra"]:
                e = json.loads(r["extra"])
                if e.get("ibm_passos_uteis"):
                    return int(e["ibm_passos_uteis"]), "bateria 16"
    chave = inst.replace(" ", "_")
    for arq in sorted(glob.glob(str(RES / f"15-ibm-gpu/brutos/{chave}_l1_r*.txt"))):
        t = open(arq).read()
        if "Vertex visits" in t and "LIMITE" not in t:
            m = re.findall(r"\| passos (\d+)", t)
            ref = re.findall(r"refeitas (\d+)", t)
            if m:
                return int(m[-1]), "exploratória 15" + (" (com refeitas)" if ref and ref[-1] != "0" else "")
    return None, ""


def f(x, casas=1):
    if x is None:
        return "—"
    if x >= 1e9:
        return f"{x / 1e9:.{casas}f} G".replace(".", ",")
    if x >= 1e6:
        return f"{x / 1e6:.{casas}f} M".replace(".", ",")
    if x >= 1e3 and float(x).is_integer():
        return f"{x / 1e3:.{casas}f} mil".replace(".", ",")
    return f"{x:.{casas}f}".replace(".", ",")


def main():
    saida = Path(sys.argv[1]) if len(sys.argv) > 1 else RES / "16-bateria-0010/eficiencia_trabalho.md"
    nos, t9 = nosso(), ibm_tempos()
    linhas = ["| Instância | Ciclos | 2SCENT (s) | Nosso 1t (s) | S_alg | IBM: visitas | IBM: passos (porte) | "
              "Nosso: avanço | Nosso: reverso | Passos IBM ÷ (avanço + reverso) |",
              "|---|---|---|---|---|---|---|---|---|---|"]
    for inst in ORDEM:
        v = VAR.get(inst, "b1")
        rs = nos.get((inst, v), [])
        if not rs:
            continue
        tn = med(num(r["tempo_contagem_s"]) for r in rs)
        av, rv, tot = num(rs[0]["avanco"]), num(rs[0]["reverso"]), rs[0]["total"]
        ti = t9.get(inst)
        vis, fv = ibm_visitas(inst)
        pas, fp = ibm_passos(inst)
        razao = pas / (av + rv) if pas and av and rv is not None else None
        linhas.append(f"| {inst} ({v}) | {f(num(tot))} | {f(ti) if ti else '—'} | {f(tn)} | "
                      f"{(f(ti / tn) + '×') if ti and tn else '—'} | {f(vis)}{' (' + fv + ')' if fv else ''} | "
                      f"{f(pas)}{' (' + fp + ')' if fp else ''} | {f(av)} | {f(rv)} | "
                      f"{(f(razao) + '×') if razao else '—'} |")
    texto = "\n".join(linhas) + "\n"
    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text(texto)
    print(texto)


if __name__ == "__main__":
    main()
