// Contagem de ciclos temporais na CPU (OpenMP), com e sem poda reversa por grupo.
// Modo completo (-k 0, padrão): BFS reversa estabilizada (R_inf), DFS sem limite,
// OpenMP fino por doação de subárvores e opção de bundles (-bundles 1, DP no fechamento).
// Modo limitado (-k K, K >= 2): ablação com no máximo K arestas.

#include "grafo.hpp"

#include <omp.h>

#include <algorithm>
#include <atomic>
#include <climits>
#include <cstdint>
#include <cstdio>
#include <memory>
#include <utility>
#include <vector>

namespace {

struct Grupo {
    int32_t s;
    int64_t ini, fim;
};

struct Frame {
    int32_t u;
    int64_t e;
    int64_t hi;
};

// Quadro da pilha no modo completo com bundles (-bundles 1): guarda também o tempo mais cedo
// de chegada em u (a) e o bit multi (algum passo até u teve paralela dentro da janela).
struct FrameBundle {
    int32_t u;
    int32_t a;
    int64_t e;
    int64_t hi;
    uint8_t multi;
};

// Contexto de uma DFS ativa no modo completo (-k 0). Cada tarefa em andamento precisa do próprio
// vis[] e da própria pilha, porque num ponto de escalonamento a thread pode suspender uma tarefa
// e executar outra com caminho diferente.
struct ContextoDFS {
    std::vector<uint8_t> vis;
    std::vector<Frame> pilha;
    std::vector<FrameBundle> pilha_b;

    ContextoDFS(int32_t n, bool bundles) : vis((size_t)n, 0) {
        if (bundles) pilha_b.reserve(64);
        else pilha.reserve(64);
    }

    template <bool Bundles>
    auto &obtem_pilha() {
        if constexpr (Bundles) return pilha_b;
        else return pilha;
    }
};

// Algum transbordamento de 64 bits em alguma thread (marcado na redução final, dentro do omp critical).
static bool g_transbordou = false;
// Conferência do R∞ com a GPU (CICLOS_CONFERE=1): mesma soma de src/gpu/dfs.cuh, com o id original do vértice.
static bool g_confere = getenv("CICLOS_CONFERE") && atoi(getenv("CICLOS_CONFERE")) != 0;
static uint64_t g_hash_rotulos = 0;
static inline uint64_t mistura(uint64_t z) {
    z += 0x9e3779b97f4a7c15ULL;
    z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ULL;
    z = (z ^ (z >> 27)) * 0x94d049bb133111ebULL;
    return z ^ (z >> 31);
}
static inline uint64_t item_rotulo(uint64_t grupo, int32_t x, int32_t r) {
    return mistura((grupo << 32) ^ mistura(((uint64_t)(uint32_t)x << 32) | (uint32_t)r));
}

// Estado local de cada thread para a DFS e para a poda reversa.
struct EstadoThread {
    uint64_t hash_rotulos = 0;
    const Grafo &g;
    int k;
    int max_r;   // k - 2 (0 quando k <= 2)
    int stride;  // max_r + 1: coluna 0 guarda melhor R visto; colunas 1..max_r guardam R[r][x]
    bool usa_bundles = false;

    std::vector<uint64_t> hist;
    uint64_t avanco = 0;
    uint64_t reverso = 0;
    uint64_t tarefas = 0;
    uint64_t dp_chamadas = 0;
    bool transbordou = false;  // alguma soma da DP ou do histograma passou de 2^64 − 1
    int prof_max = 0;

    std::vector<int32_t> path;
    std::vector<uint8_t> vis;  // usado no modo -k K (quando UsaVis)
    // Pool de contextos da thread para o modo completo (-k 0), criados sob demanda.
    std::vector<std::unique_ptr<ContextoDFS>> ctx_todos;
    std::vector<ContextoDFS *> ctx_livres;
    // Vetores de rascunho por thread para a DP de bundles (sem alocação por ciclo).
    std::vector<uint64_t> dp_prev, dp_cur;

    // Arrays densos da poda reversa: r_tab no modo -k K (K >= 3); r_inf/na_cand no modo -k 0.
    std::vector<int32_t> r_tab;
    std::vector<int32_t> r_inf;
    std::vector<uint8_t> na_cand;
    std::vector<int32_t> tocados;
    std::vector<int32_t> cand;
    std::vector<std::pair<int32_t, int32_t>> front_cur, front_prox;

    int32_t s_atual = 0;
    int64_t tmax_atual = 0;

    EstadoThread(const Grafo &grafo, int k_max, bool usa_poda, bool usa_vis, bool bundles = false)
        : g(grafo),
          k(k_max),
          max_r(k_max > 2 ? k_max - 2 : 0),
          stride(max_r + 1),
          usa_bundles(bundles),
          hist(k_max == 0 ? 64 : (size_t)k_max + 1, 0),
          path(k_max > 0 ? (size_t)k_max : 0, 0) {
        if (k_max == 0) {
            // Pré-aloca um contexto para o caminho comum (sem aninhamento de tarefas na thread).
            ctx_todos.push_back(std::make_unique<ContextoDFS>(g.n, usa_bundles));
            ctx_livres.push_back(ctx_todos.back().get());
            if (usa_poda) {
                r_inf.assign((size_t)g.n, INT32_MIN);
                na_cand.assign((size_t)g.n, 0);
            }
            if (usa_bundles) {
                dp_prev.reserve(64);
                dp_cur.reserve(64);
            }
        } else {
            if (usa_vis) vis.assign((size_t)g.n, 0);
            if (usa_poda) r_tab.assign((size_t)g.n * (size_t)stride, INT32_MIN);
        }
    }

