"""Gera os pedidos da API do Google Slides para o deck no estilo novo (sem LaTeX).

Uso: python3 gslides.py <lote> [urls.json]  ->  imprime {"requests": [...]} compacto.
  lote 1: capa, modelo, cópias do modelo com rótulo/título/frase/número, divisória da reserva
  lote 2: slides 2 a 5 (diagramas e textos laterais, figuras 2 e 4)
  lote 3: slides 6 a 16 (figuras e os elementos dos slides 12 e 15)
  lote 4: reserva (tabela, figuras e textos)
  lote 9: limpeza (apaga o modelo, o rascunho de figuras e os slides antigos p1..p27)
urls.json: {"f02_ciclos_delta": "<contentUrl>", ...} lido do slide de rascunho (vale 30 min).
Coordenadas em pt; a página tem 720 × 405 pt. Números: figuras/numeros.json e o dossiê.
"""
import json
import math
import re
import struct
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
FIG = AQUI.parent / "figuras" / "pdf"
FONTE = "Arial"
COR = dict(tinta="#1A1A1A", tinta2="#555555", cinza="#8C8C8C", azul="#0072B2", verm="#D55E00", grade="#E6E6E6",
           fundo_azul="#E8F1F8", fundo_verm="#FBEDE3", fundo_cinza="#F2F2F2", branco="#FFFFFF")
X0, LARG = 29, 662          # caixas de texto (o texto começa ~7 pt para dentro, alinhado com x = 36)
FX, FW = 36, 648            # área útil das figuras
Y_CONT, H_CONT = 110, 212   # faixa de conteúdo entre o título e a frase


def rgb(h):
    h = COR.get(h, h).lstrip("#")
    return {"red": round(int(h[0:2], 16) / 255, 3), "green": round(int(h[2:4], 16) / 255, 3), "blue": round(int(h[4:6], 16) / 255, 3)}


def pt(v):
    return {"magnitude": round(v, 2), "unit": "PT"}


def pg(sid):
    """ID da página na API (no mínimo 5 caracteres): s02 -> pg_s02."""
    return sid if len(sid) >= 5 else "pg_" + sid


def props(pid, x, y, w, h, sx=1, sy=1):
    return {"pageObjectId": pg(pid), "size": {"width": pt(w), "height": pt(h)},
            "transform": {"scaleX": sx, "scaleY": sy, "translateX": round(x, 2), "translateY": round(y, 2), "unit": "PT"}}


def marca(txt):
    """**negrito** e [[pendente]] (dado em execução, em vermelhão). Devolve texto puro e intervalos."""
    plano, negr, pend, ini_b, ini_p = "", [], [], None, None
    for t in re.split(r"(\*\*|\[\[|\]\])", txt):
        if t == "**":
            if ini_b is None:
                ini_b = len(plano)
            else:
                negr.append((ini_b, len(plano)))
                ini_b = None
        elif t == "[[":
            ini_p = len(plano)
            plano += "["
        elif t == "]]":
            plano += "]"
            pend.append((ini_p, len(plano)))
        else:
            plano += t
    assert all(ord(c) < 0x10000 for c in plano), "índices da API são UTF-16"
    return plano, negr, pend


def estilo(oid, tam=None, cor=None, negrito=None, ini=None, fim=None, fonte=True):
    st, f = {}, []
    if fonte:
        st["fontFamily"] = FONTE
        f.append("fontFamily")
    if tam is not None:
        st["fontSize"] = pt(tam)
        f.append("fontSize")
    if cor is not None:
        st["foregroundColor"] = {"opaqueColor": {"rgbColor": rgb(cor)}}
        f.append("foregroundColor")
    if negrito:
        st["bold"] = negrito
        f.append("bold")
    rng = {"type": "ALL"} if ini is None else {"type": "FIXED_RANGE", "startIndex": ini, "endIndex": fim}
    return {"updateTextStyle": {"objectId": oid, "textRange": rng, "style": st, "fields": ",".join(f)}}


def texto(R, oid, txt, tam, cor="tinta", negrito=False, alinh=None, linha=None, depois=None, lista=None):
    plano, negr, pend = marca(txt)
    R.append({"insertText": {"objectId": oid, "text": plano}})
    R.append(estilo(oid, tam, cor, negrito))
    par = {}
    if alinh:
        par["alignment"] = alinh
    if linha:
        par["lineSpacing"] = linha
    if depois is not None:
        par["spaceBelow"] = pt(depois)
    if par:
        R.append({"updateParagraphStyle": {"objectId": oid, "textRange": {"type": "ALL"}, "style": par,
                                           "fields": ",".join(par)}})
    for a, b in negr:
        R.append(estilo(oid, negrito=True, ini=a, fim=b, fonte=False))
    for a, b in pend:
        R.append(estilo(oid, cor="verm", ini=a, fim=b, fonte=False))
    if lista:
        R.append({"createParagraphBullets": {"objectId": oid, "textRange": {"type": "ALL"}, "bulletPreset": lista}})


