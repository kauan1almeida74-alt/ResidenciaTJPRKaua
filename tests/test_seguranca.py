import pytest

from core.config import HOSTS_PERMITIDOS, PORTA
from core.seguranca import CABECALHO_SESSAO, ORIGEM_VITE, host_permitido, origens_permitidas


def test_aceita_so_host_local():
    assert host_permitido(f"127.0.0.1:{PORTA}", HOSTS_PERMITIDOS)
    assert host_permitido(f"localhost:{PORTA}", HOSTS_PERMITIDOS)
    assert not host_permitido(f"example.com:{PORTA}", HOSTS_PERMITIDOS)
    assert not host_permitido("127.0.0.1", HOSTS_PERMITIDOS)
    assert not host_permitido("127.0.0.1:5173", HOSTS_PERMITIDOS)
    assert not host_permitido(None, HOSTS_PERMITIDOS)


@pytest.mark.parametrize("host", ["malicioso.com", "malicioso.com:8780", "127.0.0.1.example.com:8780", ""])
def test_recusa_host_estranho(cliente, host):
    resposta = cliente.get("/api/saude", headers={"Host": host})
    assert resposta.status_code == 403
    assert "ok" not in resposta.text


def test_aceita_localhost(cliente):
    resposta = cliente.get("/api/saude", headers={"Host": f"localhost:{PORTA}"})
    assert resposta.status_code == 200


@pytest.mark.parametrize("metodo", ["POST", "PUT", "DELETE", "PATCH"])
def test_so_aceita_get(cliente, metodo):
    assert cliente.request(metodo, "/api/etapas").status_code == 405


def test_cabecalhos_de_seguranca(cliente):
    for caminho in ("/api/saude", "/", "/nao-existe.js"):
        cabecalhos = cliente.get(caminho).headers
        assert cabecalhos["x-content-type-options"] == "nosniff"
        assert cabecalhos["referrer-policy"] == "no-referrer"
        assert cabecalhos["x-frame-options"] == "DENY"
        assert cabecalhos["cache-control"] == "no-store"
        assert "default-src 'self'" in cabecalhos["content-security-policy"]
        assert "frame-ancestors 'none'" in cabecalhos["content-security-policy"]


def test_cabecalhos_tambem_na_recusa(cliente):
    resposta = cliente.get("/api/saude", headers={"Host": "malicioso.com"})
    assert resposta.headers["x-content-type-options"] == "nosniff"


def test_sem_pagina_de_documentacao(cliente):
    for caminho in ("/docs", "/redoc", "/openapi.json"):
        assert cliente.get(caminho).status_code == 404


def test_origem_do_vite_so_com_painel_dev():
    padrao = {"http://127.0.0.1:8780", "http://localhost:8780"}
    assert origens_permitidas({}) == padrao
    assert origens_permitidas({"PAINEL_DEV": "0"}) == padrao
    assert origens_permitidas({"PAINEL_DEV": "sim"}) == padrao
    assert origens_permitidas({"PAINEL_DEV": "1"}) == padrao | {ORIGEM_VITE}
    assert ORIGEM_VITE == "http://127.0.0.1:5173"


def test_nome_do_cabecalho_da_sessao():
    assert CABECALHO_SESSAO == b"x-painel-chave"
