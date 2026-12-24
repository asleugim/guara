"""Confere se o card desenha o mesmo que a TV: python cartao/confere.py [pasta de lobo.py] [folha.png]."""

import itertools
import json
from pathlib import Path
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1] if len(sys.argv) > 1 else str(Path(__file__).parent.parent / "tvbox"))
import lobo

TEMPOS = [
    "sunny",
    "clear-night",
    "partlycloudy",
    "cloudy",
    "rainy",
    "pouring",
    "lightning",
    "lightning-rainy",
    "fog",
    "hail",
    "windy",
    "windy-variant",
    "snowy",
    "exceptional",
]


def pinta(c, n, rets):
    """As células visíveis, com a última cor de cada uma."""
    tela = {}
    for x, y, w, h, cor in rets:
        for j in range(max(0, y), min(n, y + h)):
            for i in range(max(0, x), min(c, x + w)):
                tela[f"{i},{j}"] = list(cor)
    return tela


quando = 1798073000
poses = [
    lobo.BASE | {"roupa": r} | q[1]
    for r in lobo.ROUPAS
    for x in lobo.REACOES.values()
    for q in x["q"]
]
cenas = []
for i, (tempo, (hora, alt, p, sobe), sul, dias) in enumerate(
    itertools.product(
        TEMPOS,
        ((0.5, -50, None, True), (5.6, -3, None, True), (6.5, 12, 0.1, True), (12, 80, 0.5, False),
         (18, 4, 0.98, False), (18.6, -4, None, False), (21.8, -40, None, False)),
        (True, False),
        (0, 4, 8, 15, 21),
    )
):  # fmt: skip
    z = {"c": tempo, "alt": alt, "p": p, "sobe": sobe, "sul": sul, "hora": hora, "mes": 1 + i % 12}
    cenas.append(
        (
            92 if i % 2 else 30,
            36 if i % 2 else 29,
            5,
            quando + dias * 86400 + i * 0.37,
            z,
            0 if i % 2 else 13,
        )
    )
with tempfile.TemporaryDirectory() as pasta:
    codigo = (Path(__file__).parent / "guara-card.js").read_text(encoding="utf-8")
    Path(pasta, "card.mjs").write_text(codigo, encoding="utf-8")
    Path(pasta, "roda.mjs").write_text(
        'import { pontos, cenario } from "./card.mjs"; import fs from "fs";'
        "const { poses, cenas } = JSON.parse(fs.readFileSync(0));"
        "console.log(JSON.stringify([poses.map((p) => pontos(p).map(String).sort()),"
        "cenas.map((c) => cenario(...c))]))"
    )
    saida = subprocess.run(
        ["node", "roda.mjs"],
        cwd=pasta,
        input=json.dumps({"poses": poses, "cenas": cenas}).encode(),
        capture_output=True,
        check=True,
    ).stdout
do_card, cenas_do_card = json.loads(saida)
ruins = [
    p
    for p, card in zip(poses, do_card, strict=True)
    if sorted(f"{x},{y},{k}" for (x, y), k in lobo.pontos(p).items()) != card
]
for caso, card in zip(cenas, cenas_do_card, strict=True):
    tv = lobo.cenario(*caso)
    if pinta(*caso[:2], tv[0]) != pinta(*caso[:2], card[0]) or list(tv[1:]) != card[1:]:
        ruins.append(caso)
print(f"{len(poses)} poses e {len(cenas)} cenários, {len(ruins)} diferentes", ruins[:2])
if len(sys.argv) > 2:
    from PIL import Image, ImageDraw

    larg, alt, q = 60, 36, 4
    linhas = [
        ("sunny", 5.6, -3, None, True, 0), ("sunny", 12, 80, 0.5, True, 0),
        ("partlycloudy", 9, 40, 0.25, True, 0), ("sunny", 18, 4, 0.96, False, 0),
        ("cloudy", 14, 60, 0.6, False, 0), ("rainy", 14, 60, 0.6, False, 0),
        ("pouring", 21, -40, None, False, 0), ("lightning-rainy", 21, -40, None, False, 0),
        ("clear-night", 21.8, -40, None, False, 0), ("clear-night", 19.5, -20, None, False, 18),
        ("clear-night", 20, -20, None, False, 21), ("clear-night", 2, -40, None, True, 8),
        ("fog", 7, 14, 0.1, True, 0), ("windy", 15, 45, 0.7, False, 0),
        ("hail", 15, 45, 0.7, False, 0), ("sunny", 12, 60, 0.5, True, 200),
    ]  # fmt: skip
    folha = Image.new("RGB", (4 * (larg * q + 8), 4 * (alt * q + 8)))
    d = ImageDraw.Draw(folha)
    for i, (c, hora, a, p, sobe, dias) in enumerate(linhas):
        ox, oy = i % 4 * (larg * q + 8), i // 4 * (alt * q + 8)
        z = {"c": c, "alt": a, "p": p, "sobe": sobe, "sul": True, "hora": hora}
        z["mes"] = 12 if dias < 100 else 7
        t = (quando // 9) * 9 + dias * 86400 + 0.2
        t -= t % 9 - 0.2
        tela = pinta(larg, alt, lobo.cenario(larg, alt, 6, t, z)[0])
        for pos, cor in tela.items():
            x, y = map(int, pos.split(","))
            d.rectangle(
                (ox + x * q, oy + y * q, ox + x * q + q - 1, oy + y * q + q - 1), tuple(cor)
            )
        lobo.desenha(d, ox + 18 * q, oy + 6 * q, q, lobo.BASE, 0)
    folha.save(sys.argv[2])
sys.exit(bool(ruins))
