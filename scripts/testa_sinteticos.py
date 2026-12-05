"""Compara o histograma de ciclos da IBM (-algo 9) com o nosso, em grafos temporais sintéticos pequenos.

Uso:
    python3 scripts/testa_sinteticos.py [--casos 60] [--semente 1] [--so gpu|cpu]

Para cada grafo, roda a IBM (2SCENT, 1 thread) e as nossas variantes no modo completo (-k 0) e confere o
histograma inteiro, tamanho por tamanho. No modo -k K, confere a soma até K. Casos:
  - ciclo10: um único ciclo de 10 arestas (o caso que derrubava o certificado antigo);
  - anel: ciclos longos (40 a 120 arestas), para passar dos 64 do histograma em shared e dos níveis fundos;
  - aleatórios: arestas paralelas, tempos repetidos e janelas variadas;
  - paralelas: poucos vértices e muitas arestas paralelas por par (até 8 cópias, tempos repetidos), para os bundles.

Na GPU, o -modo dfs (padrão do modo completo) também roda sob estresse, por variáveis de ambiente:
orçamento de 4 passos (todo grupo vira quente e vai para a fase 2), prazos de 0 ms (despejo a cada checagem),
1 vaga só (lotes de 1 grupo quente) e filas de 2 posições na BFS reversa (varredura do bitset e limpeza total).
Com -bundles 1, CICLOS_DP_REG_MAX=4 e =1 forçam a DP pelos vetores da memória global em vez dos registradores.
CICLOS_F1=warp (um grupo por warp na fase 1) e CICLOS_TILE=16 (dois caminhos por warp na fase 2, com o orçamento
de 4 passos para que quase tudo passe pela fase 2) também rodam com e sem estresse.
A drenagem no meio da fase 1 (filas de quentes pequenas) e o avanço/dp iguais ao kdfs também são conferidos;
casos "hub" têm vértices com grau > 32 (busca 32-ária e fatiamento de faixas longas), e um anel de 300 arestas
tem que terminar como INCONCLUSIVO (código 2, sem total) na GPU, que trava em DMAX = 256.
Além do histograma, confere o R∞ (hash dos rótulos por grupo, CICLOS_CONFERE=1) contra o kdfs.
"""

import argparse
import os
import re
import random
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
IBM = Path.home() / "teste_ciclos/build/cycle"
TBB = Path.home() / "teste_ciclos/deps/tbb/lib/intel64/gcc4.8"


def histograma(saida: str) -> dict[int, int]:
    h = {}
    for linha in saida.splitlines():
        partes = [p.strip() for p in linha.split(",")]
        if len(partes) == 2 and partes[0].isdigit() and partes[1].isdigit():
            h[int(partes[0])] = int(partes[1])
    return h


def roda(cmd: list[str], timeout: int = 60, env=None, err=False) -> tuple[int, str]:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env)
        return p.returncode, (p.stdout + p.stderr if err else p.stdout)
    except subprocess.TimeoutExpired:
        return -1, ""


def campo(texto: str, nome: str) -> str | None:
    m = re.findall(rf"{nome}=(\d+)", texto)
    return m[-1] if m else None


def hash_rotulos(cmd: list[str], env_extra: dict) -> str | None:
    st, out = roda(cmd, 60, dict(os.environ, CICLOS_CONFERE="1", **env_extra), err=True)
    m = [l for l in out.splitlines() if "hash_rotulos=" in l]
    return m[-1].split("hash_rotulos=")[1].strip() if st == 0 and m else None


ESTRESSE = {"CICLOS_ORC": "4", "CICLOS_PRAZO_MS": "0", "CICLOS_ONDA_MIN_US": "0", "CICLOS_SLOTS": "1",
            "CICLOS_FCAP": "2"}
# filas de grupos quentes minúsculas: a fase 1 para no meio e a fase 2 drena várias vezes
DRENA = {"CICLOS_ORC": "4", "CICLOS_SLOTS": "1", "CICLOS_CAP_QUENTES": "4", "CICLOS_CAP_TQ": "4096",
         "CICLOS_CAP_AQ": "16384"}


