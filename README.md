# Contagem paralela de ciclos temporais com uma poda estática e compartilhada

Juliano Gomes de Rezende e Miguel Bertussi Carneiro Moreira — Departamento de Ciência da Computação, Universidade Federal de Minas Gerais (UFMG)

Artigo final da disciplina de Programação Paralela (formato SBC). [PDF](artigo/main.pdf) · [fonte LaTeX](artigo/) · código em [`src/`](src/) · medições em [`medicoes/`](medicoes/) e [`apresentacao/medicoes/`](apresentacao/medicoes/)

---

**Abstract.** We count all simple temporal cycles of a directed graph within a time window, which in our instances number up to $3\cdot10^{15}$. The reference algorithm, 2SCENT, prunes with state that each search writes and undoes, so splitting a search requires copying or synchronizing that state. We replace it with a static, read-only bound per group of searches, $R_\infty$, the latest time from which a vertex can still return to the source. In one thread it is 10.8 times faster than the best measured sequential code (median of 7 graphs), and it makes every search divisible. OpenMP with subtree donation reaches 7.0 to 9.6 times on 8 cores with SMT, and CUDA, with one depth-first search per warp, beats 16 CPU threads on 14 of 16 instances, by up to 3.9 times.

**Resumo.** Contamos todos os ciclos temporais simples de um grafo dirigido dentro de uma janela de tempo, que nas nossas instâncias chegam a $3\cdot10^{15}$. O algoritmo de referência, 2SCENT, poda com um estado que cada busca escreve e desfaz, e por isso dividir uma busca exige copiar ou sincronizar esse estado. Trocamos esse estado por um limite estático e só lido por grupo de buscas, $R_\infty$, o último instante a partir do qual um vértice ainda volta à origem. Em 1 thread, ele é 10,8 vezes mais rápido que o melhor sequencial medido (mediana de 7 grafos) e torna toda busca divisível. A versão OpenMP, com doação de subárvores, chega a 7,0 a 9,6 vezes em 8 núcleos com SMT, e a versão CUDA, com uma busca por warp, supera as 16 threads em 14 de 16 instâncias, por até 3,9 vezes.

## 1. Introdução

Num grafo dirigido em que cada aresta $(u,v,t)$ carrega um instante, um ciclo temporal sai de um vértice $s$ e volta a ele por arestas com instantes estritamente crescentes, dentro de uma janela $\delta$. Em redes de transações, dinheiro que circula entre contas e volta depressa à origem é um indício de lavagem [Altman et al. 2023]. Contamos todos esses ciclos, por tamanho, como o 2SCENT [Kumar and Calders 2018] e a implementação paralela da IBM [Blanuša et al. 2023; IBM Research 2022].

O número de ciclos cresce muito mais depressa que a janela. No grafo do Stack Overflow [Leskovec and Krevl 2014], há $1,3\cdot10^{7}$ ciclos com $\delta=12$ h e $3,1\cdot10^{15}$ com $\delta=72$ h, e o nosso sequencial passa de 15 s para 5 h 31 min. Paralelizar o 2SCENT é difícil porque a sua poda é um estado que cada busca escreve ao sair de um beco sem saída e apaga quando o caminho muda, e que por isso pertence a uma só busca.

Propomos calcular a poda antes da busca. As contribuições são: (i) uma poda estática e compartilhada, $R_\infty$, calculada uma vez por grupo de arestas iniciais e depois só lida, que não perde ciclos e reduz o trabalho já em 1 thread; (ii) uma versão OpenMP com doação de subárvores sob demanda; (iii) uma versão CUDA com uma busca em profundidade por warp e redistribuição dos grupos pesados em ondas; e (iv) uma avaliação com os speedups medidos sobre o nosso melhor sequencial e o histograma inteiro conferido em todas as execuções.

## 2. Problema e trabalhos relacionados