def caixa(R, pid, oid, x, y, w, h, txt=None, tam=14, cor="tinta", negrito=False, alinh=None, linha=None, depois=None,
          forma="TEXT_BOX", fundo=None, borda=None, peso=1.0, meio=False, lista=None):
    R.append({"createShape": {"objectId": oid, "shapeType": forma, "elementProperties": props(pid, x, y, w, h)}})
    sp, f = {}, []
    if forma != "TEXT_BOX":
        sp["shapeBackgroundFill"] = {"solidFill": {"color": {"rgbColor": rgb(fundo or "branco")}}}
        f.append("shapeBackgroundFill.solidFill.color")
        if borda:
            sp["outline"] = {"outlineFill": {"solidFill": {"color": {"rgbColor": rgb(borda)}}}, "weight": pt(peso)}
            f += ["outline.outlineFill.solidFill.color", "outline.weight"]
        else:
            sp["outline"] = {"propertyState": "NOT_RENDERED"}
            f.append("outline.propertyState")
    if meio:
        sp["contentAlignment"] = "MIDDLE"
        f.append("contentAlignment")
    if f:
        R.append({"updateShapeProperties": {"objectId": oid, "shapeProperties": sp, "fields": ",".join(f)}})
    if txt:
        texto(R, oid, txt, tam, cor, negrito, alinh, linha, depois, lista)


def seta(R, pid, oid, x1, y1, x2, y2, cor="tinta2", peso=1.5, ponta="FILL_ARROW", traco=None):
    sx, sy = (1 if x2 >= x1 else -1), (1 if y2 >= y1 else -1)
    R.append({"createLine": {"objectId": oid, "category": "STRAIGHT",
                             "elementProperties": props(pid, x1, y1, max(abs(x2 - x1), 0.01), max(abs(y2 - y1), 0.01), sx, sy)}})
    lp = {"lineFill": {"solidFill": {"color": {"rgbColor": rgb(cor)}}}, "weight": pt(peso), "endArrow": ponta}
    if traco:
        lp["dashStyle"] = traco
    R.append({"updateLineProperties": {"objectId": oid, "lineProperties": lp, "fields": ",".join(lp)}})


def no(R, pid, oid, cx, cy, r, rot, fundo="branco", tam=15):
    caixa(R, pid, oid, cx - r, cy - r, 2 * r, 2 * r, rot, tam, alinh="CENTER", forma="ELLIPSE", fundo=fundo,
          borda="tinta", peso=1.25, meio=True)


def aresta(R, pid, oid, c1, c2, r1, r2, desloc=0.0, **kw):
    dx, dy = c2[0] - c1[0], c2[1] - c1[1]
    n = math.hypot(dx, dy)
    ux, uy = dx / n, dy / n
    nx, ny = -uy, ux
    x1, y1 = c1[0] + ux * r1 + nx * desloc, c1[1] + uy * r1 + ny * desloc
    x2, y2 = c2[0] - ux * r2 + nx * desloc, c2[1] - uy * r2 + ny * desloc
    seta(R, pid, oid, x1, y1, x2, y2, **kw)
    return (x1 + x2) / 2, (y1 + y2) / 2, nx, ny


def rotulo(R, pid, oid, cx, cy, txt, tam=13, cor="tinta", w=26, h=20, fundo=None):
    caixa(R, pid, oid, cx - w / 2, cy - tam * 0.62 - 3.6, w, h, txt, tam, cor, alinh="CENTER",
          forma="RECTANGLE" if fundo else "TEXT_BOX", fundo=fundo)


def png(nome):
    b = (FIG / f"{nome}.png").read_bytes()[16:24]
    return struct.unpack(">II", b)


def imagem(R, pid, oid, nome, x, y, maxw, maxh, urls, centro=True):
    W, H = png(nome)
    e = min(maxw / W, maxh / H)
    w, h = W * e, H * e
    x0 = x + (maxw - w) / 2 if centro else x
    R.append({"createImage": {"objectId": oid, "url": urls.get(nome, "URL:" + nome), "elementProperties": props(pid, x0, y, w, h)}})


# --------------------------------------------------------------------------------------------- conteúdo
N = json.loads((AQUI.parent / "figuras" / "numeros.json").read_text())

