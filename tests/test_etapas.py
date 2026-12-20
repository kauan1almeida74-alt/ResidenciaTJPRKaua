import json
import re

from domains.etapas import AVISO_CONFIG_INVALIDA, AVISO_SEM_CONFIG, etapas_publicas
from tests.conftest import FIXTURES

FICTICIO = FIXTURES / "acessos.ficticio.json"


def test_devolve_so_id_nome_e_tela():
    dados = etapas_publicas(FICTICIO)
    for item in dados["etapas"] + dados["atalhos"]:
        assert set(item) == {"id", "nome", "tela"}


def test_nao_expoe_usuario_email_nem_links():
    texto = json.dumps(etapas_publicas(FICTICIO), ensure_ascii=False)
    assert not re.search(r"https?://", texto)
    assert "@" not in texto
    assert "USUARIO_FICTICIO" not in texto
    assert "example.com" not in texto
    assert not re.search(r"[0-9]{11}", texto)


def test_descarta_itens_invalidos_e_corrige_tela():
    dados = etapas_publicas(FICTICIO)
    assert [e["id"] for e in dados["etapas"]] == ["tjpr-login", "pasta", "sem-tela", "tela-estranha"]
    telas = {e["id"]: e["tela"] for e in dados["etapas"]}
    assert telas == {"tjpr-login": "principal", "pasta": "secundaria", "sem-tela": "principal", "tela-estranha": "principal"}


def test_monitores_titulo_e_atalhos_proprios():
    dados = etapas_publicas(FICTICIO)
    assert dados["monitores"] == 2
    assert dados["titulo"] == "Gabinete Fictício de Teste"
    assert [a["id"] for a in dados["atalhos"]] == ["intranet", "email"]


def test_sem_lista_de_atalhos_usa_as_etapas(tmp_path):
    arquivo = tmp_path / "acessos.json"
    arquivo.write_text(json.dumps({"monitores": 3, "etapas": [{"id": "a", "nome": "A", "tela": "secundaria"}]}), encoding="utf-8")
    dados = etapas_publicas(arquivo)
    assert dados["monitores"] == 1
    assert dados["atalhos"] == dados["etapas"] == [{"id": "a", "nome": "A", "tela": "secundaria"}]
    assert "titulo" not in dados


def test_descarta_id_repetido_e_mantem_o_primeiro(tmp_path):
    arquivo = tmp_path / "acessos.json"
    etapas = [
        {"id": "a", "nome": "Primeiro", "tela": "principal"},
        {"id": " a ", "nome": "Repetido", "tela": "secundaria"},
        {"id": "b", "nome": "Outro"},
    ]
    arquivo.write_text(json.dumps({"etapas": etapas}), encoding="utf-8")
    dados = etapas_publicas(arquivo)
    assert dados["etapas"] == [
        {"id": "a", "nome": "Primeiro", "tela": "principal"},
        {"id": "b", "nome": "Outro", "tela": "principal"},
    ]


def test_arquivo_ausente_ou_invalido(tmp_path):
    vazio = {"monitores": 1, "etapas": [], "atalhos": []}
    assert etapas_publicas(tmp_path / "nao-existe.json") == {**vazio, "aviso": AVISO_SEM_CONFIG}
    quebrado = tmp_path / "quebrado.json"
    quebrado.write_text("{ isso não é json", encoding="utf-8")
    assert etapas_publicas(quebrado) == {**vazio, "aviso": AVISO_CONFIG_INVALIDA}
    lista = tmp_path / "lista.json"
    lista.write_text("[]", encoding="utf-8")
    assert etapas_publicas(lista) == {**vazio, "aviso": AVISO_CONFIG_INVALIDA}
    assert AVISO_SEM_CONFIG != AVISO_CONFIG_INVALIDA


def test_aceita_arquivo_com_bom(tmp_path):
    arquivo = tmp_path / "bom.json"
    arquivo.write_bytes("\ufeff".encode("utf-8") + json.dumps({"etapas": [{"id": "a", "nome": "Á"}]}).encode("utf-8"))
    assert etapas_publicas(arquivo)["etapas"] == [{"id": "a", "nome": "Á", "tela": "principal"}]


def test_rota_api_etapas(cliente):
    resposta = cliente.get("/api/etapas")
    assert resposta.status_code == 200
    assert resposta.headers["content-type"].startswith("application/json")
    assert resposta.json() == etapas_publicas(FICTICIO)


def test_rota_api_saude(cliente):
    assert cliente.get("/api/saude").json() == {"ok": True}