Seja $G=(V,E)$ um grafo dirigido em que cada aresta é uma tripla $(u,v,t)$, com $t$ inteiro. Como em [Kumar and Calders 2018], um *ciclo temporal* de tamanho $k\ge 2$ é uma sequência $(s,v_1,t_1),(v_1,v_2,t_2),\dots,(v_{k-1},s,t_k)$ com os vértices $s,v_1,\dots,v_{k-1}$ distintos e $t_1<t_2<\dots<t_k\le t_1+\delta$. Arestas paralelas (mesmo par, instantes diferentes) geram ciclos diferentes. A aresta de menor instante identifica o ciclo; contar é fazer uma busca a partir de cada aresta. A saída é o número de ciclos de cada tamanho.

O 2SCENT [Kumar and Calders 2018] adapta ao tempo o bloqueio de vértices do algoritmo de Johnson. Cada vértice guarda um *tempo de fechamento*, a partir do qual ele não leva de volta a $s$, e a busca reescreve essas anotações quando o caminho muda. Uma variante com pré-filtro de fontes faz menos buscas, mas gasta muita memória. Essa busca já foi paralelizada em CPU [Blanuša et al. 2022; Blanuša et al. 2023], com uma busca por thread ou com cada busca dividida entre threads que copiam o estado de bloqueio. A implementação pública [IBM Research 2022] reúne o 2SCENT, a variante com pré-filtro e as duas versões paralelas, e é a nossa referência de corretude e de desempenho.

O nosso limite é um caso particular do tempo de *última saída* de caminhos temporais [Wu et al. 2014], restrito à janela do grupo. Na literatura levantada, não encontramos contagem exata de ciclos temporais em GPU. O trabalho mais próximo é o Everest [Yuan et al. 2023], que conta motivos temporais pequenos e de tamanho fixo.

## 3. A poda estática $R_\infty$

**Definição.** Agrupamos as arestas iniciais pela origem $s$ e por um balde de 1 h do instante $t_1$. Num grupo, sejam $lo$ o menor $t_1$ e $T$ o maior $t_1$ somado a $\delta$. Toda aresta de um ciclo do grupo, exceto a primeira, tem instante em $(lo,T]$. Para cada vértice $x$, $R_\infty(x)$ é o maior instante $t'$ tal que existe um *passeio* de $x$ até $s$ que começa no instante $t'$ e cujos instantes crescem estritamente dentro de $(lo,T]$; se não há passeio, $R_\infty(x)=-\infty$. Como o passeio pode repetir vértices, $R_\infty$ é um limite otimista.

*Lema.* Se $w\ne s$ e $R_\infty(w)\le t$, a aresta $(u,w,t)$ não pertence a nenhum ciclo do grupo. *Prova.* Num ciclo que use $(u,w,t)$, o trecho de $w$ até $s$ sai de $w$ num instante $t'>t$ e termina até $T$; esse trecho é um passeio, logo $R_\infty(w)\ge t'>t$.  ∎

**Cálculo e busca.** $R_\infty$ vem de uma busca reversa a partir de $s$, cujos rótulos começam em $-\infty$ e só crescem, relaxando arestas de entrada até o ponto fixo. A busca em profundidade de cada aresta inicial só lê esses rótulos. Num vértice $u$ alcançado no instante $a$, ela percorre as arestas de saída com instante em $(a, t_1+\delta]$ (o grafo fica em CSR ordenado por instante), conta um ciclo quando o destino é $s$ e desce para $w$ só se $R_\infty(w)>t$ e $w$ não está no caminho (Figura 1).

![Figura 1](artigo/figuras/fig1_exemplo.png)

*Figura 1. Exemplo com $\delta=4$, aresta inicial $(s,a,1)$ e ciclos em azul; $c$ volta a $s$, mas só saindo até o instante 4. (a) O 2SCENT desce em $c$ por $(b,c,4)$, não fecha ciclo e anota que $c$ é inútil a partir de 4; a anotação é desta busca e deixa passar $(a,c,3)$. (b) Como $R_\infty(c)=4$, $(b,c,4)$ é podada sem descer.*

