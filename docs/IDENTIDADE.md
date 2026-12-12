# Identidade visual

O Anzol segue a identidade do [LLmInjection](https://github.com/Ridd1kulusC0d3r/LLmInjection): papel, tinta e **uma única cor de sinal**. A cor de sinal marca só o que é suspeito ou exige atenção.

## Cores

| Token | Claro | Escuro | Uso |
|---|---|---|---|
| `--paper` | `#f3f0e8` | `#100f0d` | Fundo |
| `--card` | `#fbf9f3` | `#1c1b17` | Cartões |
| `--ink` | `#17150f` | `#eeebe2` | Texto, linhas, títulos |
| `--ink-2` | `#4a463c` | `#bdb8aa` | Texto secundário, rótulos |
| `--rule` | `#cfc9ba` | `#36332b` | Barras neutras, divisórias |
| `--signal` | `#b43c0e` | `#f0885a` | **Só** o suspeito: trechos de isca, veredito phishing |

Badges (shields.io): `labelColor=17150f`, com `color=b43c0e` para estado e ação ou `color=4a463c` para informação.

## Tipografia

- **Títulos:** Georgia, negrito, espaçamento apertado (`letter-spacing:-2`).
- **Subtítulos:** Georgia itálico, em `--ink-2`.
- **Rótulos e dados:** Courier New ou monoespaçada do sistema, caixa alta, `letter-spacing:2`.

## Elementos

- Cabeçalho com o caminho do projeto à esquerda (`ANZOL / TRIAGEM DE PHISHING POR URL`) e `TLP:CLEAR` à direita, sobre uma linha de tinta.
- Traço curto de sinal (120 × 4 px) sob o subtítulo.
- Barra de veredito em `--signal` com texto branco em monoespaçada.
- O anzol desenhado em tinta, fisgando a barra de endereço.

## Arquivos

| Arquivo | Uso |
|---|---|
| `assets/anzol-banner.svg` | Topo do README |
| `assets/anzol-banner.png` | Notebook e lugares que não exibem SVG (2560 × 680) |
| `assets/brand/icon.svg` | Ícone (avatar, favicon) |
| `assets/brand/icon-512.png` | Ícone em PNG |
