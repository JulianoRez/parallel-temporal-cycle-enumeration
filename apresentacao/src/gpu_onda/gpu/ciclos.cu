// Ciclos temporais na GPU: fronteira nível a nível no estilo Gunrock.
//
//   ciclos_gpu -f grafo.txt -tw 72 [-k 0|K] [-modo dfs|ingenuo|lb] [-poda 0|1] [-balde 3600] [-C 22] [-fusao 0|1]
//
// -k 0 com -modo dfs (o padrão): DFS cooperativa por warp com R∞ denso por bloco (dfs.cuh).
// A fronteira nível a nível abaixo fica para o -k K e, com -modo lb -k 0, como a GPU antiga da ablação.
//
// -k 0 (padrão): todos os ciclos. A poda usa R∞(x), a última saída de x que ainda volta a s (qualquer número
// de arestas), e os níveis são alocados conforme a busca desce; se um caminho vivo chegar a DMAX arestas, a
// execução termina como INCONCLUSIVO, sem total. -k K: só ciclos com até K arestas (ablação).
//
// Caminho parcial no nível d (d arestas): vértices v[0..d] (v[0] = s), last_t (tempo da última aresta),
// tmax = t0 + δ e o grupo da poda. Próxima aresta: tempo em (last_t, tmax], vértice novo; fecha ao voltar a s.
// Níveis materializados: 1..k−2 com fusão (o nível k−1 só conta as arestas de volta a s) ou 1..k−1 sem.
// Cada nível tem capacidade C; o trabalho de um nível é cortado em pedaços de até C arestas, e cada pedaço
// desce em profundidade antes do próximo (pilha de níveis).
#include <cub/cub.cuh>

#include <cstdio>
#include <vector>

#include "../grafo.hpp"

#define CK(x)                                                                                   \
    do {                                                                                        \
        cudaError_t e_ = (x);                                                                   \
        if (e_ != cudaSuccess) {                                                                \
            fprintf(stderr, "CUDA %s:%d: %s\n", __FILE__, __LINE__, cudaGetErrorString(e_));   \
            exit(1);                                                                            \
        }                                                                                       \
    } while (0)

constexpr int DMAX = 256;    // maior ciclo contado (arestas); no modo completo, trava de profundidade
constexpr int KSH = 64;      // tamanhos < KSH somam no histograma em shared; os maiores vão direto ao global
constexpr int64_t CAP_MIN = (int64_t)1 << 12;  // menor capacidade de um nível no modo completo
constexpr int BLOCO = 256;

// itens por pedaço no último nível (que não grava filhos e por isso não depende de C)
constexpr uint64_t PASSO_ULTIMO = (uint64_t)1 << 30;
static inline unsigned blocos(int64_t n) { return (unsigned)std::max<int64_t>(1, (n + BLOCO - 1) / BLOCO); }

#include "dfs.cuh"  // -modo dfs (padrão no modo completo)

// ------------------------------------------------------------------ grafo na GPU

struct GrafoD {
    int32_t n;
    int64_t m;
    const int64_t *off;
    const int32_t *src, *dst, *ts;      // direto, ordenado por (u, t); src[e] = origem de e
    const int32_t *bdst, *bts;          // bundles, ordenado por (u, v, t)
    const int64_t *roff;
    const int32_t *rsrc, *rts, *rnext;  // reverso, ordenado por (v, t)
};

template <class T>
T *sobe(const std::vector<T> &h) {
    T *d;
    CK(cudaMalloc(&d, sizeof(T) * std::max<size_t>(h.size(), 1)));
    if (!h.empty()) CK(cudaMemcpy(d, h.data(), sizeof(T) * h.size(), cudaMemcpyHostToDevice));
    return d;
}

// primeiro índice em [lo, hi) com a[i] > x
template <class T>
__device__ __forceinline__ int64_t upper(const T *a, int64_t lo, int64_t hi, T x) {
    while (lo < hi) {
        int64_t m = (lo + hi) >> 1;
        if (a[m] <= x) lo = m + 1; else hi = m;
    }
    return lo;
}
// primeiro índice em [lo, hi) com a[i] >= x
template <class T>
__device__ __forceinline__ int64_t lower(const T *a, int64_t lo, int64_t hi, T x) {
    while (lo < hi) {
        int64_t m = (lo + hi) >> 1;
        if (a[m] < x) lo = m + 1; else hi = m;
    }
    return lo;
}

// número de arestas w→s com tempo em (a, b]
__device__ __forceinline__ uint64_t conta_volta(const GrafoD &g, int32_t w, int32_t s, int32_t a, int32_t b) {
    if (b <= a) return 0;
    int64_t fim = g.off[w + 1];
    int64_t lo = lower(g.bdst, g.off[w], fim, s);
    if (lo == fim || g.bdst[lo] != s) return 0;  // caso comum: w não tem aresta para s
    int64_t hi = upper(g.bdst, lo, fim, s);
    return (uint64_t)(upper(g.bts, lo, hi, b) - upper(g.bts, lo, hi, a));
}

// ------------------------------------------------------------------ rótulos da poda

// Rótulos esparsos (grupo, x, r, R), ordenados por chave = grupo << 32 | x e depois por r.
// R = última saída de x que ainda volta a s em ≤ r arestas, dentro da janela do grupo.
// No modo completo, uma entrada por chave, com rinf = R∞ (máximo sobre qualquer número de arestas).
struct Rotulos {
    const uint64_t *chave = nullptr;
    const uint64_t *val = nullptr;   // modo com k: r << 32 | R
    const int32_t *rinf = nullptr;   // modo completo: R∞
    const int64_t *goff = nullptr;   // rótulos do grupo c em [goff[c], goff[c + 1])
    int64_t tam = 0;
};

// Ainda dá para sair de w depois de t e voltar a s com até `resta` arestas?
__device__ __forceinline__ bool pode(const Rotulos &P, int32_t grp, int32_t w, int resta, int32_t t) {
    uint64_t c = ((uint64_t)(uint32_t)grp << 32) | (uint32_t)w;
    int64_t fim = P.goff[grp + 1];
    int64_t i = lower(P.chave, P.goff[grp], fim, c);
    int32_t melhor = INT32_MIN;
    for (; i < fim && P.chave[i] == c; i++) {
        if ((int)(P.val[i] >> 32) > resta) break;
        melhor = (int32_t)(uint32_t)P.val[i];  // R cresce com r
    }
    return melhor > t;
}

