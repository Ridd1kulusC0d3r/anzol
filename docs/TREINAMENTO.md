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
| PhiUSIIL (UCI #967) | `anzol dados phiusiil --amostra 0` | 235.795 URLs reais, CC BY 4.0. Tem o viés descrito abaixo. `--amostra 30000` sorteia uma parte |
| Tranco (domínios populares) | `anzol dados tranco` | Não é dado de treino: alimenta a lista da seção 6 |
| Seus casos | Exporte do seu SIEM, e-mail gateway ou feeds OSINT | O melhor dado é o do seu ambiente |

### Boas práticas para rotular

- **Equilibre as classes.** O treino usa `class_weight="balanced"`, mas proporções muito distantes (1 phishing para 100 legítimas) ainda distorcem o resultado.
- **Colete as duas classes do mesmo jeito.** Se o phishing vem de um feed com URLs completas e as legítimas vêm de uma lista de domínios, o modelo aprende a diferença de *formato*, não de *intenção*. É exatamente a armadilha da seção 5.
- **Remova duplicatas** e URLs que aparecem com rótulos diferentes.
- **Guarde a data da coleta.** Campanhas mudam: um modelo de 2025 envelhece.

## 3. Treinar

```bash
anzol treinar --csv data/phiusiil_completo.csv --so-host --lista data/tranco.csv \
  --saida modelos/anzol.joblib --metricas modelos/metricas.json
```

| Opção | Padrão | Para que serve |
|---|---|---|
| `--csv` | `data/exemplo.csv` | Dados de treino |
| `--saida` | `modelos/anzol.joblib` | Onde salvar o modelo |
| `--profundidade` | `6` | Número máximo de perguntas em sequência. Mais fundo aprende mais detalhes e também decora mais |
| `--so-host` | desligado | Usa só o domínio. **Recomendado para dados reais** |
| `--metricas` | — | Grava as métricas em JSON para comparar versões |
| `--lista` | — | CSV da Tranco. Soma a lista de domínios populares (seção 6). Exige rótulos `phishing` e `legitima` |
| `--lista-top` | `50000` | Quantos domínios da Tranco entram |
| `--lista-abusos` | `10` | Subdomínios de phishing no treino para um domínio virar "plataforma" e sair da lista |

O comando separa **75% para treino e 25% para teste**, de forma estratificada e com semente fixa (`42`). Duas execuções com os mesmos dados dão o mesmo modelo.

## 4. Ler o resultado

```text
Modo: só domínio (--so-host) | profundidade 6
Amostras: 235795 (treino 176846, teste 58949)
Acurácia no teste (só árvore): 81.9%

              precision    recall  f1-score   support
    legitima       0.79      0.94      0.86     33713
    phishing       0.89      0.66      0.76     25236
...
=== Lista Tranco (top 50,000, plataforma aprendida com >= 10 subdomínios de phishing) ===
Domínios liberados: 49,812 | plataformas aprendidas: 213 | hosts abusados guardados: 697
No teste: 2541 URLs liberadas pela lista; phishing liberado por engano: 163 (0.65% do phishing)
Acurácia só árvore: 81.9% | árvore + lista: 83.1%
```

- **precision (phishing) 0,89**: quando a árvore diz "phishing", acerta 89% das vezes. Com a lista, sobe para 93%.
- **recall (phishing) 0,66**: dos phishings reais, encontrou 66%. Os outros 34% **passaram**. É o número mais importante para segurança.
- **phishing liberado por engano**: quanto do phishing a lista deixou passar. É o custo da lista; acompanhe a cada versão.
- **Matriz de confusão**: na linha `phishing`, a coluna `legitima` conta os golpes que passaram.
- **Características que mais pesaram**: se uma só domina (peso perto de 1,0), desconfie de atalho.
- **Regras**: leia de cima para baixo. Cada `|---` é uma pergunta, e `class:` é a decisão.

### Escolher a profundidade

Medido com o PhiUSIIL **completo** (235.795 URLs), `--so-host`, só a árvore (v0.2):

| Profundidade | Acurácia | Precisão (phishing) | Recall (phishing) |
|---:|---:|---:|---:|
| 4 | 81,5% | 89,0% | 64,8% |
| **6 (padrão)** | **81,9%** | **89,0%** | **65,8%** |
| 8 | 82,7% | 92,0% | 65,3% |
| 10 | 82,7% | 90,9% | 66,3% |

A acurácia estaciona perto de 82%. **O limite está nas características léxicas, não na profundidade.** A profundidade 6 fica a menos de 1 ponto da 10 e produz regras que cabem numa tela. Na v0.1, sem a Public Suffix List e sem a característica `plataforma`, o teto era 80%.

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
5. **Procure o viés que sobrou.** Com `--so-host`, o próximo atalho é "tem subdomínio = phishing". A seção 6 trata dele.
4. **Desconfie de acurácia perto de 100%** em problemas difíceis.

## 6. A lista de domínios populares

Mesmo com `--so-host`, a árvore desconfia de **subdomínios de login reais**: `login.microsoftonline.com` sai como phishing com 92% e `www2.bancobrasil.com.br` com 99%. É o terceiro viés do PhiUSIIL: quase nenhuma URL legítima do dataset tem subdomínio, e nenhuma está numa plataforma de hospedagem. A árvore não tem como aprender que `login.` pode ser verdadeiro.

`--lista data/tranco.csv` resolve isso com uma regra que **só libera**:

```text
host já visto como phishing no TREINO?            sim -> decide a árvore
host em plataforma aberta (curada)?               sim -> decide a árvore
domínio registrável é plataforma aprendida?       sim -> decide a árvore
domínio registrável está no top N da Tranco?      sim -> legitima (motivo: lista)
                                                  não -> decide a árvore
```

- **Plataforma curada:** `PLATAFORMAS` em `anzol/features.py` (`github.io`, `wixsite.com`, `sharepoint.com`, `docs.google.com`, DNS dinâmico, `blogspot.*`…). Qualquer pessoa publica ali.
- **Plataforma aprendida:** domínio registrável com `--lista-abusos` (10) ou mais subdomínios **diferentes** rotulados como phishing no conjunto de treino.
- **Host abusado:** o host exato apareceu como phishing no treino. Exemplo real: `accounts.google.com` aparece 7 vezes no PhiUSIIL como isca, porque o golpe usa o **redirecionamento** `servicelogin?...&continue=` do Google para levar a vítima a outro lugar. A lista nunca libera esse host.
- Tudo é calculado **só com o treino**, para o teste continuar honesto. O `.joblib` guarda a lista (cerca de 800 KB).

**Use o dataset completo.** Com 30 mil URLs o treino tem poucos exemplos de cada plataforma abusada: só 53 são aprendidas (contra 213) e a lista libera **2,3%** do phishing, em vez de 0,65%. O `treinar` avisa quando o treino tem menos de 100 mil URLs.

Escolha do tamanho (PhiUSIIL completo, teste de 58.949 URLs):

| `--lista-top` | `--lista-abusos` | Acurácia | Phishing liberado | Login reais certos (de 20) |
|---:|---:|---:|---:|---:|
| sem lista | — | 81,9% | — | 8 |
| 10.000 | 10 | 82,8% | 0,18% | 18 (perde `www2.bancobrasil.com.br`, posição 43.710) |
| **50.000** | **10** | **83,1%** | **0,65%** | **19** |
| 50.000 | 5 | 83,1% | 0,55% | 18 (`mail.google.com` vira plataforma) |
| 50.000 | 3 | 83,1% | 0,49% | 17 |

Cuidados:

- Listas de popularidade contêm domínios suspeitos (na lista usada aqui, a posição 3 era `ezviz7.com`). Por isso o top é limitado e as travas acima existem.
- A Tranco muda todo dia. Guarde a cópia usada junto com o modelo se precisar reproduzir o resultado.

## 7. Guardar e versionar o modelo

- O `.joblib` guarda a árvore, o modo (`--so-host` ou não), a lista, as métricas, a data do treino e as versões do Anzol e do scikit-learn.
- **Treine no mesmo ambiente em que vai aplicar.** Um modelo salvo numa versão do scikit-learn pode falhar ou mudar de comportamento em outra. O Anzol avisa quando as versões diferem. Para usar no Mac, rode `anzol treinar` no próprio Mac: leva segundos. Veja com `anzol regras --modelo modelos/anzol.joblib`.
- `modelos/` está no `.gitignore`. Guarde os modelos fora do repositório (no Colab, a célula D copia para o seu Google Drive).
- **Segurança:** joblib usa pickle, que executa código ao carregar. Só abra modelos que você treinou ou de origem confiável.

## 8. Retreinar

Retreine quando chegarem dados novos ou quando a taxa de acerto cair na prática. Mantenha o mesmo conjunto de teste entre versões para comparar de forma justa, ou fixe `--metricas` e compare os JSON.
