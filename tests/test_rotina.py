import json
import re

import pytest
from fastapi.testclient import TestClient

from domains.janelas import Area
from main import criar_app
from routers.rotina import LIMITE_CORPO
from tests.conftest import BASE, FIXTURES, Sistema, novo_cliente

ABRIR = "/api/rotina/abrir"
AVISAR = "/api/avisar"
CABECALHO = "X-Painel-Chave"


def _chave(cliente) -> str:
    resposta = cliente.get("/api/sessao")
    assert resposta.status_code == 200
    chave = resposta.json()["chave"]
    assert isinstance(chave, str) and len(chave) >= 40
    return chave


def _post(cliente, rota, corpo, chave=None, **cabecalhos):
    cab = {CABECALHO: _chave(cliente) if chave is None else chave, "Content-Type": "application/json"}
    cab.update(cabecalhos)
    dados = corpo if isinstance(corpo, (str, bytes)) else json.dumps(corpo)
    return cliente.post(rota, content=dados, headers=cab)


def _sem_dado_pessoal(texto: str) -> None:
    assert "http" not in texto
    assert "@" not in texto
    assert not re.search(r"[0-9]{11}", texto)
    assert "USUARIO_FICTICIO" not in texto


@pytest.fixture
def real(monkeypatch):
    """Sem a simulação: o lançador falso do conftest recebe os comandos."""
    monkeypatch.delenv("PAINEL_SEM_ABRIR", raising=False)


def test_chave_muda_a_cada_servidor(sistema, pasta_front):
    assert _chave(novo_cliente(sistema, pasta_front)) != _chave(novo_cliente(sistema, pasta_front))


def test_sessao_devolve_so_o_campo_chave(cliente):
    assert set(cliente.get("/api/sessao").json()) == {"chave"}


@pytest.mark.parametrize("rota", [ABRIR, AVISAR])
def test_cabecalho_antigo_x_painel_token_nao_vale_mais(cliente, rota):
    corpo = json.dumps({"grupo": "login", "monitores": 1, "motivo": "login-tjpr-tempo"})
    cab = {"X-Painel-" + "Token": _chave(cliente), "Content-Type": "application/json"}
    assert cliente.post(rota, content=corpo, headers=cab).status_code == 403


@pytest.mark.parametrize("rota", [ABRIR, AVISAR])
def test_sem_chave_ou_chave_errada_da_403(cliente, rota):
    corpo = json.dumps({"grupo": "login", "monitores": 1, "motivo": "login-tjpr-tempo"})
    sem = cliente.post(rota, content=corpo, headers={"Content-Type": "application/json"})
    assert sem.status_code == 403
    assert "erro" in sem.json()
    errado = _post(cliente, rota, corpo, chave="x" * 43)
    assert errado.status_code == 403
    _sem_dado_pessoal(errado.text)


@pytest.mark.parametrize(
    "origem", ["https://malicioso.example", "http://127.0.0.1:9999", "null", "http://localhost:5173", "http://127.0.0.1:5173"]
)
def test_origin_estranho_da_403(cliente, origem):
    resposta = _post(cliente, ABRIR, {"grupo": "login", "monitores": 1}, Origin=origem)
    assert resposta.status_code == 403


@pytest.mark.parametrize("origem", ["http://127.0.0.1:8780", "http://localhost:8780"])
def test_origin_do_painel_e_aceito(cliente, origem):
    resposta = _post(cliente, ABRIR, {"grupo": "login", "monitores": 1}, Origin=origem, **{"Sec-Fetch-Site": "same-origin"})
    assert resposta.status_code == 200


@pytest.mark.parametrize("valor, esperado", [("1", 200), ("0", 403), ("true", 403), ("", 403)])
def test_origin_do_vite_so_com_painel_dev_1(sistema, pasta_front, monkeypatch, valor, esperado):
    monkeypatch.setenv("PAINEL_DEV", valor)
    cliente = novo_cliente(sistema, pasta_front)
    resposta = _post(cliente, ABRIR, {"grupo": "login", "monitores": 1}, Origin="http://127.0.0.1:5173", **{"Sec-Fetch-Site": "same-origin"})
    assert resposta.status_code == esperado