    ContextoDFS *adquire_ctx() {
        if (!ctx_livres.empty()) {
            ContextoDFS *c = ctx_livres.back();
            ctx_livres.pop_back();
            return c;
        }
        ctx_todos.push_back(std::make_unique<ContextoDFS>(g.n, usa_bundles));
        return ctx_todos.back().get();
    }

    void devolve_ctx(ContextoDFS *c) {
        ctx_livres.push_back(c);
    }

    template <bool UsaVis>
    inline bool repetido(int32_t w, int d) const {
        if constexpr (UsaVis) {
            (void)d;
            return vis[w] != 0;
        } else {
            for (int i = 1; i <= d; ++i) {
                if (path[i] == w) return true;
            }
            return false;
        }
    }

    // BFS reversa de r = 1..k-2 níveis para o grupo (s, [lo, T]).
    void bfs_reversa(int32_t s, int32_t lo, int32_t T) {
        const int64_t *roff = g.roff.data();
        const int32_t *rsrc = g.rsrc.data();
        const int32_t *rts = g.rts.data();
        const int32_t *rnext = g.rnext.data();

        front_cur.clear();
        front_cur.push_back({s, T + 1});  // R0 = T + 1 (exclusivo: arestas com t == T entram)

        for (int r = 1; r <= max_r && !front_cur.empty(); ++r) {
            cand.clear();
            for (const auto &item : front_cur) {
                int32_t y = item.first;
                int32_t R = item.second;
                if (R <= lo + 1) continue;

                int64_t b = roff[y], e_end = roff[y + 1];
                if (b == e_end) continue;

                const int32_t *tb = rts + b, *te = rts + e_end;
                const int32_t *it_lo = std::upper_bound(tb, te, lo);
                if (it_lo == te || *it_lo >= R) continue;
                const int32_t *it_hi = std::lower_bound(it_lo, te, R);

                int64_t i_lo = it_lo - rts;
                int64_t i_hi = it_hi - rts;
                reverso += (uint64_t)(i_hi - i_lo);

                for (int64_t e = i_lo; e < i_hi; ++e) {
                    if (rnext[e] < R) continue;
                    int32_t x = rsrc[e];
                    if (x == s) continue;
                    int32_t t = rts[e];
                    int32_t &cel = r_tab[(size_t)x * (size_t)stride + (size_t)r];
                    if (t > cel) {
                        if (cel == INT32_MIN) cand.push_back(x);
                        cel = t;
                    }
                }
            }

            // Só propaga vértices cujo R_r melhorou estritamente o melhor anterior.
            front_prox.clear();
            for (int32_t x : cand) {
                int32_t *lin = &r_tab[(size_t)x * (size_t)stride];
                int32_t val = lin[r];
                if (val > lin[0]) {
                    if (lin[0] == INT32_MIN) tocados.push_back(x);
                    lin[0] = val;
                    if (r < max_r && val > lo + 1) front_prox.push_back({x, val});
                }
            }
            front_cur.swap(front_prox);
        }

        // Propaga o máximo em r (R[r][x] = melhor saída que volta a s em <= r arestas).
        for (int32_t x : tocados) {
            int32_t *lin = &r_tab[(size_t)x * (size_t)stride];
            int32_t cur = INT32_MIN;
            for (int r = 1; r <= max_r; ++r) {
                if (lin[r] > cur) cur = lin[r];
                else lin[r] = cur;
            }
        }
    }

    void limpa_reversa() {
        for (int32_t x : tocados) {
            int32_t *lin = &r_tab[(size_t)x * (size_t)stride];
            for (int r = 0; r <= max_r; ++r) lin[r] = INT32_MIN;
        }
        tocados.clear();
    }

    // BFS reversa sem limite de níveis para o grupo (s, [lo, T]), calculando R_inf.
    void bfs_reversa_inf(int32_t s, int32_t lo, int32_t T) {
        const int64_t *roff = g.roff.data();
        const int32_t *rsrc = g.rsrc.data();
        const int32_t *rts = g.rts.data();
        const int32_t *rnext = g.rnext.data();
        int32_t *rinf = r_inf.data();
        uint8_t *marc = na_cand.data();

        front_cur.clear();
        front_cur.push_back({s, T + 1});  // R0 = T + 1 (exclusivo: arestas com t == T entram)

        while (!front_cur.empty()) {
            cand.clear();
            for (const auto &item : front_cur) {
                int32_t y = item.first;
                int32_t R = item.second;
                if (R <= lo + 1) continue;

                int64_t b = roff[y], e_end = roff[y + 1];
                if (b == e_end) continue;

                const int32_t *tb = rts + b, *te = rts + e_end;
                const int32_t *it_lo = std::upper_bound(tb, te, lo);
                if (it_lo == te || *it_lo >= R) continue;
                const int32_t *it_hi = std::lower_bound(it_lo, te, R);

                int64_t i_lo = it_lo - rts;
                int64_t i_hi = it_hi - rts;
                reverso += (uint64_t)(i_hi - i_lo);

                for (int64_t e = i_lo; e < i_hi; ++e) {
                    if (rnext[e] < R) continue;
                    int32_t x = rsrc[e];
                    if (x == s) continue;
                    int32_t t = rts[e];
                    if (t > rinf[x]) {
                        if (rinf[x] == INT32_MIN) tocados.push_back(x);
                        rinf[x] = t;
                        if (!marc[x]) {
                            marc[x] = 1;
                            cand.push_back(x);
                        }
                    }
                }
            }

            // Só reinserir na fronteira vértices cujo R_inf melhorou estritamente nesta rodada.
            front_prox.clear();
            for (int32_t x : cand) {
                marc[x] = 0;
                int32_t val = rinf[x];
                if (val > lo + 1) front_prox.push_back({x, val});
            }
            front_cur.swap(front_prox);
        }
    }