// Modo completo: ainda dá para sair de w depois de t e voltar a s, com qualquer número de arestas?
__device__ __forceinline__ bool pode_inf(const Rotulos &P, int32_t grp, int32_t w, int32_t t) {
    uint64_t c = ((uint64_t)(uint32_t)grp << 32) | (uint32_t)w;
    int64_t fim = P.goff[grp + 1];
    int64_t i = lower(P.chave, P.goff[grp], fim, c);
    return i < fim && P.chave[i] == c && P.rinf[i] > t;
}

// ------------------------------------------------------------------ fronteira

struct Nivel {
    int d = 0;
    int64_t C = 0;
    int32_t *v = nullptr;  // v[j * C + p], j = 0..d
    int32_t *last_t = nullptr, *tmax = nullptr, *grp = nullptr;
    int64_t *begin = nullptr;
    uint64_t *cnt = nullptr, *scan = nullptr;  // C + 1 posições
};

struct Params {
    GrafoD g;
    Rotulos P;
    int k, fusao, poda, rmax;   // k = 0: modo completo; com k, rótulos existem para r = 1..rmax
    unsigned long long *hist;   // DMAX + 1
    unsigned long long *cont;   // tamanho do próximo nível
};

struct Resultado {
    int tam = 0;  // > 0: soma `n` ciclos deste tamanho
    unsigned long long n = 0;
    bool filho = false;  // grava (w, t) no próximo nível
};

// O que fazer com a aresta (u → w, t) saindo do caminho p do nível cur.d.
__device__ __forceinline__ Resultado avalia(const Params &P, const Nivel &cur, int64_t p, int32_t s, int32_t w,
                                            int32_t t, int32_t tmax, int32_t grp) {
    Resultado r;
    int d = cur.d;
    if (w == s) { r.tam = d + 1; r.n = 1; return r; }
    if (t >= tmax) return r;  // nenhuma aresta seguinte cabe em (t, tmax]
    if (P.k && d + 1 > P.k - 1) return r;
    for (int j = 1; j <= d; j++)
        if (cur.v[(int64_t)j * cur.C + p] == w) return r;
    if (P.k == 0) {  // modo completo: só a poda por R∞
        r.filho = !P.poda || pode_inf(P.P, grp, w, t);
        return r;
    }
    if (P.fusao && d + 1 == P.k - 1) {
        r.n = conta_volta(P.g, w, s, t, tmax);
        r.tam = r.n ? P.k : 0;
        return r;
    }
    int resta = P.k - (d + 1);
    if (P.poda && resta <= P.rmax && !pode(P.P, grp, w, resta, t)) return r;
    r.filho = true;
    return r;
}

__device__ __forceinline__ void grava_filho(const Nivel &cur, const Nivel &nxt, int64_t p, int64_t q, int32_t w,
                                            int32_t t, int32_t tmax, int32_t grp) {
    for (int j = 0; j <= cur.d; j++) nxt.v[(int64_t)j * nxt.C + q] = cur.v[(int64_t)j * cur.C + p];
    nxt.v[(int64_t)(cur.d + 1) * nxt.C + q] = w;
    nxt.last_t[q] = t;
    nxt.tmax[q] = tmax;
    if (nxt.grp) nxt.grp[q] = grp;
}

// posição de escrita com um atomicAdd por warp (todas as threads do warp têm que chegar aqui)
__device__ __forceinline__ int64_t reserva_warp(bool quer, unsigned long long *cont) {
    unsigned mask = __ballot_sync(0xffffffffu, quer);
    if (!mask) return -1;
    int lane = threadIdx.x & 31;
    int lider = __ffs(mask) - 1;
    unsigned long long base = 0;
    if (lane == lider) base = atomicAdd(cont, (unsigned long long)__popc(mask));
    base = __shfl_sync(0xffffffffu, base, lider);
    return quer ? (int64_t)(base + __popc(mask & ((1u << lane) - 1))) : -1;
}

__device__ __forceinline__ void hist_inicio(unsigned long long *sh) {
    for (int i = threadIdx.x; i < KSH; i += blockDim.x) sh[i] = 0;
    __syncthreads();
}
__device__ __forceinline__ void hist_soma(unsigned long long *sh, unsigned long long *hist, int tam,
                                          unsigned long long n) {
    if (tam < KSH) atomicAdd(&sh[tam], n); else atomicAdd(&hist[tam], n);
}
__device__ __forceinline__ void hist_fim(unsigned long long *sh, unsigned long long *hist) {
    __syncthreads();
    for (int i = threadIdx.x; i < KSH; i += blockDim.x)
        if (sh[i]) atomicAdd(&hist[i], sh[i]);
}

// Arestas iniciais [e0, e0 + n) viram caminhos do nível 1 (k = 2 com fusão: fecham direto).
__global__ void k_sementes(Params P, Nivel n1, int64_t e0, int64_t n, int64_t delta, const int32_t *gid) {
    __shared__ unsigned long long sh[KSH];
    hist_inicio(sh);
    int64_t i = (int64_t)blockIdx.x * blockDim.x + threadIdx.x;
    bool quer = false;
    int32_t s = 0, w = 0, t = 0, tmax = 0, grp = 0;
    if (i < n) {
        int64_t e = e0 + i;
        s = P.g.src[e]; w = P.g.dst[e]; t = P.g.ts[e];
        tmax = (int32_t)min((int64_t)t + delta, (int64_t)INT32_MAX - 1);
        grp = gid ? gid[i] : 0;
        if (P.fusao && P.k == 2) {
            unsigned long long c = conta_volta(P.g, w, s, t, tmax);
            if (c) atomicAdd(&sh[2], c);
        } else {
            // modo completo com poda: a semente só nasce se v ainda volta a s depois de t0
            quer = t < tmax && (P.k != 0 || !P.poda || pode_inf(P.P, grp, w, t));
        }
    }
    int64_t q = reserva_warp(quer, P.cont);
    if (quer) {
        n1.v[q] = s;
        n1.v[n1.C + q] = w;
        n1.last_t[q] = t;
        n1.tmax[q] = tmax;
        if (n1.grp) n1.grp[q] = grp;
    }
    hist_fim(sh, P.hist);
}

// Para cada caminho, o trecho de arestas com tempo em (last_t, tmax]; cnt[n] = 0 para o scan dar o total.
__global__ void k_faixas(GrafoD g, Nivel cur, int64_t n) {
    int64_t p = (int64_t)blockIdx.x * blockDim.x + threadIdx.x;
    if (p > n) return;
    if (p == n) { cur.cnt[p] = 0; return; }
    int32_t u = cur.v[(int64_t)cur.d * cur.C + p];
    int64_t a = upper(g.ts, g.off[u], g.off[u + 1], cur.last_t[p]);
    int64_t b = upper(g.ts, a, g.off[u + 1], cur.tmax[p]);
    cur.begin[p] = a;
    cur.cnt[p] = (uint64_t)(b - a);
}

