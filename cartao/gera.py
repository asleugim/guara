"""Junta os desenhos da TV (lobo.py) ao card: python cartao/gera.py [caminho de lobo.py]."""

import importlib.util
import json
from pathlib import Path
import sys

aqui = Path(__file__).parent
fonte = sys.argv[1] if len(sys.argv) > 1 else aqui.parent / "tvbox" / "lobo.py"
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("lobo", fonte)
lobo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lobo)
nomes = "LOBO SENTADO DEITADO CORES CABECA_Y OLHOS BOCAS ROUPAS SIMBOLOS REACOES OCIOSO BASE PERNAS CEU MATO LUA SOL"
dados = json.dumps(
    {n: getattr(lobo, n) for n in nomes.split()}, ensure_ascii=False, separators=(",", ":")
)
frases, bloco = [], None
for linha in (aqui / "frases.txt").read_text(encoding="utf-8").splitlines():
    if linha.startswith("["):
        tema, sabe, quando, peso = (c.strip() for c in linha.strip("[]").split(";"))
        bloco = {"t": tema, "s": sabe.split(), "q": quando.split(), "p": int(peso), "f": []}
        frases.append(bloco)
    elif linha and not linha.startswith("#"):
        bloco["f"].append(linha)
modelo = (aqui / "modelo.js").read_text(encoding="utf-8")
assert modelo.count("/*DADOS*/ null") == 1
(aqui / "guara-card.js").write_text(
    modelo.replace("/*DADOS*/ null", dados).replace(
        "/*FRASES*/ []", json.dumps(frases, ensure_ascii=False, separators=(",", ":"))
    ), encoding="utf-8", newline="\n"
)
