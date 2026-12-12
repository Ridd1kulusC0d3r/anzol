# Como funciona

## Fluxo

```text
URL ─► (opcional) reduzir ao domínio ─► lista Tranco libera? ─ sim ─► legitima (motivo: lista)
          --so-host                     anzol/lista.py
                                              │ não
                                              ▼
                         17 características ─► árvore de decisão ─► classe + confiança (motivo: arvore)
                         anzol/features.py     anzol/modelo.py        anzol explicar
```

1. **Extração** (`anzol/features.py`): com `--so-host`, a URL é antes reduzida ao domínio, sem o `www.` inicial. A URL é analisada como texto com `urllib.parse`, e o domínio registrável vem da **Public Suffix List** embutida no `tldextract` (`login.itau.com.br` → `itau.com.br`). Nenhuma requisição de rede é feita.
2. **Árvore de decisão** (`scikit-learn`, `DecisionTreeClassifier`): aprende uma sequência de perguntas do tipo "o domínio tem mais de 0,5 hífen?". Usa `class_weight="balanced"` para não favorecer a classe maior.
3. **Explicação**: `decision_path` devolve os nós visitados, e o Anzol traduz cada um numa frase.
4. **Lista** (`anzol/lista.py`, opcional): domínios do top 50 mil da Tranco são liberados, menos plataformas abertas, domínios abusados no treino e hosts vistos como phishing. Veja [TREINAMENTO.md](TREINAMENTO.md#6-a-lista-de-domínios-populares).

Árvores foram escolhidas porque as regras são **legíveis e auditáveis**. Modelos como florestas aleatórias ou redes neurais costumam acertar mais, mas não explicam a decisão.

## Características

| Nome | O que mede | Por que importa |
|---|---|---|
| `comprimento_url` | Tamanho total | Iscas costumam empilhar palavras e parâmetros |
| `comprimento_host` | Tamanho do domínio | Domínios de golpe são longos para imitar marcas |
| `num_subdominios` | Níveis antes do domínio registrado (pela Public Suffix List), sem contar `www` | `login.banco.com.golpe.xyz` esconde o domínio real à direita |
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
| `plataforma` | Host numa plataforma aberta (`github.io`, `wixsite.com`, `blogspot.*`, DNS dinâmico…) | O golpista hospeda de graça sob um nome que parece confiável |

As listas de TLDs, encurtadores, palavras-isca e plataformas ficam no topo de `anzol/features.py`. Edite-as para o seu contexto e retreine.

## Psicologia da isca

As características capturam truques de engenharia social que o golpista coloca no próprio endereço:

- **Autoridade:** o nome de um banco, do governo ou de uma marca de tecnologia (`gov-br`, `itau`, `microsoft`).
- **Urgência e medo:** `bloqueado`, `pendente`, `expirado`, `atualizar`.
- **Recompensa:** `premio`, `resgatar`, `liberado`, `beneficio`.
- **Familiaridade visual:** o domínio verdadeiro aparece à esquerda (`www.google.com@…`, `login.itau.com.br.session-renew.xyz`), onde o olho para de ler.
- **Confiança emprestada:** a isca mora numa marca que a vítima conhece (`docs.google.com/forms`, `*.sharepoint.com`, redirecionamento de `accounts.google.com`). Por isso a lista nunca libera plataformas nem hosts já abusados.

O Anzol conta alguns desses sinais (palavras-isca, hífens, subdomínios, `@`). Na investigação, use `explicar` para mostrar à vítima ou ao time **qual truque** a URL usava.

## Limites conhecidos

- **A lista libera domínios, não páginas.** Redirecionamentos abertos, contas comprometidas e plataformas ainda não catalogadas num domínio popular passam. No teste, 0,65% do phishing passou por ela.
- **Viés do PhiUSIIL.** Quase nenhuma legítima tem subdomínio, então a árvore sozinha desconfia de `login.`/`accounts.`. A lista compensa só para domínios populares: um banco pequeno com `internetbanking.` fora do top 50 mil ainda pode ser marcado. Ver [EXPERIMENTOS.md](EXPERIMENTOS.md).
- **Análise só léxica.** Não vê idade do domínio, reputação, certificado nem o conteúdo da página.
- **Homógrafos sem punycode** (Unicode exibido diretamente) não são detectados.
- **Palavras-isca em português e inglês.** Outras línguas precisam ser adicionadas.
- **A confiança não é uma probabilidade calibrada.** É a proporção de exemplos de treino na folha da árvore.