SLIDES = [  # id, rótulo, título, frase de baixo
    ("s02", "O PROBLEMA", "O número de ciclos explode com a janela de tempo",
     "No stackoverflow, de 12 h para 72 h de janela, os ciclos vão de 1,3 × 10⁷ para 3,1 × 10¹⁵. Não dá para listar "
     "um por um; a pergunta é quantos são, como no trabalho da IBM."),
    ("s03", "A IDEIA", "A poda vira uma tabela que a busca só lê",
     "A tabela é otimista, então a poda nunca perde um ciclo. Já o 2SCENT, da IBM, poda com um estado que cada busca "
     "escreve e desfaz, o que não se divide bem entre threads."),
    ("s04", "A IDEIA", "Arestas paralelas são contadas de uma vez",
     f"Sem essa conta (a mesma da IBM), o higgs passa de {N['bundlesHiggsSem']} com 16 threads; com ela, leva "
     f"{N['bundlesHiggsCom']}. Nos bitcoins não há arestas paralelas, e ela só atrapalha: {N['bundlesBitcoinCusto']} "
     "mais lento."),
    ("s05", "COMO MEDIMOS", "Uma máquina e uma régua para todas as comparações",
     f"O código paralelo rodando com 1 thread é {N['par1tMin']} a {N['par1tMax']} mais lento que o melhor sequencial. "
     "Medir contra ele inflaria o speedup."),
    ("s06", "ONDE VAI O TEMPO", "Cada grafo gasta o tempo num lugar diferente",
     "[[em execução: tempo por etapa]] Por enquanto, a parte do trabalho em cada etapa: o aml é quase só a BFS de "
     "trás para frente; o bitcoinotc e o higgs, quase só a busca."),
    ("s07", "O GANHO DO ALGORITMO", f"Com 1 thread, já ganhamos da IBM por {N['salgaml']} a {N['salgstackoverflow']}",
     f"O ganho vem de olhar menos arestas: onde ele é grande, a IBM faz de {N['passosWiki']} a {N['passosSO']} mais "
     f"passos. No stackoverflow, o 2SCENT dividiu a máquina com outro programa por 16 min; mesmo descontando tudo, "
     f"são {N['pisoSO']}."),
    ("s08", "CPU, OPENMP", f"Com 16 threads, a CPU fica {N['sdezesseisMinN']} a {N['sdezesseisMaxN']} vezes mais rápida",
     f"Quase linear até os 8 núcleos físicos. Depois, a segunda thread de cada núcleo ainda soma de {N['smtMinPct']} "
     f"a {N['smtMaxPct']}. O stackoverflow fica abaixo porque montar os seus 32 milhões de grupos é serial "
     f"({N['serialSO']} s)."),
    ("s09", "CPU, BALANCEAMENTO", "Dividir por grupo trava; dividir a própria busca resolve",
     f"No bitcoinotc, uma única busca tem 22% do trabalho: dando um grupo por thread, a mais lenta leva "
     f"{N['grossoImb']} vezes a média, e o ganho para em {N['grossoS']}. Quando uma thread fica livre, outra lhe passa "
     f"metade da busca: {N['tarefasS']}. [[em execução: tempo de cada thread]]"),
    ("s10", "CPU, CONTENÇÃO", "Só a fila é disputada, e pegar 16 por vez basta",
     f"Pegando um grupo por vez, o stackoverflow leva {N['lotestackoverflowUm']}; pegando 16, "
     f"{N['lotestackoverflowDez']}. Essa operação nunca falha nem precisa ser repetida; é o único ponto onde as "
     "threads competem."),
    ("s11", "GPU", "Levar o algoritmo da IBM para a GPU não resolve",
     f"Portamos a versão da IBM que faz uma busca por thread. A busca mais longa domina (no higgs, 25 dos 25,5 min), "
     f"e ela fica de {N['ibmgpuwikitalk']} a {N['ibmgpustackoverflow']} mais lenta que a nossa GPU. Só ganha no aml."),
    ("s12", "GPU", "Na GPU, cada warp faz uma busca, e as buscas longas são divididas",
     f"O programa escolhe sozinho se um grupo vai para um warp ou para um bloco de 4 warps; a escolha fica a no máximo "
     f"{N['autoMax']} da melhor. O limite de 100 ms existe porque o driver de vídeo mata kernels longos."),
    ("s13", "GPU", "Até onde a GPU escala",
     "[[em execução: tempo com cada vez mais warps e blocos]] A linha pontilhada é a escala perfeita. No "
     "stackoverflow, a memória das tabelas limita a GPU a 452 grupos de cada vez."),
    ("s14", "GPU CONTRA CPU", f"A GPU ganha em {N['gpuGanha']} dos {N['gpuTotal']} grafos",
     f"Perde só nos que acabam rápido demais: o collegemsg, que a CPU resolve em {N['collegeCPU']} (só preparar a GPU "
     "custa mais), e o aml, onde quase não há busca para dividir."),
    ("s15", "CORRETUDE", "O mesmo resultado em tudo, e um bug achado na IBM",
     f"Em {N['execucoes']} execuções e {N['programasHash']} programas, o histograma de ciclos é o mesmo. Os testes "
     "também pegaram um bug nosso: o programa paralelo imprimia zero quando a contagem estourava (corrigido)."),
    ("s16", "CONCLUSÃO", "De 2 h 19 min para 2 segundos, e o que ainda pesa",
     f"No stackoverflow, o algoritmo dá {N['cascAlg']}, as 16 threads mais {N['cascCPU']} e a GPU mais "
     f"{N['cascGPU']}. Contando a leitura do arquivo ({N['leituraSO']}, com 1 thread), o ganho das 16 threads cai "
     f"para {N['pontaCPU']}: o próximo passo é ler em paralelo."),
    ("s18", "RESERVA", "As 16 instâncias, todas medidas nesta máquina",
     "* O 2SCENT dividiu a máquina com outro programa por 16 min. —: passou do limite de tempo, ou só existe a medida "
     "da IBM original, que dá o total errado."),
    ("s19", "RESERVA", "Por que a base é o melhor dos três programas", ""),
    ("s20", "RESERVA", "A IBM escala melhor até 8 núcleos, mas parte de muito mais longe",
     "Cada um contra o seu próprio 1 thread. Com 1 thread, a IBM é 11 a 104 vezes mais lenta que o nosso melhor "
     "sequencial."),
    ("s21", "RESERVA", f"A parte serial estimada fica entre {N['kfMin']} e {N['kfMax']}",
     "Métrica de Karp–Flatt, só nos núcleos físicos: acima de 8 threads, duas threads dividem o mesmo núcleo, e a "
     "métrica deixa de medir a parte serial."),
    ("s22", "RESERVA", "Quem para, quando, e o que acontece numa disputa", ""),
    ("s23", "RESERVA", "O balde de 1 h não é o melhor em 3 dos 4 grafos",
     "Balde menor: mais BFS de trás para frente, poda mais justa. No aml, um balde do tamanho da janela é 7,6 vezes "
     "mais rápido; no bitcoinotc, 4,7 vezes mais lento. Próximo passo: escolher o balde por grafo."),
    ("s24", "RESERVA", "O que tentamos e não funcionou", ""),
    ("s25", "RESERVA", "Fora da disciplina, o que mudaria", ""),
]
NUM = {sid: int(sid[1:]) for sid, *_ in SLIDES}

