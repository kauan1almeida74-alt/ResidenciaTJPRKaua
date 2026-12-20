import ctypes
import json
import logging
import re
import threading

import pytest

from domains import avisos, navegador
from domains.janelas import Area
from domains.navegador import (
    ChromeNaoEncontrado,
    RotinaEmAndamento,
    SemConfiguracao,
    argumentos_chrome,
    ler_config,
    localizar_chrome,
    perfil_seguro,
    planejar,
    url_segura,
)
from tests.conftest import CHROME_FALSO, FIXTURES, Sistema

FICTICIO = FIXTURES / "acessos.ficticio.json"


def _config() -> dict:
    return json.loads(FICTICIO.read_text(encoding="utf-8"))


def test_login_planeja_so_a_etapa_tjpr_login():
    plano = planejar(_config(), "login")
    assert [a.id for a in plano.abas] == ["tjpr-login"]
    assert len(plano.janelas) == 1
    assert [a.url for a in plano.janelas[0].abas] == ["https://example.com/login?state=abc"]
    assert plano.perfil == "Perfil Ficticio 1"


def test_demais_separa_janelas_por_tela_e_pula_login_e_etapa_sem_link():
    plano = planejar(_config(), "demais")
    assert [a.id for a in plano.abas] == ["pasta", "sem-tela"]  # ordem da configuração
    por_tela = {j.tela: [a.id for a in j.abas] for j in plano.janelas}
    assert por_tela == {"principal": ["sem-tela"], "secundaria": ["pasta"]}


def test_demais_mantem_a_ordem_dentro_de_cada_janela():
    config = {"etapas": [
        {"id": "tjpr-login", "nome": "L", "url": "https://example.com/l"},
        {"id": "b", "nome": "B", "url": "https://example.com/b", "tela": "secundaria"},
        {"id": "a", "nome": "A", "url": "https://example.com/a"},
        {"id": "c", "nome": "C", "url": "https://example.com/c", "tela": "secundaria"},
        {"id": "d", "nome": "D", "url": "https://example.com/d"},
    ]}
    plano = planejar(config, "demais")
    assert [(j.tela, [a.id for a in j.abas]) for j in plano.janelas] == [
        ("principal", ["a", "d"]),
        ("secundaria", ["b", "c"]),
    ]
    assert [a.id for a in plano.abas] == ["b", "a", "c", "d"]


@pytest.mark.parametrize(
    "url",
    ["http://example.com", "COLE_O_LINK_AQUI", "javascript:alert(1)", "file:///C:/x", "https://", "https:///x",
     "https://example.com/a b", "https://example.com/\nx", "--headless", "", None, 7, "HTTPS://example.com"],
)
def test_url_segura_recusa_o_que_nao_e_https(url):
    assert url_segura(url) is None


def test_url_segura_aceita_https():
    assert url_segura("https://example.com/x?y=1") == "https://example.com/x?y=1"


def test_etapas_sem_https_sao_puladas_e_login_sem_https_da_409():
    config = {"etapas": [
        {"id": "tjpr-login", "nome": "L", "url": "http://example.com/l"},
        {"id": "a", "nome": "A", "url": "COLE_O_LINK_AQUI"},
    ]}
    with pytest.raises(SemConfiguracao):
        planejar(config, "login")
    with pytest.raises(SemConfiguracao):
        planejar(config, "demais")


@pytest.mark.parametrize(
    "valor",
    [None, "", 3, "--user-data-dir=C:/x", "Perfil\" --x", "a" * 41, "../x",
     "Profile 3\n", "Profile 3\r\n", " Profile", "-x", "_x", "Perfil\tx", "Perfíl"],
)
def test_perfil_estranho_vira_default(valor):
    assert perfil_seguro(valor) == "Default"


@pytest.mark.parametrize("valor", ["Profile 3", "Default", "a", "a" * 40, "9 perfil_a-b"])
def test_perfil_valido(valor):
    assert perfil_seguro(valor) == valor


def test_argumentos_do_chrome_sao_lista_sem_shell():
    args = argumentos_chrome("C:/x/chrome.exe", "Profile 3", ["https://example.com/a", "https://example.com/b"])
    assert args == ["C:/x/chrome.exe", "--profile-directory=Profile 3", "--new-window", "https://example.com/a", "https://example.com/b"]


def test_localizar_chrome(tmp_path):
    assert localizar_chrome({}) is None
    assert localizar_chrome({"ProgramFiles": str(tmp_path)}) is None
    exe = tmp_path / "local" / "Google" / "Chrome" / "Application" / "chrome.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"")
    assert localizar_chrome({"ProgramFiles": str(tmp_path / "nada"), "LOCALAPPDATA": str(tmp_path / "local")}) == str(exe)


