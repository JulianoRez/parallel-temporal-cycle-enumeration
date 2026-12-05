// A IBM na GPU: porte fiel do Johnson temporal de granularidade grossa da IBM (-algo 4, o mesmo
// cycles2scentBundled do 2SCENT -algo 9), sem trocar o algoritmo. Serve para mostrar por que a nossa GPU
// usa outro algoritmo (DFS com poda R∞ estática por grupo, dfs.cuh).
//
//   ibm_gpu -f grafo.txt -tw 72 [-tws S] [-limite 3600] [-H 1024] [-P 2048] [-vagas N] [-fatia 200]
//
// Uma thread = uma vaga = uma busca a partir de uma aresta inicial (s → w, t0), como uma tarefa do
// runCoarseGrained da IBM. As arestas iniciais saem de um contador atômico na ordem da IBM (vértice, vizinho,
// tempo). Todo o estado da busca, que na IBM é privado de cada tarefa, fica em memória global por vaga:
//   - tabela de vértices (endereçamento aberto, capacidade H): ctime (ClosingTimes) e cabeça da lista U;
//   - tabela de pares (dono, item) com capacidade P: as entradas de Ulists[dono] (UnblockList), em lista ligada;
//   - pilha da DFS (quadros da recursão de cycles2scentBundled) e pilha do unblock2scent;
//   - histograma local, somado ao global só quando a busca termina.
// Nada é zerado entre buscas: as tabelas têm marca de época. Se uma busca estoura H, P ou a pilha do unblock, ela é
// abandonada e refeita na passada seguinte com H e P 8× maiores e menos vagas (o que couber na VRAM). O kernel
// roda em fatias (%globaltimer) e cada vaga retoma a busca no lançamento seguinte.
//
// Diferenças de implementação que não mudam o resultado: o unblock acha as arestas de w para node por busca
// binária (a IBM varre os vizinhos de w); o "erase + reinsere tmpArray" vira atualização no lugar (a lista de node
// não muda durante o próprio laço, porque a recursão só desce com tempos estritamente menores); a contagem do bundle
// (recordBundledCycle) é a mesma DP, feita por varredura mesclada dos grupos com memória O(L).
//
// Saída no formato da IBM. Códigos: 0 ok, 2 INCONCLUSIVO (caminho com 256 arestas), 3 limite de tempo,
// 4 transbordou 2^64, 5 memória insuficiente para alguma busca.
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>
#include <algorithm>

#include "../grafo.hpp"

#define CK(x)                                                                                   \
    do {                                                                                        \
        cudaError_t e_ = (x);                                                                   \
        if (e_ != cudaSuccess) {                                                                \
            fprintf(stderr, "CUDA %s:%d: %s\n", __FILE__, __LINE__, cudaGetErrorString(e_));   \
            exit(1);                                                                            \
        }                                                                                       \
    } while (0)

