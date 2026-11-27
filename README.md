Já adicionei o algoritmo sequencial em /src. Expliquei lá mais ou menos. Podemos fazer sua tarefa ser paralelizar ele com openmp, eu faço na gpu.

| Instância | IBM sequencial (2SCENT, 1 thread) | IBM paralelo (16 threads) | Nosso sequencial (1 thread) |
|---|---|---|---|
| wiki-talk, δ = 72 h | 17 min 2 s | 1 min 31 s | 9,4 s |
| bitcoinotc, δ = 1000 h | 32 min 4 s | 4 min 38 s | 2 min 53 s |
| bitcoinalpha, δ = 3000 h | 1 h 13 min | 10 min 36 s | 5 min 49 s |
| stackoverflow, δ = 24 h | 2 h 19 min | 12 min 2 s | 47,7 s |
| stackoverflow, δ = 66 h | > 1 h 44 min | > 2 h | 1 h 16 min |
