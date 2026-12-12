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
    assert passos[-1].startswith("=> árvore: phishing")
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
    assert "so_arvore" in m.metricas and m.metricas["lista"]["top"] == 10
    assert "árvore + lista" in relatorio
    r = m.classificar(["https://login.itau.com.br/x", "https://itau-atualiza.top/login"])
    assert (r[0]["classe"], r[0]["motivo"]) == ("legitima", "lista")
    assert r[1]["motivo"] == "arvore"
    assert m.classificar(["https://login.itau.com.br/x"], so_arvore=True)[0]["motivo"] == "arvore"
    assert m.explicar("https://login.itau.com.br/x")[-1].startswith("=> lista:")


def test_cli_treinar_com_lista(tranco, tmp_path, capsys):
    caminho = tmp_path / "anzol.joblib"
    assert main(["treinar", "--csv", str(EXEMPLO), "--so-host", "--lista", str(tranco), "--lista-top", "10", "--saida", str(caminho)]) == 0
    capsys.readouterr()
    main(["classificar", "--modelo", str(caminho), "--formato", "csv", "https://accounts.google.com/"])
    assert capsys.readouterr().out.splitlines()[1].endswith(",lista")


def test_modelo_sem_lista_continua_funcionando(modelo):
    del modelo.__dict__["lista"]  # simula um modelo salvo pela 0.1
    assert modelo.classificar(["https://www.itau.com.br/"])[0]["motivo"] == "arvore"
    modelo.lista = None
