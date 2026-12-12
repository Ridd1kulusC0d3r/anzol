"""Treino, avaliação, persistência e aplicação do modelo.

Precisa de scikit-learn, pandas, joblib e tldextract.
"""

from __future__ import annotations

import csv
import warnings
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from .features import DESCRICOES, FEATURES, extrair, so_host
from .lista import ListaConfiavel

CLASSE_LEGITIMA = "legitima"
CLASSE_PHISHING = "phishing"


@dataclass
class Anzol:
    """Modelo treinado e o contexto necessário para aplicá-lo do mesmo jeito."""

    arvore: object
    modo_host: bool
    metricas: dict = field(default_factory=dict)
    treinado_em: str = ""
    versao: str = __version__
    sklearn_versao: str = ""
    lista: ListaConfiavel | None = None

    # ---------- aplicação
    def _preparar(self, url: str) -> str:
        return so_host(url) if self.modo_host else url.strip()

    def _matriz(self, urls):
        import pandas as pd

        return pd.DataFrame([extrair(self._preparar(u)) for u in urls], columns=FEATURES)

    def _liberada(self, url: str) -> bool:
        lista = getattr(self, "lista", None)  # modelos da 0.1 não têm lista
        classes = {str(c) for c in self.arvore.classes_}
        return bool(lista) and CLASSE_LEGITIMA in classes and lista.libera(so_host(url))

    def classificar(self, urls: list[str], *, so_arvore: bool = False) -> list[dict]:
        """Devolve, para cada URL, a classe prevista, a confiança e o motivo.

        motivo = "arvore" (regras aprendidas) ou "lista" (domínio popular da
        Tranco, sem sinal de abuso). so_arvore=True ignora a lista.
        """
        if not urls:
            return []
        probs = self.arvore.predict_proba(self._matriz(urls))
        classes = [str(c) for c in self.arvore.classes_]
        saida = []
        for url, linha in zip(urls, probs, strict=True):
            if not so_arvore and self._liberada(url):
                saida.append({"url": url, "classe": CLASSE_LEGITIMA, "confianca": 1.0, "motivo": "lista"})
                continue
            i = int(linha.argmax())
            saida.append({"url": url, "classe": classes[i], "confianca": round(float(linha[i]), 4), "motivo": "arvore"})
        return saida

    def explicar(self, url: str) -> list[str]:
        """Lista as comparações que a árvore fez para decidir esta URL."""
        X = self._matriz([url])
        arvore = self.arvore.tree_
        valores = X.iloc[0]
        passos = []
        for no in self.arvore.decision_path(X).indices:
            if arvore.children_left[no] == arvore.children_right[no]:  # folha
                continue
            nome = FEATURES[arvore.feature[no]]
            limite = arvore.threshold[no]
            valor = valores[nome]
            sinal = "<=" if valor <= limite else ">"
            passos.append(f"{nome} = {valor:g} {sinal} {limite:.2f}  ({DESCRICOES[nome]})")
        arvore_diz = self.classificar([url], so_arvore=True)[0]
        passos.append(f"=> árvore: {arvore_diz['classe']} ({arvore_diz['confianca']:.0%})")
        if self._liberada(url):
            lista = self.lista
            passos.append(
                f"=> lista: {so_host(url)} pertence a um domínio do top {lista.top:,} da Tranco, "
                f"fora de plataformas abertas e sem host abusado no treino -> {CLASSE_LEGITIMA}"
            )
        return passos

    def regras(self) -> str:
        from sklearn.tree import export_text

        return export_text(self.arvore, feature_names=list(FEATURES))

    # ---------- persistência
    def salvar(self, caminho: Path) -> Path:
        import joblib

        caminho = Path(caminho)
        caminho.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self, caminho)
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
        treinado_com = getattr(modelo, "sklearn_versao", "")
        atual = _versao_sklearn()
        if treinado_com and treinado_com != atual:
            warnings.warn(
                f"Modelo treinado com scikit-learn {treinado_com}, mas este ambiente tem {atual}. "
                "Se os resultados parecerem estranhos, retreine aqui com 'anzol treinar'.",
                stacklevel=2,
            )
        return modelo


def _versao_sklearn() -> str:
    import sklearn

    return sklearn.__version__


def carregar_csv(caminho: Path) -> tuple[list[str], list[str]]:
    """Lê um CSV com as colunas url,rotulo."""
    urls, rotulos = [], []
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
    if len(set(rotulos)) < 2:
        raise ValueError("O CSV precisa de pelo menos dois rótulos diferentes (ex.: phishing e legitima).")
    return urls, rotulos


def _metricas_teste(y_te, pred, classes) -> dict:
    from sklearn.metrics import accuracy_score, classification_report

    relatorio = classification_report(y_te, pred, output_dict=True, zero_division=0, labels=classes)
    return {
        "acuracia": round(float(accuracy_score(y_te, pred)), 4),
        "por_classe": {c: {k: round(float(v), 4) for k, v in relatorio[c].items()} for c in classes},
    }


