# Bateria de análise (P1)

Gerado por `scripts/resumo_0010.py` a partir de `execucoes.csv` (versão 19af8bca3c42). Todas as execuções com status ok conferem com a referência ou, sem referência, têm o mesmo total e o mesmo hash do histograma entre os programas.

## 1. Base sequencial (bloco A, núcleo 0)

| Instância | sequencial.cpp | paralelo.cpp, 1 thread | kdfs, 1 thread | Melhor (T1) | paralelo.cpp 1t ÷ T1 | Mesmo trabalho? |
|---|---|---|---|---|---|---|
| collegemsg 48 h (b1) | **0,97 s** | 1,03 s | 0,99 s | 0,97 s | 1,07× | sim |
| email-eu 72 h (b1) | **4,41 s** | 4,64 s | 4,55 s | 4,41 s | 1,05× | sim |
| wiki-talk 72 h (b1) | 9,29 s | 9,43 s | **9,19 s** | 9,19 s | 1,03× | sim |
| aml-hi-medium 720 h (b1) | 38,6 s | 40,2 s | **36,9 s** | 36,9 s | 1,09× | sim |
| stackoverflow 24 h (b1) | **45,8 s** | 48,6 s | 47,2 s | 45,8 s | 1,06× | sim |
| higgs 72 h (b1) | **2 min 10 s** | 2 min 17 s | 2 min 16 s | 2 min 10 s | 1,06× | sim |
| bitcoinotc 1000 h (b0) | **2 min 53 s** | 3 min 13 s | 2 min 55 s | 2 min 53 s | 1,12× | sim |
| nlwiki 1000 s (b1) | 19 min 6 s | 18 min 17 s | **16 min 29 s** | 16 min 29 s | 1,11× | sim |

nlwiki com 16 threads: paralelo.cpp (lote 16) 2 min 10 s, lote 1 2 min 11 s, kdfs 1 min 58 s.

## 2. Escalabilidade forte (bloco E)

| Instância | T1 | S(1) | S(2) | S(4) | S(8) | S(12) | S(16) | E(8) | E(16) | Ganho do SMT T(8)/T(16) | Karp–Flatt e(8) | e(16) | Maior amplitude |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| wiki-talk 72 h (b1) | 9,19 s | 0,96 | 1,83 | 3,50 | 6,57 | 7,92 | 9,24 | 0,82 | 0,58 | 1,41× | 0,031 | 0,049 | 0,8% |
| stackoverflow 24 h (b1) | 45,8 s | 0,94 | 1,77 | 3,25 | 5,71 | 6,85 | 7,71 | 0,71 | 0,48 | 1,35× | 0,057 | 0,072 | 4,0% |
| bitcoinotc 1000 h (b0) | 2 min 53 s | 0,89 | 1,75 | 3,44 | 6,79 | 8,20 | 9,66 | 0,85 | 0,60 | 1,42× | 0,026 | 0,044 | 4,0% |
| higgs 72 h (b1) | 2 min 10 s | 0,96 | 1,88 | 3,71 | 7,18 | 7,70 | 8,22 | 0,90 | 0,51 | 1,15× | 0,016 | 0,063 | 4,4% |
| aml-hi-medium 720 h (b1) | 36,9 s | 0,92 | 1,81 | 3,49 | 6,57 | 6,76 | 6,98 | 0,82 | 0,44 | 1,06× | 0,031 | 0,086 | 0,8% |

Escalonamento: paralelismo grosso (`-modo coarse`, dynamic) contra tarefas em ordem CSR (`-modo tasks`), S(p):

| Instância | Modo | S(2) | S(4) | S(6) | S(8) | S(12) | S(16) |
|---|---|---|---|---|---|---|---|
| bitcoinotc 1000 h | grosso | 1,82 | 3,07 | 3,33 | 3,47 | 3,40 | 3,49 |
| bitcoinotc 1000 h | tarefas | 1,75 | 3,44 | 5,12 | 6,79 | 8,20 | 9,66 |
| wiki-talk 72 h | grosso | 1,65 | 2,79 | 3,88 | 4,93 | 6,22 | 7,46 |
| wiki-talk 72 h | tarefas | 1,83 | 3,50 | 5,07 | 6,57 | 7,92 | 9,24 |
| wiki-talk 72 h | kdfs (dinâmico por grupo) | 1,65 | 2,80 | 3,89 | 4,95 | 6,29 | 7,52 |

## 3. O algoritmo da IBM na GPU (blocos G e F)

