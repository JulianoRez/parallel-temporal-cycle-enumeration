"""Leitura dos resultados para as figuras: só lê os CSV e logs das medições (nada digitado à mão).

Fontes: R/medicoes/resultados/{10,11,12,13,14,16,17,18}-*/ e apresentacao/medicoes/exp/ (experimentos da apresentação).
Convenções (plano.md): T1 = melhor dos três programas com 1 thread (bloco A da bateria 16); CPU 16t = paralelo.cpp
-modo tasks; GPU = tempo justo (preparação + cópia + contagem) com 16 CPUs no host.
"""
import csv
import json
import re
import statistics
from functools import lru_cache
from pathlib import Path

R = Path.home() / "ciclos-temporais"
RES = R / "medicoes/resultados"
AP = Path(__file__).resolve().parent.parent
EXP = AP / "medicoes/exp"
VAR = {"bitcoinotc 1000 h": "b0", "bitcoinalpha 3000 h": "b0", "bitcoinotc 500 h": "b0"}


def var(inst):
    return VAR.get(inst, "b1")


@lru_cache(None)
def linhas(caminho, campos=None):
    p = Path(caminho)
    if not p.exists():
        return ()
    with open(p) as f:
        return tuple(csv.DictReader(f, fieldnames=list(campos) if campos else None))


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def med(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def sel(rows, **cond):
    return [r for r in rows if all(r.get(k) == v for k, v in cond.items())]


# execuções descartadas (experimentos_pendentes.md, "Execução suspeita"): rodaram junto com a geração de figuras
DESCARTADAS = {"E2|bitcoinotc 1000 h|3600|par_tempos_b0_coarse_static|r1"}


def ok(rows):
    return [r for r in rows if r.get("status") == "ok" and r.get("aquecimento", "0") == "0"
            and r.get("run_id") not in DESCARTADAS]


# ---------------------------------------------------------------------------------------------------- baterias
B16 = RES / "16-bateria-0010/execucoes.csv"
B17 = RES / "17-bateria-p2/execucoes.csv"
B18 = RES / "18-gpu-16cpus/execucoes.csv"
B11 = RES / "11-bateria-final/execucoes.csv"
C14 = ("inicio", "instancia", "janela_h", "programa", "status", "codigo", "relogio_s", "contagem_s", "copia_s",
       "tempo_justo_s", "total", "hash_hist", "avanco", "dp", "maior_ciclo", "comando")


def mediana_cfg(arq, campo="tempo_contagem_s", **cond):
    return med(num(r[campo]) for r in ok(sel(linhas(str(arq)), **cond)))


def exp(campo="tempo_contagem_s", **cond):
    return mediana_cfg(EXP / "execucoes.csv", campo, **cond)


def exp_linhas(**cond):
    return ok(sel(linhas(str(EXP / "execucoes.csv")), **cond))


def t1_melhor(inst):
    """(tempo, programa) do melhor 1 thread no bloco A da bateria 16."""
    v = var(inst)
    cand = {p: mediana_cfg(B16, bloco="A", instancia=inst, config=f"{p}_{v}_1t") for p in ("seq", "par", "kdfs")}
    cand = {p: t for p, t in cand.items() if t}
    if not cand:
        return None, None
    p = min(cand, key=cand.get)
    return cand[p], p


def escala(inst, modo="tasks"):
    """S(p) contra o T1 melhor, p = 1..16, do bloco E (paralelo.cpp)."""
    v = var(inst)
    t1, _ = t1_melhor(inst)
    out = {}
    for p in range(1, 17):
        cfg = f"par_{v}_{p}t" if modo == "tasks" else f"par_coarse_{v}_{p}t"
        t = mediana_cfg(B16, bloco="E", instancia=inst, config=cfg)
        if t:
            out[p] = t
    return t1, out


def imbalance(inst, modo="tasks"):
    v = var(inst)
    out = {}
    for p in range(1, 17):
        cfg = f"par_{v}_{p}t" if modo == "tasks" else f"par_coarse_{v}_{p}t"
        x = mediana_cfg(B16, "imbalance", bloco="E", instancia=inst, config=cfg)
        if x:
            out[p] = x
    return out


def t_max_extra(inst, p=16):
    v = var(inst)
    rs = ok(sel(linhas(str(B16)), bloco="E", instancia=inst, config=f"par_{v}_{p}t"))
    return med(num(json.loads(r["extra"]).get("t_max")) for r in rs if r["extra"])


# ---------------------------------------------------------------------------------- tabela (16 instâncias)
TABELA = ["wiki-talk 72 h", "bitcoinotc 1000 h", "bitcoinalpha 3000 h", "stackoverflow 24 h", "stackoverflow 66 h",
          "stackoverflow 72 h", "wiki-talk 144 h", "superuser 168 h", "nlwiki 1000 s", "mathoverflow 288 h",
          "askubuntu 336 h", "higgs 72 h", "email-eu 144 h", "email-eu 72 h", "collegemsg 48 h", "aml-hi-medium 720 h"]


def _p14(inst, prog, campo):
    nome, j = inst.rsplit(" ", 2)[0], inst.rsplit(" ", 2)[1]
    rs = [r for r in linhas(str(RES / "14-instancia-pesada/execucoes.csv"), C14)
          if r["instancia"] == nome and r["janela_h"] == j and r["programa"] == prog and r["status"] == "ok"]
    return med(num(r[campo]) for r in rs)


def cpu16(inst):
    if inst == "stackoverflow 72 h":
        return _p14(inst, "cpu16", "contagem_s")
    rs = [r for r in linhas(str(RES / "13-cpu16-miguel/execucoes.csv"))
          if r["instancia"] == inst and r["variante"] == var(inst) and r["aquecimento"] == "0" and r["codigo"] == "0"]
    return med(num(r["tempo_contagem_s"]) for r in rs)


def leitura16(inst):
    rs = [r for r in linhas(str(RES / "13-cpu16-miguel/execucoes.csv"))
          if r["instancia"] == inst and r["variante"] == var(inst) and r["aquecimento"] == "0" and r["codigo"] == "0"]
    return med(num(r["tempo_leitura_s"]) for r in rs)


def gpu_justo(inst):
    if inst == "stackoverflow 72 h":
        return _p14(inst, "gpu", "tempo_justo_s")
    rs = [r for r in linhas(str(RES / "12-gpu-dfs/portao.csv"))
          if r["instancia"] == inst and r["variante"] == var(inst) and r["status"] == "ok"]
    return med(num(r["tempo_gpu_justo_s"]) for r in rs)


def gpu_partes(inst):
    """(cópia, contagem) medianas do portão (16 CPUs no host)."""
    rs = [r for r in linhas(str(RES / "12-gpu-dfs/portao.csv"))
          if r["instancia"] == inst and r["variante"] == var(inst) and r["status"] == "ok"]
    return med(num(r["tempo_copia_s"]) for r in rs), med(num(r["tempo_contagem_s"]) for r in rs)


# ------------------------------------------------------------------------------------------------ IBM
def ibm_seq(inst):
    """Tempos dos sequenciais da IBM que conferem: {algoritmo: tempo}."""
    out = {}
    nome, j = inst.rsplit(" ", 2)[0], inst.rsplit(" ", 2)[1]
    t = med(num(r["tempo_s"]) for r in linhas(str(RES / "10-contagem-completa/resultados.csv"))
            if r["instancia"] == nome and r["janela_h"] == j and r["config"] == "ibm9" and r["confere"] == "sim")
    if t:
        out["2SCENT (-algo 9)"] = t
    for cfg, rot in (("ibm9_1t", "2SCENT (-algo 9)"), ("ibm10_1t", "-algo 10"), ("ibm5c_1t", "-algo 5, 1 thread")):
        rs = [r for r in ok(sel(linhas(str(B11)), instancia=inst, config=cfg)) if r["confere"] == "sim"]
        t = med(num(r["tempo_contagem_s"]) for r in rs)
        if t and rot not in out:
            out[rot] = t
    t = exp(instancia=inst, config="ibm9c_1t")  # E7: IBM corrigida
    if t:
        out["2SCENT (-algo 9)"] = t
    return out


def ibm16(inst):
    return mediana_cfg(B11, instancia=inst, config="ibm5c_16t")


def ibm_gpu(inst):
    """(tempo justo do melhor porte na GPU, terminou?)"""
    rs = [r for r in linhas(str(B16)) if r["instancia"] == inst and r["config"] in ("ibm_gpu_l1", "ibm_gpu_l32")
          and r["aquecimento"] == "0"]
    oks = {}
    for cfg in ("ibm_gpu_l1", "ibm_gpu_l32"):
        t = med(num(r["tempo_gpu_justo_s"]) for r in rs if r["config"] == cfg and r["status"] == "ok")
        if t:
            oks[cfg] = t
    if oks:
        return min(oks.values()), True
    esg = [num(r["tempo_relogio_s"]) for r in rs if r["status"] == "tempo_esgotado"]
    return (max(esg) if esg else None), False


# ----------------------------------------------------------------------------------------- contadores
def contadores(inst):
    """avanço e reverso do kdfs 1 thread na variante da tabela (bateria final)."""
    rs = [r for r in ok(linhas(str(B11))) if r["instancia"] == inst and r["programa"] == "kdfs" and r["threads"] == "1"
          and r["variante"] == var(inst) and r["k"] in ("0", "") and r["balde_s"] in ("3600", "")]
    if not rs:
        return None, None
    return num(rs[0]["avanco"]), num(rs[0]["reverso"])


def passos_ibm(inst):
    """Passos úteis do porte fiel da IBM (pares examinados), bateria 16."""
    for r in ok(sel(linhas(str(B16)), instancia=inst, config="ibm_gpu_l1")):
        e = json.loads(r["extra"]) if r["extra"] else {}
        if e.get("ibm_passos_uteis"):
            return num(e["ibm_passos_uteis"])
    return None


def totais(inst):
    for arq in (B16, B11, B17):
        for r in ok(sel(linhas(str(arq)), instancia=inst)):
            if r["total"] and r.get("k", "0") in ("0", ""):
                return int(r["total"]), int(r["maior_ciclo"])
    if inst == "stackoverflow 72 h":
        rs = [r for r in linhas(str(RES / "14-instancia-pesada/execucoes.csv"), C14) if r["janela_h"] == "72"]
        return int(rs[0]["total"]), int(rs[0]["maior_ciclo"])
    return None, None


def tempos_por_thread(config, inst):
    """Lista (por repetição) dos tempos ativos por thread, dos logs do E2."""
    out = []
    for r in exp_linhas(bloco="E2", instancia=inst, config=config):
        txt = (EXP / r["arquivo_log"]).read_text(errors="replace")
        m = re.findall(r"^Tempos por thread:(.*)$", txt, re.M)
        if m:
            out.append([float(x) for x in m[-1].split()])
    return out