def test_painel_dev_nao_libera_outras_origens(sistema, pasta_front, monkeypatch):
    monkeypatch.setenv("PAINEL_DEV", "1")
    cliente = novo_cliente(sistema, pasta_front)
    for origem in ("http://localhost:5173", "https://malicioso.example"):
        assert _post(cliente, ABRIR, {"grupo": "login", "monitores": 1}, Origin=origem).status_code == 403


def test_post_sem_origin_so_passa_com_a_chave(cliente):
    corpo = {"grupo": "login", "monitores": 1}
    assert _post(cliente, ABRIR, corpo).status_code == 200  # programa local, sem Origin, com a chave
    assert _post(cliente, ABRIR, corpo, chave="").status_code == 403
    assert _post(cliente, ABRIR, corpo, chave="x" * 43).status_code == 403


@pytest.mark.parametrize("site", ["cross-site", "same-site", "none"])
def test_sec_fetch_site_diferente_de_same_origin_da_403(cliente, site):
    resposta = _post(cliente, ABRIR, {"grupo": "login", "monitores": 1}, **{"Sec-Fetch-Site": site})
    assert resposta.status_code == 403


@pytest.mark.parametrize("tipo", ["text/plain", "application/x-www-form-urlencoded", "multipart/form-data; boundary=x", ""])
def test_content_type_errado_e_recusado(cliente, tipo):
    resposta = _post(cliente, ABRIR, {"grupo": "login", "monitores": 1}, **{"Content-Type": tipo})
    assert resposta.status_code == 415
    assert "erro" in resposta.json()


def test_content_type_json_com_charset_e_aceito(cliente):
    resposta = _post(cliente, ABRIR, {"grupo": "login", "monitores": 1}, **{"Content-Type": "application/json; charset=utf-8"})
    assert resposta.status_code == 200


def test_host_estranho_continua_403_no_post(cliente):
    resposta = _post(cliente, ABRIR, {"grupo": "login", "monitores": 1}, Host="malicioso.com:8780")
    assert resposta.status_code == 403


@pytest.mark.parametrize(
    "corpo",
    [
        {"grupo": "todos", "monitores": 1},
        {"grupo": "LOGIN", "monitores": 1},
        {"monitores": 1},
        {"grupo": "login", "monitores": 3},
        {"grupo": "login", "monitores": "2"},
        {"grupo": "login", "monitores": True},
        {"grupo": "login", "monitores": 1.0},
        {"grupo": "login"},
        "isso não é json",
        "[1, 2]",
        "",
    ],
)
def test_corpo_invalido_da_400(cliente, corpo):
    resposta = _post(cliente, ABRIR, corpo)
    assert resposta.status_code == 400
    assert isinstance(resposta.json()["erro"], str)


@pytest.mark.parametrize("rota", [ABRIR, AVISAR])
def test_corpo_grande_demais_da_413_pelo_content_length(cliente, rota):
    resposta = _post(cliente, rota, "{" + " " * LIMITE_CORPO + "}")
    assert resposta.status_code == 413
    assert resposta.json() == {"erro": "O pedido é grande demais."}


def test_corpo_grande_demais_sem_content_length_da_413(sistema, cliente, real):
    def pedacos():
        for _ in range(10):
            yield b" " * 1024

    cab = {CABECALHO: _chave(cliente), "Content-Type": "application/json"}
    resposta = cliente.post(ABRIR, content=pedacos(), headers=cab)
    assert resposta.status_code == 413
    assert sistema.comandos == []


def test_corpo_no_limite_e_aceito(cliente):
    corpo = json.dumps({"grupo": "login", "monitores": 1})
    corpo = corpo[:-1] + " " * (LIMITE_CORPO - len(corpo)) + "}"
    assert len(corpo) == LIMITE_CORPO
    assert _post(cliente, ABRIR, corpo).status_code == 200


