# Notas do apresentador do deck novo (versão de 01/12/2026: sem o nome 2SCENT; IBM só na comparação com a literatura)

> **Versão em uso desde 02/12:** aba "Roteiro de fala" do guia de estudo, com fala, frase-chave e "aponte para" por slide,
> tempos reequilibrados para ~135 palavras por minuto (total 14:05) e a tabela de quando usar cada reserva. Este arquivo
> ficou como a versão de 01/12.

Deck: https://docs.google.com/presentation/d/1RtzMMq9PI1yo7Aog1XnaZ7ZZf0sTOLer1QtZ4HB2M6M/edit

23 slides de fala (marcas somam 13:55) e 9 de reserva. A linha de base de todo speedup é o nosso sequencial, já com
R∞; o algoritmo antigo aparece como ponto de partida (slide 4), na corretude (slide 8) e no ganho do algoritmo medido à parte (slide 9); a IBM aparece só na comparação com a literatura (slide 13). A versão
anterior do deck, com IBM e 2SCENT, está na cópia "Backup 01-12 antes de tirar IBM e 2SCENT" no Drive.

## 1. (capa)

[0:00–0:25] Boa tarde. Eu sou o Juliano; este trabalho é meu e do Miguel. Contamos ciclos temporais em paralelo, na CPU com OpenMP e na GPU com CUDA. A ideia central cabe numa frase: trocar a poda que a busca escreve enquanto anda por uma poda estática e compartilhada é o que deixa a contagem paralelizável.

## 2. Queremos contar todos os ciclos temporais simples de um grafo dentro de uma janela δ

[0:25–1:05] O objeto é um grafo dirigido em que cada aresta tem um instante. Um ciclo temporal sai de s e volta a s com instantes estritamente crescentes, dentro de uma janela δ, sem repetir vértice. No exemplo, com δ igual a 4, o ciclo azul vale: 1, 2, 4. Esse exemplo volta daqui a pouco. A saída é o histograma por tamanho. A motivação é detectar lavagem: dinheiro que circula e volta à origem rápido.

## 3. Com a janela δ, o número de ciclos cresce mais de 10⁸ vezes: por isso contamos, sem listar

[1:05–1:35] Por que é difícil: o número de ciclos explode com a janela. No stackoverflow, de 12 milhões com 12 horas para 3 quatrilhões com 72. No bitcoinotc, dobrar a janela de 500 para 1000 horas multiplica os ciclos por mais de 300. Listar um por um é inviável; por isso o programa devolve só quantos há de cada tamanho.

## 4. O algoritmo sequencial: uma DFS por aresta inicial, com uma poda que a própria busca escreve e desfaz

(Slide `pseqg`: o grafo do exemplo na mesma posição do slide 5, com c e d visitados e as anotações "inútil a partir de 3" e "inútil a partir de 5".)

[1:35–2:20] O ponto de partida é o algoritmo sequencial de Kumar e Calders. Para cada aresta inicial, uma busca em profundidade segue arestas com instantes crescentes até o fim da janela e conta um ciclo quando volta a s. No exemplo, saindo de s no instante 1, a busca vai de a para b e volta a s: um ciclo. Depois entra em c e em d, não acha volta e anota: d é inútil a partir de 5, c a partir de 3. Se o caminho muda, listas de desbloqueio apagam essas anotações. Esse estado muda a cada passo e pertence a uma busca: para dividir uma busca longa entre threads, seria preciso copiá-lo.

## 5. Para poder dividir qualquer busca, a poda sai da DFS: R∞, um limite calculado uma vez por grupo

[2:20–3:15] A nossa mudança: tirar a poda de dentro da busca. Agrupamos as arestas iniciais por origem e hora. Para cada grupo, R∞ de x é a última hora em que dá para sair de x e ainda voltar a s dentro da janela; deixa repetir vértice, então é um limite otimista. Daí o lema: se R∞ de w é no máximo t, a aresta para w no instante t não fecha ciclo nenhum. No mesmo exemplo, a aresta para c é podada antes de a busca entrar, e d nem é visitado; no slide anterior, a busca entrava nos dois. R∞ sai de uma BFS reversa até o ponto fixo e, depois disso, só é lido.

