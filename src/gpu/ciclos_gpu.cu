// Contagem de todos os ciclos temporais na GPU (CUDA), com a mesma definição e a mesma saída de src/cpu/sequencial.cpp:
// a DFS de cada aresta inicial com poda R∞, aqui feita por warps (32 threads seguem um caminho juntas). O algoritmo
// está em dfs.cuh.
//
// Compilar (CUDA 12, RTX 4070 = sm_89):
//   nvcc -O3 -std=c++17 -arch=sm_89 -Isrc -Xcompiler -fopenmp src/gpu/ciclos_gpu.cu -o build/ciclos_gpu -lgomp
// Rodar:
//   ./build/ciclos_gpu -f grafo.txt -tw 72 [-bundles 1] [-poda 0] [-balde 3600]
// Saída: histograma no formato da IBM (stdout); tempos e contadores no stderr. O tempo justo da GPU é
// "copia para a GPU" (preparação no host e subida) + "contagem".
// Códigos de saída: 0 ok; 2 INCONCLUSIVO (caminho com mais de DMAX arestas); 3 filas de tarefas cheias;
// 4 TRANSBORDOU (alguma contagem passou de 2^64 − 1).

#include <cstdio>
#include <cstdlib>

#define CK(x)                                                                                   \
    do {                                                                                        \
        cudaError_t e_ = (x);                                                                   \
        if (e_ != cudaSuccess) {                                                                \
            fprintf(stderr, "CUDA %s:%d: %s\n", __FILE__, __LINE__, cudaGetErrorString(e_));   \
            exit(1);                                                                            \
        }                                                                                       \
    } while (0)

constexpr int DMAX = 256;  // maior caminho seguido; acima disso a execução termina como INCONCLUSIVO, sem total

#include "dfs.cuh"

int main(int argc, char **argv) {
    Opcoes o = le_opcoes(argc, argv);
    return dfs::roda(o);
}
