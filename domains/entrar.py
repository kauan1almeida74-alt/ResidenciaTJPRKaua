"""Aperta o botão ENTRAR do login do TJPR na janela do Chrome que o painel acabou de abrir.

Aprovado pelo usuário em 2026-12-19 (CLAUDE.md, "Sistemas externos"): só esse clique, uma vez,
com o usuário e a senha que o próprio Chrome já preencheu. Quem age é `scripts/clicar-entrar.ps1`
(UI Automation do Windows, sem pacote novo). O script:
- só olha a janela indicada, que tem de ser do chrome.exe;
- só clica se a página da janela for https no host exato `sso.tjpr.jus.br`, com um único campo
  de senha já preenchido pelo Chrome e um único botão "ENTRAR"; na dúvida, não clica;
- se o campo parecer vazio, faz um único clique em área em branco da página de login (o Chrome só
  entrega a senha salva depois de um gesto) e confere de novo;
- nunca digita, nunca envia tecla e nunca lê usuário, senha ou código (do campo de senha só
  confere se está vazio, e o Chrome só entrega pontos no lugar dos caracteres);
- devolve uma palavra fixa, sem URL, título nem conteúdo da página.

Aqui só se monta a linha de comando, se espera no máximo `LIMITE_S` e se traduz a palavra.
Qualquer falha vira "não clicou" e um aviso de texto fixo no log.
"""
from __future__ import annotations

import logging
import subprocess
import sys
from collections.abc import Callable
from typing import Any

from core.config import RAIZ
from domains.avisos import powershell

log = logging.getLogger("painel.entrar")

SCRIPT_ENTRAR = RAIZ / "scripts" / "clicar-entrar.ps1"
ESPERA_PAGINA_S = 12  # quanto o script espera a página de login carregar e o Chrome preencher a senha
LIMITE_S = 20.0  # o processo é encerrado depois disso (o script costuma terminar antes)

CLICADO = "clicado"
JA_LOGADO = "ja-logado"
# Palavras que o script pode devolver e o aviso (texto fixo) de cada uma.
MOTIVOS: dict[str, str] = {
    "outra-pagina": "A janela do login não ficou na página de login do TJPR (talvez já esteja logado); ENTRAR não foi apertado.",
    "campo-vazio": "O navegador não preencheu a senha; ENTRAR não foi apertado.",
    "sem-botao": "Botão ENTRAR não encontrado (ou ambíguo) na página de login; nada foi apertado.",
    "tempo": "A página de login não ficou pronta a tempo; ENTRAR não foi apertado.",
    "janela": "A janela indicada não é do navegador esperado; ENTRAR não foi apertado.",
    "erro": "Falha ao procurar o botão ENTRAR; nada foi apertado.",
}


def _navegador_valido(navegador: str) -> str:
    return "edge" if isinstance(navegador, str) and navegador.strip().lower() == "edge" else "chrome"


def argumentos_entrar(janela: int, navegador: str = "chrome") -> list[str]:
    if type(janela) is not int or janela <= 0:
        raise ValueError("janela inválida")
    return [
        powershell(), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
        "-File", str(SCRIPT_ENTRAR), "-Janela", str(janela), "-EsperaSegundos", str(ESPERA_PAGINA_S),
        "-Navegador", _navegador_valido(navegador),
    ]


def _rodar_oculto(argumentos: list[str], limite_s: float) -> str:
    """Roda o script sem janela e devolve a saída. TimeoutExpired encerra o processo."""
    opcoes: dict[str, Any] = {"stdin": subprocess.DEVNULL, "stdout": subprocess.PIPE, "stderr": subprocess.DEVNULL}
    if sys.platform == "win32":
        opcoes["creationflags"] = subprocess.CREATE_NO_WINDOW
    concluido = subprocess.run(argumentos, timeout=limite_s, check=False, **opcoes)  # noqa: S603 - lista, sem shell
    return concluido.stdout.decode("ascii", errors="replace")


def resultado(saida: str) -> str:
    """Última linha não vazia da saída, se for uma palavra conhecida; senão, "erro"."""
    linhas = [linha.strip() for linha in saida.splitlines() if linha.strip()]
    palavra = linhas[-1] if linhas else ""
    return palavra if palavra in (CLICADO, JA_LOGADO) or palavra in MOTIVOS else "erro"


def apertar_entrar(
    janela: int,
    rodar: Callable[[list[str], float], str] = _rodar_oculto,
    navegador: str = "chrome",
) -> bool:
    """Uma única tentativa. True só se o script confirmou que acionou o botão."""
    if sys.platform != "win32" and rodar is _rodar_oculto:
        return False
    try:
        palavra = resultado(rodar(argumentos_entrar(janela, navegador), LIMITE_S))
    except subprocess.TimeoutExpired:
        log.warning("A procura do botão ENTRAR passou do tempo limite; o processo foi encerrado.")
        return False
    except Exception:  # noqa: BLE001 - qualquer falha vira "não clicou", sem detalhe no log
        log.warning(MOTIVOS["erro"])
        return False
    if palavra == CLICADO:
        log.info("ENTRAR acionado na página de login do TJPR.")
        return True
    if palavra == JA_LOGADO:
        log.info("Janela do login já estava autenticada na intranet do TJPR; ENTRAR não foi apertado.")
        return False
    log.warning(MOTIVOS[palavra])
    return False
