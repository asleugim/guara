"""O lobo-guará em pontos: poses, roupas e reações. A TV desenha daqui e o card do Home Assistant recebe os mesmos dados
por cartao/gera.py, então uma reação nova aparece nos dois lugares."""
import math, random, time

# O pelo, D sombra, M crina e pernas, W garganta e orelha, N focinho escuro, E olho
LOBO = [
    "..M..........M..........",
    ".MOM........MOM.........",
    ".OWOM......MOWO.........",
    ".OWWO......OWWO.........",
    ".OWWOO....OOWWO.........",
    ".OWWOOOOOOOOWWO.........",
    "..OWOOOOOOOOWO..........",
    "..OOOOOOOOOOOO..........",
    "..OEEEEOOEEEEO..........",
    "..OEEEEOOEEEEO..........",
    "..OEEEEOOEEEEO.......WW.",
    "..OEEEEOOEEEEO......WWW.",
    "..OOOOWWWWOOOO......WWO.",
    "...OOWWNNWWOO......OOO..",
    "....OWWNNWWO......OOO...",
    ".....WWWWWWMMMMMOOOO....",
    "....MWWWWWWMMMMOOOO.....",
    "....OOWWWWOOOOOOOOO.....",
    "....OOOWWOOOOOOOOOO.....",
    "....OODOOOODDDDOOOO.....",
    "....MM...MM...MM.MM.....",
    "....MM...MM...MM.MM.....",
    "....MM...MM...MM.MM.....",
    "....MM...MM...MM.MM.....",
    "....MM...MM...MM.MM.....",
    "....MM...MM...MM.MM.....",
    "....MMM..MMM..MMMMMM....",
]
SENTADO = [
    ".....WWWWWWMMMOO........",
    "....MWWWWWWMMOOOO.......",
    "....OOWWWWOOOOOOOO......",
    "....OOOWWOOOOOOOOOO.....",
    "....OOOOOOODOOOOOOO.....",
    "....MM..MMODOOOOOOO..WW.",
    "....MM..MMDDOOOOOOOOWWW.",
    "....MMM.MMMMMMMMOOOOWW..",
]
DEITADO = [
    "............MMMMM.......",
    "...........MMMOOOOO.....",
    "..........MMOOOOOOOO....",
    "..........OOOOOOOOOOO...",
    "..........OOOOOOOOOOO...",
    "..........OOOOOOOOOOOO..",
    "..........OOOOODDOOOOO..",
    "..........OOOODOOOOOOO..",
    "..MMMMM...OOOODMMMOOOWW.",
    "..MMMMMMMMMMMMMMMMMWWWW.",
]
CORES = {"O": (214, 112, 50), "D": (172, 84, 38), "M": (88, 68, 66), "W": (244, 230, 206), "N": (30, 22, 24), "E": (244, 230, 206), "R": (206, 62, 58),
         "P": (240, 140, 140), "H": (236, 92, 104), "A": (244, 190, 74), "C": (124, 184, 200), "L": (150, 170, 171), "V": (166, 190, 92), "Y": (238, 196, 60),
         "S": (214, 180, 112), "B": (74, 104, 164), "F": (232, 120, 168)}
# Onde a cabeça fica em cada pose; ela é sempre a mesma.
CABECA_Y = {"em_pe": 0, "sentado": 4, "deitado": 10}
OLHOS = {"fechado": ["OOOO", "OOOO", "NNNN", "OOOO"], "feliz": ["OOOO", "ONNO", "NOON", "OOOO"], "coracao": ["HEEH", "HHHH", "HHHH", "EHHE"],
         "tonto": ["NEEN", "ENNE", "ENNE", "NEEN"], "estrela": ["EAAE", "AAAA", "AAAA", "AEEA"]}
