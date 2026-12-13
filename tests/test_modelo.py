import sys
from pathlib import Path

import pytest

from anzol.cli import main
from anzol.modelo import Anzol, carregar_csv, treinar

EXEMPLO = Path(__file__).resolve().parents[1] / "data" / "exemplo.csv"


@pytest.fixture(scope="module")
def modelo():
    urls, rotulos = carregar_csv(EXEMPLO)
    return treinar(urls, rotulos, profundidade=4)[0]


def test_csv_exemplo():
    urls, rotulos = carregar_csv(EXEMPLO)
    assert len(urls) > 50
    assert set(rotulos) == {"legitima", "phishing"}


def test_csv_sem_colunas(tmp_path):
    ruim = tmp_path / "ruim.csv"
    ruim.write_text("link,classe\nhttp://a.com,x\n", encoding="utf-8")
    with pytest.raises(ValueError, match="url,rotulo"):
        carregar_csv(ruim)


def test_csv_com_uma_classe(tmp_path):
    ruim = tmp_path / "uma.csv"
    ruim.write_text("url,rotulo\nhttp://a.com,x\nhttp://b.com,x\n", encoding="utf-8")
    with pytest.raises(ValueError, match="dois rótulos"):
        carregar_csv(ruim)


def test_classifica_casos_obvios(modelo):
    r = {x["url"]: x["classe"] for x in modelo.classificar(["https://itau-seguranca-atualizar.top/login", "https://www.itau.com.br/"])}
    assert r["https://itau-seguranca-atualizar.top/login"] == "phishing"
    assert r["https://www.itau.com.br/"] == "legitima"
    assert modelo.classificar([]) == []


def test_explicar_termina_na_decisao(modelo):
    passos = modelo.explicar("https://itau-seguranca-atualizar.top/login")
    assert passos[-1].startswith("=> phishing")
    assert any(p.startswith("árvore:") for p in passos)
    assert len(passos) >= 2


def test_salvar_e_carregar(modelo, tmp_path):
    caminho = modelo.salvar(tmp_path / "m" / "anzol.joblib")
    carregado = Anzol.carregar(caminho)
    assert carregado.metricas == modelo.metricas
    assert carregado.classificar(["https://bit.ly/x"]) == modelo.classificar(["https://bit.ly/x"])


def test_modo_host_aplica_na_classificacao(tmp_path):
    urls, rotulos = carregar_csv(EXEMPLO)
    m = treinar(urls, rotulos, modo_host=True)[0]
    a = m.classificar(["https://www.itau.com.br/"])[0]
    b = m.classificar(["https://www.itau.com.br/qualquer/caminho?x=1"])[0]
    assert (a["classe"], a["confianca"]) == (b["classe"], b["confianca"])


def test_cli_fluxo_completo(tmp_path, capsys):
    caminho = tmp_path / "anzol.joblib"
    assert main(["treinar", "--csv", str(EXEMPLO), "--saida", str(caminho), "--profundidade", "3"]) == 0
    assert main(["classificar", "--modelo", str(caminho), "--formato", "json", "https://bit.ly/x"]) == 0
    assert '"classe"' in capsys.readouterr().out
    assert main(["explicar", "--modelo", str(caminho), "https://bit.ly/x"]) == 0
    assert main(["regras", "--modelo", str(caminho)]) == 0
    assert main(["features", "https://bit.ly/x"]) == 0


def test_cli_modelo_inexistente(tmp_path):
    assert main(["classificar", "--modelo", str(tmp_path / "nao.joblib"), "https://a.com"]) == 2


def test_cli_salva_mesmo_com_saida_cortada(tmp_path, monkeypatch):
    caminho = tmp_path / "anzol.joblib"

    def quebra(*args, **kwargs):
        raise BrokenPipeError

    monkeypatch.setattr("sys.stdout", sys.stdout)  # restaura o stdout depois do teste
    monkeypatch.setattr("builtins.print", quebra)
    assert main(["treinar", "--csv", str(EXEMPLO), "--saida", str(caminho)]) == 0
    assert caminho.exists()


def test_cli_csv_sem_linhas_em_branco(tmp_path, capsys):
    caminho = tmp_path / "anzol.joblib"
    main(["treinar", "--csv", str(EXEMPLO), "--saida", str(caminho)])
    capsys.readouterr()
    main(["classificar", "--modelo", str(caminho), "--formato", "csv", "https://a.com", "https://b.com"])
    assert "\r" not in capsys.readouterr().out


def test_avisa_versao_diferente_do_sklearn(modelo, tmp_path):
    modelo.sklearn_versao = "0.0.1"
    caminho = modelo.salvar(tmp_path / "antigo.joblib")
    with pytest.warns(UserWarning, match="scikit-learn 0.0.1"):
        Anzol.carregar(caminho)


# ---------- lista Tranco (arquivo pequeno local, sem rede)