def ibm(arq: str, janela: int) -> dict[int, int] | None:
    env = dict(os.environ, LD_LIBRARY_PATH=str(TBB))
    st, out = roda([str(IBM), "-f", arq, "-algo", "9", "-tws", str(janela), "-n", "1"], 60, env)
    return histograma(out) if st == 0 else None


def grava(arestas, caminho):
    with open(caminho, "w") as f:
        for u, v, t in arestas:
            f.write(f"{u} {v} {t}\n")


def ciclo10():
    ar = [(i, (i + 1) % 10, 100 + i) for i in range(10)]
    ar += [(3, 20, 150), (20, 21, 160), (21, 3, 170)]  # ruído: ciclo fora da janela do primeiro
    return ar, 50


def anel(rng):
    L = rng.randint(40, 120)
    ar = [(i, (i + 1) % L, 1000 + 10 * i) for i in range(L)]
    for _ in range(rng.randint(0, 3 * L)):  # atalhos com tempos coerentes geram ciclos de vários tamanhos
        a, b = rng.randrange(L), rng.randrange(L)
        if a != b:
            ar.append((a, b, 1000 + 10 * a + rng.randint(1, 9)))
    return ar, 10 * L + 20


def aleatorio(rng):
    n = rng.randint(4, 30)
    m = rng.randint(n, 12 * n)
    T = rng.choice([10, 50, 200, 1000])
    ar = []
    for _ in range(m):
        u, v = rng.randrange(n), rng.randrange(n)
        if u == v:
            continue
        ar.append((u, v, rng.randint(0, T)))
        if rng.random() < 0.1:
            ar.append(ar[-1])  # aresta idêntica repetida
    return ar, rng.choice([T // 10 + 1, T // 3, T])


def hub(rng):
    # vértice 0 com grau alto nos dois sentidos (> 32 na janela), mais arestas entre os outros
    n = rng.randint(20, 60)
    T = rng.choice([100, 400, 2000])
    ar = []
    for _ in range(rng.randint(40, 300)):
        v = rng.randrange(1, n)
        ar.append((0, v, rng.randint(0, T)) if rng.random() < 0.5 else (v, 0, rng.randint(0, T)))
    for _ in range(rng.randint(n, 4 * n)):
        u, v = rng.randrange(1, n), rng.randrange(1, n)
        if u != v:
            ar.append((u, v, rng.randint(0, T)))
    return ar, rng.choice([T // 8 + 1, T // 3])


def muitas_paralelas(rng):
    # bundles com 41 a 80 cópias (tempos repetidos) num triângulo: a DP passa de 32 tempos e vai pela memória
    # global em pedaços de 32 (carry entre pedaços), mesmo com o limite padrão de registradores
    T = rng.choice([200, 1000])
    ar = [(0, 1, rng.randint(0, T // 4)) for _ in range(rng.randint(1, 4))]
    ar += [(1, 2, rng.randint(0, T)) for _ in range(rng.randint(41, 80))]
    ar += [(2, 0, rng.randint(0, T)) for _ in range(rng.randint(41, 80))]
    ar += [(2, 1, rng.randint(0, T)) for _ in range(rng.randint(0, 10))]
    return ar, T


def paralelas(rng):
    n = rng.randint(3, 12)
    T = rng.choice([20, 60, 300])
    ar = []
    for _ in range(rng.randint(n, 4 * n)):
        u, v = rng.randrange(n), rng.randrange(n)
        if u == v:
            continue
        for _ in range(rng.randint(1, 8)):  # bundle com várias cópias, às vezes no mesmo tempo
            ar.append((u, v, rng.randint(0, T)))
            if rng.random() < 0.15:
                ar.append(ar[-1])
    return ar, rng.choice([T // 4 + 1, T // 2, T])


def testa_transbordo(gpu: str, cpu: str) -> int:
    """Contagens perto de 2^64 com -bundles 1 (a IBM sem bundles não terminaria): GPU igual ao kdfs.

    - dp 2^68: anel 0 → 1 → ... → 17 → 0, 16 paralelas em cada passo depois da semente (16^17 por semente);
      a DP transborda (código 4), nos registradores e, com CICLOS_DP_REG_MAX=4, na memória global.
    - hist 2^64 (shared): anel de 16 arestas, 16 paralelas em todos os passos: cada semente dá 16^15 = 2^60 e
      as 16 sementes somam 2^64 no histograma (tamanho 16 < 64).
    - hist 2^64 (global): anel de 64 arestas com 2 paralelas por passo: 2 sementes × 2^63 no tamanho 64.
    - falso positivo: 16 bundles de 16 cópias com tempos em blocos (cada caminho até o último bundle tem 2^60
      maneiras) e a volta a s entre o 1º e o 2º tempo do último bundle: total 2^60, sem transbordar, embora a soma
      de todos os tempos do último bundle passe de 2^64.
    """
    def anel(L, copias, passo, sem_copias_na_semente=True):
        ar = []
        for i in range(L):
            c = 1 if (i == 0 and sem_copias_na_semente) else copias
            ar += [(i, (i + 1) % L, passo * i + 2 * j) for j in range(c)]
        return ar

    casos = [("dp 2^68", anel(18, 16, 100), 2000, {}, 4), ("dp 2^68 global", anel(18, 16, 100), 2000,
             {"CICLOS_DP_REG_MAX": "4"}, 4),
             ("hist 2^64 shared", anel(16, 16, 100, False), 2000, {}, 4),
             ("hist 2^64 global", anel(64, 2, 10, False), 1000, {}, 4)]
    fp = [(0, 1, 0)] + [(i, i + 1, 100 * i + 2 * j) for i in range(1, 17) for j in range(16)] + [(17, 0, 1601)]
    casos += [("falso positivo", fp, 2000, {}, 0), ("falso positivo global", fp, 2000, {"CICLOS_DP_REG_MAX": "4"}, 0)]
    falhas = 0
    with tempfile.TemporaryDirectory() as tmp:
        for nome, ar, janela, extra, esperado in casos:
            arq = f"{tmp}/t.txt"
            grava(ar, arq)
            base = ["-f", arq, "-tws", str(janela), "-bundles", "1"]
            st_c, out_c = roda([cpu, "-n", "1"] + base)
            # também pela fase 2 (orçamento de 4 passos), com tile de 16 e com a fase 1 por warp
            for rot, mais in (("", {}), (" fase 2", {"CICLOS_ORC": "4"}),
                              (" fase 2 tile 16", {"CICLOS_ORC": "4", "CICLOS_TILE": "16"}),
                              (" f1 warp", {"CICLOS_F1": "warp"})):
                st_g, out_g = roda([gpu] + base, env=dict(os.environ, **extra, **mais))
                ok = st_c == esperado and st_g == esperado and histograma(out_c) == histograma(out_g)
                if esperado == 4:
                    ok = ok and "Total" not in out_g
                tot = histograma(out_g)
                print(f"transbordo {nome}{rot}: kdfs {st_c}, gpu {st_g}, total gpu {sum(tot.values()) if tot else '-'}"
                      + ("  ok" if ok else f"  FALHOU (esperado código {esperado} nos dois e histogramas iguais)"))
                falhas += not ok
    return falhas


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--casos", type=int, default=60)
    ap.add_argument("--semente", type=int, default=1)
    ap.add_argument("--so", choices=["gpu", "cpu"], default=None)
    a = ap.parse_args()
    rng = random.Random(a.semente)

    gpu, cpu = str(RAIZ / "build/ciclos_gpu"), str(RAIZ / "build/kdfs")
    variantes = []  # (rótulo, comando, ambiente extra)
    if a.so != "cpu":
        variantes += [("gpu dfs", [gpu], {}), ("gpu dfs orc 4", [gpu], {"CICLOS_ORC": "4"}),
                      ("gpu dfs estresse", [gpu], ESTRESSE),
                      ("gpu dfs sem poda", [gpu, "-poda", "0"], {}),
                      ("gpu dfs sem poda estresse", [gpu, "-poda", "0"], ESTRESSE),
                      ("gpu dfs balde 1", [gpu, "-balde", "1"], {}),
                      ("gpu dfs bundles", [gpu, "-bundles", "1"], {}),
                      ("gpu dfs bundles estresse", [gpu, "-bundles", "1"], dict(ESTRESSE, CICLOS_DP_REG_MAX="4")),
                      ("gpu dfs bundles dp global", [gpu, "-bundles", "1"], {"CICLOS_DP_REG_MAX": "1"}),
                      ("gpu dfs bundles sem poda", [gpu, "-bundles", "1", "-poda", "0"], {}),
                      ("gpu dfs f1 warp", [gpu], {"CICLOS_F1": "warp"}),
                      ("gpu dfs f1 warp estresse", [gpu], dict(ESTRESSE, CICLOS_F1="warp")),
                      ("gpu dfs bundles f1 warp", [gpu, "-bundles", "1"], {"CICLOS_F1": "warp"}),
                      ("gpu dfs drena f1 warp", [gpu], dict(DRENA, CICLOS_F1="warp")),
                      ("gpu dfs tile 16", [gpu], {"CICLOS_TILE": "16", "CICLOS_ORC": "4"}),
                      ("gpu dfs tile 16 estresse", [gpu], dict(ESTRESSE, CICLOS_TILE="16")),
                      ("gpu dfs bundles tile 16", [gpu, "-bundles", "1"], {"CICLOS_TILE": "16", "CICLOS_ORC": "4"}),
                      ("gpu dfs bundles tile 16 estresse", [gpu, "-bundles", "1"],
                       dict(ESTRESSE, CICLOS_TILE="16", CICLOS_DP_REG_MAX="4")),
                      ("gpu dfs bundles tile 16 drena f1 warp", [gpu, "-bundles", "1"],
                       dict(DRENA, CICLOS_TILE="16", CICLOS_F1="warp")),
                      ("gpu dfs auto multivaga estresse", [gpu],
                       {"CICLOS_PRAZO_MS": "0", "CICLOS_ONDA_MIN_US": "0", "CICLOS_SLOTS": "8", "CICLOS_ORC": "64"}),
                      ("gpu dfs lote 16", [gpu], {"CICLOS_LOTE_G": "16", "CICLOS_ORC": "64"}),
                      ("gpu dfs bundles lote 16 f1 warp", [gpu, "-bundles", "1"],
                       {"CICLOS_LOTE_G": "16", "CICLOS_F1": "warp", "CICLOS_PRAZO_MS": "0"}),
                      ("gpu dfs drena", [gpu], DRENA),
                      ("gpu dfs bundles drena", [gpu, "-bundles", "1"], DRENA),
                      ("gpu lb -C 10", [gpu, "-modo", "lb", "-C", "10"], {}),
                      ("gpu ingenuo", [gpu, "-modo", "ingenuo"], {})]
    if a.so != "gpu":
        variantes += [("cpu 1t", [cpu, "-n", "1"], {}), ("cpu 4t", [cpu, "-n", "4"], {}), ("cpu 8t", [cpu, "-n", "8"], {}),
                      ("cpu sem poda", [cpu, "-poda", "0"], {}),
                      ("cpu bundles 1t", [cpu, "-n", "1", "-bundles", "1"], {}),
                      ("cpu bundles 8t", [cpu, "-n", "8", "-bundles", "1"], {}),
                      ("cpu bundles sem poda", [cpu, "-n", "4", "-poda", "0", "-bundles", "1"], {})]

    casos = [("ciclo10",) + ciclo10()] + [("anel", *anel(rng)) for _ in range(3)]
    casos += [("aleatorio", *aleatorio(rng)) for _ in range(a.casos)]
    casos += [("paralelas", *paralelas(rng)) for _ in range(a.casos // 2)]
    casos += [("hub", *hub(rng)) for _ in range(a.casos // 4)]
    casos += [("muitas paralelas", *muitas_paralelas(rng)) for _ in range(max(2, a.casos // 10))]
    falhas = testados = drenou = 0
    with tempfile.TemporaryDirectory() as tmp:
        for i, (nome, ar, janela) in enumerate(casos):
            arq = f"{tmp}/g{i}.txt"
            grava(ar, arq)
            ref = ibm(arq, janela)
            if ref is None:
                print(f"{i:3d} {nome}: IBM passou do tempo, pulado")
                continue
            testados += 1
            erros = []
            # avanço e dp de referência (kdfs 1 thread, sem e com bundles)
            base = ["-f", arq, "-tws", str(janela)]
            contadores = {}
            if a.so != "cpu":
                for b in ("0", "1"):
                    st, out = roda([cpu, "-n", "1", "-bundles", b] + base, err=True)
                    contadores[b] = (campo(out, "avanco"), campo(out, "dp") if b == "1" else None)
            for rotulo, cmd, extra in variantes:
                st, out = roda(cmd + base, env=dict(os.environ, **extra), err=True)
                if st != 0 or histograma(out) != ref:
                    erros.append(f"{rotulo} (código {st})")
                elif "dfs" in rotulo and "sem poda" not in rotulo and "balde" not in rotulo:  # mesmo balde do kdfs
                    b = "1" if "bundles" in rotulo else "0"
                    av, dp = contadores[b]
                    if campo(out, "avanco") != av or (b == "1" and campo(out, "dp") != dp):
                        erros.append(f"{rotulo} (avanço/dp)")
                    m = re.findall(r"drenagens (\d+)", out)
                    if "drena" in rotulo and m and int(m[-1]) >= 2:
                        drenou += 1
            # R∞: hash dos rótulos da GPU (normal e com filas de 2 posições) igual ao do kdfs
            if a.so != "cpu":
                h_cpu = hash_rotulos([cpu, "-n", "1"] + base, {})
                for rot, extra in (("normal", {}), ("estresse", ESTRESSE), ("f1 warp", {"CICLOS_F1": "warp"}),
                                   ("f1 warp estresse", dict(ESTRESSE, CICLOS_F1="warp"))):
                    if h_cpu is None or hash_rotulos([gpu] + base, extra) != h_cpu:
                        erros.append(f"R∞ gpu {rot}")
            # modo -k: soma até k, com k abaixo do maior ciclo
            if ref and a.so != "cpu":
                k = max(2, max(ref) - 1)
                st, out = roda([gpu, "-f", arq, "-tws", str(janela), "-k", str(k)])
                esperado = {t: c for t, c in ref.items() if t <= k}
                if st != 0 or histograma(out) != esperado:
                    erros.append(f"gpu -k {k}")
            total = sum(ref.values())
            print(f"{i:3d} {nome}: {len(ar)} arestas, maior ciclo {max(ref) if ref else 0}, total {total}"
                  + (f"  FALHOU: {', '.join(erros)}" if erros else "  ok"))
            falhas += bool(erros)
    if a.so != "cpu":
        falhas += testa_transbordo(gpu, cpu)
    if a.so != "cpu":  # trava DMAX: anel de 300 arestas
        with tempfile.TemporaryDirectory() as tmp:
            arq = f"{tmp}/anel300.txt"
            grava([(i, (i + 1) % 300, 1000 + 10 * i) for i in range(300)], arq)
            for extra in ([], ["-bundles", "1"]):
                st, out = roda([gpu, "-f", arq, "-tws", "4000"] + extra)
                ok = st == 2 and "Total" not in out
                print(f"anel 300 {' '.join(extra) or '(b0)'}: código {st}" + ("  ok" if ok else "  FALHOU (esperado 2, sem total)"))
                falhas += not ok
        print(f"casos em que a fase 2 drenou 2 ou mais vezes: {drenou}")
    print(f"\n{testados} grafos testados, {falhas} com diferença")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