## 6. Por ser estático e só lido, R∞ deixa as buscas independentes; a poda do sequencial não

[3:15–3:40] Lado a lado: a poda do sequencial muda a cada passo e pertence a uma busca; dividir essa busca exige copiar ou sincronizar estado. R∞ não muda e todos leem; para dividir uma busca basta entregar um pedaço da pilha. O preço é um limite mais frouxo, porque ignora o caminho.

## 7. Metodologia: uma máquina, 16 instâncias e speedup sobre o nosso sequencial, já com R∞

[3:40–4:20] Como medimos. Uma máquina só, ociosa, CPU e GPU medidas em separado. Três tipos de grafo vão voltar: as redes grandes, stackoverflow e wiki-talk; o bitcoinotc e o higgs, com o trabalho concentrado em poucas buscas longas; e o aml, de transações sintéticas, em que quase tudo é a BFS reversa. Todo speedup paralelo é sobre o nosso sequencial, já com R∞, e não sobre o algoritmo antigo; o ganho do algoritmo aparece à parte, daqui a dois slides. T₁ é o mais rápido de três programas sequenciais; o paralelo com 1 thread é de 3 a 12 por cento mais lento e inflaria os números.

## 8. Corretude: o mesmo histograma em todas as versões, inclusive nos caminhos raros que forçamos de propósito

[4:20–4:40] Corretude, em três frases. Todas as versões dão o mesmo histograma, em 1.432 execuções, e ele bate com implementações do algoritmo original em 234 grafos sintéticos e em 10 instâncias reais. Forçar os caminhos raros da GPU pegou um bug nosso, já corrigido. E 5 erros inseridos de propósito no código foram todos pegos pelos testes.

## 9. Ganho do algoritmo em 1 thread: 11× na mediana, mas uma thread ainda não basta

[4:40–5:20] Antes do paralelismo, o ganho do algoritmo, medido à parte: o sequencial original contra o nosso, os dois em 1 thread e com o mesmo histograma. Na mediana, a poda nova é 11 vezes mais rápida. Os dois pontos lá em cima são grafos em que quase nenhum caminho volta à origem: o original entra nesses becos e examina centenas de vezes mais arestas, e é isso que o losango mostra. No outro extremo, o aml quase empata. Mas o número de ciclos cresce mais rápido do que qualquer poda corta: no stackoverflow, o nosso sequencial vai de 15 segundos com 12 horas de janela a 5 horas e meia com 72. Por isso ainda precisamos paralelizar.

## 10. CPU: quando alguma thread fica ociosa, a busca em andamento doa subárvores da sua DFS

[5:20–6:00] Na CPU, como nada mutável é compartilhado, dá para dividir até uma busca só. Os grupos vão em lotes de 16, na ordem da memória. A cada 128 passos a DFS olha se há thread ociosa; se houver, o nível mais raso da pilha vira uma task do OpenMP. No desenho, a thread 0 fica com a esquerda e as outras subárvores são doadas. Sem trava nenhuma na poda. Essa versão é do Miguel.

## 11. Sem doação, um único grupo pesado prende uma thread e o speedup para em 3,5×; com doação, chega a 9,7×

[6:00–6:35] Por que dividir uma busca importa: com um grupo por vez, o bitcoinotc para em 3,5 vezes, porque a thread que pega um grupo gigante fica sozinha; o desbalanceamento é 3,2. Com doação, 9,7 vezes e desbalanceamento 1,01. E é adaptativo: 21 mil doações aqui, nenhuma onde os grupos já equilibram.

## 12. Escalabilidade forte: eficiência de 71% a 90% em 8 núcleos; o SMT acrescenta de 6% a 42%

