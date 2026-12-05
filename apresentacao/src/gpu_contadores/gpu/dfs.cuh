// Cópia para a apresentação. Única mudança: contadores do atomicMax da BFS reversa (só com -DDFS_PERFIL).
// Modo completo (-k 0, -modo dfs): DFS cooperativa por warp com R∞ denso por vaga.
//
// Fase 1. Cada vaga guarda um vetor r_inf[n] (n = vértices ativos, depois da compactação monótona dos ids). Um
// grupo (s, balde) por vez em cada vaga, pego de uma fila global:
//   1. BFS reversa na vaga, em rodadas síncronas: relaxa com atomicMax pré-filtrado, guarda os vértices que
//      melhoraram numa fila curta (com bitset para não repetir) e, se a fila estourar, a rodada seguinte varre o
//      bitset. O ponto fixo é o mesmo R∞ do sequencial; só a contagem de arestas do reverso depende da ordem.
//   2. DFS das sementes do grupo, lendo r_inf[w] em O(1).
//   3. Grupo que passa do orçamento de passos (CICLOS_ORC) ou do prazo do lançamento é despejado: as pilhas viram
//      tarefas e o grupo fica "quente". Os demais limpam a vaga pelos tocados e seguem.
//   A vaga pode ser de um bloco de 4 warps (fase1: BFS com 128 threads, os 4 warps dividem as sementes) ou de um
//   warp (fase1w: BFS e DFS no warp, sem espera dentro do bloco e com até 4× mais grupos ao mesmo tempo). O bloco
//   ganha com fronteiras largas (AML), o warp com estreitas (stackoverflow, wiki-talk, email-eu); por padrão
//   (CICLOS_F1=auto) os 4 primeiros lançamentos alternam os dois e fica o de maior vazão.
// Fase 2. Os grupos quentes, em lotes de até S2 (as vagas que cabem na memória), têm o R∞ recalculado e as
// tarefas rodam em ondas (entrada → saída) com todos os warps da GPU. A onda acaba quando 1/4 dos tiles fica sem
// trabalho (depois de um tempo mínimo) ou no prazo; as pilhas vivas viram as tarefas da onda seguinte.
//
// DFS por tile (32 lanes; 16 com CICLOS_TILE=16, ablação que se mostrou mais lenta): o quadro do topo fica em
// registradores, o resto da pilha na memória global. Cada passo avalia uma janela de arestas de saída (uma por
// lane): conta as que fecham em s e guarda a máscara das candidatas; depois desce na primeira candidata com
// faixa de saída não vazia. A checagem de vértice repetido usa uma hash de 512 entradas em shared por tile; as
// remoções seguem a ordem da pilha (LIFO), o que desfaz a inserção exatamente e dispensa lápides.
// Com -bundles 1, só a primeira paralela depois da chegada entra na DFS e o fechamento conta as combinações de
// tempos crescentes por uma DP no tile (conta_dp), com detecção de transbordamento de 64 bits (código 4). A faixa de
// cada passo sai de bpos/bend (posição da aresta da DFS na vista de bundles, calculada na GPU) sem busca no vértice,
// e passos com uma aresta só separam a DP em blocos independentes que se multiplicam.
// Todo lançamento tem prazo medido por %globaltimer, porque o monitor ligado ativa o watchdog do driver.
#pragma once

#include <cub/cub.cuh>

#include <omp.h>

#include <algorithm>
#include <cstdio>
#include <vector>

#include "../grafo.hpp"

