"""Extração de características léxicas de URLs.

Só lê o texto da URL: nenhum site é acessado. O domínio registrável vem da
Public Suffix List embutida no tldextract (sem rede).
"""

from __future__ import annotations

import ipaddress
import math
import re
from collections import Counter
from functools import lru_cache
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
        "t.ly",
        "bit.do",
        "cutt.us",
        "s.id",
        "app.link",
        "linktr.ee",
        "lnkd.in",
        "buff.ly",
        "qrco.de",
        "v.gd",
        "x.gd",
    }
)

# Serviços onde qualquer pessoa publica um site num subdomínio. Um domínio
# popular dessa lista não prova nada: o golpista hospeda ali de graça.
# Casa o host exato ou qualquer subdomínio dele.
PLATAFORMAS = frozenset(
    {
        "000webhostapp.com",
        "aliyuncs.com",
        "alwaysdata.net",
        "amazonaws.com",
        "appdomain.cloud",
        "appspot.com",
        "atwebpages.com",
        "azurewebsites.net",
        "b-cdn.net",
        "blogspot.com",
        "bplaced.net",
        "canva.site",
        "carrd.co",
        "changeip.us",
        "cloudapp.azure.com",
        "cloudfront.net",
        "ddns.net",
        "ddnsgeek.com",
        "deno.dev",
        "digitaloceanspaces.com",
        "docs.google.com",
        "drive.google.com",
        "duckdns.org",
        "dvrdns.org",
        "dweb.link",
        "dynamic-dns.net",
        "elementor.cloud",
        "epizy.com",
        "eth.limo",
        "firebaseapp.com",
        "fly.dev",
        "formstack.com",
        "framer.app",
        "freevar.com",
        "gitbook.io",
        "github.io",
        "glitch.me",
        "godaddysites.com",
        "googleapis.com",
        "gotdns.ch",
        "great-site.net",
        "herokuapp.com",
        "hopto.org",
        "hsforms.com",
        "hubspotpagebuilder.com",
        "infinityfreeapp.com",
        "ipfs.dweb.link",
        "ipfs.io",
        "jimdofree.com",
        "jimdosite.com",
        "jotform.com",
        "live-website.com",
        "mailchimpsites.com",
        "myclickfunnels.com",
        "myddns.me",
        "myportfolio.com",
        "myqcloud.com",
        "myshopify.com",
        "mystrikingly.com",
        "netlify.app",
        "netsolhost.com",
        "ngrok-free.app",
        "ngrok.io",
        "no-ip.com",
        "no-ip.org",
        "notion.site",
        "ondigitalocean.app",
        "onedrive.live.com",
        "onrender.app",
        "onrender.com",
        "pages.dev",
        "pantheonsite.io",
        "plesk.page",
        "podia.com",
        "pythonanywhere.com",
        "r2.dev",
        "redirectme.net",
        "repl.co",
        "replit.app",
        "replit.com",
        "rf.gd",
        "script.google.com",
        "secureserver.net",
        "servehttp.com",
        "sharepoint.com",
        "sites.google.com",
        "square.site",
        "squarespace.com",
        "storage.googleapis.com",
        "surge.sh",
        "sytes.net",
        "thinkific.com",
        "timeweb.ru",
        "tripod.com",
        "tumblr.com",
        "tw1.ru",
        "typeform.com",
        "vercel.app",
        "wcomhost.com",
        "web.app",
        "webflow.io",
        "webhostbox.net",
        "weebly.com",
        "wixsite.com",
        "wordpress.com",
        "workers.dev",
        "yandexcloud.net",
        "zapto.org",
        "zendesk.com",
        "zohopublic.com",
    }
)

# Famílias com um domínio por país (blogspot.com.br, blogspot.de, webnode.es...).
FAMILIAS_PLATAFORMA = frozenset({"blogspot", "webnode", "jimdo", "wixsite", "weebly"})

# Marcas mais imitadas em iscas (globais e brasileiras). Só nomes com 5 letras
# ou mais: "inter", "caixa" curtos demais geram falso positivo como substring.
MARCAS = tuple(
    """paypal apple icloud microsoft office365 outlook hotmail google gmail facebook instagram whatsapp netflix amazon
    ebay fedex coinbase binance metamask steam roblox linkedin adobe dropbox docusign chase wellsfargo bankofamerica
    bradesco santander nubank bancobrasil mercadolivre mercadopago correios receita serasa picpay magalu
    americanas shopee sicredi sicoob c6bank yahoo verizon telegram discord twitter trezor ledger uniswap opensea
    pancakeswap blockchain kraken bybit spotify tiktok youtube airbnb booking alibaba aliexpress walmart costco
    barclays citibank revolut venmo cashapp sparkasse postbank laposte vodafone movistar""".split()
) + ("itau", "caixa", "dhl", "usps", "hsbc")
# Marcas do governo: legítimas só sob gov.br. "gov-br-beneficio.online" imita; "receita.fazenda.gov.br" não.
_MARCAS_GOVERNO = ("govbr", "inss", "fgts", "detran", "receita")
MARCAS += _MARCAS_GOVERNO[:-1]
_MARCAS_LONGAS = tuple(m for m in MARCAS if len(m) >= 5)
_VOGAIS = frozenset("aeiou")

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
    "plataforma": "hospedado em plataforma aberta (github.io, wixsite...)",
    "marca_imitada": "nome de marca conhecida fora do domínio oficial dela",
    "marca_typo": "domínio a 1 ou 2 letras de uma marca (typosquatting)",
    "comprimento_sld": "tamanho do nome registrado (sem sufixo)",
    "vogais_sld": "proporção de vogais no nome registrado",
    "consoantes_seguidas": "maior sequência de consoantes no nome registrado",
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