BOCAS = {"aberta": ["NNNN", ".PP."], "bocejo": ["NNNN", "NPPN", ".NN."], "lingua": [".PP.", ".PP."], "mastiga": [".NN."]}
# (x, y, pontos) em relação à cabeça; "corpo" vai por baixo dela.
ROUPAS = {
    "natural": {}, "natal": {"cabeca": (4, -1, ["......WW", "...RRRWW", "..RRRR..", ".RRRRR..", ".RRRRR..", "WWWWWWW."])},
    "touca": {"cabeca": (4, -1, ["......WW", "...BBBWW", "..BBBB..", ".BBCBB..", ".BBBBB..", "CCCCCCC."])},
    "palha": {"cabeca": (0, 0, ["....SSSSSS....", "...SSSSSSSS...", "...SSSSSSSS...", "...RRRRRRRR...", "SSSSSSSSSSSSSS"])},
    "coroa": {"cabeca": (4, 1, ["A..A..A", "AA.A.AA", "AAAAAAA", "ARACARA"])}, "flor": {"cabeca": (9, 1, [".F.F.", "FFAFF", ".FFF.", "..V.."])},
    "oculos": {"cabeca": (1, 8, ["NNNNNNNNNNNN", ".NCNN..NCNN.", ".NNNN..NNNN.", "..NN....NN.."])},
    "cachecol": {"corpo": (4, 15, ["RRRRRRRR", "RWRRWRRW", ".RR.....", ".RW....."])}, "capa": {"corpo": (4, 15, ["YYYYYYYY", "YYYNYYYY"]), "cabeca": (1, 4, ["....YYYY....", ".YYYYYYYYYY.", "YYYYYYYYYYYY", "YY........YY"])},
}
SIMBOLOS = {"coracao": ["H.H", "HHH", ".H."], "nota": [".AA", ".A.", "AA."], "z": ["LLL", ".L.", "LLL"], "exclama": ["AA", "AA", "..", "AA"], "interroga": ["AAA", "..A", ".A.", "...", ".A."],
            "gota": ["C"], "estrela": [".A.", "AAA", ".A."], "ponto": ["L"], "fruta": [".V..", "VVVV", "VVVV"], "mordida": ["VV..", "VVV."], "resto": ["VV"]}
