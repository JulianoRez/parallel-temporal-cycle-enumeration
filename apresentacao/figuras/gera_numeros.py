"""numeros.json (gravado pelos scripts de figura) → numeros.tex, com uma macro \\nm{chave} por número."""
import json
from pathlib import Path

aqui = Path(__file__).resolve().parent
d = json.loads((aqui / "numeros.json").read_text())
linhas = ["% Gerado por figuras/gera_numeros.py a partir de numeros.json. Não editar à mão."]
for k, v in sorted(d.items()):
    v = v.replace("%", "\\%").replace("&", "\\&").replace("_", "\\_")
    linhas.append(f"\\nmdef{{{k}}}{{{v}}}")
(aqui / "numeros.tex").write_text("\n".join(linhas) + "\n")
print(len(d), "números")
