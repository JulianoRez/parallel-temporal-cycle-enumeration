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

Os detalhes estão na planilha [planilha/Comparativo de temas.xlsx](planilha/), nas abas Medições, Instâncias e Ganho, e nos arquivos brutos em [medicoes/resultados/](medicoes/resultados/).

## O que falta (o trabalho de verdade)

O código da IBM é a referência, **não é o nosso trabalho**. Vamos fazer três versões nossas do mesmo programa: **sequencial, OpenMP e CUDA**.

### O problema que a gente resolve: ciclos com no máximo k arestas

Todas as versões contam os ciclos temporais **com até k arestas** dentro da janela δ. É a versão "hop-constrained" do segundo artigo da IBM, e é ela que torna a GPU viável:

- **Na GPU**, com k fixo, a DFS de cada thread usa uma pilha de tamanho fixo. Sem limite, a pilha não tem tamanho previsível e a GPU não funciona bem.
- **Continua pesado.** No wiki-talk com δ = 144 h, são 580 milhões de ciclos com até 8 arestas, 3,5 bilhões com até 10 e 16 bilhões com até 12.
- **Faz sentido no uso real.** No AML, 97,7% dos ciclos da janela de 720 h têm até 12 arestas.
- **A validação já está pronta.** Cada `.out` da IBM em `medicoes/resultados/` traz o histograma `# cycle_size, num_of_cycles`, e a soma dos tamanhos até k é a contagem que a nossa versão tem que dar.

| Instância | k ≤ 8 | k ≤ 10 | k ≤ 12 |
|---|---|---|---|
| wiki-talk, δ = 72 h | 22.548.950 | 47.458.527 | 85.687.910 |
| wiki-talk, δ = 144 h | 580.891.120 | 3.531.159.388 | 16.224.244.542 |
| stackoverflow, δ = 24 h | 16.583.499 | 19.789.848 | 25.005.459 |
| aml-hi-medium, δ = 720 h | 294.800 | 459.440 | 1.238.579 |

Para o primeiro teste, use o wiki-talk com δ = 1 h: são 1.024.678 ciclos no total, e o maior tem 6 arestas.

### Passos, em ordem

1. **Base comum (o primeiro a fazer, porque as duas frentes dependem dela).**
   - Leitor do grafo `origem destino timestamp` montando um CSR: para cada vértice, as arestas de saída ordenadas por tempo.
   - DFS sequencial por aresta inicial `(s → v, t0)`:
     - sai de `v` e só anda por arestas com tempo maior que o da anterior e ≤ t0 + δ;
     - como as arestas estão ordenadas, acha a primeira com busca binária e para quando passa de t0 + δ;
     - não repete vértice e não passa de k arestas;
     - conta um ciclo quando volta a `s`.
   - Saída: histograma por tamanho, no mesmo formato da IBM, para comparar direto.
   - **Validar** com a tabela acima antes de seguir.
2. **OpenMP.**
   - `#pragma omp parallel for schedule(dynamic)` no laço das arestas iniciais, com um histograma por thread somado no fim.
   - Curva de speedup com 1, 2, 4, 8 e 16 threads.
   - Medir o tempo por aresta inicial. O esperado é que poucas arestas concentrem quase todo o trabalho.
   - Depois, quebrar as buscas grandes em `#pragma omp task` nos primeiros níveis, para o runtime fazer work stealing, e comparar `static`, `dynamic` e `task`.
3. **CUDA.**
   - O CSR vai para a GPU uma vez. Cada thread pega uma aresta inicial e faz a DFS iterativa com pilha de k posições (vértice, próxima aresta, tempo).
   - Para checar vértice repetido, basta varrer a pilha, que tem no máximo k posições.
   - Histograma em memória compartilhada por bloco, somado no global com `atomicAdd` no fim.
   - Balanceamento, que é onde a GPU sofre:
     - ordenar as arestas iniciais por custo estimado (grau de saída na janela), para que as threads de um warp tenham trabalho parecido;
     - usar uma fila global com `atomicAdd` (cada thread pega a próxima aresta quando termina) em vez de uma aresta fixa por thread.
   - Comparar com o OpenMP de 16 threads e com o sequencial, para os mesmos k e δ.
4. **Medições finais e slides.** Sequencial, OpenMP e CUDA no wiki-talk com δ = 144 h e k = 8, 10 e 12, e no stackoverflow ou tgb-coin, se der tempo.

### Para dar resultado

- **Medir o sequencial cedo (domingo).** Com isso dá para escolher os k e δ em que ele leva de minutos a horas: é isso que responde o "precisa paralelizar?". Se k = 12 for rápido demais, sobe para 14 ou aumenta δ.
- **O OpenMP é o resultado garantido**, porque as arestas iniciais são independentes e o speedup aparece mesmo com o desbalanceamento.
- **O ganho da GPU não é garantido.** DFS diverge muito entre threads do mesmo warp. Se a GPU não ganhar do OpenMP, o resultado vira a análise de por quê: divergência e cauda longa, medidas, com e sem a ordenação e a fila. Mesmo assim, ela deve ganhar do sequencial.
- **CUDA precisa do toolkit** (`nvcc`), que ainda não está instalado no PC da RTX 4070: `sudo apt install nvidia-cuda-toolkit` (o driver já está lá).
- **MPI fica de fora.**

### Divisão e prazo (sugestão, muda à vontade)

| Quando | Frente 1: sequencial e OpenMP | Frente 2: CUDA |
|---|---|---|
| sáb 21 | passo 1: leitor CSR + DFS sequencial; subir no repo assim que validar | instalar o CUDA, compilar um kernel de teste, estudar o CSR |
| dom 22 | medir o sequencial para escolher k e δ; OpenMP com `dynamic` | kernel com uma thread por aresta inicial, validado com k pequeno |
| seg 23 | `task` e análise de desbalanceamento | ordenação e fila global; medir divergência |
| ter 24 | medições finais | slides |
| **qua 25** | **apresentação** | |

## O que tem aqui

```
planilha/            Comparativo de temas.xlsx: temas, todas as medições, instâncias e ganho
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
