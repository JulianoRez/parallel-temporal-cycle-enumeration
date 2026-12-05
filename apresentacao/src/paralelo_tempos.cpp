// Cópia para a apresentação (apresentacao/src/). Única mudança: imprime o tempo ativo de cada thread no fim.
// Versões paralelas (OpenMP) da contagem de ciclos temporais, para comparação justa com src/cpu/sequencial.cpp.
//
// Estratégias (-modo):
//   coarse         : paralelismo grosso por grupo em ordem CSR natural (suporta -sched dynamic|guided|static e -chunk).
//   lpt            : igual ao coarse, mas ordena grupos por trabalho estimado decrescente (LPT).
//   seeds          : paralelismo intermediário por sementes: grupos grandes (fim - ini >= -seed_min) calculam
//                    bfs_reversa uma única vez (R∞ read-only compartilhado) e dividem as arestas iniciais entre threads.
//   hybrid_lb      : inspirado no Gunrock (Advance + Filter + LB via prefix-sum e busca binária) nos níveis rasos
//                    (1–2 saltos) dos grupos pesados com R∞ compartilhado, seguido de DFS com pilha O(d).
//   tasks          : (padrão) paralelismo fino por doação de subárvores (OpenMP tasks + taskgroup) a partir do nível
//                    mais raso disponível da pilha DFS, em ordem CSR natural (melhor localidade de cache), com doação
//                    sob demanda (ativada quando há threads ociosas) e R∞ read-only compartilhado.
//   frontier_stats : diagnóstico empírico da largura e RAM da fronteira de vértices/caminhos por profundidade d.
//
// Compilar: g++ -O3 -std=c++17 -march=native -fopenmp -Isrc src/cpu/paralelo.cpp -o build/paralelo

#include "grafo.hpp"

#include <omp.h>

#include <algorithm>
#include <atomic>
#include <climits>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <numeric>
#include <string>
#include <utility>
#include <vector>

namespace {

enum class Modo { Coarse, Lpt, Seeds, HybridLB, Tasks, FrontierStats };

struct OpcoesPar {
    const char *arquivo = nullptr;
    int64_t delta = 3600;
    int poda = 1;
    int64_t balde = 3600;
    int bundles = 0;
    int threads = 0;
    Modo modo = Modo::Tasks;
    const char *modo_nome = "tasks";
    omp_sched_t sched_kind = omp_sched_dynamic;
    const char *sched_nome = "dynamic";
    int chunk = -1;                 // -1 = padrão do modo (16 em tasks, 1 nos demais)
    int sort_grupos = -1;           // -1 = padrão do modo (0 em coarse/seeds/tasks, 1 em lpt/hybrid_lb)
    int64_t seed_min = 16;          // mínimo de sementes no grupo para paralelismo por sementes (-modo seeds)
    int lb_depth = 2;               // 1 ou 2 níveis de fronteira rasa no hybrid_lb
    int64_t lb_min_edges = 32;      // mínimo de arestas ativas no nível 1 para ativar LB em equipe
    int64_t lb_max_f2 = 500000;     // teto de caminhos na fronteira F2 (limita RAM)
    int64_t fs_max_paths = 5000000; // teto por nível no modo frontier_stats
    int fs_max_depth = 10;
    int fs_top_groups = 2;
};

OpcoesPar le_opcoes_par(int argc, char **argv) {
    OpcoesPar o;
    for (int i = 1; i < argc; i++) {
        std::string a = argv[i];
        auto prox = [&]() -> const char * {
            if (i + 1 >= argc) { fprintf(stderr, "falta valor para %s\n", a.c_str()); exit(1); }
            return argv[++i];
        };
        if (a == "-f") o.arquivo = prox();
        else if (a == "-tw") { long long h = atoll(prox()); o.delta = h > INT32_MAX / 3600 ? INT32_MAX : h * 3600; }
        else if (a == "-tws") o.delta = std::min<long long>(atoll(prox()), INT32_MAX);
        else if (a == "-poda") o.poda = atoi(prox());
        else if (a == "-balde") o.balde = atoll(prox());
        else if (a == "-bundles") o.bundles = atoi(prox());
        else if (a == "-n") o.threads = atoi(prox());
        else if (a == "-modo") {
            const char *m = prox();
            o.modo_nome = m;
            if (strcmp(m, "coarse") == 0) o.modo = Modo::Coarse;
            else if (strcmp(m, "lpt") == 0) o.modo = Modo::Lpt;
            else if (strcmp(m, "seeds") == 0) o.modo = Modo::Seeds;
            else if (strcmp(m, "hybrid_lb") == 0) o.modo = Modo::HybridLB;
            else if (strcmp(m, "tasks") == 0) o.modo = Modo::Tasks;
            else if (strcmp(m, "frontier_stats") == 0) o.modo = Modo::FrontierStats;
            else { fprintf(stderr, "modo desconhecido: %s\n", m); exit(1); }
        }
        else if (a == "-sched") {
            const char *s = prox();
            o.sched_nome = s;
            if (strcmp(s, "dynamic") == 0) o.sched_kind = omp_sched_dynamic;
            else if (strcmp(s, "guided") == 0) o.sched_kind = omp_sched_guided;
            else if (strcmp(s, "static") == 0) o.sched_kind = omp_sched_static;
            else if (strcmp(s, "auto") == 0) o.sched_kind = omp_sched_auto;
            else { fprintf(stderr, "schedule desconhecido: %s\n", s); exit(1); }
        }
        else if (a == "-chunk") o.chunk = atoi(prox());
        else if (a == "-sort") o.sort_grupos = atoi(prox());
        else if (a == "-no_sort") o.sort_grupos = atoi(prox()) ? 0 : 1;
        else if (a == "-seed_min") o.seed_min = atoll(prox());
        else if (a == "-lb_depth") o.lb_depth = atoi(prox());
        else if (a == "-lb_min_edges") o.lb_min_edges = atoll(prox());
        else if (a == "-lb_max_f2") o.lb_max_f2 = atoll(prox());
        else if (a == "-fs_max_paths") o.fs_max_paths = atoll(prox());
        else if (a == "-fs_max_depth") o.fs_max_depth = atoi(prox());
        else if (a == "-fs_top_groups") o.fs_top_groups = atoi(prox());
        else { fprintf(stderr, "opção desconhecida: %s\n", a.c_str()); exit(1); }
    }
    if (!o.arquivo) {
        fprintf(stderr,
                "uso: %s -f grafo.txt (-tw horas | -tws segundos) [-n threads] "
                "[-modo coarse|lpt|seeds|hybrid_lb|tasks|frontier_stats] "
                "[-sched dynamic|guided|static] [-chunk C] [-sort 0|1] [-poda 0|1] [-balde s] [-bundles 0|1]\n",
                argv[0]);
        exit(1);
    }
    if (o.delta < 0 || o.balde < 1) { fprintf(stderr, "janela >= 0 e balde >= 1\n"); exit(1); }
    if (o.threads <= 0) o.threads = omp_get_max_threads();
    if (o.chunk < 0) {
        o.chunk = (o.modo == Modo::Tasks) ? 16 : 1;
    }
    if (o.sort_grupos < 0) {
        // Por padrão, apenas lpt e hybrid_lb ordenam globalmente; coarse, seeds e tasks preservam ordem CSR.
        o.sort_grupos = (o.modo == Modo::Lpt || o.modo == Modo::HybridLB) ? 1 : 0;
    }
    return o;
}

struct Grupo {
    int32_t s;
    int64_t ini, fim;
    uint64_t est_work = 0;
};

struct Quadro {
    int32_t u;
    int32_t a;
    int64_t e, hi;
    bool multi;
};

struct ContextoDFS {
    std::vector<uint8_t> vis;
    std::vector<Quadro> pilha;
    explicit ContextoDFS(int32_t n) : vis((size_t)n, 0) { pilha.reserve(64); }
};

// Busca rápida da faixa de arestas de saída de u com tempo em (t, tmax], usando ponteiros diretos (__restrict__).
inline __attribute__((always_inline)) bool faixa_saida_fast(
    const int64_t *__restrict__ off, const int32_t *__restrict__ ts, int32_t g_tmax,
    int32_t u, int32_t t, int64_t tmax, int64_t &lo, int64_t &hi, uint64_t &avanco) {
    int64_t b = off[u], e_fim = off[u + 1];
    if (b == e_fim) return false;
    const int32_t *tb = ts + b, *te = ts + e_fim;
    const int32_t *it_lo = std::upper_bound(tb, te, t);
    if (it_lo == te || (int64_t)*it_lo > tmax) return false;
    const int32_t *it_hi = (tmax >= (int64_t)g_tmax) ? te : std::upper_bound(it_lo, te, (int32_t)tmax);
    lo = it_lo - ts;
    hi = it_hi - ts;
    avanco += (uint64_t)(hi - lo);
    return true;
}

inline std::pair<const int32_t *, const int32_t *> faixa_bundle_ro(const Grafo &g, int32_t u, int32_t v,
                                                                   int32_t a_lo, int32_t tmax_cap) {
    const int32_t *d0 = g.bdst.data() + g.off[u], *d1 = g.bdst.data() + g.off[u + 1];
    const int32_t *v_lo = std::lower_bound(d0, d1, v), *v_hi = std::upper_bound(v_lo, d1, v);
    if (v_lo == v_hi) return {nullptr, nullptr};
    const int32_t *tb = g.bts.data() + (v_lo - g.bdst.data()), *te = g.bts.data() + (v_hi - g.bdst.data());
    const int32_t *t_lo = std::upper_bound(tb, te, a_lo);
    if (t_lo == te || *t_lo > tmax_cap) return {nullptr, nullptr};
    const int32_t *t_hi = (tmax_cap >= g.t_max) ? te : std::upper_bound(t_lo, te, tmax_cap);
    return {t_lo, t_hi};
}

inline __attribute__((always_inline)) void soma_u64(uint64_t &x, uint64_t y, bool &transbordou) {
    if (__builtin_add_overflow(x, y, &x)) transbordou = true;
}

// Estado local de cada thread (alinhado a linha de cache para evitar falso compartilhamento).
struct alignas(64) EstadoThread {
    const Grafo &g;
    std::vector<uint64_t> hist = std::vector<uint64_t>(64, 0);
    uint64_t avanco = 0, reverso = 0, dp = 0, tarefas_doadas = 0;
    int prof_max = 0;
    bool transbordou = false;
    double tempo_ativo = 0.0;
    int ativo_prof = 0;
    double ativo_ini = 0.0;

