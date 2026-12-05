// a ideia do código sequencial é ser basicamente uma dfs com poda. O algoritmo que o pessoal da ibm usou é esse 2SCENT, que tambem é umd dfs com poda. A diferença é que eles fazem a poda ser computada durante a busca.
// O claude sugeriu paralelizar o 2scent mas estava dando ruim na gpu. Como ele faz o backtracking durante a busca do no, ele precisa de recursao para voltar para o proximo nó válido, mas para fazer isso na gpu eu teria que fazer cada thread ther uma pilha de recursao.
// Eu até tentei usar um dfs iterativa mas os tempos explodiram tambem com exemplos pequenos.
// A ideia então foi em vez de computar durante a busca, eu faço um pré-computação. Entao basicamente eu guardo um map que salva o instante mais tarde que o vértice ainda consegue voltar para a source ainda dentro daquela janela de tempo.
// Além disso as threas só vão ler durante a busca, então não precisa se preocupar com condição de corrida.
// Ele lembra um pouco a ideia do kmp.
//Ainda to testando esse código em cuda para a gpu, mas é um pouco complicado, é literal impossível saber o que está dando errado com acontece alguma falha. Porém acredito que vai dar bom.
#pragma once

#include <algorithm>
#include <chrono>
#include <climits>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <numeric>
#include <string>
#include <vector>

struct Grafo {
    int32_t n = 0;
    int64_t m = 0;
    int64_t t_base = 0;          // menor tempo do arquivo; todos os tempos abaixo são t − t_base
    int32_t t_min = 0, t_max = 0;
    std::vector<int64_t> off;
    std::vector<int32_t> dst, ts;
    std::vector<int32_t> prev_t, next_t;  // paralela anterior e seguinte de cada aresta do direto (bundles)
    std::vector<int32_t> bdst, bts;
    std::vector<int64_t> roff;
    std::vector<int32_t> rsrc, rts;
    std::vector<int32_t> rnext;
};

inline double agora() {
    return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count();
}

