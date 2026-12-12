#!/usr/bin/env python3
"""Gera notebooks/Anzol_Colab.ipynb. Rode de novo depois de mudar o fluxo:

python scripts/gerar_notebook.py
"""

import json
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
REPO = "https://github.com/Ridd1kulusC0d3r/anzol"
celulas = []


def md(texto):
    celulas.append({"cell_type": "markdown", "metadata": {}, "source": texto.strip("\n").splitlines(keepends=True)})


def code(texto):
    celulas.append({"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [], "source": texto.strip("\n").splitlines(keepends=True)})


md(f"""
<img src="https://raw.githubusercontent.com/Ridd1kulusC0d3r/anzol/main/assets/anzol-banner.png" width="100%">

# Anzol no Colab: treinar e aplicar

Triagem de URLs de phishing com uma **árvore de decisão** que mostra as próprias regras. O Anzol lê **só o texto da URL**
e nunca acessa o site.

| Parte | O que você faz | Tempo |
|---|---|---|
| **A. Preparar** | Instalar o Anzol | ~1 min |
| **B. Primeiro treino** | Dataset de exemplo (110 URLs) e leitura das regras | segundos |
| **C. Dados reais** | PhiUSIIL (235 mil URLs) e a armadilha do atalho | ~1 min |
| **D. Modelo final** | Dataset completo + lista Tranco, salvar no Google Drive | ~2 min |
| **E. Aplicar** | Classificar uma URL, uma lista ou um arquivo e explicar cada decisão | segundos |
| **F. Seus dados** | Treinar com o seu próprio CSV | — |

Não precisa de GPU. Rode as células em ordem (**Shift+Enter**). Documentação completa: [{REPO}]({REPO})
""")

md("## A. Preparar")
code(f"""
!git clone -q --depth 1 {REPO} anzol 2>/dev/null || git -C anzol pull -q
%cd anzol
!pip -q install -e .
!anzol --version
""")

md("""
## B. Primeiro treino: dataset de exemplo
`data/exemplo.csv` tem 110 URLs: legítimas reais e phishing **sintético**, criado para estudo.
O comando treina, mostra as métricas e as regras e salva o modelo em `modelos/`.
""")
code("!anzol treinar --csv data/exemplo.csv --saida modelos/exemplo.joblib --profundidade 4")
md("""
**Como ler o resultado**
- **Acurácia**: acertos no conjunto de teste (25% das URLs, que o modelo não viu no treino).
- **Matriz de confusão**: na linha `phishing`, a coluna `legitima` conta os golpes que **passaram** (falsos negativos).
- **Regras**: cada `|---` é uma pergunta sobre uma característica. Leia de cima para baixo até chegar em `class:`.
""")
code("""
!anzol classificar --modelo modelos/exemplo.joblib \\
  "https://itau-seguranca-atualizar.top/login" \\
  "https://www.itau.com.br/" \\
  "http://203.0.113.9/nubank/verify"
""")
md("`explicar` mostra **o caminho exato** que a árvore percorreu para decidir:")
code('!anzol explicar --modelo modelos/exemplo.joblib "https://itau-seguranca-atualizar.top/login"')

md("""
## C. Dados reais e a armadilha do atalho
O [PhiUSIIL](https://archive.ics.uci.edu/dataset/967) (UCI, CC BY 4.0) tem 235.795 URLs rotuladas.
Sorteamos 30 mil para o treino ficar rápido. Use `--amostra 0` para baixar todas.
""")
code("!anzol dados phiusiil --amostra 30000 --saida data/phiusiil.csv")
code("""
!anzol treinar --csv data/phiusiil.csv --saida modelos/url_completa.joblib | head -n 3
!anzol classificar --modelo modelos/url_completa.joblib \\
  "https://golpe-itau-seguranca.xyz/" "https://www.itau.com.br/" "https://github.com/login"
""")
md("""
⚠️ **Acima de 99% de acurácia, mas o modelo errou o Itaú e o GitHub verdadeiros.** A célula abaixo mostra por quê:
""")
code("""
import pandas as pd
from urllib.parse import urlsplit
d = pd.read_csv('data/phiusiil.csv')
d['https'] = d.url.str.startswith('https')
d['sem_caminho'] = d.url.map(lambda u: urlsplit(u).path == '')
d['www'] = d.url.map(lambda u: (urlsplit(u).hostname or '').startswith('www.'))
d.groupby('rotulo')[['https', 'sem_caminho', 'www']].mean().round(3)
""")
md("""
Neste dataset, **100% das URLs legítimas são `https`, sem caminho e começam com `www.`**. Com a URL completa, a árvore
aprende esses **atalhos** (*shortcut learning*), e não o que caracteriza um golpe. Até a barra final de `itau.com.br/`
basta para ela errar, e `github.com` (sem `www.`) também cai.

**Lição:** acurácia alta não prova que o modelo serve. Leia as regras e teste casos que você conhece.
""")

md("""
## D. Modelo final: só o domínio, dataset completo e lista Tranco
`--so-host` descarta esquema, caminho, parâmetros e o `www.` inicial. A acurácia cai, mas agora é **honesta**.

Só a árvore ainda erra um tipo de site: **subdomínios de login reais** (`accounts.google.com`, `login.microsoftonline.com`,
`www2.bancobrasil.com.br`). No PhiUSIIL quase nenhuma URL legítima tem subdomínio, então a árvore desconfia deles.
Por isso o modelo final usa também a **lista Tranco** de domínios populares, com três travas:

1. plataformas abertas (`github.io`, `wixsite.com`, `sharepoint.com`...) nunca são liberadas;
2. domínios com 10 ou mais subdomínios de phishing **no treino** viram plataformas aprendidas;
3. hosts exatos vistos como phishing no treino nunca são liberados.

A lista **só libera**, nunca acusa. Para aprender bem as plataformas abusadas, este passo usa as **235 mil URLs**.
""")
code("""
!anzol dados phiusiil --amostra 0 --saida data/phiusiil_completo.csv
!anzol dados tranco --saida data/tranco.csv
""")
code("""
!anzol treinar --csv data/phiusiil_completo.csv --so-host --lista data/tranco.csv \\
  --saida modelos/anzol.joblib --metricas modelos/metricas.json | head -n 45
""")
md("""
**O que conferir no relatório:** a acurácia "só árvore", a de "árvore + lista" e, principalmente, o
**phishing liberado por engano** (perto de 0,7% do phishing do teste). Esse é o preço da lista: ela tira os falsos
alarmes dos sites de login verdadeiros, mas o custo não é zero.
""")
code("""
# Opcional: guardar o modelo no seu Google Drive para usar depois (ou no Mac)
from google.colab import drive
drive.mount('/content/drive')
!mkdir -p /content/drive/MyDrive/anzol && cp modelos/anzol.joblib modelos/metricas.json /content/drive/MyDrive/anzol/
!ls -la /content/drive/MyDrive/anzol
""")

md("""
## E. Aplicar
O modelo salvo lembra se foi treinado com `--so-host` e guarda a lista; aplica tudo sozinho.

**Colunas da saída**
- **motivo**: `arvore` (regras aprendidas) ou `lista` (domínio popular da Tranco, sem sinal de abuso).
- **confiança**: na árvore, é a proporção de exemplos de treino daquela classe na folha. Trate abaixo de 70% como
  "revisar manualmente". Quando o motivo é `lista`, a confiança é sempre 100%: não é uma probabilidade.
""")
code("""
!anzol classificar --modelo modelos/anzol.joblib \\
  "https://golpe-itau-seguranca.xyz/" "https://www.itau.com.br/" "https://github.com/login" \\
  "https://accounts.google.com/" "https://www2.bancobrasil.com.br/aapf/login.html" \\
  "https://service-mitld.firebaseapp.com/" "https://office365-signin.github.io/" "https://bit.ly/abc"
""")
code("""
# Uma lista inteira: uma URL por linha, linhas com # são ignoradas
urls = '''
# cole aqui as URLs que quer triar
https://conta-gov-br-beneficio.online/cpf
https://www.gov.br/
http://x7k2qz9wpl3m.top/a/b/c/login
'''
open('urls.txt', 'w').write(urls)
!anzol classificar --modelo modelos/anzol.joblib --arquivo urls.txt --formato csv | tee resultado.csv
""")
code("!anzol explicar --modelo modelos/anzol.joblib --arquivo urls.txt")
code("""
# Também dá para usar direto no Python
from anzol.modelo import Anzol
modelo = Anzol.carregar('modelos/anzol.joblib')
pd.DataFrame(modelo.classificar(['https://bit.ly/abc', 'https://github.com/login']))
""")

md("""
## F. Seus dados
O CSV precisa das colunas `url,rotulo`. O rótulo pode ser qualquer texto (`phishing`/`legitima`, `alto`/`baixo`…).
Para enviar um `.txt` de URLs a classificar, use a mesma célula e troque o comando por `classificar --arquivo`.
""")
code("""
from google.colab import files
enviado = files.upload()          # escolha o CSV
nome = next(iter(enviado))
!anzol treinar --csv "$nome" --so-host --saida modelos/meu_modelo.joblib
# Com rótulos phishing/legitima, dá para somar a lista: acrescente --lista data/tranco.csv
""")

md("""
### Próximos passos
- Variar `--profundidade` (3 a 10) e comparar `metricas.json`: árvores fundas demais **decoram** o treino.
- Juntar fontes: feeds de phishing (OpenPhish, PhishTank) e URLs legítimas **com subdomínio**, que faltam no PhiUSIIL.
- Variar `--lista-top` (10 mil a 100 mil) e `--lista-abusos` e observar o "phishing liberado por engano".
- Ler [docs/TREINAMENTO.md](https://github.com/Ridd1kulusC0d3r/anzol/blob/main/docs/TREINAMENTO.md) e [docs/APLICACAO.md](https://github.com/Ridd1kulusC0d3r/anzol/blob/main/docs/APLICACAO.md).
""")

notebook = {
    "cells": celulas,
    "metadata": {
        "colab": {"provenance": [], "name": "Anzol_Colab.ipynb"},
        "kernelspec": {"display_name": "Python 3", "name": "python3"},
        "language_info": {"name": "python"},
    },
    "nbformat": 4,
    "nbformat_minor": 0,
}
destino = RAIZ / "notebooks" / "Anzol_Colab.ipynb"
destino.parent.mkdir(exist_ok=True)
destino.write_text(json.dumps(notebook, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print(f"Gerado: {destino} ({len(celulas)} células)")
