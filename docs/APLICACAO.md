# Aplicação

Como usar um modelo treinado no dia a dia. Para treinar, veja [TREINAMENTO.md](TREINAMENTO.md).

## Classificar

```bash
anzol classificar --modelo modelos/anzol.joblib "https://conta-gov-br-beneficio.online/cpf" "https://www.gov.br/" \
  "https://www.itau.com.br/" "https://golpe.github.io/itau" "https://login.itau.com.br.session-renew.xyz/"
```

```text
[phishing     97% boosting] https://conta-gov-br-beneficio.online/cpf
[legitima     89% boosting] https://www.gov.br/
[legitima    100% lista ] https://www.itau.com.br/
[phishing    100% boosting] https://golpe.github.io/itau
[phishing    100% boosting] https://login.itau.com.br.session-renew.xyz/
```

O modelo guarda tudo o que precisa (modo `--so-host`, contexto, n-gramas, lista). Não é preciso repetir as opções do treino.

A terceira coluna é o **motivo**:

- `boosting`: decidiu o modelo principal. Use `explicar` para ver por quê.
- `arvore`: decidiu a árvore, em modelos treinados com `--motor arvore`.
- `lista`: o domínio está entre os mais visitados da Tranco, com no máximo um subdomínio curto e limpo, fora de plataformas abertas e sem abuso visto no treino. A lista **só libera**: nunca marca nada como phishing. `www.gov.br` não entra porque `gov.br` é um sufixo público; a lista trata cada órgão (`acesso.gov.br`, `caixa.gov.br`) como um domínio próprio.

### Muitas URLs de uma vez

```bash
anzol classificar --modelo modelos/anzol.joblib --arquivo urls.txt --formato csv > resultado.csv
cat urls.txt | anzol classificar --modelo modelos/anzol.joblib --arquivo - --formato json
```

- `--arquivo`: uma URL por linha. Linhas vazias e linhas que começam com `#` são ignoradas. Use `-` para ler da entrada padrão.
- `--formato`: `tabela` (padrão, para leitura), `csv` (planilhas) ou `json` (integrações).

### Ler a confiança

No boosting, a confiança é a pontuação do modelo para a classe escolhida (o limiar é 50%). Na árvore, é a proporção de exemplos de treino da classe vencedora na folha. Com motivo `lista`, é sempre 100% e **não** é uma probabilidade. Uma sugestão de uso:

| Classe | Confiança | Ação sugerida |
|---|---|---|
| phishing | ≥ 90% | Prioridade alta para análise ou bloqueio após confirmação |
| phishing | 70–89% | Fila de análise |
| qualquer | < 70% | Revisar manualmente: o modelo está em dúvida |
| legitima | ≥ 90% | Baixa prioridade, mas **não** é garantia de segurança |
| legitima (lista) | 100% | Baixa prioridade. Ainda vale olhar o caminho: domínios populares têm redirecionamentos abertos |

Ajuste os limites com os seus próprios dados. **Encurtadores** (`bit.ly`, `t.ly`…) saem sempre como phishing de alta pontuação: o destino está escondido, então o certo é expandir o link antes de decidir.

## Explicar uma decisão

```bash
anzol explicar --modelo modelos/anzol.joblib "https://login.itau.com.br.session-renew.xyz/"
```

```text
https://login.itau.com.br.session-renew.xyz/
  pontuação de phishing (boosting): 100%  [limiar 50%]
  trechos que mais pesaram: "^logi" -0.71  "ogin." -0.56  "^log" -0.50  "gin." -0.43  "itau" +0.31
  sinais: usa a marca itau fora do domínio oficial (autoridade emprestada); TLD .xyz: 79% de phishing no treino;
          4 níveis de subdomínio: o domínio real fica escondido à direita; palavras-isca no endereço (login, conta, verify...)
  árvore de apoio: entropia_host = 4.048 > 3.64  (aleatoriedade do domínio (DGA))
  árvore de apoio: comprimento_sld = 13 <= 13.50  (tamanho do nome registrado (sem sufixo))
  ...
  árvore de apoio: phishing (98%), concorda com boosting
  => phishing (100%, motivo: boosting)
```

Como ler cada parte:

| Linha | O que é | Cuidado |
|---|---|---|
| **pontuação** | Probabilidade de phishing dada pelo boosting | Não é calibrada; use como ordem de prioridade |
| **trechos** | Pedaços do endereço (n-gramas, `^` = começo, `$` = fim) que mais empurraram para phishing (+) ou legítima (−) | Mostram só a parte de n-gramas. Acima, `^login.` puxa para legítima porque o aumento de dados ensinou que `login.` é comum em sites reais; o resto do modelo compensou |
| **sinais** | Truques de engenharia social, em linguagem de gente | São o que vai no relatório para a vítima ou o time |
| **árvore de apoio** | Caminho de regras legíveis e se ela concorda com o boosting | Acerta uns 5 pontos a menos. Se **discorda**, revise à mão |
| **=>** | Decisão final e motivo | |

Para ver só os números extraídos, sem modelo: `anzol features URL`.

## Usar no Python

```python
from anzol.modelo import Anzol

modelo = Anzol.carregar("modelos/anzol.joblib")
modelo.classificar(["https://paypa1.com/signin", "https://github.com/login"])
# [{'url': 'https://paypa1.com/signin', 'classe': 'phishing', 'confianca': 0.75, 'motivo': 'boosting'},
#  {'url': 'https://github.com/login', 'classe': 'legitima', 'confianca': 1.0, 'motivo': 'lista'}]
modelo.classificar(["https://github.com/login"], sem_lista=True)  # ignora a lista
modelo.sinais("https://paypa1.com/signin")  # ["'paypa1' está a poucas letras de 'paypal' (typosquatting)"]
modelo.trechos("https://paypa1.com/signin")  # [('payp', 0.78), ('paypa', 0.75), ...]
modelo.explicar("https://paypa1.com/signin")  # lista de passos
modelo.metricas  # métricas do treino, por fonte inclusive
```

## Integrações

- **Feeds OSINT:** extraia as URLs de um feed de phishing para um `.txt` e passe com `--arquivo`. O Anzol não acessa as URLs, então é seguro rodar sobre iscas ativas.
- **SIEM e e-mail:** exporte as URLs vistas, classifique em `--formato csv` e importe o resultado como enriquecimento. Os `sinais` cabem direto num ticket.
- **Mac sem GPU:** treine no Colab, baixe o `.joblib` do Google Drive e rode `classificar` localmente, **com a mesma versão do scikit-learn**. A inferência leva milissegundos por URL.

## Limites

- Análise **léxica**: um site legítimo comprometido (`anuma.fr`, que estava no feed de phishing) ou um domínio de golpe sem sinais no nome passa como legítimo.
- A lista libera o **domínio**, não a página: um redirecionamento aberto num site popular passa. Veja [COMO_FUNCIONA.md](COMO_FUNCIONA.md#limites-conhecidos).
- Modelos da v0.1 e da v0.2 não abrem na v0.3. Retreine.
- Não substitui reputação, idade do domínio, certificado ou análise do conteúdo da página.
- Só carregue arquivos `.joblib` de origem confiável (pickle).