**Limite mais frouxo.** $R_\infty$ ignora o caminho atual, que a poda do 2SCENT considera, e por isso é mais frouxo. Baldes maiores repetem menos buscas reversas, mas afrouxam o limite. Com um balde do tamanho da janela, o bitcoinotc ($\delta=1000$ h) examina $1,7\cdot10^{11}$ arestas, em vez de $4,9\cdot10^{10}$, e fica 4,6× mais lento. No aml, em que quase todo o custo está na busca reversa ($8,7\cdot10^{9}$ arestas, contra $3,7\cdot10^{6}$ na busca em profundidade), o mesmo balde reduz a contagem com 16 threads de 5,3 s para 0,76 s. Sem poda, a contagem com 16 threads fica 6,0× mais lenta no wiki-talk ($\delta=72$ h) e 5,2× no aml.

**Arestas paralelas.** As arestas de um mesmo par formam um feixe. A busca segue só a primeira aresta do feixe posterior ao instante de chegada e, ao fechar um ciclo, uma programação dinâmica conta as sequências de instantes crescentes ao longo do caminho, com detecção de transbordamento de 64 bits. Os feixes aceleram a contagem 51× na CPU no email-eu ($\delta=72$ h) e 93× na GPU no higgs. Nos grafos bitcoin, que não têm arestas paralelas, os feixes só acrescentam custo (22% a 24% na CPU) e ficam desligados.

## 4. Paralelização

### 4.1. CPU com OpenMP

Cada thread retira grupos de uma fila compartilhada em lotes de 16 (um `fetch_add` por lote), na ordem do CSR, para que grupos consecutivos da mesma origem reaproveitem as linhas de cache, calcula $R_\infty$ num vetor próprio e faz as buscas com pilha explícita. Dividir só por grupo não basta. No bitcoinotc ($\delta=1000$ h), uma única aresta inicial leva 38,6 s dos 172,7 s do sequencial, o que limita a 4,5× qualquer divisão por grupo ou por aresta inicial. Por isso, a cada 128 passos a busca consulta um contador de threads ociosas; se houver alguma, ela toma o nível mais raso da pilha com pelo menos duas arestas por examinar, entrega a metade final delas, com o prefixo do caminho, a uma tarefa OpenMP [Ayguadé et al. 2009] e segue com a outra metade. Níveis rasos carregam as maiores subárvores e os menores prefixos. As tarefas de um grupo ficam num `taskgroup`, e até ele terminar o vetor $R_\infty$ do grupo continua válido; como ninguém o escreve, ele é compartilhado por ponteiro, sem cópia nem trava. Histogramas e pilhas são privados. Fora o contador de threads ociosas e o próprio runtime de tarefas, a única disputa é o `fetch_add` da fila, que nunca falha nem refaz trabalho.

### 4.2. GPU com CUDA

Cada busca em profundidade é executada por um warp. Num passo, as 32 lanes examinam as próximas 32 arestas de saída do vértice atual, uma por lane: a lane conta o ciclo se o destino é $s$ e marca a aresta como candidata se $R_\infty(w)>t$ e $w$ não está no caminho. O warp desce pela primeira candidata e guarda as demais numa máscara de 32 bits para o retrocesso. Os vértices do caminho ficam numa tabela de dispersão em memória compartilhada, e a pilha fica em memória global, com o topo em registradores.

Na *fase 1*, cada vaga (um bloco de 4 warps ou um warp, escolhido automaticamente nos primeiros lançamentos) retira um grupo de uma fila global, faz a busca reversa num vetor denso próprio, com `atomicMax` precedido de uma leitura, e depois as buscas das arestas iniciais. Um grupo que passa de $2^{15}$ passos ou de 150 ms desde o início do lançamento vai para a *fase 2*, em que suas pilhas viram tarefas para todos os warps da GPU, em ondas. Quando um quarto dos warps fica ocioso (depois de 2 ms), a onda termina e as pilhas vivas viram as tarefas da seguinte. O prazo, medido pelo relógio da GPU, é obrigatório, porque com o monitor ligado o driver encerra kernels longos. Um caminho com mais de 256 arestas interrompe a contagem com aviso, o que nunca ocorreu (o maior ciclo das instâncias reais tem 87 arestas).