def test_localizar_chrome_em_programw6432(tmp_path):
    # Python de 32 bits num Windows de 64: ProgramFiles aponta para (x86), e o Chrome está em ProgramW6432.
    exe = tmp_path / "w64" / "Google" / "Chrome" / "Application" / "chrome.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"")
    assert localizar_chrome({"ProgramFiles": str(tmp_path / "x86"), "ProgramW6432": str(tmp_path / "w64")}) == str(exe)


def test_ler_config_separa_ausente_de_invalida(tmp_path):
    with pytest.raises(SemConfiguracao) as ausente:
        ler_config(tmp_path / "nao-existe.json")
    quebrado = tmp_path / "quebrado.json"
    quebrado.write_text('{"usuario_tjpr": "USUARIO_FICTICIO",', encoding="utf-8")
    with pytest.raises(SemConfiguracao) as invalida:
        ler_config(quebrado)
    assert "não encontrada" in ausente.value.mensagem
    assert "inválida" in invalida.value.mensagem
    assert "USUARIO_FICTICIO" not in invalida.value.mensagem


def test_lancador_abre_secundaria_primeiro_e_move_com_dois_monitores():
    area = Area(1920, 0, 1920, 1040)
    sistema = Sistema(segundo_monitor=area)
    sistema.lancador().abrir(planejar(_config(), "demais"), monitores=2)
    assert [c[3:] for c in sistema.comandos] == [["https://example.com/pasta"], ["https://example.com/x"]]
    assert all(c[:3] == [CHROME_FALSO, "--profile-directory=Perfil Ficticio 1", "--new-window"] for c in sistema.comandos)
    assert sistema.movidas == [(101, area)]


@pytest.mark.parametrize("segundo, monitores", [(None, 2), (Area(1920, 0, 1920, 1040), 1)])
def test_lancador_nao_move_com_um_monitor(segundo, monitores):
    sistema = Sistema(segundo_monitor=segundo)
    sistema.lancador().abrir(planejar(_config(), "demais"), monitores=monitores)
    assert len(sistema.comandos) == 2
    assert sistema.movidas == []


def test_lancador_ocupado_da_rotina_em_andamento_sem_abrir():
    sistema = Sistema()
    lancador = sistema.lancador()
    lancador.espera_trava_s = 0.05
    assert lancador._trava.acquire(timeout=1)
    try:
        with pytest.raises(RotinaEmAndamento) as erro:
            lancador.abrir(planejar(_config(), "login"), monitores=1)
    finally:
        lancador._trava.release()
    assert erro.value.status == 409 and erro.value.mensagem == "Rotina já em andamento."
    assert sistema.comandos == []
    lancador.abrir(planejar(_config(), "login"), monitores=1)
    assert len(sistema.comandos) == 1
    assert not lancador._trava.locked()


def test_lancador_solta_a_trava_quando_o_chrome_falha():
    sistema = Sistema()

    def falhar(_argumentos):
        raise OSError("falha fictícia")

    lancador = sistema.lancador()
    lancador.popen = falhar
    with pytest.raises(navegador.ErroAbertura):
        lancador.abrir(planejar(_config(), "login"), monitores=1)
    assert not lancador._trava.locked()


def test_lancador_espera_a_rotina_anterior_terminar_dentro_do_prazo():
    sistema = Sistema()
    lancador = sistema.lancador()
    lancador.espera_trava_s = 2.0
    lancador._trava.acquire()
    threading.Timer(0.1, lancador._trava.release).start()
    lancador.abrir(planejar(_config(), "login"), monitores=1)
    assert len(sistema.comandos) == 1


@pytest.mark.parametrize("peca", ["esperar_nova", "mover", "janelas_chrome", "monitor_secundario"])
@pytest.mark.parametrize("erro", [OSError("falha fictícia"), ctypes.ArgumentError("falha fictícia"), ValueError("x")])
def test_erro_do_win32_nao_impede_abrir_a_janela_principal(peca, erro, caplog):
    sistema = Sistema(segundo_monitor=Area(1920, 0, 1920, 1040))
    lancador = sistema.lancador()

    def falhar(*_args):
        raise erro

    setattr(lancador, peca, falhar)
    with caplog.at_level(logging.WARNING, logger="painel.navegador"):
        lancador.abrir(planejar(_config(), "demais"), monitores=2)
    # As duas janelas abrem: a secundária (sem mover) e a principal.
    assert [c[3:] for c in sistema.comandos] == [["https://example.com/pasta"], ["https://example.com/x"]]
    assert sistema.movidas == []
    assert caplog.records and all(r.levelno == logging.WARNING for r in caplog.records)
    assert "http" not in caplog.text and "example.com" not in caplog.text and "falha fictícia" not in caplog.text
    assert not lancador._trava.locked()


