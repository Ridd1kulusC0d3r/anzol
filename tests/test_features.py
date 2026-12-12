import pytest

from anzol.features import DESCRICOES, FEATURES, entropia, extrair, so_host


def test_todas_as_features_tem_descricao():
    assert tuple(extrair("https://example.com")) == FEATURES
    assert set(FEATURES) == set(DESCRICOES)


def test_ip_e_porta():
    f = extrair("http://45.133.1.97:8080/office365/login.php")
    assert (f["tem_ip"], f["tem_porta"], f["num_subdominios"], f["usa_https"]) == (1, 1, 0, 0)


def test_arroba_esconde_o_destino():
    f = extrair("http://www.google.com@phish-redirect.xyz/drive")
    assert f["tem_arroba"] == 1
    assert f["tld_suspeito"] == 1
    assert f["num_hifens_host"] == 1


def test_iscas_subdominios_e_https():
    f = extrair("https://login.itau.com.br.session-renew.xyz/token")
    assert f["usa_https"] == 1
    assert f["palavras_isca"] >= 2
    assert f["num_subdominios"] == 4


def test_sem_esquema_encurtador_e_punycode():
    assert extrair("bit.ly/abc")["encurtador"] == 1
    assert extrair("http://xn--pypal-4ve.com/signin")["punycode"] == 1


def test_porta_invalida_nao_quebra():
    assert extrair("http://exemplo.com:99999/")["tem_porta"] == 0


@pytest.mark.parametrize(("texto", "esperado"), [("", 0.0), ("aaaa", 0.0), ("ab", 1.0)])
def test_entropia(texto, esperado):
    assert entropia(texto) == pytest.approx(esperado)


def test_so_host():
    assert so_host("https://WWW.Exemplo.com:8443/a?b=1") == "exemplo.com"
    assert so_host("bit.ly/abc") == "bit.ly"


def test_www_nao_conta_como_subdominio():
    assert extrair("https://www.github.com/")["num_subdominios"] == extrair("https://github.com/")["num_subdominios"] == 0
    assert extrair("https://login.github.com/")["num_subdominios"] == 1
    assert so_host("https://www.github.com/login") == "github.com"
    assert so_host("http://www.com") == "www.com"
