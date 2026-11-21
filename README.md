# Ciclos temporais em paralelo

Esse repo junta tudo o que temos do projeto final de Paralela: o que aconteceu, o que já foi medido e o que falta fazer.

**Resumo:** trocamos de tema e já provamos que o problema precisa de paralelismo, mas **ainda não temos nenhum código nosso**. A apresentação é **quarta, 25/11**. Dá tempo, mas vai ser corrido.

## O que aconteceu até agora

1. O primeiro tema (α de Krippendorff, repo [TrabalhoParalelo](https://github.com/JulianoRez/TrabalhoParalelo)) foi recusado porque o sequencial roda em milissegundos. O monitor perguntou: "precisa mesmo paralelizar?" e "se roda uma vez e leva algumas horas, qual o problema?".
2. Fiz um levantamento de temas ([docs/escolha-do-tema.md](docs/escolha-do-tema.md)) e testei os três melhores no meu PC, com testes rodando à noite de 6 a 9/11:
   - **Hub labeling (PLL):** estourou os 30 GB de RAM. No LiveJournal, o sistema matou o processo em 1h59, e no Pokec ele chegou a 29 GB sem terminar. Ficou de lado.
   - **PC-stable:** passou de 3 h, mas descartamos. Além disso, do nível 7 ao 10 sobram as mesmas 633 arestas, então seria fácil perguntarem "por que não limitar o nível?".
   - **Ciclos temporais:** o sequencial leva horas e o paralelo pronto dá quase 10× de ganho. **Escolhido.**

## O problema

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

Não está neste repo. Usamos o código da IBM do artigo do SPAA 2022: [github.com/IBM/parallel-cycle-enumeration](https://github.com/IBM/parallel-cycle-enumeration), commit `683db67`. Ele tem o melhor sequencial e um paralelo pronto:

| `-algo` | o que é |
|---|---|
| 9 | **2SCENT, 1 thread: o sequencial de referência.** O 10 é mais rápido em janela pequena, mas estoura a RAM em janela grande. |
| 4 | Johnson temporal paralelo, granularidade grossa (IBM) |
| 5 | Johnson temporal paralelo, granularidade fina (IBM): o que deu 9,8× |

Como compilei (precisa de `gcc`, `cmake`, `make`, `curl`):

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

## Números (meu PC: Ryzen 7 7800X3D, 8 núcleos/16 threads, 30 GB)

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

O código da IBM é a referência, **não é o nosso trabalho**. Precisamos de uma versão paralela nossa, comparada com o 2SCENT (`-algo 9`), que é o melhor sequencial. Proposta, em ordem; se faltar tempo, corta de baixo para cima:

1. **Versão nossa em OpenMP, granularidade grossa.**
   - Para cada aresta inicial `(s → v, t0)`, faz uma DFS temporal: sai de `v`, só anda por arestas com tempo maior que o da anterior e ≤ t0 + δ, sem repetir vértice, e conta um ciclo quando volta a `s`.
   - Paraleliza o laço das arestas iniciais com `#pragma omp parallel for schedule(dynamic)`, com um histograma por thread somado no fim.
   - **Dica importante:** agrupar as arestas paralelas. Anda sempre pelo menor tempo possível e, ao fechar o ciclo, conta quantas combinações de tempos crescentes existem (a IBM faz isso no `recordBundledCycle`). Sem isso, contar 4 trilhões de ciclos um por um não termina.
   - **Validar** com a mesma contagem do `-algo 9`, começando pelas instâncias com poucos ciclos:

     | Instância | Ciclos esperados |
     |---|---|
     | wiki-talk, 1 h | 1.024.678 |
     | wiki-talk, 12 h | 2.061.369 |
     | bitcoinalpha, 1500 h | 4.481.361 |
     | mathoverflow, 144 h | 12.826.458 |
2. **Mostrar o desbalanceamento.**
   - Medir o tempo por aresta inicial e por thread.
   - Fazer a curva de speedup com 1, 2, 4, 8 e 16 threads no wiki-talk com δ = 72 h (17 min no sequencial).
   - O esperado é que poucas arestas concentrem quase todo o trabalho e a granularidade grossa pare de escalar. Comparar com a IBM grossa (`-algo 4`) e fina (`-algo 5`).
3. **Melhorar o balanceamento.** Quebrar as buscas grandes em `#pragma omp task` nos primeiros níveis da DFS e deixar o runtime fazer work stealing. É a ideia da versão fina da IBM, só que bem mais simples.
4. **MPI entre dois PCs.** O professor escreveu que "a maioria dos casos fica mais interessante para paralelização em memória distribuída (MPI) ou para GPUs".
   - Dividir as arestas iniciais entre os processos, com OpenMP dentro de cada um e `MPI_Reduce` no histograma.
   - Testar divisão estática contra mestre-trabalhador, o que conversa com o item 2.
   - Os dois PCs precisam do mesmo arquivo de grafo, no mesmo caminho.
5. **Medições finais e slides.**

GPU fica de fora: não dá tempo, e o cuGraph já faz ciclos com limite de tamanho.

### Divisão e prazo (sugestão, muda à vontade)

| Quando | Frente 1 | Frente 2 |
|---|---|---|
| sáb 21 e dom 22 | item 1: versão OpenMP + validação | compilar o código da IBM no segundo PC, baixar wiki-talk, bitcoinalpha e mathoverflow, rodar `-algo 9`, `4` e `5` e montar a tabela de referência; instalar MPI (`sudo apt install mpich`) |
| seg 23 | item 3 | item 4: MPI em cima da versão OpenMP |
| ter 24 | item 2 + medições finais | slides |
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
