"""Treino, avaliação, persistência e aplicação do modelo.

Dois motores:

- "arvore": uma árvore de decisão. Regras legíveis, aceita quaisquer rótulos.
- "boosting": gradient boosting sobre as mesmas características e sobre uma
  pontuação de n-gramas de caracteres. Acerta mais; a explicação mostra os
  trechos do endereço que pesaram, os sinais encontrados e uma árvore de apoio.

Precisa de scikit-learn, pandas, joblib e tldextract.
"""

from __future__ import annotations

import csv
import hashlib
import random
import warnings
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from .contexto import COLUNAS_CONTEXTO, DESCRICOES_CONTEXTO, Contexto, tld
from .features import DESCRICOES, FEATURES, dividir_host, extrair, marca_parecida, marcas_imitadas, nome_registrado, so_host
from .lista import ListaConfiavel

CLASSE_LEGITIMA = "legitima"
CLASSE_PHISHING = "phishing"
MOTORES = ("auto", "boosting", "arvore")
MINIMO_BOOSTING = 1000  # abaixo disso, "auto" usa a árvore: boosting com poucas linhas decora
COLUNAS = FEATURES + COLUNAS_CONTEXTO
DESCRICOES_TODAS = {**DESCRICOES, **DESCRICOES_CONTEXTO, "ngramas": "pontuação dos trechos de texto (n-gramas)"}

# Subdomínios comuns em sites legítimos. O treino ganha cópias de domínios
# legítimos com esses prefixos para o modelo não aprender "subdomínio = golpe".
PREFIXOS_AUMENTO = tuple(
    "www2 login accounts account portal app mail m cliente conta secure auth my minhaconta ead sistemas webmail shop loja blog api support help admin".split()
)