@lru_cache(maxsize=1)
def _psl():
    import tldextract

    # Lista embutida no pacote: nada é baixado.
    return tldextract.TLDExtract(suffix_list_urls=(), cache_dir=None)


@lru_cache(maxsize=65536)
def dividir_host(host: str) -> tuple[str, str]:
    """Separa (subdomínio, domínio registrável) pela Public Suffix List.

    "www2.bancobrasil.com.br" -> ("www2", "bancobrasil.com.br").
    Para IP, "localhost" ou sufixo puro devolve ("", "").
    """
    host = host.lower().strip(".")
    if not host:
        return "", ""
    partes = _psl()(host)
    registravel = partes.top_domain_under_public_suffix
    return (partes.subdomain, registravel) if registravel else ("", "")


def dominio_registravel(url_ou_host: str) -> str:
    """Domínio que alguém registrou: login.itau.com.br -> itau.com.br."""
    return dividir_host(_host(url_ou_host))[1]


def em_plataforma(host: str, plataformas=PLATAFORMAS) -> bool:
    """True se o host é uma plataforma da lista, um subdomínio dela ou de uma família."""
    rotulos = host.lower().strip(".").split(".")
    if any(".".join(rotulos[i:]) in plataformas for i in range(len(rotulos))):
        return True
    registravel = dividir_host(host)[1]
    return bool(registravel) and registravel.split(".")[0] in FAMILIAS_PLATAFORMA


def _distancia(a: str, b: str, limite: int) -> int:
    """Distância de edição (Levenshtein), parando cedo acima do limite."""
    if abs(len(a) - len(b)) > limite:
        return limite + 1
    anterior = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        atual = [i]
        for j, cb in enumerate(b, 1):
            atual.append(min(anterior[j] + 1, atual[j - 1] + 1, anterior[j - 1] + (ca != cb)))
        if min(atual) > limite:
            return limite + 1
        anterior = atual
    return anterior[-1]


def nome_registrado(host: str) -> str:
    """Parte do domínio registrável antes do sufixo: login.itau.com.br -> itau."""
    registravel = dividir_host(host)[1]
    return (registravel or host).split(".")[0]


def marcas_imitadas(host: str) -> list[str]:
    """Marcas que aparecem no host sem que o nome registrado seja a própria marca."""
    sld = nome_registrado(host)
    plano = host.replace(".", "").replace("-", "")
    oficial = host == "gov.br" or host.endswith(".gov.br")
    return [m for m in MARCAS if m in plano and m != sld and not (oficial and m in _MARCAS_GOVERNO)]


def marca_parecida(host: str) -> str:
    """Marca da qual o nome registrado está a 1 letra (2 para nomes longos), sem ser igual."""
    sld = nome_registrado(host)
    if len(sld) < 5:
        return ""
    for m in _MARCAS_LONGAS:
        if m != sld and _distancia(sld, m, 1 if len(m) < 7 else 2) <= (1 if len(m) < 7 else 2):
            return m
    return ""


def _host(url: str) -> str:
    return (urlsplit(_com_esquema(url)).hostname or "").lower()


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

    tld = host.rsplit(".", 1)[-1]
    subdominio, registravel = ("", "") if tem_ip else dividir_host(host)
    niveis = [r for r in subdominio.split(".") if r]
    if niveis[:1] == ["www"]:  # www não diz nada sobre a intenção
        niveis = niveis[1:]
    minusculo = bruta.lower()

    return {
        "comprimento_url": len(bruta),
        "comprimento_host": len(host),
        "num_subdominios": len(niveis),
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
        "plataforma": int(bool(host) and not tem_ip and em_plataforma(host)),
        **_forma_do_nome("" if tem_ip else host),
    }


def _forma_do_nome(host: str) -> dict[str, float]:
    sld = nome_registrado(host) if host else ""
    letras = [c for c in sld if c.isalpha()]
    seguidas = maior = 0
    for c in sld:
        seguidas = seguidas + 1 if c.isalpha() and c not in _VOGAIS else 0
        maior = max(maior, seguidas)
    return {
        "marca_imitada": int(bool(host) and bool(marcas_imitadas(host))),
        "marca_typo": int(bool(host) and bool(marca_parecida(host))),
        "comprimento_sld": len(sld),
        "vogais_sld": round(sum(c in _VOGAIS for c in letras) / max(len(letras), 1), 3),
        "consoantes_seguidas": maior,
    }
