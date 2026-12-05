"""Bateria de análise: base sequencial justa, GPU (reps + perfil), IBM na GPU limpa,
escalabilidade 1..16 do paralelo.cpp e curvas de tempo × δ.

Uso:
    python3 scripts/bateria_0010.py [blocos] [saida]
    blocos: letras em ordem, padrão "ADGEFC" (A base 1t, D GPU, G IBM na GPU rápida, E escalabilidade,
            F IBM na GPU restante, C tempo × δ); saída padrão medicoes/resultados/16-bateria-0010
    Segunda parte: python3 scripts/bateria_0010.py PQBS medicoes/resultados/17-bateria-p2
            P ablações da GPU (fase 1 bloco/warp/auto, orçamento de passos), Q bundles (b0 × b1) e poda desligada,
            B tamanho do balde da R∞, S perf stat na CPU (precisa de kernel.perf_event_paranoid <= 2)
    Remedição só da GPU (as baterias 16 e 17 prenderam a GPU a um núcleo):
        BATERIA_SO_GPU='^(wiki-talk|stackoverflow (12|24|36|48) h|aml)' \
            python3 scripts/bateria_0010.py CQB medicoes/resultados/18-gpu-16cpus
            com BATERIA_SO_GPU (expressão regular sobre o nome da instância), só roda a GPU nessas instâncias,
            com os mesmos blocos, configurações e repetições; o aquecimento também é na GPU
    Estratégias de paralelismo na CPU (para o artigo; refaz na 7800X3D a comparação que o Miguel mediu no
    Ryzen 5 3600 com medicoes/scripts/bench_*.sh do repositório):
        python3 scripts/bateria_0010.py M medicoes/resultados/19-estrategias-cpu
        python3 scripts/resumo_estrategias.py
    Com o perf stat junto (bloco S depois do M; antes, sudo sysctl -w kernel.perf_event_paranoid=2):
        python3 scripts/bateria_0010.py MS medicoes/resultados/19-estrategias-cpu
            M: 14 estratégias do paralelo.cpp (static, dynamic, guided, LPT, sementes, híbrido raso, tarefas com
            lote 1/16/64) com 8 e 16 threads nas 7 instâncias da base (sem o nlwiki); LPT com 1 thread no wiki-talk
            72 h e no stackoverflow 24 h (localidade); diagnóstico da fronteira de caminhos (-modo frontier_stats).
    Escala por estratégia e cache misses do LPT (pedido do Miguel em 02/12, para o slide 11):
        python3 scripts/bateria_0010.py XL medicoes/resultados/19-estrategias-cpu
            X: static (bloco), guided (1), dynamic (256) e LPT com 1, 2 e 4 threads no bitcoinotc 1000 h (8 e 16 vêm
            do bloco M; dynamic (1) e tarefas têm a curva inteira no bloco E da bateria 16).
            L: perf stat de dynamic (1), LPT e tarefas com 1 e 16 threads no wiki-talk 72 h e no stackoverflow 24 h
            (precisa de kernel.perf_event_paranoid <= 2; senão o bloco é pulado).
    Com BATERIA_SO_INST (expressão regular sobre o nome da instância), só roda as instâncias que casam (vale para
    qualquer bloco; útil para testar um bloco no collegemsg antes da bateria de verdade).

Mesmo protocolo e mesmo formato de CSV da bateria final (scripts/bateria_final.py): repetições pela
regra (< 30 s → 5; até 10 min → 3; acima → 1), aquecimento descartado na primeira vez que uma instância curta é
usada, repetições intercaladas entre configurações, taskset com os núcleos físicos primeiro (0..7, depois os irmãos
SMT 8..15), máquina ociosa antes de cada execução. Retoma de onde parou (run_id já gravado é pulado).
"""

import csv
import hashlib
import json
import os
import re
import signal
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
BLOCOS = sys.argv[1] if len(sys.argv) > 1 else "ADGEFC"
SAIDA = Path(sys.argv[2]) if len(sys.argv) > 2 else RAIZ / "medicoes/resultados/16-bateria-0010"
DADOS = Path(os.environ.get("DADOS", Path.home() / "teste_ciclos/dados"))
TBB = str(Path.home() / "teste_ciclos/deps/tbb/lib/intel64/gcc4.8")
PROG = {
    "kdfs": str(RAIZ / "build/kdfs"),
    "seq": str(RAIZ / "build/sequencial_repo"),          # src/cpu/sequencial.cpp do repositório (main)
    "par": str(RAIZ / "build/paralelo_miguel"),          # src/cpu/paralelo.cpp do repositório (main), corrigido
    "gpu": str(RAIZ / "build/ciclos_gpu"),               # DFS por warp (dfs.cuh)
    "gpu_perfil": str(RAIZ / "build/ciclos_gpu_perfil"),  # o mesmo com -DDFS_PERFIL (só diagnóstico)
    "ibm_gpu": str(RAIZ / "build/ibm_gpu"),              # -algo 4 da IBM portado para a GPU
    "ibm_corrigida": str(RAIZ / "build/ibm-corrigida/b/cycle"),
}
GPU_PROGS = {"gpu", "gpu_perfil", "ibm_gpu"}
OUTRAS = r"[r]un_all.sh|[r]un_experiments.py|[p]rofile_scaling.py|[a]udit_naive.py|[r]un_synthetic.py"
CSV = SAIDA / "execucoes.csv"
SO_GPU = os.environ.get("BATERIA_SO_GPU", "")
SO_INST = os.environ.get("BATERIA_SO_INST", "")
LOG = SAIDA / "bateria.log"
CAMPOS = ["run_id", "inicio", "bloco", "instancia", "arquivo", "delta_s", "delta_h", "balde_s", "k", "programa",
          "variante", "config", "threads", "lista_cpus", "repeticao", "aquecimento", "status", "limite_s",
          "tempo_leitura_s", "tempo_copia_gpu_s", "tempo_contagem_s", "tempo_gpu_justo_s", "tempo_relogio_s",
          "pico_ram_mb", "pico_vram_gb", "total", "hash_hist", "total_ref", "fonte_ref", "confere", "maior_ciclo",
          "prof_max", "avanco", "reverso", "tarefas", "dp", "imbalance", "tarefas_doadas", "visitas", "extra",
          "uso_cpu_ini_pct", "carga_ini", "carga_fim", "governador", "versao", "comando", "arquivo_log"]

