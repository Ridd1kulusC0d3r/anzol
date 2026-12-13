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

## 6. v0.3: do modelo de uma fonte ao boosting multi-fonte

A v0.2 tinha 75% de acerto em phishing **atual** (fora do PhiUSIIL). A v0.3 atacou isso em quatro rodadas, todas medidas com a mesma régua.

**A régua.** Além do teste agrupado por domínio, montei um **teste externo**: 20 mil hosts, metade phishing atual (Phishing.Database e phishing.army, sem nada que esteja no PhiUSIIL) e metade legítima da Tranco **acima da posição 300 mil** (nada que o treino ou a lista tenham visto). E o conjunto de sanidade da seção 5, com 30 legítimas e 20 golpes escritos à mão.

**Rodada 1, só PhiUSIIL.** As 5 características novas (marca imitada, typo, forma do nome) levaram a recall da árvore de 65,8% para 74,9%. O boosting chegou a 87,2% de acerto e os n-gramas sozinhos a 88,2%.

**Rodada 2, teste externo.** As mesmas características subiram a recall, mas derrubaram a precisão: o modelo aprendeu "nome sem marca e sem subdomínio = legítimo" só porque o PhiUSIIL é assim. No pedaço "sem subdomínio", a precisão média (AP) ficou em ~0,5 para **todos** os modelos, o que equivale a chutar. O aumento de dados (seção 3) deixou a sanidade legítima em 30/30.

**Rodada 3, várias fontes.** Treinar com PhiUSIIL + feed atual + Tranco 50 mil a 300 mil resolveu boa parte disso. O boosting passou para precisão externa de 91,2%, e o AP do pedaço sem subdomínio subiu de ~0,5 para 0,77. Tirar `naturalidade` e `tld_risco` piorou **todas** as métricas; elas ficaram.

**Rodada 4, n-gramas empilhados.** A pontuação dos n-gramas entra como coluna, calculada fora da dobra (`cross_val_predict`, 5 dobras), para o boosting não confiar nela mais do que deve. Resultado externo: 85,5% de acerto, P 92,0%, R 77,8%, AP 0,937. Sem subdomínio, o AP foi a 0,823. Sanidade 30/30 + 20/20. A árvore com n-gramas joga 97% da importância nessa coluna e vira uma caixa-preta de um nó só. Por isso ela ficou como **árvore de apoio**, sem os n-gramas, só para explicar.

**Deixar a própria linha de fora.** A naturalidade e o risco do TLD são estatísticas do treino. Sem cuidado, cada linha de treino "vê" a si mesma: um TLD raro com um único phishing ganha risco 100%. No treino, cada linha desconta a própria contagem (*leave-one-out*). Sem isso, o boosting do exemplo de 110 linhas chamava `www.itau.com.br` de phishing.

### A lista vazava pela porta dos fundos

Com o modelo multi-fonte, a lista da v0.2 (já sem encurtadores) deixava passar **3,1%** do phishing do teste. Eram plataformas não catalogadas dentro do top 50 mil: `infura-ipfs.io`, `filesusr.com`, `myhuaweicloud.com`, `app.link`, `cloudfunctions.net`, `beget.tech`… Comparei cinco variantes sobre o mesmo boosting:

| Variante | Regra | Acerto no teste | Recall | Acerto externo | Sanidade legítima |
|---|---|---|---|---|---|
| V0 | Sem lista | 88,9% | 82,6% | 82,6% | 22/30 |
| V1 | Lista da v0.2, sem encurtadores | 87,6% | 79,9% | 81,8% | 30/30 |
| V2 | V1, mas não libera se o boosting der ≥ 0,9 | 88,9% | 82,4% | 82,6% | 25/30 |
| **V3** | **V1, só o domínio ou um subdomínio curto e limpo** | **88,7%** | **82,0%** | **82,5%** | **29/30** |
| V4 | V2 e V3 juntas | 88,9% | 82,5% | 82,6% | 25/30 |