def test_janela_nova_nao_achada_nao_move_e_segue():
    sistema = Sistema(segundo_monitor=Area(1920, 0, 1920, 1040))
    lancador = sistema.lancador()
    lancador.esperar_nova = lambda _chrome, _antes: None  # várias janelas novas ou tempo esgotado
    lancador.abrir(planejar(_config(), "demais"), monitores=2)
    assert len(sistema.comandos) == 2
    assert sistema.movidas == []


def test_lancador_sem_chrome():
    sistema = Sistema(chrome=None)
    with pytest.raises(ChromeNaoEncontrado):
        sistema.lancador().abrir(planejar(_config(), "login"), monitores=1)
    assert sistema.comandos == []


def test_simulacao_nao_chama_o_chrome_e_registra_so_contagem(caplog):
    sistema = Sistema()
    with caplog.at_level(logging.INFO, logger="painel.navegador"):
        resposta = navegador.abrir(FICTICIO, "demais", 2, sistema.lancador(), simular=True)
    assert sistema.comandos == []
    assert resposta["simulado"] is True
    assert "2 janela(s) e 2 aba(s)" in caplog.text
    assert "example.com" not in caplog.text and "http" not in caplog.text


def test_aviso_tem_texto_fixo():
    args = avisos.argumentos_aviso("login-tjpr-tempo")
    assert args[args.index("-Titulo") + 1] == "Rotina do gabinete"
    assert args[args.index("-Mensagem") + 1] == "Você não fez o login no TJPR em 5 minutos."
    assert args[args.index("-File") + 1].endswith("avisar.ps1")
    with pytest.raises(KeyError):
        avisos.argumentos_aviso("outro")


def test_aviso_simulado_nao_executa():
    chamados = []
    assert avisos.avisar("login-tjpr-tempo", simular=True, executar=chamados.append) == {"ok": True, "simulado": True}
    assert chamados == []


# --- ENTRAR do login do TJPR (aprovado em 2026-12-19): só peças falsas, nada é clicado de verdade ---


def test_so_o_grupo_login_pede_o_entrar():
    assert planejar(_config(), "login").entrar is True
    assert planejar(_config(), "demais").entrar is False


@pytest.mark.parametrize("responde", [True, False])
def test_login_aperta_entrar_so_na_janela_nova(responde):
    sistema = Sistema(entrar_responde=responde)
    assert sistema.lancador().abrir(planejar(_config(), "login"), monitores=1) is responde
    assert len(sistema.comandos) == 1
    assert sistema.entradas == [101]  # a janela que surgiu depois de abrir


def test_demais_nunca_aperta_entrar():
    sistema = Sistema(segundo_monitor=Area(1920, 0, 1920, 1040))
    assert sistema.lancador().abrir(planejar(_config(), "demais"), monitores=2) is False
    assert sistema.entradas == []


def test_login_na_tela_secundaria_move_e_aperta_na_mesma_janela():
    config = {"etapas": [{"id": "tjpr-login", "nome": "L", "url": "https://example.com/l", "tela": "secundaria"}]}
    area = Area(1920, 0, 1920, 1040)
    sistema = Sistema(segundo_monitor=area)
    assert sistema.lancador().abrir(planejar(config, "login"), monitores=2) is True
    assert sistema.movidas == [(101, area)]
    assert sistema.entradas == [101]


@pytest.mark.parametrize("peca", ["janelas_chrome", "esperar_nova", "apertar_entrar"])
def test_falha_ao_achar_a_janela_ou_apertar_nao_clica_e_segue(peca, caplog):
    sistema = Sistema()
    lancador = sistema.lancador()

    def falhar(*_args):
        raise OSError("falha fictícia https://example.com/login")

    setattr(lancador, peca, falhar)
    with caplog.at_level(logging.WARNING):
        assert lancador.abrir(planejar(_config(), "login"), monitores=1) is False
    assert len(sistema.comandos) == 1  # a página abre mesmo assim
    assert sistema.entradas == []
    assert caplog.records
    assert "http" not in caplog.text and "example.com" not in caplog.text and "falha fictícia" not in caplog.text
    assert not lancador._trava.locked()


def test_sem_janela_nova_unica_nao_clica():
    sistema = Sistema()
    lancador = sistema.lancador()
    lancador.esperar_nova = lambda _chrome, _antes: None  # várias janelas novas ou tempo esgotado
    assert lancador.abrir(planejar(_config(), "login"), monitores=1) is False
    assert sistema.entradas == []