    inline void entra_ativo() {
        if (ativo_prof++ == 0) ativo_ini = agora();
    }
    inline void sai_ativo() {
        if (--ativo_prof == 0) tempo_ativo += agora() - ativo_ini;
    }

    // Estruturas da BFS reversa (reusadas por grupo).
    std::vector<int32_t> r_inf;
    std::vector<uint8_t> marcado;
    std::vector<int32_t> tocados, cand;
    std::vector<std::pair<int32_t, int32_t>> fronteira, proxima;

    // Pool de contextos DFS (1 contexto no caminho comum; sob demanda quando há tarefas aninhadas).
    std::vector<std::unique_ptr<ContextoDFS>> ctx_todos;
    std::vector<ContextoDFS *> ctx_livres;

    // Rascunho para DP de bundles.
    std::vector<uint64_t> dp_prev, dp_cur;

    explicit EstadoThread(const Grafo &grafo, bool aloca_reversa = true) : g(grafo) {
        if (aloca_reversa) {
            r_inf.assign((size_t)grafo.n, INT32_MIN);
            marcado.assign((size_t)grafo.n, 0);
        }
        ctx_todos.push_back(std::make_unique<ContextoDFS>(grafo.n));
        ctx_livres.push_back(ctx_todos.back().get());
    }

    ContextoDFS *adquire_ctx() {
        if (ctx_livres.empty()) {
            ctx_todos.push_back(std::make_unique<ContextoDFS>(g.n));
            return ctx_todos.back().get();
        }
        ContextoDFS *c = ctx_livres.back();
        ctx_livres.pop_back();
        return c;
    }

    void devolve_ctx(ContextoDFS *c) {
        ctx_livres.push_back(c);
    }

    void bfs_reversa(int32_t s, int32_t lo, int32_t T) {
        const int64_t *__restrict__ roff = g.roff.data();
        const int32_t *__restrict__ rsrc = g.rsrc.data();
        const int32_t *__restrict__ rts = g.rts.data();
        const int32_t *__restrict__ rnext = g.rnext.data();
        int32_t *__restrict__ r_inf_p = r_inf.data();
        uint8_t *__restrict__ marc_p = marcado.data();
        uint64_t rev_loc = 0;

        fronteira.clear();
        fronteira.push_back({s, T + 1});
        while (!fronteira.empty()) {
            cand.clear();
            for (const auto &[y, R] : fronteira) {
                if (R <= lo + 1) continue;
                const int32_t *tb = rts + roff[y], *te = rts + roff[y + 1];
                const int32_t *it_lo = std::upper_bound(tb, te, lo);
                if (it_lo == te || *it_lo >= R) continue;
                const int32_t *it_hi = std::lower_bound(it_lo, te, R);
                int64_t i_lo = it_lo - rts, i_hi = it_hi - rts;
                rev_loc += (uint64_t)(i_hi - i_lo);
                for (int64_t e = i_lo; e < i_hi; ++e) {
                    if (rnext[e] < R) continue;
                    int32_t x = rsrc[e];
                    if (x == s) continue;
                    int32_t t = rts[e];
                    if (t > r_inf_p[x]) {
                        if (r_inf_p[x] == INT32_MIN) tocados.push_back(x);
                        r_inf_p[x] = t;
                        if (!marc_p[x]) { marc_p[x] = 1; cand.push_back(x); }
                    }
                }
            }
            proxima.clear();
            for (int32_t x : cand) {
                marc_p[x] = 0;
                if (r_inf_p[x] > lo + 1) proxima.push_back({x, r_inf_p[x]});
            }
            fronteira.swap(proxima);
        }
        reverso += rev_loc;
    }

    void limpa_reversa() {
        int32_t *__restrict__ r_inf_p = r_inf.data();
        for (int32_t x : tocados) r_inf_p[x] = INT32_MIN;
        tocados.clear();
    }

    uint64_t conta_bundles(const std::vector<Quadro> &pilha, int32_t s, int32_t t0, int32_t tmax_cap) {
        const int d = (int)pilha.size();
        auto vert = [&](int i) { return pilha[(size_t)i].u; };
        auto [ant, ant_fim] = faixa_bundle_ro(g, vert(0), d == 1 ? s : vert(1), t0, tmax_cap);
        size_t n_ant = (size_t)(ant_fim - ant);
        if (n_ant == 0) return 0;
        if (d == 1) return n_ant;
        dp_prev.assign(n_ant, 1);
        for (int passo = 1; passo < d; ++passo) {
            int32_t destino = (passo == d - 1) ? s : vert(passo + 1);
            auto [cur, cur_fim] = faixa_bundle_ro(g, vert(passo), destino, ant[0], tmax_cap);
            size_t n_cur = (size_t)(cur_fim - cur);
            if (n_cur == 0) return 0;
            dp_cur.resize(n_cur);
            size_t i = 0;
            uint64_t acum = 0;
            for (size_t j = 0; j < n_cur; ++j) {
                while (i < n_ant && ant[i] < cur[j]) soma_u64(acum, dp_prev[i++], transbordou);
                dp_cur[j] = acum;
            }
            dp_prev.swap(dp_cur);
            ant = cur;
            n_ant = n_cur;
        }
        uint64_t total = 0;
        for (size_t j = 0; j < n_ant; ++j) soma_u64(total, dp_prev[j], transbordou);
        return total;
    }

    uint64_t conta_bundles_2(int32_t v, int32_t w, int32_t s, int32_t t0, int32_t tmax_cap) {
        auto [ant, ant_fim] = faixa_bundle_ro(g, v, w, t0, tmax_cap);
        size_t n_ant = (size_t)(ant_fim - ant);
        if (n_ant == 0) return 0;
        auto [cur, cur_fim] = faixa_bundle_ro(g, w, s, ant[0], tmax_cap);
        size_t n_cur = (size_t)(cur_fim - cur);
        if (n_cur == 0) return 0;
        size_t i = 0;
        uint64_t total = 0;
        for (size_t j = 0; j < n_cur; ++j) {
            while (i < n_ant && ant[i] < cur[j]) ++i;
            soma_u64(total, (uint64_t)i, transbordou);
        }
        return total;
    }

