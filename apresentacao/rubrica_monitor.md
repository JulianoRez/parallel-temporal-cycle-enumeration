# Rubrica do monitor — o que ele elogia, critica e pergunta

Fonte: transcrições de áudio (muito quebradas) de duas aulas de apresentações da disciplina Programação e Arquitetura de Computadores Paralelos (DCC/UFMG). Itens marcados com **(inferido)** dependem de trechos ambíguos da transcrição; os demais aparecem com clareza.

O padrão geral: **speedup alto não impressiona esse monitor. O que impressiona é explicar cada curva e comparar de forma justa.**

---

## 1. Comparação justa (o tema que ele mais repete)

- Speedup sempre contra a **melhor versão sequencial disponível**. Nunca contra a versão paralela rodando com 1 thread, que é mais lenta por causa de atômicos e sincronização. Ele elogiou uma aluna que mostrou os dois baselines e explicou a diferença.
- **Separar ganho algorítmico de ganho de paralelismo.** Se você mudou o algoritmo (ordem das operações, poda, estrutura de dados), isso é otimização sequencial e vira o novo baseline. Ele decompôs ao vivo um "14x com 3 threads": uns 3x eram paralelismo e o resto era mudança de algoritmo.
- Comparar métodos diferentes ("150x mais rápido que o outro método") **não é speedup de paralelismo**.
- **Número estranho** (speedup superlinear, salto inesperado) é pergunta garantida. Explique na apresentação e no relatório.
- **Tempo ponta a ponta.** O trabalho mais elogiado mostrou por conta própria que o speedup cai ao incluir leitura e escrita (de 12x para 3x).
- **Comparar com a literatura** (implementações existentes) e com uma versão paralela em CPU, não só com o sequencial. Ele perguntou sobre isso.

## 2. Explicar o porquê, não só mostrar speedup

- Criticou um aluno que mostrou só speedup e não soube explicar por que saturou em ~3,6x.
- Pediu **gráfico de eficiência**: "até quando vale a pena?".
- Citou escalabilidade e causas de saturação, como fração serial, memória e comunicação **(inferido)**.
- Para cada gráfico, **diga o formato da curva** (proporcional, exponencial, satura, tem descontinuidade) e **explique o porquê**. É a descontinuidade que ele quer ver explicada. Pergunta típica: "o que você aprendeu com esse resultado?".
- **Profile antes de otimizar**: "se você não sabe onde está o problema, não tem como resolver". Ele elogiou isso e recomendou para a turma toda.
- **Arquitetura da máquina** (núcleos físicos, threads, sockets) em slide, relacionada com o formato das curvas. Ele perguntou isso diretamente.
- **Escalabilidade até saturar.** Num trabalho de GPU, sugeriu aumentar o número de blocos (estava fixo em 128) para ver onde a curva para.

## 3. Métricas que só existem no paralelismo

- **Taxa de falha/conflito** das tentativas concorrentes: quantas operações falham por disputa entre threads, em função do número de threads e do tamanho da instância. Disse que sugeriria isso a todos. Se a taxa for baixa (por exemplo 2%), isso prova que a condição de corrida não pesa no desempenho.
- **Contenção e false sharing.** Elogiou quem diagnosticou e corrigiu: alinhamento à linha de cache e uma thread "dona" para cada contador compartilhado.
- **Balanceamento de carga mostrado em gráfico.** No trabalho mais elogiado: tempo de término por bloco, estático contra dinâmico (fila global de tarefas).
- **Parâmetros justificados.** No trabalho mais elogiado, o limiar adaptativo foi comparado com o melhor valor fixo possível, ficando a cerca de 1,2x dele.

## 4. Corretude e qualidade

- Se condições de corrida mudam o resultado, mostre que os resultados continuam próximos e deixe explícito qualquer trade-off entre qualidade e desempenho.
- Elogiado: uma regra explícita de **resultado idêntico ao sequencial**, verificada com testes. O grupo inseriu erros de propósito para provar que os testes os pegavam.

