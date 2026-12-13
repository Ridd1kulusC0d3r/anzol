# Treinamento

Este guia vai dos dados ao modelo salvo. Para aplicar um modelo pronto, veja [APLICACAO.md](APLICACAO.md).

## 1. Instalar

```bash
git clone https://github.com/Ridd1kulusC0d3r/anzol.git
cd anzol
python -m pip install -e .
```

No Colab, o [notebook](https://colab.research.google.com/github/Ridd1kulusC0d3r/anzol/blob/main/notebooks/Anzol_Colab.ipynb) faz isso na primeira célula. Não precisa de GPU. O modelo completo treina em uns 3 minutos no Colab. Num notebook antigo de 2 núcleos (como um MacBook Air 2015), conte 10 a 15 minutos.

## 2. Preparar os dados

O Anzol treina a partir de um CSV:

```csv
url,rotulo,fonte
https://www.gov.br/,legitima,minha_coleta
https://conta-gov-br-beneficio.online/cpf,phishing,minha_coleta
```

- `url`: o endereço como foi visto. Com ou sem `http://`.
- `rotulo`: `phishing`/`legitima` libera o motor boosting e a lista. Outros rótulos (`alto`, `baixo`, `revisar`) funcionam com `--motor arvore`.
- `fonte` (opcional): de onde veio a linha. O relatório mostra as métricas de cada fonte separadamente.
- Linhas com `url` ou `rotulo` vazios são ignoradas.

### O conjunto recomendado: `anzol dados mistura`

```bash
anzol dados mistura          # grava data/treino.csv (e baixa o que faltar em data/)
```

| Fonte | Linhas | O que traz | O que falta nela |
|---|---:|---|---|
| `phiusiil` ([UCI #967](https://archive.ics.uci.edu/dataset/967), CC BY 4.0) | 235.795 | URLs rotuladas, legítimas e phishing | É de 2022; legítimas quase sem subdomínio |
| `feed` ([Phishing.Database](https://github.com/mitchellkrogza/Phishing.Database), MIT) | 100.000 | Domínios de phishing **ativos hoje** | Só domínios, sem caminho |
| `tranco` ([tranco-list.eu](https://tranco-list.eu/)) | 100.000 | Sites legítimos comuns (posições 50 mil a 300 mil) | Só domínios registráveis |

As legítimas da Tranco começam **depois** das 50 mil primeiras de propósito: as 50 mil primeiras alimentam a lista e o modelo de naturalidade, e entrar no treino daria a resposta ao modelo. Hosts repetidos entre fontes e domínios da Tranco que aparecem no feed ficam de fora.

Como `feed` e `tranco` só têm domínios, **treine com `--so-host`**. Sem ele, o modelo aprenderia "tem caminho = PhiUSIIL", e o `treinar` recusa.

### Boas práticas para rotular

- **Equilibre as classes.** Proporções muito distantes (1 phishing para 100 legítimas) distorcem o resultado.
- **Colete as duas classes do mesmo jeito.** Se o phishing vem de um feed com URLs completas e as legítimas de uma lista de domínios, o modelo aprende a diferença de *formato*, não de *intenção*. É a armadilha da seção 6.
- **Remova duplicatas** e URLs que aparecem com rótulos diferentes.
- **Guarde a data da coleta.** Campanhas mudam: refaça a mistura de tempos em tempos.

## 3. Treinar

```bash
anzol treinar --csv data/treino.csv --so-host --lista data/tranco.csv \
  --saida modelos/anzol.joblib --metricas modelos/metricas.json
```

| Opção | Padrão | Para que serve |
|---|---|---|
| `--csv` | `data/exemplo.csv` | Dados de treino |
| `--saida` | `modelos/anzol.joblib` | Onde salvar o modelo |
| `--motor` | `auto` | `auto`: boosting com `phishing`/`legitima` e 1.000+ linhas, senão árvore. `boosting` ou `arvore` forçam |
| `--so-host` | desligado | Usa só o domínio. **Obrigatório com a mistura** e recomendado para dados reais |
| `--profundidade` | `6` | Altura da árvore (o motor `arvore` ou a árvore de apoio do boosting) |
| `--aumento` | `0,3` com `--so-host` | Fração dos domínios legítimos do treino copiados com subdomínios comuns. `0` desliga |
| `--lista` | — | CSV da Tranco. Soma a lista de domínios populares (seção 7) |
| `--lista-top` | `50000` | Quantos domínios da Tranco entram na lista e no modelo de naturalidade |
| `--lista-abusos` | `10` | Subdomínios de phishing no treino para um domínio virar "plataforma" e sair da lista |
| `--metricas` | — | Grava as métricas em JSON para comparar versões |

### Como o treino evita se enganar

- **Divisão por domínio registrável.** 25% dos domínios vão para o teste, com tudo o que está debaixo deles. Se `golpe.pages.dev` caiu no teste, nenhum host de `pages.dev` está no treino. O teste mede domínios **novos**, não outro subdomínio de um golpe já visto. Abaixo de 1.000 linhas, a divisão volta a ser a estratificada comum.
- **Contexto aprendido só no treino.** O risco de cada TLD e o modelo de naturalidade são calculados no treino. Nas próprias linhas de treino, cada valor é calculado **deixando a linha de fora** (leave-one-out). Sem isso, cada nome legítimo pareceria natural só por ter ajudado a montar o modelo, e o modelo confiaria numa vantagem que nomes novos não têm.
- **N-gramas fora da dobra.** A pontuação de n-gramas que entra no boosting é calculada com validação cruzada em 5 dobras: o boosting nunca vê uma pontuação que já conhecia a própria linha.

## 4. Ler o resultado

```text
Motor: boosting | modo: só domínio (--so-host) | árvore com profundidade 6
Amostras: 435,795 (treino 308,928 + 51,933 de aumento, teste 126,867; divisão por domínio registrável)
Naturalidade aprendida de: Tranco top 50,000

boosting (sem lista)     acurácia 89.0% | precisão 96.4% | recall 82.6% | PR-AUC 0.963
árvore de apoio          acurácia 84.2% | precisão 91.0% | recall 78.3%
boosting + lista         acurácia 88.7% | precisão 96.4% | recall 82.0% | PR-AUC 0.960
Lista Tranco (top 50,000): 49,766 domínios liberados, 484 plataformas aprendidas, 865 hosts abusados guardados
No teste: 2688 URLs liberadas pela lista; phishing liberado por engano: 613 (0.90% do phishing)

Por fonte (decisão final):
  feed (30,903)          acurácia 85.4% | precisão 100.0% | recall 85.4%
  phiusiil (70,809)      acurácia 88.2% | precisão 97.9% | recall 79.3%
  tranco (25,155)        acurácia 94.2% | precisão 0.0% | recall 0.0%
```

- **precisão (phishing)**: quando o Anzol acusa, acerta 96% das vezes.
- **recall (phishing)**: dos golpes reais, pegou 82%. Os outros 18% **passaram**. É o número mais importante para segurança.
- **PR-AUC**: qualidade da pontuação independente do limiar (1,0 é perfeito).
- **Por fonte**: `feed` e `tranco` só têm uma classe cada, então ali a acurácia é o recall (feed) ou a taxa de acerto das legítimas (tranco). A precisão 0% de `tranco` só quer dizer que não há phishing nessa fonte.
- **Phishing liberado por engano**: quanto do phishing a lista deixou passar. É o custo da lista; acompanhe a cada versão.
- **Árvore de apoio**: se ficar muito atrás do boosting, as explicações dela ficam menos fiéis.

## 5. Motores e aumento de dados

| Motor | Acurácia no teste | Explicação | Quando usar |
|---|---:|---|---|
| `boosting` | 88,7% | Trechos que pesaram, sinais de isca e árvore de apoio | Padrão para phishing/legítima |
| `arvore` | 84,0% | Caminho exato de regras | Auditoria, relatórios, rótulos próprios, poucos dados |

O **aumento de dados** copia 30% dos domínios legítimos do treino com prefixos comuns (`login.`, `portal.`, `cliente.`, `www2.`…). Sem ele, o modelo aprende o viés do PhiUSIIL, "subdomínio = golpe", e condena `login.microsoftonline.com` ou `portal.unicamp.br`. Os prefixos estão em `PREFIXOS_AUMENTO`, em `anzol/modelo.py`.

## 6. A armadilha do atalho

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
4. **Procure o viés que sobrou.** Com `--so-host`, o próximo atalho é "tem subdomínio = phishing". O aumento de dados (seção 5) e a lista (seção 7) tratam dele.
5. **Teste fora da distribuição.** Acurácia num pedaço do mesmo dataset mede pouco. O Anzol separa por domínio e mostra métricas por fonte; [EXPERIMENTOS.md](EXPERIMENTOS.md) usa também um conjunto externo.
6. **Desconfie de acurácia perto de 100%** em problemas difíceis.

## 7. A lista de domínios populares

Mesmo com o aumento, um modelo léxico nunca tem certeza sobre `appleid.apple.com` ou `web.whatsapp.com`. `--lista data/tranco.csv` resolve isso com uma regra que **só libera**:

```text
host em plataforma aberta (curada) ou encurtador?       sim -> decide o modelo
host já visto como phishing no TREINO?                  sim -> decide o modelo
domínio registrável é plataforma aprendida?             sim -> decide o modelo
mais de um nível de subdomínio, ou nível "sujo"?        sim -> decide o modelo
domínio registrável está no top N da Tranco?            sim -> legitima (motivo: lista)
                                                        não -> decide o modelo
```

- **Plataforma curada:** `PLATAFORMAS` em `anzol/features.py` (`github.io`, `wixsite.com`, `sharepoint.com`, `docs.google.com`, DNS dinâmico, `blogspot.*`…). Qualquer pessoa publica ali.
- **Plataforma aprendida:** domínio registrável com `--lista-abusos` (10) ou mais subdomínios **diferentes** rotulados como phishing no treino.
- **Host abusado:** o host exato apareceu como phishing no treino. Exemplo real: `accounts.google.com` aparece 7 vezes no PhiUSIIL como isca, porque o golpe usa o **redirecionamento** `servicelogin?...&continue=` do Google.
- **Subdomínio limpo:** só o próprio domínio ou **um** nível curto de letras (com no máximo um dígito no fim): `login.`, `internetbanking.`, `www2.`. Na v0.3, com o teste separado por domínio, as plataformas que ninguém catalogou (`infura-ipfs.io`, `filesusr.com`, `beget.tech`) fizeram a lista liberar 3,1% do phishing. Quase todo esse phishing usa subdomínios aleatórios ou fundos. Com esta trava, o vazamento caiu para 0,9%, e a acurácia ficou a 0,3 ponto da do modelo sem lista.
- Tudo é calculado **só com o treino**.

Como o top e o limiar de abusos foram escolhidos (v0.2: só PhiUSIIL e árvore, teste de 58.949 URLs):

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

## 8. Guardar e versionar o modelo

- O `.joblib` (cerca de 5 MB, comprimido) guarda o motor, a árvore, o boosting, os n-gramas, o contexto (naturalidade e risco dos TLDs), a lista, as métricas, a data e as versões do Anzol e do scikit-learn.
- **Modelos da v0.1 e da v0.2 não abrem na v0.3**: as características mudaram. Retreine.
- **Treine no mesmo ambiente em que vai aplicar.** Um modelo salvo numa versão do scikit-learn pode falhar em outra; o Anzol avisa quando as versões diferem.
- `modelos/` está no `.gitignore`. No Colab, a célula D copia o modelo para o seu Google Drive.
- **Segurança:** joblib usa pickle, que executa código ao carregar. Só abra modelos que você treinou ou de origem confiável.

## 9. Retreinar

O golpe muda rápido. Refaça `anzol dados mistura` (baixa um feed novo) e retreine **todo mês**. Compare o `recall` da fonte `feed` entre versões: se cair, as campanhas mudaram de forma.
