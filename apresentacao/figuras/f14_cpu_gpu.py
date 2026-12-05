"""Slide 14: CPU 16 threads × GPU nas 16 instâncias (dispersão) e wiki-talk tempo × δ.
Fontes: 13-cpu16-miguel, 12-gpu-dfs/portao, 14-instancia-pesada, bateria 16 (bloco C) e 18 (GPU com 16 CPUs)."""
import dados as D
import estilo as E

fig, (a1, a2) = E.figura(5.6, 1.65, ncols=2)
for inst in D.TABELA:
    c, g = D.cpu16(inst), D.gpu_justo(inst)
    nucleo = inst in E.NUCLEO
    a1.scatter(c, c / g, s=22 if nucleo else 12, color=E.COR_INST.get(inst, "#a0a0a0"),
               marker=E.MARCA.get(inst, "o"), zorder=3, edgecolor="white" if nucleo else "none")
    if nucleo or inst in ("collegemsg 48 h", "stackoverflow 72 h"):
        a1.annotate(inst.replace(" 1000 h", "").replace(" 720 h", "").replace("-hi-medium", ""), (c, c / g),
                    xytext=(5, -3) if inst != "collegemsg 48 h" else (4, -9), textcoords="offset points", fontsize=6.5,
                    color=E.TINTA2)
razoes = {i: D.cpu16(i) / D.gpu_justo(i) for i in D.TABELA}
ganha = [r for r in razoes.values() if r > 1]
E.registra(gpuGanha=len(ganha), gpuTotal=len(razoes), gpuMin=E.fmt_x(min(ganha), 2), gpuMax=E.fmt_x(max(ganha), 2),
           collegeCPU=E.fmt_s(D.cpu16("collegemsg 48 h")), collegeGPU=E.fmt_s(D.gpu_justo("collegemsg 48 h")),
           amlRazao=E.fmt_x(razoes["aml-hi-medium 720 h"], 2), soRazao=E.fmt_x(razoes["stackoverflow 24 h"], 1))
a1.axhline(1, color=E.TINTA2, lw=1.2, ls="--")
a1.set_xscale("log")
a1.set_xlabel("tempo da CPU com 16 threads (s, log)")
a1.set_ylabel("CPU 16 threads ÷ GPU")
a1.set_ylim(0, 4.4)
# wiki-talk: tempo × δ
ds = [1, 12, 24, 72, 144]
cpu, gpu = [], []
for d in ds:
    inst = f"wiki-talk {d} h"
    if d in (72, 144):
        cpu.append(D.cpu16(inst)), gpu.append(D.gpu_justo(inst))
    else:
        cpu.append(D.mediana_cfg(D.B16, bloco="C", instancia=inst, config="par_b1_16t"))
        gpu.append(D.mediana_cfg(D.B18, "tempo_gpu_justo_s", bloco="C", instancia=inst, config="gpu_b1"))
a2.plot(ds, cpu, color=E.COR_IMPL["CPU 16t"], marker="o", label="CPU 16 threads")
a2.plot(ds, gpu, color=E.COR_IMPL["GPU"], marker="s", label="GPU")
a2.set_xscale("log")
a2.set_yscale("log")
a2.set_xticks(ds, [str(d) for d in ds])
a2.minorticks_off()
a2.set_xlabel("wiki-talk: janela δ (h, log)")
a2.set_ylabel("tempo (s, log)")
a2.legend(loc="upper left")
E.salva(fig, "f14_cpu_gpu")