H = 3600
INST = {
    "wiki-talk 1 h": ("wiki-talk-temporal.txt", 1 * H), "wiki-talk 12 h": ("wiki-talk-temporal.txt", 12 * H),
    "wiki-talk 24 h": ("wiki-talk-temporal.txt", 24 * H), "wiki-talk 72 h": ("wiki-talk-temporal.txt", 72 * H),
    "wiki-talk 144 h": ("wiki-talk-temporal.txt", 144 * H),
    "bitcoinotc 1000 h": ("bitcoinotc.txt", 1000 * H), "bitcoinalpha 3000 h": ("bitcoinalpha.txt", 3000 * H),
    "bitcoinotc 500 h": ("bitcoinotc.txt", 500 * H),
    "stackoverflow 12 h": ("stackoverflow.txt", 12 * H), "stackoverflow 24 h": ("stackoverflow.txt", 24 * H),
    "stackoverflow 36 h": ("stackoverflow.txt", 36 * H), "stackoverflow 48 h": ("stackoverflow.txt", 48 * H),
    "stackoverflow 66 h": ("stackoverflow.txt", 66 * H), "stackoverflow 72 h": ("stackoverflow.txt", 72 * H),
    "aml-hi-medium 720 h": ("aml-hi-medium.txt", 720 * H), "nlwiki 1000 s": ("nlwiki.txt", 1000),
    "higgs 72 h": ("higgs.txt", 72 * H), "email-eu 72 h": ("email-eu.txt", 72 * H),
    "email-eu 144 h": ("email-eu.txt", 144 * H), "collegemsg 48 h": ("collegemsg.txt", 48 * H),
}
REF = {
    "wiki-talk 1 h": (1024678, "IBM"), "wiki-talk 12 h": (2061369, "IBM"), "wiki-talk 24 h": (2951536, "IBM"),
    "wiki-talk 72 h": (227846710, "IBM"), "wiki-talk 144 h": (4064100721077, "IBM corrigida"),
    "bitcoinotc 1000 h": (1165283683, "IBM"), "bitcoinalpha 3000 h": (4422919194, "IBM"),
    "bitcoinotc 500 h": (3462859, "IBM"), "stackoverflow 12 h": (12648288, "IBM"), "stackoverflow 24 h": (115234480, "IBM"),
    "stackoverflow 66 h": (445349793658337, "nossos programas (1, 8, 16 threads e GPU)"),
    "stackoverflow 72 h": (3122227603105423, "nossos programas (16 threads e GPU)"),
    "aml-hi-medium 720 h": (1267117, "IBM"), "nlwiki 1000 s": (30593507052, "IBM"),
    "higgs 72 h": (191505387878, "IBM"), "email-eu 72 h": (8134666410, "IBM"),
    "email-eu 144 h": (63061113608280, "IBM corrigida"), "collegemsg 48 h": (5829164242025, "IBM corrigida"),
}
# tempo estimado (s) da melhor sequencial na variante usada, para escolher repetições e limites
T1 = {"collegemsg 48 h": 1.0, "email-eu 72 h": 4.5, "wiki-talk 72 h": 9.4, "aml-hi-medium 720 h": 36,
      "stackoverflow 24 h": 48, "higgs 72 h": 136, "bitcoinotc 1000 h": 173, "nlwiki 1000 s": 980,
      "wiki-talk 1 h": 0.3, "wiki-talk 12 h": 0.6, "wiki-talk 24 h": 1.1, "stackoverflow 12 h": 15,
      "stackoverflow 36 h": 300, "stackoverflow 48 h": 900, "email-eu 144 h": 356, "stackoverflow 66 h": 4570,
      "wiki-talk 144 h": 433, "bitcoinalpha 3000 h": 349, "bitcoinotc 500 h": 0.5}
VAR = {"wiki-talk 72 h": "b1", "stackoverflow 24 h": "b1", "aml-hi-medium 720 h": "b1", "bitcoinotc 1000 h": "b0",
       "higgs 72 h": "b1", "collegemsg 48 h": "b1", "email-eu 72 h": "b1", "nlwiki 1000 s": "b1",
       "email-eu 144 h": "b1", "bitcoinalpha 3000 h": "b0", "bitcoinotc 500 h": "b0", "wiki-talk 1 h": "b1",
       "wiki-talk 12 h": "b1"}


def log(msg):
    linha = f"{datetime.now():%d/%m %H:%M:%S} {msg}"
    print(linha, flush=True)
    with open(LOG, "a") as f:
        f.write(linha + "\n")