| Instância | IBM na GPU, 1 busca por thread | IBM na GPU, 1 busca por warp | IBM -algo 4, 16 threads | IBM -algo 5, 16 threads | Nosso, 16 threads | Nossa GPU | Nossa GPU ÷ melhor IBM na GPU | Passadas | Maior busca (vértices) | Busca mais longa | Tempo com < 10% das vagas ocupadas |
|---|---|---|---|---|---|---|---|---|---|---|---|
| collegemsg 48 h | 2,82 s | 2,03 s | 0,88 s | 0,96 s | 0,11 s | 0,20 s | 10× mais rápida | 1 | 418 | 2,79 s | 2,79 s |
| email-eu 72 h | 6,91 s | 6,57 s | 4,80 s | 4,87 s | 0,50 s | 0,40 s | 16× mais rápida | 1 | 507 | 7,61 s | 6,81 s |
| wiki-talk 72 h | 2 min 20 s | 1 min 49 s | 1 min 32 s | 1 min 31 s | 1,01 s | 0,65 s | 169× mais rápida | 3 | 23971 | 56,7 s | 41,4 s |
| aml-hi-medium 720 h | 6,87 s | 3,25 s | 5,41 s | 9,65 s | 5,30 s | 6,72 s | 2,1× mais lenta | 4 | 292666 | 4,66 s | 5,49 s |
| stackoverflow 24 h | 14 min 23 s | · | · | 12 min 2 s | 5,97 s | 2,07 s | 418× mais rápida | 2 | 1924 | 4 min 47 s | 8,03 s |
| higgs 72 h | 25 min 30 s | · | · | 1 min 31 s | 16,0 s | 4,34 s | 353× mais rápida | 2 | 2232 | 25 min 22 s | 25 min 30 s |
| bitcoinotc 1000 h | > 35 min (teto) | · | · | 4 min 38 s | 18,1 s | 9,64 s | > 218× mais rápida | 1 | 628 | 21 min 19 s | 30 min |

· = não medido nessa instância (o bloco G cobre só as quatro rápidas).

## 4. Tempo × δ (bloco C e medições anteriores)

**wiki-talk**

| δ | Ciclos | Maior ciclo | 2SCENT (1 thread) | IBM -algo 5, 16 threads | Nosso, 1 thread | Nosso, 16 threads | Nossa GPU | GPU ÷ 1 thread | IBM 16t ÷ nosso 16t |
|---|---|---|---|---|---|---|---|---|---|
| 1 h | 1,02 × 10⁶ | 6 | 11,5 s | 1,32 s | 0,37 s | 0,14 s | 0,31 s | 1,2× | 9× |
| 12 h | 2,06 × 10⁶ | 11 | 32,2 s | 3,25 s | 0,69 s | 0,17 s | 0,34 s | 2,0× | 19× |
| 24 h | 2,95 × 10⁶ | 14 | 1 min 17 s | 7,33 s | 1,15 s | 0,21 s | 0,37 s | 3,1× | 34× |
| 72 h | 2,28 × 10⁸ | 27 | 17 min 2 s | 1 min 31 s | 9,19 s | 0,99 s | 0,65 s | 14,2× | 92× |
| 144 h | 4,06 × 10¹² | 43 | — | 36 min 21 s | 7 min 13 s | 51,1 s | 16,5 s | 26,3× | 43× |

**stackoverflow**

| δ | Ciclos | Maior ciclo | 2SCENT (1 thread) | IBM -algo 5, 16 threads | Nosso, 1 thread | Nosso, 16 threads | Nossa GPU | GPU ÷ 1 thread | IBM 16t ÷ nosso 16t |
|---|---|---|---|---|---|---|---|---|---|
| 12 h | 1,26 × 10⁷ | 24 | > 30 min (teto) | 2 min 59 s | 14,7 s | 2,58 s | 1,22 s | 12,0× | 69× |
| 24 h | 1,15 × 10⁸ | 38 | 2 h 19 min | 12 min 2 s | 45,8 s | 5,95 s | 2,07 s | 22,2× | 121× |
| 36 h | 6,37 × 10⁹ | 51 | — | > 30 min (teto) | 2 min 11 s | 14,9 s | 5,09 s | 25,7× | — |
| 48 h | 5,66 × 10¹¹ | 61 | — | — | 7 min 22 s | 47,3 s | 15,2 s | 29,0× | — |
| 66 h | 4,45 × 10¹⁴ | 79 | — | — | 1 h 16 min | 8 min 31 s | 2 min 25 s | 31,5× | — |
| 72 h | 3,12 × 10¹⁵ | 87 | — | — | 5 h 31 min | 38 min 38 s | 9 min 52 s | 33,5× | — |

Nosso 1 thread: sequencial.cpp (bloco A ou C); em stackoverflow 66 h e wiki-talk 144 h é o kdfs com 1 thread (bateria final), os mesmos contadores de trabalho. Nossa GPU: tempo justo (cópia + contagem); nos pontos do bloco C vem da remedição com as 16 CPUs (18-gpu-16cpus), nos outros do portão (12) ou do bloco D.

## 5. Perfil da nossa GPU (bloco D)

| Instância | Lanes ativas | Fase 1 | Fase 2 | Ociosidade na fase 1 | Grupos quentes | Ondas |
|---|---|---|---|---|---|---|
| wiki-talk 72 h | 49,5% | 0,40 s | 0,01 s | 22,4% | 107 | 15 |
| aml-hi-medium 720 h | 45,1% | 6,18 s | 0,00 s | 19,4% | 0 | 0 |
| nlwiki 1000 s | 54,2% | 0,05 s | 50,2 s | 28,7% | 182 | 514 |
| email-eu 144 h | 31,4% | 1,04 s | 11,8 s | 17,5% | 10362 | 204 |
| stackoverflow 66 h | 21,4% | 43,0 s | 1 min 59 s | 0,7% | 120645 | 7993 |
| stackoverflow 24 h | 16,5% | 1,48 s | 0,00 s | 2,8% | 11 | 6 |
| bitcoinotc 1000 h | 13,9% | 0,04 s | 9,60 s | 74,1% | 766 | 113 |