def test_login_abre_so_a_etapa_tjpr_login(sistema, cliente, real):
    resposta = _post(cliente, ABRIR, {"grupo": "login", "monitores": 2})
    assert resposta.status_code == 200
    assert resposta.json() == {
        "abertas": [{"id": "tjpr-login", "nome": "Login fictício", "tela": "principal"}], "simulado": False, "entrar": True,
        "detecta_login": True, "espera_s": 300,
    }
    assert sistema.entradas == [101]  # ENTRAR falso, só na janela nova
    assert sistema.observacoes == [(101, 300)]  # observação (falsa) na mesma janela
    assert len(sistema.comandos) == 1
    comando = sistema.comandos[0]
    assert "--new-window" in comando and "--profile-directory=Perfil Ficticio 1" in comando
    assert [a for a in comando if a.startswith("https://")] == ["https://example.com/login?state=abc"]


def test_url_vem_so_da_configuracao(sistema, cliente, real):
    corpo = {"grupo": "login", "monitores": 1, "url": "https://malicioso.example/", "id": "pasta"}
    resposta = _post(cliente, ABRIR, corpo)
    assert resposta.status_code == 200
    assert "https://malicioso.example/" not in sum(sistema.comandos, [])


def test_demais_separa_as_janelas_por_tela(pasta_front, real):
    sistema = Sistema(segundo_monitor=Area(1920, 0, 1920, 1040))
    cliente = novo_cliente(sistema, pasta_front)
    resposta = _post(cliente, ABRIR, {"grupo": "demais", "monitores": 2})
    assert resposta.status_code == 200
    assert [a["id"] for a in resposta.json()["abertas"]] == ["pasta", "sem-tela"]
    urls = [[a for a in c if a.startswith("https://")] for c in sistema.comandos]
    assert urls == [["https://example.com/pasta"], ["https://example.com/x"]]
    assert len(sistema.movidas) == 1


def test_resposta_sem_url_email_nem_cpf(cliente, real):
    for grupo in ("login", "demais"):
        resposta = _post(cliente, ABRIR, {"grupo": grupo, "monitores": 1})
        assert resposta.status_code == 200
        _sem_dado_pessoal(resposta.text)
        for item in resposta.json()["abertas"]:
            assert set(item) == {"id", "nome", "tela"}


def test_simulacao_nao_abre_nada(sistema, cliente):
    resposta = _post(cliente, ABRIR, {"grupo": "demais", "monitores": 2})
    assert resposta.status_code == 200
    assert resposta.json()["simulado"] is True
    assert sistema.comandos == []


def test_simulacao_nao_abre_nem_aperta_entrar(sistema, cliente):
    resposta = _post(cliente, ABRIR, {"grupo": "login", "monitores": 1})
    assert resposta.status_code == 200
    assert resposta.json()["simulado"] is True and resposta.json()["entrar"] is False
    assert sistema.comandos == [] and sistema.entradas == []


def test_entrar_nao_acionado_aparece_na_resposta(pasta_front, real):
    sistema = Sistema(entrar_responde=False)
    resposta = _post(novo_cliente(sistema, pasta_front), ABRIR, {"grupo": "login", "monitores": 1})
    assert resposta.status_code == 200 and resposta.json()["entrar"] is False


def test_demais_nao_aperta_entrar(sistema, cliente, real):
    resposta = _post(cliente, ABRIR, {"grupo": "demais", "monitores": 1})
    assert resposta.json()["entrar"] is False
    assert sistema.entradas == []


def test_sem_configuracao_da_409(sistema, pasta_front, tmp_path, real):
    cliente = novo_cliente(sistema, pasta_front, config_local=tmp_path / "nao-existe.json")
    resposta = _post(cliente, ABRIR, {"grupo": "login", "monitores": 1})
    assert resposta.status_code == 409
    assert "não encontrada" in resposta.json()["erro"]
    _sem_dado_pessoal(resposta.text)
    assert sistema.comandos == []


@pytest.mark.parametrize("conteudo", ["{ quebrado", "[]", '"texto"'])
def test_configuracao_invalida_tem_mensagem_propria(sistema, pasta_front, tmp_path, real, conteudo):
    config = tmp_path / "acessos.json"
    config.write_text(conteudo, encoding="utf-8")
    resposta = _post(novo_cliente(sistema, pasta_front, config_local=config), ABRIR, {"grupo": "login", "monitores": 1})
    assert resposta.status_code == 409
    erro = resposta.json()["erro"]
    assert "inválida" in erro and "não encontrada" not in erro
    assert "quebrado" not in erro
    assert sistema.comandos == []


