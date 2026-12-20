"""Observa a janela do login do TJPR até a Intranet abrir logada (aprovado pelo usuário em 2026-12-19).

Quem olha é `scripts/esperar-login.ps1` (UI Automation do Windows, só leitura: nenhum clique,
tecla ou leitura de campo). Ele só confere o endereço do documento principal da janela que o
grupo `login` acabou de abrir e devolve uma palavra fixa:
- `logado` (https, host exato `www.tjpr.jus.br`, porta padrão, sem usuário, caminho começando com
  `/group/`, estável por 3 s; o script confere a cada 1 s) -> "feito";
- `tempo` -> "tempo";
- `janela` (janela inválida ou fechada) ou `erro` -> "indisponivel" (o usuário usa o botão do painel).

Aqui só se monta a linha de comando, se espera (com cancelamento: uma rotina nova encerra o
processo antigo) e se traduz a palavra. Nada de URL, título ou identificador de janela no log.
"""
from __future__ import annotations

import logging
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from typing import Any

from core.config import RAIZ
from domains.avisos import powershell

log = logging.getLogger("painel.login")

SCRIPT_ESPERAR = RAIZ / "scripts" / "esperar-login.ps1"
ESPERA_PADRAO_MIN = 5
ESPERA_MAX_MIN = 30
FOLGA_S = 30.0  # o processo é encerrado se passar da espera mais esta folga
ERRO_PORTAL = "erro-portal"
TRADUCAO = {"logado": "feito", "tempo": "tempo", "janela": "indisponivel", "erro": "indisponivel", ERRO_PORTAL: "indisponivel"}


def espera_minutos(valor: Any) -> int:
    """`espera_login_minutos` da configuração: inteiro de 1 a 30; senão, 5."""
    return valor if type(valor) is int and 1 <= valor <= ESPERA_MAX_MIN else ESPERA_PADRAO_MIN


def disponivel() -> bool:
    return sys.platform == "win32"


def _navegador_valido(navegador: str) -> str:
    return "edge" if isinstance(navegador, str) and navegador.strip().lower() == "edge" else "chrome"


def argumentos_esperar(janela: int, espera_s: int, navegador: str = "chrome") -> list[str]:
    if type(janela) is not int or janela <= 0:
        raise ValueError("janela inválida")
    if type(espera_s) is not int or not 1 <= espera_s <= ESPERA_MAX_MIN * 60:
        raise ValueError("espera inválida")
    return [
        powershell(), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
        "-File", str(SCRIPT_ESPERAR), "-Janela", str(janela), "-EsperaSegundos", str(espera_s),
        "-Navegador", _navegador_valido(navegador),
    ]


def _popen_oculto(argumentos: list[str]) -> subprocess.Popen:
    opcoes: dict[str, Any] = {"stdin": subprocess.DEVNULL, "stdout": subprocess.PIPE, "stderr": subprocess.DEVNULL}
    if sys.platform == "win32":
        opcoes["creationflags"] = subprocess.CREATE_NO_WINDOW
    return subprocess.Popen(argumentos, **opcoes)  # noqa: S603 - lista de argumentos, sem shell


def resultado(saida: str) -> str:
    """Última linha não vazia, se for palavra conhecida, traduzida; senão "indisponivel"."""
    linhas = [linha.strip() for linha in saida.splitlines() if linha.strip()]
    return TRADUCAO.get(linhas[-1] if linhas else "", "indisponivel")


def observar(
    janela: int,
    espera_s: int,
    cancelar: threading.Event,
    iniciar: Callable[[list[str]], Any] = _popen_oculto,
    relogio: Callable[[], float] = time.monotonic,
    navegador: str = "chrome",
) -> str | None:
    """Bloqueia até o script responder. Devolve "feito", "tempo" ou "indisponivel"; None se cancelado."""
    try:
        processo = iniciar(argumentos_esperar(janela, espera_s, navegador))
    except (OSError, ValueError):
        log.warning("Não foi possível observar o login do TJPR; use o botão do painel.")
        return "indisponivel"
    fim = relogio() + espera_s + FOLGA_S
    try:
        while True:
            if cancelar.is_set():
                _encerrar(processo)
                return None
            try:
                processo.wait(timeout=0.5)
                break
            except subprocess.TimeoutExpired:
                if relogio() >= fim:
                    _encerrar(processo)
                    log.warning("A observação do login passou do tempo limite; o processo foi encerrado.")
                    return "indisponivel"
        saida = processo.stdout.read() if processo.stdout is not None else b""
    except Exception:  # noqa: BLE001 - qualquer falha vira "indisponivel", sem detalhe no log
        _encerrar(processo)
        log.warning("Falha ao observar o login do TJPR; use o botão do painel.")
        return "indisponivel"
    bruto = saida.decode("ascii", errors="replace") if isinstance(saida, bytes) else str(saida)
    linhas = [linha.strip() for linha in bruto.splitlines() if linha.strip()]
    if (linhas[-1] if linhas else "") == ERRO_PORTAL:
        log.warning("A Intranet parou no retorno do login; se já estiver logado, clique em 'Já fiz o login' no painel.")
    estado = resultado(bruto)
    log.info("Login do TJPR: %s.", estado)  # palavra fixa
    return estado


def _encerrar(processo: Any) -> None:
    try:
        if processo.poll() is None:
            processo.kill()
            processo.wait(timeout=5)
    except Exception:  # noqa: BLE001
        pass
