# Segunda bateria de análise

Gerado por `scripts/resumo_p2.py` a partir de `medicoes/resultados/17-bateria-p2/execucoes.csv`. 456 execuções; 455 terminaram e as 455 conferem com o total e o histograma de referência. Não terminaram: higgs 72 h par_b0_16t (tempo_esgotado, limite 600 s).

**Fixação da GPU.** Nesta bateria (e nas execuções da GPU da bateria 16) o programa da GPU rodou com `taskset -c 0`. A preparação no host (compactação e montagem dos grupos, com OpenMP) rodou com uma thread e entrou no tempo de cópia: 1,09 s em vez de 0,59 s no stackoverflow 24 h e 0,27 s em vez de 0,23 s no wiki-talk 72 h (medido em 29/11, as duas formas lado a lado). A contagem não muda. Por isso as tabelas da GPU abaixo usam só o tempo de contagem. A coluna da GPU na tabela do README vem do portão (12), que rodou sem taskset, e não é afetada. `bateria_0010.py` agora dá à GPU as 16 CPUs, e a seção 5 compara com a remedição (18-gpu-16cpus).

**perf stat (bloco S).** Não rodou: `kernel.perf_event_paranoid` = 4.

## 1. Ablações da GPU (bloco P)

Tempo de contagem da GPU (mediana; entre parênteses, a razão contra o padrão `auto`). `auto` é o padrão: fase 1 por bloco ou por warp conforme a instância, orçamento de 2¹⁵ passos por grupo e prazo de 100 ms por lançamento. "Sem orçamento" tira o limite de passos (`CICLOS_ORC` = 10⁹) e fica só o prazo; "prazo 1 s" também alonga o prazo (`CICLOS_PRAZO_MS=1000`).

| Instância | auto | só bloco | só warp | sem orçamento | sem orçamento, prazo 1 s | ondas (auto → prazo 1 s) |
|---|---:|---:|---:|---:|---:|---:|
| wiki-talk 72 h (b1) | 0,44 s | 0,55 s (1,26×) | 0,37 s (0,84×) | 0,56 s (1,27×) | 0,49 s (1,12×) | 15 → 0 |
| stackoverflow 24 h (b1) | 1,48 s | 2,12 s (1,43×) | 1,41 s (0,95×) | 1,51 s (1,03×) | 1,63 s (1,10×) | 6 → 0 |
| aml-hi-medium 720 h (b1) | 6,09 s | 6,04 s (0,99×) | 8,29 s (1,36×) | 6,09 s (1,00×) | 6,59 s (1,08×) | 0 → 0 |
| bitcoinotc 1000 h (b0) | 9,54 s | 9,53 s (1,00×) | 9,54 s (1,00×) | 9,71 s (1,02×) | 10,6 s (1,11×) | 114 → 38 |
| nlwiki 1000 s (b1) | 46,9 s | 46,9 s (1,00×) | 46,9 s (1,00×) | 46,9 s (1,00×) | 47,9 s (1,02×) | 482 → 74 |
| email-eu 144 h (b1) | 11,7 s | 12,3 s (1,06×) | 11,5 s (0,99×) | 11,7 s (1,00×) | 14,9 s (1,28×) | 192 → 45 |
| higgs 72 h (b1) | 4,19 s | 4,19 s (1,00×) | 4,22 s (1,01×) | 4,33 s (1,03×) | 4,99 s (1,19×) | 72 → 47 |

- Só bloco: de 0,99× (aml-hi-medium 720 h) a 1,43× (stackoverflow 24 h).
- Só warp: de 0,84× (wiki-talk 72 h) a 1,36× (aml-hi-medium 720 h).
- Sem orçamento: de 1,00× (aml-hi-medium 720 h) a 1,27× (wiki-talk 72 h).
- Prazo 1 s: de 1,02× (nlwiki 1000 s) a 1,28× (email-eu 144 h).
- O `auto` amostra os 4 primeiros lançamentos alternando bloco e warp e fica com o de maior vazão. Nas instâncias curtas a amostragem pesa: no wiki-talk 72 h e no stackoverflow 24 h ele escolhe warp e ainda fica 0,07 s atrás do warp forçado.
- Nas instâncias abaixo de 1 s (wiki-talk 72 h) a amplitude entre repetições chega a 15%: a GPU também desenha o desktop.

