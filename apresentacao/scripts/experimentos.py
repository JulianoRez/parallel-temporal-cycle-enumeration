"""Experimentos da apresentação (lista em apresentacao/experimentos_pendentes.md), com o protocolo das baterias 16–18.

Uso: python3 apresentacao/scripts/experimentos.py E7,E3c,E3g,E8 [pasta]   (padrão apresentacao/medicoes/exp)

Importa R/scripts/bateria_0010.py sem modificá-lo (mesmas funções de medida, CSV, conferência e espera de máquina
ociosa) e só acrescenta:
- os binários das cópias instrumentadas, em apresentacao/build/ (código em apresentacao/src/);
- uma trava (flock em apresentacao/medicoes/.trava) segurada durante cada execução: os comandos pesados de outras medições
  (compilar, gerar figuras, LaTeX) pegam a mesma trava com apresentacao/scripts/livre.sh, então nada roda junto com
  uma medição.
Retoma de onde parou (run_id já gravado é pulado).
"""
import fcntl
import os
import sys
import time
from pathlib import Path

R = Path.home() / "ciclos-temporais"
AP = Path(__file__).resolve().parent.parent
BLOCOS = sys.argv[1].split(",") if len(sys.argv) > 1 else []
SAIDA = Path(sys.argv[2]) if len(sys.argv) > 2 else AP / "medicoes/exp"
SAIDA.mkdir(parents=True, exist_ok=True)
(SAIDA / "brutos").mkdir(exist_ok=True)
TRAVA = AP / "medicoes/.trava"

sys.argv = [sys.argv[0], "", str(SAIDA)]
sys.path.insert(0, str(R / "scripts"))
import bateria_0010 as B  # noqa: E402

BUILD = AP / "build"
B.PROG.update({
    "par_tempos": str(BUILD / "paralelo_tempos"),       # paralelo.cpp + impressão do tempo ativo por thread
    "par_alinhado": str(BUILD / "paralelo_alinhado"),   # paralelo.cpp com alignas(64) nos 3 atômicos de roda_tasks
    "seq_perfil": str(BUILD / "sequencial_perfil"),     # sequencial.cpp com rdtsc acumulado por etapa
    "gpu_onda": str(BUILD / "ciclos_gpu_onda"),         # dfs.cuh lendo CICLOS_GRID_ONDA (blocos da fase 2)
    "gpu_contadores": str(BUILD / "ciclos_gpu_contadores"),  # perfil + contadores do atomicMax da BFS reversa
})
B.GPU_PROGS |= {"gpu_onda", "gpu_contadores"}
TIPO = {"par_tempos": "par", "par_alinhado": "par", "seq_perfil": "seq", "gpu_onda": "gpu", "gpu_contadores": "gpu_perfil"}
_comando = B.comando


def comando(programa, caminho, delta, variante, args, threads, balde):
    base = TIPO.get(programa, programa)
    cmd = _comando(base, caminho, delta, variante, args, threads, balde)
    cmd[0] = B.PROG[programa]
    return cmd


B.comando = comando
_roda = B.roda


def roda(*a, **k):
    """Mesma execução, segurando a trava; solta e espera 2 s para um comando pesado de outra medição poder entrar."""
    with open(TRAVA, "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            return _roda(*a, **k)
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)
            time.sleep(2)


B.roda = roda
H = B.H
NUCLEO = ["wiki-talk 72 h", "stackoverflow 24 h", "bitcoinotc 1000 h", "higgs 72 h", "aml-hi-medium 720 h"]


def e7():
    """2SCENT (IBM corrigida, -algo 9) no collegemsg 48 h."""
    B.intercala("E7", "collegemsg 48 h", [("ibm", "ibm_corrigida", ["-algo", "9"], 1, 600, "ibm9c_1t", None)], 8)


def e3c():
    """Contenção na fila de grupos da CPU: grupos por fetch_add."""
    for nome in ("stackoverflow 24 h", "wiki-talk 72 h"):
        v = B.VAR[nome]
        cfg = [(v, "par", ["-chunk", str(c)], 16, 300, f"par_{v}_16t_chunk{c}", None) for c in (1, 4, 16, 64, 256)]
        B.intercala("E3c", nome, cfg, B.T1[nome] / 8)


def e3g():
    """Lote de grupos por atômico na fase 1 da GPU."""
    for nome in ("stackoverflow 24 h", "wiki-talk 72 h"):
        v = B.VAR[nome]
        cfg = [(v, "gpu", [], 1, 300, f"gpu_{v}_lote{c}", {"CICLOS_LOTE_G": str(c)}) for c in (1, 16)]
        B.intercala("E3g", nome, cfg, 3)


def e8():
    """Balde e poda com o binário oficial da CPU (paralelo.cpp, 16 threads)."""
    for nome in NUCLEO:
        v, (_, delta) = B.VAR[nome], B.INST[nome]
        cfg = [(v, "par", ["-balde", str(b)], 16, 600, f"par_{v}_16t_B{b}", None, b)
               for b in sorted({60, 600, 3600, 14400, 86400, delta})]
        B.intercala("E8", nome, cfg, 30, reps=3)
    for nome in ("wiki-talk 72 h", "aml-hi-medium 720 h"):
        v = B.VAR[nome]
        B.intercala("E8", nome, [(v, "par", ["-poda", "0"], 16, 120, f"par_{v}_16t_poda0", None)], 30, reps=1)