def versao():
    h = hashlib.sha256()
    for p in ["src/grafo.hpp", "src/cpu/kdfs.cpp", "src/gpu/ciclos.cu", "src/gpu/dfs.cuh", "src/gpu/ibm_gpu.cu",
              "scripts/bateria_0010.py", "build/ibm-corrigida/src/CycleEnumeration.cpp"]:
        h.update((RAIZ / p).read_bytes())
    for p in ["build/sequencial_repo", "build/paralelo_miguel"]:
        h.update((RAIZ / p).read_bytes())
    return h.hexdigest()[:12]


VERSAO = None


def cpus(p):
    lista = list(range(min(p, 8))) + list(range(8, 8 + max(0, p - 8)))
    return ",".join(map(str, lista))


def uso_cpu(amostra=1.5):
    def le():
        v = list(map(int, open("/proc/stat").readline().split()[1:]))
        return sum(v), v[3] + v[4]
    t0, o0 = le()
    time.sleep(amostra)
    t1, o1 = le()
    return 100.0 * (1 - (o1 - o0) / max(1, t1 - t0))


def espera_maquina():
    while subprocess.run(["pgrep", "-f", OUTRAS], capture_output=True).returncode == 0:
        log("outra medição rodando: esperando 60 s")
        time.sleep(60)
    # outra medição nossa (o sequencial de 72 h usa só 1 de 16 threads e passaria no teste de uso)
    avisou = False
    while subprocess.run(["pgrep", "-f", r"[s]equencial_repo|[p]aralelo_miguel|[b]uild/kdfs|[c]iclos_gpu|"
                          r"[b]uild/ibm_gpu|[m]ede_pesada|[c]ycle -f"], capture_output=True).returncode == 0:
        if not avisou:
            log("outra medição rodando: esperando terminar")
            avisou = True
        time.sleep(60)
    for tentativa in range(40):
        u = uso_cpu()
        if u < 8.0:
            return u
        if tentativa == 0:
            log(f"CPU em uso ({u:.0f}%): esperando ficar ociosa")
        time.sleep(15)
    return u


FEITAS = set()
RESULT = {}


def extrai(texto):
    def b(p):
        m = re.findall(p, texto, re.M)
        return m[-1] if m else ""
    hist = re.findall(r"^(\d+), (\d+)$", texto, re.M)
    totais = re.findall(r"^Total, (\d+)$", texto, re.M)
    ram = b(r"Maximum resident set size \(kbytes\): (\d+)")
    extra = {k: v for k, v in {
        "fase1_s": b(r"fase 1 ([0-9.]+) s"), "fase2_s": b(r"fase 2 ([0-9.]+) s"),
        "lanes_pct": b(r"lanes ativas ([0-9.]+)%"), "ocio_f1_pct": b(r"ociosidade ([0-9.]+)%"),
        "quentes": b(r"grupos quentes (\d+)"), "ondas": b(r"ondas (\d+)"),
        "preparacao": b(r"^Preparação: (.*)$"),
        "passadas": b(r"passadas (\d+)"), "refeitas": b(r"refeitas (\d+)"),
        "max_vertices_busca": b(r"até (\d+) vértices"), "max_pares_busca": b(r"vértices, (\d+) pares"),
        "busca_mais_longa_s": b(r"busca mais longa ([0-9.]+) s"),
        "s_abaixo_50pct": b(r"([0-9.]+) s com menos de 50%"), "s_abaixo_10pct": b(r"([0-9.]+) s com menos de 10%"),
        "vagas_passada1": b(r"Passada 1: \d+ arestas iniciais \| (\d+) vagas"),
        "mb_por_vaga_passada1": b(r"Passada 1: .* vagas de ([0-9.]+) MB"),
        "t_max": b(r"t_max=([0-9.]+)"), "t_avg": b(r"t_avg=([0-9.]+)"), "t_min": b(r"t_min=([0-9.]+)"),
        "lb_groups": b(r"lb_groups=(\d+)"), "lb_max_f2": b(r"lb_max_f2=(\d+)"),
        "fronteira_mb_max": max((float(m) for m in re.findall(r"^\d+, \d+, \d+, \d+, ([0-9.]+), \w+$", texto,
                                                              re.M)), default=""),
        "ibm_passos": b(r"\| passos (\d+) \(úteis"), "ibm_passos_uteis": b(r"\(úteis (\d+)\)"),
    }.items() if v}
    # perf stat -x, (bloco S): "valor,unidade,evento,..." em stderr
    for val, ev in re.findall(r"^(\d+|<not supported>|<not counted>),[^,\n]*,([A-Za-z0-9_.\-]+)(?::u)?,", texto, re.M):
        extra[f"perf_{ev}"] = val
    return {
        "total": totais[-1] if totais else "",
        "hash_hist": hashlib.sha256("\n".join(f"{a},{c}" for a, c in hist).encode()).hexdigest()[:16] if hist else "",
        "maior_ciclo": hist[-1][0] if hist else "",
        "tempo_leitura_s": b(r"^Leitura: ([0-9.]+)") or b(r"Tempo leitura: ([0-9.]+)") or b(r"Graph read time time: ([0-9.]+)"),
        "tempo_copia_gpu_s": b(r"copia para a GPU: ([0-9.]+)"),
        "tempo_contagem_s": b(r"^Contagem: ([0-9.]+)") or b(r"\| contagem: ([0-9.]+)") or b(r"^Total time: ([0-9.]+)"),
        "pico_ram_mb": f"{int(ram) / 1024:.0f}" if ram else "",
        "pico_vram_gb": b(r"Memória da GPU em uso: ([0-9.]+) GB"),
        "prof_max": b(r"prof_max=(\d+)"), "avanco": b(r"avanco=(\d+)") or b(r"avanço: (\d+)"),
        "reverso": b(r"reverso=(\d+)"), "tarefas": b(r"tarefas=(\d+)"), "dp": b(r"dp=(\d+)"),
        "imbalance": b(r"imbalance=([0-9.]+)"), "tarefas_doadas": b(r"tarefas_doadas=(\d+)"),
        "visitas": b(r"Vertex visits: (\d+)"), "extra": json.dumps(extra, ensure_ascii=False) if extra else "",
    }


