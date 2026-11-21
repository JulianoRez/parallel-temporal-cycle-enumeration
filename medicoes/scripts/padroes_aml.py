"""Duração e tamanho dos ciclos de lavagem rotulados em *_Patterns.txt (entrada padrão)."""
import statistics
import sys
from datetime import datetime

tipos, duracoes, tamanhos = {}, [], []
tipo, datas = None, []
for linha in sys.stdin:
    if linha.startswith("BEGIN LAUNDERING ATTEMPT"):
        tipo = linha.split("-", 1)[1].split(":")[0].strip()
        tipos[tipo] = tipos.get(tipo, 0) + 1
        datas = []
    elif linha.startswith("END LAUNDERING ATTEMPT"):
        if tipo == "CYCLE" and datas:
            duracoes.append((max(datas) - min(datas)).total_seconds() / 3600)
            tamanhos.append(len(datas))
        tipo = None
    elif tipo:
        datas.append(datetime.strptime(linha.split(",", 1)[0], "%Y/%m/%d %H:%M"))
print("tipos:", tipos)
if duracoes:
    duracoes.sort()
    n = len(duracoes)
    print(f"ciclos {n}: duracao em horas: mediana {statistics.median(duracoes):.1f}, p90 {duracoes[int(n * .9)]:.1f}, p99 {duracoes[int(n * .99)]:.1f}, maxima {duracoes[-1]:.1f}")
    print(f"tamanho: mediana {statistics.median(tamanhos)}, maximo {max(tamanhos)}")
