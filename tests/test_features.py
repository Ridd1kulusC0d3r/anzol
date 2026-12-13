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


def test_subdominios_pela_public_suffix_list():
    assert extrair("https://www2.bancobrasil.com.br/")["num_subdominios"] == 1
    assert extrair("https://www.itau.com.br/")["num_subdominios"] == 0
    assert extrair("https://acesso.gov.br/")["num_subdominios"] == 0
    assert extrair("http://paypal.com.secure-login.xyz/")["num_subdominios"] == 2
    assert extrair("http://192.168.0.1/")["num_subdominios"] == 0


def test_dominio_registravel_e_plataforma():
    from anzol.features import dominio_registravel, em_plataforma

    assert dominio_registravel("https://login.itau.com.br/x") == "itau.com.br"
    assert dominio_registravel("http://10.0.0.1/") == ""
    assert extrair("https://golpe.github.io/")["plataforma"] == 1
    assert extrair("https://golpe.blogspot.com.br/")["plataforma"] == 1
    assert extrair("https://github.com/")["plataforma"] == 0
    assert em_plataforma("sites.google.com") and not em_plataforma("mail.google.com")


def test_marcas_e_typosquatting():
    from anzol.features import marca_parecida, marcas_imitadas

    assert marcas_imitadas("itau-atualiza.top") == ["itau"]
    assert marcas_imitadas("itau.com.br") == [] and marcas_imitadas("login.itau.com.br") == []
    assert marca_parecida("paypa1.com") == "paypal" and marca_parecida("nubamk.com") == "nubank"
    assert marca_parecida("paypal.com") == "" and marca_parecida("casa.com") == ""
    f = extrair("http://x7k2qz9wpl3m.top/")
    assert f["vogais_sld"] == 0 and f["consoantes_seguidas"] == 3 and f["comprimento_sld"] == 12


def test_marcas_do_governo_so_valem_fora_do_gov_br():
    from anzol.features import marcas_imitadas

    assert marcas_imitadas("conta-gov-br-beneficio.online") == ["govbr"]
    assert marcas_imitadas("inss-revisao.com") == ["inss"]
    assert marcas_imitadas("www.gov.br") == []
    assert marcas_imitadas("receita.fazenda.gov.br") == []
    assert marcas_imitadas("meu.inss.gov.br") == []