// LB, passo 1: caminho que contém o primeiro item de cada bloco do pedaço (part[nb] = o do último item).
// Uma thread por bloco, todas em paralelo. Antes isso era feito pela thread 0 de cada bloco, com o resto
// do bloco esperando no __syncthreads: duas buscas encadeadas no scan inteiro por bloco (regressão de ~30%
// sem poda, vista na medição).
__global__ void k_particiona(const uint64_t *scan, int64_t n, uint64_t pos, uint64_t fim, int64_t nb, int64_t *part) {
    int64_t b = (int64_t)blockIdx.x * blockDim.x + threadIdx.x;
    if (b > nb) return;
    uint64_t j = b < nb ? pos + (uint64_t)b * BLOCO : fim - 1;
    part[b] = upper(scan, (int64_t)0, n + 1, j) - 1;  // último p com scan[p] <= j
}

// LB, passo 2: uma aresta (item de trabalho) por thread; o caminho sai da busca binária no scan, só entre
// part[b] e part[b + 1] (os itens do bloco b caem nesses caminhos).
__global__ void k_expande_lb(Params P, Nivel cur, Nivel nxt, const int64_t *part, uint64_t pos, uint64_t fim) {
    __shared__ unsigned long long sh[KSH];
    const int64_t f0 = part[blockIdx.x], f1 = part[blockIdx.x + 1] + 1;
    hist_inicio(sh);
    uint64_t j = pos + (uint64_t)blockIdx.x * BLOCO + threadIdx.x;
    Resultado r;
    int64_t p = 0;
    int32_t w = 0, t = 0, tmax = 0, grp = 0;
    if (j < fim) {
        p = upper(cur.scan, f0, f1, (uint64_t)j) - 1;
        int64_t e = cur.begin[p] + (int64_t)(j - cur.scan[p]);
        w = P.g.dst[e]; t = P.g.ts[e];
        tmax = cur.tmax[p];
        grp = cur.grp ? cur.grp[p] : 0;
        r = avalia(P, cur, p, cur.v[p], w, t, tmax, grp);
        if (r.tam) hist_soma(sh, P.hist, r.tam, r.n);
    }
    int64_t q = reserva_warp(r.filho, P.cont);
    if (r.filho) grava_filho(cur, nxt, p, q, w, t, tmax, grp);
    hist_fim(sh, P.hist);
}

// Ingênuo: uma thread por caminho, percorrendo a parte do seu trecho que cai no pedaço [pos, fim).
__global__ void k_expande_ingenuo(Params P, Nivel cur, Nivel nxt, int64_t p0, int64_t p1, uint64_t pos,
                                  uint64_t fim) {
    __shared__ unsigned long long sh[KSH];
    hist_inicio(sh);
    int64_t p = p0 + (int64_t)blockIdx.x * blockDim.x + threadIdx.x;
    if (p < p1) {
        int32_t s = cur.v[p], tmax = cur.tmax[p], grp = cur.grp ? cur.grp[p] : 0;
        uint64_t a = max(cur.scan[p], pos), b = min(cur.scan[p + 1], fim);
        for (uint64_t j = a; j < b; j++) {
            int64_t e = cur.begin[p] + (int64_t)(j - cur.scan[p]);
            int32_t w = P.g.dst[e], t = P.g.ts[e];
            Resultado r = avalia(P, cur, p, s, w, t, tmax, grp);
            if (r.tam) hist_soma(sh, P.hist, r.tam, r.n);
            if (r.filho) {
                int64_t q = (int64_t)atomicAdd(P.cont, 1ULL);
                grava_filho(cur, nxt, p, q, w, t, tmax, grp);
            }
        }
    }
    hist_fim(sh, P.hist);
}

// caminhos que têm arestas no pedaço [pos, fim): [p0, p1)
__global__ void k_caminhos_do_pedaco(const uint64_t *scan, int64_t n, uint64_t pos, uint64_t fim, int64_t *saida) {
    int64_t lo = 0, hi = n + 1;  // primeiro índice com scan > pos
    while (lo < hi) { int64_t m = (lo + hi) >> 1; if (scan[m] <= pos) lo = m + 1; else hi = m; }
    saida[0] = lo - 1;
    lo = 0; hi = n + 1;          // primeiro índice com scan >= fim
    while (lo < hi) { int64_t m = (lo + hi) >> 1; if (scan[m] < fim) lo = m + 1; else hi = m; }
    saida[1] = lo;
}

// ------------------------------------------------------------------ memória temporária do CUB

struct Temp {
    void *p = nullptr;
    size_t tam = 0;
    void *pega(size_t t) {
        if (!p || t > tam) {  // nunca devolver nullptr: no CUB isso é o modo "só consulta"
            if (p) CK(cudaFree(p));
            tam = t + t / 4 + 4096;
            CK(cudaMalloc(&p, tam));
        }
        return p;
    }
};
static Temp tmp_cub;

template <class T>
static T le_dev(const T *d) { T h; CK(cudaMemcpy(&h, d, sizeof(T), cudaMemcpyDeviceToHost)); return h; }

// ------------------------------------------------------------------ poda: BFS reversa por grupo

// Grupos do lote [e0, e0 + n): mesmo s e mesmo balde de t0, contíguos no CSR direto.
__global__ void k_marca_grupo(GrafoD g, int64_t e0, int64_t n, int64_t balde, int32_t *flag) {
    int64_t i = (int64_t)blockIdx.x * blockDim.x + threadIdx.x;
    if (i >= n) return;
    int64_t e = e0 + i;
    flag[i] = (i == 0) || g.src[e] != g.src[e - 1] || (int64_t)g.ts[e] / balde != (int64_t)g.ts[e - 1] / balde;
}
// gid vem do scan inclusivo (1, 2, ...): vira 0-based. Para cada grupo: s, menor t0 e maior t0.
__global__ void k_info_grupo(GrafoD g, int64_t e0, int64_t n, int32_t *gid, int32_t *gs, int32_t *glo,
                             int32_t *ghi) {
    int64_t i = (int64_t)blockIdx.x * blockDim.x + threadIdx.x;
    if (i >= n) return;
    int32_t c = gid[i] - 1;
    bool primeiro = (i == 0) || gid[i - 1] != gid[i];
    bool ultimo = (i == n - 1) || gid[i + 1] != gid[i];
    if (primeiro) { gs[c] = g.src[e0 + i]; glo[c] = g.ts[e0 + i]; }
    if (ultimo) ghi[c] = g.ts[e0 + i];
}
__global__ void k_gid_base0(int32_t *gid, int64_t n) {
    int64_t i = (int64_t)blockIdx.x * blockDim.x + threadIdx.x;
    if (i < n) gid[i] -= 1;
}

