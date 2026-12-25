"""O que o instalador libera na rede da casa para cada serviço."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys

import pytest

CAIXA = Path(__file__).parent.parent / "tvbox"
HA = "192.168.1.10"


def liberados(tmp_path: Path, url: str, nomes: str) -> list[set[str]]:
    """Roda a conferência do próprio instalador: o que a casa e o agente vão poder alcançar."""
    (tmp_path / "resolv.conf").write_text(f"nameserver {nomes}\n", encoding="utf-8")
    texto = (CAIXA / "instalar.sh").read_text(encoding="utf-8")
    programa = texto.split("<<'PY'\n")[1].split("\nPY\n")[0]
    programa = programa.replace("/etc/resolv.conf", (tmp_path / "resolv.conf").as_posix())
    feito = subprocess.run(
        [sys.executable, "-I", "-B", "-", str(CAIXA), f"{HA}:8123", url, "modelo", "", "", ""],
        input=programa.encode(),
        env={**os.environ, "GUARA_URL": url},
        capture_output=True,
        check=True,
    )
    return [set(linha.split()) for linha in feito.stdout.decode().splitlines()]


@pytest.mark.parametrize(
    ("url", "nomes", "da_casa", "do_agente"),
    [
        ("https://ia.exemplo.com/v1", "127.0.0.53", {HA}, {"127.0.0.53"}),
        (
            "http://192.168.1.30:11434/v1",
            "192.168.1.1",
            {HA, "192.168.1.30", "192.168.1.1"},
            {"127.0.0.53", "192.168.1.30", "192.168.1.1"},
        ),
        ("http://localhost:11434/v1", "127.0.0.53", {HA}, {"127.0.0.53", "127.0.0.1"}),
        # A IA no mesmo servidor do Home Assistant: o endereço é um só, e o agente precisa dele.
        (f"http://{HA}:11434/v1", "127.0.0.53", {HA}, {"127.0.0.53", HA}),
    ],
)
def test_agente_so_alcanca_a_ia_e_os_nomes(tmp_path, url, nomes, da_casa, do_agente):
    assert liberados(tmp_path, url, nomes) == [da_casa, do_agente]


@pytest.mark.parametrize("servico", ["guara-agente", "guara-casa"])
def test_rede_da_casa_nasce_bloqueada(servico):
    unidade = (CAIXA / "servicos" / f"{servico}.service").read_text(encoding="utf-8")
    barrado = next(li for li in unidade.splitlines() if li.startswith("IPAddressDeny="))
    assert {"10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"} <= set(barrado[14:].split())