namespace dfs {

constexpr int WARPS = 4;
constexpr int TPB = 32 * WARPS;
constexpr int HT = 512;            // entradas da hash LIFO por warp (com DMAX = 256, carga ≤ 0,5)
constexpr int KSH = 64;            // tamanhos < KSH somam no histograma em shared
constexpr int NH = DMAX + 2;       // histograma global (ciclo de até DMAX + 1 arestas)
constexpr int32_t NADA = -1;
constexpr int PASSOS_CHECA = 64;   // passos de DFS entre checagens de orçamento e prazo (fase 1)
constexpr int PASSOS_ONDA = 256;   // idem na fase 2 (onde só há prazo e fome; menos leituras de %globaltimer)
constexpr unsigned TODOS = 0xffffffffu;
constexpr int32_t EV = 1 << 16;    // Quadro::info: janela atual já avaliada (16 bits de baixo: posição na hash)
constexpr int32_t MULTI = 1 << 17; // Quadro::info: algum passo até aqui tinha paralela na janela (bundles)
constexpr int RESERVA_BITS = 40;   // reserva da fila de quentes: (grupos quentes << 40) | tarefas
// Blocos residentes por SM pedidos ao compilador, o que limita os registradores. Medido (wiki-talk 72 h,
// bitcoinotc 1000 h, email-eu 72 h, higgs 72 h): sem bundles, 8 blocos (64 registradores) é o melhor; com bundles,
// 6 blocos, porque a DP fora de linha derrama registradores demais com 8 (higgs: 4,8 s com 6, 7,5 s com 8).
#ifndef DFS_MINB_B0
#define DFS_MINB_B0 8
#endif
#ifndef DFS_MINB_B1
#define DFS_MINB_B1 5  // remedido depois da DP por bpos (Etapa B): com 6 (80 registradores) o laço derrama e o nlwiki
                       // vai a 78 s; com 5 (96) fica em 48 s, mathoverflow 32,1 → 25,9 s, higgs 4,95 → 4,32 s
#endif
#define LIMITES_DFS __launch_bounds__(TPB, B ? DFS_MINB_B1 : DFS_MINB_B0)
// onda com tile de 16: a hash de 8 tiles por bloco (16,5 KB) já limita a ocupação a 5 blocos por SM
#define LIMITES_ONDA __launch_bounds__(TPB, T == 32 ? (B ? DFS_MINB_B1 : DFS_MINB_B0) : 5)

// ------------------------------------------------------------------ estruturas

struct GD {  // grafo compactado na GPU (índices de aresta em int32)
    int32_t n, t_max;
    const int32_t *off, *dst, *ts;
    const int32_t *prev_t, *next_t, *bdst, *bts;
    const int32_t *bpos, *bend;  // bundles: posição de cada aresta na vista de bundles e o fim do seu bundle
    const int32_t *roff, *rsrc, *rts, *rnext;
};

struct Grupo {
    int32_t s, ini, fim;  // sementes do grupo: arestas [ini, fim) do CSR direto
};

struct Quente {
    int32_t grupo, tar_ini, tar_n;  // tarefas do grupo quente h: [tar_ini, tar_ini + tar_n) na fila de quentes
};

// Quadro da pilha: vértice u, tempo de chegada a, janela atual [win, win + 32) dentro de [win, hi), máscara das
// candidatas pendentes da janela (se EV) e info.
struct Quadro {
    int32_t u, a, win, hi;
    uint32_t mask;
    int32_t info;
};

// Tarefa: o quadro k do caminho gravado em cam (pares (u, a) dos quadros 0..k) da semente e0, com a janela e a
// máscara pendentes; k = −1 é uma faixa de sementes [win, hi) do grupo. q = índice do grupo quente.
struct Tarefa {
    int32_t q, e0, k, win, hi;
    uint32_t mask;
    int32_t cam, info;
};

enum { E_AVANCO, E_REVERSO, E_REV_RECALC, E_ROTULOS, E_HASH_ROT, E_PASSOS, E_JANELAS, E_LANES, E_OCIO_F1,
       E_OCUP_F1, E_TAREFAS_F2, E_SEMENTES, E_DP, E_RODADAS, E_FRONTEIRA, E_CAP_LANES, E_CICLOS_DP, E_CICLOS_F2, E_TOC0, E_AMAX_TENT = E_TOC0 + 24, E_AMAX_PERDA, E_PREFILTRO, E_NE };

enum { F_INCONCLUSIVO, F_TRANSBORDOU, F_CAPACIDADE, F_NF };

struct Ctx {
    GD g;
    const Grupo *grupos;
    int32_t n_grupos;
    int64_t delta;
    // vagas: vaga j usa r + j * passo_r, bits + j * 2 * nw e filas + j * 3 * fcap (tocados, fila 0, fila 1)
    int32_t *r;
    uint32_t *bits;
    int32_t *filas;
    int32_t *vaga_ntoc;  // tocados de cada vaga na fase 2 (para limpar)
    int64_t passo_r;
    int32_t nw, fcap;
    Quadro *pilhas;  // DMAX quadros por warp
    unsigned long long *hist;
    unsigned long long *est;
    int *prof_max;
    int *flags;
    const int32_t *orig;  // id original de cada vértice compactado (conferência)
    int confere;
    // fase 1
    int *prox_grupo;
    Quente *quentes;
    int32_t cap_quentes;
    unsigned long long *reserva_q;
    Tarefa *tq;
    int64_t cap_tq;
    int32_t *arena_q;
    unsigned long long *uso_arena_q;
    int64_t cap_arena_q;
    int orcamento;
    int lote_g;  // grupos reservados por atômico na fase 1 (CICLOS_LOTE_G)
    unsigned long long dur_brando, dur_duro;  // ns depois do início do bloco
    // bundles: rascunho da DP por warp (faixas dos bundles do caminho e dois vetores de dp_maxw contagens)
    int2 *dp_faixas;
    int32_t *dp_ein;
    unsigned long long *dp_buf;
    int32_t dp_maxw;
    int dp_reg;  // até quantos tempos por bundle a DP fica em registradores (≤ 32; CICLOS_DP_REG_MAX)
};

struct RascunhoDP {
    int2 *fx;
    unsigned long long *a, *b;
    int32_t *ein;  // ein[k]: aresta pela qual a DFS entrou no quadro k (k ≥ 1)
};

struct Onda {
    const Tarefa *in;
    int32_t n_in;
    int *in_prox;
    Tarefa *out;
    int *n_out;
    int64_t cap_out;
    const int32_t *arena_in;
    int32_t *arena_out;
    unsigned long long *uso_out;
    int64_t cap_arena;
    int32_t hb;  // primeiro grupo quente do lote: vaga = q − hb
    int fatiar;
    unsigned long long dur_min, dur_prazo;
    int *ociosos;
    int limiar;
};

// Contadores de um tile. Os de diagnóstico (janelas, lanes ativas, sementes, ciclos da DP) só existem com
// -DDFS_PERFIL: cada um ocupa 2 registradores no laço quente, e com bundles o kernel já derrama registradores.
struct Local {
    unsigned long long avanco = 0, dp = 0;
    unsigned passos = 0;
    int prof = 0;
#ifdef DFS_PERFIL
    unsigned long long janelas = 0, lanes = 0, sementes = 0, ciclos_dp = 0;
#endif
};

// ------------------------------------------------------------------ utilitários de dispositivo

__device__ __forceinline__ unsigned long long relogio() {
    unsigned long long t;
    asm volatile("mov.u64 %0, %%globaltimer;" : "=l"(t));
    return t;
}

// leitura de r_inf: na fase 1 a vaga é escrita no mesmo lançamento (BFS), então lê do L2 (sem cache L1 nem
// cache de leitura); na fase 2 ela foi escrita por outro lançamento e pode usar o cache de leitura.
template <bool CG>
__device__ __forceinline__ int32_t ldr(const int32_t *p) {
    if (CG) return __ldcg(p);
    return __ldg(p);
}

__host__ __device__ __forceinline__ uint64_t mistura(uint64_t z) {
    z += 0x9e3779b97f4a7c15ULL;
    z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ULL;
    z = (z ^ (z >> 27)) * 0x94d049bb133111ebULL;
    return z ^ (z >> 31);
}

__host__ __device__ __forceinline__ uint64_t item_rotulo(uint64_t grupo, int32_t x, int32_t r) {
    return mistura((grupo << 32) ^ mistura(((uint64_t)(uint32_t)x << 32) | (uint32_t)r));
}

// ------------------------------------------------------------------ tiles

// Um tile de T lanes (T = 32 ou 16) faz uma DFS. Com T = 16, cada warp leva dois caminhos independentes, o que
// põe o dobro de acessos à memória em voo quando as janelas têm poucas arestas (lanes ativas baixas).
template <int T>
struct Tile {
    static constexpr int LG = (T == 32) ? 5 : (T == 16) ? 4 : 3;
    unsigned m;  // lanes do tile no warp
    int base;    // primeira lane do tile no warp
    int l;       // lane dentro do tile
    __device__ __forceinline__ Tile() {
        const int w = threadIdx.x & 31;
        base = w & ~(T - 1);
        l = w - base;
        m = (T == 32) ? TODOS : (((1u << (T & 31)) - 1u) << base);
    }
    __device__ __forceinline__ uint32_t ballot(bool p) const { return __ballot_sync(m, p) >> base; }
    template <class V> __device__ __forceinline__ V shfl(V v, int src) const { return __shfl_sync(m, v, src, T); }
    template <class V> __device__ __forceinline__ V up(V v, int o) const { return __shfl_up_sync(m, v, o, T); }
    template <class V> __device__ __forceinline__ V xr(V v, int o) const { return __shfl_xor_sync(m, v, o, T); }
    __device__ __forceinline__ void sync() const { __syncwarp(m); }
};

// Quadro::info, bits 18-19: largura da janela avaliada (0: 8, 1: 16, 2: 32 arestas). Uma tarefa despejada por um
// tile de 32 e retomada por um tile de 16 continua a máscara da janela de 32 antes de avaliar a próxima.
constexpr int32_t LARG_SH = 18, LARG = 3 << LARG_SH;
template <int T>
__host__ __device__ constexpr int32_t cod_largura() { return (T == 32 ? 2 : T == 16 ? 1 : 0) << LARG_SH; }
__device__ __forceinline__ int largura(const Quadro &q) { return 8 << ((q.info >> LARG_SH) & 3); }

// primeiro i em [lo, hi) com a[i] > x; cooperativo no tile (busca T-ária), todas as lanes recebem o resultado
template <int T>
__device__ __forceinline__ int32_t w_upper(const int32_t *a, int32_t lo, int32_t hi, int32_t x, const Tile<T> &tl) {
    constexpr int LG = Tile<T>::LG;
    while (hi - lo > T) {
        const int64_t len = hi - lo;
        const int32_t p = lo + (int32_t)(((int64_t)(tl.l + 1) * len) >> LG) - 1;
        const uint32_t b = tl.ballot(__ldg(a + p) > x);
        if (!b) return hi;
        const int f = __ffs(b) - 1;
        const int32_t nlo = lo + (int32_t)(((int64_t)f * len) >> LG);
        hi = lo + (int32_t)(((int64_t)(f + 1) * len) >> LG);
        lo = nlo;
    }
    const uint32_t b = tl.ballot(lo + tl.l < hi && __ldg(a + lo + tl.l) > x);
    return b ? lo + __ffs(b) - 1 : hi;
}
// versão de warp inteiro (BFS)
__device__ __forceinline__ int32_t w_upper(const int32_t *a, int32_t lo, int32_t hi, int32_t x, int) {
    return w_upper<32>(a, lo, hi, x, Tile<32>());
}

// primeiro i em [lo, hi) com a[i] > x; uma thread só
__device__ __forceinline__ int32_t upper1(const int32_t *a, int32_t lo, int32_t hi, int32_t x) {
    while (lo < hi) {
        int32_t m = lo + ((hi - lo) >> 1);
        if (__ldg(a + m) <= x) lo = m + 1; else hi = m;
    }
    return lo;
}

// Arestas de saída de u com tempo em (t, tcap]; false se não houver. Cooperativo no tile.
template <int T>
__device__ __forceinline__ bool faixa(const GD &g, int32_t u, int32_t t, int32_t tcap, int32_t &lo, int32_t &hi,
                                      const Tile<T> &tl) {
    const int32_t b = __ldg(g.off + u), e = __ldg(g.off + u + 1);
    if (e - b <= T) {  // uma leitura coalescida resolve as duas pontas
        const bool fora = b + tl.l >= e;
        const int32_t x = fora ? 0 : __ldg(g.ts + b + tl.l);
        const uint32_t m1 = tl.ballot(fora || x > t);
        lo = m1 ? b + __ffs(m1) - 1 : e;
        if (lo >= e) return false;
        const uint32_t m2 = tl.ballot(fora || x > tcap);
        hi = m2 ? b + __ffs(m2) - 1 : e;
        return lo < hi;
    }
    // grau > T: as pontas resolvem a maioria sem busca (última aresta antes de t; primeira já depois de t; última
    // ainda dentro do teto)
    const int32_t t_ult = __ldg(g.ts + e - 1), t_pri = __ldg(g.ts + b);
    if (t_ult <= t) return false;
    lo = t_pri > t ? b : w_upper(g.ts, b, e, t, tl);
    hi = t_ult <= tcap ? e : w_upper(g.ts, lo, e, tcap, tl);
    return lo < hi;
}

__device__ __forceinline__ uint32_t hpos(int32_t w) { return ((uint32_t)w * 2654435761u) >> (32 - 9); }

__device__ __forceinline__ bool na_hash(const volatile int32_t *H, int32_t w) {
    uint32_t i = hpos(w);
    while (true) {
        const int32_t x = H[i];
        if (x == w) return true;
        if (x == NADA) return false;
        i = (i + 1) & (HT - 1);
    }
}

__device__ __forceinline__ int insere_hash(volatile int32_t *H, int32_t w) {  // uma lane só
    uint32_t i = hpos(w);
    while (H[i] != NADA) i = (i + 1) & (HT - 1);
    H[i] = w;
    return (int)i;
}

template <int T>
__device__ __forceinline__ void limpa_hash(volatile int32_t *H, const Tile<T> &tl) {
    for (int i = tl.l; i < HT; i += T) H[i] = NADA;
    tl.sync();
}

__device__ __forceinline__ void soma_hist(unsigned long long *sh_hist, unsigned long long *hist, int L,
                                          unsigned long long c, int *flags) {
    const unsigned long long old = (L < KSH) ? atomicAdd(sh_hist + L, c) : atomicAdd(hist + L, c);
    if (old + c < old) atomicExch(flags + F_TRANSBORDOU, 1);
}

__device__ __forceinline__ bool pendente(const Quadro &q) {
    return (q.info & EV) ? (q.mask != 0 || q.win + largura(q) < q.hi) : (q.win < q.hi);
}


// ------------------------------------------------------------------ bundles: DP no fechamento

__device__ __forceinline__ unsigned long long soma_t(unsigned long long a, unsigned long long b, bool &ovf) {
    const unsigned long long s = a + b;
    if (s < a) ovf = true;
    return s;
}

// prefixo inclusivo no tile (as lanes fora da faixa trazem 0); transbordamento em alguma lane ⇔ o total passa
// de 2^64 − 1, porque as parcelas não são negativas
template <int T>
__device__ __forceinline__ unsigned long long prefixo(unsigned long long x, const Tile<T> &tl, bool &ovf) {
    for (int o = 1; o < T; o <<= 1) {
        const unsigned long long y = tl.up(x, o);
        if (tl.l >= o) x = soma_t(x, y, ovf);
    }
    return x;
}

// ------------------------------------------------------------------ DFS de um tile

struct Caminho {
    int32_t s, t0, tcap, e0, qh;  // qh: grupo quente (fase 2) ou −1
    int64_t tmax;
    const int32_t *r;
    int d, base;  // d quadros na pilha; base: quadros herdados da tarefa (a DFS acaba quando d volta a base)
    Quadro q;     // topo
};

__device__ __forceinline__ Quadro quadro(const Caminho &c, const Quadro *pilha, int i) {
    return (i == c.d - 1) ? c.q : pilha[i];
}

// Número de sequências t1 < t2 < ... < td, uma aresta por bundle u0 → u1, ..., u_{d−1} → s, em (t0, tcap].
// As d faixas saem em paralelo: o limite de baixo do bundle k é a chegada a_k do quadro k, porque a DFS com
// prev_t ≤ a toma a primeira paralela depois da chegada anterior, que é o ant[0] da DP sequencial
// (sequencial.cpp, conta_bundles). DP: maneiras(τ) = soma das maneiras do bundle anterior com tempo < τ. Até
// dp_reg (≤ T) tempos por bundle ela fica em registradores (lane i guarda o i-ésimo); acima, no rascunho.
// Fora de linha (raro perto dos passos da DFS) e só com argumentos escalares, para não pesar nos registradores
// do laço principal nem copiar Ctx/Caminho para a pilha local.
struct ResDP {
    unsigned long long tot;
    bool ovf;
};

// DP sobre uma cadeia de d passos com as faixas já em fx[0..d−1] (bts[fx.x .. fx.y)).
template <int T>
__device__ __forceinline__ ResDP dp_cadeia(const int32_t *bts, int dp_reg, int d, const int2 *fx,
                                           unsigned long long *dpA, unsigned long long *dpB, const Tile<T> &tl) {
    const int lane = tl.l;
    bool ovf = false;
    GD g{};
    g.bts = bts;
    int2 fp = fx[0];
    int n_prev = fp.y - fp.x;
    if (n_prev <= 0) return ResDP{0ull, false};
    if (d == 1) return ResDP{(unsigned long long)n_prev, false};
    bool reg = n_prev <= dp_reg;
    unsigned long long dv = lane < n_prev ? 1ull : 0ull;
    if (!reg) {
        for (int i = lane; i < n_prev; i += T) dpA[i] = 1ull;
        tl.sync();
    }
    for (int k = 1; k < d; k++) {
        const int2 fc = fx[k];
        const int n_cur = fc.y - fc.x;
        if (n_cur <= 0) return ResDP{0ull, false};
        const bool reg_c = n_cur <= dp_reg;
        if (n_prev == 1) {  // todo tempo do bundle atual já passa do único tempo anterior
            const unsigned long long v = reg ? tl.shfl(dv, 0) : dpA[0];
            if (reg_c) {
                dv = lane < n_cur ? v : 0ull;
            } else {
                for (int j = lane; j < n_cur; j += T) dpB[j] = v;
                tl.sync();
                unsigned long long *t = dpA; dpA = dpB; dpB = t;
            }
        } else {
            // Só os tempos anteriores < último tempo do bundle atual entram no prefixo, como no sequencial (que
            // soma enquanto ant[i] < cur[j]): a cauda não usada poderia acusar transbordamento sem ele existir.
            const int32_t t_ult = __ldg(g.bts + fc.y - 1);
            int32_t ta = INT32_MAX;
            if (reg) {  // prefixo de dp_prev em registradores; lane i guarda também o i-ésimo tempo anterior
                ta = lane < n_prev ? __ldg(g.bts + fp.x + lane) : INT32_MAX;
                if (ta >= t_ult) dv = 0ull;
                dv = prefixo(dv, tl, ovf);
            } else {  // prefixo no lugar, em pedaços de T
                const int n_usa = upper1(g.bts, fp.x, fp.y, t_ult - 1) - fp.x;
                unsigned long long carry = 0;
                for (int i0 = 0; i0 < n_usa; i0 += T) {
                    const int i = i0 + lane;
                    unsigned long long x = i < n_usa ? dpA[i] : 0ull;
                    x = soma_t(prefixo(x, tl, ovf), carry, ovf);
                    if (i < n_usa) dpA[i] = x;
                    carry = tl.shfl(x, T - 1);
                }
                tl.sync();
            }
            unsigned long long novo = 0;
            for (int j0 = 0; j0 < n_cur; j0 += T) {
                const int j = j0 + lane;
                const int32_t tj = j < n_cur ? __ldg(g.bts + fc.x + j) : INT32_MAX;
                int cj;  // quantos tempos anteriores são < tj
                if (reg) {
                    int lo = 0, hi = n_prev;
                    for (int it = 0; it <= Tile<T>::LG; it++) {  // n_prev ≤ T: busca binária via shuffle
                        const int m = (lo + hi) >> 1;
                        const int32_t v = tl.shfl(ta, m & (T - 1));
                        if (lo < hi) {
                            if (v < tj) lo = m + 1; else hi = m;
                        }
                    }
                    cj = lo;
                } else {
                    cj = upper1(g.bts, fp.x, fp.y, tj - 1) - fp.x;
                }
                unsigned long long v;
                if (reg) {
                    const unsigned long long p = tl.shfl(dv, (cj + T - 1) & (T - 1));
                    v = cj ? p : 0ull;
                } else {
                    v = cj ? dpA[cj - 1] : 0ull;
                }
                if (reg_c) novo = j < n_cur ? v : 0ull;
                else if (j < n_cur) dpB[j] = v;
            }
            if (reg_c) {
                dv = novo;
            } else {
                tl.sync();
                unsigned long long *t = dpA; dpA = dpB; dpB = t;
            }
        }
        reg = reg_c;
        n_prev = n_cur;
        fp = fc;
    }
    unsigned long long tot = 0;
    if (reg) tot = dv;
    else
        for (int i = lane; i < n_prev; i += T) tot = soma_t(tot, dpA[i], ovf);
    for (int o = T / 2; o; o >>= 1) tot = soma_t(tot, tl.xr(tot, o), ovf);
    return ResDP{tot, tl.ballot(ovf) != 0};
}

// Fatoração da DP: um passo k com uma só aresta até tcap (next_t[e_k] > tcap) tem
// o tempo fixo t_k e separa a cadeia em blocos independentes: o bloco anterior só aceita tempos ≤ t_k − 1 e o
// seguinte começa depois de t_k (a faixa dele já começa em a_{k+1} = t_k). O total é o produto dos blocos; um bloco
// de um passo só é o tamanho da faixa até o teto, sem DP. Como o caminho da DFS é uma testemunha, todo bloco conta
// ≥ 1, então um transbordamento no produto (ou dentro de um bloco) é real.
template <int T>
__device__ __noinline__ ResDP conta_dp(const int32_t *bts, const int32_t *bpos, const int32_t *bend,
                                       const int32_t *next_t, int dp_reg, int d, int32_t tcap, const int32_t *ein,
                                       int32_t ef, int2 *fx, unsigned long long *dpA, unsigned long long *dpB) {
    const Tile<T> tl;
    const int lane = tl.l;
    dp_reg = min(dp_reg, T);
    // passo k: fx[k] = (início da faixa, fim do bundle) se tem outra paralela até tcap; (início, −1) se é único
    for (int k = lane; k < d; k += T) {
        const int32_t e = (k == d - 1) ? ef : ein[k + 1];
        const int32_t tlo = __ldg(bpos + e);
        fx[k] = make_int2(tlo, __ldg(next_t + e) <= tcap ? __ldg(bend + e) : -1);
    }
    tl.sync();
    unsigned long long tot = 1;
    bool ovf = false;
    int k = 0;
    while (k < d) {
        const int2 f = fx[k];
        if (f.y < 0) {  // passo único: tempo fixo
            k++;
            continue;
        }
        int m2 = k;  // bloco de passos com paralelas: k..m2
        while (m2 + 1 < d && fx[m2 + 1].y >= 0) m2++;
        const int32_t cap = (m2 + 1 < d) ? __ldg(bts + fx[m2 + 1].x) - 1 : tcap;
        unsigned long long sub;
        if (m2 == k) {
            sub = (unsigned long long)(w_upper(bts, f.x + 1, f.y, cap, tl) - f.x);
        } else {
            for (int q = k + lane; q <= m2; q += T) {  // faixas do bloco com o teto do bloco
                const int2 fq = fx[q];
                fx[q] = make_int2(fq.x, upper1(bts, fq.x + 1, fq.y, cap));
            }
            tl.sync();
            const ResDP r = dp_cadeia(bts, dp_reg, m2 - k + 1, fx + k, dpA, dpB, tl);
            sub = r.tot;
            ovf |= r.ovf;
        }
        if (__umul64hi(tot, sub)) ovf = true;
        tot *= sub;
        k = m2 + 1;
    }
    return ResDP{tot, ovf};
}

// Começa a DFS da semente e0 = (s → v, t0). false se a semente não tem o que andar.
template <bool PODA, bool CG, int T>
__device__ bool inicia(const Ctx &C, Caminho &c, int32_t e0, volatile int32_t *H, const Tile<T> &tl, Local &L) {
    const GD &g = C.g;
#ifdef DFS_PERFIL
    L.sementes++;
#endif
    const int32_t v = __ldg(g.dst + e0), t0 = __ldg(g.ts + e0);
    const int64_t tmax = (int64_t)t0 + C.delta;
    if ((int64_t)t0 >= tmax) return false;
    if (PODA && ldr<CG>(c.r + v) <= t0) return false;
    L.prof = max(L.prof, 1);
    const int32_t tcap = (int32_t)::min(tmax, (int64_t)g.t_max);
    int32_t lo, hi;
    if (!faixa(g, v, t0, tcap, lo, hi, tl)) return false;
    L.avanco += (unsigned long long)(hi - lo);
    int hs = 0;
    if (tl.l == 0) hs = insere_hash(H, v);
    hs = tl.shfl(hs, 0);
    tl.sync();
    c.t0 = t0; c.tmax = tmax; c.tcap = tcap; c.e0 = e0;
    c.q = Quadro{v, t0, lo, hi, 0u, hs};
    c.d = 1; c.base = 0;
    return true;
}

// Anda até `limite` passos. Devolve 1 se a pilha voltou à base, 0 se parou pelo limite, −1 se inconclusivo.
// B (bundles): só a primeira paralela depois da chegada entra (prev_t ≤ a) e o fechamento conta pela DP.
template <bool PODA, bool CG, bool B, int T>
__device__ int anda(const Ctx &C, Caminho &c, Quadro *pilha, volatile int32_t *H, unsigned long long *sh_hist,
                    const Tile<T> &tl, int limite, Local &L, const RascunhoDP &R) {
    const GD &g = C.g;
    const int lane = tl.l;
    for (int it = 0; it < limite; ++it) {
        L.passos++;
        int32_t e, w, tw;  // aresta por onde descer
        if (!(c.q.info & EV)) {
            if (c.q.win >= c.q.hi) {  // quadro esgotado: desempilha
                if (lane == 0) H[c.q.info & 0xffff] = NADA;
                tl.sync();
                if (--c.d == c.base) return 1;
                c.q = pilha[c.d - 1];
                continue;
            }
            const int32_t ej = c.q.win + lane;
            int32_t wj = 0, twj = 0;
            bool fecha = false, cand = false;
            if (ej < c.q.hi && (!B || __ldg(g.prev_t + ej) <= c.q.a)) {
                wj = __ldg(g.dst + ej);
                if (wj == c.s) {
                    fecha = true;
                } else {
                    twj = __ldg(g.ts + ej);
                    cand = (int64_t)twj < c.tmax && !na_hash(H, wj) && (!PODA || ldr<CG>(c.r + wj) > twj);
                }
            }
            const uint32_t bf = tl.ballot(fecha);
            const uint32_t bc = tl.ballot(cand);
#ifdef DFS_PERFIL
            L.janelas++;
            L.lanes += (unsigned long long)min(T, c.q.hi - c.q.win);
#endif
            if (bf) {
                if (!B) {
                    if (lane == 0) soma_hist(sh_hist, C.hist, c.d + 1, (unsigned long long)__popc(bf), C.flags);
                } else {
                    for (uint32_t m = bf; m; m &= m - 1) {  // com bundles, no máximo uma aresta de volta passa
                        const int32_t ef = c.q.win + __ffs(m) - 1;
                        unsigned long long conta = 1;
#ifdef DFS_PERFIL
                        const long long k_dp = clock64();
#endif
                        if (c.q.info & MULTI) {
                            L.dp++;
                            const ResDP r = conta_dp<T>(g.bts, g.bpos, g.bend, g.next_t, C.dp_reg, c.d, c.tcap,
                                                        R.ein, ef, R.fx, R.a, R.b);
                            conta = r.tot;
                            if (r.ovf && lane == 0) atomicExch(C.flags + F_TRANSBORDOU, 1);
                        } else if (__ldg(g.next_t + ef) <= c.tcap) {
                            // caminho sem paralelas: só o bundle de volta tem escolha (tempos em (a, tcap]), e a DP
                            // daria exatamente o tamanho dessa faixa
                            L.dp++;
                            const int32_t tlo = __ldg(g.bpos + ef);
                            conta = (unsigned long long)(upper1(g.bts, tlo + 1, __ldg(g.bend + ef), c.tcap) - tlo);
                        }
#ifdef DFS_PERFIL
                        L.ciclos_dp += (unsigned long long)(clock64() - k_dp);
#endif
                        if (lane == 0) soma_hist(sh_hist, C.hist, c.d + 1, conta, C.flags);
                    }
                }
            }
            if (bc | bf) L.prof = max(L.prof, c.d + 1);
            if (!bc) {
                c.q.win += T;  // nenhuma candidata: já passa para a próxima janela
                continue;
            }
            // desce já na primeira candidata, com (w, tw) da lane dela, sem gastar outra iteração nem reler
            const int lc = __ffs(bc) - 1;
            c.q.mask = bc & (bc - 1);
            c.q.info = (c.q.info & ~LARG) | EV | cod_largura<T>();
            e = c.q.win + lc;
            w = tl.shfl(wj, lc);
            tw = tl.shfl(twj, lc);
        } else {
            if (c.q.mask == 0) {  // janela esgotada: próxima (a largura pode ser 32, se veio de uma tarefa da fase 1)
                c.q.win += largura(c.q);
                c.q.info &= ~(EV | LARG);
                continue;
            }
            const int lc = __ffs(c.q.mask) - 1;
            c.q.mask &= c.q.mask - 1;
            e = c.q.win + lc;
            w = __ldg(g.dst + e);
            tw = __ldg(g.ts + e);
        }
        int32_t lo, hi;
        if (!faixa(g, w, tw, c.tcap, lo, hi, tl)) continue;
        L.avanco += (unsigned long long)(hi - lo);
        if (c.d >= DMAX) {
            if (lane == 0) atomicExch(C.flags + F_INCONCLUSIVO, 1);
            return -1;
        }
        const int32_t multi = (B && ((c.q.info & MULTI) || __ldg(g.next_t + e) <= c.tcap)) ? MULTI : 0;
        int hs = 0;
        if (lane == 0) {
            pilha[c.d - 1] = c.q;
            hs = insere_hash(H, w);
            if (B) R.ein[c.d] = e;
        }
        hs = tl.shfl(hs, 0);
        tl.sync();
        c.q = Quadro{w, tw, lo, hi, 0u, hs | multi};
        c.d++;
    }
    return 0;
}


// Quantas tarefas o despejo do caminho gera (quadros base..d−1 com trabalho pendente). Fatiar: cada candidata
// da máscara vira uma tarefa, e o resto da faixa vira até FATIAS pedaços.
constexpr int FATIAS = 8;
constexpr int32_t INFO_TAREFA = EV | MULTI | LARG;  // o que a tarefa guarda de Quadro::info

__device__ __forceinline__ int tarefas_do_quadro(const Quadro &q, int fatiar) {
    if (!pendente(q)) return 0;
    if (!fatiar) return 1;
    int n = 0, resto_ini = q.win;
    if (q.info & EV) {
        n += __popc(q.mask);
        resto_ini = q.win + largura(q);
    }
    const int resto = q.hi - resto_ini;
    if (resto > 0) n += min(FATIAS, (resto + 31) / 32);
    return n;
}

template <int T>
__device__ int conta_tarefas(const Caminho &c, const Quadro *pilha, int fatiar, const Tile<T> &tl) {
    int n = 0;
    for (int i0 = c.base; i0 < c.d; i0 += T) {
        const int i = i0 + tl.l;
        int x = 0;
        if (i < c.d) x = tarefas_do_quadro(quadro(c, pilha, i), fatiar);
        for (int o = T / 2; o; o >>= 1) x += tl.xr(x, o);
        n += x;
    }
    return n;
}

// Grava o caminho (pares (u, a) dos quadros 0..d−1) em arena[cam..] e as tarefas pendentes em Tq[pos..].
// Arena: 3 inteiros por quadro (u, a, aresta de entrada; esta só com bundles, para a DP).
constexpr int PASSO_ARENA = 3;

template <int T>
__device__ void grava_tarefas(const Caminho &c, const Quadro *pilha, int fatiar, Tarefa *Tq, int64_t pos,
                              int32_t *arena, int64_t cam, const Tile<T> &tl, const int32_t *ein) {
    const int lane = tl.l;
    for (int i = lane; i < c.d; i += T) {
        const Quadro q = quadro(c, pilha, i);
        arena[cam + PASSO_ARENA * i] = q.u;
        arena[cam + PASSO_ARENA * i + 1] = q.a;
        arena[cam + PASSO_ARENA * i + 2] = (ein && i > 0) ? ein[i] : -1;
    }
    for (int i0 = c.base; i0 < c.d; i0 += T) {
        const int i = i0 + lane;
        Quadro q{};
        int x = 0;
        if (i < c.d) {
            q = quadro(c, pilha, i);
            x = tarefas_do_quadro(q, fatiar);
        }
        int pre = x;  // soma de prefixo inclusiva entre as lanes
        for (int o = 1; o < T; o <<= 1) {
            const int y = tl.up(pre, o);
            if (lane >= o) pre += y;
        }
        const int tot = tl.shfl(pre, T - 1);
        if (x) {
            int64_t p = pos + pre - x;
            const int32_t inf = q.info & MULTI;
            if (!fatiar) {
                Tq[p] = Tarefa{c.qh, c.e0, i, q.win, q.hi, q.mask, (int32_t)cam, q.info & INFO_TAREFA};
            } else {
                int resto_ini = q.win;
                if (q.info & EV) {
                    const int larg = largura(q);
                    const int32_t fim_j = min(q.win + larg, q.hi);
                    for (uint32_t m = q.mask; m; m &= m - 1)
                        Tq[p++] = Tarefa{c.qh, c.e0, i, q.win, fim_j, m & (~m + 1u), (int32_t)cam,
                                         q.info & INFO_TAREFA};
                    resto_ini = q.win + larg;
                }
                const int resto = q.hi - resto_ini;
                if (resto > 0) {
                    const int nf = min(FATIAS, (resto + 31) / 32);
                    const int janelas = (resto + 31) / 32;
                    for (int f = 0; f < nf; f++) {  // pedaços alinhados em janelas de 32 (múltiplas de T)
                        const int32_t a = resto_ini + 32 * (int32_t)(((int64_t)janelas * f) / nf);
                        const int32_t b = min(q.hi, resto_ini + 32 * (int32_t)(((int64_t)janelas * (f + 1)) / nf));
                        Tq[p++] = Tarefa{c.qh, c.e0, i, a, b, 0u, (int32_t)cam, inf};
                    }
                }
            }
        }
        pos += tot;
    }
}

// Remonta o caminho de uma tarefa (k ≥ 0): quadros 0..k−1 esgotados na pilha, quadro k no topo.
template <int T>
__device__ void remonta(const Ctx &C, Caminho &c, const Tarefa &t, const int32_t *arena, Quadro *pilha,
                        volatile int32_t *H, const Tile<T> &tl, int32_t *ein) {
    const GD &g = C.g;
    c.e0 = t.e0;
    c.t0 = __ldg(g.ts + t.e0);
    c.tmax = (int64_t)c.t0 + C.delta;
    c.tcap = (int32_t)::min(c.tmax, (int64_t)g.t_max);
    const int32_t *cm = arena + t.cam;
    for (int i = tl.l; i < t.k; i += T)
        pilha[i] = Quadro{__ldcg(cm + PASSO_ARENA * i), __ldcg(cm + PASSO_ARENA * i + 1), 0, 0, 0u, EV};
    if (ein)
        for (int i = tl.l; i <= t.k; i += T) ein[i] = __ldcg(cm + PASSO_ARENA * i + 2);
    int hs = 0;
    if (tl.l == 0)
        for (int i = 0; i <= t.k; i++) hs = insere_hash(H, __ldcg(cm + PASSO_ARENA * i));
    hs = tl.shfl(hs, 0);
    tl.sync();
    c.q = Quadro{__ldcg(cm + PASSO_ARENA * t.k), __ldcg(cm + PASSO_ARENA * t.k + 1), t.win, t.hi, t.mask,
                 (t.info & INFO_TAREFA) | hs};
    c.d = t.k + 1;
    c.base = t.k;
}

__device__ void descarrega(const Ctx &C, const Local &L, int lane, int T = 32) {  // T: lanes por janela
    if (lane != 0) return;
    atomicAdd(C.est + E_AVANCO, L.avanco);
    atomicAdd(C.est + E_PASSOS, (unsigned long long)L.passos);
    atomicAdd(C.est + E_DP, L.dp);
#ifdef DFS_PERFIL
    atomicAdd(C.est + E_JANELAS, L.janelas);
    atomicAdd(C.est + E_LANES, L.lanes);
    atomicAdd(C.est + E_CAP_LANES, L.janelas * (unsigned long long)T);
    atomicAdd(C.est + E_SEMENTES, L.sementes);
    atomicAdd(C.est + E_CICLOS_DP, L.ciclos_dp);
#endif
    atomicMax(C.prof_max, L.prof);
}

// ------------------------------------------------------------------ BFS reversa densa (bloco)

template <int NTH>
struct BfsSh {
    int n_cur, n_next, n_toc, modo;  // modo 0: fila; 1: varre o bitset
    int ch_off[NTH], ch_a[NTH], ch_R[NTH];
    typename cub::BlockScan<int, NTH>::TempStorage scan;
};

__device__ __forceinline__ void relaxa(const Ctx &C, int32_t e, int32_t R, int32_t s, int32_t *r, int32_t *toc,
                                       int32_t *qn, uint32_t *bn, int *n_toc, int *n_next) {
    const GD &g = C.g;
    if (__ldg(g.rnext + e) < R) return;  // das paralelas x → y antes de R, só a última importa
    const int32_t x = __ldg(g.rsrc + e);
    if (x == s) return;
    const int32_t t = __ldg(g.rts + e);
#ifdef DFS_PERFIL
    // apresentação: contagem agregada por grupo de lanes ativas (um atomicAdd por grupo)
    if (t <= __ldcg(r + x)) {
        const unsigned m = __activemask();
        if ((int)(threadIdx.x & 31) == __ffs(m) - 1) atomicAdd(C.est + E_PREFILTRO, (unsigned long long)__popc(m));
        return;
    }
    {
        const unsigned m = __activemask();
        if ((int)(threadIdx.x & 31) == __ffs(m) - 1) atomicAdd(C.est + E_AMAX_TENT, (unsigned long long)__popc(m));
    }
    const int32_t old = atomicMax(r + x, t);
    if (old >= t) {
        const unsigned m = __activemask();
        if ((int)(threadIdx.x & 31) == __ffs(m) - 1) atomicAdd(C.est + E_AMAX_PERDA, (unsigned long long)__popc(m));
        return;
    }
#else
    if (t <= __ldcg(r + x)) return;  // pré-filtro só de leitura
    const int32_t old = atomicMax(r + x, t);
    if (old >= t) return;
#endif
    if (old == INT32_MIN) {
        const int p = atomicAdd(n_toc, 1);
        if (p < C.fcap) toc[p] = x;
    }
    const uint32_t bit = 1u << (x & 31);
    if (!(atomicOr(bn + (x >> 5), bit) & bit)) {
        const int p = atomicAdd(n_next, 1);
        if (p < C.fcap) qn[p] = x;
    }
}

// R∞ do grupo (s, janela (lo, T]) na vaga j. Devolve (em sb.n_toc) quantos vértices ganharam rótulo.
// Termina com __syncthreads; a vaga fica com r_inf preenchido e os bitsets zerados.
// rod e fro (só na thread 0): rodadas e vértices de fronteira, somados no fim do kernel (sem atômico por rodada).
template <int NTH>
__device__ void bfs(const Ctx &C, int j, int32_t s, int32_t lo, int32_t T, BfsSh<NTH> &sb, unsigned long long &rev,
                    unsigned long long &rod, unsigned long long &fro) {
    const GD &g = C.g;
    const int tid = threadIdx.x, warp = tid >> 5, lane = tid & 31;
    int32_t *r = C.r + (size_t)j * C.passo_r;
    uint32_t *bc = C.bits + (size_t)j * 2 * C.nw, *bn = bc + C.nw;
    int32_t *toc = C.filas + (size_t)j * 3 * C.fcap, *qc = toc + C.fcap, *qn = qc + C.fcap;
    {  // 1ª rodada: s sem arestas de entrada em (lo, T] → nenhum rótulo, sem tocar a vaga
        const int32_t rb = __ldg(g.roff + s), re = __ldg(g.roff + s + 1);
        const int32_t a = w_upper(g.rts, rb, re, lo, lane);  // todos os warps calculam o mesmo
        if (a >= re || __ldg(g.rts + a) > T) {
            if (tid == 0) {
                sb.n_toc = 0;
                rod++;
                fro++;
            }
            __syncthreads();
            return;
        }
    }
    if (tid == 0) {
        qc[0] = s;
        sb.n_cur = 1;
        sb.modo = 0;
        sb.n_toc = 0;
    }
    __syncthreads();
    while (true) {
        if (tid == 0) sb.n_next = 0;
        __syncthreads();
        const int n_cur = sb.n_cur, modo = sb.modo;
        if (tid == 0) {
            rod++;
            fro += (unsigned long long)n_cur;
        }
        if (modo == 0) {
            for (int base = 0; base < n_cur; base += NTH) {
                const int i = base + tid;
                int len = 0, a = 0, R = 0;
                if (i < n_cur) {
                    const int32_t y = __ldcg(qc + i);
                    R = (y == s) ? T + 1 : __ldcg(r + y);  // leitura ao vivo: R só cresce
                    if (R > lo + 1) {
                        const int32_t rb = __ldg(g.roff + y), re = __ldg(g.roff + y + 1);
                        a = upper1(g.rts, rb, re, lo);
                        if (a < re && __ldg(g.rts + a) < R) len = upper1(g.rts, a, re, R - 1) - a;
                    }
                }
                int pre, tot;
                cub::BlockScan<int, NTH>(sb.scan).ExclusiveSum(len, pre, tot);
                sb.ch_off[tid] = pre;
                sb.ch_a[tid] = a;
                sb.ch_R[tid] = R;
                __syncthreads();
                if (tid == 0) rev += (unsigned long long)tot;
                for (int jj = tid; jj < tot; jj += NTH) {
                    int k0 = 0, k1 = NTH;  // maior k com ch_off[k] ≤ jj
                    while (k1 - k0 > 1) {
                        const int m = (k0 + k1) >> 1;
                        if (sb.ch_off[m] <= jj) k0 = m; else k1 = m;
                    }
                    relaxa(C, sb.ch_a[k0] + (jj - sb.ch_off[k0]), sb.ch_R[k0], s, r, toc, qn, bn, &sb.n_toc, &sb.n_next);
                }
                __syncthreads();
            }
            for (int i = tid; i < n_cur; i += NTH) bc[__ldcg(qc + i) >> 5] = 0;
        } else {
            for (int w = warp; w < C.nw; w += NTH / 32) {
                uint32_t word = 0;
                if (lane == 0) {
                    word = __ldcg(bc + w);
                    if (word) bc[w] = 0;
                }
                word = __shfl_sync(TODOS, word, 0);
                if (!word) continue;
                while (word) {
                    const int32_t y = w * 32 + __ffs(word) - 1;
                    word &= word - 1;
                    int32_t R = (y == s) ? T + 1 : __ldcg(r + y);
                    R = __shfl_sync(TODOS, R, 0);  // ao vivo: as lanes podiam ler valores diferentes
                    if (R <= lo + 1) continue;
                    const int32_t rb = __ldg(g.roff + y), re = __ldg(g.roff + y + 1);
                    const int32_t a = w_upper(g.rts, rb, re, lo, lane);
                    if (a >= re || __ldg(g.rts + a) >= R) continue;
                    const int32_t hi = w_upper(g.rts, a, re, R - 1, lane);
                    if (lane == 0) rev += (unsigned long long)(hi - a);
                    for (int32_t e = a + lane; e < hi; e += 32) relaxa(C, e, R, s, r, toc, qn, bn, &sb.n_toc, &sb.n_next);
                }
            }
        }
        __syncthreads();
        const int nn = sb.n_next;
        if (nn == 0) break;
        if (tid == 0) {
            sb.n_cur = min(nn, C.fcap);
            sb.modo = nn > C.fcap ? 1 : 0;
        }
        { int32_t *t = qc; qc = qn; qn = t; }
        { uint32_t *t = bc; bc = bn; bn = t; }
        __syncthreads();
    }
}

// Volta a vaga j ao estado vazio (r_inf = INT32_MIN).
__device__ void limpa_vaga(const Ctx &C, int j, int ntoc, int id = threadIdx.x, int passo = TPB) {
    int32_t *r = C.r + (size_t)j * C.passo_r;
    const int32_t *toc = C.filas + (size_t)j * 3 * C.fcap;
    if (ntoc <= C.fcap) {
        for (int i = id; i < ntoc; i += passo) r[__ldcg(toc + i)] = INT32_MIN;
    } else {
        int4 *r4 = reinterpret_cast<int4 *>(r);
        const int64_t n4 = C.passo_r / 4;
        for (int64_t i = id; i < n4; i += passo) r4[i] = make_int4(INT32_MIN, INT32_MIN, INT32_MIN, INT32_MIN);
    }
}

// Conferência: soma de item_rotulo(grupo, id original, R∞) sobre os rótulos do grupo.
__device__ void confere_rotulos(const Ctx &C, int j, int ntoc, int gi, int id = threadIdx.x, int passo = TPB) {
    const int32_t *r = C.r + (size_t)j * C.passo_r;
    const int32_t *toc = C.filas + (size_t)j * 3 * C.fcap;
    unsigned long long h = 0;
    if (ntoc <= C.fcap) {
        for (int i = id; i < ntoc; i += passo) {
            const int32_t x = __ldcg(toc + i);
            h += item_rotulo((uint64_t)gi, C.orig[x], __ldcg(r + x));
        }
    } else {
        for (int32_t x = id; x < C.g.n; x += passo) {
            const int32_t v = __ldcg(r + x);
            if (v != INT32_MIN) h += item_rotulo((uint64_t)gi, C.orig[x], v);
        }
    }
    if (h) atomicAdd(C.est + E_HASH_ROT, h);
}

template <bool B>
__device__ __forceinline__ RascunhoDP rascunho(const Ctx &C, int gw) {
    if (!B) return RascunhoDP{nullptr, nullptr, nullptr, nullptr};
    unsigned long long *a = C.dp_buf + (size_t)gw * 2 * C.dp_maxw;
    return RascunhoDP{C.dp_faixas + (size_t)gw * DMAX, a, a + C.dp_maxw, C.dp_ein + (size_t)gw * DMAX};
}


// Próximo grupo da fase 1, de um lote reservado com um só atômico (lição do paralelo.cpp do Miguel: com 32 M
// grupos, um atômico por grupo disputa o contador). Um lote reservado é sempre processado até o fim, mesmo depois
// do prazo brando ou com a fila de quentes passando da metade (descartar grupos subcontaria ciclos); por isso só se
// reserva lote novo antes do prazo e com a fila abaixo da metade, e o lote cai para 1 grupo acima de 1/4 da fila.
__device__ __forceinline__ int proximo_grupo(const Ctx &C, int32_t &cur, int32_t &fim, bool primeiro,
                                             unsigned long long t0) {
    if (cur >= fim) {
        const unsigned long long res = *(volatile unsigned long long *)C.reserva_q;
        const int64_t nq = (int64_t)(res >> RESERVA_BITS), nt = (int64_t)(res & ((1ull << RESERVA_BITS) - 1));
        const int64_t na = (int64_t)(*(volatile unsigned long long *)C.uso_arena_q);
        const bool cheio = nq * 2 > C.cap_quentes || nt * 2 > C.cap_tq || na * 2 > C.cap_arena_q;
        const bool quarto = nq * 4 > C.cap_quentes || nt * 4 > C.cap_tq || na * 4 > C.cap_arena_q;
        if (!(primeiro || relogio() - t0 < C.dur_brando) || cheio || *(volatile int *)(C.flags + F_INCONCLUSIVO) ||
            *(volatile int *)(C.flags + F_CAPACIDADE))
            return -1;
        const int L = quarto ? 1 : C.lote_g;
        const int g0 = atomicAdd(C.prox_grupo, L);
        if (g0 >= C.n_grupos) return -1;
        cur = g0;
        fim = min(g0 + L, C.n_grupos);
    }
    return cur++;
}

// ------------------------------------------------------------------ fase 1

// Um grupo por bloco de NW = 4 warps (CICLOS_F1=bloco). Um bloco de 2 warps foi medido e não ajudou.
template <bool PODA, bool B>
__global__ void LIMITES_DFS fase1(Ctx C) {
    constexpr int NW = WARPS, NTH = TPB;
    __shared__ int32_t sh_h[NW][HT];
    __shared__ unsigned long long sh_hist[KSH];
    __shared__ BfsSh<NTH> sb;
    __shared__ int sh_grupo, sh_prox, sh_passos, sh_quente, sh_ntar[NW], sh_falha;
    __shared__ long long sh_qoff;
    __shared__ int sh_qh;
    const int tid = threadIdx.x, warp = tid >> 5, lane = tid & 31;
    const Tile<32> tl;
    for (int i = tid; i < NW * HT; i += NTH) (&sh_h[0][0])[i] = NADA;
    for (int i = tid; i < KSH; i += NTH) sh_hist[i] = 0;
    volatile int32_t *H = sh_h[warp];
    Quadro *pilha = C.pilhas + (size_t)(blockIdx.x * NW + warp) * DMAX;
    const RascunhoDP R = rascunho<B>(C, blockIdx.x * NW + warp);
    const int vaga = blockIdx.x;
    const int32_t *r = PODA ? C.r + (size_t)vaga * C.passo_r : nullptr;
    Local L;
    unsigned long long rev = 0, ocio = 0, ocup = 0, rotulos = 0, rod = 0, fro = 0;
    const unsigned long long t0 = relogio();
    bool primeiro = true;  // todo bloco pega ao menos um grupo por lançamento, mesmo com prazo minúsculo
    int32_t lote_cur = 0, lote_fim = 0;  // (thread 0) lote de grupos reservado e ainda não processado
    __syncthreads();
    while (true) {
        if (tid == 0) {
            sh_grupo = proximo_grupo(C, lote_cur, lote_fim, primeiro, t0);
            primeiro = false;
        }
        __syncthreads();
        const int gi = sh_grupo;
        if (gi < 0) break;
        const Grupo gr = C.grupos[gi];
        int ntoc = 1;
        if (PODA) {
            const int32_t lo = __ldg(C.g.ts + gr.ini);
            const int32_t T = (int32_t)::min((int64_t)__ldg(C.g.ts + gr.fim - 1) + C.delta, (int64_t)C.g.t_max);
            bfs(C, vaga, gr.s, lo, T, sb, rev, rod, fro);
            ntoc = sb.n_toc;
            if (tid == 0) rotulos += (unsigned long long)ntoc;
#ifdef DFS_PERFIL
            if (tid == 0) atomicAdd(C.est + E_TOC0 + min(23, 32 - __clz(ntoc)), 1ull);
#endif
            if (ntoc == 0) continue;  // ninguém volta a s: o grupo não tem ciclo (vaga já está limpa)
            if (C.confere) confere_rotulos(C, vaga, ntoc, gi, threadIdx.x, NTH);
        }
        if (tid == 0) {
            sh_prox = gr.ini;
            sh_passos = 0;
            sh_quente = 0;
        }
        __syncthreads();

        Caminho c;
        c.s = gr.s; c.r = r; c.d = 0; c.base = 0; c.qh = -1;
        const long long k_ini = clock64();
        int seguidas = 0;  // (lane 0) sementes começadas desde a última checagem de prazo
        while (true) {
            if (c.d == 0) {
                int qq = 0;
                if (lane == 0) {
                    if (++seguidas >= 32) {  // muitas sementes podadas seguidas: o prazo também vale aqui
                        seguidas = 0;
                        if (relogio() - t0 > C.dur_duro) *(volatile int *)&sh_quente = 1;
                    }
                    qq = *(volatile int *)&sh_quente;
                }
                if (__shfl_sync(TODOS, qq, 0)) break;
                int e0 = 0;
                if (lane == 0) e0 = atomicAdd(&sh_prox, 1);
                e0 = __shfl_sync(TODOS, e0, 0);
                if (e0 >= gr.fim) break;
                inicia<PODA, true, 32>(C, c, e0, H, tl, L);
                continue;
            }
            seguidas = 0;
            const unsigned antes = L.passos;
            const int st = anda<PODA, true, B, 32>(C, c, pilha, H, sh_hist, tl, PASSOS_CHECA, L, R);
            if (st < 0) {
                c.d = 0;
                limpa_hash(H, tl);
                break;
            }
            if (st == 1) c.d = 0;
            int q = 0;
            if (lane == 0) {
                const int p = atomicAdd(&sh_passos, (int)(L.passos - antes)) + (int)(L.passos - antes);
                if (p > C.orcamento || relogio() - t0 > C.dur_duro) *(volatile int *)&sh_quente = 1;
                q = *(volatile int *)&sh_quente;
            }
            q = __shfl_sync(TODOS, q, 0);
            if (q && c.d > 0) break;
        }
        const long long k_fim = clock64();
        __syncthreads();
        if (lane == 0) {
            ocup += (unsigned long long)(k_fim - k_ini);
            ocio += (unsigned long long)(clock64() - k_fim);
        }

        if (sh_quente) {  // despeja o grupo: pilhas vivas e sementes restantes viram tarefas
            c.qh = 0;
            const int n = c.d > 0 ? conta_tarefas(c, pilha, 0, tl) : 0;
            if (lane == 0) sh_ntar[warp] = n;
            __syncthreads();
            if (tid == 0) {
                const int prox = min(sh_prox, gr.fim);
                const int sem = prox < gr.fim ? 1 : 0;
                int tot = sem;
                for (int w = 0; w < NW; w++) tot += sh_ntar[w];
                if (tot == 0) {  // o último trabalho acabou junto com o orçamento: nada a despejar
                    sh_falha = 2;
                } else {
                    const unsigned long long old = atomicAdd(C.reserva_q, (1ull << RESERVA_BITS) + (unsigned long long)tot);
                    const int h = (int)(old >> RESERVA_BITS);
                    const long long off = (long long)(old & ((1ull << RESERVA_BITS) - 1));
                    sh_falha = (h >= C.cap_quentes || off + tot > C.cap_tq) ? 1 : 0;
                    if (sh_falha) {
                        atomicExch(C.flags + F_CAPACIDADE, 1);
                    } else {
                        C.quentes[h] = Quente{gi, (int32_t)off, tot};
                        if (sem) C.tq[off + tot - 1] = Tarefa{h, 0, -1, prox, gr.fim, 0u, 0, 0};
                    }
                    sh_qh = h;
                    sh_qoff = off;
                }
            }
            __syncthreads();
            if (!sh_falha && n > 0) {
                c.qh = sh_qh;
                int64_t pos = sh_qoff;
                for (int w = 0; w < warp; w++) pos += sh_ntar[w];
                unsigned long long cam = 0;
                if (lane == 0) cam = atomicAdd(C.uso_arena_q, (unsigned long long)(PASSO_ARENA * c.d));
                cam = __shfl_sync(TODOS, cam, 0);
                if ((int64_t)cam + PASSO_ARENA * c.d > C.cap_arena_q) {
                    if (lane == 0) atomicExch(C.flags + F_CAPACIDADE, 1);
                } else {
                    grava_tarefas(c, pilha, 0, C.tq, pos, C.arena_q, (int64_t)cam, tl, R.ein);
                }
            }
            if (c.d > 0) limpa_hash(H, tl);
            __syncthreads();
        }
        if (PODA) {
            limpa_vaga(C, vaga, ntoc, threadIdx.x, NTH);
            __syncthreads();
        }
    }
    __syncthreads();
    for (int i = tid; i < KSH; i += NTH)
        if (sh_hist[i]) {
            const unsigned long long old = atomicAdd(C.hist + i, sh_hist[i]);
            if (old + sh_hist[i] < old) atomicExch(C.flags + F_TRANSBORDOU, 1);
        }
    descarrega(C, L, lane);
    if (lane == 0) {
        atomicAdd(C.est + E_OCIO_F1, ocio);
        atomicAdd(C.est + E_OCUP_F1, ocup);
    }
    if (rev) atomicAdd(C.est + E_REVERSO, rev);
    if (tid == 0) {
        atomicAdd(C.est + E_ROTULOS, rotulos);
        atomicAdd(C.est + E_RODADAS, rod);
        atomicAdd(C.est + E_FRONTEIRA, fro);
    }
}


// ------------------------------------------------------------------ fase 1 com um grupo por warp (CICLOS_F1=warp)

// BFS reversa no warp: mesma regra da bfs do bloco, com rodadas separadas por __syncwarp. cnt[0] = próxima
// fronteira, cnt[1] = tocados (shared do warp). Devolve quantos vértices ganharam rótulo.
__device__ int bfs_w(const Ctx &C, int j, int32_t s, int32_t lo, int32_t T, int *cnt, unsigned long long &rev,
                     unsigned long long &rod, unsigned long long &fro, int lane) {
    const GD &g = C.g;
    int32_t *r = C.r + (size_t)j * C.passo_r;
    uint32_t *bc = C.bits + (size_t)j * 2 * C.nw, *bn = bc + C.nw;
    int32_t *toc = C.filas + (size_t)j * 3 * C.fcap, *qc = toc + C.fcap, *qn = qc + C.fcap;
    volatile int *vc = cnt;
    {  // 1ª rodada: s sem arestas de entrada em (lo, T] → nenhum rótulo, sem tocar a vaga
        const int32_t rb = __ldg(g.roff + s), re = __ldg(g.roff + s + 1);
        const int32_t a0 = w_upper(g.rts, rb, re, lo, lane);
        if (a0 >= re || __ldg(g.rts + a0) > T) {
            if (lane == 0) {
                rod++;
                fro++;
            }
            return 0;
        }
    }
    if (lane == 0) {
        qc[0] = s;
        vc[1] = 0;
    }
    int n_cur = 1, modo = 0;
    while (true) {
        if (lane == 0) {
            vc[0] = 0;
            rod++;
            fro += (unsigned long long)n_cur;
        }
        __syncwarp();
        if (modo == 0) {
            for (int base = 0; base < n_cur; base += 32) {
                const int i = base + lane;
                int len = 0, a = 0, R = 0;
                if (i < n_cur) {
                    const int32_t y = __ldcg(qc + i);
                    R = (y == s) ? T + 1 : __ldcg(r + y);
                    if (R > lo + 1) {
                        const int32_t rb = __ldg(g.roff + y), re = __ldg(g.roff + y + 1);
                        a = upper1(g.rts, rb, re, lo);
                        if (a < re && __ldg(g.rts + a) < R) len = upper1(g.rts, a, re, R - 1) - a;
                    }
                }
                int inc = len;  // soma de prefixo no warp
                for (int o = 1; o < 32; o <<= 1) {
                    const int y = __shfl_up_sync(TODOS, inc, o);
                    if (lane >= o) inc += y;
                }
                const int pre = inc - len, tot = __shfl_sync(TODOS, inc, 31);
                if (lane == 0) rev += (unsigned long long)tot;
                for (int j0 = 0; j0 < tot; j0 += 32) {
                    const int jj = j0 + lane;
                    int k = 0;  // maior k com pre_k ≤ jj (pre não decresce)
                    for (int st = 16; st; st >>= 1) {
                        const int pk = __shfl_sync(TODOS, pre, k + st);
                        if (pk <= jj) k += st;
                    }
                    const int ak = __shfl_sync(TODOS, a, k), Rk = __shfl_sync(TODOS, R, k);
                    const int pk = __shfl_sync(TODOS, pre, k);
                    if (jj < tot) relaxa(C, ak + (jj - pk), Rk, s, r, toc, qn, bn, cnt + 1, cnt);
                }
            }
            __syncwarp();
            for (int i = lane; i < n_cur; i += 32) bc[__ldcg(qc + i) >> 5] = 0;
        } else {
            for (int w0 = 0; w0 < C.nw; w0 += 32) {  // cada lane lê e zera a sua palavra
                uint32_t word = w0 + lane < C.nw ? __ldcg(bc + w0 + lane) : 0u;
                if (word) bc[w0 + lane] = 0;
                for (uint32_t nz = __ballot_sync(TODOS, word != 0); nz; nz &= nz - 1) {
                    const int l = __ffs(nz) - 1;
                    for (uint32_t wd = __shfl_sync(TODOS, word, l); wd; wd &= wd - 1) {
                        const int32_t y = (w0 + l) * 32 + __ffs(wd) - 1;
                        int32_t R = (y == s) ? T + 1 : __ldcg(r + y);
                        R = __shfl_sync(TODOS, R, 0);
                        if (R <= lo + 1) continue;
                        const int32_t rb = __ldg(g.roff + y), re = __ldg(g.roff + y + 1);
                        const int32_t a = w_upper(g.rts, rb, re, lo, lane);
                        if (a >= re || __ldg(g.rts + a) >= R) continue;
                        const int32_t hi = w_upper(g.rts, a, re, R - 1, lane);
                        if (lane == 0) rev += (unsigned long long)(hi - a);
                        for (int32_t e = a + lane; e < hi; e += 32) relaxa(C, e, R, s, r, toc, qn, bn, cnt + 1, cnt);
                    }
                }
            }
        }
        __syncwarp();
        const int nn = vc[0];
        __syncwarp();  // todas as lanes leram antes de a lane 0 zerar na próxima rodada
        if (nn == 0) break;
        n_cur = min(nn, C.fcap);
        modo = nn > C.fcap ? 1 : 0;
        { int32_t *t = qc; qc = qn; qn = t; }
        { uint32_t *t = bc; bc = bn; bn = t; }
    }
    return vc[1];
}

// Fase 1 com um grupo por warp: cada warp tem a sua vaga (gw < n_vagas), faz a BFS, a DFS de todas as sementes
// do grupo e, se passar do orçamento ou do prazo, despeja sozinho. Não há grupo dividido entre warps, então não
// há espera dentro do bloco.
template <bool PODA, bool B>
__global__ void LIMITES_DFS fase1w(Ctx C, int n_vagas) {
    __shared__ int32_t sh_h[WARPS][HT];
    __shared__ unsigned long long sh_hist[KSH];
    __shared__ int sh_cnt[WARPS][2];
    const int tid = threadIdx.x, warp = tid >> 5, lane = tid & 31;
    const Tile<32> tl;
    for (int i = tid; i < WARPS * HT; i += TPB) (&sh_h[0][0])[i] = NADA;
    for (int i = tid; i < KSH; i += TPB) sh_hist[i] = 0;
    __syncthreads();
    const int gw = blockIdx.x * WARPS + warp;
    volatile int32_t *H = sh_h[warp];
    Quadro *pilha = C.pilhas + (size_t)gw * DMAX;
    const RascunhoDP R = rascunho<B>(C, gw);
    const int32_t *r = PODA ? C.r + (size_t)gw * C.passo_r : nullptr;
    Local L;
    unsigned long long rev = 0, rotulos = 0, ocup = 0, rod = 0, fro = 0;
    const unsigned long long t0 = relogio();
    bool primeiro = true;
    int32_t lote_cur = 0, lote_fim = 0;  // (lane 0) lote de grupos reservado e ainda não processado
    while (gw < n_vagas) {
        int gi = -1;
        if (lane == 0) gi = proximo_grupo(C, lote_cur, lote_fim, primeiro, t0);
        gi = __shfl_sync(TODOS, gi, 0);
        primeiro = false;
        if (gi < 0) break;
        const Grupo gr = C.grupos[gi];
        const long long k_ini = clock64();  // ocupação: BFS, DFS e limpeza do grupo
        int ntoc = 1;
        if (PODA) {
            const int32_t lo = __ldg(C.g.ts + gr.ini);
            const int32_t T = (int32_t)::min((int64_t)__ldg(C.g.ts + gr.fim - 1) + C.delta, (int64_t)C.g.t_max);
            ntoc = bfs_w(C, gw, gr.s, lo, T, sh_cnt[warp], rev, rod, fro, lane);
            if (lane == 0) rotulos += (unsigned long long)ntoc;
#ifdef DFS_PERFIL
            if (lane == 0) atomicAdd(C.est + E_TOC0 + min(23, 32 - __clz(ntoc)), 1ull);
#endif
            if (ntoc == 0) {
                if (lane == 0) ocup += (unsigned long long)(clock64() - k_ini);
                continue;
            }
            if (C.confere) confere_rotulos(C, gw, ntoc, gi, lane, 32);
        }
        Caminho c;
        c.s = gr.s; c.r = r; c.d = 0; c.base = 0; c.qh = -1;
        int32_t prox = gr.ini;
        unsigned long long passos = 0;
        bool quente = false;
        int seguidas = 0;  // sementes começadas desde a última checagem de prazo
        while (true) {
            if (c.d == 0) {
                if (prox >= gr.fim) break;
                if (++seguidas >= 32) {  // muitas sementes podadas seguidas: o prazo também vale aqui
                    seguidas = 0;
                    int q = 0;
                    if (lane == 0) q = relogio() - t0 > C.dur_duro ? 1 : 0;
                    if (__shfl_sync(TODOS, q, 0)) {
                        quente = true;
                        break;
                    }
                }
                inicia<PODA, true, 32>(C, c, prox++, H, tl, L);
                continue;
            }
            seguidas = 0;
            const unsigned antes = L.passos;
            const int st = anda<PODA, true, B, 32>(C, c, pilha, H, sh_hist, tl, PASSOS_CHECA, L, R);
            if (st < 0) {
                c.d = 0;
                limpa_hash(H, tl);
                break;
            }
            if (st == 1) c.d = 0;
            passos += L.passos - antes;
            int q = 0;
            if (lane == 0) q = (passos > (unsigned long long)C.orcamento || relogio() - t0 > C.dur_duro) ? 1 : 0;
            if (__shfl_sync(TODOS, q, 0) && (c.d > 0 || prox < gr.fim)) {
                quente = true;
                break;
            }
        }
        if (quente) {  // despeja: caminho vivo e sementes restantes viram tarefas do grupo quente h
            const int n = c.d > 0 ? conta_tarefas(c, pilha, 0, tl) : 0;
            const int sem = prox < gr.fim ? 1 : 0;
            const int tot = n + sem;
            long long off = 0;
            int h = 0, falha = 0;
            unsigned long long cam = 0;
            if (lane == 0 && tot > 0) {  // tot == 0: o trabalho acabou junto com o orçamento
                const unsigned long long old = atomicAdd(C.reserva_q, (1ull << RESERVA_BITS) + (unsigned long long)tot);
                h = (int)(old >> RESERVA_BITS);
                off = (long long)(old & ((1ull << RESERVA_BITS) - 1));
                if (n > 0) cam = atomicAdd(C.uso_arena_q, (unsigned long long)(PASSO_ARENA * c.d));
                falha = (h >= C.cap_quentes || off + tot > C.cap_tq ||
                         (n > 0 && (int64_t)cam + PASSO_ARENA * c.d > C.cap_arena_q)) ? 1 : 0;
                if (falha) {
                    atomicExch(C.flags + F_CAPACIDADE, 1);
                } else {
                    C.quentes[h] = Quente{gi, (int32_t)off, tot};
                    if (sem) C.tq[off + tot - 1] = Tarefa{h, 0, -1, prox, gr.fim, 0u, 0, 0};
                }
            }
            falha = __shfl_sync(TODOS, falha, 0);
            h = __shfl_sync(TODOS, h, 0);
            off = __shfl_sync(TODOS, off, 0);
            cam = __shfl_sync(TODOS, cam, 0);
            if (!falha && tot > 0 && n > 0) {
                c.qh = h;
                grava_tarefas(c, pilha, 0, C.tq, off, C.arena_q, (int64_t)cam, tl, R.ein);
            }
            if (c.d > 0) limpa_hash(H, tl);
        }
        if (PODA) {
            limpa_vaga(C, gw, ntoc, lane, 32);
            __syncwarp();
        }
        if (lane == 0) ocup += (unsigned long long)(clock64() - k_ini);
    }
    const long long k_cauda = clock64();
    __syncthreads();  // ociosidade da fase 1 por warp: só a cauda de fim de lançamento dentro do bloco
    const unsigned long long ocio = gw < n_vagas ? (unsigned long long)(clock64() - k_cauda) : 0ull;
    for (int i = tid; i < KSH; i += TPB)
        if (sh_hist[i]) {
            const unsigned long long old = atomicAdd(C.hist + i, sh_hist[i]);
            if (old + sh_hist[i] < old) atomicExch(C.flags + F_TRANSBORDOU, 1);
        }
    descarrega(C, L, lane);
    if (lane == 0) {
        atomicAdd(C.est + E_OCUP_F1, ocup);
        atomicAdd(C.est + E_OCIO_F1, ocio);
        if (rev) atomicAdd(C.est + E_REVERSO, rev);
        atomicAdd(C.est + E_ROTULOS, rotulos);
        atomicAdd(C.est + E_RODADAS, rod);
        atomicAdd(C.est + E_FRONTEIRA, fro);
    }
}

// ------------------------------------------------------------------ fase 2

// R∞ dos grupos quentes [hb, hb + nb) nas vagas 0..nb−1.
__global__ void __launch_bounds__(TPB) bfs_lote(Ctx C, int hb) {
    __shared__ BfsSh<TPB> sb;
    const int j = blockIdx.x;
    const Grupo gr = C.grupos[C.quentes[hb + j].grupo];
    const int32_t lo = __ldg(C.g.ts + gr.ini);
    const int32_t T = (int32_t)::min((int64_t)__ldg(C.g.ts + gr.fim - 1) + C.delta, (int64_t)C.g.t_max);
    unsigned long long rev = 0, rod = 0, fro = 0;
    bfs(C, j, gr.s, lo, T, sb, rev, rod, fro);
    if (threadIdx.x == 0) C.vaga_ntoc[j] = sb.n_toc;
    if (rev) atomicAdd(C.est + E_REV_RECALC, rev);
}

__global__ void __launch_bounds__(TPB) limpa_lote(Ctx C) {
    limpa_vaga(C, blockIdx.x, C.vaga_ntoc[blockIdx.x]);
}

// Onda da fase 2 com tiles de T lanes (CICLOS_TILE): cada tile pega tarefas e faz a sua DFS.
template <bool PODA, bool B, int T>
__global__ void LIMITES_ONDA onda(Ctx C, Onda O) {
    constexpr int NT = TPB / T;  // tiles por bloco
    __shared__ int32_t sh_h[NT][HT];
    __shared__ unsigned long long sh_hist[KSH];
    const int tid = threadIdx.x;
    const Tile<T> tl;
    const int lane = tl.l, tb = tid / T;
    for (int i = tid; i < NT * HT; i += TPB) (&sh_h[0][0])[i] = NADA;
    for (int i = tid; i < KSH; i += TPB) sh_hist[i] = 0;
    __syncthreads();
    volatile int32_t *H = sh_h[tb];
    const int gt = blockIdx.x * NT + tb;
    Quadro *pilha = C.pilhas + (size_t)gt * DMAX;
    const RascunhoDP R = rascunho<B>(C, gt);
    const unsigned long long t0 = relogio();
#ifdef DFS_PERFIL
    const long long k_onda = clock64();
#endif
    Local L;
    Caminho c;
    c.d = 0; c.base = 0; c.qh = -1;
    int32_t sr_prox = 0, sr_fim = 0;  // faixa de sementes em andamento (do grupo c.qh)
    bool ocioso = false, prazo = false, aborta = false;
    unsigned long long tarefas = 0;

    bool trabalhou = false;
    auto checa = [&]() -> bool {
        if (!trabalhou) return false;
        int p = 0;
        if (lane == 0) {
            const unsigned long long dt = relogio() - t0;
            if (dt >= O.dur_prazo || *(volatile int *)(C.flags + F_INCONCLUSIVO)) p = 2;
            else if (dt >= O.dur_min && *(volatile int *)O.ociosos >= O.limiar) p = 1;
        }
        p = tl.shfl(p, 0);
        if (p == 2) prazo = true;
        return p != 0;
    };
    auto grupo = [&](int q) {
        const Grupo gr = C.grupos[C.quentes[q].grupo];
        c.qh = q;
        c.s = gr.s;
        c.r = PODA ? C.r + (size_t)(q - O.hb) * C.passo_r : nullptr;
    };

    int desde = 0;
    while (true) {
        if (c.d == c.base) {
            if (c.base > 0) {
                limpa_hash(H, tl);
                c.d = c.base = 0;
            }
            if (sr_prox < sr_fim) {
                if (++desde >= 16) {
                    desde = 0;
                    if (checa()) break;
                }
                inicia<PODA, false, T>(C, c, sr_prox++, H, tl, L);
                continue;
            }
            if (checa()) break;
            int t = 0;
            if (lane == 0) t = atomicAdd(O.in_prox, 1);
            t = tl.shfl(t, 0);
            if (t >= O.n_in) {
                if (lane == 0) atomicAdd(O.ociosos, 1);
                ocioso = true;
                break;
            }
            tarefas++;
            trabalhou = true;
            const Tarefa tk = O.in[t];
            grupo(tk.q);
            if (tk.k < 0) {
                sr_prox = tk.win;
                sr_fim = tk.hi;
                continue;
            }
            remonta<T>(C, c, tk, O.arena_in, pilha, H, tl, R.ein);
            continue;
        }
        const int st = anda<PODA, false, B, T>(C, c, pilha, H, sh_hist, tl, PASSOS_ONDA, L, R);
        if (st < 0) {
            aborta = true;
            break;
        }
        if (st == 1) continue;
        if (checa()) break;
    }

    if (!ocioso && !aborta) {  // despeja o que sobrou: caminho vivo e faixa de sementes
        const bool vivo = c.d > c.base;
        const int n = vivo ? conta_tarefas(c, pilha, O.fatiar, tl) : 0;
        const int sem_n = sr_prox < sr_fim ? (O.fatiar ? min(FATIAS, sr_fim - sr_prox) : 1) : 0;
        const int tot = n + sem_n;
        if (tot > 0) {
            long long pos = 0;
            unsigned long long cam = 0;
            if (lane == 0) {
                pos = atomicAdd(O.n_out, tot);
                if (n > 0) cam = atomicAdd(O.uso_out, (unsigned long long)(PASSO_ARENA * c.d));
            }
            pos = tl.shfl(pos, 0);
            cam = tl.shfl(cam, 0);
            if (pos + tot > O.cap_out || (n > 0 && (int64_t)cam + PASSO_ARENA * c.d > O.cap_arena)) {
                if (lane == 0) atomicExch(C.flags + F_CAPACIDADE, 1);
            } else {
                if (n > 0) grava_tarefas(c, pilha, O.fatiar, O.out, pos, O.arena_out, (int64_t)cam, tl, R.ein);
                if (lane == 0)
                    for (int f = 0; f < sem_n; f++) {
                        const int32_t a = sr_prox + (int32_t)(((int64_t)(sr_fim - sr_prox) * f) / sem_n);
                        const int32_t b = sr_prox + (int32_t)(((int64_t)(sr_fim - sr_prox) * (f + 1)) / sem_n);
                        O.out[pos + n + f] = Tarefa{c.qh, 0, -1, a, b, 0u, 0, 0};
                    }
            }
        }
        if (c.d > 0) limpa_hash(H, tl);
    }
    if (prazo && !aborta) {
        // No prazo, as tarefas que ninguém pegou passam para a onda seguinte, T de cada vez. As fatias de um mesmo
        // despejo vêm juntas e dividem o caminho: cada caminho distinto do bloco é copiado uma vez só.
        while (true) {
            int t0 = 0;
            if (lane == 0) t0 = atomicAdd(O.in_prox, T);
            t0 = tl.shfl(t0, 0);
            if (t0 >= O.n_in) break;
            const bool tem = t0 + lane < O.n_in;  // as lanes com tarefa formam um prefixo
            Tarefa tk{};
            if (tem) tk = O.in[t0 + lane];
            const int nt = __popc(tl.ballot(tem));
            long long pos = 0;
            if (lane == 0) pos = atomicAdd(O.n_out, nt);
            pos = tl.shfl(pos, 0);
            bool falha = pos + nt > O.cap_out;
            uint32_t pend = tl.ballot(tem && tk.k >= 0);
            while (pend && !falha) {
                const int32_t cam_l = tl.shfl(tk.cam, __ffs(pend) - 1);
                const bool mesmo = ((pend >> lane) & 1u) && tk.cam == cam_l;  // só quem ainda aponta para arena_in
                int kmax = mesmo ? tk.k : -1;
                for (int o = T / 2; o; o >>= 1) kmax = max(kmax, tl.xr(kmax, o));
                unsigned long long nc = 0;
                if (lane == 0) nc = atomicAdd(O.uso_out, (unsigned long long)(PASSO_ARENA * (kmax + 1)));
                nc = tl.shfl(nc, 0);
                if ((int64_t)nc + PASSO_ARENA * (kmax + 1) > O.cap_arena) {
                    falha = true;
                    break;
                }
                for (int i = lane; i < PASSO_ARENA * (kmax + 1); i += T)
                    O.arena_out[nc + i] = __ldcg(O.arena_in + cam_l + i);
                if (mesmo) tk.cam = (int32_t)nc;
                pend &= ~tl.ballot(mesmo);
            }
            if (falha) {
                if (lane == 0) atomicExch(C.flags + F_CAPACIDADE, 1);
                break;
            }
            if (tem) O.out[pos + lane] = tk;
        }
    }
    __syncthreads();
    for (int i = tid; i < KSH; i += TPB)
        if (sh_hist[i]) {
            const unsigned long long old = atomicAdd(C.hist + i, sh_hist[i]);
            if (old + sh_hist[i] < old) atomicExch(C.flags + F_TRANSBORDOU, 1);
        }
    #ifdef DFS_PERFIL
    if (lane == 0) atomicAdd(C.est + E_CICLOS_F2, (unsigned long long)(clock64() - k_onda));
#endif
    descarrega(C, L, lane, T);
    if (lane == 0) atomicAdd(C.est + E_TAREFAS_F2, tarefas);
}

// Bundles: para cada aresta i do CSR direto (u → v no tempo t), a sua posição na vista de bundles (a primeira com
// (v, t), que é a que a DFS usa entre paralelas de mesmo tempo) e o fim do bundle u → v. Um warp por vértice.
__global__ void k_bpos(const int32_t *off, const int32_t *dst, const int32_t *ts, const int32_t *bdst,
                       const int32_t *bts, int32_t n, int32_t *bpos, int32_t *bend) {
    const int lane = threadIdx.x & 31;
    const int64_t passo = ((int64_t)gridDim.x * blockDim.x) >> 5;
    for (int64_t u = (blockIdx.x * (int64_t)blockDim.x + threadIdx.x) >> 5; u < n; u += passo) {
        const int32_t b = off[u], e = off[u + 1];
        for (int32_t i = b + lane; i < e; i += 32) {
            const int32_t v = dst[i], t = ts[i];
            int32_t lo = b, hi = e;
            while (lo < hi) {
                const int32_t m = lo + ((hi - lo) >> 1);
                if (bdst[m] < v) lo = m + 1; else hi = m;
            }
            const int32_t vlo = lo;
            hi = e;
            while (lo < hi) {
                const int32_t m = lo + ((hi - lo) >> 1);
                if (bdst[m] <= v) lo = m + 1; else hi = m;
            }
            const int32_t vhi = lo;
            lo = vlo;
            hi = vhi;
            while (lo < hi) {
                const int32_t m = lo + ((hi - lo) >> 1);
                if (bts[m] < t) lo = m + 1; else hi = m;
            }
            bpos[i] = lo;
            bend[i] = vhi;
        }
    }
}

__global__ void enche(int32_t *p, int64_t n, int32_t v) {
    for (int64_t i = blockIdx.x * (int64_t)blockDim.x + threadIdx.x; i < n; i += (int64_t)gridDim.x * blockDim.x) p[i] = v;
}

// ------------------------------------------------------------------ host

template <class T>
T *sobe_v(const std::vector<T> &h) {
    T *d;
    CK(cudaMalloc(&d, sizeof(T) * std::max<size_t>(h.size(), 1)));
    if (!h.empty()) CK(cudaMemcpy(d, h.data(), sizeof(T) * h.size(), cudaMemcpyHostToDevice));
    return d;
}

static int64_t env_i(const char *nome, int64_t padrao) {
    const char *v = getenv(nome);
    return v ? atoll(v) : padrao;
}

template <bool PODA, bool B>
struct Driver {
    static void fase2(Ctx &C, int S, int grid_onda, int tile, int32_t nq, Tarefa *tout[2], int32_t *aout[2], int64_t cap_t,
                      int64_t cap_a, int *dv, unsigned long long *duso, unsigned long long dur_min,
                      unsigned long long dur_prazo, uint64_t &ondas, uint64_t &lotes, uint64_t &sem_fatiar) {
        std::vector<Quente> qs(nq);
        CK(cudaMemcpy(qs.data(), C.quentes, sizeof(Quente) * nq, cudaMemcpyDeviceToHost));
        const int W = grid_onda * (TPB / tile);  // tiles da onda
        for (int32_t hb = 0; hb < nq; hb += S) {
            const int32_t he = std::min<int32_t>(nq, hb + S);
            lotes++;
            if (PODA) {
                bfs_lote<<<he - hb, TPB>>>(C, hb);
                CK(cudaGetLastError());
            }
            const Tarefa *in = C.tq + qs[hb].tar_ini;
            int32_t n_in = qs[he - 1].tar_ini + qs[he - 1].tar_n - qs[hb].tar_ini;
            const int32_t *ain = C.arena_q;
            int lado = 0;
            while (n_in > 0) {
                // dv: [0] in_prox, [1] n_out, [2] ociosos
                CK(cudaMemsetAsync(dv, 0, 3 * sizeof(int)));
                CK(cudaMemsetAsync(duso, 0, sizeof(unsigned long long)));
                Onda O;
                O.in = in; O.n_in = n_in; O.in_prox = dv;
                O.out = tout[lado]; O.n_out = dv + 1; O.cap_out = cap_t;
                O.arena_in = ain; O.arena_out = aout[lado]; O.uso_out = duso; O.cap_arena = cap_a;
                O.hb = hb;
                O.fatiar = n_in < W ? 1 : 0;  // partida fria: fatia e encurta o tempo mínimo da onda
                if (!O.fatiar) sem_fatiar++;
                O.dur_min = O.fatiar ? std::min<unsigned long long>(dur_min, 200000ull) : dur_min;
                O.dur_prazo = dur_prazo;
                O.ociosos = dv + 2;
                O.limiar = std::max(1, W / 4);
                if (tile == 16) onda<PODA, B, 16><<<grid_onda, TPB>>>(C, O);
                else onda<PODA, B, 32><<<grid_onda, TPB>>>(C, O);
                CK(cudaGetLastError());
                ondas++;
                int h[3];
                CK(cudaMemcpy(h, dv, sizeof(h), cudaMemcpyDeviceToHost));
                int fl[F_NF];
                CK(cudaMemcpy(fl, C.flags, sizeof(fl), cudaMemcpyDeviceToHost));
                if (fl[F_INCONCLUSIVO] || fl[F_CAPACIDADE]) return;
                in = tout[lado];
                ain = aout[lado];
                n_in = h[1];
                lado ^= 1;
            }
            if (PODA) {
                limpa_lote<<<he - hb, TPB>>>(C);
                CK(cudaGetLastError());
            }
        }
    }
};

template <bool PODA, bool B>
int roda_t(const Opcoes &o) {
    const bool poda = PODA;

    double t0 = agora();
    Grafo G = le_grafo(o.arquivo);
    const double t_leitura = agora() - t0;
    if (G.m >= INT32_MAX) { fprintf(stderr, "-modo dfs usa índices de aresta de 32 bits (m = %lld)\n", (long long)G.m); return 1; }

    // Preparação (entra no tempo de cópia): os laços do host rodam em paralelo (OpenMP), como a CPU de 16 threads
    // também monta os seus grupos dentro do tempo de contagem.
    const double t1 = agora();
    CK(cudaFree(0));
    const double t_init = agora() - t1;
    double tp = agora();
    // compactação monótona: só os vértices com alguma aresta (u < v ⇒ f(u) < f(v), ordem dos CSRs intacta)
    std::vector<int32_t> novo(G.n, -1), orig;
    {
        std::vector<uint8_t> ativo(G.n);
#pragma omp parallel for schedule(static)
        for (int32_t x = 0; x < G.n; x++) ativo[x] = G.off[x + 1] > G.off[x] || G.roff[x + 1] > G.roff[x];
        int32_t k = 0;
        for (int32_t x = 0; x < G.n; x++)
            if (ativo[x]) novo[x] = k++;
        orig.resize(k);
#pragma omp parallel for schedule(static)
        for (int32_t x = 0; x < G.n; x++)
            if (ativo[x]) orig[novo[x]] = x;
    }
    const int32_t n = (int32_t)orig.size();
    std::vector<int32_t> off(n + 1), roff(n + 1);
#pragma omp parallel for schedule(static)
    for (int32_t i = 0; i < n; i++) {
        off[i] = (int32_t)G.off[orig[i]];
        roff[i] = (int32_t)G.roff[orig[i]];
    }
    off[n] = roff[n] = (int32_t)G.m;
    {
        std::vector<std::vector<int32_t> *> remapear{&G.dst};
        if (B) remapear.push_back(&G.bdst);
        if (PODA) remapear.push_back(&G.rsrc);
        for (auto *v : remapear) {
            int32_t *x = v->data();
            const int64_t mm = (int64_t)v->size();
#pragma omp parallel for schedule(static)
            for (int64_t i = 0; i < mm; i++) x[i] = novo[x[i]];
        }
    }
    const double t_compacta = agora() - tp;
    tp = agora();
    // grupos (s, balde), contíguos no CSR direto: conta por vértice, prefixo, preenche
    std::vector<Grupo> grupos;
    {
        std::vector<int64_t> ng(n + 1, 0);
        auto percorre = [&](int32_t s, Grupo *saida) {  // devolve quantos grupos s tem; grava se saida != nullptr
            int64_t k = 0;
            int32_t e = off[s];
            while (e < off[s + 1]) {
                const int64_t lim = ((int64_t)G.ts[e] / o.balde + 1) * o.balde;  // início do próximo balde
                int32_t j = e + 1;
                while (j < off[s + 1] && (int64_t)G.ts[j] < lim) ++j;
                if (saida) saida[k] = Grupo{s, e, j};
                ++k;
                e = j;
            }
            return k;
        };
#pragma omp parallel for schedule(dynamic, 4096)
        for (int32_t s = 0; s < n; s++) ng[s + 1] = percorre(s, nullptr);
        for (int32_t s = 0; s < n; s++) ng[s + 1] += ng[s];
        grupos.resize((size_t)ng[n]);
#pragma omp parallel for schedule(dynamic, 4096)
        for (int32_t s = 0; s < n; s++) percorre(s, grupos.data() + ng[s]);
    }
    const double t_grupos = agora() - tp;
    tp = agora();
    Ctx C{};
    C.g.n = n;
    C.g.t_max = G.t_max;
    C.g.off = sobe_v(off); C.g.dst = sobe_v(G.dst); C.g.ts = sobe_v(G.ts);
    C.g.prev_t = C.g.next_t = C.g.bdst = C.g.bts = C.g.bpos = C.g.bend = nullptr;
    if (B) {  // a vista de bundles só serve para achar bpos/bend; depois sai da GPU
        C.g.prev_t = sobe_v(G.prev_t); C.g.next_t = sobe_v(G.next_t); C.g.bts = sobe_v(G.bts);
        int32_t *bdst = sobe_v(G.bdst), *bpos, *bend;
        CK(cudaMalloc(&bpos, sizeof(int32_t) * std::max<int64_t>(G.m, 1)));
        CK(cudaMalloc(&bend, sizeof(int32_t) * std::max<int64_t>(G.m, 1)));
        k_bpos<<<std::max(1, std::min(65535, (n + 7) / 8)), 256>>>(C.g.off, C.g.dst, C.g.ts, bdst, C.g.bts, n, bpos, bend);
        CK(cudaGetLastError());
        CK(cudaDeviceSynchronize());
        CK(cudaFree(bdst));
        C.g.bpos = bpos;
        C.g.bend = bend;
    }
    if (poda) {
        C.g.roff = sobe_v(roff); C.g.rsrc = sobe_v(G.rsrc); C.g.rts = sobe_v(G.rts); C.g.rnext = sobe_v(G.rnext);
    } else {
        C.g.roff = C.g.rsrc = C.g.rts = C.g.rnext = nullptr;
    }
    C.grupos = sobe_v(grupos);
    C.n_grupos = (int32_t)grupos.size();
    CK(cudaDeviceSynchronize());
    const double t_sobe = agora() - tp;
    tp = agora();
    C.delta = o.delta;
    C.confere = (int)env_i("CICLOS_CONFERE", 0);
    C.orig = C.confere ? sobe_v(orig) : nullptr;
    C.orcamento = (int)env_i("CICLOS_ORC", 1 << 15);
    // lote de grupos por atômico na fase 1: medido, 16 piora o modo por warp (stackoverflow 24 h 1,44 → 1,58 s;
    // wiki-talk 72 h 0,32 → 0,45 s): os grupos de um lote são do mesmo vértice e passam a rodar em série num warp
    C.lote_g = (int)std::max<int64_t>(1, env_i("CICLOS_LOTE_G", 1));
    const double ms = 1e6;
    const int64_t prazo_ms = std::max<int64_t>(0, env_i("CICLOS_PRAZO_MS", 100));
    C.dur_brando = (unsigned long long)(prazo_ms * ms);
    C.dur_duro = C.dur_brando + (unsigned long long)(prazo_ms * ms / 2);
    const unsigned long long dur_min = (unsigned long long)(std::max<int64_t>(0, env_i("CICLOS_ONDA_MIN_US", 2000)) * 1e3);
    const unsigned long long dur_prazo = C.dur_brando;

    CK(cudaMalloc(&C.hist, sizeof(unsigned long long) * NH));
    CK(cudaMemset(C.hist, 0, sizeof(unsigned long long) * NH));
    CK(cudaMalloc(&C.est, sizeof(unsigned long long) * E_NE));
    CK(cudaMemset(C.est, 0, sizeof(unsigned long long) * E_NE));
    CK(cudaMalloc(&C.prof_max, sizeof(int)));
    CK(cudaMemset(C.prof_max, 0, sizeof(int)));
    CK(cudaMalloc(&C.flags, sizeof(int) * F_NF));
    CK(cudaMemset(C.flags, 0, sizeof(int) * F_NF));
    CK(cudaMalloc(&C.prox_grupo, sizeof(int)));
    CK(cudaMemset(C.prox_grupo, 0, sizeof(int)));

    // filas de tarefas: quentes da fase 1 e as duas da fase 2
    const int64_t cap_t = env_i("CICLOS_CAP_TAREFAS", (int64_t)1 << 22);
    const int64_t cap_a = env_i("CICLOS_CAP_ARENA", (int64_t)1 << 25);
    C.cap_quentes = (int32_t)std::max<int64_t>(2, env_i("CICLOS_CAP_QUENTES", (int64_t)1 << 20));
    CK(cudaMalloc(&C.quentes, sizeof(Quente) * C.cap_quentes));
    CK(cudaMalloc(&C.reserva_q, sizeof(unsigned long long)));
    CK(cudaMemset(C.reserva_q, 0, sizeof(unsigned long long)));
    C.cap_tq = std::max<int64_t>(64, env_i("CICLOS_CAP_TQ", cap_t));
    CK(cudaMalloc(&C.tq, sizeof(Tarefa) * C.cap_tq));
    C.cap_arena_q = std::max<int64_t>(64, env_i("CICLOS_CAP_AQ", cap_a));
    CK(cudaMalloc(&C.arena_q, sizeof(int32_t) * C.cap_arena_q));
    CK(cudaMalloc(&C.uso_arena_q, sizeof(unsigned long long)));
    CK(cudaMemset(C.uso_arena_q, 0, sizeof(unsigned long long)));
    Tarefa *tout[2];
    int32_t *aout[2];
    for (int i = 0; i < 2; i++) {
        CK(cudaMalloc(&tout[i], sizeof(Tarefa) * cap_t));
        CK(cudaMalloc(&aout[i], sizeof(int32_t) * cap_a));
    }
    int *dv;
    unsigned long long *duso;
    CK(cudaMalloc(&dv, 4 * sizeof(int)));
    CK(cudaMalloc(&duso, sizeof(unsigned long long)));

    // vagas: S = min(blocos residentes, memória livre)
    cudaDeviceProp prop;
    CK(cudaGetDeviceProperties(&prop, 0));
    int occ1 = 0, occ2 = 0, occ1w = 0;
    // Fase 1: um grupo por bloco de 4 warps (bloco) ou por warp (warp); CICLOS_F1. O bloco ganha quando as
    // fronteiras da BFS reversa são largas (AML: 104 vértices por rodada), o warp quando são estreitas
    // (stackoverflow, wiki-talk, email-eu), porque roda 2,7 a 4 vezes mais grupos ao mesmo tempo. No modo auto
    // (padrão), os 4 primeiros lançamentos alternam os dois e o de maior vazão (grupos por segundo) fica.
    const std::string modo_f1 = getenv("CICLOS_F1") ? getenv("CICLOS_F1") : "auto";
    if (modo_f1 != "bloco" && modo_f1 != "warp" && modo_f1 != "auto") {
        fprintf(stderr, "CICLOS_F1 tem que ser auto, bloco ou warp\n");
        return 1;
    }
    const int nw1 = WARPS;
    CK(cudaOccupancyMaxActiveBlocksPerMultiprocessor(&occ1, fase1<PODA, B>, TPB, 0));
    // tile da fase 2: 32 lanes (um caminho por warp) ou 16 (dois por warp); CICLOS_TILE
    const int tile = env_i("CICLOS_TILE", 32) == 16 ? 16 : 32;
    if (tile == 16) CK(cudaOccupancyMaxActiveBlocksPerMultiprocessor(&occ2, onda<PODA, B, 16>, TPB, 0));
    else CK(cudaOccupancyMaxActiveBlocksPerMultiprocessor(&occ2, onda<PODA, B, 32>, TPB, 0));
    CK(cudaOccupancyMaxActiveBlocksPerMultiprocessor(&occ1w, fase1w<PODA, B>, TPB, 0));
    const int S_res = prop.multiProcessorCount * occ1;
    const int grid_onda = prop.multiProcessorCount * occ2;
    // fase 1 por bloco (um grupo por bloco de 4 warps) ou por warp (um grupo por warp): CICLOS_F1=bloco|warp
    int escolha_f1 = modo_f1 == "warp" ? 1 : modo_f1 == "bloco" ? 0 : -1;  // −1: ainda amostrando
    double amostra_t[2] = {0, 0}, amostra_g[2] = {0, 0};
    int prox_antes = 0;
    const int S_res_w = prop.multiProcessorCount * occ1w * WARPS;  // warps residentes da fase 1 por warp
    C.passo_r = ((int64_t)n + 3) / 4 * 4;
    C.nw = (n + 31) / 32;
    C.fcap = (int32_t)std::min<int64_t>(n, env_i("CICLOS_FCAP", (int64_t)1 << 16));
    if (C.fcap < 1) C.fcap = 1;
    const size_t bytes_vaga = poda ? 4 * (size_t)C.passo_r + 8 * (size_t)C.nw + 12 * (size_t)C.fcap : 0;
    const int max_warps = std::max({S_res * nw1, grid_onda * (TPB / tile), S_res_w});  // pilhas: uma por tile
    CK(cudaMalloc(&C.pilhas, sizeof(Quadro) * (size_t)DMAX * max_warps));
    if (B) {
        // maior número de tempos de um bundle dentro de uma janela δ (dois ponteiros): tamanho do rascunho da DP
        int64_t maxw = 1;
#pragma omp parallel for schedule(dynamic, 4096) reduction(max : maxw)
        for (int32_t u = 0; u < n; u++)
            for (int32_t i = off[u], j = off[u]; i < off[u + 1]; i++) {
                if (i > off[u] && G.bdst[i] != G.bdst[i - 1]) j = i;
                while ((int64_t)G.bts[i] - G.bts[j] >= o.delta && j < i) j++;
                maxw = std::max<int64_t>(maxw, i - j + 1);
            }
        C.dp_maxw = (int32_t)maxw;
        C.dp_reg = (int)std::max<int64_t>(1, std::min<int64_t>(32, env_i("CICLOS_DP_REG_MAX", 32)));
        {
            size_t lv, tt;
            CK(cudaMemGetInfo(&lv, &tt));
            const size_t quer = sizeof(unsigned long long) * 2 * (size_t)maxw * max_warps;
            if (quer > lv / 4) {
                fprintf(stderr, "rascunho da DP grande demais (%zu tempos num bundle dentro de δ: %.1f GB)\n",
                        (size_t)maxw, quer / 1e9);
                return 1;
            }
        }
        CK(cudaMalloc(&C.dp_faixas, sizeof(int2) * (size_t)DMAX * max_warps));
        CK(cudaMalloc(&C.dp_ein, sizeof(int32_t) * (size_t)DMAX * max_warps));
        CK(cudaMalloc(&C.dp_buf, sizeof(unsigned long long) * 2 * (size_t)maxw * max_warps));
    }
    size_t livre, total;
    CK(cudaMemGetInfo(&livre, &total));
    const size_t folga = (size_t)512 << 20;
    // S: blocos da fase 1 (uma vaga cada); S2 ≥ S: vagas da fase 2 (tamanho do lote de grupos quentes). Com
    // grafo pequeno cabem muito mais vagas que blocos residentes, e um lote maior evita caudas ociosas.
    int S = S_res, S2 = S_res;
    if (poda) {
        const int64_t cabe = livre > folga ? (int64_t)((livre - folga) * 0.7 / std::max<size_t>(bytes_vaga, 1)) : 0;
        if (cabe < 1) { fprintf(stderr, "memória da GPU insuficiente para uma vaga de R∞ (%.1f MB)\n", bytes_vaga / 1e6); return 1; }
        S2 = (int)std::max<int64_t>(1, std::min<int64_t>(cabe, env_i("CICLOS_SLOTS2", 4096)));
        S = std::min(S, S2);
    }
    if (getenv("CICLOS_SLOTS")) {  // teste: limita as vagas (S2) e, por consequência, os blocos da fase 1
        S2 = (int)std::max<int64_t>(1, std::min<int64_t>(poda ? S2 : INT32_MAX, env_i("CICLOS_SLOTS", S2)));
        S = std::min(S, S2);
    }
    // por warp: uma vaga por warp, até onde a memória deixa (com -poda 0 não há vaga: todos os warps residentes)
    const int n_vagas_w = std::max(1, poda ? std::min(S_res_w, S2) : S_res_w);
    const int grid_f1w = (n_vagas_w + WARPS - 1) / WARPS;
    if (poda) {
        CK(cudaMalloc(&C.r, 4 * (size_t)C.passo_r * S2));
        CK(cudaMalloc(&C.bits, 8 * (size_t)C.nw * S2));
        CK(cudaMemset(C.bits, 0, 8 * (size_t)C.nw * S2));
        CK(cudaMalloc(&C.filas, 12 * (size_t)C.fcap * S2));
        CK(cudaMalloc(&C.vaga_ntoc, sizeof(int32_t) * S2));
        enche<<<1024, 256>>>(C.r, (int64_t)C.passo_r * S2, INT32_MIN);
        CK(cudaGetLastError());
    }
    // lotes de grupos só com filas de quentes folgadas (os testes de estresse usam filas minúsculas)
    {
        const int64_t unidades = std::max<int64_t>((int64_t)S * WARPS, n_vagas_w);
        if ((int64_t)C.cap_quentes < unidades * C.lote_g * 4 || C.cap_tq < unidades * C.lote_g * 128) C.lote_g = 1;
    }
    CK(cudaDeviceSynchronize());
    const double t_aloca = agora() - tp;
    const double t_copia = agora() - t1;

    // ---------------- contagem
    const double t2 = agora();
    uint64_t lanc_f1 = 0, drenagens = 0, ondas = 0, lotes = 0, sem_fatiar = 0, quentes_tot = 0, tarefas_q = 0;
    double t_f1 = 0, t_f2 = 0;
    int fl[F_NF] = {0, 0, 0};
    while (true) {
        double a = agora();
        const int usa_warp = escolha_f1 >= 0 ? escolha_f1 : (int)(lanc_f1 % 2);
        if (usa_warp) fase1w<PODA, B><<<grid_f1w, TPB>>>(C, n_vagas_w);
        else fase1<PODA, B><<<S, TPB>>>(C);
        CK(cudaGetLastError());
        CK(cudaDeviceSynchronize());
        const double dt = agora() - a;
        t_f1 += dt;
        lanc_f1++;
        int prox;
        unsigned long long res;
        CK(cudaMemcpy(&prox, C.prox_grupo, sizeof(int), cudaMemcpyDeviceToHost));
        if (escolha_f1 < 0) {  // amostragem do modo auto
            amostra_t[usa_warp] += dt;
            amostra_g[usa_warp] += std::min(prox, C.n_grupos) - prox_antes;
            if (lanc_f1 >= 4)
                escolha_f1 = amostra_g[1] / std::max(amostra_t[1], 1e-9) > amostra_g[0] / std::max(amostra_t[0], 1e-9) ? 1 : 0;
        }
        prox_antes = std::min(prox, C.n_grupos);
        CK(cudaMemcpy(&res, C.reserva_q, sizeof(res), cudaMemcpyDeviceToHost));
        CK(cudaMemcpy(fl, C.flags, sizeof(fl), cudaMemcpyDeviceToHost));
        if (fl[F_INCONCLUSIVO] || fl[F_CAPACIDADE]) break;
        const int32_t nq = (int32_t)(res >> RESERVA_BITS);
        unsigned long long uso;
        CK(cudaMemcpy(&uso, C.uso_arena_q, sizeof(uso), cudaMemcpyDeviceToHost));
        const bool acabou = prox >= C.n_grupos;
        const bool meio = (int64_t)nq * 2 > C.cap_quentes || (int64_t)(res & ((1ull << RESERVA_BITS) - 1)) * 2 > C.cap_tq ||
                          (int64_t)uso * 2 > C.cap_arena_q;
        if (nq > 0 && (acabou || meio)) {
            a = agora();
            quentes_tot += (uint64_t)nq;
            tarefas_q += res & ((1ull << RESERVA_BITS) - 1);
            Driver<PODA, B>::fase2(C, S2, grid_onda, tile, nq, tout, aout, cap_t, cap_a, dv, duso, dur_min, dur_prazo, ondas,
                                  lotes, sem_fatiar);
            CK(cudaDeviceSynchronize());
            t_f2 += agora() - a;
            drenagens++;
            CK(cudaMemset(C.reserva_q, 0, sizeof(unsigned long long)));
            CK(cudaMemset(C.uso_arena_q, 0, sizeof(unsigned long long)));
            CK(cudaMemcpy(fl, C.flags, sizeof(fl), cudaMemcpyDeviceToHost));
            if (fl[F_INCONCLUSIVO] || fl[F_CAPACIDADE]) break;
        }
        if (acabou) break;
    }
    CK(cudaDeviceSynchronize());
    const double t_conta = agora() - t2;

    if (fl[F_CAPACIDADE]) { fprintf(stderr, "ERRO: estourou a capacidade das filas de tarefas da GPU\n"); return 3; }
    CK(cudaMemcpy(fl, C.flags, sizeof(fl), cudaMemcpyDeviceToHost));
    if (fl[F_TRANSBORDOU]) {
        fprintf(stderr, "TRANSBORDOU: uma contagem passou de 2^64 − 1. Nenhum total foi impresso.\n");
        return 4;
    }
    if (fl[F_INCONCLUSIVO]) {
        fprintf(stderr, "INCONCLUSIVO: caminho vivo com DMAX = %d arestas. Nenhum total foi impresso.\n", DMAX);
        return 2;
    }
    std::vector<unsigned long long> h(NH), e(E_NE);
    CK(cudaMemcpy(h.data(), C.hist, sizeof(unsigned long long) * NH, cudaMemcpyDeviceToHost));
    CK(cudaMemcpy(e.data(), C.est, sizeof(unsigned long long) * E_NE, cudaMemcpyDeviceToHost));
    int prof_max;
    CK(cudaMemcpy(&prof_max, C.prof_max, sizeof(int), cudaMemcpyDeviceToHost));
    imprime_histograma(std::vector<uint64_t>(h.begin(), h.end()));

    CK(cudaMemGetInfo(&livre, &total));
    fprintf(stderr, "Grafo: n = %d (ativos %d), m = %lld | k = 0 (todos os ciclos), delta = %lld s | modo dfs, poda %d, balde %lld\n",
            G.n, n, (long long)G.m, (long long)o.delta, (int)poda, (long long)o.balde);
    fprintf(stderr, "Tempo leitura: %.3f s | copia para a GPU: %.3f s | contagem: %.3f s (fase 1 %.3f s, fase 2 %.3f s)\n",
            t_leitura, t_copia, t_conta, t_f1, t_f2);
    fprintf(stderr, "Contadores: grupos=%d, bundles=%d, prof_max=%d, avanco=%llu, reverso=%llu, rotulos=%llu, dp=%llu\n",
            C.n_grupos, (int)B, prof_max, (unsigned long long)e[E_AVANCO], (unsigned long long)e[E_REVERSO],
            (unsigned long long)e[E_ROTULOS], (unsigned long long)e[E_DP]);
    if (C.confere) fprintf(stderr, "Conferência: hash_rotulos=%016llx\n", (unsigned long long)e[E_HASH_ROT]);
    if (B && e[E_CICLOS_F2])
        fprintf(stderr, "Bundles: ciclos de warp dentro da DP %.1f%% dos ciclos de warp da fase 2 (inclui a DP da fase 1)\n",
                100.0 * e[E_CICLOS_DP] / (double)e[E_CICLOS_F2]);
#ifdef DFS_PERFIL
    if (poda) {
        fprintf(stderr, "Tocados por grupo (grupos com 0, [1,2), [2,4), [4,8), ...):");
        for (int b = 0; b < 24; b++) fprintf(stderr, " %llu", (unsigned long long)e[E_TOC0 + b]);
        fprintf(stderr, "\n");
        fprintf(stderr, "Atômicos da BFS reversa: pre_filtro=%llu tentativas_atomicMax=%llu perdidas=%llu\n",
                (unsigned long long)e[E_PREFILTRO], (unsigned long long)e[E_AMAX_TENT],
                (unsigned long long)e[E_AMAX_PERDA]);
    }
#endif
    if (poda)
        fprintf(stderr, "BFS reversa: rodadas %llu (%.2f por grupo), vértices na fronteira %llu (%.1f por rodada)\n",
                (unsigned long long)e[E_RODADAS], (double)e[E_RODADAS] / std::max(1, C.n_grupos),
                (unsigned long long)e[E_FRONTEIRA], (double)e[E_FRONTEIRA] / std::max(1ull, e[E_RODADAS]));
    fprintf(stderr, "Arestas examinadas no avanço: %llu (%.2f G/s) | lanes ativas %.1f%% | passos %llu | sementes %llu\n",
            (unsigned long long)e[E_AVANCO], e[E_AVANCO] / t_conta / 1e9,
            e[E_CAP_LANES] ? 100.0 * e[E_LANES] / (double)e[E_CAP_LANES] : 0.0, (unsigned long long)e[E_PASSOS],
            (unsigned long long)e[E_SEMENTES]);
    fprintf(stderr, "Fase 1 %s: vagas S = %d, S2 = %d (%.1f MB cada), lançamentos %llu, ociosidade %.1f%% | fase 2: drenagens %llu, "
                    "grupos quentes %llu, tarefas iniciais %llu, lotes %llu, ondas %llu (sem fatiar %llu), tarefas pegas %llu, "
                    "reverso recalculado %llu\n",
            (modo_f1 + (modo_f1 != "auto" ? "" : escolha_f1 == 1 ? " → warp" : escolha_f1 == 0 ? " → bloco" : "")).c_str(),
            escolha_f1 == 1 ? n_vagas_w : S, S2, bytes_vaga / 1e6, (unsigned long long)lanc_f1,
            (e[E_OCIO_F1] + e[E_OCUP_F1]) ? 100.0 * e[E_OCIO_F1] / (double)(e[E_OCIO_F1] + e[E_OCUP_F1]) : 0.0,
            (unsigned long long)drenagens, (unsigned long long)quentes_tot, (unsigned long long)tarefas_q,
            (unsigned long long)lotes, (unsigned long long)ondas, (unsigned long long)sem_fatiar,
            (unsigned long long)e[E_TAREFAS_F2], (unsigned long long)e[E_REV_RECALC]);
    fprintf(stderr, "Preparação: init CUDA %.3f s | compactação %.3f s | grupos %.3f s | subida %.3f s | alocação %.3f s "
                    "(%d threads no host, lote de grupos %d)\n",
            t_init, t_compacta, t_grupos, t_sobe, t_aloca, omp_get_max_threads(), C.lote_g);
    fprintf(stderr, "Memória da GPU em uso: %.2f GB de %.2f GB\n", (total - livre) / 1e9, total / 1e9);
    return 0;
}

inline int roda(const Opcoes &o) {
    if (o.bundles) return o.poda ? roda_t<true, true>(o) : roda_t<false, true>(o);
    return o.poda ? roda_t<true, false>(o) : roda_t<false, false>(o);
}

}  // namespace dfs
