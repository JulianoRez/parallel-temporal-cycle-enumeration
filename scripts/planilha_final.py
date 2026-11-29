"""Gera planilha/medicoes_finais.xlsx a partir de medicoes/resultados/11-bateria-final/execucoes.csv e das medições seguintes.

Uso: PYTHONPATH=<onde está o openpyxl> python3 scripts/planilha_final.py [pasta_da_bateria] [saida.xlsx]

Abas: 0_ambiente_e_instancias, 1_execucoes (dados brutos, uma linha por execução), 2_resumo (mediana, mínimo,
máximo e CV por configuração, por fórmula), 3_escalabilidade, 4_decomposicao, 5_gpu_ablacao,
6_validacao_e_bug_ibm, 7_historico. Tudo que é derivado é fórmula sobre 1_execucoes; o que vem de fora (2SCENT
de 22/11 e de 07/11, ambiente) está em azul, com a fonte ao lado.
"""

import csv
import json
import statistics
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

RAIZ = Path(__file__).resolve().parent.parent
PASTA = Path(sys.argv[1]) if len(sys.argv) > 1 else RAIZ / "medicoes/resultados/11-bateria-final"
SAIDA = Path(sys.argv[2]) if len(sys.argv) > 2 else RAIZ / "planilha/medicoes_finais.xlsx"

F = "Arial"
NORMAL = Font(name=F, size=10)
NEG = Font(name=F, size=10, bold=True)
TIT = Font(name=F, size=12, bold=True)
AZUL = Font(name=F, size=10, color="0000FF")
VERDE = Font(name=F, size=10, color="008000")
CAB = PatternFill("solid", fgColor="DDE4EE")
NUM = {"t": "0.000", "x": '0.00"×"', "p": "0.0%", "i": "#,##0", "g": "0.00"}

EX = "'1_execucoes'"
RS = "'2_resumo'"


def cel(ws, ref, valor, fonte=NORMAL, fmt=None):
    c = ws[ref]
    c.value = valor
    c.font = fonte
    if fmt:
        c.number_format = NUM.get(fmt, fmt)
    return c


def cabecalho(ws, linha, nomes, col=1):
    for i, n in enumerate(nomes):
        c = ws.cell(row=linha, column=col + i, value=n)
        c.font = NEG
        c.fill = CAB
        c.alignment = Alignment(wrap_text=True, vertical="top")


def larguras(ws, ls):
    for i, w in enumerate(ls, 1):
        ws.column_dimensions[get_column_letter(i)].width = w


def num(v):
    try:
        f = float(v)
        return int(f) if f.is_integer() and "." not in str(v) else f
    except (TypeError, ValueError):
        return v


# ==================================================================== medições posteriores

RES = RAIZ / "medicoes/resultados"
TEXTO = {"total", "total_ref", "hash_hist", "run_id", "versao", "lista_cpus", "comando", "extra", "arquivo_log",
         "inicio", "governador", "fonte_ref"}
EXTRAS = ["passadas", "refeitas", "max_vertices_busca", "busca_mais_longa_s", "s_abaixo_10pct", "ibm_passos_uteis",
          "ibm_passos", "fase1_s", "fase2_s", "lanes_pct", "ocio_f1_pct", "quentes", "ondas"]
BASE_A = ["collegemsg 48 h", "email-eu 72 h", "wiki-talk 72 h", "aml-hi-medium 720 h", "stackoverflow 24 h",
          "higgs 72 h", "bitcoinotc 1000 h", "nlwiki 1000 s"]
ESCALA_E = ["wiki-talk 72 h", "stackoverflow 24 h", "bitcoinotc 1000 h", "higgs 72 h", "aml-hi-medium 720 h"]
IBM_GPU = ["collegemsg 48 h", "email-eu 72 h", "wiki-talk 72 h", "aml-hi-medium 720 h", "stackoverflow 24 h",
           "higgs 72 h", "bitcoinotc 1000 h"]
PERFIL_D = ["wiki-talk 72 h", "aml-hi-medium 720 h", "nlwiki 1000 s", "email-eu 144 h", "stackoverflow 66 h",
            "stackoverflow 24 h", "bitcoinotc 1000 h"]
# IBM -algo 5 com 16 threads medida só na triagem (7-triagem/resumo.txt, 08/11; IBM original, totais iguais aos nossos)
IBM16_TRIAGEM = {"superuser 168 h": 1726.24, "nlwiki 1000 s": 1356.58}


def var_de(inst):
    return "b0" if inst.startswith("bitcoin") else "b1"


def bruta(wb, nome, linhas, campos):
    """Aba de dados brutos: cabeçalho na linha 1, uma execução por linha. Devolve (colunas, [(linha, dict)])."""
    ws = wb.create_sheet(nome)
    cabecalho(ws, 1, campos)
    idx = []
    for r, l in enumerate(linhas, 2):
        for i, c in enumerate(campos, 1):
            v = l.get(c)
            v = "" if v is None else v
            if c in ("total", "total_ref") and v != "":
                v = int(v)
            elif c not in TEXTO:
                v = num(v)
            ws.cell(row=r, column=i, value=v).font = NORMAL
        idx.append((r, l))
    ws.freeze_panes = "B2"
    larguras(ws, [22] + [12] * (len(campos) - 1))
    return {c: get_column_letter(i + 1) for i, c in enumerate(campos)}, idx


def sel(idx, **cond):
    return [r for r, l in idx if all(l.get(k) == v for k, v in cond.items())]


def mediana(aba, col, rows):
    return "=MEDIAN(" + ",".join(f"'{aba}'!${col}${r}" for r in rows) + ")" if rows else ""


def amplitude(aba, col, rows):
    if len(rows) < 2:
        return ""
    cs = ",".join(f"'{aba}'!${col}${r}" for r in rows)
    return f"=(MAX({cs})-MIN({cs}))/MEDIAN({cs})"


def pos(ws, ref, valor, fmt=None, fonte=NORMAL):
    """Escreve valor ou fórmula; fórmula que só lê outra aba fica verde, como na convenção da planilha."""
    if isinstance(valor, str) and valor.startswith("='") and all(ch not in valor[2:] for ch in "+-*/(,"):
        fonte = VERDE
    return cel(ws, ref, valor, fonte, fmt)


def le_readme():
    """Linhas da tabela de tempos do README do GitHub (para conferir número a número)."""
    p = Path.home() / "ciclos-temporais-main/README.md"
    tab = []
    if not p.exists():
        return tab
    for l in p.read_text().splitlines():  # só a primeira tabela (as da seção do Miguel usam o mesmo formato)
        if l.startswith("| ") and ", δ = " in l.split("|")[1]:
            cels = [c.strip() for c in l.strip().strip("|").split("|")]
            nome, d = cels[0].split(", δ = ")
            tab.append((f"{nome} {d}", cels[1:]))
        elif tab and not l.startswith("|"):
            break
    return tab