CORPO = {  # slides de reserva só com texto: parágrafos com o começo em negrito
    "s19": ["**Os nossos três programas com 1 thread** (sequencial, paralelo com 1 thread e o kdfs) olham exatamente as "
            "mesmas arestas; só o código muda o tempo, em até 16%. O paralelo com 1 thread fica "
            f"{N['par1tMin']} a {N['par1tMax']} acima do melhor.",
            "**Da IBM, o 2SCENT nem sempre é o mais rápido.** O -algo 10 ganha onde cabe na memória (stackoverflow "
            "12 h: 288 s e 16,6 GB, contra 14,7 s e 2,8 GB nossos) e estoura a memória nos grafos maiores. O -algo 5 "
            "com 1 thread ganha do 2SCENT no wiki-talk (956 s contra 1022 s) e perde no bitcoinotc.",
            "**Por isso:** da IBM, usamos sempre o mais rápido dos três, onde medido."],
    "s22": ["**BFS de trás para frente:** para quando nenhum valor de R∞ melhora. Na GPU, duas threads podem tentar "
            "melhorar o mesmo vértice; quem perde simplesmente descarta.",
            "**Fila de grupos:** um incremento atômico que nunca falha (na CPU, 16 grupos por vez).",
            "**CPU:** uma thread só divide a sua busca quando há outra parada; tabela, histograma e pilha são de cada "
            "thread.",
            "**GPU:** um grupo longo vira tarefas, sem perder trabalho. Um caminho com mais de 256 arestas pararia a "
            "execução com aviso; nunca aconteceu (o maior ciclo tem 87).",
            "**Estouro de 64 bits:** detectado; o programa sai com erro em vez de imprimir um total errado."],
    "s24": ["**2SCENT na GPU:** o desbloqueio recursivo, com uma pilha por thread, explodiu o tempo até em grafos "
            "pequenos. Daí a tabela R∞.",
            "**Expandir caminhos nível a nível (estilo Gunrock):** o balanceamento funciona (7 a 8 vezes melhor que o "
            "ingênuo), mas cada grupo guarda mais de 250 MB de caminhos e não conta arestas paralelas.",
            "**Contar só ciclos de até k arestas:** o teste para saber se faltou algum aprovava contagens incompletas; "
            "trocamos pela BFS completa.",
            "**Grupos em lote na GPU** e **tabela na memória compartilhada:** pioram ou não cabem.",
            "**Simplificar a conta das paralelas na GPU:** estourou os registradores (nlwiki de 45 para 128 s) até "
            "limitarmos o kernel (48 s)."],
    "s25": ["**Leitura do arquivo:** hoje é texto lido com 1 thread (11 s no stackoverflow). Um formato binário ou uma "
            "leitura paralela tira esse gargalo.",
            "**GPU sem monitor:** dispensaria o limite de 100 ms e o ruído do desktop nos tempos abaixo de 1 s.",
            "**Balde escolhido por grafo** e **tabela compacta** para grafos como o aml.",
            "**Literatura:** o estado da arte em CPU é a IBM (SPAA 2022, TOPC 2023). Não achamos contagem exata de "
            "ciclos temporais em GPU; o mais próximo é o Everest, para motivos temporais. A ideia da tabela veio de "
            "não conseguir levar o 2SCENT para a GPU."],
}

FIGURA_CHEIA = {"s06": "f06_perfil", "s07": "f07_salg", "s08": "a08_escala", "s09": "f09_balanceamento",
                "s10": "f10_contencao", "s11": "f11_ibm_gpu", "s13": "f13_gpu_escala", "s14": "a14_dispersao",
                "s16": "f16_cascata", "s20": "f21_ibm_escala", "s21": "f22_karp", "s23": "f23_balde_v2"}