def comando(programa, caminho, delta, variante, args, threads, balde):
    cmd = [PROG[programa], "-f", caminho, "-tws", str(delta)]
    if programa in ("kdfs", "gpu", "gpu_perfil") and balde != 3600:
        cmd += ["-balde", str(balde)]
    if variante == "b1" and programa in ("kdfs", "seq", "par", "gpu", "gpu_perfil"):
        cmd += ["-bundles", "1"]
    cmd += [str(a) for a in args]
    if programa in ("kdfs", "par", "ibm_corrigida"):
        cmd += ["-n", str(threads)]
    return cmd


def roda(bloco, nome, variante, programa, args, threads, limite, rep=1, aquec=False, balde=3600, config=None,
         env_extra=None, prefixo=None):
    if SO_GPU and (programa not in GPU_PROGS or not re.search(SO_GPU, nome)):
        return None
    if SO_INST and not re.search(SO_INST, nome):
        return None
    arquivo, delta = INST[nome]
    config = config or f"{programa}_{variante}_{threads}t"
    run_id = f"{bloco}|{nome}|{balde}|{config}|r{rep}{'|aq' if aquec else ''}"
    if run_id in FEITAS:
        return RESULT.get(run_id)
    caminho = arquivo if arquivo.startswith("/") else str(DADOS / arquivo)
    cmd = comando(programa, caminho, delta, variante, args, threads, balde)
    # a GPU usa a CPU inteira: a preparação no host (compactação, grupos) roda com OpenMP, como no portão (12),
    # que rodou sem taskset; preso a um núcleo, a cópia do stackoverflow 24 h ia de 0,59 s para 1,09 s
    # (baterias 16 e 17; a contagem não muda)
    lista = cpus(16) if programa in GPU_PROGS else cpus(threads)
    env = dict(os.environ, LD_LIBRARY_PATH=TBB, OMP_PLACES="threads", OMP_PROC_BIND="close", **(env_extra or {}))
    uso = espera_maquina()
    c0 = open("/proc/loadavg").read().split()[0]
    gov = Path("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor")
    governador = gov.read_text().strip() if gov.exists() else ""
    log_arq = SAIDA / "brutos" / (re.sub(r"[^A-Za-z0-9_.-]+", "_", run_id) + ".txt")
    inicio = datetime.now()
    t0 = time.time()
    p = subprocess.Popen(["/usr/bin/time", "-v"] + (prefixo or []) + ["taskset", "-c", lista] + cmd, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True, env=env, start_new_session=True)
    try:
        texto, _ = p.communicate(timeout=limite)
        rc = p.returncode
        status = {0: "ok", 2: "inconclusivo", 3: "tempo_esgotado", 4: "transbordou", 5: "memoria"}.get(rc, f"erro{rc}")
        for c, s in ((2, "inconclusivo"), (3, "tempo_esgotado"), (4, "transbordou"), (5, "memoria")):
            if f"Command exited with non-zero status {c}" in texto:
                status = s
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        texto, _ = p.communicate()
        status = "tempo_esgotado"
    relogio = time.time() - t0
    log_arq.write_text(" ".join((prefixo or []) + cmd) + f"\n# cpus {lista} env {env_extra or {}}\n\n" + (texto or ""))
    r = extrai(texto or "")
    if status != "ok":
        r = {k: v for k, v in r.items() if k in ("extra", "visitas")}
    ref = REF.get(nome)
    linha = {c: "" for c in CAMPOS}
    linha.update({
        "run_id": run_id, "inicio": f"{inicio:%d/%m %H:%M:%S}", "bloco": bloco, "instancia": nome,
        "arquivo": Path(arquivo).name, "delta_s": delta, "delta_h": round(delta / H, 3), "balde_s": balde,
        "k": 0, "programa": programa, "variante": variante, "config": config, "threads": threads,
        "lista_cpus": lista, "repeticao": rep, "aquecimento": int(aquec), "status": status, "limite_s": limite,
        "tempo_relogio_s": f"{relogio:.3f}", "total_ref": ref[0] if ref else "", "fonte_ref": ref[1] if ref else "",
        "uso_cpu_ini_pct": f"{uso:.1f}", "carga_ini": c0, "carga_fim": open("/proc/loadavg").read().split()[0],
        "governador": governador, "versao": VERSAO,
        "comando": " ".join(f"{k}={v}" for k, v in (env_extra or {}).items()) + (" " if env_extra else "")
                   + " ".join((prefixo or []) + cmd),
        "arquivo_log": str(log_arq.relative_to(SAIDA)), **r,
    })
    if r.get("tempo_copia_gpu_s") and r.get("tempo_contagem_s"):
        linha["tempo_gpu_justo_s"] = f"{float(r['tempo_copia_gpu_s']) + float(r['tempo_contagem_s']):.3f}"
    if linha["total"] and ref:
        linha["confere"] = "sim" if str(ref[0]) == linha["total"] else "nao"
    elif linha["total"]:
        linha["confere"] = "sem_ref"
    novo = not CSV.exists()
    with open(CSV, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CAMPOS)
        if novo:
            w.writeheader()
        w.writerow(linha)
    FEITAS.add(run_id)
    RESULT[run_id] = linha
    t = linha["tempo_gpu_justo_s"] or linha["tempo_contagem_s"] or (f">{limite}" if status != "ok" else "—")
    log(f"{bloco} {nome} {config} r{rep}{' (aquecimento)' if aquec else ''}: {status} {t} s"
        f" total={linha['total']} confere={linha['confere']}")
    return linha