## 5. Metodologia e corretude

**Plataforma e instâncias.** Usamos uma máquina com um AMD Ryzen 7 7800X3D (8 núcleos, 16 threads com SMT, L3 de 96 MB, 32 GB) e uma NVIDIA RTX 4070 (46 SMs, 12 GB), com `g++ -O3 -march=native` e CUDA 12.9. Usamos onze grafos reais do SNAP [Leskovec and Krevl 2014] e do KONECT [Kunegis 2013] e um grafo sintético de transações para antilavagem (aml) [Altman et al. 2023], em 16 pares (grafo, $\delta$) que levam de 1 s a 5,5 h em 1 thread (Tabela 1).

**Protocolo.** Cada tempo é a mediana de 3 a 5 execuções (uma só acima de 10 min, nos perfis, em pontos auxiliares da Figura 3a e em duas medições da IBM com 16 threads), com aquecimento descartado e repetições intercaladas. As threads ocupam primeiro os 8 núcleos físicos e só depois o SMT, a máquina é conferida ociosa antes de cada execução, e CPU e GPU nunca são medidas juntas. Tabelas e figuras vêm de baterias intercaladas próprias, e a mesma configuração varia até 2% entre elas. A frequência não foi travada (governador `powersave`, turbo maior com 1 thread), e a L3 de 96 MB (V-Cache) é atípica. O tempo da CPU é o da contagem, sem a leitura do arquivo (Seção 6.4); o da GPU soma preparação no host, cópia e contagem. $T_1$ é o mais rápido de três programas sequenciais nossos que examinam exatamente as mesmas arestas, no núcleo 0. A versão OpenMP com 1 thread é de 3% a 12% mais lenta que $T_1$, e usá-la inflaria os speedups. $S(p)=T_1/T(p)$. O ganho do algoritmo é medido à parte, contra o melhor sequencial medido da IBM.

**Corretude.** Em 2.285 execuções completas dos nossos programas em 18 instâncias, e em 44 do binário da IBM, o histograma inteiro é idêntico dentro de cada instância. Em 78 grafos sintéticos (ciclos de até 120 arestas, muitas arestas paralelas), comparamos o histograma da CPU e da GPU com o do 2SCENT, com a GPU também sob estresse (orçamento de 4 passos, prazo de 0 ms), o que expôs um erro nosso no repasse de tarefas, já corrigido. Em outros 115, cinco mutantes de uma linha (tempo não estrito, janela aberta, sem teste de visitado, poda agressiva, programação dinâmica) foram todos detectados. Achamos também um transbordamento de 32 bits num contador da IBM, que erra o total em grafos com muitas arestas paralelas (um grafo de 91 arestas o expõe); usamos uma cópia corrigida, salvo onde indicado.

## 6. Resultados

*Tabela 1. As 16 instâncias: tempos de contagem (mediana); GPU = preparação + cópia + contagem; IBM 1t = melhor sequencial medido da IBM. † $T_1$ de uma só versão sequencial. ‡ Binário original da IBM (no wiki-talk 144 h, total errado; o tempo vale como estimativa). >: passou do limite de tempo. —: não medido.*