inline Grafo le_grafo(const char *caminho) {
    FILE *f = fopen(caminho, "rb");
    if (!f) { perror(caminho); exit(1); }
    fseek(f, 0, SEEK_END);
    long tam = ftell(f);
    fseek(f, 0, SEEK_SET);
    std::vector<char> buf(tam + 1);
    if (fread(buf.data(), 1, tam, f) != (size_t)tam) { fprintf(stderr, "erro lendo %s\n", caminho); exit(1); }
    fclose(f);
    buf[tam] = '\n';

    std::vector<int32_t> eu, ev;
    std::vector<int64_t> et64;
    const char *p = buf.data(), *fim = buf.data() + tam;
    auto pula_espaco = [&](void) { while (p < fim && (*p == ' ' || *p == '\t' || *p == '\r' || *p == ',')) p++; };
    auto le_int = [&](int64_t &x) -> bool {
        pula_espaco();
        bool neg = false;
        if (p < fim && (*p == '-' || *p == '+')) neg = (*p++ == '-');
        if (p >= fim || *p < '0' || *p > '9') return false;
        int64_t v = 0;
        while (p < fim && *p >= '0' && *p <= '9') v = v * 10 + (*p++ - '0');
        x = neg ? -v : v;
        return true;
    };
    int64_t maior = -1;
    while (p < fim) {
        pula_espaco();
        if (p < fim && (*p == '#' || *p == '%')) { while (p < fim && *p != '\n') p++; p++; continue; }
        int64_t u, v, t = 0;
        if (le_int(u) && le_int(v)) {
            le_int(t);  // a IBM usa 0 se faltar o tempo
            if (u != v) {
                if (u < 0 || v < 0 || u >= INT32_MAX - 1 || v >= INT32_MAX - 1) { fprintf(stderr, "id inválido: %lld %lld\n", (long long)u, (long long)v); exit(1); }
                eu.push_back((int32_t)u); ev.push_back((int32_t)v); et64.push_back(t);
                maior = std::max(maior, std::max(u, v));
            }
        }
        while (p < fim && *p != '\n') p++;
        p++;
    }
    buf.clear(); buf.shrink_to_fit();

    Grafo g;
    g.n = (int32_t)(maior + 1);
    g.m = (int64_t)eu.size();
    int64_t tmin = INT64_MAX, tmax = INT64_MIN;
    for (int64_t x : et64) { tmin = std::min(tmin, x); tmax = std::max(tmax, x); }
    if (g.m == 0) tmin = tmax = 0;
    if (tmax - tmin >= (int64_t)INT32_MAX - 1) { fprintf(stderr, "intervalo de tempos grande demais para int32\n"); exit(1); }
    g.t_base = tmin;
    g.t_min = 0;
    g.t_max = (int32_t)(tmax - tmin);
    std::vector<int32_t> et(g.m);
    for (int64_t i = 0; i < g.m; i++) et[i] = (int32_t)(et64[i] - tmin);
    et64.clear(); et64.shrink_to_fit();

    auto monta = [&](const std::vector<int32_t> &chave, std::vector<int64_t> &offs, std::vector<int64_t> &ordem) {
        offs.assign(g.n + 1, 0);
        for (int64_t i = 0; i < g.m; i++) offs[chave[i] + 1]++;
        for (int32_t x = 0; x < g.n; x++) offs[x + 1] += offs[x];
        std::vector<int64_t> pos(offs.begin(), offs.end() - 1);
        ordem.resize(g.m);
        for (int64_t i = 0; i < g.m; i++) ordem[pos[chave[i]]++] = i;
    };

    std::vector<int64_t> ordem;
    monta(eu, g.off, ordem);
    g.dst.resize(g.m); g.ts.resize(g.m); g.bdst.resize(g.m); g.bts.resize(g.m);
    g.prev_t.resize(g.m); g.next_t.resize(g.m);
    std::vector<int64_t> pos_dir(g.m);  // posição de cada aresta do arquivo no CSR direto
    for (int32_t u = 0; u < g.n; u++) {
        auto b = ordem.begin() + g.off[u], e = ordem.begin() + g.off[u + 1];
        std::sort(b, e, [&](int64_t a, int64_t c) { return et[a] != et[c] ? et[a] < et[c] : a < c; });
        for (auto it = b; it != e; ++it) {
            int64_t j = it - ordem.begin();
            g.dst[j] = ev[*it]; g.ts[j] = et[*it]; pos_dir[*it] = j;
        }
        std::sort(b, e, [&](int64_t a, int64_t c) {
            if (ev[a] != ev[c]) return ev[a] < ev[c];
            return et[a] != et[c] ? et[a] < et[c] : a < c;
        });
        for (auto it = b; it != e; ++it) {
            g.bdst[it - ordem.begin()] = ev[*it]; g.bts[it - ordem.begin()] = et[*it];
            g.prev_t[pos_dir[*it]] = (it != b && ev[*(it - 1)] == ev[*it]) ? et[*(it - 1)] : INT32_MIN;
            g.next_t[pos_dir[*it]] = (it + 1 != e && ev[*(it + 1)] == ev[*it]) ? et[*(it + 1)] : INT32_MAX;
        }
    }
    pos_dir.clear(); pos_dir.shrink_to_fit();

    monta(ev, g.roff, ordem);
    g.rsrc.resize(g.m); g.rts.resize(g.m); g.rnext.resize(g.m);
    std::vector<int32_t> prox(g.m);
    for (int32_t v = 0; v < g.n; v++) {
        auto b = ordem.begin() + g.roff[v], e = ordem.begin() + g.roff[v + 1];
        std::sort(b, e, [&](int64_t a, int64_t c) {
            if (eu[a] != eu[c]) return eu[a] < eu[c];
            return et[a] != et[c] ? et[a] < et[c] : a < c;
        });
        for (auto it = b; it != e; ++it)
            prox[*it] = (it + 1 != e && eu[*(it + 1)] == eu[*it]) ? et[*(it + 1)] : INT32_MAX;
        std::sort(b, e, [&](int64_t a, int64_t c) { return et[a] != et[c] ? et[a] < et[c] : a < c; });
        for (auto it = b; it != e; ++it) {
            int64_t j = it - ordem.begin();
            g.rsrc[j] = eu[*it]; g.rts[j] = et[*it]; g.rnext[j] = prox[*it];
        }
    }
    return g;
}