def tempo(linha):
    try:
        if not linha or linha["status"] != "ok":
            return None
        return float(linha["tempo_gpu_justo_s"] or linha["tempo_contagem_s"])
    except (KeyError, ValueError):
        return None


def reps_para(t):
    return 5 if t < 30 else 3 if t <= 600 else 1


AQUECIDAS = set()


def aquece(bloco, nome):
    """Aquecimento descartado (paralelo, 16 threads) na primeira vez que uma instância curta é usada."""
    if nome in AQUECIDAS or T1.get(nome, 999) > 600:
        return
    AQUECIDAS.add(nome)
    if SO_GPU:
        roda(bloco, nome, VAR.get(nome, "b1"), "gpu", [], 1, limite=900, aquec=True)
    else:
        roda(bloco, nome, VAR.get(nome, "b1"), "par", [], 16, limite=900, aquec=True)


def intercala(bloco, nome, configs, t_est, reps=None):
    """configs: lista de (variante, programa, args, threads, limite, config, env[, balde[, prefixo]]).
    Repetições intercaladas; uma configuração que falha (teto, erro) não repete."""
    n = reps or reps_para(t_est)
    aquece(bloco, nome)
    esgotou = set()
    for rep in range(1, n + 1):
        for c in configs:
            v, prog, args, th, lim, cfg, env = c[:7]
            balde = c[7] if len(c) > 7 else 3600
            prefixo = c[8] if len(c) > 8 else None
            if cfg in esgotou:
                continue
            l = roda(bloco, nome, v, prog, args, th, lim, rep, config=cfg, env_extra=env, balde=balde,
                     prefixo=prefixo)
            if not l or l["status"] != "ok":
                esgotou.add(cfg)


# ------------------------------------------------------------------------------------------------------ blocos

BASE = ["collegemsg 48 h", "email-eu 72 h", "wiki-talk 72 h", "aml-hi-medium 720 h", "stackoverflow 24 h",
        "higgs 72 h", "bitcoinotc 1000 h", "nlwiki 1000 s"]


def bloco_a():
    """Item 1: base sequencial justa no núcleo 0 (sequencial.cpp, paralelo.cpp -n 1, kdfs -n 1), mesma variante."""
    for nome in BASE:
        v, t = VAR[nome], T1[nome]
        lim = max(300, int(4 * t))
        intercala("A", nome, [(v, "seq", [], 1, lim, f"seq_{v}_1t", None),
                              (v, "par", [], 1, lim, f"par_{v}_1t", None),
                              (v, "kdfs", [], 1, lim, f"kdfs_{v}_1t", None)], t)
    # nlwiki com 16 threads: o paralelo.cpp perde ~12% para o kdfs; -chunk 1 testa se o lote de 16 é a causa
    intercala("A", "nlwiki 1000 s", [("b1", "par", [], 16, 900, "par_b1_16t", None),
                                     ("b1", "kdfs", [], 16, 900, "kdfs_b1_16t", None),
                                     ("b1", "par", ["-chunk", "1"], 16, 900, "par_chunk1_b1_16t", None)], 120)


def bloco_d():
    """Item 4: +2 repetições da GPU no stackoverflow 66 h; uma passagem com -DDFS_PERFIL em 7 grafos."""
    for rep in (2, 3):
        roda("D", "stackoverflow 66 h", "b1", "gpu", [], 1, 1800, rep, config="gpu_b1")
    for nome, v in (("wiki-talk 72 h", "b1"), ("bitcoinotc 1000 h", "b0"), ("stackoverflow 24 h", "b1"),
                    ("aml-hi-medium 720 h", "b1"), ("nlwiki 1000 s", "b1"), ("email-eu 144 h", "b1"),
                    ("stackoverflow 66 h", "b1")):
        roda("D", nome, v, "gpu_perfil", [], 1, 1800, 1, config=f"gpu_perfil_{v}")


IBM_RAPIDAS = ["collegemsg 48 h", "email-eu 72 h", "aml-hi-medium 720 h", "wiki-talk 72 h"]
IBM_GPU_EST = {"collegemsg 48 h": 3, "email-eu 72 h": 7, "aml-hi-medium 720 h": 7, "wiki-talk 72 h": 126,
               "bitcoinotc 1000 h": 900, "higgs 72 h": 900, "stackoverflow 24 h": 900}