# Reação: quadros (milissegundos, mudanças), quantas vezes repete e o que solta no ar.
REACOES = {
    "carinho": {"q": [[160, {"olhos": "feliz", "cauda": 1}], [160, {"olhos": "feliz", "cauda": -1, "dy": -1}]], "vezes": 9, "solta": "coracao"},
    "fruta": {"q": [[500, {"pose": "deitado", "olhar": [0, 1], "item": "fruta"}], [180, {"pose": "deitado", "olhos": "feliz", "boca": "aberta", "item": "fruta"}], [180, {"pose": "deitado", "olhos": "feliz", "boca": "mastiga", "item": "mordida"}],
                    [180, {"pose": "deitado", "olhos": "feliz", "boca": "aberta", "item": "mordida"}], [180, {"pose": "deitado", "olhos": "feliz", "boca": "mastiga", "item": "resto"}], [180, {"pose": "deitado", "olhos": "feliz", "boca": "aberta", "item": "resto"}],
                    [700, {"pose": "deitado", "olhos": "feliz", "boca": "lingua", "cauda": 1}]], "vezes": 1},
    # Lobo-guará não uiva: o som dele é o aulido, um latido rouco e espaçado.
    "aulido": {"q": [[450, {"olhos": "meio"}], [300, {"olhos": "fechado", "boca": "aberta", "dy": -1, "solta": "exclama"}], [750, {}]], "vezes": 4},
    "danca": {"q": [[190, {"dx": -1, "olhos": "feliz", "cauda": 1, "passo": 1}], [190, {"dy": -1, "olhos": "feliz"}], [190, {"dx": 1, "olhos": "feliz", "cauda": -1, "passo": 2}], [190, {"dy": -1, "olhos": "feliz", "vira": 1}]], "vezes": 5, "solta": "nota"},
    "gira": {"q": [[130, {"passo": 1, "cauda": 1}], [130, {"passo": 2, "vira": 1, "cauda": 1}], [130, {"passo": 1, "vira": 1, "cauda": -1}], [130, {"passo": 2, "cauda": -1}]], "vezes": 5, "depois": "tonto"},
    "tonto": {"q": [[300, {"pose": "sentado", "olhos": "tonto", "dx": 0}], [300, {"pose": "sentado", "olhos": "tonto", "dx": 1}]], "vezes": 4, "solta": "estrela"},
    "susto": {"q": [[90, {"dy": -1, "olhos": "arregalado", "orelha": 1}], [140, {"dy": -2, "olhos": "arregalado", "boca": "aberta", "solta": "exclama"}], [900, {"olhos": "arregalado", "boca": "aberta", "solta": "exclama"}], [500, {"olhar": [-1, 0]}], [500, {"olhar": [1, 0]}]], "vezes": 1},
    "sacode": {"q": [[80, {"dx": -1, "olhos": "fechado", "cauda": -1, "orelha": 1}], [80, {"dx": 1, "olhos": "fechado", "cauda": 1}]], "vezes": 9, "solta": "gota"},
    "amor": {"q": [[260, {"olhos": "coracao", "cauda": 1}], [260, {"olhos": "coracao", "cauda": -1, "boca": "lingua"}]], "vezes": 6, "solta": "coracao"},
    "pata": {"q": [[300, {"pose": "sentado", "olhos": "feliz"}], [260, {"pose": "sentado", "olhos": "feliz", "pata": 1}], [260, {"pose": "sentado", "olhos": "feliz", "pata": 2, "cauda": 1}]], "vezes": 4},
    "estrelas": {"q": [[300, {"olhos": "estrela", "cauda": 1, "boca": "aberta"}], [300, {"olhos": "estrela", "cauda": -1, "dy": -1, "boca": "aberta"}]], "vezes": 5, "solta": "estrela"},
    "espirro": {"q": [[500, {"olhos": "meio", "dy": -1}], [250, {"olhos": "fechado", "dy": -1, "boca": "aberta"}], [160, {"olhos": "fechado", "dy": 1, "boca": "aberta", "solta": "gota"}], [500, {"olhos": "arregalado"}]], "vezes": 1},
    "bocejo": {"q": [[400, {"olhos": "meio"}], [1100, {"olhos": "fechado", "boca": "bocejo"}], [500, {"olhos": "meio"}]], "vezes": 1},
    "curioso": {"q": [[700, {"olhar": [1, -1], "orelha": 1, "solta": "interroga"}], [700, {"olhar": [-1, -1], "vira": 1, "solta": "interroga"}]], "vezes": 1},
    "piscadela": {"q": [[600, {"olhos": "piscadela", "cauda": 1}], [200, {"cauda": -1}]], "vezes": 1},
    "lambida": {"q": [[250, {"boca": "lingua"}], [200, {}], [250, {"boca": "lingua", "olhos": "feliz"}]], "vezes": 2},
    "orelha": {"q": [[120, {"orelha": 1}], [160, {}]], "vezes": 3},
    "descansa": {"q": [[2400, {"pose": "sentado"}], [160, {"pose": "sentado", "olhos": "fechado"}], [2400, {"pose": "sentado", "cauda": 1}], [160, {"pose": "sentado", "olhos": "fechado"}]], "vezes": 3},
    "deita": {"q": [[2600, {"pose": "deitado"}], [160, {"pose": "deitado", "olhos": "fechado"}], [2600, {"pose": "deitado", "olhar": [1, 0]}]], "vezes": 3},
    "triste": {"q": [[1200, {"pose": "sentado", "olhos": "triste", "orelha": 1}], [160, {"pose": "sentado", "olhos": "fechado", "orelha": 1}]], "vezes": 3},
}
OCIOSO = ["bocejo", "orelha", "lambida", "descansa", "piscadela", "curioso", "deita", "orelha", "descansa", "espirro"]
# Números do controle e do teclado, na tela inicial.
NUMEROS = {"1": "carinho", "2": "fruta", "3": "aulido", "4": "danca", "5": "gira", "6": "susto", "7": "sacode", "8": "amor", "9": "pata"}
BASE = {"pose": "em_pe", "olhos": "normal", "olhar": [0, 0], "boca": "", "orelha": 0, "roupa": "natural", "cauda": 0, "passo": 0, "vira": 0, "dx": 0, "dy": 0, "pata": 0, "item": "", "solta": ""}
PERNAS = [(4, 7), (9, 12), (14, 17), (17, 20)]

