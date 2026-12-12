<p align="center">
  <img src="assets/anzol-banner.svg" alt="Anzol: triagem de URLs de phishing com árvore de decisão" width="100%">
</p>

<p align="center">
  <a href="https://github.com/Ridd1kulusC0d3r/anzol/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/Ridd1kulusC0d3r/anzol/ci.yml?style=flat-square&label=CI&labelColor=17150f&color=b43c0e" alt="CI"></a>
  <a href="https://colab.research.google.com/github/Ridd1kulusC0d3r/anzol/blob/main/notebooks/Anzol_Colab.ipynb"><img src="https://img.shields.io/badge/abrir%20no-Colab-b43c0e?style=flat-square&labelColor=17150f" alt="Abrir no Colab"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/licen%C3%A7a-Apache--2.0-4a463c?style=flat-square&labelColor=17150f" alt="Apache-2.0"></a>
  <img src="https://img.shields.io/badge/an%C3%A1lise-l%C3%A9xica-4a463c?style=flat-square&labelColor=17150f" alt="Análise léxica">
</p>

**Reconhece a isca antes da mordida.** O Anzol classifica URLs como `phishing` ou `legitima` com uma árvore de decisão que **mostra as próprias regras**, somada a uma lista de domínios populares que **só libera, nunca acusa**. Ele lê só o texto da URL e nunca acessa o site, por isso pode triar feeds de phishing ativos com segurança.

[Abrir no Colab](https://colab.research.google.com/github/Ridd1kulusC0d3r/anzol/blob/main/notebooks/Anzol_Colab.ipynb) · [Treinamento](docs/TREINAMENTO.md) · [Aplicação](docs/APLICACAO.md) · [Como funciona](docs/COMO_FUNCIONA.md) · [Experimentos](docs/EXPERIMENTOS.md) · [Identidade visual](docs/IDENTIDADE.md)

## Escolha seu caminho

| Quero… | Começar por | Precisa de |
|---|---|---|
| Testar sem instalar nada | [Notebook no Colab](https://colab.research.google.com/github/Ridd1kulusC0d3r/anzol/blob/main/notebooks/Anzol_Colab.ipynb) | Conta Google |
| Treinar um modelo com dados reais | [docs/TREINAMENTO.md](docs/TREINAMENTO.md) | Python 3.10+ |
| Classificar URLs com um modelo pronto | [docs/APLICACAO.md](docs/APLICACAO.md) | Um `.joblib` treinado |
| Entender cada característica e os limites | [docs/COMO_FUNCIONA.md](docs/COMO_FUNCIONA.md) | — |
| Ver como as escolhas foram medidas | [docs/EXPERIMENTOS.md](docs/EXPERIMENTOS.md) | — |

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
[phishing    100% arvore] https://itau-seguranca-atualizar.top/login
[legitima    100% arvore] https://www.itau.com.br/

https://itau-seguranca-atualizar.top/login
  num_hifens_host = 2 > 0.50  (hífens no domínio)
  comprimento_caminho = 6 <= 24.50  (tamanho do caminho após o domínio)
  => árvore: phishing (100%)
```

## Treinar com dados reais

```bash
anzol dados phiusiil --amostra 0 --saida data/phiusiil_completo.csv   # 235 mil URLs
anzol dados tranco --saida data/tranco.csv                            # domínios populares
anzol treinar --csv data/phiusiil_completo.csv --so-host --lista data/tranco.csv \
  --saida modelos/anzol.joblib --metricas modelos/metricas.json
```

| Modo (teste: 25% do PhiUSIIL) | Acurácia | Precisão (phishing) | Recall (phishing) | Login reais certos¹ |
|---|---:|---:|---:|---:|
| URL completa (30 mil URLs) | 99,5% | 99,9% | 98,8% | ❌ erra até `www.itau.com.br/` |
| `--so-host`, só árvore | 81,9% | 89,0% | 65,8% | 8 de 20 |
| `--so-host` + lista Tranco (**recomendado**) | **83,1%** | **93,1%** | **65,3%** | **19 de 20** |

¹ 20 endereços legítimos conhecidos, a maioria com subdomínio de login: `accounts.google.com`, `login.microsoftonline.com`, `www2.bancobrasil.com.br`, `internetbanking.caixa.gov.br`… A lista ficou de fora só em `accounts.google.com`, que o próprio PhiUSIIL traz como isca (redirecionamento aberto). Detalhes em [docs/EXPERIMENTOS.md](docs/EXPERIMENTOS.md).

- Com a URL completa, a acurácia é alta porque o modelo aprende **atalhos do dataset**: no PhiUSIIL, todas as URLs legítimas usam HTTPS, não têm caminho e começam com `www.`. `--so-host` olha só o domínio. Veja [a armadilha do atalho](docs/TREINAMENTO.md#5-a-armadilha-do-atalho).
- Só a árvore ainda desconfia de qualquer subdomínio, porque o PhiUSIIL quase não tem legítimas com subdomínio. A lista Tranco corrige isso, mas **nunca** libera plataformas abertas (`github.io`, `wixsite.com`, `sharepoint.com`…), domínios que o treino mostrou abusados nem hosts já vistos como phishing. O preço medido: **0,65% do phishing do teste passa pela lista**.

## Comandos

| Comando | Faz |
|---|---|
| `anzol treinar` | Treina a partir de um CSV `url,rotulo`, mostra métricas e regras e salva o modelo |
| `anzol classificar` | Aplica um modelo a URLs (argumentos, `--arquivo` ou stdin). Saída em `tabela`, `csv` ou `json`, com o **motivo** (`arvore` ou `lista`) |
| `anzol explicar` | Mostra o caminho de decisão de cada URL |
| `anzol regras` | Mostra as métricas e as regras de um modelo salvo |
| `anzol features` | Mostra as 17 características extraídas de uma URL (não precisa de modelo) |
| `anzol dados phiusiil` | Baixa o dataset público e converte para `url,rotulo` |
| `anzol dados tranco` | Baixa a lista Tranco de domínios populares para `--lista` |

## O que o Anzol é, e o que não é

- **É** uma triagem: ordena o que um analista deve olhar primeiro e explica o porquê.
- **Não é** um bloqueador. No modo honesto, cerca de 1 em cada 3 URLs de phishing passa. Combine com reputação, idade do domínio e análise de conteúdo.
- **A lista não é selo de confiança.** Um domínio popular pode ser comprometido ou ter um redirecionamento aberto. Ela só diz "este domínio é muito visitado e não apareceu abusado no treino".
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

Código sob [Apache-2.0](LICENSE). As URLs de phishing de `data/exemplo.csv` são **sintéticas**, criadas para estudo. As legítimas são endereços públicos conhecidos. O [PhiUSIIL Phishing URL Dataset](https://archive.ics.uci.edu/dataset/967) (CC BY 4.0) e a [lista Tranco](https://tranco-list.eu/) são baixados sob demanda e não são versionados aqui.

Parte da mesma família de projetos do [LLmInjection](https://github.com/Ridd1kulusC0d3r/LLmInjection), cuja identidade visual o Anzol segue.