    void limpa_reversa_inf() {
        int32_t *rinf = r_inf.data();
        for (int32_t x : tocados) rinf[x] = INT32_MIN;
        tocados.clear();
    }

    // Faixa de arestas de saída de u com tempo em (t, tmax].
    inline bool faixa_saida(int32_t u, int32_t t, int64_t tmax, int64_t &lo, int64_t &hi) {
        int64_t b = g.off[u], e_end = g.off[u + 1];
        if (b == e_end) return false;

        const int32_t *ts = g.ts.data();
        const int32_t *tb = ts + b, *te = ts + e_end;

        const int32_t *it_lo = std::upper_bound(tb, te, t);
        if (it_lo == te || (int64_t)(*it_lo) > tmax) return false;
        const int32_t *it_hi = (tmax >= (int64_t)g.t_max)
                                   ? te
                                   : std::upper_bound(it_lo, te, (int32_t)tmax);

        lo = it_lo - ts;
        hi = it_hi - ts;
        avanco += (uint64_t)(hi - lo);
        return true;
    }

    template <bool Poda, bool UsaVis>
    void dfs(int32_t u, int32_t t, int d) {
        int64_t b = g.off[u], e_end = g.off[u + 1];
        if (b == e_end) return;

        const int32_t *ts = g.ts.data();
        const int32_t *dst = g.dst.data();
        const int32_t *tb = ts + b, *te = ts + e_end;

        const int32_t *it_lo = std::upper_bound(tb, te, t);
        if (it_lo == te || (int64_t)(*it_lo) > tmax_atual) return;
        const int32_t *it_hi = (tmax_atual >= (int64_t)g.t_max)
                                   ? te
                                   : std::upper_bound(it_lo, te, (int32_t)tmax_atual);

        int64_t lo = it_lo - ts;
        int64_t hi = it_hi - ts;
        avanco += (uint64_t)(hi - lo);

        const int32_t s = s_atual;
        const int64_t tmax = tmax_atual;

        if (d == k - 2) {
            // Filhos no nível k - 1 fecham direto por conta_volta sem descer outro nível.
            for (int64_t e = lo; e < hi; ++e) {
                int32_t w = dst[e];
                if (w == s) {
                    hist[(size_t)(k - 1)]++;
                    continue;
                }
                if (repetido<UsaVis>(w, d)) continue;
                int32_t tw = ts[e];
                if ((int64_t)tw >= tmax) continue;
                if constexpr (Poda) {
                    if (r_tab[(size_t)w * (size_t)stride + 1] <= tw) continue;
                }
                hist[(size_t)k] += (uint64_t)conta_volta(g, w, s, tw, tmax);
            }
            return;
        }

        const int resta = k - (d + 1);
        for (int64_t e = lo; e < hi; ++e) {
            int32_t w = dst[e];
            if (w == s) {
                hist[(size_t)(d + 1)]++;
                continue;
            }
            if (repetido<UsaVis>(w, d)) continue;
            int32_t tw = ts[e];
            if ((int64_t)tw >= tmax) continue;
            if constexpr (Poda) {
                if (r_tab[(size_t)w * (size_t)stride + (size_t)resta] <= tw) continue;
            }
            path[(size_t)(d + 1)] = w;
            if constexpr (UsaVis) vis[w] = 1;
            dfs<Poda, UsaVis>(w, tw, d + 1);
            if constexpr (UsaVis) vis[w] = 0;
        }
    }

    template <bool Poda, bool UsaVis>
    void processa_semente(int32_t s, int32_t v, int32_t t0, int64_t delta) {
        int64_t tmax = (int64_t)t0 + delta;
        if (k == 2) {
            hist[2] += (uint64_t)conta_volta(g, v, s, t0, tmax);
            return;
        }
        if ((int64_t)t0 >= tmax) return;
        s_atual = s;
        tmax_atual = tmax;
        path[1] = v;
        if constexpr (UsaVis) vis[v] = 1;
        dfs<Poda, UsaVis>(v, t0, 1);
        if constexpr (UsaVis) vis[v] = 0;
    }
};

// Estado compartilhado pelo paralelismo fino de tarefas OpenMP no modo completo (-k 0).
struct ControleParalelo {
    const Grafo &g;
    int nthreads = 1;
    std::vector<EstadoThread *> estados;
    // Linha de cache isolada para evitar falso compartilhamento com campos só-leitura acima.
    alignas(64) std::atomic<int> pendentes{0};
    // Threads que já saíram do laço de grupos (ou de sementes) e esperam na barreira, onde executam tarefas.
    // Uma thread ainda no laço não pode pegar tarefa de outra (regra das tarefas tied do OpenMP), então doar
    // antes disso só custa: a doação exige ociosos > 0 e pendentes < ociosos.
    alignas(64) std::atomic<int> ociosos{0};