@pytest.fixture()
def tranco(tmp_path):
    caminho = tmp_path / "tranco.csv"
    linhas = ["google.com", "itau.com.br", "github.io", "abusado.com", "bancobrasil.com.br", "www.itau.com.br"]
    caminho.write_text("".join(f"{i},{d}\n" for i, d in enumerate(linhas, 1)), encoding="utf-8")
    return caminho


def test_lista_exclui_plataformas_aprendidas_e_hosts_abusados(tranco):
    from anzol.lista import construir_lista

    hosts = [f"s{i}.abusado.com" for i in range(3)] + ["docs.google.com", "mail.google.com", "x.com"]
    ruins = [True, True, True, True, False, True]
    lista = construir_lista(tranco, hosts, ruins, top=10, minimo_abusos=3)
    assert "abusado.com" in lista.plataformas_aprendidas
    assert "itau.com.br" in lista.confiaveis and "github.io" not in lista.confiaveis
    assert lista.libera("login.itau.com.br") and lista.libera("www2.bancobrasil.com.br")
    assert lista.libera("mail.google.com")
    assert not lista.libera("docs.google.com")  # plataforma curada
    assert not lista.libera("novo.abusado.com")  # plataforma aprendida
    assert not lista.libera("phish.github.io")
    assert not lista.libera("itau.com.br.golpe.xyz")
    assert lista.confiaveis == {"google.com", "itau.com.br", "bancobrasil.com.br"}  # www.itau.com.br não repete


def test_lista_top_corta_a_tranco(tranco):
    from anzol.lista import construir_lista

    lista = construir_lista(tranco, [], [], top=1)
    assert lista.confiaveis == frozenset({"google.com"})


def test_treinar_com_lista_mostra_motivo_e_metricas(tranco):
    urls, rotulos = carregar_csv(EXEMPLO)
    m, relatorio = treinar(urls, rotulos, modo_host=True, tranco=tranco, top=10)
    assert "sem_lista" in m.metricas and m.metricas["lista"]["top"] == 10
    assert "arvore + lista" in relatorio
    r = m.classificar(["https://login.itau.com.br/x", "https://itau-atualiza.top/login"])
    assert (r[0]["classe"], r[0]["motivo"]) == ("legitima", "lista")
    assert r[1]["motivo"] == "arvore"
    assert m.classificar(["https://login.itau.com.br/x"], sem_lista=True)[0]["motivo"] == "arvore"
    assert m.explicar("https://login.itau.com.br/x")[-1].endswith("motivo: lista)")


def test_cli_treinar_com_lista(tranco, tmp_path, capsys):
    caminho = tmp_path / "anzol.joblib"
    assert main(["treinar", "--csv", str(EXEMPLO), "--so-host", "--lista", str(tranco), "--lista-top", "10", "--saida", str(caminho)]) == 0
    capsys.readouterr()
    main(["classificar", "--modelo", str(caminho), "--formato", "csv", "https://accounts.google.com/"])
    assert capsys.readouterr().out.splitlines()[1].endswith(",lista")


def test_modelo_antigo_pede_retreino(modelo, tmp_path):
    import joblib

    antigo = Anzol.__new__(Anzol)
    antigo.__dict__.update({"arvore": modelo.arvore, "modo_host": False, "versao": "0.2.0"})
    joblib.dump(antigo, tmp_path / "v02.joblib")
    with pytest.raises(TypeError, match="Retreine"):
        Anzol.carregar(tmp_path / "v02.joblib")


# ---------- dados sintéticos com mais de 1.000 linhas (motor boosting, sem rede)

PALAVRAS = "casa loja jornal banco escola musica viagem futebol cozinha livro saude carro tempo noticia mapa clinica".split()
SUFIXOS = ["com", "com.br", "org", "net", "edu.br"]


@pytest.fixture(scope="module")
def grande():
    import random

    r = random.Random(3)
    urls, rotulos = [], []
    for i in range(700):
        nome = r.choice(PALAVRAS) + r.choice(PALAVRAS) + str(i % 7 or "")
        urls.append(f"https://www.{nome}.{r.choice(SUFIXOS)}/")
        rotulos.append("legitima")
    for i in range(700):
        lixo = "".join(r.choice("qwxzkjvb0123456789") for _ in range(r.randint(6, 12)))
        marca = r.choice(["itau", "paypal", "nubank", "correios", "netflix"])
        modelo_url = r.choice([f"{marca}-{lixo}.top", f"{lixo}.xyz", f"{marca}-atualiza-{i}.online", f"login.{marca}.{lixo}.click"])
        urls.append(f"https://{modelo_url}/login")
        rotulos.append("phishing")
    return urls, rotulos


@pytest.fixture(scope="module")
def boosting(grande):
    return treinar(*grande, modo_host=True)


def test_auto_escolhe_boosting_com_dados_suficientes(boosting, modelo):
    m, relatorio = boosting
    assert m.motor == "boosting" and modelo.motor == "arvore"
    assert m.metricas["divisao"] == "por domínio registrável"
    assert m.metricas["aumento"] > 0 and "árvore de apoio" in relatorio
    assert m.metricas["acuracia"] > 0.9 and "pr_auc" in m.metricas