## 2. Bundles: `-bundles 0` × `-bundles 1` (bloco Q)

CPU: paralelo.cpp com 16 threads. GPU: tempo de contagem. Ganho = tempo b0 ÷ tempo b1 (acima de 1, o bundle ajuda).

| Instância | avanço b0 | avanço b1 | DP (b1) | CPU b0 | CPU b1 | ganho CPU | GPU b0 | GPU b1 | ganho GPU |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| email-eu 72 h | 133,0 G | 438,1 M | 9,2 M | 26,9 s | 0,52 s | 51,4× | 11,6 s | 0,28 s | 40,9× |
| higgs 72 h | 4,0 T | 16,4 G | 339,5 M | > 10 min | 15,8 s | > 38× | 6 min 30 s | 4,19 s | 93,1× |
| wiki-talk 72 h | 13,8 G | 321,7 M | 2,7 M | 3,63 s | 0,99 s | 3,68× | 1,74 s | 0,41 s | 4,20× |
| stackoverflow 24 h | 1,8 G | 114,0 M | 4,3 M | 6,26 s | 5,92 s | 1,06× | 2,02 s | 1,45 s | 1,39× |
| aml-hi-medium 720 h | 16,4 M | 3,7 M | 60,9 mil | 5,25 s | 5,25 s | 1,00× | 6,83 s | 6,10 s | 1,12× |
| bitcoinotc 1000 h | 49,4 G | 49,4 G | 0 | 17,9 s | 21,8 s | 0,82× | 9,48 s | 13,4 s | 0,71× |
| bitcoinalpha 3000 h | 117,7 G | 117,7 G | 0 | 38,6 s | 47,7 s | 0,81× | 18,8 s | 27,3 s | 0,69× |

- Nos dois bitcoins a DP nunca dispara (DP = 0, avanço igual): não há arestas paralelas entre o mesmo par de vértices, e o bundle só custa o agrupamento.

## 3. Poda R∞ ligada × desligada (bloco Q)

CPU: kdfs com 16 threads. GPU: tempo de contagem. Trabalho = arestas examinadas no avanço (DFS) e no reverso (BFS da R∞).

| Instância | avanço sem poda | avanço com poda | reverso | CPU sem poda | CPU com poda | GPU sem poda | GPU com poda |
|---|---:|---:|---:|---:|---:|---:|---:|
| wiki-talk 1 h (b1) | 3,1 M | 1,7 M | 1,7 M | 0,030 s | 0,133 s | 0,037 s | 0,043 s |
| wiki-talk 12 h (b1) | 27,1 M | 7,1 M | 10,1 M | 0,076 s | 0,171 s | 0,079 s | 0,084 s |
| bitcoinotc 500 h (b0) | 1,7 G | 73,7 M | 2,1 M | 1,22 s | 0,039 s | 0,820 s | 0,040 s |

## 4. Tamanho do balde da R∞ (bloco B)

O grupo é (s, balde de B segundos): a R∞ é calculada uma vez por grupo. Balde menor deixa a poda mais justa (menos avanço) e repete mais BFS reversas (mais reverso). CPU: kdfs com 16 threads. GPU: tempo de contagem. Em negrito, o melhor B de cada coluna.

### aml-hi-medium 720 h (b1)

| B | avanço | reverso | CPU 16t | GPU (contagem) |
|---|---:|---:|---:|---:|
| 1 min | 3,7 M | 19,7 G | 11,7 s | 13,8 s |
| 10 min | 3,7 M | 15,3 G | 9,29 s | 10,7 s |
| 1 h | 3,7 M | 8,7 G | 5,40 s | 6,12 s |
| 4 h | 3,7 M | 7,8 G | 4,93 s | 5,47 s |
| 1 dia | 3,7 M | 4,9 G | 3,14 s | 3,43 s |
| δ (720 h) | 3,7 M | 1,3 G | **0,71 s** | **0,98 s** |

