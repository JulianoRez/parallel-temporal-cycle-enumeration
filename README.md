# Contagem Paralela de Ciclos Temporais

## Referência (Ryzen 7 7800X3D, 8 núcleos / 16 threads)

| Instância | IBM sequencial (2SCENT, 1 thread) | IBM paralelo (16 threads) | Nosso sequencial (1 thread) | Nosso paralelo (16 threads) | Nossa GPU (RTX 4070) | Speedup na CPU Ryzen 5 3600 (12 threads) | Speedup na nossa máquina (7800X3D, 16 threads) |
|---|---|---|---|---|---|---|---|
| wiki-talk, δ = 72 h | 17 min 2 s | 1 min 31 s | 9,4 s | 1,0 s | 0,65 s | 7,6× | 9,3× |
| bitcoinotc, δ = 1000 h | 32 min 4 s | 4 min 38 s | 2 min 53 s | 18,1 s | 9,6 s | 7,4× | 9,6× |
| bitcoinalpha, δ = 3000 h | 1 h 13 min | 10 min 36 s | 5 min 49 s | 38,6 s | 19,4 s | — | 9,0× |
| stackoverflow, δ = 24 h | 2 h 19 min | 12 min 2 s | 47,7 s | 6,0 s | 2,1 s | — | 8,0× |
| stackoverflow, δ = 66 h | > 1 h 44 min | > 2 h | 1 h 16 min | 8 min 31 s | 2 min 25 s | — | 8,9× |
| stackoverflow, δ = 72 h | — | — | 5 h 31 min | 38 min 38 s | 9 min 52 s | — | 8,6× |
| wiki-talk, δ = 144 h | 6 h 11 min | 36 min 21 s | 7 min 13 s | 51,1 s | 16,5 s | — | 8,5× |
| superuser, δ = 168 h | > 1 h | 28 min 46 s | 17 min 38 s | 2 min 5 s | 32,2 s | — | 8,5× |
| nlwiki, δ = 1000 s | > 1 h | 22 min 37 s | 16 min 20 s | 2 min 9 s | 47,4 s | — | 7,6× |
| mathoverflow, δ = 288 h | > 1 h | 16 min 27 s | 14 min 3 s | 1 min 39 s | 25,5 s | — | 8,5× |
| askubuntu, δ = 336 h | > 1 h | 9 min 41 s | 7 min 4 s | 50,5 s | 14,6 s | — | 8,4× |
| higgs, δ = 72 h | 14 min 5 s | 1 min 31 s | 2 min 16 s | 16,0 s | 4,3 s | — | 8,5× |
| email-eu, δ = 144 h | 36 min 25 s | 3 min 59 s | 5 min 56 s | 40,7 s | 12,0 s | — | 8,7× |
| email-eu, δ = 72 h | 47,7 s | 4,9 s | 4,5 s | 0,50 s | 0,40 s | — | 9,1× |
| collegemsg, δ = 48 h | 8,1 s | 0,96 s | 1,0 s | 0,11 s | 0,20 s | — | 9,5× |
| aml-hi-medium, δ = 720 h | 47,5 s | 9,6 s | 35,9 s | 5,3 s | 6,7 s | — | 6,8× |

Máquina: ryzen 7 7800X3D, RTX 4070, 32 gb

---

## Compilação e execução (CPU)

```bash
mkdir -p build
g++ -O3 -std=c++17 -march=native -Isrc src/cpu/sequencial.cpp -o build/sequencial
g++ -O3 -std=c++17 -march=native -fopenmp -Isrc src/cpu/paralelo.cpp -o build/paralelo

# Sequencial
./build/sequencial -f dados/wiki-talk-temporal.txt -tw 72 -bundles 1

# Paralelo OpenMP (padrão: -modo tasks em ordem CSR, doação sob demanda, lote -chunk 16)
OMP_PROC_BIND=true OMP_PLACES=cores ./build/paralelo -f dados/wiki-talk-temporal.txt -tw 72 -bundles 1 -n 12
```

Modos disponíveis em `src/cpu/paralelo.cpp` (`-modo`):
- `tasks` *(padrão)*: paralelismo fino por doação de subárvores (`#pragma omp task` + `#pragma omp taskgroup`) a partir do nível mais raso da pilha DFS, em ordem CSR natural (preservando localidade de cache), com doação ativada apenas quando há threads ociosas, lote padrão `-chunk 16` e `R∞` *read-only* compartilhado.
- `coarse`: paralelismo grosso por grupo em ordem CSR (`-sched dynamic|guided|static -chunk C`).
- `lpt`: igual ao `coarse`, ordenando grupos por trabalho estimado decrescente (LPT).
- `seeds`: paralelismo intermediário por sementes em grupos grandes (`-seed_min`), compartilhando `R∞`.
- `hybrid_lb`: fronteira rasa de 1–2 níveis estilo Gunrock (`Advance` + `Filter` + `LB` via *prefix-sum* e busca binária) em grupos pesados com `R∞` compartilhado, seguida de DFS com pilha $O(d)$.
- `frontier_stats`: diagnóstico da esparsidade da fronteira de vértices (`bfs_reversa`) e do crescimento de RAM da fronteira de caminhos por profundidade $d$.