def test_resposta_estranha_do_entrar_conta_como_nao_clicado():
    sistema = Sistema()
    lancador = sistema.lancador()
    lancador.apertar_entrar = lambda _hwnd: "clicado"  # só True vale
    assert lancador.abrir(planejar(_config(), "login"), monitores=1) is False


def test_abrir_informa_se_o_entrar_foi_acionado():
    sistema = Sistema()
    assert navegador.abrir(FICTICIO, "login", 1, sistema.lancador(), simular=False)["entrar"] is True
    assert navegador.abrir(FICTICIO, "demais", 1, sistema.lancador(), simular=False)["entrar"] is False


def test_simulacao_nao_abre_nem_clica():
    sistema = Sistema()
    resposta = navegador.abrir(FICTICIO, "login", 1, sistema.lancador(), simular=True)
    assert resposta["entrar"] is False and resposta["simulado"] is True
    assert sistema.comandos == [] and sistema.entradas == []


# --- janela do login para a observação e plano sem o Projudi ---


def test_abrir_detalhado_devolve_a_janela_nova_do_login():
    sistema = Sistema(entrar_responde=False)
    abertura = sistema.lancador().abrir_detalhado(planejar(_config(), "login"), monitores=1)
    assert abertura == navegador.Abertura(entrar=False, janela=101)


def test_abrir_detalhado_sem_janela_do_login_no_grupo_demais():
    sistema = Sistema()
    assert sistema.lancador().abrir_detalhado(planejar(_config(), "demais"), monitores=1).janela is None


def test_plano_sem_uma_aba_tira_a_janela_vazia():
    config = {"etapas": [
        {"id": "tjpr-login", "nome": "L", "url": "https://example.com/l"},
        {"id": "projudi", "nome": "P", "url": "https://example.com/p", "tela": "secundaria"},
        {"id": "a", "nome": "A", "url": "https://example.com/a"},
    ]}
    plano = planejar(config, "demais").sem("projudi")
    assert [a.id for a in plano.abas] == ["a"]
    assert [(j.tela, [a.id for a in j.abas]) for j in plano.janelas] == [("principal", ["a"])]


def test_abrir_sem_automacao_continua_como_antes():
    sistema = Sistema()
    resposta = navegador.abrir(FICTICIO, "demais", 1, sistema.lancador(), simular=False)
    assert resposta["projudi_automatico"] is False and len(sistema.comandos) == 2
    resposta = navegador.abrir(FICTICIO, "login", 1, sistema.lancador(), simular=False)
    assert resposta["detecta_login"] is False and resposta["espera_s"] == 300


@pytest.mark.parametrize("valor, esperado", [(None, "chrome"), ("", "chrome"), ("chrome", "chrome"), ("edge", "edge"), (" EDGE ", "edge"), ("firefox", "chrome")])
def test_navegador_seguro(valor, esperado):
    assert navegador.navegador_seguro(valor) == esperado


def test_planejar_preserva_navegador_edge():
    config = _config()
    config["navegador"] = "edge"
    plano = planejar(config, "demais")
    assert plano.navegador == "edge"
    assert plano.sem("pasta").navegador == "edge"


def test_localizar_navegador_edge(tmp_path):
    assert navegador.localizar_navegador("edge", {}) is None
    exe = tmp_path / "x86" / "Microsoft" / "Edge" / "Application" / "msedge.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"")
    assert navegador.localizar_navegador("edge", {"ProgramFiles(x86)": str(tmp_path / "x86")}) == str(exe)
    assert navegador.localizar_navegador("chrome", {"ProgramFiles(x86)": str(tmp_path / "x86")}) is None


@pytest.mark.parametrize(
    "config_nav, env_nav, esperado",
    [
        ("chrome", "edge", "edge"),
        ("edge", "chrome", "chrome"),
        ("chrome", " EDGE ", "edge"),
        ("edge", "invalido", "edge"),
        ("edge", "", "edge"),
        ("edge", None, "edge"),
        (None, "invalido", "chrome"),
    ],
)
def test_painel_navegador_tem_prioridade_quando_valido(monkeypatch, config_nav, env_nav, esperado):
    if env_nav is None:
        monkeypatch.delenv("PAINEL_NAVEGADOR", raising=False)
    else:
        monkeypatch.setenv("PAINEL_NAVEGADOR", env_nav)
    config = _config()
    if config_nav is not None:
        config["navegador"] = config_nav
    assert planejar(config, "demais").navegador == esperado