@dataclass
class Anzol:
    """Modelo treinado e tudo o que é preciso para aplicá-lo do mesmo jeito."""

    arvore: object
    modo_host: bool
    contexto: Contexto
    motor: str = "arvore"
    boosting: object = None
    ngramas: dict | None = None  # {"vetorizador": TfidfVectorizer, "regressao": LogisticRegression}
    limiar: float = 0.5
    metricas: dict = field(default_factory=dict)
    treinado_em: str = ""
    versao: str = __version__
    sklearn_versao: str = ""
    lista: ListaConfiavel | None = None

    # ---------- características
    def _preparar(self, url: str) -> str:
        return so_host(url) if self.modo_host else url.strip()

    def _tabela(self, textos: list[str]):
        return _tabela(textos, self.contexto)

    def _pontuacao_ngramas(self, textos: list[str]):
        return self.ngramas["regressao"].predict_proba(self.ngramas["vetorizador"].transform(textos))[:, 1]

    def _com_ngramas(self, X, textos):
        return X.assign(ngramas=self._pontuacao_ngramas(textos))

    # ---------- decisão
    def _decidir(self, X, textos: list[str]) -> list[tuple[str, float, str]]:
        """(classe, confiança, motivo) só do modelo, sem a lista."""
        if self.motor == "boosting":
            p = self.boosting.predict_proba(self._com_ngramas(X, textos))[:, 1]
            return [(CLASSE_PHISHING, round(float(v), 4), "boosting") if v >= self.limiar else (CLASSE_LEGITIMA, round(float(1 - v), 4), "boosting") for v in p]
        classes = [str(c) for c in self.arvore.classes_]
        return [(classes[int(linha.argmax())], round(float(linha.max()), 4), "arvore") for linha in self.arvore.predict_proba(X)]

    def _binario(self) -> bool:
        return {str(c) for c in self.arvore.classes_} == {CLASSE_LEGITIMA, CLASSE_PHISHING}

    def _liberada(self, url: str) -> bool:
        return bool(self.lista) and self._binario() and self.lista.libera(so_host(url))

    def classificar(self, urls: list[str], *, sem_lista: bool = False) -> list[dict]:
        """Devolve, para cada URL, a classe, a confiança e o motivo.

        motivo = "boosting" ou "arvore" (o motor do modelo) ou "lista" (domínio
        popular da Tranco, sem sinal de abuso). sem_lista=True ignora a lista.
        """
        if not urls:
            return []
        textos = [self._preparar(u) for u in urls]
        decisoes = self._decidir(self._tabela(textos), textos)
        saida = []
        for url, (classe, confianca, motivo) in zip(urls, decisoes, strict=True):
            if not sem_lista and self._liberada(url):
                classe, confianca, motivo = CLASSE_LEGITIMA, 1.0, "lista"
            saida.append({"url": url, "classe": classe, "confianca": confianca, "motivo": motivo})
        return saida

    # ---------- explicação
    def sinais(self, url: str) -> list[str]:
        """Sinais de isca legíveis por gente, independentes do motor."""
        host = so_host(url)
        linha = {**extrair(self._preparar(url)), **self.contexto.colunas(host)}
        achados = []
        if marcas := marcas_imitadas(host):
            achados.append(f"usa a marca {', '.join(marcas)} fora do domínio oficial (autoridade emprestada)")
        if parecida := marca_parecida(host):
            achados.append(f"'{nome_registrado(host)}' está a poucas letras de '{parecida}' (typosquatting)")
        if host and linha["tld_risco"] >= 0.6:
            achados.append(f"TLD .{tld(host)}: {linha['tld_risco']:.0%} de phishing no treino")
        if host and linha["naturalidade"] < self.contexto.naturalidade_p5:
            achados.append(f"nome '{nome_registrado(host)}' pouco natural, parece gerado (naturalidade {linha['naturalidade']:.2f})")
        if linha["plataforma"]:
            achados.append("hospedado em plataforma aberta: qualquer pessoa publica ali")
        if linha["num_subdominios"] >= 3:
            achados.append(f"{linha['num_subdominios']} níveis de subdomínio: o domínio real fica escondido à direita")
        if linha["palavras_isca"]:
            achados.append("palavras-isca no endereço (login, conta, verify...)")
        for nome, texto in (
            ("tem_ip", "IP no lugar do domínio"),
            ("tem_arroba", "@ esconde o destino real"),
            ("encurtador", "encurtador esconde o destino"),
            ("punycode", "punycode: possível homógrafo"),
        ):
            if linha[nome]:
                achados.append(texto)
        return achados

    def trechos(self, url: str, quantos: int = 5) -> list[tuple[str, float]]:
        """N-gramas (3+ letras) que mais empurraram para phishing (+) ou legítima (-). ^ e $ marcam começo e fim."""
        if not self.ngramas:
            return []
        vetor = self.ngramas["vetorizador"].transform([self._preparar(url)])
        coeficientes = self.ngramas["regressao"].coef_[0]
        nomes = self.ngramas["vetorizador"].get_feature_names_out()
        pesos = [(_trecho(nomes[i]), float(v * coeficientes[i])) for i, v in zip(vetor.indices, vetor.data, strict=True) if len(nomes[i].strip()) >= 3]
        return sorted(pesos, key=lambda t: -abs(t[1]))[:quantos]

    def _caminho_arvore(self, X) -> list[str]:
        arvore = self.arvore.tree_
        valores = X.iloc[0]
        passos = []
        for no in self.arvore.decision_path(X).indices:
            if arvore.children_left[no] == arvore.children_right[no]:
                continue
            nome = COLUNAS[arvore.feature[no]]
            valor, limite = valores[nome], arvore.threshold[no]
            passos.append(f"{nome} = {valor:g} {'<=' if valor <= limite else '>'} {limite:.2f}  ({DESCRICOES_TODAS[nome]})")
        return passos

    def explicar(self, url: str) -> list[str]:
        """Explica a decisão: pontuação, trechos, sinais, caminho da árvore e decisão final."""
        texto = self._preparar(url)
        X = self._tabela([texto])
        passos = []
        if self.motor == "boosting":
            classe, conf, _ = self._decidir(X, [texto])[0]
            p = conf if classe == CLASSE_PHISHING else 1 - conf
            passos.append(f"pontuação de phishing (boosting): {p:.0%}  [limiar {self.limiar:.0%}]")
            if trechos := self.trechos(url):
                passos.append("trechos que mais pesaram: " + "  ".join(f'"{t}" {v:+.2f}' for t, v in trechos))
        if achados := self.sinais(url):
            passos.append("sinais: " + "; ".join(achados))
        rotulo_arvore = "árvore" if self.motor == "arvore" else "árvore de apoio"
        passos += [f"{rotulo_arvore}: {p}" for p in self._caminho_arvore(X)]
        if self.motor == "boosting":
            probs = self.arvore.predict_proba(X)[0]
            veredito = str(self.arvore.classes_[int(probs.argmax())])
            concordam = "concorda com" if veredito == classe else "discorda do"
            passos.append(f"{rotulo_arvore}: {veredito} ({probs.max():.0%}), {concordam} boosting")
        if self._liberada(url):
            passos.append(
                f"lista: {so_host(url)} pertence a um domínio do top {self.lista.top:,} da Tranco, fora de plataformas abertas e sem host abusado no treino"
            )
        final = self.classificar([url])[0]
        passos.append(f"=> {final['classe']} ({final['confianca']:.0%}, motivo: {final['motivo']})")
        return passos

    def regras(self) -> str:
        from sklearn.tree import export_text

        return export_text(self.arvore, feature_names=list(COLUNAS))

    # ---------- persistência
    def salvar(self, caminho: Path) -> Path:
        import joblib

        caminho = Path(caminho)
        caminho.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self, caminho, compress=3)
        return caminho

    @staticmethod
    def carregar(caminho: Path) -> Anzol:
        """Carrega um modelo salvo.

        Atenção: joblib usa pickle, que executa código ao carregar. Só abra
        modelos que você mesmo treinou ou de origem confiável.
        """
        import joblib

        modelo = joblib.load(Path(caminho))
        if not isinstance(modelo, Anzol):
            raise TypeError(f"{caminho} não é um modelo do Anzol")
        if not hasattr(modelo, "contexto"):
            raise TypeError(f"{caminho} foi treinado com o anzol {modelo.versao}. Retreine com 'anzol treinar' (0.3 ou mais nova).")
        treinado_com = getattr(modelo, "sklearn_versao", "")
        atual = _versao_sklearn()
        if treinado_com and treinado_com != atual:
            warnings.warn(
                f"Modelo treinado com scikit-learn {treinado_com}, mas este ambiente tem {atual}. "
                "Se os resultados parecerem estranhos, retreine aqui com 'anzol treinar'.",
                stacklevel=2,
            )
        return modelo


