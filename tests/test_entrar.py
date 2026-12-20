"""ENTRAR do login do TJPR (aprovado em 2026-12-19). Só peças falsas: nenhum PowerShell roda, nada é clicado."""
import logging
import re
import subprocess

import pytest

from domains import entrar
from domains.entrar import CLICADO, JA_LOGADO, MOTIVOS, SCRIPT_ENTRAR, apertar_entrar, argumentos_entrar, resultado


class Rodar:
    """Substitui o PowerShell: registra a linha de comando e devolve uma saída fixa (ou levanta)."""

    def __init__(self, saida: str = "", erro: Exception | None = None):
        self.saida, self.erro = saida, erro
        self.chamadas: list[tuple[list[str], float]] = []

    def __call__(self, argumentos: list[str], limite_s: float) -> str:
        self.chamadas.append((argumentos, limite_s))
        if self.erro:
            raise self.erro
        return self.saida


def test_argumentos_sao_lista_sem_shell_e_so_com_a_janela():
    args = argumentos_entrar(4242)
    assert args[0].lower().endswith("powershell.exe")
    assert args[args.index("-File") + 1] == str(SCRIPT_ENTRAR)
    assert args[args.index("-Janela") + 1] == "4242"
    assert args[args.index("-Navegador") + 1] == "chrome"
    sem_caminhos = [a for a in args if a not in (args[0], str(SCRIPT_ENTRAR))]
    assert not any("http" in a or "tjpr" in a.lower() for a in sem_caminhos)  # host fica fixo no script


@pytest.mark.parametrize("navegador, esperado", [("chrome", "chrome"), ("edge", "edge"), ("EDGE", "edge"), ("outro", "chrome")])
def test_argumentos_entrar_passa_navegador(navegador, esperado):
    args = argumentos_entrar(4242, navegador)
    assert args[args.index("-Navegador") + 1] == esperado


@pytest.mark.parametrize("janela", [0, -1, True, "4242", 1.5, None])
def test_janela_invalida_nao_roda_nada(janela):
    rodar = Rodar(CLICADO)
    assert apertar_entrar(janela, rodar) is False
    assert rodar.chamadas == []


@pytest.mark.parametrize(
    "saida, esperado",
    [("clicado\r\n", CLICADO), ("\n  campo-vazio  \n", "campo-vazio"), ("tempo", "tempo"), ("", "erro"),
     ("clicado extra", "erro"), ("CLICADO", "erro"), ("https://example.com", "erro"), ("clicado\nerro", "erro")],
)
def test_resultado_so_aceita_palavras_conhecidas(saida, esperado):
    assert resultado(saida) == esperado


def test_clicado_devolve_true_com_limite_de_tempo():
    rodar = Rodar("clicado\r\n")
    assert apertar_entrar(4242, rodar) is True
    assert len(rodar.chamadas) == 1  # uma única tentativa
    assert 0 < rodar.chamadas[0][1] <= 30


@pytest.mark.parametrize("palavra", sorted(MOTIVOS))
def test_qualquer_outra_palavra_nao_conta_como_clique(palavra, caplog):
    with caplog.at_level(logging.WARNING, logger="painel.entrar"):
        assert apertar_entrar(4242, Rodar(palavra)) is False
    assert caplog.records
    assert "4242" not in caplog.text and "http" not in caplog.text


@pytest.mark.parametrize(
    "erro", [subprocess.TimeoutExpired("powershell", 20), OSError("falha fictícia"), ValueError("https://example.com/x")]
)
def test_falha_ou_tempo_esgotado_nao_conta_como_clique(erro, caplog):
    rodar = Rodar(erro=erro)
    with caplog.at_level(logging.WARNING, logger="painel.entrar"):
        assert apertar_entrar(4242, rodar) is False
    assert len(rodar.chamadas) == 1  # sem nova tentativa
    assert "http" not in caplog.text and "falha fictícia" not in caplog.text and "4242" not in caplog.text


def test_script_fixa_o_host_exato_e_nao_digita_nada():
    texto = SCRIPT_ENTRAR.read_text(encoding="utf-8")
    assert "$HostLogin = 'sso.tjpr.jus.br'" in texto
    assert "-ceq $HostLogin" in texto and "-cne 'https'" in texto
    parametros = re.search(r"param\((.*?)\n\)", texto, re.S).group(1)
    assert "Host" not in parametros  # o host não pode vir de fora
    # Nada de digitar ou enviar teclas, nem de escrever no campo.
    for proibido in ("SendKeys", "SendInput", "keybd_event", "SetValue", "Set-Clipboard", "WScript.Shell"):
        assert proibido.lower() not in texto.lower()
    # Uma única chamada de clique.
    assert texto.count(".Invoke()") == 1


def test_ja_logado_devolve_false_com_info_sem_warning(caplog):
    with caplog.at_level(logging.INFO, logger="painel.entrar"):
        assert apertar_entrar(4242, Rodar("ja-logado\r\n")) is False
    assert any(r.levelno == logging.INFO for r in caplog.records)
    assert not any(r.levelno >= logging.WARNING for r in caplog.records)
    assert resultado("ja-logado\n") == JA_LOGADO
    assert "4242" not in caplog.text and "http" not in caplog.text


def test_script_nao_devolve_url_nem_titulo():
    texto = SCRIPT_ENTRAR.read_text(encoding="utf-8")
    saidas = set(re.findall(r"^\s*(?:.*[;{]\s*)?'([a-z-]+)'(?:;|\s*$)", texto, re.M))
    assert saidas <= {CLICADO, JA_LOGADO, *MOTIVOS}
    assert "Write-Host" not in texto and "Out-File" not in texto


def test_script_trata_callback_openidconnect_como_outra_antes_de_carregando():
    texto = SCRIPT_ENTRAR.read_text(encoding="utf-8")
    assert "$CaminhoCallback = '/c/portal/login/openidconnect'" in texto
    pos_callback = texto.index("StartsWith(\"$CaminhoCallback/\"")
    pos_portal = texto.index("StartsWith($CaminhoPortal")
    assert pos_callback < pos_portal
    assert "return 'outra'" in texto[pos_callback:pos_portal]


def test_fora_do_windows_nao_roda(monkeypatch):
    monkeypatch.setattr(entrar.sys, "platform", "linux")
    assert apertar_entrar(4242) is False