inline int64_t conta_volta(const Grafo &g, int32_t w, int32_t s, int64_t a, int64_t b) {
    if (b <= a) return 0;
    a = std::max<int64_t>(a, (int64_t)INT32_MIN);
    b = std::min<int64_t>(b, (int64_t)INT32_MAX);
    const int32_t *d0 = g.bdst.data() + g.off[w], *d1 = g.bdst.data() + g.off[w + 1];
    const int32_t *lo = std::lower_bound(d0, d1, s);
    const int32_t *hi = std::upper_bound(lo, d1, s);
    if (lo == hi) return 0;
    const int32_t *t0 = g.bts.data() + (lo - g.bdst.data()), *t1 = g.bts.data() + (hi - g.bdst.data());
    return std::upper_bound(t0, t1, (int32_t)b) - std::upper_bound(t0, t1, (int32_t)a);
}

inline void imprime_histograma(const std::vector<uint64_t> &h) {
    uint64_t total = 0;
    for (size_t k = 2; k < h.size(); k++)
        if (__builtin_add_overflow(total, h[k], &total)) {
            fprintf(stderr, "TRANSBORDOU: o total de ciclos passa de 2^64 − 1. Nenhum total foi impresso.\n");
            exit(4);
        }
    total = 0;
    printf("# cycle_size, num_of_cycles\n");
    for (size_t k = 2; k < h.size(); k++)
        if (h[k]) { printf("%zu, %llu\n", k, (unsigned long long)h[k]); total += h[k]; }
    printf("Total, %llu\n", (unsigned long long)total);
}

struct Opcoes {
    const char *arquivo = nullptr;
    int64_t delta = 3600;
    int k = 0;
    int threads = 1;
    std::string modo = "lb";
    int poda = 1;
    int64_t balde = 3600;
    int log2C = 0;
    int fusao = 1;
    int bundles = 0;
    int fino = 1;
};

inline Opcoes le_opcoes(int argc, char **argv) {
    Opcoes o;
    for (int i = 1; i < argc; i++) {
        std::string a = argv[i];
        auto prox = [&]() -> const char * {
            if (i + 1 >= argc) { fprintf(stderr, "falta valor para %s\n", a.c_str()); exit(1); }
            return argv[++i];
        };
        if (a == "-f") o.arquivo = prox();
        else if (a == "-tw") { long long h = atoll(prox()); o.delta = h > INT32_MAX / 3600 ? INT32_MAX : h * 3600; }
        else if (a == "-tws") o.delta = std::min<long long>(atoll(prox()), INT32_MAX);
        else if (a == "-k") o.k = atoi(prox());
        else if (a == "-n") o.threads = atoi(prox());
        else if (a == "-modo") o.modo = prox();
        else if (a == "-poda") o.poda = atoi(prox());
        else if (a == "-balde") o.balde = atoll(prox());
        else if (a == "-C") o.log2C = atoi(prox());
        else if (a == "-fusao") o.fusao = atoi(prox());
        else if (a == "-bundles") o.bundles = atoi(prox());
        else if (a == "-fino") o.fino = atoi(prox());
        else { fprintf(stderr, "opção desconhecida: %s\n", a.c_str()); exit(1); }
    }
    if (!o.arquivo) {
        fprintf(stderr, "uso: %s -f grafo.txt (-tw horas | -tws segundos) [-k 0|K] [-n threads] [-modo ingenuo|lb] "
                        "[-poda 0|1] [-balde segundos] [-C log2] [-fusao 0|1] [-bundles 0|1] [-fino 0|1]\n", argv[0]);
        exit(1);
    }
    if (o.k != 0 && o.k < 2) { fprintf(stderr, "k tem que ser 0 (todos os ciclos) ou >= 2\n"); exit(1); }
    if (o.delta < 0 || o.balde < 1) { fprintf(stderr, "janela >= 0 e balde >= 1\n"); exit(1); }
    if (o.log2C != 0 && (o.log2C < 4 || o.log2C > 30)) { fprintf(stderr, "-C tem que estar entre 4 e 30 (capacidade 2^C)\n"); exit(1); }
    return o;
}
