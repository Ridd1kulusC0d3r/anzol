# Como funciona

## Fluxo

```text
URL ─► (opcional) reduzir ao domínio ─► 16 características numéricas ─► árvore de decisão ─► classe + confiança
                 --so-host                anzol/features.py               anzol/modelo.py      anzol explicar
```

1. **Extração** (`anzol/features.py`): só biblioteca padrão. Com `--so-host`, a URL é antes reduzida ao domínio, sem o `www.` inicial. A URL é analisada como texto com `urllib.parse`. Nenhuma requisição de rede é feita.
2. **Árvore de decisão** (`scikit-learn`, `DecisionTreeClassifier`): aprende uma sequência de perguntas do tipo "o domínio tem mais de 0,5 hífen?". Usa `class_weight="balanced"` para não favorecer a classe maior.
3. **Explicação**: `decision_path` devolve os nós visitados, e o Anzol traduz cada um numa frase.

Árvores foram escolhidas porque as regras são **legíveis e auditáveis**. Modelos como florestas aleatórias ou redes neurais costumam acertar mais, mas não explicam a decisão.

## Características

| Nome | O que mede | Por que importa |
|---|---|---|
| `comprimento_url` | Tamanho total | Iscas costumam empilhar palavras e parâmetros |
| `comprimento_host` | Tamanho do domínio | Domínios de golpe são longos para imitar marcas |
| `num_subdominios` | Níveis antes do domínio registrado, sem contar `www` | `login.banco.com.golpe.xyz` esconde o domínio real à direita |
| `num_hifens_host` | Hífens no domínio | `banco-seguranca-atualizar` é um padrão clássico |
| `num_digitos_host` | Dígitos no domínio | Domínios gerados ou trocas como `paypa1` |
| `entropia_host` | Aleatoriedade (Shannon) | Domínios gerados por algoritmo (DGA) |
| `tem_ip` | IP no lugar do domínio | Infraestrutura descartável |
| `tem_arroba` | `@` na URL | `https://banco.com@golpe.xyz` leva a `golpe.xyz` |
| `usa_https` | Esquema HTTPS | Hoje fraco: a maioria do phishing usa HTTPS |
| `tem_porta` | Porta explícita | Servidores improvisados (`:8080`) |
| `tld_suspeito` | TLD barato frequente em campanhas | `.xyz`, `.top`, `.online`… (heurística, não lista de bloqueio) |
| `encurtador` | bit.ly, tinyurl… | Esconde o destino |
| `palavras_isca` | login, senha, verify, conta, token… | Engenharia social no próprio endereço |
| `comprimento_caminho` | Tamanho do caminho | Kits de phishing usam caminhos profundos |
| `num_parametros` | Parâmetros na query | Rastreamento da vítima |
| `punycode` | `xn--` no domínio | Possível homógrafo (`pаypal` com "а" cirílico) |

As listas de TLDs, encurtadores e palavras-isca ficam no topo de `anzol/features.py`. Edite-as para o seu contexto e retreine.

## Psicologia da isca

As características capturam truques de engenharia social que o golpista coloca no próprio endereço:

- **Autoridade:** o nome de um banco, do governo ou de uma marca de tecnologia (`gov-br`, `itau`, `microsoft`).
- **Urgência e medo:** `bloqueado`, `pendente`, `expirado`, `atualizar`.
- **Recompensa:** `premio`, `resgatar`, `liberado`, `beneficio`.
- **Familiaridade visual:** o domínio verdadeiro aparece à esquerda (`www.google.com@…`, `login.itau.com.br.session-renew.xyz`), onde o olho para de ler.

O Anzol conta alguns desses sinais (palavras-isca, hífens, subdomínios, `@`). Na investigação, use `explicar` para mostrar à vítima ou ao time **qual truque** a URL usava.

## Limites conhecidos

- **Sem Public Suffix List.** `num_subdominios` conta `itau.com.br` como 1, porque não sabe que `.com.br` é um sufixo único. O efeito afeta igualmente legítimas e phishing do mesmo país, mas pode enviesar datasets que misturam países.
- **Análise só léxica.** Não vê idade do domínio, reputação, certificado nem o conteúdo da página.
- **Homógrafos sem punycode** (Unicode exibido diretamente) não são detectados.
- **Palavras-isca em português e inglês.** Outras línguas precisam ser adicionadas.
- **A confiança não é uma probabilidade calibrada.** É a proporção de exemplos de treino na folha da árvore.