    // Núcleo iterativo otimizado da DFS: mantém ponteiros __restrict__ e contadores quentes em registradores
    // para eliminar recargas causadas por aliasing de uint8_t* (vis) e igualar o desempenho 1T de sequencial.cpp.
    template <bool Poda, bool Bundles>
    void executa_pilha(ContextoDFS &ctx, int32_t s, int32_t t0, int64_t delta, const int32_t *__restrict__ r_inf_p) {
        const int64_t tmax = (int64_t)t0 + delta;
        const int32_t tmax_cap = (int32_t)std::min<int64_t>(tmax, g.t_max);
        const int32_t g_tmax = g.t_max;
        const int64_t *__restrict__ off = g.off.data();
        const int32_t *__restrict__ dst = g.dst.data();
        const int32_t *__restrict__ ts = g.ts.data();
        const int32_t *__restrict__ prev_t = g.prev_t.data();
        const int32_t *__restrict__ next_t = g.next_t.data();
        uint8_t *__restrict__ vis_p = ctx.vis.data();
        auto &pilha = ctx.pilha;
        uint64_t *__restrict__ hist_p = hist.data();
        size_t hist_sz = hist.size();
        uint64_t avanco_loc = 0;
        uint64_t dp_loc = 0;
        int prof_loc = prof_max;
        bool transb_loc = transbordou;

        while (!pilha.empty()) {
            const int d = (int)pilha.size();
            Quadro &topo = pilha.back();
            int64_t e = topo.e;
            const int64_t hi = topo.hi;
            const int32_t a = topo.a;
            const bool multi = topo.multi;
            bool desceu = false;
            while (e < hi) {
                if constexpr (Bundles) {
                    if (prev_t[e] > a) { ++e; continue; }
                }
                const int32_t w = dst[e];
                if (w == s) {
                    uint64_t conta = 1;
                    if constexpr (Bundles) {
                        if (multi || next_t[e] <= tmax_cap) {
                            ++dp_loc;
                            conta = conta_bundles(pilha, s, t0, tmax_cap);
                        }
                    }
                    ++e;
                    const size_t k = (size_t)(d + 1);
                    if (__builtin_expect(k >= hist_sz, 0)) {
                        hist.resize(std::max(k + 1, hist_sz * 2), 0);
                        hist_p = hist.data();
                        hist_sz = hist.size();
                    }
                    soma_u64(hist_p[k], conta, transb_loc);
                    if (d + 1 > prof_loc) prof_loc = d + 1;
                    continue;
                }
                const int32_t tw = ts[e];
                const int64_t e_cur = e++;
                if ((int64_t)tw >= tmax) continue;
                if constexpr (Poda) {
                    if (r_inf_p[w] <= tw) continue;
                }
                if (vis_p[w]) continue;
                if (d + 1 > prof_loc) prof_loc = d + 1;
                int64_t lo_w, hi_w;
                if (faixa_saida_fast(off, ts, g_tmax, w, tw, tmax, lo_w, hi_w, avanco_loc)) {
                    topo.e = e;
                    vis_p[w] = 1;
                    bool next_multi = false;
                    if constexpr (Bundles) next_multi = multi || (next_t[e_cur] <= tmax_cap);
                    pilha.push_back({w, tw, lo_w, hi_w, next_multi});
                    desceu = true;
                    break;
                }
            }
            if (!desceu) {
                vis_p[topo.u] = 0;
                pilha.pop_back();
            }
        }
        avanco += avanco_loc;
        dp += dp_loc;
        // Combina em vez de sobrescrever: conta_bundles marca o transbordamento direto em `transbordou`, e com `=`
        // um transbordamento da DP era apagado (a saída virava "Total, 0" com código 0 em vez do código 4).
        prof_max = std::max(prof_max, prof_loc);
        transbordou = transbordou || transb_loc;
    }