namespace ibm {

constexpr int DMAXI = 256;  // maior ciclo (arestas), como a nossa DFS
constexpr int BLOCO = 128;
constexpr int32_t TMAX = INT32_MAX;

struct GrafoD {
    int32_t n;
    int64_t m;
    const int32_t *poff;   // n + 1: pares (vizinhos distintos) de cada vértice
    const int32_t *pw;     // destino de cada par
    const int32_t *pbeg;   // P + 1: faixa de tempos do par em bts
    const int32_t *bts;    // tempos, ordenados dentro do par (vista de bundles)
    const uint8_t *temin;  // vértice tem aresta de entrada
};

struct EntV {  // tabela de vértices
    uint32_t ep;
    int32_t v, ct, uh;
};
struct EntP {  // tabela de pares = entradas das UnblockLists
    uint32_t ep;
    int32_t dono, item, ts, nx, vivo;
};
struct Quadro {  // um nível da recursão de cycles2scentBundled
    int32_t v, k, kend, fts, rb, re, lastp, saindo;
    unsigned long long S;  // DP do bundle
    int32_t cur, pad;
};
struct QuadroU {  // um nível da recursão de unblock2scent
    int32_t node, lastts, prev, cur;
};
struct Cab {  // cabeçalho da vaga
    int32_t ativo, e0, s, tend, prof, ubtop, nv, np, maxlen, falhou, ubmax;
    uint32_t ep;
    unsigned long long t_ini, vis, pas;  // início da busca; visitas a vértices (vertexVisits da IBM); passos
};

struct Vagas {
    int K, H, P;
    size_t bytes;  // por vaga
    char *base;
    __host__ __device__ size_t off_v() const { return 0; }
    __host__ __device__ size_t off_p() const { return off_v() + sizeof(EntV) * (size_t)H; }
    __host__ __device__ size_t off_q() const { return off_p() + sizeof(EntP) * (size_t)P; }
    __host__ __device__ size_t off_u() const { return off_q() + sizeof(Quadro) * DMAXI; }
    __host__ __device__ size_t off_h() const { return off_u() + sizeof(QuadroU) * (size_t)H; }
    __host__ __device__ size_t off_c() const { return off_h() + sizeof(unsigned long long) * (DMAXI + 1); }
    __host__ __device__ size_t total() const { return (off_c() + sizeof(Cab) + 127) / 128 * 128; }
};

struct Glob {
    unsigned long long *hist;  // DMAXI + 1
    unsigned long long *cont;  // [0] próxima aresta, [1] vagas ativas, [2] passos, [3] buscas feitas,
                               // [4] refeitas, [5] inconclusivo, [6] transbordou, [7] visitas (vertexVisits),
                               // [8] maior nº de vértices numa busca, [9] maior nº de pares, [10] maior pilha do
                               // unblock, [11] busca mais longa (ns), [12..43] buscas por log2 do nº de vértices,
                               // [44] passos das buscas que terminaram (sem o trabalho das refeitas)
    int lanes;                 // 1: uma vaga por thread; 32: uma vaga por warp (só a lane 0 trabalha)
    int32_t *lista;            // arestas iniciais desta passada (nullptr = todas, 0..m−1)
    int64_t nlista;
    int32_t *falhas;           // arestas que estouraram nesta passada
    unsigned long long *nfalhas;
};

__device__ __forceinline__ unsigned long long relogio() {
    unsigned long long t;
    asm volatile("mov.u64 %0, %%globaltimer;" : "=l"(t));
    return t;
}

__device__ __forceinline__ uint32_t hv(int32_t v) { return (uint32_t)v * 2654435761u; }
__device__ __forceinline__ uint32_t hp(int32_t a, int32_t b) { return (uint32_t)a * 2654435761u ^ ((uint32_t)b * 2246822519u + 0x9e3779b9u); }

// primeiro índice em [b, e) com bts > x
__device__ __forceinline__ int32_t sup(const int32_t *t, int32_t b, int32_t e, int32_t x) {
    while (b < e) { int32_t mid = (b + e) >> 1; if (t[mid] <= x) b = mid + 1; else e = mid; }
    return b;
}
// primeiro índice em [b, e) com bts >= x
__device__ __forceinline__ int32_t inf(const int32_t *t, int32_t b, int32_t e, int32_t x) {
    while (b < e) { int32_t mid = (b + e) >> 1; if (t[mid] < x) b = mid + 1; else e = mid; }
    return b;
}

struct Vaga {
    EntV *tv; EntP *tp; Quadro *q; QuadroU *u; unsigned long long *h; Cab *c;
    int H, P;

    // posição do vértice na tabela (−1 se ausente)
    __device__ int acha_v(int32_t v) const {
        uint32_t i = hv(v) & (H - 1);
        for (;;) {
            const EntV &e = tv[i];
            if (e.ep != c->ep) return -1;
            if (e.v == v) return (int)i;
            i = (i + 1) & (H - 1);
        }
    }
    __device__ int cria_v(int32_t v) {
        uint32_t i = hv(v) & (H - 1);
        for (;;) {
            EntV &e = tv[i];
            if (e.ep != c->ep) {
                if (++c->nv * 4 > H * 3) { c->falhou = 1; return -1; }
                e.ep = c->ep; e.v = v; e.ct = TMAX; e.uh = -1;
                return (int)i;
            }
            if (e.v == v) return (int)i;
            i = (i + 1) & (H - 1);
        }
    }
    __device__ int32_t ctime(int32_t v) const { int i = acha_v(v); return i < 0 ? TMAX : tv[i].ct; }
    __device__ void poe_ctime(int32_t v, int32_t t) { int i = cria_v(v); if (i >= 0) tv[i].ct = t; }