// Fronteira reversa inicial: (grupo, s) com limite exclusivo R0 = maior t0 + δ + 1 (assim t == t0 + δ entra).
__global__ void k_fronteira_inicial(const int32_t *gs, const int32_t *ghi, int64_t ng, int64_t delta,
                                    uint64_t *fk, int32_t *fR) {
    int64_t c = (int64_t)blockIdx.x * blockDim.x + threadIdx.x;
    if (c >= ng) return;
    fk[c] = ((uint64_t)(uint32_t)c << 32) | (uint32_t)gs[c];
    fR[c] = (int32_t)min((int64_t)ghi[c] + delta + 1, (int64_t)INT32_MAX);
}

// Trecho das arestas x → y com tempo em (lo_grupo, R).
__global__ void k_faixas_rev(GrafoD g, const uint64_t *fk, const int32_t *fR, int64_t nf, const int32_t *glo,
                             int64_t *begin, uint64_t *cnt) {
    int64_t p = (int64_t)blockIdx.x * blockDim.x + threadIdx.x;
    if (p > nf) return;
    if (p == nf) { cnt[p] = 0; return; }
    int32_t grp = (int32_t)(fk[p] >> 32), y = (int32_t)(uint32_t)fk[p];
    int64_t a = upper(g.rts, g.roff[y], g.roff[y + 1], glo[grp]);
    int64_t b = lower(g.rts, a, g.roff[y + 1], fR[p]);
    begin[p] = a;
    cnt[p] = (uint64_t)(b - a);
}

// Candidatos (grupo, x, t) para R_r(x). Inválidos viram chave UINT64_MAX e vão para o fim da ordenação.
__global__ void k_expande_rev(GrafoD g, const uint64_t *fk, const int32_t *fR, int64_t nf, const int64_t *begin,
                              const uint64_t *scan, uint64_t W, const int32_t *gs, uint64_t *ck, int32_t *cv) {
    uint64_t j = (uint64_t)blockIdx.x * blockDim.x + threadIdx.x;
    if (j >= W) return;
    int64_t p = upper(scan, (int64_t)0, nf + 1, j) - 1;
    int64_t e = begin[p] + (int64_t)(j - scan[p]);
    int32_t grp = (int32_t)(fk[p] >> 32);
    int32_t x = g.rsrc[e];
    // só a última paralela x → y antes de R interessa; s nunca é vértice intermediário
    bool ok = g.rnext[e] >= fR[p] && x != gs[grp];
    ck[j] = ok ? (((uint64_t)(uint32_t)grp << 32) | (uint32_t)x) : UINT64_MAX;
    cv[j] = g.rts[e];
}

// Fica com quem melhorou em relação à tabela acumulada (ak, av), ordenada por chave.
__global__ void k_melhorou(const uint64_t *uk, const int32_t *uv, int64_t nu, const uint64_t *ak,
                           const int32_t *av, int64_t na, char *flag) {
    int64_t i = (int64_t)blockIdx.x * blockDim.x + threadIdx.x;
    if (i >= nu) return;
    uint64_t c = uk[i];
    if (c == UINT64_MAX) { flag[i] = 0; return; }
    int64_t a = lower(ak, (int64_t)0, na, c);
    flag[i] = (a == na || ak[a] != c || uv[i] > av[a]);
}

__global__ void k_empacota(const int32_t *R, int64_t n, int r, uint64_t *val) {
    int64_t i = (int64_t)blockIdx.x * blockDim.x + threadIdx.x;
    if (i < n) val[i] = ((uint64_t)r << 32) | (uint32_t)R[i];
}

struct Maximo {
    __device__ __forceinline__ int32_t operator()(const int32_t &a, const int32_t &b) const { return a > b ? a : b; }
};

// As primitivas do CUB aqui recebem num_items em int: confere em vez de truncar.
static int ni(int64_t n) {
    if (n < 0 || n > INT32_MAX) { fprintf(stderr, "CUB: %lld itens não cabem em int\n", (long long)n); exit(1); }
    return (int)n;
}
static void ordena_pares(const uint64_t *ki, uint64_t *ko, const int32_t *vi, int32_t *vo, int64_t n) {
    size_t t = 0;
    CK(cub::DeviceRadixSort::SortPairs(nullptr, t, ki, ko, vi, vo, ni(n)));
    CK(cub::DeviceRadixSort::SortPairs(tmp_cub.pega(t), t, ki, ko, vi, vo, ni(n)));
}
static void ordena_pares64(const uint64_t *ki, uint64_t *ko, const uint64_t *vi, uint64_t *vo, int64_t n) {
    size_t t = 0;
    CK(cub::DeviceRadixSort::SortPairs(nullptr, t, ki, ko, vi, vo, ni(n)));
    CK(cub::DeviceRadixSort::SortPairs(tmp_cub.pega(t), t, ki, ko, vi, vo, ni(n)));
}
static int64_t reduz_max(const uint64_t *ki, uint64_t *ko, const int32_t *vi, int32_t *vo, int64_t n, int *num) {
    size_t t = 0;
    CK(cub::DeviceReduce::ReduceByKey(nullptr, t, ki, ko, vi, vo, num, Maximo(), ni(n)));
    CK(cub::DeviceReduce::ReduceByKey(tmp_cub.pega(t), t, ki, ko, vi, vo, num, Maximo(), ni(n)));
    return le_dev(num);
}
template <class T>
static int64_t seleciona(const T *in, const char *flag, T *out, int64_t n, int *num) {
    size_t t = 0;
    CK(cub::DeviceSelect::Flagged(nullptr, t, in, flag, out, num, ni(n)));
    CK(cub::DeviceSelect::Flagged(tmp_cub.pega(t), t, in, flag, out, num, ni(n)));
    return le_dev(num);
}
static void scan_excl(const uint64_t *in, uint64_t *out, int64_t n) {
    size_t t = 0;
    CK(cub::DeviceScan::ExclusiveSum(nullptr, t, in, out, ni(n)));
    CK(cub::DeviceScan::ExclusiveSum(tmp_cub.pega(t), t, in, out, ni(n)));
}

// goff[c] = primeiro rótulo do grupo c (c = 0..ng)
__global__ void k_goff(const uint64_t *chave, int64_t tam, int64_t ng, int64_t *goff) {
    int64_t c = (int64_t)blockIdx.x * blockDim.x + threadIdx.x;
    if (c <= ng) goff[c] = lower(chave, (int64_t)0, tam, (uint64_t)c << 32);
}

