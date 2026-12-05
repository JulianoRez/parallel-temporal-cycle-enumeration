"""Slide 5: por que o 2SCENT vai mal na GPU, tirado dos logs do ibm_gpu (bateria 16, blocos G e F, 1 busca por thread).
Esquerda: a busca mais longa ÷ o tempo de contagem (uma busca não se divide, então ela é um piso para o tempo).
Direita: buscas que cabem ao mesmo tempo na GPU em cada passada (a busca que estoura o estado recomeça com 8× mais
memória)."""
import re
import statistics

import dados as D
import estilo as E

BR = D.RES / "16-bateria-0010/brutos"
INST = [("collegemsg_48_h", "collegemsg"), ("email-eu_72_h", "email-eu"), ("aml-hi-medium_720_h", "aml"),
        ("wiki-talk_72_h", "wiki-talk"), ("stackoverflow_24_h", "stackoverflow"), ("higgs_72_h", "higgs"),
        ("bitcoinotc_1000_h", "bitcoinotc")]


def logs(chave):
    return sorted(BR.glob(f"[FG]_{chave}_3600_ibm_gpu_l1_r*.txt"))


def leitura(arq):
    t = arq.read_text(errors="replace")
    total = float(re.search(r"contagem: ([\d.]+) s", t).group(1))
    longa = float(re.search(r"busca mais longa ([\d.]+) s", t).group(1))
    vagas = [int(v) for v in re.findall(r"\| (\d+) vagas de", t)]
    teto = "Exit status: 3" in t
    return total, longa, vagas, teto


fig, (a1, a2) = E.figura(5.67, 1.9, ncols=2, gridspec_kw={"width_ratios": [1.1, 1]})
fr, nomes = [], []
for chave, nome in INST:
    ls = [leitura(a) for a in logs(chave)]
    f = statistics.median(l[1] / l[0] for l in ls)
    fr.append(f)
    nomes.append(nome + (" *" if ls[0][3] else ""))
ys = range(len(INST))[::-1]
a1.barh(list(ys), [f * 100 for f in fr], color=E.COR_IMPL["IBM GPU"], height=0.6)
for y, f in zip(ys, fr):
    a1.text(f * 100 + 1.5, y, E.pct(f), va="center", fontsize=7)
a1.set_yticks(list(ys), nomes)
a1.set_xlim(0, 118)
a1.set_xticks([0, 25, 50, 75, 100], ["0", "25%", "50%", "75%", "100%"])
a1.set_xlabel("busca mais longa ÷ tempo total")
a1.grid(axis="y", visible=False)
a1.tick_params(axis="y", length=0)
E.registra(longaMin=E.pct(min(fr)), longaMax=E.pct(max(fr), 1))

for chave, nome in INST:
    _, _, vagas, _ = leitura(logs(chave)[0])
    if len(vagas) < 2:
        continue
    inst = {"aml": "aml-hi-medium 720 h", "wiki-talk": "wiki-talk 72 h", "stackoverflow": "stackoverflow 24 h",
            "higgs": "higgs 72 h"}[nome]
    a2.plot(range(1, len(vagas) + 1), vagas, color=E.COR_INST[inst], marker=E.MARCA[inst], label=nome)
    if len(vagas) > 2:
        a2.annotate(f"{vagas[-1]:,}".replace(",", "."), (len(vagas), vagas[-1]), xytext=(5, 0),
                    textcoords="offset points", va="center", fontsize=7, color=E.TINTA2)
a2.set_yscale("log")
a2.set_yticks([100, 1000, 10000, 29440], ["100", "1.000", "10.000", "29.440"])
a2.set_ylim(120, 6e4)
a2.set_xticks([1, 2, 3, 4], ["1ª\n0,1 MB", "2ª\n0,7 MB", "3ª\n5,3 MB", "4ª\n42 MB"])
a2.set_xlim(0.7, 4.6)
a2.set_xlabel("passada (memória por busca)")
a2.set_ylabel("buscas simultâneas")
a2.minorticks_off()
a2.legend(fontsize=7, loc="lower left")
E.salva(fig, "f05_2scent_porque")
