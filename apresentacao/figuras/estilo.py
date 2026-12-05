"""Estilo comum de todas as figuras da apresentação (Beamer 16:9, fonte TeX Gyre Heros como no Beamer, paleta Okabe–Ito)."""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402

# a mesma fonte do Beamer (tgheros, TeX Gyre Heros)
for _arq in Path("/usr/share/texmf/fonts/opentype/public/tex-gyre").glob("texgyreheros-*.otf"):
    font_manager.fontManager.addfont(str(_arq))

PASTA = Path(__file__).resolve().parent / "pdf"
PASTA.mkdir(exist_ok=True)
NUMEROS = Path(__file__).resolve().parent / "numeros.json"

TINTA, TINTA2, GRADE, FUNDO = "#1a1a1a", "#555555", "#e6e6e6", "#ffffff"

# instâncias do núcleo: cor fixa em todas as figuras + marcador (a cor nunca é a única pista)
NUCLEO = ["wiki-talk 72 h", "stackoverflow 24 h", "bitcoinotc 1000 h", "higgs 72 h", "aml-hi-medium 720 h"]
COR_INST = {"wiki-talk 72 h": "#E69F00", "stackoverflow 24 h": "#CC79A7", "bitcoinotc 1000 h": "#009E73",
            "higgs 72 h": "#000000", "aml-hi-medium 720 h": "#A6761D"}
MARCA = {"wiki-talk 72 h": "o", "stackoverflow 24 h": "s", "bitcoinotc 1000 h": "^", "higgs 72 h": "D",
         "aml-hi-medium 720 h": "v"}
CURTO = {"wiki-talk 72 h": "wiki-talk", "stackoverflow 24 h": "stackoverflow", "bitcoinotc 1000 h": "bitcoinotc",
         "higgs 72 h": "higgs", "aml-hi-medium 720 h": "aml"}

# implementações: cinzas para a IBM, azuis e vermelhão para as nossas
COR_IMPL = {"2SCENT": "#bdbdbd", "IBM 16t": "#8c8c8c", "IBM GPU": "#4d4d4d",
            "nosso 1t": "#56B4E9", "CPU 16t": "#0072B2", "GPU": "#D55E00"}


def aplica():
    plt.rcParams.update({
        "font.family": "TeX Gyre Heros", "font.size": 9, "axes.titlesize": 9, "axes.labelsize": 9,
        "xtick.labelsize": 8, "ytick.labelsize": 8, "legend.fontsize": 7.5,
        "axes.edgecolor": TINTA2, "axes.labelcolor": TINTA, "xtick.color": TINTA2, "ytick.color": TINTA2,
        "axes.spines.top": False, "axes.spines.right": False, "axes.linewidth": 0.8,
        "figure.facecolor": FUNDO, "axes.facecolor": FUNDO, "savefig.facecolor": FUNDO,
        "axes.grid": True, "grid.color": GRADE, "grid.linewidth": 0.6, "axes.axisbelow": True,
        "lines.linewidth": 1.4, "lines.markersize": 3.6, "legend.frameon": False,
        "pdf.fonttype": 42,
    })


ESCALA = 1.0  # tamanhos em polegadas do slide (16 × 9 cm): a figura aparece em escala 1:1, texto de 8–9 pt reais


def figura(largura=11.0, altura=5.2, **kw):
    aplica()
    return plt.subplots(figsize=(largura * ESCALA, altura * ESCALA), **kw)


def _numero(v, _pos=None):
    if v >= 1 and float(v).is_integer():
        return f"{int(v):,}".replace(",", ".")
    return f"{v:g}".replace(".", ",")


def virgula(fig):
    """Vírgula decimal e números simples (1, 10, 100) em todos os eixos, inclusive os logarítmicos."""
    from matplotlib.ticker import FuncFormatter, LogLocator, NullFormatter
    for ax in fig.axes:
        for eixo, escala in ((ax.xaxis, ax.get_xscale()), (ax.yaxis, ax.get_yscale())):
            if escala == "log" and not isinstance(eixo.get_major_formatter(), FuncFormatter) \
                    and eixo.get_major_formatter().__class__.__name__ != "FixedFormatter":
                eixo.set_major_formatter(FuncFormatter(_numero))
                eixo.set_minor_formatter(NullFormatter())
            elif escala == "linear" and eixo.get_major_formatter().__class__.__name__ == "ScalarFormatter":
                eixo.set_major_formatter(FuncFormatter(_numero))


def salva(fig, nome):
    virgula(fig)
    fig.tight_layout()
    for ext in ("pdf", "png"):
        fig.savefig(PASTA / f"{nome}.{ext}", dpi=300)
    plt.close(fig)
    print("figura:", PASTA / f"{nome}.pdf")


def fmt_x(v, casas=1):
    """Razão em português: 3,9×."""
    return f"{v:.{casas}f}×".replace(".", ",")


def fmt_s(s):
    if s < 1:
        return f"{s:.2f} s".replace(".", ",")
    if s < 60:
        return f"{s:.1f} s".replace(".", ",")
    if s < 3600:
        m, r = divmod(round(s), 60)
        return f"{m} min" + (f" {r} s" if r else "")
    m = round(s / 60)
    return f"{m // 60} h" + (f" {m % 60} min" if m % 60 else "")


def registra(**pares):
    """Grava números-chave calculados pela figura (vão para os slides como macros LaTeX, ver gera_numeros.py)."""
    import json
    d = json.loads(NUMEROS.read_text()) if NUMEROS.exists() else {}
    d.update({k: str(v) for k, v in pares.items()})
    NUMEROS.write_text(json.dumps(d, ensure_ascii=False, indent=1, sort_keys=True))


def pct(v, casas=0):
    return f"{v * 100:.{casas}f}%".replace(".", ",")


def fmt_n(v, casas=2):
    return f"{v:.{casas}f}".replace(".", ",")