def treinar(
    urls: list[str],
    rotulos: list[str],
    *,
    profundidade: int = 6,
    modo_host: bool = False,
    teste: float = 0.25,
    semente: int = 42,
    tranco: Path | None = None,
    top: int = 50000,
    minimo_abusos: int = 10,
) -> tuple[Anzol, str]:
    """Separa treino e teste, treina a árvore e devolve (modelo, relatório).

    Com `tranco`, monta também a lista de domínios populares usando só o
    conjunto de treino e mede no teste a árvore sozinha e árvore + lista.
    """
    import pandas as pd
    from sklearn.metrics import classification_report, confusion_matrix
    from sklearn.model_selection import train_test_split
    from sklearn.tree import DecisionTreeClassifier

    preparadas = [so_host(u) if modo_host else u.strip() for u in urls]
    X = pd.DataFrame([extrair(u) for u in preparadas], columns=FEATURES)
    y = pd.Series(rotulos)
    indices = list(range(len(urls)))
    X_tr, X_te, y_tr, y_te, i_tr, i_te = train_test_split(X, y, indices, test_size=teste, random_state=semente, stratify=y)

    arvore = DecisionTreeClassifier(max_depth=profundidade, random_state=semente, class_weight="balanced")
    arvore.fit(X_tr, y_tr)
    pred = arvore.predict(X_te)

    classes = [str(c) for c in arvore.classes_]
    metricas = {
        "amostras": len(X),
        "treino": len(X_tr),
        "teste": len(X_te),
        **_metricas_teste(y_te, pred, classes),
        "profundidade": profundidade,
        "modo_host": modo_host,
    }
    modelo = Anzol(
        arvore=arvore,
        modo_host=modo_host,
        metricas=metricas,
        treinado_em=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        sklearn_versao=_versao_sklearn(),
    )

    linhas_lista = []
    if tranco is not None:
        from .lista import construir_lista

        if CLASSE_LEGITIMA not in classes:
            raise ValueError(f"A lista Tranco precisa dos rótulos {CLASSE_LEGITIMA!r} e {CLASSE_PHISHING!r}.")
        hosts_tr = [so_host(urls[i]) for i in i_tr]
        modelo.lista = construir_lista(tranco, hosts_tr, [rotulos[i] == CLASSE_PHISHING for i in i_tr], top=top, minimo_abusos=minimo_abusos)
        urls_te = [urls[i] for i in i_te]
        combinado = [r["classe"] for r in modelo.classificar(urls_te)]
        liberadas = [modelo._liberada(u) for u in urls_te]
        reais = list(y_te)
        phishing_liberado = sum(lib and real == CLASSE_PHISHING for lib, real in zip(liberadas, reais, strict=True))
        total_phishing = max(reais.count(CLASSE_PHISHING), 1)
        metricas["so_arvore"] = {k: metricas[k] for k in ("acuracia", "por_classe")}
        metricas.update(_metricas_teste(y_te, combinado, classes))
        metricas["lista"] = {
            "top": top,
            "minimo_abusos": minimo_abusos,
            "dominios_liberados": len(modelo.lista),
            "plataformas_aprendidas": len(modelo.lista.plataformas_aprendidas),
            "hosts_abusados": len(modelo.lista.hosts_abusados),
            "teste_liberadas": sum(liberadas),
            "teste_phishing_liberado": phishing_liberado,
            "teste_phishing_liberado_pct": round(phishing_liberado / total_phishing, 4),
        }
        info = metricas["lista"]
        aviso = (
            [
                f"Aviso: só {len(i_tr):,} URLs de treino. Com poucas URLs o Anzol aprende poucas plataformas abusadas "
                "e a lista libera mais phishing; use o dataset completo (anzol dados phiusiil --amostra 0)."
            ]
            if len(i_tr) < 100000
            else []
        )
        linhas_lista = [
            "",
            *aviso,
            f"=== Lista Tranco (top {top:,}, plataforma aprendida com >= {minimo_abusos} subdomínios de phishing) ===",
            f"Domínios liberados: {info['dominios_liberados']:,} | plataformas aprendidas: {info['plataformas_aprendidas']}"
            f" | hosts abusados guardados: {info['hosts_abusados']}",
            f"No teste: {info['teste_liberadas']} URLs liberadas pela lista; phishing liberado por engano: "
            f"{phishing_liberado} ({info['teste_phishing_liberado_pct']:.2%} do phishing)",
            f"Acurácia só árvore: {metricas['so_arvore']['acuracia']:.1%} | árvore + lista: {metricas['acuracia']:.1%}",
            "",
            "Relatório árvore + lista:",
            classification_report(y_te, combinado, zero_division=0),
        ]

    matriz = confusion_matrix(y_te, pred, labels=classes)
    largura = max(len(c) for c in classes) + 2
    linhas = ["real \\ previsto".ljust(largura + 6) + "".join(c.rjust(largura) for c in classes)]
    linhas += [c.ljust(largura + 6) + "".join(str(v).rjust(largura) for v in linha) for c, linha in zip(classes, matriz, strict=True)]
    pesos = sorted(zip(FEATURES, arvore.feature_importances_, strict=True), key=lambda t: -t[1])

    relatorio = "\n".join(
        [
            f"Modo: {'só domínio (--so-host)' if modo_host else 'URL completa'} | profundidade {profundidade}",
            f"Amostras: {len(X)} (treino {len(X_tr)}, teste {len(X_te)})",
            f"Acurácia no teste (só árvore): {metricas.get('so_arvore', metricas)['acuracia']:.1%}",
            "",
            classification_report(y_te, pred, zero_division=0),
            "Matriz de confusão:",
            *linhas,
            "",
            "Características que mais pesaram:",
            *[f"  {nome:<22} {peso:.2f}  {DESCRICOES[nome]}" for nome, peso in pesos if peso > 0],
            "",
            *linhas_lista,
            "=== Regras aprendidas (leia de cima para baixo) ===",
            modelo.regras(),
        ]
    )
    return modelo, relatorio
