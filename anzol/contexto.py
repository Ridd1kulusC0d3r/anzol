"""Características que dependem de dados: aprendidas no treino e guardadas no modelo.

- naturalidade: quão "normal" é o nome registrado, segundo um modelo de
  trigramas de caracteres treinado em nomes de sites legítimos. Nomes gerados
  por algoritmo (x7k2qz9wpl3m) ficam muito abaixo dos nomes humanos.
- tld_risco: fração de phishing de cada TLD no conjunto de TREINO, suavizada
  para TLDs raros.

Nada aqui olha para o conjunto de teste. Nas linhas de treino, as duas
colunas são calculadas "deixando a própria linha de fora" (leave-one-out): sem
isso, cada nome legítimo do treino pareceria natural só porque ajudou a montar
o modelo de nomes, e o modelo aprenderia uma vantagem que nomes novos não têm.
"""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field

from .features import dividir_host, nome_registrado

DESCRICOES_CONTEXTO = {
    "naturalidade": "quão comum é o nome entre sites legítimos (mais baixo = mais estranho)",
    "tld_risco": "fração de phishing deste TLD no treino",
}
COLUNAS_CONTEXTO = tuple(DESCRICOES_CONTEXTO)
_ALFABETO = 40  # letras, dígitos, hífen e marcadores de início e fim
_SUAVIZACAO_TLD = 20


def tld(host: str) -> str:
    registravel = dividir_host(host)[1]
    return (registravel or host).rsplit(".", 1)[-1]


@dataclass
class Contexto:
    trigramas: dict = field(default_factory=dict)
    prefixos: dict = field(default_factory=dict)
    risco_tld: dict = field(default_factory=dict)
    risco_padrao: float = 0.0
    naturalidade_p5: float = 0.0  # 5% dos nomes legítimos ficam abaixo disto
    fonte_nomes: str = ""
    corpus: frozenset = field(default_factory=frozenset)
    contagem_tld: dict = field(default_factory=dict)

    @classmethod
    def ajustar(cls, hosts: list[str], phishing: list[bool], nomes_legitimos: list[str], fonte_nomes: str) -> Contexto:
        ctx = cls(fonte_nomes=fonte_nomes)
        trigramas: Counter = Counter()
        prefixos: Counter = Counter()
        for nome in nomes_legitimos:
            s = "^^" + nome + "$"
            for k in range(2, len(s)):
                trigramas[s[k - 2 : k + 1]] += 1
                prefixos[s[k - 2 : k]] += 1
        ctx.trigramas, ctx.prefixos = dict(trigramas), dict(prefixos)
        ctx.corpus = frozenset(nomes_legitimos)
        amostra = sorted(ctx.naturalidade(n, deixar_de_fora=True) for n in nomes_legitimos[:20000])
        ctx.naturalidade_p5 = amostra[len(amostra) // 20] if amostra else 0.0

        contagem: Counter = Counter()
        ruins: Counter = Counter()
        for host, ruim in zip(hosts, phishing, strict=True):
            t = tld(host)
            contagem[t] += 1
            ruins[t] += int(ruim)
        total = max(len(phishing), 1)
        ctx.risco_padrao = sum(phishing) / total
        ctx.risco_tld = {t: (ruins[t] + _SUAVIZACAO_TLD * ctx.risco_padrao) / (n + _SUAVIZACAO_TLD) for t, n in contagem.items()}
        ctx.contagem_tld = {t: (n, ruins[t]) for t, n in contagem.items()}
        return ctx

    def naturalidade(self, nome: str, *, deixar_de_fora: bool = False) -> float:
        """Log-probabilidade média por caractere (trigramas com suavização de Laplace).

        deixar_de_fora: se o nome faz parte do corpus, desconta as contagens dele.
        """
        s = "^^" + nome + "$"
        menos = 1 if deixar_de_fora and nome in self.corpus else 0
        logs = []
        for k in range(2, len(s)):
            tri = max(self.trigramas.get(s[k - 2 : k + 1], 0) - menos, 0)
            pre = max(self.prefixos.get(s[k - 2 : k], 0) - menos, 0)
            logs.append(math.log((tri + 1) / (pre + _ALFABETO)))
        return sum(logs) / len(logs)

    def risco(self, host: str, phishing_da_linha: bool | None = None) -> float:
        """Risco do TLD. Numa linha de treino, sem contar o rótulo dela mesma."""
        t = tld(host)
        if phishing_da_linha is None or t not in self.contagem_tld:
            return self.risco_tld.get(t, self.risco_padrao)
        n, ruins = self.contagem_tld[t]
        return (ruins - int(phishing_da_linha) + _SUAVIZACAO_TLD * self.risco_padrao) / (n - 1 + _SUAVIZACAO_TLD)

    def colunas(self, host: str, phishing_da_linha: bool | None = None) -> dict[str, float]:
        """Colunas para um host. phishing_da_linha só é passado para linhas de treino."""
        if not host:
            return {"naturalidade": 0.0, "tld_risco": round(self.risco_padrao, 3)}
        treino = phishing_da_linha is not None
        return {
            "naturalidade": round(self.naturalidade(nome_registrado(host), deixar_de_fora=treino), 3),
            "tld_risco": round(self.risco(host, phishing_da_linha), 3),
        }
