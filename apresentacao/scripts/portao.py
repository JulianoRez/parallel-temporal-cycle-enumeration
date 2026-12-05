"""Portão das cópias da apresentação: histograma inteiro igual ao da IBM (-algo 9) nos grafos sintéticos.

Uso: python3 apresentacao/scripts/portao.py [--casos 60] [--semente 1] [--so rotulo1,rotulo2] [--mutacao]

Reaproveita os geradores e a chamada da IBM de R/scripts/testa_sinteticos.py (sem alterá-lo). Para cada grafo, roda
cada variante das cópias em apresentacao/build/ e compara o histograma, tamanho por tamanho. Com --mutacao, roda os
mutantes de apresentacao/build/mutantes/ e diz, para cada um, em quantos grafos o teste o pegou (um mutante "morre"
se algum histograma difere ou o programa falha).
Rode com a trava (apresentacao/scripts/livre.sh), porque usa CPU e GPU.
"""
import argparse
import os
import random
import sys
import tempfile
from pathlib import Path

R = Path.home() / "ciclos-temporais"
AP = Path(__file__).resolve().parent.parent
BUILD = AP / "build"
sys.path.insert(0, str(R / "scripts"))
import testa_sinteticos as T  # noqa: E402

ORC4 = {"CICLOS_ORC": "4"}  # todo grupo vai para a fase 2


def variantes():
    seq, par_t, par_a = str(BUILD / "sequencial_perfil"), str(BUILD / "paralelo_tempos"), str(BUILD / "paralelo_alinhado")
    onda, cont = str(BUILD / "ciclos_gpu_onda"), str(BUILD / "ciclos_gpu_contadores")
    return [
        ("seq_perfil", [seq], {}), ("seq_perfil b1", [seq, "-bundles", "1"], {}),
        ("seq_perfil sem poda", [seq, "-poda", "0"], {}), ("seq_perfil b1 balde 1", [seq, "-bundles", "1", "-balde", "1"], {}),
        ("par_tempos tasks 16t", [par_t, "-n", "16", "-modo", "tasks"], {}),
        ("par_tempos tasks 16t b1", [par_t, "-n", "16", "-modo", "tasks", "-bundles", "1"], {}),
        ("par_tempos coarse static 16t", [par_t, "-n", "16", "-modo", "coarse", "-sched", "static"], {}),
        ("par_tempos coarse guided 8t b1", [par_t, "-n", "8", "-modo", "coarse", "-sched", "guided", "-bundles", "1"], {}),
        ("par_alinhado 16t", [par_a, "-n", "16"], {}), ("par_alinhado 16t b1", [par_a, "-n", "16", "-bundles", "1"], {}),
        ("gpu_onda grid 1", [onda], dict(ORC4, CICLOS_GRID_ONDA="1")),
        ("gpu_onda grid 3 b1", [onda, "-bundles", "1"], dict(ORC4, CICLOS_GRID_ONDA="3")),
        ("gpu_onda grid 46", [onda], dict(ORC4, CICLOS_GRID_ONDA="46")),
        ("gpu_contadores", [cont], {}), ("gpu_contadores b1 orc 4", [cont, "-bundles", "1"], ORC4),
    ]


def mutantes():
    pasta = BUILD / "mutantes"
    return [(p.name, [str(p), "-bundles", "1"] if p.name.startswith("dp") else [str(p)], {})
            for p in sorted(pasta.glob("*")) if p.is_file() and os.access(p, os.X_OK)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--casos", type=int, default=60)
    ap.add_argument("--semente", type=int, default=1)
    ap.add_argument("--so", default="")
    ap.add_argument("--mutacao", action="store_true")
    a = ap.parse_args()
    rng = random.Random(a.semente)
    vs = mutantes() if a.mutacao else variantes()
    if a.so:
        vs = [v for v in vs if any(v[0].startswith(x) for x in a.so.split(","))]
    casos = [("ciclo10",) + T.ciclo10()] + [("anel", *T.anel(rng)) for _ in range(3)]
    casos += [("aleatorio", *T.aleatorio(rng)) for _ in range(a.casos)]
    casos += [("paralelas", *T.paralelas(rng)) for _ in range(a.casos // 2)]
    casos += [("hub", *T.hub(rng)) for _ in range(a.casos // 4)]
    casos += [("muitas paralelas", *T.muitas_paralelas(rng)) for _ in range(max(2, a.casos // 10))]
    pegos = {v[0]: 0 for v in vs}
    testados = 0
    with tempfile.TemporaryDirectory() as tmp:
        for i, (nome, ar, janela) in enumerate(casos):
            arq = f"{tmp}/g{i}.txt"
            T.grava(ar, arq)
            ref = T.ibm(arq, janela)
            if ref is None:
                continue
            testados += 1
            for rot, cmd, env in vs:
                st, out = T.roda(cmd + ["-f", arq, "-tws", str(janela)], 60, dict(os.environ, **env))
                h = T.histograma(out)
                if st != 0 or h != ref:
                    pegos[rot] += 1
                    if not a.mutacao:
                        print(f"FALHA {rot} no grafo {i} ({nome}): código {st}; IBM {ref}; nosso {h}")
    print(f"grafos testados: {testados}; variantes: {len(vs)}")
    for rot, n in pegos.items():
        estado = (f"morto ({n} de {testados} grafos)" if n else "SOBREVIVEU") if a.mutacao else ("ok" if n == 0 else f"{n} falhas")
        print(f"  {rot}: {estado}")
    return 0 if a.mutacao or all(n == 0 for n in pegos.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
