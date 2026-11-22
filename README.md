# Ciclos temporais em paralelo

Temos um grafo dirigido em que cada aresta tem um instante: `u → v no tempo t` (uma transferência, uma mensagem). Um **ciclo temporal** é um ciclo simples em que os tempos sempre aumentam e tudo cabe numa janela δ:

```
A →(10h) B →(12h) C →(15h) A    é ciclo temporal (10 < 12 < 15, dura 5 h ≤ δ)
A →(10h) B →(9h)  C →(15h) A    não é (o tempo volta)
```

O objetivo é **contar (ou listar) todos os ciclos temporais** do grafo. O uso real é detectar dinheiro que dá a volta e retorna à origem (lavagem). Isso tem que rodar a cada lote de transações, então o tempo importa: não é uma conta que se faz uma vez só.

**Por que não é trivial:**
- o número de ciclos explode com δ: no collegemsg, com δ = 96 h, são cerca de 9 × 10¹⁵;
- a busca é uma DFS com poda;
- cada ponto de partida tem um custo completamente diferente, então há muito desbalanceamento.

**Definição exata**, a mesma do código de referência (a nossa versão tem que bater com ela):
- a primeira aresta do ciclo é `(s → v, t0)`;
- cada aresta seguinte tem tempo **estritamente maior** que o da anterior e **≤ t0 + δ**;
- nenhum vértice se repete;
- arestas paralelas com tempos diferentes contam como ciclos diferentes.

## Código de referência (o que usamos no sequencial)