| Grafo, $\delta$ | $m$ | ciclos | IBM 1t | IBM 16t | $T_1$ | 16t | GPU | $S(16)$ | 16t/GPU |
|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|
| collegemsg 48 h | 0,06 M | $5,8\cdot 10^{12}$ | 8,17 s | 0,96 s | 0,97 s | 0,11 s | 0,20 s | 9,1× | 0,52× |
| email-eu 72 h | 0,33 M | $8,1\cdot 10^{9}$ | 47,7 s | 4,87 s | 4,41 s | 0,50 s | 0,40 s | 8,8× | 1,25× |
| email-eu 144 h | 0,33 M | $6,3\cdot 10^{13}$ | 36m32s | 3m59s | 5m56s† | 40,7 s | 12,0 s | 8,7× | 3,41× |
| bitcoinotc 1000 h | 0,04 M | $1,2\cdot 10^{9}$ | 32m04s | 4m38s | 2m53s | 18,1 s | 9,64 s | 9,6× | 1,88× |
| bitcoinalpha 3000 h | 0,02 M | $4,4\cdot 10^{9}$ | 1h13m | 10m36s | 5m49s† | 38,6 s | 19,4 s | 9,0× | 1,99× |
| higgs 72 h | 0,56 M | $1,9\cdot 10^{11}$ | 14m05s | 1m31s | 2m10s | 16,0 s | 4,34 s | 8,1× | 3,70× |
| mathoverflow 288 h | 0,39 M | $4,2\cdot 10^{10}$ | >1h00m | 16m27s | 14m03s† | 1m39s | 25,5 s | 8,5× | 3,89× |
| askubuntu 336 h | 0,73 M | $2,1\cdot 10^{11}$ | >1h00m | 9m41s | 7m04s† | 50,5 s | 14,6 s | 8,4× | 3,45× |
| superuser 168 h | 1,1 M | $9,5\cdot 10^{10}$ | >1h00m | 28m46s‡ | 17m38s† | 2m05s | 32,2 s | 8,5× | 3,87× |
| wiki-talk 72 h | 6,1 M | $2,3\cdot 10^{8}$ | 15m56s | 1m31s | 9,19 s | 1,01 s | 0,65 s | 9,1× | 1,56× |
| wiki-talk 144 h | 6,1 M | $4,1\cdot 10^{12}$ | 6h11m‡ | 36m21s | 7m13s† | 51,1 s | 16,5 s | 8,5× | 3,10× |
| nlwiki 1000 s | 20,0 M | $3,1\cdot 10^{10}$ | >1h00m | 22m37s‡ | 16m29s | 2m09s | 47,4 s | 7,6× | 2,73× |
| aml 720 h | 29,3 M | $1,3\cdot 10^{6}$ | 47,5 s | 9,65 s | 36,9 s | 5,30 s | 6,72 s | 7,0× | 0,79× |
| stackoverflow 24 h | 47,9 M | $1,2\cdot 10^{8}$ | 2h14m | 12m02s | 45,8 s | 5,98 s | 2,07 s | 7,7× | 2,89× |
| stackoverflow 66 h | 47,9 M | $4,5\cdot 10^{14}$ | >4h00m | >2h00m | 1h16m† | 8m31s | 2m25s | 8,9× | 3,52× |
| stackoverflow 72 h | 47,9 M | $3,1\cdot 10^{15}$ | — | — | 5h31m† | 38m38s | 9m52s | 8,6× | 3,92× |

### 6.1. Ganho do algoritmo e comparação com a literatura

Para separar o ganho do algoritmo do ganho do paralelismo, comparamos em 1 thread o nosso $T_1$ com o mais rápido dos programas da IBM que medimos em cada instância (coluna IBM 1t da Tabela 1), em geral o 2SCENT. Na mediana das 7 instâncias com IBM 1t e sem †, o nosso é 10,8× mais rápido, de 1,3× no aml a 175× no stackoverflow (24 h). O ganho é maior quando quase nenhum caminho volta à origem. Para cada aresta que examinamos, um porte do código da IBM com as mesmas visitas dá 245 passos (testes de aresta e de desbloqueio) no wiki-talk e 1.569 no stackoverflow. No aml, quase todo o nosso custo está na busca reversa (Seção 3), que examina 10 vezes mais arestas do que a IBM dá passos. Com 16 threads, cada código acelera sobre o próprio sequencial de modo parecido (de 4,9× a 11,1× na IBM e de 7,0× a 9,6× no nosso), e por isso a vantagem em tempo, de 1,8× no aml a 121× no stackoverflow, vem do algoritmo.