[6:35–7:15] Escalabilidade forte em cinco instâncias. Até 8 threads, uma por núcleo, eficiência de 71 a 90 por cento; Karp e Flatt dão fração serial de 1,6 a 5,7 por cento. De 9 a 16, as threads dividem núcleo com o SMT: a eficiência cai, mas o speedup ainda sobe, de 6 por cento no aml a 42 por cento no bitcoinotc. Com 16 threads, de 7 a 9,7 vezes. O stackoverflow fica abaixo das outras porque monta os 32 milhões de grupos em série: 1,07 segundo.

## 13. Comparação com a literatura: no paralelismo, ficamos no patamar da IBM; a vantagem de tempo vem do algoritmo

[7:15–7:55] Comparação com a literatura: a versão paralela da IBM, na mesma máquina, com 16 threads. As duas primeiras colunas são os tempos: no stackoverflow, 12 minutos contra 6 segundos; no bitcoinotc, 4 minutos e meio contra 18 segundos. As duas últimas mostram de onde vem essa diferença: cada speedup sobre o próprio sequencial fica no mesmo patamar, de 4,9 a 11,2 vezes na IBM e de 7 a 9,7 nas nossas. Então a diferença de tempo vem do algoritmo do slide 9, não de um paralelismo melhor. Na GPU, não encontramos contagem exata de ciclos temporais publicada para comparar.

## 14. Contenção: na CPU, pegar 16 grupos por vez basta; na GPU, de 0,006% a 4,6% dos atomicMax perdem a disputa

[7:55–8:30] Contenção. Na CPU, o único ponto disputado é o fetch_add da fila de grupos, que nunca falha nem refaz trabalho: o custo é a disputa pela linha de cache. Pegando 16 grupos por vez, o stackoverflow cai de 7,9 para 6,0 segundos, e mais que isso quase não muda; alinhar os atômicos não muda nada. Na GPU, lote maior piora. A disputa da GPU está na BFS reversa: de 0,006 a 4,6 por cento dos atomicMax perdem para um valor maior, e quem perde só descarta.

## 15. GPU: cada warp executa uma DFS, e suas 32 lanes avaliam 32 arestas de saída por passo

[8:30–9:15] Nossa GPU: cada warp, 32 threads, faz uma DFS. Num passo, olha 32 arestas de saída, uma por lane. Cada lane decide sozinha: fecha em s e conta, é podada por R∞ ou por repetir vértice, ou vira candidata. A warp desce na primeira candidata e guarda as outras numa máscara. O caminho fica numa hash em memória compartilhada, e R∞ é calculado na própria GPU.

## 16. Balanceamento na GPU: grupos que estouram o orçamento viram tarefas redistribuídas em ondas

[9:15–9:50] Balanceamento na GPU, e é aqui que a poda estática paga: como ninguém escreve em R∞, uma busca longa pode ser repartida entre warps. Na fase 1, cada vaga pega um grupo da fila e faz a BFS reversa e a DFS. Grupo que passa de 32 mil passos ou de 100 milissegundos vira tarefas, e na fase 2 todas as warps as consomem em ondas; quando um quarto fica ocioso, as pilhas são refatiadas. Bloco ou warp é escolhido sozinho, a no máximo 1,19 vez do melhor modo fixo.

## 17. Perfil: nas instâncias pesadas, as ondas da fase 2 ocupam de 73% a 99,9% do tempo da GPU

[9:50–10:25] Profiling: onde vai o tempo da GPU. Nas instâncias pesadas, a fase 2 é de 73 a 99,9 por cento do tempo: sem as ondas, um grupo longo seguraria uma warp sozinha e o resto da GPU ficaria parado. A coluna da direita é o que falta: só 14 a 54 por cento das lanes têm aresta em cada passo. Esse é o próximo alvo.

## 18. Escala na GPU: o tempo cai quase na proporção das vagas até a placa saturar, perto de 512

