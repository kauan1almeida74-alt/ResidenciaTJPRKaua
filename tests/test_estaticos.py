import pytest
from fastapi.testclient import TestClient

from core.estaticos import caminho_seguro
from main import criar_app
from tests.conftest import BASE, FIXTURES


def test_serve_index_e_assets(cliente):
    inicio = cliente.get("/")
    assert inicio.status_code == 200
    assert inicio.headers["content-type"].startswith("text/html")
    assert "Painel fictício" in inicio.text
    js = cliente.get("/assets/app.js")
    assert js.status_code == 200
    assert js.headers["content-type"].startswith("text/javascript")


@pytest.mark.parametrize(
    "caminho",
    [
        "/..%2f..%2fconfig%2facessos.local.json",
        "/..%2fsegredo.json",
        "/assets/..%2f..%2fsegredo.json",
        "/%2e%2e/segredo.json",
        "/..%5csegredo.json",
        "/C:%2fWindows%2fwin.ini",
    ],
)
def test_bloqueia_caminho_fora_da_pasta_publica(cliente, caminho):
    resposta = cliente.get(caminho)
    assert resposta.status_code in (400, 404)
    assert "NAO_PODE_SAIR" not in resposta.text


def test_caminho_com_pontos_responde_400(cliente):
    assert cliente.get("/..%2f..%2fconfig%2facessos.local.json").status_code == 400


def test_caminho_seguro(tmp_path):
    assert caminho_seguro(tmp_path, "") == (tmp_path / "index.html").resolve()
    assert caminho_seguro(tmp_path, "assets/a.js") == (tmp_path / "assets" / "a.js").resolve()
    for ruim in ("../x", "a/../../x", "..\\x", "C:/x", "/../x", "a\x00b"):
        assert caminho_seguro(tmp_path, ruim) is None


def test_api_desconhecida_e_404(cliente):
    assert cliente.get("/api/nao-existe").status_code == 404


def test_sem_build_avisa_para_compilar(tmp_path):
    app = criar_app(config_local=FIXTURES / "acessos.ficticio.json", pasta_front=tmp_path / "sem-dist")
    resposta = TestClient(app, base_url=BASE).get("/")
    assert resposta.status_code == 503
    assert "npm run build" in resposta.text