def _trecho(ngrama: str) -> str:
    """Mostra as bordas do nome: ^ no começo e $ no fim (o vetorizador usa espaço)."""
    return ("^" if ngrama.startswith(" ") else "") + ngrama.strip() + ("$" if ngrama.endswith(" ") else "")


def _versao_sklearn() -> str:
    import sklearn

    return sklearn.__version__


def _regressao_logistica():
    """C=4 em todas as versões: o scikit-learn 1.10 trocou C por alpha = 1/C."""
    from sklearn.linear_model import LogisticRegression

    if "alpha" in LogisticRegression().get_params():
        return LogisticRegression(alpha=0.25, max_iter=3000)
    return LogisticRegression(C=4, max_iter=3000)


def _tabela(textos: list[str], contexto: Contexto, phishing_treino: list[bool] | None = None):
    """Tabela de características. phishing_treino: só para as linhas de treino (leave-one-out)."""
    import pandas as pd

    rotulos = phishing_treino if phishing_treino is not None else [None] * len(textos)
    linhas = [{**extrair(t), **contexto.colunas(so_host(t), r)} for t, r in zip(textos, rotulos, strict=True)]
    return pd.DataFrame(linhas, columns=list(COLUNAS))


def carregar_csv(caminho: Path, *, com_fonte: bool = False):
    """Lê um CSV com as colunas url,rotulo (e, opcionalmente, fonte)."""
    urls, rotulos, fontes = [], [], []
    with Path(caminho).open(newline="", encoding="utf-8") as arquivo:
        leitor = csv.DictReader(arquivo)
        faltando = {"url", "rotulo"} - set(leitor.fieldnames or [])
        if faltando:
            raise ValueError(f"CSV precisa das colunas url,rotulo (faltando: {', '.join(sorted(faltando))})")
        for linha in leitor:
            url, rotulo = (linha["url"] or "").strip(), (linha["rotulo"] or "").strip()
            if url and rotulo:
                urls.append(url)
                rotulos.append(rotulo)
                fontes.append((linha.get("fonte") or "").strip())
    if len(set(rotulos)) < 2:
        raise ValueError("O CSV precisa de pelo menos dois rótulos diferentes (ex.: phishing e legitima).")
    return (urls, rotulos, fontes) if com_fonte else (urls, rotulos)