def test_boosting_explica_com_trechos_sinais_e_arvore(boosting):
    m, _ = boosting
    passos = m.explicar("https://itau-qx81kz.top/login")
    texto = "\n".join(passos)
    assert passos[0].startswith("pontuação de phishing")
    assert "trechos que mais pesaram" in texto and "itau" in texto
    assert "árvore de apoio:" in texto and "boosting" in passos[-1]
    assert m.classificar(["https://itau-qx81kz.top/login"])[0]["classe"] == "phishing"


def test_boosting_exige_dois_rotulos_certos():
    with pytest.raises(ValueError, match="--motor arvore"):
        treinar(["a.com", "b.com", "c.com", "d.com"], ["alto", "baixo", "alto", "baixo"], motor="boosting")


def test_divisao_por_dominio_nao_mistura_dominios(grande):
    from anzol.features import dividir_host, so_host
    from anzol.modelo import dividir_por_dominio

    urls, rotulos = grande
    urls = urls + [f"https://s{i}.casaloja.com/" for i in range(40)]
    rotulos = rotulos + ["legitima"] * 40
    i_tr, i_te = dividir_por_dominio(urls, rotulos, 0.25, 42)
    dominio = lambda i: dividir_host(so_host(urls[i]))[1]  # noqa: E731
    assert not {dominio(i) for i in i_tr} & {dominio(i) for i in i_te}
    assert sorted(i_tr + i_te) == list(range(len(urls)))


def test_aumento_cria_subdominios_de_legitimas():
    from anzol.modelo import PREFIXOS_AUMENTO, aumentar

    novos = aumentar(["itau.com.br", "login.gov.br", "github.com", "x.blogspot.com"], 1.0, 1)  # login.gov.br é registrável
    assert len(novos) == 3 and all(n.split(".")[0] in PREFIXOS_AUMENTO for n in novos)


def test_contexto_deixa_a_propria_linha_de_fora():
    from anzol.contexto import Contexto

    ctx = Contexto.ajustar(["a.top", "b.top", "c.com"], [True, False, False], ["google", "github", "itau"], "teste")
    assert ctx.naturalidade("google", deixar_de_fora=True) < ctx.naturalidade("google")
    assert ctx.colunas("a.top", True)["tld_risco"] < ctx.colunas("a.top")["tld_risco"]
    assert ctx.colunas("novo.top", None)["tld_risco"] == round(ctx.risco_tld["top"], 3)


def test_mistura_junta_fontes_sem_repetir(tmp_path):
    from anzol.dados import montar_mistura

    phi = tmp_path / "phi.csv"
    phi.write_text("url,rotulo\nhttps://www.casa.com/,legitima\nhttp://golpe.top/x,phishing\n", encoding="utf-8")
    feed = tmp_path / "feed.txt"
    feed.write_text("golpe.top\nnovo-golpe.xyz\nruim.tranco3.com\n", encoding="utf-8")
    tranco = tmp_path / "tranco.csv"
    tranco.write_text("1,top1.com\n2,tranco2.com\n3,tranco3.com\n4,casa.com\n5,www.tranco5.com\n", encoding="utf-8")
    saida = tmp_path / "treino.csv"
    contagem = montar_mistura(saida, phi, feed, tranco, tranco_de=1, tranco_ate=5)
    assert contagem == {"phiusiil": 2, "feed": 2, "tranco": 2}
    urls, rotulos, fontes = carregar_csv(saida, com_fonte=True)
    assert "tranco3.com" not in urls and "top1.com" not in urls and "casa.com" not in urls
    assert "tranco5.com" in urls and set(fontes) == {"phiusiil", "feed", "tranco"}


def test_cli_recusa_mistura_sem_so_host(tmp_path):
    csv = tmp_path / "m.csv"
    csv.write_text("url,rotulo,fonte\nhttps://a.com/x,legitima,phiusiil\nb.top,phishing,feed\n", encoding="utf-8")
    assert main(["treinar", "--csv", str(csv), "--saida", str(tmp_path / "m.joblib")]) == 2


def test_metricas_por_fonte(grande):
    urls, rotulos = grande
    fontes = ["a" if i % 2 else "b" for i in range(len(urls))]
    m, relatorio = treinar(urls, rotulos, modo_host=True, fontes=fontes, motor="arvore")
    assert set(m.metricas["por_fonte"]) == {"a", "b"} and "Por fonte" in relatorio


def test_lista_so_libera_subdominio_limpo(tranco):
    from anzol.lista import construir_lista

    lista = construir_lista(tranco, [], [], top=10)
    assert lista.libera("internetbanking.itau.com.br") and lista.libera("www2.bancobrasil.com.br")
    assert not lista.libera("a.b.itau.com.br")  # dois níveis
    assert not lista.libera("x7k2q9.itau.com.br") and not lista.libera("site-golpe.itau.com.br")