def test_rotina_em_andamento_da_409(sistema, pasta_front, real):
    lancador = sistema.lancador()
    lancador.espera_trava_s = 0.05
    app = criar_app(config_local=FIXTURES / "acessos.ficticio.json", pasta_front=pasta_front, lancador=lancador)
    cliente = TestClient(app, base_url=BASE)
    assert lancador._trava.acquire(timeout=1)  # outra rotina presa no meio
    try:
        resposta = _post(cliente, ABRIR, {"grupo": "login", "monitores": 1})
    finally:
        lancador._trava.release()
    assert resposta.status_code == 409
    assert resposta.json() == {"erro": "Rotina já em andamento."}
    assert sistema.comandos == []
    # Solta a trava, o próximo pedido abre normalmente.
    assert _post(cliente, ABRIR, {"grupo": "login", "monitores": 1}).status_code == 200
    assert len(sistema.comandos) == 1


def test_sem_etapa_de_login_da_409(sistema, pasta_front, tmp_path, real):
    config = tmp_path / "acessos.json"
    config.write_text(json.dumps({"etapas": [{"id": "outra", "nome": "Outra", "url": "https://example.com/o"}]}), encoding="utf-8")
    cliente = novo_cliente(sistema, pasta_front, config_local=config)
    assert _post(cliente, ABRIR, {"grupo": "login", "monitores": 1}).status_code == 409
    assert _post(cliente, ABRIR, {"grupo": "demais", "monitores": 1}).status_code == 200


def test_chrome_nao_encontrado_da_500(pasta_front, real):
    sistema = Sistema(chrome=None)
    resposta = _post(novo_cliente(sistema, pasta_front), ABRIR, {"grupo": "login", "monitores": 1})
    assert resposta.status_code == 500
    assert resposta.json() == {"erro": "Chrome não encontrado neste computador."}


def test_avisar_motivo_permitido(sistema, cliente, real):
    resposta = _post(cliente, AVISAR, {"motivo": "login-tjpr-tempo", "mensagem": "texto do pedido"})
    assert resposta.status_code == 200
    assert resposta.json() == {"ok": True, "simulado": False}
    assert len(sistema.avisos) == 1
    assert "texto do pedido" not in sistema.avisos[0]
    assert "Você não fez o login no TJPR em 5 minutos." in sistema.avisos[0]


@pytest.mark.parametrize("corpo", [{"motivo": "outro"}, {"motivo": "Você não fez o login"}, {"motivo": 1}, {}, "nada"])
def test_avisar_recusa_motivo_fora_da_lista(sistema, cliente, corpo, real):
    resposta = _post(cliente, AVISAR, corpo)
    assert resposta.status_code == 400
    assert sistema.avisos == []


def test_avisar_simulado(sistema, cliente):
    resposta = _post(cliente, AVISAR, {"motivo": "login-tjpr-tempo"})
    assert resposta.json() == {"ok": True, "simulado": True}
    assert sistema.avisos == []


def test_get_continua_e_outros_metodos_dao_405(cliente):
    assert cliente.get("/api/saude").status_code == 200
    assert cliente.get("/api/etapas").status_code == 200
    cab = {CABECALHO: _chave(cliente), "Content-Type": "application/json"}
    for metodo in ("POST", "PUT", "DELETE", "PATCH"):
        for rota in ("/api/etapas", "/api/saude", "/api/sessao", "/"):
            assert cliente.request(metodo, rota, headers=cab, content="{}").status_code == 405
    for metodo in ("PUT", "DELETE", "PATCH"):
        for rota in (ABRIR, AVISAR):
            assert cliente.request(metodo, rota, headers=cab, content="{}").status_code == 405
    # GET numa rota só de POST cai na rota genérica de /api: 404, sem abrir nada.
    assert cliente.get(ABRIR).status_code in (404, 405)


# --- detecção do login e Projudi automático (aprovados em 2026-12-19): só peças falsas ---

ESTADO = "/api/rotina/estado"
URL_PROJUDI = "https://projudi.tjpr.jus.br/projudi/"


