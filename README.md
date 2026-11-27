Já adicionei o algoritmo sequencial em /src. Expliquei lá mais ou menos. Podemos fazer sua tarefa ser paralelizar ele com openmp, eu faço na gpu.

| Instância | IBM sequencial (2SCENT, 1 thread) | IBM paralelo (16 threads) | Nosso sequencial (1 thread) |
|---|---|---|---|
| wiki-talk, δ = 72 h | 17 min 2 s | 1 min 31 s | 9,4 s |
| bitcoinotc, δ = 1000 h | 32 min 4 s | 4 min 38 s | 2 min 53 s |
| bitcoinalpha, δ = 3000 h | 1 h 13 min | 10 min 36 s | 5 min 49 s |
| stackoverflow, δ = 24 h | 2 h 19 min | 12 min 2 s | 47,7 s |
| stackoverflow, δ = 66 h | > 1 h 44 min | > 2 h | 1 h 16 min |
| wiki-talk, δ = 144 h | 6 h 11 min | 36 min 21 s | 7 min 13 s |
| superuser, δ = 168 h | > 1 h | 28 min 46 s | 17 min 38 s |
| nlwiki, δ = 1000 s | > 1 h | 22 min 37 s | 16 min 20 s |
| mathoverflow, δ = 288 h | > 1 h | 16 min 27 s | 14 min 3 s |
| askubuntu, δ = 336 h | > 1 h | 9 min 41 s | 7 min 4 s |
| higgs, δ = 72 h | 14 min 5 s | 1 min 31 s | 2 min 16 s |
| email-eu, δ = 144 h | 36 min 25 s | 3 min 59 s | 5 min 56 s |
| email-eu, δ = 72 h | 47,7 s | 4,9 s | 4,5 s |
| collegemsg, δ = 48 h | 8,1 s | 0,96 s | 1,0 s |
| aml-hi-medium, δ = 720 h | 47,5 s | 9,6 s | 35,9 s |