def lote1():
    R = []
    # capa (antes do modelo; os slides antigos continuam no começo até a limpeza)
    R.append({"createSlide": {"objectId": pg("s01"), "insertionIndex": 28, "slideLayoutReference": {"layoutId": "p29"}}})
    caixa(R, "s01", "s01_t", X0, 92, LARG, 100, "Contando 10¹⁵ ciclos temporais\nna CPU e na GPU", 36, negrito=True,
          linha=100)
    caixa(R, "s01", "s01_sub", X0, 196, LARG, 30, "Uma poda que a busca só lê, paralelizada com OpenMP e CUDA", 18,
          "tinta2")
    caixa(R, "s01", "s01_aut", X0, 286, LARG, 26, "Juliano Rezende e Miguel Moreira", 16)
    caixa(R, "s01", "s01_cur", X0, 312, LARG, 40,
          "Programação e Arquitetura de Computadores Paralelos, DCC/UFMG\n2 de dezembro de 2026", 12, "tinta2",
          linha=115)
    # modelo
    R.append({"createSlide": {"objectId": "tpl00", "slideLayoutReference": {"layoutId": "p29"}}})
    caixa(R, "tpl00", "tpl00_k", X0, 20, LARG, 22, "{{K}}", 11, "cinza", negrito=True)
    caixa(R, "tpl00", "tpl00_t", X0, 38, LARG, 66, "{{T}}", 24, negrito=True, linha=95)
    caixa(R, "tpl00", "tpl00_c", X0, 326, LARG, 62, "{{C}}", 14, "tinta2", linha=110)
    caixa(R, "tpl00", "tpl00_n", 640, 382, 51, 18, "{{N}}", 10, "cinza", alinh="END")
    for sid, *_ in reversed(SLIDES):
        R.append({"duplicateObject": {"objectId": "tpl00", "objectIds": {
            "tpl00": pg(sid), "tpl00_k": f"{sid}_k", "tpl00_t": f"{sid}_t", "tpl00_c": f"{sid}_c", "tpl00_n": f"{sid}_n"}}})
    for sid, k, t, c in SLIDES:
        plano, _, pend = marca(c) if c else ("", [], [])
        for chave, val in (("{{K}}", k), ("{{T}}", t), ("{{C}}", plano or " "), ("{{N}}", str(NUM[sid]))):
            R.append({"replaceAllText": {"containsText": {"text": chave, "matchCase": True}, "replaceText": val,
                                         "pageObjectIds": [pg(sid)]}})
        for a, b in pend:
            R.append(estilo(f"{sid}_c", cor="verm", ini=a, fim=b, fonte=False))
    # divisória da reserva: entra antes do s18 (posições: p1..p27, rascunho, s01, tpl00, s02..s16 = 30..44, s18 = 45)
    R.append({"createSlide": {"objectId": pg("s17"), "slideLayoutReference": {"layoutId": "p29"}}})
    caixa(R, "s17", "s17_t", X0, 168, LARG, 50, "Reserva", 32, negrito=True, alinh="CENTER")
    caixa(R, "s17", "s17_sub", X0, 216, LARG, 24, "Slides para perguntas", 14, "tinta2", alinh="CENTER")
    R.append({"updateSlidesPosition": {"slideObjectIds": [pg("s17")], "insertionIndex": 45}})
    return R


def lote2(urls):
    R = []
    # 2 — o ciclo temporal
    s, v, w = (64, 168), (184, 132), (184, 228)
    for nome, c, f in (("s", s, "grade"), ("v", v, "branco"), ("w", w, "branco")):
        no(R, "s02", f"s02_n{nome}", c[0], c[1], 15, nome, f)
    aresta(R, "s02", "s02_a0", s, v, 15, 15, cor="azul", peso=2)
    aresta(R, "s02", "s02_a1", v, w, 15, 15, cor="azul", peso=2)
    aresta(R, "s02", "s02_a2", w, s, 15, 15, cor="azul", peso=2)
    rotulo(R, "s02", "s02_l0", 116, 136, "t₀", 14)
    rotulo(R, "s02", "s02_l1", 204, 180, "t₁", 14)
    rotulo(R, "s02", "s02_l2", 112, 220, "t₂", 14)
    caixa(R, "s02", "s02_d", X0, 250, 205, 74,
          "Um ciclo temporal: os tempos crescem (t₀ < t₁ < t₂), tudo dentro da janela δ, sem repetir vértice.", 14,
          linha=105)
    imagem(R, "s02", "s02_f", "f02_ciclos_delta", 246, Y_CONT, 438, 205, urls)
    # 3 — a tabela R∞
    s, a, b, c = (62, 214), (166, 152), (270, 214), (166, 282)
    for nome, p, f in (("s", s, "grade"), ("a", a, "branco"), ("b", b, "branco"), ("c", c, "branco")):
        no(R, "s03", f"s03_n{nome}", p[0], p[1], 15, nome, f)
    aresta(R, "s03", "s03_e1", s, a, 15, 15, cor="azul", peso=2)
    aresta(R, "s03", "s03_e3", a, b, 15, 15, cor="azul", peso=2)
    aresta(R, "s03", "s03_e5", b, s, 15, 15, cor="azul", peso=2)
    aresta(R, "s03", "s03_e6", a, c, 15, 15, cor="cinza", peso=1.5, traco="DASH")
    rotulo(R, "s03", "s03_l1", 103, 172, "1", 14)
    rotulo(R, "s03", "s03_l3", 229, 172, "3", 14)
    rotulo(R, "s03", "s03_l5", 110, 226, "5", 14)
    rotulo(R, "s03", "s03_l6", 152, 248, "6", 14)
    rotulo(R, "s03", "s03_x", 181, 250, "×", 20, "verm")
    rotulo(R, "s03", "s03_r1", 166, 124, "R∞ = 3", 13, "tinta2", w=70)
    rotulo(R, "s03", "s03_r2", 322, 214, "R∞ = 5", 13, "tinta2", w=70)
    rotulo(R, "s03", "s03_r3", 166, 310, "R∞ = nenhum", 13, "tinta2", w=100)
    caixa(R, "s03", "s03_lista", 370, Y_CONT, 321, 212,
          "Antes da busca, uma BFS de trás para frente marca em cada vértice x a **última hora em que dá para sair "
          "de x e ainda voltar a s**: R∞(x).\n"
          "A busca só segue x → w no tempo t **se t < R∞(w)**. De c não se volta a s: a aresta 6 nem é olhada.\n"
          "Durante a busca, **ninguém escreve na tabela**: cada busca roda sozinha, em qualquer thread.",
          14, linha=105, depois=10, lista="NUMBERED_DIGIT_ALPHA_ROMAN")
    # 4 — arestas paralelas
    u, v, s = (58, 140), (196, 140), (127, 222)
    for nome, p, f in (("u", u, "branco"), ("v", v, "branco"), ("s", s, "grade")):
        no(R, "s04", f"s04_n{nome}", p[0], p[1], 17, nome, f)
    for i, (d, t, lx) in enumerate(((-11, "3", 100), (0, "5", 127), (11, "8", 154))):
        aresta(R, "s04", f"s04_uv{i}", u, v, 17, 17, desloc=d, cor="azul", peso=1.5)
        rotulo(R, "s04", f"s04_luv{i}", lx, 140 + d, t, 11, w=14, h=14, fundo="branco")
    for i, (d, t) in enumerate(((7, "6"), (-7, "9"))):
        mx, my, nx, ny = aresta(R, "s04", f"s04_vs{i}", v, s, 17, 17, desloc=d, cor="azul", peso=1.5)
        rotulo(R, "s04", f"s04_lvs{i}", mx + nx * (12 if d > 0 else -12) * 1.0 + 0, my + ny * (12 if d > 0 else -12),
               t, 11, w=14, h=14)
    mx, my, nx, ny = aresta(R, "s04", "s04_su", s, u, 17, 17, cor="tinta2", peso=1.5)
    rotulo(R, "s04", "s04_lsu", mx - nx * 12, my - ny * 12, "2", 11, "tinta2", w=14, h=14)
    caixa(R, "s04", "s04_d", X0, 248, 225, 76,
          "3 × 2 pares de tempos, mas só 5 crescem: (3,6) (3,9) (5,6) (5,9) (8,9). Uma conta acha os 5 sem listar.",
          14, linha=105)
    imagem(R, "s04", "s04_f", "f04_bundles", 262, Y_CONT, 422, 200, urls)
    # 5 — máquina e régua
    caixa(R, "s05", "s05_cpu", X0, 106, 320, 22, "Ryzen 7 7800X3D", 15, negrito=True)
    for i in range(8):
        caixa(R, "s05", f"s05_c{i}", 36 + i * 38, 130, 34, 34, f"{i}\n{i + 8}", 11, alinh="CENTER", linha=90,
              forma="RECTANGLE", fundo="fundo_azul", borda="azul", peso=1, meio=True)
    caixa(R, "s05", "s05_l2", 36, 170, 300, 22, "L2: 1 MB por núcleo", 12, alinh="CENTER", forma="RECTANGLE",
          fundo="fundo_cinza", borda="tinta2", peso=0.75, meio=True)
    caixa(R, "s05", "s05_l3", 36, 196, 300, 22, "L3: 96 MB, um soquete", 12, alinh="CENTER", forma="RECTANGLE",
          fundo="fundo_cinza", borda="tinta2", peso=0.75, meio=True)
    caixa(R, "s05", "s05_obs", X0, 220, 320, 36, "8 núcleos, 2 threads em cada (a CPU i e a i+8 dividem o núcleo)",
          12, "tinta2")
    caixa(R, "s05", "s05_gpu", X0, 258, 320, 22, "RTX 4070", 15, negrito=True)
    caixa(R, "s05", "s05_g", 36, 284, 300, 24, "46 SMs, 12 GB", 12, alinh="CENTER", forma="RECTANGLE",
          fundo="fundo_verm", borda="verm", peso=1, meio=True)
    caixa(R, "s05", "s05_regras", 366, 106, 325, 216,
          "**A base é sempre o melhor sequencial:** o mais rápido de três programas que fazem o mesmo trabalho com "
          "1 thread.\n**Da IBM, também o melhor:** o mais rápido de três algoritmos dela com 1 thread.\n"
          "**GPU com tudo incluído:** preparar, copiar e contar.\n"
          "**Todo resultado confere:** o mesmo histograma de ciclos em todas as versões.", 14, linha=105, depois=9)
    return R


