# Ciclos temporais: referência na CPU (kdfs) e GPU (ciclos_gpu; -k 0 usa a DFS por warp de src/gpu/dfs.cuh).
#   make            compila os dois em build/
#   make valida     confere as contagens com as da IBM no wiki-talk
#   make testa      compara com a IBM em grafos sintéticos pequenos
#
# CUDA: por padrão usa o toolkit local em .venv-cuda/cuda (CUDA 12.9, instalado sem sudo).
CUDA   ?= $(CURDIR)/.venv-cuda/cuda
NVCC   ?= $(CUDA)/bin/nvcc
DADOS  ?= $(HOME)/teste_ciclos/dados
BUILD  := build

CXXFLAGS  := -O3 -std=c++17 -march=native -fopenmp -Wall -Wextra -Isrc
NVCCFLAGS := -O3 -std=c++17 -arch=sm_89 -lineinfo -Isrc -Xcompiler -Wall,-Wextra,-Wno-unused-parameter,-fopenmp

all: $(BUILD)/kdfs $(BUILD)/ciclos_gpu

$(BUILD)/kdfs: src/cpu/kdfs.cpp src/grafo.hpp | $(BUILD)
	$(CXX) $(CXXFLAGS) $< -o $@

$(BUILD)/ciclos_gpu: src/gpu/ciclos.cu src/gpu/dfs.cuh src/grafo.hpp | $(BUILD)
	$(NVCC) $(NVCCFLAGS) $< -o $@ -L$(CUDA)/lib -lgomp

$(BUILD):
	mkdir -p $@

WIKI := $(DADOS)/wiki-talk-temporal.txt

# Totais da IBM. Modo completo (padrão, -k 0): wiki-talk 1 h → 1.024.678; 72 h → 227.846.710.
# Modo -k (ablação): 1 h com k = 6 → 1.024.678 (o maior ciclo tem 6 arestas); 72 h com k ≤ 8 → 22.548.950.
valida: all
	@echo "== modo completo, wiki-talk 1 h (esperado Total, 1024678)"
	@$(BUILD)/kdfs -f $(WIKI) -tw 1 -n 16 2>/dev/null | tail -1
	@$(BUILD)/kdfs -f $(WIKI) -tw 1 -n 16 -poda 0 2>/dev/null | tail -1
	@$(BUILD)/ciclos_gpu -f $(WIKI) -tw 1 2>/dev/null | tail -1
	@$(BUILD)/ciclos_gpu -f $(WIKI) -tw 1 -modo ingenuo 2>/dev/null | tail -1
	@$(BUILD)/ciclos_gpu -f $(WIKI) -tw 1 -C 10 2>/dev/null | tail -1
	@$(BUILD)/ciclos_gpu -f $(WIKI) -tw 1 -poda 0 2>/dev/null | tail -1
	@echo "== modo completo, wiki-talk 72 h (esperado Total, 227846710)"
	@$(BUILD)/kdfs -f $(WIKI) -tw 72 -n 16 2>/dev/null | tail -1
	@$(BUILD)/ciclos_gpu -f $(WIKI) -tw 72 2>/dev/null | tail -1
	@$(BUILD)/ciclos_gpu -f $(WIKI) -tw 72 -bundles 1 2>/dev/null | tail -1
	@CICLOS_F1=warp $(BUILD)/ciclos_gpu -f $(WIKI) -tw 72 -bundles 1 2>/dev/null | tail -1
	@$(BUILD)/ciclos_gpu -f $(WIKI) -tw 72 -modo lb 2>/dev/null | tail -1
	@echo "== modo -k, wiki-talk 1 h, k = 6 (esperado Total, 1024678)"
	@$(BUILD)/kdfs -f $(WIKI) -tw 1 -k 6 -n 16 -poda 0 2>/dev/null | tail -1
	@$(BUILD)/ciclos_gpu -f $(WIKI) -tw 1 -k 6 -modo ingenuo -poda 0 2>/dev/null | tail -1
	@$(BUILD)/ciclos_gpu -f $(WIKI) -tw 1 -k 6 -C 10 2>/dev/null | tail -1
	@$(BUILD)/ciclos_gpu -f $(WIKI) -tw 1 -k 6 -fusao 0 2>/dev/null | tail -1
	@echo "== modo -k, wiki-talk 72 h, k = 8 (esperado Total, 22548950)"
	@$(BUILD)/kdfs -f $(WIKI) -tw 72 -k 8 -n 16 2>/dev/null | tail -1
	@$(BUILD)/ciclos_gpu -f $(WIKI) -tw 72 -k 8 -poda 0 2>/dev/null | tail -1
	@$(BUILD)/ciclos_gpu -f $(WIKI) -tw 72 -k 8 2>/dev/null | tail -1

# Grafos sintéticos pequenos contra a IBM (-algo 9), histograma inteiro
testa: all
	python3 scripts/testa_sinteticos.py

clean:
	rm -rf $(BUILD)

.PHONY: all valida testa clean
