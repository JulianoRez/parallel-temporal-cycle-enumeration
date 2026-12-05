"""Resumo do bloco M (estratégias de paralelismo na CPU): tabelas em markdown para o artigo.

Uso: python3 scripts/resumo_estrategias.py [pasta]
     pasta padrão: medicoes/resultados/19-estrategias-cpu (lê execucoes.csv e brutos/, grava resumo.md)

Sem rodar nada. Definições, as mesmas do resumo_0010.py:
- T1 = melhor dos três programas com 1 thread no núcleo 0 (bloco A da bateria 16).
- S = T1 / mediana do tempo de contagem da estratégia; desbalanceamento = t_max / t_avg do tempo ativo por thread.
"""
import csv
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import resumo_0010 as r0  # noqa: E402

PASTA = Path(sys.argv[1]) if len(sys.argv) > 1 else r0.RES / "19-estrategias-cpu"
INST = ["collegemsg 48 h", "email-eu 72 h", "wiki-talk 72 h", "aml-hi-medium 720 h", "stackoverflow 24 h",
        "higgs 72 h", "bitcoinotc 1000 h"]
CURTO = {"collegemsg 48 h": "collegemsg 48 h", "email-eu 72 h": "email-eu 72 h", "wiki-talk 72 h": "wiki-talk 72 h",
         "aml-hi-medium 720 h": "aml 720 h", "stackoverflow 24 h": "stackoverflow 24 h", "higgs 72 h": "higgs 72 h",
         "bitcoinotc 1000 h": "bitcoinotc 1000 h"}
ROTULO = {
    "static_bloco": "static (bloco)", "static_64": "static (64)",
    "dynamic_1": "dynamic (1)", "dynamic_16": "dynamic (16)", "dynamic_64": "dynamic (64)",
    "dynamic_256": "dynamic (256)", "guided_1": "guided (1)", "guided_16": "guided (16)",
    "lpt": "LPT (grupos por grau, dynamic 1)", "sementes": "sementes (grupos ≥ 16 sementes)",
    "hibrido_lb": "híbrido raso (fronteira + LB)",
    "tarefas_1": "tarefas, lote 1", "tarefas_16": "tarefas, lote 16 (padrão)", "tarefas_64": "tarefas, lote 64",
}
CFG = re.compile(r"^par_(.+)_b[01]_(\d+)t$")


def le():
    ok, ruins = defaultdict(list), []
    for r in csv.DictReader(open(PASTA / "execucoes.csv")):
        if r["aquecimento"] == "1" or r["bloco"] != "M":
            continue
        m = CFG.match(r["config"])
        if not m:
            continue
        chave = (r["instancia"], m.group(1), int(m.group(2)))
        if r["status"] == "ok":
            ok[chave].append(r)
        else:
            ruins.append(f"{r['instancia']}, {m.group(1)}, {m.group(2)} threads: {r['status']} "
                         f"(limite {r['limite_s']} s)")
    return ok, ruins


def confere(ok):
    """Todas as execuções com contagem têm o total da referência e, por instância, um só hash do histograma."""
    problemas, hashes = [], defaultdict(set)
    for (inst, rot, p), rs in ok.items():
        if rot == "fronteira":
            continue
        for r in rs:
            if r["confere"] != "sim":
                problemas.append(f"{inst}, {rot}, {p} threads: total {r['total']} (referência {r['total_ref']})")
            hashes[inst].add(r["hash_hist"])
    problemas += [f"{inst}: {len(h)} hashes de histograma diferentes" for inst, h in hashes.items() if len(h) > 1]
    return problemas