def lote3(urls):
    R = []
    for sid, nome in FIGURA_CHEIA.items():
        if sid in ("s20", "s21", "s23"):
            continue
        imagem(R, sid, f"{sid}_f", nome, FX, Y_CONT, FW, H_CONT, urls)
    # 12 — o fluxo da GPU
    caixa(R, "s12", "s12_b1", 36, 112, 300, 30, "fila com todos os grupos", 14, forma="ROUND_RECTANGLE",
          fundo="fundo_cinza", borda="tinta2", peso=1, meio=True)
    seta(R, "s12", "s12_a1", 186, 142, 186, 158)
    caixa(R, "s12", "s12_b2", 36, 158, 300, 62,
          "cada warp (32 threads) pega um grupo, monta a sua tabela R∞ e faz a busca, olhando 32 arestas por vez", 14,
          forma="ROUND_RECTANGLE", borda="azul", peso=1.5, meio=True, linha=100)
    seta(R, "s12", "s12_a2", 186, 220, 186, 236)
    caixa(R, "s12", "s12_b3", 36, 236, 300, 80,
          "um grupo que demora demais (2¹⁵ passos ou 100 ms) é picotado em tarefas, que a GPU inteira divide em "
          "rodadas", 14, forma="ROUND_RECTANGLE", borda="verm", peso=1.5, meio=True, linha=100)
    imagem(R, "s12", "s12_f", "f12_gpu_auto", 360, 116, 324, 200, urls)
    # 15 — corretude
    caixa(R, "s15", "s15_txa", X0, 106, 290, 40, "Num grafo de 91 arestas, encolhido de um caso real:", 14, "tinta2",
          linha=100)
    caixa(R, "s15", "s15_txb", X0, 150, 290, 20, "IBM original", 14)
    caixa(R, "s15", "s15_num1", X0, 168, 300, 30, "18.446.744.071.576.744.320", 20, "verm", negrito=True)
    caixa(R, "s15", "s15_txd", X0, 202, 290, 40, "certo (IBM corrigida, os nossos e uma conta à mão)", 14, linha=100)
    caixa(R, "s15", "s15_num2", X0, 242, 300, 30, "2.162.160.000", 20, "azul", negrito=True)
    caixa(R, "s15", "s15_txg", X0, 276, 290, 40, "Uma variável de 32 bits estourava (int n, prev).", 12, "tinta2")
    caixa(R, "s15", "s15_txh", 340, 106, 351, 22, "Erros que inserimos de propósito, todos pegos", 14, negrito=True)
    imagem(R, "s15", "s15_f", "f15_mutantes", 347, 134, 337, 180, urls)
    return R