### 6.2. CPU: escala, balanceamento e contenção

![Figura 2](artigo/figuras/fig2_escala.png)

*Figura 2. Escalabilidade forte da versão OpenMP sobre $T_1$ (fundo cinza: SMT). Tracejado: o bitcoinotc com um grupo por vez para em 3,5×.*

Com 8 threads, uma por núcleo, a eficiência vai de 71% (stackoverflow) a 90% (higgs), e a fração serial de Karp–Flatt [Karp and Flatt 1990], calculada só até 8 threads, vai de 1,6% a 5,7% (Figura 2). O SMT, que divide cada núcleo entre duas threads, acrescenta de 6% (aml) a 42% (bitcoinotc), e por isso os até 9,7× com 16 threads em 8 núcleos não são superlineares. Ainda não medimos com contadores de hardware a causa dessa variação. O stackoverflow fica abaixo porque monta em série os seus 32 milhões de grupos e inicializa os vetores de cada thread, e com 16 threads 1,07 s dos 5,95 s ficam fora da busca paralela.

*Tabela 2. Estratégias da CPU com 16 threads: $S(16)$ e, entre parênteses, o desbalanceamento (thread mais lenta ÷ média). As cinco primeiras distribuem grupos inteiros (LPT: maior estimativa de trabalho antes, até 1,90× mais lento que sem ordenar, em 1 thread); a última doa subárvores. Em negrito, a melhor de cada coluna.*

| Estratégia | wiki-talk 72 h | stackoverflow 24 h | bitcoinotc 1000 h | higgs 72 h | aml 720 h |
|---|--:|--:|--:|--:|--:|
| static, bloco | 6,8× (1,55) | 6,5× (1,31) | 1,6× (8,05) | 1,6× (7,51) | 4,3× (1,92) |
| guided, 1 | 7,6× (1,33) | 6,6× (1,26) | 1,6× (8,31) | 1,9× (7,36) | 5,2× (1,55) |
| dynamic, 1 | 7,4× (1,00) | 6,0× (1,00) | 3,5× (3,23) | 5,2× (1,75) | 6,4× (1,00) |
| dynamic, 256 | **9,7×** (1,00) | **8,2×** (1,00) | 1,9× (6,03) | 5,6× (1,66) | **7,3×** (1,00) |
| LPT, 1 | 6,0× (1,00) | 3,6× (1,00) | 3,4× (3,30) | 5,3× (1,72) | 5,3× (1,00) |
| tarefas, lote 16 (padrão) | 9,3× (1,00) | 7,7× (1,00) | **9,6×** (1,01) | **8,2×** (1,02) | 7,0× (1,00) |

Distribuir grupos inteiros funciona quando os grupos são parecidos e falha quando um deles domina (Tabela 2, com 14 estratégias medidas em 7 instâncias). Nas instâncias equilibradas (wiki-talk, stackoverflow e aml), vence `dynamic` com lote 256, e a doação fica no máximo 1,07× atrás. No bitcoinotc, sem doação, a thread mais carregada trabalha de 3,1 a 8,5 vezes a média e o speedup não passa de 3,6×. Com doação, o desbalanceamento cai para 1,01 e o speedup sobe para 9,6×. No higgs, a doação alcança 8,2×, contra 5,8× da melhor opção sem doação (lote 64). A doação se ajusta sozinha à instância, com 25.441 subárvores doadas no bitcoinotc, 15.666 no higgs e nenhuma nas equilibradas. O principal ponto de disputa é a fila de grupos. No stackoverflow, com 32 milhões de grupos, a contagem leva 7,9 s com um `fetch_add` por grupo e 6,0 s com lotes de 16.

### 6.3. GPU

![Figura 3](artigo/figuras/fig3_gpu.png)

