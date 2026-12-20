"""Registra o marketplace local e os plugins do projeto no settings.json do Claude Code.

Usado pelo scripts/instalar.ps1 quando o comando `claude` não existe (só o app desktop) ou quando
o registro aponta para uma pasta antiga.

Uso:  python scripts/registrar_plugin.py estado     -> 0 registrado, 10 falta, 11 outra pasta, 1 erro
      python scripts/registrar_plugin.py registrar  -> 0 feito ou já estava, 1 erro

Mexe só em `extraKnownMarketplaces` e `enabledPlugins`, guarda uma cópia do arquivo antes de gravar e
nunca imprime o conteúdo dele (pode ter chave de acesso). Plugin desligado pelo usuário continua desligado.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

REGISTRADO, FALTA, OUTRA_PASTA, ERRO = 0, 10, 11, 1


def caminho_settings() -> Path:
    base = os.environ.get("CLAUDE_CONFIG_DIR")
    return (Path(base) if base else Path.home() / ".claude") / "settings.json"


def ler_marketplace(raiz: Path) -> tuple[str, list[str]]:
    """Nome do marketplace e dos plugins, lidos de .claude-plugin/marketplace.json."""
    dados = json.loads((raiz / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8-sig"))
    return dados["name"], [p["name"] for p in dados["plugins"]]


def carregar(caminho: Path) -> dict:
    """Conteúdo do settings.json, ou {} se não existir. JSON inválido levanta ValueError."""
    if not caminho.exists():
        return {}
    texto = caminho.read_text(encoding="utf-8-sig")
    if not texto.strip():
        return {}
    dados = json.loads(texto)
    if not isinstance(dados, dict):
        raise ValueError("o arquivo não é um objeto JSON")
    for chave in ("extraKnownMarketplaces", "enabledPlugins"):
        if not isinstance(dados.get(chave, {}), dict):
            raise ValueError(f"o campo {chave} não é um objeto")
    return dados


def pasta_registrada(dados: dict, nome: str) -> str | None:
    entrada = dados.get("extraKnownMarketplaces", {}).get(nome)
    if not isinstance(entrada, dict):
        return None
    origem = entrada.get("source")
    return str(origem.get("path", "")) if isinstance(origem, dict) else ""


def pasta_conhecida(nome: str) -> str | None:
    """Pasta que o comando `claude` anotou em plugins/known_marketplaces.json (só leitura)."""
    try:
        texto = (caminho_settings().parent / "plugins" / "known_marketplaces.json").read_text(encoding="utf-8-sig")
        origem = json.loads(texto)[nome]["source"]
        return str(origem.get("path", ""))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def _mesma_pasta(a: str, b: Path) -> bool:
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def estado(dados: dict, nome: str, plugins: list[str], raiz: Path) -> int:
    # O settings.json manda; a anotação do comando `claude` só vale quando ele não declara nada.
    pasta = pasta_registrada(dados, nome)
    if pasta is None:
        pasta = pasta_conhecida(nome)
    if pasta is None:
        return FALTA
    if not pasta or not _mesma_pasta(pasta, raiz):
        return OUTRA_PASTA
    ativos = dados.get("enabledPlugins", {})
    return REGISTRADO if all(f"{p}@{nome}" in ativos for p in plugins) else FALTA


def aplicar(dados: dict, nome: str, plugins: list[str], raiz: Path) -> dict:
    """Cópia de `dados` com o marketplace apontando para `raiz` e os plugins novos ligados."""
    novo = dict(dados)
    mercados = dict(novo.get("extraKnownMarketplaces", {}))
    mercados[nome] = {"source": {"source": "directory", "path": str(raiz)}}
    ativos = dict(novo.get("enabledPlugins", {}))
    for plugin in plugins:
        ativos.setdefault(f"{plugin}@{nome}", True)
    novo["extraKnownMarketplaces"] = mercados
    novo["enabledPlugins"] = ativos
    return novo


def salvar(caminho: Path, dados: dict) -> Path | None:
    """Grava o arquivo e devolve o caminho da cópia de segurança (None se ele não existia)."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    copia = None
    if caminho.exists():
        copia = caminho.with_name(f"{caminho.name}.antes-do-instalar-{time.strftime('%Y%m%d-%H%M%S')}")
        shutil.copy2(caminho, copia)
    temporario = caminho.with_name(caminho.name + ".novo")
    temporario.write_text(json.dumps(dados, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(temporario, caminho)
    return copia


def main(argumentos: list[str], raiz: Path = RAIZ) -> int:
    comando = argumentos[0] if argumentos else ""
    if comando not in ("estado", "registrar"):
        print("Uso: registrar_plugin.py estado | registrar")
        return 2
    caminho = caminho_settings()
    try:
        nome, plugins = ler_marketplace(raiz)
        dados = carregar(caminho)
    except (OSError, ValueError, KeyError, TypeError) as erro:
        print(f"Nada foi mudado. Não consegui ler a configuração ({type(erro).__name__}). Confira: {caminho}")
        return ERRO
    atual = estado(dados, nome, plugins, raiz)
    if comando == "estado":
        return atual
    if atual == REGISTRADO:
        print("O plugin já está registrado nesta pasta.")
        return REGISTRADO
    try:
        copia = salvar(caminho, aplicar(dados, nome, plugins, raiz))
    except OSError as erro:
        print(f"Não consegui gravar ({type(erro).__name__}): {caminho}")
        return ERRO
    print(f"Plugin registrado em {caminho}")
    if copia:
        print(f"Cópia do arquivo anterior: {copia}")
    return REGISTRADO


if __name__ == "__main__":
    for saida in (sys.stdout, sys.stderr):
        saida.reconfigure(errors="replace")
    sys.exit(main(sys.argv[1:]))
