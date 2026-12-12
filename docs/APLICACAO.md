# Aplicação

Como usar um modelo treinado no dia a dia. Para treinar, veja [TREINAMENTO.md](TREINAMENTO.md).

## Classificar

```bash
anzol classificar --modelo modelos/anzol.joblib "https://conta-gov-br-beneficio.online/cpf" "https://www.gov.br/" \
  "https://www.itau.com.br/" "https://golpe.github.io/itau"
```

```text
[phishing    100% arvore] https://conta-gov-br-beneficio.online/cpf
[legitima     75% arvore] https://www.gov.br/
[legitima    100% lista ] https://www.itau.com.br/
[phishing    100% arvore] https://golpe.github.io/itau
```

O modelo lembra se foi treinado com `--so-host` e guarda a lista Tranco. Não é preciso repetir as opções.

A terceira coluna é o **motivo**:

- `arvore`: decidiu a árvore, com as regras aprendidas. Use `explicar` para ver o caminho.
- `lista`: o domínio está entre os mais visitados da Tranco, fora de plataformas abertas e sem abuso visto no treino. A lista **só libera**: nunca marca nada como phishing. `www.gov.br` não entra porque `gov.br` é um sufixo público, e a lista trata cada órgão (`acesso.gov.br`, `caixa.gov.br`) como um domínio próprio.

### Muitas URLs de uma vez

```bash
anzol classificar --modelo modelos/anzol.joblib --arquivo urls.txt --formato csv > resultado.csv
cat urls.txt | anzol classificar --modelo modelos/anzol.joblib --arquivo - --formato json
```

- `--arquivo`: uma URL por linha. Linhas vazias e linhas que começam com `#` são ignoradas. Use `-` para ler da entrada padrão.
- `--formato`: `tabela` (padrão, para leitura), `csv` (planilhas) ou `json` (integrações).

### Ler a confiança

Com motivo `arvore`, a confiança é a proporção de exemplos de treino da classe vencedora na folha onde a URL caiu. Com motivo `lista`, é sempre 100% e **não** é uma probabilidade. Uma sugestão de uso:

| Classe | Confiança | Ação sugerida |
|---|---|---|
| phishing | ≥ 90% | Prioridade alta para análise ou bloqueio após confirmação |
| phishing | 70–89% | Fila de análise |
| qualquer | < 70% | Revisar manualmente: o modelo está em dúvida |
| legitima | ≥ 90% | Baixa prioridade, mas **não** é garantia de segurança |
| legitima (lista) | 100% | Baixa prioridade. Ainda vale olhar o caminho: domínios populares têm redirecionamentos abertos |

Ajuste os limites com os seus próprios dados.

## Explicar uma decisão

```bash
anzol explicar --modelo modelos/anzol.joblib "https://login.itau.com.br.session-renew.xyz/" "https://accounts.google.com/"
```

```text
https://login.itau.com.br.session-renew.xyz/
  num_subdominios = 4 > 0.50  (níveis antes do domínio registrado (sem contar www))
  entropia_host = 4.048 > 3.29  (aleatoriedade do domínio (DGA))
  comprimento_host = 35 > 21.50  (tamanho do domínio)
  num_digitos_host = 0 <= 0.50  (dígitos no domínio)
  plataforma = 0 <= 0.50  (hospedado em plataforma aberta (github.io, wixsite...))
  comprimento_host = 35 > 25.50  (tamanho do domínio)
  => árvore: phishing (98%)

https://accounts.google.com/
  num_subdominios = 1 > 0.50  (níveis antes do domínio registrado (sem contar www))
  ...
  => árvore: phishing (78%)
```

Com `--so-host`, os números se referem ao domínio já reduzido. `num_subdominios = 4` mostra o truque da primeira URL: `login.itau.com.br` é só a parte da esquerda de `session-renew.xyz`.

`accounts.google.com` não passa pela lista porque o PhiUSIIL traz esse host como isca: o golpe usa o redirecionamento do login do Google (`continue=`) para mandar a vítima a outro site. Quando a lista libera uma URL, `explicar` termina com uma linha `=> lista: ...`.

Cada linha é uma pergunta que a árvore fez. Dá para copiar essa saída num relatório de incidente para justificar a triagem.

Para ver só os números extraídos, sem modelo: `anzol features URL`.

## Usar no Python

```python
from anzol.modelo import Anzol

modelo = Anzol.carregar("modelos/anzol.joblib")
modelo.classificar(["https://bit.ly/abc", "https://github.com/login"])
# [{'url': 'https://bit.ly/abc', 'classe': 'phishing', 'confianca': 1.0, 'motivo': 'arvore'},
#  {'url': 'https://github.com/login', 'classe': 'legitima', 'confianca': 1.0, 'motivo': 'lista'}]
modelo.classificar(["https://github.com/login"], so_arvore=True)  # ignora a lista
modelo.explicar("https://bit.ly/abc")  # lista de passos
modelo.metricas  # métricas do treino
```

## Integrações

- **Feeds OSINT:** extraia as URLs de um feed de phishing para um `.txt` e passe com `--arquivo`. O Anzol não acessa as URLs, então é seguro rodar sobre iscas ativas.
- **SIEM e e-mail:** exporte as URLs vistas, classifique em `--formato csv` e importe o resultado como enriquecimento.
- **Mac sem GPU:** treine no Colab, baixe o `.joblib` do Google Drive e rode `classificar` localmente. A inferência é instantânea.

## Limites

- Análise **léxica**: um domínio de golpe sem sinais no texto (por exemplo `itau-cliente.com.br`, registrado de verdade) pode passar.
- A lista libera o **domínio**, não a página: um redirecionamento aberto ou um site popular comprometido passa. Veja [COMO_FUNCIONA.md](COMO_FUNCIONA.md#limites-conhecidos).
- Modelos salvos pela v0.1 continuam funcionando, sem lista. Retreine para ganhar as melhorias da v0.2.
- Não substitui reputação, idade do domínio, certificado ou análise do conteúdo da página.
- Só carregue arquivos `.joblib` de origem confiável (pickle).