def _config_projudi(tmp_path, tela="principal", **extra):
    config = json.loads((FIXTURES / "acessos.ficticio.json").read_text(encoding="utf-8"))
    config["etapas"].append({
        "id": "projudi", "nome": "Projudi fictício", "url": URL_PROJUDI, "tela": tela,
        "orgao_julgador": "10ª CÂMARA CÍVEL", "localizador": "SERVIDOR FICTICIO A",
    })
    config.update(extra)
    caminho = tmp_path / "acessos.json"
    caminho.write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
    return caminho


def _urls(sistema):
    return [[a for a in c if a.startswith("https://")] for c in sistema.comandos]


def test_estado_inicial_e_so_get(cliente):
    resposta = cliente.get(ESTADO)
    assert resposta.status_code == 200
    assert resposta.json() == {"login": "parado", "projudi": "parado", "projudi_mensagem": "", "abertura": "parada"}
    cab = {CABECALHO: _chave(cliente), "Content-Type": "application/json"}
    for metodo in ("POST", "PUT", "DELETE", "PATCH"):
        assert cliente.request(metodo, ESTADO, headers=cab, content="{}").status_code == 405


def test_login_detectado_aparece_no_estado(sistema, cliente, real):
    resposta = _post(cliente, ABRIR, {"grupo": "login", "monitores": 1})
    assert resposta.json()["detecta_login"] is True
    assert cliente.get(ESTADO).json()["login"] == "feito"


def test_login_simulado_nao_observa(sistema, cliente):
    resposta = _post(cliente, ABRIR, {"grupo": "login", "monitores": 1}).json()
    assert resposta["detecta_login"] is False and resposta["espera_s"] == 300
    assert sistema.observacoes == []
    assert cliente.get(ESTADO).json()["login"] == "parado"


@pytest.mark.parametrize("minutos, segundos", [(10, 600), (1, 60), (30, 1800), (31, 300), (0, 300), ("10", 300), (True, 300)])
def test_espera_do_login_vem_da_configuracao(sistema, pasta_front, tmp_path, real, minutos, segundos):
    cliente = novo_cliente(sistema, pasta_front, _config_projudi(tmp_path, espera_login_minutos=minutos))
    resposta = _post(cliente, ABRIR, {"grupo": "login", "monitores": 1}).json()
    assert resposta["espera_s"] == segundos
    assert sistema.observacoes == [(101, segundos)]


def test_login_sem_janela_nova_nao_observa(sistema, pasta_front, real):
    lancador = sistema.lancador()
    lancador.esperar_nova = lambda _chrome, _antes: None
    app = criar_app(config_local=FIXTURES / "acessos.ficticio.json", pasta_front=pasta_front, lancador=lancador, automacao=sistema.automacao())
    resposta = _post(TestClient(app, base_url=BASE), ABRIR, {"grupo": "login", "monitores": 1}).json()
    assert resposta["detecta_login"] is False and sistema.observacoes == []


def test_demais_com_projudi_automatico_nao_abre_o_projudi_pelo_chrome(sistema, pasta_front, tmp_path, real):
    cliente = novo_cliente(sistema, pasta_front, _config_projudi(tmp_path, chave_extensao="ChaveFicticia123"))
    resposta = _post(cliente, ABRIR, {"grupo": "demais", "monitores": 1})
    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["projudi_automatico"] is True and corpo["entrar"] is False
    assert [a["id"] for a in corpo["abertas"]] == ["pasta", "sem-tela", "projudi"]  # continua em "abertas"
    assert URL_PROJUDI not in sum(sistema.comandos, [])
    assert _urls(sistema) == [["https://example.com/pasta", "https://example.com/x"]]  # 1 monitor: uma janela só
    cfg = sistema.executor.execucoes[0]
    assert (cfg.url, cfg.orgao_julgador, cfg.localizador, cfg.perfil) == (URL_PROJUDI, "10ª CÂMARA CÍVEL", "SERVIDOR FICTICIO A", "Perfil Ficticio 1")
    estado = cliente.get(ESTADO)
    assert estado.json() == {"login": "parado", "projudi": "concluida", "projudi_mensagem": "", "abertura": "parada"}
    for texto in (resposta.text, estado.text):
        assert "ChaveFicticia123" not in texto and "projudi.tjpr" not in texto and "SERVIDOR" not in texto


