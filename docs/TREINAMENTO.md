# Treinamento

Este guia vai dos dados ao modelo salvo. Para aplicar um modelo pronto, veja [APLICACAO.md](APLICACAO.md).

## 1. Instalar

```bash
git clone https://github.com/Ridd1kulusC0d3r/anzol.git
cd anzol
python -m pip install -e .
```

No Colab, o [notebook](https://colab.research.google.com/github/Ridd1kulusC0d3r/anzol/blob/main/notebooks/Anzol_Colab.ipynb) faz isso na primeira célula. Não precisa de GPU: uma árvore de decisão treina em segundos na CPU, até num MacBook Air 2015.

## 2. Preparar os dados

O Anzol treina a partir de um CSV com duas colunas:

```csv
url,rotulo
https://www.gov.br/,legitima
https://conta-gov-br-beneficio.online/cpf,phishing
```

- `url`: o endereço como foi visto. Com ou sem `http://`.
- `rotulo`: qualquer texto. São precisos **pelo menos dois rótulos diferentes**. Dá para usar três ou mais (`phishing`, `legitima`, `revisar`).
- Linhas com `url` ou `rotulo` vazios são ignoradas.

### Fontes

| Fonte | Como obter | Observação |
|---|---|---|
| `data/exemplo.csv` | Já vem no repositório | 110 URLs. Phishing **sintético**, só para aprender |
| PhiUSIIL (UCI #967) | `anzol dados phiusiil --amostra 30000` | 235.795 URLs reais, CC BY 4.0. Tem o viés descrito abaixo |
| Seus casos | Exporte do seu SIEM, e-mail gateway ou feeds OSINT | O melhor dado é o do seu ambiente |

### Boas práticas para rotular

- **Equilibre as classes.** O treino usa `class_weight="balanced"`, mas proporções muito distantes (1 phishing para 100 legítimas) ainda distorcem o resultado.
- **Colete as duas classes do mesmo jeito.** Se o phishing vem de um feed com URLs completas e as legítimas vêm de uma lista de domínios, o modelo aprende a diferença de *formato*, não de *intenção*. É exatamente a armadilha da seção 5.
- **Remova duplicatas** e URLs que aparecem com rótulos diferentes.
- **Guarde a data da coleta.** Campanhas mudam: um modelo de 2025 envelhece.

## 3. Treinar

```bash
anzol treinar --csv data/phiusiil.csv --so-host --profundidade 6 \
  --saida modelos/anzol.joblib --metricas modelos/metricas.json
```

| Opção | Padrão | Para que serve |
|---|---|---|
| `--csv` | `data/exemplo.csv` | Dados de treino |
| `--saida` | `modelos/anzol.joblib` | Onde salvar o modelo |
| `--profundidade` | `6` | Número máximo de perguntas em sequência. Mais fundo aprende mais detalhes e também decora mais |
| `--so-host` | desligado | Usa só o domínio. **Recomendado para dados reais** |
| `--metricas` | — | Grava as métricas em JSON para comparar versões |

O comando separa **75% para treino e 25% para teste**, de forma estratificada e com semente fixa (`42`). Duas execuções com os mesmos dados dão o mesmo modelo.

## 4. Ler o resultado

```text
Modo: só domínio (--so-host) | profundidade 6
Amostras: 30000 (treino 22500, teste 7500)
Acurácia no teste: 78.6%

              precision    recall  f1-score   support
    legitima       0.78      0.88      0.83      4327
    phishing       0.80      0.65      0.72      3173
```

- **precision (phishing) 0,80**: quando o Anzol diz "phishing", acerta 80% das vezes.
- **recall (phishing) 0,65**: dos phishings reais, encontrou 65%. Os outros 35% **passaram**. É o número mais importante para segurança.
- **Matriz de confusão**: na linha `phishing`, a coluna `legitima` conta os golpes que passaram.
- **Características que mais pesaram**: se uma só domina (peso perto de 1,0), desconfie de atalho.
- **Regras**: leia de cima para baixo. Cada `|---` é uma pergunta, e `class:` é a decisão.

### Escolher a profundidade

Medido com o PhiUSIIL **completo** (235.795 URLs) e `--so-host`:

| Profundidade | Acurácia | Precisão (phishing) | Recall (phishing) |
|---:|---:|---:|---:|
| 4 | 77,8% | 80,5% | 63,6% |
| **6 (padrão)** | **78,4%** | **80,1%** | **65,9%** |
| 8 | 79,7% | 85,9% | 63,0% |
| 10 | 79,8% | 84,5% | 64,6% |
| 15 | 79,8% | 84,7% | 64,5% |

A acurácia estaciona perto de 80%, e usar as 235 mil URLs em vez de 30 mil quase não muda o resultado. **O limite está nas características léxicas, não no volume de dados.** A profundidade 6 tem o melhor recall e ainda produz regras legíveis.


Treine com 3, 4, 6, 8 e 10 e compare os arquivos de métricas. Se o recall de phishing para de subir, ou cai, a árvore começou a **decorar** o treino (overfitting). Árvores rasas (3 ou 4) também são mais fáceis de explicar num relatório.

```bash
for p in 3 4 6 8 10; do
  anzol treinar --csv data/phiusiil.csv --so-host --profundidade $p \
    --saida modelos/p$p.joblib --metricas modelos/p$p.json | sed -n 3p
done
```

## 5. A armadilha do atalho

Com a URL completa, o PhiUSIIL dá **99,3% de acurácia**, e mesmo assim o modelo classifica `https://www.itau.com.br/` e `https://github.com/login` como phishing. O motivo:

| Classe | Usa HTTPS | Sem caminho | Começa com `www.` |
|---|---:|---:|---:|
| legitima | 100% | 100% | 100% |
| phishing | 49% | 40% | 41% |

Todas as URLs legítimas do dataset são páginas iniciais com HTTPS e `www.`. A árvore aprende "tem caminho = phishing", e até a barra final de `itau.com.br/` basta para ela errar. Na primeira versão do Anzol, mesmo o modo só-domínio ainda caía no terceiro atalho, "sem `www.` = phishing", e condenava `github.com`. Hoje `--so-host` remove o `www.` e a contagem de subdomínios o ignora. Isso se chama **shortcut learning**: o modelo acerta no teste porque o teste tem o mesmo viés do treino.

Como evitar:

1. **Leia as regras.** Se a primeira pergunta não tem relação com golpe (`usa_https`, `comprimento_caminho`), investigue.
2. **Teste casos que você conhece**, sobretudo legítimos com caminho longo e phishing com HTTPS.
3. **Neutralize a diferença de formato.** `--so-host` faz isso descartando tudo que não é o domínio, inclusive o `www.`.
4. **Desconfie de acurácia perto de 100%** em problemas difíceis.

## 6. Guardar e versionar o modelo

- O `.joblib` guarda a árvore, o modo (`--so-host` ou não), as métricas, a data do treino e as versões do Anzol e do scikit-learn.
- **Treine no mesmo ambiente em que vai aplicar.** Um modelo salvo numa versão do scikit-learn pode falhar ou mudar de comportamento em outra. O Anzol avisa quando as versões diferem. Para usar no Mac, rode `anzol treinar` no próprio Mac: leva segundos. Veja com `anzol regras --modelo modelos/anzol.joblib`.
- `modelos/` está no `.gitignore`. Guarde os modelos fora do repositório (no Colab, a célula D copia para o seu Google Drive).
- **Segurança:** joblib usa pickle, que executa código ao carregar. Só abra modelos que você treinou ou de origem confiável.

## 7. Retreinar

Retreine quando chegarem dados novos ou quando a taxa de acerto cair na prática. Mantenha o mesmo conjunto de teste entre versões para comparar de forma justa, ou fixe `--metricas` e compare os JSON.
