"""Guarda em config/acessos.local.json a chave da extensão do Playwright que o usuário copiou.

Uso: `guardar-chave-chrome.cmd` (ou `python scripts/guardar_chave.py chrome|edge`), depois de clicar no
botão de copiar da página "Manage clients" da extensão. A chave nunca é mostrada; no fim, a área de
transferência é limpa. O arquivo de configuração fica fora do Git.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from core.config import CONFIG_LOCAL  # noqa: E402
from domains.avisos import powershell  # noqa: E402
from domains.mcp import VARIAVEL_EXTENSAO, chave_extensao_valida  # noqa: E402

CAMPOS = {"chrome": "chave_extensao", "edge": "chave_extensao_edge"}
MSG_COPIE = "A chave não foi encontrada. Na página da extensão, clique no botão de copiar e rode de novo."


def chave_copiada(texto: str) -> str | None:
    """Só aceita o texto exato que o botão da extensão copia (NOME=chave)."""
    nome, sinal, valor = texto.strip().partition("=")
    return chave_extensao_valida(valor) if sinal and nome == VARIAVEL_EXTENSAO else None


def gravar(caminho: Path, campo: str, chave: str) -> None:
    """Troca (ou acrescenta) só esse campo, sem mexer no resto do arquivo."""
    texto = caminho.read_bytes().decode("utf-8")
    antes = json.loads(texto)
    novo, trocas = re.subn(rf'("{campo}"\s*:\s*)"[^"\n]*"', lambda m: m.group(1) + json.dumps(chave), texto, count=1)
    if not trocas:
        novo = texto.replace("{", "{\n  " + json.dumps(campo) + ": " + json.dumps(chave) + ",", 1)
    if json.loads(novo) != {**antes, campo: chave}:
        raise ValueError("configuração em formato inesperado")
    temporario = caminho.with_name("acessos.novo.local.json")  # *.local.json também fica fora do Git
    temporario.write_bytes(novo.encode("utf-8"))
    os.replace(temporario, caminho)


def _powershell(comando: str) -> str:  # pragma: no cover - área de transferência real
    r = subprocess.run([powershell(), "-NoProfile", "-NonInteractive", "-Command", comando], capture_output=True, text=True, timeout=20)
    return r.stdout


def main(argumentos: list[str], area=_powershell, caminho: Path = CONFIG_LOCAL) -> int:
    campo = CAMPOS.get(argumentos[0] if argumentos else "")
    if campo is None:
        print("Uso: guardar_chave.py chrome | edge")
        return 2
    chave = chave_copiada(area("Get-Clipboard -Raw"))
    if chave is None:
        print(MSG_COPIE)
        return 1
    try:
        gravar(caminho, campo, chave)
    except (OSError, ValueError):
        print("Não foi possível gravar em config/acessos.local.json.")
        return 1
    area("Set-Clipboard -Value ' '")
    print("Chave guardada. Feche a janela do painel, se estiver aberta, e abra de novo pelo atalho.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