def bloco_g():
    """Item 3, parte rápida: IBM na GPU (uma busca por thread e por warp) e IBM -algo 4 (CPU, 16 threads)."""
    for nome in IBM_RAPIDAS:
        t = IBM_GPU_EST[nome]
        intercala("G", nome, [("ibm", "ibm_gpu", ["-lanes", "1", "-limite", "1800"], 1, 2100, "ibm_gpu_l1", None),
                              ("ibm", "ibm_gpu", ["-lanes", "32", "-limite", "900"], 1, 1200, "ibm_gpu_l32", None),
                              ("ibm", "ibm_corrigida", ["-algo", "4"], 16, 900, "ibm4c_16t", None)], t)


def bloco_f():
    """Item 3, resto: IBM na GPU (uma busca por thread) com teto de 30 min em instâncias maiores."""
    for nome in ("bitcoinotc 1000 h", "higgs 72 h", "stackoverflow 24 h"):
        intercala("F", nome, [("ibm", "ibm_gpu", ["-lanes", "1", "-limite", "1800"], 1, 2100, "ibm_gpu_l1", None)],
                  IBM_GPU_EST[nome])


ESCALA = ["wiki-talk 72 h", "stackoverflow 24 h", "aml-hi-medium 720 h", "bitcoinotc 1000 h", "higgs 72 h"]


def bloco_e():
    """Item 2: escalabilidade forte p = 1..16 do paralelo.cpp (-modo tasks); coarse e kdfs em pontos-chave."""
    for nome in ESCALA:
        v, t = VAR[nome], T1[nome]
        configs = [(v, "par", [], p, max(300, int(4 * t / min(p, 8) + 120)), f"par_{v}_{p}t", None)
                   for p in range(1, 17)]
        intercala("E", nome, configs, t, reps=3)
    chave = (1, 2, 4, 6, 8, 12, 16)
    for nome in ("bitcoinotc 1000 h", "wiki-talk 72 h"):
        v, t = VAR[nome], T1[nome]
        configs = [(v, "par", ["-modo", "coarse", "-sched", "dynamic"], p, max(300, int(6 * t / min(p, 8) + 120)),
                    f"par_coarse_{v}_{p}t", None) for p in chave]
        if nome == "wiki-talk 72 h":
            configs += [(v, "kdfs", [], p, max(300, int(4 * t / min(p, 8) + 120)), f"kdfs_{v}_{p}t", None)
                        for p in chave]
        intercala("E", nome, configs, t, reps=3)


def bloco_c():
    """Item 5: tempo × δ (pontos que faltam). Nosso seq (sequencial.cpp), 16 threads e GPU, com bundles; IBM -algo 5
    com 16 threads (teto de 30 min) e 2SCENT (-algo 9, teto de 30 min) só nos pequenos."""
    for nome in ("wiki-talk 1 h", "wiki-talk 12 h", "wiki-talk 24 h", "stackoverflow 12 h", "stackoverflow 36 h",
                 "stackoverflow 48 h"):
        t = T1[nome]
        nossos = [("b1", "seq", [], 1, max(600, int(8 * t)), "seq_b1_1t", None),
                  ("b1", "par", [], 16, max(300, int(2 * t)), "par_b1_16t", None),
                  ("b1", "gpu", [], 1, max(300, int(2 * t)), "gpu_b1", None)]
        intercala("C", nome, nossos, t)
        ibm = [("ibm", "ibm_corrigida", ["-algo", "5"], 16, 1800, "ibm5c_16t", None)]
        if nome in ("wiki-talk 1 h", "wiki-talk 12 h", "wiki-talk 24 h", "stackoverflow 12 h"):
            ibm.append(("ibm", "ibm_corrigida", ["-algo", "9"], 1, 1800, "ibm9c_1t", None))
        if nome != "stackoverflow 48 h":  # 48 h só confirmaria "> 30 min" depois do 36 h
            intercala("C", nome, ibm, 60 if "wiki" in nome else 700, reps=1 if "stackoverflow" in nome else None)


# ------------------------------------------------------------------------------------------------- P2 (domingo)

GPU_ABL = ["wiki-talk 72 h", "stackoverflow 24 h", "aml-hi-medium 720 h", "bitcoinotc 1000 h", "nlwiki 1000 s",
           "email-eu 144 h", "higgs 72 h"]
T_GPU = {"wiki-talk 72 h": 0.7, "stackoverflow 24 h": 2.1, "aml-hi-medium 720 h": 6.7, "bitcoinotc 1000 h": 9.6,
         "nlwiki 1000 s": 47, "email-eu 144 h": 12, "higgs 72 h": 4.3}
ORC_INF = "1000000000"


def bloco_p():
    """P2, ablações da GPU: fase 1 por bloco, por warp ou automática (CICLOS_F1); sem orçamento de passos
    (CICLOS_ORC enorme: só o prazo do lançamento despeja grupos para a fase 2); e o mesmo com prazo de 1 s, quase
    sem fase 2. O prazo não pode sumir: com o monitor ligado na RTX 4070, o watchdog do driver mata kernels longos."""
    for nome in GPU_ABL:
        v, t = VAR[nome], T_GPU[nome]
        lim = max(300, int(10 * t))
        configs = [(v, "gpu", [], 1, lim, f"gpu_{v}_f1auto", None),
                   (v, "gpu", [], 1, lim, f"gpu_{v}_f1bloco", {"CICLOS_F1": "bloco"}),
                   (v, "gpu", [], 1, lim, f"gpu_{v}_f1warp", {"CICLOS_F1": "warp"}),
                   (v, "gpu", [], 1, max(600, int(20 * t)), f"gpu_{v}_orcinf", {"CICLOS_ORC": ORC_INF}),
                   (v, "gpu", [], 1, max(600, int(20 * t)), f"gpu_{v}_orcinf_prazo1s",
                    {"CICLOS_ORC": ORC_INF, "CICLOS_PRAZO_MS": "1000"})]
        intercala("P", nome, configs, t)


