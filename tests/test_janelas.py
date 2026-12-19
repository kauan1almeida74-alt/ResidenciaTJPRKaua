import logging
import os
import sys
import threading
import time

import pytest

from domains import janelas
from domains.janelas import CLASSE_CHROME, e_janela_do_navegador, esperar_janela_nova

CHROME = os.path.normcase(os.path.abspath("C:/falso/chrome.exe"))


class ApiFalsa:
    """Janelas fictícias. Registra cada consulta, para conferir a ordem."""

    def __init__(self, janelas_ficticias: dict[int, dict]):
        self.janelas = janelas_ficticias
        self.consultas: list[tuple[str, int]] = []

    def _dado(self, nome, hwnd):
        self.consultas.append((nome, hwnd))
        return self.janelas[hwnd][nome]

    def visivel(self, hwnd):
        return self._dado("visivel", hwnd)

    def tem_dono(self, hwnd):
        return self._dado("tem_dono", hwnd)

    def classe(self, hwnd):
        return self._dado("classe", hwnd)

    def executavel(self, hwnd):
        return self._dado("executavel", hwnd)

    def tem_titulo(self, hwnd):
        if self.janelas[hwnd].get("travada"):
            raise AssertionError("consultou o título de uma janela de outro programa")
        return self._dado("tem_titulo", hwnd)


def _janela(executavel="C:/falso/chrome.exe", **extra):
    return {"visivel": True, "tem_dono": False, "classe": CLASSE_CHROME, "executavel": executavel, "tem_titulo": True, **extra}


def test_aceita_janela_do_chrome_indicado():
    api = ApiFalsa({1: _janela()})
    assert e_janela_do_navegador(1, CHROME, api)
    assert [nome for nome, _ in api.consultas] == ["visivel", "tem_dono", "classe", "executavel", "tem_titulo"]


@pytest.mark.parametrize("executavel", ["C:/outro/msedge.exe", "C:/outro/ms-teams.exe", None])
def test_executavel_e_conferido_antes_do_titulo(executavel):
    # Outro programa com a mesma classe, travado: o título nunca é consultado.
    api = ApiFalsa({1: _janela(executavel, travada=True)})
    assert not e_janela_do_navegador(1, CHROME, api)
    assert ("tem_titulo", 1) not in api.consultas


@pytest.mark.parametrize(
    "mudanca",
    [{"visivel": False}, {"tem_dono": True}, {"classe": "OutraClasse"}, {"tem_titulo": False}],
)
def test_recusa_janela_que_nao_e_de_navegador(mudanca):
    api = ApiFalsa({1: _janela(**mudanca)})
    assert not e_janela_do_navegador(1, CHROME, api)


def test_classe_errada_nem_consulta_o_executavel():
    api = ApiFalsa({1: _janela(classe="Notepad")})
    assert not e_janela_do_navegador(1, CHROME, api)
    assert ("executavel", 1) not in api.consultas


def test_hwnd_zero_e_recusado_sem_consulta():
    api = ApiFalsa({})
    assert not e_janela_do_navegador(0, CHROME, api)
    assert api.consultas == []


class Listagem:
    """Sequência de listas de janelas, uma por consulta (a última se repete)."""

    def __init__(self, *rodadas):
        self.rodadas = list(rodadas)
        self.chamadas = 0

    def __call__(self, _chrome):
        self.chamadas += 1
        return set(self.rodadas[min(self.chamadas, len(self.rodadas)) - 1])


def test_uma_janela_nova_e_devolvida():
    listar = Listagem({1, 2}, {1, 2}, {1, 2, 7})
    assert esperar_janela_nova("chrome", {1, 2}, limite_s=5, intervalo_s=0, listar=listar) == 7


def test_varias_janelas_novas_nao_move_nenhuma_e_avisa_sem_dados(caplog):
    listar = Listagem({1}, {1, 70707, 90909})
    with caplog.at_level(logging.WARNING, logger="painel.janelas"):
        assert esperar_janela_nova("chrome", {1}, limite_s=5, intervalo_s=0, listar=listar) is None
    assert caplog.messages == ["Surgiu mais de uma janela nova do Chrome; nenhuma foi movida."]
    assert "70707" not in caplog.text and "90909" not in caplog.text


def test_sem_janela_nova_devolve_none_quando_o_tempo_acaba():
    listar = Listagem({1})
    inicio = time.monotonic()
    assert esperar_janela_nova("chrome", {1}, limite_s=0.05, intervalo_s=0.01, listar=listar) is None
    assert time.monotonic() - inicio < 2
    assert listar.chamadas >= 2


def test_janela_que_sumiu_nao_conta_como_nova():
    listar = Listagem({2, 7})  # a 1 fechou, a 7 é nova
    assert esperar_janela_nova("chrome", {1, 2}, limite_s=5, intervalo_s=0, listar=listar) == 7


@pytest.mark.skipif(sys.platform != "win32", reason="Win32 só no Windows")
def test_win32_listagem_real_nao_trava_e_nao_acha_chrome_falso():
    # Só enumera as janelas deste computador (nada é aberto, movido nem lido além da classe e do executável).
    resultado: list = []
    tarefa = threading.Thread(target=lambda: resultado.append(janelas.janelas_do_chrome("C:/falso/chrome.exe")), daemon=True)
    tarefa.start()
    tarefa.join(timeout=10)
    assert not tarefa.is_alive(), "a listagem de janelas travou"
    assert resultado == [set()]