## 5. Coerência do trabalho

- **Mesmas instâncias em todos os experimentos.** Quando cada experimento usava uma base diferente, ele disse que "parece dois trabalhos separados".
- **Uma máquina só.** Mencionar que rodou em duas GPUs sem explicar a diferença virou pergunta. Diga "meus dados são desta máquina".
- **Justificar escolhas artificiais do setup.** Ele questionou um grupo sobre O_DIRECT: "isso é muleta para a disciplina; na vida real seria diferente" **(inferido)**.

## 6. Forma dos slides

- **No máximo 1 ou 2 gráficos por slide.** Um slide com 8 gráficos levou bronca, e ele disse que já tinha avisado a turma.
- **Frase de conclusão embaixo de cada gráfico.** Foi o elogio de forma mais forte: "estou na quarta apresentação, com a cabeça fritando, e entendi".
- **Slides visualmente limpos**, sem números amontoados.
- O gráfico deve estar na tela quando você fala dele **(inferido)**. Se for desenhar no quadro, ensaie o desenho.
- Conceito novo (por exemplo, "burst") ganha uma figura simples para ilustrar.
- Ele elogiou a introdução e a contextualização em mais de uma apresentação.

## 7. Postura e conteúdo

- **Respeitar o tempo.** Foi o único defeito apontado num trabalho que ele chamou de excelente.
- **Cortar o que não terminou.** Experimento inacabado "merecia no máximo uma linha em trabalhos futuros", não um slide.
- **Ideia testada que não funcionou, apresentada como resultado, é valorizada.** Ele chamou de "muito legal" um prefetch especulativo que não deu ganho.
- **Não se diminuir.** "Fui ingênuo de esperar uma política ótima" desagradou: problema difícil raramente tem solução ótima universal, então diga como a solução se comporta. Ao pular algo, diga "é da literatura, usado como comparação", e não "não vou explicar porque demora".
- Valoriza técnicas avançadas pouco usadas (exemplo: io_uring) e pergunta de onde veio a ideia.
- Valoriza problemas difíceis e análise de regimes diferentes (como o comportamento muda com a carga, o tamanho e a configuração).

## 8. As duas apresentações que ele chamou de excelentes

**FP-Growth em GPU** ("apresentação quase perfeita"):
- Profile de cada etapa (leitura, contagem, ordenação, construção, mineração), com o foco onde estava o tempo.
- Ganho isolado de cada técnica, comparado com a alternativa que não funcionou (fila global de tarefas contra cada bloco resolver o seu: 3 a 10x).
- Construção evitando atômicos.
- Gráfico de balanceamento estático contra dinâmico.
- Parâmetro adaptativo comparado com o melhor fixo possível.
- Baselines: sequencial, CPU com OpenMP e implementações da literatura.
- Tempo ponta a ponta, incluindo I/O.
- Saída conferida como idêntica à sequencial.
- Escalabilidade: CPU satura perto de 12 threads, GPU segue escalando.

**LSH com vetores em SSD**:
- Versões incrementais (V0 sequencial como referência, V1 entre consultas, V2 dentro da consulta, V3 I/O assíncrono, V4 prefetch).
- Regra de resultado idêntico, verificada com testes e erros inseridos de propósito.
- Correção de false sharing e de contenção.
- Uso de io_uring.
- Resultado negativo (prefetch) explicado.
- Única crítica: estourou o tempo.

## 9. Perguntas que ele fez (ter resposta pronta)

- Qual a arquitetura da máquina (núcleos, threads, sockets)?
- Por que a curva satura ou muda naquele ponto?
- O speedup é contra qual baseline?
- Quanto do ganho é algoritmo e quanto é paralelismo?
- Qual a condição de parada? O que acontece quando duas threads disputam o mesmo recurso: tenta de novo ou descarta?
- Esse número estranho: o que aconteceu?
- O que você concluiu deste gráfico?
- De onde veio a ideia?
- Fora das restrições da disciplina, na vida real, isso mudaria?
- Comparou com a literatura?
