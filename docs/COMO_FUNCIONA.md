# Como funciona

## Fluxo

```text
URL ─► (opcional) reduzir ao domínio ─► lista Tranco libera? ─ sim ─► legitima (motivo: lista)
          --so-host                     anzol/lista.py
                                              │ não
                                              ▼
   22 características léxicas ─┐
   anzol/features.py           ├─► gradient boosting ─► phishing / legitima (motivo: boosting)
   naturalidade + risco do TLD ┤   anzol/modelo.py
   anzol/contexto.py           │
   pontuação de n-gramas ──────┘   árvore de apoio ─► regras para o explicar
```

1. **Extração** (`anzol/features.py`): com `--so-host`, a URL é antes reduzida ao domínio, sem o `www.` inicial. A URL é analisada como texto com `urllib.parse`, e o domínio registrável vem da **Public Suffix List** embutida no `tldextract` (`login.itau.com.br` → `itau.com.br`). Nenhuma requisição de rede é feita.
2. **Contexto** (`anzol/contexto.py`): duas colunas aprendidas no treino. A **naturalidade** é a probabilidade média de cada trio de letras do nome, num modelo treinado com nomes de sites populares (Tranco top 50 mil). O **risco do TLD** é a fração de phishing de cada TLD no treino, suavizada para TLDs raros.
3. **N-gramas** (TF-IDF de 2 a 5 caracteres + regressão logística): aprendem pedaços de texto típicos de golpe (`atualiz`, `paypa`, `.top`) sem lista manual. A pontuação entra no boosting como mais uma coluna.
4. **Gradient boosting** (`HistGradientBoostingClassifier`): combina tudo e decide.
5. **Árvore de apoio** (`DecisionTreeClassifier`, profundidade 6): treinada nas mesmas colunas, sem os n-gramas. Não decide; dá um caminho de regras legível para o `explicar` e diz se concorda com o boosting. Com `--motor arvore`, ela é quem decide.
6. **Lista** (`anzol/lista.py`, opcional): libera domínios do top 50 mil da Tranco e um subdomínio curto e limpo, menos plataformas abertas, encurtadores, domínios abusados no treino e hosts vistos como phishing. Veja [TREINAMENTO.md](TREINAMENTO.md#7-a-lista-de-domínios-populares).

**Por que dois modelos?** O boosting acerta uns 5 pontos a mais que a árvore e erra bem menos em golpes novos (ver [EXPERIMENTOS.md](EXPERIMENTOS.md)). Só que ninguém lê 300 árvores. O Anzol mantém a explicação útil juntando três visões: trechos (o que os n-gramas viram), sinais (regras de engenharia social escritas à mão) e a árvore de apoio.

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
| `marca_imitada` | Nome de marca no host sem ser o nome registrado (`itau-atualiza.top`). `gov-br`, `inss`, `fgts` e `detran` só são oficiais sob `.gov.br` | Autoridade emprestada: o golpe mais comum |
| `marca_typo` | Nome registrado a 1 letra de uma marca (2 para nomes longos): `paypa1`, `nubamk` | Typosquatting: o olho lê a marca certa |
| `comprimento_sld` | Tamanho do nome registrado, sem sufixo | Nomes longos para caber palavras-isca |
| `vogais_sld` | Proporção de vogais no nome | Nomes gerados têm poucas vogais (`x7k2qz9wpl3m`) |
| `consoantes_seguidas` | Maior sequência de consoantes | Idem |
| `naturalidade` | Probabilidade do nome num modelo de nomes legítimos | Nomes humanos x nomes gerados por algoritmo |
| `tld_risco` | Fração de phishing do TLD no treino | Aprende o que `tld_suspeito` adivinha, com números |
| `ngramas` | Pontuação dos trechos de texto (só no boosting) | Padrões que nenhuma regra manual cobre |

As listas de TLDs, encurtadores, palavras-isca, marcas e plataformas ficam no topo de `anzol/features.py`. Edite-as para o seu contexto e retreine.

## Psicologia da isca

As características capturam truques de engenharia social que o golpista coloca no próprio endereço:

- **Autoridade:** o nome de um banco, do governo ou de uma marca de tecnologia (`gov-br`, `itau`, `microsoft`). É o sinal `marca_imitada`.
- **Familiaridade e pressa:** a vítima lê rápido e reconhece a forma da palavra, não cada letra. `paypa1`, `nubamk` e `itauu` exploram isso (`marca_typo`).
- **Urgência e medo:** `bloqueado`, `pendente`, `expirado`, `atualizar`.
- **Recompensa:** `premio`, `resgatar`, `liberado`, `beneficio`.
- **Familiaridade visual:** o domínio verdadeiro aparece à esquerda (`www.google.com@…`, `login.itau.com.br.session-renew.xyz`), onde o olho para de ler.
- **Confiança emprestada:** a isca mora numa marca que a vítima conhece (`docs.google.com/forms`, `*.sharepoint.com`, redirecionamento de `accounts.google.com`). Por isso a lista nunca libera plataformas nem hosts já abusados.

O `explicar` traduz esses sinais em frases ("usa a marca itau fora do domínio oficial (autoridade emprestada)"). Na investigação, use-as para mostrar à vítima ou ao time **qual truque** a URL usava. Isso ajuda a vítima a reconhecer o próximo golpe sem culpa: o endereço foi feito para enganar.

## Limites conhecidos

- **Domínio comum, sem subdomínio e sem marca.** É o caso mais difícil: um site comprometido (`anuma.fr`) ou um domínio registrado com nome normal. No teste externo, esse pedaço é onde quase todo o phishing que passa está.
- **A lista libera domínios, não páginas.** Redirecionamentos abertos, contas comprometidas e plataformas ainda não catalogadas num domínio popular passam. No teste, 0,9% do phishing passou por ela.
- **Encurtadores** sempre saem como phishing: o destino está escondido. Expanda o link antes de decidir.
- **Dados de 2022 e de hoje.** O feed muda todo dia; refaça `anzol dados mistura` e retreine com frequência.
- **Análise só léxica.** Não vê idade do domínio, reputação, certificado nem o conteúdo da página.
- **Homógrafos sem punycode** (Unicode exibido diretamente) não são detectados.
- **Palavras-isca e marcas** em português e inglês, com marcas globais e brasileiras. Outras línguas e marcas precisam ser adicionadas.
- **A pontuação não é uma probabilidade calibrada.** Use-a para ordenar a fila.
