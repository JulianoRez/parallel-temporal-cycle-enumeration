# Intensidade aritmética e gargalo da GPU (Nsight Compute, 02/12/2026)

Medido com `scripts/mede_ncu.sh` (Nsight Compute 2025.2.1, `sudo`, relógios travados pelo próprio ncu), binário
`build/ciclos_gpu` da bateria 16. Todas as contagens conferem (wiki-talk 72 h 227.846.710; bitcoinotc 1000 h
1.165.283.683). Os números saem de `*.raw.csv` (`ncu --import X.ncu-rep --csv --page raw`).

O kernel não executa nenhuma instrução de ponto flutuante (`smsp__sass_thread_inst_executed_op_fp32_pred_on` = 0), então a
intensidade em FLOP/byte é zero; abaixo ela vai em instruções de thread por byte.

| Caso | Kernels | Instruções por byte da DRAM | por byte da L2 | Banda da DRAM (% do pico) | L2 (% do pico) | Cálculo do SM (% do pico) | Emissão (% do pico) | Warps ativas (máximo) | Acerto na L2 | Principal espera (ciclos por instrução emitida) |
|---|---|---|---|---|---|---|---|---|---|---|
| wiki-talk 72 h, fase 1 | 2 bloco + 2 warp | 11 a 38 | 2,1 a 3,3 | 4,7% a 18,7% | 23% a 44% | 11% a 13% | 12% a 15% | 38% a 40% (41,7%) | 88% a 93% | memória (long scoreboard) 15,6; barreira 12,6 |
| aml 720 h, fase 1 | 1 bloco + 1 warp | 1,2 a 2,6 | 0,9 a 1,5 | 25% a 26% | 22% a 26% | 2% a 5% | 1,6% a 3,5% | 31% a 42% (41,7%) | 65% a 75% | memória (long scoreboard) 164 |
| bitcoinotc 1000 h, ondas da fase 2 | 3 ondas | ~3.700 | 16 | 0,3% | 33% | 63% | 63% | 66,6% (66,7%) | 99,3% a 99,6% | memória 4,4; espera fixa 3,1 |

Leitura:
- Nenhum caso satura a banda da DRAM (no máximo 26%). Na fase 1 o SM fica quase parado (2% a 13% do cálculo) e as warps
  esperam a memória: é latência, não banda nem conta. A ocupação fica no teto que os registradores permitem (96 por
  thread → 41,7% das warps).
- Nas ondas do bitcoinotc o grafo cabe na L2 (99,5% de acerto) e a DRAM fica parada; o SM emite em 63% do pico, o caso mais
  perto de um teto. Mas, pelo perfil do bloco D, só 13,9% das lanes têm aresta útil em cada passo: muita instrução, pouco
  trabalho útil por instrução.
Mais contadores, por kernel (mesmos `*.raw.csv`; faixa = mínimo a máximo entre os lançamentos):

| Caso | Registradores por thread | Warps prontas por ciclo, por escalonador (`smsp__warps_eligible`) | Threads com predicado ligado por instrução de warp (de 32) | Espera de memória (long scoreboard), por modo | Espera de barreira, por modo |
|---|---|---|---|---|---|
| wiki-talk 72 h, fase 1 | 96 (limite de 5 blocos de 128 por SM) | 0,13 (bloco) a 0,17 (warp) | 21,4 a 21,6 (bloco); 20,1 a 20,2 (warp) | 9,0 a 9,2 (bloco); 22,1 a 22,2 (warp) | 24,1 a 24,4 (bloco); 0,9 (warp) |
| aml 720 h, fase 1 | 96 | 0,036 (bloco); 0,016 (warp) | 25,4 (bloco); 24,9 (warp) | 102 (bloco); 226 (warp) | 32 (bloco); 1,0 (warp) |
| bitcoinotc 1000 h, ondas | 64 (limite de 8 blocos) | 1,18 a 1,20 | 22,7 | 4,4 | 0,0 |

- As esperas são `smsp__average_warps_issue_stalled_*_per_issue_active` (warps paradas por ciclo de emissão), que o
  Nsight mostra como ciclos por instrução emitida.
- 22,7 de 32 threads por instrução nas ondas (71%) contra 13,9% das lanes com aresta no perfil instrumentado (bloco D):
  o warp quase não diverge, mas a maior parte do que as lanes executam não é exame de aresta.
- Perfil por etapa do sequencial (`sequencial_perfil`, contador de ciclos do processador, E1 em
  `apresentacao/medicoes/exp/brutos`, 3 repetições, variação ≤ 0,3 ponto): busca reversa + limpeza dos vetores =
  77,7% (wiki-talk 72 h), 83,9% (stackoverflow 24 h) e 98,5% (aml 720 h) da contagem; busca em profundidade = 99,4%
  (higgs 72 h) e 100,0% (bitcoinotc 1000 h).
- Pico da DRAM implícito nos contadores: ~492 GB/s. O equilíbrio do roofline em instruções fica perto de 22 instruções por
  byte (emissão de 1 instrução de warp por ciclo em cada um dos 184 escalonadores, ~1,8 GHz, ÷ 492 GB/s); estimativa,
  não medida diretamente.
