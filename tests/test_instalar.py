"""Instalador: registro do plugin num settings.json fictício e o modo --simular (nada é instalado)."""
import json
import os
import shutil
import subprocess
import sys

import pytest

from core.config import RAIZ
from scripts import registrar_plugin as reg


@pytest.fixture
def projeto(tmp_path, monkeypatch):
    """Projeto e pasta do Claude Code de mentira, dentro da pasta temporária."""
    raiz = tmp_path / "projeto"
    (raiz / ".claude-plugin").mkdir(parents=True)
    (raiz / ".claude-plugin" / "marketplace.json").write_text(
        json.dumps({"name": "loja", "plugins": [{"name": "rotina"}]}), encoding="utf-8"
    )
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    return raiz


def settings() -> dict:
    return json.loads(reg.caminho_settings().read_text(encoding="utf-8"))


def test_registra_do_zero_e_repetir_nao_muda(projeto):
    assert reg.main(["estado"], projeto) == reg.FALTA
    assert reg.main(["registrar"], projeto) == 0
    assert settings()["enabledPlugins"] == {"rotina@loja": True}
    assert settings()["extraKnownMarketplaces"]["loja"]["source"]["path"] == str(projeto)

    antes = reg.caminho_settings().read_bytes()
    assert reg.main(["estado"], projeto) == reg.REGISTRADO
    assert reg.main(["registrar"], projeto) == 0
    assert reg.caminho_settings().read_bytes() == antes
    assert list(reg.caminho_settings().parent.glob("*.antes-do-instalar-*")) == []


def test_preserva_o_resto_guarda_copia_e_nao_religa_plugin(projeto):
    antigo = {
        "model": "x",
        "extraKnownMarketplaces": {"loja": {"source": {"source": "directory", "path": "C:\\outra"}}},
        "enabledPlugins": {"rotina@loja": False, "outro@la": True},
    }
    reg.caminho_settings().parent.mkdir()
    reg.caminho_settings().write_text(json.dumps(antigo), encoding="utf-8")

    assert reg.main(["estado"], projeto) == reg.OUTRA_PASTA
    assert reg.main(["registrar"], projeto) == 0

    assert settings()["model"] == "x"
    assert settings()["enabledPlugins"] == {"rotina@loja": False, "outro@la": True}
    copia = next(reg.caminho_settings().parent.glob("*.antes-do-instalar-*"))
    assert json.loads(copia.read_text(encoding="utf-8")) == antigo


def test_reconhece_o_que_o_comando_claude_registrou(projeto):
    pasta = reg.caminho_settings().parent / "plugins"
    pasta.mkdir(parents=True)
    anotacao = pasta / "known_marketplaces.json"
    anotacao.write_text(json.dumps({"loja": {"source": {"source": "directory", "path": str(projeto)}}}), encoding="utf-8")
    reg.caminho_settings().write_text('{"enabledPlugins": {"rotina@loja": true}}', encoding="utf-8")
    assert reg.main(["estado"], projeto) == reg.REGISTRADO

    anotacao.write_text(json.dumps({"loja": {"source": {"source": "directory", "path": "C:\\outra"}}}), encoding="utf-8")
    assert reg.main(["estado"], projeto) == reg.OUTRA_PASTA


@pytest.mark.parametrize("conteudo", ["{ quebrado", "[1]", '{"enabledPlugins": []}'])
def test_arquivo_invalido_nao_e_tocado(projeto, conteudo):
    reg.caminho_settings().parent.mkdir()
    reg.caminho_settings().write_text(conteudo, encoding="utf-8")

    assert reg.main(["registrar"], projeto) == reg.ERRO
    assert reg.caminho_settings().read_text(encoding="utf-8") == conteudo


def _copiar_instalador(destino):
    for relativo in (
        "scripts/instalar.ps1",
        "scripts/registrar_plugin.py",
        ".claude-plugin/marketplace.json",
        "config/acessos.exemplo.json",
        "frontend/package-lock.json",
        "requirements-dev.txt",
        ".mcp.json",
    ):
        (destino / relativo).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(RAIZ / relativo, destino / relativo)


def _rodar(pasta, *argumentos):
    return subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
         str(pasta / "scripts" / "instalar.ps1"), *argumentos],
        capture_output=True,
        stdin=subprocess.DEVNULL,
        timeout=120,
        env={**os.environ, "CLAUDE_CONFIG_DIR": str(pasta / "claude"), "PYTHONDONTWRITEBYTECODE": "1"},
    )


@pytest.mark.skipif(sys.platform != "win32", reason="o instalador é do Windows")
@pytest.mark.parametrize(("argumentos", "codigo"), [(["--simular"], 0), (["--simulate"], 2)])
def test_simulacao_e_opcao_errada_nao_mudam_nada(tmp_path, argumentos, codigo):
    _copiar_instalador(tmp_path)
    antes = sorted(tmp_path.rglob("*"))

    resultado = _rodar(tmp_path, *argumentos)

    assert resultado.returncode == codigo, resultado.stdout.decode("cp850", "replace")
    assert sorted(tmp_path.rglob("*")) == antes
