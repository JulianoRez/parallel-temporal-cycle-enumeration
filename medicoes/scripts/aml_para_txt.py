"""Converte *_Trans.csv do AML (lido da entrada padrão) para "origem destino timestamp", sem laços.

Cada conta vira um inteiro, identificada por banco + conta. Timestamp em segundos, UTC.
Uso: unzip -p archive.zip HI-Medium_Trans.csv | aml_para_txt.py SAIDA.txt
"""
import calendar
import sys
import time


def main():
    contas, tempos = {}, {}
    total = lacos = 0
    entrada = sys.stdin
    next(entrada)
    with open(sys.argv[1], "w") as saida:
        for linha in entrada:
            campos = linha.split(",", 5)
            carimbo = campos[0]
            segundos = tempos.get(carimbo)
            if segundos is None:
                segundos = calendar.timegm(time.strptime(carimbo, "%Y/%m/%d %H:%M"))
                tempos[carimbo] = segundos
            origem = contas.setdefault((campos[1], campos[2]), len(contas))
            destino = contas.setdefault((campos[3], campos[4]), len(contas))
            total += 1
            if origem == destino:
                lacos += 1
                continue
            saida.write(f"{origem} {destino} {segundos}\n")
    print(f"transacoes {total}, lacos {lacos}, arestas {total - lacos}, contas {len(contas)}", file=sys.stderr)


if __name__ == "__main__":
    main()