    ControleParalelo(const Grafo &grafo, int nt)
        : g(grafo), nthreads(nt), estados((size_t)nt, nullptr) {}
};

// Subárvore doada de um quadro da pilha da DFS para execução em outra tarefa OpenMP.
struct TarefaDFS {
    int32_t s;
    int32_t u;
    int32_t t0;
    int32_t a_ini;
    uint8_t multi_ini;
    int64_t e_ini;
    int64_t hi;
    int64_t tmax;
    const int32_t *rinf;
    std::vector<int32_t> prefixo;  // vértices do caminho antes de u (exclui s e u)
};

// Subfaixa de tempos do bundle u -> v em (a_lo, tmax_cap], na vista de bundles (bdst/bts).
// tmax_cap deve ser min(tmax, g.t_max).
inline std::pair<const int32_t *, const int32_t *>
faixa_bundle(const Grafo &g, int32_t u, int32_t v, int32_t a_lo, int32_t tmax_cap) {
    const int32_t *bdst = g.bdst.data();
    const int32_t *d0 = bdst + g.off[u];
    const int32_t *d1 = bdst + g.off[u + 1];
    const int32_t *it_lo = std::lower_bound(d0, d1, v);
    const int32_t *it_hi = std::upper_bound(it_lo, d1, v);
    if (it_lo == it_hi) return {nullptr, nullptr};

    const int32_t *bts = g.bts.data();
    const int32_t *tb = bts + (it_lo - bdst);
    const int32_t *te = bts + (it_hi - bdst);
    const int32_t *t_lo = std::upper_bound(tb, te, a_lo);
    if (t_lo == te || *t_lo > tmax_cap) return {nullptr, nullptr};
    const int32_t *t_hi = (tmax_cap >= g.t_max)
                              ? te
                              : std::upper_bound(t_lo, te, tmax_cap);
    return {t_lo, t_hi};
}

// Conta, por DP com dois ponteiros, todas as sequências estritamente crescentes t1 < ... < t(m-1)
// em (t0, tmax_cap] nos bundles do ciclo s -> x1 -> ... -> xd -> s (m = d + 1).
// Arestas idênticas repetidas (mesmo u, v, t) aparecem como entradas separadas na lista ordenada de
// tempos: contam como escolhas distintas no mesmo passo e nunca combinam entre passos consecutivos
// porque a transição exige desigualdade estrita (<).
uint64_t conta_bundles_dp(EstadoThread &st, int32_t s, int32_t t0, int32_t tmax_cap,
                          const int32_t *pref, int prof_base,
                          const std::vector<FrameBundle> &pilha) {
    const Grafo &g = st.g;
    const int d = prof_base + (int)pilha.size();
    auto vert = [&](int idx) -> int32_t {
        return idx < prof_base ? pref[idx] : pilha[(size_t)(idx - prof_base)].u;
    };

    // Passo 0 (segunda aresta do ciclo): x1 -> (x2 ou s), com tempo em (t0, tmax_cap].
    const int32_t v0_dst = (d == 1) ? s : vert(1);
    auto [prev_ts, prev_end] = faixa_bundle(g, vert(0), v0_dst, t0, tmax_cap);
    size_t n_prev = (size_t)(prev_end - prev_ts);
    if (n_prev == 0) return 0;

    // Ciclo de tamanho 2 (s -> x1 -> s): só há um bundle após a semente fixa.
    if (d == 1) return (uint64_t)n_prev;

    // Passo 1 (terceira aresta): cada entrada do passo 0 tem 1 maneira de ser escolhida.
    const int32_t v1_dst = (d == 2) ? s : vert(2);
    auto [cur_ts, cur_end] = faixa_bundle(g, vert(1), v1_dst, prev_ts[0], tmax_cap);
    size_t n_cur = (size_t)(cur_end - cur_ts);
    if (n_cur == 0) return 0;

    // Ciclo de tamanho 3 (s -> x1 -> x2 -> s): último passo, soma direto sem gravar vetor DP.
    if (d == 2) {
        size_t i = 0;
        uint64_t total = 0;
        for (size_t j = 0; j < n_cur; ++j) {
            const int32_t tau = cur_ts[j];
            while (i < n_prev && prev_ts[i] < tau) ++i;
            if (__builtin_add_overflow(total, (uint64_t)i, &total)) st.transbordou = true;
        }
        return total;
    }

    std::vector<uint64_t> &dp_prev = st.dp_prev;
    std::vector<uint64_t> &dp_cur = st.dp_cur;
    dp_prev.resize(n_cur);
    {
        size_t i = 0;
        for (size_t j = 0; j < n_cur; ++j) {
            const int32_t tau = cur_ts[j];
            while (i < n_prev && prev_ts[i] < tau) ++i;
            dp_prev[j] = (uint64_t)i;
        }
    }
    prev_ts = cur_ts;
    n_prev = n_cur;

    // Passos intermediários 2 .. d - 2: vert(step) -> vert(step + 1).
    for (int step = 2; step < d - 1; ++step) {
        auto [ts_s, end_s] = faixa_bundle(g, vert(step), vert(step + 1), prev_ts[0], tmax_cap);
        const size_t n_s = (size_t)(end_s - ts_s);
        if (n_s == 0) return 0;

        dp_cur.resize(n_s);
        size_t i = 0;
        uint64_t acum = 0;
        for (size_t j = 0; j < n_s; ++j) {
            const int32_t tau = ts_s[j];
            while (i < n_prev && prev_ts[i] < tau) {
                if (__builtin_add_overflow(acum, dp_prev[i], &acum)) st.transbordou = true;
                ++i;
            }
            dp_cur[j] = acum;
        }
        prev_ts = ts_s;
        n_prev = n_s;
        dp_prev.swap(dp_cur);
    }

    // Último passo (d - 1): vert(d - 1) -> s, acumula direto no total.
    auto [last_ts, last_end] = faixa_bundle(g, vert(d - 1), s, prev_ts[0], tmax_cap);
    const size_t n_last = (size_t)(last_end - last_ts);
    if (n_last == 0) return 0;

    size_t i = 0;
    uint64_t acum = 0;
    uint64_t total = 0;
    for (size_t j = 0; j < n_last; ++j) {
        const int32_t tau = last_ts[j];
        while (i < n_prev && prev_ts[i] < tau) {
            if (__builtin_add_overflow(acum, dp_prev[i], &acum)) st.transbordou = true;
            ++i;
        }
        if (__builtin_add_overflow(total, acum, &total)) st.transbordou = true;
    }
    return total;
}

template <bool Poda, bool Paralelo, bool Bundles>
void executa_dfs_completo(EstadoThread &st, ControleParalelo &ctrl,
                          int32_t s, int32_t u_ini, int64_t e_ini, int64_t hi_ini,
                          int32_t t0, int32_t a_ini, uint8_t multi_ini,
                          int64_t tmax, const int32_t *rinf,
                          const int32_t *pref, int prof_base);

// Procura o quadro mais raso da pilha com >= 2 arestas restantes e doa a metade final [meio, hi).
template <bool Poda, bool Bundles, typename FrameT>
void tenta_doar(EstadoThread &st, ControleParalelo &ctrl,
                int32_t s, [[maybe_unused]] int32_t t0, int64_t tmax, const int32_t *rinf,
                const int32_t *pref, int prof_base,
                std::vector<FrameT> &pilha) {
    for (size_t i = 0; i < pilha.size(); ++i) {
        const int64_t rest = pilha[i].hi - pilha[i].e;
        if (rest < 2) continue;

        const int64_t meio = pilha[i].e + rest / 2;
        auto *tarefa = new TarefaDFS();
        tarefa->s = s;
        tarefa->u = pilha[i].u;
        if constexpr (Bundles) {
            tarefa->t0 = t0;
            tarefa->a_ini = pilha[i].a;
            tarefa->multi_ini = pilha[i].multi;
        } else {
            tarefa->t0 = 0;
            tarefa->a_ini = 0;
            tarefa->multi_ini = 0;
        }
        tarefa->e_ini = meio;
        tarefa->hi = pilha[i].hi;
        tarefa->tmax = tmax;
        tarefa->rinf = rinf;

        const size_t n_pref = (size_t)prof_base + i;
        if (n_pref > 0) {
            tarefa->prefixo.reserve(n_pref);
            for (int j = 0; j < prof_base; ++j) tarefa->prefixo.push_back(pref[j]);
            for (size_t j = 0; j < i; ++j) tarefa->prefixo.push_back(pilha[j].u);
        }

        // Encurta o quadro local antes de criar a tarefa (ponto de escalonamento).
        pilha[i].hi = meio;
        ctrl.pendentes.fetch_add(1, std::memory_order_relaxed);
        st.tarefas++;

        ControleParalelo *ctrl_p = &ctrl;
        #pragma omp task default(none) firstprivate(ctrl_p, tarefa)
        {
            std::unique_ptr<TarefaDFS> guard(tarefa);
            ctrl_p->pendentes.fetch_sub(1, std::memory_order_relaxed);
            EstadoThread &st_exec = *ctrl_p->estados[(size_t)omp_get_thread_num()];
            executa_dfs_completo<Poda, true, Bundles>(
                st_exec, *ctrl_p,
                tarefa->s, tarefa->u, tarefa->e_ini, tarefa->hi,
                tarefa->t0, tarefa->a_ini, tarefa->multi_ini,
                tarefa->tmax, tarefa->rinf,
                tarefa->prefixo.data(), (int)tarefa->prefixo.size());
        }
        return;
    }
}

// DFS iterativa sem limite de profundidade (modo -k 0), usando contexto por tarefa, R_inf (quando Poda)
// e representantes de bundle + DP no fechamento (quando Bundles).
template <bool Poda, bool Paralelo, bool Bundles>
void executa_dfs_completo(EstadoThread &st, ControleParalelo &ctrl,
                          int32_t s, int32_t u_ini, int64_t e_ini, int64_t hi_ini,
                          [[maybe_unused]] int32_t t0, [[maybe_unused]] int32_t a_ini,
                          [[maybe_unused]] uint8_t multi_ini,
                          int64_t tmax, [[maybe_unused]] const int32_t *rinf,
                          const int32_t *pref, int prof_base) {
    ContextoDFS *ctx = st.adquire_ctx();
    uint8_t *vis_p = ctx->vis.data();
    auto &pilha = ctx->obtem_pilha<Bundles>();

    for (int i = 0; i < prof_base; ++i) vis_p[pref[i]] = 1;
    vis_p[u_ini] = 1;

    pilha.clear();
    if constexpr (Bundles) {
        pilha.push_back({u_ini, a_ini, e_ini, hi_ini, multi_ini});
    } else {
        pilha.push_back({u_ini, e_ini, hi_ini});
    }

    const int32_t *dst = ctrl.g.dst.data();
    const int32_t *ts = ctrl.g.ts.data();
    [[maybe_unused]] const int32_t *prev_t = ctrl.g.prev_t.data();
    [[maybe_unused]] const int32_t *next_t = ctrl.g.next_t.data();
    // Limita tmax a g.t_max (< INT32_MAX) para que next_t[e] == INT32_MAX nunca passe em <= tmax_cap.
    [[maybe_unused]] const int32_t tmax_cap =
        (int32_t)std::min<int64_t>(tmax, (int64_t)ctrl.g.t_max);

    // Doação checada a cada PASSO_DOACAO voltas do laço externo (cada volta é uma descida ou uma subida),
    // para o laço interno, o mais quente, ficar idêntico ao sequencial.
    constexpr uint32_t PASSO_DOACAO = 64;
    [[maybe_unused]] uint32_t falta_doa = PASSO_DOACAO;

    while (!pilha.empty()) {
        if constexpr (Paralelo) {
            if (--falta_doa == 0) {
                falta_doa = PASSO_DOACAO;
                const int oc = ctrl.ociosos.load(std::memory_order_relaxed);
                if (oc > 0 && ctrl.pendentes.load(std::memory_order_relaxed) < oc) {
                    tenta_doar<Poda, Bundles>(st, ctrl, s, t0, tmax, rinf, pref, prof_base, pilha);
                }
            }
        }

        const int d = prof_base + (int)pilha.size();
        int64_t e = pilha.back().e;
        const int64_t hi = pilha.back().hi;
        [[maybe_unused]] int32_t a_u = 0;
        [[maybe_unused]] uint8_t multi_u = 0;
        if constexpr (Bundles) {
            a_u = pilha.back().a;
            multi_u = pilha.back().multi;
        }

        bool desceu = false;
        while (e < hi) {
            if constexpr (Bundles) {
                // Aceita só a primeira aresta do bundle u -> w depois de a_u.
                if (prev_t[e] > a_u) {
                    ++e;
                    continue;
                }
            }
            int32_t w = dst[e];
            if (w == s) {
                uint64_t conta = 1;
                if constexpr (Bundles) {
                    // Caminho rápido: só aciona a DP se algum passo (inclusive a volta) teve paralela na janela.
                    if (multi_u || next_t[e] <= tmax_cap) {
                        st.dp_chamadas++;
                        conta = conta_bundles_dp(st, s, t0, tmax_cap, pref, prof_base, ctx->pilha_b);
                    }
                }
                ++e;
                const int tam = d + 1;
                if ((size_t)tam >= st.hist.size()) {
                    st.hist.resize(std::max((size_t)tam + 1, st.hist.size() * 2), 0);
                }
                if (__builtin_add_overflow(st.hist[(size_t)tam], conta, &st.hist[(size_t)tam])) st.transbordou = true;
                if (tam > st.prof_max) st.prof_max = tam;
                continue;
            }
            int32_t tw = ts[e];
            [[maybe_unused]] const int64_t e_cur = e;
            ++e;

            if ((int64_t)tw >= tmax) continue;
            if constexpr (Poda) {
                if (rinf[w] <= tw) continue;
            }
            if (vis_p[w]) continue;

            const int d_prox = d + 1;
            if (d_prox > st.prof_max) st.prof_max = d_prox;

            int64_t lo_w = 0, hi_w = 0;
            if (st.faixa_saida(w, tw, tmax, lo_w, hi_w)) {
                pilha.back().e = e;
                vis_p[w] = 1;
                if constexpr (Bundles) {
                    const uint8_t multi_prox =
                        multi_u ? (uint8_t)1 : (uint8_t)(next_t[e_cur] <= tmax_cap);
                    pilha.push_back({w, tw, lo_w, hi_w, multi_prox});
                } else {
                    pilha.push_back({w, lo_w, hi_w});
                }
                desceu = true;
                break;
            }
        }

        if (!desceu) {
            vis_p[pilha.back().u] = 0;
            pilha.pop_back();
        }
    }

    // u_ini já foi desmarcado ao desempilhar o último quadro; falta desmarcar só o prefixo fixo.
    for (int i = 0; i < prof_base; ++i) vis_p[pref[i]] = 0;
    st.devolve_ctx(ctx);
}

template <bool Poda, bool Paralelo, bool Bundles>
void processa_semente_completo(EstadoThread &st, ControleParalelo &ctrl,
                               int32_t s, int32_t v, int32_t t0, int64_t delta,
                               const int32_t *rinf) {
    const int64_t tmax = (int64_t)t0 + delta;
    if ((int64_t)t0 >= tmax) return;
    if constexpr (Poda) {
        if (rinf[v] <= t0) return;
    }

    if (1 > st.prof_max) st.prof_max = 1;

    int64_t lo0 = 0, hi0 = 0;
    if (!st.faixa_saida(v, t0, tmax, lo0, hi0)) return;

    executa_dfs_completo<Poda, Paralelo, Bundles>(
        st, ctrl, s, v, lo0, hi0, t0, t0, 0, tmax, rinf, nullptr, 0);
}

template <bool Poda, bool UsaVis>
void executa(const Grafo &g, const Opcoes &o, int nthreads,
             const std::vector<Grupo> &grupos,
             std::vector<uint64_t> &hist_total,
             uint64_t &total_avanco, uint64_t &total_reverso) {
    #pragma omp parallel num_threads(nthreads)
    {
        EstadoThread st(g, o.k, Poda, UsaVis);

        if constexpr (Poda) {
            const int64_t ng = (int64_t)grupos.size();
            #pragma omp for schedule(dynamic)
            for (int64_t ig = 0; ig < ng; ++ig) {
                const Grupo &grp = grupos[(size_t)ig];
                int32_t lo = g.ts[grp.ini];
                int32_t hi_t0 = g.ts[grp.fim - 1];
                int32_t T = (int32_t)std::min<int64_t>((int64_t)hi_t0 + o.delta, (int64_t)g.t_max);
                st.bfs_reversa(grp.s, lo, T);
                if (!st.tocados.empty()) {
                    for (int64_t e = grp.ini; e < grp.fim; ++e) {
                        st.processa_semente<true, UsaVis>(grp.s, g.dst[e], g.ts[e], o.delta);
                    }
                    st.limpa_reversa();
                }
            }
        } else {
            (void)grupos;
            int32_t cur_s = -1;
            #pragma omp for schedule(dynamic, 64)
            for (int64_t e = 0; e < g.m; ++e) {
                if (cur_s < 0 || e < g.off[cur_s] || e >= g.off[cur_s + 1]) {
                    cur_s = (int32_t)(std::upper_bound(g.off.begin(), g.off.end(), e) - g.off.begin()) - 1;
                }
                st.processa_semente<false, UsaVis>(cur_s, g.dst[e], g.ts[e], o.delta);
            }
        }

        #pragma omp critical
        {
            for (int sz = 2; sz <= o.k; ++sz) hist_total[(size_t)sz] += st.hist[(size_t)sz];
            total_avanco += st.avanco;
            total_reverso += st.reverso;
        }
    }
}

template <bool Poda, bool Bundles>
void executa_completo(const Grafo &g, const Opcoes &o, int nthreads,
                      const std::vector<Grupo> &grupos,
                      std::vector<uint64_t> &hist_total,
                      uint64_t &total_avanco, uint64_t &total_reverso,
                      int &prof_max_total, uint64_t &total_tarefas,
                      uint64_t &total_dp) {
    ControleParalelo ctrl(g, nthreads);

    #pragma omp parallel num_threads(nthreads)
    {
        const int tid = omp_get_thread_num();
        EstadoThread st(g, 0, Poda, true, Bundles);
        ctrl.estados[(size_t)tid] = &st;
        if (tid == 0) ctrl.nthreads = omp_get_num_threads();
        #pragma omp barrier

        const bool paralelo = (ctrl.nthreads > 1) && o.fino;  // -fino 0: só o laço de grupos (OpenMP grosso)

        if constexpr (Poda) {
            const int64_t ng = (int64_t)grupos.size();
            #pragma omp for schedule(dynamic) nowait
            for (int64_t ig = 0; ig < ng; ++ig) {
                const Grupo &grp = grupos[(size_t)ig];
                int32_t lo = g.ts[grp.ini];
                int32_t hi_t0 = g.ts[grp.fim - 1];
                int32_t T = (int32_t)std::min<int64_t>((int64_t)hi_t0 + o.delta, (int64_t)g.t_max);
                st.bfs_reversa_inf(grp.s, lo, T);
                if (g_confere)  // conferência do R∞ com a GPU: soma de item_rotulo sobre os rótulos do grupo
                    for (int32_t x : st.tocados) st.hash_rotulos += item_rotulo((uint64_t)ig, x, st.r_inf[(size_t)x]);
                if (!st.tocados.empty()) {
                    const int32_t *rinf = st.r_inf.data();
                    if (paralelo) {
                        #pragma omp taskgroup
                        {
                            for (int64_t e = grp.ini; e < grp.fim; ++e) {
                                processa_semente_completo<true, true, Bundles>(
                                    st, ctrl, grp.s, g.dst[e], g.ts[e], o.delta, rinf);
                            }
                        }
                    } else {
                        for (int64_t e = grp.ini; e < grp.fim; ++e) {
                            processa_semente_completo<true, false, Bundles>(
                                st, ctrl, grp.s, g.dst[e], g.ts[e], o.delta, rinf);
                        }
                    }
                    // Todas as tarefas deste grupo terminaram no fim do taskgroup; seguro limpar r_inf.
                    st.limpa_reversa_inf();
                }
            }
        } else {
            (void)grupos;
            int32_t cur_s = -1;
            #pragma omp for schedule(dynamic, 64) nowait
            for (int64_t e = 0; e < g.m; ++e) {
                if (cur_s < 0 || e < g.off[cur_s] || e >= g.off[cur_s + 1]) {
                    cur_s = (int32_t)(std::upper_bound(g.off.begin(), g.off.end(), e) - g.off.begin()) - 1;
                }
                if (paralelo) {
                    processa_semente_completo<false, true, Bundles>(
                        st, ctrl, cur_s, g.dst[e], g.ts[e], o.delta, nullptr);
                } else {
                    processa_semente_completo<false, false, Bundles>(
                        st, ctrl, cur_s, g.dst[e], g.ts[e], o.delta, nullptr);
                }
            }
        }

        // Sem mais grupos para esta thread: passa a aceitar doações e espera na barreira, onde executa as
        // tarefas pendentes. A barreira só termina quando todas as tarefas acabaram, antes da redução.
        ctrl.ociosos.fetch_add(1, std::memory_order_relaxed);
        #pragma omp barrier

        #pragma omp critical
        {
            if (st.hist.size() > hist_total.size()) hist_total.resize(st.hist.size(), 0);
            for (size_t sz = 2; sz < st.hist.size(); ++sz)
                if (__builtin_add_overflow(hist_total[sz], st.hist[sz], &hist_total[sz])) st.transbordou = true;
            if (st.transbordou) g_transbordou = true;
            total_avanco += st.avanco;
            total_reverso += st.reverso;
            total_tarefas += st.tarefas;
            total_dp += st.dp_chamadas;
            g_hash_rotulos += st.hash_rotulos;
            if (st.prof_max > prof_max_total) prof_max_total = st.prof_max;
        }
    }
}

}  // namespace

