"""Download de datasets públicos e montagem do CSV de treino (url,rotulo[,fonte])."""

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


# Domínios de phishing ativos, atualizados várias vezes por dia (licença MIT).
FEED_URL = "https://raw.githubusercontent.com/mitchellkrogza/Phishing.Database/master/phishing-domains-ACTIVE.txt"


def baixar_feed(destino: Path) -> int:
    """Baixa a lista de domínios de phishing ativos do Phishing.Database. Devolve o nº de hosts."""
    requisicao = urllib.request.Request(FEED_URL, headers={"User-Agent": "anzol"})
    with urllib.request.urlopen(requisicao, timeout=300) as resposta:
        texto = resposta.read().decode("utf-8", errors="replace")
    hosts = sorted({linha.strip().lower() for linha in texto.splitlines() if linha.strip() and not linha.startswith("#")})
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text("\n".join(hosts) + "\n", encoding="utf-8")
    return len(hosts)


def montar_mistura(
    destino: Path,
    phiusiil: Path,
    feed: Path,
    tranco: Path,
    *,
    n_feed: int = 100000,
    n_tranco: int = 100000,
    tranco_de: int = 50000,
    tranco_ate: int = 300000,
    semente: int = 1,
) -> dict[str, int]:
    """Junta três fontes num CSV url,rotulo,fonte, só com domínios (use --so-host).

    - phiusiil: o dataset inteiro (2022, legítimas e phishing);
    - feed: phishing atual do Phishing.Database;
    - tranco: legítimas das posições tranco_de..tranco_ate da Tranco. Começa
      depois do top usado pela lista e pela naturalidade, para não dar resposta
      ao modelo.

    Hosts repetidos entre as fontes e domínios da Tranco que aparecem no feed
    ficam de fora.
    """
    from .features import dividir_host, so_host

    sorteio = random.Random(semente)
    linhas: list[tuple[str, str, str]] = []
    vistos: set[str] = set()
    with Path(phiusiil).open(newline="", encoding="utf-8") as arquivo:
        for r in csv.DictReader(arquivo):
            linhas.append((r["url"], r["rotulo"], "phiusiil"))
            vistos.add(so_host(r["url"]))

    ruins = [h for h in (so_host(x) for x in Path(feed).read_text(encoding="utf-8").split()) if h]
    ruins_set = set(ruins)
    novos = sorted({h for h in ruins if h not in vistos})
    escolhidos = sorteio.sample(novos, min(n_feed, len(novos)))
    linhas += [(h, "phishing", "feed") for h in escolhidos]
    vistos.update(escolhidos)

    registraveis_ruins = {dividir_host(h)[1] for h in ruins_set}
    candidatos = []
    with Path(tranco).open(newline="", encoding="utf-8") as arquivo:
        for posicao, linha in enumerate(csv.reader(arquivo)):
            if posicao >= tranco_ate:
                break
            if posicao < tranco_de or len(linha) < 2:
                continue
            host = so_host(linha[1])
            if host and host not in vistos and host not in ruins_set and host not in registraveis_ruins:
                candidatos.append(host)
    legitimas = sorteio.sample(candidatos, min(n_tranco, len(candidatos)))
    linhas += [(h, "legitima", "tranco") for h in legitimas]

    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    with destino.open("w", newline="", encoding="utf-8") as arquivo:
        escritor = csv.writer(arquivo)
        escritor.writerow(["url", "rotulo", "fonte"])
        escritor.writerows(linhas)
    contagem: dict[str, int] = {}
    for _, _, fonte in linhas:
        contagem[fonte] = contagem.get(fonte, 0) + 1
    return contagem