Usamos o código da IBM do artigo do SPAA 2022: [github.com/IBM/parallel-cycle-enumeration](https://github.com/IBM/parallel-cycle-enumeration), commit `683db67`. Ele tem o melhor sequencial e um paralelo na cpu:

| `-algo` | o que é |
|---|---|
| 9 | **2SCENT, 1 thread: o sequencial de referência.** O 10 é mais rápido em janela pequena, mas estoura a RAM em janela grande. |
| 4 | Johnson temporal paralelo, granularidade grossa (IBM) |
| 5 | Johnson temporal paralelo, granularidade fina (IBM): o que deu 9,8× |

Como compilar(precisa de `gcc`, `cmake`, `make`, `curl`):

```bash
git clone https://github.com/IBM/parallel-cycle-enumeration && cd parallel-cycle-enumeration
git checkout 683db67
# TBB 2020.2: o libtbb-dev do Ubuntu é novo demais (não tem tbb/task.h)
curl -LO https://github.com/oneapi-src/oneTBB/releases/download/v2020.2/tbb-2020.2-lin.tgz
mkdir -p deps && tar -xzf tbb-2020.2-lin.tgz -C deps
source deps/tbb/bin/tbbvars.sh intel64 linux auto_tbbroot
# um nó só, sem MPI, como o README deles manda
sed -i 's|^#define MPI_IMPL|// #define MPI_IMPL|' include/Macros.h
# -Wno-changes-meaning: o GCC 13 recusa um cabeçalho do TBB 2020 sem essa opção
cmake -S . -B build -DCMAKE_C_COMPILER=gcc -DCMAKE_CXX_COMPILER=g++ -DCMAKE_CXX_FLAGS=-Wno-changes-meaning
cmake --build build -j

./build/cycle -f wiki-talk.txt -algo 9 -tw 72 -n 1    # 2SCENT sequencial, janela de 72 h
./build/cycle -f wiki-talk.txt -algo 5 -tw 72 -n 16   # IBM paralelo, 16 threads
```

`-tw` é a janela em horas e `-tws`, em segundos. A saída é um histograma de ciclos por tamanho, com o total na linha `Total, N`.

**Dados:** grafos públicos do SNAP (wiki-talk-temporal, sx-stackoverflow, sx-superuser e outros), do KONECT (nlwiki, frwiki), do TGB no Hugging Face (tgb-coin, tgb-comment) e o AML da IBM no Kaggle. Todos foram convertidos para uma aresta por linha, `origem destino timestamp`, sem laços. As URLs e a conversão estão na função `preparar` de [medicoes/scripts/varredura.sh](medicoes/scripts/varredura.sh). Os conversores do parquet e do AML também estão em `medicoes/scripts/`.

## Números (PC: Ryzen 7 7800X3D, 8 núcleos/16 threads, 30 GB)

| Instância | Sequencial (2SCENT, 1 thread) | IBM paralelo (16 threads) |
|---|---|---|
| wiki-talk (1,1 M vértices, 6,1 M arestas), δ = 144 h | **6h11** | **37min48**: **9,8×**, com a mesma contagem (4.055.510.786.485 ciclos) |
| wiki-talk, δ = 72 h | 17 min | 1min44: 9,8× (*) |
| stackoverflow (2,6 M vértices, 48 M arestas), δ = 24 h | 2h28 (*) | não medido |
| stackoverflow, δ = 66 h (janela do artigo) | cancelado após 1h44 sem terminar (*) | não terminou em 2 h |
| tgb-coin (Ethereum, 23 M arestas), δ = 24 h | não medido | **não terminou em 12 h** |
| superuser 336 h, nlwiki 2000 s, frwiki 500 s, tgb-comment 24 h | não medido | nenhum terminou em 2 h |

(*) Outro teste rodava junto na máquina: o número serve para decidir, não para publicar.

**Resposta para o monitor:** tem instância que leva horas no sequencial e instância que nem o paralelo da IBM resolve em 12 h. E o uso real roda de novo a cada lote, não uma vez só.

Os detalhes estão na planilha [planilha/medicoes-ciclos-temporais.xlsx](planilha/medicoes-ciclos-temporais.xlsx), nas abas Medições, Instâncias e Ganho, e nos arquivos brutos em [medicoes/resultados/](medicoes/resultados/).

## O que falta (o trabalho de verdade)

O código da IBM é a referência, **não é o nosso trabalho**. O plano tem duas partes:

- **CPU:** competir com a IBM no problema completo.
- **GPU:** Podemos tentar usar aqui as estrategias de desbalanceamento do gunrock, mas tem que ver isso ai.

### Base comum (vem primeiro, porque as duas partes dependem dela)

- **Leitor do grafo** `origem destino timestamp`, que monta um CSR: para cada vértice, as arestas de saída ordenadas por tempo.
- **Arestas paralelas** `u → v` viram um "bundle": um vizinho só, com a lista ordenada de tempos.
- **Saída:** histograma por tamanho de ciclo no mesmo formato da IBM (`# cycle_size, num_of_cycles` e `Total, N`), para comparar direto.
- **O mesmo leitor serve para CPU e GPU.** Na GPU, o CSR é copiado uma vez para a memória da placa.

### CPU: chegar perto da IBM

A IBM também é CPU: C++ com TBB (e MPI para várias máquinas), com testes de até 1.024 threads nos artigos. A meta:
- rodar as mesmas instâncias e dar a mesma contagem;
- **ganhar do `-algo 4` (grosso)**;
- **chegar perto do `-algo 5` (fino)**, que fez o wiki-talk com δ = 144 h em 37min48.

1. **Sequencial: Johnson temporal com closing times**, a mesma ideia do 2SCENT e da IBM.
   - **DFS por aresta inicial** `(s → v, t0)`: só anda por arestas com tempo maior que o da anterior e ≤ t0 + δ, sem repetir vértice, e fecha o ciclo quando volta a `s`.
   - **Closing time:** `ctime[w]` diz a partir de que tempo já se sabe que `w` não fecha ciclo. Se a DFS chega em `w` num tempo ≥ `ctime[w]`, não entra. Quando acha um ciclo, desbloqueia: `unblock2scent` e `extend2scent`, no código da IBM, mostram como.
   - **Bundles:** a DFS anda pelo menor tempo possível e, ao fechar o ciclo, conta as combinações de tempos crescentes (`recordBundledCycle`, na IBM). Sem isso, os 4 trilhões de ciclos do wiki-talk com δ = 144 h não terminam.
   - **Validar pelos totais:**

     | Instância | Ciclos |
     |---|---|
     | wiki-talk, 1 h | 1.024.678 |
     | wiki-talk, 12 h | 2.061.369 |
     | wiki-talk, 72 h | 227.846.710 |
     | bitcoinalpha, 1500 h | 4.481.361 |
2. **OpenMP grosso.** `parallel for schedule(dynamic)` no laço das arestas iniciais, com estado por thread (`ctime`, listas de desbloqueio, caminho) e histograma por thread. Comparar com o `-algo 4`.
3. **OpenMP fino.** Nos níveis rasos da DFS, cada ramo vira um `#pragma omp task` com uma cópia do estado.
   - A IBM só copia quando a tarefa é roubada (o "copy-on-steal"). A gente copia ao criar a tarefa, com um corte por profundidade para não copiar demais.
   - Comparar com o `-algo 5`.
   - Mostrar o desbalanceamento antes e depois: tempo por aresta inicial e por thread.

**Medições:** 1, 2, 4, 8 e 16 threads no wiki-talk com δ = 72 h (17 min no 2SCENT) e com δ = 144 h (6h11), contra os `-algo 9`, `4` e `5`.

### GPU: balanceamento de carga do Gunrock

Na GPU, uma DFS por thread diverge demais. Por isso, a enumeração vira uma **expansão de fronteira nível a nível**, no estilo do Gunrock: a fronteira é um conjunto de caminhos parciais, e cada nível acrescenta uma aresta.

**Problema: ciclos com no máximo k arestas.** É a versão "hop-constrained" do segundo artigo da IBM, e é ela que deixa a fronteira com profundidade fixa (k níveis).
- **Continua pesado.** No wiki-talk com δ = 144 h, são 580 milhões de ciclos com até 8 arestas, 3,5 bilhões com até 10 e 16 bilhões com até 12.
- **Faz sentido no uso real.** No AML, 97,7% dos ciclos da janela de 720 h têm até 12 arestas.

1. **Fronteira de caminhos.** Cada caminho guarda a aresta inicial, o vértice atual, o último tempo e os vértices do caminho. A fronteira inicial são as arestas iniciais, processadas em lotes.
2. **Advance** (como no Gunrock). Cada caminho expande pelas arestas do vértice atual com tempo em (último tempo, t0 + δ]. No CSR ordenado por tempo, isso é um trecho contíguo, achado por busca binária.
3. **Filter.**
   - Descarta o caminho que repete vértice.
   - O que chega em `s` conta no histograma, por tamanho, e sai da fronteira.
   - O resto vira a próxima fronteira.
4. **Balanceamento do advance.** É o centro do trabalho: comparar as três estratégias.
   - **Ingênuo:** uma thread por caminho. Como os trechos têm tamanhos muito diferentes, fica desbalanceado.
   - **TWC (thread/warp/bloco):** trechos pequenos vão para uma thread, médios para um warp e grandes para o bloco inteiro.
   - **LB:** prefix sum (scan) dos tamanhos dos trechos. Cada thread pega uma aresta e acha o seu caminho por busca binária no scan, o que dá balanceamento perfeito por aresta.
5. **Memória.** O scan já dá o tamanho exato da próxima fronteira antes de escrever. Se ela não couber nos 12 GB, divide a fronteira em pedaços e processa um pedaço por vez.
6. **Poda, se precisar.** Uma BFS reversa a partir de `s`, com até k − 1 saltos e só com arestas dentro da janela, também no estilo Gunrock. Só expande para `w` se ainda dá para voltar a `s` com os saltos que sobram.

**Implementação:** fazer as estratégias à mão com CUB (o scan e a compactação já vêm no CUDA), em vez de usar a biblioteca do Gunrock. A fronteira aqui é de caminhos com estado, não de vértices, e não encaixa na API dele.

**Comparação justa:**
- o mesmo algoritmo com k na CPU (sequencial e OpenMP de 16 threads) contra as três versões da GPU;
- mesmas instâncias e mesmos k;
- medir também caminhos expandidos por segundo, como o MTEPS do Gunrock.

**A validação já está pronta.** Cada `.out` da IBM em `medicoes/resultados/` traz o histograma por tamanho, e a soma até k é a contagem que a GPU tem que dar:

| Instância | k ≤ 8 | k ≤ 10 | k ≤ 12 |
|---|---|---|---|
| wiki-talk, δ = 72 h | 22.548.950 | 47.458.527 | 85.687.910 |
| wiki-talk, δ = 144 h | 580.891.120 | 3.531.159.388 | 16.224.244.542 |
| stackoverflow, δ = 24 h | 16.583.499 | 19.789.848 | 25.005.459 |
| aml-hi-medium, δ = 720 h | 294.800 | 459.440 | 1.238.579 |

Para o primeiro teste, use o wiki-talk com δ = 1 h: são 1.024.678 ciclos, e o maior tem 6 arestas, então qualquer k ≥ 6 dá o total.

A GPU precisa do CUDA Toolkit (`nvcc`), que ainda não está instalado no PC da RTX 4070: `sudo apt install nvidia-cuda-toolkit`.

### Para dar resultado

- **CPU:** ganhar do `-algo 4` é bem provável. Empatar com o `-algo 5` é ambicioso para 3 dias.
- **GPU:** a versão ingênua já deve ganhar do sequencial, e é o LB que deve ganhar do OpenMP. Se não ganhar, a apresentação mostra por quê, com números: divergência, tamanho da fronteira e tempo por nível.
- **Medir cedo (domingo)** para escolher k e δ em que o sequencial leva de minutos a horas.
- **Se faltar tempo,** os primeiros a cair são o OpenMP fino e o TWC.
- **MPI fica de fora.**

### Divisão e prazo (sugestão, muda à vontade)

| Quando | CPU | GPU |
|---|---|---|
| sáb 21 | base comum: leitor CSR + saída no formato da IBM; subir no repo | instalar o CUDA; CSR na GPU; kernel de teste |
| dom 22 | Johnson temporal sequencial + validação; DFS com k, para a comparação da GPU | fronteira com uma thread por caminho, validada com k pequeno |
| seg 23 | OpenMP grosso e fino | LB (scan + busca) e lotes; TWC, se der |
| ter 24 | medições contra a IBM; slides | medições GPU × CPU; slides |
| **qua 25** | **apresentação** | |

## O que tem aqui

```
planilha/            medicoes-ciclos-temporais.xlsx: todas as medições, instâncias e ganho
medicoes/
  resultados/        saídas brutas, resumo.txt e NOTAS.txt de cada bateria, na ordem em que rodaram
  scripts/           os scripts que rodaram de 6 a 9/11, como estavam (apontam para ~/teste_ciclos)
docs/
  escolha-do-tema.md levantamento de temas (recomendava hub labeling; as medições mudaram a escolha)
  outros-temas/      scripts e resultados dos testes de PLL e PC-stable
```

As baterias em `medicoes/resultados/`, na ordem:

1. calibração: escolha do sequencial;
2. primeira noite: janelas pequenas;
3. janelas do artigo;
4. varredura de 10 grafos públicos com 12 threads;
5. AML;
6. medição limpa do wiki-talk 144 h: o número principal;
7. triagem de instâncias pesadas com 16 threads;
8. tgb-coin 24 h com 12 h de limite.

Nosso código vai em `src/`, que ainda não existe.

## Referências

- Blanuša, Ienne, Atasu. *Scalable Fine-Grained Parallel Cycle Enumeration Algorithms*. SPAA 2022. [arXiv 2202.09685](https://arxiv.org/abs/2202.09685). As janelas δ do artigo estão na Tabela 4.
- Blanuša, Atasu, Ienne. *Fast Parallel Algorithms for Enumeration of Simple, Temporal, and Hop-Constrained Cycles*. [arXiv 2301.01068](https://arxiv.org/abs/2301.01068).
- Kumar, Calders. *2SCENT: An Efficient Algorithm for Enumerating All Simple Temporal Cycles*. VLDB 2018.
- Uso em antilavagem com baixa latência: [arXiv 2402.08593](https://arxiv.org/abs/2402.08593).
- Wang et al. *Gunrock: A High-Performance Graph Processing Library on the GPU*. PPoPP 2016. Advance, filter e as estratégias de balanceamento.
- Merrill, Garland, Grimshaw. *Scalable GPU Graph Traversal*. PPoPP 2012. Origem do TWC.
- Davidson, Baxter, Garland, Owens. *Work-Efficient Parallel GPU Methods for Single-Source Shortest Paths*. IPDPS 2014. Balanceamento por scan + busca (LB).