Contra B = 1 h: CPU 7,58× mais rápida com B = δ (720 h); GPU 6,23× mais rápida com B = δ (720 h).

### wiki-talk 72 h (b1)

| B | avanço | reverso | CPU 16t | GPU (contagem) |
|---|---:|---:|---:|---:|
| 1 min | 319,3 M | 892,1 M | 2,14 s | 0,60 s |
| 10 min | 319,7 M | 615,3 M | 1,66 s | 0,49 s |
| 1 h | 321,7 M | 398,1 M | 1,22 s | 0,41 s |
| 4 h | 335,1 M | 273,8 M | 0,95 s | 0,34 s |
| 1 dia | 422,6 M | 187,4 M | **0,75 s** | **0,29 s** |
| δ (72 h) | 802,4 M | 277,0 M | 1,06 s | 0,46 s |

Contra B = 1 h: CPU 1,62× mais rápida com B = 1 dia; GPU 1,41× mais rápida com B = 1 dia.

### stackoverflow 24 h (b1)

| B | avanço | reverso | CPU 16t | GPU (contagem) |
|---|---:|---:|---:|---:|
| 1 min | 110,9 M | 1,6 G | 12,0 s | 2,30 s |
| 10 min | 111,1 M | 1,3 G | 10,5 s | 1,95 s |
| 1 h | 114,0 M | 805,4 M | 7,60 s | 1,45 s |
| 4 h | 127,6 M | 558,1 M | **6,12 s** | **1,18 s** |
| 1 dia = δ | 233,9 M | 661,3 M | 7,06 s | 1,57 s |

Contra B = 1 h: CPU 1,24× mais rápida com B = 4 h; GPU 1,23× mais rápida com B = 4 h.

### bitcoinotc 1000 h (b0)

| B | avanço | reverso | CPU 16t | GPU (contagem) |
|---|---:|---:|---:|---:|
| 1 min | 49,4 G | 8,0 M | 18,4 s | 9,48 s |
| 10 min | 49,4 G | 7,7 M | **18,4 s** | 9,45 s |
| 1 h | 49,4 G | 7,2 M | 18,4 s | **9,43 s** |
| 4 h | 49,4 G | 6,6 M | 18,5 s | 9,48 s |
| 1 dia | 49,9 G | 5,4 M | 18,7 s | 9,60 s |
| δ (1000 h) | 171,4 G | 2,3 M | 1 min 26 s | 47,1 s |

B = 1 h já está a menos de 2% do melhor nas duas colunas.

![Tamanho do balde](figuras/balde.svg)

## 5. GPU com as 16 CPUs (remedição, 18-gpu-16cpus)

Mesmas configurações dos blocos C, Q e B (só a GPU, B = 1 h), nas instâncias em que a cópia pesa. Medianas de todas as execuções da instância.

| Instância | execuções (antes / depois) | cópia, 1 núcleo | cópia, 16 CPUs | contagem, 1 núcleo | contagem, 16 CPUs |
|---|---:|---:|---:|---:|---:|
| aml-hi-medium 720 h | 13 / 13 | 0,703 s | 0,531 s | 6,12 s | 6,16 s |
| stackoverflow 12 h | 5 / 5 | 1,08 s | 0,583 s | 0,638 s | 0,643 s |
| stackoverflow 24 h | 9 / 9 | 1,08 s | 0,575 s | 1,45 s | 1,45 s |
| stackoverflow 36 h | 3 / 3 | 1,08 s | 0,582 s | 4,49 s | 4,51 s |
| stackoverflow 48 h | 1 / 1 | 1,08 s | 0,586 s | 14,6 s | 14,7 s |
| wiki-talk 1 h | 11 / 11 | 0,319 s | 0,262 s | 0,043 s | 0,043 s |
| wiki-talk 12 h | 11 / 11 | 0,319 s | 0,256 s | 0,084 s | 0,084 s |
| wiki-talk 24 h | 5 / 5 | 0,317 s | 0,263 s | 0,107 s | 0,108 s |
| wiki-talk 72 h | 13 / 13 | 0,322 s | 0,253 s | 0,414 s | 0,417 s |