def abas_posteriores(wb, med, ref9, linhas11, ci11):
    # ------------------------------------------------------------ dados brutos
    b16 = list(csv.DictReader(open(RES / "16-bateria-0010/execucoes.csv")))
    for l in b16:
        e = json.loads(l["extra"]) if l.get("extra") else {}
        for k in EXTRAS:
            l[f"x_{k}"] = e.get(k, "")
    campos16 = [c for c in b16[0] if c not in ("extra", "comando", "arquivo_log")] + [f"x_{k}" for k in EXTRAS] + \
               ["comando"]
    A16 = "8_bateria_0010"
    c16, i16 = bruta(wb, A16, b16, campos16)
    of16 = [(r, l) for r, l in i16 if l["status"] == "ok" and l["aquecimento"] == "0"]

    p12 = list(csv.DictReader(open(RES / "12-gpu-dfs/portao.csv")))
    A12 = "8b_gpu_portao"
    c12, i12 = bruta(wb, A12, p12, list(p12[0]))
    p13 = list(csv.DictReader(open(RES / "13-cpu16-miguel/execucoes.csv")))
    A13 = "8c_cpu16_miguel"
    c13, i13 = bruta(wb, A13, p13, list(p13[0]))
    nomes14 = ["inicio", "instancia", "janela_h", "programa", "status", "codigo", "relogio_s", "contagem_s", "copia_s",
               "tempo_justo_s", "total", "hash_hist", "avanco", "dp", "maior_ciclo", "comando"]
    p14 = [l for l in csv.DictReader(open(RES / "14-instancia-pesada/execucoes.csv"), fieldnames=nomes14)
           if l["inicio"] != "inicio"]
    for l in p14:
        l["instancia"] = f"{l['instancia']} {l['janela_h']} h"
    A14 = "8d_instancia_pesada"
    c14, i14 = bruta(wb, A14, p14, nomes14)
    # GPU remedida com as 16 CPUs: a 16 e a 17 prenderam a GPU a um núcleo (taskset -c 0), o que só atrasa a
    # preparação no host, que entra no tempo de cópia
    f18 = RES / "18-gpu-16cpus/execucoes.csv"
    b18 = list(csv.DictReader(open(f18))) if f18.exists() else []
    for l in b18:
        e = json.loads(l["extra"]) if l.get("extra") else {}
        for k in EXTRAS:
            l[f"x_{k}"] = e.get(k, "")
    A18 = "8e_gpu_16cpus"
    c18, i18 = bruta(wb, A18, b18, campos16) if b18 else ({}, [])
    of18 = [(r, l) for r, l in i18 if l["status"] == "ok" and l["aquecimento"] == "0"]

    def r16(inst, config, bloco=None):
        return [r for r, l in of16 if l["instancia"] == inst and l["config"] == config
                and (bloco is None or l["bloco"] == bloco)]

    def r18(inst, config, bloco=None):
        return [r for r, l in of18 if l["instancia"] == inst and l["config"] == config and l["balde_s"] == "3600"
                and (bloco is None or l["bloco"] == bloco)]

    def esg16(inst, config):
        return [r for r, l in i16 if l["instancia"] == inst and l["config"] == config and l["status"] == "tempo_esgotado"]

    def r13(inst):
        return [r for r, l in i13 if l["instancia"] == inst and l["variante"] == var_de(inst) and l["aquecimento"] == "0"]

    def r12(inst):
        return [r for r, l in i12 if l["instancia"] == inst and l["variante"] == var_de(inst) and l["status"] == "ok"]

    def r14(inst, prog):
        return [r for r, l in i14 if l["instancia"] == inst and l["programa"] == prog and l["status"] == "ok"]

    # ------------------------------------------------------------ 10_base_sequencial
    bs = wb.create_sheet("10_base_sequencial")
    cel(bs, "A1", "Base sequencial justa (bloco A da 8_bateria_0010): três programas com 1 thread no núcleo 0", TIT)
    cel(bs, "A2", "T1 = o melhor dos três na mesma variante. 'Mesmo trabalho' compara as arestas examinadas no avanço "
                  "(contador idêntico = a mesma busca; a diferença de tempo é só de código).", NORMAL)
    cabecalho(bs, 4, ["instancia", "variante", "sequencial.cpp (s)", "paralelo.cpp -n 1 (s)", "kdfs -n 1 (s)",
                      "melhor T1 (s)", "paralelo.cpp 1t ÷ T1", "kdfs 1t ÷ T1", "avanço seq", "avanço par",
                      "avanço kdfs", "mesmo trabalho?", "maior amplitude"])
    melhor = {}
    for r, inst in enumerate(BASE_A, 5):
        v = var_de(inst)
        rr = {p: r16(inst, f"{p}_{v}_1t", "A") for p in ("seq", "par", "kdfs")}
        cel(bs, f"A{r}", inst)
        cel(bs, f"B{r}", v)
        for col, p in zip("CDE", ("seq", "par", "kdfs")):
            pos(bs, f"{col}{r}", mediana(A16, c16["tempo_contagem_s"], rr[p]), "t")
        pos(bs, f"F{r}", f"=MIN(C{r}:E{r})", "t")
        pos(bs, f"G{r}", f'=IFERROR(D{r}/F{r},"")', "x")
        pos(bs, f"H{r}", f'=IFERROR(E{r}/F{r},"")', "x")
        for col, p in zip("IJK", ("seq", "par", "kdfs")):
            pos(bs, f"{col}{r}", f"='{A16}'!${c16['avanco']}${rr[p][0]}" if rr[p] else "", "i")
        pos(bs, f"L{r}", f'=IF(AND(I{r}=J{r},J{r}=K{r}),"sim","NÃO")')
        pos(bs, f"M{r}", "=MAX(" + ",".join(f"IFERROR({amplitude(A16, c16['tempo_contagem_s'], rr[p])[1:]},0)"
                                           for p in rr if len(rr[p]) > 1) + ")"
            if any(len(x) > 1 for x in rr.values()) else "", "p")
        melhor[inst] = f"'10_base_sequencial'!$F${r}"
    r = 5 + len(BASE_A) + 1
    cel(bs, f"A{r}", "nlwiki 1000 s com 16 threads (a perda do paralelo.cpp já existe com 1 thread)", NEG)
    cabecalho(bs, r + 1, ["configuração", "mediana (s)", "÷ kdfs 16t", "÷ mesma razão com 1 thread"])
    for j, (cfg, nome) in enumerate((("kdfs_b1_16t", "kdfs, 16 threads"), ("par_b1_16t", "paralelo.cpp, lote 16"),
                                     ("par_chunk1_b1_16t", "paralelo.cpp, lote 1")), r + 2):
        cel(bs, f"A{j}", nome)
        pos(bs, f"B{j}", mediana(A16, c16["tempo_contagem_s"], r16("nlwiki 1000 s", cfg, "A")), "t")
        pos(bs, f"C{j}", f'=IFERROR(B{j}/$B${r + 2},"")', "x")
        pos(bs, f"D{j}", f'=IFERROR(C{j}/($D${5 + BASE_A.index("nlwiki 1000 s")}/$E${5 + BASE_A.index("nlwiki 1000 s")}),"")',
            "x")
    larguras(bs, [24, 9, 13, 13, 13, 12, 12, 11, 15, 15, 15, 10, 10])

    # ------------------------------------------------------------ 11_escala_tasks
    es = wb.create_sheet("11_escala_tasks")
    cel(es, "A1", "Escalabilidade forte (bloco E): S(p) = T1 melhor (aba 10) / T(p); núcleos físicos primeiro", TIT)
    cel(es, "A2", "p = 1..8 em núcleos físicos distintos (CPUs 0–7); p = 9..16 ativa os irmãos SMT. E(p) = S/p. "
                  "Karp–Flatt e(p) = (1/S − 1/p)/(1 − 1/p), só em p = 2..8. Ganho do SMT = T(8)/T(16).", NORMAL)
    cabecalho(es, 4, ["instancia", "variante", "modo", "p", "T(p) mediana (s)", "T1 melhor (s)", "S(p)", "E(p)",
                      "Karp–Flatt", "amplitude", "repetições"])
    r = 5
    smt = []
    curvas = [(i, f"par_{var_de(i)}", "tarefas (CSR, lote 16)", range(1, 17)) for i in ESCALA_E] + [
        ("bitcoinotc 1000 h", "par_coarse_b0", "grosso (dynamic)", (1, 2, 4, 6, 8, 12, 16)),
        ("wiki-talk 72 h", "par_coarse_b1", "grosso (dynamic)", (1, 2, 4, 6, 8, 12, 16)),
        ("wiki-talk 72 h", "kdfs_b1", "kdfs (dinâmico por grupo)", (1, 2, 4, 6, 8, 12, 16))]
    for inst, cfg, modo, ps in curvas:
        linha_p = {}
        for p in ps:
            rr = r16(inst, f"{cfg}_{p}t", "E")
            if not rr:
                continue
            cel(es, f"A{r}", inst)
            cel(es, f"B{r}", var_de(inst))
            cel(es, f"C{r}", modo)
            cel(es, f"D{r}", p)
            pos(es, f"E{r}", mediana(A16, c16["tempo_contagem_s"], rr), "t")
            pos(es, f"F{r}", f"={melhor[inst]}", "t")
            pos(es, f"G{r}", f'=IFERROR(F{r}/E{r},"")', "x")
            pos(es, f"H{r}", f'=IFERROR(G{r}/D{r},"")', "p")
            pos(es, f"I{r}", f'=IFERROR((1/G{r}-1/D{r})/(1-1/D{r}),"")' if 2 <= p <= 8 else "", "g")
            pos(es, f"J{r}", amplitude(A16, c16["tempo_contagem_s"], rr), "p")
            pos(es, f"K{r}", len(rr), "i")
            linha_p[p] = r
            r += 1
        if 8 in linha_p and 16 in linha_p:
            smt.append((inst, modo, linha_p[8], linha_p[16]))
        r += 1
    cel(es, "M4", "Ganho do SMT", TIT)
    cabecalho(es, 5, ["instancia", "modo", "T(8)/T(16)", "S(16)"], col=13)
    for j, (inst, modo, l8, l16) in enumerate(smt, 6):
        cel(es, f"M{j}", inst)
        cel(es, f"N{j}", modo)
        pos(es, f"O{j}", f'=IFERROR(E{l8}/E{l16},"")', "x")
        pos(es, f"P{j}", f"=G{l16}", "x")
    larguras(es, [22, 8, 24, 5, 13, 12, 9, 9, 10, 10, 10, 2, 22, 24, 11, 9])

    # ------------------------------------------------------------ 9_tabela_github
    tg = wb.create_sheet("9_tabela_github")
    cel(tg, "A1", "A tabela do README do GitHub, recalculada das abas de dados (para conferir número a número)", TIT)
    cel(tg, "A2", "Nosso 1 thread = kdfs -n 1 da bateria final (como no README); no stackoverflow 72 h, sequencial.cpp. "
                  "Nosso 16 threads = paralelo.cpp (aba 8c). GPU = cópia + contagem (aba 8b; no 66 h também o bloco D). "
                  "Colunas em azul à direita: o texto do README, para comparar. As colunas L e M usam o melhor 1 thread "
                  "do bloco A, onde ele existe.", NORMAL)
    cab = ["instancia", "variante", "2SCENT -algo 9 (s)", "IBM -algo 5, 16t (s)", "nosso 1t (s)", "nosso 16t (s)",
           "nossa GPU (s)", "speedup 16t", "GPU × 1t", "IBM 16t ÷ nosso 16t", "melhor 1t, bloco A (s)",
           "speedup 16t contra o melhor 1t", "README: IBM seq.", "README: IBM 16t", "README: nosso seq.",
           "README: nosso 16t", "README: GPU", "README: Ryzen 5 3600", "README: 7800X3D", "fontes dos valores em azul"]
    cabecalho(tg, 4, cab)
    linha_tg = {}
    for r, (inst, rd) in enumerate(le_readme(), 5):
        v = var_de(inst)
        linha_tg[inst] = r
        cel(tg, f"A{r}", inst)
        cel(tg, f"B{r}", v)
        if inst in ref9:
            cel(tg, f"C{r}", ref9[inst][0], AZUL, "t")
            cel(tg, f"T{r}", ref9[inst][1], AZUL)
        if inst in IBM16_TRIAGEM:
            cel(tg, f"D{r}", IBM16_TRIAGEM[inst], AZUL, "t")
            cel(tg, f"T{r}", "IBM 16t: triagem de 08/11 (7-triagem/resumo.txt), IBM -algo 5 original", AZUL)
        else:
            pos(tg, f"D{r}", "=" + med(inst, "ibm5c", 16), "t")
        if r14(inst, "seq"):
            pos(tg, f"E{r}", mediana(A14, c14["contagem_s"], r14(inst, "seq")), "t")
            pos(tg, f"F{r}", mediana(A14, c14["contagem_s"], r14(inst, "cpu16")), "t")
            pos(tg, f"G{r}", mediana(A14, c14["tempo_justo_s"], r14(inst, "gpu")), "t")
        else:
            pos(tg, f"E{r}", "=" + med(inst, v, 1), "t")
            pos(tg, f"F{r}", mediana(A13, c13["tempo_contagem_s"], r13(inst)), "t")
            g = [f"'{A12}'!${c12['tempo_gpu_justo_s']}${x}" for x in r12(inst)] + \
                [f"'{A16}'!${c16['tempo_gpu_justo_s']}${x}" for x in r16(inst, f"gpu_{v}", "D")]
            pos(tg, f"G{r}", "=MEDIAN(" + ",".join(g) + ")" if g else "", "t")
        pos(tg, f"H{r}", f'=IFERROR(E{r}/F{r},"")', "x")
        pos(tg, f"I{r}", f'=IFERROR(E{r}/G{r},"")', "x")
        pos(tg, f"J{r}", f'=IFERROR(D{r}/F{r},"")', "x")
        if inst in melhor:
            pos(tg, f"K{r}", f"={melhor[inst]}", "t")
            pos(tg, f"L{r}", f'=IFERROR(K{r}/F{r},"")', "x")
        for j, txt in enumerate(rd[:7]):
            cel(tg, f"{get_column_letter(13 + j)}{r}", txt, AZUL)
    larguras(tg, [24, 8, 12, 12, 11, 11, 11, 10, 10, 11, 12, 12, 13, 12, 12, 12, 11, 11, 11, 44])

    # ------------------------------------------------------------ 12_ibm_na_gpu
    ig = wb.create_sheet("12_ibm_na_gpu")
    cel(ig, "A1", "O algoritmo da IBM (-algo 4, Johnson temporal com bloqueio dinâmico) portado para a GPU: blocos G e F",
        TIT)
    cel(ig, "A2", "Uma busca por thread (lanes 1) ou por warp (lanes 32). 'Passadas' > 1: buscas que estouraram a memória "
                  "por busca foram refeitas com mais memória e menos vagas. A busca mais longa limita o tempo total.",
        NORMAL)
    cabecalho(ig, 4, ["instancia", "IBM GPU lanes 1 (s)", "IBM GPU lanes 32 (s)", "IBM -algo 4, 16t (s)",
                      "IBM -algo 5, 16t (s)", "nosso 16t (s)", "nossa GPU (s)", "melhor IBM na GPU ÷ nossa GPU",
                      "passadas", "buscas refeitas", "maior busca (vértices)", "busca mais longa (s)",
                      "busca mais longa ÷ total", "s com < 10% das vagas", "passos úteis da IBM"])
    for r, inst in enumerate(IBM_GPU, 5):
        cel(ig, f"A{r}", inst)
        l1 = r16(inst, "ibm_gpu_l1")
        if l1:
            pos(ig, f"B{r}", mediana(A16, c16["tempo_contagem_s"], l1), "t")
            fonte = l1[0]
        else:
            e = esg16(inst, "ibm_gpu_l1")
            fonte = e[0] if e else None
            if fonte:
                lim = next(l for rr_, l in i16 if rr_ == fonte)["limite_s"]
                cel(ig, f"B{r}", f"> {lim} s (teto)")
        pos(ig, f"C{r}", mediana(A16, c16["tempo_contagem_s"], r16(inst, "ibm_gpu_l32")), "t")
        pos(ig, f"D{r}", mediana(A16, c16["tempo_contagem_s"], r16(inst, "ibm4c_16t")), "t")
        pos(ig, f"E{r}", "=" + med(inst, "ibm5c", 16), "t")
        pos(ig, f"F{r}", f"='9_tabela_github'!$F${linha_tg[inst]}" if inst in linha_tg else "", "t")
        pos(ig, f"G{r}", f"='9_tabela_github'!$G${linha_tg[inst]}" if inst in linha_tg else "", "t")
        pos(ig, f"H{r}", f'=IF(COUNT(B{r}:C{r})=0,"",IFERROR(MIN(B{r}:C{r})/G{r},""))', "x")
        if fonte:
            for col, k in zip("IJK", ("passadas", "refeitas", "max_vertices_busca")):
                pos(ig, f"{col}{r}", f"='{A16}'!${c16['x_' + k]}${fonte}", "i")
            pos(ig, f"L{r}", f"='{A16}'!${c16['x_busca_mais_longa_s']}${fonte}", "t")
            pos(ig, f"M{r}", f'=IFERROR(L{r}/B{r},"")', "p")
            pos(ig, f"N{r}", f"='{A16}'!${c16['x_s_abaixo_10pct']}${fonte}", "t")
            pos(ig, f"O{r}", f"='{A16}'!${c16['x_ibm_passos_uteis']}${fonte}", "i")
    larguras(ig, [22, 13, 13, 12, 12, 11, 11, 14, 9, 10, 12, 12, 12, 12, 16])

    # ------------------------------------------------------------ 13_tempo_delta
    td = wb.create_sheet("13_tempo_delta")
    cel(td, "A1", "Tempo × janela δ (bloco C e medições anteriores): todos contam o mesmo total de ciclos", TIT)
    cel(td, "A2", "Texto '> N s (teto)': passou do limite. Nosso 1t é o sequencial.cpp; no wiki-talk 144 h e no "
                  "stackoverflow 66 h é o kdfs com 1 thread (mesmos contadores de trabalho). Nossa GPU: tempo justo; nos pontos "
                  "do bloco C vem da 8e_gpu_16cpus.", NORMAL)
    cabecalho(td, 4, ["grafo", "δ (h)", "ciclos", "maior ciclo", "2SCENT (s)", "IBM -algo 5, 16t (s)", "nosso 1t (s)",
                      "nosso 16t (s)", "nossa GPU (s)", "GPU × 1t", "IBM 16t ÷ nosso 16t", "nosso 16t ÷ GPU"])
    linhas_ok11 = [(i + 2, l) for i, l in enumerate(linhas11) if l["status"] == "ok" and l["k"] in ("0", "")]
    r = 5
    for grafo, deltas in (("wiki-talk", (1, 12, 24, 72, 144)), ("stackoverflow", (12, 24, 36, 48, 66, 72))):
        for dl in deltas:
            inst = f"{grafo} {dl} h"
            cel(td, f"A{r}", grafo)
            cel(td, f"B{r}", dl)
            fonte = next((x for x, l in of16 if l["instancia"] == inst), None)
            if fonte:
                pos(td, f"C{r}", f"='{A16}'!${c16['total']}${fonte}", "i")
                pos(td, f"D{r}", f"='{A16}'!${c16['maior_ciclo']}${fonte}", "i")
            elif r14(inst, "seq"):
                pos(td, f"C{r}", f"='{A14}'!${c14['total']}${r14(inst, 'seq')[0]}", "i")
                pos(td, f"D{r}", f"='{A14}'!${c14['maior_ciclo']}${r14(inst, 'seq')[0]}", "i")
            else:
                x = next((x for x, l in linhas_ok11 if l["instancia"] == inst), None)
                if x:
                    pos(td, f"C{r}", f"='1_execucoes'!${ci11['total']}${x}", "i")
                    pos(td, f"D{r}", f"='1_execucoes'!${ci11['maior_ciclo']}${x}", "i")
            # 2SCENT
            if r16(inst, "ibm9c_1t", "C"):
                pos(td, f"E{r}", mediana(A16, c16["tempo_contagem_s"], r16(inst, "ibm9c_1t", "C")), "t")
            elif esg16(inst, "ibm9c_1t"):
                cel(td, f"E{r}", "> 1800 s (teto)")
            elif inst in ref9:
                cel(td, f"E{r}", ref9[inst][0], AZUL, "t")
            # IBM 16 threads
            if r16(inst, "ibm5c_16t", "C"):
                pos(td, f"F{r}", mediana(A16, c16["tempo_contagem_s"], r16(inst, "ibm5c_16t", "C")), "t")
            elif esg16(inst, "ibm5c_16t"):
                cel(td, f"F{r}", "> 1800 s (teto)")
            else:
                pos(td, f"F{r}", "=" + med(inst, "ibm5c", 16), "t")
            # nossos
            if inst in linha_tg:
                for col in "EFG":
                    pos(td, f"{chr(ord(col) + 2)}{r}", f"='9_tabela_github'!${col}${linha_tg[inst]}", "t")
                if inst in melhor:
                    pos(td, f"G{r}", f"={melhor[inst]}", "t")
            else:
                for col, cfg, campo in (("G", "seq_b1_1t", "tempo_contagem_s"), ("H", "par_b1_16t", "tempo_contagem_s"),
                                        ("I", "gpu_b1", "tempo_gpu_justo_s")):
                    if col == "I" and r18(inst, cfg, "C"):
                        pos(td, f"{col}{r}", mediana(A18, c18[campo], r18(inst, cfg, "C")), "t")
                    else:
                        pos(td, f"{col}{r}", mediana(A16, c16[campo], r16(inst, cfg, "C")), "t")
            pos(td, f"J{r}", f'=IFERROR(G{r}/I{r},"")', "x")
            pos(td, f"K{r}", f'=IFERROR(F{r}/H{r},"")', "x")
            pos(td, f"L{r}", f'=IFERROR(H{r}/I{r},"")', "x")
            r += 1
        r += 1
    larguras(td, [14, 7, 20, 8, 13, 15, 11, 11, 11, 10, 12, 11])

    # ------------------------------------------------------------ 14_leitura_contagem
    lc = wb.create_sheet("14_leitura_contagem")
    cel(lc, "A1", "Tempo de leitura × tempo de contagem (os tempos das outras abas são só contagem)", TIT)
    cel(lc, "A2", "Leitura = arquivo texto → CSR (src/grafo.hpp, comum aos programas, 1 thread), mediana das execuções "
                  "com 16 threads (aba 8c). A GPU também lê no host antes de copiar.", NORMAL)
    cabecalho(lc, 4, ["instancia", "leitura (s)", "nosso 1t (s)", "nosso 16t (s)", "nossa GPU (s)",
                      "leitura ÷ (leitura + 16t)", "leitura ÷ (leitura + GPU)", "speedup 16t só contagem",
                      "speedup 16t com leitura", "GPU × 1t com leitura"])
    for r, (inst, _) in enumerate(le_readme(), 5):
        cel(lc, f"A{r}", inst)
        pos(lc, f"B{r}", mediana(A13, c13["tempo_leitura_s"], r13(inst)), "t")
        for col, src in zip("CDE", "EFG"):
            pos(lc, f"{col}{r}", f"='9_tabela_github'!${src}${linha_tg[inst]}", "t")
        pos(lc, f"F{r}", f'=IF(B{r}="","",IFERROR(B{r}/(B{r}+D{r}),""))', "p")
        pos(lc, f"G{r}", f'=IF(B{r}="","",IFERROR(B{r}/(B{r}+E{r}),""))', "p")
        pos(lc, f"H{r}", f'=IFERROR(C{r}/D{r},"")', "x")
        pos(lc, f"I{r}", f'=IF(B{r}="","",IFERROR((B{r}+C{r})/(B{r}+D{r}),""))', "x")
        pos(lc, f"J{r}", f'=IF(B{r}="","",IFERROR((B{r}+C{r})/(B{r}+E{r}),""))', "x")
    larguras(lc, [24, 10, 11, 11, 11, 13, 13, 12, 12, 12])

    # ------------------------------------------------------------ 15_gpu_perfil
    gp = wb.create_sheet("15_gpu_perfil")
    cel(gp, "A1", "Perfil da nossa GPU (bloco D, compilada com -DDFS_PERFIL; o perfil custa tempo, então os tempos daqui "
                  "não entram nas outras abas)", TIT)
    cabecalho(gp, 3, ["instancia", "lanes ativas", "fase 1 (s)", "fase 2 (s)", "ociosidade na fase 1",
                      "grupos quentes", "ondas", "contagem com perfil (s)"])
    for r, inst in enumerate(PERFIL_D, 4):
        rr = r16(inst, f"gpu_perfil_{var_de(inst)}", "D")
        cel(gp, f"A{r}", inst)
        if not rr:
            continue
        for col, k, fmt in (("B", "lanes_pct", "0.0"), ("C", "fase1_s", "t"), ("D", "fase2_s", "t"),
                            ("E", "ocio_f1_pct", "0.0"), ("F", "quentes", "i"), ("G", "ondas", "i")):
            pos(gp, f"{col}{r}", f"='{A16}'!${c16['x_' + k]}${rr[0]}", fmt)
        pos(gp, f"H{r}", f"='{A16}'!${c16['tempo_contagem_s']}${rr[0]}", "t")
    cel(gp, f"A{4 + len(PERFIL_D) + 1}", "lanes ativas e ociosidade em %.", NORMAL)
    larguras(gp, [22, 11, 10, 10, 12, 12, 9, 13])
    wb.move_sheet("9_tabela_github", offset=-2)  # criada depois da 10 e da 11 porque usa o T1 delas


