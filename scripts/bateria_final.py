"""Bateria final de medições: triagem da instância-vitrine e blocos A a F.

Uso:
    python3 scripts/bateria_final.py [saida]     (padrão: medicoes/resultados/11-bateria-final)

Retoma de onde parou: execuções já gravadas em execucoes.csv (com status final) são puladas. A escolha da
vitrine fica em estado.json. No fim, gera a planilha (scripts/planilha_final.py).

Regras:
- S_par(p) = T(nosso 1t) / T(nosso p), sempre dentro da mesma variante; S_alg = T(2SCENT) / T(nosso 1t).
- Repetições: < 30 s → 5; 30 s a 10 min → 3; > 10 min → 1 (vitrine com 16 threads: 3). Um aquecimento
  descartado na primeira vez que uma instância curta é usada. Curvas com repetições intercaladas.
- Afinidade: taskset com os núcleos físicos primeiro (0..7, depois os irmãos SMT 8..15); OMP_PLACES=threads e
  OMP_PROC_BIND=close no kdfs.
- Antes de cada execução: nenhum processo do TP2 e CPU ociosa (menos de 8% de uso numa amostra de 1,5 s).
- Vitrine: o melhor sequencial validado, min(-bundles 0, -bundles 1), com T(16 threads) entre 5 e 30 min.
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
SAIDA = Path(sys.argv[1]) if len(sys.argv) > 1 else RAIZ / "medicoes/resultados/11-bateria-final"
DADOS = Path(os.environ.get("DADOS", Path.home() / "teste_ciclos/dados"))
TBB = str(Path.home() / "teste_ciclos/deps/tbb/lib/intel64/gcc4.8")
PROG = {
    "kdfs": str(RAIZ / "build/kdfs"),
    "gpu": str(RAIZ / "build/ciclos_gpu"),
    "ibm": str(Path.home() / "teste_ciclos/build/cycle"),
    "ibm_corrigida": str(RAIZ / "build/ibm-corrigida/b/cycle"),
}
TP2 = r"[r]un_all.sh|[r]un_experiments.py|[p]rofile_scaling.py|[a]udit_naive.py|[r]un_synthetic.py"
CSV = SAIDA / "execucoes.csv"
ESTADO = SAIDA / "estado.json"
LOG = SAIDA / "bateria.log"
CAMPOS = ["run_id", "inicio", "bloco", "instancia", "arquivo", "delta_s", "delta_h", "balde_s", "k", "programa",
          "variante", "config", "threads", "lista_cpus", "repeticao", "aquecimento", "status", "limite_s",
          "tempo_leitura_s", "tempo_copia_gpu_s", "tempo_contagem_s", "tempo_gpu_justo_s", "tempo_relogio_s",
          "pico_ram_mb", "pico_vram_gb", "total", "hash_hist", "total_ref", "fonte_ref", "confere", "maior_ciclo",
          "prof_max", "avanco", "reverso", "tarefas", "dp", "gpu_pedacos", "gpu_lotes", "gpu_lotes_sem_poda",
          "gpu_max_rodadas_rev", "uso_cpu_ini_pct", "carga_ini", "carga_fim", "governador", "versao", "comando",
          "arquivo_log"]

H = 3600
# instâncias: nome → (arquivo, janela em s)
INST = {
    "wiki-talk 1 h": ("wiki-talk-temporal.txt", 1 * H), "wiki-talk 12 h": ("wiki-talk-temporal.txt", 12 * H),
    "wiki-talk 24 h": ("wiki-talk-temporal.txt", 24 * H), "wiki-talk 72 h": ("wiki-talk-temporal.txt", 72 * H),
    "wiki-talk 144 h": ("wiki-talk-temporal.txt", 144 * H),
    "bitcoinotc 1000 h": ("bitcoinotc.txt", 1000 * H), "bitcoinalpha 3000 h": ("bitcoinalpha.txt", 3000 * H),
    "stackoverflow 12 h": ("stackoverflow.txt", 12 * H), "stackoverflow 24 h": ("stackoverflow.txt", 24 * H),
    "stackoverflow 66 h": ("stackoverflow.txt", 66 * H),
    "aml-hi-medium 720 h": ("aml-hi-medium.txt", 720 * H),
    "mathoverflow 288 h": ("mathoverflow.txt", 288 * H), "nlwiki 1000 s": ("nlwiki.txt", 1000),
    "nlwiki 2000 s": ("nlwiki.txt", 2000), "superuser 168 h": ("superuser.txt", 168 * H),
    "superuser 336 h": ("superuser.txt", 336 * H), "askubuntu 336 h": ("askubuntu.txt", 336 * H),
    "higgs 72 h": ("higgs.txt", 72 * H), "email-eu 72 h": ("email-eu.txt", 72 * H),
    "email-eu 144 h": ("email-eu.txt", 144 * H), "collegemsg 48 h": ("collegemsg.txt", 48 * H),
    "tgb-coin 24 h": ("tgb-coin.txt", 24 * H),
    "wiki-talk 288 h": ("wiki-talk-temporal.txt", 288 * H), "mathoverflow 576 h": ("mathoverflow.txt", 576 * H),
    "askubuntu 672 h": ("askubuntu.txt", 672 * H), "stackoverflow 96 h": ("stackoverflow.txt", 96 * H),
    "grafo mínimo 91 arestas": (str(SAIDA / "grafo_minimo_91.txt"), 144000),
}
# referências: (total, fonte). "IBM" sujeita ao overflow de 32 bits onde há muitas paralelas.
REF = {
    "wiki-talk 1 h": (1024678, "IBM"), "wiki-talk 12 h": (2061369, "IBM"), "wiki-talk 24 h": (2951536, "IBM"),
    "wiki-talk 72 h": (227846710, "IBM"), "wiki-talk 144 h": (4064100721077, "IBM corrigida (a original, 4.055.510.786.485, transbordava)"),
    "bitcoinotc 1000 h": (1165283683, "IBM"), "bitcoinalpha 3000 h": (4422919194, "IBM"),
    "stackoverflow 12 h": (12648288, "IBM"), "stackoverflow 24 h": (115234480, "IBM"),
    "aml-hi-medium 720 h": (1267117, "IBM"),
    "mathoverflow 288 h": (41656990982, "IBM (verificar overflow)"),
    "nlwiki 1000 s": (30593507052, "IBM (verificar overflow)"),
    "superuser 168 h": (95348226796, "IBM (verificar overflow)"),
    "askubuntu 336 h": (209926935102, "IBM (verificar overflow)"),
    "higgs 72 h": (191505387878, "IBM (verificar overflow)"),
    "email-eu 72 h": (8134666410, "IBM"),
    "email-eu 144 h": (63061113608280, "IBM corrigida (a original, 17.646.129.420.376, transbordava)"),
    "collegemsg 48 h": (5829164242025, "IBM corrigida"),
    "grafo mínimo 91 arestas": (2162160000, "Python independente"),
}
REF_K = {("wiki-talk 72 h", 8): 22548950, ("wiki-talk 72 h", 10): 47458527, ("wiki-talk 72 h", 12): 85687910}


def log(msg):
    linha = f"{datetime.now():%d/%m %H:%M:%S} {msg}"
    print(linha, flush=True)
    with open(LOG, "a") as f:
        f.write(linha + "\n")


def versao():
    h = hashlib.sha256()
    for p in ["src/grafo.hpp", "src/cpu/kdfs.cpp", "src/gpu/ciclos.cu", "Makefile", "scripts/bateria_final.py",
              "build/ibm-corrigida/src/CycleEnumeration.cpp"]:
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
    while subprocess.run(["pgrep", "-f", TP2], capture_output=True).returncode == 0:
        log("TP2 medindo: esperando 60 s")
        time.sleep(60)
    for tentativa in range(40):  # até ~10 min
        u = uso_cpu()
        if u < 8.0:
            return u
        if tentativa == 0:
            log(f"CPU em uso ({u:.0f}%): esperando ficar ociosa")
        time.sleep(15)
    return u


def ja_feitas():
    feitas = set()
    if CSV.exists():
        for r in csv.DictReader(open(CSV)):
            feitas.add(r["run_id"])
    return feitas


FEITAS = set()
RESULT = {}  # run_id → linha (para decisões adaptativas, também das execuções retomadas)


def extrai(texto):
    def b(p, grupo=1):
        m = re.findall(p, texto, re.M)
        return m[-1] if m else ""
    hist = re.findall(r"^(\d+), (\d+)$", texto, re.M)
    totais = re.findall(r"^Total, (\d+)$", texto, re.M)
    ram = b(r"Maximum resident set size \(kbytes\): (\d+)")
    return {
        "total": totais[-1] if totais else "",
        "hash_hist": hashlib.sha256("\n".join(f"{a},{c}" for a, c in hist).encode()).hexdigest()[:16] if hist else "",
        "maior_ciclo": hist[-1][0] if hist else "",
        "tempo_leitura_s": b(r"^Leitura: ([0-9.]+)") or b(r"Tempo leitura: ([0-9.]+)") or b(r"Graph read time time: ([0-9.]+)"),
        "tempo_copia_gpu_s": b(r"copia para a GPU: ([0-9.]+)"),
        "tempo_contagem_s": b(r"Contagem: ([0-9.]+)") or b(r"\| contagem: ([0-9.]+)") or b(r"^Total time: ([0-9.]+)"),
        "pico_ram_mb": f"{int(ram) / 1024:.0f}" if ram else "",
        "pico_vram_gb": b(r"Memória da GPU em uso: ([0-9.]+) GB"),
        "prof_max": b(r"prof_max=(\d+)") or b(r"maior profundidade com caminho vivo (\d+)"),
        "avanco": b(r"avanco=(\d+)") or b(r"avanço: (\d+)"),
        "reverso": b(r"reverso=(\d+)") or b(r"arestas no reverso (\d+)"),
        "tarefas": b(r"tarefas=(\d+)"), "dp": b(r"dp=(\d+)"),
        "gpu_pedacos": b(r"pedaços: (\d+)"), "gpu_lotes": b(r"\| lotes: (\d+)"),
        "gpu_lotes_sem_poda": b(r"lotes sem poda (\d+)"),
        "gpu_max_rodadas_rev": b(r"rodadas da BFS reversa (\d+)"),
    }


def roda(bloco, nome, variante, programa, args, threads, limite, rep=1, aquec=False, balde=3600, k=0, config=None):
    """Uma execução. Devolve a linha gravada (ou a já existente, ao retomar)."""
    arquivo, delta = INST[nome]
    config = config or f"{variante}_{threads}t"
    run_id = f"{bloco}|{nome}|{balde}|{k}|{config}|r{rep}{'|aq' if aquec else ''}"
    if run_id in FEITAS:
        return RESULT.get(run_id)
    caminho = arquivo if arquivo.startswith("/") else str(DADOS / arquivo)
    cmd = [PROG[programa], "-f", caminho, "-tws", str(delta)]
    if programa in ("kdfs", "gpu"):
        cmd += ["-balde", str(balde)]
        if k:
            cmd += ["-k", str(k)]
    cmd += [str(a) for a in args]
    if programa != "gpu":
        cmd += ["-n", str(threads)]
    lista = cpus(threads) if programa != "gpu" else "0"
    env = dict(os.environ, LD_LIBRARY_PATH=TBB, OMP_PLACES="threads", OMP_PROC_BIND="close")
    uso = espera_maquina()
    c0 = open("/proc/loadavg").read().split()[0]
    gov = Path("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor")
    governador = gov.read_text().strip() if gov.exists() else ""
    log_arq = SAIDA / "brutos" / (re.sub(r"[^A-Za-z0-9_.-]+", "_", run_id) + ".txt")
    inicio = datetime.now()
    t0 = time.time()
    p = subprocess.Popen(["/usr/bin/time", "-v", "taskset", "-c", lista] + cmd, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True, env=env, start_new_session=True)
    try:
        texto, _ = p.communicate(timeout=limite)
        rc = p.returncode
        status = {0: "ok", 2: "inconclusivo", 4: "transbordou"}.get(rc, f"erro{rc}")
        if "Command exited with non-zero status 2" in texto:
            status = "inconclusivo"
        if "Command exited with non-zero status 4" in texto:
            status = "transbordou"
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        texto, _ = p.communicate()
        status = "tempo_esgotado"
    relogio = time.time() - t0
    log_arq.write_text(" ".join(cmd) + f"\n# cpus {lista}\n\n" + (texto or ""))
    r = extrai(texto or "") if status == "ok" else {}
    ref = REF.get(nome) if not k else ((REF_K[(nome, k)], "IBM, soma até k") if (nome, k) in REF_K else None)
    linha = {c: "" for c in CAMPOS}
    linha.update({
        "run_id": run_id, "inicio": f"{inicio:%d/%m %H:%M:%S}", "bloco": bloco, "instancia": nome,
        "arquivo": Path(arquivo).name, "delta_s": delta, "delta_h": round(delta / H, 3),
        "balde_s": balde if programa in ("kdfs", "gpu") else "", "k": k, "programa": programa,
        "variante": variante, "config": config, "threads": threads, "lista_cpus": lista, "repeticao": rep,
        "aquecimento": int(aquec), "status": status, "limite_s": limite, "tempo_relogio_s": f"{relogio:.3f}",
        "total_ref": ref[0] if ref else "", "fonte_ref": ref[1] if ref else "", "uso_cpu_ini_pct": f"{uso:.1f}",
        "carga_ini": c0, "carga_fim": open("/proc/loadavg").read().split()[0], "governador": governador,
        "versao": VERSAO, "comando": " ".join(cmd), "arquivo_log": str(log_arq.relative_to(SAIDA)), **r,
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
    t = linha["tempo_contagem_s"] or f">{limite}"
    log(f"{bloco} {nome} {config} r{rep}{' (aquecimento)' if aquec else ''}: {status} {t} s"
        f" total={linha['total']} confere={linha['confere']}")
    return linha


def tempo(linha):
    try:
        return float(linha["tempo_contagem_s"]) if linha and linha["status"] == "ok" else None
    except (KeyError, ValueError):
        return None


def reps_para(t):
    return 5 if t < 30 else 3 if t <= 600 else 1


AQUECIDAS = set()


def aquece(bloco, nome, t_est, balde=3600):
    """Um aquecimento descartado (kdfs, 16 threads) na primeira vez que uma instância curta (< 60 s) é usada:
    carrega o arquivo no cache de páginas e tira a CPU do repouso."""
    if nome in AQUECIDAS or t_est > 60:
        return
    AQUECIDAS.add(nome)
    roda(bloco, nome, "b0", "kdfs", [], 16, limite=600, aquec=True, balde=balde)


def serie(bloco, nome, variante, programa, args, threads, t_est, limite=None, reps=None, balde=3600, k=0, config=None):
    """Repetições de uma configuração (o número sai da regra, a partir do tempo estimado)."""
    n = reps or reps_para(t_est)
    limite = limite or max(300, int(6 * t_est))
    aquece(bloco, nome, t_est, balde)
    out = []
    for rep in range(1, n + 1):
        l = roda(bloco, nome, variante, programa, args, threads, limite, rep, balde=balde, k=k, config=config)
        out.append(l)
        if l and l["status"] == "tempo_esgotado":
            break
    return out


def var_args(v):
    return {"b0": [], "b1": ["-bundles", "1"], "b0_grosso": ["-fino", "0"]}[v]


# ------------------------------------------------------------------------------------------------- triagem

def triagem():
    est = json.loads(ESTADO.read_text()) if ESTADO.exists() else {}
    if "vitrines" in est:
        log(f"triagem já feita: vitrines {est['vitrines']}")
        return est
    t16 = {}  # nome → {"b1": t ou None, "b0": t ou None, "balde": b}

    def mede(nome, v, limite, balde, passe="T"):
        l = roda(passe, nome, v, "kdfs", var_args(v), 16, limite, balde=balde)
        return tempo(l)

    # balde do nlwiki 1000 s (janela menor que 1 h): medido, não por fórmula
    melhor_balde = {}
    tb = {}
    for b in (3600, 1000, 300):
        tb[b] = mede("nlwiki 1000 s", "b1", 600, b)
    validos = {b: t for b, t in tb.items() if t is not None}
    melhor_balde["nlwiki 1000 s"] = min(validos, key=validos.get) if validos else 3600
    melhor_balde["nlwiki 2000 s"] = melhor_balde["nlwiki 1000 s"]
    log(f"balde do nlwiki: {tb} → {melhor_balde['nlwiki 1000 s']}")

    def avalia(nome, limite_b1, passe):
        balde = melhor_balde.get(nome, 3600)
        if nome == "nlwiki 1000 s" and passe == "T":  # já medido no teste do balde
            tb1 = tb.get(melhor_balde["nlwiki 1000 s"])
        else:
            tb1 = mede(nome, "b1", limite_b1, balde, passe)
        res = {"b1": tb1, "b0": None, "balde": balde}
        # b0 só onde b1 levou 5 min ou mais (ou estourou); wiki-talk 144 h só com bundles
        if nome != "wiki-talk 144 h" and (tb1 is None or tb1 >= 300):
            lim0 = int(min(tb1 if tb1 else limite_b1, 1500))
            res["b0"] = mede(nome, "b0", lim0, balde, passe)
        t16[nome] = res
        validos = [t for t in (res["b1"], res["b0"]) if t is not None]
        melhor = min(validos) if validos else None
        log(f"triagem {nome}: b1={res['b1']} b0={res['b0']} melhor={melhor}")
        return melhor

    def boa(t):
        return t is not None and 300 <= t <= 1800

    candidatas = []
    nivel1 = ["mathoverflow 288 h", "nlwiki 1000 s", "superuser 168 h", "askubuntu 336 h", "higgs 72 h",
              "email-eu 144 h", "wiki-talk 144 h"]
    inicio = time.time()
    estouradas = []
    for nome in nivel1:  # 1ª passada: 10 min
        m = avalia(nome, 600, "T")
        if boa(m):
            candidatas.append(nome)
        elif m is None:
            estouradas.append(nome)
        if len(candidatas) >= 2:
            break
    for nome in estouradas:  # 2ª passada: até 30 min, só se faltar candidata
        if len(candidatas) >= 2 or time.time() - inicio > 2.5 * H:
            break
        m = avalia(nome, 1800, "T2")
        if boa(m):
            candidatas.append(nome)
    if not candidatas:  # nível 2: a IBM não terminou nessas, mas o nosso pode
        for nome in ["stackoverflow 66 h", "superuser 336 h", "nlwiki 2000 s", "tgb-coin 24 h"]:
            m = avalia(nome, 1800, "T3")
            if boa(m):
                candidatas.append(nome)
                break
    vitrines = []
    for nome in candidatas[:2]:
        r = t16[nome]
        opcoes = {v: r[v] for v in ("b0", "b1") if r[v] is not None}
        v = min(opcoes, key=opcoes.get)
        vitrines.append({"instancia": nome, "variante": v, "t16": opcoes[v], "balde": r["balde"]})
    est = {"vitrines": vitrines, "triagem": t16, "balde": melhor_balde}
    ESTADO.write_text(json.dumps(est, indent=2, ensure_ascii=False))
    log(f"vitrines escolhidas: {vitrines}")
    return est


# ------------------------------------------------------------------------------------------------- blocos

MEDIAS = {  # tempos conhecidos (s), da medição limpa de 22/11: 1t, 16t, GPU, IBM -algo 5 16t
    "wiki-talk 72 h": (31.7, 3.63, 2.86, 91), "bitcoinotc 1000 h": (171, 18.0, 16.4, 282),
    "bitcoinalpha 3000 h": (337, 39.7, 33.1, 649), "stackoverflow 24 h": (53, 7.85, 7.63, 735),
    "aml-hi-medium 720 h": (2, 1, 1, 30),
}
SEM_PARALELAS = {"bitcoinotc 1000 h", "bitcoinalpha 3000 h"}  # sem arestas repetidas: b1 = b0 (dp=0)


def bloco_a():
    for nome, (t1, t16, tg, ti) in MEDIAS.items():
        serie("A", nome, "b0", "kdfs", [], 1, t1)
        serie("A", nome, "b0", "kdfs", [], 16, t16)
        um = 1 if nome in SEM_PARALELAS else None
        serie("A", nome, "b1", "kdfs", var_args("b1"), 1, t1, reps=um)
        serie("A", nome, "b1", "kdfs", var_args("b1"), 16, t16, reps=um)
        serie("A", nome, "gpu", "gpu", [], 1, tg)
        serie("A", nome, "ibm5c", "ibm_corrigida", ["-algo", "5"], 16, ti, limite=max(1800, 4 * ti))


def bloco_b(vit, rotulo="B"):
    nome, v, t16, balde = vit["instancia"], vit["variante"], vit["t16"], vit["balde"]
    a = var_args(v)
    serie(rotulo, nome, v, "kdfs", a, 16, t16, reps=3, balde=balde, limite=int(3 * t16) + 600)
    serie(rotulo, nome, v, "kdfs", a, 8, 2 * t16, reps=1, balde=balde, limite=int(4 * t16) + 600)
    serie(rotulo, nome, v, "kdfs", a, 1, 10 * t16, reps=1, balde=balde, limite=6 * H)
    if v == "b0":
        serie(rotulo, nome, "gpu", "gpu", [], 1, t16, reps=2, balde=balde, limite=H)
    serie(rotulo, nome, "ibm5c", "ibm_corrigida", ["-algo", "5"], 16, 2 * t16, reps=1, limite=H)


def bloco_c():
    # curva do nosso kdfs (fino), repetições intercaladas entre os p
    grade = {"wiki-talk 72 h": list(range(1, 17)), "stackoverflow 24 h": list(range(1, 17)),
             "bitcoinotc 1000 h": [1, 2, 4, 6, 8, 12, 16], "bitcoinalpha 3000 h": [1, 2, 4, 6, 8, 12, 16]}

    def s_est(p):
        return 0.95 * min(p, 8) + 0.12 * max(0, p - 8)

    for nome, ps in grade.items():
        t1 = MEDIAS[nome][0]
        n = max(reps_para(t1 / s_est(p)) for p in ps if p > 1)
        n = min(n, 3) if t1 > 100 else n
        for rep in range(1, n + 1):
            for p in ps:
                if p in (1, 16):
                    continue  # já no bloco A
                t = t1 / s_est(p)
                if rep > reps_para(t):
                    continue
                roda("C", nome, "b0", "kdfs", [], p, max(300, int(6 * t)), rep)
    # OpenMP grosso × fino
    for nome in ("bitcoinotc 1000 h", "wiki-talk 72 h"):
        t1 = MEDIAS[nome][0]
        for rep in range(1, 4):
            for p in (2, 4, 8, 16):
                t = t1 / s_est(p) * (2.5 if nome == "bitcoinotc 1000 h" else 1)
                if rep > reps_para(t):
                    continue
                roda("C", nome, "b0_grosso", "kdfs", var_args("b0_grosso"), p, max(300, int(6 * t)), rep)
    # curva da IBM corrigida (-algo 5), 1 repetição (o ponto de 16 threads vem do bloco A)
    for nome in ("wiki-talk 72 h", "bitcoinotc 1000 h"):
        ti = MEDIAS[nome][3]
        for p in (8, 4, 2, 1):
            roda("C", nome, "ibm5c", "ibm_corrigida", ["-algo", "5"], p, int(ti * 16 / p * 1.5) + 600)


def bloco_d(est):
    for nome, t1, t16 in (("email-eu 72 h", 26 * 12, 26), ("collegemsg 48 h", 1.0, 0.11)):
        if nome == "email-eu 72 h":
            serie("D", nome, "b0", "kdfs", [], 16, t16)
            serie("D", nome, "b0", "kdfs", [], 1, t1, reps=1, limite=2 * H)
        serie("D", nome, "b1", "kdfs", var_args("b1"), 16, t16 / 20 if nome == "email-eu 72 h" else t16)
        serie("D", nome, "b1", "kdfs", var_args("b1"), 1, t1 / 20 if nome == "email-eu 72 h" else t1)
        serie("D", nome, "ibm5", "ibm", ["-algo", "5"], 16, 5, reps=1, limite=1800)
        serie("D", nome, "ibm5c", "ibm_corrigida", ["-algo", "5"], 16, 5, reps=1, limite=1800)
    # grafo mínimo de 91 arestas (contraprova do overflow da IBM)
    for v, prog, args in (("b0", "kdfs", []), ("b1", "kdfs", ["-bundles", "1"]), ("ibm5", "ibm", ["-algo", "5"]),
                          ("ibm9", "ibm", ["-algo", "9"]), ("ibm5c", "ibm_corrigida", ["-algo", "5"])):
        roda("D", "grafo mínimo 91 arestas", v, prog, args, 1, 120)
    # auditoria do wiki-talk 144 h com a IBM corrigida, se o nosso com bundles fechou na triagem
    tri = est.get("triagem", {}).get("wiki-talk 144 h", {})
    if tri.get("b1") is not None and not any(v["instancia"] == "wiki-talk 144 h" for v in est["vitrines"]):
        serie("D", "wiki-talk 144 h", "ibm5c", "ibm_corrigida", ["-algo", "5"], 16, 2300, reps=1, limite=2 * H)


def bloco_e():
    # 2SCENT com source detection (-algo 10) onde cabe na memória, contra o nosso sequencial
    for nome, tibm, t1 in (("wiki-talk 1 h", 8, 0.34), ("wiki-talk 12 h", 17, 0.64), ("wiki-talk 24 h", 33, 1.1),
                           ("stackoverflow 12 h", 300, 15)):
        serie("E", nome, "ibm10", "ibm", ["-algo", "10"], 1, tibm, reps=1, limite=1800)
        serie("E", nome, "b0", "kdfs", [], 1, t1)
    # ablação da GPU no problema com k (fronteira larga), máquina ociosa
    for kk, tl, ti, tsp, tc16, tc1 in ((8, .45, 4.1, 2.5, 1.3, 9.1), (10, .69, 6.3, 9.6, 2.1, 15.5),
                                       (12, 1.0, 9.2, 26, 3.3, 25.7)):
        nome = "wiki-talk 72 h"
        serie("E", nome, "gpu_lb", "gpu", ["-modo", "lb"], 1, tl, k=kk, config=f"gpu_lb_k{kk}")
        serie("E", nome, "gpu_ingenuo", "gpu", ["-modo", "ingenuo"], 1, ti, k=kk, config=f"gpu_ingenuo_k{kk}")
        serie("E", nome, "gpu_lb_sem_poda", "gpu", ["-modo", "lb", "-poda", "0"], 1, tsp, k=kk,
              config=f"gpu_lb_sem_poda_k{kk}")
        serie("E", nome, "b0", "kdfs", [], 16, tc16, k=kk, config=f"kdfs_16t_k{kk}")
        serie("E", nome, "b0", "kdfs", [], 1, tc1, k=kk, config=f"kdfs_1t_k{kk}")


def bloco_f(est):
    vit = est["vitrines"]
    if len(vit) > 1:
        bloco_b(vit[1], "B2")
    for v in vit[:1]:
        if v["instancia"] != "wiki-talk 144 h":  # o 2SCENT do 144 h já foi medido limpo (6h11, 07/11)
            serie("F", v["instancia"], "ibm9", "ibm", ["-algo", "9"], 1, 4 * H, reps=1, limite=4 * H)
    # enchimento: curva 1..16 completa nos bitcoins
    for nome in ("bitcoinotc 1000 h", "bitcoinalpha 3000 h"):
        t1 = MEDIAS[nome][0]
        for p in (3, 5, 7, 9, 10, 11, 13, 14, 15):
            roda("F", nome, "b0", "kdfs", [], p, max(300, int(6 * t1 / (0.95 * min(p, 8) + 0.12 * max(0, p - 8)))))


def adaptativo(bloco, nome, variante, programa, args, threads, limite):
    """Primeira execução; o número de repetições sai do tempo medido."""
    l = roda(bloco, nome, variante, programa, args, threads, limite, 1)
    t = tempo(l)
    if t is None:
        return
    for rep in range(2, reps_para(t) + 1):
        roda(bloco, nome, variante, programa, args, threads, limite, rep)


def bloco_g():
    """Instâncias novas da tabela do README (pedido de 27/11): nosso sequencial onde faltava, IBM com 16 threads
    onde não havia medição limpa e 2SCENT com limite de 1 h."""
    seq = ["higgs 72 h", "askubuntu 336 h", "email-eu 144 h", "wiki-talk 144 h", "mathoverflow 288 h",
           "nlwiki 1000 s", "superuser 168 h"]
    for nome in seq:
        adaptativo("G", nome, "b1", "kdfs", var_args("b1"), 1, 2 * H)
    for nome in ["higgs 72 h", "email-eu 144 h", "askubuntu 336 h", "mathoverflow 288 h"]:
        adaptativo("G", nome, "ibm5c", "ibm_corrigida", ["-algo", "5"], 16, H)
    for nome in ["collegemsg 48 h", "email-eu 72 h", "aml-hi-medium 720 h", "higgs 72 h", "email-eu 144 h",
                 "askubuntu 336 h", "mathoverflow 288 h", "nlwiki 1000 s", "superuser 168 h"]:
        adaptativo("G", nome, "ibm9", "ibm", ["-algo", "9"], 1, H)


def bloco_h():
    """Vitrine do paralelismo (pedido de 27/11): uma instância em que o NOSSO sequencial leva horas.
    Triagem com 16 threads (bundles): 1ª passada com limite de 30 min; as que estouram ganham uma 2ª passada com
    até 2 h. Escolhe a de maior T16 que terminou em até 2 h (sequencial estimado em ~9 × T16). Depois mede 16, 8
    e 1 thread e a IBM corrigida com 16 threads (limite de 2 h, como limite inferior)."""
    est = json.loads(ESTADO.read_text())
    if "vitrine2" not in est:
        candidatas = ["wiki-talk 288 h", "mathoverflow 576 h", "askubuntu 672 h", "superuser 336 h",
                      "nlwiki 2000 s", "stackoverflow 96 h", "tgb-coin 24 h"]
        t16, estouradas = {}, []
        for nome in candidatas:
            t = tempo(roda("H", nome, "b1", "kdfs", var_args("b1"), 16, 1800))
            if t is None:
                estouradas.append(nome)
            else:
                t16[nome] = t
            log(f"triagem H {nome}: T16 = {t}")
        for nome in estouradas[:2]:  # 2ª passada, até 2 h
            t = tempo(roda("H2", nome, "b1", "kdfs", var_args("b1"), 16, 2 * H))
            log(f"triagem H2 {nome}: T16 = {t}")
            if t is not None:
                t16[nome] = t
                break
        boas = {n: t for n, t in t16.items() if 600 <= t <= 2 * H}
        if not boas:
            log("bloco H: nenhuma candidata com T16 entre 10 min e 2 h")
            est["vitrine2"] = None
            ESTADO.write_text(json.dumps(est, indent=2, ensure_ascii=False))
            return
        nome = max(boas, key=boas.get)
        est["vitrine2"] = {"instancia": nome, "variante": "b1", "t16": boas[nome], "balde": 3600, "triagem": t16}
        ESTADO.write_text(json.dumps(est, indent=2, ensure_ascii=False))
        log(f"bloco H: vitrine do paralelismo = {nome} (T16 = {boas[nome]:.0f} s)")
    v = est.get("vitrine2")
    if not v:
        return
    nome, t16 = v["instancia"], v["t16"]
    a = var_args("b1")
    serie("H", nome, "b1", "kdfs", a, 16, t16, reps=3 if t16 <= 1800 else 1, limite=int(2 * t16) + 1800)
    serie("H", nome, "b1", "kdfs", a, 8, 1.4 * t16, reps=1, limite=int(3 * t16) + 1800)
    serie("H", nome, "b1", "kdfs", a, 1, 10 * t16, reps=1, limite=int(20 * t16) + 3 * H)
    serie("H", nome, "ibm5c", "ibm_corrigida", ["-algo", "5"], 16, 2 * H, reps=1, limite=2 * H)


def main():
    global VERSAO, FEITAS
    (SAIDA / "brutos").mkdir(parents=True, exist_ok=True)
    VERSAO = versao()
    if CSV.exists():  # retoma
        for r in csv.DictReader(open(CSV)):
            RESULT[r["run_id"]] = r
        FEITAS = set(RESULT)
        AQUECIDAS.update(r["instancia"] for r in RESULT.values() if r["aquecimento"] == "1")
    log(f"início (versão {VERSAO}; {len(FEITAS)} execuções já gravadas)")
    est = triagem()
    bloco_a()
    for v in est["vitrines"][:1]:
        bloco_b(v)
    bloco_c()
    bloco_d(est)
    bloco_e()
    bloco_f(est)
    bloco_g()
    bloco_h()
    log("bateria concluída")
    pp = "/home/juliano/perseval-runs/leakage/.deps"
    subprocess.run([sys.executable, str(RAIZ / "scripts/planilha_final.py"), str(SAIDA)],
                   env=dict(os.environ, PYTHONPATH=pp))
    log("planilha gerada")


if __name__ == "__main__":
    main()