def test_projudi_unica_aba_da_tela_nao_abre_janela_vazia(sistema, pasta_front, tmp_path, real):
    config = json.loads(_config_projudi(tmp_path, tela="secundaria").read_text(encoding="utf-8"))
    # O Projudi fica sozinho na secundária.
    config["etapas"] = [e for e in config["etapas"] if not (isinstance(e, dict) and e.get("id") == "pasta")]
    caminho = tmp_path / "so-projudi.json"
    caminho.write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
    corpo = _post(novo_cliente(sistema, pasta_front, caminho), ABRIR, {"grupo": "demais", "monitores": 2}).json()
    assert corpo["projudi_automatico"] is True
    assert _urls(sistema) == [["https://example.com/x"]]  # só a janela principal


def test_projudi_como_unica_etapa_nao_chama_o_chrome(sistema, pasta_front, tmp_path, real):
    config = {"etapas": [
        {"id": "tjpr-login", "nome": "L", "url": "https://example.com/l"},
        {"id": "projudi", "nome": "P", "url": URL_PROJUDI, "orgao_julgador": "O", "localizador": "L"},
    ]}
    caminho = tmp_path / "c.json"
    caminho.write_text(json.dumps(config), encoding="utf-8")
    corpo = _post(novo_cliente(sistema, pasta_front, caminho), ABRIR, {"grupo": "demais", "monitores": 1}).json()
    assert corpo["projudi_automatico"] is True and sistema.comandos == []


def test_demais_simulado_nao_automatiza(sistema, pasta_front, tmp_path):
    cliente = novo_cliente(sistema, pasta_front, _config_projudi(tmp_path))
    corpo = _post(cliente, ABRIR, {"grupo": "demais", "monitores": 1}).json()
    assert corpo["simulado"] is True and corpo["projudi_automatico"] is False
    assert sistema.executor.execucoes == [] and sistema.comandos == []


@pytest.mark.parametrize(
    "mudanca",
    [{"orgao_julgador": ""}, {"localizador": None}, {"url": "https://outro.example.com/projudi/"}],
)
def test_projudi_incompleto_abre_pelo_chrome(sistema, pasta_front, tmp_path, real, mudanca):
    config = json.loads(_config_projudi(tmp_path).read_text(encoding="utf-8"))
    config["etapas"][-1].update(mudanca)
    caminho = tmp_path / "c.json"
    caminho.write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
    corpo = _post(novo_cliente(sistema, pasta_front, caminho), ABRIR, {"grupo": "demais", "monitores": 1}).json()
    assert corpo["projudi_automatico"] is False and sistema.executor.execucoes == []
    assert config["etapas"][-1]["url"] in sum(sistema.comandos, [])


def test_sem_node_abre_o_projudi_pelo_chrome(pasta_front, tmp_path, real):
    from tests.conftest import ExecutorFalso

    sistema = Sistema()
    sistema.executor = ExecutorFalso(disponivel=False)
    corpo = _post(novo_cliente(sistema, pasta_front, _config_projudi(tmp_path)), ABRIR, {"grupo": "demais", "monitores": 1}).json()
    assert corpo["projudi_automatico"] is False
    assert URL_PROJUDI in sum(sistema.comandos, [])


def test_falha_antes_da_aba_abre_o_projudi_pelo_chrome_depois(pasta_front, tmp_path, real):
    from domains import projudi
    from tests.conftest import ExecutorFalso

    sistema = Sistema()
    sistema.executor = ExecutorFalso(resultado=projudi.Resultado("falhou", projudi.SEM_CONEXAO, False))
    cliente = novo_cliente(sistema, pasta_front, _config_projudi(tmp_path))
    corpo = _post(cliente, ABRIR, {"grupo": "demais", "monitores": 1}).json()
    assert corpo["projudi_automatico"] is True
    assert _urls(sistema) == [["https://example.com/pasta", "https://example.com/x"], [URL_PROJUDI]]
    assert cliente.get(ESTADO).json() == {"login": "parado", "projudi": "falhou", "projudi_mensagem": projudi.SEM_CONEXAO, "abertura": "parada"}