def lote4(urls):
    R = []
    imagem(R, "s18", "s18_f", "f20_tabela", FX, 104, FW, 222, urls)
    for sid in ("s20", "s21", "s23"):
        imagem(R, sid, f"{sid}_f", FIGURA_CHEIA[sid], FX, Y_CONT, FW, H_CONT, urls)
    for sid, pars in CORPO.items():
        caixa(R, sid, f"{sid}_corpo", X0, 106, LARG, 270, "\n".join(pars), 14, linha=110, depois=10)
    return R


def lote9():
    velhos = [f"p{i}" for i in range(1, 28)]
    return [{"deleteObject": {"objectId": o}} for o in velhos + ["tpl00", "rascunho_figs"]]


# --------------------------------------------------------------------------------- lote 5: nova narrativa (01/12)
# Ordem: capa, 2SCENT (s02), explosão (n03), 2SCENT na GPU (s11 reaproveitado), por quê (n05), ideia (s03), paralelas
# (s04), régua (s05), ganho 1t (s07), onde vai o tempo (s06), escala 1..16 (s08), balanceamento, contenção, GPU (s12),
# escala GPU, GPU × CPU, corretude, conclusão, divisória e reserva.
ORDEM = ["s01", "s02", "n03", "s11", "n05", "s03", "s04", "s05", "s07", "s06", "s08", "s09", "s10", "s12", "s13",
         "s14", "s15", "s16", "s17", "s18", "s19", "s20", "s21", "s22", "s23", "s24", "s25"]


def troca_txt(R, oid, txt, pend_cor=False):
    plano, negr, pend = marca(txt)
    R.append({"deleteText": {"objectId": oid, "textRange": {"type": "ALL"}}})
    R.append({"insertText": {"objectId": oid, "text": plano, "insertionIndex": 0}})
    for a, b in pend:
        R.append(estilo(oid, cor="verm", ini=a, fim=b, fonte=False))


def lote5(urls):
    R = []
    for novo in ("n03", "n05"):
        R.append({"duplicateObject": {"objectId": "pg_s11", "objectIds": {
            "pg_s11": pg(novo), "s11_k": f"{novo}_k", "s11_t": f"{novo}_t", "s11_c": f"{novo}_c", "s11_n": f"{novo}_n",
            "s11_f": f"{novo}_fx"}}})
    for o in ("s02_f", "s11_f", "n03_fx", "n05_fx", "s08_f", "s13_f"):
        R.append({"deleteObject": {"objectId": o}})
    # 2: o padrão ouro
    troca_txt(R, "s02_t", "A referência é o 2SCENT, o melhor sequencial")
    troca_txt(R, "s02_c", "2SCENT: Kumar e Calders (VLDB 2018), na implementação da IBM (-algo 9). Todas as nossas versões dão "
                          "exatamente o mesmo histograma de ciclos que ela.")
    caixa(R, "s02", "s02_scent", 262, Y_CONT, 429, 212,
          "**Uma busca por aresta inicial:** a partir de (s → v, t₀), uma busca em profundidade que só segue tempos "
          "crescentes, dentro da janela.\n"
          "**A poda é feita durante a busca:** cada vértice guarda um tempo de fechamento (até quando ainda dá para voltar "
          "a s); ao voltar, a busca desfaz essas marcas com um desbloqueio recursivo.\n"
          "**Padrão ouro em 1 thread:** é o sequencial de referência da IBM, e a versão paralela dela (-algo 4) roda a "
          "mesma busca, uma por thread.", 14, linha=105, depois=10)
    # 3: a explosão
    troca_txt(R, "n03_k", "O PROBLEMA")
    troca_txt(R, "n03_t", "Os ciclos e o tempo do 2SCENT explodem com a janela")
    troca_txt(R, "n03_c", f"No bitcoinotc, dobrar a janela (500 h → 1000 h) leva o 2SCENT de {N['t2scentBtc500']} para "
                          f"{N['t2scentBtc1000']}; no stackoverflow, 24 h já custam {N['t2scentSO24']}. Com 1 thread não dá: "
                          "é preciso paralelizar.")
    imagem(R, "n03", "n03_f", "f03_explosao", FX, Y_CONT, FW, H_CONT, urls)
    # 4: o 2SCENT na GPU (o slide s11 reaproveitado)
    troca_txt(R, "s11_k", "E SE RODÁSSEMOS O 2SCENT NA GPU?")
    troca_txt(R, "s11_t", "Na GPU, o 2SCENT perde até para a IBM na CPU")
    troca_txt(R, "s11_c", "Portamos a busca do 2SCENT para a RTX 4070 como a IBM a paraleliza na CPU: uma busca por thread "
                          f"(ou por warp), 29.440 ao mesmo tempo. Em {N['gpu2scentPerde']} dos {N['gpu2scentTotal']} grafos, "
                          "a GPU fica mais lenta que a IBM com 16 threads de CPU; só ganha no aml.")
    imagem(R, "s11", "s11_f2", "f04_2scent_gpu", FX, Y_CONT, FW, H_CONT, urls)
    # 5: por quê
    troca_txt(R, "n05_k", "E SE RODÁSSEMOS O 2SCENT NA GPU?")
    troca_txt(R, "n05_t", "Cada busca escreve o seu estado e não se divide")
    troca_txt(R, "n05_c", f"A busca mais longa sozinha leva de {N['longaMin']} a {N['longaMax']} do tempo: no higgs, a GPU "
                          "passa 25 min com menos de 10% das vagas ocupadas. Quando o estado estoura, a busca recomeça com "
                          "8× mais memória, e no aml só cabem 244 buscas. (* parou no limite de 30 min)")
    imagem(R, "n05", "n05_f", "f05_2scent_porque", FX, Y_CONT, FW, H_CONT, urls)
    # 6 e 7: a nossa ideia
    troca_txt(R, "s03_k", "A NOSSA IDEIA")
    troca_txt(R, "s04_k", "A NOSSA IDEIA")
    troca_txt(R, "s03_c", "A tabela é otimista, então a poda nunca perde um ciclo. Diferente do 2SCENT, ninguém escreve "
                          "durante a busca: o estado de cada busca é só a pilha, e uma busca longa pode ser dividida.")
    # 11 e 15: figuras refeitas; 16: a comparação com o 2SCENT na GPU
    imagem(R, "s08", "s08_f2", "a08_escala_v2", FX, Y_CONT, FW, H_CONT, urls)
    imagem(R, "s13", "s13_f2", "f13_gpu_escala_v2", FX, Y_CONT, FW, H_CONT, urls)
    troca_txt(R, "s14_c", f"Nos grafos grandes, a nossa GPU é de {N['ibmgpuwikitalk']} a {N['ibmgpustackoverflow']} mais "
                          "rápida que o 2SCENT na GPU. Perde só nos que acabam rápido demais: o collegemsg, que a CPU resolve "
                          f"em {N['collegeCPU']}, e o aml, onde quase não há busca para dividir.")
    # ordem e números
    for i, sid in enumerate(ORDEM):
        R.append({"updateSlidesPosition": {"slideObjectIds": [pg(sid)], "insertionIndex": i}})
    for i, sid in enumerate(ORDEM, 1):
        if sid not in ("s01", "s17"):
            troca_txt(R, f"{sid}_n", str(i))
    return R


