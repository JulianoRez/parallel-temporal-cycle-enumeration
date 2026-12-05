"""Slide 9: balanceamento. Com o E2: tempo ativo por thread (grosso × tarefas, bitcoinotc) e S(16) por escalonador.
Sem o E2: T_max/T_avg × threads, grosso × tarefas (bateria 16, bloco E)."""
import dados as D
import estilo as E

inst = "bitcoinotc 1000 h"
v = D.var(inst)
tar = D.tempos_por_thread(f"par_tempos_{v}_tasks", inst)
gro = D.tempos_por_thread(f"par_tempos_{v}_coarse_dynamic", inst)
if tar and gro:
    import statistics
    fig, (a1, a2) = E.figura(5.6, 1.9, ncols=2)
    # repetição mediana pelo tempo máximo
    escolhe = lambda reps: sorted(reps, key=max)[len(reps) // 2]  # noqa: E731
    g, t = escolhe(gro), escolhe(tar)
    x = range(len(g))
    a1.bar([i - 0.2 for i in x], g, width=0.4, color=E.COR_IMPL["IBM 16t"], label="grosso (1 grupo por vez)")
    a1.bar([i + 0.2 for i in x], t, width=0.4, color=E.COR_IMPL["CPU 16t"], label="tarefas (doação de subárvores)")
    a1.set_xticks(list(x)[::3], [str(i) for i in list(x)[::3]])
    a1.set_xlabel("thread (bitcoinotc 1000 h, 16 threads)")
    a1.set_ylabel("tempo ativo (s)")
    a1.legend(loc="lower center", bbox_to_anchor=(0.5, 1.0), ncols=1, fontsize=7)
    E.registra(e2GrossoMax=E.fmt_s(max(g)), e2GrossoMed=E.fmt_s(statistics.median(g)), e2TarefasMed=E.fmt_s(statistics.median(t)))
    scheds = [("coarse_static", "static"), ("coarse_guided", "guided"), ("coarse_dynamic", "dynamic"), ("tasks", "tarefas")]
    for j, i2 in enumerate(E.NUCLEO):
        t1, _ = D.t1_melhor(i2)
        vv = D.var(i2)
        for k, (cfg, rot) in enumerate(scheds):
            tm = D.exp(bloco="E2", instancia=i2, config=f"par_tempos_{vv}_{cfg}")
            if tm:
                a2.bar(j + (k - 1.5) * 0.2, t1 / tm, width=0.2, color=["#d9d9d9", "#bdbdbd", "#8c8c8c", E.COR_IMPL["CPU 16t"]][k],
                       label=rot if j == 0 else None)
    a2.set_xticks(range(len(E.NUCLEO)), [("\n" if k % 2 else "") + E.CURTO[i] for k, i in enumerate(E.NUCLEO)])
    a2.set_ylabel("speedup")
    a2.legend(loc="lower center", bbox_to_anchor=(0.5, 1.0), ncols=4, fontsize=7)
    a2.grid(axis="x", visible=False)
    t1b = D.t1_melhor(inst)[0]
    E.registra(e2TarefasBtc=E.fmt_x(t1b / D.exp(bloco="E2", instancia=inst, config=f"par_tempos_{v}_tasks"), 1),
               e2MelhorOmpBtc=E.fmt_x(max(t1b / D.exp(bloco="E2", instancia=inst, config=f"par_tempos_{v}_{c}")
                                          for c in ("coarse_static", "coarse_guided", "coarse_dynamic")), 1))
    E.salva(fig, "f09_balanceamento")
else:
    fig, ax = E.figura(5.6, 1.62)
    for i2, ls in (("bitcoinotc 1000 h", "-"), ("wiki-talk 72 h", "--")):
        for modo, cor, rot in (("coarse", E.COR_IMPL["IBM 16t"], "grosso"), ("tasks", E.COR_IMPL["CPU 16t"], "tarefas")):
            im = D.imbalance(i2, modo)
            ps = sorted(im)
            ax.plot(ps, [im[p] for p in ps], ls=ls, color=cor, marker=E.MARCA[i2], label=f"{rot}, {E.CURTO[i2]}")
    ax.set_xlabel("threads")
    ax.set_ylabel("T máximo ÷ T médio")
    ax.legend()
    E.salva(fig, "f09_balanceamento")