struct Poda {
    int64_t cap = 0, lote = 0;
    uint64_t *fk, *cnt, *scan, *ck, *ck2, *ak, *ak2, *pk, *pk2, *pv, *pv2;
    int32_t *fR, *cv, *cv2, *av, *av2;
    int64_t *begin, *goff;
    char *flag;
    int *num;
    int32_t *gflag, *gid, *gs, *glo, *ghi;

    // por_r: rótulos por número de arestas (modo com k); no modo completo basta a tabela acumulada
    void aloca(int64_t cap_, int64_t lote_, bool por_r) {
        cap = cap_; lote = lote_;
        CK(cudaMalloc(&fk, 8 * cap)); CK(cudaMalloc(&fR, 4 * cap));
        CK(cudaMalloc(&begin, 8 * cap)); CK(cudaMalloc(&cnt, 8 * (cap + 1))); CK(cudaMalloc(&scan, 8 * (cap + 1)));
        CK(cudaMalloc(&ck, 8 * cap)); CK(cudaMalloc(&ck2, 8 * cap));
        CK(cudaMalloc(&cv, 4 * cap)); CK(cudaMalloc(&cv2, 4 * cap));
        CK(cudaMalloc(&flag, cap));
        CK(cudaMalloc(&ak, 8 * cap)); CK(cudaMalloc(&ak2, 8 * cap));
        CK(cudaMalloc(&av, 4 * cap)); CK(cudaMalloc(&av2, 4 * cap));
        if (por_r) {
            CK(cudaMalloc(&pk, 8 * cap)); CK(cudaMalloc(&pk2, 8 * cap));
            CK(cudaMalloc(&pv, 8 * cap)); CK(cudaMalloc(&pv2, 8 * cap));
        }
        CK(cudaMalloc(&num, sizeof(int)));
        CK(cudaMalloc(&gflag, 4 * lote)); CK(cudaMalloc(&gid, 4 * lote));
        CK(cudaMalloc(&gs, 4 * lote)); CK(cudaMalloc(&glo, 4 * lote)); CK(cudaMalloc(&ghi, 4 * lote));
        CK(cudaMalloc(&goff, 8 * (lote + 1)));
    }
};

constexpr int MAX_ITER_REV = 4096;  // modo completo: BFS reversa que não estabiliza até aqui conta como estouro

// Rótulos do lote [e0, e0 + n). Se um nível passar da capacidade: sem `parcial`, devolve false e o chamador
// divide o lote; com `parcial` (lote de uma aresta só):
//  - modo com k: para no nível anterior e devolve em rmax_lote até onde os rótulos estão completos (a poda só
//    é usada até ali, então continua exata);
//  - modo completo (`inf`): devolve rmax_lote = −1 e o lote roda sem poda. Rótulos de uma BFS que não
//    estabilizou são limites inferiores do R∞ e podariam ciclos.
// No modo completo, a BFS roda até nenhum rótulo melhorar, e a tabela acumulada (chave, máximo) é o R∞.
static int max_rodadas_rev = 0;  // estatística: maior número de rodadas da BFS reversa num lote

static bool calcula_rotulos(const GrafoD &g, Poda &Z, int64_t e0, int64_t n, int64_t balde, int64_t delta,
                            int rmax, bool inf, bool parcial, Rotulos &P, int &rmax_lote, uint64_t &trabalho_rev) {
    k_marca_grupo<<<blocos(n), BLOCO>>>(g, e0, n, balde, Z.gflag);
    {
        size_t t = 0;
        CK(cub::DeviceScan::InclusiveSum(nullptr, t, Z.gflag, Z.gid, ni(n)));
        CK(cub::DeviceScan::InclusiveSum(tmp_cub.pega(t), t, Z.gflag, Z.gid, ni(n)));
    }
    int64_t ng = le_dev(Z.gid + n - 1);
    k_info_grupo<<<blocos(n), BLOCO>>>(g, e0, n, Z.gid, Z.gs, Z.glo, Z.ghi);
    k_gid_base0<<<blocos(n), BLOCO>>>(Z.gid, n);
    if (ng > Z.cap) return false;

    k_fronteira_inicial<<<blocos(ng), BLOCO>>>(Z.gs, Z.ghi, ng, delta, Z.fk, Z.fR);
    int64_t nf = ng, na = 0, np = 0;
    uint64_t W_total = 0;
    rmax_lote = inf ? 0 : rmax;
    for (int r = 1; (inf || r <= rmax) && nf > 0; r++) {
        if (inf && r > MAX_ITER_REV) { if (!parcial) return false; rmax_lote = -1; break; }
        max_rodadas_rev = std::max(max_rodadas_rev, r);
        k_faixas_rev<<<blocos(nf + 1), BLOCO>>>(g, Z.fk, Z.fR, nf, Z.glo, Z.begin, Z.cnt);
        scan_excl(Z.cnt, Z.scan, nf + 1);
        uint64_t W = le_dev(Z.scan + nf);
        if ((int64_t)W > Z.cap) { if (!parcial) return false; rmax_lote = inf ? -1 : r - 1; break; }
        W_total += W;
        if (W == 0) break;
        k_expande_rev<<<blocos((int64_t)W), BLOCO>>>(g, Z.fk, Z.fR, nf, Z.begin, Z.scan, W, Z.gs, Z.ck, Z.cv);
        ordena_pares(Z.ck, Z.ck2, Z.cv, Z.cv2, (int64_t)W);
        int64_t nu = reduz_max(Z.ck2, Z.ck, Z.cv2, Z.cv, (int64_t)W, Z.num);
        k_melhorou<<<blocos(nu), BLOCO>>>(Z.ck, Z.cv, nu, Z.ak, Z.av, na, Z.flag);
        nf = seleciona(Z.ck, Z.flag, Z.fk, nu, Z.num);
        if (nf == 0) break;
        if (inf ? na + nf > Z.cap : (np + nf > Z.cap || (r < rmax && na + nf > Z.cap))) {
            if (!parcial) return false;
            rmax_lote = inf ? -1 : r - 1;
            break;
        }
        seleciona(Z.cv, Z.flag, Z.fR, nu, Z.num);
        if (!inf) {
            // rótulos deste nível
            CK(cudaMemcpyAsync(Z.pk + np, Z.fk, 8 * nf, cudaMemcpyDeviceToDevice));
            k_empacota<<<blocos(nf), BLOCO>>>(Z.fR, nf, r, Z.pv + np);
            np += nf;
            if (r == rmax) break;  // a tabela acumulada só serve para o próximo nível
        }
        // tabela acumulada: A ∪ F, com máximo por chave
        CK(cudaMemcpyAsync(Z.ak2, Z.ak, 8 * na, cudaMemcpyDeviceToDevice));
        CK(cudaMemcpyAsync(Z.ak2 + na, Z.fk, 8 * nf, cudaMemcpyDeviceToDevice));
        CK(cudaMemcpyAsync(Z.av2, Z.av, 4 * na, cudaMemcpyDeviceToDevice));
        CK(cudaMemcpyAsync(Z.av2 + na, Z.fR, 4 * nf, cudaMemcpyDeviceToDevice));
        ordena_pares(Z.ak2, Z.ck2, Z.av2, Z.cv2, na + nf);
        na = reduz_max(Z.ck2, Z.ak, Z.cv2, Z.av, na + nf, Z.num);
    }
    trabalho_rev += W_total;
    if (inf) {
        // a tabela acumulada sai do ReduceByKey já ordenada por chave, com o máximo de cada uma: é o R∞
        k_goff<<<blocos(ng + 1), BLOCO>>>(Z.ak, na, ng, Z.goff);
        P.chave = Z.ak;
        P.rinf = Z.av;
        P.goff = Z.goff;
        P.tam = na;
        return true;
    }
    // ordena os rótulos por chave; a ordenação é estável, então r continua crescente dentro de cada chave
    if (np > 0) ordena_pares64(Z.pk, Z.pk2, Z.pv, Z.pv2, np);
    k_goff<<<blocos(ng + 1), BLOCO>>>(Z.pk2, np, ng, Z.goff);
    P.chave = Z.pk2;
    P.val = Z.pv2;
    P.goff = Z.goff;
    P.tam = np;
    return true;
}