def dividir_por_dominio(urls: list[str], rotulos: list[str], teste: float, semente: int) -> tuple[list[int], list[int]]:
    """Separa treino e teste por domínio registrável: um domínio nunca fica dos dois lados.

    Assim o teste mede o que acontece com domínios novos, e não com outro
    subdomínio de um golpe que o modelo já viu. Abaixo de 1.000 URLs, usa a
    divisão estratificada comum.
    """
    from sklearn.model_selection import train_test_split

    if len(urls) >= 1000:
        i_tr, i_te = [], []
        for i, url in enumerate(urls):
            host = so_host(url)
            chave = f"{semente}:{dividir_host(host)[1] or host}".encode()
            (i_te if int(hashlib.md5(chave).hexdigest()[:8], 16) / 0xFFFFFFFF < teste else i_tr).append(i)
        classes = set(rotulos)
        if {rotulos[i] for i in i_te} == classes and {rotulos[i] for i in i_tr} == classes:
            return i_tr, i_te
    i_tr, i_te = train_test_split(list(range(len(urls))), test_size=teste, random_state=semente, stratify=rotulos)
    return list(i_tr), list(i_te)


def aumentar(hosts_legitimos: list[str], fracao: float, semente: int) -> list[str]:
    """Cópias de domínios legítimos com subdomínios comuns (login., portal., ...)."""
    sorteio = random.Random(semente)
    sem_subdominio = sorted({h for h in hosts_legitimos if h and dividir_host(h)[1] and not dividir_host(h)[0]})
    escolhidos = sorteio.sample(sem_subdominio, int(len(sem_subdominio) * fracao))
    return [f"{sorteio.choice(PREFIXOS_AUMENTO)}.{h}" for h in escolhidos]


def _metricas(y_real, y_prev, classes, prob_phishing=None) -> dict:
    from sklearn.metrics import accuracy_score, average_precision_score, classification_report

    relatorio = classification_report(y_real, y_prev, output_dict=True, zero_division=0, labels=classes)
    saida = {
        "acuracia": round(float(accuracy_score(y_real, y_prev)), 4),
        "por_classe": {c: {k: round(float(v), 4) for k, v in relatorio[c].items()} for c in classes},
    }
    if prob_phishing is not None and len(set(y_real)) == 2:
        saida["pr_auc"] = round(float(average_precision_score([r == CLASSE_PHISHING for r in y_real], prob_phishing)), 4)
    return saida


def _linha(nome: str, m: dict) -> str:
    ph = m["por_classe"].get(CLASSE_PHISHING)
    extra = f" | precisão {ph['precision']:.1%} | recall {ph['recall']:.1%}" if ph else ""
    auc = f" | PR-AUC {m['pr_auc']:.3f}" if "pr_auc" in m else ""
    return f"{nome:<24} acurácia {m['acuracia']:.1%}{extra}{auc}"


