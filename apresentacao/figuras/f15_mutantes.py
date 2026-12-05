"""Slide 15: teste de mutação (E5): em quantos dos 115 grafos sintéticos cada mutante foi pego. Fonte: medicoes/E5."""
import re
from pathlib import Path

import estilo as E

txt = (Path(__file__).resolve().parent.parent / "medicoes/E5/mutacao.txt").read_text()
total = int(re.search(r"grafos testados: (\d+)", txt).group(1))
mut = re.findall(r"^\s+(\S+): morto \((\d+) de \d+ grafos\)", txt, re.M)
nomes = {"tempo_nao_estrito": "tempo seguinte pode ser igual (> vira ≥)", "sem_visitado": "vértice pode repetir",
         "janela_aberta": "janela t < t0+δ (em vez de ≤)", "poda_agressiva": "poda R∞ corta um tempo a mais",
         "dp_tempo_igual": "DP dos bundles aceita tempo igual"}
mut.sort(key=lambda m: int(m[1]))
E.registra(mutGrafos=total, mutantes=len(mut), mutMin=min(int(n) for _, n in mut), mutMax=max(int(n) for _, n in mut))
fig, ax = E.figura(3.4, 1.35)
ax.barh(range(len(mut)), [int(n) for _, n in mut], color=E.COR_IMPL["CPU 16t"], height=0.6)
for i, (_, n) in enumerate(mut):
    ax.text(int(n) + 1.5, i, f"{n}", va="center", fontsize=7)
ax.set_yticks(range(len(mut)), [nomes.get(m, m) for m, _ in mut], fontsize=7)
ax.set_xlim(0, total)
ax.set_xlabel(f"grafos (de {total}) em que o histograma difere da IBM", fontsize=7.5)
ax.grid(axis="y", visible=False)
E.salva(fig, "f15_mutantes")
