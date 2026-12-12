# Experimentos

Registro do que foi medido para chegar às escolhas da v0.2. Todos os números usam o PhiUSIIL (UCI #967), `--so-host`, divisão estratificada 75/25 com semente 42.

## 1. Vazamento entre treino e teste

O PhiUSIIL repete hosts. Com `--so-host`, a mesma string pode cair no treino e no teste.

- 4,1% dos hosts do teste também aparecem no treino.
- Acurácia da árvore só nos hosts **inéditos**: 0,79, contra 0,78 no teste inteiro (v0.1).

O vazamento é pequeno e não infla o resultado. Por isso a divisão continua por URL, e não por host.

## 2. Outros modelos

Comparação feita no Colab, com as mesmas características léxicas, exceto onde indicado:

| Modelo | Acurácia (limiar 0,5) | PR-AUC (phishing) | Login reais certos (de 30) |
|---|---:|---:|---:|
| Árvore, profundidade 6 (v0.1) | 0,803 | 0,785 | **23** |
| Árvore com características novas | 0,817 | — | — |
| Gradient boosting | 0,843 | 0,881 | 14–17 |
| Floresta aleatória | 0,842 | — | 14–17 |
| Regressão logística sobre n-gramas de caracteres | **0,873** | **0,916** | 14–17 |

Os modelos mais fortes acertam mais no teste e **erram mais no mundo real**: aprendem com mais força o viés "subdomínio = phishing" e condenam `accounts.google.com`, `login.microsoftonline.com`, `appleid.apple.com`, `web.whatsapp.com`, `portal.azure.com` e `signin.aws.amazon.com`. Mais capacidade não corrige um dataset enviesado: amplifica o viés.

As probabilidades da árvore também são grosseiras (poucas folhas). Fixar um limiar para 90% de recall faz quase tudo virar phishing. Por isso o Anzol mostra a confiança, mas não oferece ajuste de limiar.

## 3. O viés que sobrou

| Entre as URLs legítimas do PhiUSIIL | |
|---|---:|
| Usam HTTPS | 100% |
| Sem caminho | 100% |
| Começam com `www.` | 100% |
| Sem subdomínio (além de `www`) | 85% |
| Em plataformas de hospedagem | 0% |

`--so-host` neutraliza os três primeiros. Os dois últimos são de conteúdo, não de formato: o dataset simplesmente não tem páginas de login legítimas em subdomínio nem sites legítimos em plataformas.

Duas mudanças na v0.2 atacam isso:

1. **Public Suffix List** (`tldextract`, cópia embutida): `www2.bancobrasil.com.br` tem 1 subdomínio, não 2. Mais a característica **`plataforma`**. Só a árvore subiu de 78,4% para **81,9%**, e a precisão de phishing de 80% para **89%**.
2. **Lista Tranco com travas** (seção 6 de [TREINAMENTO.md](TREINAMENTO.md#6-a-lista-de-domínios-populares)): 83,1% de acurácia, 93,1% de precisão, 19 de 20 logins reais certos, 0,65% do phishing liberado.

## 4. Montando a lista sem enganar o teste

Primeira tentativa: top 10 mil da Tranco, sem travas. Liberaria **3,4%** do phishing, quase tudo em plataformas: `pantheonsite.io`, `tw1.ru`, `myportfolio.com`, `aliyuncs.com`, `myqcloud.com`, `plesk.page`…

Travas, em ordem de impacto:

1. **Plataformas curadas** (hospedagem gratuita, construtores de site, formulários, DNS dinâmico, `blogspot.*` em todos os países). Conhecimento público de inteligência de ameaças.
2. **Plataformas aprendidas:** domínio com 10 ou mais subdomínios de phishing **no treino**.
3. **Hosts abusados:** host exato visto como phishing no treino.

Com as três: 0,65% de phishing liberado no top 50 mil. O que ainda passa é a cauda longa de plataformas que aparecem uma ou duas vezes (`onrender.com`, `zendesk.com`, `tumblr.com`…), além de sites populares comprometidos.

> **Transparência:** parte da lista curada foi ampliada depois de olhar o que passava no teste. São serviços amplamente conhecidos por abuso, mas isso deixa o 0,65% um pouco otimista. Para uma medida limpa, avalie em dados de outra fonte (por exemplo, um feed de phishing de uma data posterior).

Casos que ensinam:

- **`accounts.google.com`**: aparece 7 vezes no PhiUSIIL como phishing, sempre como `servicelogin?...&continue=<outro site>`. É abuso de redirecionamento: a vítima vê o domínio do Google e confia. A trava 3 segura esse host, e a lista o deixa para a árvore.
- **`docs.google.com`**: 526 URLs de phishing (formulários). Por isso fica na lista curada de plataformas.
- **`google.com` com limiar 3:** com `--lista-abusos 3`, o próprio `google.com` vira plataforma e `mail.google.com` volta a ser marcado. O limiar 10 preserva as grandes marcas.
- **`gov.br`** é um sufixo público, então cada órgão (`acesso.gov.br`, `caixa.gov.br`) é um domínio registrável próprio.
- **Tamanho do treino importa para a lista:** com 30 mil URLs, só 53 plataformas são aprendidas e 2,3% do phishing passa. Use o dataset completo.
- **Listas de popularidade não são limpas:** a posição 3 da cópia usada era `ezviz7.com`.

## 5. Conjunto de sanidade

Vinte endereços legítimos conhecidos (`accounts.google.com`, `login.microsoftonline.com`, `appleid.apple.com`, `web.whatsapp.com`, `portal.azure.com`, `signin.aws.amazon.com`, `accounts.spotify.com`, `internetbanking.caixa.gov.br`, `www2.bancobrasil.com.br`, `mercadolivre.com.br`, `github.com`, `www.itau.com.br`, `nubank.com.br`, `bradesco.com.br`, `acesso.gov.br`, `mail.google.com`, `outlook.live.com`, `www.paypal.com`, `login.live.com`, `banco.bradesco`) e dez iscas sintéticas no estilo brasileiro.

| Configuração | Legítimas certas | Iscas pegas |
|---|---:|---:|
| Só árvore | 8/20 | 10/10 |
| Árvore + lista (padrão) | 19/20 | 10/10 |

É um teste pequeno e escolhido à mão. Serve para pegar regressões grosseiras, não para medir desempenho.

## 6. O que ainda falta

- Legítimas **com subdomínio e caminho** de outra fonte, para a árvore aprender sem depender da lista.
- Avaliação temporal: treinar com phishing de um mês e testar no seguinte.
- Características que não são léxicas (idade do domínio, certificado), mantendo a regra de nunca acessar a URL de phishing.
