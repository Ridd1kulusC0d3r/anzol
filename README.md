<p align="center">
  <img src="assets/anzol-banner.svg" alt="Anzol: triagem de URLs de phishing com árvore de decisão" width="100%">
</p>

<p align="center">
  <a href="https://github.com/Ridd1kulusC0d3r/anzol/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/Ridd1kulusC0d3r/anzol/ci.yml?style=flat-square&label=CI&labelColor=17150f&color=b43c0e" alt="CI"></a>
  <a href="https://colab.research.google.com/github/Ridd1kulusC0d3r/anzol/blob/main/notebooks/Anzol_Colab.ipynb"><img src="https://img.shields.io/badge/abrir%20no-Colab-b43c0e?style=flat-square&labelColor=17150f" alt="Abrir no Colab"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/licen%C3%A7a-Apache--2.0-4a463c?style=flat-square&labelColor=17150f" alt="Apache-2.0"></a>
  <img src="https://img.shields.io/badge/an%C3%A1lise-l%C3%A9xica-4a463c?style=flat-square&labelColor=17150f" alt="Análise léxica">
</p>

**Reconhece a isca antes da mordida.** O Anzol classifica URLs como `phishing` ou `legitima` com uma árvore de decisão que **mostra as próprias regras**. Ele lê só o texto da URL e nunca acessa o site, por isso pode triar feeds de phishing ativos com segurança.

[Abrir no Colab](https://colab.research.google.com/github/Ridd1kulusC0d3r/anzol/blob/main/notebooks/Anzol_Colab.ipynb) · [Treinamento](docs/TREINAMENTO.md) · [Aplicação](docs/APLICACAO.md) · [Como funciona](docs/COMO_FUNCIONA.md) · [Identidade visual](docs/IDENTIDADE.md)

## Escolha seu caminho

| Quero… | Começar por | Precisa de |
|---|---|---|
| Testar sem instalar nada | [Notebook no Colab](https://colab.research.google.com/github/Ridd1kulusC0d3r/anzol/blob/main/notebooks/Anzol_Colab.ipynb) | Conta Google |
| Treinar um modelo com dados reais | [docs/TREINAMENTO.md](docs/TREINAMENTO.md) | Python 3.10+ |
| Classificar URLs com um modelo pronto | [docs/APLICACAO.md](docs/APLICACAO.md) | Um `.joblib` treinado |
| Entender cada característica e os limites | [docs/COMO_FUNCIONA.md](docs/COMO_FUNCIONA.md) | — |

## Comece em um minuto

```bash
git clone https://github.com/Ridd1kulusC0d3r/anzol.git
cd anzol
python -m pip install -e .
anzol treinar                                   # treina com data/exemplo.csv e salva modelos/anzol.joblib
anzol classificar "https://itau-seguranca-atualizar.top/login" "https://www.itau.com.br/"
anzol explicar "https://itau-seguranca-atualizar.top/login"
```

```text
[phishing    100%] https://itau-seguranca-atualizar.top/login
[legitima    100%] https://www.itau.com.br/

https://itau-seguranca-atualizar.top/login
  num_hifens_host = 2 > 0.50  (hífens no domínio)
  comprimento_caminho = 6 <= 24.50  (tamanho do caminho após o domínio)
  => phishing (100%)
```

## Treinar com dados reais

```bash
anzol dados phiusiil --amostra 30000 --saida data/phiusiil.csv
anzol treinar --csv data/phiusiil.csv --so-host --saida modelos/anzol.joblib --metricas modelos/metricas.json
```

| Modo (30 mil URLs do PhiUSIIL) | Acurácia | Phishing detectado | `https://www.itau.com.br/` | `https://github.com/login` |
|---|---:|---:|---|---|
| URL completa | 99,3% | 98% | ❌ phishing | ❌ phishing |
| `--so-host` (recomendado) | 78,6% | 65% | ✅ legítima (84%) | ✅ legítima (75%) |

Com a URL completa, a acurácia é alta porque o modelo aprende **atalhos do dataset**: no PhiUSIIL, todas as URLs legítimas usam HTTPS, não têm caminho e começam com `www.`. `--so-host` olha só o domínio e ignora o `www.`. A acurácia cai, mas passa a medir o que o modelo realmente sabe. A explicação completa está em [docs/TREINAMENTO.md](docs/TREINAMENTO.md#a-armadilha-do-atalho).

## Comandos

| Comando | Faz |
|---|---|
| `anzol treinar` | Treina a partir de um CSV `url,rotulo`, mostra métricas e regras e salva o modelo |
| `anzol classificar` | Aplica um modelo a URLs (argumentos, `--arquivo` ou stdin). Saída em `tabela`, `csv` ou `json` |
| `anzol explicar` | Mostra o caminho de decisão de cada URL |
| `anzol regras` | Mostra as métricas e as regras de um modelo salvo |
| `anzol features` | Mostra as 16 características extraídas de uma URL (não precisa de modelo) |
| `anzol dados phiusiil` | Baixa o dataset público e converte para `url,rotulo` |

## O que o Anzol é, e o que não é

- **É** uma triagem: ordena o que um analista deve olhar primeiro e explica o porquê.
- **Não é** um bloqueador. No modo honesto, cerca de 1 em cada 3 URLs de phishing passa. Combine com reputação, idade do domínio e análise de conteúdo.
- **Não acessa** as URLs. Uma isca que imita bem um domínio legítimo, sem hífens, dígitos ou TLD suspeito, engana a análise léxica.
- `modelos/*.joblib` usa pickle: **só carregue modelos que você treinou** ou de origem confiável.

## Qualidade

```bash
python -m pip install -e '.[dev]'
python -m pytest
ruff check .
```

O CI roda os testes em Python 3.10, 3.12 e 3.13. Os testes usam o dataset de exemplo e não dependem de rede.

## Dados e licença

Código sob [Apache-2.0](LICENSE). As URLs de phishing de `data/exemplo.csv` são **sintéticas**, criadas para estudo. As legítimas são endereços públicos conhecidos. O [PhiUSIIL Phishing URL Dataset](https://archive.ics.uci.edu/dataset/967) (CC BY 4.0) é baixado sob demanda e não é versionado aqui.

Parte da mesma família de projetos do [LLmInjection](https://github.com/Ridd1kulusC0d3r/LLmInjection), cuja identidade visual o Anzol segue.
