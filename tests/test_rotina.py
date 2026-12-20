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
    }
    assert sistema.entradas == [101]  # ENTRAR falso, só na janela nova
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
