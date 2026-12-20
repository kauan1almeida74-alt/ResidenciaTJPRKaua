"""Observação do login do TJPR (aprovada em 2026-12-19). Processo FALSO: nenhum PowerShell roda,
salvo nos dois testes ligados por PAINEL_TESTE_POWERSHELL=1 (só leem uma janela inválida)."""
import logging
import os
import re
import subprocess
import sys
import threading

import pytest

from domains import login
from domains.login import SCRIPT_ESPERAR, argumentos_esperar, espera_minutos, observar, resultado


class ProcessoFalso:
    def __init__(self, saida: bytes = b"logado\r\n", termina_em: int = 0):
        self.saida = saida
        self.termina_em = termina_em  # quantas esperas de 0,5 s até terminar (-1: nunca)
        self.esperas = 0
        self.morto = False
        self.stdout = self

    def read(self) -> bytes:
        return self.saida

    def wait(self, timeout=None):
        if self.morto:
            return 1
        self.esperas += 1
        if self.termina_em >= 0 and self.esperas > self.termina_em:
            return 0
        raise subprocess.TimeoutExpired("powershell", timeout)

    def poll(self):
        return 1 if self.morto else None

    def kill(self):
        self.morto = True


class Relogio:
    def __init__(self, passo: float = 0.0):
        self.agora, self.passo = 0.0, passo

    def __call__(self):
        self.agora += self.passo
        return self.agora


@pytest.mark.parametrize("valor, esperado", [(5, 5), (1, 1), (30, 30), (0, 5), (31, 5), (True, 5), ("10", 5), (2.0, 5), (None, 5)])
def test_espera_minutos(valor, esperado):
    assert espera_minutos(valor) == esperado


def test_argumentos_sao_lista_sem_shell_e_so_janela_e_espera():
    args = argumentos_esperar(4242, 300)
    assert args[0].lower().endswith("powershell.exe")
    assert args[args.index("-File") + 1] == str(SCRIPT_ESPERAR)
    assert args[args.index("-Janela") + 1] == "4242" and args[args.index("-EsperaSegundos") + 1] == "300"
    assert args[args.index("-Navegador") + 1] == "chrome"
    assert not any("http" in a or "tjpr" in a.lower() for a in args if a not in (args[0], str(SCRIPT_ESPERAR)))


@pytest.mark.parametrize("navegador, esperado", [("chrome", "chrome"), ("edge", "edge"), ("EDGE", "edge"), ("outro", "chrome")])
def test_argumentos_esperar_passa_navegador(navegador, esperado):
    args = argumentos_esperar(4242, 300, navegador)
    assert args[args.index("-Navegador") + 1] == esperado


@pytest.mark.parametrize("janela, espera", [(0, 300), (-1, 300), (True, 300), ("4242", 300), (4242, 0), (4242, 1801), (4242, 30.0)])
def test_argumentos_invalidos(janela, espera):
    with pytest.raises(ValueError):
        argumentos_esperar(janela, espera)


@pytest.mark.parametrize(
    "saida, esperado",
    [("logado\r\n", "feito"), ("erro-portal\r\n", "indisponivel"), ("erro-portal", "indisponivel"), ("tempo", "tempo"),
     ("janela", "indisponivel"), ("erro", "indisponivel"), ("", "indisponivel"), ("LOGADO", "indisponivel"),
     ("https://exemplo.test", "indisponivel"), ("logado extra", "indisponivel"), ("tempo\nlogado", "feito")],
)
def test_resultado(saida, esperado):
    assert resultado(saida) == esperado


def test_observar_erro_portal_devolve_indisponivel_com_aviso_fixo(caplog):
    with caplog.at_level(logging.WARNING, logger="painel.login"):
        estado = observar(4242, 300, threading.Event(), lambda _a: ProcessoFalso(b"erro-portal\r\n"))
    assert estado == "indisponivel"
    assert any("Já fiz o login" in r.getMessage() for r in caplog.records if r.levelno == logging.WARNING)
    assert "http" not in caplog.text and "openidconnect" not in caplog.text and "4242" not in caplog.text


def test_observar_traduz_a_palavra():
    processos = []

    def iniciar(argumentos):
        processos.append(argumentos)
        return ProcessoFalso(b"logado\r\n", termina_em=2)

    assert observar(4242, 300, threading.Event(), iniciar) == "feito"
    assert len(processos) == 1


