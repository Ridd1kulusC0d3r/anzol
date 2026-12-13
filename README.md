<p align="center">
  <img src="assets/anzol-banner.svg" alt="Anzol: triagem de URLs de phishing explicável" width="100%">
</p>

<p align="center">
  <a href="https://github.com/Ridd1kulusC0d3r/anzol/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/Ridd1kulusC0d3r/anzol/ci.yml?style=flat-square&label=CI&labelColor=17150f&color=b43c0e" alt="CI"></a>
  <a href="https://colab.research.google.com/github/Ridd1kulusC0d3r/anzol/blob/main/notebooks/Anzol_Colab.ipynb"><img src="https://img.shields.io/badge/abrir%20no-Colab-b43c0e?style=flat-square&labelColor=17150f" alt="Abrir no Colab"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/licen%C3%A7a-Apache--2.0-4a463c?style=flat-square&labelColor=17150f" alt="Apache-2.0"></a>
  <img src="https://img.shields.io/badge/an%C3%A1lise-l%C3%A9xica-4a463c?style=flat-square&labelColor=17150f" alt="Análise léxica">
</p>

**Reconhece a isca antes da mordida.** O Anzol classifica URLs como `phishing` ou `legitima` e **explica cada decisão**: quais trechos do endereço pesaram, que truque de engenharia social aparece (marca imitada, typosquatting, nome gerado) e o caminho de uma árvore de regras legíveis. Ele lê só o texto da URL e nunca acessa o site, por isso pode triar feeds de phishing ativos com segurança.

