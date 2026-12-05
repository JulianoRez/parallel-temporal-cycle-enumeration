// Cópia para a apresentação (apresentacao/src/). Única mudança: cronômetros do TSC por etapa (grupos, BFS reversa,
// DFS, limpeza; a DP em 1 de cada 64 chamadas), impressos no fim.
// Contagem de todos os ciclos temporais, versão sequencial (1 thread, sem OpenMP).
//
// Definição (a mesma da IBM): o ciclo começa pela aresta (s → v, t0); cada aresta seguinte tem tempo estritamente
// maior que o da anterior e ≤ t0 + δ; nenhum vértice se repete; arestas paralelas contam separado.
//
// Algoritmo: DFS a partir de cada aresta inicial, com poda por R∞.
//   1. As arestas iniciais são agrupadas por origem s e por balde de 1 h de t0.
//   2. Para cada grupo, uma BFS de trás para frente a partir de s, rodada até estabilizar, calcula R∞(x): a última
//      hora em que dá para sair de x e ainda voltar a s dentro da janela do grupo, com tempos crescentes e qualquer
//      número de arestas. É um limite otimista (janela do grupo, vértices podem repetir), por isso a poda é exata.
//   3. A DFS de cada aresta inicial, chegando em u no tempo a, olha as arestas u → w com tempo t em (a, t0 + δ]:
//      w == s fecha um ciclo; senão, w é podado se t ≥ t0 + δ, se w já está no caminho ou se R∞(w) ≤ t.
//   Com -bundles 1, as arestas paralelas u → w andam juntas (só a mais cedo depois de a entra na DFS) e, no
//   fechamento, uma DP conta as combinações de tempos crescentes.
//
// Compilar: g++ -O3 -std=c++17 -march=native -Isrc src/cpu/sequencial.cpp -o sequencial
// Rodar:    ./sequencial -f grafo.txt -tw 72 [-bundles 1] [-poda 0] [-balde 3600]
// Saída: histograma no formato da IBM (stdout) e tempos no stderr.

#include "grafo.hpp"

#include <algorithm>
#include <climits>
#include <cstdint>
#include <cstdio>
#include <utility>
#include <vector>
#include <x86intrin.h>  // apresentação: __rdtsc

namespace {

// apresentação: ciclos do TSC por etapa. A DP é cronometrada em 1 de cada 64 chamadas e escalada.
uint64_t c_grupos = 0, c_bfs = 0, c_limpa = 0, c_dfs = 0, c_dp_amostra = 0, n_dp = 0, n_dp_amostra = 0;

struct Grupo {
    int32_t s;
    int64_t ini, fim;  // arestas iniciais do grupo: [ini, fim) no CSR direto
};

// Quadro da pilha da DFS: vértice, tempo de chegada, próxima aresta a olhar, fim da faixa e, com bundles,
// se algum passo até aqui tinha aresta paralela dentro da janela.
struct Quadro {
    int32_t u;
    int32_t a;
    int64_t e, hi;
    bool multi;
};

struct Contador {
    const Grafo &g;
    std::vector<uint64_t> hist = std::vector<uint64_t>(64, 0);
    uint64_t avanco = 0, reverso = 0, dp = 0;
    int prof_max = 0;
    bool transbordou = false;

    std::vector<uint8_t> vis;      // vértices no caminho atual
    std::vector<int32_t> r_inf;    // R∞ do grupo atual (INT32_MIN = não volta a s)
    std::vector<uint8_t> marcado;  // já está na próxima fronteira da BFS reversa
    std::vector<int32_t> tocados, cand;
    std::vector<std::pair<int32_t, int32_t>> fronteira, proxima;
    std::vector<Quadro> pilha;
    std::vector<uint64_t> dp_prev, dp_cur;

    explicit Contador(const Grafo &grafo)
        : g(grafo), vis(grafo.n, 0), r_inf(grafo.n, INT32_MIN), marcado(grafo.n, 0) {}

