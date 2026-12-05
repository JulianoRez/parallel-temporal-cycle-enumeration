"""Slide 6: perfil por etapa do sequencial (E1: cópia com rdtsc), em % do tempo (leitura + contagem).
Sem o E1: % das arestas examinadas na DFS (avanço) e na BFS reversa (reverso), da bateria final."""
import re

import dados as D
import estilo as E

fig, ax = E.figura(5.6, 1.9)
etapas = [("leitura", "#d9d9d9"), ("grupos", "#fdd0a2"), ("BFS (tabela R∞)", "#9ecae1"),
          ("busca, com a conta das paralelas", E.COR_IMPL["CPU 16t"]), ("outros", "#f0f0f0")]
# a DP dos bundles é medida por amostragem (1 em 64 chamadas) e a estimativa passa do tempo da busca no higgs;
# por isso ela fica dentro da busca, que é medida direto
partes = {}
tem = False
for i, inst in enumerate(E.NUCLEO):
    rs = D.exp_linhas(bloco="E1", instancia=inst, config=f"seq_perfil_{D.var(inst)}_1t")
    fr = []
    for r in rs:
        txt = (D.EXP / r["arquivo_log"]).read_text(errors="replace")
        m = re.search(r"Perfil TSC: total=(\d+) grupos=(\d+) bfs=(\d+) limpa=(\d+) dfs_com_dp=(\d+) dp_estimado=([\d.]+)", txt)
        if not m:
            continue
        tot, gr, bfs, lim, dfs, dp = (float(x) for x in m.groups())
        lei, cont = float(r["tempo_leitura_s"]), float(r["tempo_contagem_s"])
        T = lei + cont
        parts = [lei, cont * gr / tot, cont * bfs / tot, cont * dfs / tot, cont * (tot - gr - bfs - dfs) / tot]
        fr.append([p / T for p in parts])
    if fr:
        tem = True
        med = [D.med([f[k] for f in fr]) for k in range(len(etapas))]
        partes[inst] = med
        base = 0
        for k, (rot, cor) in enumerate(etapas):
            ax.barh(i, med[k] * 100, left=base, color=cor, height=0.6, label=rot if i == 0 else None)
            if med[k] > 0.07:
                ax.text(base + med[k] * 50, i, f"{med[k] * 100:.0f}%", ha="center", va="center", fontsize=7,
                        color="white" if cor == E.COR_IMPL["CPU 16t"] else E.TINTA)
            base += med[k] * 100
if not tem:
    for i, inst in enumerate(E.NUCLEO):
        av, rv = D.contadores(inst)
        a, b = av / (av + rv) * 100, rv / (av + rv) * 100
        ax.barh(i, b, color="#9ecae1", height=0.6, label="BFS reversa (R∞)" if i == 0 else None)
        ax.barh(i, a, left=b, color=E.COR_IMPL["CPU 16t"], height=0.6, label="DFS" if i == 0 else None)
        if b > 7:
            ax.text(b / 2, i, f"{b:.0f}%", ha="center", va="center", fontsize=7)
        if a > 7:
            ax.text(b + a / 2, i, f"{a:.0f}%", ha="center", va="center", fontsize=7, color="white")
    ax.set_xlabel("% das arestas examinadas (contagem de operações, não tempo) — [E1 em execução]")
else:
    ax.set_xlabel("% do tempo com 1 thread (leitura + contagem)")
ax.set_yticks(range(len(E.NUCLEO)), [E.CURTO[i] for i in E.NUCLEO])
ax.invert_yaxis()
ax.set_xlim(0, 100)
ax.grid(axis="y", visible=False)
ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.0), ncols=5, fontsize=7)
if partes:
    bfs = [partes[i][2] for i in ("wiki-talk 72 h", "stackoverflow 24 h", "aml-hi-medium 720 h")]
    busca = [partes[i][3] for i in ("bitcoinotc 1000 h", "higgs 72 h")]
    E.registra(perfilBfsMin=E.pct(min(bfs)), perfilBfsMax=E.pct(max(bfs)), perfilBuscaMin=E.pct(min(busca)))
E.salva(fig, "f06_perfil")
