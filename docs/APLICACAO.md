# Aplicação

Como usar um modelo treinado no dia a dia. Para treinar, veja [TREINAMENTO.md](TREINAMENTO.md).

## Classificar

```bash
anzol classificar --modelo modelos/anzol.joblib "https://conta-gov-br-beneficio.online/cpf" "https://www.gov.br/"
```

```text
[phishing    100%] https://conta-gov-br-beneficio.online/cpf
[legitima     54%] https://www.gov.br/
```

O modelo lembra se foi treinado com `--so-host` e aplica o mesmo tratamento sozinho. Não é preciso repetir a opção.

### Muitas URLs de uma vez

```bash
anzol classificar --modelo modelos/anzol.joblib --arquivo urls.txt --formato csv > resultado.csv
cat urls.txt | anzol classificar --modelo modelos/anzol.joblib --arquivo - --formato json
```

- `--arquivo`: uma URL por linha. Linhas vazias e linhas que começam com `#` são ignoradas. Use `-` para ler da entrada padrão.
- `--formato`: `tabela` (padrão, para leitura), `csv` (planilhas) ou `json` (integrações).

### Ler a confiança

A confiança é a proporção de exemplos de treino da classe vencedora na folha onde a URL caiu. Uma sugestão de uso:

| Classe | Confiança | Ação sugerida |
|---|---|---|
| phishing | ≥ 90% | Prioridade alta para análise ou bloqueio após confirmação |
| phishing | 70–89% | Fila de análise |
| qualquer | < 70% | Revisar manualmente: o modelo está em dúvida |
| legitima | ≥ 90% | Baixa prioridade, mas **não** é garantia de segurança |

Ajuste os limites com os seus próprios dados. O `www.gov.br` acima, com 54%, cai em "revisar": o modelo não tem certeza, e diz isso.

## Explicar uma decisão

```bash
anzol explicar --modelo modelos/anzol.joblib "https://www.itau.com.br/"
```

```text
https://www.itau.com.br/
  num_subdominios = 1 > 0.50  (níveis antes do domínio registrado (sem contar www))
  comprimento_host = 11 <= 21.50  (tamanho do domínio)
  num_digitos_host = 0 <= 0.50  (dígitos no domínio)
  comprimento_url = 11 <= 14.50  (tamanho total da URL)
  comprimento_url = 11 <= 11.50  (tamanho total da URL)
  entropia_host = 3.17 > 1.98  (aleatoriedade do domínio (DGA))
  => legitima (84%)
```

Com `--so-host`, os números se referem ao domínio já reduzido (`itau.com.br`).

Cada linha é uma pergunta que a árvore fez. Dá para copiar essa saída num relatório de incidente para justificar a triagem.

Para ver só os números extraídos, sem modelo: `anzol features URL`.

## Usar no Python

```python
from anzol.modelo import Anzol

modelo = Anzol.carregar("modelos/anzol.joblib")
modelo.classificar(["https://bit.ly/abc", "https://github.com/login"])
# [{'url': 'https://bit.ly/abc', 'classe': 'phishing', 'confianca': 1.0}, ...]
modelo.explicar("https://bit.ly/abc")  # lista de passos
modelo.metricas  # métricas do treino
```

## Integrações

- **Feeds OSINT:** extraia as URLs de um feed de phishing para um `.txt` e passe com `--arquivo`. O Anzol não acessa as URLs, então é seguro rodar sobre iscas ativas.
- **SIEM e e-mail:** exporte as URLs vistas, classifique em `--formato csv` e importe o resultado como enriquecimento.
- **Mac sem GPU:** treine no Colab, baixe o `.joblib` do Google Drive e rode `classificar` localmente. A inferência é instantânea.

## Limites

- Análise **léxica**: um domínio de golpe sem sinais no texto (por exemplo `itau-cliente.com.br`, registrado de verdade) pode passar.
- Não usa a Public Suffix List: em `itau.com.br`, o `.com.br` conta como um nível de subdomínio. Veja [COMO_FUNCIONA.md](COMO_FUNCIONA.md#limites-conhecidos).
- Não substitui reputação, idade do domínio, certificado ou análise do conteúdo da página.
- Só carregue arquivos `.joblib` de origem confiável (pickle).
