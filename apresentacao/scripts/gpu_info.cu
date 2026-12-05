// Propriedades da GPU usadas no dossiê (só consulta, não mede nada).
#include <cstdio>
int main() {
    cudaDeviceProp p;
    cudaGetDeviceProperties(&p, 0);
    printf("nome %s | cc %d.%d | SMs %d | warp %d | max threads/SM %d | regs/SM %d | shared/SM %zu KB | shared/bloco %zu KB | L2 %d KB | memoria %.1f GB | barramento %d bits\n",
           p.name, p.major, p.minor, p.multiProcessorCount, p.warpSize, p.maxThreadsPerMultiProcessor,
           p.regsPerMultiprocessor, p.sharedMemPerMultiprocessor / 1024, p.sharedMemPerBlock / 1024, p.l2CacheSize / 1024,
           p.totalGlobalMem / 1e9, p.memoryBusWidth);
}
