"""Delta debugging: encolhe um grafo em que a contagem com bundles difere da IBM, mantendo a diferença.
Uso: python3 scripts/encolhe.py entrada.txt janela_s saida.txt

Foi assim que a diferença do collegemsg (dias 40 a 43, janela de 40 h = 144000 s) virou o grafo de 91
arestas que expôs o overflow de 32 bits da IBM (o resultado está em
medicoes/resultados/11-bateria-final/grafo_minimo_91.txt).
"""
import os
import subprocess
import sys
import tempfile

IBM = os.path.expanduser("~/teste_ciclos/build/cycle")
KDFS = "/home/juliano/ciclos-temporais/build/kdfs"
ENV = dict(os.environ, LD_LIBRARY_PATH=os.path.expanduser("~/teste_ciclos/deps/tbb/lib/intel64/gcc4.8"))
TMP = os.path.join(tempfile.gettempdir(), "encolhe_tmp.txt")


def total(cmd):
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=20, env=ENV).stdout
    except subprocess.TimeoutExpired:
        return None
    for linha in out.splitlines():
        if linha.startswith("Total,"):
            return int(linha.split(",")[1])
    return None


def difere(arestas, janela):
    with open(TMP, "w") as f:
        f.writelines(arestas)
    a = total([IBM, "-f", TMP, "-algo", "5", "-tws", str(janela), "-n", "4"])
    b = total([KDFS, "-f", TMP, "-tws", str(janela), "-n", "4", "-bundles", "1"])
    return a is not None and b is not None and a != b


def main():
    entrada, janela, saida = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    arestas = open(entrada).readlines()
    assert difere(arestas, janela), "a entrada não reproduz a diferença"
    n = 2
    while len(arestas) >= 2:
        tam = max(1, len(arestas) // n)
        removeu = False
        for i in range(0, len(arestas), tam):
            resto = arestas[:i] + arestas[i + tam:]
            if resto and difere(resto, janela):
                arestas = resto
                n = max(n - 1, 2)
                removeu = True
                print(f"{len(arestas)} arestas", flush=True)
                break
        if not removeu:
            if tam == 1:
                break
            n = min(len(arestas), n * 2)
    open(saida, "w").writelines(arestas)
    print(f"mínimo: {len(arestas)} arestas em {saida}")


if __name__ == "__main__":
    main()
