# Troquem (a), (b) e (c) por hub labeling

**Escolham a construção exata de índices de distância em grafos de mundo pequeno (hub labeling, PLL/PSL), com PSL em OpenMP, rodadas densas em CUDA e rótulos particionados em MPI, e deixem PC-stable discreto como reserva.** Nenhum tema satisfaz todos os critérios, mas estes dois são os únicos, entre 24 finalistas reavaliados na mesma escala, sem nenhuma nota ≤ 1. Hub labeling tem o melhor par de C1 e C3: [PLL não termina em 3 dias em 261 M de arestas, e em LJ não sai índice em 24 h em um núcleo](https://opus.lib.uts.edu.au/bitstream/10453/135233/4/Scaling%20Distance%20Labeling%20on%20Small-World%20Networks.pdf), e a auditoria não achou construção em GPU para grafos gerais. Os três candidatos atuais perdem. (b) é eliminado, porque [hpf resolve 966 M de arestas em 48 min (derivado)](https://arxiv.org/pdf/1507.01926) e o [ECL-MaxFlow](https://userweb.cs.txstate.edu/~mb92/papers/ipccc25a.pdf) já fez a versão em GPU. (a), na versão que cabe no hardware, [leva minutos no sequencial (gráfico)](https://arxiv.org/abs/2106.04727). (c) é o melhor dos três, mas [custa de 4,3 a 8,0 h, uma vez (derivado)](https://arxiv.org/pdf/1609.08723). O preço da escolha é real: a GPU pode perder da CPU multicore, LJ pode não terminar nem em paralelo nos PCs da dupla, e o [PLaNT](http://vldb.org/pvldb/vol13/p492-lakhotia.pdf) sustenta a objeção de que o problema é embaraçosamente paralelo. As notas são julgamento e nada foi medido nas máquinas de vocês. Rodem o PLL público em 1 thread nas noites de 6 e 7/11: se LJ e Pokec terminarem em menos de 3 h com o índice dentro da RAM de um PC, o tema morre e a dupla passa para PC-stable em 8/11.

**Como ler os números.** Sem marca: número lido na fonte citada. *(derivado)*: conta sobre números da fonte. *(estimativa)*: extrapolação sem medição. *(gráfico)*: lido de gráfico em escala log, com erro plausível de 30%. *(trecho)*: visto só em resumo ou trecho de busca, sem abrir o texto completo. Nada foi medido nos PCs da dupla. A RAM, a VRAM e a rede deles são desconhecidas, então todo "cabe em desktop" é condicional.

## 1. Lista ampla: 104 candidatos, e a maioria cai em C1 ou C3

Cada linha diz o critério que decide. "C1 não comprovado" significa que as notas não acharam número sequencial, não que o problema seja rápido.

### Grafos e cortes

- **Hub labeling exato (PLL/PSL):** passa C1 ([PLL não termina em 3 dias em 261 M de arestas](https://opus.lib.uts.edu.au/bitstream/10453/135233/4/Scaling%20Distance%20Labeling%20on%20Small-World%20Networks.pdf)) e C3 (GPU só em [redes viárias](https://vldb.org/pvldb/volumes/18/paper/A%20CPU-GPU%20Hybrid%20Labelling%20Algorithm%20for%20Massive%20Shortest%20Distance%20Queries%20on%20Road%20Networks)); C4 sob a objeção [PLaNT](http://vldb.org/pvldb/vol13/p492-lakhotia.pdf).
- **Ciclos temporais ou com limite de saltos:** passa C2 ([crime financeiro com baixa latência](https://arxiv.org/pdf/2402.08593)) e C4; C1 sem tabela por instância; C10 fraco.
- **Motivos temporais com 4 ou mais arestas:** C1 só em cerca de 600 M de arestas ([mais de 10 h em 64 threads](https://arxiv.org/pdf/2310.02800)); C3 fraco ([Everest](https://github.com/yichao-yuan-99/Everest)).
- **Motivos temporais de 3 arestas:** falha C1 ([menos de 3,5 h em 2 bilhões de arestas](https://arxiv.org/pdf/1612.09259)).
- **(c) Gomory-Hu paralelo:** passa C3 e C5; C1 fraco ([4,3 a 8,0 h em cerca de 1 bilhão de arestas, uma vez, derivado](https://arxiv.org/pdf/1609.08723)).
- **(b) Push-relabel em GPU:** falha C1 ([hpf em 2.905 s com 966 M de arestas](https://arxiv.org/pdf/1507.01926)); C3 e C5 fracos.
- **Fluxo máximo dinâmico em GPU:** C2 melhor que (b); C1 não demonstrado ([ganhos de 1,4 a 6,8 vezes](https://arxiv.org/pdf/2511.05895)).
- **Corte mínimo global exato:** C3 com lacuna larga em GPU; falha C1 ([menos de 2 s em um núcleo no caso citado](https://arxiv.org/pdf/1808.05458)).
- **Nucleus hierárquico:** passa C4 ([peeling e union-find concorrente](https://arxiv.org/pdf/2306.08623)); C2 e C6 fracos.
- **k-cliques:** passa C1 em k alto ([acima de 5 h em 1 thread](https://arxiv.org/pdf/2002.10047)); falha C2.
- **Bicliques (p,q):** passa C1 ([mais de 24 h](https://arxiv.org/pdf/2403.07858)); falha C2 e C10.
- **Pattern mining em GPU:** falha C3 ([G2Miner](https://arxiv.org/pdf/2112.09761)) e C6.
- **Transfer Patterns e ULTRA:** passa C2; falha C4 ([paralelização "trivial" por origem](https://arxiv.org/pdf/1906.04832)).
- **Arborescência mínima:** falha C1 ([tudo em 30 min nos melhores solvers, por inferência](https://arxiv.org/pdf/2208.02590)).
- **Densest subgraph:** falha C1 ([aproximado em 2,986 s em Friendster](https://arxiv.org/pdf/1906.00341)); exato não comprovado.
- **Contraction Hierarchies e PHAST:** falha C1 ([CH em 5 min na Europa Ocidental](https://arxiv.org/pdf/1504.05140)).
- **Particionamento de grafos e hipergrafos:** falha C3 ([Mt-KaHyPar](https://arxiv.org/pdf/2010.10272), [Jet](https://arxiv.org/pdf/2304.13194)) e C6.
- **Maximização de influência (IMM):** C1 em conflito entre notas (seção 3); C3 fraco ([cuRipples](https://par.nsf.gov/servlets/purl/10223280)).
- **Betweenness exata:** falha C3 ([cuGraph](https://docs.nvidia.com/cugraph/latest/graph_support/algorithms/)) e C5 (BFS repetida).
- **Componentes fortemente conexas:** falha C1 (algoritmo linear) e C3 ([ECL-SCC](https://github.com/burtscher/ECL-SCC)).
- **Reordenação (Gorder):** falha C1 ([5.665 s em 1,94 bilhão de arestas, uma vez](https://readingxtra.github.io/docs/cpu-graph/WeiSIGMOD2016.pdf)).
- **Coloração e MST:** falham C5 ([7 e 11 projetos na CMU](https://www.cs.cmu.edu/afs/cs/academic/class/15418-s26/www/projects.html)).
- **Clique máximo exato:** falha C9 e C10 pela definição do problema; números não buscados.
- **Compactação de de Bruijn:** C3 com lacuna larga em GPU; C5 fraco ([tarefa obrigatória no CS267](https://sites.google.com/lbl.gov/cs267-spr2025/hw-3)); C1 só com 16 threads ([12 h em 100 genomas, 93 simulados](https://www.biorxiv.org/content/10.1101/2021.12.14.472718v2.full.pdf)).
- **k caminhos simples mais curtos:** falha C1 ([SB\* serial em 291,3 s](https://yuede.github.io/files/23_SC_PeeK.pdf)).
- **Raio e centro exatos:** C1 parcial ([11.553 s em friendster com 16 núcleos e 32 amostras](https://drops.dagstuhl.de/entities/document/10.4230/LIPIcs.SEA.2025.17)); C2 e C4 fracos.
- **Spanner guloso exato:** passa C1 ([cerca de 5 dias em 10^6 pontos](https://arxiv.org/abs/2305.11312)); C2 fraco.
- **Visibilidade urbana:** passa C2; C4 e C5 fracos, por ser [BFS de todos para todos](https://arxiv.org/abs/2604.08374).
- **Steiner:** exato falha C9; heurística falha C1 ([Mehlhorn em 1,5 min](https://arxiv.org/abs/2205.14503)).
- **Biconectividade:** C1 não comprovado ([5,9× a 39× sobre Hopcroft-Tarjan, sem tempo absoluto lido](https://arxiv.org/abs/2301.01356)).

### Pesquisa operacional e combinatória

- **Fluxo multicommodity todos-os-pares (PDHG):** passa C2 ([ciclo de 5 min](https://arxiv.org/html/2210.13763v4)); C1 fraco; C3 fraco ([D-PDLP](https://arxiv.org/html/2601.07628v2)).
- **Atribuição de tráfego (Frank-Wolfe, B, TAPAS):** passa C7; C1 fraco ([15 h só com Frank-Wolfe, que não é o melhor, derivado](https://repositorio.bc.ufg.br/tede/bitstreams/bbc47b63-2719-407d-b8ed-16b688964e12/download)).
- **SDDP hidrotérmico:** passa C2; C3 médio, pois o trabalho fica no LP interno e já há [SDDP.jl](https://optimization-online.org/wp-content/uploads/2017/12/6388.pdf) e [Cobre](https://cobre-rs.github.io/cobre); C6 fraco.
- **Min-cost flow por cost-scaling em GPU:** passa C3 (lacuna larga); falha C1 ([pior tempo publicado de 2.558,97 s](https://egres.elte.hu/tr/egres-13-04.pdf)).
- **MAPF contínuo:** passa C2 ([1 s por passo](https://arxiv.org/html/2404.16162v1)); C1 só como latência.
- **Caminhos mínimos multiobjetivo exatos:** passa C4; C1 fraco ([muitas consultas estouram 5.400 s](https://opus4.kobv.de/opus4-zib/files/7971/main.pdf)); C9 parcial; C10 fraco.
- **p-mediana em grande escala:** falha C2; a fase 2 falha C9 ([branch-and-Benders-cut](https://ar5iv.labs.arxiv.org/html/2111.13405)).
- **Transporte ótimo exato:** passa C7; C1 não comprovado.
- **Atribuição linear:** falha C1 ([n = 20.000 em 13 s, n derivado](https://experts.illinois.edu/en/publications/gpu-accelerated-hungarian-algorithms-for-the-linear-assignment-pr/)) e C3 ([Hungarian no cuGraph](https://docs.nvidia.com/cugraph/latest/graph_support/algorithms/)).
- **Blossom em grafo geral:** falha C1 ([744.710 nós em 2,45 s](https://arxiv.org/pdf/2604.20351)) e C6.
- **b-matching e Suitor:** falha C1 ([2 bilhões de arestas em menos de 4 s com 16K processos, trecho](https://www.cs.purdue.edu/homes/apothen/Papers/bSuitor-SC16.pdf)).
- **Matching para pivotamento (HWPM, MC64):** passa C2; falha C1 em tempo ([135 s](https://ar5iv.labs.arxiv.org/html/1801.09809)).
- **Set Cover sem B&B:** falha C1; colide com o trabalho do colega.
- **VRP:** falha C1 ([1 milhão de clientes em 532 s](https://arxiv.org/pdf/2306.14205)) e C3 ([cuOpt](https://docs.nvidia.com/cuopt/user-guide/latest/introduction.html)).
- **Flow-shop e job-shop por B&B:** falha C9 e C10 ([Gmys](https://hal.archives-ouvertes.fr/hal-03079700)).
- **RCPSP:** falha C3 ([OptalCP](https://arxiv.org/pdf/2508.20056)), C9 e C10.
- **PDLP genérico:** falha C3 ([cuOpt](https://docs.nvidia.com/cuopt/user-guide/latest/introduction.html)) e C4.
- **LP de matching em escala extrema:** falha C3 ([DuaLip](https://github.com/linkedin/DuaLip)).
- **Mochila e corte:** falha C1 ([COMBO em segundos a minutos, trecho](https://arxiv.org/pdf/2604.05232)) e C5.
- **Emparelhamento estável:** falha C1 ([19,00 a 53,81 s no sequencial](https://xiaodongzhang1911.github.io/Zhang-papers/TR-25-4.pdf)).
- **Covering arrays (IPOG):** passa C6 e C7; C1 depende de CAgen ([49,8 h no ACTS, derivado](https://arxiv.org/abs/2303.05901)).

### Strings, programação dinâmica e estruturas de dados

- **McCaskill exato:** passa C4; C1 parcial ([mais de 3 h em 15.780 nt](https://arxiv.org/pdf/1912.13190)); C2 e C3 fracos ([`partition-cuda`](https://rna.urmc.rochester.edu/Text/partition-cuda.html)).
- **BWT via prefix-free parsing:** C1 fraco nos PCs; C3 fraco ([gpupfpbwt](https://arxiv.org/html/2610.33889)).
- **NFA em GPU:** passa C4 e C6; C1 só em autômatos difíceis ([0,02 a 0,16 MB/s no Hyperscan](https://getianao.github.io/papers/asplos24ngap.pdf)); C3 parcial.
- **Profile HMM:** C1 com valor estimado nos slides ([25 h](https://www.slideshare.net/slideshow/hpchmmerpptx/65297361)); C3 e C5 fracos.
- **Suffix array e LCP:** falha C1 ([T2T em 10 min](https://pmc.ncbi.nlm.nih.gov/articles/PMC11056320/)) e C3 ([libsais](https://github.com/IlyaGrebnov/libsais)).
- **LZ77 exata:** falha C1 ([653 s em 1 GB](https://jshun.csail.mit.edu/lempelZiv.pdf)).
- **Wavelet tree:** falha C1 ([624 s em 10^10 caracteres](https://ar5iv.labs.arxiv.org/html/1702.07578)).
- **Contagem de k-mers:** falha C3 e C5 ([vizinha da tarefa do CS267](https://sites.google.com/lbl.gov/cs267-spr2023/hw-3)).
- **Hash perfeito mínimo:** falha C1 ([291,5 s com SIMD em 1 thread](https://arxiv.org/pdf/2212.09562)) e C3 ([GpuRecSplit](https://github.com/ByteHamster/GpuRecSplit)).
- **Distância de edição em árvores:** passa C4; falha C1 ([cerca de 1 s por par de 1000 nós, estimativa](https://www.vldb.org/pvldb/vol17/p1683-fan.pdf)).
- **CYK e Inside-Outside:** C1 não comprovado ([só speedups](https://pure.uos.ac.kr/en/publications/efficient-parallel-cky-parsing-on-gpus/)).
- **MSA e POA:** falha C3 ([TWILIGHT](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12261412/)) e C5 (vizinho de Smith-Waterman).
- **MultiQueues:** falha C1 ([estrutura medida em vazão, sem tarefa de horas](https://arxiv.org/pdf/2107.01350)).
- **Tabela hash em GPU:** falha C1 e C3 ([WarpCore](https://arxiv.org/pdf/2009.07914)).
- **PD pelo algoritmo cordon:** C1 não comprovado ([tempos só em figura](https://arxiv.org/html/2404.16314v2)).
- **PD em decomposição em árvore:** falha C3 ([GPUSAT3](https://drops.dagstuhl.de/entities/document/10.4230/LIPIcs.CP.2021.24)) e C10.
- **RePair paralelo:** C1 por memória ([11,93 GB pedem 99,88 GB de RAM](https://drops.dagstuhl.de/storage/00lipics/lipics-vol369-cpm2026/LIPIcs.CPM.2026.5/LIPIcs.CPM.2026.5.pdf)); C2 fraco.
- **Curva de hit-rate LRU exata:** passa C4; C1 fraco ([1 h 24 no melhor sequencial, 13,2 h na árvore clássica](https://etwest.github.io/assets/papers/2023_Increment_and_Freeze.pdf)).

### Mineração de dados e ML

- **(a) HAC exato em rodadas RAC sobre matriz:** passa C5 a C7; C1 e C2 fracos ([35 s a 2 min em 100 mil pontos, gráfico](https://arxiv.org/abs/2106.04727)).
- **HAC exato sem matriz:** passa C1 ([mais de 15 h em 10 M de pontos](https://arxiv.org/abs/2106.04727)); falha C2 e C6.
- **HAC aproximado em grafo:** falha C3 ([TeraHAC](https://arxiv.org/abs/2308.03578)).
- **Neighbor-joining exato:** passa C7; C1 fraco ([3,6 a 6,5 h em 64 mil sequências, derivado](https://pmc.ncbi.nlm.nih.gov/articles/PMC10491953/)); C4 com ressalva.
- **PC-stable discreto:** passa C1 ([17,5 h em Link](https://arxiv.org/abs/2212.04259)) e C7; C3 médio ([GPUCSL](https://github.com/hpi-epic/gpucsl)).
- **PC gaussiano:** falha C3 ([cuPC em 4,09 s contra 41.668 s](https://arxiv.org/abs/1812.08491)).
- **FCI:** C1 não comprovado ([sem número](https://arxiv.org/abs/1812.08491)).
- **CP esparso (MTTKRP):** C1 não comprovado; C3 quase coberto ([GenTen](https://raw.githubusercontent.com/sandialabs/GenTen/HEAD/README.md)).
- **LDA por Gibbs:** C1 só derivado ([cerca de 112 h](https://arxiv.org/abs/1610.02496)); C2 e C7 fracos.
- **Persistência de Vietoris-Rips:** falha C1 ([248,72 s](https://arxiv.org/abs/2003.07989)) e C10.
- **Passeios e node2vec:** falha C1 ([até cerca de 22 min no sequencial otimizado, derivado](https://arxiv.org/abs/2107.11983)) e C3 ([cuGraph](https://docs.rapids.ai/api/cugraph/stable/api_docs/cugraph/sampling/)).
- **Density peaks exato:** falha C1 ([12,80 s em 30 núcleos](https://arxiv.org/abs/2305.11335)).
- **EMST e HDBSCAN:** falha C1 ([até 7.487,95 s em 1 thread](https://arxiv.org/abs/2104.01126)) e C3 ([cuML](https://docs.nvidia.com/cuml/latest/api/)).
- **Matrix profile:** passa C1 ([4,2 dias em 2 M de pontos, trecho](https://sambuz.com/doc/matrix-profile-xiv-scaling-time-series-motif-discovery-ppt-presentation-694763)); falha C3 ([SCAMP](https://www.cs.ucr.edu/~eamonn/SCAMP-camera-ready-final1.pdf)).
- **DTW em todos os pares:** falha C3 ([cuDTW++, trecho](https://dx.doi.org/10.1007/978-3-030-57675-2_37)), C4 e C5.
- **Gromov-Wasserstein:** falha C1 a C5 em parte ([183 s em 4000 × 5000, número do autor do TorchGW](https://pypi.org/project/torchgw/)).
- **SHAP:** falha C3 e C4 ([GPUTreeShap](https://arxiv.org/abs/2010.13972)); o exato falha C10.
- **Subgrafos frequentes:** falha C3 ([G2Miner](https://arxiv.org/abs/2112.09761)), C5 e C10.
- **Estrutura exata de rede bayesiana:** falha C10 ([33 variáveis no topo, trecho](https://arxiv.org/abs/1408.1664)).
- **Layout de pangenoma:** C1 ([mais de 2,5 h em 32 núcleos](https://arxiv.org/abs/2409.00876)); C3 e C4 fracos.

### Verificação, análise de programas e jogos

- **CFR vetorial em GPU:** passa C2 e C4; C1 fraco; C3 fraco ([Kim e Sandholm](https://arxiv.org/html/2605.14277)).
- **Retrógrada com regras variáveis (Morris):** C1 ([1,5 a 9 dias, threads incertas](https://ar5iv.labs.arxiv.org/html/1408.0032)); C2 e C10 fracos.
- **Tablebase de xadrez com regras fixas:** falha C2, pois [as tabelas são públicas](https://www.chessprogramming.org/Syzygy_Bases).
- **Sound value iteration em GPU:** passa C3; C1 não comprovado ([quase todos os experimentos abaixo de 4 GB](https://arxiv.org/pdf/1804.05001)).
- **MDP geral (iteração de política inexata):** C1 não comprovado ([madupite](https://arxiv.org/html/2507.22538)); C4 e C5 fracos (SpMV).
- **Datalog em GPU:** falha C1 no que cabe ([232,99 s no Soufflé com 32 núcleos em fecho transitivo](https://arxiv.org/html/2311.02206v2)); C3 fraco.
- **CFL-reachability:** falha C1 ([425 s em 1 thread no GraCFL, o pior caso da tabela](https://csc.lsu.edu/~ufarooq/assets/pdf/GraCFL.pdf)).
- **Bisimulação:** falha C1 ([cerca de 8 min no maior VLTS, ordem de grandeza](https://awijs.win.tue.nl/articles/mlognbbisim-tacas20.pdf)).
- **Busca explícita de estados:** falha C5 (é BFS) e C10 ([GPUexplore](https://www.frontiersin.org/articles/10.3389/fhpcp.2024.1285349)).
- **Pacotes de BDD:** falha C1 ([T1 de minutos](https://www.tvandijk.nl/pdf/thesis.pdf)) e C3.
- **Jogos de paridade:** falha C1 ([PAR2 total de 566 s](https://www.tvandijk.nl/pdf/2024rrrr_oink.pdf)).
- **Belief propagation relaxado:** falha C1 ([1,30 a 4,62 min](https://arxiv.org/pdf/2002.11505)).
- **Block Wiedemann:** passa C1 ([4,5 a 65 dias em GPUs](https://arxiv.org/pdf/1402.3661)); C2 e C8 fracos.
- **Eliminação estruturada:** falha C3 ([já no CADO-NFS, trecho](https://journals.flvc.org/mathcryptology/article/view/126033)).
- **Otimização lógica de AIG:** C1 não comprovado; C3 fraco ([CULS](https://github.com/cuhk-eda/CULS)).

## 2. Os sete melhores, com todos os campos do brief

A ordem segue o ranking da seção 3. Só os dois primeiros não têm nota 1 ou menor em nenhum critério. Os outros cinco têm ao menos uma falha declarada, e cada ficha diz qual é.

### 2.1 Hub labeling exato em grafos de mundo pequeno (recomendado)

**Descrição do problema.** Pré-calcular rótulos 2-hop para responder, em microssegundos, a distância exata entre dois vértices em redes sociais e web sem pesos. O recorte sem pesos evita o [Bellman-Ford podado](https://ieee-hpec.org/2019/2019Program/program_htm_files/158PID5488559.pdf), que aproximaria o tema de Delta-Stepping, já usado na turma.

**Melhor sequencial e complexidade.** PLL, [O(wm log n + w²n log²n) em função da treewidth w](https://arxiv.org/pdf/1304.4661). [PSL gera os mesmos rótulos em D rodadas, em O(δ²m) em um núcleo](https://opus.lib.uts.edu.au/bitstream/10453/135233/4/Scaling%20Distance%20Labeling%20on%20Small-World%20Networks.pdf). [BVC-PLL com SIMD é mais de 2 vezes mais rápido que o PLL original no sequencial](https://arxiv.org/pdf/1906.12018), então a linha de base honesta é PLL com SIMD, não o código de 2014.

**Evidência do custo.**

| Instância (n, m) | Número | Memória | Natureza | Hardware e fonte |
|---|---|---|---|---|
| SINA (58,7 M; 261 M) | PLL não termina em 3 dias | não lida | limite publicado, sem peso | Xeon 2,1 GHz, 384 GB; [PSL](https://opus.lib.uts.edu.au/bitstream/10453/135233/4/Scaling%20Distance%20Labeling%20on%20Small-World%20Networks.pdf) |
| LJ (5,4 M; 79 M) | sem índice em 24 h em 1 núcleo; só em 45 núcleos | só em figura | limite publicado, sem peso | idem |
| Hollywood (1,1 M; 114 M) | PLL 15.164 s (4,2 h, derivado) | 12 GB | fonte, sem peso | Xeon X5670, 48 GB; [PLL](https://arxiv.org/pdf/1304.4661) |
| Indochina (7,4 M; 194 M) | PLL 6.068 s (1,7 h, derivado) | 22 GB | fonte, sem peso | idem |
| Flickr (1,8 M; 23 M) | PLL 866 s | 4,0 GB | fonte; só serve de teste | idem |
| Pokec (1,6 M; 30,6 M) | seqPLL não termina em 2 h; GLL 3.917 s em 72 threads; 22 a 52 h sequencial (derivado, com speedup de 20 suposto) | 77,6 GB em 16 nós | pesos aleatórios | 2 Xeon E5-2695 v4, 1 TB; [GLL](https://arxiv.org/pdf/1907.00140) |
| LiveJournal (4,8 M; 69 M) | GLL não termina em 2 h em 72 threads; DGLL abaixo de 40 min em 64 nós | mais de 100 GB | pesos aleatórios | 64 nós de 64 GB; [GLL](https://arxiv.org/pdf/1907.00140) |

Duas ressalvas pesam. **O argumento de memória acima de 100 GB só tem número com pesos aleatórios, que são artificiais.** O tamanho do índice sem peso em LJ, Pokec e SINA aparece só em figura do PSL e não foi lido, então no recorte escolhido o C1 se apoia no tempo. **Há um conflito no grafo Actor:** [Dong dá 2.464 s com 64 threads](https://ieee-hpec.org/2019/2019Program/program_htm_files/158PID5488559.pdf), [GLL dá 112 a 142 s com 72 threads](https://arxiv.org/pdf/1907.00140), uma diferença de cerca de 20 vezes, e Dong descreve Actor com 1,6 M de nós na introdução e 382.219 na Tabela II. Por isso o "mais de 24 h em Actor" não entra como evidência.

**O que paralelizar.**
- OpenMP: rodadas PSL com buffers por thread e work stealing, porque [a maior parte do trabalho está nas primeiras árvores](https://ieee-hpec.org/2019/2019Program/program_htm_files/158PID5488559.pdf); SIMD em lote no estilo [BVC-PLL](https://arxiv.org/pdf/1906.12018).
- CUDA: rodadas iniciais densas em GPU e finais na CPU, com ponto de troca como o [switch point de Dong](https://ieee-hpec.org/2019/2019Program/program_htm_files/158PID5488559.pdf). É proposta das notas: não há implementação para esse caso.
- MPI: rótulos particionados entre PCs em superpassos, como no [DGLL](https://arxiv.org/pdf/1907.00140), com a memória somada como argumento.

**Desafios não triviais.** Rótulos de tamanho variável em GPU; interseção de listas ordenadas; rótulos redundantes que [dominam a memória na troca entre nós](https://arxiv.org/pdf/1907.00140); VRAM menor que o índice. Em redes viárias o paralelo [piora: FLA leva 99 s em Dijkstra e 273 a 1.968 s com 64 threads](https://ieee-hpec.org/2019/2019Program/program_htm_files/158PID5488559.pdf), então o escopo fica em mundo pequeno.

**Bibliotecas e lacuna.** cuGraph e Gunrock não listam o problema, segundo a auditoria. Em CPU há [PLL](https://github.com/iwiwi/pruned-landmark-labeling) (93 estrelas, último commit em 2014), PSL, GLL e DGLL, além de [Jin, Peng et al.: mesmos resultados do sequencial, até 15,68× de 1 para 20 threads, e MPI em 16 nós](https://www.cs.wm.edu/~bren/Scholarship/2.Peer-Reviewed-Conferences/14.ICS20-Peng.pdf). Em GPU, só [G2H, para estradas](https://vldb.org/pvldb/volumes/18/paper/A%20CPU-GPU%20Hybrid%20Labelling%20Algorithm%20for%20Massive%20Shortest%20Distance%20Queries%20on%20Road%20Networks), e [ParallelHL, que constrói a partir de CH e só mede consulta em GPU](https://raw.githubusercontent.com/janossowski/ParallelHL/HEAD/README.md). **A lacuna é PLL exato em GPU em mundo pequeno.** Duas buscas específicas não a encontraram, o que não prova ausência. Sem a parte de GPU, o projeto repete CPU e MPI já publicados.

**Dados e instâncias públicas.** [SNAP e KONECT](https://arxiv.org/pdf/1907.00140). Escada: Flickr para teste, Hollywood para medir, Pokec ou LJ como alvo.

**Validação.** [Rótulos do PSL iguais aos do PLL](https://opus.lib.uts.edu.au/bitstream/10453/135233/4/Scaling%20Distance%20Labeling%20on%20Small-World%20Networks.pdf) na mesma ordem, por igualdade exata; distâncias contra BFS em pares aleatórios.

**Versão mínima e extensões.** Semana 1: PLL de referência, PSL sem peso em OpenMP e validador, em Flickr e Hollywood. Extensões: CUDA nas rodadas densas com roofline, MPI com rótulos particionados, SIMD em lote, redução de índice com [PSL+ e PSL\*](https://opus.lib.uts.edu.au/bitstream/10453/135233/4/Scaling%20Distance%20Labeling%20on%20Small-World%20Networks.pdf).

**Objeção mais forte: "é trivial, o próprio PLaNT se diz embaraçosamente paralelo".** [PLaNT usa essa descrição](http://vldb.org/pvldb/vol13/p492-lakhotia.pdf). A leitura da auditoria é que ele troca poda por rótulos redundantes em parte do caminho, e **isso ainda precisa ser confirmado no artigo**. Se confirmado, a resposta é que memória é o limite nos PCs da dupla, então a versão sem poda não é a que cabe, e o PLL com poda tem [dependência real da ordem das raízes](https://ieee-hpec.org/2019/2019Program/program_htm_files/158PID5488559.pdf). A segunda objeção, "é BFS", tem resposta parecida: é BFS podada com interseção de rótulos, e o difícil é ordem e memória. A objeção "roda uma vez" é respondida na seção 4.

**Risco: médio.** A GPU pode não vencer a CPU multicore, e LJ pode não terminar nem em paralelo nos PCs da dupla.

**Frase de apresentação.** "Tornar possível um índice de distâncias exatas em microssegundos para grafos em que o algoritmo sequencial não termina em dias."

### 2.2 PC-stable para dados discretos (reserva)

**Descrição do problema.** Aprender o esqueleto de uma rede bayesiana por testes de independência condicional, nível a nível, sendo que [a remoção de uma aresta não afeta os outros testes do nível](https://arxiv.org/abs/1812.08491), o que torna a saída independente da ordem.

**Melhor sequencial e complexidade.** [Fast-BNS-seq](https://arxiv.org/abs/2212.04259), com testes agrupados por par de extremos e layout amigável a cache. O custo é exponencial no grau no pior caso e controlado pelo nível máximo.

**Evidência do custo.** [Fast-BNS, Tabela III](https://arxiv.org/abs/2212.04259), 5000 amostras, 2 Xeon Platinum 8167M de 26 núcleos a 2 GHz, 768 GB. **Link (724 nós): 62,9 mil s (17,5 h) no melhor sequencial**, mais de 2 dias no bnlearn sequencial, 4.349 s com até 32 threads. **Diabetes (413 nós): 23,3 mil s (6,5 h)**, 113 mil s no bnlearn, 1.203 s com até 32 threads. Munin3: 8.081 s e 751 s. Os dados de Link ocupam 3,6 MB (derivado, sem contar conjuntos separadores), então é a instância de muitas horas que menos depende da RAM desconhecida da dupla. A memória de pico não foi publicada.

**O que paralelizar.**
- OpenMP: pool dinâmico por aresta, testes agrupados, parada antecipada com sinalização entre threads, instantâneo da adjacência por nível.
- CUDA: lote de testes por nível, contagem da tabela de contingência e G² em lote.
- MPI: mestre e trabalhadores ou roubo de trabalho entre PCs, união das arestas removidas ao fim do nível, distribuição conforme o PC tenha GPU.

**Desafios não triviais.** O custo cresce combinatorialmente com o grau, e a parada antecipada torna o trabalho imprevisível. [No nível de teste, o tempo cai mais de 20% sobre o nível de aresta e mais de 3 vezes em Diabetes e Link; paralelizar por amostra é o pior caso](https://arxiv.org/abs/2212.04259). A tabela de contingência limita a memória da GPU, e ler a adjacência antes das remoções do nível é questão de consistência.

**Bibliotecas e lacuna.** [GPUCSL](https://github.com/hpi-epic/gpucsl) tem PC-stable discreto com qui-quadrado de Pearson em uma GPU; o multi-GPU é experimental e só gaussiano (43 estrelas, último commit em 2022). A [tese de Hagedorn cita até 54,3× sobre CPU paralela em discretos (trecho)](https://publishup.uni-potsdam.de/files/59758/hagedorn_diss.pdf). **A lacuna é o caso discreto em várias GPUs e em MPI heterogêneo.** O tempo do GPUCSL em Link não é conhecido, e sem ele não se sabe quanto sobra para ganhar.

**Dados e instâncias públicas.** [Redes do bnlearn](https://www.bnlearn.com/bnrepository/), com amostras geradas; código de referência em [FastBN](https://github.com/jjiantong/FastBN).

**Validação.** Dado teste, α, ordem e amostras, o esqueleto deve ser igual ao de Fast-BNS ou bnlearn. Também há distância estrutural de Hamming contra a rede verdadeira e GPUCSL como linha de base.

**Versão mínima e extensões.** Semana 1: esqueleto em OpenMP com G² em Alarm e Munin1, igual ao bnlearn. Extensões: níveis 0 a 2 em CUDA em Munin2 e Munin3, MPI heterogêneo em Diabetes e Link, roofline da contagem.

**Objeção mais forte: "por que não usar o GPUCSL?".** Ele cobre Pearson em uma GPU, e o projeto ataca G² com distribuição, medindo contra ele. A resposta só funciona com pelo menos dois nós úteis, e o ganho sobre uma GPU pode ser pequeno. "Dentro de um nível é embaraçoso" também procede em parte, por isso C4 fica em 2.

**Risco: médio.** O risco é C3, não a implementação.

**Frase de apresentação.** "Levar a descoberta causal em dados discretos, que leva 17,5 h no melhor código sequencial, para minutos, distribuindo testes muito desbalanceados entre CPUs e GPUs, com esqueleto verificável por igualdade." ([tempo](https://arxiv.org/abs/2212.04259))

### 2.3 Enumeração de ciclos temporais

**Descrição do problema.** Listar todos os ciclos simples dentro de uma janela temporal, em ordem temporal ou com no máximo k arestas.

**Melhor sequencial e complexidade.** [Johnson e Read-Tarjan, O(n + e + ec), com c ciclos; 2SCENT é o estado da arte temporal, de thread única](https://arxiv.org/pdf/2301.01068).

**Evidência do custo.** Não há tabela de tempos absolutos por instância. O publicado: [execuções cortadas em 24 h com 1.024 threads ou 6 h com 480 threads; speedup de 435 a 470 vezes](https://arxiv.org/pdf/2301.01068); [em MS (313 mil nós, 26 M de arestas), ciclos simples não terminam em 12 h mesmo com δ = 1 s](https://arxiv.org/pdf/2202.09685). Cada 2 min em 1.024 threads equivalem a cerca de 15 h sequenciais (derivado). wiki-talk, AML-Data e stackoverflow têm [até 48 M de arestas](https://arxiv.org/pdf/2301.01068) e devem caber em RAM de desktop (inferência).

**O que paralelizar.**
- OpenMP: núcleo do tema, com tarefas finas, work stealing e [copy-on-steal](https://arxiv.org/pdf/2202.09685).
- CUDA: só com limite de saltos e pilha de profundidade fixa, sem artigo de referência.
- MPI: janelas temporais sobrepostas entre PCs, que ajudam só em parte.

**Desafios não triviais.** [Conjuntos bloqueados de Johnson entre threads; granularidade grossa não escala](https://arxiv.org/pdf/2202.09685); pré-processamento [estritamente sequencial do 2SCENT](https://arxiv.org/pdf/2301.01068).

**Bibliotecas e lacuna.** [Código da IBM em CPU](https://github.com/IBM/parallel-cycle-enumeration), arquivado desde 2022. [`simple_cycles` entrou no `main` do cuGraph, sem estar na v26.10.00, com limite de comprimento pensado para "não maiores que 10"](https://raw.githubusercontent.com/rapidsai/cugraph/HEAD/cpp/include/cugraph/algorithms.hpp), o que **cobre justamente o caminho de GPU que `grafos.md` propunha**. Sobram ciclos longos e temporais em GPU, sem desenho conhecido.

**Dados e instâncias públicas.** [AML-Data da IBM](https://github.com/IBM/AML-Data) e [grafos do SNAP](https://arxiv.org/pdf/2301.01068).

**Validação.** Mesma contagem do código de referência; ciclos únicos e válidos.

**Versão mínima e extensões.** Semana 1: Johnson temporal grosso em OpenMP em wiki-talk. Extensões: tarefas finas, GPU em k pequeno, MPI por janelas.

**Objeção mais forte: "é exponencial, speedup não adianta".** O uso real fixa janela e saltos pelo domínio de antilavagem, e o objetivo é [latência](https://arxiv.org/pdf/2402.08593), não crescer n.

**Risco: alto.** Sem referência em GPU, com o caminho de saltos limitados já no cuGraph, e o eixo é OpenMP, contra a preferência do professor.

**Frase de apresentação.** "Detectar anéis de lavagem de dinheiro em milhões de transações, onde o algoritmo sequencial não termina em 24 horas." ([limite publicado](https://arxiv.org/pdf/2301.01068))

### 2.4 Spanner guloso exato em pontos geométricos

**Descrição do problema.** Construir o grafo esparso que preserva distâncias com fator t, examinando pares em ordem crescente.

**Melhor sequencial e complexidade.** Greedy com [O(n² log² n) em espaço linear](https://arxiv.org/abs/1306.4919); na prática, Bucketing.

**Evidência do custo.** [Bucketing leva cerca de 5 dias e 5,8 GB em 10^6 pontos, t = 1,1, em i9-12900K com 32 GB](https://arxiv.org/abs/2305.11312). **É o único número de dias em máquina de desktop.** Há um conflito em 128 mil pontos: [cerca de 100 min](https://arxiv.org/abs/2305.11312) contra [cerca de 3 h](https://drops.dagstuhl.de/entities/document/10.4230/LIPIcs.SoCG.2026.53). [Θ-Greedy, que não é o guloso exato, leva 124 a 239 min com 1 thread e 65 a 108 min com 4](https://drops.dagstuhl.de/entities/document/10.4230/LIPIcs.SoCG.2026.53), com lightness de 9,9 a 11,7, o que reduz a necessidade do exato.

**O que paralelizar.**
- OpenMP: lotes especulativos de testes de caminho.
- CUDA: Dijkstra limitado em lote (proposta minha, sem referência nas notas).
- MPI: partição espacial dos pares (proposta minha, sem referência nas notas).

**Desafios não triviais.** Cada aresta depende das anteriores, e testes especulativos são invalidados por arestas novas.

**Bibliotecas e lacuna.** [FSS](https://github.com/ghoshanirban/FSS), [Θ-Greedy](https://doi.org/10.5281/zenodo.19238942) e [teoria paralela, sem experimentos](https://arxiv.org/abs/2304.08892). Sem biblioteca de GPU encontrada, mas a auditoria não cobriu este tema.

**Dados e instâncias públicas.** [burma, monalisa, usa, europe](https://drops.dagstuhl.de/entities/document/10.4230/LIPIcs.SoCG.2026.53).

**Validação.** Estiramento máximo no limite de t, e igualdade com o guloso sequencial em desempate fixo (inferência).

**Versão mínima e extensões.** Semana 1: greedy com Dijkstra limitado em 10^4 a 10^5 pontos e lotes em OpenMP. Extensões: GPU e 10^6 pontos.

**Objeção mais forte: "quem precisa disso?".** Os artigos citam aplicações sem usuário concreto, e o Θ-Greedy basta para a maioria. Não há boa resposta, e por isso C2 fica em 1.

**Risco: médio.** Técnico aceitável, defesa fraca na segunda pergunta do monitor.

**Frase de apresentação.** "Atacar em paralelo o spanner guloso exato, que leva cerca de 5 dias em um milhão de pontos num desktop." ([tempo](https://arxiv.org/abs/2305.11312))

### 2.5 RePair paralelo

**Descrição do problema.** Compressão por gramática, substituindo repetidamente o par de símbolos mais frequente, em coleções muito repetitivas.

**Melhor sequencial e complexidade.** RePair, [O(n) esperado, com constante de espaço alta](https://www.biorxiv.org/content/10.1101/2024.07.11.603142.full.pdf).

**Evidência do custo.** [RLZ-RePair, EPYC 75F3, uma thread: 400 mil genomas SARS-CoV-2 (11,93 GB) pedem 99,88 GB e 3.875 s, cerca de 8,4 bytes por caractere (derivado); 512 sequências de chr19 passam de 24 h, provavelmente por thrashing](https://drops.dagstuhl.de/storage/00lipics/lipics-vol369-cpm2026/LIPIcs.CPM.2026.5/LIPIcs.CPM.2026.5.pdf). [LCG, 3 TiB de RAM: 1,89 MB/s em COVID (267,4 GB) e 2,21 MB/s em KERNEL (54,4 GB)](https://arxiv.org/abs/2411.12439), ou 39,3 h e 6,8 h (derivado). **O C1 é de memória e condicional:** num PC de 64 GB aqueles 11,93 GB não caberiam, mas numa máquina com mais de 100 GB rodam em cerca de 1 h (derivado).

**O que paralelizar.**
- OpenMP: por rodada, contagem em tabelas locais, lote de pares sem conflito, substituição em blocos, compactação por prefixo.
- CUDA: contagem por ordenação e run-length, seleção do lote, compactação.
- MPI: texto em blocos com símbolos de fronteira, dicionário global, top-k por redução coletiva.

**Desafios não triviais.** Frequências mudam a cada troca; sobreposição como em "aaa"; fronteiras de blocos; qualidade contra tamanho do lote.

**Bibliotecas e lacuna.** [BigRePair](https://gitlab.com/manzai/bigrepair) (gramática 20% maior), [Re²Pair](https://github.com/jkim210/Recursive-RePair) (70% maior) ([comparação](https://drops.dagstuhl.de/storage/00lipics/lipics-vol369-cpm2026/LIPIcs.CPM.2026.5/LIPIcs.CPM.2026.5.pdf)), [RLZ-RePair](https://github.com/rvarki/RLZ-RePair) e [Parallel Re-pair com 7,9 a 10,4× em 32 processadores](https://sigport.org/node/6237). Sem GPU encontrada, indício fraco, e a auditoria não cobriu este tema. Lacuna: núcleo em GPU e medição do compromisso entre velocidade e tamanho.

**Dados e instâncias públicas.** [Pizza&Chili, corpus repetitivo](https://pizzachili.dcc.uchile.cl/repcorpus.html).

**Validação.** Descompressão byte a byte e tamanho da gramática contra o [RePair de referência](https://users.dcc.uchile.cl/~gnavarro/software/repair.tgz).

**Versão mínima e extensões.** Semana 1: RePair em lotes com OpenMP em 1 GB, e descompressor. Extensões: GPU, MPI, 12 GB, curva de qualidade contra lote.

**Objeção mais forte: "comprime uma vez, e zstd basta".** Em COVID, [RePair chega a 778,62× e zstd a 344,99×](https://arxiv.org/abs/2411.12439), e as coleções crescem. Mas o "uma vez" procede, por isso C2 fica em 1. A versão em lotes também deixa de ser o RePair exato.

**Risco: médio.** A versão em lotes muda a saída, e a defesa de C2 é fraca.

**Frase de apresentação.** "RePair gera as menores gramáticas, mas um arquivo público de 12 GB pede 100 GB de RAM; o projeto paraleliza seu núcleo e mede o compromisso entre velocidade e tamanho." ([memória](https://drops.dagstuhl.de/storage/00lipics/lipics-vol369-cpm2026/LIPIcs.CPM.2026.5/LIPIcs.CPM.2026.5.pdf))

### 2.6 Mineração de motivos temporais com 4 ou mais arestas

**Descrição do problema.** Contar ou enumerar as ocorrências de um padrão temporal direcionado dentro de uma janela δ.

**Melhor sequencial e complexidade.** [Mackey et al.: pior caso O(|E_G|^|E_M|), estimado O(|E_G|·k^(|E_M|−1))](https://arxiv.org/pdf/1801.08098).

**Evidência do custo.** [Everest, Tabela 2](https://arxiv.org/pdf/2310.02800), com 64 threads em 2 Xeon 8380: reddit-reply (646 M), M6 acima de 10 h; ethereum (629 M), M6 acima de 1 dia e M12 em 32.813 s. Stackoverflow em δ = 1 dia leva 12,6 s, ou no máximo cerca de 13 min sequenciais (derivado). O sequencial de reddit-reply passaria de 190 h (estimativa), e os dados ocupariam cerca de 13 GB (estimativa). **Há um conflito de leitura:** a [auditoria cita 18,6 h em ethereum M6](https://arxiv.org/pdf/2310.02800) sem dizer a coluna; o valor coincide com os 67.099 s da baseline de GPU em `grafos.md`, não com a CPU.

**O que paralelizar.**
- OpenMP: raízes por aresta com escalonamento dinâmico.
- CUDA: pilha explícita por thread, [work stealing dentro do warp](https://arxiv.org/pdf/2310.02800).
- MPI: partição das arestas raiz por tempo, com sobreposição de δ.

**Desafios não triviais.** [GPU ingênua perde: a CPU supera a baseline de GPU em 2,3 vezes em M5](https://arxiv.org/pdf/2310.02800). O estado por thread é O(|V|).

**Bibliotecas e lacuna.** [Everest](https://github.com/yichao-yuan-99/Everest) faz enumeração exata com 62,1× e 19× e multi-GPU quase linear, em A40 de 48 GB. **A auditoria avalia a lacuna como fraca:** o particionamento evita comunicação entre GPUs, então a extensão MPI tende a ser quase trivial, o que também reduz C4.

**Dados e instâncias públicas.** [wiki-talk e stackoverflow no SNAP, reddit-reply de Liu et al.](https://arxiv.org/pdf/2310.02800).

**Validação.** Mesma contagem da referência; 3 arestas contra [Paranjape](https://arxiv.org/pdf/1612.09259).

**Versão mínima e extensões.** Semana 1: Mackey sequencial e OpenMP em wiki-talk e stackoverflow, variando δ. Extensões: CUDA, roubo de trabalho, MPI.

**Objeção mais forte: "por que não usar o Everest?".** Porque as instâncias grandes usaram [GPU de 48 GB](https://arxiv.org/pdf/2310.02800). É replicação com adaptação, não novidade, e convém dizer isso.

**Risco: alto.** A lacuna é estreita, e [a GPU exigiu várias otimizações não triviais](https://arxiv.org/pdf/2310.02800).

**Frase de apresentação.** "Encontrar padrões temporais de fraude e ameaça em centenas de milhões de eventos, em 2 a 3 PCs comuns."

### 2.7 Função de partição de McCaskill exata em RNA longo

**Descrição do problema.** Calcular a função de partição e as probabilidades de pareamento de um RNA, sem a poda heurística do LinearPartition.

**Melhor sequencial e complexidade.** RNAfold, [O(n³) em tempo e O(n²) em espaço](https://arxiv.org/pdf/1912.13190).

**Evidência do custo.** [Em i9-7920X com 64 GB: 71 s em 2.968 nt; mais de 3 h em 15.780 nt no RNAfold; 2,5 dias em 32.753 nt no CONTRAfold](https://arxiv.org/pdf/1912.13190), que usa outro modelo. O RNAfold falha por overflow em 19.071 nt, então os 20,4 h em 30.000 nt (derivado) são hipotéticos. Dados de 2020, não remedidos. A VRAM em precisão simples seria cerca de 4,5 GB em 15.780 nt (estimativa).

**O que paralelizar.**
- OpenMP: diagonal por diagonal, [como o GTfold](https://davidbader.net/publication/2009-mbhh/).
- CUDA: por diagonal, com núcleos para hairpin, loops internos e multiloop, e etapa Outside.
- MPI: blocos do triângulo com troca de fronteiras, como extensão.

**Desafios não triviais.** [Overflow, com logaritmos e `log1p`](https://pmc.ncbi.nlm.nih.gov/articles/PMC4175106/); [memória como gargalo em GPU](https://pmc.ncbi.nlm.nih.gov/articles/PMC12064173/); modelo de energia e etapa Outside.

**Bibliotecas e lacuna.** [`partition-cuda` no RNAstructure implementa um subconjunto da funcionalidade](https://rna.urmc.rochester.edu/Text/partition-cuda.html), com [fator próximo de 60](https://almob.biomedcentral.com/articles/10.1186/1748-7188-8-29); [`partition-smp` é a versão OpenMP](https://rna.urmc.rochester.edu/Text/partition.html); [LinearPartition aproxima em tempo linear](https://raw.githubusercontent.com/LinearFold/LinearPartition/HEAD/README.md). **A auditoria avalia a lacuna como média a fraca:** funcionalidade completa, precisão e sequências longas.

**Dados e instâncias públicas.** [ArchiveII e RNAcentral](https://arxiv.org/pdf/1912.13190).

**Validação.** RNAfold `-p`; enumeração em n pequeno; propriedades básicas das probabilidades.

**Versão mínima e extensões.** Semana 1: modelo simplificado em OpenMP e CUDA, validado por enumeração. Extensões: Turner 2004, Outside, roofline, N grande, MPI.

**Objeção mais forte: "o LinearPartition faz em 1,3 min e ainda correlaciona melhor".** [O número procede](https://arxiv.org/pdf/1912.13190). A resposta é que o exato serve de referência para medir o erro da aproximação, o que enfraquece C2. O uso repetido citado, em [design de mRNA, vai só até 1.250 nt](https://pmc.ncbi.nlm.nih.gov/articles/PMC12064173/). O uso em genomas virais não foi verificado, porque a busca foi recusada pelo filtro da ferramenta.

**Risco: médio.** O modelo de energia e a etapa Outside são a maior parte do custo.

**Frase de apresentação.** "Calcular exatamente o ensemble de estruturas de RNAs longos, onde a referência leva de horas a dias e a matriz estoura a memória e a precisão da GPU."

## 3. Notas de 0 a 3: só dois temas chegam sem nota baixa

**As notas são julgamento meu, não medição.** Refiz todas na mesma escala, porque cada nota de pesquisa usou regras e pesos próprios e a maioria pontuou antes de a auditoria terminar. A auditoria governa C3 e a lista de disciplinas governa C5.

| Crit. | 3 | 2 | 1 | 0 |
|---|---|---|---|---|
| C1 | Melhor código, número de fonte, instância pública que a dupla pode rodar: cerca de 10 h ou mais (leitura minha de "muitas horas"), ou limite de tempo publicado acima disso | Idem, com ressalva: tempo só paralelo, sem tabela, threads incertas, memória condicional, ou aproximação que reduz a necessidade | Forma fraca: algumas horas uma vez, horas só em código lento, ou em máquina ou instância que a dupla não usa | Minutos no melhor código, ou nenhum número: **elimina** |
| C2 | Repetição ou latência documentada em fonte | Usuário claro, frequência não documentada | Usuário fraco, ou "roda uma vez" se aplica | Sem usuário |
| C3 | Auditoria não achou GPU para o problema, e a lacuna é utilizável | Sem biblioteca madura, com GPU de pesquisa parcial ou CPU forte; lacuna nomeável. **Tema não auditado fica em no máximo 2** | GPU recente já cobre o caso de uma GPU; sobra multi-GPU ou nicho | Biblioteca ou solver resolve melhor |
| C4 | Dependências reais ou limite de precisão, sem variante embaraçosa publicada | Irregular, mas com tarefas independentes dentro da fase, ou com variante embaraçosa conhecida | Quase embaraçoso | Embaraçoso |
| C5 | 0 na amostra | 0 com vizinho próximo, 1 caso isolado, ou tema não contado na amostra | Vários casos ou precedente exato recente | Clássico do brief ou tarefa obrigatória do mesmo problema |
| C6 | Núcleo curto, referência pública, mínimo claro em 7 dias | Viável, com parte cara | Só com corte forte de escopo | Inviável |
| C7 | Igualdade exata ou certificado, com dados públicos | Limites ou comparação estatística | Fraca | Nenhuma |
| C8 | Algoritmos ou PO | Mineração, ML, jogos | Fora das preferências | Física ou quântica |
| C9 | Sem B&B | Backtracking ou poda que lembra limite | Tem fase de B&B | B&B exato |
| C10 | Polinomial e controlável | Exponencial em parâmetro limitado pelo domínio | Saída ou espaço exponencial, com janela ou tamanho como controle | Exponencial sem controle |

**Regra do ranking, que evita que a soma esconda vetos:** C1 = 0 elimina, seja qual for o total. C1 = 1 fica abaixo de todo tema com C1 ≥ 2. Acima disso vêm primeiro os temas sem nenhuma nota ≤ 1. Dentro de cada faixa, ordeno pela soma e depois por menos notas ≤ 1.

| # | Candidato | C1 | C2 | C3 | C4 | C5 | C6 | C7 | C8 | C9 | C10 | Soma | Situação |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | **Hub labeling exato** | 3 | 2 | 3 | 2 | 2 | 2 | 3 | 3 | 3 | 3 | 26 | **Recomendado** |
| 2 | **PC-stable discreto** | 3 | 2 | 2 | 2 | 3 | 3 | 3 | 2 | 3 | 2 | 25 | **Reserva** |
| 3 | Ciclos temporais | 2 | 3 | 2 | 3 | 3 | 2 | 3 | 3 | 2 | 1 | 24 | Falha em preferência (C10) |
| 4 | Spanner guloso exato | 2 | 1 | 2 | 3 | 2 | 2 | 3 | 3 | 3 | 3 | 24 | C2 fraco |
| 5 | RePair paralelo | 2 | 1 | 2 | 3 | 2 | 2 | 3 | 3 | 3 | 3 | 24 | C2 fraco |
| 6 | Motivos temporais | 2 | 2 | 1 | 2 | 3 | 2 | 3 | 3 | 3 | 3 | 24 | C3 fraco |
| 7 | McCaskill exato | 2 | 1 | 1 | 3 | 3 | 2 | 3 | 3 | 3 | 3 | 24 | C2 e C3 fracos |
| 8 | Retrógrada (Morris) | 2 | 1 | 2 | 2 | 3 | 2 | 3 | 3 | 3 | 1 | 22 | C2 e C10 fracos |
| 9 | IMM | 2 | 2 | 1 | 2 | 2 | 2 | 2 | 2 | 3 | 3 | 21 | C3 fraco |
| 10 | LRU exato | 1 | 2 | 2 | 3 | 2 | 2 | 3 | 3 | 3 | 3 | 24 | C1 fraco |
| 11 | Neighbor-joining exato | 1 | 2 | 2 | 2 | 3 | 3 | 3 | 2 | 3 | 3 | 24 | C1 fraco |
| 12 | **(c) Gomory-Hu** | 1 | 1 | 3 | 2 | 3 | 2 | 3 | 3 | 3 | 3 | 24 | C1 e C2 fracos |
| 13 | CFR vetorial | 1 | 3 | 1 | 3 | 3 | 2 | 3 | 2 | 3 | 3 | 24 | C1 e C3 fracos |
| 14 | Multicommodity | 1 | 3 | 1 | 2 | 2 | 3 | 3 | 3 | 3 | 3 | 24 | C1 e C3 fracos |
| 15 | Atribuição de tráfego | 1 | 2 | 2 | 2 | 2 | 2 | 3 | 3 | 3 | 3 | 23 | C1 fraco |
| 16 | Covering arrays | 1 | 2 | 2 | 2 | 2 | 3 | 3 | 3 | 3 | 2 | 23 | C1 fraco |
| 17 | **(a) HAC exato em rodadas RAC** | 1 | 1 | 2 | 2 | 3 | 3 | 3 | 2 | 3 | 3 | 23 | C1 e C2 fracos |
| 18 | NFA em GPU | 1 | 1 | 1 | 3 | 2 | 3 | 3 | 3 | 3 | 3 | 23 | C1, C2 e C3 fracos |
| 19 | SDDP hidrotérmico | 1 | 3 | 2 | 2 | 3 | 1 | 2 | 3 | 3 | 2 | 22 | C1 e C6 fracos |
| 20 | BWT via PFP | 1 | 2 | 1 | 3 | 2 | 1 | 3 | 3 | 3 | 3 | 22 | C1, C3 e C6 fracos |
| 21 | Caminhos multiobjetivo | 1 | 2 | 2 | 3 | 2 | 2 | 3 | 3 | 2 | 1 | 21 | C1 e C10 fracos |
| E | Sound value iteration | **0** | 2 | 3 | 2 | 2 | 3 | 3 | 3 | 3 | 3 | 24 | **Eliminado por C1** até haver número |
| E | Min-cost flow por cost-scaling | **0** | 2 | 3 | 3 | 2 | 2 | 3 | 3 | 3 | 3 | 24 | **Eliminado por C1** |
| E | **(b) Push-relabel em GPU** | **0** | 1 | 1 | 3 | 1 | 3 | 3 | 3 | 3 | 3 | 21 | **Eliminado por C1** |

A soma sozinha engana: os dois temas eliminados com 24 pontos somam tanto quanto o 3º lugar. A diferença de 1 ponto entre os dois primeiros é ruído, e a escolha entre eles se decide pela natureza da fraqueza (seção 4).

### Onde as notas de pesquisa divergiam, e o que decidi

**C3, pela auditoria.** Onde ela é mais nova que a nota de área, ela vale:
- Hub labeling sobe de 2 para 3: a auditoria não achou construção em GPU para grafos gerais. A objeção PLaNT reduz C4 de 3 para 2, e não C3.
- (c) sobe de 2 para 3: OrderedCuts é sequencial, então pesa em C1, não em C3.
- (b) fica em 1, agora por causa do ECL-MaxFlow. O [WBPR, que `grafos.md` sugeria como base, ocasionalmente dá valores errados](https://userweb.cs.txstate.edu/~mb92/papers/ipccc25a.pdf), segundo os autores do ECL-MaxFlow.
- PC-stable sobe de 1 para 2, com o veredito "médio" da auditoria.
- BWT via PFP cai para 1: [gpupfpbwt, de 24/10/2026, faz o estágio final em GPU, com 2108 MiB de entrada em RTX 3090, 1,8× o limite de libcubwt](https://arxiv.org/html/2610.33889), o que derruba a lacuna de `strings_pd_estruturas.md`. O código no Codeberg não foi aberto.
- McCaskill cai para 1, com [`partition-cuda`](https://rna.urmc.rochester.edu/Text/partition-cuda.html) e [`partition-smp`](https://rna.urmc.rochester.edu/Text/partition.html) confirmados.
- CFR cai para 1: [Kim e Sandholm relatam até cerca de 18.889× e 3.413× sobre OpenSpiel em Python e C++, em RTX 4090](https://arxiv.org/html/2605.14277). **Dois códigos têm quase o mesmo nome e não devem ser confundidos:** o [GPUCFR de janrvdolf](https://github.com/janrvdolf/gpucfr), trabalho de disciplina lido pela auditoria, e o [GPU-CFR de lbn187](https://arxiv.org/pdf/2609.11923), de setembro de 2026, lido em `verificacao_jogos_analise.md`. Ambos usam árvore expandida. A lacuna "forma vetorial em CUDA nativo" não foi conferida contra [DEEPFOLD, com 415 estrelas](https://raw.githubusercontent.com/a9876543245/DEEPFOLD-SOLVER/HEAD/README.md), nem contra [TexasSolver GPU](https://bupticybee.github.io/texassolver_gpu_page).
- Everest fica em 1, e C4 cai para 2, porque a [extensão MPI quase não tem comunicação](https://arxiv.org/pdf/2310.02800).
- NJ cai de 3 para 2 por [HEPTAGON](https://github.com/icicl/heptagon) e [nj-gpu](https://github.com/exdjamm/nj-gpu), cuja exatidão não foi verificada. A retrógrada cai de 3 para 2 por [dois repositórios recentes em GPU](https://raw.githubusercontent.com/varunanand2006/ChessBot/HEAD/README.md).
- A lacuna de SDDP em GPU é larga na auditoria, mas depende de LP interno, então fica em 2.
- Multicommodity fica em 1 pelo [D-PDLP, que distribui LP genérico em até 8 GPUs, com família MCF](https://arxiv.org/html/2601.07628v2): [mcf_2500_100_500, 253,75 M de não zeros, em 2.943 s com 1 H100 e 504 s com 8](https://arxiv.org/html/2601.07628v2). cuOpt não foi testado nesse problema.

**C5, pela lista de disciplinas.** A amostra são [691 títulos de CMU](https://www.cs.cmu.edu/afs/cs/academic/class/15418-s26/www/projects.html) e mais 72 de outras disciplinas, e **todo zero é relativo a ela**. [Fluxo tem 10 projetos em CMU, 3 só em s25](https://www.cs.cmu.edu/afs/cs/academic/class/15418-s25/www/projects.html), incluindo [push-relabel em GPU com "up to 20x speedup"](https://achstar.github.io/max-flow-gpu/), então (b) fica em 1. De Bruijn é [tarefa obrigatória em Berkeley](https://sites.google.com/lbl.gov/cs267-spr2025/hw-3). Hub labeling tem 0 títulos, mas fica em 2 por ser internamente BFS podada. RePair, LRU, spanner, covering arrays, multiobjetivo, multicommodity e atribuição de tráfego não estão entre os leads contados, então ficam em no máximo 2. LRU também é vizinho de "simulador de cache", com [29 projetos e forte alta recente](https://www.cs.cmu.edu/afs/cs/academic/class/15418-s26/www/projects.html), o que é inferência minha. Dizer o que os avaliadores "já viram demais" também é inferência a partir de frequência: nenhum professor afirma isso nas fontes.

**C1, pelo melhor código.** Vários números altos das notas vinham de código lento:
- LRU: [13,2 h é a árvore clássica; o melhor sequencial leva 1 h 24 em 10^10 requisições sintéticas](https://etwest.github.io/assets/papers/2023_Increment_and_Freeze.pdf) (nota de 2 para 1).
- CFL-reachability: [POCR dava 3,9 h em 8 núcleos](https://faculty.cc.gatech.edu/~qzhang414/papers/OOPSLA_2022_yuxiang.pdf), mas [GraCFL leva no máximo 425 s em 1 thread](https://csc.lsu.edu/~ufarooq/assets/pdf/GraCFL.pdf) (reprovado). As duas notas divergiam, e fico com o código mais recente.
- IMM: `grafos.md` dá C1 = 1 e `mineracao_ml.md` dá 3. [IMMopt leva 9.027,50 s em com-Orkut e 3.954,59 s em soc-LiveJournal1; IMMseq, com 28.024,56 s (7,8 h, derivado), é o código lento](https://par.nsf.gov/servlets/purl/10223280). A [memória do Ripples em LiveJournal, com ε = 0,5, é 163,7 GB](https://arxiv.org/abs/2208.00613). Fico com 2: poucas horas, com argumento de memória.
- CFR: [flop simples em 44,4 s com 6 threads](https://github.com/b-inary/wasm-postflop), até cerca de 4,4 min em 1 thread (derivado). As horas vêm de [LiteEFG em Libratus, 3,85 h por 1.000 iterações](https://arxiv.org/pdf/2609.11923) (derivado), que é código genérico. Os relatos de pôquer são secundários e divergem de 1 a 256 GB.
- NJ: [3,6 a 6,5 h](https://pmc.ncbi.nlm.nih.gov/articles/PMC10491953/) (derivado) são "algumas horas"; as 29 h em 128 mil sequências são estimativa.
- Cost-scaling: o [maior tempo publicado é 2.558,97 s](https://egres.elte.hu/tr/egres-13-04.pdf); as 16,5 h em GOTO-8 são estimativa em família sintética.
- Sound value iteration: [sem instância pública de horas](https://arxiv.org/pdf/1804.05001), e [16 de 96 instâncias sem memória em 12 GB no Storm](https://ar5iv.labs.arxiv.org/html/2002.07080) podem vir da construção do modelo. Pela regra, nota 0 até alguém medir.
- SDDP: [NEWAVE Híbrido, de 7 h para 2 h segundo a CPAMP e cerca de 12 h segundo as empresas](https://abraceel.com.br/wp-content/uploads/post/2023/07/Contribuicao-Abraceel-Alteracoes-nos-Modelos-para-2024-CP-MME-151.pdf), é conflito declarado pela própria fonte, em execução paralela. O modelo de 4 regiões dá [2,1 a 2,4 h no MSPPy](https://optimization-online.org/wp-content/uploads/2019/05/7199.pdf) (derivado).

**Multicommodity tem conflito de solvers, não de leitura.** [Teal relata 5,5 h com Gurobi em ASN (16 threads)](https://arxiv.org/html/2210.13763v4), e [GATE diz cerca de 350 s em WAN de O(1000) nós, em EPYC de 128 núcleos](https://arxiv.org/pdf/2605.01748). [PDMCF chega a 24,3 h (derivado) só em n = 10.000 sintético, em 26 vCPUs, sem tempo de 1 thread](https://arxiv.org/html/2501.17996v2), e [MOSEK a 4,7 h (derivado) em n = 1.000](https://arxiv.org/html/2501.17996v2). Topologia, objetivo, versão e hardware diferem, e as fontes não permitem atribuir a diferença a um fator. Como [WANs de produção são O(1000)](https://arxiv.org/pdf/2605.01748), a justificativa real é latência, ou seja, C2. C1 fica em 1.

**Caminhos multiobjetivo em C2: fico com 2.** `pesquisa_operacional.md` dá 1 e `varredura_conferencias_desafios.md` dá 3. A primeira cita um usuário nomeado, a Lufthansa Systems, mas [essas instâncias foram fáceis](https://opus4.kobv.de/opus4-zib/files/7971/main.pdf). A segunda invoca roteamento repetido e replanejamento marítimo, sem fonte de frequência; o grafo marítimo [TMP2 custa 8.368 s no sequencial](https://cag-uconn.github.io/pubs/mpmos-ics26.pdf), e [consultas aleatórias levam 9,88 a 40,58 s](https://arxiv.org/abs/2609.11944). Nota 3 exigiria repetição documentada, que não há. Nota 1 ignoraria que roteamento é consulta repetida por natureza e que há um caso marítimo caro. A decisão não muda nada: C1 e C10 já o rebaixam.

**(a) tem um conflito em C3.** A auditoria diz que o único código sério de ligação média em GPU é a [variante Mahalanobis](https://d3s.mff.cuni.cz/publications/smelko_gpuaccelerated_2021/), mas `mineracao_ml.md` lista [GPU-UPGMA, com cerca de 95× (trecho)](https://www.cs.nthu.edu.tw/~ychung/Journal/2015-CCPE.pdf), e [MGUPGMA, com 3 a 7× (trecho)](https://pure.lib.cgu.edu.tw/en/publications/mgupgma-a-fast-upgma-algorithm-with-multiple-graphics-processing-/). A auditoria não os examinou. Por isso (a) fica em 2, não em 3.

### Veredito honesto sobre (a), (b) e (c)

**(b) está eliminado.** O melhor sequencial não é push-relabel: [hpf leva 2.905 s (48 min, derivado) em delaunay_28, com 966 M de arestas, e hi_pr, 21.564 s](https://arxiv.org/pdf/1507.01926); [HPF leva 520 s em instância de 1 bilhão de arcos](https://arxiv.org/pdf/2202.00418). Comparar com hi_pr seria a armadilha. A versão em uma GPU já existe: [ECL-MaxFlow, BSD-3, de novembro de 2025, é em média 5,75× mais rápido que a GPU anterior e 5,08× que o melhor código CPU, e termina o par mais lento de uk-2002 em menos de 3 min, em GPUs de 24 e 40 GB](https://userweb.cs.txstate.edu/~mb92/papers/ipccc25a.pdf). E [CMU já teve o tema exato em s25](https://achstar.github.io/max-flow-gpu/). Só sobram MPI + GPU e capacidades de 64 bits, e o relabel global, sendo BFS no grafo inteiro, sofre com rede lenta (inferência da auditoria).

**(a) não resiste na forma proposta: a versão viável não é necessária, e a necessária não é viável.** O plano de vocês é exatamente a linha de base do ParChain, ["a naive parallel C++ NNC implementation that uses a distance matrix and merges all R-NNs in each round"](https://arxiv.org/abs/2106.04727). Em 100 mil pontos 10-D, [esse código leva cerca de 600, 65 e 19 s com 1, 12 e 48h threads, fastcluster cerca de 120 s e ParChain cerca de 35 s em 1 thread (gráfico)](https://arxiv.org/abs/2106.04727). Ou seja, um único thread de ParChain vence o plano com 12 threads. Com 8 a 24 GB de GPU cabem de 63 mil a 109 mil pontos (derivado), o que dá [de cerca de 3 a 10 min no sequencial em 100-D (gráfico)](https://arxiv.org/abs/2206.11654). O C1 só passa [sem matriz, em 10 M de pontos, com mais de 15 h](https://arxiv.org/abs/2106.04727), o que exige k-d tree em GPU e compete com ParChain. C2 também é fraco: o dendrograma se calcula uma vez e o corte é barato, e [ParHAC com ε = 0,1 teve ARI 14,4% melhor que o exato do SciPy](https://arxiv.org/abs/2206.11654). A lacuna em C3 é real, pois [cuML v26.10.00 só aceita `single`](https://raw.githubusercontent.com/rapidsai/cuml/v26.10.00/python/cuml/cuml/cluster/agglomerative.pyx), mas lacuna sem necessidade não sustenta o tema.

**(c) é o melhor dos três e ainda assim não deve seguir, salvo se um teste barato o desmentir.** Tem a melhor posição em C3 ([nenhum código em GPU encontrado](https://deinfo.uepg.br/~jcohen/parallel-cuttree.html)) e 0 na amostra de C5. Mas [A5 leva 8,0 h em it-2004, 4,3 h em twitter-2010 e 5,0 h em arabic-2005 (derivados), em Xeon X5650, com 3,8 GB de grafo e 0,3 GB de árvore em it-2004](https://arxiv.org/pdf/1609.08723), o que é literalmente "algumas horas, uma vez". [OrderedCuts faz pla85900 em 1,47 s, contra 2.219 s de gus, e é mais rápido em 16 de 18 famílias](https://arxiv.org/pdf/2208.02000), então um paralelo clássico pode perder de um notebook com OC. [Cohen chama Gusfield de "um loop simples"](https://deinfo.uepg.br/~jcohen/parallel-cuttree.html), o que pesa em C4, e a GPU combina mal com muitos fluxos pequenos (inferência). O caso ponderado grande não foi medido por ninguém: rodem OC em um grafo ponderado com dezenas de milhões de arestas, e se terminar em menos de 1 hora o tema acaba.

### Temas fortes nas notas de origem que ficaram fora dos sete

| Tema | Posição na nota de origem | O que o derruba aqui |
|---|---|---|
| LRU exato | 1º na varredura | C1: o melhor sequencial leva 1 h 24. A lacuna é real: [Parallel-IAF ficou como trabalho futuro](https://etwest.github.io/assets/papers/2023_Increment_and_Freeze.pdf) |
| Neighbor-joining | 1º em mineração | C1: algumas horas, derivado; [em 32 threads, cerca de 1,1 h](https://pmc.ncbi.nlm.nih.gov/articles/PMC10491953/) (derivado) |
| CFR vetorial | 1º em verificação | C1 e C3, acima |
| Multicommodity | 1º em PO | C1 e C3, acima |
| BWT via PFP | 2º em strings | C3 e C1: [human100 exige 83 a 788 GB](https://arxiv.org/html/2409.00613v2), e nos PCs sobram [2,8 a 5,3 h com 68 a 84 GB](https://pmc.ncbi.nlm.nih.gov/articles/PMC6534911) |
| Sound value iteration | C3 forte na auditoria | C1 sem número |

## 4. Recomendação: hub labeling exato, com PC-stable discreto como reserva

**O tema é a construção exata de índices 2-hop em grafos de mundo pequeno sem pesos.** Três razões decidem contra PC-stable, que está a 1 ponto. Primeiro, a natureza da lacuna: em hub labeling ela é direta, enquanto a de PC-stable só existe com dois nós úteis e depende de um tempo do GPUCSL que ninguém mediu. Segundo, a área: grafos e estruturas de dados são a primeira preferência do brief, e PC-stable é a segunda. Terceiro, as perguntas do monitor: o índice é consultado depois de pronto, então o custo não é só o de "rodar uma vez". PC-stable vence em dois pontos que importam, e a dupla deve pesá-los: tem a instância de muitas horas que menos depende do hardware, e o C1 pode ser demonstrado em Link dentro do prazo. Se a dupla valorizar C6 acima de C3 e C8, a troca é defensável. O desenho também atende à preferência do professor por GPU ou MPI: a GPU ataca as rodadas densas, o MPI soma memória entre os PCs, e o OpenMP com work stealing e SIMD dá a linha de base.

### Nenhum tema satisfaz todos os critérios, porque três pares entram em conflito

**C1 contra C3.** Onde há muitas horas no melhor código, já apareceu ferramenta: [PC gaussiano cai de 41.668 s para 4,09 s no cuPC](https://arxiv.org/abs/1812.08491), e [matrix profile tem SCAMP em GPU](https://www.cs.ucr.edu/~eamonn/SCAMP-camera-ready-final1.pdf). Onde não há biblioteca, o sequencial costuma levar minutos: [cost-scaling chega a 2.558,97 s](https://egres.elte.hu/tr/egres-13-04.pdf), [Blossom VI faz 744.710 nós em 2,45 s](https://arxiv.org/pdf/2604.20351), e [OrderedCuts faz pla85900 em 1,47 s](https://arxiv.org/pdf/2208.02000).

**C1 contra C6 e o hardware.** Algoritmo quase linear só leva horas em instância que não cabe nos PCs: [human100 custa de 8,3 a 51,7 h com 83 a 788 GB](https://arxiv.org/html/2409.00613v2). E MPI entre poucos PCs ajuda pouco: [o método baseado em PFP precisa de 96 núcleos para igualar a memória compartilhada em um nó de 48](https://publikationen.bibliothek.kit.edu/1000196810), e [DCX foi testado em rede de 100 Gbit/s](https://arxiv.org/html/2412.10160v1). Hub labeling sente isso diretamente: [Hollywood já tem índice de 12 GB](https://arxiv.org/pdf/1304.4661), o que pode exceder a VRAM.

**C1 contra C10.** Onde uma instância pequena ainda leva muitas horas, o crescimento costuma ser exponencial: [bicliques com p = q = 8 passam de 24 h](https://arxiv.org/pdf/2403.07858), [caminhos multiobjetivo com 10 objetivos passam de 12 h na própria GPU](https://cag-uconn.github.io/pubs/mpmos-ics26.pdf), e [em retrógrada 1000× rende menos de 2 peças (derivado)](https://www.chessprogramming.org/Syzygy_Bases). PC-stable também paga isso, no grau.

### O que hub labeling sacrifica

- **C1 demonstrado em tamanho real.** O speedup será medido provavelmente em Hollywood e Pokec. [Hollywood leva 4,2 h (derivado)](https://arxiv.org/pdf/1304.4661), e isso sozinho não sustenta o tema. As instâncias de muitas horas ficam como evidência da literatura e como medição parcial, com corte por tempo.
- **C4 pleno.** Há variante publicada que se diz embaraçosa.
- **C5 pleno.** O zero vale só para a amostra, e por dentro é BFS podada, vizinha de um clássico proibido.
- **C2 documentado.** Não há fonte com a frequência de reconstrução do índice.
- **C6 com folga.** Não há referência em GPU, e o resultado pode ser negativo. Sem GPU, o projeto repete CPU e MPI já publicados, e C3 cai.

### Medição de go/no-go: decidir até 8/11

Tudo roda nas máquinas reais, nas noites de 6 e 7/11. Os limiares de 3 h e 12 h são de decisão, não dados de literatura: 3 h vem do intervalo de 2 a 3 h de `grafos.md`, e 12 h é escolha minha, por caber em uma noite.

| Medição | Como | Limiar |
|---|---|---|
| Inventário | RAM, VRAM, núcleos e ping-pong MPI entre os PCs | Sem RAM para o [índice de 12 GB de Hollywood](https://arxiv.org/pdf/1304.4661), só Flickr roda, e o tema morre. VRAM abaixo de 12 GB não mata: o CUDA fica nas rodadas iniciais. Sem rede com fio, MPI vira extensão |
| Calibração | [PLL público](https://github.com/iwiwi/pruned-landmark-labeling) em 1 thread em Flickr | Comparar com [866 s e 4,0 GB](https://arxiv.org/pdf/1304.4661) dá o fator da máquina |
| **Decisiva** | PLL em 1 thread em Hollywood e, com `timeout` de 12 h, em LJ e Pokec sem peso, registrando o pico de RAM | **Mata:** LJ e Pokec terminam em menos de 3 h e o índice cabe na RAM de um PC. **Segue:** LJ ou Pokec passa de 12 h, ou o pico excede a RAM de um PC. **Entre 3 e 12 h:** C1 cai para 2, e a dupla compara com a reserva |
| Reserva, na mesma noite | [Fast-BNS](https://github.com/jjiantong/FastBN) sequencial em Link, com `timeout` de 12 h, em outro PC | Abaixo de 3 h, a reserva também perde C1. Se ela for acionada, rodar [GPUCSL](https://github.com/hpi-epic/gpucsl) em Link: se terminar em minutos, só resta a lacuna de distribuição, e C3 cai para 1 |

Na mesma janela, leiam o [PLaNT](http://vldb.org/pvldb/vol13/p492-lakhotia.pdf) para confirmar se ele troca poda por rótulos redundantes. Se não trocar, a resposta da ficha 2.1 cai e C4 precisa ser refeito. Se hub labeling e PC-stable caírem juntos, o próximo do ranking é ciclos temporais, com o eixo em OpenMP.

### Plano para os 19 dias restantes

| Datas | Entrega | Regra de corte |
|---|---|---|
| 6 a 8/11 | Inventário, baselines noturnas, leitura do PLaNT, download das instâncias e início do validador, em paralelo | Decisão de go/no-go em 8/11 |
| 8 a 12/11 | **Versão mínima da 1ª semana:** PSL sem peso em OpenMP e validador, com rótulos iguais aos do PLL na mesma ordem e distâncias contra BFS, em Flickr e Hollywood | Sem isso em 12/11, cortem MPI do escopo |
| 13 a 17/11 | CUDA nas rodadas densas com ponto de troca para a CPU; roofline da interseção de rótulos | Se a GPU não vencer a CPU em uma rodada densa até 17/11, documentem o resultado negativo e sigam para MPI |
| 18 a 21/11 | MPI com rótulos particionados entre 2 ou 3 PCs, em Pokec ou LJ; medição de comunicação | Se a rede travar a troca de rótulos, fiquem com o estudo em 2 PCs |
| 22 a 23/11 | Código congelado; escala forte, por que o speedup para, comparação com PLL e SIMD na mesma máquina | Sem funcionalidade nova |
| 24/11 | Ensaio, slides, respostas às objeções, nova conferência do `main` do cuGraph, cuja [cobertura muda rápido](https://raw.githubusercontent.com/rapidsai/cugraph/HEAD/cpp/include/cugraph/algorithms.hpp) | |
| 25/11 | Apresentação | |

Se a reserva for acionada em 8/11, o calendário é o mesmo: esqueleto em OpenMP até 12/11, CUDA até 17/11, MPI heterogêneo até 21/11.

### As duas perguntas do monitor

**"Precisa mesmo paralelizar?"** Em Flickr e Hollywood, não é isso que defendemos. Em grafos de mundo pequeno maiores, sim: [PLL não termina em 3 dias em SINA, e em LJ não sai índice em 24 h em um núcleo, só com 45 núcleos](https://opus.lib.uts.edu.au/bitstream/10453/135233/4/Scaling%20Distance%20Labeling%20on%20Small-World%20Networks.pdf). Mesmo com o [ganho de mais de 2 vezes de SIMD](https://arxiv.org/pdf/1906.12018), a margem de 24 h se mantém (inferência das notas). A resposta final é a medição de vocês, por exemplo "no nosso PC, LJ em um thread passou de 12 h", se o teste confirmar. Se ele disser o contrário, vocês trocam de tema em 8/11, e a pergunta não pega a dupla de surpresa.

**"Se roda uma vez e leva algumas horas, qual o problema?"** Em Hollywood, 4,2 h uma vez, nenhum problema, e convém dizer isso antes do monitor. Mas no alvo não são algumas horas: é mais de um dia em um núcleo, ou não termina. E o resultado não é um número final, é um índice que [leva cada consulta de 150 ms a 1,5 s com BFS para 0,5 a 15,6 µs](https://arxiv.org/pdf/1304.4661). Um grafo novo exige índice novo, o que é inferência das notas, sem fonte para a frequência. Esse é o ponto mais fraco da resposta: se o monitor insistir que o grafo não muda, resta só o argumento de consulta.

## Cobertura e limites

**Venues.** Cerca de 3.800 títulos, contados em `varredura_conferencias_desafios.md`, via Crossref e [DROPS](https://drops.dagstuhl.de/entities/volume/LIPIcs-volume-388): PPoPP, SPAA, ALENEX, SEA, ESA, IPDPS, ICS, Euro-Par e TPDS de 2023 a 2026; SC, PACT e HiPC de 2023 a 2025. Só PPoPP, SPAA, ALENEX e SEA foram lidos por inteiro; os demais passaram por filtro de palavras-chave, que pode ter descartado títulos. No arXiv foram 217 entradas por 18 frases e mais 27 consultas por tema. Só 38 PDFs da varredura tiveram tabelas lidas. Também foram vistos os desafios DIMACS 1 a 13 e PACE 2016 a 2026. **Não alcançados:** SC, PACT e HiPC de 2026, IPDPSW e workshops do SC. [DBLP bloqueou acesso automatizado](https://dblp.org/db/conf/ppopp/ppopp2025.html), e ACM DL e Zenodo devolveram 403. O link oficial do 9º DIMACS deu 404, com cópia em [repositório no GitHub](https://github.com/CRL-Technion/Multi-Objective-Search-Benchmarks).

**Listas de disciplinas.** A amostra é 90,6% CMU e enviesada para os interesses dela. Foram [691 projetos em 14 semestres](https://www.cs.cmu.edu/afs/cs/academic/class/15418-s26/www/projects.html), com 360 páginas em texto. As outras 331 não carregaram, então os zeros de 2012 a 2016 são quase só por título, e PDFs de relatório não foram lidos. Ficaram fora Fall 2016, 2017, 2023, 2024 e 2025. **[Stanford CS149](https://gfxcourses.stanford.edu/cs149/fall25) e [MIT 6.172](https://ocw.mit.edu/courses/6-172-performance-engineering-of-software-systems-fall-2018/pages/projects/) têm 0 projetos de tema livre inspecionados:** só tarefas fixas. De Berkeley CS267 só foram lidos [26 pôsteres de 2009](https://people.eecs.berkeley.edu/~demmel/cs267_Spr09/posters.html); documentos de 2022 a 2025 pediram login, e os vídeos não foram vistos. Também entraram [Cornell](https://github.com/cornell-cs5220-f15/proposals) (28), [ETH DPHPC](https://spcl.inf.ethz.ch/Teaching/2022-dphpc/) (50 a 60, estimativa), [IISc](https://cds.iisc.ac.in/courses/ds-295-parallel-programming/) (11) e [JMU](https://w3.cs.jmu.edu/lam2mo/cs470proj.html) (7). UIUC, Georgia Tech, UCSD, Rice e Harvard não têm lista acessível. O crawl local se perdeu antes da contagem dos finalistas, e **grafias como "distance oracle" não foram testadas no corpus de CMU**, o que afeta o C5 de hub labeling. Não sei se os avaliadores da UFMG conhecem essas listas, e a lista da turma continua sendo a referência mais direta.

**O que continua sem verificação.**
- Nada foi medido localmente; viabilidade em 19 dias é julgamento.
- Os tempos de PLL e PSL vêm de hardware antigo (Xeon X5670, Xeon de 2,1 GHz), e um desktop atual pode ser mais rápido.
- A troca de poda por rótulos no PLaNT está sem confirmação, e o tamanho do índice sem peso em LJ, Pokec e SINA só aparece em figura.
- "Não encontrado" em GPU não prova ausência: PLL em GPU teve duas buscas, e o código do G2H não foi achado.
- A auditoria não cobriu RePair, LRU, spanner, covering arrays nem caminhos multiobjetivo. Ela leu só o GPUCFR de janrvdolf, não o GPU-CFR de lbn187.
- Código não aberto: gpupfpbwt, Rapid-PFP, HEPTAGON, nj-gpu e solvers de pôquer.
- Só por trecho de busca ou resumo: tese de Hagedorn, GPU-UPGMA, MGUPGMA, Liu et al. em NJ, multi-GPU de push-relabel no [Cristin, que hoje redireciona](https://app.cristin.no/results/show.jsf?id=1875023), CUDA-DP, tese de Wesley sobre LZ77, Ex-DPC, software da PSR e JPDC 2017 sobre Gomory-Hu.
- Lidos de gráfico em escala log: os tempos de fastcluster, ParChain e PC-m em 100 mil pontos e os de Glove-100.
- Tempo do GPUCSL em Link, memória de pico do Fast-BNS e overflow em versões atuais do RNAfold seguem desconhecidos. O uso de McCaskill em genomas virais não foi verificado, porque a busca foi recusada pelo filtro da ferramenta.
- Documentação inacessível: [IBM CPLEX](https://www.ibm.com/docs/en/icos/22.1.2) (403) e site oficial do LEMON (timeout, lido em [espelho de 2021](https://github.com/hcorrada/lemon-mirror)).