def bloco_q():
    """P2: bundles (b0 × b1) no paralelo.cpp com 16 threads e na GPU, inclusive o custo dos bundles nos bitcoins;
    e a poda desligada (-poda 0) contra a ligada em 3 grafos pequenos, com teto de 5 min."""
    for nome in ("wiki-talk 72 h", "stackoverflow 24 h", "aml-hi-medium 720 h", "higgs 72 h", "email-eu 72 h",
                 "bitcoinotc 1000 h", "bitcoinalpha 3000 h"):
        t16 = max(T1[nome] / 8, 1)
        configs = [(v, prog, [], th, 600, f"{prog}_{v}_{th}t", None)
                   for v in ("b0", "b1") for prog, th in (("par", 16), ("gpu", 1))]
        intercala("Q", nome, configs, t16, reps=3 if t16 > 5 else None)
    for nome in ("wiki-talk 1 h", "wiki-talk 12 h", "bitcoinotc 500 h"):
        v = VAR[nome]
        configs = [(v, "kdfs", [], 16, 300, f"kdfs_{v}_16t_poda1", None),
                   (v, "kdfs", ["-poda", "0"], 16, 300, f"kdfs_{v}_16t_poda0", None),
                   (v, "gpu", [], 1, 300, f"gpu_{v}_poda1", None),
                   (v, "gpu", ["-poda", "0"], 1, 300, f"gpu_{v}_poda0", None)]
        intercala("Q", nome, configs, 5, reps=3)


def bloco_b():
    """P2: tamanho do balde da R∞ (grupos por s e por janela de B segundos de t0). Balde pequeno: R∞ mais justo e
    mais BFS reversas; balde grande: menos BFS e poda mais frouxa. Os contadores (avanço, reverso) saem de cada
    execução; o kdfs e a GPU fazem o mesmo trabalho com qualquer número de threads."""
    for nome in ("aml-hi-medium 720 h", "stackoverflow 24 h", "wiki-talk 72 h", "bitcoinotc 1000 h"):
        v, (_, delta) = VAR[nome], INST[nome]
        baldes = sorted({60, 600, 3600, 14400, 86400, delta})
        configs = []
        for B in baldes:
            configs += [(v, "kdfs", [], 16, 600, f"kdfs_{v}_16t_B{B}", None, B),
                        (v, "gpu", [], 1, 600, f"gpu_{v}_B{B}", None, B)]
        intercala("B", nome, configs, max(T1[nome] / 8, T_GPU[nome]), reps=3)


PERF_EV = "cycles:u,instructions:u,cache-references:u,cache-misses:u,L1-dcache-load-misses:u,branch-misses:u"


def bloco_s():
    """P2: perf stat (só modo usuário) no paralelo.cpp com 1, 8 e 16 threads: IPC e falhas de cache, para explicar
    por que o SMT rende 1,06× no aml e 1,42× no bitcoinotc."""
    paranoid = int(Path("/proc/sys/kernel/perf_event_paranoid").read_text())
    if paranoid > 2:
        log(f"S: perf indisponível (kernel.perf_event_paranoid = {paranoid}); para liberar até reiniciar: "
            "sudo sysctl -w kernel.perf_event_paranoid=2. Bloco pulado.")
        return
    perf = ["perf", "stat", "-x,", "-e", PERF_EV]
    for nome, ps in (("aml-hi-medium 720 h", (1, 8, 16)), ("wiki-talk 72 h", (1, 8, 16)),
                     ("stackoverflow 24 h", (1, 8, 16)),
                     ("bitcoinotc 1000 h", (1, 8, 16)), ("higgs 72 h", (1, 8, 16)), ("nlwiki 1000 s", (8, 16))):
        v, t = VAR[nome], T1[nome]
        configs = [(v, "par", [], p, max(300, int(3 * t / min(p, 8) + 120)), f"par_{v}_{p}t_perf", None, 3600, perf)
                   for p in ps]
        intercala("S", nome, configs, t, reps=1)


# estratégias do paralelo.cpp, como em medicoes/scripts/bench_schedules.sh e bench_openmp.sh do Miguel
# (lá com 6 e 12 threads; aqui 8 = só núcleos físicos e 16 = com SMT)
ESTRATEGIAS = [
    ("static_bloco", ["-modo", "coarse", "-sched", "static", "-chunk", "0"]),
    ("static_64", ["-modo", "coarse", "-sched", "static", "-chunk", "64"]),
    ("dynamic_1", ["-modo", "coarse", "-sched", "dynamic", "-chunk", "1"]),
    ("dynamic_16", ["-modo", "coarse", "-sched", "dynamic", "-chunk", "16"]),
    ("dynamic_64", ["-modo", "coarse", "-sched", "dynamic", "-chunk", "64"]),
    ("dynamic_256", ["-modo", "coarse", "-sched", "dynamic", "-chunk", "256"]),
    ("guided_1", ["-modo", "coarse", "-sched", "guided", "-chunk", "1"]),
    ("guided_16", ["-modo", "coarse", "-sched", "guided", "-chunk", "16"]),
    ("lpt", ["-modo", "lpt"]),                                      # dynamic 1, grupos ordenados por grau
    ("sementes", ["-modo", "seeds", "-sched", "dynamic", "-chunk", "16"]),
    ("hibrido_lb", ["-modo", "hybrid_lb"]),
    ("tarefas_1", ["-modo", "tasks", "-chunk", "1"]),
    ("tarefas_16", ["-modo", "tasks", "-chunk", "16"]),             # padrão do paralelo.cpp
    ("tarefas_64", ["-modo", "tasks", "-chunk", "64"]),
]
ESTRAT_INST = ["collegemsg 48 h", "email-eu 72 h", "wiki-talk 72 h", "aml-hi-medium 720 h", "stackoverflow 24 h",
               "higgs 72 h", "bitcoinotc 1000 h"]