    // R∞ para o grupo de origem s com janela (lo, T]: BFS reversa até nenhum rótulo melhorar.
    void bfs_reversa(int32_t s, int32_t lo, int32_t T) {
        fronteira.clear();
        fronteira.push_back({s, T + 1});  // limite exclusivo: uma aresta com t == T ainda chega a s
        while (!fronteira.empty()) {
            cand.clear();
            for (const auto &[y, R] : fronteira) {
                if (R <= lo + 1) continue;
                const int32_t *tb = g.rts.data() + g.roff[y], *te = g.rts.data() + g.roff[y + 1];
                const int32_t *it_lo = std::upper_bound(tb, te, lo);
                if (it_lo == te || *it_lo >= R) continue;
                const int32_t *it_hi = std::lower_bound(it_lo, te, R);
                int64_t i_lo = it_lo - g.rts.data(), i_hi = it_hi - g.rts.data();
                reverso += (uint64_t)(i_hi - i_lo);
                for (int64_t e = i_lo; e < i_hi; ++e) {
                    if (g.rnext[e] < R) continue;  // das paralelas x → y antes de R, só a última importa
                    int32_t x = g.rsrc[e];
                    if (x == s) continue;
                    int32_t t = g.rts[e];
                    if (t > r_inf[x]) {
                        if (r_inf[x] == INT32_MIN) tocados.push_back(x);
                        r_inf[x] = t;
                        if (!marcado[x]) { marcado[x] = 1; cand.push_back(x); }
                    }
                }
            }
            proxima.clear();
            for (int32_t x : cand) {  // volta à fronteira só quem melhorou nesta rodada
                marcado[x] = 0;
                if (r_inf[x] > lo + 1) proxima.push_back({x, r_inf[x]});
            }
            fronteira.swap(proxima);
        }
    }

    void limpa_reversa() {
        for (int32_t x : tocados) r_inf[x] = INT32_MIN;
        tocados.clear();
    }

    // Faixa de arestas de saída de u com tempo em (t, tmax].
    bool faixa_saida(int32_t u, int32_t t, int64_t tmax, int64_t &lo, int64_t &hi) {
        int64_t b = g.off[u], e_fim = g.off[u + 1];
        if (b == e_fim) return false;
        const int32_t *ts = g.ts.data(), *tb = ts + b, *te = ts + e_fim;
        const int32_t *it_lo = std::upper_bound(tb, te, t);
        if (it_lo == te || (int64_t)*it_lo > tmax) return false;
        const int32_t *it_hi = (tmax >= (int64_t)g.t_max) ? te : std::upper_bound(it_lo, te, (int32_t)tmax);
        lo = it_lo - ts;
        hi = it_hi - ts;
        avanco += (uint64_t)(hi - lo);
        return true;
    }

    // Tempos do bundle u → v em (a_lo, tmax_cap], na vista de bundles.
    std::pair<const int32_t *, const int32_t *> faixa_bundle(int32_t u, int32_t v, int32_t a_lo, int32_t tmax_cap) {
        const int32_t *d0 = g.bdst.data() + g.off[u], *d1 = g.bdst.data() + g.off[u + 1];
        const int32_t *v_lo = std::lower_bound(d0, d1, v), *v_hi = std::upper_bound(v_lo, d1, v);
        if (v_lo == v_hi) return {nullptr, nullptr};
        const int32_t *tb = g.bts.data() + (v_lo - g.bdst.data()), *te = g.bts.data() + (v_hi - g.bdst.data());
        const int32_t *t_lo = std::upper_bound(tb, te, a_lo);
        if (t_lo == te || *t_lo > tmax_cap) return {nullptr, nullptr};
        const int32_t *t_hi = (tmax_cap >= g.t_max) ? te : std::upper_bound(t_lo, te, tmax_cap);
        return {t_lo, t_hi};
    }

    void soma(uint64_t &x, uint64_t y) {
        if (__builtin_add_overflow(x, y, &x)) transbordou = true;
    }