*Figura 3. (a) Stackoverflow conforme a janela $\delta$: a vantagem da GPU sobre as 16 threads vai de 2,1× (12 h) a 3,9× (72 h). (b) Tempo da GPU em cada fase e lanes com aresta a examinar por passo (perfil instrumentado).*

A GPU é mais rápida que as 16 threads em 14 das 16 instâncias, por 1,25× a 3,92× (Tabela 1). Ela perde no collegemsg (0,52×), em que a CPU conta em 0,11 s e a cópia pesa mais, e no aml (0,79×), dominado pela busca reversa. A vantagem cresce com a janela (Figura 3a). Com $\delta=72$ h, os $3,1\cdot10^{15}$ ciclos do stackoverflow levam 5 h 31 min em 1 thread, 38 min 38 s com 16 threads e 9 min 52 s na GPU.

*Tabela 3. Nsight Compute na fase 1 (bloco e warp) e nas ondas, faixa entre lançamentos; instruções de thread por byte da DRAM; esperas em ciclos/instrução; \* modo bloco (no warp, até 1). Lanes exec. inclui todas as instruções.*

| Caso | Regs. (ocup. teór.) | Instr./byte | DRAM (% do pico) | SM (% do pico) | Emissão (% do pico) | Warps prontos | Acerto L2 (%) | Lanes exec. (%) | memória (Espera) | barreira (Espera) |
|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|
| wiki-talk, fase 1 | 96 (41,7) | 11 a 38 | 4,7 a 19 | 11 a 13 | 10 a 13 | 0,13 a 0,17 | 88 a 93 | 63 a 67 | 9,0 a 22 | 24\* |
| aml, fase 1 | 96 (41,7) | 1,2 a 2,6 | 25 a 26 | 2,1 a 4,9 | 1,6 a 3,5 | 0,02 a 0,04 | 65 a 75 | 78 a 79 | 102 a 226 | 32\* |
| bitcoinotc, ondas | 64 (66,7) | 3.700 | 0,3 | 63 a 64 | 63 a 64 | 1,18 a 1,20 | 99,3 a 99,6 | 71 | 4,4 | 0,0 |

O perfil do sequencial e da GPU (Tabela 3) mostra dois regimes. No wiki-talk, no stackoverflow (24 h) e no aml, calcular e limpar $R_\infty$ leva de 78% a 99% do sequencial, e a GPU fica quase toda na fase 1. No bitcoinotc e no higgs, a busca em profundidade leva mais de 99%, e nas instâncias pesadas as ondas da fase 2 ocupam de 73% a 99,9% da contagem na GPU (Figura 3b). Os kernels perfilados não executam ponto flutuante nem passam de 26,1% da banda da DRAM. A fase 1 é limitada pela latência, com menos de 0,2 warp pronto por ciclo em cada escalonador, espera de mais de 100 ciclos por instrução no aml e, com feixes, ocupação teórica de 41,7% por causa dos 96 registradores por thread. Nas ondas do bitcoinotc, com o grafo na L2 e a DRAM quase parada, a emissão passa de 63% do pico, mas só 14% das lanes têm aresta a examinar por passo, porque as faixas de arestas com instante válido são curtas. Como a banda está longe do limite, o próximo ganho depende de reduzir ou esconder a espera da fase 1 e de dar mais arestas a cada passo nas ondas.

### 6.4. Limites, ponta a ponta e o que não funcionou

**Leitura.** Ler o arquivo do stackoverflow (1,2 GB, em 1 thread) leva 11,2 s, mais que a contagem com $\delta=24$ h com 16 threads (6,0 s) ou na GPU (2,1 s). Contando a leitura, o speedup com 16 threads cai de 7,7× para 3,3×, e o da GPU sobre $T_1$ cai de 22× para 4,3×. Com $\delta=72$ h, a leitura é menos de 2% do tempo da GPU. Paralelizar a leitura é o próximo passo (lei de Amdahl).

