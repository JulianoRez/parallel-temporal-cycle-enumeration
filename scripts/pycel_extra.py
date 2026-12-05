"""Funções que o pycel 1.0b30 não implementa (MEDIAN e STDEV), usadas por scripts/confere_planilha.py.

Seguem a regra das planilhas: texto, vazio e valores lógicos dentro de intervalos são ignorados; um valor de
erro (#DIV/0!, #N/A...) em qualquer argumento é devolvido como resultado.
"""

import statistics

ERROS = ("#DIV/0!", "#NAME?", "#VALUE!", "#REF!", "#N/A", "#NUM!", "#NULL!")


def _numeros(args):
    nums = []

    def anda(x):
        if isinstance(x, (tuple, list)):
            for y in x:
                anda(y)
        elif isinstance(x, str) and x in ERROS:
            raise ValueError(x)
        elif isinstance(x, bool) or x is None or isinstance(x, str):
            return
        elif isinstance(x, (int, float)):
            nums.append(float(x))
    for a in args:
        anda(a)
    return nums


def median(*args):
    try:
        nums = _numeros(args)
    except ValueError as e:
        return str(e)
    return statistics.median(nums) if nums else "#NUM!"


def stdev(*args):
    try:
        nums = _numeros(args)
    except ValueError as e:
        return str(e)
    return statistics.stdev(nums) if len(nums) > 1 else "#DIV/0!"