def test_falha_depois_da_aba_nao_abre_de_novo(pasta_front, tmp_path, real):
    from domains import projudi
    from tests.conftest import ExecutorFalso

    sistema = Sistema()
    sistema.executor = ExecutorFalso(resultado=projudi.Resultado("falhou", projudi.PEDIU_LOGIN, True))
    cliente = novo_cliente(sistema, pasta_front, _config_projudi(tmp_path))
    _post(cliente, ABRIR, {"grupo": "demais", "monitores": 1})
    assert URL_PROJUDI not in sum(sistema.comandos, [])
    assert cliente.get(ESTADO).json()["projudi_mensagem"] == projudi.PEDIU_LOGIN


def test_login_novo_zera_o_projudi(sistema, pasta_front, tmp_path, real):
    cliente = novo_cliente(sistema, pasta_front, _config_projudi(tmp_path))
    _post(cliente, ABRIR, {"grupo": "demais", "monitores": 1})
    assert cliente.get(ESTADO).json()["projudi"] == "concluida"
    sistema.resposta_login = "tempo"
    _post(cliente, ABRIR, {"grupo": "login", "monitores": 1})
    assert cliente.get(ESTADO).json() == {"login": "tempo", "projudi": "parado", "projudi_mensagem": "", "abertura": "parada"}


def test_demais_sem_projudi_na_configuracao(sistema, cliente, real):
    corpo = _post(cliente, ABRIR, {"grupo": "demais", "monitores": 1}).json()
    assert corpo["projudi_automatico"] is False and sistema.executor.execucoes == []


def test_demais_informa_o_teto_da_automacao(sistema, pasta_front, tmp_path, real):
    from domains import projudi

    cliente = novo_cliente(sistema, pasta_front, _config_projudi(tmp_path))
    corpo = _post(cliente, ABRIR, {"grupo": "demais", "monitores": 1}).json()
    assert corpo["projudi_teto_s"] == projudi.TETO_S == 420 and type(corpo["projudi_teto_s"]) is int
    assert "projudi_teto_s" not in _post(cliente, ABRIR, {"grupo": "login", "monitores": 1}).json()


def test_demais_simulado_tambem_informa_o_teto(cliente):
    corpo = _post(cliente, ABRIR, {"grupo": "demais", "monitores": 1}).json()
    assert corpo["projudi_teto_s"] == 420 and corpo["projudi_automatico"] is False


def test_login_recusado_com_409_nao_descarta_a_rotina(sistema, pasta_front, tmp_path, real):
    lancador = sistema.lancador()
    lancador.espera_trava_s = 0.05
    automacao = sistema.automacao()
    app = criar_app(config_local=_config_projudi(tmp_path), pasta_front=pasta_front, lancador=lancador, automacao=automacao)
    cliente = TestClient(app, base_url=BASE)
    _post(cliente, ABRIR, {"grupo": "demais", "monitores": 1})
    assert cliente.get(ESTADO).json()["projudi"] == "concluida"
    geracao = automacao.geracao_rotina()
    assert lancador._trava.acquire(timeout=1)  # outra abertura em andamento
    try:
        assert _post(cliente, ABRIR, {"grupo": "login", "monitores": 1}).status_code == 409
    finally:
        lancador._trava.release()
    assert cliente.get(ESTADO).json()["projudi"] == "concluida"  # nada foi descartado
    assert automacao.geracao_rotina() == geracao
    assert _post(cliente, ABRIR, {"grupo": "login", "monitores": 1}).status_code == 200
    assert cliente.get(ESTADO).json()["projudi"] == "parado"


def test_demais_de_rotina_reiniciada_no_meio_nao_comeca_o_projudi(sistema, pasta_front, tmp_path, real):
    automacao = sistema.automacao()
    lancador = sistema.lancador()
    popen_original = lancador.popen

    def popen_e_reiniciar(argumentos):
        popen_original(argumentos)
        automacao.reiniciar()  # o usuário reiniciou a rotina enquanto as janelas do "demais" abriam

    lancador.popen = popen_e_reiniciar
    app = criar_app(config_local=_config_projudi(tmp_path), pasta_front=pasta_front, lancador=lancador, automacao=automacao)
    corpo = _post(TestClient(app, base_url=BASE), ABRIR, {"grupo": "demais", "monitores": 1}).json()
    assert corpo["projudi_automatico"] is False
    assert sistema.executor.execucoes == []
    assert URL_PROJUDI not in sum(sistema.comandos, [])