[10:25–11:00] Escala da GPU até saturar, variando o número de buscas simultâneas. Na fase 1, o tempo cai quase na proporção, o tracejado, até umas 512 vagas no wiki-talk, e para. O stackoverflow não passa de cerca de 455 vagas porque as tabelas R∞ ocupam a memória. O aml, no modo bloco, rende mais com 64 blocos, 4,9 segundos, abaixo dos 16 threads, e piora com mais. Na fase 2, de 1 a 8 blocos por SM, o bitcoinotc fica 5,2 vezes mais rápido.

## 19. Quanto maior a janela, maior a vantagem da GPU: de 2,1× a 3,9× sobre os 16 threads

[11:00–11:40] O resultado principal, no stackoverflow, em escala log, com as três versões: 1 thread, 16 threads e GPU. A vantagem da GPU sobre os 16 threads cresce com a janela, de 2,1 para 3,9 vezes, porque janela maior dá mais trabalho para as ondas. Com 72 horas, 3 quatrilhões de ciclos: 5 horas e meia em 1 thread, 38 minutos com 16, menos de 10 minutos na GPU.

## 20. Limites: pouco trabalho, BFS reversa dominante e a leitura sequencial do arquivo

[11:40–12:20] Três limites, cada um com a causa medida. Pouco trabalho: no collegemsg e no wiki-talk com 1 hora, a CPU termina em décimos de segundo, e só copiar o grafo para a GPU já custa mais que contar. BFS reversa dominante: no aml são 8,7 bilhões de arestas no reverso contra 3,7 milhões na DFS; com um balde do tamanho da janela, cai para 0,71 segundo com 16 threads e 1,45 na GPU, contando a cópia. E a leitura: o arquivo do stackoverflow tem 1,2 GB e leva 11 segundos para ler, em uma thread. Ponta a ponta, o ganho da GPU no stackoverflow com 24 horas cai de 22 para 4,4 vezes. É a lei de Amdahl; paralelizar a leitura é o próximo passo óbvio.

## 21. O que não funcionou, e o que cada tentativa ensinou

[12:20–12:55] O que não funcionou explica o desenho final. A primeira GPU, por fronteira nível a nível como no Gunrock, ganhava só 1,03 a 1,27 vez da CPU: fronteiras estreitas e fundas, centenas de milhares de lançamentos. Daí a DFS por warp. Dois caminhos por warp quase dobram as lanes ativas, mas ficam mais lentos: os caminhos divergem e a hash dobra a memória compartilhada. E 8 blocos por SM derramam registradores na conta das arestas paralelas.

## 22. De 2 min 53 s a 9,6 s: quanto rendeu cada decisão de paralelismo

[12:55–13:30] Para juntar tudo numa figura, o bitcoinotc, a partir do nosso sequencial: 2 minutos e 53 segundos. Em azul, a CPU: 16 threads com um grupo por vez dão 3,5 vezes; a doação de subárvores, mais 2,8. Em laranja, a GPU: a primeira, por fronteira, mal passa a CPU; a DFS por warp com ondas dá mais 1,9 vez. Do sequencial até a GPU, 18 vezes.

## 23. Lição central: em busca exponencial, o que paraleliza é o estado da poda, não o laço

[13:30–13:55] Fechando com o que aprendemos. Em busca exponencial, o que define se dá para paralelizar é o estado da poda: estático e compartilhado, cada busca vira divisível, sem trava e sem copiar estado. Balanceamento dinâmico não é opcional: um grupo segura uma thread, uma busca segura a GPU. E na GPU o limite é ocupação, não conta. Os próximos passos são a leitura paralela, o balde por instância e formalizar a exatidão. Obrigado.

## 24. Tempos medidos (1 de 2): a GPU é a mais rápida em 14 das 16 instâncias

Reserva: primeira metade da tabela de tempos, com as três versões nossas.

## 25. Tempos medidos (2 de 2): os 16 threads vencem a GPU só no collegemsg e no aml

Reserva: segunda metade. As duas linhas destacadas são as únicas em que a CPU com 16 threads vence a GPU, pelos motivos do slide de limites.