int main(int argc, char **argv) {
    Opcoes o = le_opcoes(argc, argv);
    int nthreads = std::max(1, o.threads);

    double t0 = agora();
    Grafo g = le_grafo(o.arquivo);
    double t1 = agora();

    const bool completo = (o.k == 0);
    const bool usa_poda = (o.poda != 0) && (completo || o.k >= 3);
    const bool usa_vis = (completo || o.k > 24);
    const bool usa_bundles = completo && (o.bundles != 0);
    if (!completo && o.bundles != 0) {
        fprintf(stderr, "aviso: -bundles 1 só vale no modo completo (-k 0); ignorando bundles com -k %d\n", o.k);
    }

    // Monta grupos contíguos (s, t0 / balde) no CSR direto quando a poda está ativa.
    std::vector<Grupo> grupos;
    if (usa_poda) {
        for (int32_t s = 0; s < g.n; ++s) {
            int64_t e = g.off[s], fim_s = g.off[s + 1];
            while (e < fim_s) {
                int64_t b = (int64_t)g.ts[e] / o.balde;
                int64_t j = e + 1;
                while (j < fim_s && (int64_t)g.ts[j] / o.balde == b) ++j;
                grupos.push_back({s, e, j});
                e = j;
            }
        }
    }

    std::vector<uint64_t> hist(completo ? 64 : (size_t)o.k + 1, 0);
    uint64_t total_avanco = 0, total_reverso = 0, total_tarefas = 0, total_dp = 0;
    int prof_max = 0;

    if (completo) {
        if (usa_poda) {
            if (usa_bundles) {
                executa_completo<true, true>(g, o, nthreads, grupos, hist, total_avanco, total_reverso,
                                             prof_max, total_tarefas, total_dp);
            } else {
                executa_completo<true, false>(g, o, nthreads, grupos, hist, total_avanco, total_reverso,
                                              prof_max, total_tarefas, total_dp);
            }
        } else {
            if (usa_bundles) {
                executa_completo<false, true>(g, o, nthreads, grupos, hist, total_avanco, total_reverso,
                                              prof_max, total_tarefas, total_dp);
            } else {
                executa_completo<false, false>(g, o, nthreads, grupos, hist, total_avanco, total_reverso,
                                               prof_max, total_tarefas, total_dp);
            }
        }
    } else if (usa_poda) {
        if (usa_vis) executa<true, true>(g, o, nthreads, grupos, hist, total_avanco, total_reverso);
        else executa<true, false>(g, o, nthreads, grupos, hist, total_avanco, total_reverso);
    } else {
        if (usa_vis) executa<false, true>(g, o, nthreads, grupos, hist, total_avanco, total_reverso);
        else executa<false, false>(g, o, nthreads, grupos, hist, total_avanco, total_reverso);
    }

    double t2 = agora();

    if (g_transbordou) {  // alguma contagem da DP dos bundles ou do histograma passou de 2^64 − 1
        fprintf(stderr, "TRANSBORDOU: uma contagem passou de 2^64 − 1. Nenhum total foi impresso.\n");
        return 4;
    }
    imprime_histograma(hist);
    fprintf(stderr, "Leitura: %.3f s (n=%d, m=%lld)\n", t1 - t0, g.n, (long long)g.m);
    if (completo) {
        if (o.poda) {
            if (usa_bundles) {
                fprintf(stderr,
                        "Contagem: %.3f s (threads=%d, k=0, delta=%lld, poda=1, balde=%lld, grupos=%zu, "
                        "prof_max=%d, avanco=%llu, reverso=%llu, tarefas=%llu, bundles=1, dp=%llu)\n",
                        t2 - t1, nthreads, (long long)o.delta, (long long)o.balde, grupos.size(),
                        prof_max, (unsigned long long)total_avanco, (unsigned long long)total_reverso,
                        (unsigned long long)total_tarefas, (unsigned long long)total_dp);
            } else {
                fprintf(stderr,
                        "Contagem: %.3f s (threads=%d, k=0, delta=%lld, poda=1, balde=%lld, grupos=%zu, "
                        "prof_max=%d, avanco=%llu, reverso=%llu, tarefas=%llu)\n",
                        t2 - t1, nthreads, (long long)o.delta, (long long)o.balde, grupos.size(),
                        prof_max, (unsigned long long)total_avanco, (unsigned long long)total_reverso,
                        (unsigned long long)total_tarefas);
            }
        } else {
            if (usa_bundles) {
                fprintf(stderr,
                        "Contagem: %.3f s (threads=%d, k=0, delta=%lld, poda=0, prof_max=%d, avanco=%llu, "
                        "tarefas=%llu, bundles=1, dp=%llu)\n",
                        t2 - t1, nthreads, (long long)o.delta, prof_max, (unsigned long long)total_avanco,
                        (unsigned long long)total_tarefas, (unsigned long long)total_dp);
            } else {
                fprintf(stderr,
                        "Contagem: %.3f s (threads=%d, k=0, delta=%lld, poda=0, prof_max=%d, avanco=%llu, tarefas=%llu)\n",
                        t2 - t1, nthreads, (long long)o.delta, prof_max, (unsigned long long)total_avanco,
                        (unsigned long long)total_tarefas);
            }
        }
    } else if (o.poda) {
        fprintf(stderr,
                "Contagem: %.3f s (threads=%d, k=%d, delta=%lld, poda=1, balde=%lld, grupos=%zu, "
                "avanco=%llu, reverso=%llu)\n",
                t2 - t1, nthreads, o.k, (long long)o.delta, (long long)o.balde, grupos.size(),
                (unsigned long long)total_avanco, (unsigned long long)total_reverso);
    } else {
        fprintf(stderr,
                "Contagem: %.3f s (threads=%d, k=%d, delta=%lld, poda=0, avanco=%llu)\n",
                t2 - t1, nthreads, o.k, (long long)o.delta, (unsigned long long)total_avanco);
    }
    if (g_confere) fprintf(stderr, "Conferência: hash_rotulos=%016llx\n", (unsigned long long)g_hash_rotulos);
    return 0;
}
