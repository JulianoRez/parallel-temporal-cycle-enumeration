# Referência: código da IBM

O código da IBM é [IBM/parallel-cycle-enumeration](https://github.com/IBM/parallel-cycle-enumeration), no commit `683db67`.
Esta pasta guarda só o que mudamos e os scripts que usamos em volta dele.

- `macros_um_no.patch`: comenta o `MPI_IMPL` em `include/Macros.h` para rodar num nó só, como o README da IBM manda.
- `ibm_corrigida.patch`: corrige o transbordamento de 32 bits em `src/CycleEnumeration.cpp`. O `int n, prev` virou
  `long`, porque erra o total em grafos com muitas arestas paralelas. É a versão "IBM corrigida" das medições.
- `NOTAS.txt` e `resumo.txt`: notas da calibração e das primeiras medições, de 07/11/2026 em diante.
- `aml_para_txt.py`, `parquet_para_txt.py` e `padroes_aml.py`: convertem os dados para o formato `origem destino
  instante`. O AML vem do HI-Medium do conjunto da IBM no Kaggle (`HI-Medium_Trans.csv`).
- `*.sh`: scripts de varredura, triagem e fila das medições iniciais. Os resultados estão em
  `medicoes/resultados/1-*` a `8-*`.

Para aplicar as duas correções no clone da IBM:

```bash
git apply macros_um_no.patch ibm_corrigida.patch
```