// ------------------------------------------------------------------ avanço em profundidade

struct Estado {
    Params P;
    std::vector<Nivel> niv;  // niv[d], d = 1..L
    int L = 0;
    int64_t C = 0;
    bool lb = true;
    bool completo = false;   // -k 0: níveis alocados sob demanda, até DMAX
    bool usa_grp = false;
    uint64_t *cnt_comum = nullptr;
    int prof_max = 0;        // maior nível com caminho vivo
    int niveis = 0;          // níveis alocados
    size_t bytes_niveis = 0, bytes_pico = 0;
    int64_t *dev2 = nullptr;
    int64_t *part = nullptr; // LB: caminho inicial de cada bloco do pedaço (k_particiona)
    uint64_t trabalho = 0;   // arestas examinadas no avanço
    uint64_t pedacos = 0;
};

[[noreturn]] static void inconclusivo(const char *motivo, int d) {
    fprintf(stderr, "INCONCLUSIVO: %s (nível %d). Nenhum total foi impresso.\n", motivo, d);
    exit(2);
}

// Modo completo: teto da capacidade do nível d (C >> r para d ≤ 12, ≤ 24, ≤ 48, ≤ 96 e acima). O pedaço de cada
// nível é a capacidade do seguinte, então capacidade menor só gera mais pedaços (cada um com lançamentos e uma
// sincronização). Medido: com {0,2,4,6,8} os bitcoins faziam 2× mais pedaços que com {1,1,2,4,6}; tetos mais
// altos sem alocação por demanda esgotavam a memória no nível 33. CICLOS_DEGRAUS="a,b,c,d,e" troca (só teste).
static int degraus[5] = {1, 1, 2, 4, 6};
static int64_t cap_nivel(int64_t C, int d) {
    int r = degraus[d <= 12 ? 0 : d <= 24 ? 1 : d <= 48 ? 2 : d <= 96 ? 3 : 4];
    return std::max<int64_t>(C >> r, std::min<int64_t>(C, CAP_MIN));  // nunca acima de C (tamanho do cnt)
}

static size_t bytes_nivel(const Estado &E, int d, int64_t c) {
    return (size_t)c * (4 * (d + 1) + 4 + 4 + (E.usa_grp ? 4 : 0) + 8 + 8) + 8;
}

// Garante que o nível d comporte `quer` caminhos, alocando por demanda: quem chama passa o número de arestas
// que o nível de cima vai examinar (cada aresta gera no máximo um filho), arredondado para potência de 2 e
// limitado pelo teto cap_nivel. O nível só cresce. Trocar o buffer é seguro: entre um pedaço e outro do nível
// de cima, o nível d está vazio. Se a memória não der, reduz pela metade, deixando folga para o CUB e para os
// níveis mais fundos. Devolve false só se nem a capacidade mínima couber.
static bool aloca_nivel(Estado &E, int d, int64_t quer) {
    Nivel &N = E.niv[d];
    const int64_t piso = std::min<int64_t>(E.C, CAP_MIN), teto = cap_nivel(E.C, d);
    int64_t alvo = piso;
    while (alvo < quer && alvo < teto) alvo <<= 1;
    alvo = std::min(alvo, teto);
    if (N.C >= alvo) return true;
    if (N.C) {  // cresce: libera o antigo antes de alocar o novo
        CK(cudaFree(N.v)); CK(cudaFree(N.last_t)); CK(cudaFree(N.tmax));
        if (N.grp) CK(cudaFree(N.grp));
        CK(cudaFree(N.begin)); CK(cudaFree(N.scan));
        E.bytes_niveis -= bytes_nivel(E, d, N.C);
    } else {
        E.niveis++;
    }
    const int64_t antigo = N.C;
    N.C = 0;
    const size_t folga = (size_t)640 << 20;
    for (int64_t c = alvo; c >= std::max(piso, antigo); c >>= 1) {
        size_t b = bytes_nivel(E, d, c), livre, total;
        CK(cudaMemGetInfo(&livre, &total));
        if (b + folga > livre && c > antigo) continue;  // o tamanho antigo sempre cabe (acabou de ser liberado)
        N.d = d; N.C = c;
        CK(cudaMalloc(&N.v, 4 * (int64_t)(d + 1) * c));
        CK(cudaMalloc(&N.last_t, 4 * c)); CK(cudaMalloc(&N.tmax, 4 * c));
        if (E.usa_grp) CK(cudaMalloc(&N.grp, 4 * c)); else N.grp = nullptr;
        CK(cudaMalloc(&N.begin, 8 * c));
        CK(cudaMalloc(&N.scan, 8 * (c + 1)));
        N.cnt = E.cnt_comum;
        E.bytes_niveis += b;
        E.bytes_pico = std::max(E.bytes_pico, E.bytes_niveis);
        return true;
    }
    return false;
}

