# Notas do apresentador — 15 min (810 s planejados, 90 s de folga)

O deck está no Google Slides (27 slides: 18 da fala, divisória e 8 de reserva). A história: o 2SCENT é a referência →
os ciclos e o tempo dele explodem com a janela → paralelizar o próprio 2SCENT na GPU não funciona, e os logs mostram
por quê → a nossa poda, feita para a GPU → algoritmo, CPU e GPU, sempre contra uma base justa. Regra para todos os
slides: leia o título como conclusão, diga o formato da curva e o porquê, aponte o número da frase de baixo. O que está
em vermelhão entre colchetes ("[em execução: ...]") ainda depende de experimento.

| # | Tempo | Acumulado |
|---|---|---|
| 1 | 20 s | 0:20 |
| 2 | 50 s | 1:10 |
| 3 | 45 s | 1:55 |
| 4 | 45 s | 2:40 |
| 5 | 55 s | 3:35 |
| 6 | 55 s | 4:30 |
| 7 | 45 s | 5:15 |
| 8 | 40 s | 5:55 |
| 9 | 45 s | 6:40 |
| 10 | 40 s | 7:20 |
| 11 | 55 s | 8:15 |
| 12 | 50 s | 9:05 |
| 13 | 40 s | 9:45 |
| 14 | 50 s | 10:35 |
| 15 | 40 s | 11:15 |
| 16 | 45 s | 12:00 |
| 17 | 40 s | 12:40 |
| 18 | 50 s | 13:30 |

## 1 — Capa: "Contando 10¹⁵ ciclos temporais na CPU e na GPU" (20 s)
"Contamos todos os ciclos temporais de um grafo, a mesma pergunta da IBM. No stackoverflow com janela de 72 horas são
3 × 10¹⁵ ciclos, e a nossa GPU conta em menos de 10 minutos."

## 2 — "A referência é o 2SCENT, o melhor sequencial" (50 s)
- Definição pelo desenho: primeira aresta s → v no tempo t0; cada aresta seguinte com tempo maior e até t0 + δ; sem
  repetir vértice; arestas paralelas contam separado.
- O 2SCENT (Kumar e Calders, VLDB 2018) é o sequencial de referência, e a IBM o implementa (-algo 9): uma busca em
  profundidade por aresta inicial, com a poda feita durante a busca (tempos de fechamento que a busca escreve e desfaz
  com um desbloqueio recursivo).
- Toda contagem nossa bate com a dele, o histograma inteiro.

## 3 — "Os ciclos e o tempo do 2SCENT explodem com a janela" (45 s)
- Esquerda: no stackoverflow, de 1,3 × 10⁷ ciclos (12 h) para 3,1 × 10¹⁵ (72 h).
- Direita: o 2SCENT no wiki-talk vai de 11,5 s (1 h) a 17 min (72 h); no stackoverflow, 24 h custam 2 h 19 min, e 12 h
  já passaram do limite de 30 min do bloco C.
- Bitcoinotc: dobrar a janela de 500 h para 1000 h leva de 3,8 s para 32 min. Transição: "precisamos paralelizar".

## 4 — "Na GPU, o 2SCENT perde até para a IBM na CPU" (45 s)
- "A primeira ideia foi levar o próprio 2SCENT para a GPU." O ibm_gpu.cu é um porte fiel da busca da IBM
  (cycles2scentBundled e unblock2scent), uma busca por thread, como o -algo 4 faz na CPU; 29.440 buscas ao mesmo tempo.
- Resultado: em 6 dos 7 grafos a RTX 4070 fica mais lenta que a IBM com 16 threads de CPU (higgs: 25 min 30 s contra
  1 min 31 s; bitcoinotc passa de 30 min). Só ganha no aml.

## 5 — "Cada busca escreve o seu estado e não se divide" (55 s)
- Esquerda: uma busca não se divide (o desbloqueio depende do caminho), então a mais longa é um piso para o tempo. Ela
  sozinha leva de 33% a 99,8% do tempo. No higgs, a GPU termina 128.635 buscas em 8 s e passa 25 min esperando uma só,
  com menos de 10% das vagas ocupadas. bitcoinotc (*) parou no limite de 30 min.
- Direita: o estado de cada busca (tempos de fechamento, listas de desbloqueio, duas pilhas) tem tamanho imprevisível.
  Quando estoura, a busca recomeça com 8× mais memória, e cabem menos buscas: no aml, 29.440 → 15.343 → 1.954 → 244.
- Os tempos vêm do resumo de cada passada no log (não é uma amostragem contínua). Transição: "por isso trocamos a poda".

## 6 — "A poda vira uma tabela que a busca só lê" (55 s)
- Exemplo do slide: de c não se volta a s (R∞ = nenhum), então a aresta 6 nem é olhada.
- Nós agrupamos as arestas iniciais por origem e por balde de 1 h; para cada grupo, uma BFS de trás para frente
  até estabilizar dá R∞(x), a última saída de x que ainda volta a s. A DFS só desce se t < R∞(w). É um limite otimista,
  então nunca corta ciclo.
- O contraste com o slide 5: ninguém escreve durante a busca, o estado é só a pilha, e uma busca longa pode ser dividida.

## 7 — "Arestas paralelas são contadas de uma vez" (45 s)
- "As paralelas a IBM também agrupa; usamos a mesma DP." Desenho: 3 tempos de u para v, 2 de v para s, 5 combinações
  crescentes contadas de uma vez.
- Gráfico: ganho isolado, mesmo binário com e sem: higgs passa de 10 min sem a conta; nos bitcoins não há paralelas e
  ela só custa 22%.

