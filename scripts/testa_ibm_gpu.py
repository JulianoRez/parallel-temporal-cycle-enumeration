"""Confere o porte da IBM para a GPU (build/ibm_gpu) contra a IBM -algo 9 em grafos sintéticos.

Uso: python3 scripts/testa_ibm_gpu.py [--casos 60] [--semente 1]

Usa os mesmos geradores de scripts/testa_sinteticos.py. Para cada grafo compara o histograma inteiro e as
"Vertex visits" (o porte é fiel ao cycles2scentBundled, então visita os mesmos vértices que a IBM). Variantes:
padrão; tabelas mínimas (-H 16 -P 16, força estouro e passadas extras); fatias curtíssimas (a busca é retomada
entre lançamentos); poucas vagas; uma vaga por warp.
"""
import argparse
import importlib.util
import os
import random
import re
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("ts", RAIZ / "scripts/testa_sinteticos.py")
ts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ts)

GPU = str(RAIZ / "build/ibm_gpu")
VARIANTES = [("padrão", []), ("tabelas mínimas", ["-H", "16", "-P", "16"]),
             ("fatias curtas", ["-fatia", "0.02", "-vagas", "5"]), ("vaga por warp", ["-lanes", "32"]),
             ("tabelas mínimas, 3 vagas, fatias curtas", ["-H", "16", "-P", "16", "-vagas", "3", "-fatia", "0.02"])]


def visitas(texto):
    m = re.findall(r"Vertex visits: (\d+)", texto)
    return int(m[-1]) if m else None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--casos", type=int, default=60)
    ap.add_argument("--semente", type=int, default=1)
    a = ap.parse_args()
    rng = random.Random(a.semente)
    casos = [("ciclo10",) + ts.ciclo10()] + [("anel", *ts.anel(rng)) for _ in range(3)]
    casos += [("aleatorio", *ts.aleatorio(rng)) for _ in range(a.casos)]
    casos += [("paralelas", *ts.paralelas(rng)) for _ in range(a.casos // 2)]
    casos += [("hub", *ts.hub(rng)) for _ in range(a.casos // 4)]
    casos += [("muitas paralelas", *ts.muitas_paralelas(rng)) for _ in range(max(2, a.casos // 10))]
    env_ibm = dict(os.environ, LD_LIBRARY_PATH=str(ts.TBB))
    falhas = testados = 0
    with tempfile.TemporaryDirectory() as tmp:
        for i, (nome, ar, janela) in enumerate(casos):
            arq = f"{tmp}/g{i}.txt"
            ts.grava(ar, arq)
            p = subprocess.run([str(ts.IBM), "-f", arq, "-algo", "9", "-tws", str(janela), "-n", "1"],
                               capture_output=True, text=True, timeout=60, env=env_ibm)
            if p.returncode != 0:
                print(f"{i} {nome}: IBM falhou, pulado")
                continue
            ref, vref = ts.histograma(p.stdout), visitas(p.stdout)
            for rot, extra in VARIANTES:
                q = subprocess.run([GPU, "-f", arq, "-tws", str(janela)] + extra, capture_output=True, text=True,
                                   timeout=120)
                h, v = ts.histograma(q.stdout), visitas(q.stderr)
                testados += 1
                if q.returncode != 0 or h != ref or v != vref:
                    falhas += 1
                    print(f"FALHOU {i} {nome} janela {janela} [{rot}]: código {q.returncode}, total "
                          f"{sum(h.values()) if h else None} × {sum(ref.values())}, visitas {v} × {vref}"
                          + ("" if h == ref else f"\n  ibm {sorted(ref.items())}\n  gpu {sorted(h.items()) if h else h}")
                          + ("\n  " + q.stderr.strip().splitlines()[-1] if q.returncode else ""))
    print(f"{testados} execuções, {falhas} falhas ({len(casos)} grafos × {len(VARIANTES)} variantes)")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