def bloco_m():
    """Artigo: as estratégias de paralelismo na CPU numa máquina só. Limite folgado (2,5 × T1) porque static e guided
    podem ficar perto de 1 thread nos grafos desbalanceados; uma configuração que estoura não repete."""
    for nome in ESTRAT_INST:
        v, t = VAR[nome], T1[nome]
        lim = max(300, int(2.5 * t + 120))
        configs = [(v, "par", args, p, lim, f"par_{rot}_{v}_{p}t", None)
                   for p in (16, 8) for rot, args in ESTRATEGIAS]
        intercala("M", nome, configs, t)
    # LPT embaralha a ordem CSR dos grupos: com 1 thread mede só a perda de localidade
    for nome in ("wiki-talk 72 h", "stackoverflow 24 h"):
        v, t = VAR[nome], T1[nome]
        configs = [(v, "par", args, 1, max(300, int(3 * t + 120)), f"par_{rot}_{v}_1t", None)
                   for rot, args in ESTRATEGIAS if rot in ("dynamic_1", "lpt", "tarefas_16")]
        intercala("M", nome, configs, t)
    # fronteira de caminhos estilo Gunrock nos 2 grupos mais pesados (diagnóstico de memória, sem contagem)
    for nome in ("wiki-talk 72 h", "bitcoinotc 1000 h", "stackoverflow 24 h"):
        v, t = VAR[nome], T1[nome]
        configs = [(v, "par", ["-modo", "frontier_stats"], 1, 900, f"par_fronteira_{v}_1t", None)]
        intercala("M", nome, configs, t, reps=1)


def bloco_x():
    """Escala de cada estratégia no bitcoinotc 1000 h: p = 4 e 2 com as repetições da regra, p = 1 com uma só
    (com 1 thread, as estratégias de grupos inteiros diferem só na ordem; o LPT, pela localidade)."""
    nome, args = "bitcoinotc 1000 h", dict(ESTRATEGIAS)
    v, t = VAR[nome], T1[nome]
    rots = ("static_bloco", "guided_1", "dynamic_256", "lpt")
    configs = [(v, "par", args[r], p, max(300, int(2.5 * t + 120)), f"par_{r}_{v}_{p}t", None)
               for p in (4, 2) for r in rots]
    intercala("X", nome, configs, t)
    configs = [(v, "par", args[r], 1, max(400, int(3 * t + 120)), f"par_{r}_{v}_1t", None) for r in rots]
    intercala("X", nome, configs, t, reps=1)


def bloco_l():
    """Cache misses do LPT: perf stat (só modo usuário) com a ordem CSR (dynamic 1, tarefas) e a ordem por grau."""
    paranoid = int(Path("/proc/sys/kernel/perf_event_paranoid").read_text())
    if paranoid > 2:
        log(f"L: perf indisponível (kernel.perf_event_paranoid = {paranoid}); para liberar até reiniciar: "
            "sudo sysctl -w kernel.perf_event_paranoid=2. Bloco pulado.")
        return
    perf, args = ["perf", "stat", "-x,", "-e", PERF_EV], dict(ESTRATEGIAS)
    for nome in ("wiki-talk 72 h", "stackoverflow 24 h"):
        v, t = VAR[nome], T1[nome]
        configs = [(v, "par", args[r], p, max(300, int(3 * t / min(p, 8) + 120)), f"par_{r}_{v}_{p}t_perf", None,
                    3600, perf) for p in (1, 16) for r in ("dynamic_1", "lpt", "tarefas_16")]
        intercala("L", nome, configs, t, reps=1)


def main():
    global VERSAO, FEITAS
    (SAIDA / "brutos").mkdir(parents=True, exist_ok=True)
    VERSAO = versao()
    if CSV.exists():
        for r in csv.DictReader(open(CSV)):
            RESULT[r["run_id"]] = r
        FEITAS = set(RESULT)
        AQUECIDAS.update(r["instancia"] for r in RESULT.values() if r["aquecimento"] == "1")
    log(f"início (versão {VERSAO}; blocos {BLOCOS}; {len(FEITAS)} execuções já gravadas"
        + (f"; só GPU em /{SO_GPU}/" if SO_GPU else "") + ")")
    for b in BLOCOS:
        {"A": bloco_a, "D": bloco_d, "G": bloco_g, "E": bloco_e, "F": bloco_f, "C": bloco_c,
         "P": bloco_p, "Q": bloco_q, "B": bloco_b, "S": bloco_s, "M": bloco_m, "X": bloco_x, "L": bloco_l}[b]()
        log(f"bloco {b} concluído")
    log("bateria concluída")


if __name__ == "__main__":
    main()