def pontos(p):
    """As células do lobo para a situação p: {(x, y): letra da cor}, em uma grade de 24 por 27."""
    c, pose, hy = {}, p["pose"], CABECA_Y[p["pose"]]
    def poe(linhas, ox, oy, x0=0, x1=99):
        for y, l in enumerate(linhas):
            for x, k in enumerate(l):
                if k != "." and x0 <= x < x1: c[ox + x, oy + y] = k
    if pose == "em_pe":
        poe(LOBO[10:13], p["cauda"], 10, 18); poe(LOBO[13:15], 0, 13, 18)
        for n, (a, b) in enumerate(PERNAS): poe(LOBO[20:27], 0, 19 if p["passo"] == 1 + n % 2 else 20, a, b)
        poe(LOBO[15:20], 0, 15)
    elif pose == "sentado":
        poe(SENTADO, 0, 19, 0, 20); poe(SENTADO, max(0, p["cauda"]), 19, 20)
        if p["pata"]:
            for y in (24, 25, 26):
                for x in (4, 5, 6): c.pop((x, y), None)
            poe(["MM.", "MMM"], 1, 22 - p["pata"])
    else: poe(DEITADO, 0, 17)
    r = ROUPAS[p["roupa"]]; hy += p["dy"]
    if p["dy"] < 0: poe(["WWWWWW"] * -p["dy"], 5, hy + 15)
    if pose != "deitado" and "corpo" in r: x, y, l = r["corpo"]; poe(l, x, y + CABECA_Y[pose])
    # Orelhas baixas: some a ponta.
    corte = 2 if p["orelha"] else 0
    poe(LOBO[corte:15], 0, hy + corte, 0, 18 if pose != "em_pe" else 16)
    for n, bx in enumerate((3, 9)):
        tipo = p["olhos"]
        if tipo == "piscadela": tipo = "fechado" if n else "normal"
        if tipo in OLHOS: poe(OLHOS[tipo], bx, hy + 8); continue
        ox, oy = p["olhar"]
        if tipo == "arregalado": poe(["EEEE"], bx, hy + 7); ox, oy = 0, 0
        cor = "R" if tipo == "erro" else "N"
        if tipo == "triste": oy = 1; c[bx + (0 if n == 0 else 3), hy + 8] = "O"
        for y in range(2):
            for x in range(2): c[bx + 1 + x + ox, hy + 9 + y + (0 if tipo == "meio" else oy)] = cor
        if tipo == "meio": poe(["OOOO", "OOOO"], bx, hy + 8)
    if p["boca"]: poe(BOCAS[p["boca"]], 6, hy + 15)
    if "cabeca" in r: x, y, l = r["cabeca"]; poe(l, x, y + hy)
    if p["item"]: poe(SIMBOLOS[p["item"]], 5, 24)
    return {((23 - x if p["vira"] else x) + p["dx"], y): k for (x, y), k in c.items()}