    // Número de sequências t1 < t2 < ... < td, uma por bundle x1 → x2, ..., xd → s, todas em (t0, tmax_cap].
    // DP com dois ponteiros: maneiras(τ) = soma das maneiras do bundle anterior com tempo < τ.
    uint64_t conta_bundles(int32_t s, int32_t t0, int32_t tmax_cap) {
        const int d = (int)pilha.size();
        auto vert = [&](int i) { return pilha[(size_t)i].u; };
        auto [ant, ant_fim] = faixa_bundle(vert(0), d == 1 ? s : vert(1), t0, tmax_cap);
        size_t n_ant = (size_t)(ant_fim - ant);
        if (n_ant == 0) return 0;
        if (d == 1) return n_ant;
        dp_prev.assign(n_ant, 1);
        for (int passo = 1; passo < d; ++passo) {
            int32_t destino = (passo == d - 1) ? s : vert(passo + 1);
            auto [cur, cur_fim] = faixa_bundle(vert(passo), destino, ant[0], tmax_cap);
            size_t n_cur = (size_t)(cur_fim - cur);
            if (n_cur == 0) return 0;
            dp_cur.resize(n_cur);
            size_t i = 0;
            uint64_t acum = 0;
            for (size_t j = 0; j < n_cur; ++j) {
                while (i < n_ant && ant[i] < cur[j]) soma(acum, dp_prev[i++]);
                dp_cur[j] = acum;
            }
            dp_prev.swap(dp_cur);
            ant = cur;
            n_ant = n_cur;
        }
        uint64_t total = 0;
        for (size_t j = 0; j < n_ant; ++j) soma(total, dp_prev[j]);
        return total;
    }

    // DFS a partir da aresta inicial (s → v, t0).
    template <bool Poda, bool Bundles>
    void semente(int32_t s, int32_t v, int32_t t0, int64_t delta) {
        const int64_t tmax = (int64_t)t0 + delta;
        if ((int64_t)t0 >= tmax) return;
        if (Poda && r_inf[v] <= t0) return;
        prof_max = std::max(prof_max, 1);
        int64_t lo0, hi0;
        if (!faixa_saida(v, t0, tmax, lo0, hi0)) return;
        const int32_t tmax_cap = (int32_t)std::min<int64_t>(tmax, g.t_max);
        const int32_t *dst = g.dst.data(), *ts = g.ts.data();
        const int32_t *prev_t = g.prev_t.data(), *next_t = g.next_t.data();

        vis[v] = 1;
        pilha.clear();
        pilha.push_back({v, t0, lo0, hi0, false});
        while (!pilha.empty()) {
            const int d = (int)pilha.size();  // arestas no caminho, contando a inicial
            int64_t e = pilha.back().e;
            const int64_t hi = pilha.back().hi;
            const int32_t a = pilha.back().a;
            const bool multi = pilha.back().multi;
            bool desceu = false;
            while (e < hi) {
                if (Bundles && prev_t[e] > a) { ++e; continue; }  // não é a primeira do bundle depois de a
                const int32_t w = dst[e];
                if (w == s) {
                    uint64_t conta = 1;
                    if (Bundles && (multi || next_t[e] <= tmax_cap)) {
                        ++dp;
                        if ((n_dp++ & 63) == 0) {
                            const uint64_t q0 = __rdtsc();
                            conta = conta_bundles(s, t0, tmax_cap);
                            c_dp_amostra += __rdtsc() - q0;
                            ++n_dp_amostra;
                        } else {
                            conta = conta_bundles(s, t0, tmax_cap);
                        }
                    }
                    ++e;
                    if ((size_t)(d + 1) >= hist.size()) hist.resize(std::max((size_t)d + 2, hist.size() * 2), 0);
                    soma(hist[(size_t)d + 1], conta);
                    prof_max = std::max(prof_max, d + 1);
                    continue;
                }
                const int32_t tw = ts[e];
                const int64_t e_cur = e++;
                if ((int64_t)tw >= tmax) continue;   // não cabe outra aresta depois desta
                if (Poda && r_inf[w] <= tw) continue;  // de w, depois de tw, não dá para voltar a s
                if (vis[w]) continue;                  // vértice repetido
                prof_max = std::max(prof_max, d + 1);
                int64_t lo_w, hi_w;
                if (faixa_saida(w, tw, tmax, lo_w, hi_w)) {
                    pilha.back().e = e;
                    vis[w] = 1;
                    pilha.push_back({w, tw, lo_w, hi_w, Bundles && (multi || next_t[e_cur] <= tmax_cap)});
                    desceu = true;
                    break;
                }
            }
            if (!desceu) {
                vis[pilha.back().u] = 0;
                pilha.pop_back();
            }
        }
    }
};

template <bool Poda, bool Bundles>
void conta_tudo(Contador &c, const Grafo &g, const Opcoes &o, const std::vector<Grupo> &grupos) {
    if (Poda) {
        for (const Grupo &gr : grupos) {
            int32_t lo = g.ts[gr.ini];
            int32_t T = (int32_t)std::min<int64_t>((int64_t)g.ts[gr.fim - 1] + o.delta, (int64_t)g.t_max);
            const uint64_t q0 = __rdtsc();
            c.bfs_reversa(gr.s, lo, T);
            const uint64_t q1 = __rdtsc();
            c_bfs += q1 - q0;
            if (c.tocados.empty()) continue;  // ninguém volta a s: o grupo não tem ciclo
            for (int64_t e = gr.ini; e < gr.fim; ++e) c.semente<Poda, Bundles>(gr.s, g.dst[e], g.ts[e], o.delta);
            const uint64_t q2 = __rdtsc();
            c.limpa_reversa();
            c_dfs += q2 - q1;
            c_limpa += __rdtsc() - q2;
        }
    } else {
        for (int32_t s = 0; s < g.n; ++s)
            for (int64_t e = g.off[s]; e < g.off[s + 1]; ++e) c.semente<Poda, Bundles>(s, g.dst[e], g.ts[e], o.delta);
    }
}

}  // namespace