def test_observar_cancelado_encerra_o_processo():
    processo = ProcessoFalso(termina_em=-1)
    cancelar = threading.Event()
    cancelar.set()
    assert observar(4242, 300, cancelar, lambda _a: processo) is None
    assert processo.morto


def test_observar_passou_do_limite_encerra_o_processo(caplog):
    processo = ProcessoFalso(termina_em=-1)
    with caplog.at_level(logging.WARNING, logger="painel.login"):
        assert observar(4242, 5, threading.Event(), lambda _a: processo, relogio=Relogio(passo=10)) == "indisponivel"
    assert processo.morto
    assert "4242" not in caplog.text


@pytest.mark.parametrize("erro", [OSError("falha fictícia"), ValueError("x")])
def test_observar_que_nao_inicia(erro, caplog):
    def iniciar(_a):
        raise erro

    with caplog.at_level(logging.WARNING, logger="painel.login"):
        assert observar(4242, 300, threading.Event(), iniciar) == "indisponivel"
    assert "falha fictícia" not in caplog.text


def test_janela_invalida_nao_inicia_nada():
    chamados = []
    assert observar(0, 300, threading.Event(), chamados.append) == "indisponivel"
    assert chamados == []


# --- o script (conferência estática) ---


def _script() -> str:
    return SCRIPT_ESPERAR.read_text(encoding="utf-8")


def test_script_em_ascii():
    SCRIPT_ESPERAR.read_bytes().decode("ascii")


def test_script_fixa_host_e_caminho_e_nao_recebe_host_de_fora():
    texto = _script()
    assert "$HostLogado = 'www.tjpr.jus.br'" in texto and "$CaminhoLogado = '/group/'" in texto
    assert "StartsWith($CaminhoLogado, [StringComparison]::Ordinal)" in texto
    assert "Start-Sleep -Seconds 1" in texto and "Milliseconds" not in texto
    assert "-cne 'https'" in texto and "IsDefaultPort" in texto and "UserInfo" in texto
    assert "$EstavelSegundos = 3" in texto
    parametros = re.search(r"param\((.*?)\n\)", texto, re.S).group(1)
    assert "Host" not in parametros and "Url" not in parametros


def test_script_so_le():
    texto = _script().lower()
    for proibido in ("sendkeys", "sendinput", "keybd_event", "mouse_event", "setcursorpos", "setforegroundwindow",
                     "setvalue", "invoke()", "invokepattern", "set-clipboard", "wscript.shell", "ispassword"):
        assert proibido not in texto


def test_script_so_devolve_palavras_fixas():
    texto = _script()
    saidas = set(re.findall(r"'([a-z-]+)'(?:;|\s*$|\s*})", texto, re.M)) - {"https"}
    assert saidas <= set(login.TRADUCAO)
    assert "Write-Host" not in texto and "Out-File" not in texto and "Write-Output" not in texto


# --- PowerShell de verdade (opcional): só leitura de uma janela que não existe ---

COM_POWERSHELL = pytest.mark.skipif(
    sys.platform != "win32" or os.environ.get("PAINEL_TESTE_POWERSHELL") != "1",
    reason="liga com PAINEL_TESTE_POWERSHELL=1 (Windows)",
)


@COM_POWERSHELL
def test_script_sem_erro_de_sintaxe():
    comando = (
        "$e=$null; [void][System.Management.Automation.Language.Parser]::ParseFile("
        f"'{SCRIPT_ESPERAR}', [ref]$null, [ref]$e); $e.Count"
    )
    saida = subprocess.run(
        [login.powershell(), "-NoProfile", "-NonInteractive", "-Command", comando],
        capture_output=True, timeout=60, check=False, creationflags=subprocess.CREATE_NO_WINDOW,
    )
    assert saida.stdout.decode("ascii", "replace").strip() == "0"


@COM_POWERSHELL
def test_janela_invalida_responde_janela():
    processo = subprocess.run(
        [*argumentos_esperar(1, 5)], capture_output=True, timeout=60, check=False, creationflags=subprocess.CREATE_NO_WINDOW,
    )
    assert processo.stdout.decode("ascii", "replace").strip() == "janela"
