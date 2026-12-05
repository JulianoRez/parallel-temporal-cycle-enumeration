"""Converte events.parquet do TGB para linhas "origem destino timestamp", sem laços.

Uso: parquet_para_txt.py ENTRADA.parquet SAIDA.txt
Procura as colunas de origem, destino e tempo pelo nome e grava timestamps em segundos.
"""
import sys

import pyarrow.parquet as pq

ORIGENS = ("src", "source", "src_id", "src_node", "u", "from")
DESTINOS = ("dst", "destination", "dst_id", "dst_node", "target", "v", "to")
TEMPOS = ("time", "ts", "timestamp", "t", "datetime", "event_ts")


def coluna(nomes, candidatos, papel):
    minusculos = {n.lower(): n for n in nomes}
    for candidato in candidatos:
        if candidato in minusculos:
            return minusculos[candidato]
    for nome in nomes:
        if any(candidato in nome.lower() for candidato in candidatos if len(candidato) > 2):
            return nome
    sys.exit(f"coluna de {papel} nao encontrada em {nomes}")


def main():
    arquivo = pq.ParquetFile(sys.argv[1])
    nomes = arquivo.schema_arrow.names
    origem = coluna(nomes, ORIGENS, "origem")
    destino = coluna(nomes, DESTINOS, "destino")
    tempo = coluna(nomes, TEMPOS, "tempo")
    print("colunas:", nomes, "usadas:", origem, destino, tempo, file=sys.stderr)
    with open(sys.argv[2], "w") as saida:
        for lote in arquivo.iter_batches(batch_size=1_000_000, columns=[origem, destino, tempo]):
            dados = lote.to_pydict()
            for u, v, t in zip(dados[origem], dados[destino], dados[tempo]):
                if u is None or v is None or t is None or u == v:
                    continue
                segundos = int(t.timestamp()) if hasattr(t, "timestamp") else int(t)
                saida.write(f"{u} {v} {segundos}\n")


if __name__ == "__main__":
    main()
