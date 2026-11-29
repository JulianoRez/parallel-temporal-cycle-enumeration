"""Avalia todas as fórmulas de uma planilha com o pycel e lista erros (#DIV/0!, #NAME?, #VALUE!, #REF!, #N/A...).

Uso: <python com pycel e openpyxl> scripts/confere_planilha.py planilha.xlsx

Substitui o recálculo pelo LibreOffice quando o Calc não está instalado. Imprime um JSON com o total de fórmulas,
os erros por tipo (com até 20 células cada) e as fórmulas que o pycel não sabe avaliar.
"""

import json
import sys
from pathlib import Path
from collections import defaultdict

from openpyxl import load_workbook
from pycel import ExcelCompiler

ERROS = ("#DIV/0!", "#NAME?", "#VALUE!", "#REF!", "#N/A", "#NUM!", "#NULL!")


def main():
    arq = sys.argv[1]
    wb = load_workbook(arq)
    celulas = []
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                v = c.value
                texto = getattr(v, "text", v)
                if isinstance(texto, str) and texto.startswith("="):
                    celulas.append(f"{ws.title}!{c.coordinate}")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    xl = ExcelCompiler(filename=arq, cycles=False, plugins=("pycel_extra",))  # MEDIAN e STDEV
    erros, nao_avaliou = defaultdict(list), []
    for ref in celulas:
        try:
            v = xl.evaluate(ref)
        except Exception as e:  # função que o pycel não implementa, ou fórmula que ele não entende
            nao_avaliou.append(f"{ref}: {type(e).__name__}: {str(e)[:80]}")
            continue
        if isinstance(v, str) and v in ERROS:
            erros[v].append(ref)
    print(json.dumps({"total_formulas": len(celulas), "total_erros": sum(len(x) for x in erros.values()),
                      "erros": {k: v[:20] for k, v in erros.items()}, "nao_avaliadas": len(nao_avaliou),
                      "exemplos_nao_avaliadas": nao_avaliou[:15]}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