**O que não funcionou.** (i) A primeira versão para GPU expandia uma fronteira de caminhos nível a nível, como uma busca em largura paralela [Wang et al. 2016]. Sem feixes e com fronteiras estreitas e profundas, ela superava as 16 threads por no máximo 1,27× e perdia no wiki-talk, no stackoverflow e no aml (87 s contra 5,3 s). (ii) Para separar algoritmo de hardware, portamos para a GPU a versão grossa da IBM, com uma busca por thread (ou uma thread ativa por warp, nas instâncias menores) e as mesmas visitas de vértice. Ela ficou de 11× a 418× mais lenta que a nossa e passou de 30 min no bitcoinotc ($>186\times$). A exceção é o aml (0,5×), em que o nosso custo está na busca reversa.

## 7. Conclusão

O que impedia paralelizar a contagem era o estado da poda, que cada busca do 2SCENT escreve e desfaz. Com $R_\infty$, calculado antes e só lido depois, cada busca pode ser dividida sem trava nem cópia de estado, e o trabalho já cai em 1 thread (10,8× na mediana). Com 16 threads em 8 núcleos, a versão OpenMP chega a 7,0×–9,6×, e a CUDA a supera em 14 de 16 instâncias, por até 3,9×. Sem doação, um único grupo limita o bitcoinotc a 3,6×, contra 9,6× com ela. A GPU perde quando há pouco trabalho (collegemsg) ou quando a busca reversa domina (aml). Os próximos passos são ler o arquivo em paralelo, escolher o balde por instância, ocupar melhor as lanes, formalizar o caso em que a poda dinâmica examina menos arestas que $R_\infty$ e medir em máquinas maiores.

## Referências

- Altman, E., Blanuša, J., et al. (2023). Realistic synthetic financial transactions for anti-money laundering models. In *Advances in Neural Information Processing Systems (NeurIPS), Datasets and Benchmarks Track*, volume 36.

- Ayguadé, E., Copty, N., et al. (2009). The design of OpenMP tasks. *IEEE Transactions on Parallel and Distributed Systems*, 20(3):404–418.

- Blanuša, J., Atasu, K., and Ienne, P. (2023). Fast parallel algorithms for enumeration of simple, temporal, and hop-constrained cycles. *ACM Transactions on Parallel Computing*, 10(3). Article 15.

- Blanuša, J., Ienne, P., and Atasu, K. (2022). Scalable fine-grained parallel cycle enumeration algorithms. In *Proceedings of the 34th ACM Symposium on Parallelism in Algorithms and Architectures (SPAA)*, pages 247–258.

- IBM Research (2022). parallel-cycle-enumeration. <https://github.com/IBM/parallel-cycle-enumeration>, commit 683db67.

- Karp, A. H. and Flatt, H. P. (1990). Measuring parallel processor performance. *Communications of the ACM*, 33(5):539–543.

- Kumar, R. and Calders, T. (2018). 2SCENT: An efficient algorithm to enumerate all simple temporal cycles. *Proceedings of the VLDB Endowment*, 11(11):1441–1453.

- Kunegis, J. (2013). KONECT: The Koblenz network collection. In *Proceedings of the 22nd International Conference on World Wide Web (Companion)*, pages 1343–1350.

- Leskovec, J. and Krevl, A. (2014). SNAP Datasets: Stanford large network dataset collection. <http://snap.stanford.edu/data>.

- Wang, Y., Davidson, A., et al. (2016). Gunrock: A high-performance graph processing library on the GPU. In *Proceedings of the 21st ACM SIGPLAN Symposium on Principles and Practice of Parallel Programming (PPoPP)*, pages 11:1–11:12.

- Wu, H., Cheng, J., Huang, S., Ke, Y., Lu, Y., and Xu, Y. (2014). Path problems in temporal graphs. *Proceedings of the VLDB Endowment*, 7(9):721–732.

- Yuan, Y., Ye, H., Vedula, S., Kaza, W., and Talati, N. (2023). Everest: GPU-accelerated system for mining temporal motifs. *Proceedings of the VLDB Endowment*, 17(2):162–174.