def tabela(ok, t1, p):
    insts = [i for i in INST if any((i, rot, p) in ok for rot in ROTULO)]
    if not insts:
        return "(sem execuções)\n"
    s = {}
    for i in insts:
        for rot in ROTULO:
            t = r0.t_de(ok.get((i, rot, p), []))
            imb = r0.med(r0.num(r["imbalance"]) for r in ok.get((i, rot, p), []))
            s[(i, rot)] = (t1[i] / t if t else None, imb)
    melhor = {i: max((s[(i, rot)][0] or 0) for rot in ROTULO) for i in insts}
    linhas = ["| Estratégia | " + " | ".join(CURTO[i] for i in insts) + " |", "|---|" + "---:|" * len(insts)]
    for rot, nome in ROTULO.items():
        cel = []
        for i in insts:
            sp, imb = s[(i, rot)]
            if sp is None:
                cel.append("—")
                continue
            v = r0.x(sp)
            cel.append((f"**{v}**" if abs(sp - melhor[i]) < 1e-9 else v) + f" *({r0.x(imb)})*")
        linhas.append(f"| {nome} | " + " | ".join(cel) + " |")
    return "\n".join(linhas) + "\n"


def smt(ok):
    linhas = ["| Instância | tarefas 8 threads | tarefas 16 threads | Ganho do SMT T(8)/T(16) | "
              "dynamic (1) 8 → 16 | static (bloco) 8 → 16 |", "|---|---:|---:|---:|---:|---:|"]
    for i in INST:
        t8, t16 = (r0.t_de(ok.get((i, "tarefas_16", p), [])) for p in (8, 16))
        if not (t8 and t16):
            continue
        outros = []
        for rot in ("dynamic_1", "static_bloco"):
            a, b = (r0.t_de(ok.get((i, rot, p), [])) for p in (8, 16))
            outros.append(r0.x(a / b) if a and b else "—")
        linhas.append(f"| {i} | {r0.tempo(t8)} | {r0.tempo(t16)} | {r0.x(t8 / t16)} | {outros[0]} | {outros[1]} |")
    return "\n".join(linhas) + "\n"


def localidade(ok, t1):
    linhas = ["| Instância | T1 | dynamic (1), 1 thread | LPT, 1 thread | tarefas lote 16, 1 thread | "
              "LPT ÷ dynamic (1) |", "|---|---:|---:|---:|---:|---:|"]
    for i in ("wiki-talk 72 h", "stackoverflow 24 h"):
        t = {rot: r0.t_de(ok.get((i, rot, 1), [])) for rot in ("dynamic_1", "lpt", "tarefas_16")}
        if not any(t.values()):
            continue
        razao = r0.x(t["lpt"] / t["dynamic_1"]) if t["lpt"] and t["dynamic_1"] else "—"
        linhas.append(f"| {i} | {r0.tempo(t1[i])} | {r0.tempo(t['dynamic_1'])} | {r0.tempo(t['lpt'])} | "
                      f"{r0.tempo(t['tarefas_16'])} | {razao} |")
    return "\n".join(linhas) + "\n"


def fronteira(ok):
    """Lê os brutos do -modo frontier_stats: por grupo pesado, profundidade alcançada e memória da fronteira."""
    linhas = ["| Instância | Grupo | Sementes | Profundidade | Caminhos ativos | Memória da fronteira | Parou por |",
              "|---|---:|---:|---:|---:|---:|---|"]
    for i in INST:
        for r in ok.get((i, "fronteira", 1), []):
            texto = (PASTA / r["arquivo_log"]).read_text()
            for bloco in re.split(r"\nTop Grupo ", texto)[1:]:
                cab = re.match(r"#\d+ \(real\): s=(\d+), seeds=(\d+)", bloco)
                niveis = re.findall(r"^(\d+), (\d+), \d+, \d+, ([0-9.]+), (\w+)$", bloco, re.M)
                if not (cab and niveis):
                    continue
                d, cam, mb, st = niveis[-1]
                pico = max(float(n[2]) for n in niveis)
                parou = "teto de caminhos" if st != "ok" else "limite de profundidade ou fim"
                cam = f"{int(cam):,}".replace(",", ".")
                linhas.append(f"| {i} | s = {cab.group(1)} | {cab.group(2)} | {d} | {cam} | {r0.d(pico, 1)} MB | "
                              f"{parou} |")
    return "\n".join(linhas) + "\n" if len(linhas) > 2 else "(sem execuções)\n"