## 26. Linha de base: os três sequenciais fazem o mesmo trabalho, e T₁ é o mais rápido de cada linha

Reserva, se perguntarem sobre a linha de base. Medimos três programas sequenciais no mesmo núcleo: o sequencial do repositório, o paralelo com 1 thread e a versão anterior, kdfs. Os três examinam exatamente as mesmas arestas. T1 é o mais rápido de cada linha. O paralelo com 1 thread é de 3 a 12 por cento mais lento; se usássemos ele como base, os speedups ficariam inflados nessa proporção.

## 27. Perfil com 1 thread: em três instâncias, de 68% a 81% do tempo vai para a BFS reversa que monta R∞

Reserva, se perguntarem onde vai o tempo sequencial. Medido com contador de ciclos em cada etapa. No wiki-talk, no stackoverflow e no aml, a maior parte é a BFS reversa que monta R∞; no higgs e no bitcoinotc, quase tudo é a busca. A leitura do arquivo pesa 19 por cento no stackoverflow, o que explica o limite ponta a ponta.

## 28. Escalonamentos testados: só as tarefas com doação ficam balanceadas em todas as instâncias

Reserva, se perguntarem por que tarefas e não um schedule do OpenMP. Medimos static, guided e dynamic sobre os grupos e as tarefas com doação, com 16 threads, nesta máquina. Static e guided desbalanceiam onde há grupos gigantes: no bitcoinotc com guided, a thread mais lenta trabalha 8,4 vezes a média. Dynamic resolve os grafos equilibrados, mas não quebra um grupo gigante: 3,5 vezes no bitcoinotc e 5,3 no higgs. Só as tarefas ficam com desbalanceamento de 1,00 a 1,02 em todas, e são as mais rápidas nas cinco.

## 29. Contar arestas paralelas em bloco rende até 51× na CPU e 93× na GPU

Reserva, se perguntarem como 3 quatrilhões de ciclos cabem em 10 minutos. Arestas paralelas entre o mesmo par de vértices andam juntas: só a primeira depois da chegada entra na DFS, e no fechamento uma programação dinâmica conta quantas sequências de instantes crescentes existem. Onde há muitas paralelas o ganho é enorme, 51 vezes na CPU no email-eu e 93 vezes na GPU no higgs. Nos bitcoins não há nenhuma, então o agrupamento só custa uns 20 a 30 por cento, e eles rodam sem agrupar.

## 30. O tamanho do balde troca BFS reversa por DFS; no aml, balde = δ deixa a GPU 6× mais rápida

Reserva, se perguntarem pelo tamanho do balde. O grupo é a origem mais um balde de tempo, e R∞ é calculado uma vez por grupo. Balde menor deixa o limite mais justo, mas repete mais BFS reversas. No aml, quase tudo é BFS reversa, então um balde do tamanho da janela corta de 8,7 para 1,3 bilhão de arestas e os tempos caem para menos de um segundo. Nas outras instâncias o melhor balde é outro; escolher o balde automaticamente é trabalho futuro.

## 31. Ablações da GPU: escolher bloco ou warp por instância evita perdas de até 1,43×

Reserva, se perguntarem pelas escolhas da GPU. O padrão, auto, alterna bloco e warp nos quatro primeiros lançamentos e fica com o de maior vazão. Forçar só bloco chega a 1,43 vez mais lento no stackoverflow; forçar só warp, 1,36 no aml. No wiki-talk a warp forçada é um pouco melhor que o auto, porque a instância é curta e a amostragem pesa. Tirar o orçamento chega a 1,27 vez mais lento, e alongar o prazo para 1 segundo, a 1,28.

## 32. No wiki-talk, a GPU só passa os 16 threads a partir de δ = 72 h

Reserva: a mesma curva no wiki-talk. Com janelas pequenas a contagem é tão rápida que a cópia para a GPU domina, e a CPU ganha. A partir de 72 horas a GPU passa, e com 144 horas ela é cerca de 3 vezes mais rápida que os 16 threads.
