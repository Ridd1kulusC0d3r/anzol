"""Linha de comando do Anzol.

anzol treinar     --csv data/exemplo.csv --saida modelos/anzol.joblib
anzol treinar     --csv data/treino.csv --so-host --lista data/tranco.csv   (motor auto vira boosting)
anzol treinar     --csv data/exemplo.csv --motor arvore
anzol classificar --modelo modelos/anzol.joblib URL [URL ...]
anzol classificar --modelo modelos/anzol.joblib --arquivo urls.txt --formato csv
anzol explicar    --modelo modelos/anzol.joblib URL
anzol regras      --modelo modelos/anzol.joblib
anzol dados phiusiil --amostra 30000 --saida data/phiusiil.csv
anzol dados tranco   --saida data/tranco.csv
anzol dados feed     --saida data/feed.txt
anzol dados mistura  --saida data/treino.csv
anzol features    URL
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from pathlib import Path

from . import __version__
from .features import DESCRICOES, extrair

MODELO_PADRAO = Path("modelos/anzol.joblib")


def _ler_urls(args) -> list[str]:
    urls = list(args.urls)
    if args.arquivo:
        fonte = sys.stdin if str(args.arquivo) == "-" else open(args.arquivo, encoding="utf-8")
        with fonte:
            urls += [linha.strip() for linha in fonte if linha.strip() and not linha.lstrip().startswith("#")]
    if not urls:
        raise SystemExit("Informe URLs como argumentos ou com --arquivo (use - para stdin).")
    return urls


def cmd_treinar(args) -> int:
    from .modelo import carregar_csv, treinar

    urls, rotulos, fontes = carregar_csv(args.csv, com_fonte=True)
    if any(f in {"feed", "tranco"} for f in fontes) and not args.so_host:
        raise ValueError("Este CSV mistura URLs completas com domínios (fontes feed/tranco). Use --so-host.")
    modelo, relatorio = treinar(
        urls,
        rotulos,
        motor=args.motor,
        aumento=args.aumento,
        fontes=fontes,
        profundidade=args.profundidade,
        modo_host=args.so_host,
        tranco=args.lista,
        top=args.lista_top,
        minimo_abusos=args.lista_abusos,
    )
    # Salva antes de imprimir: se a saída for cortada (| head), o modelo já está no disco.
    caminho = modelo.salvar(args.saida)
    if args.metricas:
        Path(args.metricas).write_text(json.dumps(modelo.metricas, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(relatorio)
    print(f"Modelo salvo em {caminho}")
    if args.metricas:
        print(f"Métricas salvas em {args.metricas}")
    return 0


def cmd_classificar(args) -> int:
    from .modelo import Anzol

    modelo = Anzol.carregar(args.modelo)
    resultados = modelo.classificar(_ler_urls(args))
    if args.formato == "json":
        print(json.dumps(resultados, ensure_ascii=False, indent=2))
    elif args.formato == "csv":
        escritor = csv.DictWriter(sys.stdout, fieldnames=["url", "classe", "confianca", "motivo"], lineterminator="\n")
        escritor.writeheader()
        escritor.writerows(resultados)
    else:
        for r in resultados:
            print(f"[{r['classe']:<10} {r['confianca']:5.0%} {r['motivo']:<6}] {r['url']}")
    return 0


def cmd_explicar(args) -> int:
    from .modelo import Anzol

    modelo = Anzol.carregar(args.modelo)
    for url in _ler_urls(args):
        print(url)
        for passo in modelo.explicar(url):
            print(f"  {passo}")
        print()
    return 0


def cmd_regras(args) -> int:
    from .modelo import Anzol

    modelo = Anzol.carregar(args.modelo)
    print(json.dumps(modelo.metricas, ensure_ascii=False, indent=2))
    sklearn_versao = getattr(modelo, "sklearn_versao", "") or "desconhecida"
    print(f"Treinado em {modelo.treinado_em} com anzol {modelo.versao} e scikit-learn {sklearn_versao}; motor {modelo.motor}\n")
    if modelo.motor == "boosting":
        print("O boosting não tem regras legíveis. Abaixo, a árvore de apoio usada nas explicações:\n")
    print(modelo.regras())
    return 0


def cmd_dados(args) -> int:
    if args.fonte == "feed":
        from .dados import baixar_feed

        saida = args.saida or Path("data/feed.txt")
        print(f"{baixar_feed(saida)} domínios de phishing gravados em {saida}")
        return 0
    if args.fonte == "mistura":
        return _mistura(args)
    if args.fonte == "tranco":
        from .lista import baixar_tranco

        saida = args.saida or Path("data/tranco.csv")
        total = baixar_tranco(saida)
        print(f"{total} domínios gravados em {saida}")
        return 0

    from .dados import baixar_phiusiil

    saida = args.saida or Path("data/phiusiil.csv")
    amostra = 30000 if args.amostra is None else args.amostra
    total = baixar_phiusiil(saida, amostra=amostra or None)
    print(f"{total} URLs gravadas em {saida}")
    return 0


def _mistura(args) -> int:
    from .dados import baixar_feed, baixar_phiusiil, montar_mistura
    from .lista import baixar_tranco

    pasta = Path("data")
    phiusiil, feed, tranco = pasta / "phiusiil_completo.csv", pasta / "feed.txt", pasta / "tranco.csv"
    for caminho, baixar, nome in (
        (phiusiil, lambda c: baixar_phiusiil(c, amostra=None), "PhiUSIIL completo"),
        (feed, baixar_feed, "feed de phishing"),
        (tranco, baixar_tranco, "lista Tranco"),
    ):
        if not caminho.exists():
            print(f"Baixando {nome} para {caminho}...")
            baixar(caminho)
    saida = args.saida or pasta / "treino.csv"
    contagem = montar_mistura(saida, phiusiil, feed, tranco, n_feed=args.amostra or 100000, n_tranco=args.amostra or 100000)
    print(f"{sum(contagem.values()):,} linhas em {saida}: " + ", ".join(f"{f} {n:,}" for f, n in contagem.items()))
    return 0


def cmd_features(args) -> int:
    for url in _ler_urls(args):
        print(url)
        for nome, valor in extrair(url).items():
            print(f"  {nome:<22} {valor:<8g} {DESCRICOES[nome]}")
        print()
    return 0


def construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="anzol", description="Triagem de URLs de phishing com árvore de decisão interpretável.")
    parser.add_argument("--version", action="version", version=f"anzol {__version__}")
    sub = parser.add_subparsers(dest="comando", required=True)

    p = sub.add_parser("treinar", help="treina e salva um modelo a partir de um CSV url,rotulo")
    p.add_argument("--csv", type=Path, default=Path("data/exemplo.csv"))
    p.add_argument("--saida", type=Path, default=MODELO_PADRAO)
    p.add_argument(
        "--motor",
        choices=("auto", "boosting", "arvore"),
        default="auto",
        help="auto (padrão): boosting com phishing/legitima e 1.000+ URLs, senão árvore; arvore = só regras legíveis",
    )
    p.add_argument("--profundidade", type=int, default=6, help="altura máxima da árvore (padrão 6)")
    p.add_argument("--aumento", type=float, help="fração de domínios legítimos copiados com subdomínios comuns (padrão 0,3 com --so-host)")
    p.add_argument("--so-host", action="store_true", help="usa só o domínio (recomendado para dados reais)")
    p.add_argument("--metricas", type=Path, help="grava as métricas em JSON")
    p.add_argument("--lista", type=Path, help="CSV da Tranco (anzol dados tranco): libera domínios populares")
    p.add_argument("--lista-top", type=int, default=50000, help="quantos domínios da Tranco usar (padrão 50000)")
    p.add_argument(
        "--lista-abusos",
        type=int,
        default=10,
        help="subdomínios de phishing no treino para um domínio virar plataforma e sair da lista (padrão 10)",
    )
    p.set_defaults(func=cmd_treinar)

    for nome, func, ajuda in (
        ("classificar", cmd_classificar, "aplica um modelo salvo a URLs novas"),
        ("explicar", cmd_explicar, "mostra o caminho de decisão de cada URL"),
        ("features", cmd_features, "mostra as características extraídas (não precisa de modelo)"),
    ):
        p = sub.add_parser(nome, help=ajuda)
        p.add_argument("urls", nargs="*")
        p.add_argument("--arquivo", help="arquivo com uma URL por linha (- para stdin)")
        if nome != "features":
            p.add_argument("--modelo", type=Path, default=MODELO_PADRAO)
        if nome == "classificar":
            p.add_argument("--formato", choices=("tabela", "csv", "json"), default="tabela")
        p.set_defaults(func=func)

    p = sub.add_parser("regras", help="mostra métricas e regras de um modelo salvo")
    p.add_argument("--modelo", type=Path, default=MODELO_PADRAO)
    p.set_defaults(func=cmd_regras)

    p = sub.add_parser("dados", help="baixa dados públicos ou monta o CSV de treino com várias fontes")
    p.add_argument("fonte", choices=("phiusiil", "tranco", "feed", "mistura"))
    p.add_argument("--amostra", type=int, help="phiusiil: nº de URLs sorteadas (padrão 30000, 0 = todas); mistura: nº do feed e da Tranco (padrão 100000)")
    p.add_argument("--saida", type=Path, help="padrão: data/phiusiil.csv, data/tranco.csv, data/feed.txt ou data/treino.csv")
    p.set_defaults(func=cmd_dados)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = construir_parser().parse_args(argv)
    try:
        return args.func(args)
    except BrokenPipeError:  # saída cortada por head, less etc.
        sys.stdout = open(os.devnull, "w")  # evita outro erro ao descarregar a saída na saída do Python
        return 0
    except (ValueError, FileNotFoundError, TypeError) as erro:
        print(f"erro: {erro}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
