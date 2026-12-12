"""Extração de características léxicas de URLs.

Só lê o texto da URL: nenhum site é acessado. Usa apenas a biblioteca padrão.
"""

from __future__ import annotations

import ipaddress
import math
import re
from collections import Counter
from urllib.parse import urlsplit

# Palavras comuns em iscas de phishing (português e inglês).
PALAVRAS_ISCA = (
    "login",
    "logon",
    "signin",
    "verify",
    "verifica",
    "secure",
    "seguro",
    "account",
    "conta",
    "update",
    "atualiza",
    "confirm",
    "confirma",
    "banking",
    "banco",
    "senha",
    "password",
    "suporte",
    "support",
    "unlock",
    "desbloq",
    "billing",
    "fatura",
    "pagamento",
    "payment",
    "wallet",
    "recupera",
    "token",
)

# TLDs baratos e frequentes em campanhas (heurística, não lista de bloqueio).
TLDS_SUSPEITOS = frozenset(
    {
        "xyz",
        "top",
        "club",
        "online",
        "site",
        "icu",
        "live",
        "info",
        "buzz",
        "monster",
        "rest",
        "cfd",
        "sbs",
        "click",
        "link",
        "shop",
        "work",
        "support",
    }
)

ENCURTADORES = frozenset(
    {
        "bit.ly",
        "tinyurl.com",
        "t.co",
        "goo.gl",
        "is.gd",
        "cutt.ly",
        "ow.ly",
        "rebrand.ly",
        "shorturl.at",
        "rb.gy",
        "tiny.cc",
    }
)

# Nome da característica -> descrição usada em relatórios e no "explicar".
DESCRICOES = {
    "comprimento_url": "tamanho total da URL",
    "comprimento_host": "tamanho do domínio",
    "num_subdominios": "níveis antes do domínio registrado (sem contar www)",
    "num_hifens_host": "hífens no domínio",
    "num_digitos_host": "dígitos no domínio",
    "entropia_host": "aleatoriedade do domínio (DGA)",
    "tem_ip": "IP no lugar do domínio",
    "tem_arroba": "@ na URL (esconde o destino real)",
    "usa_https": "usa HTTPS",
    "tem_porta": "porta explícita",
    "tld_suspeito": "TLD barato frequente em campanhas",
    "encurtador": "encurtador de link",
    "palavras_isca": "palavras-isca (login, senha, verify...)",
    "comprimento_caminho": "tamanho do caminho após o domínio",
    "num_parametros": "parâmetros na query string",
    "punycode": "punycode xn-- (possível homógrafo)",
}
FEATURES = tuple(DESCRICOES)

_ESQUEMA = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*://")


def _com_esquema(url: str) -> str:
    bruta = url.strip()
    return bruta if _ESQUEMA.match(bruta) else "http://" + bruta


def entropia(texto: str) -> float:
    """Entropia de Shannon em bits por caractere."""
    if not texto:
        return 0.0
    total = len(texto)
    return -sum((n / total) * math.log2(n / total) for n in Counter(texto).values())


def so_host(url: str) -> str:
    """Reduz a URL ao nome do host, em minúsculas e sem o "www." inicial.

    Evita que o modelo aprenda atalhos de um dataset, como "toda URL legítima
    é https, sem caminho e começa com www".
    """
    host = (urlsplit(_com_esquema(url)).hostname or url.strip()).lower()
    return host[4:] if host.startswith("www.") and host.count(".") > 1 else host


def extrair(url: str) -> dict[str, float]:
    """Transforma uma URL em números que a árvore consegue comparar."""
    bruta = url.strip()
    partes = urlsplit(_com_esquema(bruta))
    host = (partes.hostname or "").lower()
    try:
        porta = partes.port
    except ValueError:
        porta = None
    try:
        ipaddress.ip_address(host)
        tem_ip = 1
    except ValueError:
        tem_ip = 0

    rotulos = [r for r in host.split(".") if r]
    tld = rotulos[-1] if rotulos else ""
    if rotulos[:1] == ["www"]:  # www não diz nada sobre a intenção
        rotulos = rotulos[1:]
    minusculo = bruta.lower()

    return {
        "comprimento_url": len(bruta),
        "comprimento_host": len(host),
        "num_subdominios": 0 if tem_ip else max(len(rotulos) - 2, 0),
        "num_hifens_host": host.count("-"),
        "num_digitos_host": sum(c.isdigit() for c in host),
        "entropia_host": round(entropia(host.replace(".", "")), 3),
        "tem_ip": tem_ip,
        "tem_arroba": int("@" in (partes.netloc + partes.path)),
        "usa_https": int(partes.scheme == "https"),
        "tem_porta": int(porta is not None),
        "tld_suspeito": int(tld in TLDS_SUSPEITOS),
        "encurtador": int(host in ENCURTADORES),
        "palavras_isca": sum(p in minusculo for p in PALAVRAS_ISCA),
        "comprimento_caminho": len(partes.path),
        "num_parametros": len([p for p in partes.query.split("&") if p]),
        "punycode": int("xn--" in host),
    }