Sem lista (V0), o boosting erra 8 das 30 legítimas da sanidade, como `accounts.google.com` e `login.microsoftonline.com`. A lista existe para isso. A V3 ficou: recupera quase todo o recall que a V1 perdia, mantém 29/30 na sanidade e continua sendo uma regra que se explica numa frase. O vazamento caiu de 3,1% para 0,90%. O phishing quase sempre usa subdomínios longos, com hífens ou números (`secure-login-8812.myhuaweicloud.com`), enquanto `mail.google.com` e `portal.unicamp.br` continuam liberados. A V2 e a V4 dependem da pontuação, e foi exatamente ela que errou as legítimas de sanidade.

### Resultado final, sem maquiagem

Teste agrupado por domínio, 435.795 linhas no total:

| Modelo | Acerto | Precisão | Recall | PR-AUC |
|---|---|---|---|---|
| Boosting, sem lista | 89,0% | 96,4% | 82,6% | 0,963 |
| Árvore de apoio | 84,2% | 91,0% | 78,3% | — |
| **Boosting + lista** | **88,7%** | **96,4%** | **82,0%** | 0,960 |

Por fonte: o feed atual tem recall de 85,4%; o PhiUSIIL 88,2% de acerto; a Tranco 94,2% de acerto.

Teste externo e sanidade, os mesmos para os três:

| Modelo | Acerto externo | Precisão | Recall | Sanidade legítima | Sanidade golpe |
|---|---|---|---|---|---|
| v0.2 (árvore) | 75,2% | 80,5% | 66,4% | 26/30 | 15/20 |
| v0.3 `--motor arvore` | 73,8% | 78,7% | 65,4% | 30/30 | 19/20 |
| **v0.3 boosting** | **82,5%** | **90,5%** | **72,5%** | 29/30 | 20/20 |

O erro de sanidade que sobrou é `signin.aws.amazon.com`: palavra-isca, marca e subdomínio, tudo num site real.

### Ressalvas

- O feed tem ruído: sites comprometidos (como `anuma.fr`) são legítimos no nome e phishing no conteúdo. Nenhum modelo léxico resolve isso.
- A Tranco 50 mil a 300 mil não é "legítima" com certeza, é só popular. Um pouco de lixo entra rotulado como legítimo.
- A lista de plataformas manual ainda foi montada olhando exemplos do PhiUSIIL (seção 4).
- O aumento ensina que `^logi` é comum em legítimas com subdomínio. O modelo compensa com outras colunas, mas o trecho aparece no `explicar` puxando para legítima.
- `bit.ly` e os outros encurtadores saem como phishing a 99,9%. É de propósito: o destino está escondido.

### v0.3.1: o golpe do "gov-br"

Na validação do notebook, `conta-gov-br-beneficio.online` saiu como **legítima** (56%). Os golpes que usam o nome do governo brasileiro passavam porque "gov.br" não era marca, e os n-gramas `conta` e `^gov` puxam para legítima (há muito `gov` real no treino). A v0.3.1 trata `govbr`, `inss`, `fgts`, `detran` e `receita` como marcas que só são oficiais sob `.gov.br`.

| Host | v0.3.0 | v0.3.1 |
|---|---|---|
| conta-gov-br-beneficio.online | legítima 56% | phishing 99% |
| gov-br-beneficio.online | legítima 80% | phishing 98% |
| inss-revisao.com | — | phishing 87% |
| www.gov.br, meu.inss.gov.br | legítima | legítima |

No teste geral e no externo, nada mudou além do ruído (externo 82,3% contra 82,5%), porque o PhiUSIIL e o feed têm poucos golpes desse tipo. É exatamente o caso em que uma regra escrita por quem conhece o golpe local vale mais do que mais dados.

## 7. O que ainda falta

- Avaliação temporal: treinar com o feed de um mês e testar no seguinte.
- Características que não são léxicas (idade do domínio, certificado), mantendo a regra de nunca acessar a URL de phishing.
- Calibrar a pontuação (isotônica) para ela virar probabilidade.
- Mais marcas regionais e palavras-isca em espanhol.