static void processa(Estado &E, int d, int64_t nd) {
    if (nd == 0 || (!E.completo && d > E.L)) return;
    Nivel &cur = E.niv[d];
    k_faixas<<<blocos(nd + 1), BLOCO>>>(E.P.g, cur, nd);
    scan_excl(cur.cnt, cur.scan, nd + 1);
    uint64_t W = le_dev(cur.scan + nd);
    if (W == 0) return;
    E.trabalho += W;
    if (E.completo) {  // o próximo nível só é alocado quando há aresta para examinar
        E.prof_max = std::max(E.prof_max, d);
        if (d >= DMAX) inconclusivo("caminho vivo com DMAX arestas", d);
        if (!aloca_nivel(E, d + 1, (int64_t)std::min<uint64_t>(W, (uint64_t)E.C)))
            inconclusivo("memória da GPU insuficiente para o próximo nível", d + 1);
    }
    Nivel nxt = (E.completo || d < E.L) ? E.niv[d + 1] : Nivel();
    // o último nível não grava filhos: não precisa caber em C nem sincronizar por pedaço
    const bool ultimo = !E.completo && d == E.L;
    const uint64_t passo = ultimo ? PASSO_ULTIMO : (uint64_t)nxt.C;
    for (uint64_t pos = 0; pos < W;) {
        uint64_t fim = std::min<uint64_t>(W, pos + passo);
        if (!ultimo) CK(cudaMemsetAsync(E.P.cont, 0, sizeof(unsigned long long)));
        if (E.lb) {
            int64_t nb = (int64_t)blocos((int64_t)(fim - pos));
            k_particiona<<<blocos(nb + 1), BLOCO>>>(cur.scan, nd, pos, fim, nb, E.part);
            k_expande_lb<<<(unsigned)nb, BLOCO>>>(E.P, cur, nxt, E.part, pos, fim);
        } else {
            k_caminhos_do_pedaco<<<1, 1>>>(cur.scan, nd, pos, fim, E.dev2);
            int64_t pp[2];
            CK(cudaMemcpy(pp, E.dev2, 16, cudaMemcpyDeviceToHost));
            k_expande_ingenuo<<<blocos(pp[1] - pp[0]), BLOCO>>>(E.P, cur, nxt, pp[0], pp[1], pos, fim);
        }
        CK(cudaGetLastError());
        E.pedacos++;
        pos = fim;
        if (ultimo) continue;
        int64_t nn = (int64_t)le_dev(E.P.cont);
        if (nn > nxt.C) { fprintf(stderr, "estouro de capacidade no nível %d (%lld > %lld)\n", d + 1, (long long)nn, (long long)nxt.C); exit(1); }
        processa(E, d + 1, nn);
    }
}

