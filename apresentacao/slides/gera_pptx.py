"""Monta o manifesto do .pptx para o Google Slides: uma imagem por página do PDF do Beamer, notas do apresentador
(notas.md) e texto alternativo (o título do quadro, com os números de figuras/numeros.tex).
Uso: python3 gera_pptx.py  (chamado por gera_pptx.sh, depois de renderizar as páginas em png/)."""
import json
import re
from pathlib import Path

aqui = Path(__file__).resolve().parent
nums = dict(re.findall(r"\\nmdef\{([^}]*)\}\{(.*)\}", (aqui.parent / "figuras/numeros.tex").read_text()))


def limpa(t):
    t = re.sub(r"\\nm\{([^}]*)\}", lambda m: nums.get(m.group(1), m.group(1)), t)
    t = re.sub(r"\\textsuperscript\{([^}]*)\}", r"^\1", t)
    t = re.sub(r"\\emexecucao\{([^}]*)\}", r"[em execução: \1]", t)
    t = re.sub(r"\\(texttt|textbf|textit)\{([^}]*)\}", r"\2", t)
    t = t.replace("\\%", "%").replace("\\\\", " ").replace("\\&", "&").replace("$", "")
    return re.sub(r"\s+", " ", t).strip()


tex = (aqui / "apresentacao.tex").read_text() + (aqui / "reserva.tex").read_text()
titulos = []
for m in re.finditer(r"\\begin\{frame\}(\[[^\]]*\])?(\{((?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*)\})?", tex):
    titulos.append(limpa(m.group(3)) if m.group(3) else "")
titulos[0] = "Uma poda estática, só de leitura, conta 10^15 ciclos temporais na CPU e na GPU"
paginas = [tuple(map(int, p)) for p in re.findall(r"framepages \{(\d+)\}\{(\d+)\}", (aqui / "apresentacao.nav").read_text())]
notas = {}
for m in re.finditer(r"^## (\d+) — (.*?)\n(.*?)(?=^## |\Z)", (aqui / "notas.md").read_text(), re.M | re.S):
    corpo = re.sub(r"\n {2,}", " ", m.group(3).strip())  # junta as linhas quebradas do markdown
    notas[int(m.group(1))] = f"{m.group(2)}\n{corpo}"
slides = []
for k, (a, b) in enumerate(paginas, 1):
    titulo = titulos[k - 1] if k - 1 < len(titulos) else ""
    nota = notas.get(k) or (f"Reserva: {titulo}" if k > 16 else titulo)
    for p in range(a, b + 1):
        quadro = f" (quadro {p - a + 1} de {b - a + 1})" if b > a else ""
        slides.append({"png": str(aqui / "png" / f"p-{p:02d}.png"), "alt": titulo + quadro, "notas": nota + quadro})
(aqui / "png/manifesto.json").write_text(json.dumps(slides, ensure_ascii=False, indent=1))
print(len(slides), "slides no manifesto")
