# Ciclos temporais em paralelo

Contar **todos os ciclos temporais** de um grafo dirigido com tempo nas arestas (`u → v no tempo t`), em CPU (OpenMP) e GPU (CUDA). Um ciclo temporal, com a mesma definição da IBM:

- a primeira aresta é `(s → v, t0)`;
- cada aresta seguinte tem tempo **estritamente maior** que o da anterior e **≤ t0 + δ**;
- nenhum vértice se repete;
- arestas paralelas com tempos diferentes contam como ciclos diferentes.

A saída é o histograma por tamanho de ciclo no formato da IBM (`# cycle_size, num_of_cycles` e `Total, N`).

**Referência:** [IBM/parallel-cycle-enumeration](https://github.com/IBM/parallel-cycle-enumeration), commit `683db67`. O `-algo 9` (2SCENT, 1 thread) é o sequencial de referência e o `-algo 5` é o paralelo da IBM. Toda contagem nossa tem que bater com a deles.

## A ideia comum: poda R∞

As arestas iniciais são agrupadas por `s` e por balde de 1 h de `t0`. Para cada grupo, uma BFS de trás para frente, a partir de `s` e rodada até estabilizar, calcula R∞(x): a última hora em que dá para sair de `x` e ainda voltar a `s` dentro da janela. A busca só entra em `x` pela aresta de tempo `t` se R∞(x) > t. A poda é exata (nenhum ciclo se perde), vale para os dois lados e é a maior parte do ganho.

## CPU (`src/cpu/kdfs.cpp`)

| Etapa | O que é | Situação |
|---|---|---|
| 1. Sequencial | DFS por aresta inicial, sem limite de profundidade, com a poda R∞ | feita |
| 2. OpenMP grosso | os grupos (s, balde) divididos entre as threads com `omp for schedule(dynamic)` | feita |
| 3. OpenMP fino | quando há thread ociosa, a DFS doa metade do trabalho restante do quadro mais raso como uma `omp task`, com cópia do caminho. Resolve as sementes que sozinhas levam boa parte do tempo | feita |
| 4. Bundles | arestas paralelas u → v andam juntas, e as combinações de tempos são contadas no fechamento do ciclo (como o `recordBundledCycle` da IBM). Opção `-bundles 1` | feita |

Na tabela final, a coluna de 16 threads é o `paralelo.cpp` do Miguel (no repositório do GitHub, `-modo tasks`: os grupos em ordem do CSR, em lotes de 16, com doação de subárvore quando há thread ociosa). É a mesma busca do `kdfs`, com os mesmos contadores de trabalho. O `src/cpu/sequencial.cpp` é a mesma busca sem OpenMP.

## GPU (`src/gpu/dfs.cuh`, chamado por `src/gpu/ciclos.cu`)

A versão atual é a DFS por warp com o R∞ calculado na própria GPU.

| Etapa | O que é | Situação |
|---|---|---|
| 1. R∞ denso | a BFS reversa de cada grupo roda dentro da GPU, num vetor `r_inf` por vaga (bloco ou warp), com `atomicMax` | feita |
| 2. DFS por warp (`-modo dfs`, padrão) | cada warp segue um caminho com pilha própria e olha 32 arestas por passo; vértice repetido por hash em shared. Fase 1: grupos baratos terminam na própria vaga. Fase 2: grupos caros viram tarefas espalhadas por toda a GPU em ondas | feita |
| 3. Bundles na GPU (`-bundles 1`) | a DP das combinações de tempos roda no warp, com detecção de transbordamento | feita |
| 4. Ajustes | fase 1 por bloco ou por warp, escolhida medindo (`CICLOS_F1=auto`); tile de 16 lanes testado e descartado (mais lento) | feita |

A versão anterior, fronteira nível a nível no estilo Gunrock (ingênuo, LB e poda por sort em CUB), continua com `-modo lb` / `-modo ingenuo` para as ablações e para o modo `-k K`. Ficam de fora: TWC e MPI.

## Resultado (contagem completa, Ryzen 7 7800X3D e RTX 4070)

A mesma tabela do README do GitHub.
- **Tempos:** só de contagem, sem a leitura do arquivo. O tempo da GPU é cópia mais contagem.
- **Programas:** "nosso sequencial" é o `kdfs -n 1`, exceto no stackoverflow 72 h, onde é o `sequencial.cpp`. "Nosso paralelo" é o `paralelo.cpp` com 16 threads.
- **Conferência:** todos os totais batem com os da IBM. Onde a IBM não termina, batem entre os nossos programas (total, hash do histograma, avanço e dp).
- **Origem dos números:** cada número é recalculado a partir dos dados na aba `9_tabela_github` de [planilha/medicoes_finais.xlsx](planilha/medicoes_finais.xlsx).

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

A GPU perde no aml, onde o trabalho é quase todo da BFS reversa, com fronteiras largas, e o L3 de 96 MB do 7800X3D segura os vetores das 16 threads. Perde também no collegemsg, que leva 0,11 s na CPU, abaixo do custo fixo de iniciar o CUDA.

### Análises finais

O resumo completo está em [16-bateria-0010/resumo.md](medicoes/resultados/16-bateria-0010/resumo.md) e as figuras em [figuras/](medicoes/resultados/16-bateria-0010/figuras/). Os números saem das abas 10 a 15 da planilha.

- **Base sequencial.** O `sequencial.cpp`, o `paralelo.cpp` com 1 thread e o `kdfs` com 1 thread examinam exatamente as mesmas arestas. O tempo difere só pelo código, até 16%, e no nlwiki o `kdfs` é o mais rápido. Medido contra o melhor dos três, o speedup com 16 threads cai no máximo 4,4% em relação à tabela (higgs: de 8,5× para 8,1×).
- **Escalabilidade de 1 a 16 threads.** Nos 8 núcleos físicos, a eficiência fica entre 0,82 e 0,90, com 0,71 no stackoverflow 24 h. O SMT rende mais 1,06× (aml) a 1,42× (bitcoinotc). Com 16 threads, o speedup vai de 7,0× a 9,7× sobre o melhor sequencial. A ordem de tarefas faz diferença: no bitcoinotc, o paralelismo grosso para em 3,5×.
- **O algoritmo da IBM na GPU.** O porte (`src/gpu/ibm_gpu.cu`) faz as mesmas visitas de vértice que a IBM.
  - É de 10× a 418× mais lento que a nossa GPU e mais lento que a própria IBM com 16 threads.
  - O tempo é dominado pela busca mais longa: no higgs, uma única busca ocupa 99,5% do tempo.
  - O estado de uma busca chega a 292 mil vértices no aml, que precisou de 4 passadas.
  - A exceção é o aml: com uma busca por warp, ele leva 3,25 s, contra 6,72 s da nossa GPU, porque lá o nosso custo é a BFS reversa da R∞.
- **Tempo × δ.** A vantagem da GPU cresce com δ: no stackoverflow, ela é 12,0× mais rápida que 1 thread com 12 h e 33,5× com 72 h. Com δ pequeno, a CPU com 16 threads ganha (wiki-talk 1 h: 0,14 s contra 0,31 s), pelo custo fixo de preparação da GPU.
- **Leitura × contagem.** A leitura do arquivo usa 1 thread e o mesmo `src/grafo.hpp` em todos os programas. Ela pesa onde a contagem é curta: no stackoverflow 24 h leva 11,2 s, mais que a contagem com 16 threads (6,0 s) e na GPU (2,1 s). Com a leitura incluída, o speedup de 16 threads cai de 8,0× para 3,4×. Nas instâncias que levam minutos, a leitura é menos de 3% do tempo.
- **Eficiência de trabalho** ([eficiencia_trabalho.md](medicoes/resultados/16-bateria-0010/eficiencia_trabalho.md)). O ganho do algoritmo, 2SCENT ÷ nosso 1 thread, vai de 1,3× (aml) a 175× (stackoverflow 24 h). Onde ele é grande, a IBM examina centenas a milhares de vezes mais pares do que nós examinamos arestas.
- **A GPU por dentro.** Com o perfil ligado, de 14% (bitcoinotc) a 54% (nlwiki) das lanes de cada warp estão ativas.

### P2: ajustes da GPU, bundles, poda e balde

O resumo está em [17-bateria-p2/resumo.md](medicoes/resultados/17-bateria-p2/resumo.md), com a figura do balde em [figuras/](medicoes/resultados/17-bateria-p2/figuras/). Da GPU, as tabelas usam só o tempo de contagem.

- **Ajustes da GPU.** O modo automático da fase 1 fica a no máximo 19% do melhor modo de cada instância (wiki-talk 72 h, onde a amostragem dos primeiros lançamentos pesa). Forçar o modo por bloco perde até 43% (stackoverflow 24 h), e forçar o modo por warp perde até 36% (aml). Tirar o orçamento de passos ou alongar o prazo de 100 ms para 1 s piora até 28% (email-eu 144 h).
- **Bundles.** Ganham 93× no higgs na GPU e 51× no email-eu 72 h na CPU. Nos dois bitcoins não há arestas paralelas, e os bundles só custam: o tempo fica 22% a 24% maior na CPU e 41% a 45% maior na GPU.
- **Poda.** No bitcoinotc 500 h ela deixa a contagem 31× mais rápida na CPU e 20× na GPU. No wiki-talk 1 h e 12 h, a CPU é mais rápida sem ela (0,030 s contra 0,133 s com 1 h), por um custo fixo de cerca de 0,1 s no `kdfs`; na GPU esse custo é de 6 ms.
- **Tamanho do balde.** O padrão de 1 h não é o melhor em nenhuma das quatro instâncias medidas. No aml, um balde igual a δ deixa a contagem 7,6× mais rápida na CPU (5,40 s → 0,71 s) e 6,2× na GPU (6,12 s → 0,98 s), abaixo dos 3,25 s da IBM na GPU. No bitcoinotc, o mesmo balde é 4,7× mais lento. Um balde de 1 dia ganha de 1 h na CPU em três instâncias e fica 1,4% atrás no bitcoinotc; na GPU, perde 8% no stackoverflow 24 h.
- **GPU presa a um núcleo.** As baterias 16 e 17 rodaram a GPU com `taskset -c 0`, e a preparação no host, que entra no tempo de cópia, ficou com uma thread (stackoverflow: 1,08 s em vez de 0,58 s). A contagem não muda. As execuções afetadas foram remedidas com as 16 CPUs em [18-gpu-16cpus](medicoes/resultados/18-gpu-16cpus/), e a curva tempo × δ usa essas. A tabela acima vem do portão (12), que rodou sem `taskset`.

As medições anteriores (22/11, GPU antiga × nova) estão nas abas 3 a 7 da planilha.

## Como rodar

```bash
make                 # build/kdfs (CPU) e build/ciclos_gpu (GPU); o CUDA 12.9 fica em .venv-cuda/
make valida          # totais do wiki-talk contra os da IBM
make testa           # grafos sintéticos contra a IBM -algo 9, histograma inteiro
build/kdfs -f grafo.txt -tw 72 -n 16          # CPU, janela de 72 h, 16 threads
build/ciclos_gpu -f grafo.txt -tw 72          # GPU
scripts/medir_completo.sh                     # medição completa: IBM × CPU × GPU
python3 scripts/bateria_0010.py               # bateria de análise (base sequencial, escala, IBM na GPU, δ)
python3 scripts/resumo_0010.py                # tabelas e figuras dessa bateria (as figuras precisam do matplotlib)
python3 scripts/bateria_0010.py PQBS medicoes/resultados/17-bateria-p2   # P2: ajustes da GPU, bundles, poda, balde
python3 scripts/resumo_p2.py                  # tabelas e figura do P2
python3 scripts/planilha_final.py             # planilha/medicoes_finais.xlsx (precisa do openpyxl)
.venv-cuda/cuda/bin/nvcc -O3 -std=c++17 -arch=sm_89 -Isrc src/gpu/ibm_gpu.cu -o build/ibm_gpu -L.venv-cuda/cuda/lib
```

O grafo tem uma aresta por linha: `origem destino timestamp`. Os grafos ficam fora do git, em `~/teste_ciclos/dados`.

## Onde está cada coisa

```
src/grafo.hpp        leitor comum: CSR direto, reverso e de bundles
src/cpu/kdfs.cpp     CPU (OpenMP)
src/cpu/sequencial.cpp  CPU sem OpenMP (a mesma busca)
src/gpu/dfs.cuh      GPU: DFS por warp, R∞ denso, fases 1 e 2, bundles
src/gpu/ciclos.cu    GPU: entrada do programa e a fronteira nível a nível antiga (ablação e modo -k)
src/gpu/ibm_gpu.cu   o algoritmo da IBM (-algo 4, Johnson temporal) portado para a GPU, para comparação
scripts/             medição (medir_completo.sh, bateria_final.py, portao_gpu.py), testes (testa_sinteticos.py)
medicoes/resultados/ saídas brutas de todas as medições
planilha/            medicoes_finais.xlsx: todas as medições, com as contas em fórmulas
```

## Referências

- Blanuša, Ienne, Atasu. *Scalable Fine-Grained Parallel Cycle Enumeration Algorithms*. SPAA 2022. [arXiv 2202.09685](https://arxiv.org/abs/2202.09685).
- Kumar, Calders. *2SCENT: An Efficient Algorithm for Enumerating All Simple Temporal Cycles*. VLDB 2018.
- Wang et al. *Gunrock: A High-Performance Graph Processing Library on the GPU*. PPoPP 2016.
- Davidson, Baxter, Garland, Owens. *Work-Efficient Parallel GPU Methods for Single-Source Shortest Paths*. IPDPS 2014 (balanceamento por scan e busca, o LB).
