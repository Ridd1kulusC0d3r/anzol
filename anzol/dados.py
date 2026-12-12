"""Download e conversão de datasets públicos para o formato url,rotulo."""

from __future__ import annotations

import csv
import io
import random
import urllib.request
import zipfile
from pathlib import Path

PHIUSIIL_URL = "https://archive.ics.uci.edu/static/public/967/phiusiil+phishing+url+dataset.zip"
PHIUSIIL_CSV = "PhiUSIIL_Phishing_URL_Dataset.csv"
# No arquivo original, label 1 = legítima e 0 = phishing.
PHIUSIIL_ROTULOS = {"1": "legitima", "0": "phishing"}


def baixar_phiusiil(destino: Path, amostra: int | None = 30000, semente: int = 1) -> int:
    """Baixa o PhiUSIIL (UCI #967, CC BY 4.0) e grava url,rotulo. Devolve o nº de linhas."""
    requisicao = urllib.request.Request(PHIUSIIL_URL, headers={"User-Agent": "anzol"})
    with urllib.request.urlopen(requisicao, timeout=180) as resposta:
        pacote = zipfile.ZipFile(io.BytesIO(resposta.read()))
    with pacote.open(PHIUSIIL_CSV) as bruto:
        leitor = csv.DictReader(io.TextIOWrapper(bruto, encoding="utf-8", errors="replace"))
        linhas = [(r["URL"], PHIUSIIL_ROTULOS[r["label"]]) for r in leitor if r.get("label") in PHIUSIIL_ROTULOS]
    if amostra and amostra < len(linhas):
        linhas = random.Random(semente).sample(linhas, amostra)

    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    with destino.open("w", newline="", encoding="utf-8") as arquivo:
        escritor = csv.writer(arquivo)
        escritor.writerow(["url", "rotulo"])
        escritor.writerows(linhas)
    return len(linhas)
