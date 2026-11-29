"""Bateria de medições: roda um plano (lista de execuções) com limite de tempo, guarda CSV e saídas brutas.

Uso:
    python3 scripts/bateria.py scripts/plano_bateria.json [saida]   (padrão: medicoes/resultados/11-bateria-final)

Plano (JSON): {"referencias": {"instancia|janela_s": total, ...}, "execucoes": [ {...}, ... ]}, com cada execução:
    instancia, arquivo (em ~/teste_ciclos/dados), janela_s, config (nome curto), programa (kdfs | gpu | ibm |
    ibm_corrigida), args (lista), threads, repeticoes, limite_s e, opcional, depende_de: [config, ...]. Se
    alguma dessas configurações da mesma instância e janela passou do limite, esta é pulada (ex.: o sequencial
    só roda se o paralelo terminou).

Para cada execução e repetição, uma linha em resultados.csv. A saída completa fica em brutos/. A carga da
máquina é registrada a cada 5 min em carga.txt. Antes de cada execução, confere se outra medição (de outro trabalho)
está rodando na máquina; se estiver, espera.
"""

import csv
import json
import os
import re
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DADOS = Path(os.environ.get("DADOS", Path.home() / "teste_ciclos/dados"))
TBB = str(Path.home() / "teste_ciclos/deps/tbb/lib/intel64/gcc4.8")
PROGRAMAS = {
    "kdfs": [str(RAIZ / "build/kdfs")],
    "gpu": [str(RAIZ / "build/ciclos_gpu")],
    "ibm": [str(Path.home() / "teste_ciclos/build/cycle")],
    "ibm_corrigida": [str(RAIZ / "build/ibm-corrigida/b/cycle")],
}
OUTRAS = r"[r]un_all.sh|[r]un_experiments.py|[p]rofile_scaling.py|[a]udit_naive.py|[r]un_synthetic.py"
CAMPOS = ["data_hora", "instancia", "janela_s", "janela_h", "config", "programa", "threads", "repeticao",
          "status", "tempo_contagem_s", "tempo_parede_s", "total", "referencia", "confere", "maior_ciclo",
          "avanco", "tarefas", "dp", "carga_inicio", "arquivo"]


def carga():
    return open("/proc/loadavg").read().split()[0]


def registra_carga(arq, parar):
    while not parar.is_set():
        with open(arq, "a") as f:
            f.write(f"{datetime.now():%d/%m %H:%M:%S} {open('/proc/loadavg').read().strip()}\n")
        parar.wait(300)


def espera_outras():
    avisou = False
    while subprocess.run(["pgrep", "-f", OUTRAS], capture_output=True).returncode == 0:
        if not avisou:
            print(f"{datetime.now():%H:%M} outra medição rodando: esperando", flush=True)
            avisou = True
        time.sleep(60)


def extrai(texto):
    def busca(padrao):
        m = re.findall(padrao, texto)
        return m[-1] if m else ""
    hist = re.findall(r"^(\d+), (\d+)$", texto, re.M)
    totais = re.findall(r"^Total, (\d+)$", texto, re.M)
    return {
        "total": totais[-1] if totais else "",
        "tempo_contagem_s": busca(r"(?:[Cc]ontagem|Total time): ([0-9.]+)"),
        "maior_ciclo": hist[-1][0] if hist else "",
        "avanco": busca(r"avanco=(\d+)") or busca(r"avanço: (\d+)"),
        "tarefas": busca(r"tarefas=(\d+)"),
        "dp": busca(r"dp=(\d+)"),
    }


def main():
    plano = json.load(open(sys.argv[1]))
    saida = Path(sys.argv[2] if len(sys.argv) > 2 else RAIZ / "medicoes/resultados/11-bateria-final")
    (saida / "brutos").mkdir(parents=True, exist_ok=True)
    csv_arq = saida / "resultados.csv"
    novo = not csv_arq.exists()
    refs = plano.get("referencias", {})
    parar = threading.Event()
    threading.Thread(target=registra_carga, args=(saida / "carga.txt", parar), daemon=True).start()
    estourou = set()  # (instancia, janela, config) que passaram do limite
    env = dict(os.environ, LD_LIBRARY_PATH=TBB)
    inicio = time.time()
    with open(csv_arq, "a", newline="") as fcsv:
        w = csv.DictWriter(fcsv, fieldnames=CAMPOS)
        if novo:
            w.writeheader()
        for i, ex in enumerate(plano["execucoes"], 1):
            chave = (ex["instancia"], ex["janela_s"])
            pula = [d for d in ex.get("depende_de", []) if (chave + (d,)) in estourou]
            if pula:
                print(f"[{i}] {ex['instancia']} {ex['janela_s']} s {ex['config']}: pulada ({pula[0]} passou do limite)",
                      flush=True)
                continue
            ref = refs.get(f"{ex['instancia']}|{ex['janela_s']}", "")
            for rep in range(1, ex.get("repeticoes", 1) + 1):
                espera_outras()
                nome = f"{ex['instancia']}_{ex['janela_s']}s_{ex['config']}_r{rep}"
                cmd = PROGRAMAS[ex["programa"]] + ["-f", str(DADOS / ex["arquivo"]), "-tws", str(ex["janela_s"])]
                cmd += [str(a) for a in ex.get("args", [])] + ["-n", str(ex["threads"])] * (ex["programa"] != "gpu")
                c0, t0 = carga(), time.time()
                try:
                    p = subprocess.run(cmd, capture_output=True, text=True, timeout=ex["limite_s"], env=env)
                    texto, status = p.stdout + p.stderr, ("ok" if p.returncode == 0 else
                                                          "inconclusivo" if p.returncode == 2 else
                                                          f"erro{p.returncode}")
                except subprocess.TimeoutExpired as e:
                    texto = (e.stdout or b"").decode(errors="replace") + (e.stderr or b"").decode(errors="replace")
                    status = "tempo_esgotado"
                parede = time.time() - t0
                (saida / "brutos" / f"{nome}.txt").write_text(" ".join(cmd) + "\n\n" + texto)
                r = extrai(texto) if status == "ok" else {k: "" for k in ("total", "tempo_contagem_s", "maior_ciclo",
                                                                            "avanco", "tarefas", "dp")}
                if status == "tempo_esgotado":
                    estourou.add(chave + (ex["config"],))
                confere = ("" if not r["total"] else "sem_ref" if not ref else
                           "sim" if str(ref) == r["total"] else "nao")
                linha = {"data_hora": f"{datetime.now():%d/%m %H:%M:%S}", "instancia": ex["instancia"],
                         "janela_s": ex["janela_s"], "janela_h": round(ex["janela_s"] / 3600, 3),
                         "config": ex["config"], "programa": ex["programa"], "threads": ex["threads"],
                         "repeticao": rep, "status": status, "tempo_parede_s": f"{parede:.3f}",
                         "referencia": ref, "confere": confere, "carga_inicio": c0,
                         "arquivo": f"brutos/{nome}.txt", **r}
                w.writerow(linha)
                fcsv.flush()
                print(f"[{i}/{len(plano['execucoes'])}] {nome}: {status} {r['tempo_contagem_s'] or f'{parede:.0f}'} s"
                      f" total={r['total']} confere={confere} (decorrido {(time.time() - inicio) / 3600:.1f} h)",
                      flush=True)
                if status == "tempo_esgotado":
                    break  # não repete o que já estourou
    parar.set()
    print(f"fim: {datetime.now():%d/%m %H:%M}", flush=True)


if __name__ == "__main__":
    main()