    // extend2scent(g, item, ts, Ulists[dono])
    __device__ void extend(int32_t dono, int32_t item, int32_t ts) {
        uint32_t i = hp(dono, item) & (P - 1);
        for (;;) {
            EntP &e = tp[i];
            if (e.ep != c->ep) {
                if (++c->np * 4 > P * 3) { c->falhou = 1; return; }
                int iv = cria_v(dono);
                if (iv < 0) return;
                e.ep = c->ep; e.dono = dono; e.item = item; e.ts = ts; e.vivo = 1;
                e.nx = tv[iv].uh; tv[iv].uh = (int32_t)i;
                return;
            }
            if (e.dono == dono && e.item == item) {
                if (!e.vivo) {
                    int iv = cria_v(dono);
                    if (iv < 0) return;
                    e.vivo = 1; e.ts = ts; e.nx = tv[iv].uh; tv[iv].uh = (int32_t)i;
                } else if (e.ts > ts) {
                    e.ts = ts;
                }
                return;
            }
            i = (i + 1) & (P - 1);
        }
    }

    // início de unblock2scent(node, lastts): só desce se lastts > ctime(node)
    __device__ void desbloqueia(int32_t node, int32_t lastts) {
        int iv = acha_v(node);
        int32_t ct = iv < 0 ? TMAX : tv[iv].ct;
        if (!(lastts > ct)) return;
        // ct < TMAX: o vértice existe na tabela
        tv[iv].ct = lastts;
        if (c->ubtop >= H) { c->falhou = 1; return; }
        QuadroU &f = u[c->ubtop++];
        if (c->ubtop > c->ubmax) c->ubmax = c->ubtop;
        f.node = node; f.lastts = lastts; f.prev = -1; f.cur = tv[iv].uh;
    }
};

__device__ __forceinline__ Vaga vaga(const Vagas &V, int id) {
    char *b = V.base + V.total() * (size_t)id;
    Vaga x;
    x.tv = (EntV *)(b + V.off_v()); x.tp = (EntP *)(b + V.off_p()); x.q = (Quadro *)(b + V.off_q());
    x.u = (QuadroU *)(b + V.off_u()); x.h = (unsigned long long *)(b + V.off_h()); x.c = (Cab *)(b + V.off_c());
    x.H = V.H; x.P = V.P;
    return x;
}

// recordBundledCycle: quantas sequências estritamente crescentes, uma por grupo (quadros 0..L−2 e o fechamento)
__device__ unsigned long long conta_bundle(const GrafoD &g, Quadro *q, int prof, int32_t cb, int32_t ce, bool &transb) {
    bool um = (ce - cb == 1);
    for (int j = 0; j < prof && um; j++) um = (q[j].re - q[j].rb == 1);
    if (um) return 1;
    const int L = prof + 1;
    for (int j = 0; j < prof; j++) { q[j].S = 0; q[j].cur = q[j].rb; }
    unsigned long long SL = 0;
    int32_t curL = cb;
    for (;;) {
        int best = -1;
        int32_t bt = TMAX;
        for (int j = 0; j < prof; j++)
            if (q[j].cur < q[j].re) { int32_t t = g.bts[q[j].cur]; if (t <= bt) { bt = t; best = j; } }
        if (curL < ce) { int32_t t = g.bts[curL]; if (t <= bt) { bt = t; best = L - 1; } }
        if (best < 0) break;
        if (best == L - 1) {
            unsigned long long add = q[L - 2].S;
            if (SL + add < SL) transb = true;
            SL += add;
            curL++;
        } else {
            unsigned long long add = best == 0 ? 1ull : q[best - 1].S;
            if (q[best].S + add < q[best].S) transb = true;
            q[best].S += add;
            q[best].cur++;
        }
    }
    return SL;
}

constexpr int NCONT = 45;

__global__ void __launch_bounds__(BLOCO) k_ibm(GrafoD g, Vagas V, Glob G, int64_t ntot, int32_t delta,
                                               unsigned long long prazo) {
    const int tid = blockIdx.x * BLOCO + threadIdx.x;
    if (tid % G.lanes) return;
    const int id = tid / G.lanes;
    if (id >= V.K) return;
    Vaga x = vaga(V, id);
    Cab &c = *x.c;
    unsigned long long passos = 0;
    bool transb = false;
    for (int it = 0;; it++) {
        if ((it & 63) == 0 && relogio() > prazo) break;
        if (!c.ativo) {  // pega a próxima aresta inicial
            unsigned long long i = atomicAdd(&G.cont[0], 1ull);
            if ((int64_t)i >= ntot) break;
            int32_t e0 = G.lista ? G.lista[i] : (int32_t)i;
            // par e vértice da aresta inicial
            int32_t lo = 0, hi = g.poff[g.n];  // pares
            while (lo < hi) { int32_t mid = (lo + hi + 1) >> 1; if (g.pbeg[mid] <= e0) lo = mid; else hi = mid - 1; }
            const int32_t k0 = lo;
            int32_t a = 0, b = g.n;
            while (a < b) { int32_t mid = (a + b + 1) >> 1; if (g.poff[mid] <= k0) a = mid; else b = mid - 1; }
            const int32_t s = a, w = g.pw[k0], t0 = g.bts[e0];
            if (!g.temin[s]) continue;  // a IBM pula vértices sem aresta de entrada
            atomicAdd(&G.cont[1], 1ull);
            c.ativo = 1; c.e0 = e0; c.s = s;
            c.tend = (int32_t)min((int64_t)t0 + delta, (int64_t)TMAX);
            c.ep++; c.nv = 0; c.np = 0; c.ubtop = 0; c.maxlen = 0; c.falhou = 0; c.ubmax = 0;
            c.t_ini = relogio();
            c.vis = 1;
            c.pas = 0;
            // primeira chamada: cycles2scentBundled(w, ts = t0), grupo {t0}; ctime(w) = t0 na entrada
            c.prof = 1;
            Quadro &f = x.q[0];
            f.v = w; f.k = g.poff[w]; f.kend = g.poff[w + 1]; f.fts = t0; f.rb = e0; f.re = e0 + 1; f.lastp = -1;
            f.saindo = 0;
            x.poe_ctime(w, t0);
        }
        passos++;
        c.pas++;
        bool fim = false;
        if (c.falhou) {
            fim = true;
        } else if (c.ubtop > 0) {  // um passo do unblock2scent
            QuadroU &f = x.u[c.ubtop - 1];
            if (f.cur < 0) {
                c.ubtop--;
            } else {
                EntP &e = x.tp[f.cur];
                const int32_t nx = e.nx;
                if (e.ts < f.lastts) {
                    const int32_t w = e.item, node = f.node, lt = f.lastts;
                    // arestas w → node: o maior tempo < lastts e o menor >= lastts
                    int32_t lo = g.poff[w], hi = g.poff[w + 1];
                    while (lo < hi) { int32_t mid = (lo + hi) >> 1; if (g.pw[mid] < node) lo = mid + 1; else hi = mid; }
                    int32_t ts_max = -1, novo = -1;
                    if (lo < g.poff[w + 1] && g.pw[lo] == node) {
                        const int32_t b = g.pbeg[lo], e2 = g.pbeg[lo + 1];
                        const int32_t i = inf(g.bts, b, e2, lt);
                        if (i > b) ts_max = g.bts[i - 1];
                        if (i < e2) novo = g.bts[i];
                    }
                    if (novo != -1) {  // reinsere com o novo tempo (atualização no lugar)
                        e.ts = novo;
                        f.prev = f.cur;
                    } else {  // erase
                        e.vivo = 0;
                        if (f.prev < 0) x.tv[x.acha_v(node)].uh = nx; else x.tp[f.prev].nx = nx;
                    }
                    f.cur = nx;
                    x.desbloqueia(w, ts_max);  // recursão: empilha se ts_max > ctime(w)
                } else {
                    f.prev = f.cur;
                    f.cur = nx;
                }
            }
        } else if (c.prof == 0) {
            fim = true;
        } else {
            Quadro &F = x.q[c.prof - 1];
            if (F.saindo) {  // volta da recursão: pós-processamento no pai
                const int32_t lastx = F.lastp;
                c.prof--;
                if (c.prof > 0) {
                    Quadro &Pai = x.q[c.prof - 1];
                    const int32_t k = Pai.k, w = g.pw[k], b = g.pbeg[k], e = g.pbeg[k + 1];
                    const int32_t i0 = sup(g.bts, b, e, Pai.fts), i1 = sup(g.bts, i0, e, c.tend);
                    const int32_t il = inf(g.bts, i0, i1, lastx);
                    if (il != i0) Pai.lastp = max(Pai.lastp, g.bts[il - 1]);
                    if (il != i1) x.extend(w, Pai.v, g.bts[il]);
                    Pai.k++;
                }
            } else if (F.k == F.kend) {  // fim do laço de vizinhos
                F.saindo = 1;
                if (F.lastp >= 0) x.desbloqueia(F.v, F.lastp);
            } else {
                const int32_t k = F.k, w = g.pw[k], b = g.pbeg[k], e = g.pbeg[k + 1];
                const int32_t i0 = sup(g.bts, b, e, F.fts);
                if (i0 == e || g.bts[i0] > c.tend) {
                    F.k++;
                } else if (w == c.s) {  // fecha o ciclo
                    const int32_t i1 = sup(g.bts, i0, e, c.tend);
                    const unsigned long long n = conta_bundle(g, x.q, c.prof, i0, i1, transb);
                    const int len = c.prof + 1;
                    if (len > c.maxlen) {
                        for (int L = c.maxlen + 1; L <= len; L++) x.h[L] = 0;
                        c.maxlen = len;
                    }
                    if (x.h[len] + n < x.h[len]) transb = true;
                    x.h[len] += n;
                    F.lastp = max(F.lastp, g.bts[i1 - 1]);
                    F.k++;
                } else {
                    const int32_t ts = g.bts[i0], ct = x.ctime(w);
                    if (ts < ct) {
                        c.vis++;
                        if (c.prof >= DMAXI - 1) {  // o próximo ciclo teria mais de 256 arestas
                            atomicExch((unsigned long long *)&G.cont[5], 1ull);
                            fim = true;
                            c.falhou = 2;
                        } else {
                            // [it_start, it_ctime) limitado a end_tstamp, como no -algo 5 da IBM: a contagem
                            // não muda (o fechamento é <= end_tstamp) e a DP não varre tempos fora da janela
                            const int32_t ic = inf(g.bts, i0, sup(g.bts, i0, e, c.tend), ct);
                            x.poe_ctime(w, ts);  // ctime.insert(w, tmin) na entrada
                            Quadro &N = x.q[c.prof++];
                            N.v = w; N.k = g.poff[w]; N.kend = g.poff[w + 1]; N.fts = ts; N.rb = i0; N.re = ic;
                            N.lastp = -1; N.saindo = 0;
                        }
                    } else {
                        x.extend(w, F.v, ts);
                        F.k++;
                    }
                }
            }
        }
        if (fim) {
            atomicMax(&G.cont[8], (unsigned long long)c.nv);
            atomicMax(&G.cont[9], (unsigned long long)c.np);
            atomicMax(&G.cont[10], (unsigned long long)c.ubmax);
            if (!c.falhou) {
                atomicMax(&G.cont[11], relogio() - c.t_ini);
                atomicAdd(&G.cont[12 + (c.nv ? 32 - __clz(c.nv) : 0)], 1ull);
                for (int L = 2; L <= c.maxlen; L++)
                    if (x.h[L]) {
                        unsigned long long old = atomicAdd(&G.hist[L], x.h[L]);
                        if (old + x.h[L] < old) transb = true;
                    }
                atomicAdd(&G.cont[3], 1ull);
                atomicAdd(&G.cont[7], c.vis);
                atomicAdd(&G.cont[44], c.pas);
            } else if (c.falhou == 1) {
                unsigned long long j = atomicAdd(G.nfalhas, 1ull);
                G.falhas[j] = c.e0;
                atomicAdd(&G.cont[4], 1ull);
            }
            c.ativo = 0;
            atomicAdd(&G.cont[1], (unsigned long long)-1ll);
        }
    }
    if (transb) atomicExch((unsigned long long *)&G.cont[6], 1ull);
    atomicAdd(&G.cont[2], passos);
}

__global__ void k_relogio(unsigned long long *p) { *p = relogio(); }

__global__ void k_zera_cab(Vagas V) {
    const int id = blockIdx.x * blockDim.x + threadIdx.x;
    if (id >= V.K) return;
    Vaga x = vaga(V, id);
    memset(x.c, 0, sizeof(Cab));
    x.c->ep = 0;
    // época 0 nunca é usada por uma busca (a primeira faz ep++ → 1); zera as marcas das tabelas
    for (int i = 0; i < V.H; i++) x.tv[i].ep = 0;
    for (int i = 0; i < V.P; i++) x.tp[i].ep = 0;
}

template <class T>
T *sobe(const std::vector<T> &v) {
    T *d;
    CK(cudaMalloc(&d, sizeof(T) * std::max<size_t>(1, v.size())));
    if (!v.empty()) CK(cudaMemcpy(d, v.data(), sizeof(T) * v.size(), cudaMemcpyHostToDevice));
    return d;
}

int roda(int argc, char **argv) {
    double limite = 3600, fatia_ms = 200;
    int H = 1024, P = 2048, vagas_max = 0, lanes = 1;
    std::vector<char *> resto = {argv[0]};  // opções comuns (-f, -tw, -tws) vão para o le_opcoes
    for (int i = 1; i < argc; i++) {
        std::string a = argv[i];
        const bool nosso = a == "-limite" || a == "-H" || a == "-P" || a == "-vagas" || a == "-fatia" || a == "-lanes";
        if (!nosso) { resto.push_back(argv[i]); continue; }
        if (i + 1 >= argc) { fprintf(stderr, "falta valor para %s\n", a.c_str()); return 1; }
        const char *v = argv[++i];
        if (a == "-limite") limite = atof(v);
        else if (a == "-H") H = atoi(v);
        else if (a == "-P") P = atoi(v);
        else if (a == "-vagas") vagas_max = atoi(v);
        else if (a == "-fatia") fatia_ms = atof(v);
        else lanes = atoi(v);
    }
    Opcoes o = le_opcoes((int)resto.size(), resto.data());
    if (!o.arquivo) {
        fprintf(stderr, "uso: ibm_gpu -f grafo.txt -tw H [-limite s] [-H 1024] [-P 2048] [-vagas N] [-lanes 1|32]\n");
        return 1;
    }
    if ((H & (H - 1)) || (P & (P - 1))) { fprintf(stderr, "-H e -P têm que ser potências de 2\n"); return 1; }
    if (lanes != 1 && lanes != 32) { fprintf(stderr, "-lanes tem que ser 1 (vaga por thread) ou 32 (vaga por warp)\n"); return 1; }

    double t0 = agora();
    Grafo G = le_grafo(o.arquivo);
    double t_leitura = agora() - t0;
    if (G.m >= INT32_MAX - 1) { fprintf(stderr, "o porte usa índices de aresta de 32 bits\n"); return 1; }

    // pares (vizinhos distintos) na vista de bundles: o edgeArray da IBM
    std::vector<int32_t> poff(G.n + 1), pw, pbeg;
    std::vector<uint8_t> temin(G.n, 0);
    for (int32_t v : G.dst) temin[v] = 1;
    pw.reserve(G.m / 2); pbeg.reserve(G.m / 2);
    for (int32_t u = 0; u < G.n; u++) {
        poff[u] = (int32_t)pw.size();
        for (int64_t e = G.off[u]; e < G.off[u + 1]; e++)
            if (e == G.off[u] || G.bdst[e] != G.bdst[e - 1]) { pw.push_back(G.bdst[e]); pbeg.push_back((int32_t)e); }
    }
    poff[G.n] = (int32_t)pw.size();
    pbeg.push_back((int32_t)G.m);

    double t1 = agora();
    CK(cudaFree(0));
    GrafoD g;
    g.n = G.n; g.m = G.m;
    g.poff = sobe(poff); g.pw = sobe(pw); g.pbeg = sobe(pbeg); g.bts = sobe(G.bts); g.temin = sobe(temin);
    Glob Gl;
    Gl.lanes = lanes;
    CK(cudaMalloc(&Gl.hist, sizeof(unsigned long long) * (DMAXI + 1)));
    CK(cudaMemset(Gl.hist, 0, sizeof(unsigned long long) * (DMAXI + 1)));
    CK(cudaMalloc(&Gl.cont, sizeof(unsigned long long) * NCONT));
    CK(cudaMalloc(&Gl.nfalhas, sizeof(unsigned long long)));
    CK(cudaMalloc(&Gl.falhas, sizeof(int32_t) * std::max<int64_t>(1, G.m)));
    int32_t *lista_d;
    CK(cudaMalloc(&lista_d, sizeof(int32_t) * std::max<int64_t>(1, G.m)));
    unsigned long long *d_relogio;
    CK(cudaMalloc(&d_relogio, 8));
    CK(cudaDeviceSynchronize());
    double t_copia = agora() - t1;

    cudaDeviceProp prop;
    CK(cudaGetDeviceProperties(&prop, 0));
    int blocos_sm = 0;
    CK(cudaOccupancyMaxActiveBlocksPerMultiprocessor(&blocos_sm, k_ibm, BLOCO, 0));
    const int residentes = blocos_sm * prop.multiProcessorCount * BLOCO / lanes;  // vagas residentes

    fprintf(stderr, "Grafo: n = %d, m = %lld, pares = %zu, delta = %lld s | vagas residentes %d (%s)\n", G.n,
            (long long)G.m, pw.size(), (long long)o.delta, residentes, lanes == 1 ? "uma por thread" : "uma por warp");

    double t2 = agora();
    int64_t ntot = G.m;
    bool usa_lista = false;
    int passada = 0, codigo = 0;
    unsigned long long passos_tot = 0, feitas_tot = 0, refeitas_tot = 0, visitas_tot = 0, uteis_tot = 0;
    unsigned long long max_nv = 0, max_np = 0, max_ub = 0, max_ns = 0, hnv[32] = {0};
    double t_abaixo50 = 0, t_abaixo10 = 0;  // tempo com menos de 50% / 10% das vagas ocupadas
    for (;;) {
        passada++;
        Vagas V;
        V.H = H; V.P = P; V.base = nullptr; V.K = 1;
        V.bytes = V.total();
        size_t livre, total;
        CK(cudaMemGetInfo(&livre, &total));
        const size_t folga = (size_t)512 << 20;
        size_t cabe = livre > folga ? (livre - folga) / V.bytes : 0;
        int K = (int)std::min<size_t>(cabe, (size_t)residentes);
        if (vagas_max > 0) K = std::min(K, vagas_max);
        if (K < 1) {
            fprintf(stderr, "MEMÓRIA INSUFICIENTE: %lld buscas não cabem nem com uma vaga de %.1f MB (H = %d, P = %d)\n",
                    (long long)ntot, V.bytes / 1e6, H, P);
            codigo = 5;
            break;
        }
        V.K = K;
        CK(cudaMalloc(&V.base, V.bytes * (size_t)K));
        k_zera_cab<<<(K + 255) / 256, 256>>>(V);
        CK(cudaGetLastError());
        CK(cudaMemset(Gl.cont, 0, sizeof(unsigned long long) * NCONT));
        CK(cudaMemset(Gl.nfalhas, 0, sizeof(unsigned long long)));
        Gl.lista = usa_lista ? lista_d : nullptr;
        Gl.nlista = ntot;
        fprintf(stderr, "Passada %d: %lld arestas iniciais | %d vagas de %.3f MB (H = %d, P = %d) = %.2f GB\n", passada,
                (long long)ntot, K, V.bytes / 1e6, H, P, V.bytes * (double)K / 1e9);
        double tp = agora();
        int lancamentos = 0;
        unsigned long long cont[NCONT];
        const int threads = K * lanes;
        for (;;) {
            // prazo da fatia no relógio da GPU (%globaltimer)
            unsigned long long agora_gpu;
            k_relogio<<<1, 1>>>(d_relogio);
            CK(cudaMemcpy(&agora_gpu, d_relogio, 8, cudaMemcpyDeviceToHost));
            const double tl = agora();
            k_ibm<<<(threads + BLOCO - 1) / BLOCO, BLOCO>>>(g, V, Gl, ntot, (int32_t)o.delta,
                                                            agora_gpu + (unsigned long long)(fatia_ms * 1e6));
            CK(cudaGetLastError());
            CK(cudaMemcpy(cont, Gl.cont, sizeof(cont), cudaMemcpyDeviceToHost));
            lancamentos++;
            const double dl = agora() - tl;
            const bool distribuiu = (int64_t)cont[0] >= ntot;
            if (distribuiu && cont[1] * 2 < (unsigned long long)K) t_abaixo50 += dl;
            if (distribuiu && cont[1] * 10 < (unsigned long long)K) {
                t_abaixo10 += dl;
            }
            if (cont[5]) { codigo = 2; break; }
            if (distribuiu && cont[1] == 0) break;
            if (agora() - t2 > limite) { codigo = 3; break; }
        }
        double dur = agora() - tp;
        passos_tot += cont[2]; feitas_tot += cont[3]; refeitas_tot += cont[4]; visitas_tot += cont[7];
        uteis_tot += cont[44];
        max_nv = std::max(max_nv, cont[8]); max_np = std::max(max_np, cont[9]); max_ub = std::max(max_ub, cont[10]);
        max_ns = std::max(max_ns, cont[11]);
        for (int b = 0; b < 32; b++) hnv[b] += cont[12 + b];
        unsigned long long nf = 0;
        CK(cudaMemcpy(&nf, Gl.nfalhas, 8, cudaMemcpyDeviceToHost));
        fprintf(stderr, "  %.3f s, %d lançamentos | buscas terminadas %llu, estouradas %llu | visitas %llu | "
                        "passos %llu | ativas no fim: %llu\n",
                dur, lancamentos, cont[3], nf, cont[7], cont[2], cont[1]);
        if (cont[6]) { codigo = 4; }
        CK(cudaFree(V.base));
        if (codigo) break;
        if (nf == 0) break;
        // refaz as estouradas com tabelas 8× maiores
        CK(cudaMemcpy(lista_d, Gl.falhas, sizeof(int32_t) * nf, cudaMemcpyDeviceToDevice));
        ntot = (int64_t)nf;
        usa_lista = true;
        H *= 8; P *= 8;
    }
    CK(cudaDeviceSynchronize());
    double t_conta = agora() - t2;

    fprintf(stderr, "Tempo leitura: %.3f s | copia para a GPU: %.3f s | contagem: %.3f s\n", t_leitura, t_copia, t_conta);
    fprintf(stderr, "IBM na GPU: passadas %d | buscas %llu | refeitas %llu | Vertex visits: %llu | passos %llu "
                    "(úteis %llu)\n", passada, feitas_tot, refeitas_tot, visitas_tot, passos_tot, uteis_tot);
    fprintf(stderr, "Estado por busca: até %llu vértices, %llu pares, pilha do unblock %llu | busca mais longa %.3f s\n",
            max_nv, max_np, max_ub, max_ns / 1e9);
    fprintf(stderr, "Ocupação: %.3f s com menos de 50%% das vagas ocupadas, %.3f s com menos de 10%%\n", t_abaixo50,
            t_abaixo10);
    fprintf(stderr, "Buscas por nº de vértices no estado (até 2^b):");
    for (int b = 0; b < 32; b++)
        if (hnv[b]) fprintf(stderr, " %d:%llu", b, hnv[b]);
    fprintf(stderr, "\n");

    if (codigo == 2) { fprintf(stderr, "INCONCLUSIVO: caminho com %d arestas. Nenhum total foi impresso.\n", DMAXI); return 2; }
    if (codigo == 3) { fprintf(stderr, "LIMITE DE TEMPO: %.0f s. Nenhum total foi impresso.\n", limite); return 3; }
    if (codigo == 4) { fprintf(stderr, "TRANSBORDOU: alguma contagem passou de 2^64 − 1. Nenhum total foi impresso.\n"); return 4; }
    if (codigo == 5) return 5;

    std::vector<unsigned long long> h(DMAXI + 1);
    CK(cudaMemcpy(h.data(), Gl.hist, sizeof(unsigned long long) * (DMAXI + 1), cudaMemcpyDeviceToHost));
    std::vector<uint64_t> hist(h.begin(), h.end());
    imprime_histograma(hist);
    return 0;
}

}  // namespace ibm

int main(int argc, char **argv) { return ibm::roda(argc, argv); }
