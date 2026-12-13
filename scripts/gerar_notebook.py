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

Triagem de URLs de phishing que **explica cada decisão**: gradient boosting com n-gramas de caracteres, uma árvore de
apoio com regras legíveis e sinais de engenharia social (marca imitada, typosquatting, nome gerado). O Anzol lê
**só o texto da URL** e nunca acessa o site.

| Parte | O que você faz | Tempo |
|---|---|---|
| **A. Preparar** | Instalar o Anzol | ~1 min |
| **B. Primeiro treino** | Dataset de exemplo (110 URLs) e leitura das regras | segundos |
| **C. Dados reais** | PhiUSIIL (30 mil URLs) e a armadilha do atalho | ~1 min |
| **D. Modelo final** | Três fontes (436 mil domínios) + lista Tranco, salvar no Google Drive | ~5 min |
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
!anzol treinar --csv data/phiusiil.csv --motor arvore --saida modelos/url_completa.joblib | sed -n 5p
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
## D. Modelo final: três fontes, boosting e lista Tranco
O PhiUSIIL sozinho tem dois problemas: é de 2022 e quase não tem sites legítimos com subdomínio. O modelo final
aprende com **três fontes**, só com o domínio (`--so-host`):

| Fonte | O que entra | Por quê |
|---|---|---|
| `phiusiil` | 235 mil URLs (2022) | Base rotulada, legítimas e phishing |
| `feed` | 100 mil domínios de phishing **ativos hoje** (Phishing.Database) | Golpes atuais: `pages.dev`, IPFS, DNS dinâmico |
| `tranco` | 100 mil legítimas das posições 50 mil a 300 mil da Tranco | Sites comuns que o PhiUSIIL não tem |

No treino, o Anzol ainda:
- **copia 30% dos domínios legítimos com subdomínios comuns** (`login.`, `portal.`, `cliente.`), para não aprender
  "subdomínio = golpe";
- **separa treino e teste por domínio**: um domínio nunca aparece dos dois lados, então o teste mede golpes *novos*;
- calcula a **naturalidade** dos nomes e o **risco de cada TLD** sem deixar cada linha de treino ver o próprio rótulo.

A **lista Tranco** só libera o domínio popular ou um subdomínio curto e limpo (`accounts.`, `www2.`). Nunca libera
plataformas abertas, encurtadores, domínios abusados no treino nem subdomínios aleatórios.
""")
code("""
!anzol dados mistura     # baixa PhiUSIIL completo, feed e Tranco (data/) e grava data/treino.csv
""")
code("""
!anzol treinar --csv data/treino.csv --so-host --lista data/tranco.csv \\
  --saida modelos/anzol.joblib --metricas modelos/metricas.json | head -n 22
""")
md("""
**O que conferir no relatório**
- `boosting (sem lista)` e `boosting + lista`: acurácia, **precisão** (quando acusa, acerta?) e **recall** (quantos
  golpes pegou). Perto de 89%, 96% e 82%.
- `árvore de apoio`: a árvore legível, uns 5 pontos atrás. É ela que aparece no `explicar`.
- **Phishing liberado por engano** pela lista (perto de 1%) e as linhas **por fonte**: o recall no `feed` mostra
  como o modelo se sai com golpes atuais.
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
O modelo salvo guarda tudo (modo, contexto, n-gramas, lista) e aplica sozinho.

**Colunas da saída**
- **motivo**: `boosting` (o modelo), `arvore` (modelos treinados com `--motor arvore`) ou `lista` (domínio popular
  da Tranco, sem sinal de abuso).
- **confiança**: no boosting, a pontuação do modelo para a classe escolhida. Trate abaixo de 70% como "revisar
  manualmente". Quando o motivo é `lista`, é sempre 100% e não é uma probabilidade.
""")
code("""
!anzol classificar --modelo modelos/anzol.joblib \\
  "https://itau-atualiza-cadastro.online/" "https://paypa1.com/signin" "https://www.itau.com.br/" \\
  "https://internetbanking.caixa.gov.br/" "https://portal.unicamp.br/" "https://correios-rastreio-taxa.com/" \\
  "https://bafkreifjrobgs2nz.ipfs.dweb.link/" "https://office365-signin.github.io/"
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
md("""
`explicar` mostra, para cada URL: a **pontuação**, os **trechos** do endereço que mais pesaram (`^` = começo, `$` = fim),
os **sinais** de engenharia social, o caminho da **árvore de apoio** (e se ela concorda) e a decisão final.
""")
code("!anzol explicar --modelo modelos/anzol.joblib --arquivo urls.txt")
code("""
# Também dá para usar direto no Python
from anzol.modelo import Anzol
modelo = Anzol.carregar('modelos/anzol.joblib')
pd.DataFrame(modelo.classificar(['https://paypa1.com/signin', 'https://github.com/login']))
""")

md("""
## F. Seus dados
O CSV precisa das colunas `url,rotulo` (e, se quiser métricas separadas, `fonte`). Com os rótulos
`phishing`/`legitima` e 1.000 linhas ou mais, o motor é o boosting; com outros rótulos, a árvore.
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
- Comparar `--motor arvore` e `--motor boosting` no mesmo `treino.csv`.
- Rodar `anzol dados mistura` de novo daqui a um mês e ver se o recall no `feed` se mantém (o golpe muda).
- Ler [docs/EXPERIMENTOS.md](https://github.com/Ridd1kulusC0d3r/anzol/blob/main/docs/EXPERIMENTOS.md): como cada escolha foi medida.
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
