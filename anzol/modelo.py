"""Treino, avaliação, persistência e aplicação do modelo.

Precisa de scikit-learn, pandas e joblib.
"""

from __future__ import annotations

import csv
import warnings
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from .features import DESCRICOES, FEATURES, extrair, so_host


@dataclass
class Anzol:
    """Modelo treinado e o contexto necessário para aplicá-lo do mesmo jeito."""

    arvore: object
    modo_host: bool
    metricas: dict = field(default_factory=dict)
    treinado_em: str = ""
    versao: str = __version__
    sklearn_versao: str = ""

    # ---------- aplicação
    def _preparar(self, url: str) -> str:
        return so_host(url) if self.modo_host else url.strip()

    def _matriz(self, urls):
        import pandas as pd

        return pd.DataFrame([extrair(self._preparar(u)) for u in urls], columns=FEATURES)

    def classificar(self, urls: list[str]) -> list[dict]:
        """Devolve, para cada URL, a classe prevista e a confiança."""
        if not urls:
            return []
        probs = self.arvore.predict_proba(self._matriz(urls))
        classes = [str(c) for c in self.arvore.classes_]
        saida = []
        for url, linha in zip(urls, probs, strict=True):
            i = int(linha.argmax())
            saida.append({"url": url, "classe": classes[i], "confianca": round(float(linha[i]), 4)})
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
        resultado = self.classificar([url])[0]
        passos.append(f"=> {resultado['classe']} ({resultado['confianca']:.0%})")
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


def treinar(
    urls: list[str], rotulos: list[str], *, profundidade: int = 6, modo_host: bool = False, teste: float = 0.25, semente: int = 42
) -> tuple[Anzol, str]:
    """Separa treino e teste, treina a árvore e devolve (modelo, relatório)."""
    import pandas as pd
    from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
    from sklearn.model_selection import train_test_split
    from sklearn.tree import DecisionTreeClassifier

    preparadas = [so_host(u) if modo_host else u.strip() for u in urls]
    X = pd.DataFrame([extrair(u) for u in preparadas], columns=FEATURES)
    y = pd.Series(rotulos)
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=teste, random_state=semente, stratify=y)

    arvore = DecisionTreeClassifier(max_depth=profundidade, random_state=semente, class_weight="balanced")
    arvore.fit(X_tr, y_tr)
    pred = arvore.predict(X_te)

    classes = [str(c) for c in arvore.classes_]
    relatorio_dict = classification_report(y_te, pred, output_dict=True, zero_division=0)
    metricas = {
        "amostras": len(X),
        "treino": len(X_tr),
        "teste": len(X_te),
        "acuracia": round(float(accuracy_score(y_te, pred)), 4),
        "por_classe": {c: {k: round(float(v), 4) for k, v in relatorio_dict[c].items()} for c in classes},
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

    matriz = confusion_matrix(y_te, pred, labels=classes)
    largura = max(len(c) for c in classes) + 2
    linhas = ["real \\ previsto".ljust(largura + 6) + "".join(c.rjust(largura) for c in classes)]
    linhas += [c.ljust(largura + 6) + "".join(str(v).rjust(largura) for v in linha) for c, linha in zip(classes, matriz, strict=True)]
    pesos = sorted(zip(FEATURES, arvore.feature_importances_, strict=True), key=lambda t: -t[1])

    relatorio = "\n".join(
        [
            f"Modo: {'só domínio (--so-host)' if modo_host else 'URL completa'} | profundidade {profundidade}",
            f"Amostras: {len(X)} (treino {len(X_tr)}, teste {len(X_te)})",
            f"Acurácia no teste: {metricas['acuracia']:.1%}",
            "",
            classification_report(y_te, pred, zero_division=0),
            "Matriz de confusão:",
            *linhas,
            "",
            "Características que mais pesaram:",
            *[f"  {nome:<22} {peso:.2f}  {DESCRICOES[nome]}" for nome, peso in pesos if peso > 0],
            "",
            "=== Regras aprendidas (leia de cima para baixo) ===",
            modelo.regras(),
        ]
    )
    return modelo, relatorio
