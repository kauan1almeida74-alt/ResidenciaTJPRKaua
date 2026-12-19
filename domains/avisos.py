"""Avisos do Windows (scripts/avisar.ps1) com título e mensagens FIXOS.

O pedido só escolhe o motivo numa lista permitida; nenhum texto vindo dele chega ao aviso.
"""
from __future__ import annotations

import logging
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from core.config import RAIZ

log = logging.getLogger("painel.avisos")

TITULO = "Rotina do gabinete"
MENSAGENS: dict[str, str] = {
    "login-tjpr-tempo": "Você não fez o login no TJPR em 5 minutos.",
}
SCRIPT_AVISAR = RAIZ / "scripts" / "avisar.ps1"


def powershell() -> str:
    raiz_windows = os.environ.get("SystemRoot", r"C:\Windows")
    return str(Path(raiz_windows) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe")


def argumentos_aviso(motivo: str) -> list[str]:
    """Linha de comando do aviso. `motivo` tem de estar em MENSAGENS (KeyError se não estiver)."""
    mensagem = MENSAGENS[motivo]
    return [
        powershell(), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
        "-File", str(SCRIPT_AVISAR), "-Titulo", TITULO, "-Mensagem", mensagem,
    ]


def _popen_oculto(argumentos: list[str]) -> None:
    opcoes: dict[str, Any] = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "close_fds": True}
    if sys.platform == "win32":
        opcoes["creationflags"] = subprocess.CREATE_NO_WINDOW
    # Sem esperar: o balão de reserva do script fica 15 s na tela.
    subprocess.Popen(argumentos, **opcoes)  # noqa: S603 - lista de argumentos, sem shell


def avisar(motivo: str, simular: bool, executar: Callable[[list[str]], None] = _popen_oculto) -> dict[str, Any]:
    argumentos = argumentos_aviso(motivo)
    if simular:
        log.warning("Simulação (PAINEL_SEM_ABRIR=1): aviso '%s' não mostrado.", motivo)
    else:
        executar(argumentos)
    return {"ok": True, "simulado": simular}