    template <bool Poda, bool Bundles>
    inline void semente(int32_t s, int32_t v, int32_t t0, int64_t delta, const int32_t *__restrict__ r_inf_p) {
        const int64_t tmax = (int64_t)t0 + delta;
        if ((int64_t)t0 >= tmax) return;
        if constexpr (Poda) {
            if (r_inf_p[v] <= t0) return;
        }
        if (prof_max < 1) prof_max = 1;
        int64_t lo0, hi0;
        if (!faixa_saida_fast(g.off.data(), g.ts.data(), g.t_max, v, t0, tmax, lo0, hi0, avanco)) return;
        ContextoDFS &ctx = *ctx_todos[0];
        ctx.vis[v] = 1;
        ctx.pilha.clear();
        ctx.pilha.push_back({v, t0, lo0, hi0, false});
        executa_pilha<Poda, Bundles>(ctx, s, t0, delta, r_inf_p);
    }
};

// ==================== MODO 1 & 2: COARSE & LPT (SCHEDULE CONFIGURÁVEL) ====================
template <bool Poda, bool Bundles>
void roda_grupos_sched(std::vector<std::unique_ptr<EstadoThread>> &estados,
                       const Grafo &g, const OpcoesPar &o, const std::vector<Grupo> &grupos) {
    omp_set_schedule(o.sched_kind, o.chunk);
    #pragma omp parallel num_threads(o.threads)
    {
        int tid = omp_get_thread_num();
        EstadoThread &st = *estados[tid];
        double ta0 = agora();
        if constexpr (Poda) {
            #pragma omp for schedule(runtime) nowait
            for (size_t gi = 0; gi < grupos.size(); ++gi) {
                const Grupo &gr = grupos[gi];
                int32_t lo = g.ts[gr.ini];
                int32_t T = (int32_t)std::min<int64_t>((int64_t)g.ts[gr.fim - 1] + o.delta, (int64_t)g.t_max);
                st.bfs_reversa(gr.s, lo, T);
                if (st.tocados.empty()) continue;
                const int32_t *rptr = st.r_inf.data();
                for (int64_t e = gr.ini; e < gr.fim; ++e)
                    st.semente<Poda, Bundles>(gr.s, g.dst[e], g.ts[e], o.delta, rptr);
                st.limpa_reversa();
            }
        } else {
            #pragma omp for schedule(runtime) nowait
            for (int32_t s = 0; s < g.n; ++s)
                for (int64_t e = g.off[s]; e < g.off[s + 1]; ++e)
                    st.semente<Poda, Bundles>(s, g.dst[e], g.ts[e], o.delta, nullptr);
        }
        st.tempo_ativo += agora() - ta0;
    }
}

// ==================== MODO 3: MID-GRAINED SEED PARALLELISM (SHARED R∞) ====================
struct StatsLB {
    uint64_t lb_groups = 0;
    uint64_t max_f1 = 0;
    uint64_t max_f2 = 0;
};

template <bool Poda, bool Bundles>
void roda_seeds(std::vector<std::unique_ptr<EstadoThread>> &estados,
                const Grafo &g, const OpcoesPar &o, const std::vector<Grupo> &grupos, StatsLB &slb) {
    const int T = o.threads;
    std::vector<size_t> grandes, leves;
    grandes.reserve(1024);
    leves.reserve(grupos.size());
    for (size_t gi = 0; gi < grupos.size(); ++gi) {
        if (grupos[gi].fim - grupos[gi].ini >= o.seed_min) grandes.push_back(gi);
        else leves.push_back(gi);
    }

    // Fase A: grupos com muitas sementes calculam R∞ uma única vez e dividem [gr.ini, gr.fim) entre todas as threads.
    EstadoThread bfs_owner(g, Poda);
    for (size_t gi : grandes) {
        const Grupo &gr = grupos[gi];
        double tb0 = agora();
        if constexpr (Poda) {
            int32_t lo = g.ts[gr.ini];
            int32_t Tmax = (int32_t)std::min<int64_t>((int64_t)g.ts[gr.fim - 1] + o.delta, (int64_t)g.t_max);
            bfs_owner.bfs_reversa(gr.s, lo, Tmax);
            if (bfs_owner.tocados.empty()) {
                estados[0]->tempo_ativo += agora() - tb0;
                continue;
            }
        }
        const int32_t *rptr = Poda ? bfs_owner.r_inf.data() : nullptr;
        estados[0]->tempo_ativo += agora() - tb0;
        slb.lb_groups++;
        slb.max_f1 = std::max<uint64_t>(slb.max_f1, (uint64_t)(gr.fim - gr.ini));

        #pragma omp parallel num_threads(T)
        {
            int tid = omp_get_thread_num();
            EstadoThread &st = *estados[tid];
            double ta0 = agora();
            #pragma omp for schedule(dynamic, 1) nowait
            for (int64_t e = gr.ini; e < gr.fim; ++e)
                st.semente<Poda, Bundles>(gr.s, g.dst[e], g.ts[e], o.delta, rptr);
            st.tempo_ativo += agora() - ta0;
        }
        if constexpr (Poda) bfs_owner.limpa_reversa();
    }
    estados[0]->reverso += bfs_owner.reverso;

    // Fase B: grupos menores em paralelo dinâmico preservando ordem CSR.
    if (!leves.empty()) {
        omp_set_schedule(o.sched_kind, o.chunk);
        #pragma omp parallel num_threads(T)
        {
            int tid = omp_get_thread_num();
            EstadoThread &st = *estados[tid];
            double ta0 = agora();
            #pragma omp for schedule(runtime) nowait
            for (size_t li = 0; li < leves.size(); ++li) {
                const Grupo &gr = grupos[leves[li]];
                if constexpr (Poda) {
                    int32_t lo = g.ts[gr.ini];
                    int32_t Tmax = (int32_t)std::min<int64_t>((int64_t)g.ts[gr.fim - 1] + o.delta, (int64_t)g.t_max);
                    st.bfs_reversa(gr.s, lo, Tmax);
                    if (st.tocados.empty()) continue;
                    const int32_t *rptr = st.r_inf.data();
                    for (int64_t e = gr.ini; e < gr.fim; ++e)
                        st.semente<Poda, Bundles>(gr.s, g.dst[e], g.ts[e], o.delta, rptr);
                    st.limpa_reversa();
                } else {
                    for (int64_t e = gr.ini; e < gr.fim; ++e)
                        st.semente<Poda, Bundles>(gr.s, g.dst[e], g.ts[e], o.delta, nullptr);
                }
            }
            st.tempo_ativo += agora() - ta0;
        }
    }
}

// ==================== MODO 4: HYBRID SHALLOW GUNROCK-LB + DFS ====================
struct PathL1 {
    int32_t v;
    int32_t t0;
    int32_t tmax_cap;
    int64_t lo, hi;
};

struct PathL2 {
    int32_t v, w;
    int32_t t0, tw;
    int32_t tmax_cap;
    int64_t lo, hi;
    bool multi;
};

template <bool Poda, bool Bundles>
void roda_hybrid_lb(std::vector<std::unique_ptr<EstadoThread>> &estados,
                    const Grafo &g, const OpcoesPar &o, const std::vector<Grupo> &grupos, StatsLB &slb) {
    const int T = o.threads;
    size_t n_heavy = 0;
    const size_t max_heavy_cand = std::min<size_t>(grupos.size(), (size_t)std::max(128, 32 * T));
    while (n_heavy < max_heavy_cand && grupos[n_heavy].est_work >= (uint64_t)o.lb_min_edges) ++n_heavy;

    EstadoThread bfs_owner(g, Poda);
    std::vector<PathL1> F1;
    std::vector<int64_t> P1;
    std::vector<std::vector<PathL2>> F2_locais((size_t)T);
    std::vector<PathL2> F2;
    std::vector<int64_t> P2;
    std::vector<size_t> grupos_leves;
    grupos_leves.reserve(grupos.size());

    const int64_t *__restrict__ off = g.off.data();
    const int32_t *__restrict__ dst = g.dst.data();
    const int32_t *__restrict__ ts = g.ts.data();
    const int32_t *__restrict__ prev_t = g.prev_t.data();
    const int32_t *__restrict__ next_t = g.next_t.data();
    const int32_t g_tmax = g.t_max;

    for (size_t gi = 0; gi < n_heavy; ++gi) {
        const Grupo &gr = grupos[gi];
        double tb0 = agora();
        if constexpr (Poda) {
            int32_t lo = ts[gr.ini];
            int32_t Tmax = (int32_t)std::min<int64_t>((int64_t)ts[gr.fim - 1] + o.delta, (int64_t)g_tmax);
            bfs_owner.bfs_reversa(gr.s, lo, Tmax);
            if (bfs_owner.tocados.empty()) {
                estados[0]->tempo_ativo += agora() - tb0;
                continue;
            }
        }
        const int32_t *rptr = Poda ? bfs_owner.r_inf.data() : nullptr;

        F1.clear();
        P1.clear();
        P1.push_back(0);
        for (int64_t e = gr.ini; e < gr.fim; ++e) {
            int32_t t0 = ts[e], v = dst[e];
            int64_t tmax = (int64_t)t0 + o.delta;
            if ((int64_t)t0 >= tmax) continue;
            if (Poda && rptr[v] <= t0) continue;
            int64_t lo0, hi0;
            if (!faixa_saida_fast(off, ts, g_tmax, v, t0, tmax, lo0, hi0, bfs_owner.avanco)) continue;
            int32_t tmax_cap = (int32_t)std::min<int64_t>(tmax, g_tmax);
            F1.push_back({v, t0, tmax_cap, lo0, hi0});
            P1.push_back(P1.back() + (hi0 - lo0));
        }
        int64_t W1 = P1.back();
        estados[0]->tempo_ativo += agora() - tb0;
        if (W1 == 0) {
            if constexpr (Poda) bfs_owner.limpa_reversa();
            continue;
        }
        if (W1 < o.lb_min_edges) {
            if constexpr (Poda) bfs_owner.limpa_reversa();
            grupos_leves.push_back(gi);
            continue;
        }
        slb.lb_groups++;
        slb.max_f1 = std::max<uint64_t>(slb.max_f1, F1.size());

        bool usa_l2 = (o.lb_depth >= 2 && W1 <= o.lb_max_f2);
        if (!usa_l2) {
            const int64_t blk = std::max<int64_t>(1, std::min<int64_t>(32, W1 / (16 * T)));
            const int64_t nblk = (W1 + blk - 1) / blk;

            #pragma omp parallel num_threads(T)
            {
                int tid = omp_get_thread_num();
                EstadoThread &st = *estados[tid];
                ContextoDFS &ctx = *st.ctx_todos[0];
                double ta0 = agora();

                #pragma omp for schedule(dynamic, 1) nowait
                for (int64_t b = 0; b < nblk; ++b) {
                    int64_t idx = b * blk;
                    int64_t idx_end = std::min(W1, idx + blk);
                    size_t i = (size_t)(std::upper_bound(P1.begin(), P1.end(), idx) - P1.begin()) - 1;
                    for (; idx < idx_end; ++idx) {
                        while (idx >= P1[i + 1]) ++i;
                        const PathL1 &p1 = F1[i];
                        int64_t e = p1.lo + (idx - P1[i]);
                        if (Bundles && prev_t[e] > p1.t0) continue;
                        int32_t w = dst[e];
                        if (w == gr.s) {
                            uint64_t conta = 1;
                            if (Bundles && next_t[e] <= p1.tmax_cap) {
                                ++st.dp;
                                auto [b0, b1] = faixa_bundle_ro(g, p1.v, gr.s, p1.t0, p1.tmax_cap);
                                conta = (uint64_t)(b1 - b0);
                            }
                            soma_u64(st.hist[2], conta, st.transbordou);
                            st.prof_max = std::max(st.prof_max, 2);
                            continue;
                        }
                        int32_t tw = ts[e];
                        int64_t tmax = (int64_t)p1.t0 + o.delta;
                        if ((int64_t)tw >= tmax) continue;
                        if (Poda && rptr[w] <= tw) continue;
                        if (w == p1.v) continue;
                        int64_t lo_w, hi_w;
                        if (!faixa_saida_fast(off, ts, g_tmax, w, tw, tmax, lo_w, hi_w, st.avanco)) continue;
                        st.prof_max = std::max(st.prof_max, 2);
                        ctx.vis[p1.v] = 1;
                        ctx.vis[w] = 1;
                        ctx.pilha.clear();
                        ctx.pilha.push_back({p1.v, p1.t0, 0, 0, false});
                        ctx.pilha.push_back({w, tw, lo_w, hi_w, Bundles && (next_t[e] <= p1.tmax_cap)});
                        st.executa_pilha<Poda, Bundles>(ctx, gr.s, p1.t0, o.delta, rptr);
                    }
                }
                st.tempo_ativo += agora() - ta0;
            }
        } else {
            #pragma omp parallel num_threads(T)
            {
                int tid = omp_get_thread_num();
                EstadoThread &st = *estados[tid];
                auto &loc = F2_locais[tid];
                loc.clear();
                double ta0 = agora();

                int64_t chunk = (W1 + T - 1) / T;
                int64_t beg = (int64_t)tid * chunk;
                int64_t end = std::min(W1, beg + chunk);
                if (beg < end) {
                    size_t i = (size_t)(std::upper_bound(P1.begin(), P1.end(), beg) - P1.begin()) - 1;
                    for (int64_t idx = beg; idx < end; ++idx) {
                        while (idx >= P1[i + 1]) ++i;
                        const PathL1 &p1 = F1[i];
                        int64_t e = p1.lo + (idx - P1[i]);
                        if (Bundles && prev_t[e] > p1.t0) continue;
                        int32_t w = dst[e];
                        if (w == gr.s) {
                            uint64_t conta = 1;
                            if (Bundles && next_t[e] <= p1.tmax_cap) {
                                ++st.dp;
                                auto [b0, b1] = faixa_bundle_ro(g, p1.v, gr.s, p1.t0, p1.tmax_cap);
                                conta = (uint64_t)(b1 - b0);
                            }
                            soma_u64(st.hist[2], conta, st.transbordou);
                            st.prof_max = std::max(st.prof_max, 2);
                            continue;
                        }
                        int32_t tw = ts[e];
                        int64_t tmax = (int64_t)p1.t0 + o.delta;
                        if ((int64_t)tw >= tmax) continue;
                        if (Poda && rptr[w] <= tw) continue;
                        if (w == p1.v) continue;
                        int64_t lo_w, hi_w;
                        if (!faixa_saida_fast(off, ts, g_tmax, w, tw, tmax, lo_w, hi_w, st.avanco)) continue;
                        st.prof_max = std::max(st.prof_max, 2);
                        loc.push_back({p1.v, w, p1.t0, tw, p1.tmax_cap, lo_w, hi_w,
                                       Bundles && (next_t[e] <= p1.tmax_cap)});
                    }
                }
                st.tempo_ativo += agora() - ta0;
            }

            double tc0 = agora();
            size_t tot_f2 = 0;
            for (int t = 0; t < T; ++t) tot_f2 += F2_locais[t].size();
            F2.clear();
            F2.reserve(tot_f2);
            P2.clear();
            P2.reserve(tot_f2 + 1);
            P2.push_back(0);
            for (int t = 0; t < T; ++t) {
                for (const PathL2 &p2 : F2_locais[t]) {
                    F2.push_back(p2);
                    P2.push_back(P2.back() + (p2.hi - p2.lo));
                }
            }
            int64_t W2 = P2.back();
            slb.max_f2 = std::max<uint64_t>(slb.max_f2, F2.size());
            estados[0]->tempo_ativo += agora() - tc0;

            if (W2 > 0) {
                const int64_t blk = std::max<int64_t>(1, std::min<int64_t>(64, W2 / (32 * T)));
                const int64_t nblk = (W2 + blk - 1) / blk;

                #pragma omp parallel num_threads(T)
                {
                    int tid = omp_get_thread_num();
                    EstadoThread &st = *estados[tid];
                    ContextoDFS &ctx = *st.ctx_todos[0];
                    double ta0 = agora();

                    #pragma omp for schedule(dynamic, 1) nowait
                    for (int64_t b = 0; b < nblk; ++b) {
                        int64_t idx = b * blk;
                        int64_t idx_end = std::min(W2, idx + blk);
                        size_t i = (size_t)(std::upper_bound(P2.begin(), P2.end(), idx) - P2.begin()) - 1;
                        for (; idx < idx_end; ++idx) {
                            while (idx >= P2[i + 1]) ++i;
                            const PathL2 &p2 = F2[i];
                            int64_t e = p2.lo + (idx - P2[i]);
                            if (Bundles && prev_t[e] > p2.tw) continue;
                            int32_t z = dst[e];
                            if (z == gr.s) {
                                uint64_t conta = 1;
                                if (Bundles && (p2.multi || next_t[e] <= p2.tmax_cap)) {
                                    ++st.dp;
                                    conta = st.conta_bundles_2(p2.v, p2.w, gr.s, p2.t0, p2.tmax_cap);
                                }
                                soma_u64(st.hist[3], conta, st.transbordou);
                                st.prof_max = std::max(st.prof_max, 3);
                                continue;
                            }
                            int32_t tz = ts[e];
                            int64_t tmax = (int64_t)p2.t0 + o.delta;
                            if ((int64_t)tz >= tmax) continue;
                            if (Poda && rptr[z] <= tz) continue;
                            if (z == p2.v || z == p2.w) continue;
                            int64_t lo_z, hi_z;
                            if (!faixa_saida_fast(off, ts, g_tmax, z, tz, tmax, lo_z, hi_z, st.avanco)) continue;
                            st.prof_max = std::max(st.prof_max, 3);
                            ctx.vis[p2.v] = 1;
                            ctx.vis[p2.w] = 1;
                            ctx.vis[z] = 1;
                            ctx.pilha.clear();
                            ctx.pilha.push_back({p2.v, p2.t0, 0, 0, false});
                            ctx.pilha.push_back({p2.w, p2.tw, 0, 0, p2.multi});
                            ctx.pilha.push_back({z, tz, lo_z, hi_z,
                                                 Bundles && (p2.multi || next_t[e] <= p2.tmax_cap)});
                            st.executa_pilha<Poda, Bundles>(ctx, gr.s, p2.t0, o.delta, rptr);
                        }
                    }
                    st.tempo_ativo += agora() - ta0;
                }
            }
        }
        if constexpr (Poda) bfs_owner.limpa_reversa();
    }

    estados[0]->avanco += bfs_owner.avanco;
    estados[0]->reverso += bfs_owner.reverso;

    for (size_t gi = n_heavy; gi < grupos.size(); ++gi) grupos_leves.push_back(gi);
    if (!grupos_leves.empty()) {
        omp_set_schedule(o.sched_kind, o.chunk);
        #pragma omp parallel num_threads(T)
        {
            int tid = omp_get_thread_num();
            EstadoThread &st = *estados[tid];
            double ta0 = agora();
            #pragma omp for schedule(runtime) nowait
            for (size_t li = 0; li < grupos_leves.size(); ++li) {
                const Grupo &gr = grupos[grupos_leves[li]];
                if constexpr (Poda) {
                    int32_t lo = ts[gr.ini];
                    int32_t Tmax = (int32_t)std::min<int64_t>((int64_t)ts[gr.fim - 1] + o.delta, (int64_t)g_tmax);
                    st.bfs_reversa(gr.s, lo, Tmax);
                    if (st.tocados.empty()) continue;
                    const int32_t *rptr = st.r_inf.data();
                    for (int64_t e = gr.ini; e < gr.fim; ++e)
                        st.semente<Poda, Bundles>(gr.s, dst[e], ts[e], o.delta, rptr);
                    st.limpa_reversa();
                } else {
                    for (int64_t e = gr.ini; e < gr.fim; ++e)
                        st.semente<Poda, Bundles>(gr.s, dst[e], ts[e], o.delta, nullptr);
                }
            }
            st.tempo_ativo += agora() - ta0;
        }
    }
}

// ==================== MODO 5: FINE-GRAINED OPENMP TASKS (IDLE-GATED + CSR ORDER) ====================
struct PrefixoTarefa {
    int32_t s;
    int32_t t0;
    int64_t delta;
    const int32_t *r_inf_ptr;
    std::vector<Quadro> quadros;
};

template <bool Poda, bool Bundles>
void executa_pilha_com_doacao(std::vector<std::unique_ptr<EstadoThread>> &estados,
                              const Grafo &g, ContextoDFS &ctx,
                              int32_t s, int32_t t0, int64_t delta, const int32_t *__restrict__ r_inf_p,
                              std::atomic<int> &threads_ociosas, std::atomic<int> &tarefas_ativas,
                              int orcamento_tarefas) {
    int tid = omp_get_thread_num();
    EstadoThread &st = *estados[tid];
    const int64_t tmax = (int64_t)t0 + delta;
    const int32_t tmax_cap = (int32_t)std::min<int64_t>(tmax, g.t_max);
    const int32_t g_tmax = g.t_max;
    const int64_t *__restrict__ off = g.off.data();
    const int32_t *__restrict__ dst = g.dst.data();
    const int32_t *__restrict__ ts = g.ts.data();
    const int32_t *__restrict__ prev_t = g.prev_t.data();
    const int32_t *__restrict__ next_t = g.next_t.data();
    uint8_t *__restrict__ vis_p = ctx.vis.data();
    auto &pilha = ctx.pilha;
    uint64_t *__restrict__ hist_p = st.hist.data();
    size_t hist_sz = st.hist.size();
    uint64_t avanco_loc = 0;
    uint64_t dp_loc = 0;
    int prof_loc = st.prof_max;
    bool transb_loc = st.transbordou;

    uint32_t passos = 0;
    while (!pilha.empty()) {
        // Doação sob demanda: só verifica a cada 128 passos e só doa se houver pelo menos 1 thread ociosa
        // (evita criar centenas de milhares de tarefas inúteis quando os grupos já saturam todas as threads).
        if (__builtin_expect((++passos & 127u) == 0, 0) &&
            __builtin_expect(threads_ociosas.load(std::memory_order_relaxed) > 0, 0) &&
            tarefas_ativas.load(std::memory_order_relaxed) < orcamento_tarefas) {
            for (size_t lvl = 0; lvl < pilha.size(); ++lvl) {
                int64_t rem = pilha[lvl].hi - pilha[lvl].e;
                if (rem >= 2) {
                    int64_t mid = pilha[lvl].e + rem / 2;
                    auto pt = std::make_shared<PrefixoTarefa>();
                    pt->s = s;
                    pt->t0 = t0;
                    pt->delta = delta;
                    pt->r_inf_ptr = r_inf_p;
                    pt->quadros.reserve(lvl + 1);
                    for (size_t q = 0; q < lvl; ++q)
                        pt->quadros.push_back({pilha[q].u, pilha[q].a, 0, 0, pilha[q].multi});
                    pt->quadros.push_back({pilha[lvl].u, pilha[lvl].a, mid, pilha[lvl].hi, pilha[lvl].multi});
                    pilha[lvl].hi = mid;

                    tarefas_ativas.fetch_add(1, std::memory_order_relaxed);
                    st.tarefas_doadas++;

                    #pragma omp task firstprivate(pt) shared(estados, g, threads_ociosas, tarefas_ativas, orcamento_tarefas)
                    {
                        threads_ociosas.fetch_sub(1, std::memory_order_relaxed);
                        int ctid = omp_get_thread_num();
                        EstadoThread &cst = *estados[ctid];
                        cst.entra_ativo();
                        ContextoDFS *cctx = cst.adquire_ctx();
                        cctx->pilha.clear();
                        for (const Quadro &q : pt->quadros) {
                            cctx->vis[q.u] = 1;
                            cctx->pilha.push_back(q);
                        }
                        executa_pilha_com_doacao<Poda, Bundles>(
                            estados, g, *cctx, pt->s, pt->t0, pt->delta, pt->r_inf_ptr,
                            threads_ociosas, tarefas_ativas, orcamento_tarefas);
                        cst.devolve_ctx(cctx);
                        tarefas_ativas.fetch_sub(1, std::memory_order_relaxed);
                        cst.sai_ativo();
                        threads_ociosas.fetch_add(1, std::memory_order_relaxed);
                    }
                    // A criação da tarefa é um ponto de escalonamento: o runtime pode executar uma tarefa nesta
                    // mesma thread, e ela pode ter realocado st.hist (ciclo com 64 arestas ou mais).
                    hist_p = st.hist.data();
                    hist_sz = st.hist.size();
                    break;
                }
            }
        }

        const int d = (int)pilha.size();
        Quadro &topo = pilha.back();
        int64_t e = topo.e;
        const int64_t hi = topo.hi;
        const int32_t a = topo.a;
        const bool multi = topo.multi;
        bool desceu = false;
        while (e < hi) {
            if constexpr (Bundles) {
                if (prev_t[e] > a) { ++e; continue; }
            }
            const int32_t w = dst[e];
            if (w == s) {
                uint64_t conta = 1;
                if constexpr (Bundles) {
                    if (multi || next_t[e] <= tmax_cap) {
                        ++dp_loc;
                        conta = st.conta_bundles(pilha, s, t0, tmax_cap);
                    }
                }
                ++e;
                const size_t k = (size_t)(d + 1);
                if (__builtin_expect(k >= hist_sz, 0)) {
                    st.hist.resize(std::max(k + 1, hist_sz * 2), 0);
                    hist_p = st.hist.data();
                    hist_sz = st.hist.size();
                }
                soma_u64(hist_p[k], conta, transb_loc);
                if (d + 1 > prof_loc) prof_loc = d + 1;
                continue;
            }
            const int32_t tw = ts[e];
            const int64_t e_cur = e++;
            if ((int64_t)tw >= tmax) continue;
            if constexpr (Poda) {
                if (r_inf_p[w] <= tw) continue;
            }
            if (vis_p[w]) continue;
            if (d + 1 > prof_loc) prof_loc = d + 1;
            int64_t lo_w, hi_w;
            if (faixa_saida_fast(off, ts, g_tmax, w, tw, tmax, lo_w, hi_w, avanco_loc)) {
                topo.e = e;
                vis_p[w] = 1;
                bool next_multi = false;
                if constexpr (Bundles) next_multi = multi || (next_t[e_cur] <= tmax_cap);
                pilha.push_back({w, tw, lo_w, hi_w, next_multi});
                desceu = true;
                break;
            }
        }
        if (!desceu) {
            vis_p[topo.u] = 0;
            pilha.pop_back();
        }
    }
    st.avanco += avanco_loc;
    st.dp += dp_loc;
    // Combina em vez de sobrescrever (mesmo motivo de executa_pilha; também preserva o que uma tarefa executada
    // nesta thread num ponto de escalonamento tenha marcado).
    st.prof_max = std::max(st.prof_max, prof_loc);
    st.transbordou = st.transbordou || transb_loc;
}

template <bool Poda, bool Bundles>
void roda_tasks(std::vector<std::unique_ptr<EstadoThread>> &estados,
                const Grafo &g, const OpcoesPar &o, const std::vector<Grupo> &grupos) {
    const int T = o.threads;
    const int orcamento = 4 * T;
    const size_t blk_grp = (size_t)std::max(1, o.chunk);
    std::atomic<int> threads_ociosas{0};
    std::atomic<int> tarefas_ativas{0};
    std::atomic<size_t> prox_grupo{0};

    #pragma omp parallel num_threads(T)
    {
        int tid = omp_get_thread_num();
        EstadoThread &st = *estados[tid];
        const int64_t *off = g.off.data();
        const int32_t *dst = g.dst.data();
        const int32_t *ts = g.ts.data();
        const int32_t g_tmax = g.t_max;

        while (true) {
            size_t g0 = prox_grupo.fetch_add(blk_grp, std::memory_order_relaxed);
            if (g0 >= grupos.size()) break;
            size_t g1 = std::min(grupos.size(), g0 + blk_grp);

            for (size_t gi = g0; gi < g1; ++gi) {
                const Grupo &gr = grupos[gi];
                st.entra_ativo();
                if constexpr (Poda) {
                    int32_t lo = ts[gr.ini];
                    int32_t Tmax = (int32_t)std::min<int64_t>((int64_t)ts[gr.fim - 1] + o.delta, (int64_t)g_tmax);
                    st.bfs_reversa(gr.s, lo, Tmax);
                    if (st.tocados.empty()) { st.sai_ativo(); continue; }
                }
                const int32_t *rptr = Poda ? st.r_inf.data() : nullptr;

                // Se nenhuma thread estiver ociosa e não houver tarefas pendentes deste grupo, evita
                // custo de sincronização do taskgroup? Não: entrar no taskgroup vazio no libgomp é barato,
                // e garante segurança total caso alguma thread fique ociosa no meio de um grupo gigante.
                bool doou_aqui = false;
                uint64_t antes = st.tarefas_doadas;
                #pragma omp taskgroup
                {
                    for (int64_t e = gr.ini; e < gr.fim; ++e) {
                        int32_t v = dst[e], t0 = ts[e];
                        int64_t tmax = (int64_t)t0 + o.delta;
                        if ((int64_t)t0 >= tmax) continue;
                        if constexpr (Poda) {
                            if (rptr[v] <= t0) continue;
                        }
                        if (st.prof_max < 1) st.prof_max = 1;
                        int64_t lo0, hi0;
                        if (!faixa_saida_fast(off, ts, g_tmax, v, t0, tmax, lo0, hi0, st.avanco)) continue;

                        ContextoDFS *ctx = st.adquire_ctx();
                        ctx->pilha.clear();
                        ctx->vis[v] = 1;
                        ctx->pilha.push_back({v, t0, lo0, hi0, false});
                        executa_pilha_com_doacao<Poda, Bundles>(
                            estados, g, *ctx, gr.s, t0, o.delta, rptr,
                            threads_ociosas, tarefas_ativas, orcamento);
                        st.devolve_ctx(ctx);
                    }
                    doou_aqui = (st.tarefas_doadas > antes);
                    if (doou_aqui) {
                        st.sai_ativo();
                        threads_ociosas.fetch_add(1, std::memory_order_relaxed);
                    }
                }
                if (doou_aqui) {
                    threads_ociosas.fetch_sub(1, std::memory_order_relaxed);
                    st.entra_ativo();
                }
                if constexpr (Poda) st.limpa_reversa();
                st.sai_ativo();
            }
        }
        // Sinaliza ociosidade antes da barreira implícita para que retardatárias doem subárvores imediatamente.
        threads_ociosas.fetch_add(1, std::memory_order_relaxed);
    }
}

// ==================== MODO 6: DIAGNÓSTICO DE FRONTEIRA (RAM POR PROFUNDIDADE) ====================
void roda_frontier_stats(const Grafo &g, const OpcoesPar &o, const std::vector<Grupo> &grupos) {
    EstadoThread st(g, o.poda != 0);
    struct CandGrupo { size_t gi; size_t tocados; int64_t w1; uint64_t score; };
    std::vector<CandGrupo> cands;
    uint64_t sum_tocados = 0, grupos_nao_vazios = 0;
    size_t max_tocados = 0;
    for (size_t gi = 0; gi < grupos.size(); ++gi) {
        const Grupo &gr = grupos[gi];
        int32_t lo = g.ts[gr.ini];
        int32_t Tmax = (int32_t)std::min<int64_t>((int64_t)g.ts[gr.fim - 1] + o.delta, (int64_t)g.t_max);
        if (o.poda) {
            st.bfs_reversa(gr.s, lo, Tmax);
            if (st.tocados.empty()) continue;
        }
        size_t toc = st.tocados.size();
        sum_tocados += toc;
        max_tocados = std::max(max_tocados, toc);
        grupos_nao_vazios++;
        int64_t w1 = 0;
        const int32_t *rptr = o.poda ? st.r_inf.data() : nullptr;
        for (int64_t e = gr.ini; e < gr.fim; ++e) {
            int32_t v = g.dst[e], t0 = g.ts[e];
            int64_t tmax = (int64_t)t0 + o.delta;
            if ((int64_t)t0 >= tmax) continue;
            if (o.poda && rptr[v] <= t0) continue;
            int64_t lo0, hi0;
            if (faixa_saida_fast(g.off.data(), g.ts.data(), g.t_max, v, t0, tmax, lo0, hi0, st.avanco))
                w1 += (hi0 - lo0);
        }
        if (w1 > 0) cands.push_back({gi, toc, w1, (uint64_t)toc * (uint64_t)w1});
        if (o.poda) st.limpa_reversa();
    }
    std::sort(cands.begin(), cands.end(), [](const CandGrupo &a, const CandGrupo &b) {
        return a.score > b.score;
    });

    double avg_toc = grupos_nao_vazios ? (double)sum_tocados / (double)grupos_nao_vazios : 0.0;
    printf("# Resumo da fronteira de VÉRTICES (bfs_reversa): n=%d, grupos=%zu, nao_vazios=%llu, "
           "avg_tocados=%.1f (%.3f%% de n), max_tocados=%zu (%.2f%% de n)\n",
           g.n, grupos.size(), (unsigned long long)grupos_nao_vazios,
           avg_toc, 100.0 * avg_toc / std::max(1, g.n),
           max_tocados, 100.0 * (double)max_tocados / std::max(1, g.n));

    int top_k = std::min<int>(o.fs_top_groups, (int)cands.size());
    for (int ci = 0; ci < top_k; ++ci) {
        const Grupo &gr = grupos[cands[(size_t)ci].gi];
        int32_t lo = g.ts[gr.ini];
        int32_t Tmax = (int32_t)std::min<int64_t>((int64_t)g.ts[gr.fim - 1] + o.delta, (int64_t)g.t_max);
        if (o.poda) st.bfs_reversa(gr.s, lo, Tmax);
        const int32_t *rptr = o.poda ? st.r_inf.data() : nullptr;

        printf("\nTop Grupo #%d (real): s=%d, seeds=%lld, W1=%lld, r_inf_tocados=%zu (%.2f%% de n=%d)\n",
               ci, gr.s, (long long)(gr.fim - gr.ini), (long long)cands[(size_t)ci].w1,
               st.tocados.size(), 100.0 * (double)st.tocados.size() / std::max(1, g.n), g.n);
        printf("depth, active_paths, candidate_out_edges, cycles_closed_at_depth+1, frontier_mem_MB, status\n");

        std::vector<int32_t> cur_verts, cur_t0, cur_tcur;
        std::vector<int64_t> cur_lo, cur_hi;
        uint64_t cand_edges = 0;
        for (int64_t e = gr.ini; e < gr.fim; ++e) {
            int32_t v = g.dst[e], t0 = g.ts[e];
            int64_t tmax = (int64_t)t0 + o.delta;
            if ((int64_t)t0 >= tmax) continue;
            if (o.poda && rptr[v] <= t0) continue;
            int64_t lo0, hi0;
            if (!faixa_saida_fast(g.off.data(), g.ts.data(), g.t_max, v, t0, tmax, lo0, hi0, st.avanco)) continue;
            cur_verts.push_back(v);
            cur_t0.push_back(t0);
            cur_tcur.push_back(t0);
            cur_lo.push_back(lo0);
            cur_hi.push_back(hi0);
            cand_edges += (uint64_t)(hi0 - lo0);
        }

        for (int depth = 1; depth <= o.fs_max_depth; ++depth) {
            size_t npaths = cur_t0.size();
            if (npaths == 0) break;
            double mem_mb = (double)npaths * (double)(depth * 4 + 24) / (1024.0 * 1024.0);
            std::vector<int32_t> nxt_verts, nxt_t0, nxt_tcur;
            std::vector<int64_t> nxt_lo, nxt_hi;
            uint64_t closed = 0, nxt_cand = 0;
            bool truncado = false;

            for (size_t i = 0; i < npaths; ++i) {
                int32_t t0 = cur_t0[i];
                int64_t tmax = (int64_t)t0 + o.delta;
                const int32_t *vp = cur_verts.data() + i * (size_t)depth;
                for (int64_t e = cur_lo[i]; e < cur_hi[i]; ++e) {
                    int32_t w = g.dst[e];
                    if (w == gr.s) { ++closed; continue; }
                    int32_t tw = g.ts[e];
                    if ((int64_t)tw >= tmax) continue;
                    if (o.poda && rptr[w] <= tw) continue;
                    bool rep = false;
                    for (int q = 0; q < depth; ++q) if (vp[q] == w) { rep = true; break; }
                    if (rep) continue;
                    int64_t lo_w, hi_w;
                    if (!faixa_saida_fast(g.off.data(), g.ts.data(), g.t_max, w, tw, tmax, lo_w, hi_w, st.avanco)) continue;
                    if ((int64_t)nxt_t0.size() >= o.fs_max_paths) { truncado = true; break; }
                    nxt_verts.insert(nxt_verts.end(), vp, vp + depth);
                    nxt_verts.push_back(w);
                    nxt_t0.push_back(t0);
                    nxt_tcur.push_back(tw);
                    nxt_lo.push_back(lo_w);
                    nxt_hi.push_back(hi_w);
                    nxt_cand += (uint64_t)(hi_w - lo_w);
                }
                if (truncado) break;
            }
            printf("%d, %zu, %llu, %llu, %.2f, %s\n",
                   depth, npaths, (unsigned long long)cand_edges, (unsigned long long)closed,
                   mem_mb, truncado ? "CAP_EXCEEDED_NEXT" : "ok");
            if (truncado) break;
            cur_verts.swap(nxt_verts);
            cur_t0.swap(nxt_t0);
            cur_tcur.swap(nxt_tcur);
            cur_lo.swap(nxt_lo);
            cur_hi.swap(nxt_hi);
            cand_edges = nxt_cand;
        }
        if (o.poda) st.limpa_reversa();
    }
}

template <bool Poda, bool Bundles>
void despacha(std::vector<std::unique_ptr<EstadoThread>> &estados,
              const Grafo &g, const OpcoesPar &o, const std::vector<Grupo> &grupos, StatsLB &slb) {
    switch (o.modo) {
        case Modo::Coarse:
        case Modo::Lpt:
            roda_grupos_sched<Poda, Bundles>(estados, g, o, grupos);
            break;
        case Modo::Seeds:
            roda_seeds<Poda, Bundles>(estados, g, o, grupos, slb);
            break;
        case Modo::HybridLB:
            roda_hybrid_lb<Poda, Bundles>(estados, g, o, grupos, slb);
            break;
        case Modo::Tasks:
            roda_tasks<Poda, Bundles>(estados, g, o, grupos);
            break;
        case Modo::FrontierStats:
            break;
    }
}

}  // namespace

