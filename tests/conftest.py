from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from main import criar_app

FIXTURES = Path(__file__).parent / "fixtures"
BASE = "http://127.0.0.1:8780"


@pytest.fixture
def pasta_front(tmp_path: Path) -> Path:
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html><title>Painel fictício</title>", encoding="utf-8")
    (dist / "assets" / "app.js").write_text("console.log('ok')", encoding="utf-8")
    # Arquivo fora da pasta pública: nunca pode ser servido.
    (tmp_path / "segredo.json").write_text('{"usuario": "NAO_PODE_SAIR"}', encoding="utf-8")
    return dist


@pytest.fixture
def cliente(pasta_front: Path) -> TestClient:
    app = criar_app(config_local=FIXTURES / "acessos.ficticio.json", pasta_front=pasta_front)
    return TestClient(app, base_url=BASE)