[Abrir no Colab](https://colab.research.google.com/github/Ridd1kulusC0d3r/anzol/blob/main/notebooks/Anzol_Colab.ipynb) · [Treinamento](docs/TREINAMENTO.md) · [Aplicação](docs/APLICACAO.md) · [Como funciona](docs/COMO_FUNCIONA.md) · [Experimentos](docs/EXPERIMENTOS.md) · [Identidade visual](docs/IDENTIDADE.md)

## Escolha seu caminho

| Quero… | Começar por | Precisa de |
|---|---|---|
| Testar sem instalar nada | [Notebook no Colab](https://colab.research.google.com/github/Ridd1kulusC0d3r/anzol/blob/main/notebooks/Anzol_Colab.ipynb) | Conta Google |
| Treinar o modelo completo | [docs/TREINAMENTO.md](docs/TREINAMENTO.md) | Python 3.10+, ~5 min |
| Classificar URLs com um modelo pronto | [docs/APLICACAO.md](docs/APLICACAO.md) | Um `.joblib` treinado |
| Entender cada característica e os limites | [docs/COMO_FUNCIONA.md](docs/COMO_FUNCIONA.md) | — |
| Ver como cada escolha foi medida | [docs/EXPERIMENTOS.md](docs/EXPERIMENTOS.md) | — |

## Comece em um minuto

```bash
git clone https://github.com/Ridd1kulusC0d3r/anzol.git
cd anzol
python -m pip install -e .
anzol treinar                                   # 110 URLs de exemplo (pequeno demais para boosting: usa a árvore)
anzol classificar "https://itau-seguranca-atualizar.top/login" "https://www.itau.com.br/"
```

## Modelo completo

```bash
anzol dados mistura                              # PhiUSIIL + phishing ativo hoje + Tranco -> data/treino.csv
anzol treinar --csv data/treino.csv --so-host --lista data/tranco.csv \
  --saida modelos/anzol.joblib --metricas modelos/metricas.json
anzol explicar --modelo modelos/anzol.joblib "https://paypa1.com/signin"
```

```text
[phishing    100% boosting] https://itau-atualiza-cadastro.online/
[phishing     75% boosting] https://paypa1.com/signin
[legitima    100% lista ] https://internetbanking.caixa.gov.br/
[phishing    100% boosting] https://bafkreifjrobgs2nz.ipfs.dweb.link/

https://paypa1.com/signin
  pontuação de phishing (boosting): 75%  [limiar 50%]
  trechos que mais pesaram: "payp" +0.78  "paypa" +0.75  "aypa" +0.58  "^payp" +0.52  "ayp" +0.48
  sinais: 'paypa1' está a poucas letras de 'paypal' (typosquatting)
  árvore de apoio: ...
  árvore de apoio: phishing (52%), concorda com boosting
  => phishing (75%, motivo: boosting)
```

### Resultados

Treino com 436 mil domínios de três fontes; teste com **domínios que o modelo nunca viu** (divisão por domínio registrável).

| Teste | Acurácia | Precisão (phishing) | Recall (phishing) |
|---|---:|---:|---:|
| 127 mil domínios separados para teste | **88,7%** | **96,4%** | **82,0%** |
| ↳ só golpes atuais (feed de hoje) | — | 100% | 85,4% |
| 20 mil domínios externos¹ — v0.3 boosting | **82,5%** | **90,5%** | **72,5%** |
| 20 mil domínios externos¹ — v0.2 (árvore, só PhiUSIIL) | 75,2% | 80,5% | 66,4% |

¹ Phishing ativo e sites legítimos da Tranco (posições 300 mil a 1 milhão), de domínios fora de qualquer dado de treino. É o teste mais difícil e o mais parecido com o uso real.

Num conjunto de sanidade com 30 sites legítimos conhecidos (`accounts.google.com`, `internetbanking.caixa.gov.br`, `portal.unicamp.br`…) e 20 iscas no estilo brasileiro, o v0.3 acerta **29 legítimas e as 20 iscas**; o v0.2 acertava 26 e 15. A história completa, com o que deu errado no caminho, está em [docs/EXPERIMENTOS.md](docs/EXPERIMENTOS.md).

## Como decide

```text
URL ─► domínio (--so-host) ─► lista Tranco libera? ── sim ─► legitima (motivo: lista)
                                     │ não
                                     ▼
              22 características + naturalidade + risco do TLD + n-gramas
                                     ▼
                    gradient boosting ─► phishing / legitima (motivo: boosting)
                    árvore de apoio   ─► regras legíveis para o explicar
```

- **Motor `boosting`** (padrão com 1.000+ URLs rotuladas `phishing`/`legitima`): acerta mais e explica com trechos, sinais e a árvore de apoio.
- **Motor `arvore`** (`--motor arvore`, padrão em dados pequenos ou com outros rótulos): só regras legíveis, para quem precisa auditar cada passo.
- **Lista Tranco** (`--lista`): só libera domínios populares e um subdomínio curto e limpo; nunca plataformas abertas, encurtadores, domínios abusados no treino nem subdomínios aleatórios. **Nunca acusa.**

## Comandos

| Comando | Faz |
|---|---|
| `anzol treinar` | Treina a partir de um CSV `url,rotulo[,fonte]`, mostra métricas (por fonte, se houver) e salva o modelo |
| `anzol classificar` | Aplica um modelo a URLs (argumentos, `--arquivo` ou stdin). Saída em `tabela`, `csv` ou `json`, com o **motivo** |
| `anzol explicar` | Pontuação, trechos que pesaram, sinais de isca, caminho da árvore e decisão |
| `anzol regras` | Métricas e regras (da árvore ou da árvore de apoio) de um modelo salvo |
| `anzol features` | As 22 características léxicas de uma URL (não precisa de modelo) |
| `anzol dados mistura` | Baixa as três fontes e monta `data/treino.csv` |
| `anzol dados phiusiil` / `tranco` / `feed` | Baixa cada fonte separadamente |

## O que o Anzol é, e o que não é

- **É** uma triagem: ordena o que um analista deve olhar primeiro e explica o porquê.
- **Não é** um bloqueador. No teste externo, cerca de 1 em cada 4 golpes passa, sobretudo os de **domínio com nome comum e sem subdomínio** (sites comprometidos, nomes registrados que não imitam marca). Combine com reputação, idade do domínio e análise de conteúdo.
- **A lista não é selo de confiança.** Um domínio popular pode ser comprometido ou ter um redirecionamento aberto.
- **Não acessa** as URLs. O feed de phishing é baixado como texto e nunca visitado.
- `modelos/*.joblib` usa pickle: **só carregue modelos que você treinou** ou de origem confiável.

## Qualidade

```bash
python -m pip install -e '.[dev]'
python -m pytest
ruff check .
```

O CI roda os testes em Python 3.10, 3.12 e 3.13. Os testes usam dados de exemplo e sintéticos e não dependem de rede.

## Dados e licença

Código sob [Apache-2.0](LICENSE). As URLs de phishing de `data/exemplo.csv` são **sintéticas**, criadas para estudo. Baixados sob demanda e não versionados aqui: [PhiUSIIL Phishing URL Dataset](https://archive.ics.uci.edu/dataset/967) (CC BY 4.0), [Phishing.Database](https://github.com/mitchellkrogza/Phishing.Database) (MIT) e a [lista Tranco](https://tranco-list.eu/).

Parte da mesma família de projetos do [LLmInjection](https://github.com/Ridd1kulusC0d3r/LLmInjection), cuja identidade visual o Anzol segue.