## 8 — "Uma máquina e uma régua para todas as comparações" (40 s)
- Uma máquina só: 7800X3D, 8 núcleos com 2 threads (CPU i e i+8 no mesmo núcleo), L3 de 96 MB; RTX 4070, 46 SMs.
- Speedup sempre sobre o melhor 1 thread (três programas que fazem o mesmo trabalho), nunca sobre o paralelo com
  1 thread, que é 3% a 12% mais lento. Da IBM, o melhor de três algoritmos.

## 9 — "Com 1 thread, já ganhamos da IBM por 1,3× a 182×" (45 s)
- Só com 1 thread: "isso é algoritmo, não paralelismo; é a nova base". Direita: onde o ganho é grande, a IBM faz 245×
  a 1569× mais passos; no aml é o contrário.
- O 2SCENT do stackoverflow teve 16 min com outro programa ao lado; descontando tudo, 161×.

## 10 — "Cada grafo gasta o tempo num lugar diferente" (40 s)
- E1, contador de ciclos (rdtsc) com 1 thread: no wiki-talk, no stackoverflow e no aml, 68% a 81% do tempo é a BFS que
  monta a tabela R∞; no bitcoinotc e no higgs, 99% ou mais é a busca. A leitura do arquivo pesa 19% no stackoverflow.
- A conta das paralelas aparece dentro da busca: ela foi medida por amostragem e, no higgs, a estimativa passava do
  tempo da própria busca; por isso não é separada.

## 11 — "Com 16 threads, a CPU fica 7,0 a 9,7 vezes mais rápida" (55 s)
- Um ponto para cada número de threads, de 1 a 16, contra o melhor 1 thread. Quase linear até 8 (E(8) de 0,82 a 0,90);
  joelho em 8, fim dos núcleos físicos; depois o SMT soma 6% a 42%. A legenda dá o valor com 16 threads.
- 9,7× com 8 núcleos não é superlinear: são 16 threads de hardware.
- Stackoverflow abaixo: a montagem dos 32 milhões de grupos é serial (1,07 s).

## 12 — "Dividir por grupo trava; dividir a própria busca resolve" (50 s)
- Um grupo por thread para em 3,49× no bitcoinotc: uma semente tem 22% do trabalho; T_máx/T_médio 3,21.
- Tarefas: quando uma thread fica ociosa, outra doa metade da subárvore; 1,01 e 9,66×, com 21 mil doações.
- E2, tempo ativo de cada thread no bitcoinotc: um grupo por vez, uma thread trabalha 49 s e a maioria 11 s; com
  tarefas, todas ~18 s. Direita: só as tarefas passam de 3,5× no bitcoinotc (9,6×) e de 5,3× no higgs (8,1×).

## 13 — "Só a fila é disputada, e pegar 16 por vez basta" (40 s)
- O único ponto disputado na CPU é o fetch_add da fila de grupos. Um grupo por vez: stackoverflow 7,9 s; 16 por vez:
  6,0 s. Nada falha nem é refeito.

## 14 — "Na GPU, cada warp faz uma busca, e as buscas longas são divididas" (50 s)
- Fila de grupos; cada vaga (bloco ou warp) faz a BFS reversa e a busca, 32 arestas por passo.
- Caixa vermelha, a resposta ao slide 5: um grupo que passa de 2¹⁵ passos ou de 100 ms vira tarefas que a GPU inteira
  divide. Isso só é possível porque a busca só lê a tabela.
- O modo é escolhido sozinho: no máximo 1,19× do melhor fixo. O prazo existe por causa do watchdog do vídeo.

## 15 — "Mais buscas ao mesmo tempo ajudam até a GPU lotar" (40 s)
- Fase 1 (E4a): o tempo cai quase na proporção das buscas simultâneas até ~512 (wiki-talk de 6,7 s para 0,35 s) e
  para; o stackoverflow não passa de ~450 por memória das tabelas; o aml (modo bloco) piora depois de 256.
- Fase 2 (E4b): com 1 a 8 blocos por SM (46 a 368), o bitcoinotc cai de 51,6 s para 9,9 s (5,2× para 8×).

## 16 — "A GPU ganha em 14 dos 16 grafos" (45 s)
- Contra o 2SCENT na GPU (slide 4), a nossa é 169× a 418× mais rápida nos grafos grandes.
- Contra a nossa CPU de 16 threads: ganha em 14 de 16 (1,25× a 3,92×); perde no collegemsg (custo fixo) e no aml.

## 17 — "O mesmo resultado em tudo, e um bug achado na IBM" (40 s)
- Histograma idêntico em todas as execuções e programas. Os testes acharam um bug na IBM (int de 32 bits) e um nosso.
- Mutantes: 5 erros de uma linha, todos pegos.

## 18 — "De 2 h 19 min para 2 segundos, e o que ainda pesa" (50 s)
- Stackoverflow: algoritmo 182× (pelo menos 161×), CPU mais 7,7×, GPU mais 2,9×.
- Ponta a ponta, a leitura do arquivo (11,2 s, 1 thread) vira o gargalo: 16 threads 7,7× → 3,3×.
- Fechamento: "o algoritmo decide o regime; o paralelismo vem depois. Próximos passos: leitura paralela e balde
  adaptativo."

## Perguntas prováveis → reserva
- Por que não o 2SCENT na GPU? → slides 4 e 5; reserva 26 (o que não funcionou).
- Arquitetura / por que satura → slides 8 e 11; Karp–Flatt → slide 23.
- Contra qual baseline / algoritmo × paralelismo → slides 8, 9, 18; slide 21 (três programas e três algoritmos da IBM).
- A IBM escala melhor? → slide 22. Comparou com a literatura? → slides 2 e 9; slide 27.
- Condição de parada / disputa → slide 24. Por que balde de 1 h? → slide 25.
- Tabela das 16 instâncias → slide 20. Outra máquina no GitHub: "nenhum número daqui vem dela".