def e4a():
    """Escala da GPU na fase 1: vagas (CICLOS_SLOTS) com o modo da fase 1 fixo."""
    planos = {"stackoverflow 24 h": ("warp", (16, 32), (64, 128, 256)),
              "wiki-talk 72 h": ("warp", (16, 32), (64, 128, 256, 512)),
              "aml-hi-medium 720 h": ("bloco", (8, 16), (32, 64, 128))}
    for nome, (modo, lentos, rapidos) in planos.items():
        v = B.VAR[nome]
        env = lambda s: {"CICLOS_F1": modo, **({"CICLOS_SLOTS": str(s)} if s else {})}  # noqa: E731
        B.intercala("E4a", nome, [(v, "gpu", [], 1, 900, f"gpu_{v}_{modo}_v{s}", env(s)) for s in lentos], 100, reps=1)
        B.intercala("E4a", nome, [(v, "gpu", [], 1, 900, f"gpu_{v}_{modo}_v{s}", env(s)) for s in rapidos]
                    + [(v, "gpu", [], 1, 900, f"gpu_{v}_{modo}_vmax", env(None))], 10, reps=3)


def e4b():
    """Escala da GPU na fase 2: blocos das ondas (cópia que lê CICLOS_GRID_ONDA)."""
    for nome in ("bitcoinotc 1000 h", "higgs 72 h"):
        v = B.VAR[nome]
        cfg = [(v, "gpu_onda", [], 1, 900, f"gpu_onda_{v}_g{g}", {"CICLOS_GRID_ONDA": str(g)}) for g in (46, 92, 184)]
        cfg += [(v, "gpu_onda", [], 1, 900, f"gpu_onda_{v}_gpadrao", None), (v, "gpu", [], 1, 900, f"gpu_{v}_oficial", None)]
        B.intercala("E4b", nome, cfg, 30, reps=3)


def e2():
    """Escalonadores com 16 threads e tempo ativo por thread (cópia do paralelo.cpp)."""
    for nome in NUCLEO:
        v = B.VAR[nome]
        cfg = [(v, "par_tempos", ["-modo", "coarse", "-sched", s], 16, 900, f"par_tempos_{v}_coarse_{s}", None)
               for s in ("static", "guided", "dynamic")]
        cfg += [(v, "par_tempos", ["-modo", "tasks"], 16, 900, f"par_tempos_{v}_tasks", None),
                (v, "par", [], 16, 900, f"par_{v}_16t_oficial", None)]
        B.intercala("E2", nome, cfg, 30, reps=3)


def e1():
    """Perfil por etapa do sequencial (cópia com rdtsc), intercalado com o oficial para medir a sobrecarga."""
    for nome in NUCLEO:
        v = B.VAR[nome]
        longo = B.T1[nome] > 100
        cfg = [(v, "seq_perfil", [], 1, 900, f"seq_perfil_{v}_1t", None)]
        if not longo:
            cfg.append((v, "seq", [], 1, 900, f"seq_{v}_1t", None))
        B.intercala("E1", nome, cfg, B.T1[nome], reps=3)
        if longo:
            B.intercala("E1", nome, [(v, "seq", [], 1, 900, f"seq_{v}_1t", None)], B.T1[nome], reps=1)


def e6():
    """Contadores do atomicMax na BFS reversa da GPU (binário de perfil) e perfil da GPU no higgs."""
    for nome in NUCLEO:
        v = B.VAR[nome]
        B.roda("E6", nome, v, "gpu_contadores", [], 1, 900, 1, config=f"gpu_contadores_{v}")
    B.roda("E6", "higgs 72 h", "b1", "gpu_perfil", [], 1, 900, 1, config="gpu_perfil_b1")


def e9():
    """alignas(64) nos 3 atômicos de roda_tasks, intercalado com o oficial."""
    for nome in ("stackoverflow 24 h", "wiki-talk 72 h"):
        v = B.VAR[nome]
        B.intercala("E9", nome, [(v, "par_alinhado", [], 16, 300, f"par_alinhado_{v}_16t", None),
                                 (v, "par", [], 16, 300, f"par_{v}_16t_oficial", None)], B.T1[nome] / 8)


def e11():
    """2SCENT limpo (IBM corrigida, -algo 9, 1 thread): stackoverflow 24 h e email-eu 144 h."""
    B.roda("E11", "email-eu 144 h", "ibm", "ibm_corrigida", ["-algo", "9"], 1, 3600, 1, config="ibm9c_1t")
    B.roda("E11", "stackoverflow 24 h", "ibm", "ibm_corrigida", ["-algo", "9"], 1, 4 * 3600, 1, config="ibm9c_1t")


BLOCO = {"E7": e7, "E3c": e3c, "E3g": e3g, "E8": e8, "E4a": e4a, "E4b": e4b, "E2": e2, "E1": e1, "E6": e6, "E9": e9,
         "E11": e11}


def main():
    B.VERSAO = B.versao()
    if B.CSV.exists():
        import csv
        for r in csv.DictReader(open(B.CSV)):
            B.RESULT[r["run_id"]] = r
        B.FEITAS = set(B.RESULT)
        B.AQUECIDAS.update(r["instancia"] for r in B.RESULT.values() if r["aquecimento"] == "1")
    B.log(f"início dos experimentos {','.join(BLOCOS)} (versão {B.VERSAO}; {len(B.FEITAS)} já gravadas)")
    for b in BLOCOS:
        BLOCO[b]()
        B.log(f"experimento {b} concluído")
    B.log("experimentos concluídos")


if __name__ == "__main__":
    main()
