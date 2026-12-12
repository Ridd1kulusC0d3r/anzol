"""Lista de domínios populares (Tranco) usada como segunda opinião da árvore.

A árvore só vê a forma do domínio. No PhiUSIIL, os sites legítimos quase nunca
têm subdomínio, então ela desconfia de accounts.google.com ou
login.microsoftonline.com. Uma lista de domínios muito visitados corrige isso,
com três cuidados:

1. Plataformas abertas (github.io, wixsite.com, sharepoint.com...) ficam fora:
   qualquer pessoa publica ali.
2. Domínios registráveis com muitos hosts de phishing no treino entram como
   plataformas aprendidas.
3. Hosts exatos vistos como phishing no treino nunca são liberados pela lista.

A lista nunca marca nada como phishing: ela só libera domínios conhecidos.
"""

from __future__ import annotations

import csv
import io
import urllib.request
import zipfile
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from .features import PLATAFORMAS, dividir_host, em_plataforma

TRANCO_URL = "https://tranco-list.eu/top-1m.csv.zip"


def baixar_tranco(destino: Path) -> int:
    """Baixa a lista Tranco top 1 milhão (posição,domínio). Devolve o nº de linhas."""
    requisicao = urllib.request.Request(TRANCO_URL, headers={"User-Agent": "anzol"})
    with urllib.request.urlopen(requisicao, timeout=180) as resposta:
        pacote = zipfile.ZipFile(io.BytesIO(resposta.read()))
    nome = next(n for n in pacote.namelist() if n.endswith(".csv"))
    dados = pacote.read(nome)
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(dados)
    return dados.count(b"\n")


def ler_tranco(caminho: Path, top: int) -> list[str]:
    """Lê os `top` primeiros domínios registráveis da lista, sem repetir."""
    vistos: dict[str, None] = {}
    with Path(caminho).open(newline="", encoding="utf-8") as arquivo:
        for linha in csv.reader(arquivo):
            if len(vistos) >= top:
                break
            if len(linha) < 2:
                continue
            registravel = dividir_host(linha[1])[1]
            if registravel:
                vistos.setdefault(registravel, None)
    return list(vistos)


@dataclass
class ListaConfiavel:
    """Domínios liberados e o que foi excluído, com o motivo guardado no modelo."""

    confiaveis: frozenset = field(default_factory=frozenset)
    plataformas_aprendidas: frozenset = field(default_factory=frozenset)
    hosts_abusados: frozenset = field(default_factory=frozenset)
    top: int = 0
    minimo_abusos: int = 0

    def __len__(self) -> int:
        return len(self.confiaveis)

    def libera(self, host: str) -> bool:
        """True se o host pertence a um domínio popular e não há sinal de abuso."""
        if not host or host in self.hosts_abusados or em_plataforma(host):
            return False
        registravel = dividir_host(host)[1]
        return registravel in self.confiaveis


def construir_lista(tranco: Path, hosts_treino: list[str], phishing_treino: list[bool], *, top: int = 50000, minimo_abusos: int = 10) -> ListaConfiavel:
    """Monta a lista a partir da Tranco e dos hosts de phishing do conjunto de TREINO.

    minimo_abusos: um domínio registrável com pelo menos esse número de
    subdomínios diferentes rotulados como phishing vira plataforma aprendida.
    """
    abusados: set[str] = set()
    subdominios_ruins: dict[str, set[str]] = defaultdict(set)
    for host, ruim in zip(hosts_treino, phishing_treino, strict=True):
        if not ruim or not host:
            continue
        abusados.add(host)
        subdominio, registravel = dividir_host(host)
        if registravel and subdominio and subdominio != "www":
            subdominios_ruins[registravel].add(host)
    aprendidas = {r for r, hosts in subdominios_ruins.items() if len(hosts) >= minimo_abusos}

    populares = ler_tranco(tranco, top)
    confiaveis = {d for d in populares if d not in aprendidas and not em_plataforma(d, PLATAFORMAS)}
    # Só interessam hosts abusados dentro de domínios que a lista liberaria.
    abusados = {h for h in abusados if dividir_host(h)[1] in confiaveis}
    return ListaConfiavel(
        confiaveis=frozenset(confiaveis),
        plataformas_aprendidas=frozenset(aprendidas),
        hosts_abusados=frozenset(abusados),
        top=top,
        minimo_abusos=minimo_abusos,
    )