def no_ar(tipo, ms, topo):
    """Corações, notas e outros símbolos soltos no ar; topo é a linha da cabeça."""
    if not tipo: return {}
    c, s = {}, SIMBOLOS[tipo]
    def poe(ox, oy):
        for y, l in enumerate(s):
            for x, k in enumerate(l):
                if k != ".": c[ox + x, oy + y] = k
    if tipo in ("exclama", "interroga"): poe(16, topo + 1)
    elif tipo == "ponto":
        for n in range(1 + ms // 350 % 3): poe(15 + 2 * n, topo + 3)
    elif tipo == "gota":
        for n in range(8): f = (ms / 600 + n * 0.37) % 1; l = -1 if n % 2 else 1; poe(round((7 if l < 0 else 12) + l * (3 + 9 * f)), round(topo + 6 + n - 6 * math.sin(f * 3)))
    else:
        for n in range(3): f = (ms / 2100 + n / 3) % 1; poe(15 + n * 2 + round(math.sin(f * 6 + n)), round(topo + 7 - 9 * f))
    return c

# Cenário. Cores do céu (alto, perto do chão) e do mato (claro, escuro), em cada luz.
CEU = {"noite": [[8, 16, 28], [22, 38, 50]], "aurora": [[91, 106, 146], [240, 181, 138]], "ocaso": [[74, 71, 99], [216, 138, 92]], "dia": [[96, 158, 194], [185, 211, 207]]}
MATO = {"noite": [[31, 43, 34], [23, 33, 27]], "verde": [[112, 142, 72], [86, 114, 58]], "seco": [[160, 142, 78], [130, 112, 60]]}
LUA = ["..X.X..", ".XXXXX.", "XXcXXXX", "XXXXXcX", "XXXXXXX", ".XcXXX.", "..XXX.."]
SOL = [".XXXX.", "XXXXXX", "XXXXXX", "XXXXXX", "XXXXXX", ".XXXX."]

def fase_da_lua(agora):
    """0 é nova, 0,25 crescente, 0,5 cheia e 0,75 minguante, contadas da lua nova de 6 de janeiro de 2000."""
    return (agora - 947182440) / 86400 / 29.530588853 % 1

def acaso(i): return math.sin(i * 127.1) * 43758.5453 % 1
def _mistura(a, b, f): f = min(1, max(0, f)); return [math.floor(x + (y - x) * f + 0.5) for x, y in zip(a, b)]

def cenario(c, n, chao, agora, z, esq=0):
    """Céu, chão e tempo de casa em c por n células. z traz c (tempo no nome do Home Assistant), alt (altura do sol em graus), p (quanto do
    dia já passou, ou None à noite), sobe, sul, hora e mes. Sol e lua passam só depois da coluna esq. Devolve ([x, y, largura, altura, cor], onde estão sol, lua e nuvens, ritmo)."""
    r, onde, piso = [], {"sol": None, "lua": None, "nuvens": []}, math.floor
    poe = lambda x, y, w, h, cor: r.append([x, y, w, h, cor])
    hz, tempo, alt = n - chao, z["c"], z["alt"]; luz = min(1, max(0, (alt + 10) / 20)); meio = CEU["aurora" if z["sobe"] else "ocaso"]
    chuva = 2 if tempo == "pouring" else 1 if "rainy" in tempo else 0; raio = "lightning" in tempo; vento = "windy" in tempo
    fechado = bool(chuva or raio or tempo in ("cloudy", "fog", "hail", "snowy", "exceptional"))
    alto, baixo = [_mistura(CEU["noite"][i], meio[i], (alt + 10) / 10) if alt < 0 else _mistura(meio[i], CEU["dia"][i], alt / 10) for i in (0, 1)]
    cinza = _mistura([16, 24, 28], [150, 165, 168], luz)
    if fechado: alto, baixo = _mistura(alto, cinza, 0.8), _mistura(baixo, cinza, 0.65)
    clarao = raio and agora % 9 < 0.15
    if clarao: alto = _mistura(alto, [225, 232, 245], 0.45)
    for i in range(8): a, b = i * hz // 8, (i + 1) * hz // 8; poe(0, a, c, b - a, _mistura(alto, baixo, i / 7))
    tique = piso(agora / 0.9)
    if luz < 0.35 and not fechado:
        for i in range(c * hz // (150 if tempo == "partlycloudy" else 80)):
            if (i + tique) % 9: poe(piso(acaso(i) * c), piso(acaso(i + 99) * (hz - 7)), 1, 1, _mistura(alto, [105, 130, 138] if i % 4 else [214, 222, 208], 1 - luz * 2.8))
    # Do hemisfério sul olha-se o céu de frente para o norte: o caminho e o lado iluminado da lua se invertem.
    lado = lambda q: 1 - q if z["sul"] else q
    fase = fase_da_lua(agora); q = (z["hora"] - 6 - fase * 24) % 24 / 12
    if q < 1 and luz < 0.8 and not chuva:
        x, y = 1 + esq + piso(lado(q) * (c - esq - 9)), 1 + piso((hz - 12) * (1 - math.sin(math.pi * q))); onde["lua"] = [x, y]
        forca = (1 - luz) * (0.35 if fechado else 1); borda = math.cos(2 * math.pi * fase)
        for j in range(7):
            for i in range(7):
                if LUA[j][i] == "." and not (j == 0 and i == 3): continue
                u, limite = (i - 3) / 3.3 * (-1 if z["sul"] else 1), borda * math.sqrt(1 - ((j - 3) / 3.3) ** 2)
                claro = u > limite if fase < 0.5 else u < -limite
                poe(x + i, y + j, 1, 1, _mistura(alto, [204, 196, 168] if LUA[j][i] == "c" else [238, 232, 206], forca if claro else 0.07))
    if z["p"] is not None and not fechado:
        x, y = 2 + esq + piso(lado(z["p"]) * (c - esq - 10)), 2 + piso((hz - 9) * (1 - math.sin(math.pi * z["p"]))); onde["sol"] = [x, y]
        cor = _mistura([240, 132, 70], [250, 214, 104], alt / 15)
        for j, l in enumerate(SOL):
            for i, k in enumerate(l):
                if k == "X": poe(x + i, y + j, 1, 1, cor)
        if tique % 2:
            for i, j in ((-2, 2), (7, 3), (2, -2), (3, 7)): poe(x + i, y + j, 1, 1, cor)
    nuvem = _mistura(_mistura([38, 56, 66], [240, 243, 240], luz), cinza, 0.55 if fechado else 0)
    for i in range(7 if fechado else 3 if tempo == "partlycloudy" else 2 if vento else 0):
        x, y = piso(acaso(i + 7) * (c + 16) + agora / (1 if vento else 6)) % (c + 16) - 14, 1 + i * 4 % max(5, hz - 16); onde["nuvens"].append([x, y])
        cor = _mistura(nuvem, alto, 0.25 * (i % 2)); poe(x + 2, y, 7, 1, cor); poe(x, y + 1, 12, 2, cor)
    if raio and agora % 9 < 0.4:
        x = 3 + piso(acaso(piso(agora / 9)) * (c - 8))
        for i, j, h in ((0, 5, 4), (-1, 8, 3), (0, 11, 2), (-1, 13, 4)): poe(x + i, j, 1, h, [250, 240, 190])
    # A serra no fundo.
    seco = z["mes"] in (5, 6, 7, 8, 9) if z["sul"] else z["mes"] in (11, 12, 1, 2, 3)
    claro, escuro = [_mistura(MATO["noite"][i], MATO["seco" if seco else "verde"][i], luz if not fechado else luz * 0.8) for i in (0, 1)]
    for x in range(c): h = piso(3 + 2 * math.sin(x * 0.13) + 1.5 * math.sin(x * 0.37 + 1)); h > 0 and poe(x, hz - h, 1, h, _mistura(baixo, escuro, 0.6))
    poe(0, hz, c, chao, claro)
    for x in range(c):
        a = acaso(x + 31)
        if a > 0.55: poe(x, hz - (2 if a > 0.85 else 1), 1, 2, claro)
        if a < 0.3: poe(x, hz + 1 + piso(a * 3.3 * (chao - 1)), 1, 1, escuro)
    if tempo == "fog":
        for i in range(hz // 3): poe(piso(acaso(i + 60) * c + agora / 2) % (c + 20) - 20, 3 + i * 3, 20 + piso(acaso(i + 61) * 14), 1, _mistura(baixo, [214, 220, 220], 0.2 + 0.25 * luz))
    if chuva or tempo in ("hail", "snowy"):
        gota = _mistura([74, 112, 130], [222, 236, 240], luz)
        for i in range(c // 2 * max(1, chuva)): poe(piso(acaso(i + 5) * c), (piso(acaso(i + 55) * n) + piso(agora / 0.11) * (3 if chuva else 1)) % n, 1, 2 if chuva else 1, gota if chuva else [236, 242, 244])
    if vento:
        for i in range(4): poe(piso(acaso(i + 70) * c + agora * 9) % (c + 6) - 3, 8 + piso(acaso(i + 80) * (hz - 10) + 2 * math.sin(agora * 3 + i)), 1, 1, _mistura([90, 84, 50], [176, 150, 70], luz))
    vagalumes = luz < 0.1 and not fechado and not vento
    if vagalumes:
        for i in range(4):
            if math.sin(agora * 1.3 + i * 2) > 0.2: poe(piso(acaso(i + 40) * (c - 4) + 3 * math.sin(agora * 0.3 + i)), hz - 2 - piso(acaso(i + 41) * 6), 1, 1, [206, 226, 96])
    return r, onde, 0.11 if chuva or tempo in ("hail", "snowy") else 0.15 if vento or raio else 0.45 if vagalumes else 0.9

def manias(tempo, noite):
    """O que ele faz à toa: à noite o guará se faz ouvir mais, com trovoada se assusta."""
    return OCIOSO + ["aulido"] * (2 if noite else 0) + ["susto"] * (4 if "lightning" in tempo else 0)

def roupa_do_dia(agora, clima=""):
    """Escolhe a roupa pela hora, pelo tempo lá fora e pela época do ano."""
    h = time.localtime(agora)
    if h.tm_hour >= 23 or h.tm_hour < 6: return "touca"
    if "rain" in clima or "pour" in clima: return "capa"
    if h.tm_mon == 12 or (h.tm_mon == 1 and h.tm_mday <= 6): return "natal"
    if h.tm_mon == 6: return "palha"
    if h.tm_mon == 9 and h.tm_mday >= 22: return "flor"
    return "natural"

class Lobo:
    """O comportamento: a reação em curso, o sono e as manias de quando está à toa."""
    def __init__(self): self.reacao, self.desde, self.mexeu, self.proxima, self.dormindo, self.roupa = None, 0, time.time(), time.time() + 15, None, None
    def acorda(self, agora):
        self.mexeu = agora
        if self.dormindo is None: self.dormindo = False
    def reage(self, nome, agora): self.reacao, self.desde, self.mexeu, self.dormindo = nome, agora, agora, False
    def troca_roupa(self, atual, agora):
        l = [*ROUPAS, None]; self.roupa = l[l.index(atual) + 1]; self.reage("piscadela", agora)
    def quadro(self, agora, estado, clima=""):
        """(situação para pontos(), tempo das partículas em ms, segundos até o próximo quadro)."""
        p = dict(BASE, roupa=self.roupa or roupa_do_dia(agora, clima)); ms = int((agora - self.desde) * 1000)
        if self.reacao:
            r = REACOES[self.reacao]; volta = sum(q[0] for q in r["q"])
            if ms >= volta * r["vezes"]: self.reacao = r.get("depois"); self.desde = agora; self.proxima = agora + random.uniform(15, 40); ms = 0
            if self.reacao:
                r = REACOES[self.reacao]; t = ms % sum(q[0] for q in r["q"]); p["solta"] = r.get("solta", "")
                for dura, muda in r["q"]:
                    if t < dura: p.update(muda); break
                    t -= dura
                return p, ms, 0.08
        t = int(agora * 2); pisca = agora % 5.3 < 0.18; ms = int(agora * 1000) % 1_000_000
        if estado in ("espera", "pronta"):
            h = time.localtime(agora).tm_hour; noite = h >= 23 or h < 6
            if self.dormindo or (self.dormindo is not False and noite) or (noite and agora - self.mexeu > 300):
                return dict(p, pose="deitado", olhos="fechado", solta="z", dy=t // 4 % 2), ms, 0.3
            if agora >= self.proxima: self.reacao, self.desde = random.choice(manias(clima, noite)), agora
            p.update(olhar=[[0, 0], [0, 0], [1, 0], [0, 0], [-1, 0], [0, 0]][t // 8 % 6], cauda=[0, 0, 0, 1][t // 2 % 4])
            if estado == "pronta": p.update(olhos="feliz", cauda=[1, -1][t % 2])
        elif estado == "pensando": p.update(olhar=[[-1, -1], [0, -1], [1, -1], [0, -1]][t // 3 % 4], pose="sentado", solta="ponto")
        elif estado == "escrevendo": p.update(olhar=[[1, 0], [1, 1]][t % 2], pata=1 + t % 2, pose="sentado")
        elif estado == "respondendo": p.update(boca=["aberta", "", "mastiga", ""][int(agora * 5) % 4], cauda=[0, 1][t // 2 % 2])
        elif estado == "pesquisando": p.update(olhar=[[-1, 1], [0, 1], [1, 1], [0, 1]][t % 4], passo=1 + t % 2, vira=t // 6 % 2)
        elif estado == "sem_contato": p.update(pose="deitado", olhos="fechado", solta="z")
        elif estado in ("erro", "sem_chave"): p.update(olhos="triste", orelha=1, pose="sentado")
        if pisca and p["olhos"] == "normal": p["olhos"] = "fechado"
        return p, ms, 0.12 if estado == "respondendo" or pisca else 0.25

def desenha(d, ox, oy, q, p, ms, larg=99, alt=99):
    """Pinta em (ox, oy) com pontos de q pixels, sem passar de larg por alt células."""
    c = {**no_ar(p["solta"], ms, CABECA_Y[p["pose"]]), **pontos(p)}
    for (x, y), k in c.items():
        if 0 <= x < larg and -2 <= y < alt: d.rectangle((ox + x * q, oy + y * q, ox + x * q + q - 1, oy + y * q + q - 1), fill=CORES[k])