int main(int argc, char **argv) {
    Opcoes o = le_opcoes(argc, argv);
    double t0 = agora();
    Grafo g = le_grafo(o.arquivo);
    double t1 = agora();
    const uint64_t q_ini = __rdtsc();

    std::vector<Grupo> grupos;  // contíguos no CSR direto, que está ordenado por (s, t0)
    if (o.poda) {
        for (int32_t s = 0; s < g.n; ++s) {
            int64_t e = g.off[s];
            while (e < g.off[s + 1]) {
                int64_t balde = (int64_t)g.ts[e] / o.balde, j = e + 1;
                while (j < g.off[s + 1] && (int64_t)g.ts[j] / o.balde == balde) ++j;
                grupos.push_back({s, e, j});
                e = j;
            }
        }
    }
    c_grupos = __rdtsc() - q_ini;

    Contador c(g);
    if (o.poda && o.bundles) conta_tudo<true, true>(c, g, o, grupos);
    else if (o.poda) conta_tudo<true, false>(c, g, o, grupos);
    else if (o.bundles) conta_tudo<false, true>(c, g, o, grupos);
    else conta_tudo<false, false>(c, g, o, grupos);
    double t2 = agora();
    const uint64_t c_total = __rdtsc() - q_ini;

    if (c.transbordou) {
        fprintf(stderr, "TRANSBORDOU: uma contagem passou de 2^64 − 1. Nenhum total foi impresso.\n");
        return 4;
    }
    imprime_histograma(c.hist);
    fprintf(stderr, "Leitura: %.3f s (n=%d, m=%lld)\n", t1 - t0, g.n, (long long)g.m);
    fprintf(stderr, "Contagem: %.3f s (sequencial, delta=%lld, poda=%d, balde=%lld, grupos=%zu, bundles=%d, dp=%llu, "
                    "prof_max=%d, avanco=%llu, reverso=%llu)\n",
            t2 - t1, (long long)o.delta, o.poda, (long long)o.balde, grupos.size(), o.bundles,
            (unsigned long long)c.dp, c.prof_max, (unsigned long long)c.avanco, (unsigned long long)c.reverso);
    const double dp_est = n_dp_amostra ? (double)c_dp_amostra * (double)n_dp / (double)n_dp_amostra : 0.0;
    fprintf(stderr, "Perfil TSC: total=%llu grupos=%llu bfs=%llu limpa=%llu dfs_com_dp=%llu dp_estimado=%.0f "
                    "dp_chamadas=%llu dp_amostras=%llu\n",
            (unsigned long long)c_total, (unsigned long long)c_grupos, (unsigned long long)c_bfs,
            (unsigned long long)c_limpa, (unsigned long long)c_dfs, dp_est, (unsigned long long)n_dp,
            (unsigned long long)n_dp_amostra);
    return 0;
}