def perf():
    """Bloco S (perf stat, só modo usuário), se rodou na mesma pasta: IPC e falhas de cache por número de threads."""
    linhas = ["| Instância | Threads | Tempo (s) | IPC | Falhas de cache / referências | Falhas de L1d por mil instruções |",
              "|---|---:|---:|---:|---:|---:|"]
    grupos = defaultdict(list)
    for r in csv.DictReader(open(PASTA / "execucoes.csv")):
        if r["bloco"] == "S" and r["status"] == "ok" and r["aquecimento"] == "0" and r["extra"]:
            grupos[(r["instancia"], int(r["threads"]))].append(r)
    for (inst, p), rs in sorted(grupos.items()):
        ex = [json.loads(r["extra"]) for r in rs]

        def m(ev):
            vals = [float(e[f"perf_{ev}"]) for e in ex if str(e.get(f"perf_{ev}", "")).isdigit()]
            return r0.med(vals)
        cic, ins = m("cycles"), m("instructions")
        ref, mis, l1 = m("cache-references"), m("cache-misses"), m("L1-dcache-load-misses")
        t = r0.t_de(rs)
        linhas.append(f"| {inst} | {p} | {r0.d(t)} | {r0.d(ins / cic) if cic and ins else '—'} | "
                      f"{r0.d(100 * mis / ref, 1) + '%' if ref and mis else '—'} | "
                      f"{r0.d(1000 * l1 / ins, 1) if l1 and ins else '—'} |")
    return "\n".join(linhas) + "\n" if len(linhas) > 2 else "(bloco S não rodou nesta pasta)\n"


def main():
    ok, ruins = le()
    _, t1 = r0.base_sequencial(r0.le16()[0])
    problemas = confere(ok)
    versoes = {r["versao"] for rs in ok.values() for r in rs}
    texto = (f"# Estratégias de paralelismo na CPU (bloco M)\n\nGerado por `scripts/resumo_estrategias.py` a partir "
             f"de `execucoes.csv` (versão {', '.join(sorted(versoes)) or '—'}). Ryzen 7 7800X3D, paralelo.cpp; "
             "S = T1 ÷ mediana do tempo de contagem, T1 = melhor sequencial com 1 thread (bloco A da bateria 16); "
             "entre parênteses, o desbalanceamento t_max/t_avg. Em negrito, a melhor estratégia de cada instância.\n\n"
             + ("**Conferência: todas as execuções com contagem batem com a referência e têm o mesmo histograma.**\n\n"
                if not problemas else "**Conferência com problemas:**\n\n" + "\n".join(f"- {p}" for p in problemas)
                + "\n\n")
             + ("Execuções que não terminaram (não repetem):\n\n" + "\n".join(f"- {x}" for x in ruins) + "\n\n"
                if ruins else "")
             + "## 1. 16 threads (8 núcleos com SMT)\n\n" + tabela(ok, t1, 16)
             + "\n## 2. 8 threads (só núcleos físicos)\n\n" + tabela(ok, t1, 8)
             + "\n## 3. Ganho do SMT por estratégia\n\n" + smt(ok)
             + "\n## 4. LPT com 1 thread (perda de localidade ao embaralhar os grupos)\n\n" + localidade(ok, t1)
             + "\n## 5. Fronteira de caminhos estilo Gunrock (-modo frontier_stats, 2 grupos mais pesados)\n\n"
             + fronteira(ok)
             + "\n## 6. perf stat (bloco S): IPC e falhas de cache\n\n" + perf())
    (PASTA / "resumo.md").write_text(texto)
    print(texto)


if __name__ == "__main__":
    main()