int main(int argc, char **argv) {
    OpcoesPar o = le_opcoes_par(argc, argv);
    double t0 = agora();
    Grafo g = le_grafo(o.arquivo);
    double t1 = agora();

    std::vector<Grupo> grupos;
    if (o.poda || o.modo == Modo::Seeds || o.modo == Modo::HybridLB ||
        o.modo == Modo::Tasks || o.modo == Modo::FrontierStats) {
        const bool precisa_est = (o.sort_grupos != 0 || o.modo == Modo::HybridLB);
        for (int32_t s = 0; s < g.n; ++s) {
            int64_t e = g.off[s];
            while (e < g.off[s + 1]) {
                int64_t balde = (int64_t)g.ts[e] / o.balde, j = e + 1;
                while (j < g.off[s + 1] && (int64_t)g.ts[j] / o.balde == balde) ++j;
                uint64_t est = 0;
                if (precisa_est) {
                    for (int64_t k = e; k < j; ++k) {
                        int32_t v = g.dst[k];
                        est += 1u + (uint64_t)(g.off[v + 1] - g.off[v]);
                    }
                }
                grupos.push_back({s, e, j, est});
                e = j;
            }
        }
    }

    if (o.sort_grupos && !grupos.empty()) {
        std::sort(grupos.begin(), grupos.end(), [](const Grupo &a, const Grupo &b) {
            if (a.est_work != b.est_work) return a.est_work > b.est_work;
            if (a.s != b.s) return a.s < b.s;
            return a.ini < b.ini;
        });
    }

    if (o.modo == Modo::FrontierStats) {
        roda_frontier_stats(g, o, grupos);
        return 0;
    }

    std::vector<std::unique_ptr<EstadoThread>> estados((size_t)o.threads);
    #pragma omp parallel num_threads(o.threads)
    {
        int tid = omp_get_thread_num();
        estados[tid] = std::make_unique<EstadoThread>(g, o.poda != 0);
    }

    StatsLB slb;
    if (o.poda && o.bundles) despacha<true, true>(estados, g, o, grupos, slb);
    else if (o.poda) despacha<true, false>(estados, g, o, grupos, slb);
    else if (o.bundles) despacha<false, true>(estados, g, o, grupos, slb);
    else despacha<false, false>(estados, g, o, grupos, slb);

    std::vector<uint64_t> hist_total(64, 0);
    uint64_t avanco = 0, reverso = 0, dp = 0, tarefas_doadas = 0;
    int prof_max = 0;
    bool transbordou = false;
    double t_min = 1e30, t_max = 0.0, t_sum = 0.0;
    std::vector<double> tempos_thr;  // apresentação: tempo ativo de cada thread
    int threads_reais = 0;  // o runtime pode dar menos threads que -n (OMP_THREAD_LIMIT)
    for (int t = 0; t < o.threads; ++t) {
        if (!estados[t]) continue;
        ++threads_reais;
        const EstadoThread &st = *estados[t];
        if (st.hist.size() > hist_total.size()) hist_total.resize(st.hist.size(), 0);
        for (size_t k = 0; k < st.hist.size(); ++k) soma_u64(hist_total[k], st.hist[k], transbordou);
        avanco += st.avanco;
        reverso += st.reverso;
        dp += st.dp;
        tarefas_doadas += st.tarefas_doadas;
        prof_max = std::max(prof_max, st.prof_max);
        transbordou = transbordou || st.transbordou;
        t_min = std::min(t_min, st.tempo_ativo);
        t_max = std::max(t_max, st.tempo_ativo);
        t_sum += st.tempo_ativo;
        tempos_thr.push_back(st.tempo_ativo);
    }
    double t2 = agora();

    if (transbordou) {
        fprintf(stderr, "TRANSBORDOU: uma contagem passou de 2^64 − 1. Nenhum total foi impresso.\n");
        return 4;
    }
    double t_avg = t_sum / std::max(1, threads_reais);
    double imbal = (t_avg > 1e-9) ? (t_max / t_avg) : 1.0;

    imprime_histograma(hist_total);
    fprintf(stderr, "Leitura: %.3f s (n=%d, m=%lld)\n", t1 - t0, g.n, (long long)g.m);
    fprintf(stderr,
            "Contagem: %.3f s (modo=%s, n=%d, sched=%s, chunk=%d, sort=%d, delta=%lld, poda=%d, balde=%lld, "
            "grupos=%zu, bundles=%d, dp=%llu, prof_max=%d, avanco=%llu, reverso=%llu)\n",
            t2 - t1, o.modo_nome, o.threads, o.sched_nome, o.chunk, o.sort_grupos, (long long)o.delta, o.poda,
            (long long)o.balde, grupos.size(), o.bundles, (unsigned long long)dp, prof_max,
            (unsigned long long)avanco, (unsigned long long)reverso);
    fprintf(stderr,
            "Balanceamento: t_min=%.3f s, t_avg=%.3f s, t_max=%.3f s, imbalance=%.3fx, tarefas_doadas=%llu, "
            "lb_groups=%llu, lb_max_f1=%llu, lb_max_f2=%llu\n",
            t_min, t_avg, t_max, imbal, (unsigned long long)tarefas_doadas,
            (unsigned long long)slb.lb_groups, (unsigned long long)slb.max_f1, (unsigned long long)slb.max_f2);
    fprintf(stderr, "Tempos por thread:");
    for (double x : tempos_thr) fprintf(stderr, " %.4f", x);
    fprintf(stderr, "\n");
    return 0;
}
