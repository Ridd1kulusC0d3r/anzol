"""Linha de comando do Anzol.

anzol treinar     --csv data/exemplo.csv --saida modelos/anzol.joblib
anzol classificar --modelo modelos/anzol.joblib URL [URL ...]
anzol classificar --modelo modelos/anzol.joblib --arquivo urls.txt --formato csv
anzol explicar    --modelo modelos/anzol.joblib URL
anzol regras      --modelo modelos/anzol.joblib
anzol dados phiusiil --amostra 30000 --saida data/phiusiil.csv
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

    urls, rotulos = carregar_csv(args.csv)
    modelo, relatorio = treinar(urls, rotulos, profundidade=args.profundidade, modo_host=args.so_host)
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
        escritor = csv.DictWriter(sys.stdout, fieldnames=["url", "classe", "confianca"], lineterminator="\n")
        escritor.writeheader()
        escritor.writerows(resultados)
    else:
        for r in resultados:
            print(f"[{r['classe']:<10} {r['confianca']:5.0%}] {r['url']}")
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
    print(f"Treinado em {modelo.treinado_em} com anzol {modelo.versao} e scikit-learn {sklearn_versao}\n")
    print(modelo.regras())
    return 0


def cmd_dados(args) -> int:
    from .dados import baixar_phiusiil

    total = baixar_phiusiil(args.saida, amostra=args.amostra or None)
    print(f"{total} URLs gravadas em {args.saida}")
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
    p.add_argument("--profundidade", type=int, default=6, help="altura máxima da árvore (padrão 6)")
    p.add_argument("--so-host", action="store_true", help="usa só o domínio (recomendado para dados reais)")
    p.add_argument("--metricas", type=Path, help="grava as métricas em JSON")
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

    p = sub.add_parser("dados", help="baixa um dataset público já no formato url,rotulo")
    p.add_argument("fonte", choices=("phiusiil",))
    p.add_argument("--amostra", type=int, default=30000, help="nº de URLs sorteadas (0 = todas, ~235 mil)")
    p.add_argument("--saida", type=Path, default=Path("data/phiusiil.csv"))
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