def treinar(
    urls: list[str],
    rotulos: list[str],
    *,
    motor: str = "auto",
    profundidade: int = 6,
    modo_host: bool = False,
    teste: float = 0.25,
    semente: int = 42,
    tranco: Path | None = None,
    top: int = 50000,
    minimo_abusos: int = 10,
    aumento: float | None = None,
    fontes: list[str] | None = None,
) -> tuple[Anzol, str]:
    """Separa treino e teste por domínio, treina e devolve (modelo, relatório).

    motor: "auto" usa boosting com rótulos phishing/legitima e 1.000 URLs ou
    mais; senão, a árvore.

    aumento: fração dos domínios legítimos do treino copiados com subdomínios
    comuns. Padrão: 0,3 com --so-host e rótulos phishing/legitima; 0 nos outros casos.
    """
    import numpy as np
    from sklearn.metrics import confusion_matrix
    from sklearn.tree import DecisionTreeClassifier

    if motor not in MOTORES:
        raise ValueError(f"motor deve ser um de: {', '.join(MOTORES)}")
    binario = set(rotulos) == {CLASSE_LEGITIMA, CLASSE_PHISHING}
    if motor == "auto":
        motor = "boosting" if binario and len(urls) >= MINIMO_BOOSTING else "arvore"
    if motor == "boosting" and not binario:
        raise ValueError(f"O motor boosting precisa dos rótulos {CLASSE_PHISHING!r} e {CLASSE_LEGITIMA!r}. Use --motor arvore.")
    if tranco is not None and not binario:
        raise ValueError(f"A lista Tranco precisa dos rótulos {CLASSE_PHISHING!r} e {CLASSE_LEGITIMA!r}.")
    if aumento is None:
        aumento = 0.3 if modo_host and binario else 0.0

    textos = [so_host(u) if modo_host else u.strip() for u in urls]
    hosts = [so_host(u) for u in urls]
    i_tr, i_te = dividir_por_dominio(urls, rotulos, teste, semente)

    extra = aumentar([hosts[i] for i in i_tr if rotulos[i] == CLASSE_LEGITIMA], aumento, semente) if aumento and modo_host else []
    textos_tr = [textos[i] for i in i_tr] + extra
    hosts_tr = [hosts[i] for i in i_tr] + extra
    y_tr = [rotulos[i] for i in i_tr] + [CLASSE_LEGITIMA] * len(extra)

    if tranco is not None:
        from .lista import ler_tranco

        nomes = [nome_registrado(d) for d in ler_tranco(tranco, top)]
        fonte_nomes = f"Tranco top {top:,}"
    else:
        nomes = [nome_registrado(h) for h, r in zip(hosts_tr, y_tr, strict=True) if r != CLASSE_PHISHING]
        fonte_nomes = "legítimas do treino"
    contexto = Contexto.ajustar(hosts_tr, [r == CLASSE_PHISHING for r in y_tr], nomes, fonte_nomes)

    X_tr = _tabela(textos_tr, contexto, [r == CLASSE_PHISHING for r in y_tr])
    textos_te = [textos[i] for i in i_te]
    X_te = _tabela(textos_te, contexto)
    y_te = [rotulos[i] for i in i_te]

    arvore = DecisionTreeClassifier(max_depth=profundidade, random_state=semente, class_weight="balanced")
    arvore.fit(X_tr, y_tr)
    modelo = Anzol(
        arvore=arvore,
        modo_host=modo_host,
        contexto=contexto,
        motor=motor,
        treinado_em=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        sklearn_versao=_versao_sklearn(),
    )

    if motor == "boosting":
        from sklearn.ensemble import HistGradientBoostingClassifier
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.model_selection import cross_val_predict

        alvo = np.array([r == CLASSE_PHISHING for r in y_tr], dtype=int)
        vetorizador = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=3, sublinear_tf=True, max_features=200000)
        T = vetorizador.fit_transform(textos_tr)
        regressao = _regressao_logistica()
        # Pontuação fora da dobra: o boosting nunca vê n-gramas que já conheciam a própria linha.
        fora_da_dobra = cross_val_predict(regressao, T, alvo, cv=5, method="predict_proba", n_jobs=-1)[:, 1]
        regressao.fit(T, alvo)
        modelo.ngramas = {"vetorizador": vetorizador, "regressao": regressao}
        modelo.boosting = HistGradientBoostingClassifier(max_iter=300, random_state=semente).fit(X_tr.assign(ngramas=fora_da_dobra), alvo)

    classes = [str(c) for c in arvore.classes_]
    decisao = modelo._decidir(X_te, textos_te)
    pred = [d[0] for d in decisao]
    prob = [d[1] if d[0] == CLASSE_PHISHING else 1 - d[1] for d in decisao] if binario else None
    metricas = {
        "motor": motor,
        "amostras": len(urls),
        "treino": len(i_tr),
        "aumento": len(extra),
        "teste": len(i_te),
        "divisao": "por domínio registrável" if len(urls) >= 1000 else "estratificada",
        "profundidade": profundidade,
        "modo_host": modo_host,
        "naturalidade_de": fonte_nomes,
        **_metricas(y_te, pred, classes, prob),
    }
    resumo = [_linha(f"{motor} (sem lista)", metricas)]
    if motor == "boosting":
        metricas["arvore_apoio"] = _metricas(y_te, [str(c) for c in arvore.predict(X_te)], classes)
        resumo.append(_linha("árvore de apoio", metricas["arvore_apoio"]))

    linhas_lista = []
    if tranco is not None:
        from .lista import construir_lista

        modelo.lista = construir_lista(tranco, [hosts[i] for i in i_tr], [rotulos[i] == CLASSE_PHISHING for i in i_tr], top=top, minimo_abusos=minimo_abusos)
        liberadas = [modelo.lista.libera(hosts[i]) for i in i_te]
        pred = [CLASSE_LEGITIMA if lib else p for lib, p in zip(liberadas, pred, strict=True)]
        prob = [0.0 if lib else p for lib, p in zip(liberadas, prob, strict=True)]
        phishing_liberado = sum(lib and r == CLASSE_PHISHING for lib, r in zip(liberadas, y_te, strict=True))
        metricas["sem_lista"] = {k: metricas[k] for k in ("acuracia", "por_classe", "pr_auc") if k in metricas}
        metricas.update(_metricas(y_te, pred, classes, prob))
        metricas["lista"] = {
            "top": top,
            "minimo_abusos": minimo_abusos,
            "dominios_liberados": len(modelo.lista),
            "plataformas_aprendidas": len(modelo.lista.plataformas_aprendidas),
            "hosts_abusados": len(modelo.lista.hosts_abusados),
            "teste_liberadas": sum(liberadas),
            "teste_phishing_liberado": phishing_liberado,
            "teste_phishing_liberado_pct": round(phishing_liberado / max(y_te.count(CLASSE_PHISHING), 1), 4),
        }
        info = metricas["lista"]
        resumo.append(_linha(f"{motor} + lista", metricas))
        if len(i_tr) < 100000:
            linhas_lista.append(
                f"Aviso: só {len(i_tr):,} URLs de treino. Com poucas URLs o Anzol aprende poucas plataformas abusadas "
                "e a lista libera mais phishing; use mais dados (anzol dados mistura)."
            )
        linhas_lista += [
            f"Lista Tranco (top {top:,}): {info['dominios_liberados']:,} domínios liberados, "
            f"{info['plataformas_aprendidas']} plataformas aprendidas, {info['hosts_abusados']} hosts abusados guardados",
            f"No teste: {info['teste_liberadas']} URLs liberadas pela lista; phishing liberado por engano: "
            f"{phishing_liberado} ({info['teste_phishing_liberado_pct']:.2%} do phishing)",
        ]

    linhas_fontes = []
    if fontes and any(fontes):
        metricas["por_fonte"] = {}
        for fonte in sorted({fontes[i] for i in i_te}):
            sel = [k for k, i in enumerate(i_te) if fontes[i] == fonte]
            m = _metricas([y_te[k] for k in sel], [pred[k] for k in sel], classes)
            metricas["por_fonte"][fonte or "(sem fonte)"] = {**m, "teste": len(sel)}
            linhas_fontes.append(_linha(f"  {fonte or '(sem fonte)'} ({len(sel):,})", m))
        linhas_fontes = ["", "Por fonte (decisão final):", *linhas_fontes]
    modelo.metricas = metricas

    matriz = confusion_matrix(y_te, pred, labels=classes)
    largura = max(len(c) for c in classes) + 2
    tabela = ["real \\ previsto".ljust(largura + 6) + "".join(c.rjust(largura) for c in classes)]
    tabela += [c.ljust(largura + 6) + "".join(str(v).rjust(largura) for v in linha) for c, linha in zip(classes, matriz, strict=True)]
    pesos = sorted(zip(COLUNAS, arvore.feature_importances_, strict=True), key=lambda t: -t[1])

    relatorio = "\n".join(
        [
            f"Motor: {motor} | modo: {'só domínio (--so-host)' if modo_host else 'URL completa'} | árvore com profundidade {profundidade}",
            f"Amostras: {len(urls):,} (treino {len(i_tr):,} + {len(extra):,} de aumento, teste {len(i_te):,}; divisão {metricas['divisao']})",
            f"Naturalidade aprendida de: {fonte_nomes}",
            "",
            *resumo,
            *linhas_lista,
            *linhas_fontes,
            "",
            "Matriz de confusão (decisão final):",
            *tabela,
            "",
            "Características que mais pesaram na árvore" + (" de apoio:" if motor == "boosting" else ":"),
            *[f"  {nome:<22} {peso:.2f}  {DESCRICOES_TODAS[nome]}" for nome, peso in pesos if peso > 0.005],
            "",
            "=== Regras da árvore (leia de cima para baixo) ===",
            modelo.regras(),
        ]
    )
    return modelo, relatorio