int main(int argc, char **argv) {
    Opcoes o = le_opcoes(argc, argv);
    if (o.k > DMAX) { fprintf(stderr, "k máximo é %d\n", DMAX); return 1; }
    bool modo_dado = false;
    for (int i = 1; i < argc; i++) modo_dado |= std::string(argv[i]) == "-modo";
    if (o.k == 0 && (!modo_dado || o.modo == "dfs")) return dfs::roda(o);  // modo completo: DFS por warp
    if (o.modo != "lb" && o.modo != "ingenuo") { fprintf(stderr, "-modo tem que ser dfs (só com -k 0), lb ou ingenuo\n"); return 1; }
    const bool completo = (o.k == 0);
    if (getenv("CICLOS_DEGRAUS"))
        sscanf(getenv("CICLOS_DEGRAUS"), "%d,%d,%d,%d,%d", &degraus[0], &degraus[1], &degraus[2], &degraus[3], &degraus[4]);
    const int log2C0 = o.log2C ? o.log2C : (completo ? 22 : 23);

    double t0 = agora();
    Grafo G = le_grafo(o.arquivo);
    double t_leitura = agora() - t0;

    // Com k, a poda só é consultada com resta = k − (d + 1) ≥ 2 materializado (com fusão) ou ≥ 1 (sem).
    const bool usa_poda = o.poda && (completo || (o.fusao ? o.k >= 4 : o.k >= 3));

    // origem de cada aresta do CSR direto (as arestas iniciais são as próprias arestas)
    std::vector<int32_t> src(G.m);
    for (int32_t u = 0; u < G.n; u++)
        for (int64_t e = G.off[u]; e < G.off[u + 1]; e++) src[e] = u;

    double t1 = agora();
    CK(cudaFree(0));
    GrafoD g;
    g.n = G.n; g.m = G.m;
    g.off = sobe(G.off); g.src = sobe(src); g.dst = sobe(G.dst); g.ts = sobe(G.ts);
    // a vista de bundles só serve ao fechamento fundido (modo com k)
    if (!completo) { g.bdst = sobe(G.bdst); g.bts = sobe(G.bts); }
    else { g.bdst = g.bts = nullptr; }
    if (usa_poda) { g.roff = sobe(G.roff); g.rsrc = sobe(G.rsrc); g.rts = sobe(G.rts); g.rnext = sobe(G.rnext); }
    else { g.roff = nullptr; g.rsrc = g.rts = g.rnext = nullptr; }

    Estado E;
    E.lb = (o.modo == "lb");
    E.completo = completo;
    E.usa_grp = usa_poda;
    E.L = completo ? DMAX : (o.fusao ? o.k - 2 : o.k - 1);
    E.P.g = g;
    E.P.k = o.k;
    E.P.fusao = completo ? 0 : o.fusao;
    E.P.poda = usa_poda;
    E.P.rmax = completo ? 0 : o.k - 2;
    CK(cudaMalloc(&E.P.hist, sizeof(unsigned long long) * (DMAX + 1)));
    CK(cudaMemset(E.P.hist, 0, sizeof(unsigned long long) * (DMAX + 1)));
    CK(cudaMalloc(&E.P.cont, sizeof(unsigned long long)));
    CK(cudaMalloc(&E.dev2, 16));
    // pedaço máximo = max(C, PASSO_ULTIMO) itens; alocado antes do cudaMemGetInfo para entrar na conta
    const int64_t max_passo = completo ? ((int64_t)1 << log2C0) : std::max<int64_t>((int64_t)1 << log2C0, (int64_t)PASSO_ULTIMO);
    const int64_t max_blocos = (max_passo + BLOCO - 1) / BLOCO;
    if (o.modo == "lb") CK(cudaMalloc(&E.part, 8 * (max_blocos + 1)));

    // Memória: poda primeiro; depois os níveis.
    Poda Z;
    int64_t C = (int64_t)1 << log2C0;
    int64_t lote_max = usa_poda ? std::min<int64_t>(C, (int64_t)1 << 16) : C;
    // CICLOS_CAP_PODA (só para teste): capacidade menor força a divisão de lotes e a poda parcial
    int64_t cap_poda = getenv("CICLOS_CAP_PODA") ? std::max<int64_t>(1, atoll(getenv("CICLOS_CAP_PODA"))) : (int64_t)1 << 24;
    if (usa_poda) Z.aloca(cap_poda, lote_max, !completo);
    size_t livre, total;
    int log2C = log2C0;
    E.niv.resize(E.L + 2);
    if (completo) {
        // níveis sob demanda (aloca_nivel); agora só o cnt compartilhado e o nível 1
        E.C = C;
        CK(cudaMalloc(&E.cnt_comum, 8 * (C + 1)));
        if (!aloca_nivel(E, 1, lote_max)) { fprintf(stderr, "memória da GPU insuficiente para o nível 1\n"); return 1; }
        lote_max = std::min<int64_t>(lote_max, E.niv[1].C);
        if (!usa_poda) lote_max = E.niv[1].C;
    } else {
        // pilha inteira de k níveis, reduzindo C se não couber
        auto bytes_niveis = [&](int64_t c) {
            size_t b = 8 * (size_t)(c + 1);  // cnt compartilhado
            for (int d = 1; d <= E.L; d++) b += (size_t)c * (4 * (d + 1) + 4 + 4 + (usa_poda ? 4 : 0) + 8) + 8 * (size_t)(c + 1);
            return b;
        };
        CK(cudaMemGetInfo(&livre, &total));
        const size_t folga = (size_t)768 << 20;  // memória temporária do CUB e afins
        while (log2C > 16 && bytes_niveis(C) + folga > livre) { C >>= 1; log2C--; }
        if (bytes_niveis(C) + folga > livre) { fprintf(stderr, "memória da GPU insuficiente para k = %d\n", o.k); return 1; }
        if (log2C != log2C0) fprintf(stderr, "Aviso: C reduzido de 2^%d para 2^%d para caber na memória\n", log2C0, log2C);
        if (!usa_poda) lote_max = C;
        E.C = C;
        CK(cudaMalloc(&E.cnt_comum, 8 * (C + 1)));  // cnt só vive até o scan do próprio nível
        for (int d = 1; d <= E.L; d++) {
            Nivel &N = E.niv[d];
            N.d = d; N.C = C;
            CK(cudaMalloc(&N.v, 4 * (int64_t)(d + 1) * C));
            CK(cudaMalloc(&N.last_t, 4 * C)); CK(cudaMalloc(&N.tmax, 4 * C));
            if (usa_poda) CK(cudaMalloc(&N.grp, 4 * C));
            CK(cudaMalloc(&N.begin, 8 * C));
            N.cnt = E.cnt_comum;
            CK(cudaMalloc(&N.scan, 8 * (C + 1)));
        }
    }
    CK(cudaDeviceSynchronize());
    double t_copia = agora() - t1;

    double t2 = agora();
    uint64_t trabalho_rev = 0, rotulos = 0, lotes = 0, divisoes = 0, parciais = 0, sem_poda = 0;
    int64_t lote = lote_max;
    for (int64_t e0 = 0; e0 < G.m;) {
        int64_t n = std::min<int64_t>(lote, G.m - e0);
        if (usa_poda) {
            int rmax_lote = 0;
            if (!calcula_rotulos(g, Z, e0, n, o.balde, o.delta, o.k - 2, completo, n == 1, E.P.P, rmax_lote,
                                 trabalho_rev)) {
                lote = std::max<int64_t>(1, n / 2);
                divisoes++;
                continue;
            }
            if (completo) {
                E.P.poda = rmax_lote >= 0;  // BFS reversa não estabilizou: este lote roda sem poda (exato)
                if (!E.P.poda) sem_poda++;
            } else {
                E.P.rmax = rmax_lote;
                if (rmax_lote < o.k - 2) parciais++;
            }
            rotulos += E.P.P.tam;
            if (completo && E.P.poda && E.P.P.tam == 0) {  // ninguém volta a s: nenhuma semente sobrevive
                lotes++;
                e0 += n;
                if (lote < lote_max) lote = std::min(lote_max, lote * 2);
                continue;
            }
        }
        CK(cudaMemsetAsync(E.P.cont, 0, sizeof(unsigned long long)));
        Nivel n1 = E.L >= 1 ? E.niv[1] : Nivel();
        k_sementes<<<blocos(n), BLOCO>>>(E.P, n1, e0, n, o.delta, usa_poda ? Z.gid : nullptr);
        CK(cudaGetLastError());
        processa(E, 1, (int64_t)le_dev(E.P.cont));
        lotes++;
        e0 += n;
        if (lote < lote_max) lote = std::min(lote_max, lote * 2);
    }
    CK(cudaDeviceSynchronize());
    double t_conta = agora() - t2;

    std::vector<unsigned long long> h(DMAX + 1);
    CK(cudaMemcpy(h.data(), E.P.hist, sizeof(unsigned long long) * (DMAX + 1), cudaMemcpyDeviceToHost));
    std::vector<uint64_t> hist(h.begin(), h.end());
    imprime_histograma(hist);

    CK(cudaMemGetInfo(&livre, &total));
    fprintf(stderr, "Grafo: n = %d, m = %lld | k = %d%s, delta = %lld s | modo %s, poda %d, fusao %d, C = 2^%d\n",
            G.n, (long long)G.m, o.k, completo ? " (todos os ciclos)" : "", (long long)o.delta, o.modo.c_str(),
            (int)usa_poda, E.P.fusao, log2C);
    fprintf(stderr, "Tempo leitura: %.3f s | copia para a GPU: %.3f s | contagem: %.3f s\n", t_leitura, t_copia,
            t_conta);
    fprintf(stderr, "Arestas examinadas no avanço: %llu (%.1f M/s) | pedaços: %llu | lotes: %llu\n",
            (unsigned long long)E.trabalho, E.trabalho / t_conta / 1e6, (unsigned long long)E.pedacos,
            (unsigned long long)lotes);
    if (usa_poda)
        fprintf(stderr, "Poda: arestas no reverso %llu | rótulos %llu | lotes divididos %llu | lotes com poda parcial %llu"
                        " | lotes sem poda %llu | maior nº de rodadas da BFS reversa %d\n",
                (unsigned long long)trabalho_rev, (unsigned long long)rotulos, (unsigned long long)divisoes,
                (unsigned long long)parciais, (unsigned long long)sem_poda, max_rodadas_rev);
    if (completo)
        fprintf(stderr, "Modo completo: maior profundidade com caminho vivo %d | níveis alocados %d (pico %.2f GB)\n",
                E.prof_max, E.niveis, E.bytes_pico / 1e9);
    fprintf(stderr, "Memória da GPU em uso: %.2f GB de %.2f GB\n", (total - livre) / 1e9, total / 1e9);
    return 0;
}