# --------------------------------------------------------------------------- lote 6: dados do E1, E2 e E4b (01/12)
def lote6(urls):
    R = []
    for o in ("s06_f", "s09_f", "s13_f2"):
        R.append({"deleteObject": {"objectId": o}})
    imagem(R, "s06", "s06_f2", "f06_perfil_v2", FX, Y_CONT, FW, H_CONT, urls)
    imagem(R, "s09", "s09_f2", "f09_balanceamento_v2", FX, Y_CONT, FW, H_CONT, urls)
    imagem(R, "s13", "s13_f3", "f13_gpu_escala_v3", FX, Y_CONT, FW, H_CONT, urls)
    troca_txt(R, "s06_c", "Medido com o contador de ciclos do processador, com 1 thread. No wiki-talk, no stackoverflow e no "
                          f"aml, de {N['perfilBfsMin']} a {N['perfilBfsMax']} do tempo vai para a BFS que monta a tabela R∞; "
                          f"no bitcoinotc e no higgs, {N['perfilBuscaMin']} ou mais vai para a busca.")
    troca_txt(R, "s09_c", f"No bitcoinotc com 16 threads, dando um grupo por vez, uma thread trabalha {N['e2GrossoMax']} "
                          f"enquanto a maioria fica em {N['e2GrossoMed']}; dividindo a busca em tarefas, todas trabalham cerca "
                          f"de {N['e2TarefasMed']}. O melhor escalonador do OpenMP chega a {N['e2MelhorOmpBtc']}; as tarefas, "
                          f"a {N['e2TarefasBtc']}.")
    w0, wk, _ = N["fase1wikitalk"].split(";")
    b0, bk, bg = N["ondabitcoinotc"].split(";")
    troca_txt(R, "s13_t", "Mais buscas ao mesmo tempo ajudam até a GPU lotar")
    troca_txt(R, "s13_c", f"Fase 1: o wiki-talk cai de {w0.split(':')[1]} com {w0.split(':')[0]} buscas para {wk.split(':')[1]} "
                          f"com {wk.split(':')[0]}, quase sem ganho depois de 512; no stackoverflow, a memória das tabelas "
                          "limita a cerca de 450. "
                          f"Fase 2: com 8× mais blocos, o bitcoinotc cai de {b0.split(':')[1]} para {bk.split(':')[1]} ({bg}). "
                          "A linha pontilhada é a escala perfeita.")
    for o in ("s06_c", "s09_c", "s13_c"):  # o texto novo herda a cor do antigo "[em execução]"; volta ao cinza
        R.append(estilo(o, cor="tinta2", fonte=False))
    return R


if __name__ == "__main__":
    n = sys.argv[1]
    urls = json.loads(Path(sys.argv[2]).read_text()) if len(sys.argv) > 2 else {}
    R = {"1": lote1, "9": lote9}.get(n)
    R = R() if R else {"2": lote2, "3": lote3, "4": lote4, "5": lote5, "6": lote6}[n](urls)
    print(json.dumps({"requests": R}, ensure_ascii=False, separators=(",", ":")))