---

## Ganho paralelo em OpenMP sobre o nosso sequencial

Medições isoladas em um **AMD Ryzen 5 3600 (6 núcleos físicos / 12 threads SMT)**, `OMP_PROC_BIND=true OMP_PLACES=cores`, sempre comparando `build/paralelo` contra `build/sequencial` na mesma máquina e conferindo igualdade exata do histograma de ciclos.

### Estratégia padrão (`-modo tasks`, ordem CSR, `-chunk 16`)

| Instância | Speedup 6 núcleos (enumeração) | Speedup 12 threads SMT (enumeração) | Speedup 12 threads (total c/ leitura) | Desbalanceamento ($T_{\max}/T_{\text{avg}}$) |
|---|---:|---:|---:|---:|
| wiki-talk, δ = 72 h (`-bundles 1`) | **5,17×** | **7,58×** | 4,82× | 1,000× |
| collegemsg, δ = 64 h (`-bundles 1`) | **5,94×** | **7,72×** | 7,68× | 1,002× |
| email-eu, δ = 84 h (`-bundles 1`) | **5,85×** | **7,33×** | 7,17× | 1,002× |
| bitcoinotc, δ = 800 h (`-bundles 0`) | **5,21×** | **7,30×** | 7,31× | 1,004× |
| bitcoinotc, δ = 1000 h (`-bundles 0`) | **5,12×** *(chunk=1)* | **7,44×** | 7,44× | 1,001× |

### Comparação de schedules e granularidades (12 threads SMT — speedup de enumeração e desbalanceamento)

| Instância | `static` (bloco) | `guided(1)` | `dynamic(1)` | `dynamic(64)` | `seeds` | `tasks` (CSR, `chunk=16`) |
|---|---:|---:|---:|---:|---:|---:|
| wiki-talk, δ = 72 h (`b=1`) | 5,38× *(1,55×)* | 6,55× *(1,23×)* | 6,39× *(1,00×)* | 7,29× *(1,00×)* | 6,46× *(1,11×)* | **7,58× *(1,00×)*** |
| collegemsg, δ = 64 h (`b=1`) | 3,39× *(2,72×)* | 3,19× *(2,61×)* | 6,90× *(1,12×)* | 4,57× *(1,76×)* | 4,19× *(1,80×)* | **7,72× *(1,00×)*** |
| bitcoinotc, δ = 800 h (`b=0`) | 1,95× *(5,01×)* | 2,54× *(3,71×)* | 6,01× *(1,29×)* | 6,40× *(1,26×)* | 6,59× *(1,24×)* | **7,30× *(1,00×)*** |
| email-eu, δ = 84 h (`b=1`) | 5,50× *(1,54×)* | 5,84× *(1,29×)* | **7,52×** *(1,03×)* | 7,25× *(1,08×)* | 6,13× *(1,03×)* | **7,33× *(1,00×)*** |
| bitcoinotc, δ = 1000 h (`b=0`) | 1,28× *(7,65×)* | 1,29× *(7,33×)* | 3,56× *(2,47×)* | 3,62× *(2,42×)* | 3,53× *(2,50×)* | **7,44× *(1,00×)*** |

Principais conclusões empíricas:
- **`static` e `guided`** colapsam em grafos assimétricos (`1,28×–1,29×` no `bitcoinotc` 1000 h) porque vértices de ID baixo concentram atividade e o bloco inicial grande do `guided` coloca o cluster pesado em uma única thread.
- **`dynamic`** sofre um compromisso entre contenção atômica (`dynamic(1)` em 2,68 M grupos do `wiki-talk`) e desbalanceamento (`dynamic(64)` no `collegemsg`), e não quebra retardatárias de um único grupo (`bitcoinotc` 1000 h).
- **LPT global** destrói a localidade de cache CSR em grafos com milhões de grupos (+59% mais lento em 1 thread no `wiki-talk`).
- **`tasks` em ordem CSR com lote `-chunk 16` e doação sob demanda** elimina contenção no `wiki-talk` e quebra retardatárias profundas no `bitcoinotc` (`1,00×` de desbalanceamento em todos os casos, `7,30×–7,72×` em 6 núcleos / 12 threads).
- **Diagnóstico de fronteira (`-modo frontier_stats`)**: a fronteira de vértices do `bfs_reversa` é extremamente esparsa (média de 0,005% de $n$ no `wiki-talk` 72 h), enquanto uma fronteira pura de caminhos estilo Gunrock cresce exponencialmente (> 250 MB em um único grupo já na profundidade 7–8) — indicando que, na GPU, o caminho viável é usar fronteiras estilo Gunrock (`LB`) **em lotes com teto de memória** compartilhando `R∞` *read-only*.

Scripts de reprodução: `medicoes/scripts/bench_openmp.sh` e `medicoes/scripts/bench_schedules.sh`.