def main():
    linhas = list(csv.DictReader(open(PASTA / "execucoes.csv")))
    campos = list(linhas[0].keys()) if linhas else []
    estado = json.loads((PASTA / "estado.json").read_text()) if (PASTA / "estado.json").exists() else {}
    wb = Workbook()

    # ---------------------------------------------------------------- 1_execucoes
    ex = wb.active
    ex.title = "1_execucoes"
    cols = campos + ["oficial", "chave"]
    cabecalho(ex, 1, cols)
    ci = {n: get_column_letter(i + 1) for i, n in enumerate(cols)}
    n = len(linhas) + 1
    for r, l in enumerate(linhas, 2):
        for i, c in enumerate(campos, 1):
            v = l[c]
            v = num(v) if c not in ("total", "total_ref", "hash_hist", "run_id", "versao", "lista_cpus") else v
            if c in ("total", "total_ref") and v != "":
                v = int(v)
            ex.cell(row=r, column=i, value=v).font = NORMAL
        # oficial: fora da triagem, sem aquecimento e terminado
        ex[f"{ci['oficial']}{r}"] = (f'=IF(AND(LEFT({ci["bloco"]}{r},1)<>"T",{ci["aquecimento"]}{r}=0,'
                                     f'{ci["status"]}{r}="ok"),1,0)')
        ex[f"{ci['chave']}{r}"] = (f'={ci["instancia"]}{r}&"|"&{ci["balde_s"]}{r}&"|"&{ci["k"]}{r}&"|"&'
                                   f'{ci["variante"]}{r}&"|"&{ci["threads"]}{r}')
        for c in ("oficial", "chave"):
            ex[f"{ci[c]}{r}"].font = NORMAL
    ex.freeze_panes = "B2"
    larguras(ex, [36] + [12] * (len(cols) - 1))

    def faixa(c):
        return f"{EX}!${ci[c]}$2:${ci[c]}${max(n, 2)}"

    # ---------------------------------------------------------------- 2_resumo
    rs = wb.create_sheet("2_resumo")
    cel(rs, "A1", "Resumo por configuração (só execuções oficiais: fora da triagem, sem aquecimento, status ok)", TIT)
    cab = ["chave", "instancia", "balde_s", "k", "variante", "programa", "threads", "n_reps", "mediana_s",
           "min_s", "max_s", "cv_pct", "mediana_relogio_s", "mediana_gpu_justo_s", "avanco", "total", "confere"]
    cabecalho(rs, 3, cab)
    grupos, linhas_do_grupo = [], {}
    for r, l in enumerate(linhas, 2):  # r = linha da execução em 1_execucoes
        if l["bloco"].startswith("T") or l["aquecimento"] == "1" or l["status"] != "ok":
            continue
        g = (l["instancia"], l["balde_s"], l["k"], l["variante"], l["programa"], l["threads"])
        if g not in grupos:
            grupos.append(g)
        linhas_do_grupo.setdefault(g, []).append(r)
    grupos.sort(key=lambda g: (g[0], g[3], int(g[5]), int(g[2] or 0)))
    chave_ex, of, tc, tr, tg = faixa("chave"), faixa("oficial"), faixa("tempo_contagem_s"), faixa(
        "tempo_relogio_s"), faixa("tempo_gpu_justo_s")
    for r, g in enumerate(grupos, 4):
        inst, balde, k, var, prog, th = g
        rs[f"A{r}"] = f'=B{r}&"|"&C{r}&"|"&D{r}&"|"&E{r}&"|"&G{r}'
        for col, v in zip("BCDEFG", (inst, num(balde), num(k), var, prog, num(th))):
            cel(rs, f"{col}{r}", v)
        # as execuções oficiais do grupo, célula a célula (sem fórmula matricial: avaliável em qualquer programa)
        def refs(campo):
            return ",".join(f"{EX}!${ci[campo]}${x}" for x in linhas_do_grupo[g])
        rs[f"H{r}"] = f"=COUNTIFS({chave_ex},$A{r},{of},1)"
        rs[f"I{r}"] = f"=MEDIAN({refs('tempo_contagem_s')})"
        rs[f"J{r}"] = f"=MIN({refs('tempo_contagem_s')})"
        rs[f"K{r}"] = f"=MAX({refs('tempo_contagem_s')})"
        rs[f"L{r}"] = (f"=STDEV({refs('tempo_contagem_s')})/AVERAGE({refs('tempo_contagem_s')})"
                       if len(linhas_do_grupo[g]) > 1 else "")
        rs[f"M{r}"] = f"=MEDIAN({refs('tempo_relogio_s')})"
        rs[f"N{r}"] = f"=MEDIAN({refs('tempo_gpu_justo_s')})" if prog == "gpu" else ""
        rs[f"O{r}"] = f'=IFERROR(INDEX({faixa("avanco")},MATCH(1,INDEX(({chave_ex}=$A{r})*({of}=1),0),0)),"")'
        rs[f"P{r}"] = f'=IFERROR(INDEX({faixa("total")},MATCH(1,INDEX(({chave_ex}=$A{r})*({of}=1),0),0)),"")'
        rs[f"Q{r}"] = (f'=IF(COUNTIFS({chave_ex},$A{r},{of},1,{faixa("confere")},"nao")>0,"NÃO",'
                       f'IF(COUNTIFS({chave_ex},$A{r},{of},1,{faixa("confere")},"sim")>0,"sim","sem ref."))')
        for col, f_ in zip("HIJKLMNOPQ", ("i", "t", "t", "t", "p", "t", "t", "i", "i", None)):
            c = rs[f"{col}{r}"]
            c.font = NORMAL
            if f_:
                c.number_format = NUM[f_]
    fim_rs = 3 + len(grupos)
    larguras(rs, [44, 24, 9, 5, 14, 13, 8, 8, 11, 11, 11, 9, 13, 13, 16, 18, 9])
    rs.freeze_panes = "B4"

    def med(inst, var, th, k=0, balde=None, col="I"):
        b = balde if balde is not None else "3600"
        if var.startswith("ibm"):
            b = ""
        chave = f'"{inst}|{b}|{k}|{var}|{th}"'
        return f'IFERROR(INDEX({RS}!${col}$4:${col}${max(fim_rs, 4)},MATCH({chave},{RS}!$A$4:$A${max(fim_rs, 4)},0)),"")'

    # ---------------------------------------------------------------- 0_ambiente_e_instancias
    am = wb.create_sheet("0_ambiente_e_instancias", 0)
    cel(am, "A1", "Ambiente e instâncias da bateria final", TIT)
    amb = [
        ("Máquina", "Ryzen 7 7800X3D (8 núcleos físicos, 16 threads; CPUs 0–7 físicas, 8–15 irmãs SMT), 30 GB"),
        ("GPU", "NVIDIA RTX 4070 12 GB, CUDA 12.9 (.venv-cuda)"),
        ("Compilação", "g++ -O3 -std=c++17 -march=native -fopenmp; nvcc -O3 -arch=sm_89"),
        ("Afinidade", "taskset com núcleos físicos primeiro; OMP_PLACES=threads, OMP_PROC_BIND=close"),
        ("Governador", linhas[0]["governador"] if linhas else ""),
        ("Versão do código (sha256 das fontes)", linhas[0]["versao"] if linhas else ""),
        ("IBM", "IBM/parallel-cycle-enumeration, commit 683db67"),
        ("IBM corrigida", "mesmo commit, com src/CycleEnumeration.cpp:59 `int n, prev` → `long` (overflow de 32 bits)"),
        ("Guarda de máquina ociosa", "antes de cada execução: nenhuma outra medição rodando e uso de CPU < 8% em 1,5 s"),
        ("Vitrines escolhidas na triagem", json.dumps(estado.get("vitrines", []), ensure_ascii=False)),
        ("Medições posteriores (abas 8 a 15)",
         "8_bateria_0010 = 16-bateria-0010 (bateria de análise, 28–29/11); 8b_gpu_portao = 12-gpu-dfs/portao.csv (GPU "
         "final); 8c_cpu16_miguel = 13-cpu16-miguel (paralelo.cpp com 16 threads); 8d_instancia_pesada = "
         "14-instancia-pesada (stackoverflow 72 h); 8e_gpu_16cpus = 18-gpu-16cpus (GPU do bloco C remedida com as 16 "
         "CPUs: a 16 prendeu a GPU a um núcleo, o que só atrasa a preparação no host). As abas 9 a 15 são fórmulas "
         "sobre essas."),
    ]
    for i, (a, b) in enumerate(amb, 3):
        cel(am, f"A{i}", a, NEG)
        cel(am, f"B{i}", b, AZUL)
    r0 = 3 + len(amb) + 2
    cel(am, f"A{r0 - 1}", "Instâncias", TIT)
    cabecalho(am, r0, ["instancia", "arquivo", "delta_s", "delta_h", "total_ref", "fonte_ref", "execuções",
                       "execuções oficiais"])
    insts = []
    for l in linhas:
        if l["instancia"] not in [x[0] for x in insts]:
            insts.append((l["instancia"], l["arquivo"], num(l["delta_s"]), num(l["delta_h"]),
                          int(l["total_ref"]) if l["total_ref"] else "", l["fonte_ref"]))
    for i, x in enumerate(insts, r0 + 1):
        for col, v in zip("ABCDEF", x):
            cel(am, f"{col}{i}", v, AZUL if col in "EF" else NORMAL, "i" if col == "E" else None)
        am[f"G{i}"] = f"=COUNTIFS({faixa('instancia')},A{i})"
        am[f"H{i}"] = f"=COUNTIFS({faixa('instancia')},A{i},{faixa('oficial')},1)"
        am[f"G{i}"].font = am[f"H{i}"].font = NORMAL
    larguras(am, [34, 70, 12, 9, 20, 28, 11, 11])

    # ---------------------------------------------------------------- 3_escalabilidade
    es = wb.create_sheet("3_escalabilidade")
    cel(es, "A1", "Escalabilidade: S(p) = T(1 thread) / T(p threads), mesma variante e mesmo programa", TIT)
    cel(es, "A2", "E_thread = S/p; E_nucleo = S/min(p, 8); Karp–Flatt e(p) = (1/S − 1/p)/(1 − 1/p), só em p = 2..8 "
                  "(acima, a contenção do SMT infla e(p)). Fator SMT = S(16)/S(8).", NORMAL)
    cab = ["instancia", "variante", "p", "T(p) mediana (s)", "S(p)", "E_thread", "E_nucleo", "Karp–Flatt"]
    cabecalho(es, 4, cab)
    curvas = [("wiki-talk 72 h", "b0"), ("stackoverflow 24 h", "b0"), ("bitcoinotc 1000 h", "b0"),
              ("bitcoinalpha 3000 h", "b0"), ("bitcoinotc 1000 h", "b0_grosso"), ("wiki-talk 72 h", "b0_grosso"),
              ("wiki-talk 72 h", "ibm5c"), ("bitcoinotc 1000 h", "ibm5c")]
    for v in estado.get("vitrines", []) + ([estado["vitrine2"]] if estado.get("vitrine2") else []):
        curvas.append((v["instancia"], v["variante"]))
    r = 5
    fatores = []
    for inst, var in curvas:
        presentes = sorted({int(l["threads"]) for l in linhas if l["instancia"] == inst and l["variante"] in (
            var, "b0" if var == "b0_grosso" else var) and l["k"] in ("0", "") and not l["bloco"].startswith("T")})
        if not presentes:
            continue
        balde = next((str(v["balde"]) for v in estado.get("vitrines", []) if v["instancia"] == inst), "3600")
        r1 = r
        for p in presentes:
            v_p = "b0" if (var == "b0_grosso" and p == 1) else var  # com 1 thread, grosso e fino são o mesmo código
            cel(es, f"A{r}", inst)
            cel(es, f"B{r}", var)
            cel(es, f"C{r}", p)
            es[f"D{r}"] = "=" + med(inst, v_p, p, balde=balde)
            es[f"E{r}"] = f'=IFERROR($D${r1}/D{r},"")'
            es[f"F{r}"] = f'=IFERROR(E{r}/C{r},"")'
            es[f"G{r}"] = f'=IFERROR(E{r}/MIN(C{r},8),"")'
            es[f"H{r}"] = (f'=IFERROR((1/E{r}-1/C{r})/(1-1/C{r}),"")' if 2 <= p <= 8 else "")
            for col, f_ in zip("DEFGH", ("t", "x", "p", "p", "g")):
                es[f"{col}{r}"].font = NORMAL
                es[f"{col}{r}"].number_format = NUM[f_]
            r += 1
        if 8 in presentes and 16 in presentes:
            fatores.append((inst, var, f"E{r1 + presentes.index(16)}", f"E{r1 + presentes.index(8)}"))
        r += 1
    cel(es, f"J4", "Fator SMT", TIT)
    cabecalho(es, 5, ["instancia", "variante", "S(16)/S(8)"], col=10)
    for i, (inst, var, c16, c8) in enumerate(fatores, 6):
        cel(es, f"J{i}", inst)
        cel(es, f"K{i}", var)
        es[f"L{i}"] = f'=IFERROR({c16}/{c8},"")'
        es[f"L{i}"].font = NORMAL
        es[f"L{i}"].number_format = NUM["g"]
    larguras(es, [22, 11, 5, 14, 9, 9, 9, 11, 2, 22, 11, 10])

    # ---------------------------------------------------------------- 4_decomposicao
    de = wb.create_sheet("4_decomposicao")
    cel(de, "A1", "Decomposição do ganho: S_total = S_alg × S_par (duas cadeias, nunca misturadas)", TIT)
    cel(de, "A2", "Cadeia sem bundles: 2SCENT → nosso 1t → nosso 16t → GPU (tempo justo da GPU = cópia + contagem). "
                  "Cadeia com bundles: nosso 1t (b0) → nosso 1t (b1) → nosso 16t (b1). Azul = medido fora desta "
                  "bateria (fonte ao lado).", NORMAL)
    cab = ["instancia", "T 2SCENT -algo 9 (s)", "fonte 2SCENT", "T nosso 1t b0", "T nosso 16t b0",
           "T GPU justo", "T IBM -algo 5 16t (corrigida)", "S_alg = 2SCENT/nosso1t", "S_par = nosso1t/nosso16t",
           "R_GPU = nosso16t/GPU", "S_total = 2SCENT/melhor", "IBM16 / nosso16", "T nosso 1t b1",
           "T nosso 16t b1", "S_alg_bundles = 1t b0 / 1t b1", "S_par b1 = 1t b1 / 16t b1", "observação"]
    cabecalho(de, 4, cab)
    obs = {
        "stackoverflow 66 h": "2SCENT não terminou em 4 h (bloco F); IBM corrigida -algo 5 com 16 threads não terminou "
                              "em 1 h (bloco B). Sem referência da IBM: totais conferidos entre 1, 8 e 16 threads.",
        "aml-hi-medium 720 h": "Na GPU, a BFS reversa domina: 8,7 G arestas no reverso (a CPU faz o mesmo trabalho) e "
                               "298 lotes divididos; o avanço é de só 16 M arestas.",
        "email-eu 72 h": "Sem 2SCENT medido. A GPU não tem bundles; sem eles, o nosso 1t leva 207 s.",
        "collegemsg 48 h": "Sem bundles não termina. A IBM original dá total errado aqui (overflow de 32 bits).",
    }
    ref9 = {}
    p10 = RAIZ / "medicoes/resultados/10-contagem-completa/resultados.csv"
    if p10.exists():
        for l in csv.DictReader(open(p10)):
            if l["config"] == "ibm9" and l["tempo_s"] and l["tempo_s"][0] != ">":
                ref9[f"{l['instancia']} {l['janela_h']} h"] = (float(l["tempo_s"]), "2SCENT medido em 22/11 (10-contagem-completa)")
    ref9["wiki-talk 144 h"] = (22279.6, "2SCENT medido limpo em 07/11 (6-medicao-limpa)")
    nesta = {}
    for l in linhas:  # 2SCENT medido nesta bateria (blocos F e G) tem prioridade; mediana das repetições
        if l["variante"] == "ibm9" and l["status"] == "ok" and l["bloco"] in ("F", "G") and l["aquecimento"] == "0":
            nesta.setdefault(l["instancia"], (l["bloco"], []))[1].append(float(l["tempo_contagem_s"]))
    for inst, (bl, ts) in nesta.items():
        ref9[inst] = (statistics.median(ts), f"2SCENT medido nesta bateria (bloco {bl}, mediana de {len(ts)})")
    decomp = ["wiki-talk 72 h", "bitcoinotc 1000 h", "bitcoinalpha 3000 h", "stackoverflow 24 h",
              "aml-hi-medium 720 h"] + [v["instancia"] for v in estado.get("vitrines", [])] + ["email-eu 72 h",
                                                                                             "collegemsg 48 h",
              "wiki-talk 144 h", "superuser 168 h", "nlwiki 1000 s", "mathoverflow 288 h", "askubuntu 336 h",
              "higgs 72 h", "email-eu 144 h"] + ([estado["vitrine2"]["instancia"]] if estado.get("vitrine2") else [])
    for r, inst in enumerate(dict.fromkeys(decomp), 5):
        balde = next((str(v["balde"]) for v in estado.get("vitrines", []) if v["instancia"] == inst), "3600")
        cel(de, f"A{r}", inst)
        if inst in ref9:
            cel(de, f"B{r}", ref9[inst][0], AZUL, "t")
            cel(de, f"C{r}", ref9[inst][1], AZUL)
        de[f"D{r}"] = "=" + med(inst, "b0", 1, balde=balde)
        de[f"E{r}"] = "=" + med(inst, "b0", 16, balde=balde)
        de[f"F{r}"] = "=" + med(inst, "gpu", 1, balde=balde, col="N")
        de[f"G{r}"] = "=" + med(inst, "ibm5c", 16)
        de[f"H{r}"] = f'=IF(B{r}="","",IFERROR(B{r}/D{r},""))'
        de[f"I{r}"] = f'=IFERROR(D{r}/E{r},"")'
        de[f"J{r}"] = f'=IFERROR(E{r}/F{r},"")'
        de[f"K{r}"] = f'=IF(B{r}="","",IFERROR(B{r}/MIN(E{r},IF(F{r}="",E{r},F{r}),IF(N{r}="",E{r},N{r})),""))'
        de[f"L{r}"] = f'=IFERROR(G{r}/E{r},"")'
        de[f"M{r}"] = "=" + med(inst, "b1", 1, balde=balde)
        de[f"N{r}"] = "=" + med(inst, "b1", 16, balde=balde)
        de[f"O{r}"] = f'=IFERROR(D{r}/M{r},"")'
        de[f"P{r}"] = f'=IFERROR(M{r}/N{r},"")'
        for col, f_ in zip("DEFGHIJKLMNOP", "tttt" + "xxxxx" + "tt" + "xx"):
            de[f"{col}{r}"].font = NORMAL
            de[f"{col}{r}"].number_format = NUM[f_]
        if inst in obs:
            cel(de, f"Q{r}", obs[inst], AZUL)
    r10 = 5 + len(dict.fromkeys(decomp)) + 2
    cel(de, f"A{r10}", "2SCENT com source detection (-algo 10) contra o nosso sequencial, onde ele cabe na memória", TIT)
    cabecalho(de, r10 + 1, ["instancia", "T -algo 10 (s)", "T nosso 1t b0 (s)", "razão"])
    for i, inst in enumerate(("wiki-talk 1 h", "wiki-talk 12 h", "wiki-talk 24 h", "stackoverflow 12 h"), r10 + 2):
        cel(de, f"A{i}", inst)
        de[f"B{i}"] = "=" + med(inst, "ibm10", 1)
        de[f"C{i}"] = "=" + med(inst, "b0", 1)
        de[f"D{i}"] = f'=IFERROR(B{i}/C{i},"")'
        for col, f_ in zip("BCD", "ttx"):
            de[f"{col}{i}"].font = NORMAL
            de[f"{col}{i}"].number_format = NUM[f_]
    larguras(de, [24, 13, 34, 11, 11, 11, 13, 12, 12, 12, 13, 11, 11, 11, 13, 13, 70])

    # ---------------------------------------------------------------- 5_gpu_ablacao
    ga = wb.create_sheet("5_gpu_ablacao")
    cel(ga, "A1", "Ablação da GPU no problema com até k arestas (wiki-talk 72 h): fronteira larga", TIT)
    cabecalho(ga, 3, ["k", "GPU LB + poda", "GPU ingênuo + poda", "GPU LB sem poda", "CPU 16t (k)", "CPU 1t (k)",
                      "LB × ingênuo", "efeito da poda (GPU)", "GPU LB × CPU 16t", "CPU 16t × 1t"])
    for i, kk in enumerate((8, 10, 12), 4):
        inst = "wiki-talk 72 h"
        cel(ga, f"A{i}", kk)
        ga[f"B{i}"] = "=" + med(inst, "gpu_lb", 1, k=kk)
        ga[f"C{i}"] = "=" + med(inst, "gpu_ingenuo", 1, k=kk)
        ga[f"D{i}"] = "=" + med(inst, "gpu_lb_sem_poda", 1, k=kk)
        ga[f"E{i}"] = "=" + med(inst, "b0", 16, k=kk)
        ga[f"F{i}"] = "=" + med(inst, "b0", 1, k=kk)
        ga[f"G{i}"] = f'=IFERROR(C{i}/B{i},"")'
        ga[f"H{i}"] = f'=IFERROR(D{i}/B{i},"")'
        ga[f"I{i}"] = f'=IFERROR(E{i}/B{i},"")'
        ga[f"J{i}"] = f'=IFERROR(F{i}/E{i},"")'
        for col, f_ in zip("BCDEFGHIJ", "tttttxxxx"):
            ga[f"{col}{i}"].font = NORMAL
            ga[f"{col}{i}"].number_format = NUM[f_]
    cel(ga, "A9", "Diagnóstico da GPU na contagem completa (pedaços = lançamentos + sincronizações)", TIT)
    cabecalho(ga, 10, ["instancia", "pedaços (mediana)", "lotes", "lotes sem poda", "rodadas BFS reversa",
                       "prof. máxima", "VRAM (GB)", "arestas no reverso", "arestas no avanço"])
    gpus = list(dict.fromkeys(l["instancia"] for l in linhas if l["programa"] == "gpu" and l["k"] in ("0", "")
                              and l["status"] == "ok"))
    for i, inst in enumerate(gpus, 11):
        cel(ga, f"A{i}", inst)
        rows = [r for r, l in enumerate(linhas, 2) if l["instancia"] == inst and l["programa"] == "gpu"
                and l["k"] in ("0", "") and l["status"] == "ok" and l["aquecimento"] == "0"
                and not l["bloco"].startswith("T")]
        for col, campo in zip("BCDEFGHI", ("gpu_pedacos", "gpu_lotes", "gpu_lotes_sem_poda", "gpu_max_rodadas_rev",
                                            "prof_max", "pico_vram_gb", "reverso", "avanco")):
            ga[f"{col}{i}"] = (f"=MEDIAN({','.join(f'{EX}!${ci[campo]}${x}' for x in rows)})" if rows else "")
            ga[f"{col}{i}"].font = NORMAL
            if col in "HI":
                ga[f"{col}{i}"].number_format = NUM["i"]
    larguras(ga, [22, 14, 14, 14, 13, 12, 11, 16, 16, 12])

    # ---------------------------------------------------------------- 6_validacao_e_bug_ibm
    va = wb.create_sheet("6_validacao_e_bug_ibm")
    cel(va, "A1", "Validação: totais contra a referência, concordância entre implementações e invariante de trabalho", TIT)
    cabecalho(va, 3, ["instancia", "execuções ok", "confere = sim", "confere = NÃO",
                      "mesmo total em todas (nossas e IBM corrigida)",
                      "avanço igual em todos os p (b0)", "avanço igual em todos os p (b1)", "fonte_ref"])
    todas = list(dict.fromkeys(l["instancia"] for l in linhas))
    for i, inst in enumerate(todas, 4):
        cel(va, f"A{i}", inst)
        fi, fs, fc, ft = faixa("instancia"), faixa("status"), faixa("confere"), faixa("total")
        va[f"B{i}"] = f'=COUNTIFS({fi},A{i},{fs},"ok")'
        va[f"C{i}"] = f'=COUNTIFS({fi},A{i},{fc},"sim")'
        va[f"D{i}"] = f'=COUNTIFS({fi},A{i},{fc},"nao")'
        crit_t = f'{fi},A{i},{faixa("k")},0,{fs},"ok",{faixa("programa")},"<>ibm"'
        va[f"E{i}"] = (f'=IF(COUNTIFS({crit_t})=0,"",IF(_xlfn.MINIFS({ft},{crit_t})=_xlfn.MAXIFS({ft},{crit_t}),'
                       f'"sim","NÃO"))')
        for col, var in (("F", "b0"), ("G", "b1")):
            av = faixa("avanco")
            crit = (f'{fi},A{i},{faixa("variante")},"{var}",{faixa("programa")},"kdfs",{faixa("k")},0,{fs},"ok",'
                    f'{faixa("balde_s")},3600')
            va[f"{col}{i}"] = (f'=IF(COUNTIFS({crit})=0,"",IF(_xlfn.MINIFS({av},{crit})=_xlfn.MAXIFS({av},{crit}),'
                               f'"sim","NÃO"))')
        va[f"H{i}"] = f'=IFERROR(INDEX({faixa("fonte_ref")},MATCH(A{i},{fi},0)),"")'
        for col in "BCDEFGH":
            va[f"{col}{i}"].font = NORMAL
    rb = 4 + len(todas) + 2
    cel(va, f"A{rb}", "Bug de 32 bits da IBM (src/CycleEnumeration.cpp:59, `int n, prev`): mesma instância, três contagens", TIT)
    cabecalho(va, rb + 1, ["instancia", "IBM original (-algo 5)", "IBM corrigida (-algo 5)", "nosso, com bundles (1t)",
                           "nosso, sem bundles (1t)", "IBM original confere?"])
    for i, inst in enumerate(("grafo mínimo 91 arestas", "collegemsg 48 h"), rb + 2):
        cel(va, f"A{i}", inst)
        th = 1 if inst.startswith("grafo") else 16
        va[f"B{i}"] = "=" + med(inst, "ibm5", th, col="P")
        va[f"C{i}"] = "=" + med(inst, "ibm5c", th, col="P")
        va[f"D{i}"] = "=" + med(inst, "b1", 1, col="P")
        va[f"E{i}"] = "=" + med(inst, "b0", 1, col="P")
        va[f"F{i}"] = f'=IF(B{i}="","",IF(B{i}=C{i},"sim","NÃO (overflow)"))'
        for col in "BCDEF":
            va[f"{col}{i}"].font = NORMAL
            va[f"{col}{i}"].number_format = "#,##0"
    cel(va, f"A{rb + 5}", "No grafo mínimo, a contagem independente em Python (inteiros sem limite) deu 2.162.160.000.", AZUL)
    larguras(va, [26, 14, 14, 14, 16, 22, 22, 26])

    # ---------------------------------------------------------------- 7_historico
    hi = wb.create_sheet("7_historico")
    cel(hi, "A1", "Baterias anteriores (fora das fórmulas oficiais). Valores copiados dos CSVs de origem.", TIT)
    r = 3
    for nome, arq in (("10-contagem-completa (22/11)", "medicoes/resultados/10-contagem-completa/resultados.csv"),
                      ("10-contagem-completa, OpenMP grosso (22/11)",
                       "medicoes/resultados/10-contagem-completa/resultados_openmp_grosso.csv"),
                      ("9-gpu-cpu, problema com k (22/11)", "medicoes/resultados/9-gpu-cpu/resultados.csv"),
                      ("15-ibm-gpu, EXPLORATÓRIA (28/11): rodou ao lado do sequencial de 72 h; refeita limpa nos "
                       "blocos G e F da aba 8_bateria_0010", "medicoes/resultados/15-ibm-gpu/execucoes.csv")):
        p = RAIZ / arq
        if not p.exists():
            continue
        dados = list(csv.reader(open(p)))
        cel(hi, f"A{r}", f"{nome}: {arq}", NEG)
        r += 1
        cabecalho(hi, r, dados[0])
        for linha in dados[1:]:
            r += 1
            for j, v in enumerate(linha, 1):
                c = hi.cell(row=r, column=j, value=num(v) if j > 1 else v)
                c.font = AZUL
        r += 3
    larguras(hi, [22, 10, 10, 14, 12, 18, 10, 14])

    abas_posteriores(wb, med, ref9, linhas, ci)

    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                if c.font is None or c.font.name != F:
                    c.font = Font(name=F, size=c.font.size if c.font and c.font.size else 10,
                                  bold=c.font.bold if c.font else False,
                                  color=c.font.color if c.font else None)
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    wb.save(SAIDA)
    print(f"planilha: {SAIDA} ({len(linhas)} execuções, {len(grupos)} configurações)")


if __name__ == "__main__":
    main()
